"""Numbered lines for the writer (task 4.4, D061): sentences, table rows and database figures."""

import psycopg
import pytest

from finsight.config import ConfigError, get_database_url
from finsight.reports.lines import from_figures, from_pieces, sentences
from finsight.reports.search import Found
from finsight.text_to_sql.answer import Answer

URL = "https://www.sec.gov/nke.htm#p36"


def piece(content: str, page: str = "36", headings=("ITEM 7", "GROSS MARGIN")) -> Found:
    return Found(7, 1.0, "7", list(headings), page, URL, content)


def cells(line) -> set[tuple[str, str]]:
    """(figure, unit) of a line, as the check sees them."""
    return {(f"{'-' if c.number.negative else ''}{c.number.value}", c.number.unit) for c in line.cells}


# -- sentences ---------------------------------------------------------------

@pytest.mark.parametrize("text, count", [
    ("Revenue rose 1%. Costs fell.", 2),
    ("Sales in the U.S. Government channel rose. Costs fell.", 2),
    ("NIKE, Inc. Revenues were $51.4 billion.", 1),
    ("It grew 3.5% vs. 2.1% before.", 1),
    ("Is it safe? We think so! See Note 1.", 3),
    ("•Higher prices (about 200 basis points);", 1),
])
def test_a_paragraph_is_split_into_sentences(text, count):
    assert len(sentences(text)) == count
    assert " ".join(sentences(text)) == text


# -- report lines ------------------------------------------------------------

def test_every_sentence_and_table_row_gets_the_number_of_its_piece():
    lines = from_pieces([piece("GROSS MARGIN\nIt rose. Prices rose."), piece("Total | 5 | 6")])
    assert [(line.id, line.text) for line in lines] == [
        ("1.1", "GROSS MARGIN"), ("1.2", "It rose."), ("1.3", "Prices rose."), ("2.1", "Total | 5 | 6")]
    assert (lines[1].page, lines[1].url) == ("36", URL)


NIKE = """SALES BY REGION
(Dollars in millions) | FISCAL 2024 | FISCAL 2023 | % CHANGE
Greater China | $7,545 | $7,248 | 4%
Converse | 2,082 | 2,427 | (14)%"""
NVIDIA = """Year Ended
Jan 28, 2024 | Jan 29, 2023 | $ Change
($ in millions, except per share data)
Revenue | $60,922 | $26,974 | $33,948
Net cash used in financing activities | $(13,633) | $(11,617) | $(2,016)
Diluted | $11.93 | $1.74 | $10.19"""


def test_a_table_row_is_shown_with_its_years_and_unit():
    row = from_pieces([piece(NIKE)])[2]
    assert row.context == ("(Dollars in millions) | FISCAL 2024 | FISCAL 2023 | % CHANGE",)
    row = from_pieces([piece(NVIDIA)])[3]
    assert row.context == ("Jan 28, 2024 | Jan 29, 2023 | $ Change", "($ in millions, except per share data)")


def test_a_table_figure_takes_its_unit_from_the_table():
    china = from_pieces([piece(NIKE)])[2]
    assert ("7545", "$ million") in cells(china) and ("7545", "$") not in cells(china)
    assert ("4", "%") in cells(china)
    revenue, _, diluted = from_pieces([piece(NVIDIA)])[3:]
    assert ("60922", "$ million") in cells(revenue)
    assert ("11.93", "$") in cells(diluted)


def test_a_table_without_dollars_may_mean_dollars_or_shares():
    row = from_pieces([piece("(In millions) | 2024 | 2023\nDiluted | 1,529.7 | 1,569.8")])[1]
    assert {("1529.7", "million"), ("1529.7", "million shares"), ("1529.7", "$ million")} <= cells(row)


def test_a_bare_number_under_a_percentage_is_a_percentage():
    table = "Jan 28, 2024 | Jan 29, 2023\nRevenue | 100.0% | 100.0%\nCost of revenue | 27.3 | 43.1"
    assert ("27.3", "%") in cells(from_pieces([piece(table)])[2])


def test_a_figure_knows_the_year_of_its_column():
    for table, row in ((NIKE, 2), (NVIDIA, 3)):
        found = from_pieces([piece(table)])[row].cells
        assert [set(c.years) for c in found] == [{"2024"}, {"2023"}, set()]


def test_a_column_that_does_not_line_up_has_no_year():
    row = from_pieces([piece("Jan 28, 2024 | Jan 29, 2023\nPatents | 449 | (259) | 190 | 446")])[1]
    assert not any(c.years for c in row.cells)


def test_brackets_mean_less_only_in_a_column_of_changes():
    converse = from_pieces([piece(NIKE)])[3]
    assert ("-14", "%") in cells(converse) and ("14", "%") not in cells(converse)
    assert [c.is_change for c in converse.cells] == [False, False, True]
    cash = from_pieces([piece(NVIDIA)])[4]  # "used $13,633 million" is right without a minus
    assert {("13633", "$ million"), ("-13633", "$ million")} <= cells(cash)


def test_the_years_of_one_table_do_not_leak_into_the_next():
    text = NIKE + "\nThe next table shows something else, and this long sentence stands between them.\nStores | 211"
    row = from_pieces([piece(text)])[-1]
    assert row.context == () and not row.cells[0].years


def test_a_header_without_a_title_over_the_labels_still_gives_the_year():
    table = "Remaining Term (years) | Interest Rate | Jan 28, 2024 | Jan 29, 2023\n(In millions)\n2.00% Notes Due 2031 | 7.4 | 2.09% | 1,250 | 1,251"
    row = from_pieces([piece(table)])[2]
    # the column's year, and the one in the row's name (due 2031); never the other column's 2024
    assert {c.years for c in row.cells if c.number.value == 1251} == {frozenset({"2023", "2031"})}
    assert ("2.00", "%") in cells(row)  # a figure in the label counts too


def test_a_second_header_row_does_not_hide_the_years():
    row = from_pieces([piece("Jan 28, 2024 | Jan 29, 2023\nRevenue: | (In millions)\nData Center | $47,525 | $15,005")])[2]
    assert [(c.number.value, *c.years) for c in row.cells] == [(47525, "2024"), (15005, "2023")]
    assert row.cells[0].number.unit == "$ million"


def test_a_row_of_ranges_is_not_a_header():
    volatility, dividend = from_pieces([piece("2024 | 2023\nVolatility | 31%-67% | 43%-72%\nDividend yield | 0.1% | 0.2%")])[1:]
    assert volatility.context == dividend.context == ("2024 | 2023",)
    assert {("31", "%"), ("67", "%")} <= cells(volatility)


def test_a_long_header_with_the_unit_is_shown_once_and_whole():
    head = "(Dollars in millions) | " + "GAIN (LOSS) RECOGNIZED IN OTHER COMPREHENSIVE INCOME " * 5 + "| 2024"
    assert from_pieces([piece(f"{head}\nForwards | 231 | 305")])[1].context == (head,)


# -- database figures --------------------------------------------------------

def test_a_row_of_the_database_answer_is_one_line():
    answer = Answer("table", table=[["Short name", "Fiscal year", "Revenue", "Gross margin"],
                                    ["Nike", "2023", "$51,217 million [1]", "43.5%"],
                                    ["Nike", "2024", "$51,362 million [2]", "44.6%"]], notes=["a note about 7 things"])
    first, second = from_figures(answer)
    assert (second.id, second.text) == ("D2", "Short name: Nike | Fiscal year: 2024 | Revenue: $51,362 million | "
                                              "Gross margin: 44.6%")
    assert ("44.6", "%") in cells(second) and second.cells[0].years == {"2024"}
    assert (first.filings, second.filings) == ((0,), (1,))


def test_the_lines_of_a_one_row_answer_keep_their_company_and_year():
    answer = Answer("figures", "Nike | fiscal 2024 (year ended May 31, 2024)",
                    ["Inventory: $7,519 million [1]", "Inventory prior year: $8,454 million [2]", "Inventory growth: -11.1%"])
    now, before, growth = from_figures(answer)
    assert (now.id, now.text) == ("D1", "Nike | fiscal 2024 (year ended May 31, 2024) | Inventory: $7,519 million")
    assert now.cells[0].years == {"2024"} and not before.cells[0].years
    assert growth.cells[0].is_change and growth.cells[0].number.negative
    assert growth.filings == (0, 1)  # calculated: from all the filings of the answer


def test_an_answer_without_figures_gives_no_lines():
    assert from_figures(None) == [] == from_figures(Answer("no data", "Nothing found"))


# -- the real reports --------------------------------------------------------

def test_no_word_of_a_stored_report_is_lost():
    try:
        with psycopg.connect(get_database_url(), connect_timeout=3) as conn:
            stored = [c for (c,) in conn.execute("SELECT content FROM report_pieces ORDER BY accn, piece")]
    except (ConfigError, psycopg.Error) as err:
        pytest.skip(f"no stored reports: {err}")
    for content in stored:
        lines = from_pieces([piece(content)])
        assert " ".join(line.text for line in lines).split() == content.split()
