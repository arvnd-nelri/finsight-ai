"""The report questions' answer key, and the checks that it can be trusted (D054).

Checked by code: every quote is in the report word for word, every number of
the answer is in a quote or a calculation, and every calculation gives the
stated result.
"""

import ast
import json
import operator
import re
from pathlib import Path

KINDS = ("why", "fact", "number", "math", "risk", "none")
GROUPS = ("everyday", "analyst", "lender", "researcher")
_DATE = re.compile(r"\b(?:Jan|Feb|Mar|Apr|May|June?|July?|Aug|Sept?|Oct|Nov|Dec)[a-z]*\.? \d{1,2}\b")
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.USub: operator.neg}


def calculate(text: str) -> float:
    """Plain arithmetic only ("7545 / 51362 * 100"); anything else is refused."""
    def value(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](value(node.left), value(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](value(node.operand))
        raise ValueError(f"not plain arithmetic: {text!r}")
    return value(ast.parse(text.replace(",", ""), mode="eval").body)


def numbers_in(text) -> list[float]:
    return [float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", str(text))]


def problems(question: dict, lines: list[str]) -> list[str]:
    """What is wrong with one key entry, checked against its report's lines."""
    found, quoted = [], []
    for quote in question["quotes"]:
        text = quote["text"].strip()
        if not text or not any(text in line for line in lines):
            found.append(f"quote not in the report: {text[:60]!r}")
        quoted += numbers_in(text)
    unanswerable = question["answerable"] == "no"
    if unanswerable != (question["kind"] == "none"):
        found.append("kind and answerable do not match")
    if unanswerable == bool(question["quotes"]):
        found.append("needs a quote" if not unanswerable else "has a quote but no answer")
    for number in question["numbers"]:
        for n in numbers_in(number["value"]):
            if n not in quoted:
                found.append(f"number {number['value']} is in no quote")
    steps, results = _parts(question["calc"]), _parts(question["calc_result"])
    if len(steps) != len(results):
        found.append(f"{len(steps)} calculations but {len(results)} results")
    for step, stated in zip(steps, results):
        try:
            result = calculate(step)
        except (ValueError, SyntaxError, ZeroDivisionError) as err:
            found.append(f"calculation: {err}")
            continue
        close = [s for s in numbers_in(stated) if abs(abs(result) - s) <= max(0.06, abs(result) * 0.006)]
        if not close:
            found.append(f"calculation gives {result:.4g}, the key says {stated}")
    # A figure in the answer that nothing above proves would go unnoticed.
    proven = quoted + [n for r in results for n in numbers_in(r)] + numbers_in(" ".join(question["messages"]))
    for text in [question["answer"], *question["must_have"]]:
        for n in numbers_in(_DATE.sub("", text)):  # the day of a date is not a figure
            if not _same(n, proven):
                found.append(f"figure {n:g} in the answer is not proven")
    return list(dict.fromkeys(found))


def _parts(text: str) -> list[str]:
    """Several calculations are separated by ";"."""
    return [t.strip() for t in text.split(";") if t.strip()]


def _same(n: float, proven: list[float]) -> bool:
    """Small whole numbers and years are words, not figures; "$60.9 billion" may be quoted as 60,922."""
    if n == int(n) and (n <= 12 or 1900 <= n <= 2100):
        return True
    return any(p and abs(n * scale - p) <= 0.006 * p for p in proven for scale in (1, 1e3, 1e-3, 100, 0.01))


def load(path: Path) -> list[dict]:
    return json.loads(path.read_text())["questions"]
