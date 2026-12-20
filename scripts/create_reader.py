"""Create or update the read-only database user for AI-written SQL (task 3.1).

Usage:
    python scripts/create_reader.py

Safe to run again. Then checks the user: it can read the views and cannot
write. Exit code 1 if a check fails. Thin entry point: the logic lives in
finsight.db (reader.sql) and finsight.text_to_sql.runner.
"""

import sys

import psycopg

from finsight.config import get_database_url
from finsight.db import READER, create_reader
from finsight.text_to_sql.runner import QueryFailed, reader_conninfo, run_query


def main() -> int:
    with psycopg.connect(get_database_url()) as conn:
        create_reader(conn)
        readable = conn.execute(
            "SELECT count(*) FROM information_schema.role_table_grants "
            "WHERE grantee = %s AND privilege_type = 'SELECT'", (READER,)).fetchone()[0]
    print(f"{READER}: can read {readable} tables and views")

    ok = True
    with psycopg.connect(reader_conninfo(), autocommit=True) as reader:
        result = run_query("SELECT count(*) AS used_values FROM annual_values", conn=reader)
        print(f"read check: {result.rows[0][0]:,} annual values visible")
        try:
            # Passes the text check (it starts with WITH); the database must refuse it.
            # Harmless even if it ran: it sets each name to itself.
            run_query("WITH x AS (UPDATE companies SET name = name RETURNING 1) SELECT count(*) FROM x",
                      conn=reader)
            print("write check: FAILED, the update ran")
            ok = False
        except QueryFailed as err:
            print(f"write check: refused ({err})")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
