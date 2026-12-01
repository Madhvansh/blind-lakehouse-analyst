"""The log evidence for the text-value guard.    python -m analysis.guessed_values phase1 phase1_4keys

For every run that ended with an answer, take the logged SQL and check locally whether each text value it
compares a column with exists in that column. Prints one line per run that used a value the data does not
hold, with what the run answered and how it was scored.
"""
import json
import sys

from agent import config, literals, runlog
from agent.engine import Sandbox
from agent.lake import Catalog


def main(batches: list) -> None:
    catalog, sandbox = Catalog(), Sandbox()
    answered = with_guess = 0
    by_verdict = {}
    for batch in batches:
        folder = config.RUNS / batch
        scored = {}
        if (folder / "results.jsonl").exists():
            scored = {r["log"]: r for r in map(json.loads, (folder / "results.jsonl").read_text().splitlines())}
        for path in sorted(folder.glob("*.jsonl")):
            if path.name == "results.jsonl":
                continue
            final = next((e for e in runlog.read(path) if e["kind"] == "final"), {})
            if final.get("outcome") != "answered":
                continue
            answered += 1
            absent = []
            for table, column, value in literals.text_comparisons(final["sql"], catalog):
                quoted = value.replace("'", "''")
                if sandbox.run(f"SELECT 1 FROM {table} WHERE {column} = '{quoted}' LIMIT 1").get("row_count") == 0:
                    absent.append(f"{column} = '{value}'")
            if absent:
                with_guess += 1
                verdict = scored.get(path.name, {}).get("verdict", "?")
                by_verdict[verdict] = by_verdict.get(verdict, 0) + 1
                first_line = final["answer"].splitlines()[0][:60]
                print(f"{batch} {scored.get(path.name, {}).get('id', '?')}  {verdict:8s} answered: {first_line!r}")
                print("      not in the data: " + "; ".join(absent))
    sandbox.close()
    print(f"\n{answered} answered runs in {batches}; {with_guess} used a text value the data does not hold: {by_verdict}")


if __name__ == "__main__":
    main(sys.argv[1:])
