"""The checks on the answer key, then the real key (skipped without the reports)."""

import json
from collections import Counter
from pathlib import Path

import pytest

from finsight.reports.questions import GROUPS, KINDS, calculate, load, problems
from finsight.reports.text import report_lines

ROOT = Path(__file__).resolve().parents[2]
LINES = ["Total revenue rose.", "Greater China | 7,545 | 7,248", "Total | 51,362 | 51,217"]


def entry(**changes) -> dict:
    return {"messages": ["How much of Nike's sales comes from China?"], "must_have": ["about 14.7%"],
            "answer": "$7,545 million of $51,362 million, or 14.7%.", "answerable": "yes", "kind": "math", "numbers": [{"value": "7,545"}],
            "quotes": [{"text": "Greater China | 7,545 | 7,248"}, {"text": "Total | 51,362"}],
            "calc": "7545 / 51362 * 100", "calc_result": "14.7%"} | changes


def test_a_good_entry_has_no_problems():
    assert problems(entry(), LINES) == []


@pytest.mark.parametrize("changes, words", [
    ({"quotes": [{"text": "Greater China | 7,546"}]}, "not in the report"),
    ({"numbers": [{"value": "9,999"}]}, "in no quote"),
    ({"calc_result": "41.7%"}, "calculation gives"),
    ({"answer": "It was 23.5%."}, "not proven"),
    ({"calc": "7545 / 51362 * 100; 7545 - 7248"}, "2 calculations but 1 results"),
    ({"quotes": [], "numbers": []}, "needs a quote"),
    ({"answerable": "no", "kind": "none"}, "has a quote"),
    ({"answerable": "no"}, "do not match"),
])
def test_each_kind_of_mistake_is_found(changes, words):
    assert any(words in p for p in problems(entry(**changes), LINES))


def test_a_figure_may_be_given_in_billions_and_years_are_not_figures():
    assert problems(entry(answer="In the year to May 31, 2024, $7.5 billion of $51.4 billion."), LINES) == []


def test_calculations_are_arithmetic_only():
    assert calculate("(1,200 - 200) / 4") == 250
    with pytest.raises(ValueError):
        calculate("__import__('os')")


# The real key. Messages name only the id and the kind of mistake: the text of
# a locked question must not appear in test output.
OPEN, LOCKED = ROOT / "eval/report_questions_open.json", ROOT / "eval/report_questions_locked.json"
FILINGS = ROOT / "data/raw/sec/filings"


def test_the_set_has_the_agreed_size_and_mix():
    opened, locked = load(OPEN), load(LOCKED)
    both = opened + locked
    assert (len(opened), len(locked)) == (75, 38)
    assert len({q["id"] for q in both}) == 113
    assert Counter(q["kind"] for q in both) == {"why": 23, "none": 23, "fact": 22, "number": 18, "risk": 18, "math": 9}
    assert {q["kind"] for q in locked} == set(KINDS)
    assert min(Counter(q["group"] for q in both)[g] for g in GROUPS) >= 14
    assert Counter(q["company"] for q in both) == {"nvidia": 56, "nike": 57}


def test_the_locked_set_is_about_as_hard_as_the_open_one():
    def share(questions):
        return sum(q["difficulty"] == "hard" for q in questions) / len(questions)
    assert abs(share(load(OPEN)) - share(load(LOCKED))) < 0.05


def test_real_peoples_questions_link_to_where_they_were_asked():
    real = [q for q in load(OPEN) + load(LOCKED) if q["writer"] == "real"]
    assert len(real) == 53
    assert all(q["asked_at"].startswith("https://") for q in real)


def test_rewordings_are_of_open_questions_only():
    reworded = [q for q in load(OPEN) if "rewording" in q]
    assert len(reworded) == 13
    assert all(len(q["rewording"]["messages"]) == len(q["messages"]) for q in reworded)
    assert not any("rewording" in q for q in load(LOCKED))


@pytest.mark.parametrize("company, folder", [("nvidia", "CIK0001045810"), ("nike", "CIK0000320187")])
def test_every_answer_is_proven_by_the_report(company, folder):
    questions = [q for q in load(OPEN) + load(LOCKED) if q["company"] == company]
    files = list((FILINGS / folder / questions[0]["report"]).glob("*.htm"))
    if not files:
        pytest.skip("report not downloaded")
    lines = report_lines(files[0].read_text(encoding="utf-8"))
    wrong = [f"{q['id']} {p.split(':')[0]}" for q in questions for p in problems(q, lines)]
    assert wrong == []
