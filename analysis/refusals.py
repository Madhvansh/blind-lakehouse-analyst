"""Where the agent says "cannot answer" on a question it can answer, version by version.

    python -m analysis.refusals

A needless refusal is "the lakehouse cannot answer" on a question that has an answer. Step 1 picks tables
and has seen no column, so a refusal made there is made without looking. A right refusal is "cannot answer"
on a question that has no answer. This reads the saved batches in runs/ only and calls no model.
"""
from .round2 import _runs

BEFORE, LAYER, FIXED = "before the context layer", "round 2: the context layer", "this code: the layer and the fix"
VERSIONS = [  # (question set, version, batch family)
    ("first 36", BEFORE, "final"),
    ("first 36", LAYER, "set1_round2"),
    ("first 36", FIXED, "set1_final3"),
    ("the 40", BEFORE, "set2_final"),
    ("the 40", BEFORE, "set2_ctxoff"),
    ("the 40", LAYER, "set2_round2"),
    ("the 40", FIXED, "set2_final3"),
    ("held back 30", BEFORE, "sealed_final"),
    ("held back 30", BEFORE, "sealed_ctxoff"),
    ("held back 30", LAYER, "sealed_round2"),
    ("held back 30", FIXED, "sealed_final3"),
    ("second writer 24", BEFORE, "writer2_final"),
    ("second writer 24", BEFORE, "writer2_ctxoff"),
    ("second writer 24", LAYER, "writer2_round2"),
    ("second writer 24", FIXED, "writer2_final3"),
]


def main() -> None:
    print(f"{'questions':17s} {'version':34s} runs  needless refusals  of them at step 1  right refusals")
    totals = {name: [0, 0, 0, 0] for name in (BEFORE, LAYER, FIXED)}
    for questions, version, family in VERSIONS:
        runs = needless = at_step_1 = right = 0
        for batch in (f"{family}_r{n}" for n in (1, 2, 3)):
            for result, events in _runs(batch):
                runs += 1
                right += result["verdict"] == "correct_refusal"
                if result["verdict"] == "needless_refusal":
                    needless += 1
                    at_step_1 += not any(e["kind"] == "model_call" and e["step"] == "write_sql" for e in events)
        print(f"{questions:17s} {version:34s} {runs:4d}  {needless:17d}  {at_step_1:17d}  {right:14d}")
        for i, n in enumerate((runs, needless, at_step_1, right)):
            totals[version][i] += n
    print()
    for name, (runs, needless, at_step_1, right) in totals.items():
        print(f"{name}: {needless} needless refusals in {runs} runs, {at_step_1} of them at step 1; "
              f"{right} right refusals")


if __name__ == "__main__":
    main()
