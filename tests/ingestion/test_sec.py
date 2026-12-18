"""Tests for finsight.ingestion.sec. No real network: a fake transport plays the SEC."""

import hashlib
import json

import httpx
import pytest

from finsight.ingestion.sec import (
    SecClient,
    company_facts_url,
    download_company_facts,
    download_frame,
    frame_url,
    load_frame,
    normalize_cik,
    raw_company_facts_path,
    raw_frame_path,
)

USER_AGENT = "Test User test@example.com"
# A tiny stand-in for the real response. Placeholder values, not real figures.
FAKE_FACTS = json.dumps(
    {"cik": 789019, "entityName": "MICROSOFT CORP", "facts": {}}
).encode()


def make_client(handler) -> SecClient:
    """A SecClient whose requests go to `handler` instead of the internet."""
    return SecClient(USER_AGENT, min_interval=0, transport=httpx.MockTransport(handler))


class Recorder:
    """Fake SEC server: records each request and returns a canned response."""

    def __init__(self, status: int = 200, body: bytes = FAKE_FACTS):
        self.requests: list[httpx.Request] = []
        self.status, self.body = status, body

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return httpx.Response(self.status, content=self.body)


# --- CIK and URL helpers -----------------------------------------------------


@pytest.mark.parametrize("cik", [789019, "789019", "0000789019", " 789019 "])
def test_normalize_cik_pads_to_ten_digits(cik):
    assert normalize_cik(cik) == "0000789019"


@pytest.mark.parametrize("bad", ["MSFT", "", "12345678901", "-1"])
def test_normalize_cik_rejects_invalid(bad):
    with pytest.raises(ValueError):
        normalize_cik(bad)


def test_company_facts_url():
    assert (
        company_facts_url(789019)
        == "https://data.sec.gov/api/xbrl/companyfacts/CIK0000789019.json"
    )


def test_raw_path_layout(tmp_path):
    path = raw_company_facts_path(789019, tmp_path)
    assert path == tmp_path / "sec" / "companyfacts" / "CIK0000789019.json"


# --- SecClient ---------------------------------------------------------------


def test_client_sends_user_agent():
    server = Recorder()
    with make_client(server) as client:
        client.get(company_facts_url(789019))
    assert server.requests[0].headers["User-Agent"] == USER_AGENT


def test_client_raises_on_http_error():
    with make_client(Recorder(status=404, body=b"not found")) as client:
        with pytest.raises(httpx.HTTPStatusError):
            client.get(company_facts_url(789019))


def test_client_waits_between_requests(monkeypatch):
    sleeps: list[float] = []
    monkeypatch.setattr("finsight.ingestion.sec.time.sleep", sleeps.append)
    client = SecClient(
        USER_AGENT, min_interval=0.2, transport=httpx.MockTransport(Recorder())
    )
    client.get(company_facts_url(789019))
    client.get(company_facts_url(789019))
    client.close()
    assert len(sleeps) == 1 and 0 < sleeps[0] <= 0.2


# --- download_company_facts --------------------------------------------------


def test_download_saves_response_unchanged(tmp_path):
    with make_client(Recorder()) as client:
        path = download_company_facts(789019, client, tmp_path)
    assert path == raw_company_facts_path(789019, tmp_path)
    assert path.read_bytes() == FAKE_FACTS


def test_download_writes_provenance_metadata(tmp_path):
    with make_client(Recorder()) as client:
        path = download_company_facts(789019, client, tmp_path)
    meta = json.loads(path.with_suffix(".meta.json").read_text())
    assert meta["source_url"] == company_facts_url(789019)
    assert meta["cik"] == "0000789019"
    assert meta["entity_name"] == "MICROSOFT CORP"
    assert meta["http_status"] == 200
    assert meta["size_bytes"] == len(FAKE_FACTS)
    assert meta["sha256"] == hashlib.sha256(FAKE_FACTS).hexdigest()
    assert meta["retrieved_at"].endswith("+00:00")  # stored in UTC


def test_download_skips_existing_file(tmp_path):
    server = Recorder()
    with make_client(server) as client:
        download_company_facts(789019, client, tmp_path)
        download_company_facts(789019, client, tmp_path)
    assert len(server.requests) == 1


def test_download_force_fetches_again(tmp_path):
    server = Recorder()
    with make_client(server) as client:
        download_company_facts(789019, client, tmp_path)
        download_company_facts(789019, client, tmp_path, force=True)
    assert len(server.requests) == 2


def test_download_rejects_response_for_wrong_company(tmp_path):
    other = json.dumps({"cik": 320193, "facts": {}}).encode()
    with make_client(Recorder(body=other)) as client:
        with pytest.raises(ValueError, match="does not match"):
            download_company_facts(789019, client, tmp_path)
    assert not raw_company_facts_path(789019, tmp_path).exists()


def test_download_does_not_save_on_http_error(tmp_path):
    with make_client(Recorder(status=403, body=b"blocked")) as client:
        with pytest.raises(httpx.HTTPStatusError):
            download_company_facts(789019, client, tmp_path)
    assert not raw_company_facts_path(789019, tmp_path).exists()


# --- Frames ------------------------------------------------------------------------

# Placeholder frame: made-up CIKs and values, not real figures.
FAKE_FRAME = json.dumps({
    "taxonomy": "us-gaap", "tag": "Revenues", "uom": "USD", "ccp": "CY2025",
    "data": [{"cik": 1, "val": 100}, {"cik": 2, "val": 200}],
}).encode()


def test_frame_url_and_path_spell_per_share_units_the_sec_way(tmp_path):
    assert frame_url("EarningsPerShareDiluted", "USD/shares", "CY2025") == (
        "https://data.sec.gov/api/xbrl/frames/us-gaap/EarningsPerShareDiluted/"
        "USD-per-shares/CY2025.json"
    )
    assert raw_frame_path("Assets", "USD", "CY2025Q4I", tmp_path) == (
        tmp_path / "sec" / "frames" / "us-gaap_Assets_USD_CY2025Q4I.json"
    )


def test_download_frame_saves_unchanged_with_metadata(tmp_path):
    with make_client(Recorder(body=FAKE_FRAME)) as client:
        path = download_frame("Revenues", "USD", "CY2025", client, tmp_path)
    assert path.read_bytes() == FAKE_FRAME
    meta = json.loads(path.with_suffix(".meta.json").read_text())
    assert meta["tag"] == "Revenues" and meta["http_status"] == 200
    assert meta["sha256"] == hashlib.sha256(FAKE_FRAME).hexdigest()
    assert load_frame(path) == {1: 100, 2: 200}


def test_download_frame_404_returns_none_and_is_remembered(tmp_path):
    server = Recorder(status=404, body=b"not found")
    with make_client(server) as client:
        assert download_frame("NoSuchTag", "USD", "CY2025", client, tmp_path) is None
        assert download_frame("NoSuchTag", "USD", "CY2025", client, tmp_path) is None
    assert len(server.requests) == 1  # the second call used the remembered 404
    path = raw_frame_path("NoSuchTag", "USD", "CY2025", tmp_path)
    assert not path.exists()  # nothing the SEC did not send is saved as data
    assert json.loads(path.with_suffix(".meta.json").read_text())["http_status"] == 404
    assert load_frame(None) == {}


def test_download_frame_skips_existing_unless_forced(tmp_path):
    server = Recorder(body=FAKE_FRAME)
    with make_client(server) as client:
        download_frame("Revenues", "USD", "CY2025", client, tmp_path)
        download_frame("Revenues", "USD", "CY2025", client, tmp_path)
        download_frame("Revenues", "USD", "CY2025", client, tmp_path, force=True)
    assert len(server.requests) == 2


def test_download_frame_rejects_a_different_tag(tmp_path):
    with make_client(Recorder(body=FAKE_FRAME)) as client:
        with pytest.raises(ValueError, match="not the frame"):
            download_frame("Assets", "USD", "CY2025Q4I", client, tmp_path)
    assert not raw_frame_path("Assets", "USD", "CY2025Q4I", tmp_path).exists()


def test_download_frame_other_http_errors_still_raise(tmp_path):
    with make_client(Recorder(status=503, body=b"busy")) as client:
        with pytest.raises(httpx.HTTPStatusError):
            download_frame("Revenues", "USD", "CY2025", client, tmp_path)


# --- Filed documents (scale evidence, D020) ---------------------------------------


def test_primary_document_is_the_10k_or_10q_row_of_the_index():
    from finsight.ingestion.sec import primary_document
    index = ("<table><tr><th>Seq</th></tr>"
             "<tr><td>1</td><td>ANNUAL REPORT</td><td><a href=\"/Archives/x/fy2011form10k.htm\">fy2011form10k.htm</a></td>"
             "<td>10-K</td><td>3078290</td></tr>"
             "<tr><td>2</td><td>CONSENT</td><td><a href=\"/Archives/x/consent.htm\">consent.htm</a></td>"
             "<td>EX-23.1</td><td>4441</td></tr></table>")
    assert primary_document(index) == "/Archives/x/fy2011form10k.htm"
    assert primary_document("<table><tr><td>EX-21</td><td><a href=\"a.htm\">a</a></td></tr></table>") is None


def test_primary_document_skips_the_inline_xbrl_viewer():
    # Newer indexes link to the SEC viewer page, not the 10-K itself.
    from finsight.ingestion.sec import primary_document
    index = ("<table><tr><td>1</td><td>10-K</td>"
             "<td><a href=\"/ix?doc=/Archives/edgar/data/320187/000032018724000044/nke-20240531.htm\">"
             "nke-20240531.htm</a></td><td>10-K</td></tr></table>")
    assert primary_document(index) == "/Archives/edgar/data/320187/000032018724000044/nke-20240531.htm"


def test_filing_index_url_and_document_loading(tmp_path):
    from finsight.ingestion.sec import filing_dir, filing_index_url, load_filing_documents
    assert filing_index_url(1045810, "0001045810-11-000015") == (
        "https://www.sec.gov/Archives/edgar/data/1045810/000104581011000015/0001045810-11-000015-index.htm")
    folder = filing_dir(1045810, "0001045810-11-000015", tmp_path)
    folder.mkdir(parents=True)
    (folder / "fy2011form10k.htm").write_text("<p>(In thousands)</p>")
    assert load_filing_documents(1045810, tmp_path) == {"0001045810-11-000015": "<p>(In thousands)</p>"}
