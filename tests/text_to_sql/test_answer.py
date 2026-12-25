"""Tests for the answer format (task 3.7).

Most tests use a fake lookup, so they need no database. The last ones run
the teaching examples and the 83 reference queries as the read-only user, and
are skipped without the local PostgreSQL server.
"""

import tomllib
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import psycopg
import pytest

from finsight.config import ConfigError
from finsight.text_to_sql.answer import Lookup, Source, Traced, build_answer
from finsight.text_to_sql.ask import Attempt
from finsight.text_to_sql.guide import load_examples
from finsight.text_to_sql.runner import QueryResult, reader_conninfo, run_query

ROOT = Path(__file__).resolve().parents[2]
ORCL, AAPL = 1341439, 320193
TEN_K = Source("10-K", date(2022, 6, 21), "https://www.sec.gov/oracle-2022-10k")


class FakeLookup:
    """Stored values: Oracle FY2021 total assets and revenue; Apple FY2020 R&D missing."""

    def __init__(self):
        self.values = {
            Decimal("131107000000"): [
                Traced(1, ORCL, "total_assets", "Total assets", "USD", 2021, "FY", date(2021, 5, 31), "as filed", "used"),
                Traced(2, ORCL, "total_assets", "Total assets", "USD", 2021, "FY", date(2021, 5, 31), "as filed", "older"),
                Traced(3, ORCL, "total_assets", "Total assets", "USD", 2021, "Q4", date(2021, 5, 31), "as filed", "used")],
            Decimal("40479000000"): [
                Traced(4, ORCL, "revenue", "Revenue", "USD", 2021, "FY", date(2021, 5, 31), "as filed", "used")],
            Decimal("5.25"): [  # two different stored values of the same number
                Traced(5, ORCL, "eps_basic", "Basic EPS", "USD/shares", 2021, "FY", date(2021, 5, 31), "as filed", "used"),
                Traced(6, ORCL, "eps_diluted", "Diluted EPS", "USD/shares", 2021, "FY", date(2021, 5, 31), "as filed", "used")],
        }
        self.asked = []

    def companies(self):
        return [(ORCL, "ORCL", "Oracle", "Oracle Corporation", []),
                (AAPL, "AAPL", "Apple", "Apple Inc.", [])]

    def metric_labels(self):
        return {"total_assets": ("Total assets", "USD"), "revenue": ("Revenue", "USD"),
                "r_and_d": ("Research and development expense", "USD"),
                "eps_basic": ("Basic EPS", "USD/shares"), "eps_diluted": ("Diluted EPS", "USD/shares")}

    def trace(self, value, cik, fiscal_year, period, period_end):
        self.asked.append((value, cik, fiscal_year, period, period_end))
        return [t for t in self.values.get(value, [])
                if (cik is None or t.cik == cik) and (fiscal_year is None or t.fiscal_year == fiscal_year)
                and (period is None or t.period == period) and (period_end is None or t.period_end == period_end)]

    def sources(self, value_id):
        return [TEN_K] if value_id in (1, 4) else []

    def missing(self, cik, metric, fiscal_year):
        return {(AAPL, "r_and_d", 2020): ("not reported", None),
                (ORCL, "revenue", 2024): ("reported, not in our data",
                                          "FY2024 10-K: total revenues 52,961M under Oracle's own tag (AUDIT I99)")
                }.get((cik, metric, fiscal_year))

    def latest(self, cik, metric):
        if (cik, metric) == (ORCL, "revenue"):
            return self.values[Decimal("40479000000")][0]
        return None

    def value(self, value_id):
        return {4: Decimal("40479000000")}[value_id]

    def coverage(self, ciks):
        return [(datetime(2026, 11, 25, 21, 25), date(2026, 9, 11))]


def attempt(columns, rows, question="?"):
    return Attempt(question, None, "SELECT 1", QueryResult(tuple(columns), rows, False, 0.01), None, None)


def test_one_figure_gets_its_period_unit_source_and_as_of_date():
    a = build_answer(attempt(["short_name", "fiscal_year", "period_end", "total_assets", "unit"],
                             [("Oracle", 2021, date(2021, 5, 31), Decimal("131107000000"), "USD")]), FakeLookup())
    text = a.to_text()
    assert a.kind == "figures"
    assert a.title == "Oracle | fiscal 2021 (year ended May 31, 2021)"
    assert "Total assets: $131,107 million [1]" in text
    assert "[1] 10-K filed Jun 21, 2022: https://www.sec.gov/oracle-2022-10k" in text
    assert "Data as of Nov 25, 2026" in text
    assert "unit" not in text.lower().split("sources")[0].replace("units", "")  # the unit column is folded in


def test_the_latest_year_end_value_is_chosen_over_older_copies_and_q4():
    lookup = FakeLookup()
    a = build_answer(attempt(["ticker", "fiscal_year", "total_assets"],
                             [("ORCL", 2021, Decimal("131107000000"))]), lookup)
    assert "[1]" in a.lines[0]
    assert lookup.asked[0] == (Decimal("131107000000"), ORCL, 2021, "FY", None)


def test_a_number_given_in_millions_still_finds_its_source():
    a = build_answer(attempt(["short_name", "fiscal_year", "revenue_usd_m"],
                             [("Oracle", 2021, Decimal("40479"))]), FakeLookup())
    assert a.lines == ["Revenue: $40,479 million [1]"]


def test_calculated_numbers_have_no_source_and_say_so():
    a = build_answer(attempt(["short_name", "fiscal_year", "revenue", "total_assets", "asset_turnover", "margin"],
                             [("Oracle", 2021, Decimal("40479000000"), Decimal("131107000000"),
                               Decimal("0.3087"), Decimal("0.25"))]), FakeLookup())
    assert "Asset turnover: 0.3087" in a.lines
    assert "Margin: 25.0%" in a.lines
    assert any("not stored figures" in n for n in a.notes)


def test_columns_named_in_percent_or_billions_are_shown_as_named():
    a = build_answer(attempt(["short_name", "fiscal_year", "gross_margin_pct", "revenue_usd_bn", "change_pts"],
                             [("Oracle", 2021, Decimal("69.76"), Decimal("245.1"), Decimal("0.2"))]), FakeLookup())
    assert a.lines == ["Gross margin: 69.76%", "Revenue: $245.1 billion", "Change: 0.2 points"]


def test_a_calculated_dollar_figure_uses_the_rows_scale():
    a = build_answer(attempt(["short_name", "fiscal_year", "revenue_usd_m", "half_usd_m"],
                             [("Oracle", 2021, Decimal("40479"), Decimal("20239.5"))]), FakeLookup())
    assert "Half: $20,239.5 million" in a.lines


def test_a_gap_is_not_available_with_its_reason_never_zero():
    a = build_answer(attempt(["short_name", "fiscal_year", "r_and_d"], [("Apple", 2020, None)]), FakeLookup())
    assert a.lines == ["Research and development expense: not available (the company did not report it)"]
    assert "$0" not in a.to_text()


def test_a_missing_figure_shows_what_the_filing_says_and_the_latest_year_we_have():
    a = build_answer(attempt(["short_name", "fiscal_year", "revenue"], [("Oracle", 2024, None)]), FakeLookup())
    assert a.lines == ["Revenue: not available (the company reported it, but our data does not have it)"]
    assert any("what the filing shows: FY2024 10-K: total revenues 52,961M" in n for n in a.notes)
    assert not any("AUDIT" in n for n in a.notes)  # internal audit codes are not shown
    assert "The latest revenue for Oracle in our data is fiscal 2021: $40,479 million [1]" in a.notes


def test_an_empty_result_explains_the_gap_from_the_question_and_the_query():
    sql = "SELECT fiscal_year, value FROM annual_values WHERE ticker = 'ORCL' AND metric = 'revenue' AND fiscal_year = 2024"
    a = build_answer(Attempt("What was Oracle's revenue in 2024?", None, sql,
                             QueryResult(("fiscal_year", "value"), [], False, 0.01), None, None), FakeLookup())
    assert a.kind == "no data"
    assert a.lines[1] == "Oracle, revenue, fiscal 2024: the company reported it, but our data does not have it"
    assert a.lines[-1] == "The latest revenue for Oracle in our data is fiscal 2021: $40,479 million [1]"
    assert a.sources == [TEN_K] and a.as_of


def test_an_empty_result_says_when_a_figure_is_not_in_our_data_at_all():
    sql = "SELECT r_and_d FROM annual_wide WHERE short_name ilike 'apple%'"
    a = build_answer(Attempt("Apple R&D?", None, sql, QueryResult(("r_and_d",), [], False, 0.01), None, None),
                     FakeLookup())
    assert "Our data has no research and development expense for Apple in any year." in a.lines


def test_a_later_year_in_our_data_is_not_called_the_latest():
    sql = "SELECT value FROM annual_values WHERE ticker = 'ORCL' AND metric = 'revenue'"
    a = build_answer(Attempt("Oracle revenue in 2019?", None, sql, QueryResult(("value",), [], False, 0.01),
                             None, None), FakeLookup())
    assert not any("latest" in line for line in a.lines)


def test_an_ambiguous_match_gets_no_source():
    a = build_answer(attempt(["short_name", "fiscal_year", "per_share"], [("Oracle", 2021, Decimal("5.25"))]),
                     FakeLookup())
    assert "[1]" not in a.lines[0]


def test_the_column_name_settles_an_ambiguous_match():
    a = build_answer(attempt(["short_name", "fiscal_year", "eps_diluted"], [("Oracle", 2021, Decimal("5.25"))]),
                     FakeLookup())
    assert a.lines == ["Diluted EPS: $5.25 per share"]  # traced to value 6, which has no source in the fake


def test_without_a_company_nothing_is_traced():
    lookup = FakeLookup()
    a = build_answer(attempt(["total_assets"], [(Decimal("131107000000"),)], "Total assets of two firms?"), lookup)
    assert lookup.asked == [] and a.sources == []


def test_the_company_named_in_the_question_is_used_when_the_row_has_none():
    a = build_answer(attempt(["fiscal_year", "total_assets"], [(2021, Decimal("131107000000"))],
                             "What were ORCL's total assets?"), FakeLookup())
    assert a.title.startswith("Oracle") and "[1]" in a.lines[0]


def test_several_rows_make_a_table_with_shared_source_numbers():
    a = build_answer(attempt(["short_name", "fiscal_year", "value"],
                             [("Oracle", 2021, Decimal("131107000000")), ("Oracle", 2021, Decimal("40479000000"))]),
                     FakeLookup())
    assert a.kind == "table"
    assert a.table[0] == ["Short name", "Fiscal year", "Value"]
    assert a.table[1][2] == "$131,107 million [1]" and a.table[2][2] == "$40,479 million [1]"
    assert len(a.sources) == 1


def test_shapes_without_figures():
    no_rows = build_answer(attempt(["x"], []), FakeLookup())
    assert no_rows.kind == "no data" and "not mean the value is zero" in no_rows.to_text()
    refused = build_answer(Attempt("Tesla?", None, None, None, "Tesla is not in the database", None), FakeLookup())
    assert refused.kind == "cannot answer" and "Tesla is not in the database" in refused.to_text()
    failed = build_answer(Attempt("?", None, "SELECT", None, None, "QueryFailed: boom"), FakeLookup())
    assert failed.kind == "error" and "boom" in failed.to_text()


def test_stored_figures_are_never_rounded():
    a = build_answer(attempt(["short_name", "fiscal_year", "odd_usd"], [("Oracle", 2021, Decimal("1234567"))]),
                     FakeLookup())
    assert a.lines == ["Odd: 1,234,567"]  # untraced and no dollar figure in the row: shown as is


# -- with the database ---------------------------------------------------------

@pytest.fixture(scope="module")
def reader():
    try:
        conn = psycopg.connect(reader_conninfo(), connect_timeout=3, autocommit=True)
    except (ConfigError, psycopg.OperationalError) as err:
        pytest.skip(f"no database or no read-only user: {err}")
    with conn:
        yield conn


def test_oracle_total_assets_come_from_the_next_years_10k(reader):
    e = next(x for x in load_examples() if x.id == "E01")
    a = build_answer(Attempt(e.question, None, e.sql, run_query(e.sql, reader), None, None), Lookup(reader))
    assert a.lines == ["Total assets: $131,107 million [1]"]
    assert [(s.form, s.filed) for s in a.sources] == [("10-K", date(2022, 6, 21))]


def test_a_derived_q4_cites_both_filings_and_says_how(reader):
    e = next(x for x in load_examples() if x.id == "E16")
    a = build_answer(Attempt(e.question, None, e.sql, run_query(e.sql, reader), None, None), Lookup(reader))
    assert {s.form for s in a.sources} == {"10-K", "10-Q"}
    assert any("full year minus the first 9 months" in n for n in a.notes)


def test_every_reference_query_gets_an_answer_and_sources(reader):
    items = tomllib.loads((ROOT / "eval" / "questions.toml").read_text())
    questions = [q for v in items.values() if isinstance(v, list) for q in v if q.get("sql")]
    assert len(questions) == 83
    lookup, with_sources = Lookup(reader), 0
    for q in questions:
        a = build_answer(Attempt(q["question"], None, q["sql"], run_query(q["sql"], reader), None, None), lookup)
        assert a.to_text()
        with_sources += bool(a.sources)
    # Measured Dec 21, 2026: 63 of 83. The other 20 key queries return only a
    # calculated or rounded number (a margin, "in billions"), which has no stored source.
    assert with_sources >= 63, with_sources
