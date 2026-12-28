"""Tests for one chat turn, as the app runs it (task 3.9).

A scripted model replies in turn; the turn runs on the local database as the
read-only user (skipped without it).
"""

import psycopg
import pytest

from finsight.config import ConfigError
from finsight.text_to_sql.answer import Answer
from finsight.text_to_sql.chat import EXAMPLES, Turn, run_turn
from finsight.text_to_sql.models import ModelError, Reply
from finsight.text_to_sql.runner import reader_conninfo

APPLE_2023 = ("```sql\nSELECT short_name, fiscal_year, value AS revenue FROM annual_values\n"
              "WHERE ticker = 'AAPL' AND metric = 'revenue' AND fiscal_year = 2023\n```")

EARLIER = Turn("Apple revenue 2024", "What was Apple's revenue in fiscal 2024?", Answer("figures"))


class ScriptedModel:
    name = "scripted"

    def __init__(self, *texts):
        self.texts, self.prompts = list(texts), []

    def reply(self, system, question):
        self.prompts.append(question)
        if not self.texts:
            raise ModelError("no more replies")
        return Reply(self.texts.pop(0), self.name, 0.0)


@pytest.fixture(scope="module")
def conn():
    try:
        c = psycopg.connect(reader_conninfo(), autocommit=True)
    except (ConfigError, psycopg.OperationalError) as err:
        pytest.skip(f"no database or no read-only user: {err}")
    yield c
    c.close()


def test_a_follow_up_is_rewritten_then_answered_with_a_source(conn):
    model = ScriptedModel("What was Apple's revenue in fiscal 2023?", APPLE_2023)
    turn = run_turn("And 2023?", [EARLIER], model, conn, "system")
    assert turn.asked == "What was Apple's revenue in fiscal 2023?"
    assert turn.answer.kind == "figures" and turn.answer.sources
    assert turn.answer.lines == ["Revenue: $383,285 million [1]"]
    assert turn.answer.notes[0].startswith("your question was read as")
    assert EARLIER.asked in model.prompts[0] and EARLIER.typed not in model.prompts[0]
    assert model.prompts[1] == turn.asked  # the SQL model got the rewritten question


def test_a_first_question_goes_straight_to_the_sql_model(conn):
    model = ScriptedModel(APPLE_2023)
    turn = run_turn("  What was Apple's revenue in fiscal 2023?  ", [], model, conn, "system")
    assert len(model.prompts) == 1 and turn.typed == turn.asked
    assert not turn.answer.notes or "read as" not in turn.answer.notes[0]


def test_an_unreachable_model_gives_an_error_answer_not_a_crash(conn):
    turn = run_turn("What was Apple's revenue in fiscal 2023?", [], ScriptedModel(), conn, "system")
    assert turn.answer.kind == "error" and turn.attempt is None
    assert "no more replies" in turn.answer.lines[0]


def test_a_failed_rewrite_keeps_the_typed_question(conn):
    class NoRewrite(ScriptedModel):
        def reply(self, system, question):
            if question.startswith("Earlier questions"):
                raise ModelError("replay: this question was not recorded")
            return super().reply(system, question)

    turn = run_turn("And 2023?", [EARLIER], NoRewrite("NO_QUERY: unclear"),
                    conn, "system")
    assert turn.asked == "And 2023?" and "could not rewrite" in turn.notes[0]
    assert turn.answer.kind == "cannot answer"


def test_the_example_questions_name_one_of_our_companies_or_test_a_refusal():
    companies = {"Apple", "Nike", "Microsoft"}
    assert all(any(c in q for c in companies) or "Tesla" in q for q in EXAMPLES)
