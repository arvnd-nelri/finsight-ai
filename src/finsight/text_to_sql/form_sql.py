"""Code writes the SQL for a checked form (task 3.10, D041). No model here.

Every name that reaches the SQL comes from a fixed list (tickers, stored
metrics, CALCULATED below), never from the model's free text. The relative
periods ("latest year", "last 5 years") are looked up first, so the query
itself names plain years and is easy to read.
"""

import re
from dataclasses import dataclass, field, replace

# Figures calculated from stored ones: SQL, with the stored inputs shown next to
# it. avg_x is the mean of this and the previous year-end balance. Definitions
# follow guide.md ("Calculations").
CALCULATED = {
    "gross_margin": "gross_profit / nullif(revenue, 0)",
    "operating_margin": "operating_income / nullif(revenue, 0)",
    "net_margin": "net_income / nullif(revenue, 0)",
    "free_cash_flow": "operating_cash_flow - capex",
    "free_cash_flow_margin": "(operating_cash_flow - capex) / nullif(revenue, 0)",
    "total_debt": "short_term_debt + long_term_debt",
    "net_debt": "short_term_debt + long_term_debt - cash - short_term_investments",
    "debt_to_equity": "case when total_equity > 0 then (short_term_debt + long_term_debt) / total_equity end",
    "current_ratio": "current_assets / nullif(current_liabilities, 0)",
    "quick_ratio": "(cash + short_term_investments + accounts_receivable) / nullif(current_liabilities, 0)",
    "working_capital": "current_assets - current_liabilities",
    "cash_returned_to_shareholders": "dividends_paid + share_buybacks",
    "dividend_payout_rate": "case when net_income > 0 then dividends_paid / net_income end",
    "effective_tax_rate": "case when pretax_income > 0 then income_tax / pretax_income end",
    "interest_coverage": "operating_income / nullif(interest_expense, 0)",
    "return_on_assets": "net_income / nullif(avg_total_assets, 0)",
    "return_on_equity": "case when avg_total_equity > 0 then net_income / avg_total_equity end",
    "asset_turnover": "revenue / nullif(avg_total_assets, 0)",
    "inventory_turnover": "cost_of_revenue / nullif(avg_inventory, 0)",
    "days_sales_outstanding": "365 * avg_accounts_receivable / nullif(revenue, 0)",
    "days_payable_outstanding": "365 * avg_accounts_payable / nullif(cost_of_revenue, 0)",
    "days_inventory_outstanding": "365 * avg_inventory / nullif(cost_of_revenue, 0)",
}
DOLLARS = {"free_cash_flow", "total_debt", "net_debt", "working_capital", "cash_returned_to_shareholders"}
PERCENTS = {"gross_margin", "operating_margin", "net_margin", "free_cash_flow_margin", "dividend_payout_rate",
            "effective_tax_rate", "return_on_assets", "return_on_equity"}
ADDABLE = {"free_cash_flow", "cash_returned_to_shareholders"}  # calculated figures that add up over periods
MAX_WIDE = 12  # years side by side in a growth answer; longer spans show the two ends


class CannotBuild(ValueError):
    """The form asks for something this code has no query for; free SQL takes over."""


@dataclass(frozen=True)
class Condition:
    """One test a company must pass (conditions.py reads it from the question)."""
    figure: str
    op: str                # > >= < <=
    value: str             # a number (dollars, or a fraction for percentages), or another figure
    divide_by: str = ""    # the figure as a share of this one
    change: str = ""       # "percent" or "amount": the change over the period, not the level

    def __str__(self) -> str:
        return (f"{self.figure}{f' / {self.divide_by}' if self.divide_by else ''}{' change' if self.change else ''}"
                f" {self.op} {self.value}")


@dataclass(frozen=True)
class Form:
    """A question, read. Years and quarters are 0 when not given."""
    companies: tuple[str, ...] = ()   # tickers; ("ALL",) = every company
    figures: tuple[str, ...] = ()     # stored metrics or CALCULATED names
    divide_by: str = ""               # figure / divide_by, for a share not in CALCULATED
    task: str = "values"
    period: str = "fiscal_years"
    from_year: int = 0
    to_year: int = 0
    from_quarter: int = 0
    to_quarter: int = 0
    n: int = 0
    answerable: bool = True
    asks_why: bool = False
    conditions: tuple[Condition, ...] = ()  # only companies that pass all of them are listed
    every_year: bool = False                # ... in every year of the span
    per_year: bool = False                  # a growth condition is about the average year


@dataclass(frozen=True)
class Catalog:
    """What the database has: tickers, stored metrics, and which of them add up over quarters."""
    tickers: tuple[str, ...]
    metrics: tuple[str, ...]
    flows: frozenset[str] = field(default_factory=frozenset)


def load_db_catalog(conn) -> Catalog:
    from finsight.catalog import load_catalog
    stored = {n for (n,) in conn.execute("SELECT name FROM metrics").fetchall()}
    return Catalog(tuple(t for (t,) in conn.execute("SELECT ticker FROM companies ORDER BY short_name").fetchall()),
                   tuple(sorted(stored)),
                   frozenset(m.name for m in load_catalog().values()
                             if m.name in stored and m.period_type == "duration" and m.subtractable))


def inputs(figure: str) -> list[str]:
    """The stored figures a calculated one is made of, in order; for an average
    balance, both year-ends."""
    words = re.findall(r"[a-z_]+", CALCULATED.get(figure, ""))
    out = []
    for w in dict.fromkeys(w for w in words if w not in ("nullif", "case", "when", "then", "end")):
        out += [w[4:], f"{w[4:]}_prior_year"] if w.startswith("avg_") else [w]
    return out


def _in(tickers) -> str:
    return "ticker in (" + ", ".join(f"'{t}'" for t in tickers) + ")"


class _Columns:
    """The figure columns of the query: name -> SQL, main figures and their inputs apart."""

    def __init__(self, f: Form, cat: Catalog):
        known = set(cat.metrics) | set(CALCULATED)
        if not f.figures or any(x not in known for x in (*f.figures, *([f.divide_by] if f.divide_by else []))):
            raise CannotBuild("no known figure")
        self.main, self.extra = {}, {}
        for x in f.figures:
            top = CALCULATED.get(x, x)
            if f.divide_by and x != f.divide_by:
                bottom = CALCULATED.get(f.divide_by, f.divide_by)
                self.main[f"{x}_share_of_{f.divide_by}"] = f"({top}) / nullif({bottom}, 0)"
                for y in (x, f.divide_by):
                    self.extra[y] = CALCULATED.get(y, y)
            elif not f.divide_by:
                self.main[x] = top
                self.extra |= {i: i for i in inputs(x)}
        if not self.main:
            raise CannotBuild("a figure divided by itself")
        self.extra = {k: v for k, v in self.extra.items() if k not in self.main}
        self.averaged = sorted({w for e in self.all.values() for w in re.findall(r"avg_([a-z_]+)", e)})
        self.flows = cat.flows
        self.flows_only = all(k in cat.flows for k in self.main)

    @property
    def all(self) -> dict[str, str]:
        return self.main | self.extra

    def sql(self) -> str:
        return ", ".join(k if k == v else f"{v} as {k}" for k, v in self.all.items())

    def needed(self) -> list[str]:
        """Stored columns that must have a value for the main figure to exist."""
        first = next(iter(self.main.values()))
        words = re.findall(r"[a-z_]+", first)
        return list(dict.fromkeys(w.removeprefix("avg_") for w in words
                                  if w not in ("nullif", "case", "when", "then", "end")))


def _source(cols: _Columns, view: str) -> str:
    if not cols.averaged:
        return view
    prior = ", ".join(f"case when lag(fiscal_year) over w = fiscal_year - 1 then lag({m}) over w end as {m}_prior_year"
                      for m in cols.averaged)
    avgs = ", ".join(f"({m} + {m}_prior_year) / 2 as avg_{m}" for m in cols.averaged)
    return (f"(select *, {avgs} from (select *, {prior} from {view}"
            " window w as (partition by cik order by fiscal_year)) p) v")


def _latest(conn, cols: _Columns, tickers, quarterly: bool) -> dict[str, int]:
    """ticker -> latest fiscal year (or year * 4 + quarter) that has the main figure."""
    when, view = ("fiscal_year * 4 + quarter", "quarterly_wide") if quarterly else ("fiscal_year", "annual_wide")
    have = " and ".join(f"{c} is not null" for c in cols.needed())
    return dict(conn.execute(f"select ticker, max({when}) from {view} where {_in(tickers)} and {have}"
                             " group by ticker").fetchall())


def build_sql(f: Form, cat: Catalog, conn) -> str:
    """One read-only query for the form, or CannotBuild."""
    tickers = list(cat.tickers) if "ALL" in f.companies else list(dict.fromkeys(f.companies))
    if not tickers or any(t not in cat.tickers for t in tickers):
        raise CannotBuild("no known company")
    if f.conditions:
        return _screen(f, cat, conn).sql()
    cols = _Columns(f, cat)
    if f.task == "first_reported":
        return _first_reported(f, cat, tickers)
    if f.period in ("quarters", "latest_quarter", "last_n_quarters"):
        return _quarters(f, cols, tickers, conn)
    if f.period == "calendar_years":
        return _calendar(f, cols, tickers, conn)
    if f.period == "latest_year" and f.task in ("rank", "rank_growth") and len(tickers) > 1:
        return _own_latest(f, cols, tickers, conn)
    if f.period in ("latest_year", "last_n_years"):
        latest = _latest(conn, cols, tickers, False)
        if not latest:
            raise CannotBuild("no year has this figure")
        n = max(1, f.n) if f.period == "last_n_years" else 1
        if f.task in ("growth", "rank", "rank_growth", "yearly_growth") or len(set(latest.values())) == 1:
            # one common year, so the companies are compared over the same span
            last = min(latest.values()) if len(tickers) <= 3 else _common(latest)
            back = max(n - 1, 1) if f.task == "growth" else n - 1
            f = replace(f, period="fiscal_years", from_year=last - back, to_year=last)
        else:
            where = " or ".join(f"ticker = '{t}' and fiscal_year between {y - n + 1} and {y}" for t, y in latest.items())
            return _by_task(f, cols, _source(cols, "annual_wide"), f"({where})", "fiscal_year")
    return _fiscal(f, cols, tickers)


def _own_latest(f: Form, cols: _Columns, tickers, conn) -> str:
    """Companies compared on each one's own newest fiscal year: NVIDIA's can be 2026
    while Apple's is 2025. A figure missing in that year stays empty; an older one
    is never put in its place."""
    years: dict[int, list[str]] = {}
    for t, y in conn.execute(f"select ticker, max(fiscal_year) from annual_wide where {_in(tickers)}"
                             " and revenue is not null group by ticker order by ticker").fetchall():
        years.setdefault(y, []).append(t)
    if not years:
        raise CannotBuild("no year has this figure")
    where = "\n  or ".join(f"fiscal_year = {y} and {_in(years[y])}" for y in sorted(years, reverse=True))
    src, first, labels = _source(cols, "annual_wide"), next(iter(cols.main)), "short_name, fiscal_year, period_end"
    if f.task == "rank":
        return f"select {labels}, {cols.sql()}\nfrom {src}\nwhere {where}\norder by {first} desc nulls last"
    if any(c not in DOLLARS and c in CALCULATED or "_share_of_" in c for c in cols.main):
        raise CannotBuild("ranking by the change of a ratio")
    picks, out = [], []
    for c, expr in cols.main.items():
        picks += [f"{expr} as {c}", f"case when lag(fiscal_year) over w = fiscal_year - 1 then lag({expr}) over w end"
                                    f" as {c}_prior_year"]
        out += [c, f"{c}_prior_year", f"{c} - {c}_prior_year as {c}_change",
                f"case when {c}_prior_year > 0 then ({c} - {c}_prior_year) / {c}_prior_year end as {c}_growth"]
    return (f"select {labels}, {', '.join(out)}\nfrom (select ticker, {labels}, " + ",\n  ".join(picks)
            + f"\nfrom {src}\nwindow w as (partition by cik order by fiscal_year)) t\nwhere {where}"
            f"\norder by {first}_growth desc nulls last")


@dataclass(frozen=True)
class _Screen:
    """Every company's figures (`inner`) and the tests that decide who is listed."""
    inner: str
    tests: list[tuple[str, str]]  # (column, what it must be)
    order: str
    periods: int = 0              # > 0: the tests must hold in each of this many years

    def sql(self) -> str:
        where = " and ".join(f"{column} {must}" for column, must in self.tests)
        if self.periods:
            return (f"with f as (\n{self.inner}\n)\nselect * from f\nwhere short_name in (select short_name from f"
                    f" group by short_name\n  having bool_and(coalesce({where}, false)) and count(*) = {self.periods})"
                    f"\norder by {self.order}")
        return f"select * from (\n{self.inner}\n) t\nwhere {where}\norder by {self.order}"


def _screen(f: Form, cat: Catalog, conn) -> _Screen:
    """The query for a form with conditions. Levels and changes need different queries
    (one row per year, or the two ends side by side); a question with both joins them."""
    groups: dict[tuple[str, bool], list[str]] = {}
    for c in f.conditions:
        if c.change not in ("", "percent", "amount"):
            raise CannotBuild("a condition in percentage points")
        names = groups.setdefault((c.divide_by, bool(c.change)), [])
        names += [x for x in (c.figure, *([] if _is_number(c.value) else [c.value])) if x not in names]
    covered = {x for (whole, _), names in groups.items() for x in (*names, whole)}
    rest = [x for x in f.figures if x not in covered]
    if rest:  # figures to show that no condition is about, e.g. "rank by revenue those with..."
        key = (f.divide_by, False)
        groups[key] = rest + groups.get(key, [])
    changes = any(change for _, change in groups)
    own = f.period == "latest_year" and ("ALL" in f.companies or len(f.companies) > 1)
    if own:  # each company's own newest year (_own_latest)
        f = replace(f, task="rank", from_year=0, to_year=0)
    elif f.period in ("latest_year", "last_n_years"):  # one common span for every part
        tickers = list(cat.tickers) if "ALL" in f.companies else list(f.companies)
        latest = [_latest(conn, _Columns(replace(f, figures=tuple(names), divide_by=whole), cat), tickers, False)
                  for (whole, _), names in groups.items()]
        if not all(latest):
            raise CannotBuild("no year has this figure")
        last = min(min(x.values()) if len(tickers) <= 3 else _common(x) for x in latest)
        n = max(1, f.n) if f.period == "last_n_years" else 1
        f = replace(f, period="fiscal_years", from_year=last - n + 1, to_year=last)
    every = f.every_year and f.period == "fiscal_years" and f.from_year < f.to_year
    if len(groups) > 1 and not own and (every or f.period != "fiscal_years" or not changes and f.from_year != f.to_year):
        raise CannotBuild("several kinds of conditions over several periods")

    parts, tests = [], []
    for (whole, change), names in sorted(groups.items(), key=lambda g: not g[0][1]):  # changes first
        level = f.task if f.task in ("average", "total") else "rank"
        part = replace(f, figures=tuple(names), divide_by=whole, conditions=(),
                       task=("yearly_growth" if every else "rank_growth") if change else level)
        if changes and not change:
            part = replace(part, from_year=f.to_year)  # the level at the end of the change
        body, _, order = build_sql(part, cat, conn).rpartition("\norder by ")
        rename = f"_{f.to_year}" if changes and not change and not own else ""
        parts.append((body, order, rename))
        for c in f.conditions:
            if (c.divide_by, bool(c.change)) != (whole, change):
                continue
            column = f"{c.figure}_share_of_{whole}" if whole else c.figure
            if change:
                span = f.to_year - f.from_year
                column += "_change" if c.change == "amount" else \
                    "_growth_per_year" if f.per_year and span >= 2 and not every else "_growth"
                if every and c.change == "amount":
                    raise CannotBuild("a change in dollars in every year")
            elif level != "rank":
                column += f"_{level}"
            tests.append((column + rename, f"{c.op} {c.value if _is_number(c.value) else c.value + rename}"))
    inner, order, _ = parts[0]
    if any(c.value.startswith("-") for c in f.conditions):  # a fall: the biggest first
        order = order.replace(" desc nulls last", "")
    if len(parts) > 1:
        seen, picks, joins = _names(conn, inner), ["g0.*"], [f"({inner}) g0"]
        for i, (body, _, rename) in enumerate(parts[1:], 1):
            new = {x + rename: x for x in _names(conn, body)
                   if x not in ("short_name", "fiscal_year", "period_end") and x + rename not in seen}
            seen += list(new)
            picks += [f"g{i}.{x}" + (f" as {name}" if name != x else "") for name, x in new.items()]
            joins.append(f"({body}) g{i} using (short_name)")
        inner = f"select {', '.join(picks)}\nfrom " + "\njoin ".join(joins)
    return _Screen(inner, tests, order, f.to_year - f.from_year + 1 if every else 0)


def _is_number(value: str) -> bool:
    return re.fullmatch(r"-?\d+(\.\d+)?", value) is not None


def _names(conn, sql: str) -> list[str]:
    return [c.name for c in conn.execute(f"select * from ({sql}) x limit 0").description]


def unchecked(f: Form, cat: Catalog, conn) -> tuple[list[str], list[str]]:
    """Companies a condition could not be tested on: (figure missing, no growth
    percentage because the start was not above zero)."""
    s = _screen(f, cat, conn)
    tickers = cat.tickers if "ALL" in f.companies else f.companies
    everyone = {n for (n,) in conn.execute(f"select short_name from companies where {_in(tickers)}").fetchall()}
    fn = "bool_or" if s.periods else "bool_and"
    has = _names(conn, s.inner)

    def without(columns) -> set[str]:
        null = " or ".join(f"{fn}({c} is null)" for c in columns)
        return {n for (n,) in conn.execute(f"select short_name from ({s.inner}) t group by short_name having {null}")}

    columns = [c for c, _ in s.tests] + [v.split()[1] for _, v in s.tests if not _is_number(v.split()[1])]
    seen = {n for (n,) in conn.execute(f"select distinct short_name from ({s.inner}) t")}
    null = without(columns)
    changes = {re.sub(r"_growth(_per_year)?$", "_change", c) for c in columns}
    missing = without([c for c in changes if c in has]) if changes != set(columns) and not s.periods else null
    return sorted(everyone - seen | missing), sorted(null - missing)


def stale(f: Form, cat: Catalog, conn) -> list[tuple[str, int, int]]:
    """For "latest" and "last N years": (company, newest year with the figure, newest
    year in our data) where the figure stops early, so old years are never shown as new."""
    if f.period not in ("latest_year", "last_n_years") or "ALL" in f.companies or not f.companies:
        return []
    have = _latest(conn, _Columns(f, cat), f.companies, False)
    rows = conn.execute(f"select ticker, short_name, max(fiscal_year) from annual_wide where {_in(f.companies)}"
                        " and revenue is not null group by ticker, short_name").fetchall()
    return [(name, have[t], newest) for t, name, newest in rows if t in have and have[t] < newest]


def _common(latest: dict[str, int]) -> int:
    """For many companies: the newest year most of them have."""
    years = sorted(latest.values())
    return years[len(years) // 3]


def _span(f: Form) -> tuple[int, int]:
    a, b = f.from_year or f.to_year, f.to_year or f.from_year
    if not a:
        raise CannotBuild("no year")
    return min(a, b), max(a, b)


def _fiscal(f: Form, cols: _Columns, tickers) -> str:
    a, b = _span(f)
    src = _source(cols, "annual_wide")
    if f.task in ("growth", "rank_growth"):
        a = a - 1 if a == b else a
        if any(c not in DOLLARS and c in CALCULATED or "_share_of_" in c for c in cols.main):
            if f.task == "rank_growth":
                raise CannotBuild("ranking by the change of a ratio")
            return _ratio_change(cols, src, f"{_in(tickers)} and fiscal_year between {a} and {b}", a)
        years = list(range(a, b + 1)) if b - a < MAX_WIDE and f.task == "growth" else [a, b]
        points = [(str(y), f"fiscal_year = {y}") for y in years]
        return _wide(f, cols, src, _in(tickers), points, b - a)
    return _by_task(f, cols, src, f"{_in(tickers)} and fiscal_year between {a} and {b}", "fiscal_year")


def _by_task(f: Form, cols: _Columns, src: str, where: str, when: str) -> str:
    """One row per company and period: values, yearly growth, average, total or rank."""
    labels = f"short_name, {when}, period_end"
    first = next(iter(cols.main))
    base = f"select {labels}, {cols.sql()}\nfrom {src}\nwhere {where}"
    if f.task == "rank":
        return f"{base}\norder by {when} desc, {first} desc nulls last"
    if f.task in ("average", "total"):
        if f.task == "total" and not all(c in cols.flows or c in ADDABLE for c in cols.main):
            raise CannotBuild("this figure cannot be added up over periods")
        fn = "avg" if f.task == "average" else "sum"
        # no total or average when a period is missing: a partial sum would mislead
        out = ", ".join(f"case when count({c}) over s = count(*) over s then {fn}({c}) over s end as {c}_{f.task}"
                        for c in cols.main)
        return f"select *, {out}\nfrom ({base}) t\nwindow s as (partition by short_name)\norder by short_name, period_end"
    if f.task == "yearly_growth":
        out = []
        for c in cols.main:
            if c in CALCULATED and c not in DOLLARS or "_share_of_" in c:
                pts = ("* 100", "_change_pts") if c in PERCENTS or "_share_of_" in c else ("", "_change")
                out.append(f"({c} - lag({c}) over w){pts[0]} as {c}{pts[1]}")
            else:
                out.append(f"case when lag({c}) over w > 0 then {c} / lag({c}) over w - 1 end as {c}_growth")
        # the year before the span is read too, so the first year has its growth
        wider = re.sub(r"between (\d+)", lambda m: f"between {int(m[1]) - 1}", where)
        inner = f"select {labels}, {cols.sql()}\nfrom {src}\nwhere {wider}"
        keep = re.search(r"between (\d+)", where)
        return (f"select * from (select t.*, {', '.join(out)}\nfrom ({inner}) t\n"
                f"window w as (partition by short_name order by period_end)) g\n"
                f"where fiscal_year >= {keep[1] if keep else 0}\norder by short_name, period_end")
    return f"{base}\norder by short_name, period_end"


def _ratio_change(cols: _Columns, src: str, where: str, start: int) -> str:
    """A ratio over a span: one row per year, with the change since the first year."""
    out = []
    for c in cols.main:
        pct = c in PERCENTS or "_share_of_" in c
        out.append(f"({c} - first_value({c}) over w){' * 100' if pct else ''} as {c}_change{'_pts' if pct else ''}")
    return (f"select t.*, {', '.join(out)}  -- change since fiscal {start}\n"
            f"from (select short_name, fiscal_year, period_end, {cols.sql()}\nfrom {src}\nwhere {where}) t\n"
            "window w as (partition by short_name order by period_end)\norder by short_name, period_end")


def _wide(f: Form, cols: _Columns, src: str, where: str, points: list[tuple[str, str]], years: int) -> str:
    """One row per company: the figure at each point, then the change over the span."""
    picks, out = [], []
    figures = dict(cols.main)
    for c, expr in figures.items():
        picks += [f"max(case when {cond} then {expr} end) as {c}_{name}" for name, cond in points]
        a, b = f"{c}_{points[0][0]}", f"{c}_{points[-1][0]}"
        out += [f"{b} - {a} as {c}_change", f"case when {a} > 0 then ({b} - {a}) / {a} end as {c}_growth"]
        if years >= 2:
            out.append(f"case when {a} > 0 and {b} > 0 then power({b} / {a}, 1.0 / {years}) - 1 end as {c}_growth_per_year")
    first = next(iter(figures))
    order = f"{first}_growth desc nulls last" if f.task == "rank_growth" else "short_name"
    return (f"select *, {', '.join(out)}\nfrom (select short_name, " + ",\n  ".join(picks)
            + f"\nfrom {src}\nwhere {where}\ngroup by short_name) t\norder by {order}")


def _quarters(f: Form, cols: _Columns, tickers, conn) -> str:
    if cols.averaged:
        raise CannotBuild("average balances are defined for full years only")
    src, idx = "quarterly_wide", "fiscal_year * 4 + quarter"
    q1, q2 = f.from_quarter or 1, f.to_quarter or f.from_quarter or 4
    if f.period == "quarters":
        a, b = _span(f)
        lo, hi = a * 4 + q1, b * 4 + q2
        same = f.from_quarter and q1 == q2
    else:
        latest = _latest(conn, cols, tickers, True)
        if not latest:
            raise CannotBuild("no quarter has this figure")
        n = max(1, f.n) if f.period == "last_n_quarters" else 1
        hi = min(latest.values())
        if len(set(latest.values())) > 1 and f.task in ("values", "total", "average"):
            where = " or ".join(f"ticker = '{t}' and {idx} between {y - n + 1} and {y}" for t, y in latest.items())
            return _by_task(f, cols, src, f"({where})", "fiscal_year, quarter")
        lo, same = hi - n + 1, n == 1
    if f.task in ("growth", "rank_growth"):
        if not all(c in DOLLARS or c not in CALCULATED for c in cols.main) or f.divide_by:
            if not same:
                raise CannotBuild("change of a ratio across different quarters")
            q, y = (hi - 1) % 4 + 1, (hi - 1) // 4
            first = (lo - 1) // 4 if lo != hi else y - 1
            return _ratio_change(cols, src, f"{_in(tickers)} and quarter = {q} and fiscal_year between {first} and {y}",
                                 first).replace("fiscal_year, period_end", "fiscal_year, quarter, period_end", 1)
        lo = hi - 4 if lo == hi else lo  # one quarter: against the same quarter a year earlier
        points = [(f"q{(i - 1) % 4 + 1}_{(i - 1) // 4}", f"{idx} = {i}") for i in (lo, hi)]
        return _wide(f, cols, src, _in(tickers), points, (hi - lo) // 4 if (hi - lo) % 4 == 0 else 0)
    if f.task == "yearly_growth":
        raise CannotBuild("growth of each quarter")
    if same:
        where = f"{_in(tickers)} and quarter = {(hi - 1) % 4 + 1} and fiscal_year between {(lo - 1) // 4} and {(hi - 1) // 4}"
    else:
        where = f"{_in(tickers)} and {idx} between {lo} and {hi}"
    return _by_task(f, cols, src, where, "fiscal_year, quarter")


def _calendar(f: Form, cols: _Columns, tickers, conn) -> str:
    """Calendar years, asked for by name: a fiscal year ending February to November is
    replaced by the four quarters of the calendar year (teaching example E05); one
    ending in December or January already is that year."""
    a, b = _span(f)
    months = dict(conn.execute(f"select distinct on (ticker) ticker, extract(month from period_end)::int from annual_wide"
                               f" where {_in(tickers)} order by ticker, fiscal_year desc").fetchall())
    by_quarter = [t for t in tickers if 2 <= months.get(t, 12) <= 11]
    whole = [t for t in tickers if t not in by_quarter]
    if not by_quarter:
        if f.task in ("values", "rank", "average", "total"):
            return _by_task(f, cols, _source(cols, "annual_wide"),
                            f"{_in(whole)} and calendar_year between {a} and {b}", "fiscal_year")
    elif not cols.flows_only:
        raise CannotBuild("calendar-year figure that cannot be added up from quarters")
    elif len(tickers) == 1 and a == b and f.task in ("values", "total"):
        return _by_task(replace(f, task="total"), cols, "quarterly_wide",
                        f"{_in(tickers)} and calendar_year = {a}", "fiscal_year, quarter")
    if not cols.flows_only:
        raise CannotBuild("calendar-year comparison of this figure")
    names = list(cols.main)
    parts = []
    if by_quarter:
        sums = ", ".join(f"case when count({c}) = 4 then sum({c}) end as {c}" for c in names)
        parts.append(f"select short_name, calendar_year, max(period_end) as period_end, {sums} from quarterly_wide"
                     f" where {_in(by_quarter)} group by short_name, calendar_year")
    if whole:
        parts.append(f"select short_name, calendar_year, period_end, {', '.join(names)} from annual_wide where {_in(whole)}")
    src = "(" + "\nunion all ".join(parts) + ") c"
    if f.task in ("growth", "rank_growth"):
        a = a - 1 if a == b else a
        return _wide(f, cols, src, "true", [(str(y), f"calendar_year = {y}") for y in range(a, b + 1)], b - a)
    if f.task == "yearly_growth":
        raise CannotBuild("calendar growth of each year")
    return _by_task(f, cols, src, f"calendar_year between {a} and {b}", "calendar_year")


def _first_reported(f: Form, cat: Catalog, tickers) -> str:
    """As printed at the time, next to the latest version of the same number."""
    if len(f.figures) != 1 or f.figures[0] not in cat.metrics or f.divide_by:
        raise CannotBuild("first-reported version of a calculated figure")
    m, (a, b) = f.figures[0], _span(f)
    quarter = f.period == "quarters" and f.from_quarter
    if f.period not in ("fiscal_years", "quarters") or f.period == "quarters" and not quarter:
        raise CannotBuild("first-reported version for this period")
    view, period = ("quarterly_values", f"Q{f.from_quarter}") if quarter else ("annual_values", "FY")
    join = f" and l.quarter = {f.from_quarter}" if quarter else ""
    return (f"select f.short_name, f.fiscal_year, {'l.quarter, ' if quarter else ''}f.period_end, "
            f"f.value as {m}_first_reported, l.value as {m}_latest, f.filed as first_filed\n"
            f"from first_reported f\nleft join {view} l on l.cik = f.cik and l.metric = f.metric "
            f"and l.fiscal_year = f.fiscal_year{join}\n"
            f"where f.{_in(tickers)} and f.metric = '{m}' and f.period = '{period}' "
            f"and f.fiscal_year between {a} and {b}\norder by f.short_name, f.fiscal_year")
