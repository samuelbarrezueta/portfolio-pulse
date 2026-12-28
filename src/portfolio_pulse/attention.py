"""What needs the PMO's attention this week, chosen by code from S2 alerts and the change register.

The same four kinds of decision as the S4 brief, for the whole portfolio, most urgent first
within each kind. Every item names the records behind it, so the app can link to them.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import pandas as pd

from portfolio_pulse.data import REFERENCE_DATE
from portfolio_pulse.early_warning import Alert, early_warnings

# Kind -> (heading, action asked of the reader). Order = priority.
KINDS = {
    "confirm_status": ("Status to confirm", "Confirm the real status"),
    "approve_mitigation": ("Severe risks near a gate", "Approve a mitigation"),
    "decide_change_request": ("Change requests waiting", "Decide the change request"),
    "require_risk_reviews": ("Overdue risk reviews", "Ask the owners to review"),
}


@dataclass(frozen=True)
class AttentionItem:
    kind: str
    programme_id: str
    record_ids: tuple[str, ...]
    headline: str
    target: str          # the record the reader should open first

    @property
    def action(self) -> str:
        return KINDS[self.kind][1]


def attention_items(data: dict[str, pd.DataFrame], alerts: list[Alert] | None = None,
                    today: date = REFERENCE_DATE) -> list[AttentionItem]:
    alerts = early_warnings(data, today) if alerts is None else alerts
    names = data["programmes"].set_index("programme_id")["name"].to_dict()
    items: list[AttentionItem] = []

    for a in (x for x in alerts if x.rule == "silent_amber"):
        name = names[a.programme_id]
        items.append(AttentionItem(
            "confirm_status", a.programme_id, (a.programme_id, *a.record_ids),
            f"{name} reported {a.values['overall']} on {a.values['week_ending']} while "
            f"{a.values['high_risks']} high risks are open", a.programme_id))

    severe = sorted((x for x in alerts if x.rule == "severe_and_close"),
                    key=lambda x: (x.values["days_to_gate"], -x.values["score"]))
    for a in severe:
        v, rid = a.values, a.record_ids[0]
        items.append(AttentionItem(
            "approve_mitigation", a.programme_id, a.record_ids,
            f"{rid} scores {v['score']} and threatens {names[a.programme_id]}'s "
            f"{v['linked_gate']} in {v['days_to_gate']} days", rid))

    changes = data["changes"]
    pending = changes[changes["decision"] == "Pending"]
    pending = pending.assign(days=(pd.Timestamp(today) - pending["raised_date"]).dt.days)
    for _, c in pending.sort_values("days", ascending=False).iterrows():
        items.append(AttentionItem(
            "decide_change_request", c["programme_id"], (c["change_id"],),
            f"{c['change_id']} \"{c['title']}\" on {names[c['programme_id']]} has waited "
            f"{int(c['days'])} days for a decision", c["change_id"]))

    stale: dict[str, list[Alert]] = {}
    for a in (x for x in alerts if x.rule == "stale"):
        stale.setdefault(a.programme_id, []).append(a)
    groups = sorted(stale.items(),
                    key=lambda kv: -max(a.values["days_since_review"] for a in kv[1]))
    for pid, group in groups:
        oldest = max(group, key=lambda a: a.values["days_since_review"])
        ids = tuple(i for a in group for i in a.record_ids)
        n = len(ids)
        items.append(AttentionItem(
            "require_risk_reviews", pid, ids,
            f"{n} {names[pid]} risk{'s' if n > 1 else ''} not reviewed for over 30 days; "
            f"the oldest, {oldest.record_ids[0]}, for "
            f"{oldest.values['days_since_review']} days", oldest.record_ids[0]))
    return items


def alerts_by_record(alerts: list[Alert]) -> dict[str, list[Alert]]:
    """Every alert that names a record, keyed by record ID."""
    out: dict[str, list[Alert]] = {}
    for a in alerts:
        for rid in a.record_ids:
            out.setdefault(rid, []).append(a)
    return out
