"""The baseline that the fixed steps are measured against: one model, a toolbox and a loop.

The model picks its next tool every turn and is sent the whole conversation so far. It is blind in the
same way as the fixed steps: run_sql returns only column names and a row count, or a cleaned error.
Used by `python -m evals.run --mode loop`. Not the shipped agent.
"""
import json

from . import config, workflow
from .llm import parse_json

LOOP_PROMPT = (config.PROMPTS / "loop.txt").read_text(encoding="utf-8")
MAX_TURNS = 12


def _loop(question: str, llm, sandbox, catalog, log) -> dict:
    parts = [{"role": "system", "origin": "static", "text": LOOP_PROMPT},
             {"role": "user", "origin": "user", "text": "Question: " + question}]
    names = catalog.names()

    def tell(origin: str, text: str) -> None:
        parts.append({"role": "user", "origin": origin, "text": text})

    for turn in range(MAX_TURNS):
        raw = llm.chat(log, "loop", parts)
        reply = parse_json(raw) or {}
        parts.append({"role": "assistant", "origin": "model", "text": raw})
        if turn == 0:
            log.event("plan", answerable=reply.get("tool") != "cannot_answer", tables=[],
                      approach=str(reply.get("plan", "")), reason=str(reply.get("reason", "")))
        tool = reply.get("tool")
        if tool == "cannot_answer":
            return {"outcome": "refused", "answer": "Cannot answer: " + str(reply.get("reason", "no reason given"))}
        if tool == "list_tables":
            tell("catalog", workflow._tool(log, "loop", "list_tables", {}, catalog.table_list))
        elif tool == "describe_tables":
            tables = reply.get("tables") or []
            unknown = [t for t in tables if t not in catalog.tables]
            if unknown or not tables:
                tell("validator", f"These tables do not exist: {unknown}. Call list_tables to see the names.")
            else:
                tell("catalog", workflow._tool(log, "loop", "catalog_lookup", {"tables": tables},
                                               lambda: catalog.cards(tables)))
        elif tool in ("run_sql", "final_answer") and isinstance(reply.get("sql"), str):
            sql = reply["sql"].strip().rstrip(";")
            result = workflow._tool(log, "loop", "run_sql", {"sql": sql}, lambda: sandbox.run(sql))
            if not result["ok"]:
                tell("validator", "The query failed: " + workflow.clean_error(result["error"], sql, names))
            elif tool == "run_sql":
                tell("validator", f"The query ran: columns {result['columns']}, {result['row_count']} rows.")
            else:
                again = workflow._tool(log, "loop", "run_sql_again", {"sql": sql}, lambda: sandbox.run(sql))
                same = again.get("fingerprint") == result["fingerprint"]
                log.event("gate", step="loop", check="second_run_gives_same_result", passed=same)
                return {"outcome": "answered", "answer": workflow.render_answer(result), "sql": sql,
                        "columns": result["columns"], "rows": result["rows"], "row_count": result["row_count"],
                        "fingerprint": result["fingerprint"], "second_run_same": same}
        else:
            tell("validator", "That is not one of the five tools. Reply with JSON choosing one tool.")
    return {"outcome": "failed", "answer": f"Failed: no final answer after {MAX_TURNS} turns."}


def answer(question: str, llm, sandbox, catalog, runs_dir=config.RUNS, label: str = "") -> dict:
    return workflow.answer(question, llm, sandbox, catalog, runs_dir, label, steps=_loop, mode="loop")
