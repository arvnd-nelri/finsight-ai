"""Cut a report into pieces small enough to search and to show (task 4.2, D056).

A piece is a few paragraphs under the same heading, at most MAX_WORDS words. A
table stays whole, together with the sentence that introduces it and its
footnotes, so a number is never separated from its years and units. A single
longer paragraph or table is its own, longer piece.
"""

import re
from collections import Counter
from dataclasses import dataclass, replace
from os.path import commonprefix

from finsight.reports.text import Line

MAX_WORDS = 200      # found more answers than 450 or 800 for the same amount of reading (D057)
ENOUGH = 1 / 3       # from this share of the maximum on, a new heading starts a new piece
INTRO_WORDS = 100    # a paragraph up to this long goes along with the table after it
_REPEATS = 5         # text at the top or bottom of at least this many pages is a page header or footer
_ITEM = re.compile(r"item\s+(\d+[A-C]?)\b\.?\s*\S", re.I)
_FOOTNOTE = re.compile(r"(\(\d+\)|\(\w\)|\*+|†)\s*\S")
_UNFINISHED = re.compile(r"[\w,’'\")%-]$")


@dataclass(frozen=True)
class Piece:
    item: str | None            # "7" for Item 7; None on the cover page
    headings: tuple[str, ...]   # from the item down to the nearest heading all of it is under
    text: str
    page: str                   # as printed on the page where the piece starts; "" if none
    anchor: str
    has_table: bool

    @property
    def words(self) -> int:
        return _words(self.text)


@dataclass
class _Block:
    """What is never separated: a paragraph, a heading, or a table with its footnotes."""
    lines: list[Line]
    headings: tuple[str, ...]
    item: str | None

    @property
    def words(self) -> int:
        return sum(_words(line.text) for line in self.lines)

    @property
    def is_heading(self) -> bool:
        return self.lines[0].heading

    @property
    def is_table(self) -> bool:
        return self.lines[0].table is not None


def _words(text: str) -> int:
    return len(text.replace(" | ", " ").split())


def cut(lines: list[Line], max_words: int = MAX_WORDS) -> list[Piece]:
    lines, printed = _without_page_edges(lines)
    blocks = _blocks(_joined_over_pages(_without_contents_list(lines)))
    pieces, current = [], []

    def close(keep: list[_Block] = ()) -> None:
        """End the piece; `keep` moves on to the next one."""
        done = current[:len(current) - len(keep)]
        if any(not b.is_heading for b in done):
            pieces.append(_piece(done, printed))
            current[:] = keep
        # Headings alone are not a piece: they stay and introduce what follows.

    for block in blocks:
        size = sum(b.words for b in current)
        if current and block.item != current[-1].item:
            close()
            if current and block.item != current[-1].item:
                current.clear()  # a title with nothing under it
        elif block.is_heading and size >= ENOUGH * max_words and not current[-1].is_heading:
            close()
        elif not block.is_heading and size + block.words > max_words:
            close(_belongs_to_next(current, block))
        current.append(block)
    close()
    return pieces


def _belongs_to_next(current: list[_Block], block: _Block) -> list[_Block]:
    """Headings at the end introduce the next block; so does a short paragraph before a table."""
    keep = 0
    if block.is_table and current and not current[-1].is_heading and not current[-1].is_table \
            and current[-1].words <= INTRO_WORDS:
        keep = 1
    while keep < len(current) and current[-1 - keep].is_heading:
        keep += 1
    return current[len(current) - keep:]


def _piece(blocks: list[_Block], printed: dict[int, str]) -> Piece:
    first = blocks[0].lines[0]
    # A piece with parts of Note 2 and Note 3 is named after what they share, never only one.
    shared = commonprefix([b.headings for b in blocks if not b.is_heading])
    return Piece(item=blocks[-1].item, headings=shared,
                 text="\n".join(line.text for b in blocks for line in b.lines),
                 page=printed.get(first.page, ""), anchor=first.anchor,
                 has_table=any(b.is_table for b in blocks))


def _blocks(lines: list[Line]) -> list[_Block]:
    blocks: list[_Block] = []
    above: list[tuple[float, str]] = []  # headings in force, largest first
    item = None
    for line in lines:
        last = blocks[-1] if blocks else None
        if line.heading:
            if found := _ITEM.match(line.text):
                item, above = found[1].upper(), []
            # A heading ends those of its own size or smaller, but never the item's title.
            above = [(size, text) for i, (size, text) in enumerate(above)
                     if size > line.size or (i == 0 and item)]
            above.append((line.size, line.text))
        elif last and last.is_table and (last.lines[-1].table == line.table
                                         or (line.table is None and _FOOTNOTE.match(line.text))):
            last.lines.append(line)
            continue
        blocks.append(_Block([line], tuple(text for _, text in above), item))
    return blocks


def _without_page_edges(lines: list[Line]) -> tuple[list[Line], dict[int, str]]:
    """Without page headers and footers; and the number printed on each page."""
    pages: dict[int, list[Line]] = {}
    for line in lines:
        pages.setdefault(line.page, []).append(line)

    def key(line: Line) -> str:
        return re.sub(r"\d+", "#", line.text)

    # Never a table row: tables that open a page often start with the same years and units.
    tops = Counter(key(line) for page in pages.values() for line in page[:5] if line.table is None)
    ends = Counter(key(line) for page in pages.values() for line in page[-2:] if line.table is None)
    kept, printed = [], {}
    for number, page in pages.items():
        while page and page[0].table is None and tops[key(page[0])] >= _REPEATS:
            page = page[1:]
        while page and page[-1].table is None and ends[key(page[-1])] >= _REPEATS:
            if digits := re.search(r"(\d+)$", page[-1].text):
                printed.setdefault(number, digits[1])
            page = page[:-1]
        kept += page
    return kept, printed


def _without_contents_list(lines: list[Line]) -> list[Line]:
    """The contents table repeats every section title and would match any search."""
    titles = Counter(line.table for line in lines if line.table is not None and _ITEM.match(line.text))
    return [line for line in lines if line.table is None or titles[line.table] < 8]


def _joined_over_pages(lines: list[Line]) -> list[Line]:
    """Put a sentence together again when a page break cut it in two."""
    out: list[Line] = []
    for line in lines:
        last = out[-1] if out else None
        if (last and line.page != last.page and last.table is line.table is None and not last.heading
                and not line.heading and _UNFINISHED.search(last.text) and line.text[0].islower()):
            out[-1] = replace(last, text=f"{last.text} {line.text}")
        else:
            out.append(line)
    return out
