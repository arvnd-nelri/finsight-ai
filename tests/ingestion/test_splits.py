"""Tests for stock-split detection and adjustment (finsight.ingestion.splits, D018).

Made-up values; calendar fiscal years. Each version is (value, filed date).
"""

from datetime import date
from fractions import Fraction

from finsight.ingestion.annual import Input, MetricValue
from finsight.ingestion.quarterly import QuarterValue
from finsight.ingestion.splits import Split, adjust_annual, adjust_quarters, find_splits

M = 1_000_000


def v(metric, fy, value, filed, default=False, accn=None):
    return MetricValue(metric, date(fy, 1, 1), date(fy, 12, 31), value, accn or f"K{filed}", "10-K",
                       filed, "reported", "Tag", fy, is_default=default)


def split_evidence(metric="diluted_shares", factor=20, old=500 * M, years=(2019, 2020)):
    """Each year reported before the split (old basis) and again after it."""
    rows = []
    for fy in years:
        rows.append(v(metric, fy, old, date(2022, 2, 1)))
        rows.append(v(metric, fy, old * factor if metric.endswith("shares") else old / factor,
                      date(2023, 2, 1)))
    return rows


# --- find_splits ------------------------------------------------------------------


def test_a_20_for_1_split_is_found_with_its_date_window():
    [s] = find_splits(split_evidence(), {})
    assert s == Split(Fraction(20), date(2022, 2, 1), date(2023, 2, 1))
    assert s.label() == "20-for-1 split between 2022-02-01 and 2023-02-01"


def test_one_period_is_not_enough_evidence():
    assert find_splits(split_evidence(years=(2019,)), {}) == []


def test_per_share_values_are_evidence_too():
    # Alphabet-style: no share counts, only EPS (20x smaller after the split).
    [s] = find_splits(split_evidence("eps_diluted", old=50.0), {})
    assert s.factor == 20


def test_two_splits_with_the_same_factor_stay_separate():
    # Nike split 2-for-1 in 2012 and again in 2015.
    rows = [v("basic_shares", fy, 400 * M, date(2012, 7, 1)) for fy in (2010, 2011)]
    rows += [v("basic_shares", fy, 800 * M, date(2013, 7, 1)) for fy in (2010, 2011)]
    rows += [v("basic_shares", fy, 850 * M, date(2015, 7, 1)) for fy in (2013, 2014)]
    rows += [v("basic_shares", fy, 1700 * M, date(2016, 7, 1)) for fy in (2013, 2014)]
    assert [(s.factor, s.by.year) for s in find_splits(rows, {})] == [(2, 2013), (2, 2016)]


def test_scale_errors_and_small_restatements_are_not_splits():
    thousands = split_evidence(factor=1000, old=548_126)  # NVIDIA-style 1,000x: bug I13, not a split
    restated = split_evidence(factor=1.1)  # a 10% restatement
    assert find_splits(thousands, {}) == [] and find_splits(restated, {}) == []


# --- adjust_annual / adjust_quarters (option C) ----------------------------------

SPLIT = Split(Fraction(20), date(2022, 4, 29), date(2022, 7, 29))


def test_old_defaults_get_an_adjusted_default_and_keep_the_original():
    eps = v("eps_diluted", 2019, 23.01, date(2022, 2, 1), default=True)
    out = adjust_annual([eps], [SPLIT])
    original, adjusted = out
    assert (original.value, original.is_default, original.kind) == (23.01, False, "reported")
    assert (adjusted.value, adjusted.is_default, adjusted.kind) == (1.1505, True, "adjusted")
    assert "/ 20 (20-for-1 split" in adjusted.source and adjusted.accn == eps.accn


def test_share_counts_are_multiplied():
    [_, adjusted] = adjust_annual([v("diluted_shares", 2019, 500 * M, date(2022, 2, 1), True)], [SPLIT])
    assert adjusted.value == 10_000 * M


def test_values_filed_after_the_split_and_dollar_amounts_are_untouched():
    after = v("eps_diluted", 2020, 2.09, date(2023, 2, 1), default=True)
    revenue = v("revenue", 2019, 280_000 * M, date(2022, 2, 1), default=True)
    old_version = v("eps_diluted", 2019, 23.01, date(2021, 2, 1))  # not the default
    assert adjust_annual([after, revenue, old_version], [SPLIT]) == [after, revenue, old_version]


def test_several_splits_multiply():
    # Apple: 7-for-1 (2014) then 4-for-1 (2020) -> pre-2014 values / 28.
    splits = [Split(Fraction(7), date(2014, 4, 24), date(2014, 7, 23)),
              Split(Fraction(4), date(2020, 7, 31), date(2020, 10, 30))]
    [_, adjusted] = adjust_annual([v("eps_diluted", 2012, 44.8, date(2013, 10, 30), True)], splits)
    assert adjusted.value == 1.6 and adjusted.source.startswith("Tag / 28 (7-for-1 split")
    # Filed between the two splits: only the 4-for-1 applies.
    [_, mid] = adjust_annual([v("eps_diluted", 2016, 8.0, date(2016, 10, 26), True)], splits)
    assert mid.value == 2.0


def test_quarterly_defaults_are_adjusted_the_same_way():
    q = QuarterValue("eps_basic", 2021, 2, date(2021, 6, 30), 10.0, "reported", "Tag", ("Q",),
                     date(2021, 7, 30), is_default=True,
                     inputs=(Input("Q", "Tag", date(2021, 4, 1), date(2021, 6, 30), 1, 10.0, 10.0),))
    original, adjusted = adjust_quarters([q], [SPLIT])
    [source] = adjusted.inputs  # the receipt keeps what the report says
    assert (source.amount, source.as_filed) == (0.5, 10.0)
    assert not original.is_default and (adjusted.value, adjusted.is_default) == (0.5, True)
