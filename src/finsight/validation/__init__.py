"""Validation gate: cleaned data enters the database only if it passes.

A company passes when it has no open errors. An error is open unless it is
listed in exceptions.toml with a reason (reviewed by a person). Warnings
never block; reviewed warnings can be listed too, so the report shows only
new ones.
"""

import tomllib
from dataclasses import dataclass
from importlib import resources

from finsight.catalog import Metric
from finsight.ingestion.pipeline import CleanedCompany
from finsight.validation.checks import Finding, run_checks

__all__ = ["Finding", "GateResult", "accepted_reason", "load_exceptions", "load_golden", "validate"]


def _load(name: str, key: str) -> list[dict]:
    text = resources.files("finsight.validation").joinpath(name).read_text()
    return tomllib.loads(text).get(key, [])


def load_golden() -> list[dict]:
    """Values checked by hand against filed statements (golden.toml)."""
    return _load("golden.toml", "value")


def load_exceptions() -> list[dict]:
    """Reviewed findings that are accepted, each with a reason (exceptions.toml)."""
    rows = _load("exceptions.toml", "exception")
    for r in rows:
        if not r.get("reason"):
            raise ValueError(f"exception without a reason: {r}")
    return rows


def accepted_reason(f: Finding, exceptions: list[dict]) -> str | None:
    """Why a person accepted this finding, or None if it is not accepted."""
    return next((e["reason"] for e in exceptions
                 if e["cik"] == f.cik and e["check"] == f.check and e.get("metric") == f.metric
                 and e.get("fiscal_year") == f.fiscal_year and e.get("quarter") == f.quarter), None)


@dataclass(frozen=True)
class GateResult:
    cik: int
    name: str
    open: list[Finding]  # not reviewed
    accepted: list[Finding]  # listed in exceptions.toml

    @property
    def errors(self) -> list[Finding]:
        return [f for f in self.open if f.level == "error"]

    @property
    def passed(self) -> bool:
        return not self.errors


def validate(company: CleanedCompany, catalog: dict[str, Metric],
             golden: list[dict] | None = None, exceptions: list[dict] | None = None) -> GateResult:
    golden = load_golden() if golden is None else golden
    exceptions = load_exceptions() if exceptions is None else exceptions
    findings = run_checks(company, catalog, golden)
    accepted = [f for f in findings if accepted_reason(f, exceptions)]
    open_ = [f for f in findings if not accepted_reason(f, exceptions)]
    return GateResult(company.cik, company.name, open_, accepted)
