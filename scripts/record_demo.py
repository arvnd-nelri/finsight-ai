"""Save answers for a demo with no AI, and check that they still play (D051).

    python scripts/record_demo.py                # ask the demo questions and save the replies (paid model)
    python scripts/record_demo.py --only 3       # one chat only
    python scripts/record_demo.py --check        # play every saved answer back: free, no AI

Saves to demo/replay.json. Show them with `scripts/start.sh replay`. The database
must be running; only the AI is replaced. Run --check after any data change: a
short answer whose figures changed is not shown until it is saved again.
"""

import argparse
import sys

import psycopg

from finsight.text_to_sql.ask import build_system
from finsight.text_to_sql.chat import EXAMPLES, Turn, run_turn
from finsight.text_to_sql.form import form_prompt
from finsight.text_to_sql.models import CHOICES, REPLAY_FILE, Recorder, ReplayModel, get_model, save_turn
from finsight.text_to_sql.runner import reader_conninfo

CHATS = [  # each list is one chat; together they show what FinSight can and cannot do
    *[[q] for q in EXAMPLES],
    ["How much profit did Costco make in 2012?", "no, I meant operating profit"],
    ["Compare Microsoft's and Google's net margins over the last 5 years"],
    ["Which companies grew revenue more than 20% last fiscal year?"],
    ["How much did Exxon make last quarter?", "and the same quarter a year before?"],
    ["Why did NVIDIA's revenue grow so much in fiscal 2024?"],
]


def play(chat: list[str], model_for_turn, conn, system: str, form: str, save: bool) -> bool:
    turns: list[Turn] = []
    ok = True
    for typed in chat:
        model = model_for_turn()
        turn = run_turn(typed, turns, model, conn, system, form_system=form)
        turns.append(turn)
        problem = turn.answer.title if turn.answer.kind == "error" else turn.summary.problem if turn.summary else None
        print(f"\n### {typed}\n{turn.answer.to_text()}" if save else f"{'PROBLEM' if problem else 'ok':<8}{typed}")
        if problem:
            ok = False
            print(f"  {problem}")
        if save and turn.answer.kind != "error":
            save_turn(REPLAY_FILE, [t.typed for t in turns], model.name, model.replies)
    return ok


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", default="sonnet", choices=[c for c in CHOICES if c != "replay"])
    parser.add_argument("--only", type=int, help=f"one chat, 1 to {len(CHATS)}")
    parser.add_argument("--check", action="store_true", help="play the saved answers back (free)")
    args = parser.parse_args()
    with psycopg.connect(reader_conninfo(), autocommit=True) as conn:
        system, form = build_system(conn), form_prompt(conn)
        if args.check:
            chats = [t["chat"] for t in ReplayModel().turns.values()]
            chats = [c for c in chats if not any(o[:len(c)] == c and len(o) > len(c) for o in chats)]
            results = [play(c, ReplayModel, conn, system, form, save=False) for c in chats]
        else:
            chats = [CHATS[args.only - 1]] if args.only else CHATS
            results = [play(c, lambda: Recorder(get_model(args.model)), conn, system, form, save=True) for c in chats]
    return 0 if results and all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
