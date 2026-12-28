"""Validation gate: clean each company and check it before it may enter the database.

Usage:
    python scripts/validate_data.py 789019            # Microsoft
    python scripts/validate_data.py --downloaded      # every downloaded company
    python scripts/validate_data.py 789019 --all      # every finding line, incl. info

Exit code 0 if every company passes (no open errors), 1 otherwise.
Reads data/raw/sec/companyfacts/; writes nothing.
Thin entry point: the logic lives in finsight.ingestion.pipeline and finsight.validation.
"""

import argparse
import sys
from collections import Counter
from pathlib import Path

from finsight.catalog import load_catalog
from finsight.ingestion.pipeline import clean_company
from finsight.ingestion.raw import NotDownloaded, downloaded_ciks, load_raw
from finsight.validation import load_exceptions, load_golden, validate

RAW_DIR = Path(__file__).resolve().parents[1] / "data" / "raw"
SHOWN_PER_CHECK = 3


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ciks", nargs="*", help="SEC CIK numbers, e.g. 789019")
    parser.add_argument("--downloaded", action="store_true", help="every downloaded company")
    parser.add_argument("--all", action="store_true", help="show every finding, incl. info")
    args = parser.parse_args(argv)

    ciks = downloaded_ciks(RAW_DIR) if args.downloaded else args.ciks
    if not ciks:
        parser.error("give CIK numbers or --downloaded")
    catalog, golden, exceptions = load_catalog(), load_golden(), load_exceptions()
    failed = 0
    for cik in ciks:
        try:
            d = load_raw(cik, RAW_DIR)
        except NotDownloaded as err:
            print(err, file=sys.stderr)
            return 1
        result = validate(clean_company(d.raw, catalog, d.documents), catalog,
                          golden, exceptions)
        failed += not result.passed
        shown = [f for f in result.open if args.all or f.level != "info"]
        counts = Counter((f.level, f.check) for f in shown)
        verdict = "PASS" if result.passed else "FAIL"
        print(f"\n{verdict}  {result.name} (CIK {result.cik}): {len(result.errors)} errors, "
              f"{sum(f.level == 'warning' for f in result.open)} warnings, "
              f"{len(result.accepted)} accepted exceptions")
        for (level, check), n in sorted(counts.items()):
            print(f"  {n:5} {level:7} {check}")
        per_check: Counter = Counter()
        for f in shown:
            per_check[f.check] += 1
            if args.all or (f.level == "error" and per_check[f.check] <= SHOWN_PER_CHECK):
                period = (f" FY{f.fiscal_year}" if f.fiscal_year else "") + (f" Q{f.quarter}" if f.quarter else "")
                print(f"    [{f.level}] {f.check}: {f.metric or ''}{period}: {f.detail}")
    print(f"\n{len(ciks) - failed} of {len(ciks)} companies pass the gate")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
