"""What a finished query does to rows, read off the query and the context layer. No model call, no data read.

A query can run, repeat exactly, and still not mean what was asked. Three ways the logs showed, each of
which the engine accepts without a word:
  rows left out      an inner join on a key that is empty in part of the rows drops those rows
                     (12,926 store sales have no date; joined to the calendar they are in no year)
  rows multiplied    two tables joined on columns that identify a row of neither: every row of one meets
                     several of the other and sums count the same sale more than once (set2 s22: a return
                     matched to its sale by order number alone)
  versions counted   counting the rows of a table that keeps earlier records counts records, not things
                     (set2 s18: 1,800 item records, 900 products)
These are told to the USER, next to the answer. They are not sent back to the model as a complaint: the
second question set showed that a check which pushes the model to rewrite a query can turn a right query
into a wrong one (the first text-value guard did, s35). The model is told the same facts before it writes,
through the context layer. Here the reader of the answer is told what the query actually did.
"""
import sqlglot
from sqlglot import exp


def _parents(node):
    while node.parent is not None:
        node = node.parent
        yield node


def _own(select, kind):
    """Nodes of a kind that belong to this SELECT itself, not to a subquery inside it."""
    for found in select.find_all(kind):
        if next((p for p in _parents(found) if isinstance(p, exp.Select)), None) is select:
            yield found


def scopes(sql: str, catalog) -> list:
    """One entry per SELECT in the query: its base tables, a function that says which table a column belongs
    to, and the column = column conditions that link two of its tables."""
    out = []
    for select in sqlglot.parse_one(sql, read="postgres").find_all(exp.Select):
        joins = list(select.args.get("joins") or [])
        # The parser library renamed this field between versions ("from", then "from_"). Reading only one
        # of them made every note vanish, silently, in a fresh install: caught by running the tests in a clean
        # clone, where the library is the published one and not the fork on my machine.
        start = select.args.get("from") or select.args.get("from_")
        sources = [start.this] if start is not None else []
        sources += [j.this for j in joins]
        aliases = {s.alias_or_name: s.name for s in sources if isinstance(s, exp.Table) and s.name in catalog.tables}

        def owner(column, aliases=aliases):
            if column.table:
                return aliases.get(column.table)
            owners = [t for t in set(aliases.values())
                      if any(c["name"] == column.name for c in catalog.tables[t]["columns"])]
            return owners[0] if len(owners) == 1 else None

        conditions = []  # (equality, LEFT / RIGHT / FULL / "" for inner, table brought in by that join)
        for join in joins:
            joined = aliases.get(join.this.alias_or_name) if isinstance(join.this, exp.Table) else None
            if join.args.get("on") is not None:
                conditions += [(eq, (join.side or "").upper(), joined) for eq in join.args["on"].find_all(exp.EQ)]
        where = select.args.get("where")
        if where is not None:
            conditions += [(eq, "", None) for eq in _own(select, exp.EQ) if any(p is where for p in _parents(eq))]
        pairs = []
        for eq, outer, joined in conditions:
            a, b = eq.this, eq.expression
            if isinstance(a, exp.Column) and isinstance(b, exp.Column) and owner(a) and owner(b) and owner(a) != owner(b):
                pairs.append({"a": (owner(a), a.name), "b": (owner(b), b.name), "outer": outer, "joined": joined})
        out.append({"select": select, "tables": set(aliases.values()), "owner": owner, "pairs": pairs})
    return out


def review(sql: str, catalog, layer) -> list:
    """Warnings for the user about what this query does to rows. Each is {"kind", "text"}."""
    try:
        found = scopes(sql, catalog)
    except sqlglot.errors.SqlglotError:
        return []
    warnings, seen, history, left_out = [], set(), layer.data["history"], []

    def warn(kind, text):
        if text not in seen:
            seen.add(text)
            warnings.append({"kind": kind, "text": text})

    for scope in found:
        # rows left out: an inner join on a key column that is empty in part of the rows
        for pair in scope["pairs"]:
            for (table, column), (other, _) in ((pair["a"], pair["b"]), (pair["b"], pair["a"])):
                share = layer.empty.get((table, column), 0)
                if share <= 0 or layer.points_at.get((table, column), (None,))[0] != other:
                    continue
                kept = (pair["outer"] == "FULL" or (pair["outer"] == "LEFT" and pair["joined"] == other)
                        or (pair["outer"] == "RIGHT" and pair["joined"] == table))
                if not kept:
                    rows = round(catalog.tables[table]["rows"] * share)
                    piece = f"about {rows:,} rows of {table} with no {column} ({share:.1%})"
                    if piece not in left_out:
                        left_out.append(piece)
        # rows multiplied: two tables linked on columns that identify a row of neither
        linked = {}
        for pair in scope["pairs"]:
            (ta, ca), (tb, cb) = sorted((pair["a"], pair["b"]))
            columns = linked.setdefault((ta, tb), (set(), set()))
            columns[0].add(ca)
            columns[1].add(cb)
        for (ta, tb), (cols_a, cols_b) in linked.items():
            if not layer.is_key(ta, cols_a) and not layer.is_key(tb, cols_b):
                warn("rows_multiplied",
                     f"Check this: {ta} and {tb} are joined on {', '.join(sorted(cols_a))} = {', '.join(sorted(cols_b))}, "
                     f"which identifies a row of neither (row keys: {' + '.join(layer.key(ta))}; "
                     f"{' + '.join(layer.key(tb))}). Each row of one can meet several of the other, so a total "
                     "may count the same row more than once.")
        # versions counted: a COUNT over the records of a table that keeps earlier records
        named = {c.name for c in _own(scope["select"], exp.Column)}
        for count in _own(scope["select"], exp.Count):
            counted = set()
            if isinstance(count.this, exp.Star) and len(scope["tables"]) == 1:
                counted |= scope["tables"] & set(history)
            for column in count.find_all(exp.Column):
                table = scope["owner"](column)
                if table in history and [column.name] == layer.key(table):
                    counted.add(table)
                target = layer.points_at.get((table, column.name), (None,))[0]
                if target in history and count.args.get("this") is not None and count.find(exp.Distinct):
                    counted.add(target)
            for table in counted:
                h = history[table]
                if h["id"] not in named and h["end"] not in named:
                    warn("versions_counted",
                         f"Check this: {table} keeps earlier records ({h['rows']:,} rows for {h['entities']:,} "
                         f"distinct {h['id']}). This query counts records, not distinct {h['id']}.")
    if left_out:  # one line, however many joins: this is said on most answers, so it stays short
        warnings.append({"kind": "rows_left_out", "text": "Not in this answer, because their join key is empty: "
                                                          + "; ".join(left_out) + "."})
    return warnings
