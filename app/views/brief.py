"""Steering committee brief: code builds the facts, Claude writes, code checks every sentence."""
import streamlit as st

import ui
from portfolio_pulse.export import markdown_to_docx
from portfolio_pulse.brief import (
    portfolio_brief,
    portfolio_context,
    programme_brief,
    programme_context,
)

names = ui.names()
st.title("Steering committee brief")
st.caption("Code builds the fact sheet and picks the decisions; Claude writes the brief; code "
           "checks every sentence, ID, number and date before it is shown.")

options = ["portfolio", *names]
ui.tour_callout(3)
target = ui.synced_picker(st.selectbox, "Brief for", options, "brief_target", "portfolio",
                          format_func=lambda t: "Whole portfolio" if t == "portfolio"
                          else f"{names[t]} ({t})")
data, index = ui.data(), ui.lesson_index()

text, note = None, None
if ui.live_ai_ready() and st.button("Generate with Claude", type="primary",
                                    icon=":material/auto_awesome:"):
    with st.spinner("Claude is writing; code is checking…"):
        b = (portfolio_brief(data, index) if target == "portfolio"
             else programme_brief(data, target, index))
    ui.count_live_call()
    text = b.markdown()
    note = (f":green-badge[:material/check: Accepted after {b.attempts} draft(s)]" if b.accepted
            else f":red-badge[:material/close: Rejected after {b.attempts} drafts]")
else:
    text = ui.example_brief(target)
    if text:
        note = ":green-badge[:material/check: Pre-generated, accepted by the checker]"

if text:
    left, right = st.columns([5, 2])
    with left, st.container(border=True):
        n, dl = st.columns([3, 1], vertical_alignment="center")
        n.markdown(note)
        name = "portfolio" if target == "portfolio" else names[target].lower()
        dl.download_button("Word", markdown_to_docx(text), icon=":material/download:",
                           file_name=f"steering-brief-{name}-{ui.REFERENCE_DATE:%Y-%m-%d}.docx",
                           mime="application/vnd.openxmlformats-officedocument."
                                "wordprocessingml.document", width="stretch",
                           help="Download this brief as a Word document for the committee.")
        st.markdown(ui.badge_ids(ui.demote_headings(text)))
    with right:
        ui.cited_records(text, key=f"brief-{target}")
elif ui.live_ai_ready():
    st.info("Press **Generate with Claude** to write this brief (about 4 cents).")
else:
    st.info("Pre-generated briefs exist for the whole portfolio, Atlas and Ember. Other "
            "programmes need the Live AI password in the sidebar.")

with st.expander("Fact sheet given to Claude (computed in Python)", icon=":material/data_object:"):
    ctx = (portfolio_context(data, index) if target == "portfolio"
           else programme_context(data, target, index))
    st.json(ctx, expanded=1)
