"""Storing a report's pieces in PostgreSQL (task 4.2). Skipped without the local
server; never touches the real tables: a temporary schema, rolled back."""

import hashlib
import json

import psycopg
import pytest

from finsight.config import ConfigError, get_database_url
from finsight.db import create_tables
from finsight.reports.store import ReportError, create_report_tables, load_report

URL = "https://www.sec.gov/Archives/edgar/data/1/k24.htm"
HTML = ('<ix:header><xbrli:context id="c-1"><xbrli:endDate>2024-01-28</xbrli:endDate></xbrli:context>'
        + "".join(f'<ix:nonNumeric contextRef="c-1" name="dei:{name}" id="{name}">{value}</ix:nonNumeric>' for name, value in
                  {"DocumentFiscalYearFocus": 2024, "EntityCentralIndexKey": "0000000001", "DocumentType": "10-K"}.items())
        + '</ix:header><div id="p7"></div><div style="font-size:9pt;font-weight:700">Item 7. Results</div>'
        '<div style="font-size:9pt">Revenue rose because of new chips.</div>'
        '<table><tr><td>(In millions)</td><td>2024</td></tr><tr><td>Revenue</td><td>5</td></tr></table>')


@pytest.fixture
def conn():
    try:
        connection = psycopg.connect(get_database_url(), connect_timeout=3)
    except (ConfigError, psycopg.OperationalError) as err:
        pytest.skip(f"no database: {err}")
    with connection:
        connection.execute("CREATE SCHEMA finsight_test")
        connection.execute("SET LOCAL search_path TO finsight_test")
        create_report_tables(connection)
        yield connection
        connection.rollback()


def folder(tmp_path, html=HTML, **meta):
    (tmp_path / "k24.htm").write_text(html, encoding="utf-8")
    known = {"source_url": URL, "cik": "0000000001", "accession_number": "K24",
             "sha256": hashlib.sha256(html.encode()).hexdigest()}
    (tmp_path / "k24.meta.json").write_text(json.dumps(known | meta))
    return tmp_path


def test_a_stored_piece_knows_its_report_section_and_link(conn, tmp_path):
    assert load_report(conn, folder(tmp_path)) == 1
    assert conn.execute("SELECT accn, cik, form, fiscal_year, period_end::text, url FROM reports").fetchall() == [
        ("K24", 1, "10-K", 2024, "2024-01-28", URL)]
    [(number, item, headings, content, url, has_table)] = conn.execute(
        "SELECT piece, item, headings, content, url, has_table FROM report_pieces WHERE accn = 'K24'").fetchall()
    assert (number, item, headings, has_table) == (1, "7", ["Item 7. Results"], True)
    assert content == "Item 7. Results\nRevenue rose because of new chips.\n(In millions) | 2024\nRevenue | 5"
    assert url == URL + "#p7"


def test_loading_a_report_again_replaces_it(conn, tmp_path):
    load_report(conn, folder(tmp_path))
    load_report(conn, folder(tmp_path, HTML.replace("new chips", "new shoes")))
    contents = conn.execute("SELECT content FROM report_pieces").fetchall()
    assert len(contents) == 1 and "new shoes" in contents[0][0]


@pytest.mark.parametrize("change, words", [
    ({"sha256": "0" * 64}, "checksum"),
    ({"cik": "0000000002"}, "company"),
])
def test_a_changed_or_wrong_file_is_refused_and_nothing_is_stored(conn, tmp_path, change, words):
    with pytest.raises(ReportError, match=words):
        load_report(conn, folder(tmp_path, **change))
    assert conn.execute("SELECT count(*) FROM reports").fetchone() == (0,)


def test_rebuilding_the_number_tables_keeps_the_reports(conn, tmp_path):
    load_report(conn, folder(tmp_path))
    create_tables(conn, rebuild=True)
    assert conn.execute("SELECT count(*) FROM report_pieces").fetchone() == (1,)
