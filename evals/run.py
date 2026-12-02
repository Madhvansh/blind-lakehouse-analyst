"""Runs the agent on the fixed question set and scores every answer against the reference answers.

    python -m evals.run --name phase1            all 36 questions, logs in runs/phase1/
    python -m evals.run --name try --ids q13,q22
    python -m evals.run --name set2_try --set set2      a later question set (evals/set2.jsonl)

Runs go in parallel, one thread per run. Each thread owns its own query process and its own log file.
The model client is shared; it hands out API keys under a lock.
"""
import argparse
import collections
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from agent import config, runlog
from agent.engine import Sandbox
from agent.lake import Catalog
from agent.llm import LLM

from . import score

HERE = Path(__file__).resolve().parent


def set_files(name: str = "questions") -> tuple:
    """A question set is two files: the questions and the accepted answers DuckDB computed for them."""
    return HERE / f"{name}.jsonl", HERE / ("reference.json" if name == "questions" else f"reference_{name}.json")


def load_questions(ids=None, name: str = "questions") -> list:
    questions = [json.loads(l) for l in set_files(name)[0].read_text(encoding="utf-8").splitlines()]
    return [q for q in questions if not ids or q["id"] in ids]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--name", required=True, help="folder under runs/ for this batch")
    parser.add_argument("--set", default="questions", help="question set: questions (the first 36), set2, sealed")
    parser.add_argument("--ids", default="", help="comma-separated question ids; default all")
    parser.add_argument("--provider", default="groq", choices=list(config.PROVIDERS))
    parser.add_argument("--model", default=None)
    parser.add_argument("--mode", default="steps", choices=["steps", "loop"])
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--context", default="on", choices=["on", "off", "profile"],
                        help="off = the catalog-only agent: names, types and counts, no context layer; "
                             "profile = only what profiling found on its own, nothing a person wrote")
    parser.add_argument("--arithmetic", default="off", choices=["on", "off"],
                        help="on = EXPERIMENT: also send the arithmetic between number columns that profiling found")
    parser.add_argument("--memory", default="off", choices=["on", "off", "repeat", "examples"],
                        help="EXPERIMENTS, off in the shipped agent. on = memory attached, but a measured question "
                             "never reuses its own accepted query, so this scores like off. repeat = a question may "
                             "reuse its own accepted query (no model call). examples = accepted queries of other "
                             "questions are sent to the writer")
    parser.add_argument("--show-values", action="store_true",
                        help="EXPERIMENT, not the shipped agent: also send the model the values of small text columns")
    args = parser.parse_args()

    if args.mode == "loop":
        from agent.loop import answer
    else:
        from agent.workflow import answer
    out = config.RUNS / args.name
    reference = json.loads(set_files(args.set)[1].read_text(encoding="utf-8"))
    questions = load_questions(set(filter(None, args.ids.split(","))), args.set)
    llm, catalog, local = LLM(args.provider, args.model), Catalog(), threading.local()
    if args.show_values:
        from .experiments import ValuesShown
        catalog = ValuesShown()
    from agent.context import attach
    attach(catalog, on=args.context != "off" and not args.show_values, sentences=args.context == "on",
           arithmetic=args.arithmetic == "on")
    from agent import memory
    memory.attach(catalog, on=args.memory != "off" and not args.show_values, send_examples=args.memory == "examples")

    def one(q: dict) -> dict:
        if not hasattr(local, "sandbox"):
            local.sandbox = Sandbox()  # one query process per worker thread, never shared
        final = answer(q["question"], llm, local.sandbox, catalog, out, label=q["id"],
                       leave_out=None if args.memory == "repeat" else q["id"])
        end = runlog.read(final["log"])[-1]
        result = {"columns": final.get("columns", []), "rows": final.get("rows", [])}
        return {"id": q["id"], "set": q["set"], "category": q["category"], "expect": q["expect"],
                "outcome": final["outcome"],
                "verdict": score.verdict(q["expect"], final["outcome"], result, reference[q["id"]], q["ordered"]),
                "total_ms": end["total_ms"], "model_calls": end["model_calls"], "input_tokens": end["input_tokens"],
                "output_tokens": end["output_tokens"], "failed_checks": end["failed_checks"],
                "log": Path(final["log"]).name}

    with ThreadPoolExecutor(args.workers) as pool:
        results = list(pool.map(one, questions))
    (out / "results.jsonl").write_text("\n".join(json.dumps(r) for r in results) + "\n", encoding="utf-8")

    counts = collections.Counter(r["verdict"] for r in results)
    print(f"\n{args.name}: {len(results)} questions, {args.provider} / {llm.model}, mode {args.mode}")
    for name in ("correct", "correct_refusal", "wrong", "needless_refusal", "answered_unanswerable", "failed"):
        print(f"  {name:22s} {counts.get(name, 0):3d}   " + " ".join(r["id"] for r in results if r["verdict"] == name))
    good = counts["correct"] + counts["correct_refusal"]
    print(f"  outcome reached on {good} of {len(results)}; "
          f"tokens in/out {sum(r['input_tokens'] for r in results)}/{sum(r['output_tokens'] for r in results)}")


if __name__ == "__main__":
    main()
