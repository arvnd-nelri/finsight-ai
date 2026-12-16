"""Tests for finsight.ingestion.quarterly, on tiny made-up data.

Values below are placeholders, not real figures. The made-up company's
fiscal year runs July 1 - June 30 (like Microsoft's).
"""

from dataclasses import replace
from datetime import date, timedelta

import pytest

from finsight.catalog import load_catalog
from finsight.ingestion.annual import MetricValue
from finsight.ingestion.quarterly import (
    QuarterFact,
    QuarterValue,
    build_quarters,
    fiscal_quarter,
    mark_quarter_defaults,
    name_quarterly,
    quarterly_facts,
    quarters_add_up,
)

WANTED = {"Revenues": ("USD", "duration"), "Assets": ("USD", "instant")}


def entry(start, end, val=1, form="10-Q", filed=None, accn="Q"):
    e = {"end": end, "val": val, "accn": accn, "form": form,
         "filed": filed or str(date.fromisoformat(end) + timedelta(days=30))}
    if start:
        e["start"] = start
    return e


def facts_file(revenues, assets=()):
    """Two full years in 10-Ks (so year-ends are known) plus the given entries."""
    annual = [entry("2023-07-01", "2024-06-30", form="10-K", filed="2024-07-30", accn="K24"),
              entry("2024-07-01", "2025-06-30", form="10-K", filed="2025-07-30", accn="K25")]
    gaap = {"Revenues": {"units": {"USD": annual + list(revenues)}}}
    if assets:
        gaap["Assets"] = {"units": {"USD": list(assets)}}
    return {"facts": {"us-gaap": gaap}}


def kept(revenues, assets=()):
    return quarterly_facts(facts_file(revenues, assets), WANTED)


ENDS = [date(2024, 6, 30), date(2025, 6, 30)]


@pytest.mark.parametrize("end, label", [
    (date(2024, 9, 30), (2025, 1)),
    (date(2024, 12, 31), (2025, 2)),
    (date(2025, 3, 31), (2025, 3)),
    (date(2025, 6, 30), (2025, 4)),
    (date(2025, 9, 30), (2026, 1)),    # fiscal year in progress: counted on
    (date(2026, 3, 31), (2026, 3)),
])
def test_fiscal_quarter(end, label):
    assert fiscal_quarter(end, ENDS) == label


def test_fiscal_quarter_for_costco_style_12_and_16_week_quarters():
    ends = [date(2024, 9, 1), date(2025, 8, 31)]
    assert fiscal_quarter(date(2024, 11, 24), ends) == (2025, 1)   # 12 weeks
    assert fiscal_quarter(date(2025, 2, 16), ends) == (2025, 2)    # 24 weeks
    assert fiscal_quarter(date(2025, 5, 11), ends) == (2025, 3)    # 36 weeks
    assert fiscal_quarter(date(2025, 8, 31), ends) == (2025, 4)    # 16-week Q4


def test_keeps_quarters_and_year_to_date_periods():
    facts = kept([
        entry("2024-07-01", "2024-09-30", val=10, accn="Q1"),   # Q1
        entry("2024-10-01", "2024-12-31", val=11, accn="Q2"),   # Q2, 3 months
        entry("2024-07-01", "2024-12-31", val=21, accn="Q2"),   # Q2, 6 months to date
        entry("2024-07-01", "2025-03-31", val=33, accn="Q3"),   # Q3, 9 months to date
    ])
    got = sorted((f.fiscal_year, f.quarter, f.months, f.value) for f in facts)
    assert got == [(2025, 1, 3, 10), (2025, 2, 3, 11), (2025, 2, 6, 21), (2025, 3, 9, 33)]


def test_drops_year_to_date_not_starting_at_the_fiscal_year():
    facts = kept([entry("2024-10-01", "2025-03-31", accn="Q3")])  # 6 months, Oct-Mar
    assert facts == []


def test_keeps_a_stand_alone_q4_from_a_10k_but_not_its_full_year():
    facts = kept([entry("2025-04-01", "2025-06-30", val=12, form="10-K",
                        filed="2025-07-30", accn="K25")])
    assert [(f.quarter, f.months, f.value, f.form) for f in facts] == [(4, 3, 12, "10-K")]


def test_drops_year_to_date_from_10ks_and_other_forms():
    facts = kept([
        entry("2024-07-01", "2025-03-31", form="10-K", filed="2025-07-30", accn="K25"),
        entry("2024-07-01", "2024-09-30", form="8-K", accn="E1"),
    ])
    assert facts == []


def test_drops_values_dated_after_their_filing():
    assert kept([entry("2024-07-01", "2024-09-30", filed="2024-08-15")]) == []


def test_balances_only_on_the_10q_own_quarter_end():
    facts = kept(
        [entry("2024-10-01", "2024-12-31", accn="Q2", filed="2025-01-28")],
        [entry(None, "2024-12-31", val=500, accn="Q2", filed="2025-01-28"),  # this quarter
         entry(None, "2024-06-30", val=400, accn="Q2", filed="2025-01-28"),  # last year-end
         entry(None, "2025-06-30", val=600, form="10-K", filed="2025-07-30", accn="K25")],
    )
    balances = [(f.fiscal_year, f.quarter, f.value) for f in facts if f.tag == "Assets"]
    assert balances == [(2025, 2, 500)]


def test_fact_fields():
    [f] = kept([entry("2024-07-01", "2024-09-30", val=-5, accn="0000-24-1",
                      filed="2024-10-30")])
    assert (f.tag, f.unit, f.start, f.end, f.months) == (
        "Revenues", "USD", date(2024, 7, 1), date(2024, 9, 30), 3)
    assert (f.fiscal_year, f.quarter, f.value) == (2025, 1, -5)  # negatives kept
    assert (f.accn, f.form, f.filed) == ("0000-24-1", "10-Q", date(2024, 10, 30))


# --- Step 2: build quarters -------------------------------------------------------

CATALOG = """
[revenue]
label = "Revenue"
statement = "income"
period_type = "duration"
unit = "USD"
subtractable = true
tags = ["Revenues"]

[eps_diluted]
label = "Diluted EPS"
statement = "income"
period_type = "duration"
unit = "USD/shares"
subtractable = false
tags = ["EarningsPerShareDiluted"]

[cash]
label = "Cash"
statement = "balance"
period_type = "instant"
unit = "USD"
subtractable = false
tags = ["Cash"]
"""

Q_END = {1: date(2024, 9, 30), 2: date(2024, 12, 31), 3: date(2025, 3, 31), 4: date(2025, 6, 30)}
FY_START = date(2024, 7, 1)
Q_START = {1: FY_START, 2: date(2024, 10, 1), 3: date(2025, 1, 1), 4: date(2025, 4, 1)}


@pytest.fixture
def catalog(tmp_path):
    path = tmp_path / "metrics.toml"
    path.write_text(CATALOG)
    return load_catalog(path)


def qf(tag, q, months, value, accn=None, filed=None, unit="USD"):
    """A quarterly fact for FY2025 quarter q: 3-month, year-to-date, or a balance (0)."""
    start = None if months == 0 else (Q_START[q] if months == 3 else FY_START)
    return QuarterFact(tag, unit, start, Q_END[q], months, 2025, q, value,
                       accn or f"Q{q}", "10-Q", filed or Q_END[q] + timedelta(days=30))


def year(metric, value, accn="K", filed=date(2025, 7, 30), end=Q_END[4]):
    start = None if metric == "cash" else FY_START
    return MetricValue(metric, start, end, value, accn, "10-K", filed, "reported",
                       "Revenues", 2025, is_default=True)


def build(facts, catalog, annual=()):
    values = build_quarters(name_quarterly(facts, catalog), catalog, list(annual))
    return {(v.metric, v.quarter): v for v in values}


def test_reported_quarters_are_used_as_they_are(catalog):
    got = build([qf("Revenues", 1, 3, 10), qf("Revenues", 2, 3, 11)], catalog)
    assert (got["revenue", 1].value, got["revenue", 1].kind) == (10, "reported")
    assert got["revenue", 2].source == "Revenues"


def test_q2_from_6_months_minus_q1(catalog):
    # Cash-flow style: the Q2 report gives only the 6-month total.
    got = build([qf("Revenues", 1, 3, 10), qf("Revenues", 2, 6, 25)], catalog)
    v = got["revenue", 2]
    assert (v.value, v.kind, v.source) == (15, "derived", "6 months - 3 months")
    assert v.accns == ("Q2", "Q1")


def test_q3_from_9_months_minus_6_months(catalog):
    got = build([qf("Revenues", 1, 3, 10), qf("Revenues", 2, 6, 25),
                 qf("Revenues", 3, 9, 40)], catalog)
    assert (got["revenue", 3].value, got["revenue", 3].source) == (15, "9 months - 6 months")


def test_q3_from_9_months_minus_earlier_quarters_when_no_6_months(catalog):
    got = build([qf("Revenues", 1, 3, 10), qf("Revenues", 2, 3, 11),
                 qf("Revenues", 3, 9, 33)], catalog)
    assert (got["revenue", 3].value, got["revenue", 3].source) == (12, "9 months - (Q1 + Q2)")


def test_q4_from_year_minus_9_months(catalog):
    got = build([qf("Revenues", 3, 9, 33)], catalog, [year("revenue", 45)])
    v = got["revenue", 4]
    assert (v.value, v.kind, v.source, v.accns) == (12, "derived", "year - 9 months", ("K", "Q3"))
    assert v.filed == date(2025, 7, 30)  # the latest of its inputs


def test_q1_is_never_derived(catalog):
    assert ("revenue", 1) not in build([qf("Revenues", 2, 6, 25)], catalog)


def test_per_share_values_are_never_subtracted(catalog):
    facts = [qf("EarningsPerShareDiluted", 3, 9, 3.0, unit="USD/shares")]
    annual = [MetricValue("eps_diluted", FY_START, Q_END[4], 4.1, "K", "10-K",
                          date(2025, 7, 30), "reported", "EarningsPerShareDiluted", 2025, True)]
    assert ("eps_diluted", 4) not in build(facts, catalog, annual)


def test_balances_q1_to_q3_from_10q_and_q4_from_the_year_end(catalog):
    got = build([qf("Cash", 1, 0, 5), qf("Cash", 3, 0, 7)], catalog, [year("cash", 9)])
    assert {q: got["cash", q].value for q in (1, 3, 4)} == {1: 5, 3: 7, 4: 9}
    assert ("cash", 2) not in got
    assert all(got["cash", q].kind == "reported" for q in (1, 3, 4))


def test_derived_q4_does_not_mix_a_later_restated_9_months_with_an_older_year(catalog):
    # Bug I1: the 9 months was restated in 2026, but no year was filed after
    # that, so Q4 uses the year with the 9 months known when it was filed.
    got = build([
        qf("Revenues", 3, 9, 33, accn="Q3a", filed=date(2025, 4, 30)),
        qf("Revenues", 3, 9, 30, accn="Q3b", filed=date(2026, 4, 30)),  # restated next year
    ], catalog, [year("revenue", 45)])
    assert got["revenue", 4].value == 12 and got["revenue", 4].accns == ("K", "Q3a")


def test_derived_q4_uses_the_year_from_the_same_era_as_the_9_months(catalog):
    # IBM-style: the year is restated in a 10-K filed two years later (after a
    # spin-off). Q4 must use the first year filed after the 9 months, not the
    # restated one, or the whole restatement lands in Q4.
    old = replace(year("revenue", 40, accn="K25", filed=date(2025, 7, 30)), is_default=False)
    restated = year("revenue", 28, accn="K27", filed=date(2027, 7, 30))
    got = build([qf("Revenues", 3, 9, 30, accn="Q3", filed=date(2025, 4, 30))],
                catalog, [old, restated])
    assert got["revenue", 4].value == 10 and got["revenue", 4].accns == ("K25", "Q3")


def test_derived_q4_dates_the_9_months_by_its_first_appearance(catalog):
    # Bug I20 (IBM FY2020): next year's 10-Q repeats the 9 months unchanged, and
    # the year is restated only after that (Kyndryl spin-off). The repeat must
    # not pull Q4 onto the restated year: 38 - 28 = 10, not 24 - 28 = -4.
    original = replace(year("revenue", 38, accn="K21", filed=date(2025, 7, 30)), is_default=False)
    restated = year("revenue", 24, accn="K22", filed=date(2026, 7, 30))
    got = build([
        qf("Revenues", 3, 9, 28, accn="Q3-25", filed=date(2025, 4, 30)),
        qf("Revenues", 3, 9, 28, accn="Q3-26", filed=date(2026, 4, 30)),  # unchanged repeat
    ], catalog, [original, restated])
    assert got["revenue", 4].value == 10 and got["revenue", 4].accns[0] == "K21"


def test_first_appearance_starts_after_a_change_of_value(catalog):
    # 9 months 33 -> restated to 30 (2026) -> repeated as 30 (2027): dated 2026,
    # so Q4 uses the year filed after the restatement (45 - 30), not the old one.
    old_year = replace(year("revenue", 48, accn="K25", filed=date(2025, 7, 30)), is_default=False)
    new_year = year("revenue", 45, accn="K26", filed=date(2026, 7, 30))
    got = build([
        qf("Revenues", 3, 9, 33, accn="Q3a", filed=date(2025, 4, 30)),
        qf("Revenues", 3, 9, 30, accn="Q3b", filed=date(2026, 4, 30)),
        qf("Revenues", 3, 9, 30, accn="Q3c", filed=date(2027, 4, 30)),
    ], catalog, [old_year, new_year])
    assert got["revenue", 4].value == 15 and got["revenue", 4].accns[0] == "K26"


def test_derived_q4_never_mixes_a_sign_typo_with_its_correction(catalog):
    # Walmart FY2011: first 10-K -75 (typo), later +75; 9 months +53 -> Q4 22.
    typo = replace(year("revenue", -75, accn="K25", filed=date(2025, 7, 30)), is_default=False)
    fixed = year("revenue", 75, accn="K26", filed=date(2026, 7, 30))
    got = build([qf("Revenues", 3, 9, 53, accn="Q3", filed=date(2025, 4, 30))], catalog, [typo, fixed])
    assert got["revenue", 4].value == 22


def test_derived_q4_keeps_a_consistent_sign_typo_era_together(catalog):
    # Oracle FY2009: 9 months -47 and year -63 in the typo era, +63 later: -63 - -47.
    typo = replace(year("revenue", -63, accn="K25", filed=date(2025, 7, 30)), is_default=False)
    fixed = year("revenue", 63, accn="K26", filed=date(2026, 7, 30))
    got = build([qf("Revenues", 3, 9, -47, accn="Q3", filed=date(2025, 4, 30))], catalog, [typo, fixed])
    assert got["revenue", 4].value == -16


def test_derived_q4_prefers_a_year_with_the_same_tag_as_the_9_months(catalog):
    other_tag = replace(year("revenue", 50, accn="K25", filed=date(2025, 7, 30)), source="OtherTag", is_default=False)
    same_tag = year("revenue", 40, accn="K25b", filed=date(2025, 8, 30))
    got = build([qf("Revenues", 3, 9, 30, accn="Q3", filed=date(2025, 4, 30))], catalog, [other_tag, same_tag])
    assert got["revenue", 4].value == 10


def test_derived_q3_uses_same_era_6_and_9_months(catalog):
    got = build([
        qf("Revenues", 2, 6, 20, accn="Q2", filed=date(2025, 1, 30)),
        qf("Revenues", 3, 9, 30, accn="Q3", filed=date(2025, 4, 30)),
        qf("Revenues", 3, 9, 36, accn="Q3-next", filed=date(2026, 4, 30)),  # restated later
    ], catalog)
    assert got["revenue", 3].value == 10 and got["revenue", 3].accns == ("Q3", "Q2")


# --- Step 3: defaults and the "quarters add up" check ------------------------------


def qv(metric, q, value, kind="reported", accn=None, filed=None, fy=2025, default=True):
    return QuarterValue(metric, fy, q, Q_END[q], value, kind, "Revenues", (accn or f"Q{q}",),
                        filed or Q_END[q] + timedelta(days=30), is_default=default)


def test_latest_filed_version_of_a_quarter_is_the_default():
    original = qv("revenue", 1, 10, accn="Q1", filed=date(2024, 10, 30), default=False)
    restated = qv("revenue", 1, 12, accn="Q1next", filed=date(2025, 10, 30), default=False)
    other = qv("revenue", 2, 11, default=False)
    marked = mark_quarter_defaults([restated, original, other])
    assert [v.is_default for v in marked] == [True, False, True]
    assert {v.value for v in marked} == {10, 11, 12}  # every version is kept


def test_default_ties_are_broken_by_filing_number():
    a = qv("revenue", 1, 10, accn="0001", filed=date(2024, 10, 30), default=False)
    b = qv("revenue", 1, 11, accn="0002", filed=date(2024, 10, 30), default=False)
    assert [v.value for v in mark_quarter_defaults([b, a]) if v.is_default] == [11]
    assert [v.value for v in mark_quarter_defaults([a, b]) if v.is_default] == [11]


def full_year(*quarters):
    return [qv("revenue", q, value) for q, value in zip((1, 2, 3, 4), quarters)]


def test_quarters_that_add_up_are_not_reported(catalog):
    assert quarters_add_up(full_year(10e9, 11e9, 12e9, 12e9), [year("revenue", 45e9)], catalog) == []


def test_small_rounding_differences_are_not_reported(catalog):
    within_1_percent = full_year(10e9, 11e9, 12e9, 12.4e9)
    assert quarters_add_up(within_1_percent, [year("revenue", 45e9)], catalog) == []
    rounding = [qv("revenue", q, v) for q, v in zip((1, 2, 3, 4), (10e6, 10e6, 10e6, 9e6))]
    assert quarters_add_up(rounding, [year("revenue", 41e6)], catalog) == []


def test_quarters_that_do_not_add_up_are_a_warning(catalog):
    # e.g. the year was restated in a later 10-K, the quarters were not.
    quarters = full_year(10e9, 11e9, 12e9, 12e9)
    quarters[3] = qv("revenue", 4, 12e9, kind="derived")
    [p] = quarters_add_up(quarters, [year("revenue", 50e9)], catalog)
    assert (p.level, p.check, p.subject, p.fiscal_year) == (
        "warning", "quarters do not add up", "revenue", 2025)
    assert "Q4 12,000,000,000.0*" in p.detail and "the year is 50,000,000,000.0" in p.detail


def test_only_default_versions_are_added_up(catalog):
    quarters = full_year(10e9, 11e9, 12e9, 12e9) + [qv("revenue", 1, 99e9, default=False)]
    assert quarters_add_up(quarters, [year("revenue", 45e9)], catalog) == []


def test_add_up_check_skips_incomplete_years_balances_and_per_share(catalog):
    three_quarters = full_year(10e9, 11e9, 12e9)
    assert quarters_add_up(three_quarters, [year("revenue", 99e9)], catalog) == []
    cash = [qv("cash", q, 5e9) for q in (1, 2, 3, 4)]
    eps = [qv("eps_diluted", q, 1.0) for q in (1, 2, 3, 4)]
    annual = [year("cash", 5e9),
              MetricValue("eps_diluted", FY_START, Q_END[4], 4.5, "K", "10-K",
                          date(2025, 7, 30), "reported", "EarningsPerShareDiluted", 2025, True)]
    assert quarters_add_up(cash + eps, annual, catalog) == []


# --- D019: a quarter's own 10-Q before a 10-K's quarterly table (bug I2) ----------

B = 1_000_000_000
K26 = date(2026, 7, 30)  # the next year's 10-K, which repeats FY2025's quarterly table


def kf(tag, q, value, accn="K26", filed=K26, fy=2025):
    """A 3-month value from a 10-K's unaudited quarterly table."""
    shift = fy - 2025
    return QuarterFact(tag, "USD", Q_START[q].replace(year=Q_START[q].year + shift),
                       Q_END[q].replace(year=Q_END[q].year + shift), 3, fy, q, value,
                       accn, "10-K", filed)


def served(facts, catalog, annual=()):
    """(every version, the default of each (metric, quarter) of FY2025)."""
    values = mark_quarter_defaults(build_quarters(name_quarterly(facts, catalog), catalog, list(annual)))
    return values, {(v.metric, v.quarter): v for v in values if v.is_default and v.fiscal_year == 2025}


def test_the_10q_is_the_default_over_a_newer_10k_table_value(catalog):
    values, default = served([qf("Revenues", 1, 3, 9 * B), kf("Revenues", 1, 8 * B)], catalog)
    assert default["revenue", 1].accns == ("Q1",) and default["revenue", 1].trust == 3
    table = next(v for v in values if v.accns == ("K26",))  # kept, not deleted
    assert (table.trust, table.note) == (2, "10-K table value; the 10-Q is preferred")


def test_a_10k_correction_confirmed_by_another_filing_wins(catalog):
    # Two separate filings agree on a corrected value that differs from the 10-Q.
    facts = [qf("Revenues", 1, 3, 9 * B), kf("Revenues", 1, 8 * B, accn="K26"),
             kf("Revenues", 1, 8 * B, accn="K27", filed=date(2027, 7, 30))]
    _, default = served(facts, catalog)
    assert (default["revenue", 1].value, default["revenue", 1].accns) == (8 * B, ("K27",))
    assert "confirmed by K26" in default["revenue", 1].note


def test_the_10k_table_is_the_fallback_when_there_is_no_10q(catalog):
    _, default = served([kf("Revenues", 2, 8 * B)], catalog)
    assert (default["revenue", 2].value, default["revenue", 2].trust) == (8 * B, 2)


def test_a_10k_value_copied_from_the_next_year_is_not_used(catalog):
    # Amazon-style swapped columns: "FY2025 Q1" in the 10-K holds FY2026 Q1's value.
    facts = [qf("Revenues", 1, 3, 9 * B), kf("Revenues", 1, 13 * B),
             kf("Revenues", 1, 13 * B, accn="Q1-26", filed=date(2025, 10, 30), fy=2026)]
    facts[-1] = replace(facts[-1], form="10-Q")
    values, default = served(facts, catalog)
    assert default["revenue", 1].value == 9 * B
    wrong = next(v for v in values if v.fiscal_year == 2025 and v.accns == ("K26",))
    assert wrong.trust == 0 and wrong.note.startswith("10-K table value not used: equals FY2026 Q1")


def test_q4_equal_to_the_full_year_is_replaced_by_the_same_era_derivation(catalog):
    # Oracle-style: the full year (40B) tagged as Q4, though 9 months were 30B.
    facts = [qf("Revenues", 3, 9, 30 * B), kf("Revenues", 4, 40 * B, accn="K", filed=date(2025, 7, 30))]
    values, default = served(facts, catalog, [year("revenue", 40 * B)])
    assert (default["revenue", 4].value, default["revenue", 4].kind) == (10 * B, "derived")
    assert any(v.value == 40 * B and v.trust == 0 for v in values)  # kept, with its reason


def test_q4_equal_to_the_full_year_is_fine_when_the_other_quarters_are_zero(catalog):
    # e.g. a one-off item booked only in Q4: the year really is all Q4.
    facts = [qf("Revenues", 3, 9, 0), kf("Revenues", 4, 5 * B, accn="K", filed=date(2025, 7, 30))]
    _, default = served(facts, catalog, [year("revenue", 5 * B)])
    assert (default["revenue", 4].value, default["revenue", 4].kind) == (5 * B, "reported")


def test_a_reported_q4_without_error_evidence_beats_the_derivation(catalog):
    facts = [qf("Revenues", 3, 9, 30 * B), kf("Revenues", 4, 12 * B, accn="K", filed=date(2025, 7, 30))]
    _, default = served(facts, catalog, [year("revenue", 41 * B)])  # derivation would give 11B
    assert (default["revenue", 4].value, default["revenue", 4].kind) == (12 * B, "reported")


def test_a_rejected_value_is_never_the_default_even_if_it_is_the_only_one(catalog):
    # Q1 equals the full year while Q2 and Q3 are not zero; Q1 cannot be derived.
    facts = [kf("Revenues", 1, 40 * B, accn="K"), kf("Revenues", 2, 10 * B, accn="K"),
             kf("Revenues", 3, 10 * B, accn="K")]
    values, default = served(facts, catalog, [year("revenue", 40 * B)])
    q1 = [v for v in values if v.quarter == 1]
    assert ("revenue", 1) not in default and [v.trust for v in q1] == [0]


def test_mark_quarter_defaults_skips_trust_0():
    bad = QuarterValue("revenue", 2025, 1, Q_END[1], 5, "reported", "x", ("K",), date(2026, 1, 1), trust=0)
    assert [v.is_default for v in mark_quarter_defaults([bad])] == [False]


def test_quarters_pass_over_a_total_smaller_than_its_part(tmp_path):
    # Bug I3 for quarters: the same rule applies to 10-Q values, and the reason is kept.
    path = tmp_path / "metrics.toml"
    path.write_text(CATALOG + """
[r_and_d]
label = "R&D"
statement = "income"
period_type = "duration"
unit = "USD"
subtractable = true
tags = ["ResearchAndDevelopmentExpense", "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost"]
""")
    rd_catalog = load_catalog(path)
    got = build([qf("ResearchAndDevelopmentExpense", 1, 3, 50),
                 qf("ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost", 1, 3, 3_600)], rd_catalog)
    q1 = got["r_and_d", 1]
    assert (q1.value, q1.source) == (3_600, "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost")
    assert "is smaller than its part" in q1.note

