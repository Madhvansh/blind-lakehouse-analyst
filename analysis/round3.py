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
    "set1_r3": ("first 36", "round 3, first version of the fix"),
    "set2_final": ("the 40", "round 1 final (no context layer)"),
    "set2_ctxoff": ("the 40", "catalog only (context layer off)"),
    "set2_prof": ("the 40", "profiling only, nothing a person wrote"),
    "set2_profmem": ("the 40", "profiling only + its own accepted queries as examples"),
    "set2_round2": ("the 40", "round 2 shipped, 2 Dec"),
    "set2_ctl": ("the 40", "round 2 shipped, run again 3 Dec"),
    "set2_mem": ("the 40", "round 2 + accepted queries as examples"),
    "set2_r3": ("the 40", "round 3, first version of the fix"),
    "sealed_final": ("held back 30", "round 1 final (no context layer)"),
    "sealed_ctxoff": ("held back 30", "catalog only (context layer off)"),
    "sealed_prof": ("held back 30", "profiling only, nothing a person wrote"),
    "sealed_profmem": ("held back 30", "profiling only + its own accepted queries as examples"),
    "sealed_round2": ("held back 30", "round 2 shipped, 2 Dec"),
    "sealed_ctl": ("held back 30", "round 2 shipped, run again 3 Dec"),
    "sealed_mem": ("held back 30", "round 2 + accepted queries as examples"),
    "sealed_r3": ("held back 30", "round 3, first version of the fix"),
    "writer2_final": ("second writer 24", "round 1 final (no context layer)"),
    "writer2_ctxoff": ("second writer 24", "catalog only (context layer off)"),
    "writer2_prof": ("second writer 24", "profiling only, nothing a person wrote"),
    "writer2_profmem": ("second writer 24", "profiling only + its own accepted queries as examples"),
    "writer2_round2": ("second writer 24", "round 2 shipped, 2 Dec"),
    "writer2_ctl": ("second writer 24", "round 2 shipped, run again 3 Dec"),
    "writer2_mem": ("second writer 24", "round 2 + accepted queries as examples"),
    "writer2_r3": ("second writer 24", "round 3, first version of the fix"),
    "set1_gate": ("first 36", "round 3, check reworded: the 8 questions it can touch"),
    "set2_gate": ("the 40", "round 3, check reworded: the 6 questions it can touch"),
    "writer2_gate": ("second writer 24", "round 3, check reworded: the 5 questions it can touch"),
    "set2_repeat": ("the 40", "round 3, the 40 asked again (memory may reuse)"),
    "set1_line": ("first 36", "round 3, final code: 6 questions, 3 workers, one free key"),
    "set1_check": ("first 36", "round 3, final wording: the same 8 questions"),
    "set2_check": ("the 40", "round 3, final wording: the same 6 questions"),
    "writer2_check": ("second writer 24", "round 3, final wording: the same 5 questions"),
    "set1_final3": ("first 36", "round 3, final code"),
    "set2_final3": ("the 40", "round 3, final code"),
    "sealed_final3": ("held back 30", "round 3, final code"),
    "writer2_final3": ("second writer 24", "round 3, final code"),
}


def found_by_scan(batches: list) -> None:
    """The privacy scan of analysis/egress.py on these batches, with what it found and how often."""
    from . import egress
    for family, members in _families(batches).items():
        members = [b for b in members if (config.RUNS / b).exists()]
        if not members:
            continue
        requests = sum(1 for b in members for r, events in _runs(b) for e in events if e["kind"] == "model_call")
        found = collections.Counter((kind, value if len(value) <= 24 else value[:24] + "...")
                                    for _, kind, value in egress.scan(members))
        line = f"{_label(family):72s} {requests:4d} requests: "
        print(line + ("clean" if not found else f"{sum(found.values())} findings"))
        for (kind, value), n in found.most_common(4):
            print(f"{'':78s}{n:4d} x {kind}: {value!r}")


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


def mixed_votes(batches: list) -> None:
    """The same vote over three DIFFERENTLY informed answers to one question: the shipped agent, the same
    agent with the context layer off, and the agent that was also sent accepted queries. The batches come
    in threes, in that order. Do three different views out-vote one view asked three times?"""
    for start in range(0, len(batches), 3):
        group = batches[start:start + 3]
        answers = collections.defaultdict(list)
        for batch in group:
            for result, events in _runs(batch):
                final = next(e for e in events if e["kind"] == "final")
                answers[result["id"]].append((_value(final), result["verdict"] in GOOD))
        voted = 0
        for cands in answers.values():
            counts = collections.Counter(v for v, _ in cands)
            voted += next(c for c in cands if counts[c[0]] == max(counts.values()))[1]
        first = sum(cands[0][1] for cands in answers.values())
        print(f"{' + '.join(group):52s} the first alone: {first} of {len(answers)}   vote of the three: {voted} of {len(answers)}")


HAND_WRITTEN = [  # the arithmetic I had written as reviewed sentences in round 2: (says, tables, left, op, right)
    ("quantity x price charged per unit", "ss cs ws", "ext_sales_price", "*", ("quantity", "sales_price")),
    ("quantity x list price per unit", "ss cs ws", "ext_list_price", "*", ("quantity", "list_price")),
    ("quantity x our cost per unit", "ss cs ws", "ext_wholesale_cost", "*", ("quantity", "wholesale_cost")),
    ("discount = list value minus charged value", "cs ws", "ext_list_price", "+", ("ext_discount_amt", "ext_sales_price")),
    ("discount = same amount as the coupon", "ss", "ext_discount_amt", "=", ("coupon_amt",)),
    ("net paid = charged value minus coupon", "ss cs ws", "ext_sales_price", "+", ("coupon_amt", "net_paid")),
    ("net paid plus tax", "ss cs ws", "net_paid_inc_tax", "+", ("ext_tax", "net_paid")),
    ("net paid plus shipping", "cs ws", "net_paid_inc_ship", "+", ("ext_ship_cost", "net_paid")),
    ("net paid plus shipping plus tax", "cs ws", "net_paid_inc_ship_tax", "+", ("ext_tax", "net_paid_inc_ship")),
    ("net profit = net paid minus our cost of the units", "ss", "net_paid", "+", ("ext_wholesale_cost", "net_profit")),
    ("refunded value plus tax", "sr cr wr", "return_amt_inc_tax", "+", ("return_amt", "return_tax")),
]


def arithmetic(_batches: list) -> None:
    """What profiling found between the number columns, and each arithmetic sentence I had written by hand
    looked up among those facts as a formula (same columns, same operation), table by table."""
    from agent.context import BUILT
    built = json.loads(BUILT.read_text(encoding="utf-8"))
    facts = built.get("arithmetic", {})
    print(f"{sum(len(v) for v in facts.values())} facts in {len(facts)} tables, each true on every row where its columns are filled:")
    have = set()
    for table, found in facts.items():
        print(f"  {table}")
        for f in found:
            print(f"    {f['left']} = " + f" {f['op']} ".join(f["right"]) + f"   ({f['rows']:,} rows)")
            have.add((f["left"], f["op"], frozenset(f["right"])))
    print("the arithmetic sentences of the second round, each looked up as a formula:")
    whole = 0
    for says, prefixes, left, op, right in HAND_WRITTEN:
        hits = []
        for prefix in prefixes.split():
            names = [f"{prefix}_{c}" for c in right]
            if prefix == "cr":  # this one table spells the column return_amount
                names = [n.replace("cr_return_amt", "cr_return_amount") if n == "cr_return_amt" else n for n in names]
            hits.append((f"{prefix}_{left}", op, frozenset(names)) in have
                        or (op == "=" and (names[0], op, frozenset([f"{prefix}_{left}"])) in have))
        whole += all(hits)
        print(f"    found in {sum(hits)} of {len(hits)} tables   {says}")
    print(f"sentences found as a formula in every table they are about: {whole} of {len(HAND_WRITTEN)}")


def line(batches: list) -> None:
    """The token budget in a free-tier batch: how long requests waited for room, and how many of them waited
    behind a request that had asked earlier. Before round 3 no request ever waited behind another: whichever
    fitted went first."""
    for batch in batches:
        waits = [e for _, events in _runs(batch) for e in events if e["kind"] == "budget_wait"]
        code = {events[0]["code"] for _, events in _runs(batch)}
        in_line = [e for e in waits if "in_line_behind" in e]
        longest = max(waits, key=lambda e: e["wait_ms"], default=None)
        print(f"{batch} (code {', '.join(sorted(code))}): {len(_runs(batch))} runs, {len(waits)} waits for room in the budget, "
              f"{len(in_line)} of them in line behind an earlier request")
        if longest:
            print(f"  longest single wait: {longest['wait_ms'] / 1000:.0f} s for a request of {longest['need_tokens']} tokens "
                  f"at step {longest['step']}")
        by_run = collections.Counter()
        for result, events in _runs(batch):
            for e in events:
                if e["kind"] == "budget_wait":
                    by_run[result["id"]] += e["wait_ms"]
        worst = by_run.most_common(1)
        if worst:
            print(f"  the run that waited longest in total: {worst[0][0]}, {worst[0][1] / 1000:.0f} s")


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
     "mixed_votes": mixed_votes, "arithmetic": arithmetic, "repeat": repeat, "line": line,
     "found_by_scan": found_by_scan}[sys.argv[1]](sys.argv[2:])
