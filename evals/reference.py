"""Builds evals/reference.json: the accepted answers for every question, computed by DuckDB.

The agent runs on DataFusion. The reference answers come from a different engine on purpose, and they are
committed before the agent is first run on these questions.   python -m evals.reference
"""
import json
from pathlib import Path

import duckdb

from agent import config
from agent.engine import canon

HERE = Path(__file__).resolve().parent


def build() -> dict:
    con = duckdb.connect()
    for file in sorted(config.LAKE.glob("*.parquet")):
        con.execute(f"CREATE VIEW {file.stem} AS SELECT * FROM read_parquet('{file.as_posix()}')")
    reference = {}
    for line in (HERE / "questions.jsonl").read_text(encoding="utf-8").splitlines():
        question = json.loads(line)
        accepted = []
        for sql in question["reference_sql"]:
            cursor = con.execute(sql)
            columns = [d[0] for d in cursor.description]
            accepted.append({"columns": columns, "rows": [[canon(v) for v in row] for row in cursor.fetchall()]})
        reference[question["id"]] = accepted
    (HERE / "reference.json").write_text(json.dumps(reference, indent=1), encoding="utf-8")
    return reference


if __name__ == "__main__":
    built = build()
    print(f"{len(built)} questions, {sum(len(v) for v in built.values())} accepted answers written to reference.json")
