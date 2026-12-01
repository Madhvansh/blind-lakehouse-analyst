"""Do the queries the agent wrote convert to e6data's SQL dialect?    python -m analysis.e6_dialect phase2

Uses e6data's public fork of sqlglot (pip install git+https://github.com/e6data/sqlglot.git), which adds an
"e6" dialect. This is a conversion check with their own open-source parser. It is NOT a claim that the
queries run on the e6data engine: I had no access to one.
"""
import sys

import sqlglot
from sqlglot import exp

from agent import config, runlog


def main(batches: list) -> None:
    if "e6" not in {name.lower() for name in sqlglot.Dialect.classes}:
        sys.exit("this sqlglot has no e6 dialect: install e6data's fork (see the top of this file)")
    total = converted = 0
    problems, unknown = [], {}
    for batch in batches:
        for path in sorted((config.RUNS / batch).glob("*-q*.jsonl")):
            final = next((e for e in runlog.read(path) if e["kind"] == "final"), {})
            if final.get("outcome") != "answered":
                continue
            total += 1
            try:
                tree = sqlglot.parse_one(final["sql"], read="postgres")
                tree.sql(dialect="e6")
                converted += 1
                for call in tree.find_all(exp.Anonymous):  # a function the parser does not know by name
                    unknown[call.name.lower()] = unknown.get(call.name.lower(), 0) + 1
            except Exception as error:
                problems.append(f"{batch}/{path.name}: {type(error).__name__}: {str(error)[:100]}")
    print(f"{converted} of {total} answered queries in {batches} convert to the e6 dialect")
    if unknown:
        print("functions the parser passed through without recognising: " + ", ".join(f"{k} x{v}" for k, v in unknown.items()))
    for line in problems:
        print("  did not convert: " + line)


if __name__ == "__main__":
    main(sys.argv[1:])
