"""Find the pieces of a report closest in meaning to a question (task 4.3, D058).

A small free model on this laptop (Ollama) turns each text into 1,024 numbers.
Texts with a similar meaning get similar numbers, so "people who work" is close
to "employees" although they share no word. No text leaves the computer.
"""

import os
from collections.abc import Callable

import httpx
import psycopg
from psycopg.rows import class_row

from finsight.reports.search import PIECE_TEXT, Found
from finsight.text_to_sql.models import OLLAMA_URL

MODEL = "qwen3-embedding:0.6b"
# The model's makers ask for one sentence in front of a question, none for the texts searched.
_QUESTION = "Instruct: Given a question about a company, retrieve passages of its annual report that answer it\nQuery:{}"
_BATCH = 32

Embed = Callable[[list[str]], list[list[float]]]


class MeaningError(RuntimeError):
    """Meaning search is not possible now; the message says what to do."""


def embed(texts: list[str], transport: httpx.BaseTransport | None = None) -> list[list[float]]:
    url = (os.environ.get("OLLAMA_URL") or OLLAMA_URL).rstrip("/")
    try:
        with httpx.Client(transport=transport, timeout=300) as client:
            # truncate False: a text too long for the model is an error, never cut without a word.
            r = client.post(f"{url}/api/embed", json={"model": MODEL, "input": texts, "truncate": False,
                                                      "options": {"num_ctx": 8192}})
            if r.status_code == 404:
                raise MeaningError(f"The search model is not on this computer. Get it with `ollama pull {MODEL}`")
            r.raise_for_status()
    except httpx.HTTPError as err:
        raise MeaningError(f"Ollama at {url}: {err} (is `ollama serve` running?)") from err
    return r.json()["embeddings"]


def add_vectors(conn: psycopg.Connection, embed: Embed = embed) -> int:
    """Give every stored piece that has none its vector. Returns how many were added."""
    todo = conn.execute(f"""
        SELECT p.accn, p.piece, {PIECE_TEXT}
        FROM report_pieces p JOIN reports r USING (accn) LEFT JOIN companies c USING (cik)
        WHERE NOT EXISTS (SELECT FROM report_vectors v WHERE (v.accn, v.piece, v.model) = (p.accn, p.piece, %s))
        ORDER BY p.accn, p.piece""", (MODEL,)).fetchall()
    for i in range(0, len(todo), _BATCH):
        batch = todo[i:i + _BATCH]
        vectors = embed([text for _, _, text in batch])
        with conn.cursor() as cur:
            cur.executemany("INSERT INTO report_vectors VALUES (%s, %s, %s, %s)",
                            [(accn, piece, MODEL, v) for (accn, piece, _), v in zip(batch, vectors, strict=True)])
    return len(todo)


def search_meaning(conn: psycopg.Connection, question: str, accn: str, limit: int = 5,
                   embed: Embed = embed) -> list[Found]:
    """The pieces of one report closest in meaning, best first. It always finds
    something: a high place does not prove that the piece holds the answer."""
    missing = conn.execute("""SELECT count(*) FROM report_pieces p LEFT JOIN report_vectors v
                              ON (v.accn, v.piece, v.model) = (p.accn, p.piece, %s)
                              WHERE p.accn = %s AND v.piece IS NULL""", (MODEL, accn)).fetchone()[0]
    if missing:
        raise MeaningError(f"{missing} pieces of {accn} have no vector yet: run scripts/embed_reports.py")
    [vector] = embed([_QUESTION.format(question)])
    with conn.cursor(row_factory=class_row(Found)) as cur:
        return cur.execute("""
            SELECT p.piece, (SELECT sum(a * b) FROM unnest(v.vector, %(vector)s::real[]) AS n(a, b))::float8 AS score,
                   p.item, p.headings, p.page, p.url, p.content
            FROM report_pieces p JOIN report_vectors v USING (accn, piece)
            WHERE p.accn = %(accn)s AND v.model = %(model)s
            ORDER BY score DESC, p.piece LIMIT %(limit)s""",
                           {"vector": vector, "accn": accn, "model": MODEL, "limit": limit}).fetchall()
