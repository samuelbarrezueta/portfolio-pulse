"""Tests for S1 portfolio health on small hand made tables with known answers."""
from __future__ import annotations

import math
from datetime import date

import pandas as pd
import pytest

from portfolio_pulse.data import parse_dates
from portfolio_pulse.health import (
    cost_burn_ratio,
    elapsed_fraction,
    end_slip_days,
    high_risk_count,
    next_open_gate,
    portfolio_health,
    portfolio_totals,
    risk_exposure,
    status_trend,
)

TODAY = date(2026, 12, 1)


def programmes() -> pd.DataFrame:
    # A: 200-day baseline, 100 days elapsed (0.5), 10 days late, burn 600 / (1000 x 0.5) = 1.2
    # B: not started yet (elapsed 0), 5 days early
    # C: baseline already over (elapsed capped at 1.0), burn 450 / 500 = 0.9
    rows = [
        ("PRG-A", "Alpha", 1000, 600, "2026-08-23", "2027-03-11", "2027-03-21", "Amber"),
        ("PRG-B", "Bravo", 2000, 0, "2027-01-01", "2027-06-30", "2027-06-25", "Green"),
        ("PRG-C", "Charlie", 500, 450, "2025-01-01", "2026-06-01", "2026-06-01", "Red"),
    ]
    df = pd.DataFrame(rows, columns=["programme_id", "name", "budget_keur", "actual_cost_keur",
                                     "planned_start", "planned_end", "forecast_end", "status"])
    df["current_gate"] = "QG1"
    for col in ["product", "company", "programme_manager"]:
        df[col] = "x"
    return parse_dates("programmes", df)


def gates() -> pd.DataFrame:
    rows = [  # deliberately unsorted
        ("PRG-A", "QG2", "2027-01-10", "2027-01-20", ""),          # next open gate, 10 late
        ("PRG-A", "QG1", "2026-10-01", "2026-10-04", "2026-10-04"),  # passed
        ("PRG-A", "QG3", "2027-02-10", "2027-03-01", ""),          # open, but not the next
        ("PRG-B", "QG0", "2027-01-01", "2026-12-29", ""),          # early: -3
        ("PRG-C", "QG5", "2026-06-01", "2026-06-01", "2026-06-01"),  # every gate passed
    ]
    df = pd.DataFrame(rows, columns=["programme_id", "gate", "planned_date", "forecast_date",
                                     "actual_date"])
    df["actual_date"] = df["actual_date"].replace("", None)
    df["gate_name"], df["outcome"], df["slip_days"] = "x", "x", 0
    return parse_dates("gates", df)


def risks() -> pd.DataFrame:
    rows = [
        ("R-1", "PRG-A", 20, "Open"),        # exposure, high
        ("R-2", "PRG-A", 15, "Open"),        # exposure, high (boundary)
        ("R-3", "PRG-A", 14, "Open"),        # exposure, not high
        ("R-4", "PRG-A", 25, "Mitigating"),  # exposure, not high (not Open)
        ("R-5", "PRG-A", 25, "Closed"),      # ignored
        ("R-6", "PRG-C", 6, "Closed"),       # ignored
    ]
    return pd.DataFrame(rows, columns=["risk_id", "programme_id", "score", "status"])


def reports() -> pd.DataFrame:
    rows = [
        # PRG-A: Red five weeks ago is outside the 4-week window; Green -> Amber inside it
        ("PRG-A", "2026-10-27", "Red"),
        ("PRG-A", "2026-11-03", "Green"),
        ("PRG-A", "2026-11-10", "Green"),
        ("PRG-A", "2026-11-17", "Amber"),
        ("PRG-A", "2026-11-24", "Amber"),
        ("PRG-A", "2026-12-08", "Red"),      # after today, ignored
        # PRG-B: Red -> Amber is an improvement
        ("PRG-B", "2026-11-17", "Red"),
        ("PRG-B", "2026-11-24", "Amber"),
        # PRG-C: same colour at both ends is stable, even with a dip in between
        ("PRG-C", "2026-11-03", "Amber"),
        ("PRG-C", "2026-11-10", "Red"),
        ("PRG-C", "2026-11-17", "Amber"),
    ]
    df = pd.DataFrame(rows, columns=["programme_id", "week_ending", "overall"])
    df["schedule"], df["cost"], df["summary"] = "x", "x", "x"
    return parse_dates("status_reports", df)


def dataset() -> dict[str, pd.DataFrame]:
    return {"programmes": programmes(), "gates": gates(), "risks": risks(),
            "status_reports": reports()}


def test_end_slip_days_positive_late_negative_early():
    assert end_slip_days(programmes()).to_dict() == {"PRG-A": 10, "PRG-B": -5, "PRG-C": 0}


def test_next_open_gate_is_first_gate_without_actual_date():
    nxt = next_open_gate(gates())
    assert nxt.loc["PRG-A", "next_gate"] == "QG2"
    assert nxt.loc["PRG-A", "next_gate_slip_days"] == 10
    assert nxt.loc["PRG-B", "next_gate_slip_days"] == -3


def test_next_open_gate_absent_when_all_gates_passed():
    assert "PRG-C" not in next_open_gate(gates()).index


def test_elapsed_fraction_is_clipped_to_zero_and_one():
    assert elapsed_fraction(programmes(), TODAY).to_dict() == {
        "PRG-A": 0.5, "PRG-B": 0.0, "PRG-C": 1.0}


def test_cost_burn_ratio_known_values():
    ratio = cost_burn_ratio(programmes(), TODAY)
    assert ratio["PRG-A"] == pytest.approx(1.2)
    assert ratio["PRG-C"] == pytest.approx(0.9)


def test_cost_burn_ratio_undefined_before_start():
    assert math.isnan(cost_burn_ratio(programmes(), TODAY)["PRG-B"])


def test_risk_exposure_counts_open_and_mitigating_only():
    exposure = risk_exposure(risks(), ["PRG-A", "PRG-B", "PRG-C"])
    assert exposure.to_dict() == {"PRG-A": 20 + 15 + 14 + 25, "PRG-B": 0, "PRG-C": 0}


def test_high_risks_are_open_with_score_at_least_15():
    assert high_risk_count(risks(), ["PRG-A", "PRG-B"]).to_dict() == {"PRG-A": 2, "PRG-B": 0}


def test_high_risk_threshold_is_configurable():
    assert high_risk_count(risks(), ["PRG-A"], threshold=20)["PRG-A"] == 1


def test_status_trend_uses_last_four_reports_up_to_today():
    trend = status_trend(reports(), TODAY)
    assert trend.loc["PRG-A"].to_dict() == {
        "status_from": "Green", "status_to": "Amber", "status_trend": "Worsening"}
    assert trend.loc["PRG-B", "status_trend"] == "Improving"
    assert trend.loc["PRG-C", "status_trend"] == "Stable"


def test_portfolio_health_has_one_row_per_programme():
    table = portfolio_health(dataset(), TODAY)
    assert list(table.index) == ["PRG-A", "PRG-B", "PRG-C"]
    assert table.loc["PRG-A", "risk_exposure"] == 74
    assert table.loc["PRG-A", "status_trend"] == "Worsening"
    assert pd.isna(table.loc["PRG-C", "next_gate"])
    assert pd.isna(table.loc["PRG-C", "next_gate_slip_days"])


def test_portfolio_totals_weight_burn_ratio_by_money():
    totals = portfolio_totals(portfolio_health(dataset(), TODAY))
    # (600 + 0 + 450) / (1000 x 0.5 + 2000 x 0 + 500 x 1.0) = 1050 / 1000
    assert totals["cost_burn_ratio"] == pytest.approx(1.05)
    assert totals["budget_keur"] == 3500
    assert totals["programmes_late"] == 1
    assert totals["max_end_slip_days"] == 10
    assert totals["high_risks"] == 2
    assert (totals["status_green"], totals["status_amber"], totals["status_red"]) == (1, 1, 1)
