"""Steering meeting: walk through what needs attention, record each decision, download minutes.

The agenda is the attention list (chosen by code); decisions, owners, dates and notes are
typed by people. They live in this browser session; the minutes are the record to keep.
"""
import streamlit as st

import ui
from portfolio_pulse.export import DECISIONS, Decision, item_key, markdown_to_docx, minutes_markdown

items = ui.attention()
names = ui.names()
decisions: dict[str, Decision] = st.session_state.setdefault("decisions", {})
data = ui.data()
programmes = data["programmes"].set_index("programme_id")
risks = data["risks"].set_index("risk_id")

st.title("Steering meeting")
st.caption(f"Agenda for {ui.REFERENCE_DATE:%d %B %Y}: the {len(items)} items code flagged, most "
           "urgent first. Record what the committee decides, then download the minutes.")


def suggested_owner(item) -> str:
    if item.target.startswith("R-"):
        return risks.loc[item.target, "owner_role"]
    return programmes.loc[item.programme_id, "programme_manager"]


def field(key: str, name: str, default):
    """Widget key for one field of one decision, restored after leaving the page."""
    wk = f"m-{key}-{name}"
    if wk not in st.session_state:
        st.session_state[wk] = default
    return wk


# Bring decisions up to date with what was just typed, before anything is drawn.
for i in items:
    key = item_key(i)
    if f"m-{key}-outcome" in st.session_state:
        decisions[key] = Decision(
            st.session_state[f"m-{key}-outcome"], st.session_state[f"m-{key}-owner"].strip(),
            st.session_state[f"m-{key}-due"], st.session_state[f"m-{key}-note"].strip())

done = sum(decisions.get(item_key(i), Decision()).decided for i in items)
top, buttons = st.columns([3, 2], vertical_alignment="bottom")
top.progress(done / len(items) if items else 1.0, text=f"**{done} of {len(items)} decided**")
show = buttons.segmented_control("Show", ["All", "Open", "Decided"], default="All",
                                 key="meeting_show", label_visibility="collapsed")

for kind, (heading, action) in ui.KINDS.items():
    group = [i for i in items if i.kind == kind]
    if not group:
        continue
    st.subheader(f"{ui.KIND_ICON[kind]} {heading} · {len(group)}")
    st.caption(f"Ask: {action.lower()}.")
    for n, item in enumerate(group):
        key = item_key(item)
        stored = decisions.get(key, Decision())
        if (show == "Open" and stored.decided) or (show == "Decided" and not stored.decided):
            continue
        mark = f"✅ {stored.outcome}" if stored.decided else "○ Open"
        with st.expander(f"{mark} · {names[item.programme_id]} · {item.headline}",
                         expanded=n == 0, key=f"m-{key}-card"):  # key: stays open while edited
            left, right = st.columns([3, 2])
            with left:
                st.markdown(f"**Ask:** {action}.")
                st.markdown("Records: " + " ".join(f":blue-badge[{r}]" for r in item.record_ids))
                if st.button("Open the record", key=f"m-{key}-open", icon=":material/open_in_new:",
                             type="tertiary"):
                    ui.go(item.target)
            with right:
                st.segmented_control("Decision", DECISIONS, key=field(key, "outcome", stored.outcome))
                a, b = st.columns(2)
                a.text_input("Owner", key=field(key, "owner", stored.owner),
                             placeholder=suggested_owner(item))
                b.date_input("Due", key=field(key, "due", stored.due),
                             min_value=ui.REFERENCE_DATE, format="DD/MM/YYYY")
                st.text_input("Note", key=field(key, "note", stored.note),
                              placeholder="What was agreed, and the next step")

st.divider()
st.subheader("Minutes")
minutes = minutes_markdown(items, decisions, names, ui.REFERENCE_DATE)
a, b, _ = st.columns([1, 1, 2])
a.download_button("Download minutes (.docx)", markdown_to_docx(minutes),
                  file_name=f"steering-minutes-{ui.REFERENCE_DATE:%Y-%m-%d}.docx",
                  mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                  icon=":material/download:", type="primary", width="stretch")
b.download_button("Download as Markdown", minutes,
                  file_name=f"steering-minutes-{ui.REFERENCE_DATE:%Y-%m-%d}.md",
                  mime="text/markdown", icon=":material/download:", width="stretch")
st.caption("Decisions are kept while this browser tab is open. Download the minutes to keep them.")
with st.expander("Preview the minutes", icon=":material/visibility:"):
    st.markdown(minutes)
