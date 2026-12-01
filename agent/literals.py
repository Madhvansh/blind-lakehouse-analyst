"""A guard the data needs: check the text values in a query against the data, locally.

The model never sees a stored value, so it has to guess them: 'Married' where the data stores 'M',
'Q2' where it stores '2001Q2'. A wrong guess is not an error to the engine. The query runs, matches no
row, and the answer is "no rows" or an empty total that looks like a result.

This guard runs after the engine has accepted the query and before the query is trusted:
  1. find every comparison of a text column with a text value (col = 'x', col <> 'x', col IN ('x', 'y'));
  2. ask the engine whether each value exists in its column;
  3. a missing value is repaired here, without the model, when exactly one stored value fits a simple rule;
  4. otherwise the caller tells the model only this: "your value 'x' is not in column c". Nothing stored
     is revealed. If the model still cannot fix it, the user is shown the stored values. It is their data.
"""
import re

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


def _one_match(value: str, stored: list):
    """The single stored value that fits, or None. Rules, in order; each must leave exactly one candidate."""
    wanted = value.strip().lower()
    rules = (
        lambda s: s.strip().lower() == wanted,                                    # same text, other case
        lambda s: len(s.strip()) == 1 and wanted[:1] == s.strip().lower(),        # stored as its initial letter
        lambda s: re.search(rf"\b{re.escape(s.strip().lower())}\b", wanted) is not None
        or re.search(rf"\b{re.escape(wanted)}\b", s.strip().lower()) is not None,   # one contains the other as a word
    )
    for rule in rules:
        hits = [s for s in stored if s and s.strip() and rule(s)]
        if len(hits) == 1:
            return hits[0]
        if len(hits) > 1:
            return None
    return None


def check(sql: str, catalog, sandbox) -> dict:
    """Returns {"ok", "sql" (possibly repaired), "repairs", "missing", "problems"} for the workflow to act on."""
    try:
        comparisons = text_comparisons(sql, catalog)
    except sqlglot.errors.SqlglotError as error:  # the engine accepted it, this parser did not: skip the guard
        return {"ok": True, "sql": sql, "repairs": [], "missing": [], "skipped": str(error)[:120]}
    repairs, missing = [], []
    for table, column, value in comparisons:
        quoted = value.replace("'", "''")
        exists = sandbox.run(f"SELECT 1 FROM {table} WHERE {column} = '{quoted}' LIMIT 1")
        if not exists["ok"] or exists["row_count"] > 0:
            continue
        distinct = next(c["distinct"] for c in catalog.tables[table]["columns"] if c["name"] == column)
        stored = []
        if distinct <= 1000:
            listing = sandbox.run(f"SELECT DISTINCT {column} FROM {table} WHERE {column} IS NOT NULL ORDER BY 1")
            stored = [row[0] for row in listing.get("rows", [])]
        match = _one_match(value, stored)
        entry = {"table": table, "column": column, "value": value, "distinct": distinct}
        if match is not None:
            repairs.append({**entry, "stored": match})
        else:
            missing.append({**entry, "stored_values": stored[:MAX_VALUES_SHOWN] if distinct <= MAX_VALUES_SHOWN else None})
    fixed = sql
    for r in repairs:  # replace the quoted value only where it cannot be confused with another column's value
        literal, clash = "'" + r["value"].replace("'", "''") + "'", False
        for other in comparisons:
            clash = clash or (other[2] == r["value"] and (other[0], other[1]) != (r["table"], r["column"]))
        if clash:
            missing.append({**{k: r[k] for k in ("table", "column", "value", "distinct")}, "stored_values": None})
        else:
            fixed = fixed.replace(literal, "'" + r["stored"].replace("'", "''") + "'")
    repairs = [r for r in repairs if not any(m["value"] == r["value"] and m["column"] == r["column"] for m in missing)]
    return {"ok": not missing, "sql": fixed, "repairs": repairs, "missing": missing}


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
    return "Cannot answer as asked. " + " ".join(l + "." for l in lines) + " Ask again using a stored value."
