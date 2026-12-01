"""Builds evals/reference.json: the accepted answers for every question, computed by DuckDB.

The agent runs on DataFusion. The reference answers come from a different engine on purpose, and they are
committed before the agent is first run on these questions.
    python -m evals.reference            the first 36 questions
    python -m evals.reference set2       a later set (evals/set2.jsonl -> evals/reference_set2.json)
"""
import json
import sys
from pathlib import Path

import duckdb

from agent import config
from agent.engine import canon

HERE = Path(__file__).resolve().parent


def build(name: str = "questions") -> dict:
    questions_file = HERE / f"{name}.jsonl"
    reference_file = HERE / ("reference.json" if name == "questions" else f"reference_{name}.json")
    con = duckdb.connect()
    for file in sorted(config.LAKE.glob("*.parquet")):
        con.execute(f"CREATE VIEW {file.stem} AS SELECT * FROM read_parquet('{file.as_posix()}')")
    reference = {}
    for line in questions_file.read_text(encoding="utf-8").splitlines():
        question = json.loads(line)
        accepted = []
        for sql in question["reference_sql"]:
            cursor = con.execute(sql)
            columns = [d[0] for d in cursor.description]
            accepted.append({"columns": columns, "rows": [[canon(v) for v in row] for row in cursor.fetchall()]})
        reference[question["id"]] = accepted
    reference_file.write_text(json.dumps(reference, indent=1), encoding="utf-8")
    return reference


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "questions"
    built = build(which)
    print(f"{which}: {len(built)} questions, {sum(len(v) for v in built.values())} accepted answers written")
