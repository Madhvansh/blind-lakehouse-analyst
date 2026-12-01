"""Small reports for the second round, each read straight from the run logs.

    python -m analysis.round2 trail set2_final_r1 s35      one run, line by line: plans, checks, final answer
    python -m analysis.round2 hidden set2_final_r1         engine errors next to what the model was sent
    python -m analysis.round2 warnings set2_round2_r1 ...  how often each note to the user sat on a wrong answer
    python -m analysis.round2 vote set2_round2_r1 r2 r3    what a vote over three answers would have scored
    python -m analysis.round2 labels                       the misses I read and named, counted
    python -m analysis.round2 context                      what setup built and what its checks left out
"""
import collections
import csv
import json
import sys

from agent import config, runlog

LABELS = config.ROOT / "analysis" / "failure_labels.csv"


def _runs(batch: str) -> list:
    results = [json.loads(l) for l in (config.RUNS / batch / "results.jsonl").read_text(encoding="utf-8").splitlines()]
    return [(r, runlog.read(config.RUNS / batch / r["log"])) for r in results]


def trail(batches: list) -> None:
    batch, qid = batches
    result, events = next((r, e) for r, e in _runs(batch) if r["id"] == qid)
    print(f"runs/{batch}/{result['log']}   verdict: {result['verdict']}")
    for line, e in enumerate(events, 1):
        if e["kind"] == "run_start":
            print(f"line {line:2d} question     {e['question']}")
        elif e["kind"] == "plan":
            print(f"line {line:2d} plan         {str(e.get('approach') or e.get('reason'))[:230]}")
        elif e["kind"] == "tool_call" and e["tool"] in ("sql_check", "run_sql") and e["tool"] == "sql_check":
            print(f"line {line:2d} query        {' '.join(e['input']['sql'].split())[:230]}")
        elif e["kind"] == "gate" and not e["passed"]:
            print(f"line {line:2d} check FAILED {e['check']}: {e.get('complaint', '')[:260]}")
        elif e["kind"] == "final":
            print(f"line {line:2d} final        {e['outcome']}: {e['answer'][:300]}")


def hidden(batches: list) -> None:
    """Every engine error of a planned query, and the complaint the model was sent for it on the next line."""
    for batch in batches:
        shown = total = 0
        for result, events in _runs(batch):
            for line, (e, after) in enumerate(zip(events, events[1:]), 1):
                if e["kind"] == "tool_call" and e["tool"] == "sql_check" and not e["ok"] and after["kind"] == "gate":
                    total += 1
                    if "<hidden>" in after.get("complaint", ""):
                        shown += 1
                        print(f"{batch} {result['id']} line {line}  engine said: {' '.join(e['output']['error'].split())[:110]}")
                        print(f"{batch} {result['id']} line {line + 1}  model was sent: {' '.join(after['complaint'].split())[31:141]}")
        print(f"{batch}: {total} queries rejected at planning; the model's copy of the error had words hidden in {shown}")
        failed = [r for r, _ in _runs(batch) if r["verdict"] == "failed"]
        print(f"{batch}: {len(failed)} runs ended 'no query passed the checks': {' '.join(r['id'] for r in failed)}")


def warnings(batches: list) -> None:
    """The notes the answer carries for the user. A note is useful if wrong answers carry it more often."""
    from agent import checks
    from agent.context import attach
    from agent.lake import Catalog
    catalog = attach(Catalog())
    seen = collections.defaultdict(lambda: [0, 0])
    answered = wrong = flagged_wrong = 0
    for batch in batches:
        for result, events in _runs(batch):
            final = next(e for e in events if e["kind"] == "final")
            if final["outcome"] != "answered":
                continue
            # Batches of earlier versions carry no notes: the same review is run on their saved query now.
            found = final["warnings"] if "warnings" in final else checks.review(final["sql"], catalog, catalog.layer)
            kinds = {w["kind"] for w in found}
            kinds |= {"value_no_row_has"} if final.get("absent_values") else set()
            is_wrong = result["verdict"] == "wrong"
            answered, wrong = answered + 1, wrong + is_wrong
            flagged_wrong += is_wrong and bool(kinds - {"rows_left_out"})
            for kind in kinds:
                seen[kind][0] += 1
                seen[kind][1] += is_wrong
    print(f"{answered} answered runs in {batches}, {wrong} of them wrong")
    for kind, (n, bad) in sorted(seen.items()):
        print(f"  {kind:18s} on {n:3d} answers, {bad:2d} of them wrong")
    print(f"  wrong answers that carried a 'check this' or 'no row has' note: {flagged_wrong} of {wrong}")


def vote(batches: list) -> None:
    """Agents checking each other, without a model seeing a result: take three independent answers to the
    same question and keep the result most of them agree on (by fingerprint; no agreement = the first).
    The three runs already exist, so this costs nothing to measure. It would cost three times the tokens to ship."""
    by_question = collections.defaultdict(list)
    for batch in batches:
        for result, events in _runs(batch):
            final = next(e for e in events if e["kind"] == "final")
            by_question[result["id"]].append((final.get("fingerprint") or final["outcome"], result["verdict"]))
    good = lambda v: v in ("correct", "correct_refusal")
    single = sum(good(v) for answers in by_question.values() for _, v in answers)
    voted = 0
    for answers in by_question.values():
        counts = collections.Counter(f for f, _ in answers)
        top, n = counts.most_common(1)[0]
        pick = next(v for f, v in answers if f == top) if n > 1 else answers[0][1]
        voted += good(pick)
    runs = len(batches)
    print(f"{len(by_question)} questions, {runs} runs each ({', '.join(batches)})")
    print(f"  one answer per question:  {single} of {len(by_question) * runs} runs, {single / runs:.1f} of {len(by_question)} on average")
    print(f"  vote over the {runs} answers:  {voted} of {len(by_question)}, for {runs} times the model calls")


def labels(_batches: list) -> None:
    rows = list(csv.DictReader(LABELS.open(encoding="utf-8")))
    for which in sorted({r["runs"] for r in rows}):
        part = [r for r in rows if r["runs"] == which]
        print(f"{which}: {len(part)} misses read")
        for label, n in collections.Counter(r["what_went_wrong"] for r in part).most_common():
            ids = " ".join(r["id"] for r in part if r["what_went_wrong"] == label)
            print(f"  {n:2d}  {label}  ({ids})")


def context(_batches: list) -> None:
    from agent.context import BUILT, summary
    built = json.loads(BUILT.read_text(encoding="utf-8"))
    print(summary(built))
    grade = built["graded_against_declared_keys"]
    print("  row keys profiling got wrong (corrected by a reviewed entry):", ", ".join(grade["keys_wrong"]))
    from agent import profile
    declared = {(r[0], r[1]) for r in json.loads(profile.DECLARED.read_text(encoding="utf-8"))["foreign_keys"]}
    extra = [r for r in built["relationships"]
             if isinstance(r["column"], list) or (r["table"], r["column"]) not in declared]
    print(f"  the {len(extra)} relationships found that the kit does not declare:")
    for r in extra:
        left = " + ".join(r["column"]) if isinstance(r["column"], list) else r["column"]
        right = " + ".join(r["key"]) if isinstance(r["key"], list) else r["key"]
        print(f"    {r['table']}.{left} -> {r['parent']}.{right}")
    print(f"  columns the local code book covers: {len(built['coded'])}")


def ledger(batches: list) -> None:
    """The first attempt at the sealed set. Two batch processes shared one folder and one spend file."""
    for batch in batches:
        logs = [p for p in sorted((config.RUNS / batch).glob("*.jsonl")) if p.name != "results.jsonl"]
        died = [p for p in logs if any(e["kind"] == "error" and "JSONDecodeError" in e["error"] for e in runlog.read(p))]
        first = runlog.read(died[0]) if died else []
        line = next((f"{died[0].name} line {n}: {e['error']}" for n, e in enumerate(first, 1) if e["kind"] == "error"), "")
        print(f"{batch}: {len(logs)} runs, {len(died)} ended on the broken ledger.  {line}")


def codes(batches: list) -> None:
    """Which commit each batch ran on (the first line of every log). '+dirty' = a tracked file was being edited."""
    for batch in batches:
        seen = collections.Counter(runlog.read(p)[0]["code"] for p in (config.RUNS / batch).glob("*.jsonl")
                                   if p.name != "results.jsonl")
        print(f"{batch:22s} " + ", ".join(f"{code} ({n} runs)" for code, n in seen.items()))


def replayed(batches: list) -> None:
    from evals.replay_batch import replay
    result = replay(batches)
    print(f"{sum(result['counts'].values())} runs of {len(batches)} batches replayed: {result['counts']}")
    for line in result["not_same"]:
        print("  ", line)


def second_writer(batches: list) -> None:
    """The third question set (evals/writer2.jsonl), per version: runs that reached the outcome, of three."""
    by_version = collections.defaultdict(list)
    for batch in batches:
        version = batch[len("writer2_"):-3]
        by_version[version].append([r for r, _ in _runs(batch)])
    names = {"phase1": "1 phase 1", "final": "2 round 1 final", "ctxoff": "3 the shipped code, context layer off",
             "round2": "4 round 2 (shipped)"}
    for version, label in names.items():
        runs = [r for batch in by_version.get(version, []) for r in batch]
        if runs:
            good = sum(r["verdict"] in ("correct", "correct_refusal") for r in runs)
            per_batch = [sum(r["verdict"] in ("correct", "correct_refusal") for r in batch) for batch in by_version[version]]
            wrong = sum(r["verdict"] == "wrong" for r in runs)
            print(f"{label:40s} {good:3d} of {len(runs)}   per run: {per_batch}   wrong: {wrong}   "
                  f"needless refusals: {sum(r['verdict'] == 'needless_refusal' for r in runs)}   "
                  f"failed: {sum(r['verdict'] == 'failed' for r in runs)}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    {"trail": trail, "hidden": hidden, "warnings": warnings, "vote": vote, "labels": labels,
     "context": context, "ledger": ledger, "codes": codes, "replayed": replayed,
     "second_writer": second_writer}[sys.argv[1]](sys.argv[2:])
