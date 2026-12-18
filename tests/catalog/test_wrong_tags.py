"""Tests for wrong_tags.toml: tags a company used for the wrong number (D029)."""

import pytest

from finsight.catalog import load_catalog
from finsight.catalog.wrong_tags import load_wrong_tags

GOOD = ('[[wrong_tag]]\ncik = 1\nmetric = "revenue"\ntag = "Revenues"\nfilings = ["0000000001-24-000001"]\n'
        'reason = "the sales line"\nevidence = "printed statement"\n')


def test_the_real_list_loads():
    entries = load_wrong_tags(load_catalog())
    assert {cik: sorted(e.metric for e in es) for cik, es in entries.items()} == {
        320193: ["depreciation_amortization", "depreciation_amortization"],
        34088: ["accounts_receivable", "long_term_debt", "revenue"],
        315189: ["operating_income"],
        78003: ["short_term_investments"],
        200406: ["acquisitions_paid", "acquisitions_paid"],
    }
    [deere] = entries[315189]
    assert deere.filings is None and deere.applies("operating_income", "OperatingIncomeLoss", "any")


def test_a_good_entry(tmp_path):
    path = tmp_path / "wrong_tags.toml"
    path.write_text(GOOD)
    [e] = load_wrong_tags(load_catalog(), path)[1]
    assert e.applies("revenue", "Revenues", "0000000001-24-000001")
    assert not e.applies("revenue", "Revenues", "0000000001-24-000002")


@pytest.mark.parametrize("change, problem", [
    (('"revenue"', '"revenu"'), "unknown metric"),
    (('"Revenues"', '"Assets"'), "not one of its catalog tags"),
    (('["0000000001-24-000001"]', '["24-1"]'), "accession numbers"),
    (('["0000000001-24-000001"]', '[]'), "accession numbers"),
    (('"printed statement"', '""'), "no reason or evidence"),
    (('filings = ["0000000001-24-000001"]', 'filings = ["0000000001-24-000001"]\nperiods = ["2024-01-01"]'), "start/end"),
])
def test_mistakes_in_the_file_are_refused(tmp_path, change, problem):
    path = tmp_path / "wrong_tags.toml"
    path.write_text(GOOD.replace(*change))
    with pytest.raises(ValueError, match=problem):
        load_wrong_tags(load_catalog(), path)


def test_an_entry_listed_twice_is_refused(tmp_path):
    path = tmp_path / "wrong_tags.toml"
    path.write_text(GOOD + GOOD)
    with pytest.raises(ValueError, match="twice"):
        load_wrong_tags(load_catalog(), path)


def test_periods_limit_an_entry(tmp_path):
    path = tmp_path / "wrong_tags.toml"
    path.write_text(GOOD.replace('filings = ["0000000001-24-000001"]',
                                 'filings = ["0000000001-24-000001"]\nperiods = ["2024-01-01/2024-03-31"]'))
    [e] = load_wrong_tags(load_catalog(), path)[1]
    assert e.applies("revenue", "Revenues", "0000000001-24-000001", "2024-01-01", "2024-03-31")
    assert not e.applies("revenue", "Revenues", "0000000001-24-000001", "2024-01-01", "2024-06-30")
