"""Ask the database a question in plain English (tasks 3.5, 3.7 and 3.8).

    python scripts/ask.py "What was Costco's net income in fiscal 2019?"
    python scripts/ask.py --model claude "..."      # or gemini, laptop (D044; check: scripts/check_setup.py)
    python scripts/ask.py --model replay "..."      # saved answers only, no model
    python scripts/ask.py --rows "..."              # also print the raw result rows
    python scripts/ask.py --free-sql "..."          # skip the form: the model writes the SQL (D041)
    python scripts/ask.py --no-retry "..."          # first try only, as in the bake-off
    python scripts/ask.py --after "Apple's revenue in 2024?" "And 2023?"   # a follow-up

The model is --model, else FINSIGHT_MODEL, else Claude Sonnet
(paid per question, D050). For the free laptop AI: --model laptop, after `ollama serve`.
"""

import argparse
import sys

import psycopg

from finsight.text_to_sql.answer import Lookup, build_answer
from finsight.text_to_sql.ask import APP_RETRIES, ask
from finsight.text_to_sql.followup import rewrite
from finsight.text_to_sql.form import ask_form
from finsight.text_to_sql.models import ModelError, ReplayModel, get_model, writes_sql
from finsight.text_to_sql.runner import reader_conninfo
from finsight.text_to_sql.summary import add_summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("question")
    parser.add_argument("--model", help="laptop, claude, sonnet, gemini or replay (or a full name such as ollama:<name>)")
    parser.add_argument("--rows", action="store_true", help="also print the raw result rows")
    parser.add_argument("--no-retry", action="store_true", help="do not send a failed query back to the model")
    how = parser.add_mutually_exclusive_group()  # default: what the model is best at (D045)
    how.add_argument("--free-sql", action="store_true", help="skip the form; the model writes the SQL")
    how.add_argument("--form", action="store_true", help="the model fills in the form; code writes the SQL")
    parser.add_argument("--after", action="append", default=[], metavar="QUESTION",
                        help="an earlier question in the chat (repeat for several, oldest first)")
    args = parser.parse_args()
    try:
        model = get_model(args.model)
        if isinstance(model, ReplayModel):
            if args.after:
                parser.error("saved follow-ups play on the page only: scripts/start.sh replay")
            model = model.for_turn([args.question])
        with psycopg.connect(reader_conninfo(), autocommit=True) as conn:
            lookup = Lookup(conn)
            rw = rewrite(args.question, args.after, model, lookup.companies())
            if rw.asked_model:
                print(f"follow-up read as: {rw.question}" + (f" ({rw.reason})" if rw.reason else ""))
            retries = 0 if args.no_retry else APP_RETRIES
            a = ask(rw.question, model, conn, max_retries=retries) if args.free_sql or writes_sql(model) and not args.form else \
                ask_form(rw.question, model, conn, max_retries=retries)
            answer = build_answer(a, lookup, typed=args.question)
            short = add_summary(answer, a.question, model)
    except ModelError as err:
        print(f"model error: {err}", file=sys.stderr)
        return 2
    r = a.reply
    tokens = f", {r.input_tokens} tokens in, {r.output_tokens} out" if r.input_tokens else ""
    print(f"model: {r.model} ({r.seconds:.1f} s{tokens})")
    if a.form:
        print("form:", {k: v for k, v in a.form.items() if v})
        for fixed in a.form_fixes:
            print("  corrected by code:", fixed)
    elif a.form_skipped:
        print("form not used:", a.form_skipped)
    for e in a.earlier:
        if e.covered:
            print(f"\nrefused at first: {e.no_query_reason}\n-> second look: {e.covered}")
        else:
            print(f"\nfailed try:\n{e.sql or e.reply.text}\n-> {e.error}")
    if a.sql:
        print(f"\nSQL:\n{a.sql}\n")
    if a.result is not None and args.rows:
        print(" | ".join(a.result.columns))
        for row in a.result.rows[:20]:
            print(" | ".join("" if v is None else str(v) for v in row))
        more = len(a.result.rows) - 20
        print(f"... {more} more rows" if more > 0 else "", "(cut at the row limit)" if a.result.truncated else "")
    print(answer.to_text())
    if short and short.problem:
        print(f"\nno short answer: {short.problem}")
    if a.outcome == "error":
        print(f"\nreply was:\n{r.text}")
    return 0 if a.outcome != "error" else 1


if __name__ == "__main__":
    sys.exit(main())
