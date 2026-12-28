"""Ask FinSight the pretend users' chats and save every answer (task 3.12).

    python scripts/pretend_users.py eval/pretend_users.json --model sonnet --out eval/runs/pretend-users-1.jsonl

The chats were written by separate AI helpers that had not seen the code. Each
chat runs through `chat.run_turn`, exactly as on the page. Costs money with a
paid model: the run stops starting new chats at --budget dollars. Chats already
in the output file are skipped, so a stopped run can go on.
"""

import argparse
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import psycopg

from finsight.text_to_sql.ask import build_system
from finsight.text_to_sql.chat import run_turn
from finsight.text_to_sql.form import form_prompt
from finsight.text_to_sql.models import get_model
from finsight.text_to_sql.runner import reader_conninfo


def turn_cost(turn) -> float:
    tries = (turn.attempt, *turn.attempt.earlier) if turn.attempt else ()
    return sum(a.reply.cost or 0 for a in tries) + (turn.summary.cost if turn.summary else 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("chats", type=Path)
    parser.add_argument("--model", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--budget", type=float, default=1.60, help="dollars; no new chat starts after this")
    parser.add_argument("--only", nargs="*", help="chat ids")
    args = parser.parse_args()
    chats = json.loads(args.chats.read_text())
    done = {json.loads(line)["id"] for line in args.out.read_text().splitlines()} if args.out.is_file() else set()
    todo = [c for c in chats if c["id"] not in done and (not args.only or c["id"] in args.only)]
    model, lock, spent = get_model(args.model), threading.Lock(), [0.0]
    with psycopg.connect(reader_conninfo(), autocommit=True) as conn:
        system, form_system = build_system(conn), form_prompt(conn)

    def run(chat: dict):
        if spent[0] >= args.budget:
            return
        turns = []
        with psycopg.connect(reader_conninfo(), autocommit=True) as conn:
            for message in chat["messages"]:
                turns.append(run_turn(message, turns, model, conn, system, form_system=form_system))
        record = {"id": chat["id"], "turns": [
            {"typed": t.typed, "asked": t.asked, "kind": t.answer.kind, "summary": t.answer.summary,
             "text": t.answer.to_text(), "sql": t.attempt.sql if t.attempt else None, "notes": t.notes,
             "tries": t.attempt.tries if t.attempt else 0, "seconds": round(t.seconds, 1),
             "cost": round(turn_cost(t), 5)} for t in turns]}
        with lock:
            spent[0] += sum(t["cost"] for t in record["turns"])
            with args.out.open("a") as f:
                f.write(json.dumps(record) + "\n")

    if todo:
        run(todo[0])  # alone first, so the others can read the instructions from the cache
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(run, todo[1:]))
    left = len(todo) - len({json.loads(line)["id"] for line in args.out.read_text().splitlines()} - done) if todo else 0
    print(f"{len(todo) - left} chats asked, {left} left, ${spent[0]:.2f}")


if __name__ == "__main__":
    main()
