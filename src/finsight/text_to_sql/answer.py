"""Turn a query result into an answer a person can read (task 3.7).

The code fills a template; no model writes the sentence. Numbers are copied
from the result, never retyped, so formatting cannot change a figure.

Sources are found by looking each result number up among the stored values
(the AI's SQL usually does not select them): a number that matches one stored
value of the row's company and period gets that value's filings. A number that
matches nothing was calculated by the query (a margin, free cash flow) and is
labelled so. A missing value (NULL) is shown as "not available", with the
reason from `missing_values` when we know it, never as zero.

A gap is explained (task 3.8): an empty result, or a "not available" figure,
gets the reason for the asked year, what the filing shows when we checked it,
and the latest year our data does have ("our data stops at fiscal 2021").

    rows -> trace each number -> format by unit -> template by shape -> text
"""

from dataclasses import dataclass, field
from datetime import date, datetime
import re
from decimal import Decimal

from finsight.text_to_sql.ask import Attempt
from finsight.text_to_sql.names import companies_in as _companies_in, years_in as _years_in

MAX_ROWS = 25            # rows shown (and traced); the rest are counted in a note
SCALES = (1, 10**6, 10**9)  # the AI may return millions or billions despite the guide
LABEL_COLUMNS = {"company", "ticker", "short_name", "fiscal_year", "quarter", "period",
                 "period_end", "calendar_year", "calendar_quarter", "metric"}
HIDDEN_COLUMNS = {"cik", "id", "unit", "how", "status", "value_id"}
PERCENT_WORDS = ("margin", "growth", "cagr", "rate", "pct", "percent", "yield", "return_on", "roe", "roa",
                 "roic", "share_of")
TEXT_WORDS = ("reason", "note", "evidence", "tag", "form", "url", "missing", "status", "how")
# The reasons stored in `missing_values`, in words a reader understands
REASONS = {"not reported": "the company did not report it",
           "reported, not in our data": "the company reported it, but our data does not have it",
           "not checked": "not in our data; not yet checked against the filing"}
GAP_LIMIT = 3  # companies, metrics and years explained for an empty result


@dataclass(frozen=True)
class Source:
    form: str
    filed: date
    url: str


@dataclass(frozen=True)
class Traced:
    """A stored value that a result number matched."""
    value_id: int
    cik: int
    metric: str
    label: str
    unit: str
    fiscal_year: int
    period: str          # 'FY' or 'Q1'-'Q4'
    period_end: date
    how: str | None
    status: str          # 'used' unless the query read an older version
    scale: int = 1       # the result showed the value divided by this


@dataclass
class Answer:
    kind: str                         # figures | table | no data | cannot answer | error
    title: str = ""
    lines: list[str] = field(default_factory=list)      # bullet lines (one-row answers)
    table: list[list[str]] = field(default_factory=list)  # header row first (several rows)
    sources: list[Source] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    as_of: str = ""

    def to_text(self) -> str:
        out = [f"**{self.title}**"] if self.title else []
        out += [f"- {line}" for line in self.lines]
        if self.table:
            out.append("| " + " | ".join(self.table[0]) + " |")
            out.append("|" + "---|" * len(self.table[0]))
            out += ["| " + " | ".join(r) + " |" for r in self.table[1:]]
        if self.notes:
            out += [""] + [f"Note: {n}" for n in self.notes]
        if self.sources:
            out += ["", "Sources:"]
            out += [f"[{i}] {s.form} filed {_day(s.filed)}: {s.url}" for i, s in enumerate(self.sources, 1)]
        if self.as_of:
            out += ["", self.as_of]
        return "\n".join(out)


class Lookup:
    """The database questions the answer needs (a fake one is used in tests)."""

    def __init__(self, conn):
        self.conn = conn

    def companies(self) -> list[tuple[int, str, str, str, list[str]]]:
        """(cik, ticker, short_name, name, aliases) for every company."""
        return self.conn.execute("SELECT cik, ticker, short_name, name, aliases FROM companies").fetchall()

    def metric_labels(self) -> dict[str, tuple[str, str]]:
        return {n: (label, unit) for n, label, unit in self.conn.execute("SELECT name, label, unit FROM metrics")}

    def trace(self, value: Decimal, cik: int | None, fiscal_year: int | None,
              period: str | None, period_end: date | None) -> list[Traced]:
        where, args = ["v.value = %s"], [value]
        for col, arg in (("v.cik", cik), ("v.fiscal_year", fiscal_year),
                         ("v.period", period), ("v.period_end", period_end)):
            if arg is not None:
                where.append(f"{col} = %s")
                args.append(arg)
        rows = self.conn.execute(
            "SELECT v.id, v.cik, v.metric, m.label, m.unit, v.fiscal_year, v.period, v.period_end, v.how, v.status"
            " FROM metric_values v JOIN metrics m ON m.name = v.metric WHERE " + " AND ".join(where)
            + " ORDER BY (v.status = 'used') DESC, v.id LIMIT 20", args).fetchall()
        return [Traced(*r) for r in rows]

    def sources(self, value_id: int) -> list[Source]:
        rows = self.conn.execute(
            "SELECT DISTINCT f.form, f.filed, f.url FROM value_sources s JOIN filings f USING (accn)"
            " WHERE s.value_id = %s ORDER BY f.filed", (value_id,)).fetchall()
        return [Source(*r) for r in rows]

    def missing(self, cik: int, metric: str, fiscal_year: int) -> tuple[str, str | None] | None:
        """(reason, evidence) for a known gap, else None."""
        row = self.conn.execute(
            "SELECT reason, evidence FROM missing_values WHERE cik = %s AND metric = %s AND fiscal_year = %s",
            (cik, metric, fiscal_year)).fetchone()
        return (row[0], row[1]) if row else None

    def latest(self, cik: int, metric: str) -> Traced | None:
        """The newest full-year value we store for the company and metric."""
        row = self.conn.execute(
            "SELECT v.id, v.cik, v.metric, m.label, m.unit, v.fiscal_year, v.period, v.period_end, v.how, v.status"
            " FROM metric_values v JOIN metrics m ON m.name = v.metric"
            " WHERE v.cik = %s AND v.metric = %s AND v.period = 'FY' AND v.status = 'used'"
            " ORDER BY v.fiscal_year DESC LIMIT 1", (cik, metric)).fetchone()
        return Traced(*row) if row else None

    def value(self, value_id: int) -> Decimal:
        return self.conn.execute("SELECT value FROM metric_values WHERE id = %s", (value_id,)).fetchone()[0]

    def coverage(self, ciks) -> list[tuple[datetime, date]]:
        return self.conn.execute(
            "SELECT downloaded_at, last_filed FROM company_coverage WHERE cik = ANY(%s)", (list(ciks),)).fetchall()


def build_answer(attempt: Attempt, lookup: Lookup, typed: str | None = None) -> Answer:
    """The readable answer for one attempt; `lookup` reads the database. `typed` is
    what the user typed, when a follow-up was rewritten into `attempt.question`."""
    answer = _answer(attempt, lookup)
    if typed and typed != attempt.question:  # task 3.8: show how a follow-up was read
        answer.notes.insert(0, f'your question was read as "{attempt.question}"')
    if attempt.earlier:  # task 3.8: say that the first try had to be redone
        first = attempt.earlier[0]
        if first.covered:  # a refusal that got a second look (D040)
            fixed = len(attempt.earlier) > 1  # the new query failed once and was fixed
            then = {"rows": "it then wrote a query" + (" (fixed once after an error)" if fixed else ""),
                    "no query": "it refused again", "error": "its query then failed"}[attempt.outcome]
            answer.notes.append(f"the AI first said it could not answer; {first.covered}, "
                                f"so it was asked again and {then}")
        else:
            fixed = "and was corrected automatically" if attempt.outcome != "error" else \
                f"and {attempt.tries - 1} corrected {'try' if attempt.tries == 2 else 'tries'} failed too"
            answer.notes.append(f"the first query failed ({first.error or 'it failed'}) {fixed}")
    return answer


def _answer(attempt: Attempt, lookup: Lookup) -> Answer:
    if attempt.no_query_reason:
        return Answer("cannot answer", "FinSight cannot answer this from its data",
                      lines=[attempt.no_query_reason])
    if attempt.result is None:
        return Answer("error", "Something went wrong", lines=[attempt.error or "unknown error"])
    columns, rows = list(attempt.result.columns), attempt.result.rows
    if not rows:
        return _Builder(lookup, columns, attempt.question).no_rows(attempt.sql or "")
    return _Builder(lookup, columns, attempt.question).build(rows, attempt.result.truncated)


class _Builder:
    def __init__(self, lookup: Lookup, columns: list[str], question: str = ""):
        self.lookup, self.columns = lookup, columns
        companies = lookup.companies()
        self.names = {str(n).lower(): cik for cik, ticker, short, name, aliases in companies
                      for n in (ticker, short, name, cik, *(aliases or []))}
        self.short = {cik: short for cik, _, short, _, _ in companies}
        self.companies = companies
        self.question = question
        self.asked = _companies_in(question, companies)
        self.metrics = lookup.metric_labels()
        self.sources: list[Source] = []
        self.notes: list[str] = []
        self.ciks: set[int] = set()

    def build(self, rows: list[tuple], truncated: bool) -> Answer:
        shown = [c for c in self.columns if c not in HIDDEN_COLUMNS]
        numeric = {c for i, c in enumerate(self.columns) if c in self.metrics
                   or any(isinstance(r[i], Decimal) for r in rows)
                   or (any(w in c.lower() for w in PERCENT_WORDS) and not any(w in c.lower() for w in TEXT_WORDS))}
        body, titles, row_ciks = [], [], []
        for row in rows[:MAX_ROWS]:
            d = dict(zip(self.columns, row))
            cik = self._cik(d)
            if cik is not None:
                self.ciks.add(cik)
            traced = {c: self._trace(c, v, d, cik) for c, v in d.items() if _is_figure(c, v)}
            usd = {t.scale for t in traced.values() if t and t.unit == "USD"}
            usd_row = usd.pop() if len(usd) == 1 else None  # the scale of this row's dollar figures
            cells = []
            for c in shown:
                v = d[c]
                if c in traced:
                    cells.append(self._figure(c, v, traced[c], usd_row))
                elif v is None and c in numeric and c not in LABEL_COLUMNS:
                    cells.append(self._missing(c, d, cik))
                else:
                    cells.append(_plain(v))
            body.append(cells)
            found = [t for t in traced.values() if t]
            one_period = found[0] if found and len({(t.fiscal_year, t.period) for t in found}) == 1 else None
            row_ciks.append(cik)
            titles.append(self._period_title(d, one_period))
            hows = [str(d["how"])] if d.get("how") else [t.how for t in traced.values() if t and t.how]
            if any(h == "calculated: year - 9 months" for h in hows):
                self._note_once("a Q4 figure is calculated as the full year minus the first 9 months "
                                "(companies do not file Q4 on its own)")

        if len(rows) > MAX_ROWS:
            self._note(f"showing the first {MAX_ROWS} of {len(rows)} rows")
        if truncated:
            self._note("the query returned more rows than the limit; the list is cut")
        answer = Answer("table", sources=self.sources, notes=self.notes, as_of=self._as_of())
        if len(body) == 1:
            answer.kind = "figures"
            company = self._company(dict(zip(self.columns, rows[0]))) or self.short.get(row_ciks[0], "")
            answer.title = " | ".join(x for x in (company, titles[0]) if x)
            answer.lines = [f"{_label(c, self.metrics)}: {cell}" for c, cell in zip(shown, body[0])
                            if c not in LABEL_COLUMNS]
        else:
            answer.table = [[_label(c, self.metrics) for c in shown]] + body
        return answer

    def no_rows(self, sql: str) -> Answer:
        """An empty result: say which figures are missing, why, and the latest year we have."""
        lines = ["The database has no rows for this question. That does not mean the value is zero."]
        ciks = sorted(self.asked or _tickers_in(sql, self.companies))[:GAP_LIMIT]
        metrics = [m for m in self.metrics if re.search(rf"(?<!\w){re.escape(m)}(?!\w)", sql)][:GAP_LIMIT]
        years = _years_in(self.question)[:GAP_LIMIT]
        for cik in ciks:
            self.ciks.add(cik)
            for metric in metrics:
                label = self.metrics[metric][0]
                for fy in years:
                    reason, evidence = self._reason(cik, metric, fy)
                    if reason:
                        lines.append(f"{self.short[cik]}, {label.lower()}, fiscal {fy}: {reason}")
                    if evidence:
                        lines.append(f"What the filing shows: {evidence}")
                latest = self._latest(cik, metric, min(years) if years else None)
                if latest:
                    lines.append(latest)
        return Answer("no data", "No figures found", lines=lines, sources=self.sources, notes=self.notes,
                      as_of=self._as_of())

    def _reason(self, cik: int, metric: str, fy: int) -> tuple[str | None, str | None]:
        known = self.lookup.missing(cik, metric, fy)
        if not known:
            return None, None
        reason, evidence = known
        evidence = re.sub(r"\s*\(AUDIT [A-Z]?\d+\)", "", evidence).strip() if evidence else None
        return REASONS.get(reason, reason), evidence or None

    def _latest(self, cik: int, metric: str, before: int | None) -> str | None:
        """'The latest X for Y in our data is fiscal 2021: $32,888 million [1]', or
        'none at all'; None when our data has later years than the one asked."""
        label = self.metrics[metric][0].lower()
        t = self.lookup.latest(cik, metric)
        if t is None:
            return f"Our data has no {label} for {self.short[cik]} in any year."
        if before is not None and t.fiscal_year >= before:
            return None
        refs = []
        for s in self.lookup.sources(t.value_id):
            if s not in self.sources:
                self.sources.append(s)
            refs.append(self.sources.index(s) + 1)
        mark = "".join(f"[{r}]" for r in refs)
        value = _format(self.lookup.value(t.value_id), t.unit)
        return f"The latest {label} for {self.short[cik]} in our data is fiscal {t.fiscal_year}: {value} {mark}".strip()

    # -- tracing -----------------------------------------------------------

    def _trace(self, column: str, value, d: dict, cik: int | None) -> Traced | None:
        if cik is None:  # without the company, a matching number could be a coincidence
            return None
        fy = d.get("fiscal_year") if isinstance(d.get("fiscal_year"), int) else None
        quarter = d.get("quarter")
        period = f"Q{quarter}" if isinstance(quarter, int) else None
        if period is None and fy is not None and "quarter" not in d:
            period = "FY"
        end = d.get("period_end") if isinstance(d.get("period_end"), date) else None
        tries = [(scale, fy, period, end, False) for scale in SCALES]
        if fy is not None:  # another year of a metric the column names, e.g. "total_assets_prior_year"
            tries.append((1, None, None, None, True))
        for scale, fy, period, end, must_name in tries:
            found = self.lookup.trace(Decimal(value) * scale, cik, fy, period, end)
            if must_name:
                found = [t for t in found if t.metric in column or t.metric == d.get("metric")]
            pick = _pick(found, column, d.get("metric"))
            if pick:
                return Traced(**{**pick.__dict__, "scale": scale})
        return None

    def _figure(self, column: str, value, t: Traced | None, usd_row: int | None) -> str:
        if t is None:  # calculated by the query
            self._note_once("numbers without a source mark are not stored figures: "
                            "the query calculated them from the figures shown")
            return _format_calculated(column, Decimal(value), usd_row)
        refs = []
        for s in self.lookup.sources(t.value_id):
            if s not in self.sources:
                self.sources.append(s)
            refs.append(self.sources.index(s) + 1)
        if t.how and t.how.startswith("split adjusted"):
            self._note_once("per-share values and share counts are adjusted for later stock splits")
        if t.status != "used":
            self._note_once(f"a figure is an earlier version of the number ({t.status}), "
                            "not the latest one reported")
        mark = "".join(f"[{r}]" for r in refs)
        return f"{_format(Decimal(value) * t.scale, t.unit)} {mark}".strip()

    def _missing(self, column: str, d: dict, cik: int | None) -> str:
        metric = column if column in self.metrics else d.get("metric")
        fy = d.get("fiscal_year")
        if cik is None or metric not in self.metrics or not isinstance(fy, int):
            return "not available"
        reason, evidence = self._reason(cik, metric, fy)
        label = self.metrics[metric][0].lower()
        if evidence:
            self._note_once(f"{self.short[cik]} fiscal {fy} {label}, what the filing shows: {evidence}")
        latest = self._latest(cik, metric, fy)
        if latest:
            self._note_once(latest)
        return f"not available ({reason})" if reason else "not available"

    # -- labels ------------------------------------------------------------

    def _cik(self, d: dict) -> int | None:
        """The row's company; else the one company the question names; else None."""
        for c in ("cik", "ticker", "short_name", "company"):
            v = d.get(c)
            if v is not None and str(v).lower() in self.names:
                return self.names[str(v).lower()]
        return next(iter(self.asked)) if len(self.asked) == 1 else None

    def _company(self, d: dict) -> str:
        return _plain(d.get("short_name") or d.get("company") or d.get("ticker") or "")

    def _period_title(self, d: dict, t: Traced | None) -> str:
        fy = d.get("fiscal_year", t.fiscal_year if t else None)
        quarter = d.get("quarter")
        if quarter is None and t and t.period != "FY" and "fiscal_year" not in d:
            quarter = int(t.period[1])
        end = d.get("period_end", t.period_end if t else None)
        if fy is None:
            return f"calendar {d['calendar_year']}" if d.get("calendar_year") else ""
        if quarter:
            text = f"Q{quarter} fiscal {fy}"
            return f"{text} (quarter ended {_day(end)})" if isinstance(end, date) else text
        text = f"fiscal {fy}"
        return f"{text} (year ended {_day(end)})" if isinstance(end, date) else text

    def _as_of(self) -> str:
        cov = self.lookup.coverage(self.ciks) if self.ciks else []
        if not cov:
            return ""
        downloaded = sorted({d.date() if isinstance(d, datetime) else d for d, _ in cov})
        newest = max(f for _, f in cov)
        when = _day(downloaded[0]) if len(downloaded) == 1 else f"{_day(downloaded[0])} to {_day(downloaded[-1])}"
        return f"Data as of {when} (SEC download); newest filing in our data: {_day(newest)}."

    def _note(self, text: str):
        self.notes.append(text)

    def _note_once(self, text: str):
        if text not in self.notes:
            self.notes.append(text)


# -- helpers ---------------------------------------------------------------

def _tickers_in(sql: str, companies) -> set[int]:
    """Companies a query names by ticker ('MSFT') or name pattern ('microsoft%')."""
    found = set()
    for cik, ticker, short, name, aliases in companies:
        for n in (ticker, short):
            if n and re.search(rf"'%?{re.escape(n)}%?'", sql, re.IGNORECASE):
                found.add(cik)
    return found


def _is_figure(column: str, value) -> bool:
    """A number to trace and format: decimals, not labels such as years or quarters."""
    return isinstance(value, Decimal) and column not in LABEL_COLUMNS | HIDDEN_COLUMNS


def _pick(found: list[Traced], column: str, metric_col) -> Traced | None:
    """One stored value, or None when the match is ambiguous.

    The latest version ('used') beats older copies of the same number, and a
    year-end balance (FY) beats the same balance stored as Q4."""
    used = [t for t in found if t.status == "used"] or found
    best: dict[tuple, Traced] = {}
    for t in used:
        key = (t.cik, t.metric, t.period_end)
        if key not in best or (t.period == "FY" and best[key].period != "FY"):
            best[key] = t
    candidates = list(best.values())
    if len(candidates) == 1:
        return candidates[0]
    named = [t for t in candidates if t.metric in (column, metric_col) or t.metric in column]
    return named[0] if len(named) == 1 else None


def _label(column: str, metrics: dict) -> str:
    """Readable column name; unit suffixes go, since every value shows its unit."""
    if column in metrics:
        return metrics[column][0]
    bare = re.sub(r"_(usd_m|usd_bn|usd_b|usd|m|bn|b|pct|percent|pts)$", "", column)
    if bare in metrics:
        return metrics[bare][0]
    return bare.replace("_", " ").strip().capitalize()


def _format(x: Decimal, unit: str) -> str:
    if unit == "USD":
        return _money(x)
    if unit == "USD/shares":  # split-adjusted values can have more than 2 decimals
        return f"${x:,.2f} per share" if x == round(x, 2) else f"${x:,.4f} per share"
    if unit == "shares":
        return f"{x:,.0f} shares"
    return _number(x)


def _format_calculated(column: str, x: Decimal, usd_scale: int | None) -> str:
    """A number the query calculated: our guide asks for fractions, so margin-style
    names are shown as percentages; in a row whose stored figures are dollars, a
    large number (or one in a column named in dollars) is dollars at the same scale."""
    name = column.lower()
    if name.endswith(("_pct", "_percent", "_pts")):  # already in percent (or percentage points)
        return f"{_number(x)}{' points' if name.endswith('_pts') else '%'}"
    if any(w in name for w in PERCENT_WORDS) and abs(x) <= 10:
        return f"{x * 100:,.1f}%"
    if name.endswith(("_usd_bn", "_usd_b")):
        return f"{'-' if x < 0 else ''}${_number(abs(x))} billion"
    if name.endswith("_usd_m"):
        return f"{'-' if x < 0 else ''}${_number(abs(x))} million"
    if usd_scale and (abs(x) * usd_scale >= 10**6 or "usd" in name):
        return _money(x * usd_scale)
    return _number(x)


def _money(x: Decimal) -> str:
    """Dollars in millions where that loses nothing; otherwise every dollar."""
    sign = "-" if x < 0 else ""
    x = abs(x)
    if x >= 10**6 and x % 10**5 == 0:
        m = x / 10**6
        return f"{sign}${m:,.0f} million" if m == m.to_integral_value() else f"{sign}${m:,.1f} million"
    return f"{sign}${x:,.0f}" if x == x.to_integral_value() else f"{sign}${x:,.2f}"


def _number(x: Decimal) -> str:
    if x == x.to_integral_value():
        return f"{x:,.0f}"
    return f"{x:,.4g}" if abs(x) < 1000 else f"{x:,.2f}".rstrip("0").rstrip(".")


def _plain(v) -> str:
    if v is None:
        return ""
    if isinstance(v, date):
        return _day(v)
    return str(v)


def _day(d) -> str:
    if isinstance(d, datetime):
        d = d.date()
    return d.strftime("%b %-d, %Y") if isinstance(d, date) else str(d)
