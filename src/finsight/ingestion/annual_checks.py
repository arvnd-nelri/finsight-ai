"""Problem report for cleaned annual data (task 2.4, step 4).

Rule: report, don't silently fix. Each check returns `Problem`s; nothing is
changed. Levels:
- "warning": a number may be wrong or missing; look at it before trusting it.
- "info": worth knowing (e.g. a restatement), but the data is fine.
"""

from collections import defaultdict
from dataclasses import dataclass

from finsight.catalog import Metric
from finsight.ingestion.annual import ANNUAL_FORMS, Fact, MetricValue, fiscal_year

# A tag that is only one part of a metric -> tag prefixes of the other parts.
# If the other parts exist too, the metric is understated.
PARTIAL_TAGS: dict[str, tuple[str, ...]] = {
    "InventoryFinishedGoodsNetOfReserves": ("InventoryRawMaterials", "InventoryWorkInProcess"),
}


@dataclass(frozen=True)
class Problem:
    level: str  # "warning" or "info"
    check: str  # short name of the check, e.g. "conflict"
    subject: str  # our metric name or an SEC tag
    fiscal_year: int | None
    detail: str


def _money(value: int | float) -> str:
    return f"{value:,}"


def conflicts(facts: list[Fact]) -> list[Problem]:
    """One filing gives two different values for the same tag and period."""
    seen: dict[tuple, set] = defaultdict(set)
    for f in facts:
        seen[(f.tag, f.accn, f.start, f.end)].add(f.value)
    return [
        Problem("warning", "conflict", tag, fiscal_year(end),
                f"filing {accn} reports {', '.join(map(_money, sorted(vals)))}")
        for (tag, accn, start, end), vals in seen.items() if len(vals) > 1
    ]


def several_start_dates(facts: list[Fact]) -> list[Problem]:
    """One filing gives the same tag two different full years ending on one date."""
    starts: dict[tuple, set] = defaultdict(set)
    for f in facts:
        if f.start is not None:
            starts[(f.tag, f.accn, f.end)].add(f.start)
    return [
        Problem("info", "several start dates", tag, fiscal_year(end),
                f"filing {accn}: starts {', '.join(map(str, sorted(s)))} for end {end}")
        for (tag, accn, end), s in starts.items() if len(s) > 1
    ]


def tag_disagreements(facts: list[Fact], catalog: dict[str, Metric]) -> list[Problem]:
    """Two of a metric's tags in the same filing and period have different values.
    The first tag in priority order is used; the other is reported here."""
    value = {(f.tag, f.accn, f.start, f.end): f.value for f in facts}
    periods = {(f.accn, f.start, f.end) for f in facts}
    problems = []
    for name, m in catalog.items():
        for accn, start, end in periods:
            found = [(t, value[t, accn, start, end]) for t in m.tags if (t, accn, start, end) in value]
            if len({v for _, v in found}) > 1:
                used, *others = found
                problems.append(Problem(
                    "info", "tags disagree", name, fiscal_year(end),
                    f"filing {accn}: used {used[0]} = {_money(used[1])}; also "
                    + "; ".join(f"{t} = {_money(v)}" for t, v in others)))
    return problems


def missing_years(values: list[MetricValue], catalog: dict[str, Metric]) -> list[Problem]:
    """A metric never found, missing for some years inside its own range, or no
    longer found in recent years. Never found and gaps are warnings unless the
    metric may legitimately be absent (then info). "Stopped" is always a
    warning: an empty recent year must not be read as zero (Microsoft's
    acquisitions end in FY2011 because later 10-Ks use a custom tag, yet it
    bought Activision in FY2024)."""
    years: dict[str, set[int]] = defaultdict(set)
    for v in values:
        if not v.rejected:  # a rejected version (D023, D026) is never used: not a value
            years[v.metric].add(v.fiscal_year)
    latest = max((v.fiscal_year for v in values), default=None)
    problems = []
    for name, m in catalog.items():
        level = "info" if m.may_be_absent else "warning"
        if not years[name]:
            problems.append(Problem(level, "never found", name, None, "no value in any year"))
            continue
        gaps = sorted(set(range(min(years[name]), max(years[name]) + 1)) - years[name])
        if gaps:
            problems.append(Problem(level, "missing years", name, None,
                                    "no value for FY" + ", FY".join(map(str, gaps))))
        last = max(years[name])
        if latest is not None and last < latest:
            problems.append(Problem("warning", "stopped", name, None,
                                    f"last value FY{last}; none for FY{last + 1}-FY{latest} "
                                    "(not reported under a standard tag; not the same as zero)"))
    return problems


def restatements(values: list[MetricValue]) -> list[Problem]:
    """A later report changed a value: the default differs from an earlier version.
    A version proven wrong (D023) is an error, not a restatement."""
    versions: dict[tuple[str, int], list[MetricValue]] = defaultdict(list)
    for v in values:
        if not v.rejected:
            versions[v.metric, v.fiscal_year].append(v)
    problems = []
    for (name, year), vs in versions.items():
        if len({v.value for v in vs}) > 1:
            vs.sort(key=lambda v: v.filed)
            history = " -> ".join(f"{_money(v.value)} (filed {v.filed})" for v in vs)
            problems.append(Problem("info", "restated", name, year, history))
    return problems


def source_changes(values: list[MetricValue]) -> list[Problem]:
    """A metric's default comes from a different tag or formula than the year
    before. Often harmless (a company renamed its tag), but it can also mean the
    number changed meaning, e.g. equity with and without minority owners."""
    defaults: dict[str, list[MetricValue]] = defaultdict(list)
    for v in values:
        if v.is_default:
            defaults[v.metric].append(v)
    problems = []
    for name, vs in defaults.items():
        vs.sort(key=lambda v: v.fiscal_year)
        for before, after in zip(vs, vs[1:]):
            if after.source != before.source:
                problems.append(Problem(
                    "info", "source changed", name, after.fiscal_year,
                    f"FY{before.fiscal_year} {before.source} = {_money(before.value)}; "
                    f"FY{after.fiscal_year} {after.source} = {_money(after.value)}"))
    return problems


def partial_tags(values: list[MetricValue], raw: dict) -> list[Problem]:
    """A metric taken from a tag that is only one part, while other parts exist."""
    gaap = raw.get("facts", {}).get("us-gaap", {})
    problems = []
    for v in values:
        prefixes = PARTIAL_TAGS.get(v.source)
        if not prefixes or not v.is_default:
            continue
        parts = sorted(
            tag for tag, data in gaap.items() if tag.startswith(prefixes)
            for entries in data["units"].values() for e in entries
            if e.get("accn") == v.accn and e["end"] == str(v.end) and e.get("val")
        )
        if parts:
            problems.append(Problem("warning", "partial tag", v.metric, v.fiscal_year,
                                    f"used {v.source}, but filing {v.accn} also has "
                                    + ", ".join(dict.fromkeys(parts))))
    return problems


def other_units(raw: dict, wanted: dict[str, tuple[str, str]]) -> list[Problem]:
    """A catalog tag reported in an annual report in a unit other than expected."""
    gaap = raw.get("facts", {}).get("us-gaap", {})
    problems = []
    for tag, (unit, _) in wanted.items():
        for other, entries in gaap.get(tag, {}).get("units", {}).items():
            n = sum(e.get("form") in ANNUAL_FORMS for e in entries)
            if other != unit and n:
                problems.append(Problem("warning", "other unit", tag, None,
                                        f"{n} annual-report values in {other}, expected {unit}"))
    return problems


def check_annual(raw: dict, catalog: dict[str, Metric], wanted: dict[str, tuple[str, str]],
                 facts: list[Fact], values: list[MetricValue]) -> list[Problem]:
    """Run every check. Order: warnings first, then by check, subject, and year."""
    problems = [
        *conflicts(facts), *several_start_dates(facts), *tag_disagreements(facts, catalog),
        *missing_years(values, catalog), *restatements(values), *source_changes(values),
        *partial_tags(values, raw), *other_units(raw, wanted),
    ]
    return sorted(problems, key=lambda p: (p.level != "warning", p.check, p.subject,
                                           p.fiscal_year or 0))
