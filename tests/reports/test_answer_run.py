"""Running the test questions through the answer writer (task 4.4): money limit and saving. No real AI."""

import json
import threading
import time
from datetime import date

from finsight.reports.answer_run import run
from finsight.reports.search import Found
from finsight.reports.writer import Report
from finsight.text_to_sql.models import ModelError, Reply

NIKE = Report("Nike", "10-K", 2024, date(2024, 5, 31), "https://www.sec.gov/nke.htm")
PIECE = Found(1, 1.0, "1", ["ITEM 1"], "3", "https://www.sec.gov/nke.htm#p3", "We own Converse and Jordan.")
QUESTIONS = [{"id": f"Q{n}", "report": "a", "messages": ["Which brands?", "why?"]} for n in range(4)]
GOOD = json.dumps({"sentences": [{"text": "Nike owns Converse and Jordan.", "lines": ["1.1"]}], "missing": ""})


class Paid:
    name = "claude:test"

    def __init__(self, cost, text=GOOD):
        self.cost, self.text, self.asked = cost, text, []

    def reply(self, system, question, schema=None):
        self.asked.append(question)
        if self.text is None:
            raise ModelError("no credit left")
        return Reply(self.text, self.name, 1.0, 4000, 300, self.cost)


def start(model, limit, path):
    return run(QUESTIONS, model, lambda q: (NIKE, None, lambda texts, limit: [PIECE]), limit, path)


def test_every_answer_is_saved_with_what_the_ai_wrote_and_what_it_cost(tmp_path):
    rows = start(Paid(0.001), 1.0, tmp_path / "out.jsonl")
    saved = [json.loads(line) for line in (tmp_path / "out.jsonl").read_text().splitlines()]
    assert saved == rows and [r["id"] for r in rows] == ["Q0", "Q1", "Q2", "Q3"]
    first = rows[0]
    assert first["text"] == "Nike owns Converse and Jordan. [1]" and first["found"] == "fully"
    assert first["sources"] == [{"label": "Nike 10-K, fiscal 2024, page 3", "quotes": ["We own Converse and Jordan."]}]
    assert first["tries"] == [{"reply": GOOD, "read": 4000, "wrote": 300, "cost": 0.001}]
    assert first["pieces"] == [1]


def test_it_stops_before_the_money_limit_is_passed(tmp_path):
    model = Paid(0.004)  # after two questions $0.008 is spent; a third could pass $0.01
    assert len(start(model, 0.01, tmp_path / "out.jsonl")) == len(model.asked) == 2


def test_a_question_the_writer_asks_twice_counts_twice(tmp_path):
    model = Paid(0.003, text="not the form")
    rows = start(model, 0.013, tmp_path / "out.jsonl")
    assert len(rows) == 2 and len(model.asked) == 4 and rows[0]["cost"] == 0.006
    assert rows[0]["problem"] and len(rows[0]["tries"]) == 2


def test_it_stops_when_the_ai_cannot_be_reached(tmp_path):
    assert len(start(Paid(0.001, text=None), 1.0, tmp_path / "out.jsonl")) == 1


def test_a_follow_up_is_asked_together_with_the_question_before_it(tmp_path):
    model = Paid(0.001)
    start(model, 1.0, tmp_path / "out.jsonl")
    assert "Question: Which brands? why?" in model.asked[0]


class Slow(Paid):
    """Counts how many questions it answers at the same time."""

    def __init__(self, cost):
        super().__init__(cost)
        self.lock, self.now, self.most = threading.Lock(), 0, 0

    def reply(self, system, question, schema=None):
        with self.lock:
            self.now += 1
            self.most = max(self.most, self.now)
        time.sleep(0.02)
        with self.lock:
            self.now -= 1
        return super().reply(system, question, schema)


def test_several_questions_at_once_give_the_same_rows_in_the_same_order(tmp_path):
    model, many = Slow(0.001), [{**QUESTIONS[0], "id": f"Q{n}"} for n in range(12)]
    rows = run(many, model, lambda q: (NIKE, None, lambda texts, limit: [PIECE]), 1.0, tmp_path / "out.jsonl", workers=4)
    assert model.most == 4 and [r["id"] for r in rows] == [q["id"] for q in many]
    assert len((tmp_path / "out.jsonl").read_text().splitlines()) == 12


def test_the_money_limit_counts_the_questions_still_being_answered(tmp_path):
    model, many = Slow(0.002), [{**QUESTIONS[0], "id": f"Q{n}"} for n in range(12)]
    rows = run(many, model, lambda q: (NIKE, None, lambda texts, limit: [PIECE]), 0.01, tmp_path / "out.jsonl", workers=4)
    assert len(rows) == 5 and sum(r["cost"] for r in rows) <= 0.01


def test_with_a_second_look_every_call_is_paid_for_and_saved(tmp_path):
    model = Paid(0.001, text=json.dumps({"searches": ["brands"], "sentences": [], "search": "converse", "missing": "I didn't find it."}))
    [row] = run(QUESTIONS[:1], model, lambda q: (NIKE, None, lambda texts, limit: [PIECE]), 1.0, tmp_path / "out.jsonl",
                look_again=True)
    assert row["searches"] == [["Which brands? why?", "brands"], ["converse"]]
    assert row["cost"] == 0.002 and len(row["tries"]) == 2  # the words and the answer; the second search found nothing new
