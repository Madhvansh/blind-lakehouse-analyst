"""Builds the lakehouse (TPC-DS as Parquet) and its catalog. Run once: `python -m agent setup`.

The catalog holds what the model is allowed to see: table names, column names, types and counts.
It holds no cell value.
"""
import hashlib
import json
import os

from . import config


def build(scale: float = config.SCALE) -> dict:
    import duckdb  # used only here, to generate the benchmark data

    config.LAKE.mkdir(exist_ok=True)
    con = duckdb.connect()
    con.execute("INSTALL tpcds; LOAD tpcds;")
    con.execute(f"CALL dsdgen(sf={scale})")
    catalog = {"scale": scale, "tables": {}}
    digest = hashlib.sha256()
    for (table,) in sorted(con.execute("SHOW TABLES").fetchall()):
        tmp = config.LAKE / f"{table}.parquet.tmp"
        con.execute(f"COPY (SELECT * FROM {table}) TO '{tmp.as_posix()}' (FORMAT parquet)")
        os.replace(tmp, config.LAKE / f"{table}.parquet")  # a half-written file is never visible
        rows = con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
        columns = []
        for name, col_type, *_ in con.execute(f"DESCRIBE {table}").fetchall():
            empty, distinct = con.execute(
                f'SELECT count(*) - count("{name}"), count(DISTINCT "{name}") FROM {table}'
            ).fetchone()
            columns.append({"name": name, "type": col_type,
                            "empty_share": round(empty / rows, 4) if rows else 0.0, "distinct": distinct})
        row_hash = con.execute(f"SELECT coalesce(bit_xor(hash({table})), 0) FROM {table}").fetchone()[0]
        digest.update(f"{table}:{rows}:{row_hash};".encode())
        catalog["tables"][table] = {"rows": rows, "columns": columns}
    catalog["snapshot"] = f"tpcds-sf{scale}-{digest.hexdigest()[:12]}"
    config.CATALOG.write_text(json.dumps(catalog, indent=1), encoding="utf-8")
    from . import context  # the context layer is built from the same data, right after the catalog
    catalog["context"] = context.summary(context.build(con, catalog["tables"]))
    return catalog


class Catalog:
    """Read-only view of catalog.json, and the two texts that are sent to the model."""

    def __init__(self, path=config.CATALOG):
        data = json.loads(path.read_text(encoding="utf-8"))
        self.snapshot = data["snapshot"]
        self.tables = data["tables"]

    def names(self) -> set:
        """Every table and column name. These are the only lakehouse words the model may be sent."""
        out = set(self.tables)
        for table in self.tables.values():
            out.update(c["name"] for c in table["columns"])
        return out

    def table_list(self) -> str:
        return "\n".join(f"{name}: {t['rows']:,} rows, {len(t['columns'])} columns"
                         for name, t in sorted(self.tables.items()))

    def column_index(self) -> str:
        """Every column name of every table, names only. Step 1 is shown this before a refusal is accepted."""
        return "\n".join(f"{name}: " + ", ".join(c["name"] for c in t["columns"])
                         for name, t in sorted(self.tables.items()))

    def cards(self, tables: list) -> str:
        """Column cards for the chosen tables: name, type, share of empty values, number of distinct values."""
        blocks = []
        for name in tables:
            t = self.tables[name]
            lines = [f"{name} ({t['rows']:,} rows)"]
            for c in t["columns"]:
                lines.append(f"  {c['name']} {c['type']}, empty {c['empty_share']:.1%}, {c['distinct']:,} distinct")
            blocks.append("\n".join(lines))
        return "\n\n".join(blocks)
