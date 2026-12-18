"""Tests for finsight.ingestion.annual, on tiny made-up data.

Values below are placeholders, not real figures.
"""

from datetime import date

import pytest

from finsight.catalog import formula_terms, load_catalog
from finsight.ingestion.annual import (
    PART_TAGS,
    Fact,
    annual_facts,
    fiscal_year,
    map_to_metrics,
    mark_defaults,
    wanted_tags,
    year_ends,
)

WANTED = {
    "Revenues": ("USD", "duration"),
    "Assets": ("USD", "instant"),
    "EarningsPerShareDiluted": ("USD/shares", "duration"),
}


def entry(start, end, val=1, form="10-K", filed="2025-08-01", accn="A1"):
    e = {"end": end, "val": val, "accn": accn, "form": form, "filed": filed}
    if start:
        e["start"] = start
    return e


def facts_file(gaap: dict) -> dict:
    """gaap: tag -> {unit: [entries]}, wrapped in the real company-facts shape."""
    return {"facts": {"us-gaap": {t: {"units": u} for t, u in gaap.items()}}}


FY2025 = ("2024-07-01", "2025-06-30")


def kept(gaap, wanted=WANTED):
    return annual_facts(facts_file(gaap), wanted)


# --- Which entries are kept ----------------------------------------------------------


def test_keeps_annual_report_forms_only():
    facts = kept({"Revenues": {"USD": [
        entry(*FY2025, form="10-K"),
        entry(*FY2025, form="10-K/A", accn="A2"),
        entry(*FY2025, form="10-Q", accn="A3"),
        entry(*FY2025, form="8-K", accn="A4"),
        entry(*FY2025, form="DEF 14A", accn="A5"),
    ]}})
    assert [f.form for f in facts] == ["10-K", "10-K/A"]


def test_keeps_full_years_drops_quarters_and_year_to_date():
    facts = kept({"Revenues": {"USD": [
        entry(*FY2025),                                    # 365 days
        entry("2023-07-01", "2024-06-30", accn="A2"),      # 366 days (leap)
        entry("2024-09-29", "2025-10-04", accn="A3", filed="2025-11-01"),  # 371 days (53 weeks)
        entry("2025-04-01", "2025-06-30", accn="A4"),      # a quarter
        entry("2024-07-01", "2025-03-31", accn="A5"),      # 9 months
    ]}})
    assert [f.accn for f in facts] == ["A1", "A2", "A3"]


def test_keeps_balances_on_year_ends_only():
    facts = kept({
        "Revenues": {"USD": [entry(*FY2025)]},
        "Assets": {"USD": [
            entry(None, "2025-06-30", val=1),   # this year-end
            entry(None, "2024-06-30", val=2),   # previous year-end (day before start)
            entry(None, "2024-07-01", val=3),   # opening balance after a rule change
            entry(None, "2024-12-31", val=4),   # mid-year
        ]},
    })
    assert [f.value for f in facts if f.tag == "Assets"] == [1, 2]


def test_balances_only_from_the_filings_own_balance_sheet():
    # A report showing three years of income but, like a real balance sheet,
    # only two year-end balances; an older balance from a side table is dropped.
    facts = kept({
        "Revenues": {"USD": [entry(*FY2025), entry("2023-07-01", "2024-06-30"),
                             entry("2022-07-01", "2023-06-30")]},
        "Assets": {"USD": [
            entry(None, "2025-06-30", val=1),
            entry(None, "2024-06-30", val=2),
            entry(None, "2023-06-30", val=3),   # e.g. the equity statement's opening balance
        ]},
    })
    assert [f.value for f in facts if f.tag == "Assets"] == [1, 2]
    assert len([f for f in facts if f.tag == "Revenues"]) == 3  # totals are not affected


def test_previous_year_balance_dated_a_day_differently_is_kept():
    # Deere: its FY2016 10-K dates the year-end 2016-10-31; the FY2017 10-K's
    # comparison column (restated) says 2016-10-30. Both are FY2016 balances.
    k16 = {"accn": "K16", "filed": "2016-12-19"}
    k17 = {"accn": "K17", "filed": "2017-12-18"}
    facts = kept({
        "Revenues": {"USD": [entry("2015-11-01", "2016-10-31", **k16), entry("2016-10-31", "2017-10-29", **k17),
                             entry("2015-11-02", "2016-10-30", **k17)]},
        "Assets": {"USD": [entry(None, "2016-10-31", val=57_981, **k16), entry(None, "2017-10-29", val=65_786, **k17),
                           entry(None, "2016-10-30", val=57_918, **k17)]},
    })
    assert sorted((f.accn, f.value) for f in facts if f.tag == "Assets") == [
        ("K16", 57_981), ("K17", 57_918), ("K17", 65_786)]


def test_balance_without_a_full_year_in_its_filing_is_dropped():
    facts = kept({"Revenues": {"USD": [entry(*FY2025)]},
                  "Assets": {"USD": [entry(None, "2025-06-30", accn="B1")]}})
    assert [f.tag for f in facts] == ["Revenues"]


def test_drops_wrong_unit_wrong_period_type_and_unwanted_tags():
    facts = kept({
        "Revenues": {"EUR": [entry(*FY2025)], "USD": [entry(None, "2025-06-30")]},
        "Assets": {"USD": [entry(*FY2025)]},                    # balance given as a period
        "SomethingElse": {"USD": [entry(*FY2025)]},             # not in the catalog
    })
    assert facts == []


def test_fact_fields_and_per_share_values():
    [fact] = kept({"EarningsPerShareDiluted": {"USD/shares": [
        entry(*FY2025, val=-1.25, filed="2025-07-30", accn="0000-25-1")]}})
    assert fact.tag == "EarningsPerShareDiluted" and fact.unit == "USD/shares"
    assert (fact.start, fact.end) == (date(2024, 7, 1), date(2025, 6, 30))
    assert fact.value == -1.25  # negatives are kept
    assert (fact.accn, fact.form, fact.filed) == ("0000-25-1", "10-K", date(2025, 7, 30))


def test_drops_forecasts_dated_after_the_filing():
    facts = kept({"Revenues": {"USD": [
        entry(*FY2025),
        entry("2025-07-01", "2026-06-30", accn="A1"),  # next year, in a report filed 2025-08-01
    ]}})
    assert [f.end for f in facts] == [date(2025, 6, 30)]


def test_drops_side_periods_that_are_not_the_fiscal_year():
    # A January year-end company whose report also has a calendar-year figure.
    facts = kept({"Revenues": {"USD": [
        entry("2024-02-01", "2025-01-31", filed="2025-03-15"),
        entry("2024-01-01", "2024-12-31", filed="2025-03-15"),
    ]}})
    assert [f.end for f in facts] == [date(2025, 1, 31)]


def test_no_annual_report_means_no_facts():
    assert kept({"Revenues": {"USD": [entry(*FY2025, form="10-Q")]}}) == []
    assert annual_facts({}, WANTED) == []


# --- Helpers -----------------------------------------------------------------------


def test_year_ends_come_from_full_year_periods_in_annual_reports():
    ends = year_ends(facts_file({"Revenues": {"USD": [
        entry(*FY2025),
        entry("2025-01-01", "2025-03-31"),            # quarter: ignored
        entry("2025-07-01", "2026-06-30", form="10-Q"),  # not an annual report
    ]}}))
    assert ends == {date(2025, 6, 30), date(2024, 6, 30)}


def test_year_ends_step_back_through_older_years():
    # One report showing three years: its own year and two earlier ones.
    ends = year_ends(facts_file({"Revenues": {"USD": [
        entry("2024-07-01", "2025-06-30"),
        entry("2023-07-01", "2024-06-30"),
        entry("2022-07-01", "2023-06-30"),
        entry("2026-01-01", "2026-12-31"),  # a forecast: after the filing date
    ]}}))
    assert ends == {date(2025, 6, 30), date(2024, 6, 30), date(2023, 6, 30), date(2022, 6, 30)}


@pytest.mark.parametrize("end, label", [
    (date(2025, 6, 30), 2025),   # Microsoft
    (date(2025, 9, 27), 2025),   # Apple (52/53 weeks)
    (date(2026, 1, 31), 2026),   # Walmart: fiscal 2026 ends in January 2026
    (date(2026, 1, 25), 2026),   # NVIDIA
    (date(2010, 1, 3), 2009),    # J&J: a 53-week fiscal 2009 that ran past December 31
    (date(2025, 12, 31), 2025),
])
def test_fiscal_year_label(end, label):
    assert fiscal_year(end) == label


def test_wanted_tags_from_real_catalog():
    wanted = wanted_tags(load_catalog())
    assert wanted["Revenues"] == ("USD", "duration")
    assert wanted["Assets"] == ("USD", "instant")
    assert wanted["EarningsPerShareDiluted"] == ("USD/shares", "duration")
    assert "LiabilitiesAndStockholdersEquity" in wanted  # used only in a formula
    assert "revenue" not in wanted  # our metric names are not SEC tags


def test_wanted_tags_rejects_a_tag_used_two_ways(tmp_path):
    path = tmp_path / "metrics.toml"
    path.write_text("""
[a]
label = "A"
statement = "income"
period_type = "duration"
unit = "USD"
subtractable = true
tags = ["Shared"]

[b]
label = "B"
statement = "balance"
period_type = "instant"
unit = "USD"
subtractable = false
tags = ["Shared"]
""")
    with pytest.raises(ValueError, match="used as both"):
        wanted_tags(load_catalog(path))


# --- Step 2: map facts to our metric names ------------------------------------------

MAP_CATALOG = """
[revenue]
label = "Revenue"
statement = "income"
period_type = "duration"
unit = "USD"
subtractable = true
tags = ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues"]

[cost_of_revenue]
label = "Cost of revenue"
statement = "income"
period_type = "duration"
unit = "USD"
subtractable = true
tags = ["CostOfRevenue"]

[gross_profit]
label = "Gross profit"
statement = "income"
period_type = "duration"
unit = "USD"
subtractable = true
tags = ["GrossProfit"]
formulas = ["revenue - cost_of_revenue"]

[total_liabilities]
label = "Total liabilities"
statement = "balance"
period_type = "instant"
unit = "USD"
subtractable = false
tags = ["Liabilities"]
formulas = [
    "LiabilitiesAndStockholdersEquity - StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
    "LiabilitiesAndStockholdersEquity - StockholdersEquity",
]
"""


@pytest.fixture
def map_catalog(tmp_path):
    path = tmp_path / "metrics.toml"
    path.write_text(MAP_CATALOG)
    return load_catalog(path)


START, END = date(2024, 7, 1), date(2025, 6, 30)


def f(tag, value, accn="A1", filed=date(2025, 7, 30), start=START, end=END, form="10-K"):
    return Fact(tag, "USD", start, end, value, accn, form, filed)


def bal(tag, value, accn="A1", filed=date(2025, 7, 30)):
    return f(tag, value, accn, filed, start=None)


def by_metric(values):
    return {(v.metric, v.accn): v for v in values}


def test_tag_gives_a_reported_value(map_catalog):
    [v] = map_to_metrics([f("Revenues", 100)], map_catalog)
    assert (v.metric, v.value, v.kind, v.source) == ("revenue", 100, "reported", "Revenues")
    assert (v.start, v.end, v.accn, v.form, v.filed) == (START, END, "A1", "10-K", date(2025, 7, 30))


def test_first_tag_in_priority_order_wins(map_catalog):
    values = map_to_metrics([
        f("Revenues", 999),
        f("RevenueFromContractWithCustomerExcludingAssessedTax", 100),
    ], map_catalog)
    assert by_metric(values)["revenue", "A1"].value == 100


def test_formula_gives_a_derived_value_when_no_tag(map_catalog):
    values = by_metric(map_to_metrics([f("Revenues", 100), f("CostOfRevenue", 60)], map_catalog))
    gp = values["gross_profit", "A1"]
    assert (gp.value, gp.kind, gp.source) == (40, "derived", "revenue - cost_of_revenue")


def test_reported_tag_beats_formula(map_catalog):
    values = by_metric(map_to_metrics([
        f("Revenues", 100), f("CostOfRevenue", 60), f("GrossProfit", 35),
    ], map_catalog))
    assert values["gross_profit", "A1"].kind == "reported"
    assert values["gross_profit", "A1"].value == 35


def test_formulas_are_tried_in_order(map_catalog):
    values = by_metric(map_to_metrics([
        bal("LiabilitiesAndStockholdersEquity", 500),
        bal("StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest", 200),
        bal("StockholdersEquity", 180),
    ], map_catalog))
    assert values["total_liabilities", "A1"].value == 300  # equity incl. minority owners first
    values = by_metric(map_to_metrics([
        bal("LiabilitiesAndStockholdersEquity", 500), bal("StockholdersEquity", 180),
    ], map_catalog))
    assert values["total_liabilities", "A1"].value == 320  # falls back to the second


def test_formula_never_mixes_filings(map_catalog):
    values = map_to_metrics([
        f("Revenues", 100, accn="A1"),
        f("CostOfRevenue", 60, accn="A2", filed=date(2026, 7, 30)),
    ], map_catalog)
    assert {v.metric for v in values} == {"revenue", "cost_of_revenue"}  # no gross profit


def test_each_filing_keeps_its_own_value(map_catalog):
    values = by_metric(map_to_metrics([
        f("Revenues", 100, accn="A1"),
        f("Revenues", 110, accn="A2", filed=date(2026, 7, 30)),  # restated later
    ], map_catalog))
    assert values["revenue", "A1"].value == 100
    assert values["revenue", "A2"].value == 110


def test_balances_and_totals_do_not_mix(map_catalog):
    values = map_to_metrics([bal("Revenues", 100), f("Liabilities", 50)], map_catalog)
    assert values == []  # a revenue snapshot or liabilities over a year make no sense


def test_negative_values_are_kept(map_catalog):
    values = by_metric(map_to_metrics([f("Revenues", 10), f("CostOfRevenue", 25)], map_catalog))
    assert values["gross_profit", "A1"].value == -15


# --- Step 3: fiscal year and default version ------------------------------------------


def test_values_carry_their_fiscal_year(map_catalog):
    [v] = map_to_metrics([f("Revenues", 100)], map_catalog)
    assert v.fiscal_year == 2025 and v.is_default is False


def test_latest_filed_version_is_the_default(map_catalog):
    values = mark_defaults(map_to_metrics([
        f("Revenues", 100, accn="A1", filed=date(2025, 7, 30)),
        f("Revenues", 110, accn="A3", filed=date(2027, 7, 30)),  # restated two years later
        f("Revenues", 100, accn="A2", filed=date(2026, 7, 30)),
    ], map_catalog))
    assert len(values) == 3  # every version is kept
    [default] = [v for v in values if v.is_default]
    assert (default.value, default.accn) == (110, "A3")


def test_one_default_per_metric_and_year(map_catalog):
    values = mark_defaults(map_to_metrics([
        f("Revenues", 100, accn="A1"),
        f("Revenues", 90, accn="A1", start=date(2023, 7, 1), end=date(2024, 6, 30)),
        f("CostOfRevenue", 60, accn="A1"),
    ], map_catalog))
    defaults = {(v.metric, v.fiscal_year) for v in values if v.is_default}
    assert defaults == {("revenue", 2025), ("revenue", 2024),
                        ("cost_of_revenue", 2025), ("gross_profit", 2025)}
    assert all(v.is_default for v in values)  # only one version of each here


def test_same_day_tie_is_broken_the_same_way_every_time(map_catalog):
    facts = [f("Revenues", 100, accn="A1"), f("Revenues", 101, accn="A2")]
    for order in (facts, facts[::-1]):
        [default] = [v for v in mark_defaults(map_to_metrics(order, map_catalog)) if v.is_default]
        assert default.accn == "A2"


def test_two_dates_for_one_fiscal_year_share_one_default(map_catalog):
    # Deere: FY2015 dated Oct 31 in older reports, Nov 1 (52/53-week end) later.
    values = mark_defaults(map_to_metrics([
        f("Revenues", 100, accn="A1", filed=date(2015, 12, 18),
          start=date(2014, 11, 1), end=date(2015, 10, 31)),
        f("Revenues", 100, accn="A2", filed=date(2017, 12, 18),
          start=date(2014, 11, 3), end=date(2015, 11, 1)),
    ], map_catalog))
    assert {v.fiscal_year for v in values} == {2015}
    [default] = [v for v in values if v.is_default]
    assert default.accn == "A2"


# --- A total is never smaller than its part (bug I3) ---------------------------------

RD_CATALOG = """
[r_and_d]
label = "Research and development expense"
statement = "income"
period_type = "duration"
unit = "USD"
subtractable = true
tags = ["ResearchAndDevelopmentExpense", "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost"]
"""
RD, RD_PART = "ResearchAndDevelopmentExpense", "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost"


@pytest.fixture
def rd_catalog(tmp_path):
    path = tmp_path / "metrics.toml"
    path.write_text(RD_CATALOG)
    return load_catalog(path)


def test_total_smaller_than_its_part_is_passed_over(rd_catalog):
    # J&J FY2023: the general tag holds a small separate line, the part tag the R&D total.
    [v] = map_to_metrics([f(RD, 483), f(RD_PART, 15_085)], rd_catalog)
    assert (v.value, v.source, v.kind) == (15_085, RD_PART, "reported")
    assert "ResearchAndDevelopmentExpense = 483 is smaller than its part" in v.note


def test_zero_total_with_a_part_is_passed_over(rd_catalog):
    [v] = map_to_metrics([f(RD, 0), f(RD_PART, 14_277)], rd_catalog)
    assert (v.value, v.source) == (14_277, RD_PART)


def test_total_at_least_its_part_is_kept(rd_catalog):
    # The normal case: total R&D includes acquired in-process R&D, so it is larger.
    for total in (1_200, 1_000):
        [v] = map_to_metrics([f(RD, total), f(RD_PART, 1_000)], rd_catalog)
        assert (v.value, v.source, v.note) == (total, RD, "")


def test_part_rule_only_compares_within_one_filing(rd_catalog):
    values = by_metric(map_to_metrics([f(RD, 100, accn="A1"), f(RD_PART, 500, accn="A2")], rd_catalog))
    assert (values["r_and_d", "A1"].source, values["r_and_d", "A1"].value) == (RD, 100)
    assert (values["r_and_d", "A2"].source, values["r_and_d", "A2"].value) == (RD_PART, 500)


def test_part_rule_does_not_depend_on_input_order(rd_catalog):
    facts = [f(RD, 483), f(RD_PART, 15_085)]
    assert map_to_metrics(facts, rd_catalog) == map_to_metrics(facts[::-1], rd_catalog)


@pytest.mark.parametrize("total, contract, used", [
    (81_288, 73_636, 81_288),  # Pfizer FY2021: the total includes other revenue
    (16_918, 17_049, 16_918),  # Consolidated Edison: a real total can be a little smaller
    (50, 100, 50),  # exactly half is still the total
    (105, 23_421, 23_421),  # BNSF: the general tag holds a small side item
])
def test_revenue_is_the_total_unless_it_is_far_too_small(total, contract, used):
    catalog = {"revenue": load_catalog()["revenue"]}
    [v] = map_to_metrics([f("Revenues", total), f("RevenueFromContractWithCustomerExcludingAssessedTax", contract)],
                         catalog)
    assert v.value == used and bool(v.note) == (used == contract)


def test_part_tags_have_a_fallback_in_the_real_catalog():
    # Wherever a total with a part rule is used (as a tag or in a formula), the
    # metric must have another tag or formula without it to fall back on.
    catalog = load_catalog()
    for total in PART_TAGS:
        users = []
        for m in catalog.values():
            uses = [x == total for x in m.tags] + [
                total in {t for _, t in formula_terms(f)} for f in m.formulas]
            if any(uses):
                users.append(m.name)
                assert not all(uses), m.name
        assert users, f"{total} is not used by the catalog"


def test_formula_input_smaller_than_its_part_moves_to_the_next_formula(map_catalog):
    # Nike FY2014: "equity incl. minority owners" holds 85M (really its accumulated
    # other comprehensive income), less than its owners' equity part (10,824M).
    values = by_metric(map_to_metrics([
        bal("LiabilitiesAndStockholdersEquity", 18_594),
        bal("StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest", 85),
        bal("StockholdersEquity", 10_824),
    ], map_catalog))
    v = values["total_liabilities", "A1"]
    assert (v.value, v.kind) == (7_770, "derived")
    assert v.source == "LiabilitiesAndStockholdersEquity - StockholdersEquity"
    assert "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest = 85 is smaller" in v.note


def test_formula_input_at_least_its_part_is_used(map_catalog):
    # The normal case: equity incl. minority owners = owners' equity + minority owners.
    values = by_metric(map_to_metrics([
        bal("LiabilitiesAndStockholdersEquity", 1_000),
        bal("StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest", 420),
        bal("StockholdersEquity", 400),
    ], map_catalog))
    v = values["total_liabilities", "A1"]
    assert (v.value, v.note) == (580, "")
    assert "IncludingPortion" in v.source


def test_old_cost_of_goods_sold_tag_only_fills_gaps():
    # I26: CostOfGoodsSold (pre-2018 name) is last. At IBM it is only the cost
    # of products (16.6B of 57.1B), so a filing's CostOfRevenue keeps priority.
    from finsight.catalog import load_catalog
    from finsight.ingestion.annual import Fact, map_to_metrics
    s, e = date(2007, 1, 1), date(2007, 12, 31)
    both = [Fact("CostOfRevenue", "USD", s, e, 57_057, "A", "10-K", date(2008, 2, 1)),
            Fact("CostOfGoodsSold", "USD", s, e, 16_552, "A", "10-K", date(2008, 2, 1))]
    only_old = [Fact("CostOfGoodsSold", "USD", s, e, 17_751, "B", "10-K", date(2008, 2, 1))]
    cost = lambda facts: [v for v in map_to_metrics(facts, load_catalog()) if v.metric == "cost_of_revenue"]
    assert [(v.value, v.source) for v in cost(both)] == [(57_057, "CostOfRevenue")]
    assert [(v.value, v.source) for v in cost(only_old)] == [(17_751, "CostOfGoodsSold")]


# --- Tags listed as wrong for a company's filings (wrong_tags.toml, D029) ----------

WRONG_CATALOG = """
[revenue]
label = "Revenue"
statement = "income"
period_type = "duration"
unit = "USD"
subtractable = true
tags = ["Revenues", "SalesRevenueNet"]

[cost_of_revenue]
label = "Cost of revenue"
statement = "income"
period_type = "duration"
unit = "USD"
subtractable = true
tags = ["CostOfRevenue"]

[gross_profit]
label = "Gross profit"
statement = "income"
period_type = "duration"
unit = "USD"
subtractable = true
tags = ["GrossProfit"]
formulas = ["revenue - cost_of_revenue"]
"""


@pytest.fixture
def wrong_catalog(tmp_path):
    path = tmp_path / "metrics.toml"
    path.write_text(WRONG_CATALOG)
    return load_catalog(path)


def wrong(filings=("A1",), metric="revenue", tag="Revenues"):
    from finsight.catalog.wrong_tags import WrongTag
    return [WrongTag(1, metric, tag, None if filings is None else frozenset(filings), "a sub-item", "seen")]


def test_listed_tag_is_passed_over_for_the_next_tag(wrong_catalog):
    # Apple FY2017: the first tag holds a part; the same filing has the total under the next tag.
    values = by_metric(map_to_metrics([f("Revenues", 82), f("SalesRevenueNet", 101)], wrong_catalog, wrong()))
    v = values["revenue", "A1"]
    assert (v.value, v.source, v.rejected) == (101, "SalesRevenueNet", False)
    assert "Revenues = 82 is listed in wrong_tags.toml" in v.note and "a sub-item" in v.note


def test_listed_tag_without_another_source_is_kept_rejected(wrong_catalog):
    # Exxon: the filing tags only the sales line; it is stored, never used.
    values = map_to_metrics([f("Revenues", 65)], wrong_catalog, wrong())
    [v] = [v for v in values if v.metric == "revenue"]
    assert (v.value, v.source, v.rejected) == (65, "Revenues", True) and "a sub-item" in v.note
    assert not any(d.is_default for d in mark_defaults(values) if d.metric == "revenue")


def test_formula_does_not_use_a_rejected_part(wrong_catalog):
    values = by_metric(map_to_metrics([f("Revenues", 65), f("CostOfRevenue", 40)], wrong_catalog, wrong()))
    assert ("gross_profit", "A1") not in values


def test_listed_tag_is_used_in_other_filings(wrong_catalog):
    values = by_metric(map_to_metrics([f("Revenues", 65, accn="A1"), f("Revenues", 70, accn="A2")],
                                      wrong_catalog, wrong(filings=("A1",))))
    assert values["revenue", "A1"].rejected and not values["revenue", "A2"].rejected
    assert values["revenue", "A2"].value == 70


def test_listed_for_all_filings(wrong_catalog):
    values = map_to_metrics([f("Revenues", 65, accn="A1"), f("Revenues", 70, accn="A2")],
                            wrong_catalog, wrong(filings=None))
    assert all(v.rejected for v in values if v.metric == "revenue")
