"""The text-value guard. Needs the lakehouse: run `python -m agent setup` first."""
import pytest

from agent import config, literals
from agent.engine import Sandbox
from agent.lake import Catalog

pytestmark = pytest.mark.skipif(not config.CATALOG.exists(), reason="lakehouse not built")

# What the context layer says about which columns have a code book (see agent/context.py).
CODED = {"customer_demographics.cd_marital_status": "marital_status", "customer_demographics.cd_gender": "gender",
         "customer_demographics.cd_education_status": "education", "store.s_state": "us_states",
         "customer_address.ca_state": "us_states", "promotion.p_channel_email": "yes_no",
         "household_demographics.hd_buy_potential": "buy_potential"}


@pytest.fixture(scope="module")
def lake():
    sandbox = Sandbox()
    yield Catalog(), sandbox
    sandbox.close()


def test_finds_comparisons_their_tables_and_whether_they_exclude(lake):
    catalog, _ = lake
    sql = ("SELECT count(*) FROM customer c JOIN customer_demographics cd ON c.c_current_cdemo_sk = cd.cd_demo_sk "
           "WHERE cd.cd_marital_status = 'Married' AND cd_gender NOT IN ('F', 'M') AND c.c_birth_year = 1970 "
           "AND cd_education_status <> 'Unknown'")
    found = [(c["table"], c["column"], c["value"], c["excludes"]) for c in literals.comparisons(sql, catalog)]
    assert found == [("customer_demographics", "cd_marital_status", "Married", False),
                     ("customer_demographics", "cd_gender", "F", True), ("customer_demographics", "cd_gender", "M", True),
                     ("customer_demographics", "cd_education_status", "Unknown", True)]


def test_a_value_that_exists_passes_untouched(lake):
    catalog, sandbox = lake
    sql = "SELECT count(*) FROM item WHERE i_category = 'Books'"
    out = literals.check(sql, catalog, sandbox)
    assert out["ok"] and out["sql"] == sql and not out["repairs"] and not out["missing"] and not out["absent"]
    assert len(out["queries"]) == 1  # the lookup the guard ran is reported, so it reaches the log


def test_a_case_repair_changes_the_compared_value_and_nothing_else(lake):
    """Found in review: the first version replaced every occurrence of the quoted word, labels included."""
    catalog, sandbox = lake
    sql = "SELECT 'books' AS label, count(*) FROM item WHERE i_category = 'books'"
    out = literals.check(sql, catalog, sandbox)
    assert out["ok"] and out["sql"] == "SELECT 'books' AS label, count(*) FROM item WHERE i_category = 'Books'"
    assert out["repairs"][0]["value"] == "books" and out["repairs"][0]["stored"] == "Books"


def test_a_lookalike_value_is_never_guessed(lake):
    """The first version mapped a value to a stored initial letter: 'Separated' became 'S', which is single."""
    catalog, sandbox = lake
    book = literals.CodeBook(CODED)
    for word in ("Separated", "Unmarried"):
        out = literals.check(f"SELECT count(*) FROM customer_demographics WHERE cd_marital_status = '{word}'",
                             catalog, sandbox, book)
        assert not out["ok"] and not out["repairs"] and out["missing"][0]["value"] == word


def test_the_code_book_turns_a_plain_word_into_the_stored_code(lake):
    catalog, sandbox = lake
    out = literals.check("SELECT count(*) FROM customer_demographics WHERE cd_marital_status = 'Married' "
                         "AND cd_education_status IN ('four-year degree', 'College')", catalog, sandbox,
                         literals.CodeBook(CODED))
    assert out["ok"] and "cd_marital_status = 'M'" in out["sql"] and "IN ('4 yr Degree', 'College')" in out["sql"]
    assert {(r["value"], r["stored"], r["how"]) for r in out["repairs"]} == {
        ("Married", "M", "code book"), ("four-year degree", "4 yr Degree", "code book")}


def test_a_spend_band_asked_in_words_is_found(lake):
    """runs/set2_final_r1 s05 and s29: the model could not guess how the band above 10,000 is spelled."""
    catalog, sandbox = lake
    out = literals.check("SELECT count(*) FROM household_demographics WHERE hd_buy_potential = 'more than $10,000'",
                         catalog, sandbox, literals.CodeBook(CODED))
    assert out["ok"] and "hd_buy_potential = '>10000'" in out["sql"]


def test_a_real_code_that_no_row_has_runs_and_is_reported(lake):
    """runs/set2_final_r1 s35: 'CA' is a state, no store is in it, the answer is 0. Nothing to ask the model."""
    catalog, sandbox = lake
    for word in ("CA", "California"):
        sql = f"SELECT count(*) FROM store_sales JOIN store ON ss_store_sk = s_store_sk WHERE s_state = '{word}'"
        out = literals.check(sql, catalog, sandbox, literals.CodeBook(CODED))
        assert out["ok"] and "s_state = 'CA'" in out["sql"] and not out["missing"]
        assert out["absent"][0]["value"] == "CA" and out["absent"][0]["stored_values"] == ["TN"]
    out = literals.check("SELECT count(*) FROM promotion WHERE p_channel_email = 'Y'", catalog, sandbox,
                         literals.CodeBook(CODED))  # s10: the flag is real, no promotion has it set
    assert out["ok"] and out["absent"][0]["value"] == "Y"


def test_a_value_the_question_names_is_not_called_a_mistake(lake):
    catalog, sandbox = lake
    sql = "SELECT i_item_id FROM item WHERE i_category = 'Toys'"
    asked = literals.check(sql, catalog, sandbox, None, "List each product in the Toys category.")
    assert asked["ok"] and asked["absent"][0]["why"] == "the question names it" and asked["sql"] == sql
    unasked = literals.check(sql, catalog, sandbox, None, "List each product for children.")
    assert not unasked["ok"] and unasked["missing"][0]["value"] == "Toys"


def test_an_exclusion_with_an_unknown_value_is_let_through(lake):
    catalog, sandbox = lake
    out = literals.check("SELECT count(*) FROM item WHERE i_category <> 'Toys' AND i_size NOT IN ('huge')",
                         catalog, sandbox)
    assert out["ok"] and [a["why"] for a in out["absent"]] == ["it only excludes rows"] * 2


def test_the_model_is_told_its_own_value_never_a_stored_one_and_not_to_drop_the_condition(lake):
    catalog, sandbox = lake
    out = literals.check("SELECT count(*) FROM date_dim WHERE d_quarter_name = 'Q2'", catalog, sandbox)
    assert not out["ok"] and out["missing"][0]["value"] == "Q2"
    said = literals.complaint(out["missing"])
    assert "Q2" in said and "2001Q2" not in said and "Do not remove a condition" in said


def test_the_user_is_shown_the_stored_values_of_a_small_column(lake):
    catalog, sandbox = lake
    out = literals.check("SELECT count(*) FROM customer_demographics WHERE cd_education_status = 'Doctorate'",
                         catalog, sandbox)
    shown = "\n".join(literals.explain_absent(out["missing"]))
    assert "4 yr Degree" in shown and "4 yr Degree" not in literals.complaint(out["missing"])


def test_the_guard_is_not_slipped_by_upper_case_reversed_operands_or_a_wrapped_column(lake):
    """Found by an independent review of the finished code: each of these three forms passed unchecked and
    returned no rows without a word."""
    catalog, sandbox = lake
    book = literals.CodeBook(CODED)
    shouted = literals.check("SELECT count(*) FROM STORE S WHERE S.S_STATE = 'Tennessee'", catalog, sandbox, book)
    assert shouted["ok"] and "S.S_STATE = 'TN'" in shouted["sql"]
    reversed_ = literals.check("SELECT count(*) FROM customer_demographics WHERE 'Married' = cd_marital_status",
                               catalog, sandbox, book)
    assert reversed_["ok"] and "'M' = cd_marital_status" in reversed_["sql"]
    wrapped = literals.check("SELECT count(*) FROM customer_demographics WHERE lower(cd_marital_status) = 'married'",
                             catalog, sandbox, book)
    assert not wrapped["ok"] and wrapped["misused"][0]["wrapped"] == "lower"
    assert "matches no row" in literals.complaint(wrapped["missing"], wrapped["misused"])
    fine = literals.check("SELECT count(*) FROM item WHERE lower(i_category) = 'books'", catalog, sandbox, book)
    assert fine["ok"] and fine["sql"].endswith("lower(i_category) = 'books'")  # it matches rows: left alone


def test_no_plain_word_in_the_code_book_stands_for_two_codes():
    literals.CodeBook({})  # the constructor refuses a code book in which one word means two members
