"""Run every cleaning step for one company (annual and quarterly).

One entry point, so the validation gate and the database loader always see
exactly the same cleaned data.
"""

from dataclasses import dataclass

from finsight.catalog import Metric, load_catalog
from finsight.catalog.wrong_tags import WrongTag, load_wrong_tags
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
from finsight.ingestion.scale import ScaleReview, apply_to_annual, quarterly_overrides, review_share_scale
from finsight.ingestion.formulas import review_formulas
from finsight.ingestion.signs import review_signs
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
    named_quarterly: dict[Key, list[MetricValue]]  # every version per quarter, exactly as filed
    quarters: list[QuarterValue]  # every version; defaults marked
    splits: tuple[Split, ...] = ()  # stock splits found; per-share defaults adjusted (D018)
    scale: ScaleReview = ScaleReview()  # share counts in the wrong scale: corrections, evidence (D020)


def clean_company(raw: dict, catalog: dict[str, Metric],
                  documents: dict[str, str] | None = None,
                  wrong: list[WrongTag] | None = None) -> CleanedCompany:
    """`documents`: downloaded filed statements (accession number -> HTML),
    used only as evidence for share counts in the wrong scale.
    `wrong`: tags this company used for the wrong number (D029); by default
    its entries in wrong_tags.toml."""
    if wrong is None:
        wrong = load_wrong_tags(load_catalog()).get(int(raw.get("cik", 0)), [])
    wanted = wanted_tags(catalog)
    facts = annual_facts(raw, wanted)
    qfacts = quarterly_facts(raw, wanted)
    named = name_quarterly(qfacts, catalog, wrong)
    # Signs first (D023), on annual and quarterly values together: a filing's
    # wrong sign can be proven by any period it shares with another filing.
    signs = review_signs(map_to_metrics(facts, catalog, wrong), named)
    # Then formulas the company's own figures contradict (D026, Deere gross profit).
    formulas = review_formulas(signs.annual, signs.named)
    annual = mark_defaults(formulas.annual)
    # Splits first (scale errors of about 1,000x are never taken for splits),
    # then scale corrections on the as-filed values, then split adjustment of
    # the corrected defaults: each factor is applied once.
    splits = find_splits(annual, named)
    scale = review_share_scale(annual, named, splits, documents)
    annual = apply_to_annual(annual, scale)
    built, overrides = quarterly_overrides(formulas.named, scale)
    quarters = mark_quarter_defaults(build_quarters(built, catalog, annual, overrides))
    return CleanedCompany(int(raw.get("cik", 0)), raw.get("entityName", ""), raw,
                          facts, adjust_annual(annual, splits), qfacts, named,
                          adjust_quarters(quarters, splits), tuple(splits), scale)
