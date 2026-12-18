"""Clean annual (10-K) data from one company-facts file (task 2.4).

Step 1, `annual_facts`: keep only entries that can be a yearly value:
- from an annual report (`10-K` or `10-K/A`),
- for a tag the metric catalog uses, in that metric's unit,
- a full-year total (350-380 days) or a balance on a fiscal year-end date,
- not dated after the filing (10-Ks also contain forecasts of future years),
- for balances: only the filing's own year-end and the one before it, i.e.
  the two dates on its balance sheet. Older balances repeated in side tables
  (equity statement, start of the cash-flow statement) are tagged less
  completely, e.g. Walmart's equity there includes minority owners.

Step 2, `map_to_metrics`: give each value our metric name. For every metric,
period, and filing: the first catalog tag found (priority order) gives a
"reported" value; if none is found, the first formula whose parts are all in
that same filing gives a "derived" value. A tag smaller than one of its own
parts in the same filing is not the total and is passed over (`PART_TAGS`).

Step 3, `mark_defaults`: each value carries its fiscal-year label; for each
metric and fiscal year, the value from the most recently filed report is the
default (D008). Every other version is kept.

A later step reports problems.
"""

from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date, timedelta

from finsight.catalog import Metric, formula_terms
from finsight.catalog.coverage import ANNUAL_DAYS
from finsight.catalog.wrong_tags import WrongTag

ANNUAL_FORMS = frozenset({"10-K", "10-K/A"})

# A total can never be smaller than one of its parts (bugs I3, I14; D021).
# Broader tag -> tags the US-GAAP taxonomy defines as a part of it. If one
# filing gives the broader tag a smaller value than a part for the same
# period, the broader tag is not the total there: as a metric tag, the next
# catalog tag is tried; as a formula input, the next formula.
# - J&J uses ResearchAndDevelopmentExpense for a small separate line
#   (FY2023: 483M) and reports its R&D total (15,085M) under the "excluding
#   acquired in-process cost" tag.
# - Nike's 2015-2017 filings put its accumulated other comprehensive income
#   (FY2014: 85M) under the "equity including minority owners" tag, which
#   should be at least its owners' equity (10,824M). Minority owners' equity
#   can be slightly negative; the next total_liabilities formula subtracts
#   MinorityInterest itself, so the result is the same when it is tagged.
PART_TAGS: dict[str, tuple[str, ...]] = {
    "ResearchAndDevelopmentExpense": ("ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost",),
    "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest": ("StockholdersEquity",),
    "Revenues": ("RevenueFromContractWithCustomerExcludingAssessedTax",),
}
# Total revenues can be a little smaller than contract revenue (hedging
# losses, regulated utilities), so only a far too small one is passed over
# (D025). CY2025 filings of 569 companies with both tags: total larger or
# equal in 529; smaller but at least half in 17 (Consolidated Edison 16,918M
# vs 17,049M); less than half in 23 (BNSF 105M vs 23,421M: a side item).
MIN_SHARE_OF_PART = {"Revenues": 0.5}  # every other tag: 1


@dataclass(frozen=True)
class Fact:
    """One value from an annual report, exactly as the SEC gave it."""

    tag: str
    unit: str
    start: date | None  # None for a balance (a snapshot on `end`)
    end: date
    value: int | float
    accn: str  # accession number: which filing it came from
    form: str
    filed: date


@dataclass(frozen=True)
class Input:
    """One filed number a value is made of (D024). A value is always the sum of
    sign x amount over its inputs, so every calculation can be redone."""

    accn: str
    tag: str
    start: date | None
    end: date
    sign: int  # 1 = added, -1 = subtracted
    amount: int | float  # as used: after a sign, scale or stock-split correction
    as_filed: int | float  # exactly as in the SEC file


@dataclass(frozen=True)
class MetricValue:
    """One value of one of our metrics, for one period, from one filing."""

    metric: str  # our name, e.g. "revenue"
    start: date | None
    end: date
    value: int | float
    accn: str
    form: str
    filed: date
    kind: str  # "reported" (an SEC tag), "derived" (a catalog formula), or a corrected copy
    source: str  # the SEC tag, or the formula that was used
    fiscal_year: int
    is_default: bool = False  # set by mark_defaults()
    note: str = ""  # why a higher-priority tag was passed over (bug I3), or why rejected
    rejected: bool = False  # proven wrong: kept, but never used (D023)
    inputs: tuple[Input, ...] = ()  # the filed numbers it is made of; see inputs_of()


def inputs_of(v) -> tuple[Input, ...]:
    """The filed numbers behind a value; one filed as it is has itself as input."""
    return v.inputs or (Input(v.accn, v.source, v.start, v.end, 1, v.value, v.value),)


def corrected_inputs(v, amount: int | float) -> tuple[Input, ...]:
    """Inputs of a corrected copy of `v`: the same filed number, used as `amount`."""
    (only,) = inputs_of(v)
    return (replace(only, amount=amount),)


def wanted_tags(catalog: dict[str, Metric]) -> dict[str, tuple[str, str]]:
    """Every us-gaap tag the catalog uses (in tags or formulas) -> (unit, period_type)."""
    wanted: dict[str, tuple[str, str]] = {}
    for m in catalog.values():
        terms = [t for f in m.formulas for _, t in formula_terms(f) if t not in catalog]
        for tag in (*m.tags, *terms):
            kind = (m.unit, m.period_type)
            if wanted.setdefault(tag, kind) != kind:
                raise ValueError(f"tag {tag} is used as both {wanted[tag]} and {kind}")
    return wanted


def _is_full_year(start: date, end: date) -> bool:
    return (end - start).days in ANNUAL_DAYS


def fiscal_year(end: date) -> int:
    """Fiscal-year label for a year ending on `end`: the calendar year it ends in,
    except years ending in the first week of January (52/53-week years that
    overran December 31), which belong to the year before.

    Checked on 15 companies: Microsoft FY2025 ends 2025-06-30; Walmart and
    NVIDIA name a year ending in late January after that January
    (Walmart fiscal 2026 ends 2026-01-31); J&J's fiscal 2009 ended 2010-01-03.
    The SEC's own `fy` field is not used: it is wrong in some filings
    (Walmart's 10-K for the year ending 2010-01-31 says fy 2009).
    """
    return end.year - 1 if end.month == 1 and end.day <= 7 else end.year


def year_ends(facts: dict) -> set[date]:
    """The company's fiscal year-end dates.

    Each annual report's own year is its latest full-year period that ended
    before the report was filed. Earlier year-ends are found by stepping
    back: the day before a fiscal year starts is the previous year-end. This
    ignores forecasts of future years and side periods that do not match the
    company's fiscal year (e.g. calendar-year figures in Walmart's 10-K).

    Two dates can mean one fiscal year: Deere dated FY2015 as 2015-10-31 in
    its 2015-16 reports and 2015-11-01 (the exact 52/53-week end) from 2017.
    Both get the same `fiscal_year` label, so defaults treat them as one year.
    A wrong start date in a filing can add a stray date one day off a real
    year-end (IBM, Oracle); no values end on those dates.
    """
    periods, own_year = _full_years(facts)
    ends: set[date] = set()
    todo = set(own_year.values())
    while todo:
        end = todo.pop()
        if end not in ends:
            ends.add(end)
            todo |= {start - timedelta(days=1) for start in periods.get(end, ())}
    return ends


def _full_years(facts: dict) -> tuple[dict[date, set[date]], dict[str, date]]:
    """Full-year periods in annual reports, ended by the filing date:
    (end -> starts, accession number -> the report's own year-end)."""
    periods: dict[date, set[date]] = defaultdict(set)
    own_year: dict[str, date] = {}
    for tag in facts.get("facts", {}).get("us-gaap", {}).values():
        for entries in tag["units"].values():
            for e in entries:
                if e.get("form") not in ANNUAL_FORMS or "start" not in e:
                    continue
                start, end = date.fromisoformat(e["start"]), date.fromisoformat(e["end"])
                if _is_full_year(start, end) and end <= date.fromisoformat(e["filed"]):
                    periods[end].add(start)
                    own_year[e["accn"]] = max(end, own_year.get(e["accn"], end))
    return periods, own_year


def balance_sheet_dates(facts: dict) -> dict[str, set[date]]:
    """Accession number -> the dates on that annual report's balance sheet: its
    own year-end and the previous fiscal year-end. The previous year can have
    two dates (Deere FY2016: 2016-10-31 in its own 10-K, 2016-10-30 in the FY2017
    10-K's comparison column); both count (task 2.6)."""
    _, own_year = _full_years(facts)
    ends = sorted(year_ends(facts))
    dates: dict[str, set[date]] = {}
    for accn, own in own_year.items():
        earlier = [e for e in ends if e < own and fiscal_year(e) < fiscal_year(own)]
        previous = {e for e in earlier if fiscal_year(e) == fiscal_year(earlier[-1])} if earlier else set()
        dates[accn] = {own} | previous
    return dates


def annual_facts(facts: dict, wanted: dict[str, tuple[str, str]]) -> list[Fact]:
    """Entries from annual reports that are full-year totals or year-end balances."""
    gaap = facts.get("facts", {}).get("us-gaap", {})
    ends = year_ends(facts)
    sheet = balance_sheet_dates(facts)
    kept: list[Fact] = []
    for tag, (unit, period_type) in wanted.items():
        for e in gaap.get(tag, {}).get("units", {}).get(unit, []):
            if e.get("form") not in ANNUAL_FORMS:
                continue
            end = date.fromisoformat(e["end"])
            start = date.fromisoformat(e["start"]) if "start" in e else None
            if end not in ends or end > date.fromisoformat(e["filed"]):
                continue
            if period_type == "duration":
                if start is None or not _is_full_year(start, end):
                    continue
            elif start is not None or end not in sheet.get(e["accn"], ()):
                continue
            kept.append(Fact(tag, unit, start, end, e["val"], e["accn"], e["form"],
                             date.fromisoformat(e["filed"])))
    return kept


def map_to_metrics(facts: list[Fact], catalog: dict[str, Metric],
                   wrong: list[WrongTag] = ()) -> list[MetricValue]:
    """One value per metric, period, and filing, under our metric names.

    Values are never mixed across filings: a formula uses only numbers from
    the filing it is computed for. `wrong`: the company's entries in
    wrong_tags.toml (D029). A listed tag is passed over in its filings; if
    no other tag or formula gives the metric there, its value is kept marked
    rejected (never used), with the reason.
    """
    # (tag, accession number, start, end) -> fact. If a filing repeats a tag
    # for the same period, the first is used; a later step reports conflicts.
    lookup: dict[tuple, Fact] = {}
    for f in facts:
        lookup.setdefault((f.tag, f.accn, f.start, f.end), f)
    filings = {f.accn: (f.form, f.filed) for f in facts}
    periods = sorted({(f.accn, f.start, f.end) for f in facts},
                     key=lambda p: (p[2], p[1] or p[2], p[0]))

    memo: dict[tuple, MetricValue | None] = {}

    def resolve(name: str, accn: str, start: date | None, end: date) -> MetricValue | None:
        key = (name, accn, start, end)
        if key in memo:
            return memo[key]
        m = catalog[name]
        form, filed = filings[accn]
        result = None
        passed_over: list[str] = []

        def usable(tag: str) -> Fact | None:
            """The filing's fact for this tag, unless it is smaller than one of its
            own parts there (then it is not the total; the reason is recorded)."""
            fact = lookup.get((tag, accn, start, end))
            if fact is None:
                return None
            share = MIN_SHARE_OF_PART.get(tag, 1)
            part = next((p for t in PART_TAGS.get(tag, ())
                         if (p := lookup.get((t, accn, start, end))) and fact.value < share * p.value), None)
            if part is not None:
                passed_over.append(f"{tag} = {fact.value:,} is smaller than its part {part.tag} = "
                                   f"{part.value:,} in the same filing, so it is not the total")
                return None
            return fact

        listed: Fact | None = None  # the first fact under a tag listed as wrong here
        for tag in m.tags:
            if fact := usable(tag):
                if entry := next((w for w in wrong if w.applies(name, tag, accn, start, end)), None):
                    passed_over.append(f"{tag} = {fact.value:,} is listed in wrong_tags.toml for this "
                                       f"filing: {entry.reason}")
                    listed = listed or fact
                    continue
                result = MetricValue(name, start, end, fact.value, accn, form, filed,
                                     "reported", tag, fiscal_year(end), note="; ".join(passed_over))
                break
        else:
            for formula in m.formulas:
                total: int | float = 0
                inputs: list[Input] = []
                for sign, term in formula_terms(formula):
                    part = resolve(term, accn, start, end) if term in catalog else usable(term)
                    if part is None or getattr(part, "rejected", False):
                        break
                    total += sign * part.value
                    inputs += ([replace(i, sign=sign * i.sign) for i in inputs_of(part)]
                               if isinstance(part, MetricValue) else
                               [Input(accn, part.tag, start, end, sign, part.value, part.value)])
                else:
                    result = MetricValue(name, start, end, total, accn, form, filed,
                                         "derived", formula, fiscal_year(end),
                                         note="; ".join(passed_over), inputs=tuple(inputs))
                    break
        if result is None and listed is not None:
            result = MetricValue(name, start, end, listed.value, accn, form, filed, "reported",
                                 listed.tag, fiscal_year(end), note="; ".join(passed_over), rejected=True)
        memo[key] = result
        return result

    values = []
    for name, m in catalog.items():
        for accn, start, end in periods:
            if (start is None) == (m.period_type == "instant"):
                if v := resolve(name, accn, start, end):
                    values.append(v)
    return values


def mark_defaults(values: list[MetricValue]) -> list[MetricValue]:
    """Mark, for each metric and fiscal year, the most recently filed version as
    the default (D008), except versions proven wrong (`rejected`, D023):
    those are never used. Every version is kept; ties on the filing date are
    broken by accession number, then period end, so the result never depends
    on input order."""
    latest: dict[tuple[str, int], MetricValue] = {}
    for v in values:
        if v.rejected:
            continue
        key = (v.metric, v.fiscal_year)
        rank = (v.filed, v.accn, v.end)
        if key not in latest or rank > (latest[key].filed, latest[key].accn, latest[key].end):
            latest[key] = v
    chosen = {id(v) for v in latest.values()}
    return [replace(v, is_default=id(v) in chosen) for v in values]
