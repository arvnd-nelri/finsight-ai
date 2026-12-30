"""Find the pieces of a report that best match a question (task 4.3, D057).

Keyword search with the BM25 formula: a piece scores higher when it has more of
the question's words, rare words count more than common ones, and a long piece
does not win only because it is long. PostgreSQL turns words into their stem, so
"margins" finds "margin", and drops words like "why" and "the".
"""

from dataclasses import dataclass

import psycopg
from psycopg.rows import class_row

K1, B = 1.2, 0.75  # BM25's usual values: how fast repeats stop counting, how much length matters

# What is searched: the piece with its company, year and section titles (tables p, r and c).
PIECE_TEXT = "concat_ws(' ', c.short_name, 'fiscal', r.fiscal_year, array_to_string(p.headings, ' '), p.content)"

# %(x)s are parameters: nothing typed by a user becomes part of the query.
_BM25 = f"""
WITH docs AS (
    SELECT p.piece, to_tsvector('english', {PIECE_TEXT}) AS words
    FROM report_pieces p JOIN reports r USING (accn) LEFT JOIN companies c USING (cik)
    WHERE p.accn = %(accn)s
), counts AS (
    SELECT piece, w.lexeme, cardinality(w.positions) AS times FROM docs, unnest(words) AS w
), lengths AS (
    SELECT piece, sum(times) AS length, avg(sum(times)) OVER () AS usual, count(*) OVER () AS pieces
    FROM counts GROUP BY piece
), hits AS (
    SELECT piece, times, count(*) OVER (PARTITION BY lexeme) AS found_in
    FROM counts WHERE lexeme IN (SELECT lexeme FROM unnest(to_tsvector('english', %(question)s)))
), scores AS (
    SELECT piece, sum(ln(1 + (pieces - found_in + 0.5) / (found_in + 0.5))
                      * times * (%(k1)s + 1) / (times + %(k1)s * (1 - %(b)s + %(b)s * length / usual))) AS score
    FROM hits JOIN lengths USING (piece) GROUP BY piece
)
SELECT p.piece, s.score::float8 AS score, p.item, p.headings, p.page, p.url, p.content
FROM scores s JOIN report_pieces p ON p.accn = %(accn)s AND p.piece = s.piece
ORDER BY s.score DESC, p.piece LIMIT %(limit)s
"""


@dataclass(frozen=True)
class Found:
    piece: int
    score: float
    item: str | None
    headings: list[str]
    page: str
    url: str
    content: str


def search(conn: psycopg.Connection, question: str, accn: str, limit: int = 5) -> list[Found]:
    """The best pieces of one report, best first; empty if no word of the question is in it."""
    with conn.cursor(row_factory=class_row(Found)) as cur:
        return cur.execute(_BM25, {"accn": accn, "question": question, "limit": limit, "k1": K1, "b": B}).fetchall()
