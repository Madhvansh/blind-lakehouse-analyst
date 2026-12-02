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


# ---- Second round. The error cleaner was hiding the engine's own words from the model (set2, s08 and s11).

def test_a_planning_error_reaches_the_model_whole_with_the_engines_similar_functions():
    """runs/set2_final_r1, s08 line 8: the engine said this; line 9: the model was sent '<hidden>' instead."""
    raw = "Error during planning: Invalid function 'date_diff'.\nDid you mean 'date_bin'?"
    said = workflow.explain_rejection(raw)
    assert "'date_diff'" in said and "'date_bin'" in said and "<hidden>" not in said
    assert "date_part" in said and "date_trunc" in said  # the engine's own list, asked from the engine


def test_the_cleaner_knows_the_models_own_word_in_either_letter_case():
    """s11 line 17: the model wrote DATEDIFF, the engine reported 'datediff', the cleaner hid it."""
    cleaned = workflow.clean_error("Cannot cast string 'datediff' here", "SELECT DATEDIFF(a, b) FROM t", Catalog().names())
    assert "'datediff'" in cleaned


def test_planning_never_puts_a_stored_value_into_an_error():
    """The claim the fix rests on: a query that is only planned has read no data. Probe it with queries that
    would quote cell values if they ran (casts of text columns) and with plainly broken ones, and search every
    planning error for any stored value."""
    from agent import privacy
    from agent.engine import Sandbox
    sandbox, catalog = Sandbox(), Catalog()
    values = privacy.lake_text_values(catalog.names())
    probes = ["SELECT CAST(s_manager AS BIGINT) FROM store",
              "SELECT CAST(hd_buy_potential AS BIGINT) FROM household_demographics",
              "SELECT date_diff(d_date, d_date) FROM date_dim",
              "SELECT no_such_column FROM customer",
              "SELECT c_first_name FROM customer GROUP BY c_last_name",
              "SELECT * FROM no_such_table",
              "SELECT sum(c_first_name) FROM customer",
              "SELECT c_first_name + 1 FROM customer WHERE c_last_name = 5"]
    try:
        for sql in probes:
            checked = sandbox.check(sql)
            if not checked["ok"]:
                assert privacy.whole_word_hits(checked["error"], values) == [], sql
    finally:
        sandbox.close()


def test_no_text_that_code_writes_for_the_model_holds_a_stored_value():
    """Every sentence my own code can put into a request at run time, read for stored values.
    Three times an ordinary word of mine turned out to be a cell value of this data: reviewed sentences in
    round 2 ("tables", "business", "second"), the header of the examples experiment ("Each", "All") and the
    instruction of the refusal check ("tables" again). A build refused the first two. The third was found
    only by the scan, after it had been sent in 84 requests. This test is what should have caught it."""
    from agent import literals, memory, privacy
    values = privacy.lake_text_values(Catalog().names())
    complaint = literals.complaint(
        [{"table": "store", "column": "s_state", "value": "x", "distinct": 1}],
        [{"table": "store", "column": "s_state", "value": "x", "wrapped": "lower"},
         {"table": "store", "column": "s_state", "value": "x"}])
    for text in list(workflow.FIXED_TEXTS) + [memory.HEAD, complaint]:
        assert not privacy.whole_word_hits(text, values), text


def test_the_scan_reads_each_quoted_value_of_memory_text_in_turn():
    """My first rule for this text paired the closing quote of one value with the opening quote of the next
    and reported the SQL between them as a value (870 false findings in RESULTS.md before it was fixed)."""
    import re
    queries = "SELECT '?' AS channel, SUM(a) FROM t WHERE b = '?' AND c = 'kept'"
    assert [q for q in re.findall(r"'((?:[^']|'')*)'", queries) if q != "?"] == ["kept"]

