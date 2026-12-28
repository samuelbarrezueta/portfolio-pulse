"""Risk register across the portfolio: filters, a probability x impact heat map, the table
and a detail card for the selected risk."""
import plotly.graph_objects as go
import streamlit as st

import ui

names = ui.names()
risks = ui.data()["risks"]
flagged = ui.record_alerts()

ui.from_url("risk", "risk", set(risks["risk_id"]))

st.title("Risk register")
st.caption("Every risk in the portfolio. Filter, click a cell of the heat map, then click a "
           "risk for its detail, the alerts on it and similar past lessons.")
ui.tour_callout(2)

for key, default in [("risk_programmes", []), ("risk_statuses", ["Open", "Mitigating"]),
                     ("risk_only_high", False), ("risk_only_alerts", False), ("heat_key", 0)]:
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


def band(score: int) -> tuple[str, str]:
    return next((label, colour) for floor, label, colour in ui.RISK_BANDS if score >= floor)


def heat_map(rows):
    cells = [(p, i) for p in range(1, 6) for i in range(1, 6)]
    counts = rows.groupby(["probability", "impact"]).size().to_dict()
    n = [counts.get(c, 0) for c in cells]
    fig = go.Figure(go.Scatter(
        x=[i for _, i in cells], y=[p for p, _ in cells], mode="markers+text",
        marker=dict(symbol="square", size=46,
                    color=[band(p * i)[1] if k else "#f3f3f3" for (p, i), k in zip(cells, n)],
                    line=dict(color="white", width=2)),
        text=[str(k) if k else "" for k in n], textfont=dict(size=14, color="#191919"),
        customdata=[[p * i, band(p * i)[0], k] for (p, i), k in zip(cells, n)],
        hovertemplate="Probability %{y} × impact %{x} = score %{customdata[0]}<br>"
                      "%{customdata[1]} · %{customdata[2]} risks<extra></extra>"))
    axis = dict(tickmode="array", tickvals=[1, 2, 3, 4, 5], range=[0.4, 5.6], showgrid=False,
                zeroline=False, fixedrange=True)
    fig.update_xaxes(title="Impact", **axis)
    fig.update_yaxes(title="Probability", **axis)
    fig.update_layout(height=320, width=340, margin=dict(l=10, r=10, t=10, b=10),
                      plot_bgcolor="white", showlegend=False, dragmode=False,
                      clickmode="event+select")
    return fig


left, right = st.columns([2, 1])
with left:
    chart, legend = st.columns([1.1, 1], vertical_alignment="center")
    with chart:
        event = st.plotly_chart(heat_map(view), on_select="rerun", selection_mode="points",
                                key=f"heat-{st.session_state['heat_key']}",
                                config={"displayModeBar": False})
    points = event.selection.points if event and event.selection else []
    cell = (points[0]["y"], points[0]["x"]) if points else None
    with legend:
        st.markdown("**Probability × impact**")
        st.markdown("  \n".join(f":{c}[■] {label}" for c, (_, label, _)
                                 in zip(["red", "orange", "green"], ui.RISK_BANDS)))
        st.caption("Number = risks in the cell, with the filters above. Click a cell to "
                   "show only its risks.")
        if cell:
            st.markdown(f"Showing **probability {cell[0]} × impact {cell[1]}**")
            if st.button("Show all cells", icon=":material/close:"):
                st.session_state["heat_key"] += 1
                st.rerun()

    table = view if not cell else view[(view["probability"] == cell[0])
                                       & (view["impact"] == cell[1])]
    table = table.sort_values(["score", "last_review_date"], ascending=[False, True]).assign(
        programme=lambda d: d["programme_id"].map(names),
        reviewed=lambda d: d["last_review_date"].map(ui.days_ago),
        alerts=lambda d: d["risk_id"].map(lambda r: len(flagged.get(r, []))),
    )[["risk_id", "programme", "title", "score", "status", "reviewed", "alerts"]]
    st.caption(f"{len(table)} risks")
    rows = st.dataframe(table, hide_index=True, width="stretch",
                        height=min(460, 35 * (len(table) + 1) + 3),
                        on_select="rerun", selection_mode="single-row", key="risk_table",
                        column_config={
                            "risk_id": st.column_config.TextColumn("ID", width=70),
                            "programme": st.column_config.TextColumn("Programme", width=80),
                            "title": st.column_config.TextColumn("Risk", width=190),
                            "score": st.column_config.NumberColumn("Score", width=50),
                            "status": st.column_config.TextColumn("Status", width=85),
                            "reviewed": st.column_config.NumberColumn(
                                "Reviewed", format="%d d ago", width=80),
                            "alerts": st.column_config.NumberColumn("Alerts", width=55)})
    if rows.selection.rows:
        st.session_state["risk"] = table.iloc[rows.selection.rows[0]]["risk_id"]

with right, st.container(border=True):
    selected = st.session_state.get("risk")
    if selected:
        ui.to_url("risk", selected)
        pid = risks.set_index("risk_id").loc[selected, "programme_id"]
        ui.risk_card(selected, key="register")
        a, b = st.columns(2)
        if a.button(f"Open {names[pid]}", icon=":material/folder_open:"):
            ui.go(pid)
        with b:
            ui.share_link(selected)
    else:
        st.caption("Select a risk on the left to see its detail.")
