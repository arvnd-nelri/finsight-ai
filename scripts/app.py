"""FinSight AI chat page (task 3.9): ask the database in plain English.

    streamlit run scripts/app.py        # or: scripts/start.sh

The page only shows things; each question goes through
`finsight.text_to_sql.chat.run_turn` (read it with the chat so far, let the model
fill in a form that code turns into SQL, build the answer with sources). The model is chosen in the sidebar.
"""

import os
import re

import psycopg
import streamlit as st

from finsight.config import ConfigError
from finsight.text_to_sql.answer import Answer
from finsight.text_to_sql.ask import build_system
from finsight.text_to_sql.chat import EXAMPLES, Turn, run_turn
from finsight.text_to_sql.form import form_prompt
from finsight.text_to_sql.models import CHOICES, DEFAULT_CHOICE, ModelError, ReplayModel, get_model
from finsight.text_to_sql.runner import reader_conninfo

MODELS = {label: name for name, (_, label) in CHOICES.items()}
WANTED = os.environ.get("FINSIGHT_MODEL") or DEFAULT_CHOICE  # scripts/start.sh <model> sets it
if WANTED not in CHOICES:  # a full name, e.g. claude:<another model>
    MODELS[next((label for spec, label in CHOICES.values() if spec == WANTED), WANTED)] = WANTED
KIND_BOX = {"cannot answer": st.warning, "error": st.error, "no data": st.info}

st.set_page_config(page_title="FinSight AI", page_icon=":material/query_stats:", layout="centered")


@st.cache_resource(show_spinner=False)
def system_prompt() -> str:
    """The guide and examples: the same text for every question, built once."""
    with psycopg.connect(reader_conninfo(), autocommit=True) as conn:
        return build_system(conn)


@st.cache_resource(show_spinner=False)
def form_system() -> str:
    with psycopg.connect(reader_conninfo(), autocommit=True) as conn:
        return form_prompt(conn)


@st.cache_data(ttl=10, show_spinner=False)
def problems() -> dict[str, str | None]:
    """What each model is missing (None = ready). Free: no question is asked."""
    found = {}
    for label, name in MODELS.items():
        try:
            found[label] = get_model(name).check()
        except ModelError as err:
            found[label] = str(err)
    return found


def escape(text: str) -> str:
    """Two dollar signs in one text would be drawn as a formula."""
    return text.replace("$", "\\$")


def show_figures(answer: Answer):
    if answer.title:
        st.markdown(f"#### {answer.title}")
    if answer.lines:
        st.markdown(escape("\n".join(f"- {line}" for line in answer.lines)))
    if answer.table:
        head, *body = answer.table
        st.markdown(escape("\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
                                     + ["| " + " | ".join(row) + " |" for row in body])))


# Someone who asks for the list wants to see it, not to click for it (D048)
WANTS_TABLE = re.compile(r"\b(?:tables?|lists?|every|each|all|rank\w*|top \d+|year by year|breakdown|show me|by quarter|trend)\b", re.I)


def show_answer(answer: Answer, typed: str = ""):
    box = KIND_BOX.get(answer.kind)
    if answer.summary:  # the short answer first, the figures behind it folded below
        st.markdown(escape(answer.summary))
        with st.expander("All the figures", icon=":material/table:", expanded=bool(WANTS_TABLE.search(typed))):
            show_figures(answer)
    elif answer.kind == "question":  # the AI asks what was meant
        st.markdown(answer.title)
    elif box:
        box(escape(f"**{answer.title}**\n\n" + "\n".join(f"- {line}" for line in answer.lines)))
    else:
        show_figures(answer)
    for note in answer.notes:
        st.caption(escape(f"Note: {note}"))
    if answer.sources:
        st.markdown("**Sources**\n\n" + "\n".join(
            f"{i}. [{s.form} filed {s.filed:%b %-d, %Y}]({s.url})" for i, s in enumerate(answer.sources, 1)))
    if answer.as_of:
        st.caption(answer.as_of)


def describe(form: dict) -> str:
    """The checked form in one line, e.g. "AAPL | revenue | values | fiscal years 2024"."""
    years = [str(y) for y in dict.fromkeys((form["from_year"], form["to_year"])) if y]
    figures = ", ".join(form["figures"]).replace("_", " ")
    if form["divide_by"]:
        figures += f" / {form['divide_by'].replace('_', ' ')}"
    period = form["period"].replace("_n_", f" {form['n']} ").replace("_", " ")
    return " | ".join([", ".join(form["companies"]).replace("ALL", "all companies"), figures,
                       form["task"].replace("_", " "), " ".join([period, " to ".join(years)]).strip()])


def show_details(turn: Turn):
    with st.expander("How this was answered", icon=":material/manage_search:"):
        if turn.asked != turn.typed:
            st.markdown(f"**Follow-up read as:** {turn.asked}")
        for note in turn.notes:
            st.markdown(f"- {note}")
        a = turn.attempt
        if a is None:
            st.markdown(f"No query was run. {turn.seconds:.0f} s.")
            return
        if a.form:
            st.markdown(f"**How the question was read:** {describe(a.form)}")
            for fixed in a.form_fixes:
                st.markdown(f"- Corrected by code: {fixed}")
        elif a.form_skipped:
            st.markdown(f"The AI wrote this query itself (form not used: {a.form_skipped}).")
        elif a.sql:
            st.markdown("The AI wrote this query itself.")
        if turn.answer.summary:
            st.markdown("The AI wrote the short answer from the figures; code checked its numbers against them.")
        for failed in a.earlier:
            if failed.covered:
                st.markdown(f"**First try refused:** {failed.no_query_reason}  \n"
                            f"**Second look:** {failed.covered}, so the AI was asked again.")
                continue
            st.markdown("**First try (failed):**")
            st.code(failed.sql or failed.reply.text, language="sql", wrap_lines=True)
            st.caption(failed.error or "")
        if a.sql:
            st.markdown("**SQL run on the database (read-only):**")
            st.code(a.sql, language="sql", wrap_lines=True)
        rows = len(a.result.rows) if a.result is not None else 0
        st.caption(f"Model: {a.reply.model} | {a.tries} {'try' if a.tries == 1 else 'tries'} | "
                   f"{rows} rows | {turn.seconds:.0f} s in all")


def answer(question: str, model_spec: str):
    history = list(st.session_state.turns)
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        with st.spinner("Reading the question and checking the database...", show_time=True):
            try:
                model = get_model(model_spec)
                with psycopg.connect(reader_conninfo(), autocommit=True) as conn:
                    turn = run_turn(question, history, model, conn, system_prompt(), form_system=form_system())
            except (ModelError, ConfigError, psycopg.OperationalError) as err:
                turn = Turn(question, question, Answer("error", "FinSight could not start this question",
                                                       lines=[str(err)]))
        show_answer(turn.answer, turn.typed)
        show_details(turn)
    st.session_state.turns.append(turn)


# -- page ----------------------------------------------------------------

st.session_state.setdefault("turns", [])

with st.sidebar:
    st.markdown("### FinSight AI")
    st.caption("Answers from SEC filings of 15 US companies, with the filing behind every stored figure.")
    missing, labels = problems(), list(MODELS)
    ready = [name for name in labels if missing[name] is None]
    wanted = next(name for name in labels if MODELS[name] == WANTED)
    # Always start on the wanted model, ready or not: another one could cost money (D044, D050).
    label = st.radio("AI model", labels, index=labels.index(wanted), key="model",
                     captions=["Ready" if name in ready else "Not set up" for name in labels])
    if missing[label]:
        st.warning(missing[label])
    if st.button("New chat", icon=":material/refresh:", width="stretch"):
        st.session_state.turns = []
        st.rerun()
    st.divider()
    st.caption("The AI reads the question and may write the short answer; every number comes from the database. "
               "Not investment advice.")

st.title("Ask about a company's financials")

for turn in st.session_state.turns:
    with st.chat_message("user"):
        st.markdown(turn.typed)
    with st.chat_message("assistant"):
        show_answer(turn.answer, turn.typed)
        show_details(turn)

picked = None
if MODELS[label] == "replay":  # demo mode: offer what is saved, at every step
    st.caption("Saved answers: no AI is used. The figures still come live from the database.")
    demo = ReplayModel()
    offered = demo.next_questions([t.typed for t in st.session_state.turns])
    # After an answer, other first questions are folded away so that the answer stays in view.
    fold = st.session_state.turns and offered and offered[0] in demo.next_questions([])
    with st.expander("Other saved questions") if fold else st.container():
        for saved in offered:
            if st.button(saved, width="stretch"):
                picked = saved
elif not st.session_state.turns:
    st.markdown("Try one of these, or type your own below. Then follow up or correct it in your own words: *\"And 2023?\"*, *\"No, I meant operating profit.\"*")
    for example in EXAMPLES:
        if st.button(example, width="stretch"):
            picked = example

typed = st.chat_input("e.g. What was NVIDIA's net income in fiscal 2025?")
question = typed or picked
if question:
    answer(question, MODELS[label])
    if len(st.session_state.turns) == 1 or MODELS[label] == "replay":
        st.rerun()  # redraw without the example buttons, or with the next saved ones
