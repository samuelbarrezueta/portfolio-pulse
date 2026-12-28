"""Portfolio Pulse web app (S5): dashboard, alerts, lessons chat and steering brief.

Run locally:
    streamlit run app/streamlit_app.py

Visitors see the deterministic analytics, local lesson search and pre-generated AI examples
for free. Live Claude calls need ANTHROPIC_API_KEY on the server AND the APP_PASSWORD
entered in the sidebar; each session is capped at MAX_LIVE_CALLS calls.
"""
from __future__ import annotations

import hmac
import json
import os
import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))  # works without `pip install -e .`, e.g. on Streamlit Cloud

from portfolio_pulse.brief import (  # noqa: E402
    portfolio_brief,
    portfolio_context,
    programme_brief,
    programme_context,
)
from portfolio_pulse.data import REFERENCE_DATE, load_all  # noqa: E402
from portfolio_pulse.early_warning import (  # noqa: E402
    alerts_by_programme,
    alerts_table,
    early_warnings,
)
from portfolio_pulse.health import portfolio_health, portfolio_totals  # noqa: E402
from portfolio_pulse.lessons_rag import (  # noqa: E402
    LessonIndex,
    SentenceTransformerEmbedder,
    answer_question,
    load_lessons,
)

MAX_LIVE_CALLS = 20
RAG = {"Green": "#0aac23", "Amber": "#fbb315", "Red": "#dc3c3d"}
EXAMPLE_BRIEFS = {"PRG-ATL": "atlas", "PRG-EMB": "ember", "portfolio": "portfolio"}
LABEL_POSITION = {"PRG-DEL": "bottom center", "PRG-BOR": "bottom center"}  # avoid overlaps
RULE_LABELS = {"stale": "Stale", "severe_and_close": "Severe and close",
               "concentration": "Concentration", "silent_amber": "Silent amber"}

st.set_page_config(page_title="Portfolio Pulse", page_icon="📈", layout="wide")


# --------------------------------------------------------------------------- data

@st.cache_data
def data() -> dict[str, pd.DataFrame]:
    return load_all()


@st.cache_data
def health() -> pd.DataFrame:
    return portfolio_health(data())


@st.cache_data
def alerts():
    return early_warnings(data())


@st.cache_resource(show_spinner="Loading the lesson search model…")
def lesson_index() -> LessonIndex:
    return LessonIndex.build(load_lessons(), SentenceTransformerEmbedder())


@st.cache_data
def example_answers() -> dict[str, dict]:
    path = ROOT / "eval" / "results.json"
    if not path.exists():
        return {}
    answers = json.loads(path.read_text()).get("answers", {}).get("answers", [])
    return {a["question"]: a for a in answers}


def example_brief(target: str) -> str | None:
    name = EXAMPLE_BRIEFS.get(target)
    path = ROOT / "docs" / "examples" / f"steering_brief_{name}.md"
    return path.read_text(encoding="utf-8") if name and path.exists() else None


def demote_headings(markdown: str) -> str:
    """Brief headings start at '#'; inside the page they sit two levels lower."""
    return "\n".join("##" + line if line.startswith("#") else line
                     for line in markdown.splitlines())


# --------------------------------------------------------------------------- live AI gate

def _secret(name: str) -> str | None:
    try:
        value = st.secrets.get(name)
    except Exception:  # no secrets file at all
        value = None
    return value or os.environ.get(name)


def live_ai_ready() -> bool:
    """True when the server has a key, the visitor typed the right password and the
    session has calls left."""
    expected = _secret("APP_PASSWORD")
    if not expected or not _secret("ANTHROPIC_API_KEY"):
        return False
    typed = st.session_state.get("password", "")
    return hmac.compare_digest(typed, expected) and calls_left() > 0


def calls_left() -> int:
    return MAX_LIVE_CALLS - st.session_state.get("live_calls", 0)


def count_live_call() -> None:
    st.session_state["live_calls"] = st.session_state.get("live_calls", 0) + 1


if _secret("ANTHROPIC_API_KEY") and "ANTHROPIC_API_KEY" not in os.environ:
    os.environ["ANTHROPIC_API_KEY"] = _secret("ANTHROPIC_API_KEY")


# --------------------------------------------------------------------------- sidebar

with st.sidebar:
    st.title("📈 Portfolio Pulse")
    st.caption("Portfolio governance for hardware product development.")
    st.info("**All data is synthetic.** Northwind Devices, its programmes, people and "
            f"numbers are invented. Reference date: {REFERENCE_DATE:%d %b %Y}.")
    st.markdown("**Numbers by code. Words by AI. Every claim traced to a record.**")
    st.divider()
    st.subheader("Live AI")
    st.text_input("Password", type="password", key="password",
                  help="Without it you see pre-generated examples. Ask the author for access.")
    if live_ai_ready():
        st.success(f"Live Claude answers on · {calls_left()} calls left this session")
    elif st.session_state.get("password"):
        st.warning("Wrong password, or no calls left. Showing examples.")
    else:
        st.caption("Showing pre-generated AI examples.")
    st.divider()
    st.markdown("[Source code on GitHub](https://github.com/samuelbarrezueta/portfolio-pulse)")


tab_portfolio, tab_alerts, tab_lessons, tab_brief = st.tabs(
    ["Portfolio", "Early warning", "Ask the lessons", "Steering brief"])


# --------------------------------------------------------------------------- portfolio

with tab_portfolio:
    h, totals = health(), portfolio_totals(health())
    st.header("Portfolio health")
    st.caption("Calculated in Python from the programme, gate, risk and status data.")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Programmes late", f"{totals['programmes_late']} of {totals['programmes']}",
              help="Forecast end later than the baseline end.")
    c2.metric("Cost burn ratio", f"{totals['cost_burn_ratio']:.2f}",
              help="Actual cost / time-phased budget. Above 1.00 = spending faster than plan.")
    c3.metric("Risk exposure", f"{totals['risk_exposure']}",
              help="Sum of probability × impact over open and mitigating risks.")
    c4.metric("High risks open", f"{totals['high_risks']}", help="Open risks scoring 15 or more.")

    chart = h.reset_index().assign(
        label=lambda d: d["name"] + " · " + d["status"])
    fig = px.scatter(chart, x="end_slip_days", y="cost_burn_ratio", size="risk_exposure",
                     color="status", color_discrete_map=RAG, text="label", size_max=60,
                     category_orders={"status": list(RAG)},
                     custom_data=["name", "programme_id", "end_slip_days", "cost_burn_ratio",
                                  "risk_exposure", "high_risks", "status"],
                     labels={"end_slip_days": "Schedule slip at programme end (days)",
                             "cost_burn_ratio": "Cost burn ratio", "status": "Status"})
    fig.add_hline(y=1.0, line_color="#c2c2c2", annotation_text="on budget pace",
                  annotation_position="bottom right")
    fig.update_traces(marker=dict(line=dict(width=2, color="white")), hovertemplate=(
        "<b>%{customdata[0]}</b> (%{customdata[1]}) · %{customdata[6]}<br>"
        "End slip: %{customdata[2]} days<br>Cost burn ratio: %{customdata[3]:.2f}<br>"
        "Risk exposure: %{customdata[4]} · high risks open: %{customdata[5]}<extra></extra>"))
    for trace in fig.data:  # one trace per status; position each label on its own
        ids = chart[chart["status"] == trace.name]["programme_id"]
        trace.textposition = [LABEL_POSITION.get(i, "top center") for i in ids]
    fig.update_yaxes(range=[chart["cost_burn_ratio"].min() - 0.04,
                            chart["cost_burn_ratio"].max() + 0.04])
    fig.update_layout(height=480, margin=dict(l=10, r=10, t=30, b=10),
                      legend=dict(orientation="h", y=1.08))
    st.plotly_chart(fig, width="stretch")
    st.caption("Bubble area = risk exposure. Colour = official RAG status, also written "
               "in each label.")

    table = h.reset_index()[["programme_id", "name", "status", "current_gate",
                             "end_slip_days", "next_gate", "next_gate_slip_days",
                             "cost_burn_ratio", "risk_exposure", "high_risks",
                             "status_from", "status_to", "status_trend"]]
    st.dataframe(table, hide_index=True, width="stretch",
                 column_config={"cost_burn_ratio": st.column_config.NumberColumn(format="%.2f")})


# --------------------------------------------------------------------------- alerts

with tab_alerts:
    st.header("Risk early warning")
    st.caption("Four deterministic rules. Each alert names the rule and the records behind it.")
    all_alerts = alerts()
    counts = alerts_by_programme(all_alerts, list(data()["programmes"]["programme_id"]))
    counts = counts.rename(columns=RULE_LABELS | {"total": "Total"})
    counts.insert(0, "Programme", data()["programmes"].set_index("programme_id")["name"])
    st.dataframe(counts, width="stretch")

    programmes = ["All"] + list(counts.index)
    pick = st.segmented_control("Programme", programmes, default="All", key="alert_filter")
    table = alerts_table(all_alerts)
    if pick and pick != "All":
        table = table[table["programme_id"] == pick]
    table = table.assign(rule=table["rule"].map(RULE_LABELS))
    st.dataframe(table, hide_index=True, width="stretch")
    with st.expander("How the rules work"):
        st.markdown(
            "- **Stale:** an open or mitigating risk not reviewed for more than 30 days.\n"
            "- **Severe and close:** an open or mitigating risk scoring 15+ that threatens "
            "the next open gate.\n"
            "- **Concentration:** one category holds more than 40% of a programme's exposure.\n"
            "- **Silent amber:** the latest weekly report is Green while high risks are open.")


# --------------------------------------------------------------------------- lessons

with tab_lessons:
    st.header("Ask the lessons learned")
    st.caption("A local model finds the five closest lessons; Claude answers only from them "
               "and cites each one. Code checks every cited ID.")
    examples = example_answers()
    mode = st.radio("Question", ["Example questions", "Your own question"],
                    horizontal=True, label_visibility="collapsed")
    if mode == "Example questions" and examples:
        question = st.selectbox("Pick a question", list(examples))
    else:
        question = st.text_input("Your question",
                                 placeholder="How early should we book certification labs?")

    if question:
        hits = lesson_index().search(question, k=5)
        stored = examples.get(question)
        answer_text, cited, grounded, source = None, [], None, None
        if live_ai_ready() and st.button("Ask Claude", type="primary"):
            with st.spinner("Claude is reading the lessons…"):
                result = answer_question(question, lesson_index())
            count_live_call()
            answer_text, cited, grounded = result.text, result.citations.cited, result.grounded
            source = "Live answer from Claude Opus 5.6"
        elif stored:
            answer_text, cited = stored["text"], stored["citations"]["cited"]
            grounded, source = stored["grounded"], "Pre-generated answer from Claude Opus 5.6"

        if answer_text:
            st.markdown(f"**{source}**")
            st.markdown(answer_text)
            if grounded:
                st.success(f"Citations checked: {', '.join(cited) or 'none needed'}")
            else:
                st.error("Citation check failed")
        elif not live_ai_ready():
            st.info("An AI answer for your own question needs the password in the sidebar. "
                    "The lessons the search found are below.")

        st.subheader("Lessons found")
        for hit in hits:
            l = hit.lesson
            with st.expander(f"{l.lesson_id} · {l.title}  (similarity {hit.score:.2f})",
                             expanded=l.lesson_id in cited):
                st.markdown(f"{l.lesson}\n\n*{l.programme_id} · {l.category} · {l.phase} · "
                            f"impact {l.impact}*")


# --------------------------------------------------------------------------- brief

with tab_brief:
    st.header("Steering committee brief")
    st.caption("Code builds the fact sheet and picks the decisions; Claude writes the brief; "
               "code checks every sentence, ID, number and date before showing it.")
    names = data()["programmes"].set_index("programme_id")["name"].to_dict()
    options = ["portfolio"] + list(names)
    target = st.selectbox("Brief for", options,
                          format_func=lambda t: "Whole portfolio" if t == "portfolio"
                          else f"{names[t]} ({t})")

    shown = False
    if live_ai_ready() and st.button("Generate with Claude", type="primary"):
        with st.spinner("Claude is writing; code is checking…"):
            b = (portfolio_brief(data(), lesson_index()) if target == "portfolio"
                 else programme_brief(data(), target, lesson_index()))
        count_live_call()
        (st.success if b.accepted else st.error)(
            f"{'Accepted' if b.accepted else 'Rejected'} after {b.attempts} draft(s)")
        st.markdown(demote_headings(b.markdown()))
        shown = True
    if not shown:
        stored = example_brief(target)
        if stored:
            st.caption("Pre-generated brief, accepted by the checker.")
            st.markdown(demote_headings(stored))
        elif live_ai_ready():
            st.info("Press **Generate with Claude** to write this brief.")
        else:
            st.info("Pre-generated briefs exist for the portfolio, Atlas and Ember. Other "
                    "programmes need the password in the sidebar.")

    with st.expander("Fact sheet given to Claude (computed in Python)"):
        ctx = (portfolio_context(data(), lesson_index()) if target == "portfolio"
               else programme_context(data(), target, lesson_index()))
        st.json(ctx, expanded=False)
