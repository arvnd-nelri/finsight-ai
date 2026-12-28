"""One company under two SEC numbers: Exxon Mobil became ExxonMobil Holdings in July 2026 (D049)."""

import json

import pytest

from finsight.catalog.companies import Company, load_companies
from finsight.ingestion.raw import NotDownloaded, downloaded_ciks, load_raw, merge_facts
from finsight.ingestion.sec import raw_company_facts_path

OLD, NEW = 34088, 2115436


def entry(accn, val, end="2026-03-31"):
    return {"accn": accn, "val": val, "end": end, "form": "10-Q", "filed": "2026-05-04"}


def facts(cik, name, tags):
    return {"cik": cik, "entityName": name,
            "facts": {"us-gaap": {t: {"label": t, "units": {"USD": e}} for t, e in tags.items()}}}


@pytest.fixture
def files(tmp_path):
    old = facts(OLD, "Exxon Mobil Corporation", {"Assets": [entry("old-1", 5)]})
    new = facts(NEW, "ExxonMobil Holdings Corporation",
                {"Assets": [entry("new-1", 6, "2026-06-30")], "Cash": [entry("new-1", 1, "2026-06-30")]})
    for raw, day in ((old, "2026-11-25"), (new, "2026-12-28")):
        path = raw_company_facts_path(raw["cik"], tmp_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(raw))
        path.with_suffix(".meta.json").write_text(json.dumps({"retrieved_at": f"{day}T00:00:00+00:00"}))
    return tmp_path


def company(cik, *later):
    return {cik: Company(cik, "XOM", "Exxon Mobil", (), "test", later)}


def test_the_later_companys_facts_are_added_under_the_first_number(files):
    raw = load_raw(OLD, files, company(OLD, NEW)).raw
    assert raw["cik"] == OLD and raw["entityName"] == "Exxon Mobil Corporation"
    assert [e["val"] for e in raw["facts"]["us-gaap"]["Assets"]["units"]["USD"]] == [5, 6]
    assert "Cash" in raw["facts"]["us-gaap"]


def test_each_report_remembers_who_filed_it(files):
    assert load_raw(OLD, files, company(OLD, NEW)).raw["filers"] == {"new-1": NEW}


def test_a_report_in_both_files_is_counted_once():
    old = facts(OLD, "A", {"Assets": [entry("same", 5)]})
    merged = merge_facts(old, facts(NEW, "B", {"Assets": [entry("same", 5)]}))
    assert len(merged["facts"]["us-gaap"]["Assets"]["units"]["USD"]) == 1 and merged["filers"] == {}
    assert "filers" not in old  # the raw data itself is not changed


def test_the_data_is_as_old_as_its_oldest_file(files):
    both, one = load_raw(OLD, files, company(OLD, NEW)), load_raw(OLD, files, company(OLD))
    assert both.retrieved_at.date().isoformat() == "2026-11-25"
    assert both.sha256 != one.sha256 and "filers" not in one.raw


def test_a_missing_later_file_is_an_error_not_a_silent_gap(files):
    raw_company_facts_path(NEW, files).unlink()
    with pytest.raises(NotDownloaded, match="CIK0002115436"):
        load_raw(OLD, files, company(OLD, NEW))


def test_the_later_company_is_not_listed_as_a_company_of_its_own(files):
    assert downloaded_ciks(files, company(OLD, NEW)) == [OLD]


def test_exxon_lists_its_new_number():
    assert load_companies()[0][OLD].later_ciks == (NEW,)
