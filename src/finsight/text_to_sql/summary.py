"""The short answer on top of the figures (D047).

    "How is Walmart doing on debt?"  ->  a table with 20 columns
    on top of it now: "Walmart's total debt was $44,762 million at the end of
    fiscal 2026, close to the $44,533 million of fiscal 2021."

The model that wrote the SQL (models.SQL_WRITERS, D045) reads the finished
answer, exactly as the user will see it, and says in one to three sentences
what it means for the question. It must copy numbers, never calculate or round.

Code then checks every number (`check`): it must be in the answer with the same
unit and sign, in the row of the company named before it, and in a year the
sentence names. The number gets the source mark of its cell. A summary that
fails is sent back once with the reason; if it fails again it is not shown, and
the user sees the figures as before.

Not checked: which figure a number is (revenue or profit), and words without a
number ("strong", "the most").
"""

import re
from dataclasses import dataclass
from decimal import Decimal

from finsight.text_to_sql.answer import Answer
from finsight.text_to_sql.models import Model, ModelError, writes_sql

MAX_LENGTH = 700
_WHY = re.compile(r"\bwhy\b|\bhow come\b|what happened|what (?:is |was )?(?:caus|behind|drove)|\breasons?\b", re.I)
_NOT_WHY = re.compile(r"(?:n't|n\u2019t|not|cannot|no)\b[^.]*\b(?:why|reasons?|causes?|caused|explain\w*|behind)\b", re.I)

SYSTEM = """You write the short answer shown above a table of financial figures. The reader is not a finance expert.

- One to three short sentences in plain, everyday English, 60 words at most. The first sentence answers the question directly.
- Use only the figures you are given. Copy each number exactly as written, with its unit: "$44,762 million", not "$44.8 billion". Do not calculate, round, add up or count anything.
- Name the company before its figure and name the fiscal year it belongs to. In a comparison, put each company's own figure right after its name.
- Pick the one to four figures that matter most; the reader can open the rest.
- For a question of judgement ("is it doing well?"), say what the figures point to and which ones. If they point both ways, say so.
- Never give a cause, a forecast or investment advice, and never use outside knowledge.
- If the figures do not fully answer the question, say what is missing.
- If the question asks why something happened, first say that these figures can't show why, then say what they do show.
- If a note says the figures are for an older or different period than asked, or the user asks about something later than our data (this Christmas, last month), say that first.
- If the user asks how it was calculated, give the formula in words with the figures in it.
- Follow the way the user asks for it: "just yes or no" gets one short sentence.
- Reply with the sentences only: no heading, list, table or source marks."""

MARKS = re.compile(r"\s*(?:\[\d+\])+")
_NUMBER = re.compile(r"(?P<sign>(?<![\w.,)])[-\u2212])?(?P<usd>\$)?(?P<sign2>-)?(?P<n>(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)"
                     r"(?:\s?(?P<unit>million shares|million|billion|trillion|%|percentage points|percent|points|(?:per|a) share|shares))?(?!\w)",
                     re.I)
YEAR = re.compile(r"(?<!\d)(?:19|20)\d\d(?!\d)")
_DOWN = r"fell|fall\w*|declin\w*|drop\w*|decreas\w*|shr[aiu]nk\w*|down|loss\w*|lost|losing|negative|lower|minus|below"
_UP = r"rose|ris\w*|grew|grow\w*|increas\w*|up|gain\w*|climb\w*|jump\w*|higher"
_DIRECTION = re.compile(rf"(?<!\w)(?:(?P<down>{_DOWN})|(?P<up>{_UP}))(?!\w)", re.I)
_COMPANY_COLUMNS = {"short name", "company", "name", "ticker"}
_PERIOD_COLUMNS = {"fiscal year", "calendar year", "period end", "year"}


@dataclass(frozen=True)
class Number:
    value: Decimal
    negative: bool
    unit: str        # "$ million", "%", "" ...
    start: int
    end: int
    text: str

    @property
    def is_label(self) -> bool:
        """A year, a day or a count, not a financial figure."""
        return not self.unit and "," not in self.text and self.value == self.value.to_integral_value() \
            and self.value < 2100


@dataclass(frozen=True)
class Cell:
    """A number in the answer, with what it belongs to."""
    number: Number
    company: str | None
    years: frozenset[str]   # empty: not known, so not checked
    is_change: bool
    marks: str


@dataclass(frozen=True)
class Summary:
    text: str
    problem: str | None = None  # why no summary is shown
    seconds: float = 0.0
    cost: float = 0.0


def numbers(text: str) -> list[Number]:
    found = []
    for m in _NUMBER.finditer(text):
        unit = (m["unit"] or "").lower().replace("a share", "per share")
        unit = {"percent": "%", "percentage points": "points"}.get(unit, unit)
        found.append(Number(Decimal(m["n"].replace(",", "")), bool(m["sign"] or m["sign2"]),
                            f"{'$' if m['usd'] else ''} {unit}".strip(), m.start(), m.end(), m.group()))
    return found


def cells_of(answer: Answer) -> list[Cell]:
    if not answer.table:  # one row, shown as "label: figure" lines
        return [Cell(n, None, frozenset(), is_change_label(line.partition(":")[0]), _marks(line))
                for line in answer.lines for n in numbers(MARKS.sub("", line.partition(":")[2]))]
    head, *rows = answer.table
    names = [i for i, h in enumerate(head) if h.lower() in _COMPANY_COLUMNS]
    periods = [i for i, h in enumerate(head) if h.lower() in _PERIOD_COLUMNS]
    cells = []
    for row in rows:
        row_years = {y for i in periods for y in YEAR.findall(row[i])}
        for i, text in enumerate(row):
            if i in names or i in periods:
                continue
            years = set(YEAR.findall(head[i])) or row_years
            if re.search(r"prior|previous|earlier", head[i], re.I):  # another year than the row's
                years = set()
            cells += [Cell(n, row[names[0]] if names else None, frozenset(years), is_change_label(head[i]), _marks(text))
                      for n in numbers(MARKS.sub("", text))]
    return cells


def _marks(text: str) -> str:
    found = MARKS.search(text)
    return found.group().strip() if found else ""


def is_change_label(label: str) -> bool:
    return bool(re.search(r"growth|change|increase", label, re.I))


def _mentions(text: str, companies: set[str]) -> list[tuple[int, str]]:
    """Where the summary names a company of the table: (position, name), in order."""
    found = []
    for name in companies:
        first = name.split()[0]
        pattern = re.escape(name) + (f"|{re.escape(first)}" if len(first) >= 4 else "")
        found += [(m.start(), name) for m in re.finditer(rf"(?<!\w)(?:{pattern})(?!\w)", text, re.I)]
    return sorted(found)


def check(text: str, answer: Answer, question: str) -> tuple[str, str | None]:
    """The summary with source marks, and what is wrong with it (None: nothing)."""
    text = MARKS.sub("", text).strip()
    if not text or len(text) > MAX_LENGTH or "```" in text or "|" in text:
        return "", "it was not a short text"
    cells = cells_of(answer)
    shown = MARKS.sub("", " ".join([answer.title, *answer.lines, *(c for r in answer.table for c in r), *answer.notes,
                                 answer.as_of]))
    labels = {n.value for n in numbers(f"{shown} {question}")} | {Decimal(len(answer.table) - 1)}
    if re.search(r"prior|previous", " ".join([*answer.lines, *(answer.table[0] if answer.table else [])]), re.I):
        labels |= {Decimal(y) - 1 for y in YEAR.findall(shown)}  # "prior year" figures: their year is not printed
    asked = [(n.value, n.unit) for n in numbers(question)]
    named = _mentions(text, {c.company for c in cells if c.company})
    out, last, start = [], 0, 0
    for sentence in re.split(r"(?<=[.!?])(?=\s+[A-Z])", text):
        years = set(YEAR.findall(sentence))
        for n in numbers(sentence):
            if n.is_label and n.value in labels or (n.value, n.unit) in asked:
                continue
            before = [name for at, name in named if at < start + n.start]
            cell, problem = match(n, sentence, cells, years, before[-1] if before else None)
            if problem:
                return "", problem
            out += [text[last:start + n.end], f" {cell.marks}" if cell.marks else ""]
            last = start + n.end
        start += len(sentence)
    return "".join(out) + text[last:], None


def match(n: Number, sentence: str, cells: list[Cell], years: set[str], company: str | None = None,
          ) -> tuple[Cell | None, str | None]:
    """The figure that a number in a sentence repeats, or what is wrong with the number.
    `years` and `company` are what the sentence says it belongs to."""
    same = [c for c in cells if (c.number.value, c.number.unit) == (n.value, n.unit)]
    if not same:
        return None, f"{n.text} is not in the figures"
    if company and not any(c.company in (None, company) for c in same):
        return None, f"{n.text} is the figure of {same[0].company}, not of {company}"
    same = [c for c in same if not company or c.company in (None, company)]
    if years and not any(not c.years or c.years & years for c in same):
        return None, f"{n.text} belongs to {', '.join(sorted(same[0].years))}, not to {', '.join(sorted(years))}"
    same = [c for c in same if not years or not c.years or c.years & years]
    down = _goes_down(sentence, n.start)
    right = [c for c in same if (n.negative == c.number.negative and not (down and c.is_change and not n.negative))
             or (c.number.negative and not n.negative and down)]
    if not right:
        return None, f"{n.text} has the wrong sign or direction (the figure is {same[0].number.text})"
    return right[0], None


def _goes_down(sentence: str, at: int) -> bool:
    """Does the nearest direction word before the number (else the first after it) say "down"?"""
    words = list(_DIRECTION.finditer(sentence))
    before = [w for w in words if w.start() < at]
    word = before[-1] if before else words[0] if words else None
    return bool(word and word["down"])


def asks_why(typed: str) -> bool:
    return bool(_WHY.search(typed))


def says_not_why(text: str) -> bool:
    """Does it say that the figures do not show the cause? (Causes wait for the filings' text, D048.)"""
    return bool(_NOT_WHY.search(text))


def needs_summary(answer: Answer) -> bool:
    """One figure is already a short answer; several figures are not."""
    return bool(answer.table) or (answer.kind == "figures" and len(answer.lines) > 1)


def prompt(answer: Answer, question: str, typed: str = "") -> str:
    parts = [f"Question: {question}"]
    if typed and typed != question:
        parts.append(f"In the user's own words: {typed}")
    if answer.title:
        parts.append(answer.title)
    parts.append("\n".join(answer.lines) if answer.lines else "\n".join(" | ".join(row) for row in answer.table))
    if answer.notes:
        parts.append("Notes:\n" + "\n".join(f"- {n}" for n in answer.notes))
    if answer.as_of:
        parts.append(answer.as_of)
    return MARKS.sub("", "\n\n".join(parts)) + "\n\nShort answer:"


def add_summary(answer: Answer, question: str, model: Model, typed: str = "") -> Summary | None:
    """Put a checked short answer into `answer.summary`. None if none was asked for;
    a failure leaves the answer as it was. `typed` is what the user typed, when the
    question is how the model read it in the chat."""
    if not writes_sql(model) or not needs_summary(answer):
        return None
    first = message = prompt(answer, question, typed)
    seconds, cost, problem = 0.0, 0.0, None
    for _ in range(2):
        try:
            reply = model.reply(SYSTEM, message)
        except ModelError as err:
            return Summary("", str(err), seconds, cost)
        seconds, cost = seconds + reply.seconds, cost + (reply.cost or 0)
        text, problem = check(reply.text, answer, f"{question} {typed}")
        if problem is None and asks_why(typed or question) and not says_not_why(text):
            problem = "the user asks why; it must say that these figures can't show why"
        if problem is None:
            answer.summary = text
            return Summary(text, None, seconds, cost)
        message = (f"{first}\n\nYour previous short answer could not be used: {problem}.\n"
                   f"It was: {reply.text.strip()[:MAX_LENGTH]}\n\nWrite a corrected short answer:")
    return Summary("", problem, seconds, cost)
