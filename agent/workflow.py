"""The agent: six fixed steps with a check after each. Only steps 1 and 3 call the model.

  1 pick tables  model  reads the question and the table list; picks tables or says "cannot answer"
  2 look up      code   fetches the column cards of the picked tables from the catalog
  3 plan + SQL   model  with the columns in view, states a plan and writes one SELECT
  4 check        code   the engine plans the query read-only, then literals.py checks that the text values
                        in it exist in the data; a failure goes back to step 3 as a complaint
  5 run          code   runs the query, then runs it again and compares the two results
  6 answer       code   formats the result. No model call here: the model never sees a row or a result.

In Phase 1 the plan was written in step 1, before any column had been looked up. The logs showed 30 of 59
plans naming real columns they had never been sent (recited from the public benchmark) and 59 names that do
not exist; the query writer then followed those plans (a store's manager where the item's was meant).
The plan now comes after the lookup, so it can only be made from what was retrieved.
"""
import datetime
import hashlib
import re
import subprocess
import time

from . import checks, config, literals
from .llm import LLM, parse_json
from .runlog import RunLog

PICK_PROMPT = (config.PROMPTS / "pick_tables.txt").read_text(encoding="utf-8")
WRITE_PROMPT = (config.PROMPTS / "write_sql.txt").read_text(encoding="utf-8")
PROMPT_VERSION = hashlib.sha256((PICK_PROMPT + WRITE_PROMPT).encode()).hexdigest()[:8]


def _code_version() -> str:
    def git(*args):
        return subprocess.run(["git", *args], cwd=config.ROOT, capture_output=True, text=True).stdout.strip()
    # Tracked files only. Phase 1 counted untracked files too, so the new log file of the run itself made
    # every run say "+dirty" (36 of 36) even on a clean checkout.
    changed = git("status", "--porcelain", "--untracked-files=no")
    return (git("rev-parse", "--short", "HEAD") or "no-git") + ("+dirty" if changed else "")


CODE_VERSION = _code_version()  # read once, when the code is loaded: it names the code that is running


def clean_error(error: str, sql: str, names: set) -> str:
    """For an error raised while a query was RUNNING. Such an error can quote a cell value. Before it goes
    back to the model, hide every quoted piece and every long number unless it is a catalog name or a whole
    word or quoted value of the model's own query (in either letter case: the engine lowercases names).
    Whole pieces only: a cell value that merely sits inside a longer word of the query is hidden."""
    text = error.strip()[:600]
    own = set(re.findall(r"'([^']*)'", sql)) | set(re.findall(r"[A-Za-z_][A-Za-z_0-9.]*|\d[\d.]*", sql))
    own |= {word.lower() for word in own}

    def hide_quoted(match):
        inner = match.group(2)
        return match.group(0) if inner in names or inner in own else f"{match.group(1)}<hidden>{match.group(1)}"

    text = re.sub(r"(['\"`])(.*?)\1", hide_quoted, text)
    return re.sub(r"\b\d[\d.,]{2,}\b", lambda m: m.group(0) if m.group(0) in own else "<number>", text)


def explain_rejection(error: str) -> str:
    """For an error raised while a query was only PLANNED. No data has been read at that point, so the
    error can name nothing but the query's own words and the engine's vocabulary, and it goes to the model
    whole. Until the second question set this text went through clean_error too. The logs showed the cost:
    "Invalid function 'date_diff'. Did you mean 'date_bin'?" reached the model as "Did you mean '<hidden>'?",
    and once as "Invalid function '<hidden>'", so the model sent the same function again and the run failed
    after three tries (runs/set2_final_r1, s08 and s11).
    When the engine does not know a function, the functions it does have with a similar name are added."""
    text = error.strip()[:600]
    unknown = re.search(r"Invalid function '([^']+)'", text)
    if unknown:
        from .engine import function_names
        name = unknown.group(1).lower()
        words = [w for w in re.split(r"[_\W]+", name) if len(w) >= 3]
        similar = [f for f in function_names() if any(w in f for w in words) or f[:4] == name[:4]][:25]
        if similar:
            text += " Functions this engine has with a similar name: " + ", ".join(similar) + "."
    return text


def render_answer(result: dict) -> str:
    columns, rows, count = result["columns"], result["rows"], result["row_count"]
    if count == 0:
        return "The query returned no rows."
    if count == 1 and len(columns) == 1:
        return f"{columns[0]} = {rows[0][0]}"
    shown = rows[:20]
    lines = [" | ".join(columns)] + [" | ".join("" if v is None else str(v) for v in row) for row in shown]
    return "\n".join(lines) + f"\n({count} rows" + (f", first {len(shown)} shown)" if count > len(shown) else ")")


def _tool(log, step: str, name: str, tool_input: dict, call):
    """Call a tool and log its input and output. A long result is logged as its first 20 rows plus its
    row count and fingerprint; the full result (up to ROW_CAP rows) is kept once, in the final event."""
    started = time.perf_counter()
    output = call()
    ok = not (isinstance(output, dict) and output.get("ok") is False)
    shown = output
    if isinstance(output, dict) and len(output.get("rows", [])) > 20:
        shown = {**output, "rows": output["rows"][:20], "rows_logged": f"first 20 of {output['row_count']}"}
    log.event("tool_call", step=step, tool=name, input=tool_input, output=shown, ok=ok,
              latency_ms=round((time.perf_counter() - started) * 1000))
    return output


def _steps(question: str, llm: LLM, sandbox, catalog, log: RunLog, leave_out: str = None) -> dict:
    ask = {"role": "user", "origin": "user", "text": "Question: " + question}
    layer = getattr(catalog, "layer", None)  # the context layer, or None for the catalog-only agent
    memory = getattr(catalog, "memory", None)  # accepted queries from earlier runs (agent/memory.py), or None

    # 0 the same question again: run the accepted query on today's data. No model call.
    known = memory.exact(question, leave_out) if memory else None
    if known:
        _tool(log, "memory", "memory_same_question", {"question": question},
              lambda: {"entry": known["id"], "source": known["source"], "sql": known["sql"]})
        log.event("plan", answerable=True, tables=known["tables"], attempt=1,
                  approach=f"This question was answered before and the answer was accepted ({known['source']}). "
                           "Run that query again on today's data. No model call.")
        final, complaint, _ = _check_and_run(known["sql"], question, sandbox, catalog, log, False)
        if final:
            final["answer"] += ("\nNote: this is the query accepted for the same question in an earlier run "
                                f"({known['source']}), run again now. No model was called.")
            return {**final, "from_memory": known["source"]}
        # the data or the engine changed under the accepted query: answer the question the long way
        log.event("gate", step="memory", check="accepted_query_still_passes", passed=False, complaint=complaint)

    # 1 pick tables
    parts = [{"role": "system", "origin": "static", "text": PICK_PROMPT}, ask,
             # with the context layer each table comes with one reviewed sentence on what a row of it is
             {"role": "user", "origin": "context" if layer else "catalog",
              "text": "Tables:\n" + (layer.table_list() if layer else catalog.table_list())}]
    tables, shown_every_column = None, False
    for _ in range(3):
        pick = parse_json(llm.chat(log, "pick_tables", parts))
        if isinstance(pick, dict) and pick.get("answerable") is False:
            reason = str(pick.get("reason", "no reason given"))
            if not shown_every_column:
                # "The lakehouse cannot answer" is a claim about every column, made here by a model that has
                # seen none. It stands only after the model has been shown every column name. See REFUSAL below.
                shown_every_column = True
                log.event("gate", step="pick_tables", check="refusal_made_with_every_column_in_view", passed=False,
                          complaint=reason)
                names = _tool(log, "lookup", "column_index", {"why": "the model said no table can answer"},
                              catalog.column_index)
                parts = parts + [{"role": "user", "origin": "model", "text": "Your previous reply:\n" + reason},
                                 {"role": "user", "origin": "catalog", "text": "Every column of every table:\n" + names},
                                 {"role": "user", "origin": "validator", "text": REFUSAL}]
                continue
            log.event("gate", step="pick_tables", check="refusal_made_with_every_column_in_view", passed=True)
            log.event("plan", answerable=False, tables=[], reason=reason)
            return {"outcome": "refused", "answer": "Cannot answer: " + reason}
        tables = pick.get("tables") if isinstance(pick, dict) else None
        unknown = [t for t in tables or [] if t not in catalog.tables]
        if tables and not unknown:
            log.event("gate", step="pick_tables", check="picked_tables_exist", passed=True)
            break
        complaint = (NO_SUCH.format(names=unknown) if unknown else NOT_JSON)
        log.event("gate", step="pick_tables", check="picked_tables_exist", passed=False, complaint=complaint)
        parts = parts + [{"role": "user", "origin": "validator", "text": complaint}]
        tables = None
    if tables is None:
        return {"outcome": "failed", "answer": "Failed: the model did not pick usable tables."}

    last_complaint, asked_about_values = None, False
    for lookup_round in (1, 2):
        # 2 look up the columns of the picked tables
        if layer:  # columns with where they point and what they mean, then the notes that apply to these tables
            cards = _tool(log, "lookup", "context_lookup", {"tables": tables},
                          lambda: layer.cards(tables) + "\n\nNotes:\n- " + "\n- ".join(layer.notes_for(tables)))
        else:
            cards = _tool(log, "lookup", "catalog_lookup", {"tables": tables}, lambda: catalog.cards(tables))

        # 3 plan + SQL, 4 check, 5 run. A failed check sends the complaint back to step 3.
        parts = [{"role": "system", "origin": "static", "text": WRITE_PROMPT}, ask,
                 {"role": "user", "origin": "context" if layer else "catalog", "text": "Columns:\n" + cards}]
        # 2b the accepted queries nearest to this question, by the tables just picked
        examples = (_tool(log, "lookup", "memory_lookup", {"question": question, "tables": tables},
                          lambda: memory.nearest(question, tables, leave_out))
                    if memory and memory.send_examples else [])  # an experiment, off by default: see memory.py
        if examples:
            parts.append({"role": "user", "origin": "memory", "text": memory.render(examples)})
        more_tables = []
        for attempt in range(1 + config.MAX_SQL_RETRIES):
            draft = parse_json(llm.chat(log, "write_sql", parts))
            sql = draft.get("sql") if isinstance(draft, dict) else None
            if isinstance(draft, dict):
                log.event("plan", answerable=sql is not None, tables=tables, approach=str(draft.get("plan", "")),
                          attempt=attempt + 1)
            if isinstance(draft, dict) and "sql" in draft and sql is None:
                # Step 1 picks tables from their names alone and sometimes leaves one out (set2 s07: the address
                # table). If the writer says what is missing and names a table or column the lakehouse has,
                # that table is looked up and the writer is asked once more. One extra lookup at most.
                said = str(draft.get("plan", ""))
                more_tables = [t for t in _named_tables(said, catalog) if t not in tables] if lookup_round == 1 else []
                if more_tables:
                    log.event("gate", step="lookup", check="writer_has_the_tables_it_needs", passed=False,
                              complaint=said, added=more_tables)
                    tables = tables + more_tables
                    break
                return {"outcome": "refused", "answer": "Cannot answer: " + (said or "no reason given")}
            if not isinstance(sql, str) or not sql.strip():
                sql = ""
                complaint = _fail(log, "write_sql", "reply_has_sql", NOT_JSON)
            else:
                sql = sql.strip().rstrip(";")
                final, complaint, asked = _check_and_run(sql, question, sandbox, catalog, log, not asked_about_values)
                asked_about_values = asked_about_values or asked
                if final:
                    return final
            if complaint == last_complaint:  # the logs show the same failure three times in a row (set2, s29)
                complaint += SAME_AGAIN
            else:
                last_complaint = complaint
            parts = parts + [{"role": "user", "origin": "model", "text": "Your previous query:\n" + sql},
                             {"role": "user", "origin": "validator", "text": complaint + FIX_IT}]
        if not more_tables:
            break
    return {"outcome": "failed", "answer": "Failed: no query passed the checks after "
                                           f"{1 + config.MAX_SQL_RETRIES} attempts."}


# Third round of Phase 2. With the context layer, step 1 reads one sentence per table on what a row of it
# is. The logs of the shipped agent showed what the model made of a sentence that does not mention something:
# "No table in the list contains a manager identifier" (set 1, q07; the item table has i_manager_id, and its
# sentence names brand, manufacturer, category, class, color, size, units and price). Every needless refusal
# of the shipped agent was made at step 1 (13 of 13 on four question sets), and no version before the context
# layer ever refused needlessly there (0 of 15): q07 went from right in 3 of 3 runs to refused in 3 of 3.
# A true sentence had been read as a complete one. It is the first guard's mistake from the other side: that
# one took a value that is not in the data for a spelling mistake; here a column that is not in the
# description was taken for a column that is not in the data.
REFUSAL = ("You said the lakehouse cannot answer this, and you had not been shown any column: the list above says "
           "in one sentence what a row is, it does not say everything that is stored. Every column name is now "
           "above. Check your reason against them. If a column records the very thing you said was missing, "
           "reply with answerable=true and what to look up. A column that is only related to it does not count "
           "(a list of employees does not tell you what they are paid): then repeat answerable=false with the "
           "reason.")
# The first wording of that text ended "If some column could hold what the question asks for, reply with the
# tables to look up", and the table prompt had gained the hint "when a table could plausibly hold what is
# asked, pick it". The logs of that version (runs/set1_r3_*, set2_r3_*) showed what "could" costs: all 13
# needless refusals were gone, and 6 runs answered a question the lakehouse cannot answer. "How many people
# visited our website" was first refused, correctly; shown the column names, the model found
# web_page.wp_customer_sk, counted pages as visits and answered 0 (q31, 2 of 3 runs). "Days until an order
# reached the customer's door" was answered with the ship date (s39, 3 of 3 runs). The hint is removed and
# the check now asks for the very thing that was said to be missing.
# Both wordings also said "reply with the tables to look up". The privacy scan flagged every request that
# carried them: "tables" is a stored value in this data (RESULTS.md section 43). It is my word and not a
# cell, and the scan cannot know that, which is the point of the scan. The word is gone, and
# tests/test_privacy.py now reads every text this file can send for stored values.


NO_SUCH = "These do not exist: {names}. Choose only from the list."
NOT_JSON = "The reply was not the JSON form asked for."
SAME_AGAIN = " This is the same failure as on the last attempt: the same approach will fail again."
FIX_IT = " Fix it and reply in the same JSON form."
REJECTED, FAILED_RUNNING = "The engine rejected the query: ", "The query failed while running: "
FIXED_TEXTS = (REFUSAL, NO_SUCH, NOT_JSON, SAME_AGAIN, FIX_IT, REJECTED, FAILED_RUNNING)  # all that code writes itself


def _named_tables(text: str, catalog) -> list:
    """Tables of the lakehouse that a text names, directly or through one of their columns."""
    words = set(re.findall(r"[a-z_][a-z_0-9]*", text.lower()))
    return [name for name, info in sorted(catalog.tables.items())
            if name in words or any(c["name"] in words for c in info["columns"])]


def _fail(log, step: str, check: str, complaint: str) -> str:
    log.event("gate", step=step, check=check, passed=False, complaint=complaint)
    return complaint


def _check_and_run(sql: str, question: str, sandbox, catalog, log, may_ask_about_values: bool):
    """Steps 4 and 5 for one query. Returns (final answer, None, False) or (None, complaint for the model,
    whether that complaint was the guard's one question about absent values)."""
    names, layer = catalog.names(), getattr(catalog, "layer", None)
    checked = _tool(log, "check", "sql_check", {"sql": sql}, lambda: sandbox.check(sql))
    if not checked["ok"]:
        return None, _fail(log, "check", "engine_accepts_read_only_query",
                           REJECTED + explain_rejection(checked["error"])), False
    log.event("gate", step="check", check="engine_accepts_read_only_query", passed=True)

    # The guard: are the text values in the query stored in the data? Checked here, never shown to the model.
    guard = _tool(log, "check", "text_value_check", {"sql": sql},
                  lambda: literals.check(sql, catalog, sandbox, layer.book if layer else None, question))
    absent = guard["absent"]
    if (guard["missing"] or guard["misused"]) and may_ask_about_values:  # asked once per run; see literals.py
        return None, _fail(log, "check", "text_values_exist_in_data",
                           literals.complaint(guard["missing"], guard["misused"])), True
    absent = absent + [{**m, "why": "still absent after the model was asked once"} for m in guard["missing"]]
    log.event("gate", step="check", check="text_values_exist_in_data", passed=True, repaired=len(guard["repairs"]),
              absent=len(absent))
    model_sql, sql = sql, guard["sql"]  # sql may now hold a stored spelling; model_sql is what the model wrote

    result = _tool(log, "run", "run_sql", {"sql": sql}, lambda: sandbox.run(sql))
    if not result["ok"]:  # the error is cleaned against the model's own query, never the repaired one
        return None, _fail(log, "run", "query_runs",
                           FAILED_RUNNING + clean_error(result["error"], model_sql, names)), False
    again = _tool(log, "run", "run_sql_again", {"sql": sql}, lambda: sandbox.run(sql))
    same = again.get("fingerprint") == result["fingerprint"]
    log.event("gate", step="run", check="second_run_gives_same_result", passed=same)
    notes = [f"Note: '{r['value']}' was read as the stored value '{r['stored']}' ({r['table']}.{r['column']})."
             for r in guard["repairs"]] + literals.explain_absent(absent)
    if not same:
        notes.append("Warning: a second run of this query returned a different result, so this answer may not "
                     "repeat (for example a top-N cut through tied rows).")
    # What the query did to rows (left out, multiplied, versions counted). For the user; see checks.py.
    warnings = (_tool(log, "review", "row_review", {"sql": sql}, lambda: checks.review(sql, catalog, layer))
                if layer else [])
    notes += [w["text"] for w in warnings]
    return {"outcome": "answered", "answer": "\n".join([render_answer(result)] + notes), "sql": sql,
            "columns": result["columns"], "rows": result["rows"], "row_count": result["row_count"],
            "fingerprint": result["fingerprint"], "second_run_same": same, "repairs": guard["repairs"],
            "absent_values": absent, "warnings": warnings}, None, False


def answer(question: str, llm: LLM, sandbox, catalog, runs_dir=config.RUNS, label: str = "",
           steps=None, mode: str = "steps", leave_out: str = None) -> dict:
    """Run one question end to end and write its log. Returns the final event plus the log path.
    `leave_out` names one memory entry that this run may not use (the measured question's own answer)."""
    if steps is None:
        def steps(*args):
            return _steps(*args, leave_out=leave_out)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")[:-3]  # to the millisecond: ids never collide
    run_id = f"{stamp}-{label or hashlib.sha256(question.encode()).hexdigest()[:6]}"
    log = RunLog(run_id, runs_dir)
    sentence = config.OUTCOME_WITH_CONTEXT if getattr(catalog, "layer", None) else config.OUTCOME
    log.event("run_start", question=question, outcome_sentence=sentence, snapshot=catalog.snapshot,
              provider=llm.provider, model=llm.model, mode=mode, prompts=PROMPT_VERSION, code=CODE_VERSION,
              context=getattr(catalog, "layer", None) is not None,
              sentences=not getattr(getattr(catalog, "layer", None), "profiled_only", False),
              arithmetic=bool(getattr(getattr(catalog, "layer", None), "show_arithmetic", False)
                              and getattr(catalog, "layer").data.get("arithmetic")),
              memory=_memory_mode(catalog), replay=llm.recording is not None)
    try:
        final = steps(question, llm, sandbox, catalog, log)
    except Exception as error:  # a run always ends with a final event, even when something breaks
        log.event("error", error=f"{type(error).__name__}: {error}")
        final = {"outcome": "failed", "answer": f"Failed: {type(error).__name__}: {error}"}
    final = log.event("final", **final)
    finish(log, final["outcome"])
    return {**final, "log": str(log.path)}


def _memory_mode(catalog):
    """What the log records about the memory: False, True (the same question again), or "examples"."""
    memory = getattr(catalog, "memory", None)
    return False if memory is None else "examples" if memory.send_examples else True


def finish(log: RunLog, outcome: str) -> None:
    """Totals for the run, counted from the events already written."""
    calls = [e for e in log.records if e["kind"] == "model_call"]
    log.event("run_end", outcome=outcome, total_ms=log.records[-1]["ms"],
              model_calls=len(calls), tool_calls=sum(e["kind"] == "tool_call" for e in log.records),
              input_tokens=sum(e["input_tokens"] for e in calls), output_tokens=sum(e["output_tokens"] for e in calls),
              retries=sum(e["kind"] == "model_retry" for e in log.records),
              failed_checks=sum(e["kind"] == "gate" and not e["passed"] for e in log.records))
    log.close()
