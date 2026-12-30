"""Cut downloaded reports into pieces and store them in the PostgreSQL database.

Usage:
    python scripts/load_reports.py 0001045810-24-000029 0000320187-24-000044   # NVIDIA and Nike, fiscal 2024

Loading a report again replaces it. Reads only files under data/raw, downloads
nothing. Exit code 1 if any report was missing or refused. Thin entry point:
the logic lives in finsight.reports.store.
"""

import argparse
import sys
from pathlib import Path

import psycopg

from finsight.config import get_database_url
from finsight.reports.store import ReportError, create_report_tables, load_report

FILINGS = Path(__file__).resolve().parents[1] / "data" / "raw" / "sec" / "filings"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("accns", nargs="+", help="SEC report numbers, e.g. 0001045810-24-000029")
    args = parser.parse_args(argv)
    failed = 0
    with psycopg.connect(get_database_url(), autocommit=True) as conn:
        create_report_tables(conn)
        for accn in args.accns:
            folders = list(FILINGS.glob(f"CIK*/{accn}"))
            try:
                if not folders:
                    raise ReportError(f"{accn}: not downloaded")
                print(f"loaded   {accn}: {load_report(conn, folders[0])} pieces")
            except ReportError as err:
                failed += 1
                print(f"REFUSED  {err}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
