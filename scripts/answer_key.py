"""Run the reference SQL of every test question and freeze or check the answers (task 2.7).

Usage:
    python scripts/answer_key.py            # compare the database with eval/answer_key.json
    python scripts/answer_key.py --freeze   # write eval/answer_key.json from the database
    python scripts/answer_key.py --show 14  # print one question's result
    python scripts/answer_key.py --real ... # the same for the real-user questions (task 3.11)

Every query runs in a read-only transaction. Checking after a data change
shows which answers moved: each change must be explained before freezing
again. Exit code 1 if any answer differs or a query fails.
"""

import argparse
import json
import sys
import tomllib
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

import psycopg

from finsight.config import get_database_url

ROOT = Path(__file__).resolve().parents[1]
QUESTIONS = ROOT / "eval" / "questions.toml"
KEY = ROOT / "eval" / "answer_key.json"
REAL_QUESTIONS = ROOT / "eval" / "real_questions.toml"
REAL_KEY = ROOT / "eval" / "real_answer_key.json"
CHECKS = {"numbers", "any", "companies", "top", "refuse"}
TYPES = {"number", "table", "trap", "refuse", "text", "mixed"}


def load_questions(path: Path = QUESTIONS) -> list[dict]:
    """The questions, checked: unique ids, known types, SQL only reads."""
    questions = tomllib.loads(path.read_text())["q"]
    ids = [q["id"] for q in questions]
    if len(ids) != len(set(ids)):
        raise ValueError(f"duplicate ids: {sorted({i for i in ids if ids.count(i) > 1})}")
    for q in questions:
        if q.get("type") not in TYPES or not q.get("question"):
            raise ValueError(f"question {q['id']}: needs a known type and the question text")
        sql = q.get("sql", "").strip().lower()
        if sql and not (sql.startswith("select") or sql.startswith("with")):
            raise ValueError(f"question {q['id']}: SQL must be a query")
        if not sql and not q.get("behavior"):
            raise ValueError(f"question {q['id']}: no SQL, so it needs the expected behavior")
    return questions


def load_real_questions(path: Path = REAL_QUESTIONS) -> list[dict]:
    """The real-user questions, checked: unique ids, known check, SQL unless refusing is right."""
    questions = tomllib.loads(path.read_text())["q"]
    if len({q["id"] for q in questions}) != len(questions):
        raise ValueError("duplicate ids")
    for q in questions:
        if q["check"] not in CHECKS or q["set"] not in ("open", "locked"):
            raise ValueError(f"question {q['id']}: unknown check or set")
        if (q["check"] == "refuse") == bool(q.get("sql")):
            raise ValueError(f"question {q['id']}: needs SQL, or check = refuse without SQL")
        if q.get("sql") and not q["sql"].strip().lower().startswith(("select", "with")):
            raise ValueError(f"question {q['id']}: SQL must be a query")
    return questions


def _plain(x):
    if isinstance(x, Decimal):
        return format(x.normalize(), "f") if x == x.to_integral() else str(x)
    if isinstance(x, (date, datetime)):
        return x.isoformat()
    return x


def run(conn: psycopg.Connection, sql: str) -> dict:
    with conn.cursor() as cur:
        cur.execute(sql)
        return {"columns": [d.name for d in cur.description],
                "rows": [[_plain(x) for x in row] for row in cur.fetchall()]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--freeze", action="store_true", help="write the answers from the database")
    parser.add_argument("--show", metavar="ID", help="print one question's result")
    parser.add_argument("--real", action="store_true", help="the real-user questions instead of the first 83")
    args = parser.parse_args(argv)
    questions, key_path = (load_real_questions(), REAL_KEY) if args.real else (load_questions(), KEY)
    with psycopg.connect(get_database_url()) as conn:
        conn.read_only = True
        version = conn.execute("select string_agg(distinct code_version, ', ') from companies").fetchone()[0]
        results, failed = {}, []
        for q in questions:
            if not q.get("sql") or (args.show and q["id"] != args.show):
                continue
            try:
                results[q["id"]] = run(conn, q["sql"])
            except psycopg.Error as err:
                conn.rollback()
                failed.append(q["id"])
                print(f"FAILED   {q['id']}: {err}".splitlines()[0])
            else:
                conn.rollback()  # end the read-only transaction
    if args.show:
        print(json.dumps(results.get(args.show), indent=1))
        return 0
    if args.freeze:
        key_path.write_text(json.dumps({
            "frozen_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "code_version": version, "answers": results}, indent=1) + "\n")
        print(f"froze {len(results)} answers ({len(questions) - len(results)} questions without SQL); "
              f"database code version {version}")
        return 1 if failed else 0
    frozen = json.loads(key_path.read_text())["answers"]
    changed = [i for i in results if frozen.get(i) != results[i]]
    for i in changed:
        print(f"CHANGED  {i}: {frozen.get(i)} -> {results[i]}")
    print(f"{len(results) - len(changed)} of {len(results)} answers unchanged; database {version}")
    return 1 if changed or failed else 0


if __name__ == "__main__":
    sys.exit(main())
