"""Tests for the form path (task 3.10, D041): reading, checking, and the SQL code writes.

The SQL runs on the local database as the read-only user (skipped without it).
"""

import itertools
import json
from decimal import Decimal

import psycopg
import pytest

from finsight.config import ConfigError
from finsight.text_to_sql.answer import Lookup, build_answer
from finsight.text_to_sql.form import EXAMPLES, PERIODS, TASKS, ask_form, check_form, form_prompt, read_form, schema
from finsight.text_to_sql.form_sql import CALCULATED, CannotBuild, Form, build_sql, load_db_catalog
from finsight.text_to_sql.guide import load_examples
from finsight.text_to_sql.models import Reply
from finsight.text_to_sql.runner import QueryFailed, reader_conninfo, run_query


@pytest.fixture(scope="module")
def conn():
    try:
        c = psycopg.connect(reader_conninfo(), autocommit=True)
    except (ConfigError, psycopg.OperationalError) as err:
        pytest.skip(f"no database or no read-only user: {err}")
    yield c
    c.close()


@pytest.fixture(scope="module")
def cat(conn):
    return load_db_catalog(conn)


class FormModel:
    name = "scripted"

    def __init__(self, *texts):
        self.texts, self.schemas = list(texts), []

    def reply(self, system, question, schema=None):
        self.schemas.append(schema)
        return Reply(self.texts.pop(0), self.name, 0.0)


def form(**kw):
    base = dict(companies=("AAPL",), figures=("revenue",), from_year=2024, to_year=2024)
    return Form(**(base | kw))


def rows(f, cat, conn):
    r = run_query(build_sql(f, cat, conn), conn)
    return [dict(zip(r.columns, row)) for row in r.rows]


def text(**kw):
    d = dict(answerable=True, asks_why=False, companies=["AAPL"], figures=["revenue"], divide_by="none", task="values",
             period="fiscal_years", from_year=2024, to_year=2024, from_quarter=0, to_quarter=0, n=0)
    return json.dumps(d | kw)


# -- the SQL ---------------------------------------------------------------

def test_every_task_period_and_figure_runs_or_is_left_to_free_sql(conn, cat):
    built = 0
    tasks = [t for t in TASKS if t != "other"]
    # every shape of query with one figure of each kind, then every figure once
    kinds = ["revenue", "cash", "free_cash_flow", "operating_margin", "return_on_equity"]
    cases = [*itertools.product(tasks, PERIODS, kinds, (("AAPL",), ("AAPL", "WMT"))),
             *itertools.product(tasks, ["fiscal_years"], ["revenue"], (("ALL",),)),
             *itertools.product(["values", "growth"], ["fiscal_years"], [*CALCULATED, *cat.metrics], (("DE", "T"),))]
    for task, period, fig, tickers in cases:
        f = Form(companies=tickers, figures=(fig,), task=task, period=period, from_year=2021, to_year=2023, n=3)
        try:
            sql = build_sql(f, cat, conn)
        except CannotBuild:
            continue
        built += 1
        try:
            run_query(sql + "\nlimit 5", conn)
        except QueryFailed as err:
            pytest.fail(f"{f}\n{sql}\n{err}")
    assert built > 350


def test_the_forms_give_the_same_numbers_as_the_hand_checked_teaching_sql(conn, cat):
    sql_of = {e.question: e.sql for e in load_examples() if e.sql}
    compared = 0
    for q, f in EXAMPLES:
        if q not in sql_of or "Which filing" in q:
            continue
        expected = {round(v, 6) for row in run_query(sql_of[q], conn).rows for v in row if isinstance(v, Decimal)}
        got = {round(v, 6) for row in run_query(build_sql(check_form(read_form(f, cat), q, conn, cat).form, cat, conn),
                                                conn).rows for v in row if isinstance(v, Decimal)}
        assert expected <= got, (q, expected - got)
        compared += 1
    assert compared >= 9


def test_growth_shows_every_year_and_the_change(conn, cat):
    r, = rows(form(companies=("AMZN",), figures=("net_income",), task="growth", from_year=2020), cat, conn)
    assert [k for k in r if k[-4:].isdigit()] == [f"net_income_{y}" for y in range(2020, 2025)]
    assert r["net_income_change"] == r["net_income_2024"] - r["net_income_2020"]
    assert abs((1 + r["net_income_growth_per_year"]) ** 4 - 1 - r["net_income_growth"]) < Decimal("1e-9")


def test_no_percentage_from_a_negative_start(conn, cat):
    r, = rows(form(companies=("T",), figures=("net_income",), task="growth", from_year=2022, to_year=2023), cat, conn)
    assert r["net_income_growth"] is None and r["net_income_change"] == 22_924_000_000


def test_a_missing_year_gives_no_total_instead_of_a_partial_one(conn, cat):
    got = rows(form(companies=("DE",), figures=("long_term_debt",), task="average", from_year=2020), cat, conn)
    assert any(r["long_term_debt"] is None for r in got) and all(r["long_term_debt_average"] is None for r in got)


def test_yearly_growth_covers_the_first_year_too(conn, cat):
    got = rows(form(task="yearly_growth", from_year=2022), cat, conn)
    assert [r["fiscal_year"] for r in got] == [2022, 2023, 2024] and got[0]["revenue_growth"] is not None


def test_a_calendar_year_is_four_quarters_for_a_june_to_november_year_end(conn, cat):
    got = rows(form(period="calendar_years", from_year=2023, to_year=2023), cat, conn)
    assert len(got) == 4 and got[0]["revenue_total"] == sum(r["revenue"] for r in got)


def test_balances_and_ratios_are_never_added_up(conn, cat):
    for fig in ("cash", "eps_diluted", "operating_margin", "total_debt"):
        with pytest.raises(CannotBuild):
            build_sql(form(figures=(fig,), task="total", from_year=2022), cat, conn)


def test_names_outside_the_lists_never_reach_the_sql(conn, cat):
    for bad in (dict(figures=("revenue; drop table x",)), dict(companies=("TSLA",)), dict(divide_by="1=1")):
        with pytest.raises(CannotBuild):
            build_sql(form(**bad), cat, conn)


# -- reading and checking ----------------------------------------------------

def test_a_reply_that_is_not_a_form_is_none(cat):
    assert read_form("SELECT 1", cat) is None and read_form('{"task": "dance"}', cat) is None


def test_unknown_names_are_dropped(cat):
    f = read_form(text(companies=["TSLA", "AAPL"], figures=["vibes", "revenue"]), cat)
    assert f.companies == ("AAPL",) and f.figures == ("revenue",)


@pytest.mark.parametrize("question, filled, expected", [
    ("msft revenue 2021", {}, dict(companies=("MSFT",), from_year=2021, to_year=2021)),
    ("Nvida revenue in fiscal 2021", {}, dict(companies=("NVDA",))),
    ("Pfizer's return on equity in 2021", dict(figures=["net_income", "total_equity"]),
     dict(figures=("return_on_equity",), companies=("PFE",))),
    ("Nike's inventory over the last 6 years", dict(figures=["inventory"], from_year=2013, to_year=2018),
     dict(period="last_n_years", n=6)),
    ("Oracle revenue in the second quarter of fiscal 2023", {}, dict(period="quarters", from_quarter=2, to_quarter=2)),
    ("IBM's revenue growth in 2022", dict(task="growth"), dict(from_year=2021, to_year=2022)),
    ("IBM's capex over the last twelve months", dict(figures=["capex"]),
     dict(period="last_n_quarters", n=4, task="total")),
    ("What is Walmart's net income?", dict(figures=["net_income"]), dict(period="latest_year")),
    ("Capex as a share of revenue at Nike in 2020", dict(figures=["capex", "revenue"], divide_by="revenue"),
     dict(figures=("capex",), divide_by="revenue")),
])
def test_the_question_wins_over_the_form(conn, cat, question, filled, expected):
    checked = check_form(read_form(text(**filled), cat), question, conn, cat)
    assert checked.refusal is None
    assert {k: getattr(checked.form, k) for k in expected} == expected


@pytest.mark.parametrize("question", [
    "What was Tesla's revenue in 2024?", "What is Apple's stock price?", "Will Nike's revenue grow in 2030?",
    "Should I buy Oracle?", "What was Pfizer's adjusted EPS in 2023?", "How much did Apple earn from the iPhone in 2024?",
])
def test_questions_we_never_answer_are_refused_even_if_the_model_fills_in_a_form(conn, cat, question):
    assert check_form(read_form(text(), cat), question, conn, cat).refusal


def test_a_wrong_refusal_is_overruled_without_asking_again(conn, cat):
    checked = check_form(read_form(text(answerable=False), cat), "What was Apple's revenue in 2021?", conn, cat)
    assert checked.refusal is None and checked.form.from_year == 2021


# -- the whole path ------------------------------------------------------------

def test_the_answer_has_the_assumption_and_a_source(conn, cat):
    model = FormModel(text(companies=["COST"], figures=["net_income"], from_year=2012, to_year=2012))
    a = ask_form("What's costco's profit in 2012?", model, conn, "prompt")
    answer = build_answer(a, Lookup(conn))
    assert answer.lines == ["Net income: $1,709 million [1]"] and answer.sources
    assert '"profit" was read as net income' in answer.notes[0]
    assert model.schemas == [schema(cat)]


def test_old_years_are_never_passed_off_as_the_latest(conn):
    model = FormModel(text(companies=["ORCL"], figures=["gross_margin"], period="last_n_years", n=4))
    a = ask_form("Oracle gross margin over the last 4 years", model, conn, "prompt")
    assert "newest gross margin for Oracle in our data is fiscal 2018" in a.form_notes[0]


def test_growth_is_readable_and_every_stored_figure_has_its_source(conn):
    model = FormModel(text(companies=["PFE"], task="growth", from_year=2021, to_year=2022))
    answer = build_answer(ask_form("Pfizer revenue growth from 2021 to 2022", model, conn, "prompt"), Lookup(conn))
    assert answer.lines[0].startswith("Revenue, fiscal 2021: $") and answer.lines[0].endswith("]")
    assert answer.lines[2].startswith("Revenue change: $") and "[" not in answer.lines[2]
    assert answer.lines[3].endswith("%")


def test_a_question_that_does_not_fit_goes_to_free_sql(conn):
    model = FormModel(text(task="other"), "```sql\nSELECT 1.5 AS x\n```")
    a = ask_form("Apple's revenue in 2024, somehow else", model, conn, "prompt", "system")
    assert a.sql == "SELECT 1.5 AS x" and a.form is None and a.form_skipped
    assert model.schemas[1] is None


def test_the_prompt_lists_every_company_and_figure(conn, cat):
    p = form_prompt(conn)
    assert all(t in p for t in cat.tickers) and all(m in p for m in (*cat.metrics, *CALCULATED))


def test_every_example_form_is_complete(cat):
    for q, f in EXAMPLES:
        assert set(json.loads(f)) == set(schema(cat)["required"]), q


def test_a_form_without_an_end_year_does_not_crash(conn):
    # found by the real-user test run (D042): the date note looked up "year 0"
    model = FormModel(text(companies=["NKE"], from_year=2018, to_year=0))
    a = ask_form("Nike revenue starting 2018", model, conn, prompt="", free_sql=False)
    assert a.outcome == "rows" and any("Nike's ends in May" in n for n in a.form_notes)


# -- "last fiscal year" across companies: each one's own newest year -----------

NEWEST = """select c.short_name, a.fiscal_year, a.revenue / p.revenue - 1, a.net_income / a.revenue
from companies c join lateral (select * from annual_wide w where w.cik = c.cik and revenue is not null
                               order by fiscal_year desc limit 1) a on true
join annual_wide p on p.cik = c.cik and p.fiscal_year = a.fiscal_year - 1"""


@pytest.mark.parametrize("question, form, keep", [
    ("Which companies revenue growth is more than 30% last fiscal year?", dict(task="rank_growth"), lambda g, m: g > 0.3),
    ("Which companies revenue growth is more than 15% last fiscal year?", dict(task="rank_growth"), lambda g, m: g > 0.15),
    ("Whose revenue fell last year?", dict(task="rank_growth"), lambda g, m: g < 0),
    ("Which companies have a net margin above 25% in the latest year?", dict(task="rank", figures=["net_margin"]),
     lambda g, m: m > 0.25),
    ("Which companies grew revenue more than 15% and have a net margin above 30% in the latest year?",
     dict(task="rank_growth", figures=["revenue", "net_margin"]), lambda g, m: g > 0.15 and m > 0.3),
])
def test_the_latest_year_is_each_companys_own(conn, question, form, keep):
    model = FormModel(text(companies=["ALL"], period="latest_year", **form))
    a = ask_form(question, model, conn, "prompt", free_sql=False)
    name, year = a.result.columns.index("short_name"), a.result.columns.index("fiscal_year")
    expected = {(n, y) for n, y, growth, margin in conn.execute(NEWEST).fetchall() if keep(growth, margin)}
    assert expected and {(r[name], r[year]) for r in a.result.rows} == expected
    if len({y for _, y in expected}) > 1:
        assert any("own latest fiscal year" in n for n in a.form_notes)


def test_a_figure_missing_in_the_newest_year_is_said_not_replaced_by_an_old_one(conn):
    model = FormModel(text(companies=["ALL"], figures=["gross_margin"], task="rank", period="latest_year"))
    a = ask_form("Which companies have a gross margin above 60%, latest year?", model, conn, "prompt", free_sql=False)
    assert "Oracle" not in {r[0] for r in a.result.rows}  # its newest gross margin is fiscal 2018
    assert any("could not be checked" in n and "Oracle" in n for n in a.form_notes)
