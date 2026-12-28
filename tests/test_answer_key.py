"""Tests for the test-question file (eval/questions.toml) and scripts/answer_key.py. No database."""

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("answer_key", ROOT / "scripts" / "answer_key.py")
answer_key = importlib.util.module_from_spec(spec)
spec.loader.exec_module(answer_key)


def test_every_question_of_the_bank_is_in_the_file():
    ids = {q["id"] for q in answer_key.load_questions()}
    assert {str(n) for n in range(1, 77)} <= ids  # docs/QUESTIONS.md, questions 1-76
    assert sum(i.startswith("FB-") for i in ids) == 28


def test_every_query_has_a_frozen_answer_and_a_written_answer():
    frozen = json.loads((ROOT / "eval" / "answer_key.json").read_text())["answers"]
    for q in answer_key.load_questions():
        if q.get("sql"):
            assert q["id"] in frozen and q.get("answer"), q["id"]


def test_questions_are_checked(tmp_path):
    bad = tmp_path / "q.toml"
    bad.write_text('[[q]]\nid = "1"\ntype = "number"\nquestion = "x"\nsql = "delete from companies"\n')
    with pytest.raises(ValueError, match="must be a query"):
        answer_key.load_questions(bad)
    bad.write_text('[[q]]\nid = "1"\ntype = "number"\nquestion = "x"\n')
    with pytest.raises(ValueError, match="expected behavior"):
        answer_key.load_questions(bad)


def test_the_real_user_questions_are_complete():
    questions = answer_key.load_real_questions()
    frozen = json.loads(answer_key.REAL_KEY.read_text())["answers"]
    assert {q["id"] for q in questions if q.get("sql")} == set(frozen)
    halves = [q["set"] for q in questions]
    assert halves.count("open") == halves.count("locked") == 24
    assert all(any(v is not None for v in row) for a in frozen.values() for row in a["rows"])
