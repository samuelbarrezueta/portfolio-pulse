"""Tests for S2 early warning: one test per rule, each with a case that must not trigger."""
from __future__ import annotations

from datetime import date

import pandas as pd

from portfolio_pulse.data import load_all, parse_dates
from portfolio_pulse.early_warning import (
    alerts_by_programme,
    alerts_table,
    concentration,
    early_warnings,
    severe_and_close,
    silent_amber,
    stale_risks,
)

TODAY = date(2026, 12, 1)


def risks(rows) -> pd.DataFrame:
    """rows: (risk_id, programme_id, category, score, status, last_review_date, linked_gate)"""
    df = pd.DataFrame(rows, columns=["risk_id", "programme_id", "category", "score", "status",
                                     "last_review_date", "linked_gate"])
    df["raised_date"] = "2026-01-01"
    for col in ["title", "mitigation", "owner_role"]:
        df[col] = "x"
    df["probability"], df["impact"] = 1, 1
    return parse_dates("risks", df)


def gates() -> pd.DataFrame:
    rows = [  # PRG-A has passed QG1; QG2 is next, QG3 later. PRG-B has passed every gate.
        ("PRG-A", "QG1", "2026-10-01", "2026-10-01", "2026-10-01"),
        ("PRG-A", "QG2", "2027-01-10", "2027-01-15", None),
        ("PRG-A", "QG3", "2027-05-10", "2027-05-20", None),
        ("PRG-B", "QG5", "2026-11-01", "2026-11-01", "2026-11-01"),
    ]
    df = pd.DataFrame(rows, columns=["programme_id", "gate", "planned_date", "forecast_date",
                                     "actual_date"])
    df["gate_name"], df["outcome"], df["slip_days"] = "x", "x", 0
    return parse_dates("gates", df)


def reports(rows) -> pd.DataFrame:
    df = pd.DataFrame(rows, columns=["programme_id", "week_ending", "overall"])
    df["schedule"], df["cost"], df["summary"] = "x", "x", "x"
    return parse_dates("status_reports", df)


def test_stale_flags_active_risks_reviewed_more_than_30_days_ago():
    data = risks([
        ("R-1", "PRG-A", "Technical", 6, "Open", "2026-10-31", "QG2"),        # 31 days: stale
        ("R-2", "PRG-A", "Technical", 6, "Mitigating", "2026-09-01", "QG2"),  # 91 days: stale
        ("R-3", "PRG-A", "Technical", 6, "Open", "2026-11-01", "QG2"),        # 30 days: not
        ("R-4", "PRG-A", "Technical", 6, "Closed", "2026-01-01", "QG2"),      # closed: not
    ])
    alerts = stale_risks(data, TODAY)
    assert [a.record_ids for a in alerts] == [("R-1",), ("R-2",)]
    assert alerts[0].rule == "stale"
    assert alerts[0].values["days_since_review"] == 31


def test_severe_and_close_needs_high_score_and_next_gate():
    data = risks([
        ("R-1", "PRG-A", "Technical", 15, "Open", "2026-11-30", "QG2"),       # fires
        ("R-2", "PRG-A", "Technical", 20, "Mitigating", "2026-11-30", "QG2"), # fires
        ("R-3", "PRG-A", "Technical", 14, "Open", "2026-11-30", "QG2"),       # score too low
        ("R-4", "PRG-A", "Technical", 25, "Open", "2026-11-30", "QG3"),       # not the next gate
        ("R-5", "PRG-A", "Technical", 25, "Closed", "2026-11-30", "QG2"),     # closed
        ("R-6", "PRG-B", "Technical", 25, "Open", "2026-11-30", "QG5"),       # no open gate
    ])
    alerts = severe_and_close(data, gates(), TODAY)
    assert [a.record_ids for a in alerts] == [("R-1",), ("R-2",)]
    assert alerts[0].values == {"score": 15, "linked_gate": "QG2",
                                "gate_forecast_date": "2027-01-15", "days_to_gate": 45}


def test_concentration_fires_above_40_percent_only():
    data = risks([
        # PRG-A: Supply chain 10 of 20 = 50% -> fires
        ("R-1", "PRG-A", "Supply chain", 6, "Open", "2026-11-30", "QG2"),
        ("R-2", "PRG-A", "Supply chain", 4, "Mitigating", "2026-11-30", "QG2"),
        ("R-3", "PRG-A", "Technical", 5, "Open", "2026-11-30", "QG2"),
        ("R-4", "PRG-A", "Scope", 5, "Open", "2026-11-30", "QG2"),
        ("R-5", "PRG-A", "Technical", 25, "Closed", "2026-11-30", "QG2"),  # closed, ignored
        # PRG-B: Technical 4 of 10 = exactly 40% -> must not fire
        ("R-6", "PRG-B", "Technical", 4, "Open", "2026-11-30", "QG5"),
        ("R-7", "PRG-B", "Scope", 3, "Open", "2026-11-30", "QG5"),
        ("R-8", "PRG-B", "Resources", 3, "Open", "2026-11-30", "QG5"),
    ])
    alerts = concentration(data)
    assert len(alerts) == 1
    assert alerts[0].programme_id == "PRG-A"
    assert alerts[0].record_ids == ("R-1", "R-2")
    assert alerts[0].values == {"category": "Supply chain", "category_exposure": 10,
                                "programme_exposure": 20, "share": 0.5}


def test_silent_amber_needs_latest_report_green_and_open_high_risks():
    data = risks([
        ("R-1", "PRG-A", "Technical", 16, "Open", "2026-11-30", "QG2"),
        ("R-2", "PRG-B", "Technical", 16, "Open", "2026-11-30", "QG5"),
        ("R-3", "PRG-C", "Technical", 20, "Mitigating", "2026-11-30", "QG2"),  # not Open
    ])
    status = reports([
        ("PRG-A", "2026-11-17", "Amber"),
        ("PRG-A", "2026-11-24", "Green"),   # latest Green with a high risk: fires
        ("PRG-A", "2026-12-08", "Red"),     # after today, ignored
        ("PRG-B", "2026-11-17", "Green"),
        ("PRG-B", "2026-11-24", "Amber"),   # latest is Amber: must not fire
        ("PRG-C", "2026-11-24", "Green"),   # Green, but its high risk is only Mitigating
    ])
    alerts = silent_amber(status, data, TODAY)
    assert len(alerts) == 1
    assert alerts[0].programme_id == "PRG-A"
    assert alerts[0].record_ids == ("R-1",)
    assert alerts[0].values == {"week_ending": "2026-11-24", "overall": "Green", "high_risks": 1}


def test_alerts_by_programme_counts_every_rule_with_zeros():
    data = risks([("R-1", "PRG-A", "Technical", 6, "Open", "2026-01-01", "QG2")])
    counts = alerts_by_programme(stale_risks(data, TODAY), ["PRG-A", "PRG-B"])
    assert counts.loc["PRG-A", "stale"] == 1
    assert counts.loc["PRG-B", "total"] == 0
    assert list(counts.columns) == ["stale", "severe_and_close", "concentration",
                                    "silent_amber", "total"]


def test_every_alert_on_the_dataset_cites_existing_records():
    data = load_all()
    alerts = early_warnings(data)
    risk_ids = set(data["risks"]["risk_id"])
    assert alerts, "the synthetic dataset should raise some alerts"
    for alert in alerts:
        assert alert.record_ids and set(alert.record_ids) <= risk_ids, alert
    assert len(alerts_table(alerts)) == len(alerts)
