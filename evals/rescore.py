"""Scores the saved answers of finished batches again with today's scorer. Runs no model and no query.

    python -m evals.rescore                 every batch under runs/
    python -m evals.rescore final_r1 ...    only these

Why it exists: the scorer changed once after the first batches (it now accepts a number the agent cut off
after 6 decimals, see score.py). A comparison between versions is only fair if every version was scored by
the same rule, so every batch is scored again from its logs and the verdicts that changed are listed.
"""
import json
import sys

from agent import config, runlog

from . import score
from .run import HERE


def questions_and_references() -> tuple:
    questions, reference = {}, {}
    for name in ("questions", "set2", "sealed", "writer2"):
        file = HERE / f"{name}.jsonl"
        if file.exists():
            questions.update({q["id"]: q for q in map(json.loads, file.read_text(encoding="utf-8").splitlines())})
            ref = HERE / ("reference.json" if name == "questions" else f"reference_{name}.json")
            reference.update(json.loads(ref.read_text(encoding="utf-8")))
    return questions, reference


def main(batches: list) -> list:
    questions, reference = questions_and_references()
    changed = []
    for batch in batches or sorted(p.name for p in config.RUNS.iterdir() if (p / "results.jsonl").exists()):
        file = config.RUNS / batch / "results.jsonl"
        results = [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines()]
        for r in results:
            q = questions[r["id"]]
            final = next(e for e in runlog.read(config.RUNS / batch / r["log"]) if e["kind"] == "final")
            answer = {"columns": final.get("columns", []), "rows": final.get("rows", [])}
            verdict = score.verdict(q["expect"], final["outcome"], answer, reference[r["id"]], q["ordered"])
            if verdict != r["verdict"]:
                changed.append((batch, r["id"], r["verdict"], verdict))
                r["verdict"] = verdict
        file.write_text("\n".join(json.dumps(r) for r in results) + "\n", encoding="utf-8")
    return changed


if __name__ == "__main__":
    for batch, qid, old, new in main(sys.argv[1:]):
        print(f"{batch} {qid}: {old} -> {new}")
    print("done")
