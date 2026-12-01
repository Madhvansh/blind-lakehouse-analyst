"""Runs the agent code of ANOTHER checkout (an older tag) on a question set of this repository.

    git worktree add ../phase1 phase1  &&  (cd ../phase1 && python -m agent setup)
    python evals/other_checkout.py --code ../phase1 --set set2 --name set2_phase1_r1 --provider openrouter

This is how Phase 1 and the first round were measured on questions that did not exist when they were tagged.
The agent package is imported from --code, so its own prompts, steps and data folder are used. The questions,
the reference answers and the scorer come from this repository, and the logs go to runs/<name> here.
An old tag reads its keys from the environment or from a .env file in its own folder.
"""
import argparse
import collections
import importlib.util
import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

MAIN = Path(__file__).resolve().parent.parent

parser = argparse.ArgumentParser()
parser.add_argument("--code", required=True, help="the other checkout: a folder that holds an agent/ package")
parser.add_argument("--set", default="questions")
parser.add_argument("--name", required=True)
parser.add_argument("--provider", default="groq")
parser.add_argument("--model", default=None)
parser.add_argument("--workers", type=int, default=4)
parser.add_argument("--ids", default="")
args = parser.parse_args()

sys.path.insert(0, str(Path(args.code).resolve()))  # the agent package of that checkout comes first
from agent import runlog  # noqa: E402
from agent.engine import Sandbox  # noqa: E402
from agent.lake import Catalog  # noqa: E402
from agent.llm import LLM  # noqa: E402
from agent.workflow import answer  # noqa: E402

spec = importlib.util.spec_from_file_location("score_of_this_repository", MAIN / "evals" / "score.py")
score = importlib.util.module_from_spec(spec)
spec.loader.exec_module(score)

questions_file = MAIN / "evals" / f"{args.set}.jsonl"
reference_file = MAIN / "evals" / ("reference.json" if args.set == "questions" else f"reference_{args.set}.json")
ids = set(filter(None, args.ids.split(",")))
questions = [q for q in map(json.loads, questions_file.read_text(encoding="utf-8").splitlines())
             if not ids or q["id"] in ids]
reference = json.loads(reference_file.read_text(encoding="utf-8"))
out = MAIN / "runs" / args.name
llm, catalog, local = LLM(args.provider, args.model), Catalog(), threading.local()


def one(q: dict) -> dict:
    if not hasattr(local, "sandbox"):
        local.sandbox = Sandbox()
    final = answer(q["question"], llm, local.sandbox, catalog, out, label=q["id"])
    end = runlog.read(final["log"])[-1]
    result = {"columns": final.get("columns", []), "rows": final.get("rows", [])}
    return {"id": q["id"], "set": q["set"], "category": q["category"], "expect": q["expect"], "outcome": final["outcome"],
            "verdict": score.verdict(q["expect"], final["outcome"], result, reference[q["id"]], q["ordered"]),
            "total_ms": end["total_ms"], "model_calls": end["model_calls"], "input_tokens": end["input_tokens"],
            "output_tokens": end["output_tokens"], "failed_checks": end["failed_checks"], "log": Path(final["log"]).name}


if __name__ == "__main__":
    with ThreadPoolExecutor(args.workers) as pool:
        results = list(pool.map(one, questions))
    (out / "results.jsonl").write_text("\n".join(json.dumps(r) for r in results) + "\n", encoding="utf-8")
    counts = collections.Counter(r["verdict"] for r in results)
    print(f"\n{args.name}: {len(results)} questions, code {args.code}, {args.provider} / {llm.model}")
    for name in ("correct", "correct_refusal", "wrong", "needless_refusal", "answered_unanswerable", "failed"):
        print(f"  {name:22s} {counts.get(name, 0):3d}   " + " ".join(r["id"] for r in results if r["verdict"] == name))
    print(f"  outcome reached on {counts['correct'] + counts['correct_refusal']} of {len(results)}")
