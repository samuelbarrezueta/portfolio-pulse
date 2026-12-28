"""Risk register across the portfolio, with filters and a detail card for the selected risk."""
import streamlit as st

import ui

names = ui.names()
risks = ui.data()["risks"]
flagged = ui.record_alerts()

st.title("Risk register")
st.caption("Every risk in the portfolio. Filter, then click a risk for its detail, the alerts "
           "on it and similar past lessons.")

for key, default in [("risk_programmes", []), ("risk_statuses", ["Open", "Mitigating"]),
                     ("risk_only_high", False), ("risk_only_alerts", False)]:
    st.session_state.setdefault(key, default)

f1, f2, f3, f4 = st.columns([3, 3, 1.4, 1.4], vertical_alignment="bottom")
f1.multiselect("Programme", list(names), format_func=names.get, key="risk_programmes",
               placeholder="All programmes")
f2.multiselect("Status", ["Open", "Mitigating", "Closed"], key="risk_statuses",
               placeholder="Any status")
f3.toggle("High only (15+)", key="risk_only_high")
f4.toggle("With alerts", key="risk_only_alerts")

view = risks
if st.session_state["risk_programmes"]:
    view = view[view["programme_id"].isin(st.session_state["risk_programmes"])]
if st.session_state["risk_statuses"]:
    view = view[view["status"].isin(st.session_state["risk_statuses"])]
if st.session_state["risk_only_high"]:
    view = view[view["score"] >= 15]
if st.session_state["risk_only_alerts"]:
    view = view[view["risk_id"].isin(flagged)]
view = view.sort_values(["score", "last_review_date"], ascending=[False, True]).assign(
    programme=lambda d: d["programme_id"].map(names),
    reviewed=lambda d: d["last_review_date"].map(ui.days_ago),
    alerts=lambda d: d["risk_id"].map(lambda r: len(flagged.get(r, []))),
)[["risk_id", "programme", "title", "score", "status", "reviewed", "alerts"]]

left, right = st.columns([2, 1])
with left:
    st.caption(f"{len(view)} risks")
    event = st.dataframe(view, hide_index=True, width="stretch", height=560,
                         on_select="rerun", selection_mode="single-row", key="risk_table",
                         column_config={
                             "risk_id": st.column_config.TextColumn("ID", width=70),
                             "programme": st.column_config.TextColumn("Programme", width=80),
                             "title": st.column_config.TextColumn("Risk", width=200),
                             "score": st.column_config.NumberColumn("Score", width=50),
                             "status": st.column_config.TextColumn("Status", width=85),
                             "reviewed": st.column_config.NumberColumn(
                                 "Reviewed", format="%d d ago", width=80),
                             "alerts": st.column_config.NumberColumn("Alerts", width=55)})
    if event.selection.rows:
        st.session_state["risk"] = view.iloc[event.selection.rows[0]]["risk_id"]

with right, st.container(border=True):
    selected = st.session_state.get("risk")
    if selected:
        ui.risk_card(selected, key="register")
        if st.button(f"Open {names[risks.set_index('risk_id').loc[selected, 'programme_id']]}",
                     icon=":material/folder_open:"):
            ui.go(risks.set_index("risk_id").loc[selected, "programme_id"])
    else:
        st.caption("Select a risk on the left to see its detail.")
