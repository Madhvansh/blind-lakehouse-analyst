"""The log evidence for bug 2: what did the plan name before any column had been looked up?

    python -m analysis.plans_before_lookup phase1 phase1_4keys

In Phase 1 the plan was written from the table list alone. This reads every plan event of answerable
questions and counts (a) column names that really exist, which the model can only have known from its
training data, because no column had been sent yet, and (b) names that look like columns but do not exist.
It also reports table picking: in how many plans every table of the reference query was picked.
"""
import json
import re
import sys

from agent import config, runlog
from agent.lake import Catalog


def main(batches: list) -> None:
    catalog = Catalog()
    columns = {c["name"] for info in catalog.tables.values() for c in info["columns"]}
    questions = {q["id"]: q for q in map(json.loads, (config.ROOT / "evals" / "questions.jsonl")
                                         .read_text(encoding="utf-8").splitlines())}
    plans = all_tables = citing = cited = invented = 0
    examples = set()
    for batch in batches:
        for path in sorted((config.RUNS / batch).glob("*-q*.jsonl")):
            question = questions[path.stem[-3:]]
            events = runlog.read(path)
            plan = next((e for e in events if e["kind"] == "plan"), None)
            lookup = next((e["seq"] for e in events if e["kind"] == "tool_call" and e["tool"] == "catalog_lookup"), None)
            if question["expect"] != "answer" or not plan or not plan["answerable"] or (lookup and plan["seq"] > lookup):
                continue  # only plans written before the lookup are the subject here
            plans += 1
            needed = {t for sql in question["reference_sql"] for t in catalog.tables if re.search(rf"\b{t}\b", sql)}
            all_tables += needed <= set(plan["tables"])
            named = set(re.findall(r"[a-z]+_[a-z_0-9]+", plan.get("approach") or ""))
            real = named & columns
            fake = {n for n in named if n not in columns and n not in catalog.tables}
            citing += bool(real)
            cited += len(real)
            invented += len(fake)
            examples |= {f"{path.stem[-3:]}:{n}" for n in fake}
    print(f"plans written before any column lookup: {plans}")
    print(f"  every table of the reference query was picked: {all_tables} of {plans}")
    print(f"  plans that name real columns they were never sent: {citing} of {plans} ({cited} column names)")
    print(f"  names in plans that do not exist in the lakehouse: {invented}, for example "
          + ", ".join(sorted(examples)[:8]))


if __name__ == "__main__":
    main(sys.argv[1:])
