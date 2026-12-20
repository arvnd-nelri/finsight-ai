"""Ask the database a question in plain English (task 3.5).

    python scripts/ask.py "What was Costco's net income in fiscal 2019?"
    python scripts/ask.py --model gemini "..."      # Gemini free tier (key in ~/.config/finsight-ai/gemini.env)
    python scripts/ask.py --model replay "..."      # saved answers only, no model
    python scripts/ask.py --record "..."            # also save the reply for replay mode

The model is --model, else FINSIGHT_MODEL, else the local model
(ollama:arctic-text2sql; start it with `ollama serve`).
"""

import argparse
import sys

import psycopg

from finsight.text_to_sql.ask import ask
from finsight.text_to_sql.models import ModelError, Recorder, get_model
from finsight.text_to_sql.runner import reader_conninfo


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("question")
    parser.add_argument("--model", help="ollama:<name>, gemini:<model> or replay")
    parser.add_argument("--record", action="store_true", help="save the reply for replay mode (demo/replay.json)")
    args = parser.parse_args()
    try:
        model = get_model(args.model)
        model = Recorder(model) if args.record else model
        with psycopg.connect(reader_conninfo(), autocommit=True) as conn:
            a = ask(args.question, model, conn)
    except ModelError as err:
        print(f"model error: {err}", file=sys.stderr)
        return 2
    r = a.reply
    tokens = f", {r.input_tokens} tokens in, {r.output_tokens} out" if r.input_tokens else ""
    print(f"model: {r.model} ({r.seconds:.1f} s{tokens})")
    if a.sql:
        print(f"\nSQL:\n{a.sql}\n")
    if a.result is not None:
        print(" | ".join(a.result.columns))
        for row in a.result.rows[:20]:
            print(" | ".join("" if v is None else str(v) for v in row))
        more = len(a.result.rows) - 20
        print(f"... {more} more rows" if more > 0 else "", "(cut at the row limit)" if a.result.truncated else "")
    elif a.no_query_reason:
        print(f"cannot answer from the database: {a.no_query_reason}")
    else:
        print(f"failed: {a.error}\n\nreply was:\n{r.text}")
    return 0 if a.outcome != "error" else 1


if __name__ == "__main__":
    sys.exit(main())
