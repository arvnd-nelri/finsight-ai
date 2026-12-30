from finsight.reports.text import about, read_lines, report_lines


def test_a_table_row_stays_on_one_line_with_its_label():
    html = "<table><tr><td>Greater China</td><td>$</td><td><div>7,545</div></td><td>4</td><td>%</td></tr></table>"
    assert report_lines(html) == ["Greater China | $7,545 | 4%"]


def test_negative_numbers_keep_their_brackets():
    html = "<tr><td>Change</td><td>(27</td><td>)%</td><td>(5</td><td>)</td></tr>"
    assert report_lines(html) == ["Change | (27)% | (5)"]


def test_paragraphs_are_lines_and_spaces_are_cleaned():
    html = "<div>Revenue&nbsp;was\n  up <b>126%</b>.</div><p>Next.</p>"
    assert report_lines(html) == ["Revenue was up 126%.", "Next."]


def test_hidden_xbrl_and_scripts_are_left_out():
    html = "<ix:header><div>hidden</div></ix:header><script>x()</script><p>Seen</p>"
    assert report_lines(html) == ["Seen"]


def test_a_column_called_percent_change_stays_its_own_cell():
    html = "<table><tr><td>FISCAL 2023</td><td>% CHANGE</td></tr><tr><td>Total</td><td>5</td><td>%</td></tr></table>"
    assert report_lines(html) == ["FISCAL 2023 | % CHANGE", "Total | 5%"]


def test_a_line_is_a_heading_when_all_of_it_is_bold_or_large():
    html = ('<div style="font-size:9pt">Plain text.</div>'
            '<div><span style="font-size:9pt;font-weight:700">Gross Margin</span></div>'
            '<div><span style="font-size:22pt;font-weight:400">BALANCE SHEETS</span></div>'
            '<div style="font-size:9pt"><span style="font-weight:700">Revenue:</span> rose 5%.</div>'
            '<div style="font-size:9pt">More plain text, so that this is the usual size.</div>')
    assert [(line.text, line.heading) for line in read_lines(html)][:4] == [
        ("Plain text.", False), ("Gross Margin", True), ("BALANCE SHEETS", True), ("Revenue: rose 5%.", False)]


def test_a_line_knows_its_table_page_and_nearest_link_target():
    html = ('<div id="a_1"></div><p>One</p><table><tr><td>x</td></tr><tr><td>y</td></tr></table>'
            '<hr style="page-break-after:always"/><div id="a_2"></div><p>Two</p><table><tr><td>z</td></tr></table>')
    lines = {line.text: line for line in read_lines(html)}
    assert lines["One"].table is None
    assert lines["x"].table == lines["y"].table != lines["z"].table
    assert (lines["One"].page, lines["Two"].page) == (0, 1)
    assert (lines["y"].anchor, lines["z"].anchor) == ("a_1", "a_2")


def test_the_report_says_which_company_and_year_it_is():
    html = ('<ix:header><xbrli:context id="c-1"><xbrli:period><xbrli:startDate>2023-01-30</xbrli:startDate>'
            '<xbrli:endDate>2024-01-28</xbrli:endDate></xbrli:period></xbrli:context>'
            '<ix:nonNumeric contextRef="c-1" name="dei:DocumentFiscalYearFocus" id="f-1">2024</ix:nonNumeric>'
            '<ix:nonNumeric contextRef="c-1" name="dei:EntityCentralIndexKey" id="f-2">0001045810</ix:nonNumeric>'
            '</ix:header><p><ix:nonNumeric contextRef="c-1" name="dei:DocumentType" id="f-3">10-K</ix:nonNumeric></p>')
    assert about(html) == {"cik": 1045810, "form": "10-K", "fiscal_year": 2024, "period_end": "2024-01-28"}


def test_a_title_in_a_one_row_table_is_a_heading_not_a_table():
    # Nike puts each note's title in its own small table; real tables have more rows or cells.
    bold = 'style="font-size:18pt;font-weight:700"'
    html = (f'<table><tr><td><span {bold}>NOTE 7 — INCOME TAXES</span></td></tr></table>'
            f'<table><tr><td><span {bold}>Total</span></td><td><span {bold}>5</span></td></tr></table>'
            f'<table><tr><td><span {bold}>Assets</span></td></tr><tr><td>Cash</td><td>5</td></tr></table>'
            '<div style="font-size:9pt">Plain text that is long enough to be the usual size.</div>')
    lines = {line.text: line for line in read_lines(html)}
    assert (lines["NOTE 7 — INCOME TAXES"].heading, lines["NOTE 7 — INCOME TAXES"].table) == (True, None)
    assert not lines["Total | 5"].heading and lines["Total | 5"].table is not None
    assert not lines["Assets"].heading and lines["Assets"].table is not None
