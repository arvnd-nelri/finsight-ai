"""Clean quarterly data from one company-facts file (task 2.4q).

Step 1, `quarterly_facts`: keep only entries that can build a quarterly value:
- totals: 3-month periods (from 10-Qs and from 10-Ks, which until about FY2020
  also report each quarter), and 6- and 9-month year-to-date periods from
  10-Qs that start on the first day of a fiscal year;
- balances: the quarter-end date on a 10-Q's own balance sheet (the other
  date there is the previous year-end, which the annual data already has);
- not dated after the filing.
Each kept value is labelled with its fiscal year and quarter (`fiscal_quarter`).

Step 2, `name_quarterly` + `build_quarters`: give the facts our metric names
(same dictionary and rules as the annual data), then one value per metric and
quarter: reported 3-month values as they are; otherwise year-to-date
subtraction (Q2 = 6 months - Q1, Q3 = 9 months - 6 months, Q4 = year -
9 months), labelled derived; never for per-share values or share counts.

Step 3, `mark_quarter_defaults` + `quarters_add_up`: mark the most trusted,
then latest filed version of each quarter as the default (D008, D019: a
quarter's own 10-Q comes before a 10-K's unaudited quarterly table),
then report every year where the default quarters do not add up to the
default full year. Nothing is changed, only reported.
"""

from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date, timedelta

from finsight.catalog import Metric
from finsight.catalog.wrong_tags import WrongTag
from finsight.ingestion.annual import (
    ANNUAL_FORMS,
    Fact,
    Input,
    MetricValue,
    fiscal_year,
    inputs_of,
    map_to_metrics,
    year_ends,
)
from finsight.ingestion.annual_checks import Problem

QUARTERLY_FORMS = frozenset({"10-Q", "10-Q/A"})

# Length in days of a quarter and of 6- and 9-month year-to-date periods.
# Wide enough for 13/14-week quarters (Apple's 14-week Q1: 98 days) and
# Costco's 12-12-12-16-week year (quarters of 84 and 112 days; year-to-date
# 168 and 252 days).
MONTHS_BY_DAYS = {3: range(80, 116), 6: range(160, 200), 9: range(245, 290)}


@dataclass(frozen=True)
class QuarterFact:
    """One value from a 10-Q or 10-K, labelled with its fiscal quarter."""

    tag: str
    unit: str
    start: date | None  # None for a balance
    end: date
    months: int  # 3, 6, or 9 for totals; 0 for a balance
    fiscal_year: int
    quarter: int  # 1-4: the quarter the period ends in
    value: int | float
    accn: str
    form: str
    filed: date


def _months(start: date, end: date) -> int | None:
    days = (end - start).days
    return next((m for m, r in MONTHS_BY_DAYS.items() if days in r), None)


def fiscal_quarter(end: date, ends: list[date]) -> tuple[int, int] | None:
    """(fiscal year, quarter 1-4) of a period ending on `end`, given the
    company's sorted fiscal year-end dates. Years after the last known
    year-end (the fiscal year in progress) are counted on from it."""
    later = [e for e in ends if e >= end - timedelta(days=7)]
    if later:
        year_end = later[0]
        before = [e for e in ends if e < year_end]
        year_start = before[-1] if before else year_end - timedelta(days=364)
        label = fiscal_year(year_end)
    elif ends:
        year_start, label = ends[-1], fiscal_year(ends[-1]) + 1
    else:
        return None
    quarter = round((end - year_start).days / 91.3)
    return (label, quarter) if 1 <= quarter <= 4 else None


def quarterly_facts(facts: dict, wanted: dict[str, tuple[str, str]]) -> list[QuarterFact]:
    """Entries that are quarters, year-to-date totals, or quarter-end balances."""
    gaap = facts.get("facts", {}).get("us-gaap", {})
    ends = sorted(year_ends(facts))
    year_starts = {e + timedelta(days=1) for e in ends}
    own_quarter = _own_quarter_ends(gaap)
    kept: list[QuarterFact] = []
    for tag, (unit, period_type) in wanted.items():
        for e in gaap.get(tag, {}).get("units", {}).get(unit, []):
            form = e.get("form")
            if form not in QUARTERLY_FORMS and form not in ANNUAL_FORMS:
                continue
            end, filed = date.fromisoformat(e["end"]), date.fromisoformat(e["filed"])
            if end > filed:
                continue
            if period_type == "duration":
                if "start" not in e:
                    continue
                start = date.fromisoformat(e["start"])
                months = _months(start, end)
                if months is None or (months > 3 and (form not in QUARTERLY_FORMS
                                                      or start not in year_starts)):
                    continue
            else:
                start, months = None, 0
                if "start" in e or form not in QUARTERLY_FORMS or own_quarter.get(e["accn"]) != end:
                    continue
            label = fiscal_quarter(end, ends)
            if label is None:
                continue
            kept.append(QuarterFact(tag, unit, start, end, months, *label, e["val"],
                                    e["accn"], form, filed))
    return kept


def _own_quarter_ends(gaap: dict) -> dict[str, date]:
    """Accession number of each 10-Q -> the quarter-end it reports on: the latest
    end of a 3-month period in it that had ended when it was filed."""
    own: dict[str, date] = {}
    for tag in gaap.values():
        for entries in tag["units"].values():
            for e in entries:
                if e.get("form") in QUARTERLY_FORMS and "start" in e:
                    start, end = date.fromisoformat(e["start"]), date.fromisoformat(e["end"])
                    if _months(start, end) == 3 and end <= date.fromisoformat(e["filed"]):
                        own[e["accn"]] = max(end, own.get(e["accn"], end))
    return own


# --- Step 2: one value per metric and quarter ------------------------------------


@dataclass(frozen=True)
class QuarterValue:
    """One of our metrics for one fiscal quarter (3 months, or a quarter-end balance)."""

    metric: str
    fiscal_year: int
    quarter: int
    end: date
    value: int | float
    kind: str  # "reported", "derived", or "sign-corrected"
    source: str  # the SEC tag or formula, or how it was derived ("9 months - 6 months")
    accns: tuple[str, ...]  # every filing the value comes from
    filed: date  # the latest of those filings
    is_default: bool = False
    # How far the version is trusted when the default is chosen (D019):
    # 3 = 10-Q, or a 10-K table correction confirmed by another filing;
    # 2 = other 10-K table value (fallback); 1 = derived; 0 = 10-K table value
    # with evidence of a filer error. Highest wins, then the latest filed.
    trust: int = 2
    note: str = ""  # why this trust level (empty for plain 10-Q values)
    inputs: tuple[Input, ...] = ()  # the filed numbers it is made of (D024)
    rejected: bool = False  # proven wrong (D023) or its formula contradicted (D026): never used


Key = tuple[str, int, int, int]  # (metric, fiscal year, quarter, months)


def name_quarterly(facts: list[QuarterFact], catalog: dict[str, Metric],
                   wrong: list[WrongTag] = ()) -> dict[Key, list[MetricValue]]:
    """Give quarterly facts our metric names, exactly like the annual data:
    first catalog tag found, else a formula using the same filing.
    Returns every version, grouped by (metric, fiscal year, quarter, months)."""
    label = {(f.start, f.end): (f.fiscal_year, f.quarter, f.months) for f in facts}
    plain = [Fact(f.tag, f.unit, f.start, f.end, f.value, f.accn, f.form, f.filed) for f in facts]
    named: dict[Key, list[MetricValue]] = defaultdict(list)
    for v in map_to_metrics(plain, catalog, wrong):
        named[(v.metric, *label[v.start, v.end])].append(v)
    return named


def _latest(versions: list[MetricValue]) -> MetricValue:
    return max(versions, key=lambda v: (v.filed, v.accn, v.end))


MIN_AMOUNT = 10_000_000  # smaller equal values are often coincidence (rounding, zeros)


def build_quarters(named: dict[Key, list[MetricValue]], catalog: dict[str, Metric],
                   annual: list[MetricValue],
                   trust_overrides: dict[int, tuple[int, str]] | None = None) -> list[QuarterValue]:
    """Every version of every quarter, each with a trust level (D019).

    - Reported 3-month values: every version is kept. 10-Q values (trust 3)
      come before a 10-K's unaudited quarterly table (trust 2), unless the
      table's value is a correction confirmed by another filing (trust 3,
      and newer, so it wins). A table value with evidence of a filer error
      (`_table_problem`) gets trust 0 and is used only if nothing else exists.
    - Derived values (trust 1) where no trusted reported value exists, for
      metrics that can be subtracted: quarter = year-to-date minus the
      year-to-date before it (Q2 = 6 months - Q1, Q3 = 9 - 6 months, Q4 =
      full year - 9 months), from the same era (`_same_era`, bug I1).
    - Per-share values and share counts are never subtracted.
    - Balances: Q1-Q3 from the 10-Q; Q4 is the fiscal year-end balance.
    - Versions proven wrong (`rejected`, D023) get trust 0 and are never an
      input of a subtraction.
    - `trust_overrides` (id of a version -> (trust, note)) come from earlier
      reviews, e.g. share counts in the wrong scale (D020); they are kept.
    """
    year = {(v.metric, v.fiscal_year): v for v in annual if v.is_default}
    years: dict[tuple[str, int], list[MetricValue]] = defaultdict(list)
    for v in annual:
        if not v.rejected:
            years[v.metric, v.fiscal_year].append(v)
    out: list[QuarterValue] = []
    trust: dict[int, tuple[int, str]] = dict(trust_overrides or {})  # id(version) -> (trust, note)
    trust.update({id(v): (0, "") for vs in named.values() for v in vs if v.rejected})

    def row(v: MetricValue, fy: int, q: int) -> QuarterValue:
        level, note = trust.get(id(v), (3 if v.form in QUARTERLY_FORMS else 2, ""))
        kind = v.kind if v.kind == "sign-corrected" else "reported"
        return QuarterValue(v.metric, fy, q, v.end, v.value, kind, v.source, (v.accn,),
                            v.filed, trust=level, note="; ".join(n for n in (note, v.note) if n),
                            inputs=inputs_of(v), rejected=v.rejected)

    def ytd(metric: str, fy: int, q: int) -> list[MetricValue]:
        """Every version of the year-to-date total through quarter q (Q4: the
        full year). Q1 comes from 10-Qs only: 10-K tables are checked, not used
        as inputs."""
        if q == 4:
            return years.get((metric, fy), [])
        versions = [v for v in named.get((metric, fy, q, 3 * q), []) if not v.rejected]
        return [v for v in versions if v.form in QUARTERLY_FORMS] if q == 1 else versions

    def same_era_quarter(metric: str, fy: int, q: int) -> float | None:
        """Year-to-date subtraction from the same era: an independent figure for the quarter."""
        if q == 1 or not catalog[metric].subtractable:
            return None
        pair = _same_era(ytd(metric, fy, q), ytd(metric, fy, q - 1))
        return pair[0].value - pair[1].value if pair else None

    for (metric, fy, q, months), versions in named.items():
        if months != 3:
            continue
        tenq = [v for v in versions if v.form in QUARTERLY_FORMS and trust.get(id(v), (3,))[0] > 0
                and v.kind != "rescaled"]
        best_tenq = max(tenq, key=_order) if tenq else None
        for v in versions:
            if v.form in QUARTERLY_FORMS or id(v) in trust:
                continue
            problem = _table_problem(v, metric, fy, q, named, years, tenq,
                                     same_era_quarter(metric, fy, q))
            confirmed = [o.accn for o in versions if o.accn != v.accn and o.value == v.value
                         and not o.rejected]
            if problem:
                trust[id(v)] = (0, f"10-K table value not used: {problem}")
            elif confirmed and (best_tenq is None or v.value != best_tenq.value):
                trust[id(v)] = (3, f"10-K table correction confirmed by {confirmed[0]}")
            else:
                trust[id(v)] = (2, "10-K table value" + ("; the 10-Q is preferred" if tenq else ""))

    for (metric, fy, q, months), versions in named.items():
        if months in (0, 3):
            out.extend(row(v, fy, q) for v in versions)
    for (metric, fy), v in year.items():
        if catalog[metric].period_type == "instant":
            out.append(row(v, fy, 4))

    memo: dict[tuple[str, int, int], QuarterValue | None] = {}

    def quarter(metric: str, fy: int, q: int) -> QuarterValue | None:
        """Default value of one quarter: the most trusted reported version
        (trust 2 or more), else derived, else none. A value with evidence of
        a filer error (trust 0) is never used, not even as a last resort."""
        key = (metric, fy, q)
        if key not in memo:
            memo[key] = None
            versions = [row(v, fy, q) for v in named.get((metric, fy, q, 3), [])]
            best = max(versions, key=_rank, default=None)
            if best is not None and best.trust >= 2:
                memo[key] = best
            elif q > 1 and catalog[metric].subtractable:
                memo[key] = _derive(metric, fy, q)
        return memo[key]

    def _derive(metric: str, fy: int, q: int) -> QuarterValue | None:
        totals = ytd(metric, fy, q)
        if not totals:
            return None
        pair = _same_era(totals, ytd(metric, fy, q - 1))
        if pair is not None:
            total, before = pair
            parts, how = [before], f"{_span(q)} - {_span(q - 1)}"
            value = total.value - before.value
        else:  # no earlier total: add up the earlier quarters instead
            total = max(totals, key=_order) if q < 4 else year[metric, fy]
            earlier = [quarter(metric, fy, k) for k in range(1, q)]
            if None in earlier:
                return None
            parts = earlier
            how = f"{_span(q)} - (" + " + ".join(f"Q{k}" for k in range(1, q)) + ")"
            value = total.value - sum(p.value for p in earlier)
        accns = tuple(dict.fromkeys([total.accn, *(a for p in parts for a in _accns(p))]))
        filed = max([total.filed] + [p.filed for p in parts])
        inputs = inputs_of(total) + tuple(replace(i, sign=-i.sign) for p in parts for i in inputs_of(p))
        return QuarterValue(metric, fy, q, total.end, value, "derived", how, accns, filed, trust=1,
                            inputs=inputs)

    for metric, fy in sorted({(m, fy) for (m, fy, _, _) in named} | set(year)):
        if catalog[metric].period_type != "duration":
            continue
        for q in (1, 2, 3, 4):
            v = quarter(metric, fy, q)
            if v is not None and v.kind == "derived":
                out.append(v)
    return out


def _table_problem(v: MetricValue, metric: str, fy: int, q: int, named: dict[Key, list[MetricValue]],
                   years: dict[tuple[str, int], list[MetricValue]], tenq: list[MetricValue],
                   expected: float | None) -> str | None:
    """Evidence that a 10-K quarterly-table value is a filer error: it equals
    the number of another period (the same quarter a year earlier or later,
    another quarter in the same filing, or the full year) AND it disagrees
    with an independent figure for its own period (the 10-Q, or the same-era
    year-to-date subtraction). Equal to the full year is fine when the other
    quarters really are about zero (e.g. a one-off item booked in Q4).

    Seen in: Amazon's FY2012 10-K (2011 and 2012 columns swapped), AT&T's
    FY2019 10-K (2018 values under 2017 dates), Oracle (full-year revenue
    tagged as Q4)."""
    if abs(v.value) < MIN_AMOUNT or any(t.value == v.value for t in tenq):
        return None
    copies = [f"FY{y} Q{q}" for y in (fy - 1, fy + 1)
              if any(o.value == v.value for o in named.get((metric, y, q, 3), []))]
    copies += [f"FY{fy} Q{k}" for k in (1, 2, 3, 4) if k != q
               and any(o.value == v.value and o.accn == v.accn for o in named.get((metric, fy, k, 3), []))]
    if any(a.value == v.value for a in years.get((metric, fy), [])):
        copies.append(f"the FY{fy} full year")
    if not copies:
        return None
    if expected is not None:
        if abs(v.value - expected) <= max(ADD_UP_TOLERANCE * abs(v.value), ROUNDING):
            return None
        against = f"year-to-date subtraction gives {expected:,}"
    elif tenq:
        against = f"the 10-Q says {max(tenq, key=_order).value:,}"
    else:
        others = [o.value for k in (1, 2, 3, 4) if k != q for o in named.get((metric, fy, k, 3), [])]
        if not (copies[-1].endswith("full year")
                and any(abs(o) > ADD_UP_TOLERANCE * abs(v.value) for o in others)):
            return None  # no independent figure for this quarter: not enough evidence
        against = "the other quarters are not zero"
    return f"equals {', '.join(copies)}; {against}"


def _order(v: MetricValue) -> tuple:
    return (v.filed, v.accn, v.end)


def _first_appearance(v: MetricValue, versions: list[MetricValue]):
    """Filing date from which this value has been on file without a break:
    walk back from `v` through older versions while they give the same value."""
    first = v.filed
    for o in sorted(versions, key=_order, reverse=True):
        if o.filed > v.filed:
            continue
        if o.value != v.value:
            break
        first = o.filed
    return first


def _same_era(longer: list[MetricValue], shorter: list[MetricValue]
              ) -> tuple[MetricValue, MetricValue] | None:
    """Pick two year-to-date totals from the same era (bug I1).

    Take the latest shorter total (e.g. 9 months), then the first longer total
    (e.g. the full year) filed on or after that value first appeared: both
    then reflect the same restatements. Subtracting the latest of each
    instead can mix an old 9-month figure with a year restated years later
    (IBM FY2019 Q4 cost of revenue: -3.8B). The shorter total is dated by its
    first appearance, not its latest copy (bug I20): later 10-Qs repeat it
    unchanged, e.g. IBM's Oct 2021 10-Q repeated the 2020 9 months from
    before the Kyndryl spin-off, and the next year on file (Feb 2022) was
    restated without Kyndryl (Q4 2020 cost of revenue -3.9B instead of
    9.8B). Among those longer totals, one with the same tag as the shorter
    total comes first (same definition: Apple's first FY2017 10-K tagged
    depreciation differently from its 10-Qs). If two longer totals are exact
    opposites, one is a sign typo (Walmart's first FY2011 10-K: income tax
    -7,579M, later +7,579M); the one with the shorter total's sign is used,
    so the subtraction never mixes a typo with its correction (Oracle's
    FY2010 filings give interest expense negative throughout).
    If no longer total was filed after it, take the latest longer total and
    the latest shorter one filed by then."""
    if not longer or not shorter:
        return None
    short = max(shorter, key=_order)
    longer = [v for v in longer if not (v.value and any(o.value == -v.value for o in longer)
                                        and (v.value > 0) != (short.value > 0))]
    later = [v for v in longer if v.filed >= _first_appearance(short, shorter)]
    if later:
        same_tag = [v for v in later if v.source == short.source]
        return min(same_tag or later, key=_order), short
    long = max(longer, key=_order)
    earlier = [v for v in shorter if v.filed <= long.filed]
    return (long, max(earlier, key=_order)) if earlier else None


def _accns(v: MetricValue | QuarterValue) -> tuple[str, ...]:
    return v.accns if isinstance(v, QuarterValue) else (v.accn,)


def _span(q: int) -> str:
    return {1: "3 months", 2: "6 months", 3: "9 months", 4: "year"}[q]


# --- Step 3: defaults and the "quarters add up to the year" check -----------------

# Quarters may differ from the year by rounding; a gap beyond 1%, and beyond
# what rounding to the nearest $1 million can cause (4 quarters + the year,
# up to $0.5 million each), is reported.
ADD_UP_TOLERANCE = 0.01
ROUNDING = 2_500_000


def mark_quarter_defaults(values: list[QuarterValue]) -> list[QuarterValue]:
    """Mark, for each metric and fiscal quarter, the most trusted version as the
    default, and among equally trusted ones the most recently filed (D008,
    D019). Ties: filing numbers, then period end, so the result never depends
    on input order. Every version is kept. A version with trust 0 is never
    the default: if a quarter has nothing else, it has no default and the
    validation gate reports it as unresolved."""
    latest: dict[tuple[str, int, int], QuarterValue] = {}
    for v in values:
        if v.trust == 0:  # evidence of a filer error: never the default
            continue
        key = (v.metric, v.fiscal_year, v.quarter)
        if key not in latest or _rank(v) > _rank(latest[key]):
            latest[key] = v
    chosen = {id(v) for v in latest.values()}
    return [replace(v, is_default=id(v) in chosen) for v in values]


def _rank(v: QuarterValue) -> tuple:
    return (v.trust, v.filed, v.accns, v.end)


def quarters_add_up(quarters: list[QuarterValue], annual: list[MetricValue],
                    catalog: dict[str, Metric]) -> list[Problem]:
    """Warn where default Q1 + Q2 + Q3 + Q4 differs from the default full year
    by more than 1% (and more than rounding can explain). Only for period totals that can be added up (not
    balances, per-share values, or share counts) and only where all four
    quarters and the year exist. A gap usually means the quarters and the year
    come from different reports and one of them was restated later."""
    year = {(v.metric, v.fiscal_year): v for v in annual if v.is_default}
    by_year: dict[tuple[str, int], dict[int, QuarterValue]] = defaultdict(dict)
    for v in quarters:
        if v.is_default:
            by_year[v.metric, v.fiscal_year][v.quarter] = v
    problems = []
    for (metric, fy), qs in sorted(by_year.items()):
        m = catalog[metric]
        total = year.get((metric, fy))
        if m.period_type != "duration" or not m.subtractable or total is None or len(qs) < 4:
            continue
        added = sum(qs[q].value for q in (1, 2, 3, 4))
        size = max(abs(total.value), sum(abs(qs[q].value) for q in (1, 2, 3, 4)))
        if abs(added - total.value) <= max(ADD_UP_TOLERANCE * size, ROUNDING):
            continue
        parts = " + ".join(f"Q{q} {qs[q].value:,}" + ("*" if qs[q].kind == "derived" else "")
                           for q in (1, 2, 3, 4))
        problems.append(Problem(
            "warning", "quarters do not add up", metric, fy,
            f"{parts} = {added:,}, but the year is {total.value:,} "
            f"(off by {added - total.value:,}; * = derived)"))
    return problems
