"""Tests for loading the database (finsight.db), on a tiny made-up company.

They need the local PostgreSQL server (skipped without it) and never touch the
real tables: everything happens in a temporary schema inside one transaction
that is rolled back.
"""

from dataclasses import replace
from datetime import datetime, timezone
from decimal import Decimal

import psycopg
import pytest

from finsight.catalog import load_catalog
from finsight.catalog.companies import Company, MissingReason
from finsight.config import ConfigError, get_database_url
from finsight.db import LoadError, create_tables, load_company
from finsight.ingestion.pipeline import clean_company
from finsight.validation import Finding, GateResult

CATALOG = load_catalog()
DOWNLOADED = datetime(2026, 11, 26, tzinfo=timezone.utc)
KNOWN = {1: Company(1, "TST", "Test", ("Testing Co",), "made up"), 2: Company(2, "TST2", "Test 2", (), "made up")}
PRETAX = "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest"


@pytest.fixture
def conn():
    try:
        connection = psycopg.connect(get_database_url(), connect_timeout=3)
    except (ConfigError, psycopg.OperationalError) as err:
        pytest.skip(f"no database: {err}")
    with connection:
        connection.execute("CREATE SCHEMA finsight_test")
        connection.execute("SET LOCAL search_path TO finsight_test")
        create_tables(connection)
        yield connection
        connection.rollback()


def entry(start, end, val, accn, form, filed):
    return {"start": start, "end": end, "val": val, "accn": accn, "form": form, "filed": filed}


def made_up_company(cik=1, extra_revenue=0):
    """Year 2024 = 1,000; Q1-Q3 as 3-month and year-to-date values; tax with a
    wrong sign in the newest report."""
    year = ("2024-01-01", "2024-12-31")
    k24, k25 = ("K24", "10-K", "2025-02-01"), ("K25", "10-K", "2026-02-01")
    revenue = [entry(*year, 1000 + extra_revenue, *k24), entry(*year, 1000 + extra_revenue, *k25),
               entry("2025-01-01", "2025-12-31", 1200, *k25),
               entry("2024-01-01", "2024-03-31", 200, "Q1", "10-Q", "2024-05-01"),
               entry("2024-04-01", "2024-06-30", 250, "Q2", "10-Q", "2024-08-01"),
               entry("2024-01-01", "2024-06-30", 450, "Q2", "10-Q", "2024-08-01"),
               entry("2024-07-01", "2024-09-30", 250, "Q3", "10-Q", "2024-11-01"),
               entry("2024-01-01", "2024-09-30", 700, "Q3", "10-Q", "2024-11-01")]
    facts = {"Revenues": ("USD", revenue),
             PRETAX: ("USD", [entry(*year, 400, *k24), entry(*year, 400, *k25)]),
             "IncomeTaxExpenseBenefit": ("USD", [entry(*year, 101, *k24), entry(*year, -100, *k25)]),
             "NetIncomeLoss": ("USD", [entry(*year, 300, *k24), entry(*year, 300, *k25)]),
             "EarningsPerShareDiluted": ("USD/shares", [entry(*year, 2.07, *k24)])}
    raw = {"cik": cik, "entityName": f"Test Co {cik}",
           "facts": {"us-gaap": {t: {"units": {u: es}} for t, (u, es) in facts.items()}}}
    for t in raw["facts"]["us-gaap"].values():
        for es in t["units"].values():
            for e in es:
                e["accn"] = f"{e['accn']}-{cik}"
    return clean_company(raw, CATALOG)


def load(conn, company, findings=(), accepted=(), **kwargs):
    gate = GateResult(company.cik, company.name, list(findings), list(accepted))
    kwargs.setdefault("companies", (KNOWN, []))
    return load_company(conn, company, gate, CATALOG, "abc123", "0" * 64, DOWNLOADED, **kwargs)


def rows(conn, sql, *args):
    return conn.execute(sql, args).fetchall()


def test_views_show_one_row_per_number_and_exact_decimals(conn):
    load(conn, made_up_company())
    assert rows(conn, "SELECT fiscal_year, value, unit FROM annual_values WHERE metric = 'revenue' ORDER BY 1") == [
        (2024, 1000, "USD"), (2025, 1200, "USD")]  # 2024 is on file twice
    assert rows(conn, "SELECT quarter, value FROM quarterly_values WHERE metric = 'revenue' "
                      "AND fiscal_year = 2024 ORDER BY 1") == [(1, 200), (2, 250), (3, 250), (4, 300)]
    assert rows(conn, "SELECT value FROM annual_values WHERE metric = 'eps_diluted'") == [(Decimal("2.07"),)]


def test_history_labels_old_and_wrong_versions(conn):
    load(conn, made_up_company())
    history = rows(conn, "SELECT value, status, how FROM value_history WHERE metric = 'income_tax' "
                         "AND period = 'FY' ORDER BY filed, value")
    assert history == [(101, "older", "as filed"), (-100, "rejected", "as filed"),
                       (100, "used", "sign corrected: IncomeTaxExpenseBenefit")]


def test_receipt_of_a_calculated_quarter_names_both_reports_and_amounts(conn):
    load(conn, made_up_company())
    assert rows(conn, """SELECT f.form, s.sign, s.amount, s.as_filed FROM quarterly_values v
                         JOIN value_sources s ON s.value_id = v.id JOIN filings f USING (accn)
                         WHERE v.metric = 'revenue' AND v.quarter = 4 ORDER BY s.line""") == [
        ("10-K", 1, 1000, 1000), ("10-Q", -1, 700, 700)]


def test_loading_again_replaces_only_that_company(conn):
    load(conn, made_up_company(1))
    load(conn, made_up_company(2))
    before = rows(conn, "SELECT count(*) FROM metric_values")
    load(conn, made_up_company(1, extra_revenue=5))
    assert rows(conn, "SELECT count(*) FROM metric_values") == before
    assert rows(conn, "SELECT cik, value FROM annual_values WHERE metric = 'revenue' AND fiscal_year = 2024 "
                      "ORDER BY cik") == [(1, 1005), (2, 1000)]


def test_a_company_that_fails_the_gate_is_refused(conn):
    error = Finding("error", "never negative", 1, "revenue", 2024, None, "x")
    with pytest.raises(LoadError, match="did not pass"):
        load(conn, made_up_company(), findings=[error])
    with pytest.raises(LoadError, match="did not pass"):  # another company's result does not count
        load_company(conn, made_up_company(1), GateResult(2, "Other", [], []), CATALOG, "a", "b", DOWNLOADED,
                     companies=(KNOWN, []))
    assert rows(conn, "SELECT count(*) FROM companies") == [(0,)]


def test_a_failed_load_keeps_the_previous_data(conn):
    good = made_up_company()
    load(conn, good)
    [bad, *rest] = good.annual
    broken = replace(good, annual=[replace(bad, value=bad.value + 1), *rest])  # no longer adds up
    # A filed value without its own receipt falls back to itself, so give it the old one.
    broken.annual[0] = replace(broken.annual[0], inputs=made_up_company().quarters[0].inputs)
    with pytest.raises(LoadError, match="sum of their sources"):
        load(conn, broken)
    assert rows(conn, "SELECT value FROM annual_values WHERE metric = 'revenue' AND fiscal_year = 2024") == [(1000,)]


def test_problems_point_to_the_exact_number_and_keep_the_reason(conn):
    company = made_up_company()
    warning = Finding("warning", "quarters do not add up", 1, "revenue", 2024, None, "off")
    tag_warning = Finding("warning", "other unit", 1, "SomeTag", None, None, "2 values in EUR")
    accepted = Finding("error", "never negative", 1, "revenue", 2024, 4, "-5")
    info = Finding("info", "restated", 1, "revenue", 2024, None, "x")
    load(conn, company, [warning, tag_warning, info], [accepted], exceptions=[
        {"cik": 1, "check": "never negative", "metric": "revenue", "fiscal_year": 2024, "quarter": 4,
         "reason": "read in the 10-K"}])
    assert rows(conn, """SELECT p.level, v.period, v.value, p.accepted_reason, p.detail FROM problems p
                         LEFT JOIN metric_values v ON v.id = p.value_id ORDER BY p.id""") == [
        ("warning", "FY", 1000, None, "off"), ("warning", None, None, None, "SomeTag: 2 values in EUR"),
        ("error", "Q4", 300, "read in the 10-K", "-5")]


@pytest.mark.parametrize("sql, error", [
    ("INSERT INTO metric_values (cik, metric, fiscal_year, period, period_end, value, how, status, filed) "
     "SELECT cik, metric, fiscal_year, period, period_end, 9, how, 'used', filed FROM metric_values "
     "WHERE status = 'used' LIMIT 1", psycopg.errors.UniqueViolation),  # a second number to use
    ("UPDATE metric_values SET metric = 'revenu' WHERE id = (SELECT min(id) FROM metric_values)", psycopg.errors.ForeignKeyViolation),  # a typo
    ("UPDATE value_sources SET accn = 'no such report'", psycopg.errors.ForeignKeyViolation),
    ("INSERT INTO problems (cik, level, check_name, detail) VALUES (1, 'error', 'x', 'x')",
     psycopg.errors.CheckViolation),  # an open error
])
def test_the_database_itself_refuses_bad_rows(conn, sql, error):
    load(conn, made_up_company())
    with pytest.raises(error):
        conn.execute(sql)


def test_metrics_table_is_a_copy_of_the_catalog(conn):
    load(conn, made_up_company())
    assert rows(conn, "SELECT count(*) FROM metrics") == [(len(CATALOG),)]
    assert rows(conn, "SELECT name, can_add_quarters FROM metrics WHERE name IN ('cash', 'revenue') ORDER BY 1") == [
        ("cash", False), ("revenue", True)]


def test_calendar_labels_follow_the_sec(conn):
    load(conn, made_up_company())
    assert rows(conn, "SELECT calendar_year FROM annual_values WHERE fiscal_year = 2024 LIMIT 1") == [(2024,)]
    assert rows(conn, "SELECT quarter, calendar_year, calendar_quarter FROM quarterly_values "
                      "WHERE metric = 'revenue' AND fiscal_year = 2024 ORDER BY 1") == [
        (1, 2024, 1), (2, 2024, 2), (3, 2024, 3), (4, 2024, 4)]
    conn.execute("UPDATE metric_values SET period_end = '2025-01-31' WHERE fiscal_year = 2024 AND period = 'FY'")
    assert rows(conn, "SELECT DISTINCT calendar_year FROM annual_values WHERE fiscal_year = 2024") == [(2024,)]  # Walmart
    conn.execute("UPDATE metric_values SET period_end = '2024-01-28' WHERE fiscal_year = 2024 AND period = 'FY'")
    assert rows(conn, "SELECT DISTINCT calendar_year FROM annual_values WHERE fiscal_year = 2024") == [(2023,)]  # NVIDIA
    conn.execute("UPDATE metric_values SET period_end = '2024-06-30' WHERE fiscal_year = 2024 AND period = 'FY'")
    assert rows(conn, "SELECT DISTINCT calendar_year FROM annual_values WHERE fiscal_year = 2024") == [(2024,)]  # Microsoft
    conn.execute("UPDATE metric_values SET period_end = '2024-05-31' WHERE fiscal_year = 2024 AND period = 'FY'")
    assert rows(conn, "SELECT DISTINCT calendar_year FROM annual_values WHERE fiscal_year = 2024") == [(2023,)]  # Nike
    conn.execute("UPDATE metric_values SET period_end = '2024-05-12' WHERE fiscal_year = 2024 AND period = 'Q3'")
    assert rows(conn, "SELECT calendar_quarter FROM quarterly_values WHERE quarter = 3 AND metric = 'revenue'") == [
        (1,)]  # Costco's 12-week Q3 to May 12: the SEC labels it calendar Q1 too
    conn.execute("UPDATE metric_values SET period_end = '2025-01-31' WHERE fiscal_year = 2024 AND period = 'Q4'")
    assert rows(conn, "SELECT calendar_year, calendar_quarter FROM quarterly_values WHERE quarter = 4 "
                      "AND metric = 'revenue'") == [(2024, 4)]  # Nov-Jan is mostly calendar Q4


def test_names_and_tickers_are_in_every_view(conn):
    load(conn, made_up_company())
    assert rows(conn, "SELECT ticker, short_name, aliases FROM companies") == [("TST", "Test", ["Testing Co"])]
    assert rows(conn, "SELECT DISTINCT ticker FROM annual_values") == [("TST",)]
    with pytest.raises(LoadError, match="not in companies.toml"):
        load(conn, made_up_company(3))


def test_wide_view_has_one_row_per_year_and_a_column_per_metric(conn):
    load(conn, made_up_company())
    assert rows(conn, "SELECT fiscal_year, revenue, net_income, eps_diluted FROM annual_wide ORDER BY 1") == [
        (2024, 1000, 300, Decimal("2.07")), (2025, 1200, None, None)]
    assert rows(conn, "SELECT quarter, revenue FROM quarterly_wide WHERE fiscal_year = 2024 ORDER BY 1") == [
        (1, 200), (2, 250), (3, 250), (4, 300)]
    # Deere FY2015: the balance sheet is dated a day before the year's end; still one row
    conn.execute("UPDATE metric_values SET period_end = '2024-12-30' WHERE metric = 'eps_diluted'")
    assert rows(conn, "SELECT period_end, eps_diluted FROM annual_wide WHERE fiscal_year = 2024") == [
        (datetime(2024, 12, 31).date(), Decimal("2.07"))]


def test_first_reported_is_the_earliest_version_without_wrong_signs(conn):
    load(conn, made_up_company())
    assert rows(conn, "SELECT value, filed FROM first_reported WHERE metric = 'income_tax' AND period = 'FY'") == [
        (101, datetime(2025, 2, 1).date())]  # the 2026 report changed it to 100
    assert rows(conn, "SELECT count(*) FROM first_reported") == rows(
        conn, "SELECT count(DISTINCT (metric, fiscal_year, period)) FROM metric_values WHERE status <> 'rejected'")


def test_coverage_says_how_recent_the_data_are(conn):
    load(conn, made_up_company())
    assert rows(conn, "SELECT downloaded_at, last_fiscal_year, latest_quarter_end, last_filed FROM company_coverage") == [
        (DOWNLOADED, 2025, datetime(2024, 12, 31).date(), datetime(2026, 2, 1).date())]


def test_missing_values_show_the_checked_reason_or_not_checked(conn):
    reason = MissingReason(1, "net_income", 2025, "not reported", "read in the 10-K")
    load(conn, made_up_company(), companies=(KNOWN, [reason]))
    missing = rows(conn, "SELECT metric, reason FROM missing_values WHERE fiscal_year = 2025 "
                         "AND metric IN ('net_income', 'income_tax', 'revenue') ORDER BY 1")
    assert missing == [("income_tax", "not checked"), ("net_income", "not reported")]  # revenue is there


def test_a_reason_for_a_value_that_exists_is_refused(conn):
    stale = MissingReason(1, "revenue", 2024, "not reported", "old note")
    with pytest.raises(LoadError, match="remove the entry"):
        load(conn, made_up_company(), companies=(KNOWN, [stale]))


def test_a_report_links_to_the_company_number_that_filed_it(conn):
    # Exxon's reports after July 2026 are under its new parent's number (D049)
    c = made_up_company()
    c.raw["filers"] = {"Q2-1": 99}
    load(conn, c)
    urls = dict(rows(conn, "SELECT accn, url FROM filings"))
    assert "/data/99/" in urls["Q2-1"] and "/data/1/" in urls["Q1-1"]
    assert rows(conn, "SELECT DISTINCT cik FROM filings") == [(1,)]
