"""Tests for corrections in the chat (D046): a strong model sees the whole chat,
its own queries and answers included, and may ask one question back.

Reading replies needs nothing; the turns run on the local database as the
read-only user (skipped without it).
"""

import psycopg
import pytest

from finsight.config import ConfigError
from finsight.text_to_sql.answer import Answer
from finsight.text_to_sql.chat import Turn, run_turn
from finsight.text_to_sql.conversation import MAX_ROWS, MAX_TURNS, chat_prompt, read_chat_reply
from finsight.text_to_sql.models import CLAUDE_SMARTER, Reply
from finsight.text_to_sql.runner import reader_conninfo


def figure(metric, year=2012):
    return ("```sql\nSELECT short_name, fiscal_year, value AS " + metric + " FROM annual_values\n"
            f"WHERE ticker = 'COST' AND metric = '{metric}' AND fiscal_year = {year}\n```")


FIRST = "How much profit did Costco make in 2012?"
CORRECTED = "What was Costco's operating income in fiscal 2012?"


class Strong:
    """Stands in for a model that writes the SQL itself (models.SQL_WRITERS)."""
    name = f"claude:{CLAUDE_SMARTER}"

    def __init__(self, *texts):
        self.texts, self.prompts = list(texts), []

    def reply(self, system, question):
        self.prompts.append(question)
        return Reply(self.texts.pop(0), self.name, 0.0)


@pytest.fixture(scope="module")
def conn():
    try:
        c = psycopg.connect(reader_conninfo(), autocommit=True)
    except (ConfigError, psycopg.OperationalError) as err:
        pytest.skip(f"no database or no read-only user: {err}")
    yield c
    c.close()


def shown(typed, title="", lines=(), table=()):
    return Turn(typed, typed, Answer("table", title, list(lines), list(table)))


# -- what the model is sent and what it may reply ----------------------------

def test_the_prompt_has_earlier_questions_answers_and_the_new_message_last():
    text = chat_prompt("sorry, the operating one", [shown(FIRST, "Costco | fiscal 2012", ["Net income: $1,709 million"])])
    assert text.index(FIRST) < text.index("Net income: $1,709 million") < text.index("sorry, the operating one")


def test_old_turns_and_long_tables_are_cut():
    table = [["Company"]] + [[f"row{i}."] for i in range(50)]
    turns = [shown(f"question {i}.", table=table) for i in range(MAX_TURNS + 2)]
    text = chat_prompt("and now?", turns)
    assert "question 1." not in text and "question 2." in text
    assert f"row{MAX_ROWS - 1}." in text and f"row{MAX_ROWS}." not in text and "more rows" in text


def test_the_reading_and_the_question_back_are_read_from_the_reply():
    r = read_chat_reply(f"QUESTION: {CORRECTED}\n{figure('operating_income')}", "")
    assert r.question == CORRECTED and r.ask is None and r.problem is None
    r = read_chat_reply("ASK: Which company do you mean, Apple or Nike?", "")
    assert r.ask == "Which company do you mean, Apple or Nike?"


def test_a_question_line_inside_the_sql_is_not_the_reading():
    assert read_chat_reply("```sql\nSELECT 1 -- QUESTION: x\n```", "").question is None


def test_a_question_back_may_only_repeat_figures_from_the_chat():
    chat = "Net income: $1,709 million"
    assert read_chat_reply("ASK: The $1,709 million is net income for 2012; is that the one?", chat).problem is None
    r = read_chat_reply("ASK: Operating income was $2,759 million; is that the one?", chat)
    assert r.ask is None and "2,759" in r.problem


# -- whole turns ---------------------------------------------------------------

def test_a_correction_is_understood_from_the_chat(conn):
    model = Strong(figure("net_income"), f"QUESTION: {CORRECTED}\n{figure('operating_income')}")
    first = run_turn(FIRST, [], model, conn, "system")
    second = run_turn("no, I meant operating profit", [first], model, conn, "system")
    assert model.prompts[0] == FIRST  # a first question is sent exactly as in the tests
    assert "metric = 'net_income'" in model.prompts[1] and first.answer.lines[0] in model.prompts[1]
    assert len(model.prompts) == 2  # no separate rewriting call
    assert second.asked == CORRECTED and second.answer.lines[0].startswith("Operating income: $2,759 million")
    assert second.answer.notes[0] == f'your question was read as "{CORRECTED}"'


def test_an_unclear_message_gets_a_question_back_and_the_reply_to_it_is_understood(conn):
    model = Strong(figure("net_income"), "ASK: Do you mean operating income or revenue?",
                   f"QUESTION: {CORRECTED}\n{figure('operating_income')}")
    turns = [run_turn(FIRST, [], model, conn, "system")]
    turns.append(run_turn("that's not it", turns, model, conn, "system"))
    assert turns[1].answer.kind == "question" and turns[1].answer.title == "Do you mean operating income or revenue?"
    assert turns[1].attempt.outcome == "question" and turns[1].asked == "that's not it"
    last = run_turn("the first", turns, model, conn, "system")
    assert "Do you mean operating income or revenue?" in model.prompts[2]
    assert last.answer.kind == "figures"


def test_a_failed_query_in_the_chat_is_fixed_with_the_chat_still_in_view(conn):
    model = Strong(figure("net_income"), f"QUESTION: {CORRECTED}\n```sql\nSELECT nothing FROM annual_values\n```",
                   figure("operating_income"))  # the reading is kept from the first try
    first = run_turn(FIRST, [], model, conn, "system")
    second = run_turn("no, operating profit", [first], model, conn, "system")
    assert FIRST in model.prompts[2] and "Your previous query failed" in model.prompts[2]
    assert second.answer.kind == "figures" and second.asked == CORRECTED


def test_a_reply_without_a_reading_keeps_the_typed_question(conn):
    model = Strong(figure("net_income"), figure("operating_income"))
    first = run_turn(FIRST, [], model, conn, "system")
    second = run_turn("Costco operating income 2012", [first], model, conn, "system")
    assert second.asked == "Costco operating income 2012" and second.answer.kind == "figures"


def test_a_long_question_back_is_not_cut_in_the_middle_of_a_word():
    words = " ".join(["choice"] * 100)
    ask = read_chat_reply(f"ASK: {words}", "").ask
    assert len(ask) < len(words) and ask.endswith("choice...")


def test_a_reading_with_a_figure_from_nowhere_is_not_used():
    assert read_chat_reply("QUESTION: Was Nike's revenue $46,398 million?\n```sql\nSELECT 1\n```", "Nike?").question is None
