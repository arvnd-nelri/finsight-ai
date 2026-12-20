"""Run AI-written SQL safely (task 3.1, D032).

Four layers, from strongest to weakest:
1. The database user `finsight_reader` may only read (reader.sql). This is
   the real protection; the others limit damage and give clear errors.
2. Every query runs in a read-only transaction.
3. A time limit (default 5 s) and a row limit (default 1,000 rows).
4. A text check before anything is sent: one statement, starting with
   SELECT or WITH.

Numbers come back as exact Decimals, never floats.
"""

import os
import re
import time
from dataclasses import dataclass

import psycopg
from psycopg import conninfo, errors

from finsight.config import DB_ENV_FILE, get_database_url, read_env_file
from finsight.db import READER

MAX_ROWS = 1000
TIMEOUT_SECONDS = 5.0

# Parts of SQL in which ";" or a keyword means nothing: strings, quoted names, comments.
_INERT = re.compile(r"'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\"|--[^\n]*|/\*.*?\*/", re.S)


class QueryRejected(ValueError):
    """The text is not one read-only query; nothing was sent to the database."""


class QueryFailed(RuntimeError):
    """The database refused the query or stopped it; the message says why."""


@dataclass(frozen=True)
class QueryResult:
    columns: tuple[str, ...]
    rows: list[tuple]
    truncated: bool  # more rows existed than max_rows
    seconds: float


def reader_conninfo(env_file=DB_ENV_FILE) -> str:
    """How to connect as the read-only user: READER_DATABASE_URL if set (in the
    environment or db.env), otherwise the owner's DATABASE_URL with the user changed."""
    explicit = os.environ.get("READER_DATABASE_URL") or read_env_file(env_file).get("READER_DATABASE_URL")
    return explicit or conninfo.make_conninfo(get_database_url(env_file), user=READER)


def check_query(sql: str) -> str:
    """The query without a final ";", or QueryRejected if it is not one SELECT/WITH."""
    # Blank out strings and comments with spaces, so positions in `code` match `sql`.
    code = _INERT.sub(lambda m: " " * len(m.group()), sql)
    if re.search(r"\$\w*\$", code):
        raise QueryRejected("dollar-quoted text is not allowed")
    end = code.rfind(";")
    if end >= 0 and not code[end + 1:].strip():
        code, sql = code[:end], sql[:end]  # a final ";" (and any comment after it) is dropped
    if not code.strip():
        raise QueryRejected("the query is empty")
    if ";" in code:
        raise QueryRejected("only one statement is allowed")
    first = code.split(None, 1)[0].lower()
    if first not in ("select", "with"):
        raise QueryRejected(f"only SELECT or WITH queries are allowed, not {first.upper()}")
    return sql.strip()


def run_query(sql: str, conn: psycopg.Connection | None = None, max_rows: int = MAX_ROWS,
              timeout_seconds: float = TIMEOUT_SECONDS) -> QueryResult:
    """Run one read-only query and return at most `max_rows` rows.

    Without `conn`, connects as the read-only user for this query only.
    """
    query = check_query(sql)
    if conn is None:
        with psycopg.connect(reader_conninfo(), autocommit=True, connect_timeout=5) as own:
            return run_query(query, own, max_rows, timeout_seconds)
    start = time.perf_counter()
    try:
        with conn.transaction():
            conn.execute("SET TRANSACTION READ ONLY")
            conn.execute("SELECT set_config('statement_timeout', %s, true)", (f"{int(timeout_seconds * 1000)}ms",))
            # A server-side cursor streams rows, so a huge result is never fetched whole.
            with conn.cursor(name="finsight_query") as cur:
                cur.execute(query)
                rows = cur.fetchmany(max_rows + 1)
                columns = tuple(d.name for d in cur.description)
    except errors.QueryCanceled as err:
        raise QueryFailed(f"stopped after {timeout_seconds:g} s (time limit)") from err
    except psycopg.Error as err:
        message = err.diag.message_primary or str(err).strip()
        raise QueryFailed(message) from err
    return QueryResult(columns, rows[:max_rows], len(rows) > max_rows, time.perf_counter() - start)
