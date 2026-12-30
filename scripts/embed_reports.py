"""Give every stored report piece its vector, for meaning search (task 4.3, D058).

Usage:
    python scripts/embed_reports.py

Needs Ollama running and the free model (`ollama pull qwen3-embedding:0.6b`).
Runs on this computer only. Safe to run again: pieces that have a vector are
skipped. Thin entry point: the logic lives in finsight.reports.meaning.
"""

import sys
import time

import psycopg

from finsight.config import get_database_url
from finsight.reports.meaning import MODEL, MeaningError, add_vectors
from finsight.reports.store import create_report_tables


def main() -> int:
    start = time.monotonic()
    with psycopg.connect(get_database_url(), autocommit=True) as conn:
        create_report_tables(conn)
        try:
            added = add_vectors(conn)
        except MeaningError as err:
            print(err, file=sys.stderr)
            return 1
    print(f"{added} pieces got a vector from {MODEL} in {time.monotonic() - start:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
