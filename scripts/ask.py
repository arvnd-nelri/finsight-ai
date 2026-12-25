"""Ask the database a question in plain English (tasks 3.5, 3.7 and 3.8).

    python scripts/ask.py "What was Costco's net income in fiscal 2019?"
    python scripts/ask.py --model gemini "..."      # Gemini free tier (key in ~/.config/finsight-ai/gemini.env)
    python scripts/ask.py --model replay "..."      # saved answers only, no model
    python scripts/ask.py --record "..."            # also save the reply for replay mode
    python scripts/ask.py --rows "..."              # also print the raw result rows
    python scripts/ask.py --no-retry "..."          # first try only, as in the bake-off
    python scripts/ask.py --after "Apple's revenue in 2024?" "And 2023?"   # a follow-up

The model is --model, else FINSIGHT_MODEL, else the local model
(ollama:arctic-text2sql; start it with `ollama serve`).
"""

import argparse
import sys

import psycopg

from finsight.text_to_sql.answer import Lookup, build_answer
from finsight.text_to_sql.ask import APP_RETRIES, ask
from finsight.text_to_sql.followup import rewrite
from finsight.text_to_sql.models import ModelError, Recorder, get_model
from finsight.text_to_sql.runner import reader_conninfo


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("question")
    parser.add_argument("--model", help="ollama:<name>, gemini:<model> or replay")
    parser.add_argument("--record", action="store_true", help="save the reply for replay mode (demo/replay.json)")
    parser.add_argument("--rows", action="store_true", help="also print the raw result rows")
    parser.add_argument("--no-retry", action="store_true", help="do not send a failed query back to the model")
    parser.add_argument("--after", action="append", default=[], metavar="QUESTION",
                        help="an earlier question in the chat (repeat for several, oldest first)")
    args = parser.parse_args()
    try:
        model = get_model(args.model)
        model = Recorder(model) if args.record else model
        with psycopg.connect(reader_conninfo(), autocommit=True) as conn:
            lookup = Lookup(conn)
            rw = rewrite(args.question, args.after, model, lookup.companies())
            if rw.asked_model:
                print(f"follow-up read as: {rw.question}" + (f" ({rw.reason})" if rw.reason else ""))
            a = ask(rw.question, model, conn, max_retries=0 if args.no_retry else APP_RETRIES)
            answer = build_answer(a, lookup, typed=args.question)
    except ModelError as err:
        print(f"model error: {err}", file=sys.stderr)
        return 2
    r = a.reply
    tokens = f", {r.input_tokens} tokens in, {r.output_tokens} out" if r.input_tokens else ""
    print(f"model: {r.model} ({r.seconds:.1f} s{tokens})")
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
    if a.outcome == "error":
        print(f"\nreply was:\n{r.text}")
    return 0 if a.outcome != "error" else 1


if __name__ == "__main__":
    sys.exit(main())
