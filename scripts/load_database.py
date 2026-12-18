"""Load cleaned companies into the PostgreSQL database (only if they pass the gate).

Usage:
    python scripts/load_database.py 789019            # Microsoft
    python scripts/load_database.py --downloaded      # every downloaded company
    python scripts/load_database.py --downloaded --rebuild   # drop our tables first (design change)

Loading a company again replaces it. Exit code 1 if any company was refused.
Thin entry point: the logic lives in finsight.db.
"""

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import psycopg

from finsight.catalog import load_catalog
from finsight.config import get_database_url
from finsight.db import LoadError, create_tables, load_company
from finsight.ingestion.pipeline import clean_company
from finsight.ingestion.sec import load_filing_documents, raw_company_facts_path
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

    paths = ([p for p in sorted((RAW_DIR / "sec" / "companyfacts").glob("CIK*.json"))
              if not p.name.endswith(".meta.json")] if args.downloaded
             else [raw_company_facts_path(c, RAW_DIR) for c in args.ciks])
    if not paths:
        parser.error("give CIK numbers or --downloaded")
    if missing := [p.name for p in paths if not p.exists()]:
        print(f"not downloaded: {', '.join(missing)}; run download_sec_data.py first", file=sys.stderr)
        return 1
    catalog, version, refused = load_catalog(), code_version(), 0
    with psycopg.connect(get_database_url(), autocommit=True) as conn:
        create_tables(conn, rebuild=args.rebuild, catalog=catalog)
        for path in paths:
            content = path.read_bytes()
            raw = json.loads(content)
            company = clean_company(raw, catalog, load_filing_documents(raw["cik"], RAW_DIR))
            try:
                meta = json.loads(path.with_name(path.name.replace(".json", ".meta.json")).read_text())
                n = load_company(conn, company, validate(company, catalog), catalog, version,
                                 hashlib.sha256(content).hexdigest(), datetime.fromisoformat(meta["retrieved_at"]))
                print(f"loaded   {company.name}: {n:,} values")
            except LoadError as err:
                refused += 1
                print(f"REFUSED  {err}")
    print(f"{len(paths) - refused} of {len(paths)} companies loaded")
    return 1 if refused else 0


if __name__ == "__main__":
    sys.exit(main())
