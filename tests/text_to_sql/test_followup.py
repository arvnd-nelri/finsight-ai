"""Tests for rewriting chat follow-ups into standalone questions (task 3.8, D039)."""

from finsight.text_to_sql.answer import build_answer
from finsight.text_to_sql.ask import Attempt
from finsight.text_to_sql.followup import needs_rewrite, prompt, read_rewrite, rewrite
from finsight.text_to_sql.models import Reply

COMPANIES = [(320193, "AAPL", "Apple", "Apple Inc.", []), (789019, "MSFT", "Microsoft", "Microsoft Corp", [])]
FIRST = "What was Apple's revenue in fiscal 2024?"


class ScriptedModel:
    def __init__(self, text):
        self.text, self.prompts = text, []

    def reply(self, system, question):
        self.prompts.append(question)
        return Reply(self.text, "scripted", 0.0)


def test_a_first_question_is_never_rewritten():
    assert not needs_rewrite("And 2023?", [], COMPANIES)


def test_follow_up_signs():
    for q in ("And 2023?", "What about Microsoft?", "How did it change?", "Compare that with 2020",
              "No, I meant Microsoft", "Actually Microsoft", "That's wrong, I want Microsoft",
              "What was the net income?"):  # the last one names no company
        assert needs_rewrite(q, [FIRST], COMPANIES), q


def test_a_question_that_stands_alone_is_passed_on_without_a_model_call():
    model = ScriptedModel("should not be used")
    rw = rewrite("What was Microsoft's net income in fiscal 2023?", [FIRST], model, COMPANIES)
    assert rw.question == rw.original and not rw.asked_model and model.prompts == []


def test_a_follow_up_is_rewritten_with_the_earlier_questions():
    model = ScriptedModel("What was Apple's revenue in fiscal 2023?")
    rw = rewrite("And 2023?", [FIRST], model, COMPANIES)
    assert rw.question == "What was Apple's revenue in fiscal 2023?" and rw.changed
    assert FIRST in model.prompts[0] and "Latest question: And 2023?" in model.prompts[0]


def test_only_the_last_three_questions_are_sent():
    text = prompt("And then?", ["q1", "q2", "q3", "q4"])
    assert "q1" not in text and "1. q2" in text and "3. q4" in text


def test_reading_the_rewrite():
    assert read_rewrite('Rewritten question: "What was Apple\'s revenue in 2023?"\n') == "What was Apple's revenue in 2023?"
    assert read_rewrite("<think>the company is Apple</think><answer>Apple's revenue in 2023?</answer>") \
        == "Apple's revenue in 2023?"
    assert read_rewrite("**Apple's revenue in 2023?**") == "Apple's revenue in 2023?"


def test_a_reply_that_is_not_a_question_keeps_the_original():
    for text in ("```sql\nSELECT 1\n```", "SELECT revenue FROM annual_values", "", "x" * 400):
        rw = rewrite("And 2023?", [FIRST], ScriptedModel(text), COMPANIES)
        assert rw.question == "And 2023?" and rw.asked_model and rw.reason, text


def test_the_answer_shows_how_a_follow_up_was_read():
    a = Attempt("What was Apple's revenue in fiscal 2023?", None, None, None, "no reason", None)

    class NoLookup:
        pass

    answer = build_answer(a, NoLookup(), typed="And 2023?")
    assert answer.notes[0] == 'your question was read as "What was Apple\'s revenue in fiscal 2023?"'
    assert build_answer(a, NoLookup(), typed=a.question).notes == []
