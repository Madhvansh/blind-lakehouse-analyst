"""The memory of accepted queries. Needs the lakehouse and the memory: run `python -m agent setup` first."""
import json

import pytest

from agent import config, memory, privacy, runlog
from agent.context import attach
from agent.engine import Sandbox
from agent.lake import Catalog
from agent.llm import LLM
from agent.workflow import answer

pytestmark = pytest.mark.skipif(not memory.BUILT.exists(), reason="memory not built")


@pytest.fixture(scope="module")
def catalog():
    return memory.attach(attach(Catalog()))


@pytest.fixture(scope="module")
def stored(catalog):
    return privacy.lake_text_values(catalog.names())


def test_values_are_removed_from_a_query_and_names_are_not():
    sql = "SELECT s_state, SUM(ss_net_paid) / 100.0 AS paid_2001 FROM store_sales JOIN store ON ss_store_sk = s_store_sk " \
          "WHERE s_state = 'TN' AND d_year = 2001 AND note = 'it''s' GROUP BY s_state LIMIT 10"
    assert memory.skeleton(sql) == (
        "SELECT s_state, SUM(ss_net_paid) / ? AS paid_N FROM store_sales JOIN store ON ss_store_sk = s_store_sk "
        "WHERE s_state = '?' AND d_year = ? AND note = '?' GROUP BY s_state LIMIT 10")


def test_no_stored_value_is_in_any_text_the_memory_can_send(catalog, stored):
    """The claim of the outcome sentence, checked on every entry: no stored value, no quoted value, no long number."""
    for entry in catalog.memory.entries:
        text = catalog.memory.render([{**entry, "entry": entry["id"], "likeness": 1.0}])
        assert not privacy.whole_word_hits(text, stored), entry["id"]
        assert set(__import__("re").findall(r"'([^']*)'", entry["skeleton"])) <= {"?"}, entry["id"]
        assert not __import__("re").search(r"(?<![A-Za-z_0-9.])\d{4,}", entry["skeleton"]), entry["id"]


def test_a_stored_value_in_a_question_is_masked(stored):
    value = sorted(v for v in stored if v.isalpha() and len(v) > 6)[0]
    masked = memory.mask_question(f"How many sales in {value} in 2001 above 1,500.50?", stored)
    assert value not in masked and "2001" not in masked and "1,500.50" not in masked


def test_a_measured_question_never_sees_its_own_accepted_query(catalog):
    entry = catalog.memory.entries[0]
    assert catalog.memory.exact(entry["question"])["id"] == entry["id"]
    assert catalog.memory.exact(entry["question"], leave_out=entry["id"]) is None
    found = catalog.memory.nearest(entry["question"], entry["tables"], leave_out=entry["id"])
    assert entry["id"] not in [f["entry"] for f in found]
    assert entry["id"] in [f["entry"] for f in catalog.memory.nearest(entry["question"], entry["tables"])]


def test_the_same_question_again_is_answered_with_no_model_call(catalog, tmp_path):
    """An empty recording makes any model call fail the run, so an answer here proves none was made."""
    entry = next(e for e in catalog.memory.entries if len(e["tables"]) <= 2)
    sandbox = Sandbox()
    final = answer(entry["question"], LLM("groq", recording={}), sandbox, catalog, tmp_path)
    sandbox.close()
    events = runlog.read(final["log"])
    assert final["outcome"] == "answered" and final["fingerprint"] == entry["fingerprint"]
    assert not [e for e in events if e["kind"] in ("model_call", "diverged")]
    assert final["from_memory"] == entry["source"]


def test_an_entry_with_a_stored_value_left_in_its_text_is_refused(catalog, stored, monkeypatch, tmp_path):
    """Mutation test of the build: plant an accepted run whose query uses a stored value as a column label."""
    value = sorted(v for v in stored if v.isalpha() and v.islower() and len(v) > 5)[0]
    good = next(config.RUNS.glob("set2_round2_r1/*-s15.jsonl"))
    planted = tmp_path / "runs" / "planted"
    planted.mkdir(parents=True)
    lines = [json.loads(line) for line in good.read_text(encoding="utf-8").splitlines()]
    for e in lines:
        if e["kind"] == "tool_call" and e["tool"] == "sql_check":
            e["input"]["sql"] = e["input"]["sql"].replace(" AS avg_line_items_per_receipt", f" AS {value}")
    (planted / good.name).write_text("\n".join(json.dumps(e) for e in lines) + "\n", encoding="utf-8")
    (planted / "results.jsonl").write_text(json.dumps({"id": "s15", "verdict": "correct", "log": good.name}) + "\n")
    sources = tmp_path / "sources.json"
    sources.write_text(json.dumps({"accepted_batches": ["planted"]}), encoding="utf-8")
    monkeypatch.setattr(memory, "SOURCES", sources)
    monkeypatch.setattr(memory, "BUILT", tmp_path / "memory.json")
    monkeypatch.setattr(config, "RUNS", tmp_path / "runs")
    built = memory.learn(Catalog().tables, stored)
    assert built["left_out_for_a_stored_value"] == ["s15"] and not built["entries"]


def test_a_question_that_differs_by_one_sign_is_not_the_same_question(catalog):
    """Found by a reviewer of the finished work: the memory compared letters and digits only, so
    "above -5.0" written with > and "below 5.0" written with < were one question, and the second would have
    been answered with the query of the first. The same question now means the same characters."""
    built = {"entries": [{"id": "x1", "source": "made up", "question": "Which stores have a GMT offset > -5.0?",
                          "asked": "", "tables": ["store"], "sql": "SELECT 1", "skeleton": "SELECT 1"}]}
    remembered = memory.Memory(catalog.tables, built)
    assert remembered.exact("Which stores have a GMT offset > -5.0?")["id"] == "x1"
    assert remembered.exact("Which  stores have a GMT offset > -5.0?")["id"] == "x1"   # spacing is not content
    assert remembered.exact("Which stores have a GMT offset < 5.0?") is None
    assert remembered.exact("which stores have a gmt offset > -5.0?") is None

