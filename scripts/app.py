"""FinSight AI chat page (task 3.9): ask the database in plain English.

    streamlit run scripts/app.py        # or: scripts/start.sh

The page only shows things; each question goes through
`finsight.text_to_sql.chat.run_turn` (rewrite a follow-up, ask with one
retry, build the answer with sources). The model is chosen in the sidebar.
"""

import psycopg
import streamlit as st

from finsight.config import ConfigError
from finsight.text_to_sql.answer import Answer
from finsight.text_to_sql.ask import build_system
from finsight.text_to_sql.chat import EXAMPLES, Turn, run_turn
from finsight.text_to_sql.models import DEFAULT_MODEL, GEMINI_DEFAULT, ModelError, get_model
from finsight.text_to_sql.runner import reader_conninfo

MODELS = {  # label -> FINSIGHT_MODEL spec
    "Laptop AI (Arctic 7B, free, 30-90 s)": DEFAULT_MODEL,
    f"Gemini free tier ({GEMINI_DEFAULT})": f"gemini:{GEMINI_DEFAULT}",
    "Replay (saved answers, no AI)": "replay",
}
KIND_BOX = {"cannot answer": st.warning, "error": st.error, "no data": st.info}

st.set_page_config(page_title="FinSight AI", page_icon=":material/query_stats:", layout="centered")


@st.cache_resource(show_spinner=False)
def system_prompt() -> str:
    """The guide and examples: the same text for every question, built once."""
    with psycopg.connect(reader_conninfo(), autocommit=True) as conn:
        return build_system(conn)


def show_answer(answer: Answer):
    box = KIND_BOX.get(answer.kind)
    if box:
        box(f"**{answer.title}**\n\n" + "\n".join(f"- {line}" for line in answer.lines))
    else:
        if answer.title:
            st.markdown(f"#### {answer.title}")
        if answer.lines:
            st.markdown("\n".join(f"- {line}" for line in answer.lines))
    if answer.table:
        head, *body = answer.table
        st.markdown("\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
                              + ["| " + " | ".join(row) + " |" for row in body]))
    for note in answer.notes:
        st.caption(f"Note: {note}")
    if answer.sources:
        st.markdown("**Sources**\n\n" + "\n".join(
            f"{i}. [{s.form} filed {s.filed:%b %-d, %Y}]({s.url})" for i, s in enumerate(answer.sources, 1)))
    if answer.as_of:
        st.caption(answer.as_of)


def show_details(turn: Turn):
    with st.expander("How this was answered", icon=":material/manage_search:"):
        if turn.rewrite and turn.rewrite.changed:
            st.markdown(f"**Follow-up read as:** {turn.asked}")
        for note in turn.notes:
            st.markdown(f"- {note}")
        a = turn.attempt
        if a is None:
            st.markdown(f"No query was run. {turn.seconds:.0f} s.")
            return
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
    history = [t.asked for t in st.session_state.turns]
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        with st.spinner("Writing the query and checking the database...", show_time=True):
            try:
                model = get_model(model_spec)
                with psycopg.connect(reader_conninfo(), autocommit=True) as conn:
                    turn = run_turn(question, history, model, conn, system_prompt())
            except (ModelError, ConfigError, psycopg.OperationalError) as err:
                turn = Turn(question, question, Answer("error", "FinSight could not start this question",
                                                       lines=[str(err)]))
        show_answer(turn.answer)
        show_details(turn)
    st.session_state.turns.append(turn)


# -- page ----------------------------------------------------------------

st.session_state.setdefault("turns", [])

with st.sidebar:
    st.markdown("### FinSight AI")
    st.caption("Answers from SEC filings of 15 US companies, with the filing behind every stored figure.")
    label = st.radio("AI model", list(MODELS), index=0)
    if st.button("New chat", icon=":material/refresh:", width="stretch"):
        st.session_state.turns = []
        st.rerun()
    st.divider()
    st.caption("The AI only writes the database query; every number comes from the database. "
               "Not investment advice.")

st.title("Ask about a company's financials")

for turn in st.session_state.turns:
    with st.chat_message("user"):
        st.markdown(turn.typed)
    with st.chat_message("assistant"):
        show_answer(turn.answer)
        show_details(turn)

picked = None
if not st.session_state.turns:
    st.markdown("Try one of these, or type your own below. Follow-ups such as *\"And 2023?\"* work too.")
    for example in EXAMPLES:
        if st.button(example, width="stretch"):
            picked = example

typed = st.chat_input("e.g. What was NVIDIA's net income in fiscal 2025?")
question = typed or picked
if question:
    answer(question, MODELS[label])
    if picked:
        st.rerun()  # redraw without the example buttons
