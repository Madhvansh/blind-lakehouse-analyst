"""Loads run logs as tables, so every number in the write-up is a SQL query run by the same engine as the data.

    python -m analysis.tables phase1 "SELECT verdict, count(*) FROM runs GROUP BY verdict"
    python -m analysis.tables phase1 phase2 --file analysis/cost_by_step.sql

Tables (one row per ...):
  runs         run: batch, id, set, category, expect, outcome, verdict, total_ms, tokens, counts
  model_calls  model call: step, tokens in/out/reasoning, latency_ms, attempts, characters sent, at_ms (clock time)
  sent_parts   labelled part of a request: step, origin (static/user/catalog/model/validator), chars, text
  tool_calls   tool call: step, tool, ok, latency_ms, sql, row_count, fingerprint, error
  gates        check: step, check, passed, complaint
  model_errors a model call that was given up: step, status, attempt, detail (the provider message)
  budget_waits wait for room in the shared token budget before a request is sent: step, wait_ms
  retries      provider retry: step, status, attempt, wait_ms, at_ms (clock time when the wait began)
"""
import argparse
import datetime
import json
import sys

import pyarrow as pa
from datafusion import SessionContext

from agent import config, runlog

S, I, B = pa.string(), pa.int64(), pa.bool_()
SCHEMAS = {
    "runs": [("batch", S), ("run", S), ("id", S), ("set", S), ("category", S), ("expect", S), ("question", S),
             ("mode", S), ("model", S), ("code", S), ("outcome", S), ("verdict", S), ("total_ms", I),
             ("model_calls", I), ("tool_calls", I), ("input_tokens", I), ("output_tokens", I), ("retries", I),
             ("failed_checks", I), ("sql", S), ("answer", S), ("row_count", I), ("fingerprint", S)],
    "model_calls": [("batch", S), ("run", S), ("id", S), ("seq", I), ("ms", I), ("at_ms", I), ("step", S), ("input_tokens", I),
                    ("output_tokens", I), ("reasoning_tokens", I), ("latency_ms", I), ("attempts", I),
                    ("sent_chars", I), ("response", S)],
    "sent_parts": [("batch", S), ("run", S), ("id", S), ("seq", I), ("step", S), ("origin", S), ("chars", I),
                   ("text", S)],
    "tool_calls": [("batch", S), ("run", S), ("id", S), ("seq", I), ("ms", I), ("step", S), ("tool", S), ("ok", B),
                   ("latency_ms", I), ("sql", S), ("row_count", I), ("fingerprint", S), ("error", S)],
    "gates": [("batch", S), ("run", S), ("id", S), ("seq", I), ("step", S), ("check", S), ("passed", B),
              ("complaint", S)],
    "retries": [("batch", S), ("run", S), ("id", S), ("seq", I), ("at_ms", I), ("step", S), ("status", S),
                ("attempt", I), ("wait_ms", I)],
    "model_errors": [("batch", S), ("run", S), ("id", S), ("seq", I), ("step", S), ("status", S), ("attempt", I),
                     ("detail", S)],
    "budget_waits": [("batch", S), ("run", S), ("id", S), ("seq", I), ("step", S), ("wait_ms", I)],
}


def load(batches: list) -> SessionContext:
    rows = {name: [] for name in SCHEMAS}
    for batch in batches:
        folder = config.RUNS / batch
        results = {}
        if (folder / "results.jsonl").exists():
            for line in (folder / "results.jsonl").read_text(encoding="utf-8").splitlines():
                record = json.loads(line)
                results[record["log"]] = record
        for path in sorted(folder.glob("*.jsonl")):
            if path.name == "results.jsonl":
                continue
            events = runlog.read(path)
            start, scored = events[0], results.get(path.name, {})
            final = next((e for e in events if e["kind"] == "final"), {})
            end = events[-1] if events[-1]["kind"] == "run_end" else {}
            key = {"batch": batch, "run": start["run"], "id": scored.get("id")}
            rows["runs"].append({**key, **{k: scored.get(k) for k in ("set", "category", "expect", "verdict")},
                                 "question": start["question"], "mode": start["mode"], "model": start["model"],
                                 "code": start["code"], "outcome": final.get("outcome"),
                                 **{k: end.get(k) for k in ("total_ms", "model_calls", "tool_calls", "input_tokens",
                                                            "output_tokens", "retries", "failed_checks")},
                                 "sql": final.get("sql"), "answer": final.get("answer"),
                                 "row_count": final.get("row_count"), "fingerprint": final.get("fingerprint")})
            for e in events:
                at = {**key, "seq": e["seq"], "step": e.get("step")}
                at_ms = round(datetime.datetime.fromisoformat(e["ts"]).timestamp() * 1000)  # when the event was written
                if e["kind"] == "model_call":
                    rows["model_calls"].append({**at, "ms": e["ms"], "at_ms": at_ms, "input_tokens": e["input_tokens"],
                                                "output_tokens": e["output_tokens"],
                                                "reasoning_tokens": e.get("reasoning_tokens") or 0,
                                                "latency_ms": e["latency_ms"], "attempts": e["attempts"],
                                                "sent_chars": sum(len(p["text"]) for p in e["request"]),
                                                "response": e["response"]})
                    for part in e["request"]:
                        rows["sent_parts"].append({**at, "origin": part["origin"], "chars": len(part["text"]),
                                                   "text": part["text"]})
                elif e["kind"] == "tool_call":
                    out = e["output"] if isinstance(e["output"], dict) else {}
                    rows["tool_calls"].append({**at, "ms": e["ms"], "tool": e["tool"], "ok": e["ok"],
                                               "latency_ms": e["latency_ms"], "sql": e["input"].get("sql"),
                                               "row_count": out.get("row_count"),
                                               "fingerprint": out.get("fingerprint"), "error": out.get("error")})
                elif e["kind"] == "gate":
                    rows["gates"].append({**at, "check": e["check"], "passed": e["passed"],
                                          "complaint": e.get("complaint")})
                elif e["kind"] == "model_error":
                    rows["model_errors"].append({**at, "status": str(e["status"]), "attempt": e.get("attempt"),
                                                 "detail": e.get("detail")})
                elif e["kind"] == "budget_wait":
                    rows["budget_waits"].append({**at, "wait_ms": e["wait_ms"]})
                elif e["kind"] == "model_retry":
                    rows["retries"].append({**at, "at_ms": at_ms, "status": str(e["status"]), "attempt": e.get("attempt"),
                                            "wait_ms": e["wait_ms"]})
    ctx = SessionContext()
    for name, fields in SCHEMAS.items():
        # One record batch per table, even when it has no rows (a batch with no retries is a normal case).
        ctx.register_record_batches(name, [[pa.RecordBatch.from_pylist(rows[name], schema=pa.schema(fields))]])
    return ctx


def show(ctx: SessionContext, sql: str) -> str:
    table = ctx.sql(sql).to_arrow_table()
    cells = [[("" if v is None else str(v)) for v in row.values()] for row in table.to_pylist()]
    widths = [max(len(c), *(len(r[i]) for r in cells)) if cells else len(c) for i, c in enumerate(table.column_names)]
    lines = ["  ".join(c.ljust(w) for c, w in zip(table.column_names, widths)),
             "  ".join("-" * w for w in widths)]
    lines += ["  ".join(v.ljust(w) for v, w in zip(row, widths)) for row in cells]
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="SQL over run logs")
    parser.add_argument("args", nargs="+", help="batch names, then one SQL string (or use --file)")
    parser.add_argument("--file")
    parsed = parser.parse_args()
    if parsed.file:
        batches, sql = parsed.args, open(parsed.file, encoding="utf-8").read()
    else:
        batches, sql = parsed.args[:-1], parsed.args[-1]
    sys.stdout.reconfigure(encoding="utf-8")
    print(show(load(batches), sql))
