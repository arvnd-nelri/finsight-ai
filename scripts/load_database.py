"""Load cleaned companies into the PostgreSQL database (only if they pass the gate).

Usage:
    python scripts/load_database.py 789019            # Microsoft
    python scripts/load_database.py --downloaded      # every downloaded company
    python scripts/load_database.py --downloaded --rebuild   # drop our tables first (design change)

Loading a company again replaces it. Exit code 1 if any company was refused.
Thin entry point: the logic lives in finsight.db.
"""

import argparse
import subprocess
import sys
from pathlib import Path

import psycopg

from finsight.catalog import load_catalog
from finsight.config import get_database_url
from finsight.db import LoadError, create_tables, load_company
from finsight.ingestion.pipeline import clean_company
from finsight.ingestion.raw import NotDownloaded, downloaded_ciks, load_raw
from finsight.validation import validate

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"


def code_version() -> str:
    """The git commit, with "-dirty" if the code has uncommitted changes."""
    result = subprocess.run(["git", "describe", "--always", "--dirty"], cwd=ROOT, capture_output=True, text=True)
    return result.stdout.strip() or "unknown"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ciks", nargs="*", help="SEC CIK numbers, e.g. 789019")
    parser.add_argument("--downloaded", action="store_true", help="every downloaded company")
    parser.add_argument("--rebuild", action="store_true", help="drop our tables and create them again")
    args = parser.parse_args(argv)

    ciks = downloaded_ciks(RAW_DIR) if args.downloaded else args.ciks
    if not ciks:
        parser.error("give CIK numbers or --downloaded")
    try:  # every file first, so a missing one is found before anything is loaded
        downloads = [load_raw(c, RAW_DIR) for c in ciks]
    except NotDownloaded as err:
        print(err, file=sys.stderr)
        return 1
    catalog, version, refused = load_catalog(), code_version(), 0
    with psycopg.connect(get_database_url(), autocommit=True) as conn:
        create_tables(conn, rebuild=args.rebuild, catalog=catalog)
        for d in downloads:
            company = clean_company(d.raw, catalog, d.documents)
            try:
                n = load_company(conn, company, validate(company, catalog), catalog, version,
                                 d.sha256, d.retrieved_at)
                print(f"loaded   {company.name}: {n:,} values")
            except LoadError as err:
                refused += 1
                print(f"REFUSED  {err}")
    print(f"{len(ciks) - refused} of {len(ciks)} companies loaded")
    return 1 if refused else 0


if __name__ == "__main__":
    sys.exit(main())
