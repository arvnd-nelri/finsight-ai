"""Tests for share counts in the wrong scale (finsight.ingestion.scale, D020).

Made-up values, calendar fiscal years. A filing (accession number) reports
net income, EPS and shares for the same period, like a real income statement.
"""

from datetime import date
from fractions import Fraction

from finsight.ingestion.annual import MetricValue
from finsight.ingestion.scale import (
    apply_to_annual,
    quarterly_overrides,
    review_share_scale,
    statement_scale,
    statement_text,
)
from finsight.ingestion.splits import Split, adjust_annual, find_splits

M = 1_000_000


def v(metric, fy, value, accn, filed=None, default=False):
    return MetricValue(metric, date(fy, 1, 1), date(fy, 12, 31), value, accn, "10-K",
                       filed or date(fy + 1, 2, 15), "reported", "Tag", fy, is_default=default)


def statement(fy, shares, ni, eps, accn, filed=None, metric="basic_shares"):
    """One filing's income statement for one year: net income, EPS, shares."""
    eps_metric = "eps_basic" if metric == "basic_shares" else "eps_diluted"
    return [v("net_income", fy, ni, accn, filed), v(eps_metric, fy, eps, accn, filed),
            v(metric, fy, shares, accn, filed)]


def neighbours(*years, shares=550 * M):
    """Correctly scaled, EPS-checked share counts for other years (history)."""
    return [r for fy in years for r in statement(fy, shares, 2 * shares, 2.00, f"K{fy}")]


DOC = ("<p>CONSOLIDATED STATEMENTS OF OPERATIONS (In thousands, except per share data)</p>"
       "<p>Net income (loss) $ (30,041) Basic net income (loss) per share $ (0.05)</p>"
       "<p>Weighted average shares used in basic per share computation 548,126</p>")


def review(annual, documents=None, splits=()):
    return review_share_scale(annual, {}, list(splits), documents)


def default_of(values, metric, fy):
    return [x for x in values if x.metric == metric and x.fiscal_year == fy and x.is_default]


# --- Evidence ---------------------------------------------------------------------


def test_a_value_that_passes_the_eps_check_is_correct():
    r = review(statement(2025, 500 * M, 1000 * M, 2.00, "K"))
    assert not r.wrong and not r.unresolved and not r.corrections


def test_eps_check_never_corrects_a_value_that_fits_as_filed_even_if_a_statement_says_thousands():
    rows = statement(2025, 548_126, 1_096_252, 2.00, "K")  # 1,096,252 / 548,126 = 2.00
    r = review(rows, {"K": DOC})
    assert not r.corrections and not r.wrong


def test_eps_check_uses_the_same_filing_and_matching_eps():
    # Filing A has only diluted EPS: its basic shares cannot be tested, and
    # filing B's numbers (another filing) are never used for A's test.
    a = [v("net_income", 2025, 1000 * M, "A"), v("eps_diluted", 2025, 2.00, "A"),
         v("basic_shares", 2025, 500_000, "A")]
    b = [v("net_income", 2025, 1000 * M, "B"), v("eps_basic", 2025, 2.00, "B")]  # same year, other filing
    r = review(a + b)
    assert not r.wrong and not r.unresolved


# --- Decisions --------------------------------------------------------------------


def test_a_correct_filed_copy_wins_over_a_newer_copy_in_the_wrong_scale():
    good = statement(2025, 500 * M, 1000 * M, 2.00, "OLD", filed=date(2026, 2, 1))
    bad = statement(2025, 500_000, 1000 * M, 2.00, "NEW", filed=date(2027, 2, 1))  # newer, x1,000 off
    rows = good + bad
    r = review(rows)
    assert len(r.wrong) == 1 and not r.corrections  # nothing calculated: a filed copy exists
    [d] = default_of(apply_to_annual(rows, r), "basic_shares", 2025)
    assert (d.value, d.accn, d.kind) == (500 * M, "OLD", "reported")


def test_the_statement_is_checked_first_when_no_correct_copy_exists():
    rows = statement(2009, 548_126, -30_041_000, -0.05, "K")
    r = review(rows, {"K": DOC})
    [c] = r.corrections
    assert (c.original, c.corrected, c.factor, c.method) == (548_126, 548_126_000, 1000, "statement")
    assert "prints it in thousands" in c.evidence[0] and any("EPS check" in e for e in c.evidence)
    out = apply_to_annual(rows, r)
    [d] = default_of(out, "basic_shares", 2009)
    assert (d.value, d.kind) == (548_126_000, "rescaled") and "x 1,000 (reported in thousands; statement)" in d.source
    assert any(x.value == 548_126 and not x.is_default for x in out)  # the original is kept


def test_eps_and_history_correct_it_when_the_statement_shows_no_scale():
    rows = statement(2025, 548_126, -30_041_000, -0.05, "K") + neighbours(2023, 2024, 2026)
    r = review(rows, {"K": "<p>Shares 548,126</p>"})
    [c] = r.corrections
    assert c.method == "EPS + history" and any("prints no scale" in e for e in c.evidence)


def test_a_single_check_is_not_enough_and_the_year_stays_empty():
    rows = statement(2025, 548_126, -30_041_000, -0.05, "K")  # EPS points to x1,000; no history, no statement
    r = review(rows)
    assert not r.corrections and len(r.unresolved) == 1 and r.needs_statement == ("K",)
    assert default_of(apply_to_annual(rows, r), "basic_shares", 2025) == []  # never a guess


def test_without_the_statement_downloaded_eps_and_history_still_correct_but_ask_for_it():
    rows = statement(2025, 548_126, -30_041_000, -0.05, "K") + neighbours(2023, 2024, 2026)
    r = review(rows)
    assert r.corrections[0].method == "EPS + history" and r.needs_statement == ("K",)


def test_millions_scale():
    doc = "<p>Average Number of Common Shares Outstanding with Dilution (in millions) 5,937 5,923</p>"
    rows = statement(2009, 5_923, 3_900 * M, 0.66, "Q", metric="diluted_shares")
    [c] = review(rows, {"Q": doc}).corrections
    assert (c.factor, c.corrected) == (1_000_000, 5_923 * M)


# --- Splits: each factor applied once ---------------------------------------------


def test_scale_then_split_are_each_applied_once():
    rows = statement(2009, 548_126, -30_041_000, -0.05, "K", filed=date(2010, 3, 1))
    r = review(rows, {"K": DOC})
    split = Split(Fraction(20), date(2020, 1, 1), date(2020, 4, 1))
    out = adjust_annual(apply_to_annual(rows, r), [split])
    [d] = default_of(out, "basic_shares", 2009)
    assert d.value == 548_126 * 1000 * 20 and "x 1,000" in d.source and "x 20" in d.source


def test_split_detection_never_takes_a_scale_error_combined_with_a_split_for_a_split():
    rows = [v("basic_shares", fy, 500_000, "old", date(2019, 2, 1)) for fy in (2017, 2018)]
    rows += [v("basic_shares", fy, 500_000 * 4000, "new", date(2022, 2, 1)) for fy in (2017, 2018)]
    assert find_splits(rows, {}) == []


# --- Statement reading ------------------------------------------------------------


def test_statement_scale_reads_the_header_above_the_number():
    factor, quote = statement_scale(statement_text(DOC), 548_126)
    assert factor == 1000 and "In thousands" in quote and "548,126" in quote


def test_statement_scale_shares_override_and_missing_context():
    doc = "(In millions, except per share data; shares in thousands) Weighted average shares 548,126"
    assert statement_scale(doc, 548_126)[0] == 1000
    assert statement_scale("(In thousands) Revenue 548,126", 548_126) is None  # not about shares


def test_statement_scale_conflicting_places_give_no_answer():
    doc = ("(In thousands) Weighted average shares 548,126 ... " + "x" * 3000 +
           " (In millions) Basic shares 548,126")
    assert statement_scale(doc, 548_126) is None


# --- Quarters ---------------------------------------------------------------------


def test_quarterly_wrong_versions_get_trust_0_and_corrections_trust_1():
    q = MetricValue("basic_shares", date(2009, 4, 1), date(2009, 6, 30), 548_126, "Q", "10-Q",
                    date(2009, 8, 1), "reported", "Tag", 2009)
    ni = MetricValue("net_income", date(2009, 4, 1), date(2009, 6, 30), -30_041_000, "Q", "10-Q",
                     date(2009, 8, 1), "reported", "Tag", 2009)
    eps = MetricValue("eps_basic", date(2009, 4, 1), date(2009, 6, 30), -0.05, "Q", "10-Q",
                      date(2009, 8, 1), "reported", "Tag", 2009)
    named = {("basic_shares", 2009, 2, 3): [q], ("net_income", 2009, 2, 3): [ni], ("eps_basic", 2009, 2, 3): [eps]}
    r = review_share_scale([], named, [], {"Q": DOC})
    built, trust = quarterly_overrides(named, r)
    original, rescaled = built["basic_shares", 2009, 2, 3]
    assert trust[id(original)][0] == 0 and trust[id(rescaled)][0] == 1 and rescaled.value == 548_126_000
