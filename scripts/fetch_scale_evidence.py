"""Download the filed statements needed as evidence for share counts in the wrong scale (D020).

Usage:
    python scripts/fetch_scale_evidence.py 1045810      # NVIDIA
    python scripts/fetch_scale_evidence.py --downloaded # every downloaded company

Cleans each company, asks the scale review which filings it wants to read
("in thousands" / "in millions" above the number), and downloads only those
primary documents into data/raw/sec/filings/CIK.../<accession>/ (with a
.meta.json each). Needs the SEC User-Agent in ~/.config/finsight-ai/sec.env.
Thin entry point: the logic lives in finsight.ingestion.scale and .sec.
"""

import argparse
from pathlib import Path

from finsight.catalog import load_catalog
from finsight.config import get_sec_user_agent
from finsight.ingestion.pipeline import clean_company
from finsight.ingestion.raw import downloaded_ciks, load_raw
from finsight.ingestion.sec import (
    SecClient,
    download_filing_document,
)

RAW_DIR = Path(__file__).resolve().parents[1] / "data" / "raw"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("ciks", nargs="*", help="SEC CIK numbers")
    parser.add_argument("--downloaded", action="store_true", help="every downloaded company")
    args = parser.parse_args(argv)
    ciks = downloaded_ciks(RAW_DIR) if args.downloaded else args.ciks
    if not ciks:
        parser.error("give CIK numbers or --downloaded")
    catalog = load_catalog()
    with SecClient(get_sec_user_agent()) as client:
        for cik in ciks:
            d = load_raw(cik, RAW_DIR)
            company = clean_company(d.raw, catalog, d.documents)
            wanted = company.scale.needs_statement
            if not wanted:
                continue
            print(f"{company.name}: {len(wanted)} filing(s) to read")
            for accn in wanted:
                saved = download_filing_document(d.raw.get("filers", {}).get(accn, cik), accn, client, RAW_DIR)
                print(f"  {accn}: {saved.relative_to(RAW_DIR) if saved else 'no primary document found'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
