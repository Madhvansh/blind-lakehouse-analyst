"""Command line.  python -m agent setup | ask "question" | show LOG | verify LOG | replay LOG | accept LOG | learn"""
import argparse
import sys
from pathlib import Path

from . import config, runlog


def _agent(args, recording=None, context=True, memory=False, sentences=True, arithmetic=False):
    from .engine import Sandbox
    from .lake import Catalog
    from .llm import LLM
    if not config.CATALOG.exists():
        sys.exit("The lakehouse is not built yet. Run:  python -m agent setup")
    from . import memory as accepted
    from .context import attach
    catalog = accepted.attach(attach(Catalog(), on=context, sentences=sentences, arithmetic=arithmetic),
                              on=bool(memory), send_examples=memory == "examples")
    return LLM(args.provider, args.model, recording=recording), Sandbox(), catalog


def cmd_setup(args):
    from .lake import build
    catalog = build()
    tables = catalog["tables"]
    print(f"built {len(tables)} tables, {sum(len(t['columns']) for t in tables.values())} columns, "
          f"{sum(t['rows'] for t in tables.values()):,} rows in {config.LAKE}")
    print("snapshot:", catalog["snapshot"])
    print(catalog["context"])
    cmd_learn(args)


def cmd_learn(args):
    """Build the memory from the accepted runs in runs/ (see agent/memory.py)."""
    from . import memory
    from .lake import Catalog
    batches = [b for b in (getattr(args, "batches", "") or "").split(",") if b]
    print(memory.summary(memory.learn(Catalog().tables, batches=batches or None)))


def cmd_accept(args):
    """A person says: the answer of this run is right. Its query joins the memory."""
    from . import memory
    path = Path(args.log).resolve()
    if next((e for e in runlog.read(path) if e["kind"] == "final"), {}).get("outcome") != "answered":
        sys.exit("nothing to accept: this run did not end with an answer")
    memory.ACCEPTED.parent.mkdir(exist_ok=True)
    with open(memory.ACCEPTED, "a", encoding="utf-8") as accepted:
        accepted.write(path.relative_to(config.ROOT).as_posix() + "\n")
    cmd_learn(args)


def cmd_ask(args):
    from .workflow import answer
    llm, sandbox, catalog = _agent(args, memory=args.memory == "on")
    final = answer(args.question, llm, sandbox, catalog, Path(args.out))
    sandbox.close()
    print(final["answer"])
    if final.get("sql"):
        print("\nSQL:\n" + final["sql"])
    end = runlog.read(final["log"])[-1]
    print(f"\n{end['total_ms']} ms, {end['model_calls']} model calls, "
          f"{end['input_tokens']} + {end['output_tokens']} tokens. Log: {final['log']}")


def cmd_show(args):
    print(runlog.render(runlog.read(args.log)))


def cmd_verify(args):
    """Re-run the logged SQL on the local data and compare with the logged result."""
    from .engine import Sandbox
    from .lake import Catalog
    events = runlog.read(args.log)
    start, final = events[0], next(e for e in events if e["kind"] == "final")
    if final["outcome"] != "answered":
        sys.exit(f"nothing to verify: this run ended as '{final['outcome']}'")
    snapshot = Catalog().snapshot
    sandbox = Sandbox()
    result = sandbox.run(final["sql"])
    sandbox.close()
    same_data = snapshot == start["snapshot"]
    same_result = result.get("fingerprint") == final["fingerprint"]
    print(f"data snapshot  : logged {start['snapshot']}, local {snapshot}  -> {'same' if same_data else 'DIFFERENT'}")
    print(f"result         : logged {final['fingerprint']}, re-run {result.get('fingerprint')}  -> "
          f"{'same' if same_result else 'DIFFERENT'}")
    print("VERIFIED" if same_data and same_result else "NOT VERIFIED")
    sys.exit(0 if same_data and same_result else 1)


def cmd_replay(args):
    """Run the question again with the model replies taken from the log. Needs no API key.
    The tools run for real, so this shows what today's code does with yesterday's model output."""
    from .llm import Diverged
    from .workflow import answer
    events = runlog.read(args.log)
    start, old = events[0], next(e for e in events if e["kind"] == "final")
    recording = {e["request_hash"]: e for e in events if e["kind"] == "model_call"}
    args.provider, args.model = start["provider"], start["model"]
    # a recording is replayed the way it was made: with or without the context layer and the memory
    llm, sandbox, catalog = _agent(args, recording, context=start.get("context", False),
                                   memory=start.get("memory", False), sentences=start.get("sentences", True),
                                   arithmetic=start.get("arithmetic", False))
    new = answer(start["question"], llm, sandbox, catalog, Path(args.out), label="replay")
    sandbox.close()
    print("recorded:", old["outcome"], "|", old["answer"].splitlines()[0])
    print("replayed:", new["outcome"], "|", new["answer"].splitlines()[0])
    same = (old["outcome"], old.get("fingerprint"), old.get("sql")) == (new["outcome"], new.get("fingerprint"), new.get("sql"))
    diverged = any(e["kind"] == "diverged" for e in runlog.read(new["log"]))
    print("SAME" if same else ("DIVERGED: the code now sends a request that was never recorded" if diverged else "DIFFERENT"))
    print("log:", new["log"])


def cmd_demo(args):
    """No API key needed: replay the bundled recorded run, print its whole log, then verify its answer."""
    logs = sorted((config.RUNS / "demo").glob("*.jsonl"))
    if not logs:
        sys.exit("no recorded run in runs/demo")
    args.log, args.out = str(logs[0]), str(config.RUNS / "demo_replay")
    print(f"Replaying {logs[0].name}: model replies come from the recording, the SQL runs for real.\n")
    cmd_replay(args)
    newest = max((config.RUNS / "demo_replay").glob("*.jsonl"), key=lambda p: p.stat().st_mtime)
    print("\n" + runlog.render(runlog.read(newest)) + "\n")
    args.log = str(newest)
    cmd_verify(args)


def main():
    parser = argparse.ArgumentParser(prog="python -m agent", description=config.OUTCOME)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("setup", help="build the lakehouse and its catalog").set_defaults(run=cmd_setup)
    sub.add_parser("demo", help="replay a recorded run with no API key, show its log, verify it").set_defaults(
        run=cmd_demo, provider="groq", model=None)
    ask = sub.add_parser("ask", help="answer one question")
    ask.add_argument("question")
    ask.add_argument("--memory", default="off", choices=["on", "off"],
                     help="on = a question asked before, whose answer was accepted, runs that query again")
    ask.set_defaults(run=cmd_ask)
    learn = sub.add_parser("learn", help="rebuild the memory from the accepted runs")
    learn.add_argument("--batches", default="", help="comma-separated batches instead of memory/sources.json")
    learn.set_defaults(run=cmd_learn)
    accept = sub.add_parser("accept", help="mark the answer of a run as right; its query joins the memory")
    accept.add_argument("log")
    accept.set_defaults(run=cmd_accept)
    show = sub.add_parser("show", help="print a run log as text")
    show.add_argument("log")
    show.set_defaults(run=cmd_show)
    verify = sub.add_parser("verify", help="re-run the logged SQL and compare with the logged result")
    verify.add_argument("log")
    verify.set_defaults(run=cmd_verify)
    replay = sub.add_parser("replay", help="re-run a logged question with the recorded model replies (no API key)")
    replay.add_argument("log")
    replay.set_defaults(run=cmd_replay)
    for p in (ask, replay):
        p.add_argument("--provider", default="groq", choices=list(config.PROVIDERS))
        p.add_argument("--model", default=None)
        p.add_argument("--out", default=str(config.RUNS))
    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
