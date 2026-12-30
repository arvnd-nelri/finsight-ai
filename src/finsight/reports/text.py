"""Turn a filed report (HTML) into plain text lines.

One paragraph is one line. One table row is one line, its cells joined by
" | ", so a number stays next to its label: "Greater China | 7,545 | 7,248".
Hidden XBRL data (`ix:header`) is left out: readers of the report never see it.
Each line also knows whether it is a heading, its table, its page and the
nearest place in the report that a link can point to.
"""

import re
from collections import Counter
from dataclasses import dataclass
from html.parser import HTMLParser

_BLOCKS = {"p", "div", "tr", "br", "h1", "h2", "h3", "h4", "h5", "h6", "li", "table"}
_HIDDEN = {"script", "style", "ix:header"}
_VOID = {"br", "hr", "img", "meta", "link", "input", "col"}
_BOLD_TAGS = {"b", "strong", "h1", "h2", "h3", "h4", "h5", "h6"}
_CELL = "\x01"
_LARGE = 1.3  # a heading in larger type is at least this much larger than the usual text
_HEADING_WORDS = 60  # NVIDIA's risk headings are whole sentences; longer bold text is a paragraph


@dataclass(frozen=True)
class Line:
    text: str
    heading: bool = False
    size: float = 0          # type size in points; a larger heading stands above a smaller one
    table: int | None = None  # rows of the same table share a number
    page: int = 0            # counted from 0 by page breaks, not the printed number
    anchor: str = ""         # the nearest link target: <report address>#<anchor>


class _Reader(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lines: list[tuple[str, list, int | None, int, str]] = []
        self._text, self._styles, self._place = [], [], None
        self._hidden = self._cells = self._page = self._tables = 0
        self._open_tables: list[int] = []
        self._style = [(False, 0.0)]  # (bold, size), inherited by the tags inside
        self._anchor = ""

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        style = attrs.get("style") or ""
        if tag not in _VOID:
            bold, size = self._style[-1]
            if weight := re.search(r"font-weight:\s*(\w+)", style):
                bold = weight[1] == "bold" or (weight[1].isdigit() and int(weight[1]) >= 600)
            if points := re.search(r"font-size:\s*([\d.]+)pt", style):
                size = float(points[1])
            self._style.append((bold or tag in _BOLD_TAGS, size))
        if tag in _HIDDEN:
            self._hidden += 1
        elif tag in ("td", "th"):
            self._text.append(_CELL)
            self._cells += 1
        elif tag in _BLOCKS:
            self._break()
        if tag == "table":
            self._tables += 1
            self._open_tables.append(self._tables)
        if tag in ("div", "a") and (attrs.get("id") or attrs.get("name")):
            self._anchor = attrs.get("id") or attrs["name"]
        if re.search(r"page-break-(after|before):\s*always", style):
            self._finish_line()
            self._page += 1

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in _VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag in _VOID:
            return
        if len(self._style) > 1:
            self._style.pop()
        if tag in _HIDDEN:
            self._hidden -= 1
        elif tag in ("td", "th"):
            self._cells -= 1
        elif tag in _BLOCKS and not self._cells:
            self._finish_line()
        if tag == "table" and self._open_tables:
            self._open_tables.pop()

    def handle_data(self, data):
        if self._hidden:
            return
        self._text.append(re.sub(r"\s+", " ", data))
        if shown := len("".join(data.split())):
            self._styles.append((*self._style[-1], shown))
            if self._place is None:
                self._place = (self._open_tables[0] if self._open_tables else None, self._page, self._anchor)

    def _break(self):
        # Inside a cell, a line break must not split the table row.
        if self._cells:
            self._text.append(" ")
        else:
            self._finish_line()

    def _finish_line(self):
        cells = [c for c in (re.sub(r"\s+", " ", c).strip() for c in "".join(self._text).split(_CELL)) if c]
        if cells:
            text = " | ".join(cells).replace("$ | ", "$")  # "$ | 47,405" is one figure
            text = re.sub(r" \| (\)%|\) %|\)|%(?= \||$))", r"\1", text)
            self.lines.append((text, self._styles, *(self._place or (None, self._page, self._anchor))))
        self._text, self._styles, self._place = [], [], None


def read_lines(html: str) -> list[Line]:
    """The report's visible text, one paragraph or table row per line."""
    reader = _Reader()
    reader.feed(html)
    reader._finish_line()
    sizes = Counter()
    for _, styles, *_ in reader.lines:
        for _, size, shown in styles:
            sizes[size] += shown
    usual = sizes.most_common(1)[0][0] if sizes else 0
    rows = Counter(table for _, _, table, *_ in reader.lines)
    lines = []
    for text, styles, table, page, anchor in reader.lines:
        if rows[table] == 1 and " | " not in text:
            table = None  # a table only for the layout: Nike's note titles
        stands_out = bool(styles) and (all(bold for bold, *_ in styles)
                                       or (usual > 0 and min(s for _, s, _ in styles) >= _LARGE * usual))
        heading = (stands_out and table is None and any(c.isalpha() for c in text)
                   and len(text.split()) <= _HEADING_WORDS)
        lines.append(Line(text, heading, max((s for _, s, _ in styles), default=0), table, page, anchor))
    return lines


def report_lines(html: str) -> list[str]:
    return [line.text for line in read_lines(html)]


def about(html: str) -> dict:
    """Which report this is, from the facts the company itself tagged on the cover."""
    def tagged(name: str) -> tuple[str, str]:
        found = re.search(rf'<ix:nonNumeric([^>]*name="dei:{name}"[^>]*)>(.*?)</ix:nonNumeric>', html, re.S)
        if not found:
            raise ValueError(f"the report does not state its {name}")
        return re.sub(r"<[^>]+>", "", found[2]).strip(), re.search(r'contextRef="([^"]+)"', found[1])[1]
    year, context = tagged("DocumentFiscalYearFocus")
    end = re.search(rf'<xbrli:context id="{re.escape(context)}">.*?<xbrli:endDate>([\d-]+)<', html, re.S)
    if not end:
        raise ValueError("the report does not state the end of its year")
    return {"cik": int(tagged("EntityCentralIndexKey")[0]), "form": tagged("DocumentType")[0],
            "fiscal_year": int(year), "period_end": end[1]}
