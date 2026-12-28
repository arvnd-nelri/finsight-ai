"""The model fills in a form; code checks it and writes the SQL (task 3.10, D041).

    question -> model -> form -> checked against the question -> SQL -> rows

The model has a small job: which companies, which figures, which period, what
to do with them. Then code compares the form with the question's own words
(names.py): a company, year, quarter or named ratio the question states
outright wins over what the model filled in. A question the form cannot
express goes to the older path, where the model writes the SQL itself (ask.py).
"""

import difflib
import json
import re
from dataclasses import asdict, dataclass, replace

from finsight.text_to_sql.ask import Attempt, ask
from finsight.text_to_sql.conditions import EVERY, PER_YEAR, conditions_in, in_words
from finsight.text_to_sql.form_sql import (ADDABLE, CALCULATED, CannotBuild, Catalog, Form, build_sql, load_db_catalog,
                                           stale, unchecked)
from finsight.text_to_sql.names import calculated_in, companies_in, metrics_in, years_in
from finsight.text_to_sql.refusal import PRODUCTS, second_look
from finsight.text_to_sql.runner import QueryFailed, QueryRejected, run_query

TASKS = ["values", "growth", "yearly_growth", "average", "total", "rank", "rank_growth", "first_reported", "other"]
PERIODS = ["fiscal_years", "calendar_years", "quarters", "latest_year", "last_n_years", "latest_quarter",
           "last_n_quarters"]
NUMBERS = {w: i for i, w in enumerate("one two three four five six seven eight nine ten".split(), 1)} | {"twelve": 12}
_N = r"(\d{1,2}|" + "|".join(NUMBERS) + ")"

# Things we never answer, with the reason the user reads
NOT_STORED = [
    (re.compile(r"(?<!\w)(stock price|share price|market (value|cap\w*)|p/e|price[- ]to[- ]earnings|valuation)(?!\w)", re.I),
     "Stock prices and market values are not in our data, only figures from SEC filings."),
    (re.compile(r"(?<!\w)(forecast\w*|predict\w*|guidance|outlook|next (year|quarter)|will)(?!\w)", re.I),
     "Our data holds reported figures only, no forecasts or guidance."),
    (re.compile(r"(?<!\w)(should i|good (investment|buy)|worth buying|invest in)(?!\w)", re.I),
     "FinSight reports figures from filings; it does not give investment advice."),
    (re.compile(r"(?<!\w)(non-gaap|adjusted (?!for))", re.I),
     "Adjusted (non-GAAP) figures are not in our data, only figures as defined by accounting rules."),
    (re.compile(r"(?<!\w)(segments?|divisions?|by (region|country|product))(?!\w)", re.I),
     "Product, segment and region figures are not in our data, only company totals."),
    (PRODUCTS, "Product, segment and region figures are not in our data, only company totals."),
]
# Words with several meanings: say which one the answer uses
ASSUMED = [
    (r"(?<!net )(?<!operating )(?<!gross )(?<!pretax )(profits?|earnings)(?! per share)(?! margin)", "net_income",
     "net income (the bottom line, after interest and tax). Ask for operating income to see profit before them"),
    (r"(?<!net )(?<!term )(debt|borrowings)(?!-)(?! to)", "total_debt",
     "short-term plus long-term debt, without leases"),
]


@dataclass(frozen=True)
class Checked:
    form: Form
    notes: tuple[str, ...] = ()    # shown under the answer
    fixes: tuple[str, ...] = ()    # what code changed, for the details panel
    refusal: str | None = None


def schema(cat: Catalog) -> dict:
    """The JSON the model must return; names outside the lists are impossible to write
    on models that enforce it."""
    figures = [*CALCULATED, *cat.metrics]
    whole = {"type": "integer"}
    props = {"answerable": {"type": "boolean"}, "asks_why": {"type": "boolean"},
             "companies": {"type": "array", "items": {"type": "string", "enum": [*cat.tickers, "ALL"]}},
             "figures": {"type": "array", "items": {"type": "string", "enum": figures}},
             "divide_by": {"type": "string", "enum": ["none", *figures]},
             "task": {"type": "string", "enum": TASKS}, "period": {"type": "string", "enum": PERIODS},
             "from_year": whole, "to_year": whole, "from_quarter": whole, "to_quarter": whole, "n": whole}
    return {"type": "object", "properties": props, "required": list(props)}


def _example(companies, figures, task="values", period="fiscal_years", y=0, y2=0, q=0, q2=0, n=0,
             divide_by="none", answerable=True, asks_why=False) -> str:
    return json.dumps({"answerable": answerable, "asks_why": asks_why, "companies": companies, "figures": figures,
                       "divide_by": divide_by, "task": task, "period": period, "from_year": y, "to_year": y2 or y,
                       "from_quarter": q, "to_quarter": q2 or q, "n": n})


# The teaching examples of examples.toml as forms, plus a few for the tasks they lack.
EXAMPLES = [
    ("What were Oracle's total assets at the end of fiscal 2021?", _example(["ORCL"], ["total_assets"], y=2021)),
    ("What was Costco's revenue in the third quarter of fiscal 2022?",
     _example(["COST"], ["revenue"], period="quarters", y=2022, q=3)),
    ("How much revenue did Oracle make in the calendar year 2021, January to December?",
     _example(["ORCL"], ["revenue"], period="calendar_years", y=2021)),
    ("What was Amazon's operating margin in 2019?", _example(["AMZN"], ["operating_margin"], y=2019)),
    ("What was Apple's return on assets in fiscal 2023, using average total assets?",
     _example(["AAPL"], ["return_on_assets"], y=2023)),
    ("How much did AT&T's net income grow from 2022 to 2023?", _example(["T"], ["net_income"], "growth", y=2022, y2=2023)),
    ("What was Costco's average yearly growth in operating cash flow from fiscal 2016 to fiscal 2021?",
     _example(["COST"], ["operating_cash_flow"], "growth", y=2016, y2=2021)),
    ("Show Pfizer's inventory from 2017 to 2020.", _example(["PFE"], ["inventory"], y=2017, y2=2020)),
    ("Rank our companies by capital expenditure as a share of revenue in fiscal 2021.",
     _example(["ALL"], ["capex"], "rank", y=2021, divide_by="revenue")),
    ("Which company's inventory grew the most in 2021, and why?",
     _example(["ALL"], ["inventory"], "rank_growth", y=2020, y2=2021, asks_why=True)),
    ("What net income did Oracle report for fiscal 2018 in its 10-K at the time?",
     _example(["ORCL"], ["net_income"], "first_reported", y=2018)),
    ("What was IBM's operating cash flow over the last twelve months?",
     _example(["IBM"], ["operating_cash_flow"], "total", "last_n_quarters", n=4)),
    ("What was Johnson & Johnson's free cash flow in its latest fiscal year?",
     _example(["JNJ"], ["free_cash_flow"], period="latest_year")),
    ("Which filing is Exxon Mobil's total assets figure for 2022 taken from?", _example(["XOM"], ["total_assets"], y=2022)),
    ("How much revenue did Apple make from iPhone sales in fiscal 2023?",
     _example(["AAPL"], ["revenue"], y=2023, answerable=False)),
]

RULES = """# The form
- answerable: false only for product or segment figures, stock prices, market value, forecasts, advice, adjusted (non-GAAP) figures, and companies not listed.
- asks_why: true if the question also asks for reasons or what management said. The form then covers the numbers.
- figures: what the question asks for. If it asks for a ratio or amount in the calculated list, use that name, not its parts. "profit" or "earnings" means net_income; "sales" means revenue; "debt" means total_debt.
- divide_by: only for a share of another figure that is not in the calculated list ("X as a share of Y"); otherwise none.
- task: values = show the figures, one or several years, one or several companies; growth = change from from_year to to_year, also average growth per year over a span; yearly_growth = the growth in every single year of a span; average, total = over the span; rank = order companies by the figure; rank_growth = order companies by how much it changed; first_reported = as printed at the time, or whether it was changed later; other = none of these fits.
- period: fiscal_years when years are given. calendar_years only if the question says calendar year. latest_year, latest_quarter = no year given; last_n_years, last_n_quarters with n (last twelve months = 4 quarters).
- from_year, to_year: the same year twice for one year. Growth "in 2023" is from 2022 to 2023. 0 if not given.
- from_quarter, to_quarter: 1 to 4 with period quarters, else 0."""


def form_prompt(conn) -> str:
    """The system prompt: companies, figures, the form's rules, examples."""
    companies = conn.execute("SELECT ticker, short_name, aliases FROM companies ORDER BY short_name").fetchall()
    metrics = conn.execute("SELECT name, label FROM metrics ORDER BY name").fetchall()
    lines = ["You read a question about company financial statements and fill in a form as JSON."
             " You do not write SQL and you do not answer the question.", "", "# Companies (ALL = every company)"]
    lines += [f"- {t}: {', '.join([s, *(a or [])])}" for t, s, a in companies]
    lines += ["", "# Calculated figures"] + [f"- {c}" for c in CALCULATED]
    lines += ["", "# Reported figures"] + [f"- {n}: {label}" for n, label in metrics]
    lines += ["", RULES, "", "# Examples", ""]
    lines += [f"Question: {q}\n{form}\n" for q, form in EXAMPLES]
    return "\n".join(lines)


def read_form(text: str, cat: Catalog) -> Form | None:
    """The form in a reply, or None if it is not a usable one."""
    found = re.search(r"\{.*\}", text, re.S)
    try:
        d = json.loads(found[0]) if found else None
        if not isinstance(d, dict):
            return None
        known = {*cat.metrics, *CALCULATED}
        whole = {k: int(d.get(k) or 0) for k in ("from_year", "to_year", "from_quarter", "to_quarter", "n")}
    except (ValueError, TypeError):
        return None
    form = Form(companies=tuple(c for c in d.get("companies") or [] if c in (*cat.tickers, "ALL")),
                figures=tuple(dict.fromkeys(x for x in d.get("figures") or [] if x in known)),
                divide_by=d.get("divide_by") if d.get("divide_by") in known else "",
                task=d.get("task", ""), period=d.get("period", ""), answerable=d.get("answerable") is not False,
                asks_why=d.get("asks_why") is True, **whole)
    if form.task not in TASKS or form.period not in PERIODS:
        return None
    return replace(form, from_quarter=min(max(form.from_quarter, 0), 4), to_quarter=min(max(form.to_quarter, 0), 4))


def check_form(form: Form, question: str, conn, cat: Catalog) -> Checked:
    """The form corrected by what the question says in plain words."""
    for pattern, reason in NOT_STORED:
        if pattern.search(question):
            return Checked(form, refusal=reason)
    fixes: list[str] = []

    def fix(what: str, **changes):
        nonlocal form
        new = replace(form, **changes)
        if new != form:
            fixes.append(what)
            form = new

    named = _companies(question, conn)
    wanted = conditions_in(question, form.figures)
    # A condition picks companies from a list; about one company its figure answers the question
    screens = (wanted.conditions or wanted.problem) and (
        not named or len(named) > 1 and re.search(r"\b(which|who|whose)\b", question, re.I))
    if screens and wanted.problem:
        return Checked(form, refusal=f"{wanted.problem}. Please name the figure and its unit, "
                                     'for example "revenue above $100 billion" or "net margin above 20%".')
    if screens and not named and "ALL" not in form.companies:
        fix("every company is checked", companies=("ALL",))
    if screens and wanted.named and not form.answerable:
        fix("the AI marked it as not answerable, but our data covers it", answerable=True)
    if named:
        # A list the model shortened or got wrong; "ALL" with a named company stays only for rankings
        if "ALL" not in form.companies or form.task not in ("rank", "rank_growth"):
            if set(form.companies) != set(named):
                fix("companies taken from the question", companies=named)
    elif "ALL" not in form.companies:
        return Checked(form, refusal="The question does not name one of the 15 companies in our data.")
    if not form.answerable:
        # the model refused, but the question names a figure and years we have (D040)
        if second_look(question, conn) is None and not (form.asks_why and form.figures):
            return Checked(form, refusal="Our data does not have what this question asks for.")
        fix("the AI marked it as not answerable, but our data covers it", answerable=True)

    asked = calculated_in(question)
    if asked and not set(asked) <= set(form.figures) and not form.divide_by:
        fix(f"figure read as {', '.join(asked).replace('_', ' ')}", figures=tuple(asked))
    share = re.search(r"(?:\bshare|\bpercent(?:age)?|%|\bproportion|\bfraction) of (?:its |their |total |the )*(\w+(?: \w+)?)",
                      question, re.I)
    if share and len(form.figures) == 2 and not form.divide_by:
        whole = [m for m in metrics_in(share[1], {m: m for m in cat.metrics}) if m in form.figures]
        if len(whole) == 1:
            fix(f"a share of {whole[0].replace('_', ' ')}", divide_by=whole[0],
                figures=tuple(x for x in form.figures if x != whole[0]))
    if len(form.figures) > 1 and form.divide_by in form.figures:
        fix("the divisor is not a figure of its own", figures=tuple(x for x in form.figures if x != form.divide_by))
    if form.figures and form.divide_by == form.figures[0]:
        fix("a figure is not divided by itself", divide_by="")
    if form.task == "total" and not (form.divide_by == "" and all(x in cat.flows or x in ADDABLE for x in form.figures)):
        fix("shown per period: this figure cannot be added up", task="values")
    if screens:
        change = any(c.change for c in wanted.conditions)
        fix("only companies with " + " and ".join(in_words(c) for c in wanted.conditions),
            conditions=wanted.conditions, figures=form.figures or tuple(dict.fromkeys(c.figure for c in wanted.conditions)),
            every_year=bool(EVERY.search(question)), per_year=bool(PER_YEAR.search(question)),
            task="rank_growth" if change else form.task if form.task in ("average", "total") else "rank")
    _check_period(form, question, fix)
    if screens and form.period in ("fiscal_years", "calendar_years") and len(years := years_in(question)) == 1 \
            and not re.search(r"\b(since|from|after)\b", question, re.I):
        fix("one year, as asked", from_year=years[0] - change, to_year=years[0])
    return Checked(form, tuple(_assumptions(form, question, conn)), tuple(fixes))


def _companies(question: str, conn) -> tuple[str, ...]:
    """Tickers named in the question, also lower-case tickers and small typos ("nvida")."""
    rows = conn.execute("SELECT cik, ticker, short_name, name, aliases FROM companies ORDER BY short_name").fetchall()
    ciks = companies_in(question, rows)
    found = [t for cik, t, *_ in rows if cik in ciks]
    if found:
        return tuple(found)
    words = re.findall(r"[a-z&]+", question.lower())
    names = {n.lower(): t for _, t, short, _, aliases in rows for n in (short, *(aliases or []))}
    names |= {t.lower(): t for _, t, *_ in rows if len(t) >= 3 and t != "COST"}  # "cost" is a word
    for w in words:
        w = w.removesuffix("s") if w.removesuffix("s") in names else w
        close = [w] if w in names else difflib.get_close_matches(w, names, 1, 0.84) if len(w) >= 5 else []
        found += [names[c] for c in close if names[c] not in found]
    return tuple(found)


def _check_period(form: Form, q: str, fix) -> None:
    years = years_in(q)
    if form.task == "first_reported" and form.period not in ("fiscal_years", "quarters"):
        fix("period read as fiscal years", period="fiscal_years")
    if years:
        a, b = years[0], years[-1]
        if form.period not in ("fiscal_years", "calendar_years", "quarters"):
            fix("years taken from the question", period="fiscal_years")
        if re.search(r"\bcalendar\b", q, re.I):
            fix("calendar years, as asked", period="calendar_years")
        elif form.period == "calendar_years":
            fix("fiscal years, as calendar years were not asked for", period="fiscal_years")
        if len(years) > 1:
            fix("years taken from the question", from_year=a, to_year=b)
        elif a not in (form.from_year, form.to_year):
            before = a - 1 if form.task in ("growth", "rank_growth") else a
            fix("year taken from the question", from_year=before, to_year=a)
        quarters = sorted({int(x) for x in re.findall(r"\bQ([1-4])\b", q, re.I)}
                          | {i for i, w in enumerate(("first", "second", "third", "fourth"), 1)
                             if re.search(rf"\b{w}[- ]quarter\b", q, re.I)})
        if quarters:
            fix("quarter taken from the question", period="quarters", from_quarter=quarters[0], to_quarter=quarters[-1])
        return
    last_n = re.search(rf"\b(?:last|past|previous|latest)\s+{_N}\s+(?:fiscal\s+|full\s+)?(years?|quarters?|months)\b", q, re.I)
    if last_n:
        n = NUMBERS.get(last_n[1].lower()) or int(last_n[1])
        unit = last_n[2].lower()
        if unit == "months":
            fix("months read as quarters", period="last_n_quarters", n=max(1, n // 3))
            if n == 12 and form.task == "values":
                fix("twelve months added up", task="total")
        else:
            fix(f"last {n} {unit} read from the question", n=n,
                period="last_n_quarters" if unit.startswith("quarter") else "last_n_years")
    elif re.search(r"\b(ttm|trailing twelve)\b", q, re.I):
        fix("last four quarters", period="last_n_quarters", n=4)
    elif re.search(r"\b(last|latest|most recent|this|current) (reported )?quarter\b", q, re.I):
        fix("latest quarter", period="latest_quarter")
    elif form.period in ("fiscal_years", "calendar_years", "quarters", "last_n_years"):
        fix("no year given: the latest one", period="latest_year")


def _assumptions(form: Form, question: str, conn) -> list[str]:
    """What the answer took for granted, for the reader."""
    notes = []
    for pattern, figure, meaning in ASSUMED:
        word = re.search(rf"(?<!\w){pattern}(?!\w)", question, re.I)
        if word and figure in form.figures:
            notes.append(f'"{word[1].lower()}" was read as {meaning}')
    if not years_in(question) and form.period == "latest_year" and not re.search(r"\b(last|latest|recent|current)", question, re.I):
        notes.append("no year was given, so this is the latest fiscal year in our data")
    if form.period == "fiscal_years" and years_in(question) and not re.search(r"\b(fiscal|fy ?'?\d*)\b", question, re.I) \
            and "ALL" not in form.companies:
        year = form.to_year or form.from_year  # the model can leave the end year out
        odd = conn.execute(
            "SELECT short_name, to_char(max(period_end), 'FMMonth') FROM annual_wide WHERE ticker = ANY(%s)"
            " AND fiscal_year = %s GROUP BY short_name HAVING extract(month FROM max(period_end)) BETWEEN 2 AND 11"
            " OR max(period_end) BETWEEN make_date(%s, 1, 15) AND make_date(%s, 1, 31) ORDER BY 1",
            (list(form.companies), year, year, year)).fetchall()
        if odd:
            ends = " and ".join(f"{name}'s ends in {month}" for name, month in odd)
            notes.append(f"years are the companies' own fiscal years: {ends}")
    if form.asks_why:
        notes.append("the reasons are in the text of the filings, which FinSight does not read yet; "
                     "this answers the number part")
    return notes


def _screen_notes(form: Form, result, cat: Catalog, conn) -> list[str]:
    """How many companies passed, and which could not be checked."""
    total = len(cat.tickers) if "ALL" in form.companies else len(form.companies)
    notes = []
    if result.rows:
        passed = len({r[result.columns.index("short_name")] for r in result.rows})
        span = form.period != "latest_year" and form.from_year < form.to_year and not any(c.change for c in form.conditions)
        when = " in every year" if form.every_year else " in at least one of the years" if span else ""
        notes.append(f"{passed} of {total} companies had {' and '.join(in_words(c) for c in form.conditions)}{when}")
    missing, no_start = unchecked(form, cat, conn)
    if missing:
        notes.append(f"could not be checked, because our data lacks a figure: {', '.join(missing)}")
    if no_start:
        notes.append("not listed, because growth in percent needs a starting value above zero: " + ", ".join(no_start))
    return notes


def _different_years(form: Form, result) -> tuple[str, ...]:
    """Said when companies are compared on their own latest years and these differ."""
    if form.period != "latest_year" or len(form.companies) == 1 and "ALL" not in form.companies \
            or "fiscal_year" not in result.columns:
        return ()
    years = sorted({r[result.columns.index("fiscal_year")] for r in result.rows})
    if len(years) < 2:
        return ()
    return (f"each company's own latest fiscal year is used: {', '.join(map(str, years[:-1]))} or {years[-1]}",)


def ask_form(question: str, model, conn, prompt: str | None = None, sql_system: str | None = None,
             max_retries: int = 0, cat: Catalog | None = None, free_sql: bool = True) -> Attempt:
    """Ask through the form. If it does not fit the question, the model writes the SQL
    itself (`ask`), unless `free_sql` is off."""
    cat = cat or load_db_catalog(conn)
    reply = model.reply(prompt if prompt is not None else form_prompt(conn), f"Question: {question}", schema=schema(cat))
    form = read_form(reply.text, cat)
    why = "the reply was not a readable form"
    if form is not None:
        checked = check_form(form, question, conn, cat)
        extra = {"form": asdict(checked.form), "form_notes": checked.notes, "form_fixes": checked.fixes}
        if checked.refusal:
            return Attempt(question, reply, None, None, checked.refusal, None, **extra)
        try:
            if checked.form.task == "other":
                raise CannotBuild("the question does not fit the form")
            sql = build_sql(checked.form, cat, conn)
            what = checked.form.figures[0].replace("_", " ")
            extra["form_notes"] = tuple(
                f"the newest {what} for {name} in our data is fiscal {have}, although we have other figures up to "
                f"fiscal {newest}" for name, have, newest in stale(checked.form, cat, conn)) + checked.notes
            result = run_query(sql, conn)
            extra["form_notes"] = _different_years(checked.form, result) + extra["form_notes"]
            if checked.form.conditions:
                extra["form_notes"] = tuple(_screen_notes(checked.form, result, cat, conn)) + extra["form_notes"]
            return Attempt(question, reply, sql, result, None, None, **extra)
        except (CannotBuild, QueryFailed, QueryRejected) as err:
            why = str(err)
    if not free_sql:
        return Attempt(question, reply, None, None, None, f"form not usable: {why}")
    attempt = ask(question, model, conn, sql_system, max_retries=max_retries)
    # both calls are paid for, so both are counted
    both = {k: (getattr(reply, k) or 0) + (getattr(attempt.reply, k) or 0) for k in ("seconds", "input_tokens", "output_tokens")}
    if reply.cost is not None:
        both["cost"] = reply.cost + (attempt.reply.cost or 0)
    return replace(attempt, form_skipped=why, reply=replace(attempt.reply, **both))
