"""Experiments that are NOT the shipped agent. Each one breaks a design rule on purpose to measure its price.

ValuesShown: the price of the privacy rule. The shipped agent never sends the model a stored value.
Here the column cards also list the stored values of every small text column (20 distinct values or
fewer), so the model can read 'M' and '4 yr Degree' instead of guessing them.
    python -m evals.run --name values_shown --show-values --provider openrouter
The privacy scan must fail on that batch. That is the second purpose: a real batch on which the scan is
expected to find leaks.
"""
import duckdb

from agent import config
from agent.lake import Catalog


class ValuesShown(Catalog):
    def __init__(self, limit: int = 20):
        super().__init__()
        con, self.values = duckdb.connect(), {}
        for table, info in self.tables.items():
            path = (config.LAKE / f"{table}.parquet").as_posix()
            for column in info["columns"]:
                if column["type"] == "VARCHAR" and 0 < column["distinct"] <= limit:
                    rows = con.execute(f'SELECT DISTINCT "{column["name"]}" FROM read_parquet(\'{path}\') '
                                       f'WHERE "{column["name"]}" IS NOT NULL ORDER BY 1').fetchall()
                    self.values[(table, column["name"])] = [r[0] for r in rows]

    def cards(self, tables: list) -> str:
        blocks = []
        for name in tables:
            lines = [f"{name} ({self.tables[name]['rows']:,} rows)"]
            for c in self.tables[name]["columns"]:
                line = f"  {c['name']} {c['type']}, empty {c['empty_share']:.1%}, {c['distinct']:,} distinct"
                if (name, c["name"]) in self.values:
                    line += ", values: " + ", ".join(repr(v) for v in self.values[(name, c["name"])])
                lines.append(line)
            blocks.append("\n".join(lines))
        return "\n\n".join(blocks)
