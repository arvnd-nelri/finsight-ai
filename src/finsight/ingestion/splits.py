"""Stock splits: find them in the data and put per-share values on today's basis (D018).

A split (e.g. Amazon's 20-for-1 in 2022) changes the "size of a slice":
every report filed after it gives share counts 20x larger and per-share
values (EPS, dividends per share) 20x smaller, also for earlier years. A
report filed before it uses the old basis. Our defaults come from different
reports, so without adjustment one series mixes both (FY2019 EPS 23.01 next
to FY2020 2.09).

Step 1, `find_splits`: compare versions of the same share count (or
per-share value, for companies like Alphabet that report no share counts)
for the same period. If a later report gives a value a split-sized factor
larger (2, 3, 4, 7, 10, 20, 3/2, ...) than an earlier report (smaller, for
per-share values), a split happened between the two filing dates. Evidence
from at least 2 periods is needed; together it narrows down when.

Step 2, `adjust_annual` / `adjust_quarters` (option C): a default filed
before a split gets a second version on today's basis, labelled "adjusted"
with the factor and the split in its source; that version becomes the
default. The original stays, so it can still be cited. Values filed after
every split are already on today's basis and are not touched. Amounts in
dollars (revenue, profit, cash) never change.
"""

from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date
from fractions import Fraction

from finsight.ingestion.annual import MetricValue, corrected_inputs
from finsight.ingestion.quarterly import Key, QuarterValue

SHARE_COUNTS = ("basic_shares", "diluted_shares")
PER_SHARE = ("eps_basic", "eps_diluted", "dividends_per_share")
MIN_FACTOR = 1.4  # smaller changes between versions are restatements, not splits
MAX_FACTOR = 100  # bigger jumps are scale errors (e.g. 1,000x combined with a split), not splits
MIN_PER_SHARE = 0.5  # per-share values below $0.50 are too rounded to use as evidence
MIN_EVIDENCE = 2  # a split must show in at least 2 periods (one odd restatement is not enough)
MATCH = 0.03  # the ratio must be within 3% of a simple fraction
# About 1,000x or 1,000,000x is a scale error (thousands tagged as units), not
# a split (bug I13); it is left to the gate.
SCALE_ERRORS = ((500, 2000), (500_000, 2_000_000))


@dataclass(frozen=True)
class Split:
    """One split: factor = new shares per old share (20 for 20-for-1; 1/10
    for a 1-for-10 reverse split). It became effective after `after` (the
    last report on the old basis) and by `by` (the first on the new basis)."""

    factor: Fraction
    after: date
    by: date

    def label(self) -> str:
        f = self.factor
        ratio = f"{f.numerator}-for-{f.denominator}"
        return f"{ratio} split between {self.after} and {self.by}"


def _split_factor(ratio: float) -> Fraction | None:
    """The simple fraction a ratio of two versions matches, if it looks like a split."""
    if ratio <= 0:
        return None
    big = max(ratio, 1 / ratio)
    if big < MIN_FACTOR or big > MAX_FACTOR or any(lo <= big <= hi for lo, hi in SCALE_ERRORS):
        return None
    f = Fraction(big).limit_denominator(4)
    if abs(float(f) - big) > MATCH * big:
        return None
    return f if ratio > 1 else 1 / f


def find_splits(annual: list[MetricValue], named: dict[Key, list[MetricValue]]) -> list[Split]:
    """Splits found in versions of share counts and per-share values, oldest first."""
    periods: dict[tuple, list[MetricValue]] = defaultdict(list)
    for v in [*annual, *(v for vs in named.values() for v in vs)]:
        if v.metric in SHARE_COUNTS or (v.metric in PER_SHARE and abs(v.value) >= MIN_PER_SHARE):
            periods[v.metric, v.start, v.end].append(v)
    evidence = []  # (factor, last old-basis filing, first new-basis filing, period)
    for (metric, *period), versions in periods.items():
        versions = sorted(versions, key=lambda v: (v.filed, v.accn))
        for old, new in zip(versions, versions[1:]):
            if not old.value or old.filed == new.filed:
                continue
            ratio = new.value / old.value
            f = _split_factor(ratio if metric in SHARE_COUNTS else 1 / ratio)
            if f is not None:
                evidence.append((f, old.filed, new.filed, tuple(period)))
    # One split = evidence with the same factor whose date windows overlap
    # (Nike split 2-for-1 twice, in 2012 and 2015: two separate splits).
    splits = []
    for f in {e[0] for e in evidence}:
        windows = sorted((e for e in evidence if e[0] == f), key=lambda e: e[2])
        group = [windows[0]]
        for e in windows[1:] + [None]:
            after, by = max(g[1] for g in group), min(g[2] for g in group)
            if e is not None and e[1] < by and after < e[2]:
                group.append(e)
                continue
            if after < by and len({g[3] for g in group}) >= MIN_EVIDENCE:
                splits.append(Split(f, after, by))
            if e is not None:
                group = [e]
    return sorted(splits, key=lambda s: s.by)


def _factor_since(filed: date, splits: list[Split]) -> tuple[Fraction, list[Split]]:
    """Combined factor of every split after a report filed on `filed`."""
    later = [s for s in splits if filed <= s.after]
    total = Fraction(1)
    for s in later:
        total *= s.factor
    return total, later


def _adjusted_value(metric: str, value: float, factor: Fraction) -> float:
    if metric in SHARE_COUNTS:
        return round(value * float(factor))
    return round(value / float(factor), 4)


def _how(metric: str, factor: Fraction, later: list[Split]) -> str:
    op = "x" if metric in SHARE_COUNTS else "/"
    return f"{op} {factor} ({'; '.join(s.label() for s in later)})"


def _adjust(values: list, splits: list[Split]) -> list:
    out = []
    for v in values:
        factor, later = _factor_since(v.filed, splits)
        if not (v.is_default and v.metric in (*SHARE_COUNTS, *PER_SHARE) and factor != 1):
            out.append(v)
            continue
        out.append(replace(v, is_default=False))
        value = _adjusted_value(v.metric, v.value, factor)
        out.append(replace(v, value=value, kind="adjusted", is_default=True,
                           source=f"{v.source} {_how(v.metric, factor, later)}",
                           inputs=corrected_inputs(v, value)))
    return out


def adjust_annual(values: list[MetricValue], splits: list[Split]) -> list[MetricValue]:
    """Add a split-adjusted version for every per-share or share-count default
    filed before a split, and make it the default (the original stays)."""
    return _adjust(values, splits)


def adjust_quarters(values: list[QuarterValue], splits: list[Split]) -> list[QuarterValue]:
    """The same for quarterly defaults."""
    return _adjust(values, splits)
