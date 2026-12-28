"""Ask the lessons learned: local search finds the lessons, Claude answers from them with citations."""
import streamlit as st

import ui
from portfolio_pulse.lessons_rag import answer_question

st.title("Ask the lessons learned")
st.caption("A local model finds the five closest past lessons; Claude answers only from them "
           "and cites each one; code checks every cited ID.")

examples = ui.example_answers()
live = ui.live_ai_ready()
mode = st.segmented_control("Question", ["Example questions", "Your own question"],
                            default="Example questions", key="lesson_mode",
                            label_visibility="collapsed")
if mode == "Your own question":
    question = st.text_input("Your question",
                             placeholder="How early should we book certification labs?")
    if not live:
        st.caption("Search results are free. An AI answer to your own question needs the "
                   "Live AI password in the sidebar.")
else:
    question = st.selectbox("Pick a question", list(examples)) if examples else None

if question:
    stored = examples.get(question)
    result = None
    if live and st.button("Ask Claude", type="primary", icon=":material/auto_awesome:"):
        with st.spinner("Claude is reading the lessons…"):
            answer = answer_question(question, ui.lesson_index())
        ui.count_live_call()
        result = (answer.text, answer.grounded, "Live answer from Claude Opus 5.6")
    elif stored:
        result = (stored["text"], stored["grounded"], "Pre-generated answer from Claude Opus 5.6")

    if result:
        text, grounded, source = result
        with st.container(border=True):
            st.caption(source)
            st.markdown(ui.badge_ids(text))
            if grounded:
                st.markdown(":green-badge[:material/check: Citations checked]")
            else:
                st.markdown(":red-badge[:material/close: Citation check failed]")
            ui.cited_records(text, key="lesson-answer")

    st.subheader("Lessons the search found")
    for hit in ui.lesson_index().search(question, k=5):
        ui.lesson_expander(hit.lesson, hit.score)
