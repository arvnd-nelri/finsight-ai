"""Let an AI answer open test questions from the reports (task 4.4). Costs money with a paid AI.

Usage:
    python scripts/answer_reports.py --ids NK54 NV07 MX05 --limit 0.02 --save eval/runs/answers_try.jsonl
    python scripts/answer_reports.py --ids NK54 --limit 0 --prompt    # only show what the AI would read (free)
    python scripts/answer_reports.py --all --reworded --pieces 12 --limit 0.13 --save eval/runs/answers_12.jsonl

Needs Ollama for the search. A mixed question (MX..) gets its database figures from the
SQL in its answer key; sorting questions by itself comes later (step 4 of task 4.4).
The locked questions are never used here: they wait for the final test (4.9).
Thin entry point: the logic lives in finsight.reports.answer_run.
"""

import argparse
import json
import sys
from pathlib import Path

import psycopg

from finsight.reports.answer_run import run
from finsight.reports.both import search_many
from finsight.reports.questions import load
from finsight.reports.writer import Report, prompt
from finsight.text_to_sql.answer import Lookup, build_answer
from finsight.text_to_sql.ask import Attempt
from finsight.text_to_sql.models import Reply, get_model
from finsight.text_to_sql.runner import reader_conninfo, run_query

EVAL = Path(__file__).resolve().parents[1] / "eval"


def open_questions() -> dict[str, dict]:
    mixed = json.loads((EVAL / "mixed_questions.json").read_text())["questions"]
    reports = load(EVAL / "report_questions_open.json")
    reworded = [{**q, "id": f"{q['id']}r", "messages": q["rewording"]["messages"]} for q in reports if "rewording" in q]
    return {q["id"]: q for q in [*reports, *reworded, *({**q, "messages": [q["message"]]} for q in mixed)]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ids", nargs="+", default=[], help="which open questions")
    parser.add_argument("--all", action="store_true", help="all open report questions")
    parser.add_argument("--reworded", action="store_true", help="add the rewordings (their id ends in r)")
    parser.add_argument("--at-once", type=int, default=6, help="questions answered at the same time")
    parser.add_argument("--limit", type=float, required=True, help="stop before this many dollars are spent")
    parser.add_argument("--model", default="claude", help="as in FINSIGHT_MODEL (default: Claude Haiku)")
    parser.add_argument("--pieces", type=int, default=12, help="how many pieces the AI reads (D063)")
    parser.add_argument("--look-again", action="store_true",
                        help="with the AI's search words and a second search (D064; always 12 pieces)")
    parser.add_argument("--save", type=Path, default=EVAL / "runs" / "answers.jsonl")
    parser.add_argument("--prompt", action="store_true", help="show what the AI would read, and stop")
    args = parser.parse_args(argv)
    known = open_questions()
    ids = args.ids + [i for i, q in known.items() if args.all and "sql" not in q and not i.endswith("r")]
    ids += [i for i in known if args.reworded and i.endswith("r")]
    if not ids:
        parser.error("name the questions with --ids, --all or --reworded")
    if unknown := [i for i in ids if i not in known]:
        parser.error(f"not an open question: {', '.join(unknown)}")
    if args.save.exists() and not args.prompt:
        parser.error(f"{args.save} holds answers that were paid for; choose another name")
    with psycopg.connect(reader_conninfo(), autocommit=True) as conn:
        def material(q: dict):
            report = Report(*conn.execute("SELECT short_name, form, r.fiscal_year, period_end, url FROM reports r "
                                          "JOIN companies USING (cik) WHERE accn = %s", (q["report"],)).fetchone())
            figures = build_answer(Attempt(q["message"], Reply(q["sql"], "key", 0.0), q["sql"],
                                           run_query(q["sql"], conn=conn), None, None), Lookup(conn)) if "sql" in q else None
            return report, figures, lambda texts, limit: search_many(conn, texts, q["report"], limit)

        questions = [known[i] for i in dict.fromkeys(ids)]
        if args.prompt:
            for q in questions:
                report, figures, find = material(q)
                asked = " ".join(q["messages"])
                print(prompt(asked, figures, find([asked], args.pieces), report), end="\n\n" + "=" * 80 + "\n\n")
            return 0
        model = get_model(args.model)
        if problem := model.check():
            print(problem)
            return 1
        rows = run(questions, model, material, args.limit, args.save, args.at_once, args.look_again, args.pieces)
    for row in rows:
        print(f"{row['id']}  {' / '.join(row['messages'])}\n  {row['text'] or 'NO ANSWER: ' + str(row['problem'])}\n"
              f"  found: {row['found'] or '-'}, tries: {len(row['tries'])}, {row['seconds']} s, ${row['cost']:.5f}\n")
    print(f"{len(rows)} of {len(questions)} questions, ${sum(r['cost'] for r in rows):.4f} spent, saved in {args.save}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
