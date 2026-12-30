"""Keyword and meaning search together (task 4.3, D059).

Their scores are on different scales and cannot be added, so only the place of a
piece in each list counts: 1 / (60 + place), added up (reciprocal rank fusion).
A piece near the top of both lists beats one that is first in only one of them.
"""

from dataclasses import replace

import psycopg

from finsight.reports.meaning import Embed, embed, search_meaning
from finsight.reports.search import Found, search

K = 60       # the method's usual value: a larger one makes the first places count less. Not tuned here.
DEPTH = 100  # how far down each list is read; fixed, so asking for more pieces never changes the first ones


def join(*lists: list[Found]) -> list[Found]:
    """One list, best first. With the same score, the piece of the earlier list goes first."""
    scores: dict[int, float] = {}
    pieces: dict[int, Found] = {}
    for found in lists:
        for place, p in enumerate(found, 1):
            scores[p.piece] = scores.get(p.piece, 0) + 1 / (K + place)
            pieces.setdefault(p.piece, p)
    order = sorted(scores, key=scores.get, reverse=True)  # sorted() keeps the order of equal ones
    return [replace(pieces[n], score=scores[n]) for n in order]


def search_both(conn: psycopg.Connection, question: str, accn: str, limit: int = 5,
                embed: Embed = embed) -> list[Found]:
    """The best pieces of one report by both searches. Needs the meaning model: without it
    this is a MeaningError, never a keyword result that looks like the full search."""
    return search_many(conn, [question], accn, limit, embed)


def search_many(conn: psycopg.Connection, texts: list[str], accn: str, limit: int = 5,
                embed: Embed = embed) -> list[Found]:
    """The same for several texts that look for one answer: each gives its two lists (D064)."""
    return join(*(found for text in texts for found in (search_meaning(conn, text, accn, DEPTH, embed),
                                                        search(conn, text, accn, DEPTH))))[:limit]
