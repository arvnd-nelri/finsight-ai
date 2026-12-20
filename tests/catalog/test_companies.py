"""Tests for companies.toml: names, tickers and checked reasons for missing values."""

import pytest

from finsight.catalog import load_catalog
from finsight.catalog.companies import load_companies


def test_the_15_companies_have_unique_tickers_and_known_reasons():
    companies, reasons = load_companies(metrics=set(load_catalog()))
    assert len(companies) == 15
    assert companies[51143].short_name == "IBM" and "Google" in companies[1652044].aliases
    assert len(reasons) == 27  # docs/AUDIT.md, Missing-Value Check; 14 more for D029 rejections
    assert {r.reason for r in reasons} == {"not reported", "reported, not in our data"}


def test_every_ticker_was_read_from_a_filing_cover():
    companies, _ = load_companies(metrics=set(load_catalog()))
    unchecked = [c.short_name for c in companies.values() if not c.ticker_source.startswith(("10-K cover", "10-Q cover"))]
    assert unchecked == []


@pytest.mark.parametrize("text, problem", [
    ('[[company]]\ncik = 1\nticker = "A"\nshort_name = "A"\nticker_source = "x"\n'
     '[[company]]\ncik = 2\nticker = "A"\nshort_name = "B"\nticker_source = "x"\n', "ticker"),
    ('[[company]]\ncik = 1\nticker = "A"\nshort_name = "A"\nticker_source = "x"\n'
     '[[missing]]\ncik = 1\nmetric = "revenue"\nfiscal_year = 2024\nreason = "probably zero"\nevidence = "x"\n',
     "unknown company or reason"),
    ('[[company]]\ncik = 1\nticker = "A"\nshort_name = "A"\nticker_source = "x"\n'
     '[[missing]]\ncik = 1\nmetric = "revenu"\nfiscal_year = 2024\nreason = "not reported"\nevidence = "x"\n',
     "unknown metric"),
])
def test_mistakes_in_the_file_are_refused(tmp_path, text, problem):
    path = tmp_path / "companies.toml"
    path.write_text(text)
    with pytest.raises(ValueError, match=problem):
        load_companies(path, metrics=set(load_catalog()))
