"""Tests for conditions such as "net margin above 20%" (task 3.12, D043).

Reading them needs no database; the answers run as the read-only user.
"""

import json

import psycopg
import pytest

from finsight.config import ConfigError
from finsight.text_to_sql.answer import Lookup, build_answer
from finsight.text_to_sql.conditions import conditions_in
from finsight.text_to_sql.form import ask_form, form_prompt
from finsight.text_to_sql.models import Reply
from finsight.text_to_sql.runner import reader_conninfo, run_query


def read(question, fallback=()):
    found = conditions_in(question, fallback)
    assert found.problem is None, found.problem
    return [str(c) for c in found.conditions]


@pytest.mark.parametrize("question, expected", [
    ("Which companies had an operating margin above 30% in fiscal 2023?", ["operating_margin > 0.3"]),
    ("companies with revenue over $100 billion", ["revenue > 100000000000"]),
    ("Who had net income below $5B in 2022?", ["net_income < 5000000000"]),
    ("Which companies had more than $20 billion in cash?", ["cash > 20000000000"]),
    ("Who has at least $1.5 trillion in total assets", ["total_assets >= 1500000000000"]),
    ("Which firms have a current ratio of 1.5 or more?", ["current_ratio >= 1.5"]),
    ("Which companies have a debt to equity under 1?", ["debt_to_equity < 1"]),
    ("no more than $500 million of inventory", ["inventory <= 500000000"]),
    ("gross margin between 40 and 60%", ["gross_margin >= 0.4", "gross_margin <= 0.6"]),
    ("operating profit above $10bn", ["operating_income > 10000000000"]),
    ("eps above $5", ["eps_diluted > 5"]),
    # change over time
    ("Which companies grew sales by more than 15% in 2023?", ["revenue change > 0.15"]),
    ("Whose capex rose more than $5 billion from 2021 to 2023?", ["capex change > 5000000000"]),
    ("Whose net income fell more than 10% in 2020?", ["net_income change < -0.1"]),
    ("more than 10% growth in operating cash flow", ["operating_cash_flow change > 0.1"]),
    ("Which companies doubled their revenue between 2018 and 2023?", ["revenue change >= 1"]),
    ("Which companies' revenue fell in 2023?", ["revenue change < 0"]),
    ("List companies that grew free cash flow in 2023", ["free_cash_flow change > 0"]),
    # two conditions, or one for two figures
    ("Which grew revenue more than 10% and net income more than 15%?",
     ["revenue change > 0.1", "net_income change > 0.15"]),
    ("revenue over $100 billion and a net margin above 10%", ["revenue > 100000000000", "net_margin > 0.1"]),
    ("Which grew both revenue and capex by more than 20%?", ["revenue change > 0.2", "capex change > 0.2"]),
    ("Rank companies by revenue with a gross margin above 50%", ["gross_margin > 0.5"]),
    ("Which companies grew revenue more than 5% with free cash flow above $10 billion?",
     ["revenue change > 0.05", "free_cash_flow > 10000000000"]),
    # a share of another figure
    ("Which companies spend more than 10% of revenue on R&D?", ["r_and_d / revenue > 0.1"]),
    ("capex above 15% of sales", ["capex / revenue > 0.15"]),
    ("who spends over $20bn a year on capex", ["capex > 20000000000"]),
    ("Which companies returned over $30 billion to shareholders?", ["cash_returned_to_shareholders > 30000000000"]),
    # words instead of numbers, and one figure against another
    ("Which companies lost money in 2022?", ["net_income < 0"]),
    ("Who had a net loss of more than $5 billion?", ["net_income < -5000000000"]),
    ("Which companies had negative free cash flow in 2022?", ["free_cash_flow < 0"]),
    ("Which companies have more cash than total debt?", ["cash > total_debt"]),
    ("Whose buybacks were higher than their dividends in 2023?", ["share_buybacks > dividends_paid"]),
    ("Which companies spent more on R&D than they paid in dividends?", ["r_and_d > dividends_paid"]),
    ("Which companies put less into capex than into buybacks?", ["capex < share_buybacks"]),
])
def test_a_condition_is_read_from_the_question(question, expected):
    assert read(question) == expected


@pytest.mark.parametrize("question", [
    "What was Apple's revenue in fiscal 2024?", "Nike's inventory over the last 6 years",
    "Oracle revenue over 5 years", "revenue between 2019 and 2022", "Which company is the most profitable?",
    "Did revenue recover above 2019 levels?", "Which company's net income dropped the most in 2020?",
    "Whose revenue grew fastest from 2020 to 2021?", "How much did revenue grow over the last 3 years?", "Rank our companies by capex as a share of revenue",
])
def test_ordinary_questions_have_no_condition(question):
    assert read(question) == []


def test_a_condition_without_a_figure_uses_the_only_figure_of_the_form():
    assert read("Which companies made more than $50 billion in 2023?", ("net_income",)) == ["net_income > 50000000000"]


@pytest.mark.parametrize("question", [
    "Which companies have more than 100,000 employees?",  # not a figure of ours
    "Which companies had revenue above 100?",             # 100 what?
    "Which companies had a net margin above $5 billion?",  # wrong unit
    "Which companies had revenue above 20%?",              # a level or growth?
    "Which companies have margins over 40%?",              # which margin?
    "Which companies paid out more than half of their profit as dividends?",
    "Which companies had a net margin above average?",
    "Which companies have more debt than their peers?",
])
def test_an_unclear_condition_is_reported_never_dropped(question):
    found = conditions_in(question, ("revenue",))
    assert found.problem and not found.conditions


# -- answers -----------------------------------------------------------------

@pytest.fixture(scope="module")
def conn():
    try:
        c = psycopg.connect(reader_conninfo(), autocommit=True)
    except (ConfigError, psycopg.OperationalError) as err:
        pytest.skip(f"no database or no read-only user: {err}")
    yield c
    c.close()


class FormModel:
    name = "scripted"

    def __init__(self, **kw):
        d = dict(answerable=True, asks_why=False, companies=["ALL"], figures=["revenue"], divide_by="none", task="values",
                 period="fiscal_years", from_year=2023, to_year=2023, from_quarter=0, to_quarter=0, n=0)
        self.text = json.dumps(d | kw)

    def reply(self, system, question, schema=None):
        return Reply(self.text, self.name, 0.0)


def screen(conn, question, **filled):
    a = ask_form(question, FormModel(**filled), conn, "prompt", free_sql=False)
    assert a.error is None, a.error
    return a


def names(a):
    at = a.result.columns.index("short_name")
    return {r[at] for r in a.result.rows}


def by_hand(conn, sql):
    return {r[0] for r in run_query(sql, conn).rows}


GROWTH = ("select n.short_name from annual_wide n join annual_wide o on o.ticker = n.ticker"
          " and o.fiscal_year = n.fiscal_year - 1 where n.fiscal_year = 2023 and ")


@pytest.mark.parametrize("question, filled, sql", [
    ("Which companies had an operating margin above 25% in fiscal 2023?", dict(figures=["operating_margin"], task="rank"),
     "select short_name from annual_wide where fiscal_year = 2023 and operating_income / revenue > 0.25"),
    ("Which companies grew sales by more than 5% in 2023?", dict(task="growth", from_year=2022),
     GROWTH + "n.revenue / o.revenue - 1 > 0.05"),
    # the model missed that this is about growth, and named only one of the figures
    ("Which grew both revenue and capex by more than 5% in 2023?", dict(),
     GROWTH + "n.revenue / o.revenue - 1 > 0.05 and n.capex / o.capex - 1 > 0.05"),
    ("Whose net income fell more than 10% in 2023?", dict(figures=["net_income"], task="rank_growth", from_year=2022),
     GROWTH + "o.net_income > 0 and n.net_income / o.net_income - 1 < -0.10"),
    ("Which companies grew revenue more than 5% with an operating margin above 20% in 2023?", dict(task="growth"),
     GROWTH + "n.revenue / o.revenue - 1 > 0.05 and n.operating_income / n.revenue > 0.20"),
    ("Which companies spend more than 10% of revenue on R&D in 2023?", dict(figures=["r_and_d"]),
     "select short_name from annual_wide where fiscal_year = 2023 and r_and_d / revenue > 0.10"),
    ("Which companies lost money in 2022?", dict(figures=["net_income"], from_year=2022, to_year=2022),
     "select short_name from annual_wide where fiscal_year = 2022 and net_income < 0"),
    ("Whose buybacks were higher than their dividends in 2023?", dict(figures=["share_buybacks"]),
     "select short_name from annual_wide where fiscal_year = 2023 and share_buybacks > dividends_paid"),
    ("Which companies had a net margin above 15% every year from 2020 to 2023?",
     dict(figures=["net_margin"], from_year=2020),
     "select short_name from annual_wide where fiscal_year between 2020 and 2023 group by 1"
     " having count(*) filter (where net_income / revenue > 0.15) = 4"),
    ("Which companies grew revenue more than 2% every year from 2021 to 2023?", dict(task="growth", from_year=2021),
     "select n.short_name from annual_wide n join annual_wide o on o.ticker = n.ticker and o.fiscal_year = n.fiscal_year - 1"
     " where n.fiscal_year between 2021 and 2023 group by 1 having count(*) filter (where n.revenue / o.revenue > 1.02) = 3"),
    # the model listed its own guess of the winners instead of ALL
    ("Which companies had revenue over $300 billion in 2023?", dict(companies=["WMT", "AAPL"]),
     "select short_name from annual_wide where fiscal_year = 2023 and revenue > 300e9"),
    ("Which companies had revenue over $100 billion in Q4 2023?", dict(period="quarters", from_quarter=4, to_quarter=4),
     "select short_name from quarterly_wide where fiscal_year = 2023 and quarter = 4 and revenue > 100e9"),
    ("Which of Apple, Nike and Walmart had revenue above $100 billion in 2023?", dict(companies=["AAPL", "NKE", "WMT"]),
     "select short_name from annual_wide where fiscal_year = 2023 and ticker in ('AAPL', 'WMT') and revenue > 100e9"),
])
def test_only_the_companies_that_pass_are_listed(conn, question, filled, sql):
    expected = by_hand(conn, sql)
    assert 0 < len(expected) < 15  # the test means something
    a = screen(conn, question, **filled)
    assert names(a) == expected, a.sql


def test_the_answer_says_how_many_passed_and_shows_the_figure_with_its_source(conn):
    a = screen(conn, "Which companies had a net margin above 30% in fiscal 2023?", figures=["net_margin"])
    answer = build_answer(a, Lookup(conn))
    assert f"{len(names(a))} of 15 companies had net margin above 30%" in answer.notes[0]
    assert answer.sources


def test_nobody_passing_is_an_answer_not_missing_data(conn):
    a = screen(conn, "Which companies had a net margin above 95% in fiscal 2023?", figures=["net_margin"])
    answer = build_answer(a, Lookup(conn))
    assert answer.title == "None of the 15 companies had net margin above 95%"
    assert "no rows" not in answer.to_text()


def test_companies_that_could_not_be_checked_are_named(conn):
    missing = by_hand(conn, "select short_name from annual_wide where fiscal_year = 2023 and r_and_d is null")
    assert missing
    a = screen(conn, "Which companies spent more than $10 billion on R&D in 2023?", figures=["r_and_d"])
    note, = [n for n in a.form_notes if "could not be checked" in n]
    assert all(m in note for m in missing)


def test_an_unclear_condition_gets_a_question_back_not_a_list(conn):
    a = screen(conn, "Which companies have more than 100,000 employees?")
    assert a.outcome == "no query" and "more than 100,000" in a.no_query_reason


def test_a_yes_no_question_about_one_company_still_shows_its_figure(conn):
    a = screen(conn, "Did Nike have a net margin above 20% in 2023?", companies=["NKE"], figures=["net_margin"])
    assert names(a) == {"Nike"}


def test_the_models_instructions_do_not_change(conn):
    assert "condition" not in form_prompt(conn).lower()  # code reads conditions; saved replies stay valid
