"""S4 steering brief: Claude writes it, code supplies every fact and checks every sentence.

1. Code builds a structured context ("fact sheet") from S1 metrics, S2 alerts, S3 lessons
   and the change register. Every number in it is already computed and rounded, and the
   "decisions needed" are chosen by code: pending change requests, severe risks that
   threaten the next gate, a status that contradicts the data, and stale risks.
2. Claude writes the brief from the fact sheet only: status, top risks, decisions needed,
   relevant lessons. Every sentence must cite a record ID.
3. `check_brief` rejects a draft with a missing section, an uncited sentence, a cited ID
   that is unknown or not in the fact sheet, or a number or date not in the fact sheet.
   Claude gets one retry with the list of problems; a second failure rejects the brief.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any

import pandas as pd

from portfolio_pulse.citations import ID_PATTERN, check_citations, known_record_ids
from portfolio_pulse.data import REFERENCE_DATE
from portfolio_pulse.early_warning import early_warnings
from portfolio_pulse.health import ACTIVE_RISK_STATUSES, portfolio_health, portfolio_totals

MODEL = "claude-opus-5-6"
SECTIONS = ("Status", "Top risks", "Decisions needed", "Relevant lessons")
TOP_RISKS = 5
MAX_LESSONS = 4
OLD_CHANGE_DAYS = 90

SYSTEM_PROMPT = """You write one-page steering committee briefs for a hardware PMO. You get a \
fact sheet in JSON and write the brief from it alone.

Format: Markdown with exactly these four headings, in this order, and nothing before the \
first heading:
## Status
## Top risks
## Decisions needed
## Relevant lessons

Rules:
- Every sentence and every bullet must cite at least one record ID from the fact sheet in \
square brackets, placed before the full stop, for example: "QG3 is 44 days late [PRG-ATL]." \
Cite only IDs that appear in the fact sheet.
- Copy numbers and dates exactly as the fact sheet gives them, written as digits. Never \
calculate, add up, round or estimate a number, and never write a number that is not in \
the fact sheet.
- "Decisions needed" covers exactly the decisions listed in the fact sheet, most urgent \
first, one bullet each, phrased as a question or request to the committee.
- "Relevant lessons" explains in one sentence each how a lesson applies; skip lessons that \
do not apply.
- Plain, direct English for senior managers. Use "-" for bullets, no numbered lists, no \
tables, at most about 350 words."""


# --------------------------------------------------------------------------- context

def _risk_rows(risks: pd.DataFrame, today: date) -> pd.DataFrame:
    active = risks[risks["status"].isin(ACTIVE_RISK_STATUSES)].copy()
    active["days_since_review"] = (pd.Timestamp(today) - active["last_review_date"]).dt.days
    return active.sort_values(["score", "days_since_review"], ascending=[False, False])


def _risk_entry(r: pd.Series) -> dict:
    return {"risk_id": r["risk_id"], "title": r["title"], "category": r["category"],
            "score": int(r["score"]), "status": r["status"], "linked_gate": r["linked_gate"],
            "days_since_review": int(r["days_since_review"])}


def _alert_entry(a) -> dict:
    return {"rule": a.rule, "record_ids": list(a.record_ids), "detail": a.detail}


def _decisions(pid: str, alerts: list, changes: pd.DataFrame, today: date) -> list[dict]:
    """Decisions the committee must take, chosen by code from the data, most urgent first."""
    out = []
    for a in (x for x in alerts if x.rule == "silent_amber"):
        out.append({"kind": "confirm_status", "record_ids": [pid, *a.record_ids],
                    "facts": f"Latest weekly report on {a.values['week_ending']} was "
                             f"{a.values['overall']} while {a.values['high_risks']} high risks are open"})
    for a in (x for x in alerts if x.rule == "severe_and_close"):
        v = a.values
        out.append({"kind": "approve_mitigation", "record_ids": list(a.record_ids),
                    "facts": f"Risk scores {v['score']} and threatens {v['linked_gate']}, the next "
                             f"gate, forecast for {v['gate_forecast_date']}, in {v['days_to_gate']} days"})
    pending = changes[(changes["programme_id"] == pid) & (changes["decision"] == "Pending")]
    pending = pending.assign(days_pending=(pd.Timestamp(today) - pending["raised_date"]).dt.days)
    for _, c in pending.sort_values("days_pending", ascending=False).iterrows():
        out.append({"kind": "decide_change_request", "record_ids": [c["change_id"]],
                    "facts": f"'{c['title']}' requested by {c['requested_by']}, pending for "
                             f"{int(c['days_pending'])} days; impact {int(c['schedule_impact_days'])} "
                             f"days and {int(c['cost_impact_keur'])} kEUR"})
    stale = [a for a in alerts if a.rule == "stale"]
    if stale:
        ids = [i for a in stale for i in a.record_ids]
        oldest = max(a.values["days_since_review"] for a in stale)
        out.append({"kind": "require_risk_reviews", "record_ids": ids,
                    "facts": f"{len(ids)} active risks not reviewed for more than 30 days; "
                             f"the oldest review is {oldest} days old"})
    return out


def _lessons(index, queries: list[str]) -> list[dict]:
    """The best matching lesson for each query, without duplicates, at most MAX_LESSONS."""
    if index is None:
        return []
    seen, out = set(), []
    for q in queries:
        for hit in index.search(q, k=1):
            lesson = hit.lesson
            if lesson.lesson_id not in seen and len(out) < MAX_LESSONS:
                seen.add(lesson.lesson_id)
                out.append({"lesson_id": lesson.lesson_id, "programme_id": lesson.programme_id,
                            "title": lesson.title, "lesson": lesson.lesson})
    return out


def programme_context(data: dict[str, pd.DataFrame], programme_id: str, index=None,
                      today: date = REFERENCE_DATE) -> dict:
    """The fact sheet for one programme: every number already computed and rounded."""
    health = portfolio_health(data, today).loc[programme_id]
    prg = data["programmes"].set_index("programme_id").loc[programme_id]
    gates = data["gates"]
    alerts = [a for a in early_warnings(data, today) if a.programme_id == programme_id]
    risks = _risk_rows(data["risks"][data["risks"]["programme_id"] == programme_id], today)
    top = risks.head(TOP_RISKS)

    next_gate = health["next_gate"]
    gate_info = {}
    if isinstance(next_gate, str):
        g = gates[(gates["programme_id"] == programme_id) & (gates["gate"] == next_gate)].iloc[0]
        gate_info = {"next_gate": next_gate, "next_gate_name": g["gate_name"],
                     "next_gate_forecast_date": g["forecast_date"].date().isoformat(),
                     "next_gate_slip_days": int(health["next_gate_slip_days"]),
                     "days_to_next_gate": int((g["forecast_date"] - pd.Timestamp(today)).days)}

    decisions = _decisions(programme_id, alerts, data["changes"], today)
    return {
        "brief_for": "programme",
        "as_of": today.isoformat(),
        "programme": {
            "programme_id": programme_id, "name": prg["name"], "product": prg["product"],
            "official_status": prg["status"], "current_gate": prg["current_gate"],
            "planned_end": prg["planned_end"].date().isoformat(),
            "forecast_end": prg["forecast_end"].date().isoformat(),
            "end_slip_days": int(health["end_slip_days"]), **gate_info,
        },
        "cost": {"budget_keur": int(prg["budget_keur"]),
                 "actual_cost_keur": int(prg["actual_cost_keur"]),
                 "baseline_elapsed_pct": round(float(health["elapsed_fraction"]) * 100),
                 "cost_burn_ratio": f"{health['cost_burn_ratio']:.2f}"},
        "risk": {"risk_exposure": int(health["risk_exposure"]),
                 "high_risks_open": int(health["high_risks"]),
                 "active_risks": int(len(risks)),
                 "status_last_4_weeks": f"{health['status_from']} to {health['status_to']}",
                 "status_trend": health["status_trend"],
                 "top_risks": [_risk_entry(r) for _, r in top.iterrows()]},
        "alerts": [_alert_entry(a) for a in alerts],
        "decisions_needed": decisions,
        "relevant_lessons": _lessons(index, [r["title"] for _, r in top.head(3).iterrows()]
                                     + [a.detail for a in alerts if a.rule == "silent_amber"]),
    }


def portfolio_context(data: dict[str, pd.DataFrame], index=None,
                      today: date = REFERENCE_DATE) -> dict:
    """The fact sheet for the whole portfolio."""
    health = portfolio_health(data, today)
    totals = portfolio_totals(health)
    alerts = early_warnings(data, today)
    counts = pd.Series([a.programme_id for a in alerts]).value_counts()
    rows = [{"programme_id": pid, "name": r["name"], "official_status": r["status"],
             "current_gate": r["current_gate"], "end_slip_days": int(r["end_slip_days"]),
             "cost_burn_ratio": f"{r['cost_burn_ratio']:.2f}",
             "risk_exposure": int(r["risk_exposure"]), "high_risks_open": int(r["high_risks"]),
             "alerts": int(counts.get(pid, 0)),
             "status_last_4_weeks": f"{r['status_from']} to {r['status_to']}"}
            for pid, r in health.iterrows()]

    decisions = []
    for a in (x for x in alerts if x.rule == "silent_amber"):
        decisions.append({"kind": "confirm_status", "record_ids": [a.programme_id, *a.record_ids],
                          "facts": f"{a.programme_id} reported {a.values['overall']} on "
                                   f"{a.values['week_ending']} while {a.values['high_risks']} high risks are open"})
    severe = sorted((a for a in alerts if a.rule == "severe_and_close"),
                    key=lambda a: (-a.values["score"], a.values["days_to_gate"]))
    for a in severe[:TOP_RISKS]:
        v = a.values
        decisions.append({"kind": "approve_mitigation", "record_ids": [a.programme_id, *a.record_ids],
                          "facts": f"Risk scores {v['score']} and threatens {v['linked_gate']} of "
                                   f"{a.programme_id} in {v['days_to_gate']} days"})
    ch = data["changes"]
    old = ch[(ch["decision"] == "Pending")
             & ((pd.Timestamp(today) - ch["raised_date"]).dt.days > OLD_CHANGE_DAYS)]
    if len(old):
        oldest = int((pd.Timestamp(today) - old["raised_date"]).dt.days.max())
        decisions.append({"kind": "clear_change_backlog",
                          "record_ids": sorted(old["programme_id"].unique()) + list(old["change_id"]),
                          "facts": f"{len(old)} change requests pending for more than "
                                   f"{OLD_CHANGE_DAYS} days; the oldest for {oldest} days"})

    return {
        "brief_for": "portfolio",
        "as_of": today.isoformat(),
        "totals": {"programmes": totals["programmes"], "budget_keur": totals["budget_keur"],
                   "actual_cost_keur": totals["actual_cost_keur"],
                   "time_phased_budget_keur": round(totals["planned_spend_keur"]),
                   "cost_burn_ratio": f"{totals['cost_burn_ratio']:.2f}",
                   "programmes_late": totals["programmes_late"],
                   "max_end_slip_days": totals["max_end_slip_days"],
                   "risk_exposure": totals["risk_exposure"],
                   "high_risks_open": totals["high_risks"], "alerts": len(alerts),
                   "status_green": totals["status_green"], "status_amber": totals["status_amber"],
                   "status_red": totals["status_red"]},
        "programmes": rows,
        "decisions_needed": decisions,
        "relevant_lessons": _lessons(index, [a.detail for a in severe[:3]]
                                     + ["risk register not reviewed", "status reported green "
                                        "while problems grow"]),
    }


# --------------------------------------------------------------------------- checks

GATE_PATTERN = re.compile(r"\bQG\d\b")
DATE_PATTERN = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
NUMBER_PATTERN = re.compile(r"(?<![\w.])\d{1,3}(?:,\d{3})+(?:\.\d+)?(?![\w])|(?<![\w.])\d+(?:\.\d+)?")
LIST_MARKER = re.compile(r"^\s*(?:[-*]|\d+\.)\s+", re.MULTILINE)


def _strip_codes(text: str) -> str:
    """Remove record IDs, gate codes and dates, which are checked separately."""
    return DATE_PATTERN.sub(" ", GATE_PATTERN.sub(" ", ID_PATTERN.sub(" ", text)))


def numbers_in(text: str) -> set[float]:
    """Numeric values written in `text`, ignoring IDs, gate codes, dates and list markers."""
    body = _strip_codes(LIST_MARKER.sub(" ", text))
    return {round(float(n.replace(",", "")), 4) for n in NUMBER_PATTERN.findall(body)}


def sentences(text: str) -> list[str]:
    """Sentences and bullets of the brief body; headings excluded. A fragment holding only
    citations (e.g. "[R-0001].") is joined to the sentence before it."""
    out: list[str] = []
    for line in text.splitlines():
        line = LIST_MARKER.sub("", line).strip()
        if not line or line.startswith("#"):
            continue
        for part in re.split(r"(?<=[.!?])\s+(?=[A-Z\"“(])", line):
            if out and not re.sub(r"[\[\]\s.,;:]", "", ID_PATTERN.sub("", part)):
                out[-1] += " " + part
            elif part.strip():
                out.append(part.strip())
    return out


@dataclass
class BriefCheck:
    missing_sections: list[str] = field(default_factory=list)
    uncited_sentences: list[str] = field(default_factory=list)
    unknown_ids: list[str] = field(default_factory=list)
    ids_not_in_context: list[str] = field(default_factory=list)
    numbers_not_in_context: list[str] = field(default_factory=list)
    dates_not_in_context: list[str] = field(default_factory=list)
    cited_ids: list[str] = field(default_factory=list)

    @property
    def valid(self) -> bool:
        return not (self.missing_sections or self.uncited_sentences or self.unknown_ids
                    or self.ids_not_in_context or self.numbers_not_in_context
                    or self.dates_not_in_context)

    def problems(self) -> list[str]:
        out = [f"Missing section: ## {s}" for s in self.missing_sections]
        out += [f"Sentence without a citation: \"{s}\"" for s in self.uncited_sentences]
        out += [f"Unknown record ID: {i}" for i in self.unknown_ids]
        out += [f"Record ID not in the fact sheet: {i}" for i in self.ids_not_in_context]
        out += [f"Number not in the fact sheet: {n}" for n in self.numbers_not_in_context]
        out += [f"Date not in the fact sheet: {d}" for d in self.dates_not_in_context]
        return out


def _fmt(n: float) -> str:
    return str(int(n)) if n == int(n) else str(n)


def check_brief(text: str, context: dict, known_ids: set[str]) -> BriefCheck:
    """Validate a drafted brief against its fact sheet."""
    facts = json.dumps(context, ensure_ascii=False)
    context_ids = set(ID_PATTERN.findall(facts))
    check = BriefCheck()

    headings = [m.group(1).strip() for m in re.finditer(r"^##\s+(.+)$", text, re.MULTILINE)]
    check.missing_sections = [s for s in SECTIONS if s not in headings]

    cites = check_citations(text, known_ids, context_ids)
    check.cited_ids = list(cites.cited)
    check.unknown_ids = list(cites.unknown)
    check.ids_not_in_context = list(cites.outside_context)
    check.uncited_sentences = [s for s in sentences(text) if not ID_PATTERN.search(s)]

    allowed_numbers = numbers_in(facts)
    check.numbers_not_in_context = sorted(
        (_fmt(n) for n in numbers_in(text) - allowed_numbers), key=float)
    allowed_dates = set(DATE_PATTERN.findall(facts))
    check.dates_not_in_context = sorted(set(DATE_PATTERN.findall(text)) - allowed_dates)
    return check


# --------------------------------------------------------------------------- generation

@dataclass
class Brief:
    title: str
    context: dict
    text: str                      # the accepted draft, or the last draft if rejected
    check: BriefCheck
    attempts: int
    accepted: bool
    usage: dict[str, int] = field(default_factory=dict)

    def markdown(self) -> str:
        """The brief with a header and a footer that states what was checked."""
        if not self.accepted:
            problems = "\n".join(f"- {p}" for p in self.check.problems())
            return (f"# {self.title}\n\nThe brief was rejected after {self.attempts} drafts "
                    f"because the checker found these problems:\n\n{problems}\n")
        n_numbers = len(numbers_in(self.text))
        return (f"# {self.title}\n\n*As of {self.context['as_of']}. Synthetic data "
                f"(Northwind Devices).*\n\n{self.text.strip()}\n\n---\n*Written by Claude "
                f"({MODEL}) from a fact sheet computed in Python. Checked by code: every "
                f"sentence cites a record, all {len(self.check.cited_ids)} cited IDs exist "
                f"and are in the fact sheet, and all {n_numbers} distinct numbers come from "
                f"it. Accepted on draft {self.attempts}.*\n")


def _text_of(response) -> str:
    if response.stop_reason == "refusal":
        return ""
    return "".join(b.text for b in response.content if b.type == "text").strip()


def _add_usage(total: dict, response) -> None:
    for key in ("input_tokens", "output_tokens"):
        total[key] = total.get(key, 0) + int(getattr(response.usage, key, 0) or 0)


def write_brief(context: dict, known_ids: set[str], title: str, client: Any = None,
                model: str = MODEL, max_attempts: int = 2) -> Brief:
    """Ask Claude for a brief; check it; on failure send the problems back once."""
    if client is None:
        import anthropic

        client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
    messages: list[dict] = [{"role": "user", "content":
                             "Fact sheet:\n" + json.dumps(context, indent=2, ensure_ascii=False)
                             + "\n\nWrite the steering brief."}]
    usage: dict[str, int] = {}
    text, check = "", BriefCheck(missing_sections=list(SECTIONS))
    for attempt in range(1, max_attempts + 1):
        response = client.beta.messages.create(
            model=model, max_tokens=16000, system=SYSTEM_PROMPT,
            output_config={"effort": "medium"},
            betas=["server-side-fallback-2026-07-01"], fallbacks="default",
            messages=messages)
        _add_usage(usage, response)
        text = _text_of(response)
        check = check_brief(text, context, known_ids)
        if check.valid and text:
            return Brief(title, context, text, check, attempt, True, usage)
        problems = "\n".join(f"- {p}" for p in check.problems()) or "- The draft was empty."
        messages += [{"role": "assistant", "content": response.content},
                     {"role": "user", "content": "The checker rejected this draft:\n"
                      f"{problems}\n\nRewrite the complete brief and fix every problem. "
                      "Use only numbers, dates and IDs that appear in the fact sheet."}]
    return Brief(title, context, text, check, max_attempts, False, usage)


def programme_brief(data: dict[str, pd.DataFrame], programme_id: str, index=None,
                    client: Any = None, today: date = REFERENCE_DATE) -> Brief:
    ctx = programme_context(data, programme_id, index, today)
    name = ctx["programme"]["name"]
    return write_brief(ctx, known_record_ids(data),
                       f"Steering brief: {name} ({programme_id})", client)


def portfolio_brief(data: dict[str, pd.DataFrame], index=None, client: Any = None,
                    today: date = REFERENCE_DATE) -> Brief:
    ctx = portfolio_context(data, index, today)
    return write_brief(ctx, known_record_ids(data), "Steering brief: portfolio", client)
