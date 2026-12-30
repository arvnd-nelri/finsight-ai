"""Score the report search with the open test questions (task 4.3). Free, no AI.

Usage:
    python scripts/score_search.py                       # the pieces in the database
    python scripts/score_search.py --by meaning          # needs Ollama and scripts/embed_reports.py
    python scripts/score_search.py --by both             # the two together; needs the same
    python scripts/score_search.py --sizes 200 450 800   # compare piece sizes (stored nowhere)
    python scripts/score_search.py --save eval/runs/search_keywords.json

The locked questions are never used here: they wait for the final test (4.9).
Thin entry point: the logic lives in finsight.reports.search and search_score.
"""

import argparse
import json
import sys
from pathlib import Path

import psycopg

from finsight.config import get_database_url
from finsight.db import create_tables
from finsight.reports.both import search_both
from finsight.reports.meaning import search_meaning
from finsight.reports.questions import load
from finsight.reports.search import search
from finsight.reports.search_score import READ_WORDS, TOP, mark, within
from finsight.reports.store import create_report_tables, load_report

ROOT = Path(__file__).resolve().parents[1]
FILINGS = ROOT / "data" / "raw" / "sec" / "filings"
SEARCHES = {"keywords": search, "meaning": search_meaning, "both": search_both}
MORE = 8  # pieces the AI may read (proposed, D058); the target stays on the top 5


def run(conn, questions: list[dict], find=search, asked=lambda q: q["messages"]) -> list[dict]:
    """A follow-up ("why?") is searched together with the question before it."""
    rows = []
    for q in questions:
        texts = [p.content for p in find(conn, " ".join(asked(q)), q["report"], limit=60)]
        top, more, same = mark(q, texts), mark(q, texts, MORE), mark(q, within(texts, READ_WORDS), top=60)
        rows.append({"id": q["id"], "kind": q["kind"], "group": q["group"], "top5": top.hit,
                     "top5_share": round(top.share, 3), "top8": more.hit, "top8_share": round(more.share, 3),
                     "same_words": same.hit, "same_words_share": round(same.share, 3)})
    return rows


def show(name: str, rows: list[dict]) -> None:
    n = len(rows)
    print(f"{name:12} top {TOP}: {sum(r['top5'] for r in rows):2} of {n} ({sum(r['top5'] for r in rows) / n:.0%}), "
          f"proof {sum(r['top5_share'] for r in rows) / n:.0%}   |   "
          f"top {MORE}: {sum(r['top8'] for r in rows):2} ({sum(r['top8'] for r in rows) / n:.0%}), "
          f"proof {sum(r['top8_share'] for r in rows) / n:.0%}   |   first {READ_WORDS:,} words: "
          f"{sum(r['same_words'] for r in rows):2} of {n} ({sum(r['same_words'] for r in rows) / n:.0%}), "
          f"proof {sum(r['same_words_share'] for r in rows) / n:.0%}")


def try_size(conn, questions: list[dict], size: int) -> list[dict]:
    """Cut the reports at another size in a temporary schema, score, and undo everything."""
    with conn.transaction(force_rollback=True):
        conn.execute("CREATE SCHEMA finsight_try")
        conn.execute("SET LOCAL search_path TO finsight_try")
        create_tables(conn)
        create_report_tables(conn)
        conn.execute("INSERT INTO companies SELECT * FROM public.companies")  # their names are searched too
        for accn in {q["report"] for q in questions}:
            load_report(conn, next(FILINGS.glob(f"CIK*/{accn}")), max_words=size)
        return run(conn, questions)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--by", choices=SEARCHES, default="keywords", help="which search to score")
    parser.add_argument("--sizes", type=int, nargs="+", help="compare piece sizes, by keywords")
    parser.add_argument("--save", type=Path, help="write the result per question to this file")
    args = parser.parse_args(argv)
    questions = [q for q in load(ROOT / "eval" / "report_questions_open.json") if q["quotes"]]
    with psycopg.connect(get_database_url(), autocommit=True) as conn:
        if args.sizes:
            for size in args.sizes:
                show(f"{size} words", try_size(conn, questions, size))
            return 0
        find = SEARCHES[args.by]
        rows = run(conn, questions, find)
        show("all", rows)
        for key in ("kind", "group"):
            for value in sorted({r[key] for r in rows}):
                show(value, [r for r in rows if r[key] == value])
        with_rewording = [q for q in questions if "rewording" in q]
        ids = {q["id"] for q in with_rewording}
        show("as asked", [r for r in rows if r["id"] in ids])
        reworded = run(conn, with_rewording, find, lambda q: q["rewording"]["messages"])
        show("reworded", reworded)
    if args.save:
        args.save.write_text(json.dumps({"rows": rows, "reworded": reworded}, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
