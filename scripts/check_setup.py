"""Is everything ready? One check for the database and every AI model (D044).

    python scripts/check_setup.py                 # free: asks no question
    python scripts/check_setup.py --test claude   # also ask that model one real question

Prints what is missing and the step that fixes it. Keys are never printed.
A paid model's credit can only be seen by asking a question, so run --test
before a demo.
"""

import argparse
import os
import sys

import psycopg

from finsight.config import ConfigError
from finsight.text_to_sql.models import CHOICES, DEFAULT_CHOICE, ModelError, get_model
from finsight.text_to_sql.runner import reader_conninfo

TEST_QUESTION = "What was Costco's net income in fiscal 2019?"


def database_problem() -> str | None:
    try:
        with psycopg.connect(reader_conninfo()) as conn:
            companies = conn.execute("SELECT count(*) FROM companies").fetchone()[0]
    except (ConfigError, psycopg.Error) as err:
        return (f"{str(err).strip()}\n    Start PostgreSQL (brew services start postgresql@18), "
                "or rebuild the data: scripts/start.sh --rebuild")
    return None if companies else "The database is empty. Rebuild it: scripts/start.sh --rebuild"


def test_question(name: str) -> str:
    """Ask one real question, start to finish; the answer or the problem in one text."""
    from finsight.text_to_sql.ask import build_system
    from finsight.text_to_sql.chat import run_turn
    from finsight.text_to_sql.form import form_prompt
    with psycopg.connect(reader_conninfo(), autocommit=True) as conn:
        turn = run_turn(TEST_QUESTION, [], get_model(name), conn, build_system(conn), form_system=form_prompt(conn))
    ok = turn.answer.kind != "error"
    return f"{'OK' if ok else 'FAILED'} ({turn.seconds:.0f} s)\n{turn.answer.to_text()}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--test", choices=list(CHOICES), help="also ask this model one real question")
    args = parser.parse_args()
    database = database_problem()
    print("Database   " + (f"NOT READY\n    {database}" if database else "ready"))
    wanted, ready = os.environ.get("FINSIGHT_MODEL") or DEFAULT_CHOICE, []
    for name, (spec, _) in CHOICES.items():
        problem = get_model(spec).check()
        ready += [] if problem else [name]
        chosen = "  <- chosen" if wanted in (name, spec) else ""
        print(f"{name:<10} " + (f"not set up{chosen}\n    {problem}" if problem else f"ready{chosen}"))
    if args.test and not database:
        print(f"\nTest with {args.test}: {TEST_QUESTION}")
        result = test_question(args.test)
        print(result)
        if result.startswith("FAILED"):
            return 1
    return 0 if ready and not database else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ModelError as err:
        sys.exit(f"model error: {err}")
