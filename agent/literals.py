"""A guard the data needs: check the text values in a query against the data, locally.

The model never sees a stored value, so it has to guess them: 'Married' where the data stores 'M',
'Q4' where it stores '2000Q4'. A wrong guess is not an error to the engine. The query runs, matches no
row, and the answer is "no rows" or an empty total that looks like a result.

This guard runs after the engine has accepted the query and before the query is trusted:
  1. find every comparison of a text column with a text value (col = 'x', col <> 'x', col IN ('x', 'y'));
  2. ask the engine whether each value exists in its column;
  3. if the only difference is upper or lower case ('books' for 'Books'), fix it here and say so;
  4. otherwise the caller tells the model only this: "your value 'x' is not in column c". Nothing stored
     is revealed. If the model still cannot fix it, the user is shown the stored values. It is their data.

Step 3 used to do more. The first version also mapped a value to a stored initial letter or to a stored
word it contained. A review found it would turn 'Separated' into 'S', which this data uses for single.
A silent wrong repair is worse than no repair, so only the case rule is left.
"""
import sqlglot
from sqlglot import exp

MAX_VALUES_SHOWN = 60  # a column with more distinct values than this is described by its count instead


def text_comparisons(sql: str, catalog) -> list:
    """Every (table, column, value) where a text column is compared with a quoted value."""
    tree = sqlglot.parse_one(sql, read="postgres")
    tables = {t.alias_or_name: t.name for t in tree.find_all(exp.Table) if t.name in catalog.tables}
    text_columns = {(name, c["name"]) for name, info in catalog.tables.items()
                    for c in info["columns"] if c["type"] == "VARCHAR"}
    found = []
    for node in tree.find_all(exp.EQ, exp.NEQ, exp.In):
        sides = [node.this] if isinstance(node, exp.In) else [node.this, node.expression]
        column = next((s for s in sides if isinstance(s, exp.Column)), None)
        values = node.expressions if isinstance(node, exp.In) else [s for s in sides if isinstance(s, exp.Literal)]
        if column is None:
            continue
        if column.table:
            owners = [tables[column.table]] if column.table in tables else []
        else:  # no alias on the column: it must belong to exactly one of the query's tables
            owners = [t for t in set(tables.values()) if (t, column.name) in text_columns]
        if len(owners) != 1 or (owners[0], column.name) not in text_columns:
            continue
        for value in values:
            if isinstance(value, exp.Literal) and value.is_string:
                found.append((owners[0], column.name, value.this))
    return sorted(set(found))


def _quote(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def check(sql: str, catalog, sandbox) -> dict:
    """Returns {"ok", "sql" (possibly with case fixed), "repairs", "missing", "queries"}.
    "queries" lists every lookup this guard ran on the engine, so the log shows them."""
    try:
        comparisons = text_comparisons(sql, catalog)
    except sqlglot.errors.SqlglotError as error:  # the engine accepted it, this parser did not: skip the guard
        return {"ok": True, "sql": sql, "repairs": [], "missing": [], "queries": [], "skipped": str(error)[:120]}
    repairs, missing, queries, fixed = [], [], [], sql
    for table, column, value in comparisons:
        lookup = f"SELECT DISTINCT {column} FROM {table} WHERE lower(trim({column})) = lower(trim({_quote(value)}))"
        queries.append(lookup)
        found = sandbox.run(lookup)
        stored = [row[0] for row in found.get("rows", [])] if found["ok"] else [value]
        if value in stored:
            continue
        info = next(c for c in catalog.tables[table]["columns"] if c["name"] == column)
        entry = {"table": table, "column": column, "value": value, "distinct": info["distinct"]}
        same_word_elsewhere = any(other[2] == value and other[:2] != (table, column) for other in comparisons)
        if len(stored) == 1 and not same_word_elsewhere:  # the same word in another case: safe to fix here
            repairs.append({**entry, "stored": stored[0]})
            fixed = fixed.replace(_quote(value), _quote(stored[0]))
            continue
        shown = None
        if info["distinct"] <= MAX_VALUES_SHOWN:  # only ever shown to the user, see explain_to_user
            listing = f"SELECT DISTINCT {column} FROM {table} WHERE {column} IS NOT NULL ORDER BY 1"
            queries.append(listing)
            shown = [row[0] for row in sandbox.run(listing).get("rows", [])]
        missing.append({**entry, "stored_values": shown})
    return {"ok": not missing, "sql": fixed, "repairs": repairs, "missing": missing, "queries": queries}


def complaint(missing: list) -> str:
    """What the model is told. Only its own values, the column names and the catalog's distinct counts."""
    lines = [f"{m['table']}.{m['column']} has no value '{m['value']}' (the column holds {m['distinct']:,} distinct values)"
             for m in missing]
    return ("These text values are not in the data: " + "; ".join(lines) +
            ". You cannot see the stored values. Use a value written the way this column would store it, "
            "or use a different column.")


def explain_to_user(missing: list) -> str:
    """What the user is told when the model could not fix it. The user may see their own data."""
    lines = []
    for m in missing:
        shown = (": " + ", ".join(map(str, m["stored_values"]))) if m.get("stored_values") else f" ({m['distinct']:,} distinct values)"
        lines.append(f"'{m['value']}' is not a value of {m['table']}.{m['column']}. Stored values{shown}")
    return "Cannot answer as asked. " + " ".join(line + "." for line in lines) + " Ask again using a stored value."
