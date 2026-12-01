"""Decides whether an agent result equals a reference result.

Rules, in plain words:
- Same number of rows. Row order matters only when the question asks for a ranking.
- Every reference column must be found among the agent's columns. Column names and column order do
  not matter, and extra agent columns are allowed.
- Numbers are equal when they agree to the cent (0.005), or to 6 decimals for values below 1, or when the
  agent rounded the reference value to at least 2 decimals. Text must match exactly. Empty equals empty.
tests/test_score.py changes each reference answer slightly and checks that this file notices.
"""
import re
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal, InvalidOperation

NUMBER = re.compile(r"^-?\d+(\.\d+)?([eE][-+]?\d+)?$")


def number(value):
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return Decimal(str(value))
    if isinstance(value, str) and NUMBER.match(value):
        try:
            return Decimal(value)
        except InvalidOperation:
            return None
    return None


def same_value(agent, ref) -> bool:
    a, r = number(agent), number(ref)
    if a is None or r is None:
        left = agent.strip() if isinstance(agent, str) else agent
        right = ref.strip() if isinstance(ref, str) else ref
        return left == right
    if abs(a - r) <= (Decimal("0.005") if abs(r) >= 1 else Decimal("0.0000005")):
        return True
    # The agent may show fewer decimals than the reference: accept 2 or more, rounded or cut off. Cut off was
    # added after the second question set: the agent's engine cuts a divided decimal at 6 places where the
    # reference engine keeps 10 digits, and 0.269342 against 0.2693425179 was scored wrong (set2 s04).
    # Only for a number shown with 3 or more digits: "0.00" must not pass for 0.0049 (found in review; adding
    # this changed no verdict in any saved batch).
    places = -a.as_tuple().exponent
    unit = Decimal(1).scaleb(-places)
    shown = len(a.as_tuple().digits) if a != 0 else 0
    return (places >= 2 and shown >= 3
            and a in (r.quantize(unit, rounding=ROUND_HALF_UP), r.quantize(unit, rounding=ROUND_DOWN)))


def same_result(agent: dict, ref: dict, ordered: bool) -> bool:
    a_rows, r_rows = agent["rows"], ref["rows"]
    n_ref, n_agent = len(ref["columns"]), len(agent["columns"])
    if len(a_rows) != len(r_rows) or n_agent < n_ref:
        return False
    if not r_rows:
        return True

    def rows_match(mapping: tuple) -> bool:
        """mapping[j] is the agent column that stands for reference column j."""
        def row_equal(a_row, r_row):
            return all(same_value(a_row[mapping[j]], r_row[j]) for j in range(n_ref))
        if ordered:
            return all(row_equal(a, r) for a, r in zip(a_rows, r_rows))
        left = list(a_rows)  # row order is free: pair every reference row with one unused agent row
        for r_row in r_rows:
            for i, a_row in enumerate(left):
                if row_equal(a_row, r_row):
                    del left[i]
                    break
            else:
                return False
        return True

    # Agent columns that could stand for each reference column: every reference value appears in them.
    options = [[c for c in range(n_agent) if all(any(same_value(a[c], r[j]) for a in a_rows) for r in r_rows)]
               for j in range(n_ref)]

    def search(j: int, mapping: tuple) -> bool:
        if j == n_ref:
            return rows_match(mapping)
        return any(search(j + 1, mapping + (c,)) for c in options[j] if c not in mapping)

    return search(0, ())


def verdict(expect: str, outcome: str, agent_result: dict, accepted: list, ordered: bool) -> str:
    """One of: correct, wrong, correct_refusal, needless_refusal, answered_unanswerable, failed."""
    if outcome == "failed":
        return "failed"
    if expect == "refuse":
        return "correct_refusal" if outcome == "refused" else "answered_unanswerable"
    if outcome == "refused":
        return "needless_refusal"
    return "correct" if any(same_result(agent_result, ref, ordered) for ref in accepted) else "wrong"
