"""Score a search with the report questions (task 4.3): is the right piece in the top 5?

A piece is right if it holds a sentence or table row of the answer key, for a
table row together with its years. Questions with no answer in the report are not
scored here: there is nothing to find.
"""

import re
from dataclasses import dataclass

TOP = 5
READ_WORDS = 1400  # about what the AI will read per question; the size comparison (D057) used it too


@dataclass(frozen=True)
class Mark:
    id: str
    kind: str
    group: str
    hit: bool      # at least one right piece among those read
    share: float   # how much of the expected proof they hold


def _squeezed(text: str) -> str:
    return re.sub(r"[\s|]", "", text).lower()


def found(question: dict, texts: list[str]) -> list[bool]:
    """For each expected quote: is it in one of these pieces, with its years?"""
    return [any(q["text"] in t and _squeezed(q.get("header") or "") in _squeezed(t) for t in texts)
            for q in question["quotes"]]


def mark(question: dict, texts: list[str], top: int = TOP) -> Mark:
    proofs = found(question, texts[:top])
    return Mark(question["id"], question["kind"], question["group"], any(proofs), sum(proofs) / len(proofs))


def within(texts: list[str], words: int) -> list[str]:
    """The first pieces that fit in this many words (always at least one). Five large
    pieces hold more text than five small ones, so sizes are compared this way."""
    read, total = [], 0
    for text in texts:
        total += len(text.replace(" | ", " ").split())
        if read and total > words:
            break
        read.append(text)
    return read
