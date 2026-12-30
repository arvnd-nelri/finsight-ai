"""The ten questions that need the database and a report (task 4.4): is their answer key right?

The expected answers go through the real writer and its checks, with a scripted
reply in place of the AI. Skipped without the database or the stored reports.
"""

import json
from collections import Counter
from pathlib import Path

import psycopg
import pytest

from finsight.config import ConfigError
from finsight.reports.lines import from_figures, from_pieces
from finsight.reports.questions import GROUPS
from finsight.reports.search import Found
from finsight.reports.writer import Report, write
from finsight.text_to_sql.answer import Lookup, build_answer
from finsight.text_to_sql.ask import Attempt
from finsight.text_to_sql.models import Reply
from finsight.text_to_sql.runner import reader_conninfo, run_query

QUESTIONS = json.loads((Path(__file__).resolve().parents[2] / "eval/mixed_questions.json").read_text())["questions"]


def test_the_set_is_complete_and_every_question_needs_both_sources():
    assert len({q["id"] for q in QUESTIONS}) == len({q["message"] for q in QUESTIONS}) == 10
    assert Counter(q["company"] for q in QUESTIONS) == {"nike": 5, "nvidia": 5}
    for q in QUESTIONS:
        assert q["group"] in GROUPS and q["must_have"] and q["trap"], q["id"]
        assert any(s["database"] for s in q["answer"]), q["id"]
        assert any(s["quotes"] for s in q["answer"]) or q["missing"], q["id"]
        assert (q["found"] == "partly") == bool(q["missing"]), q["id"]


@pytest.fixture(scope="module")
def conn():
    try:
        with psycopg.connect(reader_conninfo(), autocommit=True, connect_timeout=3) as connection:
            if not connection.execute("SELECT count(*) FROM reports").fetchone()[0]:
                pytest.skip("no stored reports")
            yield connection
    except (ConfigError, psycopg.Error) as err:
        pytest.skip(f"no database: {err}")


class Key:
    """Replies with the expected answer."""
    name = "answer key"

    def __init__(self, reply: dict):
        self.text = json.dumps(reply)

    def reply(self, system, question, schema=None):
        return Reply(self.text, self.name, 0.0)


@pytest.mark.parametrize("q", QUESTIONS, ids=lambda q: q["id"])
def test_the_expected_answer_is_proven_and_passes_every_check(conn, q):
    figures = build_answer(Attempt(q["message"], Reply(q["sql"], "key", 0.0), q["sql"],
                                   run_query(q["sql"], conn=conn), None, None), Lookup(conn))
    report = Report(*conn.execute("SELECT short_name, form, r.fiscal_year, period_end, url FROM reports r "
                                  "JOIN companies USING (cik) WHERE accn = %s", (q["report"],)).fetchone())
    stored = conn.execute("SELECT piece, 0, item, headings, page, url, content FROM report_pieces WHERE accn = %s "
                          "ORDER BY piece", (q["report"],)).fetchall()
    pieces = []
    for quote in (quote for s in q["answer"] for quote in s["quotes"]):
        holding = [Found(*row) for row in stored if quote in row[-1]]
        assert holding, f"not in the report: {quote[:60]}"
        pieces += [holding[0]] if holding[0] not in pieces else []
    lines, database = from_pieces(pieces), [line.id for line in from_figures(figures)]
    said = [{"text": s["text"], "lines": (database if s["database"] else [])
             + [line.id for line in lines if any(quote in line.text for quote in s["quotes"])]} for s in q["answer"]]
    answer = write(q["message"], Key({"sentences": said, "missing": q["missing"]}), figures, pieces, report)
    assert answer.problem is None
    assert answer.found == q["found"] and answer.sources
