"""The schema guide the AI reads before writing SQL (task 3.4).

`guide.md` holds the hand-written rules; the company and metric tables are
filled in from the database and the metric catalog, so they never drift from
the data. The text is the same on every call until the data change, so it can
be cached by the model API (prompt caching needs an unchanged prefix).
"""

import re
import tomllib
from dataclasses import dataclass
from importlib import resources

import psycopg

from finsight.catalog import Metric, load_catalog
from finsight.catalog.companies import Company

STATEMENT = {"income": "income statement", "balance": "balance sheet", "cash_flow": "cash flow statement"}


def _table(header: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "| " + " | ".join("---" for _ in header) + " |"]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return "\n".join(lines)


def companies_table(conn: psycopg.Connection) -> str:
    rows = conn.execute(
        """SELECT c.ticker, c.short_name, array_to_string(c.aliases, ', '), c.name,
                  to_char(k.latest_year_end, 'Mon DD, YYYY'), k.first_fiscal_year, k.last_fiscal_year,
                  to_char(k.latest_quarter_end, 'Mon DD, YYYY')
           FROM companies c JOIN company_coverage k USING (cik) ORDER BY c.short_name""").fetchall()
    return _table(["ticker", "short_name", "aliases", "legal name", "latest fiscal year ended",
                   "fiscal years", "latest quarter ended"],
                  [[t, s, a or "", n, end, f"{lo}-{hi}", q] for t, s, a, n, end, lo, hi, q in rows])


def metrics_table(catalog: dict[str, Metric]) -> str:
    return _table(["metric", "meaning", "statement", "unit", "kind", "quarters add up to the year"],
                  [[m.name, m.label, STATEMENT[m.statement], m.unit,
                    "balance at a date" if m.period_type == "instant" else "total for the period",
                    "yes" if m.subtractable and m.period_type == "duration" else "no"]
                   for m in catalog.values()])


@dataclass(frozen=True)
class Example:
    id: str
    question: str
    teaches: str
    note: str
    sql: str  # empty: the database cannot answer
    check: dict[str, str]


def load_examples() -> list[Example]:
    """The teaching examples (examples.toml), checked for missing fields and repeated ids."""
    entries = tomllib.loads(resources.files("finsight.text_to_sql").joinpath("examples.toml").read_text())["example"]
    examples = [Example(e["id"], e["question"], e["teaches"], e["note"], e["sql"].strip(), e.get("check", {}))
                for e in entries]
    ids = [e.id for e in examples]
    if len(ids) != len(set(ids)) or any(not (e.question and e.teaches and e.note) for e in examples):
        raise ValueError("examples.toml: repeated id, or an example without question, teaches or note")
    return examples


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9&]+", text.lower()))


def companies_named(text: str, companies: dict[int, Company]) -> frozenset[int]:
    """CIKs of the companies a question names (ticker, short name or alias)."""
    words, low = _words(text), text.lower()
    found = set()
    for c in companies.values():
        names = [c.short_name, *c.aliases]
        if c.ticker.lower() in words and len(c.ticker) > 1 or any(re.search(rf"\b{re.escape(n.lower())}", low) for n in names):
            found.add(c.cik)
    return frozenset(found)


def metrics_used(sql: str, catalog: dict[str, Metric]) -> frozenset[str]:
    return frozenset(m for m in catalog if re.search(rf"\b{m}\b", sql))


def near_copies(examples: list[Example], questions: list[dict], companies: dict[int, Company],
                catalog: dict[str, Metric]) -> list[tuple[str, str, str]]:
    """(example id, test question id, why) for every example too close to a test question:
    the same named companies and the same metrics (only the year changed), or mostly the same words."""
    found = []
    for e in examples:
        e_co, e_me, e_words = companies_named(e.question, companies), metrics_used(e.sql, catalog), _words(e.question)
        for q in questions:
            q_words = _words(q["question"])
            overlap = len(e_words & q_words) / len(e_words | q_words)
            if e.sql and q.get("sql") and e_co == companies_named(q["question"], companies) \
                    and e_me and e_me == metrics_used(q["sql"], catalog):
                found.append((e.id, q["id"], "same companies and metrics"))
            elif overlap >= 0.6:
                found.append((e.id, q["id"], f"{overlap:.0%} of the words are the same"))
    return found


def build_guide(conn: psycopg.Connection, catalog: dict[str, Metric] | None = None) -> str:
    """The full guide: rules plus today's company and metric tables."""
    template = resources.files("finsight.text_to_sql").joinpath("guide.md").read_text()
    return template.replace("{companies}", companies_table(conn)).replace(
        "{metrics}", metrics_table(load_catalog() if catalog is None else catalog))
