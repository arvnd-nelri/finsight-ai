"""Tests for finsight.ingestion.annual_checks, on tiny made-up data.

Values below are placeholders, not real figures.
"""

from datetime import date

import pytest

from finsight.catalog import load_catalog
from finsight.ingestion.annual import Fact, map_to_metrics, mark_defaults
from finsight.ingestion.annual_checks import (
    check_annual,
    conflicts,
    missing_years,
    other_units,
    partial_tags,
    restatements,
    several_start_dates,
    source_changes,
    tag_disagreements,
)

CATALOG = """
[revenue]
label = "Revenue"
statement = "income"
period_type = "duration"
unit = "USD"
subtractable = true
tags = ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues"]

[inventory]
label = "Inventory"
statement = "balance"
period_type = "instant"
unit = "USD"
subtractable = false
tags = ["InventoryNet", "InventoryFinishedGoodsNetOfReserves"]

[dividends_paid]
label = "Dividends paid"
statement = "cash_flow"
period_type = "duration"
unit = "USD"
subtractable = true
may_be_absent = true
tags = ["PaymentsOfDividends"]
"""


@pytest.fixture
def catalog(tmp_path):
    path = tmp_path / "metrics.toml"
    path.write_text(CATALOG)
    return load_catalog(path)


def fy(year):
    """Start and end of a made-up fiscal year ending June 30."""
    return date(year - 1, 7, 1), date(year, 6, 30)


def f(tag, value, year=2025, accn="A1", filed=None, start=..., form="10-K"):
    s, e = fy(year)
    return Fact(tag, "USD", s if start is ... else start, e, value, accn, form,
                filed or date(year, 7, 30))


def checks(problems):
    return [(p.level, p.check, p.subject, p.fiscal_year) for p in problems]


def test_conflict_in_one_filing():
    problems = conflicts([f("Revenues", 100), f("Revenues", 101), f("Revenues", 100, accn="A2")])
    assert checks(problems) == [("warning", "conflict", "Revenues", 2025)]
    assert "100" in problems[0].detail and "101" in problems[0].detail


def test_several_start_dates():
    problems = several_start_dates([f("Revenues", 100), f("Revenues", 100, start=date(2024, 6, 30))])
    assert checks(problems) == [("info", "several start dates", "Revenues", 2025)]


def test_tags_disagree_names_the_tag_used(catalog):
    problems = tag_disagreements([
        f("RevenueFromContractWithCustomerExcludingAssessedTax", 100), f("Revenues", 105),
    ], catalog)
    assert checks(problems) == [("info", "tags disagree", "revenue", 2025)]
    assert problems[0].detail.startswith("filing A1: used RevenueFromContract")


def test_tags_that_agree_are_not_reported(catalog):
    assert tag_disagreements([
        f("RevenueFromContractWithCustomerExcludingAssessedTax", 100), f("Revenues", 100),
    ], catalog) == []


def test_missing_years_and_never_found(catalog):
    values = map_to_metrics([f("Revenues", 1, 2021), f("Revenues", 1, 2024)], catalog)
    problems = missing_years(values, catalog)
    assert checks(problems) == [
        ("warning", "missing years", "revenue", None),
        ("warning", "never found", "inventory", None),
        ("info", "never found", "dividends_paid", None),  # may be absent: info only
    ]
    assert problems[0].detail == "no value for FY2022, FY2023"


def test_restatement_shows_the_history(catalog):
    values = map_to_metrics([
        f("Revenues", 100, accn="A1", filed=date(2025, 7, 30)),
        f("Revenues", 100, accn="A2", filed=date(2026, 7, 30)),
        f("Revenues", 120, accn="A3", filed=date(2027, 7, 30)),
    ], catalog)
    [p] = restatements(values)
    assert (p.check, p.subject, p.fiscal_year) == ("restated", "revenue", 2025)
    assert p.detail == ("100 (filed 2025-07-30) -> 100 (filed 2026-07-30) "
                        "-> 120 (filed 2027-07-30)")


def test_partial_tag_warns_when_other_parts_exist(catalog):
    finished = Fact("InventoryFinishedGoodsNetOfReserves", "USD", None, date(2025, 6, 30),
                    80, "A1", "10-K", date(2025, 7, 30))
    values = mark_defaults(map_to_metrics([finished], catalog))
    raw = {"facts": {"us-gaap": {"InventoryRawMaterialsNetOfReserves": {"units": {"USD": [
        {"end": "2025-06-30", "val": 20, "accn": "A1", "form": "10-K", "filed": "2025-07-30"},
    ]}}}}}
    assert checks(partial_tags(values, raw)) == [("warning", "partial tag", "inventory", 2025)]
    assert partial_tags(values, {"facts": {"us-gaap": {}}}) == []  # finished goods only: fine


def test_other_units():
    raw = {"facts": {"us-gaap": {"Revenues": {"units": {
        "USD": [{"form": "10-K"}], "EUR": [{"form": "10-K"}, {"form": "10-Q"}]}}}}}
    problems = other_units(raw, {"Revenues": ("USD", "duration")})
    assert checks(problems) == [("warning", "other unit", "Revenues", None)]
    assert problems[0].detail == "1 annual-report values in EUR, expected USD"


def test_check_annual_lists_warnings_first(catalog):
    facts = [f("Revenues", 100, accn="A1", filed=date(2025, 7, 30)),
             f("Revenues", 120, accn="A2", filed=date(2026, 7, 30))]
    values = mark_defaults(map_to_metrics(facts, catalog))
    problems = check_annual({}, catalog, {}, facts, values)
    levels = [p.level for p in problems]
    assert levels == sorted(levels, key=lambda lv: lv != "warning")
    assert ("info", "restated", "revenue", 2025) in checks(problems)


def test_source_change_between_years(catalog):
    values = mark_defaults(map_to_metrics([
        f("Revenues", 90, 2024),
        f("RevenueFromContractWithCustomerExcludingAssessedTax", 100, 2025),
        f("RevenueFromContractWithCustomerExcludingAssessedTax", 110, 2026),
    ], catalog))
    [p] = source_changes(values)
    assert (p.check, p.subject, p.fiscal_year) == ("source changed", "revenue", 2025)
    assert p.detail.startswith("FY2024 Revenues = 90; FY2025 RevenueFromContract")


def test_stopped_is_a_warning_even_if_the_metric_may_be_absent(catalog):
    values = map_to_metrics([
        f("PaymentsOfDividends", 5, 2021), f("PaymentsOfDividends", 5, 2022),
        f("Revenues", 1, 2021), f("Revenues", 1, 2022), f("Revenues", 1, 2023), f("Revenues", 1, 2024),
    ], catalog)
    [p] = [p for p in missing_years(values, catalog) if p.check == "stopped"]
    assert (p.level, p.subject) == ("warning", "dividends_paid")
    assert p.detail.startswith("last value FY2022; none for FY2023-FY2024")
