"""The context layer and the row review. Needs the lakehouse: run `python -m agent setup` first."""
import json

import pytest

from agent import checks, config, context, privacy, profile
from agent.lake import Catalog

pytestmark = pytest.mark.skipif(not context.BUILT.exists(), reason="context layer not built")


@pytest.fixture(scope="module")
def layer():
    return context.attach(Catalog()).layer


@pytest.fixture(scope="module")
def con():
    return profile._connect()


def test_profiling_finds_what_the_kit_declares(layer):
    """Graded against the benchmark kit's own list. The two row keys it gets wrong are the reason a person
    reviews what profiling found (context/notes.json, row_keys_reviewed)."""
    grade = layer.data["graded_against_declared_keys"]
    assert grade["declared_and_found"] == grade["relationships_declared"] == 102
    assert grade["keys_found_equal"] == 22 and set(grade["keys_wrong"]) == {"inventory", "catalog_returns"}
    assert layer.key("inventory") == ["inv_date_sk", "inv_item_sk", "inv_warehouse_sk"]  # after the review


def test_a_reviewed_sentence_that_is_false_on_the_data_is_left_out(con, monkeypatch, tmp_path):
    """Mutation test of the build: plant a false claim and a true one, and see which survives.
    The false one is what I first wrote from memory: the weekend flag marks the last and first day of the week."""
    notes = json.loads(context.NOTES.read_text(encoding="utf-8"))
    notes["columns"]["date_dim.d_weekend"] = {
        "says": "PLANTED FALSE", "check": "SELECT count(*) FROM date_dim WHERE (d_weekend = 'Y') <> (d_dow IN (6, 0))"}
    notes["columns"]["date_dim.d_year"] = {
        "says": "PLANTED TRUE", "check": "SELECT count(*) FROM date_dim WHERE d_year <> year(d_date)"}
    planted = tmp_path / "notes.json"
    planted.write_text(json.dumps(notes), encoding="utf-8")
    monkeypatch.setattr(context, "NOTES", planted)
    monkeypatch.setattr(context, "BUILT", tmp_path / "context.json")
    built = context.build(con, Catalog().tables)
    assert built["columns"]["date_dim.d_year"] == "PLANTED TRUE"
    assert "date_dim.d_weekend" not in built["columns"]
    assert {"where": "date_dim.d_weekend", "says": "PLANTED FALSE"} in built["dropped"]


def test_the_build_refuses_a_sentence_that_contains_a_stored_value(con, monkeypatch, tmp_path):
    notes = json.loads(context.NOTES.read_text(encoding="utf-8"))
    notes["tables"]["item"] = {"says": "Products, for example in the Books category.", "check": None}
    planted = tmp_path / "notes.json"
    planted.write_text(json.dumps(notes), encoding="utf-8")
    monkeypatch.setattr(context, "NOTES", planted)
    monkeypatch.setattr(context, "BUILT", tmp_path / "context.json")
    with pytest.raises(ValueError, match="Books"):
        context.build(con, Catalog().tables)


def test_nothing_the_layer_can_send_contains_a_stored_value(layer):
    tables = list(layer.tables)
    text = layer.table_list() + layer.cards(tables) + " ".join(layer.notes_for(tables))
    assert privacy.whole_word_hits(text, privacy.lake_text_values(Catalog().names())) == []


def test_the_code_book_covers_every_stored_value_of_the_columns_it_claims(layer, con):
    book = json.loads(context.CODEBOOK.read_text(encoding="utf-8"))["vocabularies"]
    assert layer.data["coded"]["store.s_state"] == "us_states" and len(layer.data["coded"]) >= 25
    for where, vocabulary in layer.data["coded"].items():
        table, column = where.split(".")
        stored = {r[0] for r in con.execute(f"SELECT DISTINCT {column} FROM {table} WHERE {column} IS NOT NULL").fetchall()}
        assert stored <= set(book[vocabulary]), where


def test_rows_left_out_by_an_empty_key_are_named(layer):
    inner = "SELECT sum(ss_ext_sales_price) FROM store_sales JOIN date_dim ON ss_sold_date_sk = d_date_sk"
    said = checks.review(inner, Catalog(), layer)
    assert [w["kind"] for w in said] == ["rows_left_out"] and "ss_sold_date_sk" in said[0]["text"]
    kept = "SELECT d_year, sum(ss_ext_sales_price) FROM store_sales LEFT JOIN date_dim ON ss_sold_date_sk = d_date_sk GROUP BY 1"
    assert checks.review(kept, Catalog(), layer) == []
    assert checks.review("SELECT sum(ss_ext_sales_price) FROM store_sales", Catalog(), layer) == []


def test_a_join_that_identifies_a_row_of_neither_table_is_named(layer):
    """runs/set2_final_r1 s22: a return matched to its sale by order number alone: 26.4M where 60.3M is right."""
    by_order = ("SELECT sum(cr_return_amount) FROM catalog_returns cr JOIN catalog_sales cs "
                "ON cr.cr_order_number = cs.cs_order_number")
    assert "rows_multiplied" in [w["kind"] for w in checks.review(by_order, Catalog(), layer)]
    by_line = by_order + " AND cr.cr_item_sk = cs.cs_item_sk"
    assert "rows_multiplied" not in [w["kind"] for w in checks.review(by_line, Catalog(), layer)]
    channels = "SELECT sum(ss_net_paid) FROM store_sales, web_sales WHERE ss_customer_sk = ws_bill_customer_sk"
    assert "rows_multiplied" in [w["kind"] for w in checks.review(channels, Catalog(), layer)]


def test_counting_records_of_a_table_that_keeps_earlier_records_is_named(layer):
    """runs/set2_final_r1 s18: 1,800 answered where 900 products is right."""
    for sql in ("SELECT count(DISTINCT ss_item_sk) FROM store_sales", "SELECT count(*) FROM item",
                "SELECT count(i_item_sk) FROM item WHERE i_category = 'Books'"):
        assert [w["kind"] for w in checks.review(sql, Catalog(), layer)] == ["versions_counted"], sql
    fine = "SELECT count(DISTINCT i_item_id) FROM store_sales JOIN item ON ss_item_sk = i_item_sk"
    assert checks.review(fine, Catalog(), layer) == []


def test_arithmetic_is_found_and_look_alikes_are_not():
    """A made-up table with two true facts (total = qty * price, gross = total + fee) and the two traps a
    reviewer showed in the first version of the search: a measure that also sits in an accidental second row
    key (it used to be left out, so its sum was never tested), and two unrelated columns of very small
    numbers (half a cent of tolerance used to make them "equal")."""
    import duckdb
    con = duckdb.connect()
    con.execute("""CREATE TABLE t AS SELECT i AS id, CAST(i % 7 + 1 AS INTEGER) AS qty,
                   CAST(i % 13 + 0.25 AS DECIMAL(7,2)) AS price,
                   CAST((i % 7 + 1) * (i % 13 + 0.25) AS DECIMAL(9,2)) AS total,
                   CAST(i % 11 AS DECIMAL(7,2)) AS fee,
                   CAST((i % 7 + 1) * (i % 13 + 0.25) + i % 11 AS DECIMAL(9,2)) AS gross,
                   CAST((i % 5) * 0.001 AS DECIMAL(7,3)) AS rate_a,
                   CAST(((i + 1) % 5) * 0.001 AS DECIMAL(7,3)) AS rate_b
                   FROM range(3000) r(i)""")
    described = con.execute("DESCRIBE t").fetchall()
    columns = [{"name": name, "type": kind, "empty_share": 0.0,
                "distinct": con.execute(f"SELECT count(DISTINCT {name}) FROM t").fetchone()[0]}
               for name, kind, *_ in described]
    tables = {"t": {"rows": 3000, "columns": columns}}
    keys = {"t": [["id"], ["gross", "qty", "price"]]}  # the second "key" is an accident of the numbers
    found = {(f["left"], f["op"], tuple(f["right"])) for f in profile.find_arithmetic(con, tables, keys, [])["t"]}
    assert found == {("total", "*", ("qty", "price")), ("gross", "+", ("total", "fee"))}

