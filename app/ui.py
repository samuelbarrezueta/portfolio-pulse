"""Shared pieces of the Portfolio Pulse app: cached data, formatting, record cards, live-AI gate.

No metric is computed here: every number comes from the stage modules; this file only
formats it for people.
"""
from __future__ import annotations

import hmac
import json
import os
import re
import threading
from datetime import date
from pathlib import Path
from urllib.parse import urlencode

import pandas as pd
import streamlit as st

from portfolio_pulse.attention import KINDS, AttentionItem, alerts_by_record, attention_items
from portfolio_pulse.citations import ID_PATTERN, extract_ids
from portfolio_pulse.data import REFERENCE_DATE, load_all
from portfolio_pulse.early_warning import early_warnings
from portfolio_pulse.health import portfolio_health
from portfolio_pulse.lessons_rag import LessonIndex, StoredEmbedder, load_lessons

ROOT = Path(__file__).resolve().parents[1]
MAX_LIVE_CALLS = 20      # per visitor session
DAILY_LIVE_CALLS = 60    # for the whole server, about $2.40 a day at most

PAGES = {"overview": "views/overview.py", "programme": "views/programme.py",
         "risks": "views/risks.py", "meeting": "views/meeting.py",
         "lessons": "views/lessons.py", "brief": "views/brief.py"}

# Status always shows an icon and a word, never colour alone.
STATUS_ICON = {"Green": "🟢", "Amber": "🟠", "Red": "🔴"}
STATUS_ORDER = {"Red": 0, "Amber": 1, "Green": 2}
TREND = {"Worsening": "↘ Worsening", "Stable": "→ Stable", "Improving": "↗ Improving"}
RULE_LABELS = {"stale": "Not reviewed", "severe_and_close": "Severe and close to a gate",
               "concentration": "Concentrated exposure", "silent_amber": "Silent amber"}
KIND_ICON = {"confirm_status": ":material/visibility_off:",
             "approve_mitigation": ":material/warning:",
             "decide_change_request": ":material/gavel:",
             "require_risk_reviews": ":material/schedule:"}
# Probability x impact zones of the 5 x 5 matrix; 15+ is the high-risk threshold of S1.
RISK_BANDS = [(15, "High (15+)", "#f4b6b6"), (8, "Medium (8–14)", "#fde3a1"),
              (1, "Low (1–7)", "#c4ebca")]
EXAMPLE_BRIEFS = {"PRG-ATL": "atlas", "PRG-EMB": "ember", "portfolio": "portfolio"}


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


@st.cache_data
def attention() -> list[AttentionItem]:
    return attention_items(data(), alerts())


@st.cache_data
def record_alerts():
    return alerts_by_record(alerts())


@st.cache_resource(show_spinner=False)
def lesson_index() -> LessonIndex:
    """Stored vectors for every known text; the model loads only for a new question."""
    return LessonIndex.build(load_lessons(), StoredEmbedder(), cache_dir=None)


def risk_query(title: str, mitigation: str) -> str:
    """The 'similar lessons' query for a risk; scripts/build_embeddings.py stores its vector."""
    return f"{title}. {mitigation}"


def search_lessons(query: str, k: int = 5):
    if not lesson_index().embedder.loaded_model and query not in lesson_index().embedder._store:
        with st.spinner("Loading the search model for a new question (first time only)…"):
            return lesson_index().search(query, k=k)
    return lesson_index().search(query, k=k)


@st.cache_data
def lessons_by_id() -> dict:
    return {l.lesson_id: l for l in load_lessons()}


def names() -> dict[str, str]:
    return data()["programmes"].set_index("programme_id")["name"].to_dict()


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


# --------------------------------------------------------------------------- formatting

def status_chip(status: str) -> str:
    return f"{STATUS_ICON.get(status, '⚪')} {status}"


def spend_vs_plan(ratio: float) -> str:
    """Cost burn ratio as a plain percentage: 1.06 -> '+6%'."""
    return f"{(ratio - 1) * 100:+.0f}%"


def days_ago(ts) -> int:
    return int((pd.Timestamp(REFERENCE_DATE) - pd.Timestamp(ts)).days)


def fmt_date(ts) -> str:
    return "—" if pd.isna(ts) else pd.Timestamp(ts).strftime("%d %b %Y")


def badge_ids(text: str) -> str:
    """Turn citation brackets such as [R-0104] or [PRG-ATL, PRG-BOR] into badges."""
    def repl(m: re.Match) -> str:
        ids = extract_ids(m.group(1))
        return " ".join(f":blue-badge[{i}]" for i in ids) if ids else m.group(0)
    out = re.sub(r"\[((?:\s*" + ID_PATTERN.pattern + r"\s*,?)+)\]", repl, text)
    return out.replace("]:blue-badge[", "] :blue-badge[")


def demote_headings(markdown: str) -> str:
    """Brief headings start at '#'; inside the page they sit two levels lower."""
    return "\n".join("##" + line if line.startswith("#") else line
                     for line in markdown.splitlines())


# --------------------------------------------------------------------------- navigation

def go(record_id: str) -> None:
    """Open the page where a record lives, with a shareable address."""
    if record_id.startswith("R-"):
        risk = data()["risks"].set_index("risk_id").loc[record_id]
        st.session_state["risk"] = record_id
        st.session_state["programme"] = risk["programme_id"]
        st.switch_page(PAGES["risks"], query_params={"risk": record_id})
    if record_id.startswith("CR-"):
        record_id = data()["changes"].set_index("change_id").loc[record_id, "programme_id"]
    if record_id.startswith("PRG-"):
        st.session_state["programme"] = record_id
        st.switch_page(PAGES["programme"], query_params={"programme": record_id})


def from_url(param: str, state_key: str, valid) -> None:
    """Apply ?param=value from the address once, e.g. when a shared link is opened."""
    value, seen = st.query_params.get(param), f"_url_{param}"
    if value and value in valid and value != st.session_state.get(seen):
        st.session_state[state_key] = value
    st.session_state[seen] = value


def to_url(param: str, value: str) -> None:
    """Keep the address bar pointing at what is on screen, so it can be shared."""
    if st.query_params.get(param) != value:
        st.query_params[param] = value
    st.session_state[f"_url_{param}"] = value


def share_link(label: str) -> None:
    with st.popover("Share", icon=":material/link:"):
        st.caption(f"Link to {label}")
        base = (st.context.url or "").split("?")[0]
        query = urlencode(st.query_params.to_dict())
        st.code(f"{base}?{query}" if query else base, language=None, wrap_lines=True)


def synced_picker(widget, label: str, options: list, state_key: str, default, **kwargs):
    """A picker that remembers its value across pages in st.session_state[state_key]."""
    widget_key = f"_{state_key}_picker"

    def sync() -> None:
        if st.session_state[widget_key] is not None:
            st.session_state[state_key] = st.session_state[widget_key]

    current = st.session_state.get(state_key, default)
    st.session_state[widget_key] = current if current in options else default
    widget(label, options, key=widget_key, on_change=sync, **kwargs)
    st.session_state[state_key] = st.session_state[widget_key] or default
    return st.session_state[state_key]


# --------------------------------------------------------------------------- attention list

def attention_list(items: list[AttentionItem], per_kind: int = 3, key: str = "att",
                   columns: int = 2) -> None:
    kinds = [k for k in KINDS if any(i.kind == k for i in items)]
    if not kinds:
        st.success("Nothing needs attention.")
        return
    cols = st.columns(columns)
    for n, kind in enumerate(kinds):
        group = [i for i in items if i.kind == kind]
        heading, action = KINDS[kind]
        with cols[n % columns].container(border=True):
            st.markdown(f"**{KIND_ICON[kind]} {heading}** · {len(group)}")
            st.caption(action)
            for j, item in enumerate(group):
                if j == per_kind:
                    rest = st.expander(f"{len(group) - per_kind} more")
                target = rest if j >= per_kind else st.container()
                with target:
                    left, right = st.columns([5, 1], vertical_alignment="center")
                    left.markdown(badge_ids(item.headline.replace(
                        item.target, f"[{item.target}]", 1)))
                    if right.button("Open", key=f"{key}-{kind}-{j}", icon=":material/arrow_forward:",
                                    type="tertiary"):
                        go(item.target)


# --------------------------------------------------------------------------- record cards

def risk_card(risk_id: str, show_lessons: bool = True, key: str = "risk") -> None:
    risks = data()["risks"].set_index("risk_id")
    if risk_id not in risks.index:
        st.warning(f"{risk_id} is not in the risk register.")
        return
    r = risks.loc[risk_id]
    st.markdown(f"#### {risk_id} · {r['title']}")
    st.markdown(f":gray-badge[{names()[r['programme_id']]}] :gray-badge[{r['category']}] "
                f":gray-badge[{r['status']}] "
                + (":red-badge[High risk]" if r["score"] >= 15 else ""))
    st.markdown(f"**Score {r['score']}** of 25 (probability {r['probability']} × impact "
                f"{r['impact']}) · last reviewed **{days_ago(r['last_review_date'])} days ago**, "
                f"on {fmt_date(r['last_review_date'])}")
    st.markdown(f"**Mitigation:** {r['mitigation']}")
    st.markdown(f"**Owner:** {r['owner_role']} · **Threatens:** {r['linked_gate']} · "
                f"**Raised:** {fmt_date(r['raised_date'])}")

    st.markdown("**Early warning alerts**")
    found = [x for x in record_alerts().get(risk_id, [])]
    if found:
        for x in found:
            st.markdown(f"- :orange[**{RULE_LABELS[x.rule]}:**] {x.detail}")
    else:
        st.caption("No alerts on this risk.")

    if show_lessons:
        st.markdown("**Similar past lessons**")
        st.caption("Closest lessons by meaning, found by the local search model (no AI cost).")
        for hit in search_lessons(risk_query(r["title"], r["mitigation"]), k=3):
            lesson_expander(hit.lesson, hit.score)


def lesson_expander(lesson, score: float | None = None, expanded: bool = False) -> None:
    sim = f" · similarity {score:.2f}" if score is not None else ""
    with st.expander(f"{lesson.lesson_id} · {lesson.title}{sim}", expanded=expanded):
        st.markdown(lesson.lesson)
        st.caption(f"{names().get(lesson.programme_id, lesson.programme_id)} · "
                   f"{lesson.category} · {lesson.phase} · impact {lesson.impact}")


def change_card(change_id: str) -> None:
    c = data()["changes"].set_index("change_id").loc[change_id]
    st.markdown(f"#### {change_id} · {c['title']}")
    pending = f" for {days_ago(c['raised_date'])} days" if c["decision"] == "Pending" else ""
    st.markdown(f":gray-badge[{names()[c['programme_id']]}] :gray-badge[{c['decision']}{pending}]")
    st.markdown(f"Requested by **{c['requested_by']}** on {fmt_date(c['raised_date'])}. "
                f"Impact: **{c['schedule_impact_days']} days** and **{c['cost_impact_keur']} kEUR**.")


def programme_card(pid: str, key: str) -> None:
    h = health().loc[pid]
    st.markdown(f"#### {h['name']} ({pid})")
    st.markdown(f"{status_chip(h['status'])} · {h['current_gate']} · late by "
                f"**{h['end_slip_days']} days** · spend vs plan **{spend_vs_plan(h['cost_burn_ratio'])}** · "
                f"**{h['high_risks']}** high risks open")
    if st.button(f"Open {h['name']}", key=f"{key}-open-{pid}"):
        go(pid)


def record_card(record_id: str, key: str) -> None:
    if record_id.startswith("R-"):
        risk_card(record_id, show_lessons=False, key=key)
        if st.button("Open in the risk register", key=f"{key}-open-{record_id}"):
            go(record_id)
    elif record_id.startswith("CR-"):
        change_card(record_id)
    elif record_id.startswith("LL-"):
        if record_id in lessons_by_id():
            lesson_expander(lessons_by_id()[record_id], expanded=True)
    elif record_id.startswith("PRG-"):
        programme_card(record_id, key)


def record_label(record_id: str) -> str:
    d = data()
    tables = {"R-": ("risks", "risk_id", "title"), "CR-": ("changes", "change_id", "title"),
              "PRG-": ("programmes", "programme_id", "name")}
    for prefix, (table, id_col, label_col) in tables.items():
        if record_id.startswith(prefix):
            match = d[table][d[table][id_col] == record_id]
            return f"{record_id} · {match.iloc[0][label_col]}" if len(match) else record_id
    lesson = lessons_by_id().get(record_id)
    return f"{record_id} · {lesson.title}" if lesson else record_id


def cited_records(text: str, key: str) -> None:
    """A picker over every record the text cites; picking one shows its card below."""
    ids = list(dict.fromkeys(extract_ids(text)))
    if not ids:
        return
    picked = st.selectbox(f"Check a cited record · {len(ids)} cited", ids, index=None,
                          format_func=record_label, key=f"{key}-cited",
                          placeholder="Pick a record to see it")
    if picked:
        with st.container(border=True):
            record_card(picked, key=key)


# --------------------------------------------------------------------------- live AI gate

def _secret(name: str) -> str | None:
    try:
        value = st.secrets.get(name)
    except Exception:  # no secrets file at all
        value = None
    return value or os.environ.get(name)


class CallBudget:
    """Live Claude calls allowed per day for the whole server, shared by every visitor, so
    reloading the page or opening many sessions cannot run up the bill."""

    def __init__(self, per_day: int, today=date.today):
        self.per_day, self._today = per_day, today
        self._lock = threading.Lock()
        self._day, self._used = today(), 0

    def _roll(self) -> None:
        if self._today() != self._day:
            self._day, self._used = self._today(), 0

    def left(self) -> int:
        with self._lock:
            self._roll()
            return max(self.per_day - self._used, 0)

    def spend(self) -> None:
        with self._lock:
            self._roll()
            self._used += 1


@st.cache_resource
def call_budget() -> CallBudget:
    return CallBudget(DAILY_LIVE_CALLS)


def calls_left() -> int:
    """Calls this visitor can still make: the smaller of the session and daily limits."""
    return min(MAX_LIVE_CALLS - st.session_state.get("live_calls", 0), call_budget().left())


def count_live_call() -> None:
    st.session_state["live_calls"] = st.session_state.get("live_calls", 0) + 1
    call_budget().spend()


def live_ai_ready() -> bool:
    """True when the server has a key, the visitor typed the right password and the
    session has calls left."""
    expected = _secret("APP_PASSWORD")
    if not expected or not _secret("ANTHROPIC_API_KEY"):
        return False
    typed = st.session_state.get("password", "")
    return hmac.compare_digest(typed, expected) and calls_left() > 0


def export_api_key() -> None:
    key = _secret("ANTHROPIC_API_KEY")
    if key and "ANTHROPIC_API_KEY" not in os.environ:
        os.environ["ANTHROPIC_API_KEY"] = key


# --------------------------------------------------------------------------- guided tour

@st.cache_data
def tour_story() -> dict:
    """The tour follows the portfolio's clearest problem, chosen by code: the programme
    whose report contradicts its risks, and its severe risk that has gone longest unreviewed."""
    items = attention()
    silent = next((i for i in items if i.kind == "confirm_status"), None)
    pid = silent.programme_id if silent else health().index[0]
    severe = [i.target for i in items if i.kind == "approve_mitigation" and i.programme_id == pid]
    risks = data()["risks"].set_index("risk_id")
    rid = max(severe, key=lambda r: days_ago(risks.loc[r, "last_review_date"])) if severe else None
    alert = next((a for a in record_alerts().get(rid, []) if a.rule == "severe_and_close"), None)
    return {"programme": pid, "name": names()[pid], "headline": silent.headline if silent else "",
            "risk": rid, "score": int(risks.loc[rid, "score"]) if rid else 0,
            "gate": alert.values["linked_gate"] if alert else "",
            "days_to_gate": alert.values["days_to_gate"] if alert else 0,
            "reviewed": days_ago(risks.loc[rid, "last_review_date"]) if rid else 0,
            "brief": pid if example_brief(pid) else "portfolio"}


def tour_go(step: int) -> None:
    t = tour_story()
    st.session_state["tour"] = step
    if step == 1:
        st.session_state["programme"] = t["programme"]
        st.switch_page(PAGES["programme"], query_params={"programme": t["programme"]})
    if step == 2:
        st.session_state["risk"] = t["risk"]
        st.switch_page(PAGES["risks"], query_params={"risk": t["risk"]})
    if step == 3:
        st.session_state["brief_target"] = t["brief"]
        st.switch_page(PAGES["brief"])


def tour_start_box() -> None:
    if st.session_state.get("tour_hidden"):
        return
    t = tour_story()
    with st.container(border=True):
        left, right = st.columns([4, 1], vertical_alignment="center")
        left.markdown(f"**New here? Take the 60-second tour.** Follow one problem from the "
                      f"dashboard to the steering committee: {t['name']}'s status, the risk "
                      f"nobody reviewed, and the brief that flags both.")
        if right.button("Start the tour", type="primary", icon=":material/play_arrow:",
                        width="stretch"):
            tour_go(1)
        if right.button("Hide", type="tertiary", width="stretch"):
            st.session_state["tour_hidden"] = True
            st.rerun()


def tour_callout(step: int) -> None:
    """The tour's note for this page, shown only while the tour is on this step."""
    if st.session_state.get("tour") != step:
        return
    t = tour_story()
    text = {
        1: f"**Step 1 of 3 · The report and the data disagree.** {t['headline']}. Compare the "
           f"official status, the weekly reports and the high risks below. Code spotted this; "
           f"no AI was involved.",
        2: f"**Step 2 of 3 · A severe risk nobody is watching.** {t['risk']} scores "
           f"{t['score']}, threatens {t['gate']} in {t['days_to_gate']} days and was last "
           f"reviewed {t['reviewed']} days ago. Both alerts come from simple, tested rules.",
        3: f"**Step 3 of 3 · The brief for the committee.** Claude wrote it from facts computed "
           f"in Python, and code checked every sentence, number and date. Find {t['risk']} in "
           f"it, then pick any cited record on the right to check it yourself.",
    }[step]
    with st.container(border=True):
        st.markdown(f":material/explore: {text}")
        a, b, _ = st.columns([1, 1, 3])
        if step < 3 and a.button("Next step", type="primary", icon=":material/arrow_forward:",
                                 key=f"tour-next-{step}", width="stretch"):
            tour_go(step + 1)
        if (b if step < 3 else a).button("End tour" if step < 3 else "Finish tour",
                                         key=f"tour-end-{step}", width="stretch"):
            st.session_state.pop("tour", None)
            st.session_state["tour_hidden"] = True
            if step == 3:
                st.switch_page(PAGES["overview"])
            st.rerun()
