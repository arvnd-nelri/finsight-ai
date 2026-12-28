"""Grade the AI's results against the frozen answer key (task 3.6).

Grading is by numbers, not SQL text (agreed Dec 20, 2026, option B): an
answer is right when every number in the key's answer appears in the AI's
result. The key is written for people (USD millions, percents, rounded); the
AI's query returns raw values (USD, fractions), so a key number k with d
decimals matches a result value v when v, v / 1e6, v / 1e9 or v * 100 rounds
to k (small tolerance for rounding). Years, quarters and other whole-number
labels are not graded. Every miss is then checked by hand.
"""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

# statuses
RIGHT, PARTIAL, WRONG, NO_ROWS, ERROR, REVIEW, TOO_BROAD = (
    "right", "partial", "wrong", "no rows", "error", "check by hand", "too many rows")


@dataclass(frozen=True)
class Grade:
    status: str
    found: int = 0
    needed: int = 0
    missing: tuple[str, ...] = ()


def key_numbers(columns: list[str], rows: list[list]) -> list[str]:
    """The numbers to find: values the key stores as numeric text (ints such as
    fiscal_year or quarter are labels; dates, names and ids do not parse)."""
    found = []
    for row in rows:
        for value in row:
            if isinstance(value, str):
                try:
                    Decimal(value)
                except InvalidOperation:
                    continue
                found.append(value)
    return found


def _result_values(rows: list[list]) -> list[Decimal]:
    """Numeric values in the AI's result; plain ints (years, quarters, counts) are labels."""
    out = []
    for row in rows:
        for v in row:
            if isinstance(v, bool) or isinstance(v, int) or v is None:
                continue
            try:
                out.append(Decimal(str(v)))
            except InvalidOperation:
                continue
    return out


def matches(key: str, value: Decimal) -> bool:
    k = Decimal(key)
    decimals = max(0, -k.as_tuple().exponent)
    tolerance = Decimal(5) / Decimal(10) ** (decimals + 1) + abs(k) * Decimal("0.001")
    return any(abs(c - k) <= tolerance
               for c in (value, value / Decimal(10**6), value / Decimal(10**9), value * 100))


def grade(key: dict, qtype: str, attempt: dict) -> Grade:
    """Grade one attempt. `key` is {columns, rows} from answer_key.json; `attempt`
    is a saved run record with outcome, rows (or None) and error."""
    if attempt["outcome"] == "error":
        return Grade(ERROR)
    if attempt["outcome"] == "no query":
        # Refusing is right only where the key itself has nothing to give.
        if qtype == "refuse" or not key["rows"]:
            return Grade(RIGHT)
        return Grade(WRONG, missing=("refused a question the data can answer",))
    rows = attempt["rows"]
    if qtype == "refuse":
        return Grade(REVIEW)  # did it avoid giving the missing value? read it
    if not key["rows"]:
        return Grade(RIGHT if not rows else REVIEW)
    if not rows:
        return Grade(NO_ROWS)
    if len(rows) > max(3 * len(key["rows"]), len(key["rows"]) + 20):
        return Grade(TOO_BROAD)
    wanted = key_numbers(key["columns"], key["rows"])
    values = _result_values(rows)
    missing = tuple(k for k in wanted if not any(matches(k, v) for v in values))
    found = len(wanted) - len(missing)
    if not missing:
        return Grade(RIGHT, found, len(wanted))
    return Grade(PARTIAL if found else WRONG, found, len(wanted), missing)


def refusal_grade(attempt: dict) -> Grade:
    """For a question the database cannot answer (no reference SQL): refusing is right."""
    if attempt["outcome"] == "no query":
        return Grade(RIGHT)
    if attempt["outcome"] == "error":
        return Grade(ERROR)
    return Grade(WRONG, missing=("answered a question it should have refused",))


def real_grade(check: str, key: dict | None, attempt: dict) -> Grade:
    """Grade a real-user question (real_questions.toml, D042). The key holds only
    what was asked; `check` says how the result must agree with it."""
    if check == "refuse":
        return refusal_grade(attempt)
    if attempt["outcome"] == "error":
        return Grade(ERROR)
    if attempt["outcome"] == "no query":
        return Grade(WRONG, missing=("refused a question the data can answer",))
    rows, columns = attempt["rows"], attempt["columns"]
    if not rows:
        return Grade(NO_ROWS)
    if check in ("companies", "top"):
        wanted = [row[0] for row in key["rows"]]
        if "short_name" not in columns:
            return Grade(REVIEW, 0, len(wanted))
        at = columns.index("short_name")
        got = list(dict.fromkeys(row[at] for row in rows))
        if check == "top":
            return Grade(RIGHT if got[0] == wanted[0] else WRONG, int(got[0] == wanted[0]), 1)
        off = tuple(sorted(set(wanted) ^ set(got)))
        return Grade(WRONG if off else RIGHT, len(set(wanted) & set(got)), len(wanted), off)
    if len(rows) > len(key["rows"]) + 20:  # the number is somewhere in a long list: not an answer
        return Grade(TOO_BROAD)
    wanted, values = key_numbers(key["columns"], key["rows"]), _result_values(rows)
    missing = tuple(k for k in wanted if not any(matches(k, v) for v in values))
    found = len(wanted) - len(missing)
    if not missing or (check == "any" and found):
        return Grade(RIGHT, found, len(wanted))
    return Grade(PARTIAL if found else WRONG, found, len(wanted), missing)
