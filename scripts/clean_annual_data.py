"""Clean annual (10-K) data for downloaded companies and print the problem report.

Usage:
    python scripts/clean_annual_data.py 789019             # Microsoft
    python scripts/clean_annual_data.py 789019 104169 --all  # every problem line
    python scripts/clean_annual_data.py 789019 --table 5     # last 5 years as a table

Reads data/raw/sec/companyfacts/ (download first with download_sec_data.py).
Nothing is written yet: loading into the database is task 2.5.
Thin entry point: the logic lives in finsight.ingestion.annual and annual_checks.
"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from finsight.catalog import load_catalog
from finsight.ingestion.annual import annual_facts, map_to_metrics, mark_defaults, wanted_tags
from finsight.ingestion.annual_checks import check_annual
from finsight.ingestion.sec import raw_company_facts_path

RAW_DIR = Path(__file__).resolve().parents[1] / "data" / "raw"
SHOWN_PER_CHECK = 5


def _show(value: float, unit: str) -> str:
    """USD in billions, per-share values as they are, share counts in billions."""
    return f"{value:,.2f}" if unit == "USD/shares" else f"{value / 1e9:,.1f}"


def print_table(defaults, catalog, years: list[int]) -> None:
    """One row per metric, one column per fiscal year; * marks a derived value."""
    cell = {(v.metric, v.fiscal_year): v for v in defaults}
    print("\n  Default values (USD and shares in billions; per-share in USD; * = derived)")
    print("  " + "metric".ljust(28) + "".join(f"FY{y}".rjust(11) for y in years))
    for name, m in catalog.items():
        row = []
        for y in years:
            v = cell.get((name, y))
            row.append("-" if v is None else _show(v.value, m.unit) + ("*" if v.kind == "derived" else " "))
        print("  " + name.ljust(28) + "".join(c.rjust(11) for c in row))
    print()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ciks", nargs="+", help="SEC CIK numbers, e.g. 789019")
    parser.add_argument("--all", action="store_true", help="show every problem line")
    parser.add_argument("--table", type=int, metavar="YEARS",
                        help="print the default values for the last YEARS fiscal years")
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
        facts = annual_facts(raw, wanted)
        values = mark_defaults(map_to_metrics(facts, catalog))
        defaults = [v for v in values if v.is_default]
        years = sorted({v.fiscal_year for v in defaults})
        print(f"\n{raw.get('entityName', cik)} (CIK {cik})")
        print(f"  {len(facts):,} annual SEC values -> {len(values):,} rows, "
              f"{len(defaults):,} defaults, FY{years[0]}-FY{years[-1]}, "
              f"{len({v.metric for v in defaults})} of {len(catalog)} metrics found")

        if args.table:
            print_table(defaults, catalog, years[-args.table:])

        problems = check_annual(raw, catalog, wanted, facts, values)
        counts = Counter((p.level, p.check) for p in problems)
        print("  Problems: " + (", ".join(f"{n} {lvl} {chk}" for (lvl, chk), n in counts.items())
                                or "none"))
        shown: Counter = Counter()
        for p in problems:
            shown[p.check] += 1
            if args.all or shown[p.check] <= SHOWN_PER_CHECK:
                year = f" FY{p.fiscal_year}" if p.fiscal_year else ""
                print(f"    [{p.level}] {p.check}: {p.subject}{year}: {p.detail}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
