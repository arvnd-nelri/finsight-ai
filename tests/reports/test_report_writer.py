"""One natural answer from the database and the report (task 4.4, D061): the AI writes, code checks.

No database and no real model: a scripted model replies in turn.
"""

import json
from dataclasses import replace
from datetime import date

import pytest

from finsight.reports.search import Found
from finsight.reports.writer import FORM, SYSTEM, Report, prompt, write
from finsight.text_to_sql.answer import Answer, Source
from finsight.text_to_sql.models import ModelError, Reply

NIKE = Report("Nike", "10-K", 2024, date(2024, 5, 31), "https://www.sec.gov/nke.htm")
MARGIN = Found(143, 1.0, "7", ["ITEM 7", "GROSS MARGIN"], "36", "https://www.sec.gov/nke.htm#p36",
               "Gross margin increased 110 basis points to 44.6% for fiscal 2024 due to the following:\n"
               "•Higher full-price ASP (increasing gross margin approximately 200 basis points), primarily due to "
               "strategic pricing actions; and\n•Unfavorable changes in foreign currency exchange rates.")
REGIONS = Found(155, 0.5, "7", ["ITEM 7", "GREATER CHINA"], "41", "https://www.sec.gov/nke.htm#p41",
                "(Dollars in millions) | FISCAL 2024 | FISCAL 2023 | % CHANGE\n"
                "Greater China | $7,545 | $7,248 | 4%\nConverse | 2,082 | 2,427 | (14)%")
FIGURES = Answer("table", table=[["Short name", "Fiscal year", "Revenue", "Gross margin"],
                                 ["Nike", "2023", "$51,217 million [1]", "43.5%"],
                                 ["Nike", "2024", "$51,362 million [2]", "44.6%"]],
                 sources=[Source("10-K", date(2023, 7, 20), "https://sec.gov/1"),
                          Source("10-K", date(2024, 7, 25), "https://sec.gov/2")])
QUESTION = "How did Nike's gross margin change in fiscal 2024, and why?"
GOOD = ("Nike's gross margin rose from 43.5% in fiscal 2023 to 44.6% in fiscal 2024.", ["D1", "D2"])
WHY = ("The main reason was higher prices, partly offset by exchange rates.", ["1.2", "1.3"])


def said(*sentences, missing="") -> str:
    return json.dumps({"sentences": [{"text": t, "lines": ids} for t, ids in sentences], "missing": missing})


class Scripted:
    name = "claude:claude-haiku-5-5"

    def __init__(self, *texts):
        self.texts, self.prompts, self.schemas = list(texts), [], []

    def reply(self, system, question, schema=None):
        self.prompts.append(question)
        self.schemas.append(schema)
        if not self.texts:
            raise ModelError("no credit left")
        return Reply(self.texts.pop(0), self.name, 1.0, cost=0.001)


def written(*replies, question=QUESTION, figures=FIGURES, pieces=(MARGIN, REGIONS)):
    model = Scripted(*replies)
    return write(question, model, figures, list(pieces), NIKE), model


def problem(text, lines, question="How is Nike doing in China?"):
    """What is wrong with this sentence (the writer asks twice, so it is said twice)."""
    return written(*[said((text, lines))] * 2, question=question)[0].problem


# -- the answer the user sees ------------------------------------------------

def test_one_answer_mixes_the_database_and_the_report():
    answer, _ = written(said(GOOD, WHY))
    assert answer.problem is None and answer.found == "fully"
    assert answer.text == ("Nike's gross margin rose from 43.5% in fiscal 2023 to 44.6% in fiscal 2024. [1] "
                           "The main reason was higher prices, partly offset by exchange rates. [2]")


def test_a_source_opens_to_the_page_and_the_exact_words():
    database, report = written(said(GOOD, WHY))[0].sources
    assert report.label == "Nike 10-K, fiscal 2024, page 36"
    assert report.links == [("Nike 10-K, fiscal 2024", MARGIN.url)]
    assert report.quotes == MARGIN.content.split("\n")[1:]  # word for word
    assert database.label == "Our checked data, from the 10-K filed Jul 20, 2023 and the 10-K filed Jul 25, 2024"
    assert [url for _, url in database.links] == ["https://sec.gov/1", "https://sec.gov/2"]


def test_a_quoted_table_row_comes_with_its_years_and_unit():
    answer, _ = written(said(("Sales in Greater China were $7,545 million in fiscal 2024.", ["2.2"])))
    assert answer.sources[0].quotes == REGIONS.content.split("\n")[:2]


def test_sentences_with_the_same_source_share_one_mark():
    answer, _ = written(said(("Prices rose.", ["1.2"]), ("Exchange rates hurt", ["1.3"])))
    assert answer.text == "Prices rose. Exchange rates hurt. [1]"


def test_a_partly_answered_question_says_what_is_missing():
    answer, _ = written(said(GOOD, missing="Nike's fiscal 2024 report doesn't say why it happened."))
    assert answer.found == "partly"
    assert answer.text.endswith("[1] Nike's fiscal 2024 report doesn't say why it happened.")


def test_a_question_the_report_does_not_answer_gets_a_plain_sentence_and_the_report():
    answer, _ = written(said(missing="Nike's fiscal 2024 report doesn't give that date."), figures=None)
    assert (answer.found, answer.text) == ("no", "Nike's fiscal 2024 report doesn't give that date.")
    assert answer.sources[0].links == [("Nike 10-K, fiscal 2024", NIKE.url)] and not answer.sources[0].quotes


# -- the checks --------------------------------------------------------------

@pytest.mark.parametrize("text, lines", [
    ("Sales in Greater China were $7,545 million in fiscal 2024, up 4%.", ["2.2"]),
    ("Greater China brought in $7,545 million, after $7,248 million in fiscal 2023.", ["2.2"]),
    ("Converse sales fell 14%.", ["2.3"]),
    ("Higher prices added about 200 basis points.", ["1.2"]),
    ("Nike's revenue was $51,362 million in fiscal 2024.", ["D2"]),
])
def test_a_right_figure_passes(text, lines):
    assert problem(text, lines) is None


@pytest.mark.parametrize("text, lines, says", [
    ("Sales in Greater China were $7,554 million.", ["2.2"], "not in the lines"),            # digits swapped
    ("Sales in Greater China were $7,545.", ["2.2"], "not in the lines"),                    # the unit is lost
    ("Sales in Greater China were $7,248 million in fiscal 2024.", ["2.2"], "belongs to 2023"),
    ("Sales in Greater China fell 4%.", ["2.2"], "wrong sign"),
    ("Converse sales rose 14%.", ["2.3"], "wrong sign"),
    ("Nike's revenue was $51,362 million.", ["D1"], "not in the lines"),                     # another line's figure
    ("Prices added 210 basis points.", ["1.2"], "not in the lines"),
    ("Prices rose in fiscal 2021.", ["1.2"], "not in the lines"),                            # a year nobody named
    ("Greater China made up a third of sales.", ["2.2"], "calculated"),
    ("Sales in Greater China doubled.", ["2.2"], "calculated"),
    ("Prices rose.", ["9.9"], "no line 9.9"),
    ("Prices rose.", [], "no line"),
    ("Prices rose.\n- Costs fell | 5", ["1.2"], "plain sentences"),
])
def test_a_wrong_sentence_is_caught(text, lines, says):
    assert says in problem(text, lines)


PEOPLE = replace(MARGIN, content="We had approximately 29,600 employees, 22,200 in research.\n"
                                 "We bought back 41.4 million shares for $5,234 million; earnings were $3.73 per share.\n"
                                 "(Dollars in millions) | 2024 | 2023\nNet loss | (1,234) | (2,345)")


@pytest.mark.parametrize("text, lines", [
    ("Sales in Greater China were $7.5 billion in fiscal 2024.", ["2.2"]),
    ("Sales in Greater China were $7.545 billion in fiscal 2024.", ["2.2"]),                 # only the unit changed
    ("Sales in Greater China rose from $7.2 billion in fiscal 2023 to $7.5 billion.", ["2.2"]),
    ("Nike's revenue was $51.4 billion in fiscal 2024.", ["D2"]),                            # a database figure
    ("Nike's revenue was about $51 billion in fiscal 2024.", ["D2"]),
    ("Sales in Greater China were over $7.5 billion.", ["2.2"]),
])
def test_a_correctly_rounded_amount_passes(text, lines):
    assert problem(text, lines) is None


@pytest.mark.parametrize("text, line", [
    ("Almost 30,000 people work there.", "1.1"),
    ("It bought back about 41 million shares for $5.2 billion.", "1.2"),
    ("The net loss was $1.2 billion in fiscal 2024.", "1.4"),
])
def test_rounding_works_for_people_shares_and_losses(text, line):
    replies = [said((text, [line]))] * 2
    assert written(*replies, question="How is it doing?", pieces=(PEOPLE,), figures=None)[0].problem is None


@pytest.mark.parametrize("text, line, says", [
    ("Sales in Greater China were $7.6 billion.", "2.2", "not in the lines"),                # rounded wrong
    ("Sales in Greater China were $7.4 billion.", "2.2", "not in the lines"),
    ("Sales in Greater China were $7.5 million.", "2.2", "not in the lines"),                # wrong unit
    ("Sales in Greater China were $7.5 trillion.", "2.2", "not in the lines"),
    ("Sales in Greater China were $7.5 billion in fiscal 2023.", "2.2", "belongs to 2024"),  # wrong year
    ("Sales in Greater China were $7.2 billion in fiscal 2024.", "2.2", "belongs to 2023"),
    ("Sales in Greater China were about $8 billion.", "2.2", "not in the lines"),            # too rough
    ("Nike's revenue was $51 billion.", "D2", "say \"about\""),                              # looks exact
    ("Nike's revenue was over $51.4 billion.", "D2", "not over"),                            # it is below
    ("Sales in Greater China were almost $7.5 billion.", "2.2", "not almost"),               # it is above
    ("Nike's gross margin was about 45%.", "D2", "not in the lines"),                        # never a percentage
    ("Sales in Greater China were almost $7.6 billion.", "2.2", "not in the lines"),         # "almost" excuses nothing
])
def test_wrong_rounding_is_caught(text, line, says):
    assert says in problem(text, [line])


@pytest.mark.parametrize("text, line", [
    ("Earnings were about $4 per share.", "1.2"), ("Earnings were $3.7.", "1.2"),             # small amounts stay exact
])
def test_small_amounts_are_not_rounded(text, line):
    replies = [said((text, [line]))] * 2
    assert written(*replies, question="How is it doing?", pieces=(PEOPLE,), figures=None)[0].problem


@pytest.mark.parametrize("text", [
    "In fiscal 2024, sales in Greater China rose to $7,545 million from $7,248 million.",
    "Sales rose 4%, from $7,248 million in fiscal 2023 to $7,545 million.",
    "In fiscal 2023 sales were $7,248 million, and in fiscal 2024 they were $7,545 million.",
    "In fiscal 2024 sales were $7,545 million; the year before they were $7,248 million.",
])
def test_two_years_in_one_sentence_are_told_apart(text):
    assert problem(text, ["2.2"]) is None


def test_a_range_of_years_includes_the_ones_between():
    text = "Greater China brought in up to $7,248 million a year in fiscal 2022 to 2024."
    assert problem(text, ["2.2"], question="Sales in China, fiscal 2022 to 2024?") is None


@pytest.mark.parametrize("text", [
    "Sales went from $7,545 million in fiscal 2023 to $7,248 million in fiscal 2024.",
    "In fiscal 2024, sales in Greater China were $7,248 million.",
    "In fiscal 2024 Nike got $7,248 million from Greater China.",
    "Nike sold for $7,248 million in Greater China, one of its regions, in fiscal 2024.",
])
def test_swapped_years_are_caught(text):
    assert "belongs to" in problem(text, ["2.2"])


def test_the_prior_year_of_the_report_may_be_named():
    inventory = replace(MARGIN, content="Inventories fell 11% compared to the prior year.\nInventories fell 11%.")
    for line, right in (("1.1", True), ("1.2", False)):
        reply = said(("Inventories fell 11% from fiscal 2023.", [line]))
        assert (written(reply, reply, pieces=(inventory,), figures=None)[0].problem is None) is right


def test_an_answer_that_is_not_short_is_sent_back():
    for sentences in ([("Prices rose.", ["1.2"])] * 7, [("Prices rose " + "a lot " * 200, ["1.2"])]):
        assert "too long" in written(*[said(*sentences)] * 2)[0].problem


def test_a_figure_about_what_is_missing_must_come_from_the_question():
    assert written(said(missing="The report gives no sales for 2027."), question="Nike sales in 2027?")[0].problem is None
    assert "not in" in written(*[said(missing="The report doesn't mention the 1,600 job cuts.")] * 2)[0].problem


def test_earnings_per_share_may_be_told_without_repeating_per_share():
    eps = Answer("figures", "Nike | fiscal 2024", ["Diluted earnings per share: $3.73 per share [1]"],
                 sources=FIGURES.sources[:1])
    answer, _ = written(said(("Earnings per share were $3.73 in fiscal 2024.", ["D1"])), figures=eps)
    assert answer.problem is None


@pytest.mark.parametrize("text, right", [
    ("Nike used $5,888 million of cash for financing.", True),
    ("Nike had a cash outflow of $5,888 million from financing.", True),
    ("Nike got a tax benefit of $187 million.", True),
    ("Nike lost $500 million.", True),
    ("Nike used $5,888 million for financing and earned $500 million.", False),
    ("Nike earned $500 million.", False),
    ("Nike paid tax on a net income of $500 million.", False),   # "paid" is not about the income
    ("Nike's financing cash flow was $5,888 million.", False),
    ("Nike used $5.9 billion of cash for financing.", True),
    ("Nike's financing cash flow was $5.9 billion.", False),      # rounding does not drop a minus either
])
def test_a_minus_may_be_told_in_words_but_not_dropped(text, right):
    figures = Answer("figures", "Nike | fiscal 2024", ["Financing cash flow: -$5,888 million", "Income tax: -$187 million",
                                                       "Net income: -$500 million"])
    answer, _ = written(*[said((text, ["D1", "D2", "D3"]))] * 2, figures=figures)
    assert (answer.problem is None) is right


# Both seen in the first ten real answers (December 30): right answers that were sent back for nothing

def test_a_line_number_in_round_brackets_is_taken_out():
    for mark in ("(2.6)", "(line 2.6)", "(1.2, 1.3)", "[1.2]", "(D1)"):
        answer, model = written(said(missing=f"The report only names its website {mark}, without a date."), figures=None)
        assert answer.text == "The report only names its website, without a date." and len(model.prompts) == 1


def test_a_figure_in_round_brackets_stays():
    reply = said(("Converse sales fell (14%).", ["2.3"]))
    assert written(reply)[0].text.startswith("Converse sales fell (14%).")
    assert problem("Prices rose (210 basis points).", ["1.2"])  # and is still checked


def test_the_missing_part_may_repeat_a_figure_of_the_answer():
    right = said(("Sales in China rose 4%.", ["2.2"]), missing="The report doesn't say why they rose 4%.")
    wrong = said(("Sales in China rose 4%.", ["2.2"]), missing="The report doesn't say why they rose 5%.")
    assert written(right)[0].problem is None
    assert "5% is not in" in written(wrong, wrong)[0].problem


# Seen in the first run of all open questions (December 30)

DEBT = replace(MARGIN, content="Total future purchase commitments as of January 28, 2024 are as follows:\n"
                               "(In millions) | Commitments\n2025 | $17,316\n2026 | 1,250\nTotal | $20,707")
SERIES = replace(MARGIN, content="We launched the GeForce RTX 40-Series.\nLegal matters: see Note 13.")


def test_a_year_in_the_name_of_a_row_belongs_to_its_figures():
    for text, right in (("$17.3 billion falls due in fiscal 2025.", True), ("$1,250 million falls due in 2026.", True),
                        ("$17,316 million was open on January 28, 2024.", True), ("$1,250 million falls due in 2025.", False)):
        reply = said((text, ["1.1", "1.3", "1.4"]))
        assert (written(reply, reply, question="When is it due?", pieces=(DEBT,), figures=None)[0].problem is None) is right


def test_the_missing_part_may_name_what_other_lines_say():
    for text, right in (("The report only names the RTX 40-Series, not the RTX 5090.", True),
                        ("The report doesn't say what falls due in fiscal 2028.", True),   # a later year
                        ("The report doesn't say why sales fell in 2019.", False),
                        ("The report only names the RTX 60-Series.", False)):
        answer, _ = written(*[said(missing=text)] * 2, question="What does the RTX 5090 cost?", pieces=(SERIES,), figures=None)
        assert (answer.problem is None) is right


def test_the_number_of_a_note_or_an_item_is_not_a_figure():
    assert problem("Nike describes its legal matters in Note 16 and Item 3.", ["1.2"]) is None
    assert "16 is not" in problem("Nike has 16 legal matters.", ["1.2"])


# -- when it goes wrong ------------------------------------------------------

def test_a_wrong_answer_is_sent_back_once_with_the_reason():
    answer, model = written(said(("Margin rose to 45.6%.", ["D2"])), said(GOOD))
    assert answer.problem is None and answer.found == "fully"
    assert "45.6% is not in the lines" in model.prompts[1]
    assert (answer.seconds, answer.cost) == (2.0, 0.002)


@pytest.mark.parametrize("replies", [
    (said(("Margin rose to 45.6%.", ["D2"])),) * 2,   # wrong twice
    ("not JSON", '{"sentences": "x", "missing": ""}'),
    (said(), said()),                                 # says nothing at all
    (),                                               # no credit left
])
def test_without_a_usable_answer_the_best_passages_are_shown(replies):
    answer, _ = written(*replies)
    assert answer.problem and answer.text == "" and answer.found == ""
    assert answer.passages == [MARGIN, REGIONS]


def test_nothing_is_paid_when_there_is_nothing_to_read():
    answer, model = written(figures=None, pieces=())
    assert answer.problem and not model.prompts


# -- what the AI reads -------------------------------------------------------

def test_the_prompt_holds_the_question_and_every_numbered_line():
    text = prompt(QUESTION, FIGURES, [MARGIN, REGIONS], NIKE, typed="and why?")
    assert QUESTION in text and "In the user's own words: and why?" in text
    assert "[D2] Short name: Nike | Fiscal year: 2024 | Revenue: $51,362 million | Gross margin: 44.6%" in text
    assert "[2.2] Greater China | $7,545 | $7,248 | 4%" in text
    assert "Nike 10-K, fiscal 2024 (year ended May 31, 2024)" in text and "GROSS MARGIN" in text


def test_the_form_is_closed_at_every_level():
    """Claude refuses a form with an open object inside; models.py closes only the outer one."""
    inner = FORM["properties"]["sentences"]["items"]
    assert inner["additionalProperties"] is False and set(inner["required"]) == set(inner["properties"])
    assert set(FORM["required"]) == set(FORM["properties"])
    assert written(said(GOOD))[1].schemas == [FORM]


# -- what a second search needs (step 3b, D064) --------------------------------

def test_the_answer_keeps_what_is_missing_and_the_words_to_search_for_it():
    reply = json.loads(said(GOOD, missing="I didn't find why."))
    answer, model = written(json.dumps({**reply, "search": "gross margin decreased due to"}))
    assert (answer.missing, answer.search) == ("I didn't find why.", "gross margin decreased due to")
    assert answer.read == ["D1", "D2"] and "search" in model.schemas[0]["required"]


def test_the_instructions_do_not_let_the_ai_speak_for_the_whole_report():
    assert "I didn't find" in SYSTEM and "report doesn't say" not in SYSTEM
