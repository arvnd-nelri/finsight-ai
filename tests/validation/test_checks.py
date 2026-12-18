"""Tests for the validation gate (finsight.validation), on tiny made-up data.

Values are placeholders, not real figures. Fiscal year runs July-June.
Each check has a case where it must fire and one where it must stay quiet.
"""

from dataclasses import replace
from datetime import date

import pytest

from finsight.catalog import load_catalog
from finsight.ingestion.annual import Fact, Input, MetricValue
from finsight.ingestion.pipeline import CleanedCompany
from finsight.ingestion.quarterly import QuarterValue
from finsight.validation import validate
from finsight.validation.checks import (
    accounting_rules,
    balance_sheet_balances,
    chosen_tag_too_small,
    derivation_matches_reported,
    derived_quarter_same_era,
    diluted_vs_basic,
    formula_contradicted,
    golden_values,
    inconsistent_duplicates,
    inputs_traceable,
    mixed_basis,
    never_negative,
    one_default,
    period_dates,
    quarter_from_another_period,
    revenue_below_total,
    scale_corrections,
    sign_corrections,
    sign_flip,
    traceable,
    unresolved_quarters,
    unresolved_scale,
    versions_scale,
)

CATALOG = load_catalog()
B = 1_000_000_000
FY_START, FY_END = date(2024, 7, 1), date(2025, 6, 30)
Q_END = {1: date(2024, 9, 30), 2: date(2024, 12, 31), 3: date(2025, 3, 31), 4: FY_END}
Q_START = {1: FY_START, 2: date(2024, 10, 1), 3: date(2025, 1, 1), 4: date(2025, 4, 1)}


def year(metric, value, accn="K25", filed=date(2025, 7, 30), default=True, fy=2025,
         source="Revenues", kind="reported"):
    return MetricValue(metric, FY_START.replace(year=fy - 1), FY_END.replace(year=fy), value,
                       accn, "10-K", filed, kind, source, fy, is_default=default)


def quarter_version(metric, q, value, accn, form="10-Q", filed=None, months=3, fy=2025,
                    source="Revenues"):
    start = Q_START[q] if months == 3 else FY_START
    return MetricValue(metric, start, Q_END[q], value, accn, form,
                       filed or Q_END[q].replace(day=28), "reported", source, fy)


def qrow(metric, q, value, kind="reported", default=True, accns=("Q",), fy=2025):
    return QuarterValue(metric, fy, q, Q_END[q], value, kind, "x", accns, date(2025, 8, 1),
                        is_default=default)


def company(annual=(), quarters=(), named=None, raw=None, facts=(), qfacts=()):
    return CleanedCompany(1, "Test Co", raw or {"facts": {"us-gaap": {}}}, list(facts),
                          list(annual), list(qfacts), named or {}, list(quarters))


def levels(findings):
    return [(f.level, f.check, f.metric, f.fiscal_year, f.quarter) for f in findings]


# --- one default ------------------------------------------------------------------


def test_one_default_flags_zero_or_two_defaults():
    c = company(annual=[year("revenue", 1), year("revenue", 2, accn="K26")],  # two defaults
                quarters=[qrow("revenue", 1, 1, default=False)])  # none
    assert levels(one_default(c)) == [("error", "one default", "revenue", 2025, None),
                                      ("error", "one default", "revenue", 2025, 1)]


def test_one_default_quiet_when_exactly_one():
    c = company(annual=[year("revenue", 1), year("revenue", 2, accn="K24", default=False)])
    assert one_default(c) == []


# --- traceable --------------------------------------------------------------------


def raw_with(tag, start, end, val, accn="K25", form="10-K", filed="2025-07-30", unit="USD"):
    e = {"end": str(end), "val": val, "accn": accn, "form": form, "filed": filed}
    if start:
        e["start"] = str(start)
    return {"facts": {"us-gaap": {tag: {"units": {unit: [e]}}}}}


def test_traceable_quiet_when_the_raw_entry_exists():
    raw = raw_with("Revenues", FY_START, FY_END, 10 * B)
    assert traceable(company(annual=[year("revenue", 10 * B)], raw=raw), CATALOG) == []


def test_traceable_flags_a_value_not_in_the_filing():
    raw = raw_with("Revenues", FY_START, FY_END, 10 * B)
    [f] = traceable(company(annual=[year("revenue", 11 * B)], raw=raw), CATALOG)
    assert (f.level, f.check) == ("error", "traceable")


def test_traceable_recomputes_formulas():
    raw = raw_with("Revenues", FY_START, FY_END, 10 * B)
    raw["facts"]["us-gaap"]["CostOfRevenue"] = raw_with("CostOfRevenue", FY_START, FY_END, 6 * B)["facts"]["us-gaap"]["CostOfRevenue"]
    gp_ok = year("gross_profit", 4 * B, kind="derived", source="revenue - cost_of_revenue")
    gp_bad = year("gross_profit", 5 * B, kind="derived", source="revenue - cost_of_revenue", accn="K25")
    base = [year("revenue", 10 * B), year("cost_of_revenue", 6 * B, source="CostOfRevenue")]
    assert traceable(company(annual=base + [gp_ok], raw=raw), CATALOG) == []
    assert len(traceable(company(annual=base + [gp_bad], raw=raw), CATALOG)) == 1


# --- never negative ---------------------------------------------------------------


def test_never_negative_error_and_rounding_warning():
    c = company(annual=[year("revenue", -5 * B), year("net_income", -5 * B)],  # a loss is fine
                quarters=[qrow("share_buybacks", 4, -200_000, kind="derived")])
    assert levels(never_negative(c)) == [("error", "never negative", "revenue", 2025, None),
                                         ("warning", "never negative", "share_buybacks", 2025, 4)]


def test_inputs_must_add_up_and_be_in_the_raw_file():
    raw = raw_with("InterestExpense", FY_START, FY_END, 630)
    ok = Input("K25", "InterestExpense", FY_START, FY_END, 1, 630, 630)
    q4 = replace(qrow("interest_expense", 4, 630, kind="derived", accns=("K25",)), inputs=(ok,))
    assert inputs_traceable(company(quarters=[q4], raw=raw)) == []
    for bad in (replace(q4, value=631),  # does not add up
                replace(q4, inputs=(replace(ok, as_filed=-630),)),  # not what the report says
                replace(q4, inputs=(replace(ok, tag="Other"),)),
                replace(q4, accns=("K25", "Q1")),  # a filing without its number
                replace(q4, inputs=())):
        assert [f.level for f in inputs_traceable(company(quarters=[bad], raw=raw))] == ["error"]


def test_revenue_below_the_total_of_its_own_filing_is_an_error():
    contract = "RevenueFromContractWithCustomerExcludingAssessedTax"
    total = [Fact("Revenues", "USD", FY_START, FY_END, 81, "K25", "10-K", date(2025, 7, 30))]
    served = year("revenue", 73, source=contract)
    assert levels(revenue_below_total(company(annual=[served], facts=total))) == [
        ("error", "revenue below total", "revenue", 2025, None)]
    # Q4 = year - 9 months, calculated from the contract revenue of the year.
    q4 = replace(qrow("revenue", 4, 20, kind="derived"),
                 inputs=(Input("K25", contract, FY_START, FY_END, 1, 73, 73),))
    assert levels(revenue_below_total(company(quarters=[q4], facts=total))) == [
        ("error", "revenue below total", "revenue", 2025, 4)]
    for fine in (year("revenue", 81), year("revenue", 73, source=contract, default=False),
                 year("revenue", 73, accn="K24", source=contract)):  # another filing
        assert revenue_below_total(company(annual=[fine], facts=total)) == []


# --- sign flip --------------------------------------------------------------------


def test_sign_flip_error_when_the_default_is_the_odd_one_out():
    # The newest report flips the sign of income tax (Walmart-style error).
    c = company(annual=[year("income_tax", 7 * B, accn="K24", filed=date(2024, 3, 1), default=False),
                        year("income_tax", -7 * B, accn="K25")])
    assert levels(sign_flip(c)) == [("error", "sign flip", "income_tax", 2025, None)]


def test_sign_flip_warning_when_only_an_old_version_is_flipped():
    c = company(annual=[year("income_tax", 7 * B, accn="K23", filed=date(2023, 3, 1), default=False),
                        year("income_tax", -7 * B, accn="K24", filed=date(2024, 3, 1), default=False),
                        year("income_tax", 7 * B, accn="K25")])
    assert levels(sign_flip(c)) == [("warning", "sign flip", "income_tax", 2025, None)]


def tax_facts(accn, tax, pretax=20 * B, net=13 * B):
    """Raw income-statement lines of one filing for FY2025."""
    return [Fact(tag, "USD", FY_START, FY_END, value, accn, "10-K", date(2025, 7, 30))
            for tag, value in (("IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItems"
                                "NoncontrollingInterest", pretax),
                               ("IncomeTaxExpenseBenefit", tax), ("NetIncomeLoss", net))]


def test_sign_flip_uses_the_income_statement_when_versions_tie():
    # Amazon FY2014 Q4: the first report has the typo, the default is right.
    old = year("income_tax", -7 * B, accn="K25", default=False)
    new = year("income_tax", 7 * B, accn="K26", filed=date(2026, 7, 30))
    facts = tax_facts("K25", -7 * B) + tax_facts("K26", 7 * B)
    assert levels(sign_flip(company(annual=[old, new], facts=facts)))[0][0] == "warning"
    # The other way round, the default contradicts both filings' own numbers.
    old, new = replace(old, is_default=True), replace(new, is_default=False)
    assert levels(sign_flip(company(annual=[old, new], facts=facts)))[0][0] == "error"


def test_sign_flip_judges_the_served_value_not_the_newest():
    wrong = year("income_tax", -7 * B, accn="K26", filed=date(2026, 7, 30), default=False)
    c = company(annual=[year("income_tax", 7 * B), wrong])
    assert levels(sign_flip(c))[0][0] == "warning"


def test_sign_flip_does_not_count_our_corrected_copy_as_evidence():
    # Only a flipped original and our own copy: still an error if we serve the minus.
    wrong = year("interest_expense", -B)
    copy = year("interest_expense", B, default=False, kind="sign-corrected")
    assert sign_flip(company(annual=[wrong, copy])) == []  # no second filing
    assert levels(never_negative(company(annual=[wrong, copy])))[0][0] == "error"


def test_sign_correction_must_match_the_raw_file_and_have_evidence():
    raw = raw_with("InterestExpense", str(FY_START), str(FY_END), -B)
    good = replace(year("interest_expense", B, source="InterestExpense", kind="sign-corrected"), note="proof")
    assert [f.level for f in sign_corrections(company(annual=[good], raw=raw))] == ["info"]
    for bad in (replace(good, note=""), replace(good, value=2 * B), replace(good, accn="K99")):
        assert [f.level for f in sign_corrections(company(annual=[bad], raw=raw))] == ["error"]


def test_a_rejected_version_must_never_be_served():
    v = replace(year("interest_expense", -B), rejected=True, note="proof")
    assert [f.level for f in sign_corrections(company(annual=[v]))] == ["error"]
    assert sign_corrections(company(annual=[replace(v, is_default=False)])) == []


def test_restatement_that_changes_the_amount_is_not_a_sign_flip():
    c = company(annual=[year("net_income", 2 * B, accn="K24", filed=date(2024, 3, 1), default=False),
                        year("net_income", -1 * B, accn="K25")])
    assert sign_flip(c) == []


# --- chosen tag too small ---------------------------------------------------------


def test_chosen_tag_too_small_flags_a_sub_item():
    general, total = "ResearchAndDevelopmentExpense", "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost"
    facts = [Fact(general, "USD", FY_START, FY_END, 483_000_000, "K25", "10-K", date(2025, 7, 30)),
             Fact(total, "USD", FY_START, FY_END, 15 * B, "K25", "10-K", date(2025, 7, 30))]
    c = company(annual=[year("r_and_d", 483_000_000, source=general)], facts=facts)
    assert levels(chosen_tag_too_small(c, CATALOG)) == [("error", "chosen tag too small", "r_and_d", 2025, None)]


def test_chosen_tag_larger_than_a_part_is_fine():
    facts = [Fact("InventoryNet", "USD", None, FY_END, 3 * B, "K25", "10-K", date(2025, 7, 30)),
             Fact("InventoryFinishedGoodsNetOfReserves", "USD", None, FY_END, 1 * B, "K25", "10-K", date(2025, 7, 30))]
    inv = MetricValue("inventory", None, FY_END, 3 * B, "K25", "10-K", date(2025, 7, 30),
                      "reported", "InventoryNet", 2025, is_default=True)
    assert chosen_tag_too_small(company(annual=[inv], facts=facts), CATALOG) == []


# --- quarter from another period --------------------------------------------------


def test_10k_quarter_holding_next_years_value_is_an_error():
    # Amazon-style: the 10-K's "FY2025 Q1" column holds FY2026 Q1's number.
    named = {
        ("revenue", 2025, 1, 3): [quarter_version("revenue", 1, 9 * B, "Q1-25"),
                                  quarter_version("revenue", 1, 13 * B, "K26", form="10-K", filed=date(2026, 7, 30))],
        ("revenue", 2026, 1, 3): [quarter_version("revenue", 1, 13 * B, "Q1-26", fy=2026)],
    }
    served = [qrow("revenue", 1, 13 * B, accns=("K26",))]  # the 10-K value is the default
    assert levels(quarter_from_another_period(company(named=named, quarters=served), CATALOG)) == [
        ("error", "quarter from another period", "revenue", 2025, 1)]


def test_10k_quarter_equal_to_the_full_year_is_an_error():
    # Oracle-style: the full year tagged with quarter dates.
    named = {("revenue", 2025, q, 3): [quarter_version("revenue", q, 10 * B, f"Q{q}")] for q in (1, 2, 3)}
    named["revenue", 2025, 4, 3] = [quarter_version("revenue", 4, 40 * B, "K25", form="10-K", filed=date(2025, 7, 30))]
    c = company(annual=[year("revenue", 40 * B)], named=named,
                quarters=[qrow("revenue", 4, 40 * B, accns=("K25",))])
    assert levels(quarter_from_another_period(c, CATALOG)) == [
        ("error", "quarter from another period", "revenue", 2025, 4)]


def test_10k_quarter_that_differs_otherwise_is_a_warning():
    # e.g. recast after a spin-off: different, but not another period's number.
    named = {("revenue", 2025, 1, 3): [quarter_version("revenue", 1, 9 * B, "Q1-25"),
                                       quarter_version("revenue", 1, 8 * B, "K26", form="10-K", filed=date(2026, 7, 30))]}
    served = [qrow("revenue", 1, 8 * B, accns=("K26",))]
    assert levels(quarter_from_another_period(company(named=named, quarters=served), CATALOG)) == [
        ("warning", "10-K quarter differs from 10-Q", "revenue", 2025, 1)]


def test_a_rejected_10k_value_that_is_not_served_is_not_flagged():
    # The pipeline serves the 10-Q value; the wrong 10-K value is kept but unused.
    named = {
        ("revenue", 2025, 1, 3): [quarter_version("revenue", 1, 9 * B, "Q1-25"),
                                  quarter_version("revenue", 1, 13 * B, "K26", form="10-K", filed=date(2026, 7, 30))],
        ("revenue", 2026, 1, 3): [quarter_version("revenue", 1, 13 * B, "Q1-26", fy=2026)],
    }
    served = [qrow("revenue", 1, 9 * B, accns=("Q1-25",))]
    assert quarter_from_another_period(company(named=named, quarters=served), CATALOG) == []


# --- derived quarter same era -----------------------------------------------------


def test_derived_q4_using_a_later_restated_year_is_an_error():
    nine = quarter_version("revenue", 3, 30 * B, "Q3-25", months=9, filed=date(2025, 4, 30))
    annual = [year("revenue", 40 * B, accn="K25", filed=date(2025, 7, 30), default=False),  # same era
              year("revenue", 46 * B, accn="K27", filed=date(2027, 7, 30))]  # restated later
    q4 = qrow("revenue", 4, 16 * B, kind="derived", accns=("K27", "Q3-25"))
    c = company(annual=annual, quarters=[q4], named={("revenue", 2025, 3, 9): [nine]})
    [f] = derived_quarter_same_era(c)
    assert (f.level, f.check, f.quarter) == ("error", "derived quarter same era", 4)
    assert "10,000,000,000" in f.detail  # 40B - 30B


def test_derived_q4_from_same_era_inputs_is_fine():
    nine = quarter_version("revenue", 3, 30 * B, "Q3-25", months=9, filed=date(2025, 4, 30))
    q4 = qrow("revenue", 4, 10 * B, kind="derived", accns=("K25", "Q3-25"))
    c = company(annual=[year("revenue", 40 * B)], quarters=[q4], named={("revenue", 2025, 3, 9): [nine]})
    assert derived_quarter_same_era(c) == []


def test_derived_q3_using_a_later_restated_9_months_is_an_error():
    # Cash flows are reported year-to-date, so Q3 = 9 months - 6 months.
    six = quarter_version("capex", 2, 6 * B, "Q2-25", months=6, filed=date(2025, 1, 30))
    nine = [quarter_version("capex", 3, 9 * B, "Q3-25", months=9, filed=date(2025, 4, 30)),
            quarter_version("capex", 3, 12 * B, "Q3-26", months=9, filed=date(2026, 4, 30))]  # restated
    q3 = qrow("capex", 3, 6 * B, kind="derived", accns=("Q3-26", "Q2-25"))  # 12B - 6B
    c = company(quarters=[q3], named={("capex", 2025, 2, 6): [six], ("capex", 2025, 3, 9): nine})
    assert levels(derived_quarter_same_era(c)) == [("error", "derived quarter same era", "capex", 2025, 3)]


def test_derived_q4_from_a_repeated_9_months_and_a_restated_year_is_an_error():
    # Bug I20 (IBM FY2020): the 9 months was repeated unchanged after the year was
    # restated; pairing them mixes an original 9 months with a revised year.
    nine = [quarter_version("revenue", 3, 28 * B, "Q3-25", months=9, filed=date(2025, 4, 30)),
            quarter_version("revenue", 3, 28 * B, "Q3-26", months=9, filed=date(2026, 4, 30))]
    annual = [year("revenue", 38 * B, accn="K25", filed=date(2025, 7, 30), default=False),
              year("revenue", 24 * B, accn="K26", filed=date(2026, 7, 30))]
    q4 = qrow("revenue", 4, -4 * B, kind="derived", accns=("K26", "Q3-26"))
    c = company(annual=annual, quarters=[q4], named={("revenue", 2025, 3, 9): nine})
    [f] = derived_quarter_same_era(c)
    assert f.level == "error" and "10,000,000,000" in f.detail  # 38B - 28B


def test_derived_q4_from_two_revised_totals_is_fine():
    nine = [quarter_version("revenue", 3, 30 * B, "Q3-25", months=9, filed=date(2025, 4, 30)),
            quarter_version("revenue", 3, 27 * B, "Q3-26", months=9, filed=date(2026, 4, 30))]
    annual = [year("revenue", 40 * B, accn="K25", filed=date(2025, 7, 30), default=False),
              year("revenue", 36 * B, accn="K26", filed=date(2026, 7, 30))]
    q4 = qrow("revenue", 4, 9 * B, kind="derived", accns=("K26", "Q3-26"))
    c = company(annual=annual, quarters=[q4], named={("revenue", 2025, 3, 9): nine})
    assert derived_quarter_same_era(c) == []


def test_revised_9_months_with_a_never_revised_year_is_fine():
    # A reclassification between quarters changes the 9 months but not the year.
    nine = [quarter_version("revenue", 3, 30 * B, "Q3-25", months=9, filed=date(2025, 4, 30)),
            quarter_version("revenue", 3, 29 * B, "Q3-26", months=9, filed=date(2026, 4, 30))]
    q4 = qrow("revenue", 4, 11 * B, kind="derived", accns=("K25", "Q3-26"))
    c = company(annual=[year("revenue", 40 * B)], quarters=[q4], named={("revenue", 2025, 3, 9): nine})
    assert derived_quarter_same_era(c) == []


def test_revised_9_months_with_an_original_year_is_a_warning_when_the_year_was_revised():
    nine = [quarter_version("revenue", 3, 30 * B, "Q3-25", months=9, filed=date(2025, 4, 30)),
            quarter_version("revenue", 3, 27 * B, "Q3-26", months=9, filed=date(2026, 4, 30))]
    annual = [year("revenue", 40 * B, accn="K25", filed=date(2025, 7, 30)),
              year("revenue", 36 * B, accn="K26", filed=date(2026, 7, 30), default=False)]
    q4 = qrow("revenue", 4, 13 * B, kind="derived", accns=("K25", "Q3-26"))
    c = company(annual=annual, quarters=[q4], named={("revenue", 2025, 3, 9): nine})
    assert levels(derived_quarter_same_era(c)) == [("warning", "derived quarter same era", "revenue", 2025, 4)]


def test_no_claim_when_the_data_starts_mid_story():
    # Apple FY2009: the 9 months is on file only from a later, restated 10-Q, so
    # the oldest year on file is older than anything known about the 9 months.
    nine = quarter_version("revenue", 3, 27 * B, "Q3-26", months=9, filed=date(2026, 4, 30))
    annual = [year("revenue", 40 * B, accn="K25", filed=date(2025, 7, 30), default=False),
              year("revenue", 36 * B, accn="K26", filed=date(2026, 7, 30))]
    q4 = qrow("revenue", 4, 9 * B, kind="derived", accns=("K26", "Q3-26"))
    c = company(annual=annual, quarters=[q4], named={("revenue", 2025, 3, 9): [nine]})
    assert derived_quarter_same_era(c) == []


def test_no_claim_when_the_original_total_has_a_sign_typo_twin():
    # Walmart FY2011: the first 10-K gave income tax -7,579M, later ones +7,579M.
    nine = quarter_version("income_tax", 3, 5 * B, "Q3-25", months=9, filed=date(2025, 4, 30))
    annual = [year("income_tax", -8 * B, accn="K25", filed=date(2025, 7, 30), default=False),
              year("income_tax", 8 * B, accn="K26", filed=date(2026, 7, 30))]
    q4 = qrow("income_tax", 4, 3 * B, kind="derived", accns=("K26", "Q3-25"))
    c = company(annual=annual, quarters=[q4], named={("income_tax", 2025, 3, 9): [nine]})
    assert derived_quarter_same_era(c) == []


def test_a_revision_within_rounding_is_not_an_era_error():
    # AT&T FY2017: the 9 months was revised by 1M; the quarter moves by 1M only.
    six = quarter_version("capex", 2, 11 * B, "Q2-25", months=6, filed=date(2025, 1, 30))
    nine = [quarter_version("capex", 3, 28 * B + 1_000_000, "Q3-25", months=9, filed=date(2025, 4, 30)),
            quarter_version("capex", 3, 28 * B, "Q3-26", months=9, filed=date(2026, 4, 30))]
    q3 = qrow("capex", 3, 17 * B, kind="derived", accns=("Q3-26", "Q2-25"))
    c = company(quarters=[q3], named={("capex", 2025, 2, 6): [six], ("capex", 2025, 3, 9): nine})
    assert derived_quarter_same_era(c) == []


# --- derivation matches reported ----------------------------------------------------


def test_subtraction_rule_is_checked_against_a_reported_quarter():
    named = {("revenue", 2025, 2, 3): [quarter_version("revenue", 2, 10 * B, "Q2-25")],
             ("revenue", 2025, 2, 6): [quarter_version("revenue", 2, 19 * B, "Q2-25", months=6)],
             ("revenue", 2025, 1, 3): [quarter_version("revenue", 1, 9 * B, "Q1-25")]}
    assert derivation_matches_reported(company(named=named), CATALOG) == []  # 19 - 9 = 10
    named["revenue", 2025, 2, 6] = [quarter_version("revenue", 2, 21 * B, "Q2-25", months=6)]
    assert levels(derivation_matches_reported(company(named=named), CATALOG)) == [
        ("warning", "derivation differs from reported", "revenue", 2025, 2)]


# --- period dates -------------------------------------------------------------------


def test_period_dates_flag_a_wrong_length_year_and_a_misplaced_q4():
    short = MetricValue("revenue", date(2025, 1, 1), FY_END, 5 * B, "K25", "10-K", date(2025, 7, 30),
                        "reported", "Revenues", 2025, is_default=True)  # a 6-month "year"
    assert levels(period_dates(company(annual=[short]), CATALOG)) == [
        ("error", "period dates", "revenue", 2025, None)]
    q4 = QuarterValue("revenue", 2025, 4, date(2025, 3, 31), 1, "reported", "x", ("Q",), date(2025, 8, 1), True)
    assert levels(period_dates(company(annual=[year("revenue", 4 * B)], quarters=[q4]), CATALOG)) == [
        ("error", "period dates", "revenue", 2025, 4)]


def test_period_dates_quiet_for_normal_quarters():
    c = company(annual=[year("revenue", 4 * B)], quarters=[qrow("revenue", q, B) for q in (1, 2, 3, 4)])
    assert period_dates(c, CATALOG) == []


# --- mixed basis: stock splits and scale errors -------------------------------------


def test_stock_split_mixing_two_bases_is_an_error():
    # Amazon-style: FY2024 EPS from a pre-split 10-K, FY2025 after a 20-for-1 split.
    # The pre-split 10-K reports both years on one basis (ratio near 1).
    annual = [year("eps_diluted", 20.0, accn="K25-old", fy=2024, source="EarningsPerShareDiluted"),
              year("eps_diluted", 22.0, accn="K25-old", fy=2025, default=False, source="EarningsPerShareDiluted"),
              year("eps_diluted", 1.10, accn="K26", fy=2025, filed=date(2026, 7, 30), source="EarningsPerShareDiluted")]
    [f] = mixed_basis(company(annual=annual))
    assert (f.level, f.check, f.metric, f.fiscal_year) == ("error", "mixed basis", "eps_diluted", 2025)
    assert "stock split" in f.detail


def test_shares_reported_in_thousands_is_a_scale_error():
    # NVIDIA-style: FY2024 shares 548,126 (thousands tagged as units).
    annual = [year("diluted_shares", 548_126, accn="K25-old", fy=2024),
              year("diluted_shares", 549_574, accn="K25-old", fy=2025, default=False),
              year("diluted_shares", 549_574_000, accn="K26", fy=2025, filed=date(2026, 7, 30))]
    [f] = mixed_basis(company(annual=annual))
    assert "scale error" in f.detail


def test_a_real_change_in_share_count_is_not_mixed_basis():
    # Shares halve after a big buyback: every filing shows the same drop.
    annual = [year("diluted_shares", 2 * B, accn="K25", fy=2024),
              year("diluted_shares", 1 * B, accn="K25", fy=2025, default=False),
              year("diluted_shares", 1 * B, accn="K26", fy=2025, filed=date(2026, 7, 30))]
    assert mixed_basis(company(annual=annual)) == []


def test_versions_1000x_apart_flag_a_scale_error():
    annual = [year("revenue", 10_000_000, accn="K24", filed=date(2024, 3, 1), default=False),
              year("revenue", 10 * B, accn="K25")]
    assert levels(versions_scale(company(annual=annual), CATALOG)) == [
        ("warning", "versions differ in scale", "revenue", 2025, None)]


def test_eps_rule_1000x_off_is_an_error():
    annual = [year("eps_diluted", 1.00), year("net_income", 1 * B), year("diluted_shares", 1_000_000)]
    assert [f.level for f in accounting_rules(company(annual=annual))] == ["error"]


# --- diluted vs basic ---------------------------------------------------------------


def test_diluted_below_basic_is_an_error():
    c = company(annual=[year("basic_shares", 1 * B), year("diluted_shares", 0.9 * B),
                        year("eps_basic", 1.00), year("eps_diluted", 1.10)])
    assert {f.metric for f in diluted_vs_basic(c)} == {"diluted_shares", "eps_diluted"}
    ok = company(annual=[year("basic_shares", 1 * B), year("diluted_shares", 1.01 * B),
                         year("eps_basic", -1.00), year("eps_diluted", -1.00)])  # loss year: equal
    assert diluted_vs_basic(ok) == []


# --- balance sheet ------------------------------------------------------------------


def balance(metric, value):
    return MetricValue(metric, None, FY_END, value, "K25", "10-K", date(2025, 7, 30),
                       "reported", "x", 2025, is_default=True)


def test_balance_sheet_that_does_not_balance_is_an_error():
    # Nike-style: "liabilities" almost equal to total assets.
    c = company(annual=[balance("total_assets", 18 * B), balance("total_liabilities", 17.9 * B),
                        balance("total_equity", 10 * B)])
    assert levels(balance_sheet_balances(c)) == [("error", "balance sheet balances", "total_assets", 2025, None)]


def test_balance_sheet_gap_explained_by_minority_owners_is_fine():
    raw = raw_with("MinorityInterest", None, FY_END, 1 * B)
    c = company(annual=[balance("total_assets", 18 * B), balance("total_liabilities", 7 * B),
                        balance("total_equity", 10 * B)], raw=raw)
    assert balance_sheet_balances(c) == []


# --- inconsistent duplicates --------------------------------------------------------


def test_one_filing_with_two_values_for_the_same_fact_is_an_error():
    raw = raw_with("Revenues", FY_START, FY_END, 10 * B)
    entries = raw["facts"]["us-gaap"]["Revenues"]["units"]["USD"]
    assert inconsistent_duplicates(company(annual=[year("revenue", 10 * B)], raw=raw), CATALOG) == []
    entries.append({**entries[0], "val": 11 * B})
    assert levels(inconsistent_duplicates(company(annual=[year("revenue", 10 * B)], raw=raw), CATALOG)) == [
        ("error", "inconsistent duplicate", "revenue", 2025, None)]


# --- golden values and the gate ---------------------------------------------------

GOLDEN = [{"cik": 1, "metric": "revenue", "fiscal_year": 2025, "millions": 10_000, "source": "test 10-K"}]


def test_golden_value_match_and_mismatch():
    assert golden_values(company(annual=[year("revenue", 10 * B)]), GOLDEN) == []
    [f] = golden_values(company(annual=[year("revenue", 11 * B)]), GOLDEN)
    assert (f.level, f.check) == ("error", "golden value")


def test_golden_per_share_value_is_compared_in_dollars():
    golden = [{"cik": GOLDEN[0]["cik"], "metric": "eps_diluted", "fiscal_year": GOLDEN[0]["fiscal_year"],
               "per_share": 6.08, "source": "test"}]
    assert golden_values(company(annual=[year("eps_diluted", 6.08)]), golden) == []
    [f] = golden_values(company(annual=[year("eps_diluted", 6.1)]), golden)
    assert "$6.08" in f.detail and "$6.10" in f.detail


def test_golden_millions_round_half_up_like_printed_statements():
    golden = [{**GOLDEN[0], "millions": 3_341}]
    assert golden_values(company(annual=[year("revenue", 3_340_500_000)]), golden) == []  # Deere FY2016 inventory


def test_golden_value_missing_is_an_error():
    assert len(golden_values(company(), GOLDEN)) == 1


def test_gate_fails_on_errors_and_passes_when_the_error_is_an_accepted_exception():
    raw = raw_with("Revenues", FY_START, FY_END, -5 * B)  # traceable, but negative
    c = company(annual=[year("revenue", -5 * B)], raw=raw)
    assert not validate(c, CATALOG, golden=[], exceptions=[]).passed
    exception = {"cik": 1, "check": "never negative", "metric": "revenue", "fiscal_year": 2025,
                 "reason": "test: reviewed"}
    result = validate(c, CATALOG, golden=[], exceptions=[exception])
    assert result.passed and [f.check for f in result.accepted] == ["never negative"]


def test_shipped_lists_load_and_every_exception_has_a_reason():
    from finsight.validation import load_exceptions, load_golden
    golden = load_golden()
    assert len(golden) >= 60 and all(g["source"] for g in golden)
    assert all(e["reason"] for e in load_exceptions())


def test_exception_without_reason_is_rejected(monkeypatch):
    import finsight.validation as v
    monkeypatch.setattr(v, "_load", lambda name, key: [{"cik": 1, "check": "x"}])
    with pytest.raises(ValueError, match="reason"):
        v.load_exceptions()


def two_year_filing(accn, v24, v25, metric="net_income"):
    return [year(metric, v24, accn=accn, fy=2024, default=False),
            year(metric, v25, accn=accn, fy=2025, default=False)]


def mixed(filings, d24=191_000_000, d25=7_000_000):
    """Defaults d24, d25 (from different filings) and filings reporting both years."""
    annual = [r for f in filings for r in f]
    annual += [year("net_income", d24, accn="D24", fy=2024), year("net_income", d25, accn="D25", fy=2025)]
    return mixed_basis(company(annual=annual))


def test_mixed_basis_tie_between_filings_is_a_warning_not_a_pass():
    # One filing agrees with our defaults, one swapped the years (Amazon FY2012
    # 10-K): the evidence contradicts itself, so it is reported, not passed.
    [f] = mixed([two_year_filing("good", 191_000_000, 7_000_000),
                 two_year_filing("swapped", 7_000_000, 191_000_000)])
    assert f.level == "warning" and "1 of 2 filings" in f.detail and "contradict" in f.detail


def test_mixed_basis_does_not_pick_the_one_filing_that_agrees():
    # Two filings disagree with our defaults, one agrees: majority says error.
    [f] = mixed([two_year_filing("a", 7_000_000, 191_000_000),
                 two_year_filing("b", 7_000_000, 191_000_000),
                 two_year_filing("c", 191_000_000, 7_000_000)])
    assert f.level == "error" and "2 of 3 filings" in f.detail


def test_mixed_basis_majority_agreeing_passes():
    assert mixed([two_year_filing("a", 191_000_000, 7_000_000),
                  two_year_filing("b", 191_000_000, 7_000_000),
                  two_year_filing("c", 7_000_000, 191_000_000)]) == []


# --- unresolved quarters ------------------------------------------------------------


def test_a_quarter_with_only_rejected_values_is_an_unresolved_error():
    rejected = QuarterValue("revenue", 2025, 1, Q_END[1], 40 * B, "reported", "x", ("K26",),
                            date(2026, 7, 30), is_default=False, trust=0, note="10-K table value not used: ...")
    c = company(quarters=[rejected])
    assert levels(unresolved_quarters(c)) == [("error", "unresolved quarter", "revenue", 2025, 1)]
    assert one_default(c) == []  # reported once, not also as "0 defaults"


# --- scale corrections (D020) -------------------------------------------------------


def scale_company(correction, rescaled_value):
    from finsight.ingestion.scale import ScaleReview
    raw = raw_with("WeightedAverageNumberOfSharesOutstandingBasic", FY_START, FY_END, 548_126, unit="shares")
    shares = year("basic_shares", rescaled_value, source="x", kind="rescaled")
    c = company(annual=[shares], raw=raw)
    return CleanedCompany(**{**c.__dict__, "scale": ScaleReview(corrections=(correction,))})


def correction(**changes):
    from finsight.ingestion.scale import ScaleCorrection
    base = dict(metric="basic_shares", fiscal_year=2025, quarter=None,
                tag="WeightedAverageNumberOfSharesOutstandingBasic", start=FY_START, end=FY_END,
                accn="K25", original=548_126, corrected=548_126_000, factor=1000,
                method="statement", evidence=("statement says in thousands",))
    return ScaleCorrection(**{**base, **changes})


def test_a_traceable_scale_correction_is_info_only():
    assert [f.level for f in scale_corrections(scale_company(correction(), 548_126_000))] == ["info"]


def test_a_tampered_scale_correction_is_an_error():
    bad = correction(corrected=548_126_001)
    [f] = scale_corrections(scale_company(bad, 548_126_001))
    assert (f.level, f.check) == ("error", "scale correction traceable") and "is not" in f.detail
    [f] = scale_corrections(scale_company(correction(original=999), 548_126_000))
    assert "not in the raw SEC file" in f.detail


def test_a_scale_correction_without_the_statement_is_a_warning():
    [f] = scale_corrections(scale_company(correction(method="EPS + history"), 548_126_000))
    assert (f.level, f.check) == ("warning", "scale correction without statement")


def test_a_share_count_year_left_empty_is_an_unresolved_error():
    from finsight.ingestion.scale import ScaleReview
    shares = year("basic_shares", 548_126, default=False)
    key = (shares.metric, shares.accn, shares.start, shares.end, shares.value)
    c = company(annual=[shares])
    c = CleanedCompany(**{**c.__dict__, "scale": ScaleReview(unresolved={key: "scale unresolved: ..."})})
    assert levels(unresolved_scale(c)) == [("error", "unresolved scale", "basic_shares", 2025, None)]
    assert one_default(c) == []  # reported once


# --- formula contradicted (D026) ---------------------------------------------------


def _gross_profit_company(reported_gp, formula_rejected, years=(2024, 2025)):
    """Revenue 40B, cost 25B: the formula gives 15B. The raw file reports
    `reported_gp` as GrossProfit for each year."""
    raw = {"facts": {"us-gaap": {"GrossProfit": {"units": {"USD": [
        {"start": f"{fy - 1}-07-01", "end": f"{fy}-06-30", "val": reported_gp, "accn": "K",
         "form": "10-K", "filed": f"{fy}-08-01"} for fy in years]}}}}}
    annual = []
    for fy in years:
        annual += [year("revenue", 40 * B, fy=fy), year("cost_of_revenue", 25 * B, fy=fy, source="CostOfRevenue")]
        gp = year("gross_profit", 15 * B, fy=fy, kind="derived", source="revenue - cost_of_revenue")
        annual.append(replace(gp, is_default=False, rejected=True) if formula_rejected else gp)
    return company(annual, raw=raw)


def test_serving_a_formula_the_company_contradicts_is_an_error():
    # Deere before D026: reported 10B, revenue - cost of sales 15B, served.
    assert levels(formula_contradicted(_gross_profit_company(10 * B, False), CATALOG)) == [
        ("error", "formula contradicted", "gross_profit", None, None)]


def test_rejecting_a_contradicted_formula_is_correct():
    c = _gross_profit_company(10 * B, True)
    assert levels(formula_contradicted(c, CATALOG)) == [
        ("info", "formula not used", "gross_profit", None, None)]
    assert one_default(c) == []  # empty years are not "0 defaults" errors


def test_rejecting_a_formula_without_evidence_is_an_error():
    c = _gross_profit_company(15 * B, True)  # the company agrees with the formula
    assert levels(formula_contradicted(c, CATALOG)) == [
        ("error", "formula rejected without evidence", "gross_profit", None, None)]


def test_a_formula_the_company_confirms_raises_nothing():
    assert formula_contradicted(_gross_profit_company(15 * B, False), CATALOG) == []

