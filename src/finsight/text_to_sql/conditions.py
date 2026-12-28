"""Conditions a question sets: "net margin above 20%" (task 3.12, D043). No model here.

    "Which companies grew revenue more than 10%?"  ->  revenue change > 0.1

A condition is a comparison (above, at least, between...), a value, and the
figure it is about: the one just before it ("net margin above 20%") or just
after it ("more than $20 billion in cash"). One that cannot be matched to a
figure and a sensible unit is reported as a problem, never dropped: a list
that ignores what was asked looks right and is wrong.
"""

import re
from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache

from finsight.text_to_sql.form_sql import CALCULATED, DOLLARS, PERCENTS, Condition
from finsight.text_to_sql.names import CALCULATED_WORDS, METRIC_WORDS

# Everyday names that are missing in names.py, or mean something else in a condition
WORDS = {"operating profit": "operating_income", "operating earnings": "operating_income",
         "pretax profit": "pretax_income", "pre tax profit": "pretax_income", "pretax earnings": "pretax_income",
         "cost of sales": "cost_of_revenue", "cost of goods sold": "cost_of_revenue", "cogs": "cost_of_revenue",
         "debt": "total_debt", "borrowings": "total_debt", "assets": "total_assets", "liabilities": "total_liabilities",
         "inventories": "inventory"}

_VALUE = (r"(?:the\s+)?(?P<cur{0}>\$|usd\s?)?(?P<num{0}>\d[\d,]*(?:\.\d+)?)\s*"
          r"(?P<mul{0}>trillion|billion|million|thousand|tn|bn|mm|[tbmk](?!\w))?\s*"
          r"(?P<unit{0}>%|percentage points?|percent|per cent|points?|pts|dollars|x(?!\w)|times(?!\w))?")
_OPS = {"<=": r"(?:no|not) (?:more|higher|greater) than|not above|at most|up to|<=|≤",
        ">=": r"(?:no|not) (?:less|lower) than|not below|at least|a minimum of|reach(?:ed|es)|>=|≥",
        ">": r"(?:more|greater|higher|larger|bigger) than|above|over|exceed(?:s|ed|ing)?|surpass(?:es|ed|ing)?|"
             r"topp(?:ed|ing)|in excess of|>",
        "<": r"(?:less|fewer|lower|smaller) than|below|under|<"}
_COMPARE = r"(?<!\w)(?:" + "|".join(f"(?P<op{i}>{p})" for i, p in enumerate(_OPS.values())) + r")\s*"
_NUMBER_AFTER = re.compile(_COMPARE + _VALUE.format(""), re.I)
_NUMBER_BEFORE = re.compile(_VALUE.format("") + r"\s*(?:(?P<up>\+|(?:or|and) (?:more|higher|above|greater|over|better))"
                                                r"|(?P<low>(?:or|and) (?:less|lower|below|under|fewer)))(?!\w)", re.I)
_BETWEEN = re.compile(r"(?<!\w)between\s+" + _VALUE.format("1") + r"\s*and\s+" + _VALUE.format("2"), re.I)
_COMPARE_ONLY = re.compile(_COMPARE + r"(?:its |their |the |total )*", re.I)
_NOT_A_VALUE = re.compile(r"[\s-]*(?:(?:fiscal|straight|consecutive|full|calendar) )?(?:years?|quarters?|months?|companies|firms)\b", re.I)
_MULTIPLY = {"t": 12, "tn": 12, "trillion": 12, "b": 9, "bn": 9, "billion": 9, "m": 6, "mm": 6, "million": 6,
             "k": 3, "thousand": 3}

_UP = r"grew|grow(?:s|n|ing)?|increas(?:e|es|ed|ing)|rose|ris(?:e|es|en|ing)|jumped|gained|raised|expanded|improved|climbed"
_DOWN = (r"fell|fall(?:s|en|ing)?|drop(?:s|ped|ping)?|declin(?:e|es|ed|ing)|decreas(?:e|es|ed|ing)|shr[aiu]nk|"
         r"slipped|reduced|cut")
_VERB = re.compile(rf"(?<!\w)(?:{_UP}|{_DOWN})(?!\w)", re.I)
_FELL = re.compile(rf"(?<!\w)(?:{_DOWN})(?!\w)", re.I)
_CHANGE_NOUN = re.compile(r"\s*(?:growth|increases?|gains?|declines?|drops?|decreases?|change)(?!\w)", re.I)
_LOSS = re.compile(r"(?<!\w)(?:(?:net )?loss(?:es)?|lost)(?!\w)", re.I)
_CLAUSE = re.compile(r"(?<!\w)(?:with|whose|where|but|while|had|having|and)(?!\w)|,", re.I)
_JOINED = re.compile(r"(?:\s|,|and|both|their|its|the|growth|annual|yearly|total)*", re.I)
_RIGHT_AFTER = re.compile(r"\s*(?:a year\s+|per year\s+)?(?:(?:annual|yearly|year over year)\s+)?(?P<noun>growth|increase|decline|drop|decrease)?\s*"
                          r"(?:in|of|on|worth of)?\s*(?:their |its |the |total |annual )*", re.I)
# Conditions said in words, without a number
_SAID = [(re.compile(r"(?<!\w)(?:lost money|made (?:a )?loss(?:es)?|net loss(?:es)?|unprofitable|loss[- ]making|"
                     r"(?:not|n't) profitable)(?!\w)(?!\s+(?:of|above|over|more|exceed|greater|bigger|larger))", re.I), "<"),
         (re.compile(r"(?<!most )(?<!more )(?<!least )(?<!less )(?<!how )(?<!not )(?<!n't )(?<!\w)profitable(?!\w)", re.I), ">")]
_SIGN = re.compile(r"(?<!\w)(negative|positive)\s+", re.I)
EVERY = re.compile(r"(?<!\w)(?:(?:every|each)(?: single)?(?: of the)?(?: (?:last|past) \w+)?(?: fiscal| calendar)? (?:years?|quarters?)|"
                   r"consistently|always|all (?:\w+ ){0,3}years)(?!\w)", re.I)
# A comparison nobody could read, e.g. "above average" ("over" and "under" have other uses)
_UNREAD = re.compile(r"(?<!\w)((?:more|greater|higher|larger|less|fewer|lower|smaller) than|above|below|at least|at most|"
                     r"exceed(?:s|ed|ing)?)\s+(\S+(?: \S+)?)", re.I)
_TIMES = [(re.compile(r"(?<!\w)doubled(?!\w)", re.I), "1"), (re.compile(r"(?<!\w)tripled(?!\w)", re.I), "2")]
# "Which companies' revenue fell?", but not "whose revenue fell the most"
_PLURAL = re.compile(r"(?<!\w)(?:companies|whose|who)(?!\w)", re.I)
_MOST = re.compile(r"(?<!\w)(?:most|least|fast\w*|slow\w*|biggest|largest|smallest|highest|lowest|how|why|rank|top)(?!\w)", re.I)
PER_YEAR = re.compile(r"(?<!\w)(?:per year|a year|annually|annualized|cagr|average (?:annual|yearly))(?!\w)", re.I)


@dataclass(frozen=True)
class Found:
    conditions: tuple[Condition, ...] = ()
    problem: str | None = None  # a condition that could not be understood
    named: bool = False         # every condition names its figure in the question


@lru_cache(maxsize=1)
def _catalog() -> dict:
    from finsight.catalog import load_catalog
    return load_catalog()


@lru_cache(maxsize=1)
def _phrases() -> dict[str, str]:
    out = {}
    for m in _catalog().values():
        for p in (re.sub(r"\s*\(.*\)", "", m.label).lower(), m.name.replace("_", " "), *METRIC_WORDS.get(m.name, [])):
            out.setdefault(p.replace("-", " "), m.name)
    for c in CALCULATED:  # "gross margin" is the ratio here, not gross profit
        out |= {p.replace("-", " "): c for p in (c.replace("_", " "), *CALCULATED_WORDS.get(c, []))}
    return out | WORDS


def _figures(question: str) -> list[tuple[int, int, str]]:
    """(start, end, figure) for every figure named, longer names first."""
    text, found = question.lower().replace("-", " "), []
    for phrase in sorted(_phrases(), key=len, reverse=True):
        for m in re.finditer(rf"(?<!\w){re.escape(phrase)}s?(?!\w)", text):
            found.append((m.start(), m.end(), _phrases()[phrase]))
            text = text[:m.start()] + "\0" * (m.end() - m.start()) + text[m.end():]
    return sorted(found)


def _at(figures, m: re.Match | None):
    """The figure that starts where a match ends; the match may have taken its first
    word ("in total" of "in total assets")."""
    return m and next((f for f in figures if m.start() <= f[0] <= m.end() < f[1]), None)


def _op(m: re.Match) -> str:
    return next(op for i, op in enumerate(_OPS) if m[f"op{i}"])


def _amount(m: re.Match, n: str = "") -> tuple[Decimal, str]:
    """(number, kind): kind is money, percent, points or plain."""
    x = Decimal(m[f"num{n}"].replace(",", ""))
    mul, unit = (m[f"mul{n}"] or "").lower(), (m[f"unit{n}"] or "").lower()
    x = x.scaleb(_MULTIPLY.get(mul, 0))
    if m[f"cur{n}"] or unit == "dollars":
        return x, "money"
    if unit in ("%", "percent", "per cent"):
        return x / 100, "percent"
    if unit.startswith("p"):
        return x, "points"
    return x, "scaled" if mul else "plain"


def _is_value(q: str, m: re.Match, n: str = "") -> bool:
    """False for years ("above 2019 levels") and counts of periods ("over 5 years")."""
    bare = not (m[f"cur{n}"] or m[f"mul{n}"] or m[f"unit{n}"])
    return not (bare and (re.fullmatch(r"(?:19|20)\d\d", m[f"num{n}"]) or _NOT_A_VALUE.match(q, m.end())))


def _comparisons(q: str, figures) -> list[tuple[int, int, list[tuple[str, Decimal | str, str]]]]:
    """(start, end, [(op, value, kind)]) for every comparison, in order."""
    out = []

    def add(start, end, tests):
        if not any(start < e and s < end for s, e, _ in out):
            out.append((start, end, tests))

    for m in _BETWEEN.finditer(q):
        if _is_value(q, m, "1") and _is_value(q, m, "2"):
            (a, ka), (b, kb) = _amount(m, "1"), _amount(m, "2")
            if ka == "plain" and kb != "plain":  # "between 40 and 60%", "between 10 and 20 billion"
                a = a / 100 if kb == "percent" else a.scaleb(_MULTIPLY.get((m["mul2"] or "").lower(), 0))
            elif ka == "money" and m["mul2"] and not m["mul1"]:  # "$10 and $20 billion"
                a = a.scaleb(_MULTIPLY[m["mul2"].lower()])
            add(m.start(), m.end(), [(">=", a, kb), ("<=", b, kb)])
    for m in _NUMBER_AFTER.finditer(q):
        if _is_value(q, m):
            add(m.start(), m.end(), [(_op(m), *_amount(m))])
    for m in _NUMBER_BEFORE.finditer(q):
        if _is_value(q, m):
            add(m.start(), m.end(), [(">=" if m["up"] else "<=", *_amount(m))])
    for m in _COMPARE_ONLY.finditer(q):  # "higher than their dividends"
        other = _at(figures, m)
        if other:
            add(m.start(), other[1], [(_op(m), other[2], "figure")])
    return sorted(out)


def _value(figure: str, share: bool, x: Decimal, kind: str) -> Decimal | None:
    """The value in the unit the figure is stored in, or None if it makes no sense."""
    unit = "percent" if share or figure in PERCENTS else "USD" if figure in DOLLARS else \
        _catalog()[figure].unit if figure in _catalog() else "ratio"
    if unit == "percent":
        if kind == "plain":  # "net margin above 20" means 20%
            return x if x <= 1 else x / 100 if x <= 100 else None
        return x if kind == "percent" else None
    if unit == "USD":
        return x if kind in ("money", "scaled") or kind == "plain" and (x == 0 or x >= 10**6) else None
    if unit == "USD/shares":
        return x if kind in ("money", "plain") else None
    if unit == "shares":
        return x if kind in ("scaled", "plain") else None
    return x if kind in ("plain", "percent") else None


def conditions_in(question: str, fallback=()) -> Found:
    """The conditions of a question. `fallback` holds the figures of the model's
    form, used only when a comparison names no figure and there is just one."""
    q = question.replace("’", "'")
    figures = _figures(q)
    used: set[int] = set()  # starts of figures that already belong to a condition
    out: list[Condition] = []
    named, before = True, 0
    comparisons = _comparisons(q, figures)

    for m in re.finditer(r"(?<!\w)(more|less|fewer|higher|lower|greater)\s+(?:(?:on|in|into)\s+)?", q, re.I):  # "more cash than debt"
        a = next((f for f in figures if f[0] == m.end()), None)
        than = a and re.compile(r"\s+than\s+(?:(?:on|in|into|its|their|total|they|it|spent|spend|paid|pay|had|have|made) )*", re.I).match(q, a[1])
        b = _at(figures, than)
        if b:
            out.append(Condition(a[2], "<" if m[1].lower() in ("less", "fewer", "lower") else ">", b[2]))
            used |= {a[0], b[0]}

    for start, end, tests in comparisons:
        segment = q[before:start]
        clause = segment[max([m.end() for m in _CLAUSE.finditer(segment)], default=0):]
        text = q[start:end].strip()
        kind = tests[0][2]
        share, about, noun = "", [], ""
        after_at = end

        def right_after(at):
            m = _RIGHT_AFTER.match(q, at)
            return _at([f for f in figures if f[0] not in used], m), m["noun"] or ""

        if kind == "percent":  # "10% of revenue on R&D"
            whole = re.compile(r"\s*of (?:its |their |the |total |annual )*", re.I).match(q, end)
            found = _at(figures, whole)
            if found:
                share, after_at = found[2], found[1]
                used.add(found[0])
        next_figure, noun = right_after(after_at)
        if next_figure:
            about = [next_figure]
        else:
            noun = ""
            for f in reversed([f for f in figures if before <= f[0] < start and f[0] not in used]):
                if about and not _JOINED.fullmatch(q[f[1]:about[-1][0]]):
                    break
                about.append(f)
            about.reverse()
        used |= {f[0] for f in about}
        names = [f[2] for f in about]
        loss = bool(_LOSS.search(clause)) and kind in ("money", "scaled")
        if loss:
            names = ["net_income"]
        if not names and re.match(r"\s*(?:in cash )?to (?:its |their )?shareholders", q[end:], re.I):
            names = ["cash_returned_to_shareholders"]
        if not names and out:  # "above $100 billion but below $200 billion"
            names = [out[-1].figure]
        if not names:
            named = False
            if len(set(fallback)) != 1:
                return Found(problem=f'I could not tell which figure "{text}" is about')
            names = list(fallback)
        fell = not loss and bool(_FELL.search(segment) or re.search(r"declin|drop|decreas", noun, re.I))
        for i, name in enumerate(names):
            dollars = not share and name not in PERCENTS and (name in DOLLARS or name in _catalog())
            if dollars and kind == "percent" and not (names and _VERB.search(segment)) and not noun \
                    and not (about and _CHANGE_NOUN.match(q, about[min(i, len(about) - 1)][1])) \
                    and not (out and out[-1].change):
                return Found(problem=f'I could not tell what "{text}" is a percentage of')
            grows = _VERB.search(clause) or noun or (about and _CHANGE_NOUN.match(q, about[min(i, len(about) - 1)][1]))
            change = "" if loss or kind == "figure" else "percent" if kind == "percent" and dollars else \
                "amount" if grows and kind in ("money", "scaled") else \
                "percent" if grows and kind == "percent" else "points" if kind == "points" else ""
            for op, x, k in tests:
                if k == "figure":
                    out.append(Condition(name, op, x))
                    continue
                value = x if change else _value(name, bool(share), x, k)
                if value is None:
                    return Found(problem=f'"{text}" does not fit {name_of(name)}: its unit is different or missing')
                if loss or fell and change:
                    if op in ("<", "<=") and len(tests) == 1:  # "fell less than 10%": still a fall
                        out.append(Condition(name, "<", "0", share, change))
                    op, value = op.translate(str.maketrans("<>", "><")), -value
                out.append(Condition(name, op, _plain(value), share, change))
        before = end

    for m in _UNREAD.finditer(q):
        read = any(s <= m.start() < e for s, e, _ in comparisons)
        if not read and not re.match(r"(?:19|20)\d\d(?!\d)", m[2]) and not _NOT_A_VALUE.match(q, m.end(1) + len(m[2].split()[0]) + 1):
            return Found(problem=f'I could not read the condition "{m[0].strip("?.,")}"')
    apart = re.search(r"(?<!\w)(?:more|less|fewer|higher|lower|greater)\s(?:\S+\s){1,5}than\s\S+(?: \S+)?", q, re.I)
    if apart and not out and _PLURAL.search(q):  # "more debt than their peers"
        return Found(problem=f'I could not read the condition "{apart[0].strip("?.,")}"')
    for pattern, times in _TIMES:
        if pattern.search(q) and figures:
            out.append(Condition(figures[0][2], ">=", times, change="percent"))
    if not out and not comparisons and figures and _PLURAL.search(q) and not _MOST.search(q):
        verb = _VERB.search(q)
        if verb:
            near = min(figures, key=lambda f: min(abs(f[0] - verb.end()), abs(verb.start() - f[1])))
            out.append(Condition(near[2], "<" if _FELL.match(verb[0]) else ">", "0", change="amount"))
    if not comparisons and not out:
        for pattern, op in _SAID:
            if pattern.search(q):
                out.append(Condition("net_income", op, "0"))
                break
    for m in _SIGN.finditer(q):
        f = next((f for f in figures if f[0] == m.end() and f[0] not in used), None)
        if f:
            out.append(Condition(f[2], "<" if m[1].lower() == "negative" else ">", "0"))
    return Found(tuple(dict.fromkeys(out)), named=named)


# -- in words ----------------------------------------------------------------

def _plain(x: Decimal) -> str:
    return "0" if x == 0 else f"{x.normalize():f}"


def name_of(figure: str) -> str:
    m = _catalog().get(figure)
    if m is None:
        return figure.replace("_", " ")
    label = re.sub(r"\s*\(.*\)", "", m.label)
    return label if label[1:2].isupper() or "&" in label[:3] else label[0].lower() + label[1:]


def in_words(c: Condition) -> str:
    """'net margin above 20%', for the reader."""
    what = name_of(c.figure) + (f" as a share of {name_of(c.divide_by)}" if c.divide_by else "")
    than = {">": "above", ">=": "of at least", "<": "below", "<=": "of at most"}[c.op]
    if not re.fullmatch(r"-?[\d.]+", c.value):
        return f"{what} {than} {name_of(c.value)}"
    x = Decimal(c.value)
    percent = c.change == "percent" or not c.change and (c.divide_by or c.figure in PERCENTS)
    unit = _catalog()[c.figure].unit if c.figure in _catalog() else "USD" if c.figure in DOLLARS else ""

    def show(v: Decimal) -> str:
        if percent:
            return f"{_plain(v * 100)}%"
        if v == 0:
            return "zero"
        for size, word in ((12, "trillion"), (9, "billion"), (6, "million")):
            if abs(v) >= 10**size:
                text = f"{_plain(abs(v).scaleb(-size))} {word}"
                break
        else:
            text = _plain(abs(v))
        return ("-" if v < 0 else "") + ("$" if unit.startswith("USD") else "") + text

    if c.change:
        if x == 0 and c.op in "<>":
            return f"{'lower' if c.op == '<' else 'higher'} {what} than before"
        if x < 0 and c.op in ("<", "<="):
            return f"a fall in {what} of {'more than' if c.op == '<' else 'at least'} {show(-x)}"
        return f"{what} {'growth' if percent else 'change'} {than} {show(x)}"
    return f"{what} {than} {show(x)}"
