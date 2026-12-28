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

    def newest(self, cik):
        return 2026, date(2026, 8, 31), date(2026, 9, 11), date(2026, 11, 25)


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
    assert a.lines == ["Odd: $1,234,567"]  # untraced: this large it is dollars, still every digit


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
    # Measured Dec 28, 2026: 61 of 83 (63 before, but two were false: IBM's 39.6 days
    # matched 39.6 billion dollars and Oracle's 29% margin 29 million, D048). The other 22 key queries return only a
    # calculated or rounded number (a margin, "in billions"), which has no stored source.
    assert with_sources == 61, with_sources


def test_a_large_calculated_amount_alone_in_its_row_is_shown_in_dollars():
    from finsight.text_to_sql.answer import _format_calculated
    assert _format_calculated("total_debt_excl_leases", Decimal(44762000000), None) == "$44,762 million"
    assert _format_calculated("shares_bought_back", Decimal(44762000000), None) == "44,762,000,000"
    assert _format_calculated("companies", Decimal(15), None) == "15"


def test_columns_and_lines_with_nothing_in_them_are_left_out():
    cols = ["short_name", "fiscal_year", "revenue", "missing_reason"]
    one = build_answer(attempt(cols, [("Oracle", 2021, None, None)]), FakeLookup())
    assert not any(line.startswith("Missing reason") for line in one.lines)
    two = build_answer(attempt(cols, [("Oracle", 2021, None, None), ("Oracle", 2020, None, None)]), FakeLookup())
    assert two.table[0] == ["Short name", "Fiscal year", "Revenue"] and all(len(r) == 3 for r in two.table)


def test_a_change_in_a_rate_is_shown_in_percentage_points():
    from finsight.text_to_sql.answer import _format_calculated
    assert _format_calculated("change_in_rate_from_prior_year", Decimal("0.0402"), None) == "4.0 points"
    assert _format_calculated("net_margin_change", Decimal("-0.0126"), None) == "-1.3 points"
    assert _format_calculated("revenue_change_pct", Decimal("4.02"), None) == "4.02%"
    assert _format_calculated("revenue_growth", Decimal("0.0402"), None) == "4.0%"


# -- found by the pretend users (D048) ---------------------------------------

def with_sql(sql, columns, rows, question="?"):
    return Attempt(question, None, sql, QueryResult(tuple(columns), rows, False, 0.01), None, None)


def percent_line(expression, value, column="change_pct"):
    a = build_answer(with_sql(f"SELECT short_name, fiscal_year, {expression} AS {column} FROM y",
                              ["short_name", "fiscal_year", column], [("Oracle", 2021, Decimal(value))]), FakeLookup())
    return a.lines[0]


def test_the_query_decides_whether_a_percent_column_is_a_fraction():
    # 12,011 on 102,466 was shown as "0.1172%": the name ends in pct, the value is a fraction
    assert percent_line("(c.value - p.value) / NULLIF(p.value, 0)", "0.1172") == "Change %: 11.7%"
    assert percent_line("CASE WHEN p.value > 0 THEN (c.value - p.value) / p.value END", "-1.0816") == "Change %: -108.2%"
    assert percent_line("100 * (c.value - p.value) / p.value", "11.72") == "Change %: 11.72%"
    assert percent_line("round((c.value / p.value - 1) * 100.0, 2)", "0.84") == "Change %: 0.84%"


def test_percent_anywhere_in_the_name_gets_its_sign():
    assert percent_line("100 * capex / NULLIF(ocf, 0)", "52.64", "capex_pct_of_ocf") == "Capex pct of ocf: 52.64%"


def test_a_fraction_defined_in_an_earlier_step_is_followed():
    a = build_answer(with_sql("WITH g AS (SELECT cik, (a.v - b.v) / b.v AS growth_pct FROM t)"
                              " SELECT short_name, fiscal_year, g.growth_pct AS best_pct FROM g",
                              ["short_name", "fiscal_year", "best_pct"], [("Oracle", 2021, Decimal("0.25"))]), FakeLookup())
    assert a.lines[0].endswith("25.0%")


def test_dividing_by_a_plain_number_does_not_make_a_fraction():
    assert percent_line("(a.margin_pct + b.margin_pct) / 2", "45.5", "average_margin_pct").endswith("45.5%")


def test_a_distance_from_a_percentage_is_in_points():
    assert percent_line("ni / NULLIF(rev, 0) - 0.12", "0.004179", "net_margin_minus_your_12_percent").endswith("0.4 points")


def test_dollars_per_share_times_shares_is_dollars():
    line = percent_line("value * 10", "51.40", "yearly_dividends_on_10_shares_usd")
    assert line.endswith("$51.40")
    assert percent_line("dividend_per_share * 200", "212.00", "dividends_on_200_shares").endswith("$212")


def test_large_share_counts_are_in_millions_when_nothing_is_lost():
    from finsight.text_to_sql.answer import _format
    assert _format(Decimal(24720000000), "shares") == "24,720 million shares"
    assert _format(Decimal(15004697000), "shares") == "15,004,697,000 shares"


class SplitLookup(FakeLookup):
    """An older share count that equals an unrelated dollar figure of the same year."""

    def __init__(self):
        super().__init__()
        at = (2021, "FY", date(2021, 5, 31), "as filed")
        self.values[Decimal(618000000)] = [Traced(8, ORCL, "goodwill", "Goodwill", "USD", *at, "used"),
                                           Traced(9, ORCL, "diluted_shares", "Diluted shares", "shares", *at, "older")]

    def metric_labels(self):
        return {**super().metric_labels(), "goodwill": ("Goodwill", "USD"), "diluted_shares": ("Diluted shares", "shares")}


def test_a_column_that_names_its_metric_is_not_given_another_metrics_unit():
    a = build_answer(with_sql("SELECT f.value AS diluted_shares_as_first_reported FROM first_reported f",
                              ["short_name", "fiscal_year", "diluted_shares_as_first_reported"],
                              [("Oracle", 2021, Decimal(618000000))]), SplitLookup())
    assert "618 million shares" in a.lines[0] and "$" not in a.lines[0]


def test_an_older_version_is_only_matched_when_the_query_reads_older_versions():
    columns, rows = ["short_name", "fiscal_year", "diluted_shares"], [("Oracle", 2021, Decimal(618000000))]
    plain = build_answer(with_sql("SELECT a - b AS diluted_shares FROM annual_wide", columns, rows), SplitLookup())
    history = build_answer(with_sql("SELECT value AS diluted_shares FROM value_history", columns, rows), SplitLookup())
    assert not any("earlier version" in n for n in plain.notes)
    assert any("earlier version" in n for n in history.notes)


def notes_for(question, fiscal_year, end, quarter=None):
    columns, row = ["short_name", "fiscal_year", "period_end", "revenue"], ["Oracle", fiscal_year, end, Decimal(5)]
    if quarter:
        columns, row = [*columns, "quarter"], [*row, quarter]
    return " ".join(build_answer(attempt(columns, [tuple(row)], question), FakeLookup()).notes)


def test_an_old_year_given_for_last_year_is_said():
    assert "not the latest year" in notes_for("What was Oracle's turnover last year?", 2017, date(2017, 5, 31))
    assert "not the latest year" not in notes_for("What was Oracle's turnover last year?", 2026, date(2026, 5, 31))
    assert "not the latest year" not in notes_for("What was Oracle's turnover in 2017?", 2017, date(2017, 5, 31))
    assert "not the latest year" not in notes_for("What was Oracle's worst year?", 2017, date(2017, 5, 31))


def test_a_fiscal_year_given_for_a_calendar_year_is_said():
    note = notes_for("Oracle calendar 2025 revenue", 2025, date(2025, 5, 31))
    assert "calendar 2025" in note and "May 31, 2025" in note
    assert "calendar" not in notes_for("Oracle fiscal 2025 revenue", 2025, date(2025, 5, 31))
    assert "calendar" not in notes_for("Oracle calendar 2025 revenue", 2025, date(2025, 12, 31))


def test_a_company_with_no_recent_report_is_said_when_the_latest_is_asked():
    class Stale(FakeLookup):
        def newest(self, cik):
            return 2025, date(2026, 3, 31), date(2026, 5, 4), date(2026, 11, 25)

    def notes(question, lookup):
        rows = [("Oracle", 2026, 1, date(2026, 3, 31), Decimal(5))]
        return " ".join(build_answer(attempt(["short_name", "fiscal_year", "quarter", "period_end", "revenue"],
                                             rows, question), lookup).notes)
    assert "newer reports" in notes("Oracle last quater how much they made", Stale())
    assert "newer reports" not in notes("Oracle Q1 2026 revenue", Stale())
    assert "newer reports" not in notes("Oracle last quarter revenue", FakeLookup())


def test_days_are_never_taken_for_billions_of_dollars():
    # IBM's 39.6 days was shown as "$39,600 million [1]": 39.6 billion matched a stored figure
    lookup = FakeLookup()
    lookup.values[Decimal("39600000000.0")] = lookup.values[Decimal("40479000000")]
    days = build_answer(attempt(["short_name", "dso_days"], [("Oracle", Decimal("39.6"))]), lookup)
    assert days.lines == ["Dso days: 39.6"] and not days.sources
    named = build_answer(attempt(["short_name", "revenue_bn"], [("Oracle", Decimal("39.6"))]), lookup)
    assert named.lines == ["Revenue: $39,600 million [1]"]


def test_the_old_report_note_is_left_out_of_a_ranking_of_many_companies():
    class Stale(FakeLookup):
        def newest(self, cik):
            return 2025, date(2026, 3, 31), date(2026, 5, 4), date(2026, 11, 25)

        def companies(self):
            return [(n, f"T{n}", f"Firm{n}", f"Firm{n} Inc.", []) for n in range(1, 6)]
    a = build_answer(attempt(["short_name", "fiscal_year", "revenue"],
                             [(f"Firm{n}", 2025, Decimal(5)) for n in range(1, 6)], "who is on top last year"), Stale())
    assert not any("newer reports" in n for n in a.notes)
