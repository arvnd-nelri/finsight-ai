"""Tags a company used for the wrong number, checked by a person (wrong_tags.toml, D029).

The catalog says which SEC tag means which metric for every company. A few
filings put a different number under a catalog tag (a sub-item, or a line
that is not our metric). Each entry here names the company, metric, tag and
filings, with the reason and the evidence found in the filings themselves.
The cleaner then passes the tag over; if nothing else gives the metric, the
value is kept marked rejected (never used), so nothing is silently dropped.
"""

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from finsight.catalog import Metric

WRONG_TAGS_FILE = Path(__file__).with_name("wrong_tags.toml")
_ACCN = re.compile(r"^\d{10}-\d{2}-\d{6}$")


@dataclass(frozen=True)
class WrongTag:
    cik: int
    metric: str
    tag: str
    filings: frozenset[str] | None  # None = every filing of the company
    reason: str
    evidence: str

    def applies(self, metric: str, tag: str, accn: str) -> bool:
        return metric == self.metric and tag == self.tag and (self.filings is None or accn in self.filings)


def load_wrong_tags(catalog: dict[str, Metric], path: Path = WRONG_TAGS_FILE) -> dict[int, list[WrongTag]]:
    """The entries by CIK, checked for mistakes: the metric must exist and the
    tag must be one of its catalog tags; reason and evidence are required."""
    data = tomllib.loads(path.read_text())
    out: dict[int, list[WrongTag]] = {}
    seen = set()
    for e in data.get("wrong_tag", []):
        key = (e.get("cik"), e.get("metric"), e.get("tag"))
        filings = e.get("filings")
        if filings == "all":
            accns = None
        elif isinstance(filings, list) and filings and all(_ACCN.match(a) for a in filings):
            accns = frozenset(filings)
        else:
            raise ValueError(f"wrong tag {key}: filings must be \"all\" or a list of accession numbers")
        metric = catalog.get(e.get("metric"))
        if metric is None or e.get("tag") not in metric.tags:
            raise ValueError(f"wrong tag {key}: unknown metric, or the tag is not one of its catalog tags")
        if not e.get("reason") or not e.get("evidence") or key in seen:
            raise ValueError(f"wrong tag {key}: no reason or evidence, or listed twice")
        seen.add(key)
        out.setdefault(e["cik"], []).append(
            WrongTag(e["cik"], e["metric"], e["tag"], accns, e["reason"], e["evidence"]))
    return out
