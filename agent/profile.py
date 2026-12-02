"""Finds the structure of the lakehouse by looking at the data: row keys, relationships, history tables.

A lakehouse table is a set of Parquet files. Nothing in it says which column identifies a row or which
column points at which table. A database would declare that; here it has to be discovered. This file does
it with plain SQL on this machine, once, during `python -m agent setup`:

  row keys        a column with no empty value and no repeated value, else the smallest set of such columns
  relationships   column C of one table points at key K of another when (a) the name of C ends with the
                  entity K names (ss_sold_date_sk ends with date_sk) and (b) every value of C exists in K.
                  Both tests are needed: by values alone a quantity of 1 to 100 "points at" every table
                  with at least 100 keys
  history tables  a table whose rows are versions of fewer real things: its business id repeats and it has
                  a start and an end date for each version

  arithmetic      one number column equals another, or the product or the sum of two others, on every row
                  where the columns are filled (ss_net_paid + ss_coupon_amt = ss_ext_sales_price). In the
                  second round I wrote 21 such facts by hand, as sentences. The data states them itself

What comes out is facts about structure: names and counts. No stored value is kept.
`python -m agent.profile` prints the result and grades it against the keys the benchmark kit declares.
"""
import itertools
import json

from . import config

DECLARED = config.ROOT / "context" / "declared_keys.json"   # the kit's own list, used only to grade
INTEGER = ("INTEGER", "BIGINT")


def _entity(name: str) -> list:
    """The words of a column name without its table prefix and without the key suffix: d_date_sk -> [date]."""
    words = name.split("_")[1:]
    return words[:-1] if words and words[-1] == "sk" else words


def _same_word(a: str, b: str) -> bool:
    """addr ~ address, cdemo ~ demo: one word is the other shortened or prefixed."""
    if a == b:
        return True
    short, long = sorted((a, b), key=len)
    return len(short) >= 3 and (long.startswith(short) or long.endswith(short))


def _name_points_at(child: str, key: str) -> bool:
    """ss_sold_date_sk -> d_date_sk: the child's words end with the key's entity words."""
    if not child.endswith("_sk"):
        return False
    c, k = _entity(child), _entity(key)
    return bool(k) and len(c) >= len(k) and all(_same_word(x, y) for x, y in zip(c[-len(k):], k))


def find_keys(con, tables: dict) -> dict:
    """table -> list of row keys (each a list of columns). The first is the one used as the row key."""
    keys = {}
    for table, info in tables.items():
        rows = info["rows"]
        full = [c["name"] for c in info["columns"] if c["empty_share"] == 0]          # never empty
        single = [[c["name"]] for c in info["columns"] if c["empty_share"] == 0 and c["distinct"] == rows]
        found = single
        if not found:  # no single column identifies a row: try pairs, then triples, of never-empty columns
            for size in (2, 3):
                for combo in itertools.combinations(full, size):
                    cols = ", ".join(combo)
                    distinct = con.execute(f"SELECT count(*) FROM (SELECT DISTINCT {cols} FROM {table})").fetchone()[0]
                    if distinct == rows:
                        found.append(list(combo))
                if found:
                    break
        # Several columns can be unique (a one-row table makes every column "unique"). Prefer a surrogate
        # key (*_sk), then the column that comes first in the table.
        order = [c["name"] for c in info["columns"]]
        found.sort(key=lambda k: (len(k), not k[0].endswith("_sk"), [order.index(c) for c in k]))
        keys[table] = found
    return keys


def find_relationships(con, tables: dict, keys: dict) -> list:
    """Every (child table, child column) -> (parent table, parent key) that passes the name and the value test."""
    types = {(t, c["name"]): c for t, info in tables.items() for c in info["columns"]}
    parents = [(t, k[0][0]) for t, k in keys.items() if k and len(k[0]) == 1 and types[(t, k[0][0])]["type"] in INTEGER]
    out = []
    for table, info in tables.items():
        for column in info["columns"]:
            name = column["name"]
            if column["type"] not in INTEGER or [name] in keys[table][:1]:
                continue
            passed = []
            for parent, key in parents:
                if parent == table or not _name_points_at(name, key):
                    continue
                orphans = con.execute(f"SELECT count(*) FROM {table} c WHERE c.{name} IS NOT NULL AND NOT EXISTS "
                                      f"(SELECT 1 FROM {parent} p WHERE p.{key} = c.{name})").fetchone()[0]
                if orphans == 0:
                    used = column["distinct"] / max(1, tables[parent]["rows"])  # share of the parent's keys in use
                    passed.append((len(_entity(key)), used, parent, key))
            if passed:  # several parents fit (cdemo and hdemo both end in demo): the most specific name, then
                _, used, parent, key = max(passed)  # the parent whose keys this column actually covers
                out.append({"table": table, "column": name, "parent": parent, "key": key,
                            "empty_share": column["empty_share"], "parent_keys_used": round(used, 4),
                            # a column with no value at all passes the value test without being tested
                            "values_tested": column["distinct"] > 0})
    # A table whose whole row key is found inside another table's row key: a return belongs to one sale line.
    composite = {t: k[0] for t, k in keys.items() if k and len(k[0]) > 1}
    for child, ckey in composite.items():
        for parent, pkey in composite.items():
            if child == parent or len(ckey) != len(pkey) or [_entity(c) for c in ckey] != [_entity(p) for p in pkey]:
                continue
            match = " AND ".join(f"p.{p} = c.{c}" for c, p in zip(ckey, pkey))
            orphans = con.execute(f"SELECT count(*) FROM {child} c WHERE NOT EXISTS "
                                  f"(SELECT 1 FROM {parent} p WHERE {match})").fetchone()[0]
            if orphans == 0 and tables[child]["rows"] < tables[parent]["rows"]:
                out.append({"table": child, "column": ckey, "parent": parent, "key": pkey, "empty_share": 0.0,
                            "parent_keys_used": round(tables[child]["rows"] / tables[parent]["rows"], 4)})
    return out


def find_history_tables(con, tables: dict, keys: dict) -> dict:
    """table -> {id, start, end, entities, current_rule_holds}: rows are versions of fewer real things."""
    out = {}
    for table, info in tables.items():
        names = [c["name"] for c in info["columns"]]
        start = next((n for n in names if n.endswith("rec_start_date")), None)
        end = next((n for n in names if n.endswith("rec_end_date")), None)
        ids = [c for c in info["columns"] if c["name"].endswith("_id") and c["type"] == "VARCHAR"
               and c["distinct"] < info["rows"]]
        if not (start and end and ids):
            continue
        business_id = min(ids, key=lambda c: names.index(c["name"]))["name"]
        entities, one_open = con.execute(
            f"SELECT count(*), sum(CASE WHEN open_rows = 1 THEN 1 ELSE 0 END) FROM (SELECT {business_id}, "
            f"sum(CASE WHEN {end} IS NULL THEN 1 ELSE 0 END) AS open_rows FROM {table} GROUP BY 1)").fetchone()
        out[table] = {"id": business_id, "start": start, "end": end, "rows": info["rows"], "entities": entities,
                      "current_rule_holds": entities == one_open}  # exactly one version of each has no end date
    return out


def _is_number(column: dict) -> bool:
    return column["type"] in INTEGER or column["type"] == "DOUBLE" or column["type"].startswith("DECIMAL")


def find_arithmetic(con, tables: dict, keys: dict, relationships: list, min_rows: int = 1000, sample: int = 3000) -> dict:
    """table -> arithmetic that holds between its number columns: a = b, a = b * c, a = b + c.

    A fact is kept only if it holds on EVERY row where its columns are filled, and at least `min_rows` such
    rows exist. "Equal" and "sum" are tested exactly; a product is allowed half a cent, because a price times a
    rate is stored rounded. Columns of the row key and columns that point at another table are not measures
    and are left out, and so is a column with one or two distinct values (a constant makes everything "add
    up"). Candidates are first tried on a sample of rows; the few that survive are then checked on the whole
    table. A difference or a ratio needs no test of its own: a = b - c is b = a + c.

    Two faults of the first version, found by a reviewer of the finished work, in no log. It left out every
    column of EVERY candidate row key, and in a table with a two-column key many pairs of columns happen to
    be unique: cs_net_paid_inc_ship_tax was dropped that way and five true sums were never tested. And it
    allowed half a cent on every test, so two unrelated columns of very small numbers counted as equal."""
    linked = {(r["table"], c) for r in relationships
              for c in ([r["column"]] if isinstance(r["column"], str) else r["column"])}
    out = {}
    for table, info in tables.items():
        row_key = set((keys.get(table) or [[]])[0])  # the key in use, not every set of columns that is unique
        columns = [c["name"] for c in info["columns"] if _is_number(c) and c["distinct"] > 2
                   and c["name"] not in row_key and (table, c["name"]) not in linked]
        if info["rows"] < min_rows or len(columns) < 2:
            continue

        def holding(candidates: list, source: str, needed: int) -> list:
            """Those candidates (left, op, right columns) that hold on every filled row of `source`."""
            kept = []
            for start in range(0, len(candidates), 300):
                part, tests = candidates[start:start + 300], []
                for left, op, right, *_ in part:
                    value = right[0] if op == "=" else f"({right[0]} {op} {right[1]})"
                    filled = " AND ".join(f"{c} IS NOT NULL" for c in [left] + right)
                    holds = f"abs({left} - {value}) <= 0.005" if op == "*" else f"{left} = {value}"
                    tests += [f"count(*) FILTER (WHERE {filled})", f"count(*) FILTER (WHERE {holds})"]
                try:
                    counts = con.execute(f"SELECT {', '.join(tests)} FROM {source}").fetchone()
                except Exception:  # one test of the 300 could not be computed (a product too large for its
                    if len(part) == 1:  # type): try them one by one and leave that one out
                        continue
                    kept += [k for c in part for k in holding([c], source, needed)]
                    continue
                kept += [tuple(c[:3]) + (counts[2 * i],) for i, c in enumerate(part)
                         if counts[2 * i] >= needed and counts[2 * i] == counts[2 * i + 1]]
            return kept

        sampled = f"(SELECT {', '.join(columns)} FROM {table} USING SAMPLE reservoir({sample} ROWS) REPEATABLE (7))"
        pairs = list(itertools.combinations(columns, 2))
        same = holding(holding([(a, "=", [b]) for a, b in pairs], sampled, 100), table, min_rows)
        twins = {left for left, _, _, _ in same}  # a column equal to an earlier one adds nothing to the search
        rest = [c for c in columns if c not in twins]
        candidates = [(a, op, [b, c]) for b, c in itertools.combinations(rest, 2) for a in rest if a not in (b, c)
                      for op in ("*", "+")]
        found = same + holding(holding(candidates, sampled, 100), table, min_rows)
        if found:
            order = {name: n for n, name in enumerate(columns)}
            out[table] = [{"left": left, "op": op, "right": right, "rows": rows}
                          for left, op, right, rows in sorted(found, key=lambda f: (order[f[0]], f[1], f[2]))]
    return out


def profile(con, tables: dict) -> dict:
    keys = find_keys(con, tables)
    relationships = find_relationships(con, tables, keys)
    return {"keys": keys, "relationships": relationships, "history": find_history_tables(con, tables, keys),
            "arithmetic": find_arithmetic(con, tables, keys, relationships)}


def grade(found: dict) -> dict:
    """Compare what profiling found with what the benchmark kit declares (context/declared_keys.json)."""
    declared = json.loads(DECLARED.read_text(encoding="utf-8"))
    want_keys = {t: sorted(k) for t, k in declared["primary_keys"].items()}
    got_keys = {t: sorted(k[0]) if k else [] for t, k in found["keys"].items()}
    want = {(r[0], r[1]): (r[2], r[3]) for r in declared["foreign_keys"]}
    got = {(r["table"], r["column"]): (r["parent"], r["key"]) for r in found["relationships"]
           if isinstance(r["column"], str)}
    return {"keys_declared": len(want_keys), "keys_found_equal": sum(got_keys.get(t) == k for t, k in want_keys.items()),
            "keys_wrong": sorted(t for t, k in want_keys.items() if got_keys.get(t) != k),
            "relationships_declared": len(want), "declared_and_found": sum(got.get(c) == p for c, p in want.items()),
            "declared_but_missed": sorted(f"{t}.{c}" for (t, c), p in want.items() if got.get((t, c)) != p),
            "found_but_not_declared": sorted(f"{t}.{c} -> {p[0]}.{p[1]}" for (t, c), p in got.items() if (t, c) not in want),
            "composite_found": [f"{r['table']}{r['column']} -> {r['parent']}{r['key']}" for r in found["relationships"]
                                if not isinstance(r["column"], str)]}


def _connect():
    import duckdb
    con = duckdb.connect()
    for file in sorted(config.LAKE.glob("*.parquet")):
        con.execute(f"CREATE VIEW {file.stem} AS SELECT * FROM read_parquet('{file.as_posix()}')")
    return con


if __name__ == "__main__":
    catalog = json.loads(config.CATALOG.read_text(encoding="utf-8"))
    result = profile(_connect(), catalog["tables"])
    for table, found_keys in result["keys"].items():
        print(f"key  {table}: {found_keys[:3]}")
    print(len(result["relationships"]), "relationships found")
    for table, h in result["history"].items():
        print(f"history  {table}: {h}")
    print(json.dumps(grade(result), indent=1))
