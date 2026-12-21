"""Ask a model every test question, save each answer, and grade the run (task 3.6).

    python scripts/bake_off.py run --model ollama:arctic-text2sql
    python scripts/bake_off.py run --model gemini --only 1,6,14
    python scripts/bake_off.py grade eval/runs/gemini-gemini-3.8-flash.jsonl

`run` asks the 83 questions that have reference SQL plus the 7 that must be
refused (no reference SQL), and appends one JSON line per question to
eval/runs/<model>.jsonl as soon as it is answered. Running again skips the
questions already saved (except errors), so a stopped run just continues.
`grade` scores a saved run against eval/answer_key.json without asking again.
"""

import argparse
import importlib.util
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import psycopg

from finsight.text_to_sql.ask import ask, build_system
from finsight.text_to_sql.grade import RIGHT, grade, refusal_grade
from finsight.text_to_sql.models import ModelError, get_model
from finsight.text_to_sql.runner import reader_conninfo

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "eval" / "runs"
KEY = ROOT / "eval" / "answer_key.json"
PASS_SHARE, PASS_REFUSALS = 0.80, 6  # the bar, agreed before the first run (Dec 20, 2026)

spec = importlib.util.spec_from_file_location("answer_key", ROOT / "scripts" / "answer_key.py")
answer_key = importlib.util.module_from_spec(spec)
spec.loader.exec_module(answer_key)


def test_questions() -> list[dict]:
    """The 83 with reference SQL, then the refuse questions without SQL."""
    qs = answer_key.load_questions()
    return [q for q in qs if q.get("sql")] + [q for q in qs if not q.get("sql") and q["type"] == "refuse"]


def _plain(v):
    return v if v is None or isinstance(v, (int, float, str)) else str(v)


def run(model_spec: str, only: set[str] | None) -> Path:
    model = get_model(model_spec)
    path = RUNS / f"{model.name.replace(':', '-')}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if path.is_file():
        done = {r["id"] for r in map(json.loads, path.read_text().splitlines()) if r["outcome"] != "error"}
    todo = [q for q in test_questions() if q["id"] not in done and (not only or q["id"] in only)]
    print(f"{model.name}: {len(todo)} questions to ask ({len(done)} already saved in {path.name})", flush=True)
    with psycopg.connect(reader_conninfo(), autocommit=True) as conn:
        system = build_system(conn)
        for n, q in enumerate(todo, 1):
            record = {"id": q["id"], "question": q["question"], "model": model.name,
                      "asked": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            try:
                a = ask(q["question"], model, conn, system)
                record |= {"outcome": a.outcome, "sql": a.sql, "no_query_reason": a.no_query_reason,
                           "error": a.error, "reply": a.reply.text, "seconds": round(a.reply.seconds, 1),
                           "input_tokens": a.reply.input_tokens, "output_tokens": a.reply.output_tokens,
                           "columns": list(a.result.columns) if a.result else None,
                           "rows": [[_plain(v) for v in row] for row in a.result.rows] if a.result else None}
            except ModelError as err:
                record |= {"outcome": "error", "error": f"model: {err}", "rows": None}
            # Records are appended, so a re-asked question's newest record wins.
            with path.open("a") as f:
                f.write(json.dumps(record) + "\n")
            print(f"[{n}/{len(todo)}] {q['id']}: {record['outcome']} ({record.get('seconds', '-')} s)", flush=True)
            if "daily limit" in (record.get("error") or ""):
                print("Daily limit reached: stopping; run the same command tomorrow to continue.", flush=True)
                break
    return path


def grade_run(path: Path) -> int:
    key = json.loads(KEY.read_text())["answers"]
    types = {q["id"]: q["type"] for q in test_questions()}
    records = {}
    for line in path.read_text().splitlines():
        r = json.loads(line)
        records[r["id"]] = r  # newest wins
    counts, refusals, misses = Counter(), Counter(), []
    for qid, qtype in types.items():
        r = records.get(qid)
        if r is None:
            (counts if qid in key else refusals)["not asked"] += 1
            continue
        g = grade(key[qid], qtype, r) if qid in key else refusal_grade(r)
        (counts if qid in key else refusals)[g.status] += 1
        if g.status != RIGHT:
            misses.append((qid, qtype, g, r))
    graded = sum(counts.values()) - counts["not asked"]
    right, refused = counts[RIGHT], refusals[RIGHT]
    print(f"{path.name}: {right} of {len(key)} right ({right / len(key):.0%}); "
          f"refusals {refused} of {len(types) - len(key)}; asked {graded} of {len(key)}")
    print("  answers:", dict(counts), "| refusals:", dict(refusals))
    secs = [r["seconds"] for r in records.values() if r.get("seconds")]
    if secs:
        print(f"  time per question: median {sorted(secs)[len(secs) // 2]:.0f} s, max {max(secs):.0f} s")
    passed = right >= PASS_SHARE * len(key) and refused >= PASS_REFUSALS
    print(f"  pass mark (>= {PASS_SHARE:.0%} right and >= {PASS_REFUSALS} refusals): {'PASS' if passed else 'not passed'}")
    print("\nNot right (check each by hand):")
    for qid, qtype, g, r in misses:
        detail = f"found {g.found}/{g.needed}" if g.needed else ""
        why = r.get("error") or (", ".join(g.missing[:4]) if g.missing else "")
        print(f"  {qid:9} {qtype:7} {g.status:14} {detail:12} {why[:90]}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run")
    r.add_argument("--model", required=True)
    r.add_argument("--only", help="comma-separated question ids")
    g = sub.add_parser("grade")
    g.add_argument("path", type=Path)
    args = parser.parse_args()
    if args.command == "run":
        path = run(args.model, set(args.only.split(",")) if args.only else None)
        return grade_run(path)
    return grade_run(args.path)


if __name__ == "__main__":
    sys.exit(main())
