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
import json
import sys
from collections import Counter
from pathlib import Path

from finsight.catalog import load_catalog
from finsight.ingestion.pipeline import clean_company
from finsight.ingestion.sec import load_filing_documents, raw_company_facts_path
from finsight.validation import load_exceptions, load_golden, validate

RAW_DIR = Path(__file__).resolve().parents[1] / "data" / "raw"
SHOWN_PER_CHECK = 3


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ciks", nargs="*", help="SEC CIK numbers, e.g. 789019")
    parser.add_argument("--downloaded", action="store_true", help="every downloaded company")
    parser.add_argument("--all", action="store_true", help="show every finding, incl. info")
    args = parser.parse_args(argv)

    paths = ([p for p in sorted((RAW_DIR / "sec" / "companyfacts").glob("CIK*.json"))
              if not p.name.endswith(".meta.json")] if args.downloaded
             else [raw_company_facts_path(c, RAW_DIR) for c in args.ciks])
    if not paths:
        parser.error("give CIK numbers or --downloaded")
    catalog, golden, exceptions = load_catalog(), load_golden(), load_exceptions()
    failed = 0
    for path in paths:
        if not path.exists():
            print(f"{path.name}: not downloaded; run download_sec_data.py first", file=sys.stderr)
            return 1
        raw = json.loads(path.read_text())
        documents = load_filing_documents(raw.get("cik", 0), RAW_DIR)  # scale evidence (D020)
        result = validate(clean_company(raw, catalog, documents), catalog,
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
    print(f"\n{len(paths) - failed} of {len(paths)} companies pass the gate")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
