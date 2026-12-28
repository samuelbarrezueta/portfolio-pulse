"""Tests for the attention list: kinds in priority order, most urgent first within a kind."""
from __future__ import annotations

from datetime import date

import pandas as pd

from portfolio_pulse.attention import KINDS, alerts_by_record, attention_items
from portfolio_pulse.data import load_all, parse_dates
from portfolio_pulse.early_warning import Alert

TODAY = date(2026, 12, 1)


def data() -> dict[str, pd.DataFrame]:
    programmes = pd.DataFrame({"programme_id": ["PRG-A", "PRG-B"], "name": ["Alpha", "Beta"]})
    changes = pd.DataFrame([
        ("CR-1", "PRG-A", "Add audio", "Sales", 10, 5, "Pending", "2026-11-21"),   # 10 days
        ("CR-2", "PRG-B", "New colour", "Design", 3, 1, "Pending", "2026-06-04"),  # 180 days
        ("CR-3", "PRG-B", "Old idea", "Sales", 3, 1, "Approved", "2025-01-01"),   # decided
    ], columns=["change_id", "programme_id", "title", "requested_by", "schedule_impact_days",
                "cost_impact_keur", "decision", "raised_date"])
    return {"programmes": programmes, "changes": parse_dates("changes", changes)}


ALERTS = [
    Alert("stale", "PRG-A", ("R-1",), {"days_since_review": 40}, ""),
    Alert("stale", "PRG-A", ("R-2",), {"days_since_review": 61}, ""),
    Alert("stale", "PRG-B", ("R-5",), {"days_since_review": 33}, ""),
    Alert("severe_and_close", "PRG-A", ("R-2",),
          {"score": 16, "linked_gate": "QG3", "days_to_gate": 100}, ""),
    Alert("severe_and_close", "PRG-B", ("R-5",),
          {"score": 15, "linked_gate": "QG2", "days_to_gate": 20}, ""),
    Alert("silent_amber", "PRG-B", ("R-5", "R-6"),
          {"overall": "Green", "week_ending": "2026-11-24", "high_risks": 2}, ""),
]


def test_items_follow_kind_priority_then_urgency():
    items = attention_items(data(), ALERTS, TODAY)
    assert [i.kind for i in items] == [
        "confirm_status", "approve_mitigation", "approve_mitigation",
        "decide_change_request", "decide_change_request",
        "require_risk_reviews", "require_risk_reviews"]
    assert [i.target for i in items] == ["PRG-B", "R-5", "R-2", "CR-2", "CR-1", "R-2", "R-5"]


def test_headlines_carry_the_facts():
    items = attention_items(data(), ALERTS, TODAY)
    assert items[0].headline == "Beta reported Green on 2026-11-24 while 2 high risks are open"
    assert items[0].record_ids == ("PRG-B", "R-5", "R-6")
    assert items[1].headline == "R-5 scores 15 and threatens Beta's QG2 in 20 days"
    assert items[3].headline == 'CR-2 "New colour" on Beta has waited 180 days for a decision'
    assert items[5].headline == ("2 Alpha risks not reviewed for over 30 days; "
                                 "the oldest, R-2, for 61 days")
    assert items[6].headline.startswith("1 Beta risk not reviewed")
    assert items[0].action == KINDS["confirm_status"][1]


def test_decided_change_requests_are_left_out():
    items = attention_items(data(), [], TODAY)
    assert [i.target for i in items] == ["CR-2", "CR-1"]


def test_alerts_by_record_lists_every_alert_naming_a_record():
    by_record = alerts_by_record(ALERTS)
    assert [a.rule for a in by_record["R-5"]] == ["stale", "severe_and_close", "silent_amber"]
    assert "R-9" not in by_record


def test_real_portfolio_has_twenty_items():
    items = attention_items(load_all())
    counts = {k: sum(i.kind == k for i in items) for k in KINDS}
    assert counts == {"confirm_status": 1, "approve_mitigation": 6,
                      "decide_change_request": 7, "require_risk_reviews": 6}
