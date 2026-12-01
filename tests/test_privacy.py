"""Probes for the privacy boundary: plant a leak and check that it is caught. Needs the lakehouse."""
import json

import pytest

from agent import config, workflow
from agent.lake import Catalog
from analysis import egress

pytestmark = pytest.mark.skipif(not config.CATALOG.exists(), reason="lakehouse not built")

# A real engine error from the Phase 1 logs (run q03): it quotes a cell value, a store manager's name.
RAW_ERROR = "DataFusion error: Arrow error: Cast error: Cannot cast string 'William Ward' to value of Int64 type"
SQL = "SELECT count(*) FROM store WHERE s_manager = 8"


def test_error_text_is_cleaned_before_it_reaches_the_model():
    cleaned = workflow.clean_error(RAW_ERROR, SQL, Catalog().names())
    assert "William Ward" not in cleaned and "<hidden>" in cleaned


def test_cleaning_keeps_what_the_model_already_knows():
    names = Catalog().names()
    assert "s_manager" in workflow.clean_error("Schema error: No field named 's_manager'.", SQL, names)
    assert "'Books'" in workflow.clean_error("bad value 'Books'", "SELECT 1 FROM item WHERE i_category = 'Books'", names)


def test_a_cell_value_inside_a_longer_word_of_the_query_is_still_hidden():
    """Found in review: the cleaner used to keep any quoted text that was a substring of the query."""
    names = Catalog().names()
    cleaned = workflow.clean_error("Cannot cast string 'ELECT' and 'ore' to Int64", SQL, names)
    assert "ELECT" not in cleaned and "'ore'" not in cleaned


def _batch_with(tmp_path, monkeypatch, validator_text: str, question: str = "How many stores have manager 8?"):
    """A one-run batch on disk whose request carries `validator_text`, so the scan reads it like a real log."""
    folder = tmp_path / "probe"
    folder.mkdir()
    events = [
        {"run": "r", "seq": 1, "ms": 0, "kind": "run_start", "question": question},
        {"run": "r", "seq": 2, "ms": 1, "kind": "model_call", "request": [
            {"role": "user", "origin": "user", "text": "Question: " + question},
            {"role": "user", "origin": "model", "text": "Your previous query:\n" + SQL},
            {"role": "user", "origin": "validator", "text": validator_text}]},
        {"run": "r", "seq": 3, "ms": 2, "kind": "final", "outcome": "failed", "answer": ""},
    ]
    (folder / "r.jsonl").write_text("\n".join(map(json.dumps, events)), encoding="utf-8")
    monkeypatch.setattr(config, "RUNS", tmp_path)
    return egress.scan(["probe"])


def test_scan_catches_a_planted_cell_value(tmp_path, monkeypatch):
    found = _batch_with(tmp_path, monkeypatch, "The query failed while running: " + RAW_ERROR)
    assert any(value == "William Ward" for _, _, value in found)


def test_scan_catches_a_planted_result_number(tmp_path, monkeypatch):
    found = _batch_with(tmp_path, monkeypatch, "The query ran and returned 526778604.61")
    assert any(value == "526778604.61" for _, _, value in found)


def test_scan_passes_the_cleaned_text(tmp_path, monkeypatch):
    cleaned = workflow.clean_error(RAW_ERROR, SQL, Catalog().names())
    assert _batch_with(tmp_path, monkeypatch, "The query failed while running: " + cleaned) == []


def test_catalog_file_holds_no_cell_value():
    """catalog.json is everything the model may be sent about the data: names, types and counts only."""
    data = json.loads(config.CATALOG.read_text(encoding="utf-8"))
    for table in data["tables"].values():
        assert set(table) == {"rows", "columns"}
        for column in table["columns"]:
            assert set(column) == {"name", "type", "empty_share", "distinct"}
