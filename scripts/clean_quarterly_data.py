"""Clean quarterly (10-Q) data for downloaded companies and print the problem report.

Usage:
    python scripts/clean_quarterly_data.py 789019               # Microsoft
    python scripts/clean_quarterly_data.py 789019 --year 2025   # FY2025 by quarter
    python scripts/clean_quarterly_data.py 789019 104169 --all  # every problem line

Reads data/raw/sec/companyfacts/ (download first with download_sec_data.py).
Nothing is written yet: loading into the database is task 2.5.
Thin entry point: the logic lives in finsight.ingestion.annual and quarterly.
"""

import argparse
import json
import sys
from pathlib import Path

from finsight.catalog import load_catalog
from finsight.ingestion.annual import annual_facts, map_to_metrics, mark_defaults, wanted_tags
from finsight.ingestion.quarterly import (
    build_quarters,
    mark_quarter_defaults,
    name_quarterly,
    quarterly_facts,
    quarters_add_up,
)
from finsight.ingestion.sec import raw_company_facts_path

RAW_DIR = Path(__file__).resolve().parents[1] / "data" / "raw"
SHOWN = 10


def _show(value: float, unit: str) -> str:
    """USD in billions, per-share values as they are, share counts in billions."""
    return f"{value:,.2f}" if unit == "USD/shares" else f"{value / 1e9:,.1f}"


def print_year(defaults, catalog, fy: int) -> None:
    """One row per metric, one column per quarter; * marks a derived value."""
    cell = {(v.metric, v.quarter): v for v in defaults if v.fiscal_year == fy}
    print(f"\n  FY{fy} default values (USD and shares in billions; per-share in USD; "
          "* = derived; - = not available)")
    print("  " + "metric".ljust(28) + "".join(f"Q{q}".rjust(10) for q in (1, 2, 3, 4)))
    for name, m in catalog.items():
        row = []
        for q in (1, 2, 3, 4):
            v = cell.get((name, q))
            row.append("-" if v is None else _show(v.value, m.unit) + ("*" if v.kind == "derived" else " "))
        print("  " + name.ljust(28) + "".join(c.rjust(10) for c in row))
    print()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ciks", nargs="+", help="SEC CIK numbers, e.g. 789019")
    parser.add_argument("--all", action="store_true", help="show every problem line")
    parser.add_argument("--year", type=int, metavar="FY", help="print one fiscal year by quarter")
    args = parser.parse_args(argv)

    catalog = load_catalog()
    wanted = wanted_tags(catalog)
    for cik in args.ciks:
        path = raw_company_facts_path(cik, RAW_DIR)
        if not path.exists():
            print(f"{cik}: not downloaded ({path.name}); run download_sec_data.py first",
                  file=sys.stderr)
            return 1
        raw = json.loads(path.read_text())
        annual = mark_defaults(map_to_metrics(annual_facts(raw, wanted), catalog))
        facts = quarterly_facts(raw, wanted)
        values = mark_quarter_defaults(build_quarters(name_quarterly(facts, catalog), catalog, annual))
        defaults = [v for v in values if v.is_default]
        years = sorted({v.fiscal_year for v in defaults})
        derived = sum(v.kind == "derived" for v in defaults)
        print(f"\n{raw.get('entityName', cik)} (CIK {cik})")
        print(f"  {len(facts):,} quarterly SEC values -> {len(values):,} rows, "
              f"{len(defaults):,} defaults ({derived:,} derived), FY{years[0]}-FY{years[-1]}")

        if args.year:
            print_year(defaults, catalog, args.year)

        problems = quarters_add_up(values, annual, catalog)
        print(f"  Problems: {len(problems)} years where the quarters do not add up" if problems
              else "  Problems: none")
        for p in problems if args.all else problems[:SHOWN]:
            print(f"    [{p.level}] {p.subject} FY{p.fiscal_year}: {p.detail}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
