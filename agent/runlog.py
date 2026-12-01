"""The run log: one JSON object per line, one file per run, written by exactly one writer.

A stranger should be able to follow a run from this file alone: the input, the plan, every model call
and tool call with its input and output, the final output, and the time and tokens it cost.
`python -m agent show <file>` prints the same events as plain text.
"""
import datetime
import json
import threading
import time
from pathlib import Path


class RunLog:
    def __init__(self, run_id: str, folder: Path):
        folder.mkdir(parents=True, exist_ok=True)
        self.run_id = run_id
        self.path = folder / f"{run_id}.jsonl"
        self._file = open(self.path, "a", encoding="utf-8", newline="\n")
        self._lock = threading.Lock()
        self._t0 = time.perf_counter()
        self._seq = 0
        self.records = []  # the same events, kept in memory so the run can count its own totals

    def event(self, kind: str, **fields) -> dict:
        with self._lock:  # one line is written whole, in order
            self._seq += 1
            record = {"run": self.run_id, "seq": self._seq,
                      "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
                      "ms": round((time.perf_counter() - self._t0) * 1000), "kind": kind, **fields}
            self._file.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
            self._file.flush()
            self.records.append(record)
        return record

    def close(self) -> None:
        self._file.close()


def read(path) -> list:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def _short(text: str, limit: int = 300) -> str:
    text = text if len(text) <= limit else text[:limit] + f" ... [{len(text)} characters]"
    return text.replace("\n", "\n         ")


def render(events: list) -> str:
    """The log as text a person reads top to bottom."""
    out = []
    for e in events:
        head = f"[{e['seq']:>2}] +{e['ms'] / 1000:6.2f}s  {e['kind']}"
        kind = e["kind"]
        if kind == "run_start":
            out += [f"RUN {e['run']}", f"question : {e['question']}", f"model    : {e['provider']} / {e['model']}",
                    f"data     : {e['snapshot']}   code: {e['code']}   mode: {e['mode']}", ""]
        elif kind == "model_call":
            out.append(f"{head}  step={e['step']}  tokens in/out={e['input_tokens']}/{e['output_tokens']}"
                       f"  {e['latency_ms']} ms{'  (replayed)' if e.get('replayed') else ''}")
            for part in e["request"]:
                out.append(f"       sent ({part['origin']}): " + _short(part["text"]))
            out.append("       got : " + _short(e["response"], 2000))
        elif kind == "model_retry":
            out.append(f"{head}  step={e['step']}  status={e['status']}  waited {e['wait_ms']} ms")
        elif kind == "plan":
            out.append(f"{head}  answerable={e['answerable']}  tables={e.get('tables')}")
            out.append(f"       {e.get('approach') or e.get('reason')}")
        elif kind == "tool_call":
            out.append(f"{head}  {e['tool']}  ok={e['ok']}  {e['latency_ms']} ms")
            out.append("       in : " + _short(json.dumps(e["input"], ensure_ascii=False), 1500))
            out.append("       out: " + _short(json.dumps(e["output"], ensure_ascii=False), 1500))
        elif kind == "gate":
            out.append(f"{head}  {e['check']}: {'passed' if e['passed'] else 'FAILED'}"
                       + (f"  -> {e['complaint']}" if e.get("complaint") else ""))
        elif kind == "final":
            out += ["", f"{head}  outcome={e['outcome']}", e["answer"]]
            if e.get("sql"):
                out += ["SQL:", e["sql"]]
        elif kind == "run_end":
            out += ["", f"{head}  outcome={e['outcome']}  time={e['total_ms']} ms  model calls={e['model_calls']}"
                        f"  tool calls={e['tool_calls']}  tokens in/out={e['input_tokens']}/{e['output_tokens']}"
                        f"  retries={e['retries']}"]
        else:
            rest = {a: b for a, b in e.items() if a not in ("run", "seq", "ts", "ms", "kind")}
            out.append(f"{head}  " + _short(json.dumps(rest, ensure_ascii=False), 500))
    return "\n".join(out)
