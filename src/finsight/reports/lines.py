"""Number everything the writer may use (task 4.4, D061): sentences, table rows, database figures.

    piece 2 of the search:  [2.1] Gross margin increased 110 basis points to 44.6% ...
                            [2.2] Greater China | $7,545 | $7,248        (years and unit: `context`)
    the database's answer:  [D1]  Nike | fiscal 2024 | Gross margin: 44.6%

The writer gives back only these numbers, so the text shown to the user is always
the source's own. Each line also carries its figures as the check needs them
(`Cell`): a table figure takes its unit and its year from the table's header.
"""

import re
from dataclasses import dataclass, replace

from finsight.reports.search import Found
from finsight.text_to_sql.answer import Answer
from finsight.text_to_sql.summary import MARKS, YEAR, Cell, cells_of, is_change_label, numbers

_SHORT = 12  # a line without "|" up to this many words can be part of a table: "(In millions)"
_HEADER_ROWS = 3
_SENTENCE_END = re.compile(r"(?:(?<=[.!?])|(?<=[.!?][\"”)]))\s+(?=[A-Z“\"(•])")
_ABBREVIATION = re.compile(r"(?<![A-Za-z])(?:U\.S|Inc|Corp|Co|Ltd|Nos?|vs|Mr|Ms|Mrs|Dr|St|Jr|Sr|e\.g|i\.e|[A-Z])\.$")
_AMOUNT = r"[-($]*(?:\d[\d,]*(?:\.\d+)?|—)\)?%?\)?"
_FIGURE = re.compile(rf"{_AMOUNT}(?:\s?[-–]\s?{_AMOUNT})?|[-–]")  # also a range: "31%-67%"
_UNIT = re.compile(r"\bin (million|billion)s\b", re.I)
_SHARES = re.compile(r"\bshares?\b", re.I)


@dataclass(frozen=True)
class SourceLine:
    id: str                         # "2.5": line 5 of piece 2; "D1": line 1 of the database's answer
    text: str
    cells: tuple[Cell, ...] = ()
    context: tuple[str, ...] = ()   # a table row's header lines: its years and its unit
    page: str = ""
    url: str = ""
    filings: tuple[int, ...] = ()   # a database line: which of the answer's sources


def sentences(text: str) -> list[str]:
    parts: list[str] = []
    for part in _SENTENCE_END.split(text):
        if parts and _ABBREVIATION.search(parts[-1]):
            parts[-1] += f" {part}"
        else:
            parts.append(part)
    return parts


def from_pieces(pieces: list[Found]) -> list[SourceLine]:
    return [replace(line, id=f"{n}.{i}", page=piece.page, url=piece.url)
            for n, piece in enumerate(pieces, 1) for i, line in enumerate(_lines(piece.content), 1)]


def _lines(content: str) -> list[SourceLine]:
    rows = content.split("\n")
    percent = {(len(cells), i) for cells in (row.split(" | ") for row in rows)
               for i, cell in enumerate(cells) if i and "%" in cell and _FIGURE.fullmatch(cell)}
    out: list[SourceLine] = []
    heads: list[str] = []     # the header rows in force; the last one names the columns
    unit = section = ""       # "(In millions)"; "Year Ended Jan 28, 2024:"
    in_header = False
    for row in rows:
        cells = row.split(" | ")
        if len(cells) == 1:
            if len(row.split()) > _SHORT:  # a paragraph ends the table; it may name the next one's unit
                heads, section = [], ""
                unit = next((s for s in sentences(row) if _UNIT.search(s)), "")
            else:
                unit = row if _UNIT.search(row) else unit
                section = row if YEAR.search(row) else section
            out += [SourceLine("", s, tuple(Cell(n, None, frozenset(), False, "") for n in numbers(s)))
                    for s in sentences(row)]
        elif not any(_FIGURE.fullmatch(c) and not YEAR.fullmatch(c) for c in cells[1:]):
            heads = [*(heads if in_header else []), row][-_HEADER_ROWS:]
            unit = row if _UNIT.search(row) else unit
            in_header = True
            out.append(SourceLine("", row))
        else:
            in_header = False
            context = tuple(dict.fromkeys(t for t in (*heads, unit, section) if t))
            out.append(SourceLine("", row, tuple(_table_cells(cells, heads, unit, section, percent)), context))
    return out


def _table_cells(cells: list[str], heads: list[str], unit: str, section: str, percent: set) -> list[Cell]:
    label, titles = cells[0], _titles(len(cells), heads)
    dated = any(YEAR.search(h) for h in heads)
    found = [Cell(n, None, frozenset(), False, "") for n in numbers(label)]
    minus = [bool(re.match(r"\$?\(|-", cell)) for cell in cells]
    changes = [is_change_label(t) for t in titles]
    base_is_minus = any(m and not c for m, c in zip(minus[1:], changes[1:]))
    for i, cell in enumerate(cells[1:], 1):
        years = frozenset(YEAR.findall(titles[i] if dated else section))
        if years:  # "2025 | $17,316" under "as of January 28, 2024": due in 2025
            years |= frozenset(YEAR.findall(label))
        # A loss or an outflow is often told without a minus ("used $13,633 million"); a change is not.
        strict = changes[i] and not base_is_minus
        signs = {minus[i]} if strict else {minus[i], False}
        for n in numbers(re.sub(r"[()]", "", cell).lstrip("-")):
            for u in _units(n.unit, n.value % 1 != 0, unit, f"{label} {titles[i]}", (len(cells), i) in percent):
                found += [Cell(replace(n, unit=u, negative=s), None, years, strict, "") for s in sorted(signs)]
    return found


def _titles(columns: int, heads: list[str]) -> list[str]:
    """What stands above each cell of a row: from the header row with years, if one lines up."""
    fitting = []
    for head in (h.split(" | ") for h in reversed(heads)):
        # They line up in two ways: with something over the labels ("(In millions)"), or without.
        if not _UNIT.search(head[0]) and columns == len(head) + 1:
            fitting.append(["", *head])
        elif not YEAR.search(head[0]) and columns == len(head):
            fitting.append(head)
    return next((t for t in fitting if YEAR.search(" ".join(t))), fitting[0] if fitting else [""] * columns)


def _units(own: str, has_decimals: bool, unit_line: str, about: str, in_percent_column: bool) -> list[str]:
    """How an answer may write a table figure: "7,545" under "(Dollars in millions)" is "$7,545 million"."""
    if own not in ("", "$"):
        return [own]
    percent = ["%"] if not own and (in_percent_column or re.search(r"%|percent", about, re.I)) else []
    scale = _UNIT.search(unit_line)
    shares = bool(_SHARES.search(about))
    if not scale:
        return [own, *percent, *(["$ per share"] if own and shares else ["shares"] if shares else [])]
    size = scale[1].lower()
    units = [f"$ {size}"]
    if has_decimals and (re.search(r"per share", f"{unit_line} {about}", re.I)):
        units += ["$", "$ per share"]
    if not own and (shares or not re.search(r"\$|dollars", unit_line, re.I)):
        units += [size, f"{size} shares"]
    return units + percent


def from_figures(answer: Answer | None) -> list[SourceLine]:
    """The database's answer, one line per row (or per figure of a single row)."""
    if answer is None or answer.kind not in ("figures", "table"):
        return []
    if answer.table:
        head, *rows = answer.table
        parts = [(" | ".join(f"{h}: {c}" for h, c in zip(head, row) if c),
                  cells_of(Answer("table", table=[head, row]))) for row in rows]
    else:
        parts = [(f"{answer.title} | {line}" if answer.title else line, _dated(line, answer)) for line in answer.lines]
    everything = sorted({i for text, _ in parts for i in _filings(text)})
    return [SourceLine(f"D{n}", MARKS.sub("", text), tuple(cells), filings=tuple(_filings(text) or everything))
            for n, (text, cells) in enumerate(parts, 1)]


def _dated(line: str, answer: Answer) -> list[Cell]:
    label = line.partition(":")[0]
    years = set(YEAR.findall(label)) or set(YEAR.findall(answer.title))
    if re.search(r"prior|previous|earlier", label, re.I):
        years = set()
    return [replace(cell, years=frozenset(years)) for cell in cells_of(Answer(answer.kind, lines=[line]))]


def _filings(text: str) -> list[int]:
    return sorted({int(n) - 1 for marks in MARKS.findall(text) for n in re.findall(r"\d+", marks)})
