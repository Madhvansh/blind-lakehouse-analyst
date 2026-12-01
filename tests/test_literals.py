"""The text-value guard. Needs the lakehouse: run `python -m agent setup` first."""
import pytest

from agent import config, literals
from agent.engine import Sandbox
from agent.lake import Catalog

pytestmark = pytest.mark.skipif(not config.CATALOG.exists(), reason="lakehouse not built")


@pytest.fixture(scope="module")
def lake():
    sandbox = Sandbox()
    yield Catalog(), sandbox
    sandbox.close()


def test_finds_text_comparisons_and_their_tables(lake):
    catalog, _ = lake
    sql = ("SELECT count(*) FROM customer c JOIN customer_demographics cd ON c.c_current_cdemo_sk = cd.cd_demo_sk "
           "WHERE cd.cd_marital_status = 'Married' AND cd_gender IN ('F', 'M') AND c.c_birth_year = 1970")
    assert literals.text_comparisons(sql, catalog) == [
        ("customer_demographics", "cd_gender", "F"), ("customer_demographics", "cd_gender", "M"),
        ("customer_demographics", "cd_marital_status", "Married")]


def test_a_value_that_exists_passes_untouched(lake):
    catalog, sandbox = lake
    sql = "SELECT count(*) FROM item WHERE i_category = 'Books'"
    assert literals.check(sql, catalog, sandbox) == {"ok": True, "sql": sql, "repairs": [], "missing": []}


def test_repairs_when_exactly_one_stored_value_fits(lake):
    catalog, sandbox = lake
    out = literals.check("SELECT count(*) FROM customer_demographics WHERE cd_marital_status = 'Married' "
                         "AND cd_education_status = 'Some College' AND cd_gender = 'female'", catalog, sandbox)
    assert out["ok"]
    assert "cd_marital_status = 'M'" in out["sql"] and "= 'College'" in out["sql"] and "cd_gender = 'F'" in out["sql"]
    assert len(out["repairs"]) == 3


def test_reports_a_value_that_no_rule_can_place(lake):
    catalog, sandbox = lake
    out = literals.check("SELECT count(*) FROM date_dim WHERE d_quarter_name = 'Q2'", catalog, sandbox)
    assert not out["ok"] and out["missing"][0]["value"] == "Q2"
    said = literals.complaint(out["missing"])
    assert "Q2" in said and "2001Q2" not in said  # the model is told its own value, never a stored one
    assert "date_dim.d_quarter_name" in literals.explain_to_user(out["missing"])


def test_the_user_is_shown_stored_values_of_a_small_column(lake):
    catalog, sandbox = lake
    out = literals.check("SELECT count(*) FROM customer_demographics WHERE cd_education_status = 'Four-year Degree'",
                         catalog, sandbox)
    assert not out["ok"]
    assert "4 yr Degree" in literals.explain_to_user(out["missing"])
    assert "4 yr Degree" not in literals.complaint(out["missing"])
