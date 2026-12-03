"""Found after this code was measured: where the agent says "cannot answer" on a question it can answer.

    python -m analysis.refusals

A needless refusal is "the lakehouse cannot answer" on a question that has an answer. Step 1 picks tables
and has seen no column, so a refusal made there is made without looking. This reads the saved batches in
runs/ only; it calls no model and is not part of RESULTS.md.
"""
from .round2 import _runs

VERSIONS = [  # (question set, version, batch family)
    ("first 36", "round 1 final, no context layer", "final"),
    ("first 36", "this code", "set1_round2"),
    ("the 40", "round 1 final, no context layer", "set2_final"),
    ("the 40", "this code, context layer off", "set2_ctxoff"),
    ("the 40", "this code", "set2_round2"),
    ("held back 30", "round 1 final, no context layer", "sealed_final"),
    ("held back 30", "this code, context layer off", "sealed_ctxoff"),
    ("held back 30", "this code", "sealed_round2"),
    ("second writer 24", "round 1 final, no context layer", "writer2_final"),
    ("second writer 24", "this code, context layer off", "writer2_ctxoff"),
    ("second writer 24", "this code", "writer2_round2"),
]


def main() -> None:
    print(f"{'questions':17s} {'version':32s} runs  needless refusals  of them at step 1  right refusals")
    totals = {"with the context layer": [0, 0], "without it": [0, 0]}
    for questions, version, family in VERSIONS:
        runs = needless = at_step_1 = right = 0
        for batch in (f"{family}_r{n}" for n in (1, 2, 3)):
            for result, events in _runs(batch):
                runs += 1
                right += result["verdict"] == "correct_refusal"
                if result["verdict"] == "needless_refusal":
                    needless += 1
                    at_step_1 += not any(e["kind"] == "model_call" and e["step"] == "write_sql" for e in events)
        print(f"{questions:17s} {version:32s} {runs:4d}  {needless:17d}  {at_step_1:17d}  {right:14d}")
        total = totals["with the context layer" if version == "this code" else "without it"]
        total[0] += needless
        total[1] += at_step_1
    for name, (needless, at_step_1) in totals.items():
        print(f"{name}: {needless} needless refusals, {at_step_1} of them at step 1")


if __name__ == "__main__":
    main()
