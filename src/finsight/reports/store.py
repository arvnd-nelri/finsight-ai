"""Store a downloaded report's pieces in PostgreSQL (task 4.2, D056).

`load_report` replaces one report in a single transaction: all of its pieces
are stored, or the database stays as it was.
"""

import hashlib
import json
from importlib import resources
from pathlib import Path

import psycopg

from finsight.reports.pieces import MAX_WORDS, cut
from finsight.reports.text import about, read_lines


class ReportError(RuntimeError):
    """The report was not stored; the database is unchanged."""


def create_report_tables(conn: psycopg.Connection) -> None:
    conn.execute(resources.files("finsight.db").joinpath("reports.sql").read_text())


def load_report(conn: psycopg.Connection, folder: Path, max_words: int = MAX_WORDS) -> int:
    """Cut the report in `folder` (the .htm and its .meta.json) and store it.
    Returns the number of pieces."""
    meta = json.loads(next(folder.glob("*.meta.json")).read_text())
    accn, raw = meta["accession_number"], next(folder.glob("*.htm")).read_bytes()
    if hashlib.sha256(raw).hexdigest() != meta["sha256"]:
        raise ReportError(f"{accn}: the file changed since the download (checksum)")
    html = raw.decode("utf-8")
    try:
        facts = about(html)
    except ValueError as err:
        raise ReportError(f"{accn}: {err}") from err
    if facts["cik"] != int(meta["cik"]):
        raise ReportError(f"{accn}: is from company {facts['cik']}, not {int(meta['cik'])}")
    pieces = cut(read_lines(html), max_words)
    with conn.transaction(), conn.cursor() as cur:
        cur.execute("DELETE FROM reports WHERE accn = %s", (accn,))  # cascades to its pieces
        cur.execute("INSERT INTO reports (accn, cik, form, fiscal_year, period_end, url, sha256) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                    (accn, facts["cik"], facts["form"], facts["fiscal_year"], facts["period_end"],
                     meta["source_url"], meta["sha256"]))
        cur.executemany(
            "INSERT INTO report_pieces (accn, piece, item, headings, page, url, words, has_table, content) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            [(accn, n, p.item, list(p.headings), p.page,
              meta["source_url"] + (f"#{p.anchor}" if p.anchor else ""), p.words, p.has_table, p.text)
             for n, p in enumerate(pieces, 1)])
    return len(pieces)
