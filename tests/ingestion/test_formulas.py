"""Tests for finsight.ingestion.formulas: formulas the company's own figures contradict (D026)."""

from datetime import date

from finsight.ingestion.annual import MetricValue
from finsight.ingestion.formulas import review_formulas

B = 1_000_000_000


def v(metric, fy, value, kind="reported", accn="A", start_month=1):
    """A full-year value for fiscal year `fy` (calendar year)."""
    source = "revenue - cost_of_revenue" if kind == "derived" else "GrossProfit"
    return MetricValue(metric, date(fy, start_month, 1), date(fy, 12, 31), value, accn, "10-K",
                       date(fy + 1, 2, 1), kind, source, fy)


def deere_like(years, reported, derived):
    """For each year: the company reports `reported`, our formula gives `derived`."""
    return [x for fy in years for x in (v("gross_profit", fy, reported, "reported", "K"),
                                         v("gross_profit", fy, derived, "derived", "Q"))]


def test_formula_contradicted_in_most_periods_is_rejected():
    # Deere: reported gross profit 1.0B, revenue - cost of sales 1.6B, every year.
    review = review_formulas(deere_like([2015, 2016], 1 * B, 1.6 * B), {})
    derived = [x for x in review.annual if x.kind == "derived"]
    assert derived and all(x.rejected and "contradicted" in x.note for x in derived)
    assert not any(x.rejected for x in review.annual if x.kind == "reported")  # untouched
    assert "2 of 2 periods" in review.rejected["gross_profit"]


def test_one_disagreement_is_not_a_pattern():
    review = review_formulas(deere_like([2015], 1 * B, 1.6 * B), {})
    assert not any(x.rejected for x in review.annual) and review.rejected == {}


def test_disagreeing_in_a_minority_of_periods_keeps_the_formula():
    values = deere_like([2015, 2016], 1 * B, 1.6 * B) + deere_like([2017, 2018, 2019], 1 * B, 1 * B)
    assert review_formulas(values, {}).rejected == {}


def test_rounding_and_one_percent_count_as_agreement():
    values = deere_like([2015], 1_000 * 10**6, 1_002 * 10**6) + deere_like([2016], 1 * B, 1.009 * B)
    assert review_formulas(values, {}).rejected == {}


def test_only_checked_metrics_are_reviewed():
    # Balance-sheet sums disagree at restatements; they are not reviewed.
    values = [x for fy in (2015, 2016) for x in (v("total_liabilities", fy, 1 * B, "reported", "K"),
                                                  v("total_liabilities", fy, 2 * B, "derived", "Q"))]
    assert not any(x.rejected for x in review_formulas(values, {}).annual)


def test_quarterly_evidence_rejects_quarterly_and_annual_formula_values():
    # The evidence is in quarters (Deere's 10-K quarterly table); the yearly
    # formula value is rejected too, because the formula is what is wrong.
    q = lambda fy, value, kind, accn: MetricValue(
        "gross_profit", date(fy, 1, 1), date(fy, 3, 31), value, accn, "10-Q", date(fy, 5, 1), kind,
        "revenue - cost_of_revenue" if kind == "derived" else "GrossProfit", fy)
    named = {("gross_profit", fy, 1, 3): [q(fy, 1 * B, "reported", "K"), q(fy, 2 * B, "derived", "Q")]
             for fy in (2015, 2016)}
    review = review_formulas([v("gross_profit", 2015, 8 * B, "derived")], named)
    assert review.annual[0].rejected
    assert [x.rejected for vs in review.named.values() for x in vs] == [False, True, False, True]
