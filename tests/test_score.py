"""Mutation test of the scorer: change each reference answer slightly and check the scorer notices.

A scorer that never says "wrong" would make every number in the write-up meaningless.
"""
import copy
import json
import random
from decimal import Decimal
from pathlib import Path

from evals import score

EVALS = Path(__file__).resolve().parent.parent / "evals"
REFERENCE = json.loads((EVALS / "reference.json").read_text(encoding="utf-8"))
QUESTIONS = {q["id"]: q for q in map(json.loads, (EVALS / "questions.jsonl").read_text(encoding="utf-8").splitlines())}
ANSWERS = [(qid, ref) for qid, accepted in REFERENCE.items() for ref in accepted]


def test_reference_equals_itself():
    for qid, ref in ANSWERS:
        assert score.same_result(ref, ref, QUESTIONS[qid]["ordered"]), qid


def test_cosmetic_changes_are_accepted():
    rng = random.Random(0)
    for qid, ref in ANSWERS:
        changed = copy.deepcopy(ref)
        changed["columns"] = [f"c{i}" for i in range(len(ref["columns"]))] + ["extra"]  # renamed, one extra column
        changed["rows"] = [row + ["x"] for row in changed["rows"]]
        order = list(range(len(changed["columns"])))
        rng.shuffle(order)  # columns in a different order
        changed["columns"] = [changed["columns"][i] for i in order]
        changed["rows"] = [[row[i] for i in order] for row in changed["rows"]]
        if not QUESTIONS[qid]["ordered"]:
            rng.shuffle(changed["rows"])  # rows in a different order
        assert score.same_result(changed, ref, QUESTIONS[qid]["ordered"]), qid


def test_one_cent_off_is_caught():
    caught = total = 0
    for qid, ref in ANSWERS:
        for r, row in enumerate(ref["rows"]):
            for c, value in enumerate(row):
                if score.number(value) is None:
                    continue
                changed = copy.deepcopy(ref)
                changed["rows"][r][c] = str(Decimal(str(value)) + Decimal("0.01"))
                total += 1
                caught += not score.same_result(changed, ref, QUESTIONS[qid]["ordered"])
    assert total > 100 and caught == total, f"{caught} of {total} one-cent changes caught"


def test_missing_row_and_missing_column_are_caught():
    for qid, ref in ANSWERS:
        short = {"columns": ref["columns"], "rows": ref["rows"][1:]}
        assert not score.same_result(short, ref, QUESTIONS[qid]["ordered"]), qid
        if len(ref["columns"]) > 1:
            narrow = {"columns": ref["columns"][1:], "rows": [row[1:] for row in ref["rows"]]}
            assert not score.same_result(narrow, ref, QUESTIONS[qid]["ordered"]), qid


def test_wrong_order_is_caught_when_order_is_asked_for():
    for qid, ref in ANSWERS:
        if QUESTIONS[qid]["ordered"] and len(ref["rows"]) > 1 and ref["rows"][0] != ref["rows"][-1]:
            flipped = {"columns": ref["columns"], "rows": ref["rows"][::-1]}
            assert not score.same_result(flipped, ref, True), qid


def test_rounding_to_two_decimals_is_accepted_but_not_to_one():
    ref = {"columns": ["avg"], "rows": [["1719.971734"]]}
    assert score.same_result({"columns": ["a"], "rows": [["1719.97"]]}, ref, False)
    assert not score.same_result({"columns": ["a"], "rows": [["1720.0"]]}, ref, False)


def test_verdicts():
    ref = [{"columns": ["n"], "rows": [[5]]}]
    assert score.verdict("answer", "answered", {"columns": ["n"], "rows": [[5]]}, ref, False) == "correct"
    assert score.verdict("answer", "answered", {"columns": ["n"], "rows": [[6]]}, ref, False) == "wrong"
    assert score.verdict("answer", "refused", {"columns": [], "rows": []}, ref, False) == "needless_refusal"
    assert score.verdict("refuse", "refused", {"columns": [], "rows": []}, [], False) == "correct_refusal"
    assert score.verdict("refuse", "answered", {"columns": ["n"], "rows": [[1]]}, [], False) == "answered_unanswerable"
    assert score.verdict("answer", "failed", {"columns": [], "rows": []}, ref, False) == "failed"
