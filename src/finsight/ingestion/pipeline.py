"""Run every cleaning step for one company (annual and quarterly).

One entry point, so the validation gate and the database loader always see
exactly the same cleaned data.
"""

from dataclasses import dataclass

from finsight.catalog import Metric
from finsight.ingestion.annual import (
    Fact,
    MetricValue,
    annual_facts,
    map_to_metrics,
    mark_defaults,
    wanted_tags,
)
from finsight.ingestion.quarterly import (
    Key,
    QuarterFact,
    QuarterValue,
    build_quarters,
    mark_quarter_defaults,
    name_quarterly,
    quarterly_facts,
)
from finsight.ingestion.splits import Split, adjust_annual, adjust_quarters, find_splits


@dataclass(frozen=True)
class CleanedCompany:
    """Everything the cleaning steps produce for one company-facts file."""

    cik: int
    name: str
    raw: dict  # the SEC company-facts JSON, unchanged
    annual_facts: list[Fact]
    annual: list[MetricValue]  # every version; defaults marked
    quarterly_facts: list[QuarterFact]
    named_quarterly: dict[Key, list[MetricValue]]  # every reported version per quarter
    quarters: list[QuarterValue]  # every version; defaults marked
    splits: tuple[Split, ...] = ()  # stock splits found; per-share defaults adjusted (D018)


def clean_company(raw: dict, catalog: dict[str, Metric]) -> CleanedCompany:
    wanted = wanted_tags(catalog)
    facts = annual_facts(raw, wanted)
    annual = mark_defaults(map_to_metrics(facts, catalog))
    qfacts = quarterly_facts(raw, wanted)
    named = name_quarterly(qfacts, catalog)
    quarters = mark_quarter_defaults(build_quarters(named, catalog, annual))
    splits = find_splits(annual, named)
    return CleanedCompany(int(raw.get("cik", 0)), raw.get("entityName", ""), raw,
                          facts, adjust_annual(annual, splits), qfacts, named,
                          adjust_quarters(quarters, splits), tuple(splits))
