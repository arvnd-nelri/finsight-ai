"""Data quality checks run on cleaned data before it may enter the database.

Each check compares our values with independent evidence: the raw SEC entry,
another version of the same number, an accounting rule, or a value checked
by hand against the filed statements. A check never re-uses the calculation
it is checking.

Levels:
- "error": cannot be true; the company is not loaded until it is fixed or
  reviewed and listed as an accepted exception (exceptions.toml).
- "warning": a real-world reporting difference (e.g. a restatement) or
  something to look at; reported, never blocks loading.
- "info": worth knowing; not shown by default.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from finsight.catalog import Metric, formula_terms
from finsight.ingestion.annual import ANNUAL_FORMS, inputs_of, wanted_tags
from finsight.ingestion.annual_checks import check_annual
from finsight.ingestion.pipeline import CleanedCompany

# Metrics that cannot be negative (XBRL reports payments such as capex and
# dividends as positive numbers).
NEVER_NEGATIVE = frozenset({
    "revenue", "cost_of_revenue", "r_and_d", "sga", "cash", "short_term_investments",
    "accounts_receivable", "inventory", "current_assets", "ppe_net", "goodwill",
    "intangible_assets", "total_assets", "accounts_payable", "current_liabilities",
    "short_term_debt", "long_term_debt", "lease_liabilities", "total_liabilities",
    "basic_shares", "diluted_shares", "capex", "depreciation_amortization", "interest_expense",
    "stock_based_comp", "dividends_paid", "dividends_per_share", "share_buybacks",
})

TOLERANCE = 0.01  # 1%
MIN_AMOUNT = 10_000_000  # ignore matches between tiny amounts (rounding, coincidence)
ROUNDING = 2_500_000  # most that rounding to the nearest $1 million can explain (quarters + year)


@dataclass(frozen=True)
class Finding:
    level: str  # "error", "warning", or "info"
    check: str
    cik: int
    metric: str | None
    fiscal_year: int | None
    quarter: int | None  # None = full year or not about one period
    detail: str


def _differ(a: float, b: float, tolerance: float = TOLERANCE) -> bool:
    return abs(a - b) > tolerance * max(abs(a), abs(b), 1)


def _latest(versions):
    return max(versions, key=lambda v: (v.filed, v.accn, v.end))


# --- Structure --------------------------------------------------------------------


def one_default(c: CleanedCompany) -> list[Finding]:
    """Exactly one default per metric and fiscal year, and per metric and quarter."""
    out = []
    unresolved = {(v.metric, v.fiscal_year, v.quarter) for v in c.quarters if v.trust == 0}
    unresolved -= {(v.metric, v.fiscal_year, v.quarter) for v in c.quarters if v.trust > 0}
    unresolved |= {(m, fy, None) for m, fy in _unresolved_years(c)}
    unresolved |= _all_rejected(c)  # those: see formula_contradicted
    for rows, key in ((c.annual, lambda v: (v.metric, v.fiscal_year, None)),
                      (c.quarters, lambda v: (v.metric, v.fiscal_year, v.quarter))):
        count: dict[tuple, int] = defaultdict(int)
        for v in rows:
            count[key(v)] += v.is_default
        for (m, fy, q), n in count.items():
            if n != 1 and (m, fy, q) not in unresolved:  # those: see unresolved_quarters
                out.append(Finding("error", "one default", c.cik, m, fy, q, f"{n} defaults"))
    return out


def _scale_key(v) -> tuple:
    return (v.metric, v.accn, v.start, v.end, v.value)


def _unresolved_years(c: CleanedCompany) -> dict[tuple[str, int], list]:
    """Share-count years with no default because every version is in the wrong
    scale or unresolved, and none could be corrected (D020)."""
    blocked = {**c.scale.wrong, **c.scale.unresolved}
    groups = defaultdict(list)
    for v in c.annual:
        groups[v.metric, v.fiscal_year].append(v)
    return {k: vs for k, vs in groups.items()
            if not any(v.is_default for v in vs) and all(_scale_key(v) in blocked for v in vs)}


def unresolved_scale(c: CleanedCompany) -> list[Finding]:
    """A share-count year left empty: its only versions look like the wrong
    scale but the evidence was not enough to correct them (D020)."""
    blocked = {**c.scale.wrong, **c.scale.unresolved}
    return [Finding("error", "unresolved scale", c.cik, m, fy, None,
                    "no trusted value; " + "; ".join(f"{v.value:,}: {blocked[_scale_key(v)]}" for v in vs))
            for (m, fy), vs in _unresolved_years(c).items()]


def scale_corrections(c: CleanedCompany) -> list[Finding]:
    """Every scale correction must be traceable: the original value is in the
    raw SEC file (same tag, filing and dates), corrected = original x factor
    (1,000 or 1,000,000), the evidence is recorded, and the corrected version
    exists. A correction made without reading the filed statement is a
    warning: run scripts/fetch_scale_evidence.py."""
    gaap = c.raw.get("facts", {}).get("us-gaap", {})
    out = []
    present = {(v.metric, v.end, v.value) for v in c.annual} | {(v.metric, v.end, v.value) for v in c.quarters}
    for x in c.scale.corrections:
        entries = gaap.get(x.tag, {}).get("units", {}).get("shares", [])
        in_raw = any(e["accn"] == x.accn and e["end"] == str(x.end) and e.get("start") == (str(x.start) if x.start else None)
                     and e["val"] == x.original for e in entries)
        problems = []
        if not in_raw:
            problems.append("original value not in the raw SEC file")
        if x.factor not in (1000, 1_000_000) or x.corrected != x.original * x.factor:
            problems.append(f"corrected {x.corrected:,} is not {x.original:,} x {x.factor:,}")
        if not x.evidence:
            problems.append("no evidence recorded")
        if (x.metric, x.end, x.corrected) not in present:
            problems.append("corrected version missing")
        where = (x.metric, x.fiscal_year, x.quarter)
        if problems:
            out.append(Finding("error", "scale correction traceable", c.cik, *where, "; ".join(problems)))
        elif x.method != "statement":
            out.append(Finding("warning", "scale correction without statement", c.cik, *where,
                               f"{x.original:,} x {x.factor:,} by {x.method}"))
        else:
            out.append(Finding("info", "scale corrected", c.cik, *where,
                               f"{x.original:,} x {x.factor:,} ({x.accn}): " + " | ".join(x.evidence)))
    return out


def unresolved_quarters(c: CleanedCompany) -> list[Finding]:
    """A quarter whose only reported values show evidence of a filer error
    (trust 0) and that cannot be derived has no default: it stays empty
    until a person reviews it (fix the rule, or accept it as empty in
    exceptions.toml with a reason)."""
    groups = defaultdict(list)
    for v in c.quarters:
        groups[v.metric, v.fiscal_year, v.quarter].append(v)
    return [Finding("error", "unresolved quarter", c.cik, m, fy, q,
                    f"no trusted value; rejected: " + "; ".join(f"{v.value:,} ({v.note})" for v in vs))
            for (m, fy, q), vs in groups.items()
            if all(v.trust == 0 for v in vs) and (m, fy, q) not in _all_rejected(c)]


def _all_rejected(c: CleanedCompany) -> set[tuple]:
    """Periods (metric, year, quarter or None) whose every version is rejected."""
    groups = defaultdict(list)
    for v in c.annual:
        groups[v.metric, v.fiscal_year, None].append(v)
    for v in c.quarters:
        groups[v.metric, v.fiscal_year, v.quarter].append(v)
    return {k for k, vs in groups.items() if all(v.rejected for v in vs)}


def _period(start: str | date | None, end: str | date) -> tuple[str, str] | None:
    """(end date, "Y" or "Q") for a full-year or one-quarter duration."""
    if start is None:
        return None
    days = (date.fromisoformat(str(end)) - date.fromisoformat(str(start))).days
    return (str(end), "Y") if 350 <= days <= 380 else (str(end), "Q") if 80 <= days <= 100 else None


def formula_contradicted(c: CleanedCompany, catalog: dict[str, Metric]) -> list[Finding]:
    """A catalog formula must fit the company's own figures (D026). For each
    metric with a formula of catalog metrics (gross profit = revenue - cost of
    revenue), compare the company's reported value (raw file, the metric's own
    tags, any filing) with the formula applied to our default values for the
    same year or quarter. Disagreeing in at least 2 periods and in most
    periods compared means the formula does not fit this company (Deere:
    revenue includes the finance business, cost of sales only machines).
    Then serving a formula value is an error; not serving it is correct. A
    formula value rejected without this evidence is an error."""
    gaap = c.raw.get("facts", {}).get("us-gaap", {})
    defaults: dict[tuple, float] = {}
    for v in c.annual:
        if v.is_default and (p := _period(v.start, v.end)):
            defaults[(v.metric, *p)] = v.value
    for v in c.quarters:
        if v.is_default and v.quarter:
            defaults[(v.metric, str(v.end), "Q")] = v.value
    out = []
    for m, metric in catalog.items():
        formula = next((f for f in metric.formulas
                        if all(t in catalog for _, t in formula_terms(f))), None)
        if formula is None or metric.unit != "USD":
            continue
        reported: dict[tuple, list[float]] = defaultdict(list)
        for tag in metric.tags:
            for e in gaap.get(tag, {}).get("units", {}).get("USD", []):
                if p := _period(e.get("start"), e["end"]):
                    reported[p].append(e["val"])
        compared, against = 0, []
        for p, values in sorted(reported.items()):
            terms = [(sign, defaults.get((t, *p))) for sign, t in formula_terms(formula)]
            if any(x is None for _, x in terms):
                continue
            calc = sum(sign * x for sign, x in terms)
            compared += 1
            if all(_differ(r, calc) and abs(r - calc) > ROUNDING for r in values):
                against.append(f"{p[0]} {'year' if p[1] == 'Y' else 'quarter'}: reported "
                               f"{min(values):,}, formula {calc:,}")
        contradicted = len(against) >= 2 and 2 * len(against) > compared
        def uses(v) -> bool:  # made with the formula: an input is not one of the metric's own tags
            return bool(v.inputs or hasattr(v, "accn")) and any(i.tag not in metric.tags for i in inputs_of(v))
        versions = [v for v in [*c.annual, *c.quarters] if v.metric == m]
        served = [v for v in versions if v.is_default and uses(v)]
        rejected = [v for v in versions if v.rejected and uses(v)]
        where = f"{len(against)} of {compared} periods, e.g. {against[0]}" if against else ""
        if contradicted and served:
            out.append(Finding("error", "formula contradicted", c.cik, m, None, None,
                               f"{len(served)} served values use '{formula}', which the company's own "
                               f"figures contradict in {where}"))
        elif contradicted and rejected:
            out.append(Finding("info", "formula not used", c.cik, m, None, None,
                               f"'{formula}' not used: the company's own figures contradict it in {where}"))
        elif rejected and not contradicted:
            out.append(Finding("error", "formula rejected without evidence", c.cik, m, None, None,
                               f"{len(rejected)} values of '{formula}' rejected, but the company's own "
                               f"figures disagree in only {len(against)} of {compared} periods"))
    return out


def filings_consistent(c: CleanedCompany) -> list[Finding]:
    """Every filing has one form and one filing date in the raw data."""
    seen: dict[str, set] = defaultdict(set)
    for tag in c.raw.get("facts", {}).get("us-gaap", {}).values():
        for entries in tag["units"].values():
            for e in entries:
                seen[e["accn"]].add((e.get("form"), e["filed"]))
    return [Finding("error", "filing consistent", c.cik, None, None, None,
                    f"filing {a} has {sorted(s)}") for a, s in seen.items() if len(s) > 1]


# --- Provenance -------------------------------------------------------------------


def traceable(c: CleanedCompany, catalog: dict[str, Metric]) -> list[Finding]:
    """Every reported value matches one raw SEC entry (tag, unit, filing, dates,
    value, form, filed date); every annual formula value recomputes from the
    raw parts of its own filing."""
    gaap = c.raw.get("facts", {}).get("us-gaap", {})
    raw: dict[tuple, list] = defaultdict(list)
    for tag, t in gaap.items():
        for unit, entries in t["units"].items():
            for e in entries:
                raw[tag, unit, e["accn"], e.get("start"), e["end"]].append(e)

    def entries(tag, unit, accn, start, end):
        return raw.get((tag, unit, accn, str(start) if start else None, str(end)), [])

    out = []
    reported = [*c.annual, *(v for vs in c.named_quarterly.values() for v in vs)]
    for v in reported:
        if v.kind != "reported":
            continue
        unit = catalog[v.metric].unit
        hit = [e for e in entries(v.source, unit, v.accn, v.start, v.end)
               if e["val"] == v.value and e["form"] == v.form and e["filed"] == str(v.filed)]
        if not hit:
            out.append(Finding("error", "traceable", c.cik, v.metric, v.fiscal_year, None,
                               f"{v.source} {v.start}..{v.end} = {v.value} not in filing {v.accn}"))
    by_period = {(v.metric, v.accn, v.start, v.end): v for v in c.annual
                 if v.kind in ("reported", "derived")}
    for v in c.annual:
        if v.kind != "derived":
            continue
        total, ok = 0, True
        for sign, term in formula_terms(v.source):
            if term in catalog:
                part = by_period.get((term, v.accn, v.start, v.end))
                value = part.value if part else None
            else:
                es = entries(term, catalog[v.metric].unit, v.accn, v.start, v.end)
                value = es[0]["val"] if es else None
            if value is None:
                ok = False
                break
            total += sign * value
        if not ok or total != v.value:
            out.append(Finding("error", "traceable", c.cik, v.metric, v.fiscal_year, None,
                               f"formula {v.source} does not recompute to {v.value}"))
    return out


def inputs_traceable(c: CleanedCompany) -> list[Finding]:
    """Every filed number recorded behind a value is in the raw SEC file (tag,
    filing, dates, amount), and the value is the sum of sign x amount. Checked
    against the raw file for every version, whatever rule produced it."""
    raw = {(tag, e["accn"], e.get("start"), e["end"], e["val"])
           for tag, t in c.raw.get("facts", {}).get("us-gaap", {}).items()
           for entries in t["units"].values() for e in entries}
    rows = [(v, None, {v.accn}) for v in c.annual] + [(v, v.quarter, set(v.accns)) for v in c.quarters]
    out = []
    for v, q, accns in rows:
        if not v.inputs:
            if v.kind != "reported":  # one filed as it is is its own input: see traceable
                out.append(Finding("error", "inputs traceable", c.cik, v.metric, v.fiscal_year, q,
                                   f"{v.value:,} ({v.kind}) has no recorded inputs"))
            continue
        missing = [i for i in v.inputs if (i.tag, i.accn, str(i.start) if i.start else None,
                                           str(i.end), i.as_filed) not in raw]
        total = sum(i.sign * i.amount for i in v.inputs)
        if missing or total != v.value or {i.accn for i in v.inputs} != accns:
            out.append(Finding("error", "inputs traceable", c.cik, v.metric, v.fiscal_year, q,
                               f"{v.value:,}: inputs add up to {total:,}; not in the raw file: "
                               + (", ".join(f"{i.tag} {i.as_filed:,} ({i.accn})" for i in missing) or "none")))
    return out


# --- Signs and tag choice ---------------------------------------------------------


def never_negative(c: CleanedCompany) -> list[Finding]:
    """Default values of metrics that cannot be negative. A tiny negative
    (rounding, e.g. a derived Q4 of -0.2 million) is a warning."""
    rows = [*(v for v in c.annual if v.is_default), *(v for v in c.quarters if v.is_default)]
    return [Finding("error" if v.value < -ROUNDING else "warning",
                    "never negative", c.cik, v.metric, v.fiscal_year,
                    getattr(v, "quarter", None), f"{v.value:,} ({v.kind}, {v.source})")
            for v in rows if v.metric in NEVER_NEGATIVE and v.value < 0]


PRETAX_TAGS = (
    "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
    "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
)


def _tax_signs_by_filing(c: CleanedCompany) -> dict[tuple, int]:
    """(filing, start, end) -> +1 or -1: the sign of income tax that makes
    profit before tax - tax = net income work in that filing's raw numbers.
    Left out where the two signs fit about equally well (within 3x)."""
    rows = defaultdict(dict)
    for f in [*c.annual_facts, *c.quarterly_facts]:
        rows[f.accn, f.start, f.end][f.tag] = f.value
    signs = {}
    for key, tags in rows.items():
        pretax = next((tags[t] for t in PRETAX_TAGS if t in tags), None)
        tax, net = tags.get("IncomeTaxExpenseBenefit"), tags.get("NetIncomeLoss")
        if pretax is None or net is None or not tax:
            continue
        gap = {s: abs(pretax - s * abs(tax) - net) for s in (1, -1)}
        best = min(gap, key=gap.get)
        if 3 * gap[best] < gap[-best]:
            signs[key] = best
    return signs


def sign_flip(c: CleanedCompany) -> list[Finding]:
    """Two filings give the same number with opposite signs: a sign error in
    one of them (Walmart's FY2011 10-K gives FY2009 income tax as -7,133
    million; the original 10-K says +7,145 million). A restatement changes
    the amount, it does not flip the sign.

    Judges the value we serve. Error if it has the wrong sign:
    - never-negative metrics: it is negative;
    - income tax: the raw numbers of the filings (profit before tax - tax =
      net income) all ask for the other sign;
    - otherwise: most versions, or the first report on a tie, have the other
      sign. Warning if only a version we do not serve is flipped."""
    groups = defaultdict(list)
    for v in c.annual:
        if v.kind in ("reported", "derived"):  # as filed, never our corrected copies
            groups[v.metric, v.fiscal_year, None].append(v)
    for (m, fy, q, months), vs in c.named_quarterly.items():
        if months in (0, 3):
            groups[m, fy, q].extend(vs)
    served = {(v.metric, v.fiscal_year, None): (v.value, v.accn) for v in c.annual if v.is_default}
    served |= {(v.metric, v.fiscal_year, v.quarter): (v.value, v.accns[0]) for v in c.quarters
               if v.is_default and v.kind in ("reported", "sign-corrected")}
    tax_signs = _tax_signs_by_filing(c)
    out = []
    for (m, fy, q), vs in groups.items():
        if (m, fy, q) not in served:  # a derived or adjusted quarter: never_negative covers it
            continue
        value, accn = served[m, fy, q]
        flipped = [v for v in vs if v.value * value < 0
                   and not _differ(abs(v.value), abs(value), 0.05)
                   and abs(v.value) >= MIN_AMOUNT]
        if flipped:
            other = _latest(flipped)
            first = min(vs, key=lambda v: (v.filed, v.accn))
            same = sum(v.value * value > 0 for v in vs)
            proof = {tax_signs[k] for v in vs if (k := (v.accn, v.start, v.end)) in tax_signs}
            if m in NEVER_NEGATIVE:
                default_wrong = value < 0
            elif m == "income_tax" and len(proof) == 1:
                default_wrong = value * proof.pop() < 0
            else:
                default_wrong = len(flipped) > same or (len(flipped) == same and first in flipped)
            out.append(Finding("error" if default_wrong else "warning", "sign flip", c.cik, m, fy, q,
                               f"default {value:,} (filing {accn}) but "
                               f"{other.value:,} in filing {other.accn}"))
    return out


def sign_corrections(c: CleanedCompany) -> list[Finding]:
    """Every value whose sign we changed must be traceable: the raw SEC file
    has the same amount with the opposite sign (same tag, filing and end
    date), and the evidence is recorded. A version proven wrong must never be
    served."""
    gaap = c.raw.get("facts", {}).get("us-gaap", {})
    rows = [(v, None, (v.accn,)) for v in c.annual] + [(v, v.quarter, v.accns) for v in c.quarters]
    out = []
    for v, q, accns in rows:
        if v.kind != "sign-corrected":
            continue
        in_raw = any(e["accn"] in accns and e["end"] == str(v.end) and e["val"] == -v.value
                     for e in gaap.get(v.source, {}).get("units", {}).get("USD", []))
        problems = [] if in_raw else ["the original value is not in the raw SEC file"]
        if not v.note:
            problems.append("no evidence recorded")
        out.append(Finding("error" if problems else "info",
                           "sign correction traceable" if problems else "sign corrected",
                           c.cik, v.metric, v.fiscal_year, q,
                           "; ".join(problems) or f"{-v.value:,} -> {v.value:,} ({accns[0]}): {v.note}"))
    for v in c.annual:
        if v.rejected and (v.is_default or not v.note):
            out.append(Finding("error", "sign correction traceable", c.cik, v.metric, v.fiscal_year, None,
                               f"{v.value:,} was rejected but is served or has no evidence"))
    return out


def chosen_tag_too_small(c: CleanedCompany, catalog: dict[str, Metric]) -> list[Finding]:
    """The chosen tag is less than half of another catalog tag for the same
    metric, filing, and period: it is probably a sub-item, not the total
    (e.g. J&J's ResearchAndDevelopmentExpense vs its R&D total)."""
    facts = [*c.annual_facts, *c.quarterly_facts]
    tags: dict[tuple, dict[str, float]] = defaultdict(dict)
    for f in facts:
        tags[f.accn, f.start, f.end][f.tag] = f.value
    out, seen = [], set()
    rows = [*(v for v in c.annual if v.is_default),
            *(_latest(vs) for (m, fy, q, months), vs in c.named_quarterly.items() if months in (0, 3))]
    for v in rows:
        if v.kind != "reported" or v.metric not in NEVER_NEGATIVE:
            continue
        others = {t: x for t, x in tags[v.accn, v.start, v.end].items()
                  if t in catalog[v.metric].tags and t != v.source}
        for t, x in others.items():
            if x >= MIN_AMOUNT and v.value < 0.5 * x and (v.metric, v.accn, v.end) not in seen:
                seen.add((v.metric, v.accn, v.end))
                out.append(Finding("error", "chosen tag too small", c.cik, v.metric, v.fiscal_year, None,
                                   f"{v.source} = {v.value:,} but {t} = {x:,} in filing {v.accn} ({v.end})"))
    return out


def revenue_below_total(c: CleanedCompany) -> list[Finding]:
    """The revenue we serve, or a year-to-date figure it is calculated from, is
    smaller than the total revenues the same filing reports for the same
    period (Pfizer FY2021: contract revenue 73,636 million, total 81,288
    million, bug I10). Compared with the raw numbers, not with our tag order."""
    total = {(f.accn, f.start, f.end): f.value for f in [*c.annual_facts, *c.quarterly_facts]
             if f.tag == "Revenues"}
    out = []
    for v in [*c.annual, *c.quarters]:
        if v.metric != "revenue" or not v.is_default:
            continue
        for i in inputs_of(v) if v.inputs or hasattr(v, "accn") else ():
            t = total.get((i.accn, i.start, i.end))
            if t is not None and t > i.as_filed:
                out.append(Finding("error", "revenue below total", c.cik, "revenue", v.fiscal_year,
                                   getattr(v, "quarter", None),
                                   f"{i.tag} = {i.as_filed:,} but Revenues = {t:,} in filing {i.accn}"))
                break
    return out


# --- Quarters ---------------------------------------------------------------------


def _served_version(c: CleanedCompany, m: str, fy: int, q: int):
    """The reported version behind the quarterly default we serve, or None if
    the default is derived or adjusted."""
    d = next((v for v in c.quarters if v.is_default and v.metric == m
              and v.fiscal_year == fy and v.quarter == q), None)
    if d is None or d.kind != "reported":
        return None
    vs = c.named_quarterly.get((m, fy, q, 3), []) + c.named_quarterly.get((m, fy, q, 0), [])
    return next((v for v in vs if v.accn in d.accns and v.value == d.value), None)


def quarter_from_another_period(c: CleanedCompany, catalog: dict[str, Metric]) -> list[Finding]:
    """A quarterly default (the version we serve) from a 10-K's quarterly table
    that does not match the company's 10-Q for that quarter.

    Error if the value equals a value reported for a different period of the
    same metric (filer error: Amazon's FY2012 10-K swapped its 2011 and 2012
    columns), or equals the full year while the other quarters are not zero
    (Oracle tagged its full-year revenue with quarter dates). Otherwise a
    warning: often a legitimate later correction (J&J after the Kenvue spin-off).
    """
    quarter_values: dict[tuple, set] = defaultdict(set)  # (metric, fy, q) -> 3-month values
    for (m, fy, q, months), vs in c.named_quarterly.items():
        if months == 3:
            quarter_values[m, fy, q] |= {v.value for v in vs}
    year = {(v.metric, v.fiscal_year): v.value for v in c.annual if v.is_default}
    out = []
    for (m, fy, q, months), vs in c.named_quarterly.items():
        if months != 3 or catalog[m].unit != "USD":
            continue
        default = _served_version(c, m, fy, q)
        if default is None or default.form not in ANNUAL_FORMS:
            continue
        tenq = {v.value for v in vs if v.form not in ANNUAL_FORMS}
        if default.value in tenq:
            continue
        # Filer errors put a neighbouring column's number here: the same quarter
        # a year earlier or later, or another quarter of the same year in the
        # same filing. (Equal numbers further away are usually coincidence.)
        elsewhere = {(y, q) for y in (fy - 1, fy + 1) if default.value in quarter_values[m, y, q]}
        elsewhere |= {(fy, k) for (mm, ffy, k, mo), vss in c.named_quarterly.items()
                      if mm == m and ffy == fy and k != q and mo == 3
                      and any(v.accn == default.accn and v.value == default.value for v in vss)}
        others = [vv for (mm, ffy, qq, mo), vss in c.named_quarterly.items()
                  if mm == m and ffy == fy and qq != q and mo == 3 for vv in vss]
        whole_year = (default.value == year.get((m, fy)) and
                      any(abs(o.value) > TOLERANCE * abs(default.value) for o in others))
        if abs(default.value) >= MIN_AMOUNT and (whole_year or (elsewhere and tenq)):
            where = "the full year" if whole_year else ", ".join(
                f"FY{a} Q{b}" for a, b in sorted(elsewhere))
            out.append(Finding("error", "quarter from another period", c.cik, m, fy, q,
                               f"10-K {default.accn} gives {default.value:,}, the value of {where}"
                               + (f"; the 10-Q says {sorted(tenq)}" if tenq else "")))
        elif tenq:
            out.append(Finding("warning", "10-K quarter differs from 10-Q", c.cik, m, fy, q,
                               f"10-K {default.accn} gives {default.value:,}; the 10-Q says {sorted(tenq)}"))
    return out


def _year_to_date(c: CleanedCompany, metric: str, fy: int, q: int) -> list:
    """Every version of the reported total from the start of the fiscal year
    through quarter q (q = 4: the full year)."""
    if q == 4:
        return [v for v in c.annual if v.metric == metric and v.fiscal_year == fy]
    return c.named_quarterly.get((metric, fy, q, 3 * q), [])


def derived_quarter_same_era(c: CleanedCompany) -> list[Finding]:
    """A derived quarter (Q2 = 6 months - 3 months, Q3 = 9 - 6, Q4 = year - 9)
    must not subtract an originally reported total from a revised one, or
    the other way round. Using a total restated later (spin-off, new
    accounting rule) puts the whole restatement into one quarter (IBM FY2019
    Q4 cost of revenue: -3.8B; FY2020: -3.9B, bug I20).

    Judged on values, not on the pipeline's pairing rule (bug I20 showed that
    a copy of the pipeline's own rule cannot find its mistakes): finds the two
    input versions by filing, and calls each "original" if it equals the
    first version on file for its period, else "revised" (any change).
    - error: a revised longer total minus an original shorter one, although
      the original longer total was filed after the shorter one appeared
      and using it changes the quarter by more than rounding (IBM FY2020:
      restated year - 9 months from before the spin-off). No claim if the
      original has an exact negative on file (a sign typo, Walmart FY2011). If
      the original longer total is older than anything on file for the
      shorter one, the data starts mid-story (Apple FY2009, Alphabet FY2015
      before its first filing as Alphabet) and nothing is claimed;
    - warning: a revised shorter total minus an original longer one while
      the longer total was revised at some point; this is fine when that
      revision came later for another reason (Pfizer FY2021), so look at it;
    - fine: a revised shorter total with a longer one that was never revised
      (a reclassification between quarters leaves the year unchanged).
    Not caught: two revised totals from different revisions."""
    annual_by = defaultdict(list)
    for v in c.annual:
        if v.kind in ("reported", "derived"):
            annual_by[v.metric, v.fiscal_year].append(v)
    out = []
    for q in c.quarters:
        if not (q.is_default and q.kind == "derived" and q.quarter > 1) or len(q.accns) != 2:
            continue
        shorter = [v for v in c.named_quarterly.get((q.metric, q.fiscal_year, q.quarter - 1,
                                                     3 * (q.quarter - 1)), [])
                   if v.kind in ("reported", "derived")]
        longer = (annual_by[q.metric, q.fiscal_year] if q.quarter == 4
                  else [v for v in c.named_quarterly.get((q.metric, q.fiscal_year, q.quarter, 3 * q.quarter), [])
                        if v.kind in ("reported", "derived")])
        long_used = [v for v in longer if v.accn == q.accns[0]]
        short_used = [v for v in shorter if v.accn == q.accns[1]]
        if not long_used or not short_used:
            continue  # derived some other way (e.g. year minus the earlier quarters)
        first_long = min(longer, key=lambda v: (v.filed, v.accn))
        first_short = min(shorter, key=lambda v: (v.filed, v.accn))

        def revised(v, first) -> bool:
            # Any change counts: a company re-reporting the same number repeats it
            # exactly (Pfizer revised its FY2015 9 months by only 9M, 0.09%).
            return v.value != first.value

        long_v, short_v = long_used[0], short_used[0]
        long_rev, short_rev = revised(long_v, first_long), revised(short_v, first_short)
        if any(v.value == -first_long.value != 0 for v in longer):
            continue  # the original has a sign-typo twin (Walmart FY2011): no claim
        if (long_rev and not short_rev and first_long.filed >= first_short.filed
                and abs(q.value - (first_long.value - short_v.value)) > ROUNDING):
            level = "error"
            hint = (f"; with the originally reported total ({first_long.accn}) it is "
                    f"{first_long.value - short_v.value:,}")
        elif short_rev and not long_rev and any(revised(v, first_long) for v in longer):
            level, hint = "warning", "; the longer total was revised at some point"
        else:
            continue
        out.append(Finding(level, "derived quarter same era", c.cik, q.metric, q.fiscal_year,
                           q.quarter, f"Q{q.quarter} {q.value:,} subtracts an original total from a "
                           f"revised one ({long_v.accn} {long_v.value:,} - {short_v.accn} "
                           f"{short_v.value:,}){hint}"))
    return out


def derivation_matches_reported(c: CleanedCompany, catalog: dict[str, Metric]) -> list[Finding]:
    """Test the subtraction rule itself where the company also reports the
    quarter: the first-filed reported quarter should equal the first-filed
    longer total minus the shorter total filed before it. A gap means the
    rule (or a label) is wrong, not one number."""
    out = []
    for (m, fy, q, months), vs in c.named_quarterly.items():
        if months != 3 or q == 1 or catalog[m].unit != "USD" or not catalog[m].subtractable:
            continue
        reported = min(vs, key=lambda v: (v.filed, v.accn))
        longer = [v for v in _year_to_date(c, m, fy, q) if v.filed >= reported.filed]
        if not longer:
            continue
        long_v = min(longer, key=lambda v: (v.filed, v.accn))
        shorter = [v for v in _year_to_date(c, m, fy, q - 1) if v.filed <= long_v.filed]
        if not shorter:
            continue
        expected = long_v.value - _latest(shorter).value
        if _differ(reported.value, expected) and abs(reported.value - expected) > ROUNDING:
            out.append(Finding("warning", "derivation differs from reported", c.cik, m, fy, q,
                               f"reported {reported.value:,} ({reported.accn}); "
                               f"subtraction gives {expected:,}"))
    return out


def period_dates(c: CleanedCompany, catalog: dict[str, Metric]) -> list[Finding]:
    """Period lengths and labels: a fiscal year lasts 52 or 53 weeks (350-380
    days); its default Q4 ends on the year's end date; default quarters end in
    order, 11-18 weeks apart (Costco's 17-week Q4 in 53-week years); a
    few days' difference is a tagging detail, not an error. A wrong fiscal-year label (the SEC's own fy
    field names the filing's year, not the period's) shows up here."""
    out = []
    year_end = {}
    for v in c.annual:
        if not v.is_default:
            continue
        year_end[v.metric, v.fiscal_year] = v.end
        if v.start is not None and not 350 <= (v.end - v.start).days <= 380:
            out.append(Finding("error", "period dates", c.cik, v.metric, v.fiscal_year, None,
                               f"year {v.start}..{v.end} is {(v.end - v.start).days} days"))
    ends = defaultdict(dict)
    for v in c.quarters:
        if v.is_default:
            ends[v.metric, v.fiscal_year][v.quarter] = v.end
    for (m, fy), qs in ends.items():
        if 4 in qs and (m, fy) in year_end and abs((qs[4] - year_end[m, fy]).days) > 7:
            out.append(Finding("error", "period dates", c.cik, m, fy, 4,
                               f"Q4 ends {qs[4]} but the year ends {year_end[m, fy]}"))
        for a, b in ((1, 2), (2, 3), (3, 4)):
            if a in qs and b in qs and not 77 <= (qs[b] - qs[a]).days <= 126:
                out.append(Finding("error", "period dates", c.cik, m, fy, b,
                                   f"Q{a} ends {qs[a]}, Q{b} ends {qs[b]}"))
    return out


def quarters_add_up(c: CleanedCompany, catalog: dict[str, Metric]) -> list[Finding]:
    """Default Q1+Q2+Q3+Q4 vs the default year (period totals that add up)."""
    from finsight.ingestion.quarterly import quarters_add_up as check
    return [Finding("warning", p.check, c.cik, p.subject, p.fiscal_year, None, p.detail)
            for p in check(c.quarters, c.annual, catalog)]


# --- Accounting rules and time series ---------------------------------------------


def accounting_rules(c: CleanedCompany) -> list[Finding]:
    """Default annual values: gross profit = revenue - cost of revenue, and
    diluted EPS = net income / diluted shares (within 1% and 5%)."""
    a = {(v.metric, v.fiscal_year): v.value for v in c.annual if v.is_default}
    out = []
    for (m, fy), gp in a.items():
        if m == "gross_profit" and ("revenue", fy) in a and ("cost_of_revenue", fy) in a:
            expected = a["revenue", fy] - a["cost_of_revenue", fy]
            if _differ(gp, expected):
                out.append(Finding("warning", "gross profit rule", c.cik, m, fy, None,
                                   f"gross profit {gp:,} vs revenue - cost of revenue {expected:,}"))
        if m == "eps_diluted" and a.get(("diluted_shares", fy)) and ("net_income", fy) in a:
            expected = a["net_income", fy] / a["diluted_shares", fy]
            if _differ(gp, expected, 0.05):
                scale = gp != 0 and expected != 0 and _is_scale(expected / gp)
                out.append(Finding("error" if scale else "warning", "EPS rule", c.cik, m, fy, None,
                                   f"diluted EPS {gp} vs net income / diluted shares {expected:.2f}"))
    return out


def sudden_jumps(c: CleanedCompany) -> list[Finding]:
    """A never-negative annual metric that changes more than 10x from one year to
    the next, or drops to zero (a wrong tag or a scale error)."""
    series = defaultdict(dict)
    for v in c.annual:
        if v.is_default and v.metric in NEVER_NEGATIVE:
            series[v.metric][v.fiscal_year] = v.value
    out = []
    for m, years in series.items():
        for fy in sorted(years):
            prev = years.get(fy - 1)
            cur = years[fy]
            if prev is None or max(abs(prev), abs(cur)) < 100 * MIN_AMOUNT:
                continue
            if cur == 0 or prev == 0 or not 0.1 <= cur / prev <= 10:
                out.append(Finding("warning", "sudden jump", c.cik, m, fy, None,
                                   f"FY{fy - 1} {prev:,} -> FY{fy} {cur:,}"))
    return out


PER_SHARE = frozenset({"eps_basic", "eps_diluted", "dividends_per_share", "basic_shares", "diluted_shares"})
SPLIT_LIMIT = 1.5  # a split or reverse split changes the basis by at least this factor
# About 1,000x or 1,000,000x: thousands or millions tagged as units (NVIDIA
# FY2009 shares 548,126; AT&T FY2009 diluted shares 5,923).
SCALES = ((500, 2000), (500_000, 2_000_000))


def _is_scale(factor: float) -> bool:
    return any(lo <= f <= hi for lo, hi in SCALES for f in (abs(factor), 1 / abs(factor)))


def mixed_basis(c: CleanedCompany) -> list[Finding]:
    """Two neighbouring periods whose defaults come from different filings
    must be on the same basis. Evidence: every filing that reports both
    periods, one vote each. Error if most disagree; warning if the filings
    split evenly (they contradict each other, e.g. Amazon's FY2012 10-K
    swapped two years); nothing if most agree.
    If the defaults' ratio differs from that filing's ratio by a split-sized
    factor (per-share values and share counts) or by about 1,000x (any
    metric), the series mixes bases.

    - Stock split: Amazon diluted EPS FY2019 23.01 (pre-split 10-K) next to
      FY2020 2.09 (after the 20-for-1 split); the FY2021 10-K, reporting both
      years on one basis, shows a ratio near 1.
    - Scale: NVIDIA FY2009 diluted shares 548,126 (thousands tagged as units)
      next to FY2010 549,574,000."""
    periods = defaultdict(list)  # (metric, fy, quarter or None) -> versions as filed
    for v in c.annual:
        if v.kind in ("reported", "derived"):  # never our adjusted or rescaled versions
            periods[v.metric, v.fiscal_year, None].append(v)
    for (m, fy, q, months), vs in c.named_quarterly.items():
        if months in (0, 3):
            periods[m, fy, q].extend(vs)
    defaults = {(v.metric, v.fiscal_year, None): v for v in c.annual if v.is_default}
    defaults |= {(v.metric, v.fiscal_year, v.quarter): v for v in c.quarters
                 if v.is_default and v.kind in ("reported", "adjusted")}
    out = []
    for (m, fy, q), d1 in defaults.items():
        d0 = defaults.get((m, fy - 1, q))
        accn1 = d1.accn if hasattr(d1, "accn") else d1.accns[0]
        accn0 = d0.accn if d0 is not None and hasattr(d0, "accn") else (d0.accns[0] if d0 else None)
        if d0 is None or accn0 == accn1 or d0.value * d1.value <= 0:
            continue
        small = 0.10 if m.startswith("eps") or m == "dividends_per_share" else 1000
        if min(abs(d0.value), abs(d1.value)) < small:
            continue
        before = {v.accn: v.value for v in periods[m, fy - 1, q]}
        both = [v for v in periods[m, fy, q] if before.get(v.accn) and v.value * before[v.accn] > 0]
        if not both:
            continue
        # Every filing that reports both periods votes; which filings vote is fixed
        # by the raw data, never chosen by how well they match our defaults.
        def off_by(w):
            return (d1.value / d0.value) / (w.value / before[w.accn])

        def problem(f):
            if _is_scale(f):
                return "scale error (factor " + (f"{f:,.0f}" if abs(f) >= 1 else f"1/{1 / f:,.0f}") + ")"
            if m in PER_SHARE and not 1 / SPLIT_LIMIT <= f <= SPLIT_LIMIT:
                return f"mixed share basis (stock split? factor {f:.2f})"
            return None

        against = [w for w in both if problem(off_by(w))]
        if 2 * len(against) < len(both):  # most filings agree with our two defaults
            continue
        witness = _latest(against)
        tie = 2 * len(against) == len(both)
        label = f"FY{fy - 1}" + (f" Q{q}" if q else "")
        out.append(Finding("warning" if tie else "error", "mixed basis", c.cik, m, fy, q,
                           f"{problem(off_by(witness))}: {label} {d0.value:,} ({accn0}) vs "
                           f"{d1.value:,} ({accn1}); {len(against)} of {len(both)} filings with both "
                           f"periods disagree, e.g. {witness.accn} gives {before[witness.accn]:,} and "
                           f"{witness.value:,}" + ("; the filings contradict each other" if tie else "")))
    return out


def versions_scale(c: CleanedCompany, catalog: dict[str, Metric]) -> list[Finding]:
    """Two versions of the same dollar amount differing by about 1,000x: one
    filing used the wrong scale. Error if the default is the odd one out."""
    groups = defaultdict(list)
    for v in c.annual:
        groups[v.metric, v.fiscal_year, None].append(v)
    for (m, fy, q, months), vs in c.named_quarterly.items():
        if months in (0, 3):
            groups[m, fy, q].extend(vs)
    out = []
    for (m, fy, q), vs in groups.items():
        if catalog[m].unit != "USD":
            continue
        default = _latest(vs)
        if default.value == 0:
            continue
        odd = [v for v in vs if v.value and _is_scale(v.value / default.value)]
        if odd:
            same = sum(1 for v in vs if v.value and not _is_scale(v.value / default.value))
            out.append(Finding("error" if len(odd) > same else "warning", "versions differ in scale",
                               c.cik, m, fy, q, f"default {default.value:,} ({default.accn}) but "
                               f"{_latest(odd).value:,} in {_latest(odd).accn}"))
    return out


def diluted_vs_basic(c: CleanedCompany) -> list[Finding]:
    """Dilution can only add shares: diluted shares >= basic shares, and
    |diluted EPS| <= |basic EPS| (equal in loss years). A breach means a
    swapped tag, a split mix-up, or a scale error."""
    out = []
    groups = defaultdict(dict)
    for v in c.annual:
        if v.is_default:
            groups[v.fiscal_year, None][v.metric] = v.value
    for v in c.quarters:
        if v.is_default:
            groups[v.fiscal_year, v.quarter][v.metric] = v.value
    for (fy, q), g in groups.items():
        if "basic_shares" in g and "diluted_shares" in g and g["diluted_shares"] < 0.995 * g["basic_shares"]:
            out.append(Finding("error", "diluted vs basic", c.cik, "diluted_shares", fy, q,
                               f"diluted {g['diluted_shares']:,} < basic {g['basic_shares']:,}"))
        if "eps_basic" in g and "eps_diluted" in g and abs(g["eps_diluted"]) > abs(g["eps_basic"]) + 0.015:
            out.append(Finding("error", "diluted vs basic", c.cik, "eps_diluted", fy, q,
                               f"diluted EPS {g['eps_diluted']} > basic EPS {g['eps_basic']}"))
    return out


def balance_sheet_balances(c: CleanedCompany) -> list[Finding]:
    """Total assets = total liabilities + equity + minority owners' share
    (our total_equity leaves minority owners out; their amount is taken from
    the SEC's MinorityInterest tag). A small gap (up to 10% of assets, e.g.
    redeemable shares) is a warning; a bigger one means a wrong tag or
    number and is an error (Nike FY2014: liabilities 18.5B of 18.6B assets)."""
    minority = {}  # end date -> latest reported minority interest
    for e in sorted(c.raw.get("facts", {}).get("us-gaap", {}).get("MinorityInterest", {})
                    .get("units", {}).get("USD", []), key=lambda e: e["filed"]):
        minority[e["end"]] = e["val"]
    groups = defaultdict(dict)
    for v in c.annual:
        if v.is_default:
            groups[v.fiscal_year, None][v.metric] = v.value
            groups[v.fiscal_year, None]["end"] = str(v.end) if v.metric == "total_assets" else \
                groups[v.fiscal_year, None].get("end")
    for v in c.quarters:
        if v.is_default and v.quarter != 4:
            groups[v.fiscal_year, v.quarter][v.metric] = v.value
            if v.metric == "total_assets":
                groups[v.fiscal_year, v.quarter]["end"] = str(v.end)
    out = []
    for (fy, q), g in groups.items():
        if not {"total_assets", "total_liabilities", "total_equity"} <= g.keys():
            continue
        gap = g["total_assets"] - g["total_liabilities"] - g["total_equity"]
        gap -= minority.get(g.get("end"), 0)
        if abs(gap) > max(TOLERANCE * abs(g["total_assets"]), ROUNDING):
            level = "error" if abs(gap) > 0.10 * abs(g["total_assets"]) else "warning"
            out.append(Finding(level, "balance sheet balances", c.cik, "total_assets", fy, q,
                               f"assets {g['total_assets']:,} - liabilities {g['total_liabilities']:,}"
                               f" - equity {g['total_equity']:,} = {gap:,}"))
    return out


def inconsistent_duplicates(c: CleanedCompany, catalog: dict[str, Metric]) -> list[Finding]:
    """One filing gives two different values for the same tag and period (an
    XBRL "inconsistent duplicate"). Error if one of our values comes from it:
    we cannot tell which is right without reading the statement."""
    seen = defaultdict(set)
    for tag, t in c.raw.get("facts", {}).get("us-gaap", {}).items():
        for unit, entries in t["units"].items():
            for e in entries:
                seen[tag, unit, e["accn"], e.get("start"), e["end"]].add(e["val"])
    out = []
    reported = [*c.annual, *(v for vs in c.named_quarterly.values() for v in vs)]
    flagged = set()
    for v in reported:
        if v.kind != "reported":
            continue
        key = (v.source, catalog[v.metric].unit, v.accn, str(v.start) if v.start else None, str(v.end))
        vals = seen.get(key, set())
        if len(vals) > 1 and key not in flagged:
            flagged.add(key)
            out.append(Finding("error", "inconsistent duplicate", c.cik, v.metric, v.fiscal_year, None,
                               f"filing {v.accn} gives {v.source} {v.start}..{v.end} as "
                               f"{sorted(vals)}"))
    return out


def annual_report(c: CleanedCompany, catalog: dict[str, Metric]) -> list[Finding]:
    """The task 2.4 problem report (restatements, tag changes, gaps, ...)."""
    problems = check_annual(c.raw, catalog, wanted_tags(catalog), c.annual_facts, c.annual)
    return [Finding(p.level, p.check, c.cik, p.subject, p.fiscal_year, None, p.detail)
            for p in problems]


# --- Golden values ----------------------------------------------------------------


def _millions(value: float) -> int:
    """Rounded as statements print it: half away from zero (3,340.5 -> 3,341), not
    Python's half to even (3,340)."""
    return int(Decimal(str(value / 1e6)).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def golden_values(c: CleanedCompany, golden: list[dict]) -> list[Finding]:
    """Values checked by hand against the filed statements (in millions, as the
    statements show them) must match our default values."""
    annual = {(v.metric, v.fiscal_year): v for v in c.annual if v.is_default}
    quarters = {(v.metric, v.fiscal_year, v.quarter): v for v in c.quarters if v.is_default}
    out = []
    for g in golden:
        if g["cik"] != c.cik:
            continue
        q = g.get("quarter")
        v = quarters.get((g["metric"], g["fiscal_year"], q)) if q else annual.get((g["metric"], g["fiscal_year"]))
        if "per_share" in g:  # dollars per share, as printed (EPS, dividends per share)
            if v is None or round(v.value, 2) != round(g["per_share"], 2):
                got = "missing" if v is None else f"${v.value:,.2f}"
                out.append(Finding("error", "golden value", c.cik, g["metric"], g["fiscal_year"], q,
                                   f"filed statement says ${g['per_share']:,.2f} ({g['source']}); we have {got}"))
        elif v is None or _millions(v.value) != g["millions"]:
            got = "missing" if v is None else f"{v.value / 1e6:,.0f} million"
            out.append(Finding("error", "golden value", c.cik, g["metric"], g["fiscal_year"], q,
                               f"filed statement says {g['millions']:,} million ({g['source']}); we have {got}"))
    return out


def run_checks(c: CleanedCompany, catalog: dict[str, Metric], golden: list[dict]) -> list[Finding]:
    findings = [
        *one_default(c), *unresolved_quarters(c), *unresolved_scale(c), *scale_corrections(c),
        *filings_consistent(c), *traceable(c, catalog), *inputs_traceable(c),
        *never_negative(c), *sign_flip(c), *sign_corrections(c), *chosen_tag_too_small(c, catalog), *revenue_below_total(c),
        *quarter_from_another_period(c, catalog), *derived_quarter_same_era(c),
        *derivation_matches_reported(c, catalog), *formula_contradicted(c, catalog), *period_dates(c, catalog),
        *quarters_add_up(c, catalog), *accounting_rules(c), *sudden_jumps(c),
        *mixed_basis(c), *versions_scale(c, catalog), *diluted_vs_basic(c),
        *balance_sheet_balances(c), *inconsistent_duplicates(c, catalog),
        *annual_report(c, catalog), *golden_values(c, golden),
    ]
    order = {"error": 0, "warning": 1, "info": 2}
    return sorted(findings, key=lambda f: (order[f.level], f.check, f.metric or "",
                                           f.fiscal_year or 0, f.quarter or 0))
