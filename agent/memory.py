"""Memory: queries from the agent's own runs whose answers were accepted.

The first two rounds of Phase 2 were a person reading logs and changing code. The durable part of that
work can be done by the agent: a run whose answer was accepted is a worked example of how these tables
join, and the log already holds it. `python -m agent learn` reads the logs and keeps one query per accepted
question. Nothing here is written by hand.

Two uses, both in agent/workflow.py, BOTH OFF IN THE SHIPPED AGENT (`--memory on` and `--memory examples`):
  the same question again   the accepted query runs again on today's data. No model call, so the same
                            question gets the same query every time. Built and tested; off because the brief
                            asks for one feature the logs argue for, and no log argued for this one: the
                            questions repeat in my batches only because I ran each three times.
  a new question            the accepted queries nearest to it are sent to the writer with the columns.
                            Measured on three question sets: no gain (RESULTS.md section 39).

"Nearest" is decided by structure first: the tables step 1 picked for the new question against the tables
each accepted query reads. A table nearly every query reads (the calendar) counts little; a table few read
counts a lot. The words the two questions share break ties. There is no embedding and no index: the
memory is small, and a lookup by table can be explained line by line in the log.

What "accepted" means. In this repository: the scorer marked the run correct against a reference answer
(the batches listed in memory/sources.json), or a person ran `python -m agent accept <log>`. On a real
lakehouse it would be a person's yes or a number that matches a certified report.

Privacy. An accepted query was written by the model and its question was typed by a user, so neither holds
anything the model was not sent before. They are still cleaned before they are sent again, because the
user who typed a value is not the user asking now: every quoted value in the query becomes '?', every long
number becomes ?, and every stored value in the question becomes <value>. A query that still contains a
stored value after that is left out of the memory. The same scan that checks every other request
(analysis/egress.py) checks this text.
"""
import json
import math
import os
import re

from . import config, privacy, runlog

SOURCES = config.ROOT / "memory" / "sources.json"    # which batches count as accepted (scorer verdicts)
ACCEPTED = config.ROOT / "memory" / "accepted.jsonl"  # runs a person accepted by hand, one log path per line
BUILT = config.LAKE / os.environ.get("AGENT_MEMORY", "memory.json")  # built by `python -m agent learn`, local
EXAMPLES = 3                                          # accepted queries sent with one question, at most
BUDGET = 3600                                         # characters of accepted queries sent with one question
FLOOR = 0.12                                          # below this likeness an accepted query is not sent
HEAD = ("Accepted queries. Every one of these answered an earlier question on this data, and the answer was "
        "accepted. Use them for how to join, which column carries what, and how this engine writes dates and "
        "ratios. The question in front of you is a different one: take its filters, its groups and its output "
        "columns from its own words, not from an example. A ? stands for a value that was removed; never "
        "write a ? yourself.")
COMMON = set("the and for with that this from have has had were was are our all any each per how many much what "
             "which who whose when where than then into over under between during across show list give find "
             "number total did does not their its his her they them you your out there been being also only "
             "made make more most least".split())


def skeleton(sql: str) -> str:
    """The query with its values removed: every quoted value becomes '?', every number with a decimal point
    or four or more digits becomes ?. Names, joins, functions and small counts (LIMIT 10) stay."""
    out = re.sub(r"'(?:[^']|'')*'", "'?'", " ".join(sql.split()))  # on one line: layout is not content
    out = re.sub(r"(?<![A-Za-z_0-9.])(\d+\.\d+|\d{4,})(?![A-Za-z_0-9])", "?", out)
    # A year inside a name the model made up (total_2001) came from an earlier question too. The scan found
    # these in the examples experiment; my first rule had only looked at numbers that stand alone.
    return re.sub(r"\d{4,}", "N", out)


def mask_question(text: str, stored_values) -> str:
    """The question with stored values and long numbers removed, by the rule of agent/privacy.py."""
    for value in sorted(privacy.whole_word_hits(text, stored_values), key=len, reverse=True):
        text = re.sub(rf"(?<![A-Za-z0-9_]){re.escape(value)}(?![A-Za-z0-9_])", "<value>", text)
    return re.sub(r"\d[\d,]*\.\d+|\d[\d,]{3,}", "#", text)


def tables_in(sql: str, tables) -> list:
    """Tables of the lakehouse that the query names."""
    lowered = sql.lower()
    return sorted(t for t in tables if re.search(rf"(?<![a-z_0-9]){re.escape(t)}(?![a-z_0-9])", lowered))


def _words(text: str) -> set:
    return {w for w in re.findall(r"[a-z]{3,}", text.lower()) if w not in COMMON}


def _plain(question: str) -> str:
    """What "the same question" is compared on: the question as typed, with runs of spaces made one.
    The first version compared only letters and digits in lower case. A reviewer of the finished work showed
    what that does: "more than -5.0" and "less than 5.0" written with > and < lost their signs and became one
    question, and the second would have been answered with the query of the first, labelled as the same
    question. In no log. A reused answer is only safe when nothing at all was read differently."""
    return " ".join(question.split())


def from_log(path, question_id: str, tables, stored_values):
    """One accepted run as a memory entry, or None when the run holds no query."""
    events = runlog.read(path)
    final = next((e for e in events if e["kind"] == "final"), None)
    checked = [e for e in events if e["kind"] == "tool_call" and e["tool"] == "sql_check" and e["ok"]]
    if not final or final["outcome"] != "answered" or not checked:
        return None
    sql = checked[-1]["input"]["sql"]  # as the model wrote it; the query that ran may hold a stored spelling
    return {"id": question_id, "source": f"{path.parent.name}/{path.name}", "question": events[0]["question"],
            "asked": mask_question(events[0]["question"], stored_values), "tables": tables_in(sql, tables),
            "sql": sql, "skeleton": skeleton(sql), "fingerprint": final.get("fingerprint")}


def learn(tables: dict, stored_values: set = None, batches: list = None) -> dict:
    """Read the accepted runs and write lake/memory.json. One entry per question: the first accepted run.
    `batches` replaces the list in memory/sources.json (used by the experiments, with AGENT_MEMORY=<file>)."""
    if stored_values is None:
        stored_values = privacy.lake_text_values(set(tables) | {c["name"] for t in tables.values() for c in t["columns"]})
    sources = json.loads(SOURCES.read_text(encoding="utf-8")) if SOURCES.exists() else {"accepted_batches": []}
    if batches:
        sources = {"accepted_batches": batches}
    if privacy.whole_word_hits(HEAD, stored_values):  # my first wording held three: "tables", "Each", "All"
        raise ValueError(f"memory not built: the fixed text sent with it contains stored values: "
                         f"{privacy.whole_word_hits(HEAD, stored_values)}. Reword HEAD in agent/memory.py.")
    accepted, runs_read = {}, 0
    for batch in sources["accepted_batches"]:
        results = config.RUNS / batch / "results.jsonl"
        for line in results.read_text(encoding="utf-8").splitlines() if results.exists() else []:
            row = json.loads(line)
            runs_read += 1
            if row["verdict"] == "correct":
                accepted.setdefault(row["id"], config.RUNS / batch / row["log"])
    for line in ACCEPTED.read_text(encoding="utf-8").splitlines() if ACCEPTED.exists() else []:
        if line.strip() and (config.ROOT / line.strip()).exists():
            path = config.ROOT / line.strip()
            accepted.setdefault(path.stem, path)
    entries, left_out = [], []
    for question_id, path in accepted.items():
        entry = from_log(path, question_id, tables, stored_values)
        if entry is None or not entry["tables"]:
            continue
        # The rule of this memory: nothing in the text that can be sent may be a stored value.
        if privacy.whole_word_hits(entry["asked"] + "\n" + entry["skeleton"], stored_values):
            left_out.append(question_id)
            continue
        entries.append(entry)
    built = {"entries": entries, "runs_read": runs_read, "left_out_for_a_stored_value": left_out,
             "batches": sources["accepted_batches"]}
    BUILT.write_text(json.dumps(built, indent=1), encoding="utf-8")
    return built


def summary(built: dict) -> str:
    text = (f"memory: {len(built['entries'])} accepted queries, one per question, from {built['runs_read']} scored "
            f"runs in {len(built['batches'])} batches")
    if built["left_out_for_a_stored_value"]:
        text += f"; {len(built['left_out_for_a_stored_value'])} left out because a stored value was still in the text"
    return text


class Memory:
    """Read-only view of lake/memory.json and the two lookups the workflow uses."""

    def __init__(self, tables: dict, built: dict = None, send_examples: bool = False):
        data = built if built is not None else json.loads(BUILT.read_text(encoding="utf-8"))
        self.send_examples = send_examples  # False: only the same question again uses the memory
        # an entry is usable only on a lakehouse that has its tables (the renamed twin has none of them)
        self.entries = [e for e in data["entries"] if set(e["tables"]) <= set(tables)]
        count = len(self.entries) or 1
        seen_tables, seen_words = {}, {}
        for e in self.entries:
            e["words"] = _words(e["asked"])
            for t in e["tables"]:
                seen_tables[t] = seen_tables.get(t, 0) + 1
            for w in e["words"]:
                seen_words[w] = seen_words.get(w, 0) + 1
        # rare things weigh more: a table or a word that every entry has says nothing about likeness
        self._table_weight = lambda t: math.log(1 + count / seen_tables.get(t, 0.5))
        self._word_weight = lambda w: math.log(1 + count / seen_words.get(w, 0.5))
        self._by_text = {_plain(e["question"]): e for e in self.entries}

    def exact(self, question: str, leave_out: str = None):
        """The accepted query for this very question, if there is one."""
        entry = self._by_text.get(_plain(question))
        return entry if entry and entry["id"] != leave_out else None

    @staticmethod
    def _likeness(a: set, b: set, weight) -> float:
        both, either = a & b, a | b
        return sum(map(weight, both)) / sum(map(weight, either)) if both else 0.0

    def nearest(self, question: str, tables: list, leave_out: str = None) -> list:
        """The accepted queries most like this question: by the tables they read, then by shared words.
        `leave_out` hides one entry, so that a question is never helped by its own accepted answer when the
        agent is being measured."""
        asked, picked, scored = _words(question), set(tables), []
        for e in self.entries:
            if e["id"] == leave_out or not picked & set(e["tables"]):
                continue
            by_tables = self._likeness(picked, set(e["tables"]), self._table_weight)
            by_words = self._likeness(asked, e["words"], self._word_weight)
            scored.append((round(0.5 * by_tables + 0.5 * by_words, 4), e))
        chosen, used = [], 0
        for score, e in sorted(scored, key=lambda pair: (-pair[0], pair[1]["id"])):
            size = len(e["asked"]) + len(e["skeleton"])
            if score < FLOOR or len(chosen) == EXAMPLES:
                break
            if used + size > BUDGET:  # a long query does not push the short ones out
                continue
            chosen.append({"entry": e["id"], "source": e["source"], "likeness": score, "tables": e["tables"],
                           "asked": e["asked"], "skeleton": e["skeleton"]})
            used += size
        return chosen

    @staticmethod
    def render(found: list) -> str:
        """The text that is sent to the model."""
        blocks = [f"{n}. Question: {f['asked']}\n   Query: {f['skeleton']}" for n, f in enumerate(found, 1)]
        return HEAD + "\n\n" + "\n\n".join(blocks)


def attach(catalog, on: bool = True, send_examples: bool = False):
    """Give a Catalog its memory (catalog.memory), or None to run without one."""
    catalog.memory = Memory(catalog.tables, send_examples=send_examples) if on and BUILT.exists() else None
    if catalog.memory is not None and not catalog.memory.entries:
        catalog.memory = None
    return catalog
