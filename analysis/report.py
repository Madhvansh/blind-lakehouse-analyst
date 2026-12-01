"""Recomputes every number quoted in the README and the design document from the run logs.

    python -m analysis.report          writes RESULTS.md

Nothing here is typed by hand: each section is a saved SQL query over the logs (analysis/NN_*.sql, run by
DataFusion, the same engine the agent queries) or a small script, followed by its output.
"""
import contextlib
import io
import sys

from agent import config, runlog

from . import data_facts, egress, guessed_values, plans_before_lookup, round2, tables

FREE_KEY = ["phase1", "phase1_4keys", "phase1_one_worker", "fix_rate_limit", "final"]
PHASE1 = ["phase1", "phase1_4keys"]
BASE, PLAN, GUARD = (["base_r1", "base_r2", "base_r3"], ["plan_r1", "plan_r2", "plan_r3"],
                     ["final_r1", "final_r2", "final_r3"])
LOOP, SHOWN = ["loop_r1", "loop_r2", "loop_r3"], ["values_shown_r1", "values_shown_r2", "values_shown_r3"]
SMALL = ["small_model_r1", "small_model_r2", "small_model_r3"]


def _three(name: str) -> list:
    return [f"{name}_r{i}" for i in (1, 2, 3)]


S2_PHASE1, S2_ROUND1, S2_ROUND2, S2_OFF = _three("set2_phase1"), _three("set2_final"), _three("set2_round2"), _three("set2_ctxoff")
S2_STEPS = _three("set2_errfix") + _three("set2_guardfix") + ["set2_context_r1"]
WRITER2 = {"phase 1": _three("writer2_phase1"), "round 1": _three("writer2_final"),
           "layer off": _three("writer2_ctxoff"), "shipped": _three("writer2_round2")}
S1_ROUND2 = _three("set1_round2")
TWIN_OFF, TWIN_ON = _three("set2_twin_ctxoff"), _three("set2_twin_ctxon")
SEALED_PHASE1, SEALED_ROUND1 = _three("sealed_phase1"), _three("sealed_final")
SEALED_OFF, SEALED_ROUND2 = _three("sealed_ctxoff"), _three("sealed_round2")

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
    # ---- The second round of Phase 2 (2 Dec). Questions: evals/set2.jsonl (development), evals/sealed.jsonl.
    ("15. Second question set, 40 questions written without sight of the agent: every version",
     "sql", "20_set2_versions.sql", S2_PHASE1 + S2_ROUND1 + S2_STEPS + S2_ROUND2 + S2_OFF),
    ("16. Second question set, question by question", "sql", "21_set2_question_by_question.sql",
     S2_PHASE1 + S2_ROUND1 + S2_ROUND2 + S2_OFF),
    ("17. The misses I read and named (analysis/failure_labels.csv)", "script", round2.labels, GUARD[:1]),
    ("18. The bug, one run line by line: my guard turned a right query into a wrong answer",
     "script", lambda b: round2.trail([b[0], "s35"]), S2_ROUND1[:1]),
    ("18b. The same question after the fix", "script", lambda b: round2.trail([b[0], "s35"]), S2_ROUND2[:1]),
    ("19. A second fault: what the engine said and what the model was sent, before and after the fix",
     "script", round2.hidden, S2_ROUND1[:1] + S2_ROUND2[:1]),
    ("20. What setup built: the context layer", "script", round2.context, S2_ROUND2[:1]),
    ("21. The notes to the user, tried on the answers of every version before the context layer",
     "script", round2.warnings, S2_PHASE1 + S2_ROUND1 + S2_STEPS[:6]),
    ("21b. The same notes on the shipped agent's answers", "script", round2.warnings, S2_ROUND2),
    ("22. The first 36 questions again: round 1 final and the shipped agent", "sql", "22_set1_round2.sql",
     GUARD + S1_ROUND2),
    ("23. Agents checking each other: a vote over three answers to the same question", "script", round2.vote, S2_ROUND2),
    ("24. The renamed twin: same rows and questions, no name the benchmark uses", "sql", "23_twin.sql",
     S2_OFF + TWIN_OFF + S2_ROUND2 + TWIN_ON),
    ("25. Privacy scan of every request the shipped agent sent in the second round",
     "scan", None, S2_ROUND2 + S1_ROUND2 + SEALED_ROUND2),
    ("26. The sealed set: 30 questions, run only after the shipped code was tagged", "sql", "24_sealed.sql",
     SEALED_PHASE1 + SEALED_ROUND1 + SEALED_OFF + SEALED_ROUND2),
    ("27. A fault in my own tooling: two batches in one folder broke the spend ledger. These three batches were "
     "the first attempt at the sealed set", "script", round2.ledger,
     ["ledger_fault_r1", "ledger_fault_r2", "ledger_fault_r3"]),
    ("28. Sealed set, question by question: on how many of the 30 questions one version beats another",
     "sql", "25_sealed_paired.sql", SEALED_PHASE1 + SEALED_ROUND1 + SEALED_OFF + SEALED_ROUND2),
    ("29. The notes to the user on answers they were not built from: the earlier versions on the sealed set",
     "script", round2.warnings, SEALED_PHASE1 + SEALED_ROUND1),
    ("30. The code version each batch of the second round recorded", "script", round2.codes,
     S2_ROUND2 + S2_OFF + S1_ROUND2 + SEALED_ROUND2 + SEALED_OFF + TWIN_OFF + TWIN_ON
     + ["ledger_fault_r1", "ledger_fault_r2", "ledger_fault_r3"]),
    ("31. Every measured run of the shipped agent replayed with today's code (recorded model replies, real queries)",
     "script", round2.replayed, SEALED_ROUND2 + S2_ROUND2 + S1_ROUND2),
    ("32. A third question set by a second writer (24 questions, a different assistant model, no sight of the "
     "agent or of the other sets): runs that reached the outcome", "script", round2.second_writer,
     sum(WRITER2.values(), [])),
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
            requests = sum(1 for b in batches for p in (config.RUNS / b).glob("*.jsonl") if p.name != "results.jsonl"
                           for e in runlog.read(p) if e["kind"] == "model_call")
            print(f"python -m analysis.egress {' '.join(batches)}")
            print(f"{requests} model requests scanned")
            print("CLEAN: no row, stored value or result value was sent" if not found else f"{len(found)} findings: {kinds}")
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
