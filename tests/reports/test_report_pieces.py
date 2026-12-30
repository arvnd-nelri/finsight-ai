"""Cutting a report into pieces (task 4.2): small made-up reports, then the real
ones (skipped if not downloaded). Failures name only the question, never its text:
some questions are locked."""

import re
from collections import Counter
from pathlib import Path

import pytest

from finsight.reports.pieces import MAX_WORDS, cut
from finsight.reports.questions import load
from finsight.reports.text import Line, read_lines

ROOT = Path(__file__).resolve().parents[2]
REPORTS = {"nvidia": "CIK0001045810/0001045810-24-000029", "nike": "CIK0000320187/0000320187-24-000044"}
QUESTIONS = [q for name in ("open", "locked") for q in load(ROOT / f"eval/report_questions_{name}.json")]


def words(n: int, first: str = "word") -> str:
    return f"{first} " + "more " * (n - 2) + "end."


def text(content: str, page: int = 0) -> Line:
    return Line(content, page=page)


def head(content: str, size: float = 9, page: int = 0) -> Line:
    return Line(content, heading=True, size=size, page=page)


def row(content: str, table: int = 1, page: int = 0) -> Line:
    return Line(content, table=table, page=page)


ITEM_7 = head("Item 7. Management's Discussion", 13)


def test_a_piece_knows_its_section_and_headings():
    pieces = cut([ITEM_7, head("Results", 10), head("Gross Margin", 9), text("Margin rose.")])
    assert len(pieces) == 1
    assert pieces[0].item == "7"
    assert pieces[0].headings == ("Item 7. Management's Discussion", "Results", "Gross Margin")
    assert "Margin rose." in pieces[0].text


def test_a_heading_replaces_the_one_of_the_same_size():
    pieces = cut([ITEM_7, head("Revenue"), text(words(300)), head("Taxes"), text(words(300))])
    assert [p.headings[-1] for p in pieces] == ["Revenue", "Taxes"]


def test_short_sections_share_a_piece_and_long_text_is_cut_between_paragraphs():
    short = cut([ITEM_7, head("A"), text(words(30)), head("B"), text(words(30))])
    assert len(short) == 1
    long = cut([ITEM_7, *(text(words(80, f"p{i}")) for i in range(9))])
    assert len(long) > 1
    assert all(p.words <= MAX_WORDS for p in long)
    assert sum(p.text.count("end.") for p in long) == 9


def test_the_size_can_be_chosen_to_compare_sizes():
    lines = [ITEM_7, *(text(words(90, f"p{i}")) for i in range(10))]
    small, large = cut(lines, max_words=200), cut(lines, max_words=800)
    assert max(p.words for p in small) <= 200 < max(p.words for p in large) <= 800


def test_a_piece_never_crosses_from_one_item_to_the_next():
    pieces = cut([head("Item 1B. Unresolved", 13), text("None."), head("Item 2. Properties", 13), text("Offices.")])
    assert [p.item for p in pieces] == ["1B", "2"]


def test_a_table_stays_whole_with_its_introduction_and_its_footnotes():
    table = [row("(In millions) | 2024 | 2023"), *(row(f"Line {i} | {i} | {i}") for i in range(100))]
    pieces = cut([ITEM_7, text(words(300)), text("The table shows revenue by region:"), *table,
                  text("(1) Includes Hong Kong."), text(words(300, "after"))])
    [home] = [p for p in pieces if "(In millions)" in p.text]
    assert "The table shows revenue by region:" in home.text
    assert all(line.text in home.text for line in table)
    assert "(1) Includes Hong Kong." in home.text


def test_a_heading_is_never_left_alone_at_the_end_of_a_piece():
    pieces = cut([ITEM_7, text(words(400)), head("Debt"), text(words(200, "owed"))])
    assert not pieces[0].text.endswith("Debt")
    assert pieces[1].text.startswith("Debt")


def test_page_headers_and_footers_are_removed_and_the_page_number_is_kept():
    lines = []
    for page, first in enumerate("abcdefgh"):
        lines += [text("Table of Contents", page), text(words(300, first), page), text(f"2024 FORM 10-K {page + 30}", page)]
    lines.insert(1, ITEM_7)
    pieces = cut(lines)
    assert not any("Table of Contents" in p.text or "FORM 10-K" in p.text for p in pieces)
    assert [p.page for p in pieces] == [str(n) for n in range(30, 38)]


def test_table_rows_at_the_top_of_many_pages_are_not_page_headers():
    # Nike's segment table lost its years and "(Dollars in millions)" this way.
    lines = [ITEM_7]
    for page in range(1, 9):
        lines += [text("Table of Contents", page), row("YEAR ENDED MAY 31,", page, page),
                  row("(Dollars in millions) | 2024 | 2023", page, page), row(f"Region {page} | 5 | 4", page, page)]
    everything = "\n".join(p.text for p in cut(lines))
    assert everything.count("(Dollars in millions) | 2024 | 2023") == 8
    assert "Table of Contents" not in everything


def test_a_sentence_cut_by_a_page_break_is_joined_again():
    sentences = ["Demand grew because of", "new platforms and more.", "Prices rose.", "Costs fell.", "We hired.", "We moved."]
    lines = []
    for page, sentence in enumerate(sentences):
        lines += [text("Table of Contents", page), text(sentence, page), text(str(page), page)]
    joined = cut(lines)[0].text
    assert "Demand grew because of new platforms and more." in joined
    assert "Prices rose.\nCosts fell." in joined


def test_the_contents_list_is_left_out():
    contents = [row(f"Item {i}. | Title {i} | {i * 3}") for i in range(1, 12)]
    pieces = cut([text("Cover page text."), *contents, head("Item 1. Business", 13), text("We sell chips.")])
    assert [p.item for p in pieces] == [None, "1"]
    assert not any("Title 5" in p.text for p in pieces)


def test_a_piece_links_to_the_nearest_place_in_the_report():
    pieces = cut([Line("Item 2. Properties", heading=True, size=13, anchor="x_9"), Line("Offices.", anchor="x_9")])
    assert pieces[0].anchor == "x_9"


def test_a_piece_with_two_sections_is_named_after_what_they_share():
    # Naming it "Note 2" would give a wrong source for the sentence from Note 3.
    pieces = cut([ITEM_7, head("Notes", 12), head("Note 2", 10), text("We own buildings."),
                  head("Note 3", 10), text("We owe wages.")])
    assert len(pieces) == 1
    assert pieces[0].headings == ("Item 7. Management's Discussion", "Notes")


@pytest.fixture(scope="module", params=REPORTS)
def report(request):
    files = list((ROOT / "data/raw/sec/filings" / REPORTS[request.param]).glob("*.htm"))
    if not files:
        pytest.skip("report not downloaded")
    lines = read_lines(files[0].read_text(encoding="utf-8"))
    return request.param, lines, cut(lines)


def squeezed(text: str) -> str:
    return re.sub(r"[\s|]", "", text).lower()


def test_every_expected_answer_is_inside_one_piece_with_its_years_and_unit(report):
    company, _, pieces = report
    wrong = []
    for question in (q for q in QUESTIONS if q["company"] == company):
        for quote in question["quotes"]:
            homes = [squeezed(p.text) for p in pieces if quote["text"] in p.text]
            if not homes:
                wrong.append(f"{question['id']}: in no piece")
            elif not any(squeezed(quote.get("header") or "") in home for home in homes):
                wrong.append(f"{question['id']}: without its years")
            elif "million" in (quote.get("unit") or "") and not any("million" in home for home in homes):
                wrong.append(f"{question['id']}: without its unit")
    assert wrong == []


def test_no_line_of_the_report_is_lost(report):
    """Only page headers and footers (they repeat) and the list of contents may go."""
    _, lines, pieces = report
    everything = "\n".join(p.text for p in pieces)
    repeats = Counter(re.sub(r"\d+", "#", line.text) for line in lines)
    first_item = next(i for i, line in enumerate(lines) if line.heading and line.text.lower().startswith("item 1."))
    lost = [line.text for line in lines[first_item:]
            if line.text not in everything and "[reserved]" not in line.text.lower()  # Item 6: a title with nothing under it
            and repeats[re.sub(r"\d+", "#", line.text)] < 5]
    assert lost == []


def test_tables_are_whole_and_every_piece_knows_its_section(report):
    _, lines, pieces = report
    tables = {}
    for line in lines[200:]:  # after the cover and the list of contents
        if line.table is not None:
            tables.setdefault(line.table, []).append(line.text)
    assert len(tables) > 40
    assert [t[0][:60] for t in tables.values() if not any(all(r in p.text for r in t) for p in pieces)] == []
    first = next(i for i, p in enumerate(pieces) if p.item)  # the cover page comes before Item 1
    assert first < 10
    assert all(p.item and p.headings and p.anchor and p.page for p in pieces[first:])


def test_a_piece_is_long_only_because_a_table_or_paragraph_stays_whole(report):
    _, _, pieces = report
    longest_part = {p: max(len(line.split()) for line in p.text.split("\n")) for p in pieces}
    assert [p.text[:60] for p in pieces if p.words > MAX_WORDS and not p.has_table and longest_part[p] < 0.6 * MAX_WORDS] == []
    assert sum(p.words > 350 for p in pieces) <= 0.05 * len(pieces)  # about what small search models can read
    assert sum(p.words < 40 for p in pieces) <= 0.05 * len(pieces)
