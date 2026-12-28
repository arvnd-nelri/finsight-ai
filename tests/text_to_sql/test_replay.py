"""Saved answers for a demo with no AI (D051). The AI's replies are saved under what
the user typed; the database is still asked live (those tests need it)."""

import json

import psycopg
import pytest

from finsight.config import ConfigError
from finsight.text_to_sql.chat import run_turn
from finsight.text_to_sql.models import ModelError, Recorder, Reply, ReplayModel, question_key, save_turn
from finsight.text_to_sql.runner import reader_conninfo

SONNET = "claude:claude-sonnet-5-6"
FIRST, FOLLOW = "What was Apple's revenue in fiscal 2023?", "and the year before?"
SQL = """```sql
SELECT short_name, fiscal_year, revenue, net_income FROM annual_wide WHERE ticker = 'AAPL' AND fiscal_year = {}
```"""
SHORT = "Apple's revenue was {} in fiscal {}."


class Scripted:
    def __init__(self, *texts):
        self.name, self.texts = SONNET, list(texts)

    def reply(self, system, question, schema=None):
        return Reply(self.texts.pop(0), self.name, 1.0)


@pytest.fixture(scope="module")
def conn():
    try:
        c = psycopg.connect(reader_conninfo(), autocommit=True)
    except (ConfigError, psycopg.OperationalError) as err:
        pytest.skip(f"no database or no read-only user: {err}")
    yield c
    c.close()


@pytest.fixture
def path(tmp_path):
    p = tmp_path / "replay.json"
    save_turn(p, [FIRST], SONNET, [SQL.format(2023), SHORT.format("$383,285 million", 2023)])
    save_turn(p, [FIRST, FOLLOW], SONNET, ["QUESTION: What was Apple's revenue in fiscal 2022?\n" + SQL.format(2022),
                                           SHORT.format("$394,328 million", 2022)])
    return p


def test_questions_match_despite_case_spaces_and_question_mark():
    assert question_key("  What was  Apple's revenue? ") == question_key("what was apple's revenue")


def test_a_saved_chat_plays_back_with_its_short_answer(path, conn):
    model = ReplayModel(path)
    one = run_turn("what was apple's revenue in fiscal 2023", [], model, conn, "s", form_system="f")
    two = run_turn(FOLLOW, [one], model, conn, "s", form_system="f")
    assert "$383,285 million [1]" in one.answer.summary and one.answer.sources
    assert "$394,328 million [1]" in two.answer.summary and two.asked == "What was Apple's revenue in fiscal 2022?"
    assert one.attempt.reply.model == f"replay of {SONNET}"


def test_a_saved_question_also_works_later_in_a_chat(path, conn):
    model = ReplayModel(path)
    one = run_turn(FIRST, [], model, conn, "s")
    assert "$383,285 million" in run_turn(FIRST, [one], model, conn, "s").answer.summary


def test_a_question_that_was_not_saved_says_so(path, conn):
    turn = run_turn("What was Nike's revenue in 2020?", [], ReplayModel(path), conn, "s")
    assert turn.answer.kind == "error" and "saved" in turn.answer.title
    # a follow-up needs its own chat before it
    assert run_turn(FOLLOW, [], ReplayModel(path), conn, "s").answer.kind == "error"


def test_an_old_short_answer_is_not_shown_when_the_figure_changed(tmp_path, conn):
    p = tmp_path / "replay.json"
    save_turn(p, [FIRST], SONNET, [SQL.format(2023), SHORT.format("$111,111 million", 2023)])
    turn = run_turn(FIRST, [], ReplayModel(p), conn, "s")
    assert not turn.answer.summary and "no short answer" in turn.notes[-1]
    assert any("$383,285 million" in line for line in turn.answer.lines)


def test_the_page_can_offer_what_is_saved(path):
    model = ReplayModel(path)
    assert model.next_questions([]) == [FIRST]
    assert model.next_questions([FIRST]) == [FOLLOW]
    assert model.next_questions([FIRST, FOLLOW]) == []


def test_saving_again_replaces_the_turn(path):
    save_turn(path, [FIRST.lower()], SONNET, ["new"])
    turns = json.loads(path.read_text())["turns"]
    assert len(turns) == 2 and ReplayModel(path).for_turn([FIRST]).reply("s", "q").text == "new"


def test_the_recorder_keeps_every_reply_and_changes_nothing():
    recorder = Recorder(Scripted("a", "b"))
    assert recorder.name == SONNET
    assert [recorder.reply("s", "q").text, recorder.reply("s", "q").text] == recorder.replies == ["a", "b"]


def test_no_more_saved_replies_is_a_model_error(path):
    turn = ReplayModel(path).for_turn([FIRST])
    turn.reply("s", "q"), turn.reply("s", "q")
    with pytest.raises(ModelError):
        turn.reply("s", "q")
