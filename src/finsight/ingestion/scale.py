"""Share counts reported in the wrong scale: find, prove, and correct (bug I13, D020).

Statements say "(in thousands)" or "(in millions)" above their tables. Some
filings tagged the printed number as if it were the full count: NVIDIA's
2010-2011 filings give 548,126 shares (548,126,000), AT&T's 2010 10-Qs give
5,923 (5.9 billion).

Every as-filed version of a share count is reviewed with evidence that never
uses our own output:
- EPS check: net income / shares vs the company's own EPS, from the SAME
  filing and the SAME period (so scope and split basis match), basic shares
  with basic EPS and diluted with diluted, within rounding (EPS to the cent)
  plus 3% for scope differences (e.g. preferred dividends).
- History: share counts of neighbouring periods (within 3 fiscal years) that
  pass their own EPS check, all put on today's split basis.
- Sibling: another filed version of the same period about 1,000x (or
  1,000,000x) larger.
- Statement: the scale printed above that number in the filed statement
  ("in thousands"), read from the downloaded primary document.

Decisions:
1. A version that passes the EPS check as filed is correct.
2. Otherwise, if it is suspect (EPS, history, or a sibling points to a factor):
   - a correct filed copy of the same period exists: the suspect version is
     marked wrong (never used) when two pieces of evidence agree;
   - else the statement's scale corrects it, unless the EPS check
     contradicts it;
   - else the EPS check and history must both give the same factor;
   - else it stays unresolved (no default; reported by the gate).
Corrections are new versions (kind "rescaled", factor and evidence in the
source); the originals are kept. Scale is fixed before stock splits are
adjusted, so each factor is applied once.
"""

import html as html_lib
import re
import statistics
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date

from finsight.ingestion.annual import MetricValue, corrected_inputs
from finsight.ingestion.quarterly import Key
from finsight.ingestion.splits import Split

SHARE_COUNTS = ("basic_shares", "diluted_shares")
EPS_FOR = {"basic_shares": "eps_basic", "diluted_shares": "eps_diluted"}
FACTORS = (1000, 1_000_000)
WORDS = {1000: "thousands", 1_000_000: "millions"}
EPS_ROUNDING = 0.005  # EPS is printed to the cent
EPS_SCOPE = 0.03  # net income vs income to common shareholders (preferred dividends, ...)
MIN_EPS = 0.02  # smaller EPS values are too rounded to test
HISTORY_YEARS = 3

Version = tuple  # (metric, accn, start, end, value): identifies one as-filed version


def _key(v: MetricValue) -> Version:
    return (v.metric, v.accn, v.start, v.end, v.value)


def _factor_in(ratio: float) -> int | None:
    """1, 1,000 or 1,000,000 if the ratio is within 3x of it."""
    for f in (1, *FACTORS):
        if f / 3 <= ratio <= f * 3:
            return f
    return None


@dataclass(frozen=True)
class ScaleCorrection:
    """One corrected share count, with everything needed to trace it."""

    metric: str
    fiscal_year: int
    quarter: int | None  # None = full year
    tag: str
    start: date | None
    end: date
    accn: str
    original: float
    corrected: float
    factor: int
    method: str  # "statement" (checked first) or "EPS + history" (if the statement shows no scale)
    evidence: tuple[str, ...]


@dataclass(frozen=True)
class ScaleReview:
    corrections: tuple[ScaleCorrection, ...] = ()
    wrong: dict = None  # Version -> note: wrong scale, a correct filed copy exists
    unresolved: dict = None  # Version -> note: suspect, not enough evidence
    rescaled: dict = None  # Version -> rescaled MetricValue
    needs_statement: tuple[str, ...] = ()  # filings whose statement could settle a case

    def __post_init__(self):
        for name in ("wrong", "unresolved", "rescaled"):
            if getattr(self, name) is None:
                object.__setattr__(self, name, {})


# --- Statement evidence -----------------------------------------------------------


def statement_text(document_html: str) -> str:
    """Plain text of a filed document (tags removed, spaces collapsed)."""
    text = html_lib.unescape(re.sub(r"<[^>]+>", " ", document_html))
    return re.sub(r"\s+", " ", text)


def statement_scale(text: str, value: float) -> tuple[int, str] | None:
    """The scale printed above a share count in a filed statement.

    Finds the number as printed (e.g. "548,126") where the text just before
    it mentions shares, then the nearest "in thousands" / "in millions"
    above it ("shares in thousands" overrides a dollar scale in the same
    header). Returns (factor, quote) only if every such place agrees."""
    number = f"{int(round(value)):,}"
    found: dict[int, str] = {}
    for m in re.finditer(r"(?<![\d,.])" + re.escape(number) + r"(?![\d,]|\.\d)", text):
        if not re.search(r"shares", text[max(0, m.start() - 400):m.start()], re.I):
            continue
        above = text[max(0, m.start() - 2500):m.start()]
        headers = list(re.finditer(r"in (thousands|millions)", above, re.I))
        if not headers:
            continue
        h = headers[-1]
        header = above[max(0, h.start() - 80):h.end() + 80]
        shares_scale = re.search(r"shares (?:are )?in (thousands|millions)", header, re.I)
        word = (shares_scale or h).group(1).lower()
        factor = 1000 if word == "thousands" else 1_000_000
        found.setdefault(factor, f"\"...{above[max(0, h.start() - 60):h.end() + 25].strip()}...\" "
                                 f"above \"...{text[max(0, m.start() - 80):m.end()].strip()}\"")
    if len(found) != 1:
        return None
    return next(iter(found.items()))


# --- The review -------------------------------------------------------------------


def _split_factor_since(filed: date, splits: list[Split]) -> float:
    total = 1.0
    for s in splits:
        if filed <= s.after:
            total *= float(s.factor)
    return total


def review_share_scale(annual: list[MetricValue], named: dict[Key, list[MetricValue]],
                       splits: list[Split], documents: dict[str, str] | None = None) -> ScaleReview:
    """Review every as-filed share-count version (see the module docstring)."""
    documents = documents or {}
    as_filed = [v for v in annual if v.kind in ("reported", "derived")]
    quarterly = {id(v): (fy, q) for (m, fy, q, months), vs in named.items() if months == 3 for v in vs}
    every = as_filed + [v for (m, fy, q, months), vs in named.items() if months == 3 for v in vs]
    by_filing = {(v.metric, v.accn, v.start, v.end): v.value for v in every}
    shares = [v for v in every if v.metric in SHARE_COUNTS]
    label = {id(v): (v.fiscal_year, None) for v in as_filed}
    label.update(quarterly)

    def eps_factor(v: MetricValue) -> int | None:
        """1, 1,000 or 1,000,000: the factor that makes net income / shares match
        the reported EPS of the same filing and period; None if untestable."""
        ni = by_filing.get(("net_income", v.accn, v.start, v.end))
        eps = by_filing.get((EPS_FOR[v.metric], v.accn, v.start, v.end))
        if not ni or eps is None or abs(eps) < MIN_EPS or not v.value:
            return None
        for f in (1, *FACTORS):
            if abs(ni / (v.value * f) - eps) <= EPS_ROUNDING + EPS_SCOPE * abs(eps):
                return f
        return None

    eps = {id(v): eps_factor(v) for v in shares}
    today = {id(v): v.value * _split_factor_since(v.filed, splits) for v in shares}
    periods = defaultdict(list)
    for v in shares:
        periods[v.metric, v.start, v.end].append(v)

    def history_factor(v: MetricValue) -> tuple[int | None, str]:
        fy = label[id(v)][0]
        anchors = [today[id(a)] for a in shares
                   if a.metric == v.metric and (a.start, a.end) != (v.start, v.end)
                   and abs(label[id(a)][0] - fy) <= HISTORY_YEARS and eps[id(a)] == 1]
        if not anchors or not today[id(v)]:
            return None, ""
        typical = statistics.median(anchors)
        return _factor_in(typical / today[id(v)]), f"{len(anchors)} EPS-checked neighbouring values, median {typical:,.0f} (today's split basis)"

    wrong, unresolved, rescaled, corrections, needs = {}, {}, {}, [], []
    for v in shares:
        if eps[id(v)] == 1:
            continue  # passes the EPS check as filed
        hist, hist_note = history_factor(v)
        siblings = {}
        for s in periods[v.metric, v.start, v.end]:
            f = _factor_in(s.value / v.value) if v.value else None
            if f in FACTORS:
                siblings.setdefault(f, s)
        pointers = {f for f in (eps[id(v)], hist, *siblings) if f in FACTORS}
        if not pointers:
            continue  # nothing suggests a scale problem
        fy, q = label[id(v)]
        where = f"FY{fy}" + (f" Q{q}" if q else "")
        if len(pointers) > 1:
            unresolved[_key(v)] = f"scale unresolved: evidence points to different factors {sorted(pointers)}"
            continue
        k = pointers.pop()
        evidence = []
        if eps[id(v)] == k:
            evidence.append(f"EPS check: net income / ({v.value:,} x {k:,}) matches the reported EPS "
                            f"of the same filing and period; as filed it does not")
        if hist == k:
            evidence.append(f"history: {hist_note} is about {k:,}x larger")
        sibling = siblings.get(k)
        # The larger copy is a correct filed copy unless its own EPS check fails.
        correct_copy = sibling is not None and eps.get(id(sibling)) in (1, None)
        if sibling is not None:
            evidence.append(f"another filing ({sibling.accn}) gives {sibling.value:,} for the same period")
        statement = statement_scale(statement_text(documents[v.accn]), v.value) if v.accn in documents else None

        if correct_copy and len(evidence) >= 2:
            wrong[_key(v)] = (f"wrong scale (x{k:,}): " + "; ".join(evidence)
                              + f"; the correct filed copy ({sibling.accn}) is used")
            continue
        if statement is not None and statement[0] == k and eps[id(v)] != 1:
            method = "statement"
            evidence.insert(0, f"the filed statement ({v.accn}) prints it in {WORDS[k]}: {statement[1]}")
        elif statement is not None and statement[0] != k:
            unresolved[_key(v)] = (f"scale unresolved: the statement says {WORDS[statement[0]]}, "
                                   f"other evidence says x{k:,}")
            continue
        elif statement is None and eps[id(v)] == k and hist == k:
            method = "EPS + history"
            if v.accn in documents:
                evidence.append(f"the filed statement ({v.accn}) prints no scale next to this number")
            else:  # check the statement first once it is downloaded (fetch_scale_evidence.py)
                evidence.append("the filed statement was not checked (not downloaded)")
                needs.append(v.accn)
        else:
            unresolved[_key(v)] = (f"scale unresolved ({where}, possibly x{k:,}): "
                                   + ("; ".join(evidence) or "too little evidence")
                                   + ("" if v.accn in documents else "; the filed statement was not checked yet"))
            if v.accn not in documents:
                needs.append(v.accn)
            continue
        corrected = v.value * k
        c = ScaleCorrection(v.metric, fy, q, v.source, v.start, v.end, v.accn, v.value, corrected, k,
                            method, tuple(evidence))
        corrections.append(c)
        rescaled[_key(v)] = replace(v, value=corrected, kind="rescaled", is_default=False,
                                    source=f"{v.source} x {k:,} (reported in {WORDS[k]}; {method})",
                                    inputs=corrected_inputs(v, corrected))
        wrong[_key(v)] = f"wrong scale (x{k:,}), corrected by {method}: " + "; ".join(evidence)
    return ScaleReview(tuple(corrections), wrong, unresolved, rescaled, tuple(dict.fromkeys(needs)))


# --- Applying the review ----------------------------------------------------------


def apply_to_annual(values: list[MetricValue], review: ScaleReview) -> list[MetricValue]:
    """Add rescaled versions and choose share-count defaults again: correct
    filed versions first (latest filed, D008), then rescaled ones; a wrong or
    unresolved version is never the default (the year may have none)."""
    out = list(values)
    for v in values:
        r = review.rescaled.get(_key(v))
        if r is not None and v.kind in ("reported", "derived") and r.fiscal_year == v.fiscal_year:
            out.append(r)
    groups = defaultdict(list)
    for v in out:
        if v.metric in SHARE_COUNTS:
            groups[v.metric, v.fiscal_year].append(v)
    chosen = set()
    for vs in groups.values():
        ok = [v for v in vs if v.kind != "rescaled" and _key(v) not in review.wrong
              and _key(v) not in review.unresolved]
        pool = ok or [v for v in vs if v.kind == "rescaled"]
        if pool:
            chosen.add(id(max(pool, key=lambda v: (v.filed, v.accn, v.end))))
    return [replace(v, is_default=id(v) in chosen) if v.metric in SHARE_COUNTS else v for v in out]


def quarterly_overrides(named: dict[Key, list[MetricValue]], review: ScaleReview
                        ) -> tuple[dict[Key, list[MetricValue]], dict[int, tuple[int, str]]]:
    """Quarterly versions to build from (with rescaled versions added) and trust
    overrides: wrong or unresolved versions get trust 0 (never the default),
    rescaled ones trust 1 (below any correct filed copy)."""
    built: dict[Key, list[MetricValue]] = {}
    trust: dict[int, tuple[int, str]] = {}
    for key, vs in named.items():
        vs = list(vs)
        for v in list(vs):
            k = _key(v)
            if k in review.wrong:
                trust[id(v)] = (0, review.wrong[k])
            elif k in review.unresolved:
                trust[id(v)] = (0, review.unresolved[k])
            if k in review.rescaled:
                r = review.rescaled[k]
                vs.append(r)
                trust[id(r)] = (1, f"rescaled: {r.source}")
        built[key] = vs
    return built, trust
