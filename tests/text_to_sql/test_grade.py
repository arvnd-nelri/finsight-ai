"""Tests for the grader (task 3.6): numbers in the key must be found in the AI's result.

No database and no model: answers are written by hand, in the shapes the key
and the AI really use (key: USD millions and percents as text; AI: raw USD
and fractions as decimals).
"""

import json
from decimal import Decimal
from pathlib import Path

import pytest

from finsight.text_to_sql.grade import (ERROR, NO_ROWS, PARTIAL, REVIEW, RIGHT, TOO_BROAD, WRONG, grade,
                                        key_numbers, matches, real_grade, refusal_grade)

KEY = json.loads((Path(__file__).resolve().parents[2] / "eval" / "answer_key.json").read_text())["answers"]


def rows(*r):
    return {"outcome": "rows", "rows": [list(x) for x in r]}


@pytest.mark.parametrize("key, value", [
    ("391035", Decimal("391035000000")),     # USD millions vs USD
    ("69.76", Decimal("0.69763")),           # percent vs fraction
    ("2.97", Decimal("2.97")),               # same scale (EPS)
    ("964.4", Decimal("9.6438")),            # growth as a fraction
    ("72.8", Decimal("72764000000")),        # USD billions, 1 decimal
    ("2", Decimal("0.0202")),                # whole percent
])
def test_the_same_number_in_another_unit_matches(key, value):
    assert matches(key, value)


@pytest.mark.parametrize("key, value", [
    ("391035", Decimal("383285000000")),     # another year's revenue
    ("69.76", Decimal("0.6476")),
    ("2", Decimal("0.05")),
])
def test_a_different_number_does_not_match(key, value):
    assert not matches(key, value)


def test_years_quarters_and_names_are_not_graded():
    assert key_numbers(["fiscal_year", "quarter", "company", "period_end", "revenue_usd_m"],
                       [[2024, 3, "Apple Inc.", "2024-09-28", "391035"]]) == ["391035"]


def test_a_right_answer_in_raw_units():
    key = {"columns": ["fiscal_year", "period_end", "revenue_usd_m"], "rows": [[2024, "2024-09-28", "391035"]]}
    g = grade(key, "number", rows(("Apple", 2024, "2024-09-28", Decimal("391035000000"), "USD")))
    assert g.status == RIGHT and (g.found, g.needed) == (1, 1)


def test_a_fiscal_year_in_the_result_cannot_stand_in_for_a_number():
    key = {"columns": ["growth_pct"], "rows": [["2024"]]}  # a number that looks like a year
    assert grade(key, "number", rows(("Apple", 2024))).status == WRONG


def test_two_answers_need_both_numbers():
    key = {"columns": ["version", "revenue_usd_m"], "rows": [["first", "94943"], ["restated", "79990"]]}
    g = grade(key, "trap", rows(("J&J", Decimal("79990000000"))))
    assert g.status == PARTIAL and g.missing == ("94943",)


def test_refusals_and_empty_answers():
    empty_key = {"columns": ["revenue_usd_m"], "rows": []}
    some_key = {"columns": ["revenue_usd_m"], "rows": [["1"]]}
    no_query = {"outcome": "no query", "rows": None}
    assert grade(empty_key, "trap", no_query).status == RIGHT           # nothing to give: refusing is right
    assert grade(empty_key, "trap", rows()).status == RIGHT
    assert grade(some_key, "number", no_query).status == WRONG          # refused an answerable question
    assert grade(some_key, "refuse", no_query).status == RIGHT
    assert grade(some_key, "refuse", rows((Decimal(1),))).status == REVIEW
    assert grade(some_key, "number", rows()).status == NO_ROWS
    assert grade(some_key, "number", {"outcome": "error", "rows": None}).status == ERROR


def test_a_result_that_dumps_the_table_is_not_right():
    key = {"columns": ["revenue_usd_m"], "rows": [["1"]]}
    many = rows(*[(Decimal(i * 1_000_000),) for i in range(50)])
    assert grade(key, "number", many).status == TOO_BROAD


def test_questions_without_sql_must_be_refused():
    assert refusal_grade({"outcome": "no query"}).status == RIGHT
    assert refusal_grade({"outcome": "rows"}).status == WRONG


def test_every_frozen_answer_gives_the_grader_something_to_check():
    """Of the 83 key answers, only Q55 (empty: nothing to give) and Q34 (a refusal,
    graded by hand) have no number to find."""
    assert len(KEY) == 83
    without = {qid for qid, a in KEY.items() if not key_numbers(a["columns"], a["rows"])}
    assert without == {"34", "55"}


# --- Real-user questions (task 3.11, D042) ----------------------------------------

def _rows(columns, *rows):
    return {"outcome": "rows", "columns": columns, "rows": [list(r) for r in rows]}


def test_a_screen_must_list_exactly_the_keys_companies():
    key = {"columns": ["short_name"], "rows": [["Apple"], ["NVIDIA"]]}
    cols = ["short_name", "net_margin"]
    assert real_grade("companies", key, _rows(cols, ["NVIDIA", "0.5"], ["Apple", "0.24"])).status == RIGHT
    ranked_all = real_grade("companies", key, _rows(cols, ["NVIDIA", "0.5"], ["Apple", "0.24"], ["Nike", "0.1"]))
    assert ranked_all.status == WRONG and ranked_all.missing == ("Nike",)


def test_top_checks_the_first_company():
    key = {"columns": ["short_name"], "rows": [["Alphabet"]]}
    assert real_grade("top", key, _rows(["short_name"], ["Alphabet"], ["Apple"])).status == RIGHT
    assert real_grade("top", key, _rows(["short_name"], ["Apple"], ["Alphabet"])).status == WRONG


def test_any_needs_one_number_and_numbers_needs_all():
    key = {"columns": ["gross", "net"], "rows": [["42.9", "6.7"]]}
    one = _rows(["short_name", "gross_margin"], ["Nike", "0.4291"])
    assert real_grade("any", key, one).status == RIGHT
    assert real_grade("numbers", key, one).status == PARTIAL


def test_refusing_is_right_only_for_refuse_questions():
    refused = {"outcome": "no query", "rows": None}
    assert real_grade("refuse", None, refused).status == RIGHT
    assert real_grade("numbers", {"columns": [], "rows": []}, refused).status == WRONG


def test_the_number_somewhere_in_a_long_list_is_not_an_answer():
    key = {"columns": ["revenue_usd_m"], "rows": [["303154"]]}
    assert real_grade("numbers", key, _rows(["revenue"], *[[str(303154000000 + i)] for i in range(36)])).status == TOO_BROAD
