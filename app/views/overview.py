"""Portfolio overview: what needs attention, the headline numbers, and one row per programme."""
import pandas as pd
import streamlit as st

import ui
from portfolio_pulse.health import portfolio_totals

h = ui.health()
totals = portfolio_totals(h)
items = ui.attention()

st.title("Portfolio overview")
st.caption(f"Northwind Devices · {totals['programmes']} hardware programmes · "
           f"as of {ui.REFERENCE_DATE:%d %B %Y}")
ui.tour_start_box()

c1, c2, c3, c4 = st.columns(4)
c1.metric("Programmes late", f"{totals['programmes_late']} of {totals['programmes']}",
          help="Forecast end date later than the baseline end date.")
c2.metric("Spend vs plan", ui.spend_vs_plan(totals["cost_burn_ratio"]),
          help=f"Actual cost {totals['actual_cost_keur']:,} kEUR against "
               f"{totals['planned_spend_keur']:,.0f} kEUR planned by today "
               f"(cost burn ratio {totals['cost_burn_ratio']:.2f}).")
c3.metric("High risks open", totals["high_risks"], help="Open risks scoring 15 or more.")
c4.metric("Items needing attention", len(items),
          help="Decisions and follow-ups chosen by code from the alerts and change requests.")
if c3.button("See them", key="see-high-risks", icon=":material/arrow_forward:", type="tertiary"):
    st.session_state.update({"risk_only_high": True, "risk_only_alerts": False,
                             "risk_programmes": [], "risk_statuses": ["Open"]})
    st.session_state.pop("risk", None)
    st.switch_page(ui.PAGES["risks"])

kinds = [sum(i.kind == k for i in items) for k in ui.KINDS]
with st.expander("How these numbers are calculated", icon=":material/calculate:"):
    st.markdown(f"""
| Number | Rule | Today |
|---|---|---|
| Programmes late | Programmes whose forecast end date is after the baseline end date | {totals['programmes_late']} of {totals['programmes']} |
| Spend vs plan | Actual cost ÷ budget planned by today, minus 1. *Planned by today* = budget × share of the baseline duration already elapsed | {totals['actual_cost_keur']:,} ÷ {totals['planned_spend_keur']:,.0f} kEUR − 1 = {ui.spend_vs_plan(totals['cost_burn_ratio'])} |
| High risks open | Open risks whose score (probability × impact, each 1 to 5) is 15 or more | {totals['high_risks']} |
| Items needing attention | Statuses to confirm + severe risks near a gate + change requests waiting + programmes with overdue reviews | {' + '.join(map(str, kinds))} = {len(items)} |
""")
    st.caption("Computed in Python by [health.py](https://github.com/samuelbarrezueta/portfolio-pulse/"
               "blob/main/src/portfolio_pulse/health.py) and [attention.py](https://github.com/"
               "samuelbarrezueta/portfolio-pulse/blob/main/src/portfolio_pulse/attention.py), "
               "with tests on hand-made data. No AI touches a number.")

st.subheader("Programmes")
st.caption("Worst first. Click a row to open the programme.")
counts = {}
for a in ui.alerts():
    counts[a.programme_id] = counts.get(a.programme_id, 0) + 1
table = h.reset_index().assign(
    order=lambda d: d["status"].map(ui.STATUS_ORDER),
    Status=lambda d: d["status"].map(ui.status_chip),
    spend=lambda d: d["cost_burn_ratio"].map(ui.spend_vs_plan),
    alerts=lambda d: d["programme_id"].map(counts).fillna(0).astype(int),
    trend=lambda d: d["status_trend"].map(ui.TREND),
    next_gate_text=lambda d: (d["next_gate"] + " · " + d["next_gate_slip_days"].map(
        lambda s: "" if pd.isna(s) else ("on plan" if s == 0 else f"{s:+d} days"))
    ).fillna("All gates passed"),
).sort_values(["order", "end_slip_days"], ascending=[True, False])
view = table[["programme_id", "name", "Status", "end_slip_days", "spend", "high_risks",
              "alerts", "next_gate_text", "trend"]]
event = st.dataframe(
    view, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row",
    key="programme_table",
    column_config={
        "programme_id": None,
        "name": st.column_config.TextColumn("Programme"),
        "end_slip_days": st.column_config.ProgressColumn(
            "Late by", format="%d days", min_value=0,
            max_value=int(table["end_slip_days"].max()),
            help="Forecast end minus baseline end."),
        "spend": st.column_config.TextColumn("Spend vs plan",
                                             help="Actual cost against the budget planned by today."),
        "high_risks": st.column_config.NumberColumn("High risks"),
        "alerts": st.column_config.NumberColumn("Alerts"),
        "next_gate_text": st.column_config.TextColumn("Next gate"),
        "trend": st.column_config.TextColumn("Reported trend",
                                             help="Weekly reported status over the last 4 weeks."),
    })
if event.selection.rows:
    ui.go(view.iloc[event.selection.rows[0]]["programme_id"])

from portfolio_pulse.export import Decision, item_key  # noqa: E402

decided = sum(st.session_state.get("decisions", {}).get(item_key(i), Decision()).decided
              for i in items)
head, go_meeting = st.columns([3, 1], vertical_alignment="bottom")
head.subheader("Needs your attention")
head.caption(f"{decided} of {len(items)} decided in this session." if decided else
             "Chosen by code, most urgent first.")
if go_meeting.button("Run the steering meeting", icon=":material/groups:", width="stretch"):
    st.switch_page(ui.PAGES["meeting"])
ui.attention_list(items, key="overview")
