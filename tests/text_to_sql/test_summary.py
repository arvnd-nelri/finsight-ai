"""Tests for the short answer above the figures (D047): the AI writes it, code checks it.

No database and no real model: a scripted model replies in turn.
"""

import pytest

from finsight.text_to_sql.answer import Answer
from finsight.text_to_sql.models import CLAUDE_SMARTER, ModelError, Reply
from finsight.text_to_sql.summary import add_summary, check, needs_summary

GROWTH = Answer("table", table=[
    ["Short name", "Fiscal year", "Period end", "Revenue prior year", "Revenue", "Revenue growth"],
    ["NVIDIA", "2026", "Jan 25, 2026", "$130,497 million [1]", "$215,938 million [1]", "65.5%"],
    ["Microsoft", "2026", "Jun 30, 2026", "$281,724 million [2]", "$331,839 million [2]", "17.8%"],
    ["Exxon Mobil", "2020", "Dec 31, 2020", "$264,938 million [3]", "$181,502 million [3]", "-31.5%"]])
QUESTION = "Which company grew revenue the most?"


class Scripted:
    def __init__(self, *texts, name=f"claude:{CLAUDE_SMARTER}"):
        self.texts, self.prompts, self.name = list(texts), [], name

    def reply(self, system, question):
        self.prompts.append(question)
        if not self.texts:
            raise ModelError("no credit left")
        return Reply(self.texts.pop(0), self.name, 1.0, cost=0.01)


def problem(text, answer=GROWTH, question=QUESTION):
    return check(text, answer, question)[1]


# -- the check ---------------------------------------------------------------

def test_a_right_summary_passes_and_gets_its_source_marks():
    text, wrong = check("NVIDIA grew the most: revenue rose 65.5% to $215,938 million in fiscal 2026.", GROWTH, QUESTION)
    assert wrong is None
    assert text == "NVIDIA grew the most: revenue rose 65.5% to $215,938 million [1] in fiscal 2026."


@pytest.mark.parametrize("text", [
    "NVIDIA grew 70% in fiscal 2026.",                        # not in the figures
    "NVIDIA's revenue was $215.9 billion.",                   # rounded by the AI
    "NVIDIA's revenue was $215,938.",                         # the unit is lost
    "NVIDIA's revenue was $215,938 billion.",                 # the wrong unit
    "Microsoft grew the most, by 65.5%.",                     # another company's figure
    "NVIDIA came first with 17.8% and Microsoft second with 65.5%.",  # swapped
    "In fiscal 2020 NVIDIA grew 65.5%.",                      # another year's figure
    "Exxon Mobil's revenue grew 31.5%.",                      # the minus sign is lost
    "NVIDIA beat 9 other companies.",                         # a count nobody made
])
def test_a_wrong_figure_is_caught(text):
    assert problem(text)


@pytest.mark.parametrize("text", [
    "Exxon Mobil's revenue fell 31.5% in fiscal 2020.",       # "fell" says the minus
    "NVIDIA grew 65.5%, ahead of Microsoft at 17.8%.",
    "In fiscal 2025 NVIDIA's revenue was $130,497 million.",  # the prior-year column
    "NVIDIA's revenue rose 65.5% in the year ended January 2026.",
    "In the year ended January 25, 2026, NVIDIA grew 65.5%, to $215,938 million, in fiscal 2026.",  # commas after numbers
    "NVIDIA grew the most of the 3 companies shown.",         # the number of rows
])
def test_a_right_figure_in_other_words_passes(text):
    assert problem(text) is None


def test_a_number_from_the_question_may_be_repeated():
    assert problem("Only NVIDIA grew more than 30%, by 65.5%.", question="Which grew more than 30%?") is None


def test_years_side_by_side_in_the_columns_are_told_apart():
    wide = Answer("table", table=[["Short name", "Revenue, fiscal 2023", "Revenue, fiscal 2024"],
                                  ["Microsoft", "$211,915 million [1]", "$245,122 million [1]"],
                                  ["Oracle", "$49,954 million [2]", "$52,961 million [2]"]])
    assert problem("Microsoft had $245,122 million in fiscal 2024.", wide) is None
    assert problem("Microsoft had $211,915 million in fiscal 2024.", wide)


def test_a_one_row_answer_is_checked_against_its_lines():
    one = Answer("figures", "Apple | fiscal 2023 (year ended Sep 30, 2023)",
                 ["Capital expenditures: $10,959 million [1]", "Free cash flow: $99,584 million"])
    assert problem("Apple's free cash flow was $99,584 million in fiscal 2023.", one) is None
    assert problem("Apple's free cash flow was $95,584 million in fiscal 2023.", one)


def test_a_reply_that_is_not_a_short_text_is_not_shown():
    assert problem("") and problem("```sql\nSELECT 1\n```") and problem("NVIDIA grew. " * 100)


# -- when it is written ----------------------------------------------------------

def test_one_figure_a_refusal_or_a_question_back_needs_no_summary():
    assert needs_summary(GROWTH)
    assert needs_summary(Answer("figures", "Apple", ["Revenue: $1 million", "Net income: $1 million"]))
    for a in (Answer("figures", "Apple", ["Revenue: $1 million"]), Answer("cannot answer", "No", ["a", "b"]),
              Answer("question", "Which one?"), Answer("no data", "None", ["a", "b"]), Answer("error", "x", ["a", "b"])):
        assert not needs_summary(a)


def fresh():
    return Answer("table", table=GROWTH.table)


def test_a_wrong_summary_is_sent_back_once_with_the_reason():
    model, answer = Scripted("NVIDIA grew 70%.", "NVIDIA grew the most, by 65.5%."), fresh()
    s = add_summary(answer, QUESTION, model)
    assert answer.summary == "NVIDIA grew the most, by 65.5%." and s.cost == 0.02
    assert "70%" in model.prompts[1] and QUESTION in model.prompts[0] and "[1]" not in model.prompts[0]


def test_two_wrong_summaries_leave_the_figures_alone():
    answer = fresh()
    s = add_summary(answer, QUESTION, Scripted("NVIDIA grew 70%.", "NVIDIA grew 71%."))
    assert answer.summary == "" and "71%" in s.problem and answer.table == GROWTH.table


def test_a_model_problem_never_loses_the_answer():
    answer = fresh()
    assert "no credit" in add_summary(answer, QUESTION, Scripted()).problem and answer.summary == ""


def test_the_weaker_models_are_not_asked():
    model = Scripted("NVIDIA grew the most.", name="ollama:arctic-text2sql")
    assert add_summary(fresh(), QUESTION, model) is None and model.prompts == []


def test_the_summary_comes_first_in_the_text():
    assert Answer("table", "Title", summary="Short.", table=[["a"], ["b"]]).to_text().startswith("Short.")


# -- found by the pretend users (D048) ---------------------------------------

def test_a_why_question_must_be_told_that_the_figures_do_not_show_why():
    from finsight.text_to_sql.summary import asks_why, says_not_why
    for typed in ("why so much", "what happened to them that year", "What caused the drop?"):
        assert asks_why(typed)
    assert not asks_why("how much was it")
    assert says_not_why("These figures can't show why Nvidia bought so many shares.")
    assert says_not_why("The data does not give the reason. Buybacks were high.")
    assert not says_not_why("Buybacks were well below net income.")


def test_a_short_answer_that_skips_the_why_is_sent_back():
    from finsight.text_to_sql.answer import Answer
    from finsight.text_to_sql.models import CLAUDE_SMARTER

    class Fake:
        name, seen = CLAUDE_SMARTER, []

        def reply(self, system, message):
            from types import SimpleNamespace
            self.seen.append(message)
            text = "Oracle's revenue was $5 million." if len(self.seen) == 1 else \
                "These figures can't show why. Oracle's revenue was $5 million."
            return SimpleNamespace(text=text, seconds=0.0, cost=0.0)

    from finsight.text_to_sql import summary
    answer = Answer("figures", "Oracle", lines=["Revenue: $5 million", "Net income: $1 million"],
                    as_of="Data as of Nov 25, 2026 (SEC download).")
    fake = Fake()
    original, summary.writes_sql = summary.writes_sql, lambda model: True
    try:
        summary.add_summary(answer, "What was Oracle's revenue?", fake, typed="why so much")
    finally:
        summary.writes_sql = original
    assert answer.summary.startswith("These figures can't show why")
    assert "why so much" in fake.seen[0] and "Nov 25, 2026" in fake.seen[0]
    assert len(fake.seen) == 2
