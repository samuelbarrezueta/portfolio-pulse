"""One programme: status, quality gate timeline, attention items, risks, changes and brief."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import ui

data, h, names = ui.data(), ui.health(), ui.names()
order = list(h.assign(o=h["status"].map(ui.STATUS_ORDER))
             .sort_values(["o", "end_slip_days"], ascending=[True, False]).index)
ui.from_url("programme", "programme", order)
pid = ui.synced_picker(st.segmented_control, "Programme", order, "programme", order[0],
                       format_func=lambda p: names[p])
prg = data["programmes"].set_index("programme_id").loc[pid]
row = h.loc[pid]

ui.to_url("programme", pid)

title, share = st.columns([6, 1], vertical_alignment="bottom")
title.title(f"{prg['name']} · {prg['product']}")
with share:
    ui.share_link(f"{prg['name']}")
st.caption(f"{pid} · Programme manager {prg['programme_manager']} · current gate "
           f"{prg['current_gate']} · budget {prg['budget_keur']:,} kEUR")

reports = data["status_reports"][data["status_reports"]["programme_id"] == pid] \
    .sort_values("week_ending")
weeks = "".join(ui.STATUS_ICON[s] for s in reports["overall"])
st.markdown(f"**Official status:** {ui.status_chip(row['status'])} &nbsp;·&nbsp; "
            f"**Weekly reports, last {len(reports)} weeks:** {weeks} &nbsp;·&nbsp; "
            f"{ui.TREND[row['status_trend']]}")

c1, c2, c3, c4 = st.columns(4)
c1.metric("Late by", f"{row['end_slip_days']} days",
          help=f"Baseline end {ui.fmt_date(prg['planned_end'])}, "
               f"forecast end {ui.fmt_date(prg['forecast_end'])}.")
c2.metric("Spend vs plan", ui.spend_vs_plan(row["cost_burn_ratio"]),
          help=f"Actual cost {prg['actual_cost_keur']:,} kEUR; "
               f"cost burn ratio {row['cost_burn_ratio']:.2f}.")
c3.metric("Risk exposure", int(row["risk_exposure"]),
          help="Sum of probability × impact over open and mitigating risks.")
c4.metric("High risks open", int(row["high_risks"]))
ui.tour_callout(1)

n_active = int(data["risks"][(data["risks"]["programme_id"] == pid)
                              & data["risks"]["status"].isin(["Open", "Mitigating"])].shape[0])
with st.expander("How these numbers are calculated", icon=":material/calculate:"):
    st.markdown(f"""
| Number | Rule | {prg['name']} today |
|---|---|---|
| Late by | Forecast end date minus baseline end date | {ui.fmt_date(prg['forecast_end'])} − {ui.fmt_date(prg['planned_end'])} = {row['end_slip_days']} days |
| Spend vs plan | Actual cost ÷ (budget × share of the baseline duration elapsed), minus 1 | {prg['actual_cost_keur']:,} ÷ ({prg['budget_keur']:,} × {row['elapsed_fraction']:.2f}) − 1 = {ui.spend_vs_plan(row['cost_burn_ratio'])} |
| Risk exposure | Sum of probability × impact over open and mitigating risks | sum over {n_active} risks = {int(row['risk_exposure'])} |
| High risks open | Open risks scoring 15 or more | {int(row['high_risks'])} |
| Gate slip (chart) | Actual or forecast date minus planned date, per quality gate | from the gate plan |
""")

# ---------------------------------------------------------------- gate timeline
gates = data["gates"][data["gates"]["programme_id"] == pid].sort_values("gate")
fig = go.Figure()
for _, g in gates.iterrows():
    end = g["actual_date"] if pd.notna(g["actual_date"]) else g["forecast_date"]
    fig.add_trace(go.Scatter(x=[g["planned_date"], end], y=[g["gate"]] * 2, mode="lines",
                             line=dict(color="#c2c2c2", width=2), hoverinfo="skip",
                             showlegend=False))
passed = gates[gates["actual_date"].notna()]
future = gates[gates["actual_date"].isna()]
fig.add_trace(go.Scatter(
    x=gates["planned_date"], y=gates["gate"], mode="markers", name="Planned",
    marker=dict(size=11, color="white", line=dict(color="#666666", width=2)),
    customdata=gates[["gate_name"]], hovertemplate="%{y} %{customdata[0]}<br>Planned %{x|%d %b %Y}<extra></extra>"))
fig.add_trace(go.Scatter(
    x=passed["actual_date"], y=passed["gate"], mode="markers+text", name="Passed",
    marker=dict(size=12, color="#15202B"), text=passed["slip_days"].map(
        lambda s: "on time" if s <= 0 else f"+{s} d"), textposition="middle right",
    customdata=passed[["gate_name", "outcome"]],
    hovertemplate="%{y} %{customdata[0]}<br>Passed %{x|%d %b %Y} · %{customdata[1]}<extra></extra>"))
fig.add_trace(go.Scatter(
    x=future["forecast_date"], y=future["gate"], mode="markers+text", name="Forecast",
    marker=dict(size=12, color="#4F44B0", symbol="diamond"), text=future["slip_days"].map(
        lambda s: "on plan" if s <= 0 else f"+{s} d"), textposition="middle right",
    customdata=future[["gate_name"]],
    hovertemplate="%{y} %{customdata[0]}<br>Forecast %{x|%d %b %Y}<extra></extra>"))
fig.add_vline(x=pd.Timestamp(ui.REFERENCE_DATE), line_color="#c2c2c2", line_dash="dot")
fig.add_annotation(x=pd.Timestamp(ui.REFERENCE_DATE), y=1.06, yref="paper", text="today",
                   showarrow=False, font=dict(color="#666666", size=11))
fig.update_yaxes(categoryorder="array", categoryarray=list(gates["gate"])[::-1], title=None)
fig.update_xaxes(gridcolor="#e7e7e7")
fig.update_layout(height=300, margin=dict(l=10, r=40, t=30, b=10), plot_bgcolor="white",
                  legend=dict(orientation="h", y=1.18, x=0), hovermode="closest")
st.subheader("Quality gates: plan vs actual and forecast")
st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})

# ---------------------------------------------------------------- attention
mine = [i for i in ui.attention() if i.programme_id == pid]
st.subheader(f"Needs attention · {len(mine)}")
ui.attention_list(mine, per_kind=2, key=f"prg-{pid}")

# ---------------------------------------------------------------- risks, changes, brief
tab_risks, tab_changes, tab_reports, tab_brief = st.tabs(
    ["Risks", "Change requests", "Weekly reports", "Steering brief"])

with tab_risks:
    risks = data["risks"]
    active = risks[(risks["programme_id"] == pid) & risks["status"].isin(["Open", "Mitigating"])]
    active = active.sort_values("score", ascending=False)
    flagged = ui.record_alerts()
    view = active.assign(
        reviewed=active["last_review_date"].map(ui.days_ago),
        alerts=active["risk_id"].map(lambda r: ", ".join(
            dict.fromkeys(ui.RULE_LABELS[a.rule] for a in flagged.get(r, []))))
    )[["risk_id", "title", "score", "status", "reviewed", "linked_gate", "alerts"]]
    left, right = st.columns([3, 2])
    with left:
        st.caption(f"{len(view)} open and mitigating risks. Click one for the detail.")
        event = st.dataframe(view, hide_index=True, width="stretch", on_select="rerun",
                             selection_mode="single-row", key=f"prg-risks-{pid}",
                             column_config={
                                 "risk_id": "ID", "title": "Risk",
                                 "score": st.column_config.NumberColumn("Score", width="small"),
                                 "status": "Status",
                                 "reviewed": st.column_config.NumberColumn(
                                     "Reviewed", format="%d days ago"),
                                 "linked_gate": "Gate", "alerts": "Alerts"})
    with right, st.container(border=True):
        if event.selection.rows:
            ui.risk_card(view.iloc[event.selection.rows[0]]["risk_id"], key="prg-risk")
        else:
            st.caption("Select a risk to see its detail, alerts and similar past lessons.")

with tab_changes:
    ch = data["changes"][data["changes"]["programme_id"] == pid].copy()
    ch["waiting"] = ch.apply(lambda c: ui.days_ago(c["raised_date"])
                             if c["decision"] == "Pending" else None, axis=1)
    ch = ch.assign(pending=ch["decision"].eq("Pending")) \
        .sort_values(["pending", "raised_date"], ascending=[False, True])
    st.dataframe(ch[["change_id", "title", "requested_by", "decision", "waiting",
                     "schedule_impact_days", "cost_impact_keur", "raised_date"]],
                 hide_index=True, width="stretch", column_config={
                     "change_id": "ID", "title": "Change", "requested_by": "Requested by",
                     "decision": "Decision",
                     "waiting": st.column_config.NumberColumn("Waiting", format="%d days"),
                     "schedule_impact_days": st.column_config.NumberColumn(
                         "Schedule impact", format="%d days"),
                     "cost_impact_keur": st.column_config.NumberColumn(
                         "Cost impact", format="%d kEUR"),
                     "raised_date": st.column_config.DateColumn("Raised", format="DD MMM YYYY")})

with tab_reports:
    st.dataframe(reports.sort_values("week_ending", ascending=False).assign(
        overall=lambda d: d["overall"].map(ui.status_chip),
        schedule=lambda d: d["schedule"].map(ui.status_chip),
        cost=lambda d: d["cost"].map(ui.status_chip))[
        ["week_ending", "overall", "schedule", "cost", "summary"]],
        hide_index=True, width="stretch", column_config={
            "week_ending": st.column_config.DateColumn("Week ending", format="DD MMM YYYY"),
            "overall": "Overall", "schedule": "Schedule", "cost": "Cost", "summary": "Summary"})

with tab_brief:
    st.caption("A one-page brief for the steering committee, written by Claude from facts "
               "computed here and checked sentence by sentence.")
    if st.button("Open the steering brief", icon=":material/description:"):
        st.session_state["brief_target"] = pid
        st.switch_page(ui.PAGES["brief"])
