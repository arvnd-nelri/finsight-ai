"""Our companies' names and tickers, and the checked reasons for missing values (companies.toml)."""

import tomllib
from dataclasses import dataclass
from pathlib import Path

COMPANIES_FILE = Path(__file__).with_name("companies.toml")
REASONS = ("not reported", "reported, not in our data")


@dataclass(frozen=True)
class Company:
    cik: int
    ticker: str
    short_name: str
    aliases: tuple[str, ...]
    ticker_source: str
    later_ciks: tuple[int, ...] = ()  # SEC numbers it files under later (ingestion/raw.py, D049)


@dataclass(frozen=True)
class MissingReason:
    cik: int
    metric: str
    fiscal_year: int
    reason: str
    evidence: str


def load_companies(path: Path = COMPANIES_FILE, metrics: set[str] | None = None
                   ) -> tuple[dict[int, Company], list[MissingReason]]:
    """The companies by CIK and the missing-value reasons, checked for mistakes."""
    data = tomllib.loads(path.read_text())
    companies: dict[int, Company] = {}
    for e in data.get("company", []):
        c = Company(e["cik"], e["ticker"], e["short_name"], tuple(e.get("aliases", [])), e["ticker_source"],
                    tuple(e.get("later_ciks", [])))
        if c.cik in companies or not c.ticker or not c.short_name:
            raise ValueError(f"company {c.cik}: listed twice, or no ticker or short name")
        companies[c.cik] = c
    numbers = [n for c in companies.values() for n in (c.cik, *c.later_ciks)]
    if len(numbers) != len(set(numbers)):
        raise ValueError("an SEC number is used for two companies")
    tickers = [c.ticker for c in companies.values()]
    if len(tickers) != len(set(tickers)):
        raise ValueError("a ticker is used for two companies")
    reasons, seen = [], set()
    for e in data.get("missing", []):
        r = MissingReason(e["cik"], e["metric"], e["fiscal_year"], e["reason"], e["evidence"])
        key = (r.cik, r.metric, r.fiscal_year)
        if r.cik not in companies or r.reason not in REASONS or not r.evidence or key in seen:
            raise ValueError(f"missing-value reason {key}: unknown company or reason, no evidence, or twice")
        if metrics is not None and r.metric not in metrics:
            raise ValueError(f"missing-value reason {key}: unknown metric")
        seen.add(key)
        reasons.append(r)
    return companies, reasons
