"""Finding the right pieces (task 4.3): the score, keyword search, meaning search, both."""

import json

import httpx
import psycopg
import pytest

from finsight.config import ConfigError, get_database_url
from finsight.db import create_tables
from finsight.reports.both import join, search_both
from finsight.reports.meaning import MODEL, MeaningError, add_vectors, embed, search_meaning
from finsight.reports.search import Found, search
from finsight.reports.search_score import found, mark, within
from finsight.reports.store import create_report_tables

QUESTION = {"id": "T1", "kind": "math", "group": "analyst", "quotes": [
    {"text": "Greater China | 7,545", "header": "(Dollars in millions) | 2024"}, {"text": "Total | 51,362"}]}
RIGHT = "(Dollars in millions) | 2024\nGreater China | 7,545"


def test_a_piece_is_right_only_with_the_quote_and_its_years():
    assert found(QUESTION, [RIGHT]) == [True, False]
    assert found(QUESTION, ["Greater China | 7,545"]) == [False, False]


def test_a_question_is_marked_on_the_first_five_pieces():
    late = ["x"] * 5 + [RIGHT]
    assert mark(QUESTION, late).hit is False
    result = mark(QUESTION, ["x", RIGHT])
    assert (result.id, result.kind, result.hit, result.share) == ("T1", "math", True, 0.5)


def test_reading_the_same_amount_of_text_makes_piece_sizes_comparable():
    assert within(["a b c", "d e f", "g"], 6) == ["a b c", "d e f"]
    assert within(["a b c"], 1) == ["a b c"]  # the first piece is always read


@pytest.fixture
def conn():
    try:
        connection = psycopg.connect(get_database_url(), connect_timeout=3)
    except (ConfigError, psycopg.OperationalError) as err:
        pytest.skip(f"no database: {err}")
    with connection:
        connection.execute("CREATE SCHEMA finsight_test")
        connection.execute("SET LOCAL search_path TO finsight_test")
        create_tables(connection)
        create_report_tables(connection)
        yield connection
        connection.rollback()


def store(conn, accn, *pieces):
    conn.execute("INSERT INTO reports (accn, cik, form, fiscal_year, period_end, url, sha256) "
                 "VALUES (%s, 1, '10-K', 2024, '2024-01-28', 'u', 's')", (accn,))
    for n, (headings, content) in enumerate(pieces, 1):
        conn.execute("INSERT INTO report_pieces VALUES (%s, %s, '7', %s, '1', 'u', 5, false, %s)", (accn, n, headings, content))


def numbers(conn, question, accn="A", **kwargs):
    return [p.piece for p in search(conn, question, accn, **kwargs)]


def test_the_piece_with_the_words_of_the_question_comes_first(conn):
    store(conn, "A", ([], "Our offices are in Oregon."), ([], "Gross margin rose due to lower freight costs."), ([], "We pay taxes."))
    assert numbers(conn, "Why did the gross margins rise?") == [2]


def test_a_rare_word_counts_more_than_a_common_one(conn):
    common = [([], f"Revenue and revenue number {i}, more revenue.") for i in range(6)]
    store(conn, "A", *common, ([], "Revenue lawsuit."))
    assert numbers(conn, "revenue lawsuit")[0] == 7


def test_a_long_piece_does_not_win_only_because_it_is_long(conn):
    long = "The dividend is small. " + "Other things happened in many places and many ways. " * 40
    store(conn, "A", ([], long), ([], "The dividend is small."), ([], "Nothing."))
    assert numbers(conn, "dividend") == [2, 1]


def test_the_section_title_is_searched_too(conn):
    store(conn, "A", (["Note 7 - Income Taxes"], "The rate was 14.9%."), ([], "Other text."))
    assert numbers(conn, "income taxes") == [1]


def test_only_the_report_asked_about_is_searched_and_only_the_best_are_returned(conn):
    store(conn, "A", *(([], f"Dividend {i}") for i in range(8)))
    store(conn, "B", ([], "Dividend of another company"))
    assert len(numbers(conn, "dividend")) == 5
    assert numbers(conn, "dividend", accn="B", limit=3) == [1]


def test_a_question_with_no_known_word_finds_nothing(conn):
    store(conn, "A", ([], "Dividend."))
    assert numbers(conn, "why is it?") == numbers(conn, "zebra") == []


def test_signs_in_a_question_cannot_break_the_search(conn):
    store(conn, "A", ([], "Research & development rose."))
    assert numbers(conn, "R&D | (research) !'; :* \\ <-> %s") == [1]


# Meaning search. The made-up model knows two ideas: people (first number) and money (second).
IDEAS = {"employees": [1.0, 0.0], "people": [0.8, 0.6], "revenue": [0.0, 1.0]}


def made_up_embed(texts):
    return [next((v for word, v in IDEAS.items() if word in t.lower()), [0.6, 0.8]) for t in texts]


def by_meaning(conn, question, accn="A", **kwargs):
    return [p.piece for p in search_meaning(conn, question, accn, embed=made_up_embed, **kwargs)]


def test_a_piece_is_found_by_meaning_without_sharing_a_word(conn):
    store(conn, "A", ([], "Revenue was high."), ([], "We had 29,600 employees."))
    assert numbers(conn, "How many people work there?") == []
    assert add_vectors(conn, embed=made_up_embed) == 2
    assert by_meaning(conn, "How many people work there?") == [2, 1]
    assert by_meaning(conn, "How many people work there?", limit=1) == [2]


def test_only_pieces_without_a_vector_are_added(conn):
    store(conn, "A", ([], "Revenue."))
    add_vectors(conn, embed=made_up_embed)
    store(conn, "B", ([], "Employees."))
    assert add_vectors(conn, embed=made_up_embed) == 1
    assert by_meaning(conn, "people", accn="B") == [1]


def test_the_model_reads_the_section_title_with_the_piece(conn):
    seen = []
    store(conn, "A", (["Note 7 - Income Taxes"], "The rate was 14.9%."))
    add_vectors(conn, embed=lambda texts: seen.extend(texts) or made_up_embed(texts))
    assert "2024" in seen[0] and "Note 7 - Income Taxes" in seen[0] and "14.9%" in seen[0]


def test_a_report_without_all_its_vectors_is_an_error_not_an_empty_answer(conn):
    store(conn, "A", ([], "Revenue."), ([], "Employees."))
    with pytest.raises(MeaningError, match="embed_reports"):
        by_meaning(conn, "people")


def test_cutting_a_report_again_removes_its_old_vectors(conn):
    store(conn, "A", ([], "Revenue."))
    add_vectors(conn, embed=made_up_embed)
    conn.execute("DELETE FROM reports WHERE accn = 'A'")
    assert conn.execute("SELECT count(*) FROM report_vectors").fetchone() == (0,)


def test_the_question_gets_the_instruction_the_model_was_trained_with(conn):
    seen = []
    store(conn, "A", ([], "Revenue."))
    add_vectors(conn, embed=made_up_embed)
    search_meaning(conn, "Why?", "A", embed=lambda texts: seen.extend(texts) or made_up_embed(texts))
    assert seen[0].startswith("Instruct: ") and seen[0].endswith("\nQuery:Why?")


def ollama(status=200, payload=None, seen=None):
    def handler(request):
        if seen is not None:
            seen.append(json.loads(request.content))
        return httpx.Response(status, json=payload or {})
    return httpx.MockTransport(handler)


def test_the_model_never_cuts_a_long_text_silently():
    seen = []
    assert embed(["a"], transport=ollama(payload={"embeddings": [[1.0]]}, seen=seen)) == [[1.0]]
    assert seen[0]["model"] == MODEL and seen[0]["input"] == ["a"] and seen[0]["truncate"] is False


def test_a_missing_model_or_program_says_what_to_do():
    with pytest.raises(MeaningError, match=f"ollama pull {MODEL}"):
        embed(["a"], transport=ollama(404))

    def refuse(request):
        raise httpx.ConnectError("refused")
    with pytest.raises(MeaningError, match="ollama serve"):
        embed(["a"], transport=httpx.MockTransport(refuse))


# Both searches together: only a piece's place in each list counts, not its score there.
def places(*pieces, score=1.0):
    return [Found(n, score, None, [], "1", "u", f"piece {n}") for n in pieces]


def test_a_piece_high_in_both_lists_beats_the_first_of_only_one():
    assert [p.piece for p in join(places(1, 2, 3), places(4, 2, 5))][0] == 2


def test_a_piece_found_by_one_search_only_is_kept():
    assert sorted(p.piece for p in join(places(1, 2), places(3))) == [1, 2, 3]


def test_large_scores_of_one_search_do_not_drown_the_other():
    high, low = places(1, 2, 3, score=900.0), places(3, 2, 4, score=0.1)
    assert [p.piece for p in join(high, low)] == [p.piece for p in join(places(1, 2, 3), places(3, 2, 4))]


def test_at_the_same_place_the_first_list_goes_first():
    assert [p.piece for p in join(places(9), places(1))] == [9, 1]


def test_the_joined_score_is_the_new_one_and_falls_from_first_to_last():
    scores = [p.score for p in join(places(1, 2, score=900.0), places(2, 3, score=0.1))]
    assert scores == sorted(scores, reverse=True) and scores[0] < 1


def test_both_searches_find_their_own_piece(conn):
    store(conn, "A", ([], "The covenants limit our debt."), ([], "We had 29,600 employees."), ([], "Revenue."), ([], "Revenue again."))
    add_vectors(conn, embed=made_up_embed)
    found_pieces = search_both(conn, "How many people signed the covenants?", "A", limit=2, embed=made_up_embed)
    assert {p.piece for p in found_pieces} == {1, 2}


def test_asking_for_more_pieces_does_not_change_the_order_of_the_first(conn):
    store(conn, "A", *(([], f"{word} {i}") for i in range(4) for word in ("Employees", "Revenue", "Debt")))
    add_vectors(conn, embed=made_up_embed)
    few, many = (search_both(conn, "people and debt", "A", limit=n, embed=made_up_embed) for n in (3, 12))
    assert few == many[:3]


def test_without_vectors_the_joined_search_says_so(conn):
    store(conn, "A", ([], "Revenue."))
    with pytest.raises(MeaningError, match="embed_reports"):
        search_both(conn, "revenue", "A", embed=made_up_embed)
