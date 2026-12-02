"""Replays every run of finished batches with today's code and the recorded model replies. No model call.

    python -m evals.replay_batch sealed_round2_r1 sealed_round2_r2 ...

Each run is replayed the way it was made (with or without the context layer). The model's replies come from
the log; the lookups, the checks and the queries run for real. A run counts as the same when today's code
ends with the same outcome, the same query and the same result. A run "diverges" when today's code sends
the model a request the recording does not hold, which means the code now behaves differently on that run.
This is how a late change to a guard was shown to alter none of the measured runs without measuring again.
"""
import collections
import sys
import tempfile
from pathlib import Path

from agent import config, memory, runlog
from agent.context import attach
from agent.engine import Sandbox
from agent.lake import Catalog
from agent.llm import LLM
from agent.workflow import answer


def replay(batches: list) -> dict:
    sandbox, counts, different = Sandbox(), collections.Counter(), []
    catalogs = {}

    def catalog_for(start: dict):
        """The agent as this run had it: context layer, reviewed sentences, arithmetic, memory."""
        key = (bool(start.get("context", False)), bool(start.get("sentences", True)),
               bool(start.get("arithmetic", False)), start.get("memory", False))
        if key not in catalogs:
            catalogs[key] = memory.attach(attach(Catalog(), on=key[0], sentences=key[1], arithmetic=key[2]),
                                          on=bool(key[3]), send_examples=key[3] == "examples")
        return catalogs[key]

    out = Path(tempfile.mkdtemp(prefix="replay_"))
    for batch in batches:
        for path in sorted((config.RUNS / batch).glob("*.jsonl")):
            if path.name == "results.jsonl":
                continue
            events = runlog.read(path)
            start, old = events[0], next(e for e in events if e["kind"] == "final")
            recording = {e["request_hash"]: e for e in events if e["kind"] == "model_call"}
            llm = LLM(start["provider"], start["model"], recording=recording)
            catalog = catalog_for(start)
            # a measured run never saw its own accepted query; the question id is the end of the file name
            new = answer(start["question"], llm, sandbox, catalog, out, label="replay",
                         leave_out=path.stem.rsplit("-", 1)[-1])
            same = (old["outcome"], old.get("fingerprint"), old.get("sql")) == (new["outcome"], new.get("fingerprint"), new.get("sql"))
            diverged = any(e["kind"] == "diverged" for e in runlog.read(new["log"]))
            verdict = "same" if same else "diverged" if diverged else "different"
            counts[verdict] += 1
            if not same:
                different.append(f"{batch}/{path.name}: {verdict}")
    sandbox.close()
    return {"counts": dict(counts), "not_same": different}


if __name__ == "__main__":
    result = replay(sys.argv[1:])
    total = sum(result["counts"].values())
    print(f"{total} runs replayed with today's code: {result['counts']}")
    for line in result["not_same"][:20]:
        print("  ", line)
