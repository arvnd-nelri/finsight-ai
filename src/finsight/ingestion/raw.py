"""Read one company's downloaded SEC data, also when it has two SEC numbers (D049).

A company that moves under a new parent company gets a new SEC number (CIK), and
its later reports are in that number's file only. Exxon Mobil (34088) became
ExxonMobil Holdings (2115436) on July 1, 2026. companies.toml lists the later
number, and the two files are joined here, when they are read:

    CIK0000034088.json + CIK0002115436.json  ->  one Exxon Mobil, under 34088

The files on disk stay as the SEC sent them. Each report remembers who filed it
("filers"), because its address at the SEC contains the filer's number.
"""

import copy
import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from finsight.catalog.companies import Company, load_companies
from finsight.ingestion.sec import load_filing_documents, raw_company_facts_path


class NotDownloaded(FileNotFoundError):
    """A file this company needs is not in data/raw."""


@dataclass(frozen=True)
class RawCompany:
    raw: dict               # the company-facts JSON, with "filers" if files were joined
    documents: dict[str, str]  # downloaded filed statements: accession number -> HTML
    sha256: str             # of all its files
    retrieved_at: datetime  # of its oldest file


def _known(companies: dict[int, Company] | None) -> dict[int, Company]:
    return load_companies()[0] if companies is None else companies


def all_ciks(cik: int | str, companies: dict[int, Company] | None = None) -> list[int]:
    """The company's SEC number, then its later ones."""
    company = _known(companies).get(int(cik))
    return [int(cik), *(company.later_ciks if company else ())]


def merge_facts(first: dict, later: dict) -> dict:
    """`first` with the reports of `later` added. A report in both is kept once."""
    out = copy.deepcopy(first)
    have = {e["accn"] for taxonomy in first["facts"].values() for tag in taxonomy.values()
            for entries in tag["units"].values() for e in entries}
    filers = out.setdefault("filers", {})
    for name, tags in later["facts"].items():
        for tag, body in tags.items():
            for unit, entries in body["units"].items():
                new = [e for e in entries if e["accn"] not in have]
                if not new:
                    continue
                kept = out["facts"].setdefault(name, {}).setdefault(tag, {**body, "units": {}})
                kept["units"].setdefault(unit, []).extend(new)
                filers.update({e["accn"]: int(later["cik"]) for e in new})
    return out


def load_raw(cik: int | str, raw_dir: Path, companies: dict[int, Company] | None = None) -> RawCompany:
    """Everything downloaded for one company. Raises NotDownloaded if a file is missing."""
    ciks = all_ciks(cik, companies)
    paths = [raw_company_facts_path(c, raw_dir) for c in ciks]
    if missing := [p.name for p in paths if not p.exists()]:
        raise NotDownloaded(f"not downloaded: {', '.join(missing)}; run download_sec_data.py {cik} first")
    contents = [p.read_bytes() for p in paths]
    raw = json.loads(contents[0])
    for content in contents[1:]:
        raw = merge_facts(raw, json.loads(content))
    documents = {accn: html for c in ciks for accn, html in load_filing_documents(c, raw_dir).items()}
    retrieved = [datetime.fromisoformat(json.loads(p.with_suffix(".meta.json").read_text())["retrieved_at"])
                 for p in paths]
    return RawCompany(raw, documents, hashlib.sha256(b"".join(contents)).hexdigest(), min(retrieved))


def downloaded_ciks(raw_dir: Path, companies: dict[int, Company] | None = None) -> list[int]:
    """Every downloaded company once: a later number belongs to its company."""
    later = {c for company in _known(companies).values() for c in company.later_ciks}
    found = [int(p.stem[3:]) for p in sorted((raw_dir / "sec" / "companyfacts").glob("CIK*.json"))
             if not p.name.endswith(".meta.json")]
    return [c for c in found if c not in later]
