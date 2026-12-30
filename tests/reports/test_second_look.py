"""Searching in the report's own words, and a second time for what is missing (task 4.4 step 3b, D064). No real AI."""

import json
from datetime import date

from finsight.reports.search import Found
from finsight.reports.second_look import PIECES, answer, search_words
from finsight.reports.writer import Report
from finsight.text_to_sql.models import ModelError, Reply

NIKE = Report("Nike", "10-K", 2024, date(2024, 5, 31), "https://www.sec.gov/nke.htm")
QUESTION = "Where are its shoes made and who owns the factories?"
WORDS = json.dumps({"searches": ["contract manufacturers countries", "independent factories ownership"]})


def piece(n, text):
    return Found(n, 1.0, "1", ["ITEM 1"], str(n), f"https://www.sec.gov/nke.htm#p{n}", text)


MADE = piece(1, "Factories in Vietnam made footwear.")
OTHER = piece(2, "We sell footwear.")
OWNED = piece(3, "The factories are owned by contract manufacturers.")


def said(*sentences, missing="", search=""):
    return json.dumps({"sentences": [{"text": t, "lines": ids} for t, ids in sentences], "missing": missing,
                       "search": search})


class Scripted:
    name = "claude:test"

    def __init__(self, *replies):
        self.replies, self.asked = list(replies), []

    def reply(self, system, question, schema=None):
        self.asked.append(question)
        text = self.replies.pop(0)
        if text is None:
            raise ModelError("no credit left")
        return Reply(text, self.name, 1.0, cost=0.001)


class Finder:
    """Gives each search its own list of pieces."""

    def __init__(self, *found):
        self.found, self.asked = list(found), []

    def __call__(self, texts, limit):
        self.asked.append((texts, limit))
        return self.found.pop(0)[:limit]


VIETNAM = ("Its shoes are made in Vietnam.", ["1.1"])
PART = said(VIETNAM, missing="I didn't find who owns the factories.", search="factories owned by contract manufacturers")


def look(model, find):
    return answer(QUESTION, model, None, find, NIKE)


def test_the_ai_gives_search_words_and_the_question_itself_is_searched_too():
    find = Finder([MADE])
    looked = look(Scripted(WORDS, said(VIETNAM)), find)
    assert find.asked == [([QUESTION, "contract manufacturers countries", "independent factories ownership"], PIECES)]
    assert looked.written.found == "fully" and looked.written.cost == 0.002


def test_search_words_that_cannot_be_used_leave_the_question():
    for bad in ("no json", "[]", '{"searches": "x"}', '{"searches": [1, " "]}', None):
        assert search_words(QUESTION, Scripted(bad), NIKE)[0] == []


def test_at_most_three_searches():
    assert len(search_words(QUESTION, Scripted(json.dumps({"searches": list("abcde")})), NIKE)[0]) == 3


def test_what_is_missing_is_searched_again_and_the_used_piece_is_kept():
    model = Scripted(WORDS, PART, said(VIETNAM, ("Contract manufacturers own the factories.", ["2.1"])))
    find = Finder([MADE, OTHER], [MADE, OWNED])
    looked = look(model, find)
    assert find.asked[1][0] == ["factories owned by contract manufacturers"]
    assert looked.written.text == "Its shoes are made in Vietnam. [1] Contract manufacturers own the factories. [2]"
    assert looked.written.cost == 0.003 and looked.written.seconds == 3.0
    assert [[p.piece for p in read] for read in looked.pieces] == [[1, 2], [1, 3]]
    assert OTHER.content not in model.asked[2]  # read before and not used


def test_a_full_answer_or_nothing_new_ends_the_search():
    assert len(look(Scripted(WORDS, said(VIETNAM)), Finder([MADE])).pieces) == 1
    looked = look(Scripted(WORDS, PART), Finder([MADE, OTHER], [OTHER, MADE]))
    assert looked.written.found == "partly" and len(looked.pieces) == 1


def test_a_worse_second_answer_does_not_replace_the_first():
    nothing = said(missing="I didn't find it.")
    for second in ([nothing], ["no form", "no form"], [None]):
        looked = look(Scripted(WORDS, PART, *second), Finder([MADE], [OWNED]))
        assert looked.written.text.startswith("Its shoes are made in Vietnam. [1]")


def test_without_the_ai_the_first_pieces_are_shown():
    looked = look(Scripted(None, None), Finder([MADE]))
    assert looked.written.problem == "no credit left" and looked.written.passages == [MADE]


def test_without_words_for_a_second_search_the_missing_sentence_is_used():
    find = Finder([MADE], [MADE])
    look(Scripted(WORDS, said(VIETNAM, missing="I didn't find who owns the factories.")), find)
    assert find.asked[1][0] == ["I didn't find who owns the factories."]
