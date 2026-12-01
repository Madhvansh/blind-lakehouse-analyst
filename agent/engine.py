"""Runs SQL on the lakehouse: read-only, in a separate process, with a row cap and a time limit.

Why a separate process: a query written by a model can be a cross join of two 288,000-row tables.
A thread cannot be stopped; a process can be killed. The parent never touches the data itself.
"""
import datetime
import decimal
import hashlib
import json
import multiprocessing as mp
import time
from pathlib import Path

from . import config


def canon(value):
    """One fixed form per value, so the same result always gives the same fingerprint."""
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, decimal.Decimal):
        return str(value)
    if isinstance(value, float):
        return float(f"{value:.10g}") if value == value and abs(value) != float("inf") else str(value)
    if isinstance(value, (datetime.date, datetime.datetime, datetime.time)):
        return value.isoformat()
    return str(value)


def fingerprint(columns: list, rows: list) -> str:
    """Hash of the result with rows sorted, so row order the query did not ask for cannot change it."""
    body = json.dumps({"columns": columns, "rows": sorted(json.dumps(r) for r in rows)})
    return hashlib.sha256(body.encode()).hexdigest()[:16]


_FUNCTIONS = None


def function_names() -> list:
    """Every SQL function this engine has, asked from the engine itself. No table is loaded for this."""
    global _FUNCTIONS
    if _FUNCTIONS is None:
        from datafusion import SessionConfig, SessionContext
        ctx = SessionContext(SessionConfig().with_information_schema(True))
        rows = ctx.sql("SELECT DISTINCT routine_name FROM information_schema.routines").to_arrow_table().to_pylist()
        _FUNCTIONS = sorted(r["routine_name"] for r in rows)
    return _FUNCTIONS


def _worker(conn, lake_dir: str) -> None:
    from datafusion import SessionConfig, SessionContext, SQLOptions

    ctx = SessionContext(SessionConfig().with_target_partitions(4))
    for file in sorted(Path(lake_dir).glob("*.parquet")):
        ctx.register_parquet(file.stem, str(file))
    read_only = SQLOptions().with_allow_ddl(False).with_allow_dml(False).with_allow_statements(False)
    while True:
        op, sql = conn.recv()
        started = time.perf_counter()
        try:
            frame = ctx.sql_with_options(sql, read_only)  # plans the query: unknown names, DDL and DML fail here
            if op == "check":
                out = {"ok": True, "columns": [f.name for f in frame.schema()]}
            else:
                table = frame.limit(config.HARD_CAP + 1).to_arrow_table()
                columns = table.column_names
                rows = [[canon(v) for v in row.values()] for row in table.to_pylist()]
                out = {"ok": True, "columns": columns, "row_count": len(rows),
                       "fingerprint": fingerprint(columns, rows), "rows": rows[:config.ROW_CAP],
                       "truncated": len(rows) > config.ROW_CAP}
        except BaseException as error:  # the worker must answer every request
            out = {"ok": False, "error": str(error)}
        out["ms"] = round((time.perf_counter() - started) * 1000)
        conn.send(out)


class Sandbox:
    """One worker process. Not shared between threads: each concurrent run owns its own Sandbox."""

    def __init__(self, lake_dir=config.LAKE):
        self.lake_dir = str(lake_dir)
        self._start()

    def _start(self) -> None:
        self.conn, child = mp.Pipe()
        self.proc = mp.Process(target=_worker, args=(child, self.lake_dir), daemon=True)
        self.proc.start()

    def _call(self, op: str, sql: str, timeout: float) -> dict:
        try:
            self.conn.send((op, sql))
            if self.conn.poll(timeout):
                return self.conn.recv()
            problem = f"timeout: the query did not finish in {timeout:g} seconds and was stopped"
        except (EOFError, OSError):
            problem = "engine stopped: the query process died"
        self.proc.kill()
        self.proc.join()
        self._start()
        return {"ok": False, "error": problem, "ms": round(timeout * 1000)}

    def check(self, sql: str) -> dict:
        return self._call("check", sql, config.QUERY_TIMEOUT_S)

    def run(self, sql: str, timeout: float = config.QUERY_TIMEOUT_S) -> dict:
        return self._call("run", sql, timeout)

    def close(self) -> None:
        self.proc.kill()
        self.proc.join()
