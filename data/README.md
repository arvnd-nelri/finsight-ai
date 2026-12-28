# data/

Local data for FinSight AI. Most of it is **not committed to Git**.

| Folder | Contents | In Git? |
| --- | --- | --- |
| `raw/` | Untouched downloads from SEC EDGAR (JSON, filing text), kept as the source of truth | No |
| `processed/` | Not used so far: cleaned data goes straight into PostgreSQL | No |

Everything in `raw/` and `processed/` must be reproducible by running the
project's scripts, so it never needs to be committed.

## Layout

```text
raw/sec/companyfacts/
├── CIK0000789019.json        SEC response, byte-for-byte unchanged
└── CIK0000789019.meta.json   provenance: source URL, UTC time, size, SHA-256
raw/sec/frames/
├── us-gaap_Assets_USD_CY2025Q4I.json        one tag, one period, every company
└── us-gaap_Assets_USD_CY2025Q4I.meta.json   provenance (a 404 is recorded here only)
raw/sec/filings/CIK0001045810/0001045810-11-000015/
├── fy2011form10k.htm         a filed statement (primary document), unchanged
└── fy2011form10k.meta.json   provenance: source URL, index URL, time, SHA-256
```

Rebuild company facts with `python scripts/download_sec_data.py <CIK> [--force]`
and frames with `python scripts/check_catalog_coverage.py [--refresh]`
(both need `SEC_USER_AGENT` in `~/.config/finsight-ai/sec.env`).

Check the cleaned yearly data and its problem report (reads `raw/` only,
writes nothing) with `python scripts/clean_annual_data.py <CIK> [--all]`;
quarterly data with `python scripts/clean_quarterly_data.py <CIK> [--year FY]`.
Download the filed statements needed as scale evidence (only those the
review asks for) with `python scripts/fetch_scale_evidence.py --downloaded`.
Run the validation gate (must pass before loading) with
`python scripts/validate_data.py --downloaded`, then load with
`python scripts/load_database.py --downloaded`.
