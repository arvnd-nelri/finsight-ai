"""Tests for the schema guide and the teaching examples (task 3.4, D031).

The file and near-copy checks need no database. Running the examples and
building the guide need the local PostgreSQL server and the read-only user;
they are skipped without them.
"""

import importlib.util
import tomllib
from pathlib import Path

import psycopg
import pytest

from finsight.catalog import load_catalog
from finsight.catalog.companies import load_companies
from finsight.config import ConfigError
from finsight.text_to_sql.guide import Example, build_guide, companies_named, load_examples, near_copies
from finsight.text_to_sql.runner import check_query, reader_conninfo, run_query

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("answer_key", ROOT / "scripts" / "answer_key.py")
answer_key = importlib.util.module_from_spec(spec)
spec.loader.exec_module(answer_key)

EXAMPLES = load_examples()
CATALOG = load_catalog()
COMPANIES, _ = load_companies(metrics=set(CATALOG))


def test_there_are_15_to_20_examples_and_at_least_one_without_a_query():
    assert 15 <= len(EXAMPLES) <= 20
    assert any(not e.sql for e in EXAMPLES), "teach at least one 'cannot answer' case"


def test_every_query_passes_the_runner_text_check():
    for e in EXAMPLES:
        if e.sql:
            check_query(e.sql)


def test_no_example_is_a_near_copy_of_a_test_question():
    assert near_copies(EXAMPLES, answer_key.load_questions(), COMPANIES, CATALOG) == []


def test_the_near_copy_check_catches_a_copy():
    """A test question with only the year changed must be caught."""
    q = next(q for q in answer_key.load_questions() if q["id"] == "1")  # Apple's revenue in fiscal 2024
    copy = Example("X1", q["question"].replace("2024", "2019"), "t", "n",
                   q["sql"].replace("2024", "2019"), {})
    assert near_copies([copy], [q], COMPANIES, CATALOG)


def test_companies_are_found_by_alias_and_ticker():
    found = {COMPANIES[c].short_name for c in companies_named("Google vs WMT and J&J", COMPANIES)}
    assert found == {"Alphabet", "Walmart", "Johnson & Johnson"}
    assert not companies_named("What is a T-bill?", COMPANIES)  # one-letter ticker 'T': by name only
    assert {COMPANIES[c].short_name for c in companies_named("AT&T's debt", COMPANIES)} == {"AT&T"}


def test_the_toml_file_is_shipped_with_the_package():
    text = (ROOT / "pyproject.toml").read_text()
    assert '"text_to_sql/*.md"' in text and '"text_to_sql/*.toml"' in text
    assert tomllib.loads((ROOT / "src/finsight/text_to_sql/examples.toml").read_text())["example"]


@pytest.fixture(scope="module")
def reader():
    try:
        conn = psycopg.connect(reader_conninfo(), connect_timeout=3, autocommit=True)
    except (ConfigError, psycopg.OperationalError) as err:
        pytest.skip(f"no database or no read-only user: {err}")
    with conn:
        yield conn


@pytest.mark.parametrize("example", [e for e in EXAMPLES if e.sql], ids=lambda e: e.id)
def test_example_runs_as_the_reader_and_gives_the_checked_result(reader, example):
    result = run_query(example.sql, reader)
    assert result.rows and not result.truncated
    first = dict(zip(result.columns, result.rows[0]))
    for column, want in example.check.items():
        got = first[column]
        assert ("" if got is None else str(got)) == want, f"{example.id}: {column}"


def test_the_guide_lists_every_company_and_metric(reader):
    guide = build_guide(reader, CATALOG)
    assert "{companies}" not in guide and "{metrics}" not in guide
    for c in COMPANIES.values():
        assert f"| {c.ticker} | {c.short_name} |" in guide
    for name in CATALOG:
        assert f"| {name} |" in guide
