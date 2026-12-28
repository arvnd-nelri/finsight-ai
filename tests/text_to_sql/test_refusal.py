"""Tests for finding names in questions and the second look at refusals (task 3.8, D040).

The must-refuse questions of the test set must never get a second look; the
wrongly refused ones must. These run on the local database as the read-only
user (skipped without it).
"""

import tomllib
from pathlib import Path

import psycopg
import pytest

from finsight.config import ConfigError
from finsight.text_to_sql.names import metrics_in, years_in
from finsight.text_to_sql.refusal import second_look
from finsight.text_to_sql.runner import reader_conninfo

ROOT = Path(__file__).resolve().parents[2]
LABELS = {"revenue": "Revenue", "net_income": "Net income", "eps_diluted": "Diluted earnings per share",
          "long_term_debt": "Long-term debt (non-current)", "operating_cash_flow": "Net cash from operating activities",
          "capex": "Capital expenditures", "dividends_per_share": "Dividends declared per share",
          "dividends_paid": "Dividends paid"}


@pytest.mark.parametrize("question, metrics", [
    ("What's google revenue in 2015?", ["revenue"]),
    ("Apple's net sales", ["revenue"]),
    ("What was Nike's earnings per share?", ["eps_diluted"]),   # not net income
    ("What were Costco's earnings?", ["net_income"]),
    ("J&J's dividend per share in 2023", ["dividends_per_share"]),
    ("Deere's long-term debt", ["long_term_debt"]),
    ("Nike's free cash flow", ["operating_cash_flow", "capex"]),
    ("Should I buy NVIDIA stock?", []),
])
def test_figures_named_in_a_question(question, metrics):
    assert metrics_in(question, LABELS) == metrics


def test_years_in_a_question():
    assert years_in("revenue in 2015 vs 2019, Q3 2020") == [2015, 2019, 2020]
    assert years_in("How much did Apple sell in FY24? And FY 2023?") == [2023, 2024]


@pytest.fixture(scope="module")
def reader():
    try:
        conn = psycopg.connect(reader_conninfo(), autocommit=True)
    except (ConfigError, psycopg.OperationalError) as err:
        pytest.skip(f"no database or no read-only user: {err}")
    yield conn
    conn.close()


def test_every_must_refuse_question_keeps_its_refusal(reader):
    questions = tomllib.loads((ROOT / "eval" / "questions.toml").read_text())["q"]
    refuse = [q for q in questions if q["type"] == "refuse" and "sql" not in q]  # nothing to look up
    assert len(refuse) == 7
    for q in refuse:
        assert second_look(q["question"], reader) is None, q["question"]


@pytest.mark.parametrize("question", [
    "What's google revenue in 2015?",
    "What was Google's revenue in 2015?",
    "What was Johnson & Johnson's dividend per share in 2023?",
    "How much long-term debt did Deere have at the end of fiscal 2024?",  # a gap: the answer explains it
    "How much did Apple sell in FY24?",
    "How many shares did Apple buy back in fiscal 2024?",
])
def test_answerable_questions_get_a_second_look(reader, question):
    assert second_look(question, reader)


@pytest.mark.parametrize("question", [
    "What was Google's revenue in 2010?",        # before our Alphabet data starts (FY2013)
    "What will Amazon's revenue be in 2027?",    # a forecast
    "What was Tesla's revenue in 2024?",         # not one of our companies
    "What was Apple's iPhone revenue in 2024?",  # products are not stored
    "Tell me about Apple",                       # no figure named
])
def test_questions_outside_our_data_get_no_second_look(reader, question):
    assert second_look(question, reader) is None


def test_a_why_question_gets_no_second_look():
    class NoDatabase:
        def execute(self, *_):
            raise AssertionError("should stop before the database")

    assert second_look("Why did Pfizer's revenue fall after fiscal 2022?", NoDatabase()) is None
