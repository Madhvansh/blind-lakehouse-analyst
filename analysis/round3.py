"""Small reports for the third round, each read straight from the run logs.

    python -m analysis.round3 refusals set1_round2_r1 ...   needless refusals of each version and the step they were made at
    python -m analysis.round3 fixed set1_r3_r1 ...          one run where the new check turned a refusal into an answer
    python -m analysis.round3 versions set2_ctl_r1 ...      one line per version: outcome reached, misses, calls, tokens
    python -m analysis.round3 votes set2_ctl_r1 r2 r3       a vote over three answers, compared by value
    python -m analysis.round3 repeat set2_repeat_r1         the same questions again: how many needed no model call

A version is a batch name without its run number: set2_ctl_r1, _r2 and _r3 are three runs of "set2_ctl".
"""
import collections
import json
import sys

from agent import config, runlog

from .round2 import _runs, trail

GOOD = ("correct", "correct_refusal")
NAMES = {  # batch family -> (question set, what the version is)
    "final": ("first 36", "round 1 final (no context layer)"),
    "set1_round2": ("first 36", "round 2 shipped, 2 Dec"),
    "set1_ctl": ("first 36", "round 2 shipped, run again 3 Dec"),
    "set1_prof": ("first 36", "profiling only, nothing a person wrote"),
    "set1_r3": ("first 36", "round 3"),
    "set2_final": ("the 40", "round 1 final (no context layer)"),
    "set2_ctxoff": ("the 40", "catalog only (context layer off)"),
    "set2_prof": ("the 40", "profiling only, nothing a person wrote"),
    "set2_profmem": ("the 40", "profiling only + its own accepted queries as examples"),
    "set2_round2": ("the 40", "round 2 shipped, 2 Dec"),
    "set2_ctl": ("the 40", "round 2 shipped, run again 3 Dec"),
    "set2_mem": ("the 40", "round 2 + accepted queries as examples"),
    "set2_r3": ("the 40", "round 3"),
    "sealed_final": ("held back 30", "round 1 final (no context layer)"),
    "sealed_ctxoff": ("held back 30", "catalog only (context layer off)"),
    "sealed_prof": ("held back 30", "profiling only, nothing a person wrote"),
    "sealed_profmem": ("held back 30", "profiling only + its own accepted queries as examples"),
    "sealed_round2": ("held back 30", "round 2 shipped, 2 Dec"),
    "sealed_ctl": ("held back 30", "round 2 shipped, run again 3 Dec"),
    "sealed_mem": ("held back 30", "round 2 + accepted queries as examples"),
    "sealed_r3": ("held back 30", "round 3"),
    "writer2_final": ("second writer 24", "round 1 final (no context layer)"),
    "writer2_ctxoff": ("second writer 24", "catalog only (context layer off)"),
    "writer2_prof": ("second writer 24", "profiling only, nothing a person wrote"),
    "writer2_profmem": ("second writer 24", "profiling only + its own accepted queries as examples"),
    "writer2_round2": ("second writer 24", "round 2 shipped, 2 Dec"),
    "writer2_ctl": ("second writer 24", "round 2 shipped, run again 3 Dec"),
    "writer2_mem": ("second writer 24", "round 2 + accepted queries as examples"),
    "writer2_r3": ("second writer 24", "round 3"),
}


def _families(batches: list) -> dict:
    out = collections.OrderedDict()
    for batch in batches:
        out.setdefault(batch.rsplit("_r", 1)[0], []).append(batch)
    return out


def _label(family: str) -> str:
    questions, version = NAMES.get(family, ("", family))
    return f"{questions:17s} {version}"


def refusals(batches: list) -> None:
    """A needless refusal is "the lakehouse cannot answer" on a question it can answer. Step 1 picks tables
    and has seen no column; a refusal made there is made without looking."""
    print(f"{'questions':17s} {'version':40s} runs  needless refusals  of them at step 1  right refusals")
    for family, members in _families(batches).items():
        runs = needless = at_step_1 = right = 0
        for batch in members:
            for result, events in _runs(batch):
                runs += 1
                right += result["verdict"] == "correct_refusal"
                if result["verdict"] == "needless_refusal":
                    needless += 1
                    at_step_1 += not any(e["kind"] == "model_call" and e["step"] == "write_sql" for e in events)
        print(f"{_label(family):58s} {runs:4d}  {needless:17d}  {at_step_1:17d}  {right:14d}")


def fixed(batches: list) -> None:
    """The first run in these batches where the model refused at step 1, was shown every column name, and
    then answered correctly."""
    for batch in batches:
        for result, events in _runs(batch):
            asked = any(e["kind"] == "gate" and e["check"] == "refusal_made_with_every_column_in_view"
                        and not e["passed"] for e in events)
            if asked and result["verdict"] == "correct":
                trail([batch, result["id"]])
                return
    print("no such run in these batches")


def gate(batches: list) -> None:
    """What the new check did in every run where the model refused at step 1."""
    for family, members in _families(batches).items():
        seen = collections.Counter()
        for batch in members:
            for result, events in _runs(batch):
                if any(e["kind"] == "gate" and e["check"] == "refusal_made_with_every_column_in_view"
                       and not e["passed"] for e in events):
                    seen[result["verdict"]] += 1
        total = sum(seen.values())
        print(f"{_label(family):58s} refused at step 1 in {total} runs; after seeing every column name: "
              + ", ".join(f"{n} {verdict}" for verdict, n in sorted(seen.items())))


def versions(batches: list) -> None:
    print(f"{'questions':17s} {'version':54s} reached  per run       wrong  needless  failed  calls/q  tokens in/q  out/q")
    for family, members in _families(batches).items():
        rows = [[r for r, _ in _runs(b)] for b in members]
        flat = [r for batch in rows for r in batch]
        count = collections.Counter(r["verdict"] for r in flat)
        reached = count["correct"] + count["correct_refusal"]
        per_run = [sum(r["verdict"] in GOOD for r in batch) for batch in rows]
        print(f"{_label(family):72s} {reached:3d}/{len(flat):3d}  {str(per_run):12s}  {count['wrong']:5d}  "
              f"{count['needless_refusal']:8d}  {count['failed']:6d}  {sum(r['model_calls'] for r in flat) / len(flat):7.2f}  "
              f"{sum(r['input_tokens'] for r in flat) / len(flat):11.0f}  {sum(r['output_tokens'] for r in flat) / len(flat):5.0f}")


def paired(batches: list) -> None:
    """Question by question, the last version against each earlier one: on how many questions it is right
    in more runs, in fewer, in as many. Counts only, so it can be printed for the held-back questions."""
    families = _families(batches)
    right = {}
    for family, members in families.items():
        right[family] = collections.Counter()
        for batch in members:
            for result, _ in _runs(batch):
                right[family][result["id"]] += result["verdict"] in GOOD
    *earlier, last = list(families)
    for family in earlier:
        ids = set(right[family]) | set(right[last])
        better = sum(right[last][i] > right[family][i] for i in ids)
        worse = sum(right[last][i] < right[family][i] for i in ids)
        print(f"{_label(last).strip()}  against  {NAMES.get(family, ('', family))[1]}: better on {better} questions, "
              f"worse on {worse}, same on {len(ids) - better - worse}")


def _value(final: dict) -> str:
    """A result as its values only: column names and column order ignored, numbers to 4 decimals."""
    if final["outcome"] != "answered":
        return final["outcome"]

    def cell(v):
        try:
            return f"{float(v):.4f}"
        except (TypeError, ValueError):
            return str(v)
    return str(final.get("row_count")) + "|" + "|".join(sorted(json.dumps(sorted(cell(v) for v in row))
                                                               for row in final.get("rows", [])))


def votes(batches: list) -> None:
    """Three answers to one question, compared by value on this machine; the answer most of them give wins,
    and with no majority the first one. The batches exist already, so measuring this costs nothing. Shipping
    it would cost three times the writer's calls."""
    for family, members in _families(batches).items():
        answers = collections.defaultdict(list)
        for batch in members:
            for result, events in _runs(batch):
                final = next(e for e in events if e["kind"] == "final")
                answers[result["id"]].append((_value(final), result["verdict"] in GOOD))
        single = sum(ok for cands in answers.values() for _, ok in cands)
        voted = agree = agree_right = split = split_right = 0
        for cands in answers.values():
            counts = collections.Counter(v for v, _ in cands)
            top = max(counts.values())
            winner = next(c for c in cands if counts[c[0]] == top)
            voted += winner[1]
            if top == len(cands):
                agree, agree_right = agree + 1, agree_right + winner[1]
            else:
                split, split_right = split + 1, split_right + winner[1]
        n = len(answers)
        print(f"{_label(family):58s} one answer: {single / len(members):5.1f} of {n}   vote of {len(members)}: {voted} of {n}   "
              f"all agree on {agree} questions ({agree_right} right)   not all agree on {split} ({split_right} right by vote)")


def repeat(batches: list) -> None:
    """Batches run with --memory repeat: a question may reuse the query accepted for it in an earlier run."""
    for batch in batches:
        runs = _runs(batch)
        reused = [(r, e) for r, e in runs if any(x["kind"] == "final" and x.get("from_memory") for x in e)]
        other = [(r, e) for r, e in runs if (r, e) not in reused]
        good = sum(r["verdict"] in GOOD for r, _ in reused)
        print(f"{batch}: {len(runs)} questions")
        print(f"  answered with the accepted query, no model call: {len(reused)}, of them right {good}; "
              f"model calls {sum(r['model_calls'] for r, _ in reused)}, tokens {sum(r['input_tokens'] + r['output_tokens'] for r, _ in reused)}, "
              f"median time {sorted(r['total_ms'] for r, _ in reused)[len(reused) // 2] if reused else 0} ms")
        print(f"  answered the long way (no accepted query for them): {len(other)}, of them right "
              f"{sum(r['verdict'] in GOOD for r, _ in other)}; model calls {sum(r['model_calls'] for r, _ in other)}, "
              f"tokens {sum(r['input_tokens'] + r['output_tokens'] for r, _ in other)}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    {"refusals": refusals, "fixed": fixed, "gate": gate, "versions": versions, "paired": paired, "votes": votes,
     "repeat": repeat}[sys.argv[1]](sys.argv[2:])
