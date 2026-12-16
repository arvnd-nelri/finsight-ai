"""Tests for numbers filed with the wrong sign (finsight.ingestion.signs, D023).

Made-up values, calendar fiscal years. Each rule has a case where it must act
and cases where it must leave the numbers alone.
"""

from datetime import date

from finsight.catalog import formula_terms, load_catalog
from finsight.ingestion.annual import MetricValue, mark_defaults
from finsight.ingestion.quarterly import build_quarters, mark_quarter_defaults
from finsight.ingestion.signs import COSTS, review_signs

CATALOG = load_catalog()
M = 1_000_000
Q_START = {1: (1, 1), 2: (4, 1), 3: (7, 1), 4: (10, 1)}
Q_END = {1: (3, 31), 2: (6, 30), 3: (9, 30), 4: (12, 31)}


def v(metric, fy, millions, accn, filed=None, kind="reported"):
    return MetricValue(metric, date(fy, 1, 1), date(fy, 12, 31), millions * M, accn, "10-K",
                       filed or date(int(accn[1:5]), 2, 15), kind, "Tag", fy)


def statement(fy, tax, accn, pretax=1000, net=700):
    """One filing's income statement for one year."""
    return [v("pretax_income", fy, pretax, accn), v("income_tax", fy, tax, accn),
            v("net_income", fy, net, accn)]


def quarterly(metric, fy, q, millions, accn, filed, months=3):
    start = date(fy, *Q_START[q]) if months == 3 else date(fy, 1, 1)
    return MetricValue(metric, start, date(fy, *Q_END[q]), millions * M, accn, "10-Q",
                       filed, "reported", "Tag", fy)


def rejected(values):
    return [(x.metric, x.fiscal_year, x.value // M, x.accn) for x in values if x.rejected]


def default(values, metric, fy):
    [d] = [x for x in mark_defaults(values) if x.is_default and (x.metric, x.fiscal_year) == (metric, fy)]
    return d


def test_tax_typo_in_the_newest_filing_is_replaced_by_the_filed_copy():
    r = review_signs(statement(2024, 300, "K2025") + statement(2024, -300, "K2026"), {})
    assert rejected(r.annual) == [("income_tax", 2024, -300, "K2026")]
    d = default(r.annual, "income_tax", 2024)
    assert (d.value, d.accn, d.kind) == (300 * M, "K2025", "reported")
    assert not any(x.kind == "sign-corrected" for x in r.annual)  # no copy needed


def test_a_restated_amount_keeps_the_newest_amount_with_the_right_sign():
    # Walmart FY2009: 7,145 in the first report, -7,133 (restated and flipped) in the next.
    r = review_signs(statement(2024, 7145, "K2025", 20898, 13400)
                     + statement(2024, -7133, "K2026", 20867, 13381), {})
    d = default(r.annual, "income_tax", 2024)
    assert (d.value, d.accn, d.kind) == (7133 * M, "K2026", "sign-corrected")
    assert "K2025" in d.note and "net income" in d.note
    assert any(x.value == -7133 * M and x.rejected for x in r.annual)  # the original stays


def test_a_real_tax_refund_stays_negative():
    # The maths asks for the minus, so the filing that says plus is the wrong one.
    r = review_signs(statement(2024, -300, "K2025", 1000, 1300) + statement(2024, 300, "K2026", 1000, 1300), {})
    assert rejected(r.annual) == [("income_tax", 2024, 300, "K2026")]
    assert default(r.annual, "income_tax", 2024).value == -300 * M


def test_tax_is_unchanged_without_clear_proof():
    vague = statement(2024, 10, "K2025", 1000, 1000) + statement(2024, -10, "K2026", 1000, 1000)
    no_net_income = [x for x in statement(2024, 300, "K2025") + statement(2024, -300, "K2026")
                     if x.metric != "net_income"]
    # The second filing's maths asks for a plus, but the first filing cannot confirm it.
    one_sided = [v("income_tax", 2024, 300, "K2025"), *statement(2024, -300, "K2026")]
    no_conflict = statement(2024, -300, "K2026")
    for values in (vague, no_net_income, one_sided, no_conflict):
        assert rejected(review_signs(values, {}).annual) == []


def test_a_different_amount_is_not_a_sign_conflict():
    # A restatement from +300 to -100 can be real.
    r = review_signs([v("interest_expense", 2024, 300, "K2025"), v("interest_expense", 2024, -100, "K2026")], {})
    assert rejected(r.annual) == []


def test_a_filing_that_flips_every_cost_is_wrong_for_unshared_years_too():
    # Oracle: FY2022 exists only in the flipped filing.
    flipped = [v("interest_expense", fy, x, "K2025") for fy, x in ((2022, -394), (2023, -630), (2024, -754))]
    later = [v("interest_expense", fy, x, "K2026") for fy, x in ((2023, 630), (2024, 754))]
    r = review_signs(flipped + later, {})
    assert len(rejected(r.annual)) == 3
    only = default(r.annual, "interest_expense", 2022)
    assert (only.value, only.kind, only.accn) == (394 * M, "sign-corrected", "K2025")
    assert "every interest_expense value" in only.note


def test_a_filing_with_a_positive_cost_does_not_flip_everything():
    # One proven typo; the other negative may be real (Exxon FY2013 Q4).
    values = [v("interest_expense", fy, x, "K2025") for fy, x in ((2021, 50), (2022, -152), (2023, -630))]
    r = review_signs(values + [v("interest_expense", 2023, 630, "K2026")], {})
    assert rejected(r.annual) == [("interest_expense", 2023, -630, "K2025")]


def test_a_negative_cost_alone_is_not_proof():
    r = review_signs([v("interest_expense", 2024, -152, "K2025"), v("interest_expense", 2023, 161, "K2025")], {})
    assert rejected(r.annual) == []


def test_metrics_outside_the_two_proofs_are_never_changed():
    r = review_signs([v("net_income", 2024, -500, "K2025"), v("net_income", 2024, 500, "K2026")], {})
    assert rejected(r.annual) == []


def test_a_derived_quarter_uses_corrected_inputs_only():
    # Oracle FY2009 Q4: the year is on file with both signs, 9 months only as negative.
    key = ("interest_expense", 2023)
    oct_24 = date(2024, 10, 30)
    named = {(*key, 1, 3): [quarterly("interest_expense", 2023, 1, -159, "QA", oct_24)],
             (*key, 3, 9): [quarterly("interest_expense", 2023, 3, -471, "QB", oct_24, months=9)],
             ("interest_expense", 2024, 1, 3): [quarterly("interest_expense", 2024, 1, -179, "QA", oct_24),
                                                quarterly("interest_expense", 2024, 1, 179, "QC", date(2025, 10, 30))],
             ("interest_expense", 2024, 3, 9): [quarterly("interest_expense", 2024, 3, -553, "QB", oct_24, months=9),
                                                quarterly("interest_expense", 2024, 3, 553, "QD", date(2025, 10, 30), months=9)]}
    annual = [v("interest_expense", 2023, -630, "K2025"), v("interest_expense", 2023, 630, "K2026")]
    r = review_signs(annual, named)
    quarters = mark_quarter_defaults(build_quarters(r.named, CATALOG, mark_defaults(r.annual)))
    served = {x.quarter: x for x in quarters if x.is_default and x.fiscal_year == 2023}
    assert served[1].value == 159 * M and served[1].kind == "sign-corrected"
    assert served[4].value == 159 * M and served[4].kind == "derived"
    # The receipt: year - 9 months, with what the 10-Q really says next to the corrected amount.
    assert [(i.accn, i.sign, i.amount // M, i.as_filed // M) for i in served[4].inputs] == [
        ("K2026", 1, 630, 630), ("QB", -1, 471, -471)]
    original = next(x for x in quarters if x.value == -159 * M)
    assert original.trust == 0 and not original.is_default and original.note
    assert named[(*key, 1, 3)][0].rejected is False  # the input is not changed


def test_order_of_the_input_does_not_matter():
    values = statement(2024, 7145, "K2025", 20898, 13400) + statement(2024, -7133, "K2026", 20867, 13381)
    a, b = (set(map(repr, mark_defaults(review_signs(x, {}).annual))) for x in (values, values[::-1]))
    assert a == b


def test_no_formula_uses_a_metric_whose_sign_may_be_corrected():
    # Otherwise the formula's result would keep the wrong sign.
    tags = {t for m in COSTS | {"income_tax"} for t in (m, *CATALOG[m].tags)}
    used = {t for m in CATALOG.values() if m.name not in COSTS for f in m.formulas for _, t in formula_terms(f)}
    assert not tags & used
    assert COSTS <= set(CATALOG)
