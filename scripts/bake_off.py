"""Ask a model every test question, save each answer, and grade the run (task 3.6).

    python scripts/bake_off.py run --model ollama:arctic-text2sql
    python scripts/bake_off.py run --model gemini --only 1,6,14
    python scripts/bake_off.py grade eval/runs/gemini-gemini-3.8-flash.jsonl

`run` asks the 83 questions that have reference SQL plus the 7 that must be
refused (no reference SQL), and appends one JSON line per question to
eval/runs/<model>.jsonl as soon as it is answered. Running again skips the
questions already saved (except errors), so a stopped run just continues.
`run --design form` asks through the form (form.py, D041) instead and saves to
eval/runs/<model>-form.jsonl; the default stays the model writing SQL, unchanged.
`run --real` asks the real-user questions (eval/real_questions.toml, D042) and
saves to eval/runs/<model>...-real.jsonl. For its locked half only the total is
printed, so nobody tunes on it.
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
from finsight.text_to_sql.form import ask_form, form_prompt
from finsight.text_to_sql.grade import RIGHT, grade, real_grade, refusal_grade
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


def run(model_spec: str, only: set[str] | None, design: str = "sql", real: bool = False) -> Path:
    model = get_model(model_spec)
    path = RUNS / f"{model.name.replace(':', '-')}{'-form' if design == 'form' else ''}{'-real' if real else ''}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if path.is_file():
        done = {r["id"] for r in map(json.loads, path.read_text().splitlines()) if r["outcome"] != "error"}
    questions = answer_key.load_real_questions() if real else test_questions()
    todo = [q for q in questions if q["id"] not in done and (not only or q["id"] in only)]
    print(f"{model.name}: {len(todo)} questions to ask ({len(done)} already saved in {path.name})", flush=True)
    with psycopg.connect(reader_conninfo(), autocommit=True) as conn:
        system = build_system(conn)
        prompt = form_prompt(conn) if design == "form" else None
        for n, q in enumerate(todo, 1):
            record = {"id": q["id"], "question": q["question"], "model": model.name,
                      "asked": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            try:
                a = ask_form(q["question"], model, conn, prompt, system) if prompt else \
                    ask(q["question"], model, conn, system)
                record |= {"outcome": a.outcome, "sql": a.sql, "no_query_reason": a.no_query_reason,
                           "error": a.error, "reply": a.reply.text, "seconds": round(a.reply.seconds, 1),
                           "input_tokens": a.reply.input_tokens, "output_tokens": a.reply.output_tokens, "cost": a.reply.cost,
                           "columns": list(a.result.columns) if a.result else None,
                           "rows": [[_plain(v) for v in row] for row in a.result.rows] if a.result else None}
                if prompt:
                    record |= {"form": a.form, "form_fixes": a.form_fixes, "form_skipped": a.form_skipped}
            except ModelError as err:
                record |= {"outcome": "error", "error": f"model: {err}", "rows": None}
            # Records are appended, so a re-asked question's newest record wins.
            with path.open("a") as f:
                f.write(json.dumps(record) + "\n")
            shown = "asked" if q.get("set") == "locked" else record["outcome"]
            print(f"[{n}/{len(todo)}] {q['id']}: {shown} ({record.get('seconds', '-')} s)", flush=True)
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


def grade_real_run(path: Path) -> int:
    """Scores per half and kind of question; misses are listed for the open half only."""
    key = json.loads(answer_key.REAL_KEY.read_text())["answers"]
    records = {r["id"]: r for r in map(json.loads, path.read_text().splitlines())}  # newest wins
    for half in ("open", "locked"):
        questions = [q for q in answer_key.load_real_questions() if q["set"] == half]
        graded = [(q, real_grade(q["check"], key.get(q["id"]), records[q["id"]])) for q in questions if q["id"] in records]
        right = sum(g.status == RIGHT for _, g in graded)
        print(f"{path.name}, {half} half: {right} of {len(questions)} right ({right / len(questions):.0%}); asked {len(graded)}")
        if half == "locked":
            continue
        kinds = {k: [g.status == RIGHT for q, g in graded if q["kind"] == k] for k in dict.fromkeys(q["kind"] for q in questions)}
        print("  " + ", ".join(f"{k} {sum(v)}/{len(v)}" for k, v in kinds.items()))
        for q, g in graded:
            if g.status != RIGHT:
                r = records[q["id"]]
                why = r.get("error") or ", ".join(g.missing[:5]) or r.get("no_query_reason") or ""
                print(f"  {q['id']:4} {q['question']}\n       {g.status}, {g.found}/{g.needed}: {why[:110]}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run")
    r.add_argument("--model", required=True)
    r.add_argument("--only", help="comma-separated question ids")
    r.add_argument("--design", choices=["sql", "form"], default="sql", help="who writes the SQL: the model, or code")
    r.add_argument("--real", action="store_true", help="the real-user questions instead of the first 83 + 7")
    g = sub.add_parser("grade")
    g.add_argument("path", type=Path)
    args = parser.parse_args()
    if args.command == "run":
        path = run(args.model, set(args.only.split(",")) if args.only else None, args.design, args.real)
    else:
        path = args.path
    return grade_real_run(path) if path.stem.endswith("-real") else grade_run(path)


if __name__ == "__main__":
    sys.exit(main())
