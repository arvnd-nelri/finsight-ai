"""Formulas the company's own figures contradict (bug I26, D026).

A catalog formula such as gross profit = revenue - cost of revenue is only
right if the cost belongs to the same revenue. At Deere it does not: revenue
includes the finance business (loans to customers), but "cost of sales"
covers only the machines sold, so the subtraction counts loan income as gross
profit (FY2009 Q4: Deere reports 828M, the subtraction gives 1,435M).

The evidence is the company's own reported figure for the same period. Where
a company reports the metric AND our formula gives a value for the same
period, the two should agree. If they disagree in at least `MIN_PERIODS`
periods and in most periods where both exist, the formula does not fit this
company: every derived version of the metric is kept, marked `rejected`, and
never used (as in D023). Reported versions are untouched.

Only `CHECKED` metrics are reviewed. Formulas that add up balance-sheet
lines disagree with reported totals in a period or two (by 1-4%, at
restatements), which is not a sign that the formula is wrong.
"""

from collections import defaultdict
from dataclasses import dataclass, replace

from finsight.ingestion.annual import MetricValue
from finsight.ingestion.quarterly import Key

CHECKED = frozenset({"gross_profit"})
SAME = 0.01  # within 1% ...
ROUNDING = 2_500_000  # ... or within rounding to millions
MIN_PERIODS = 2  # one disagreement could be a restatement; two are a pattern


@dataclass(frozen=True)
class FormulaReview:
    annual: list[MetricValue]  # derived versions of contradicted formulas marked rejected
    named: dict[Key, list[MetricValue]]  # the same for quarterly and year-to-date values
    rejected: dict[str, str]  # metric -> why its formula was rejected for this company


def _agree(a: int | float, b: int | float) -> bool:
    return abs(a - b) <= max(SAME * max(abs(a), abs(b)), ROUNDING)


def review_formulas(annual: list[MetricValue], named: dict[Key, list[MetricValue]]) -> FormulaReview:
    """Reject derived versions of a formula that the company's own reported
    figures contradict (see the module docstring)."""
    periods: dict[tuple, tuple[list, list]] = defaultdict(lambda: ([], []))
    for v in [*annual, *(v for vs in named.values() for v in vs)]:
        if v.metric in CHECKED and not v.rejected and v.kind in ("reported", "derived"):
            periods[v.metric, v.start, v.end][v.kind == "derived"].append(v)
    both: dict[str, int] = defaultdict(int)
    against: dict[str, list[str]] = defaultdict(list)
    for (metric, start, end), (reported, derived) in periods.items():
        if reported and derived:
            both[metric] += 1
            if not any(_agree(r.value, d.value) for r in reported for d in derived):
                r, d = min(reported, key=lambda v: v.filed), min(derived, key=lambda v: v.filed)
                against[metric].append(f"{start}..{end}: reported {r.value:,} ({r.accn}), "
                                       f"formula {d.value:,} ({d.accn})")
    rejected = {
        m: (f"formula contradicted by the company's own figures in {len(bad)} of {both[m]} "
            f"periods, e.g. {bad[0]}")
        for m, bad in against.items() if len(bad) >= MIN_PERIODS and 2 * len(bad) > both[m]
    }

    def mark(v: MetricValue) -> MetricValue:
        if v.metric in rejected and v.kind == "derived" and not v.rejected:
            return replace(v, rejected=True, note=rejected[v.metric])
        return v

    return FormulaReview([mark(v) for v in annual],
                         {k: [mark(v) for v in vs] for k, vs in named.items()}, rejected)
