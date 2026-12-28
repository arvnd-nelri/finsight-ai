"""Try the form on the practice questions (task 3.10): is each question read right?

    python scripts/practice.py tune        # look at these and fix
    python scripts/practice.py check       # only to see if a fix holds up

Grades the form, not the answer: the SQL that code writes from a right form is
covered by tests/text_to_sql/test_form.py. The model is --model, else the default.
"""

import argparse
import sys
import tomllib
from pathlib import Path

import psycopg

from finsight.text_to_sql.form import ask_form, form_prompt
from finsight.text_to_sql.form_sql import Condition, load_db_catalog
from finsight.text_to_sql.models import get_model
from finsight.text_to_sql.runner import reader_conninfo

QUESTIONS = Path(__file__).resolve().parents[1] / "eval" / "practice.toml"


def wrong_parts(form: dict, expected: dict) -> dict:
    """What was read differently: {part: (got, expected)}; lists in any order."""
    def norm(v):
        return sorted(v) if isinstance(v, (list, tuple)) else v
    form = form | {"conditions": [str(Condition(**c)) for c in form["conditions"]]}  # "net_margin > 0.2"
    return {k: (form.get(k), v) for k, v in expected.items() if norm(form.get(k)) != norm(v)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("set", choices=["tune", "check"])
    parser.add_argument("--model")
    args = parser.parse_args()
    questions = [p for p in tomllib.loads(QUESTIONS.read_text())["p"] if p["set"] == args.set]
    model, right = get_model(args.model), 0
    with psycopg.connect(reader_conninfo(), autocommit=True) as conn:
        prompt, cat = form_prompt(conn), load_db_catalog(conn)
        for p in questions:
            a = ask_form(p["q"], model, conn, prompt, cat=cat, free_sql=False)
            if p.get("refuse"):
                wrong = {} if a.no_query_reason else {"refuse": ("answered", "refuse")}
            elif a.outcome != "rows":
                wrong = {"outcome": a.no_query_reason or a.error}
            else:
                wrong = wrong_parts(a.form, p["form"])
            right += not wrong
            print(f"{'ok   ' if not wrong else 'WRONG'} {a.reply.seconds:4.1f} s  {p['q']}"
                  + (f"\n      {wrong}" if wrong else "") + (f"  [code: {'; '.join(a.form_fixes)}]" if a.form_fixes else ""),
                  flush=True)
    print(f"{args.set}: {right} of {len(questions)} read right ({model.name})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
