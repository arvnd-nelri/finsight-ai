"""Ask the answer writer many test questions, within a money limit (task 4.4, D061).

Every answer is written to the file as soon as it is there, so a stopped run
loses nothing that was paid for. Used by scripts/answer_reports.py.
"""

import json
from collections.abc import Callable, Iterable
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path

from finsight.reports.second_look import PIECES, Find, Looked, answer
from finsight.reports.writer import Report, write
from finsight.text_to_sql.answer import Answer
from finsight.text_to_sql.models import Model, ModelError

FIRST_GUESS = 0.002  # dollars for one question, until dearer ones are seen (two tries of Haiku)
# For a question: its report, the database's figures (or None), and how to search the report
Material = Callable[[dict], tuple[Report, Answer | None, Find]]


class _Kept:
    """Passes questions on to a model and keeps its replies."""

    def __init__(self, model: Model):
        self.model, self.name, self.replies, self.failed = model, model.name, [], False

    def reply(self, system: str, question: str, schema: dict | None = None):
        try:
            reply = self.model.reply(system, question, schema)
        except ModelError:
            self.failed = True
            raise
        self.replies.append(reply)
        return reply


def run(questions: Iterable[dict], model: Model, material: Material, limit: float, path: Path,
        workers: int = 1, look_again: bool = False, pieces: int = PIECES) -> list[dict]:
    """One row per question, `workers` at a time. Stops when the next question could pass `limit`
    dollars, judged by the dearest one so far, or when the AI cannot be reached.
    `look_again`: with the AI's search words and a second search (D064)."""
    rows: dict[int, dict] = {}
    spent, dearest, failed, waiting = 0.0, FIRST_GUESS * (2 if look_again else 1), False, {}
    path.parent.mkdir(parents=True, exist_ok=True)

    def collect(until: int) -> None:
        """Wait until at most `until` questions are still being answered."""
        nonlocal spent, dearest, failed
        while len(waiting) > until:
            for future in wait(waiting, return_when=FIRST_COMPLETED).done:
                n = waiting.pop(future)
                rows[n], stop = future.result()
                failed = failed or stop
                spent, dearest = spent + rows[n]["cost"], max(dearest, rows[n]["cost"])
                out.write(json.dumps(rows[n], ensure_ascii=False) + "\n")
                out.flush()

    with path.open("w") as out, ThreadPoolExecutor(workers) as pool:
        for n, q in enumerate(questions):
            collect(workers - 1)
            while waiting and spent + (len(waiting) + 1) * dearest > limit:
                collect(len(waiting) - 1)  # what these really cost may leave room for one more
            if failed or spent + dearest > limit:
                break
            waiting[pool.submit(_answer, q, model, *material(q), look_again, pieces)] = n
        collect(0)
    return [rows[n] for n in sorted(rows)]


def _answer(q: dict, model: Model, report: Report, figures: Answer | None, find: Find, look_again: bool,
            pieces: int) -> tuple[dict, bool]:
    """The row to save, and whether the AI could not be reached."""
    kept, question = _Kept(model), " ".join(q["messages"])
    if look_again:
        looked = answer(question, kept, figures, find, report)
    else:
        read = find([question], pieces)
        looked = Looked(write(question, kept, figures, read, report), [[question]], [read])
    written = looked.written
    return {"id": q["id"], "messages": q["messages"], "model": model.name, "text": written.text,
            "found": written.found, "problem": written.problem,
            "sources": [{"label": s.label, "quotes": s.quotes} for s in written.sources],
            "searches": looked.searches, "read": [[p.piece for p in read] for read in looked.pieces],
            "pieces": list(dict.fromkeys(p.piece for read in looked.pieces for p in read)),
            "seconds": round(written.seconds, 1), "cost": written.cost,
            "tries": [{"reply": r.text, "read": r.input_tokens, "wrote": r.output_tokens, "cost": r.cost}
                      for r in kept.replies]}, kept.failed
