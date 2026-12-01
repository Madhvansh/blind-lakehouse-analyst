"""Recomputes every number quoted in the README and the design document from the run logs.

    python -m analysis.report          writes RESULTS.md

Nothing here is typed by hand: each section is a saved SQL query over the logs (analysis/NN_*.sql, run by
DataFusion, the same engine the agent queries) or a small script, followed by its output.
"""
import contextlib
import io
import sys

from agent import config, runlog

from . import data_facts, egress, guessed_values, plans_before_lookup, tables

FREE_KEY = ["phase1", "phase1_4keys", "phase1_one_worker", "fix_rate_limit", "final"]
PHASE1 = ["phase1", "phase1_4keys"]
BASE, PLAN, GUARD = (["base_r1", "base_r2", "base_r3"], ["plan_r1", "plan_r2", "plan_r3"],
                     ["final_r1", "final_r2", "final_r3"])
LOOP, SHOWN = ["loop_r1", "loop_r2", "loop_r3"], ["values_shown_r1", "values_shown_r2", "values_shown_r3"]
SMALL = ["small_model_r1", "small_model_r2", "small_model_r3"]

SECTIONS = [
    ("0. Facts about the data that shaped the design", "script", data_facts.main, ["phase1"]),
    ("1. Free-tier batches of 36 questions. phase1 = one key, 4 workers. phase1_4keys = four keys, 2 workers. "
     "phase1_one_worker = the control: Phase 1 code, one key, 1 worker. fix_rate_limit and final = one key, 4 workers",
     "sql", "08_batches_side_by_side.sql", FREE_KEY),
    ("1b. How each failed run failed", "sql", "13_how_runs_failed.sql", FREE_KEY),
    ("1c. The code version each run recorded", "sql", "14_code_stamp.sql", ["phase1", "final"]),
    ("2. Where the time of those batches went", "sql", "02_where_time_goes.sql", FREE_KEY),
    ("2b. Wall-clock time of the one-key batches against what the provider's limit alone needs",
     "sql", "12_wall_clock.sql", ["phase1", "phase1_one_worker", "fix_rate_limit", "final"]),
    ("2c. One failed Phase 1 run, line by line", "sql", "15_one_failed_run_line_by_line.sql", ["phase1"]),
    ("3. Bug 1, hypothesis 1 (killed): the retry ignores the provider's wait hint",
     "sql", "06_rate_limit_hint_was_obeyed.sql", ["phase1"]),
    ("4. Bug 1, hypothesis 3 (confirmed): parallel runs spend the refill a waiting run needs",
     "sql", "07_siblings_spent_the_refill.sql", PHASE1),
    ("5. Bug 2 evidence: what Phase 1 plans named before any column was looked up",
     "script", plans_before_lookup.main, PHASE1),
    ("6. Feature evidence: Phase 1 answers that used a text value the data does not hold",
     "script", guessed_values.main, PHASE1),
    ("7. The same check after the plan fix and before the guard", "script", guessed_values.main, PLAN),
    ("8. Versions compared, three runs of 36 questions each, same model on the paid route",
     "sql", "10_versions_compared.sql", BASE + PLAN + GUARD + LOOP + SHOWN + SMALL),
    ("9. Question by question: what each change fixed and what it broke",
     "sql", "09_question_by_question.sql", BASE + PLAN + GUARD),
    ("10. Final agent by kind of question (three runs)", "sql", "11_by_question_set.sql", GUARD),
    ("11. Tokens by step, Phase 1 and final", "sql", "03_tokens_by_step.sql", ["phase1", "final"]),
    ("12. What the model was sent, by origin, Phase 1 and final", "sql", "04_what_was_sent.sql", ["phase1", "final"]),
    ("13. Privacy scan of every request the shipped agent sent",
     "scan", None, PHASE1 + ["phase1_one_worker", "fix_rate_limit", "final"] + BASE + PLAN + GUARD),
    ("14. The scan on the experiment that sends stored values on purpose (it must find them)", "scan", None, SHOWN[:1]),
]


def run_section(kind, what, batches) -> str:
    batches = [b for b in batches if (config.RUNS / b).exists()]
    if not batches:
        return "(batch not present)"
    if kind == "sql":
        sql = (config.ROOT / "analysis" / what).read_text(encoding="utf-8")
        return f"-- analysis/{what} over {', '.join(batches)}\n" + tables.show(tables.load(batches), sql)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        if kind == "script":
            what(batches)
        else:
            found = egress.scan(batches)
            kinds = {}
            for _, k, _ in found:
                kinds[k] = kinds.get(k, 0) + 1
            requests = sum(1 for b in batches for p in (config.RUNS / b).glob("*-q*.jsonl")
                           for e in runlog.read(p) if e["kind"] == "model_call")
            print(f"python -m analysis.egress {' '.join(batches)}")
            print(f"{requests} model requests scanned")
            print("CLEAN: no row or result value was sent" if not found else f"{len(found)} findings: {kinds}")
    return out.getvalue().rstrip()


def main() -> None:
    parts = ["# Results\n", "Written by `python -m analysis.report`. Every number comes from the run logs in `runs/`.\n"]
    for title, kind, what, batches in SECTIONS:
        parts.append(f"## {title}\n\n```\n{run_section(kind, what, batches)}\n```\n")
    (config.ROOT / "RESULTS.md").write_text("\n".join(parts), encoding="utf-8", newline="\n")
    print("wrote RESULTS.md")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
