"""Which words are stored values of the lakehouse, and does a text contain one?

Used in two places, with the same rule in both:
  - `python -m agent setup` refuses to build the context layer if a reviewed sentence contains a stored value
  - `python -m analysis.egress` searches every request that was sent to the model for a stored value
The rule: a text cell value of 3 or more characters with at least one letter, found as a whole word, exact
case, and not itself a table or column name. Shorter values ("M", "Y") match everything and are not checked.
"""
from . import config


def lake_text_values(names: set) -> set:
    import duckdb  # local data only; never called while a model request is being built
    con, values = duckdb.connect(), set()
    lowered = {n.lower() for n in names}
    for file in sorted(config.LAKE.glob("*.parquet")):
        columns = con.execute(f"DESCRIBE SELECT * FROM read_parquet('{file.as_posix()}')").fetchall()
        for name, col_type, *_ in columns:
            if col_type == "VARCHAR":
                found = con.execute(f'SELECT DISTINCT "{name}" FROM read_parquet(\'{file.as_posix()}\')').fetchall()
                values.update(v.strip() for (v,) in found if v and len(v.strip()) >= 3)
    return {v for v in values if v.lower() not in lowered and any(ch.isalpha() for ch in v)}


def whole_word_hits(text: str, values) -> list:
    hits = []
    for value in values:
        start = text.find(value)
        while start != -1:
            before = text[start - 1] if start else " "
            after = text[start + len(value)] if start + len(value) < len(text) else " "
            if not (before.isalnum() or before == "_") and not (after.isalnum() or after == "_"):
                hits.append(value)
                break
            start = text.find(value, start + 1)
    return hits
