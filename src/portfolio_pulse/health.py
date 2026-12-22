"""S1 portfolio health: deterministic metrics per programme and for the portfolio.

Every function is pure: it takes DataFrames (as returned by `portfolio_pulse.data`) and a
reference date, and returns new data. No language model is involved at this stage.

Metric definitions (see docs/architecture.md):
- Schedule slip: forecast_end - planned_end in days, and the slip of the next open gate.
- Cost burn ratio: actual_cost_keur / (budget_keur x elapsed fraction of the baseline).
  Above 1.0 means spending faster than the time-phased budget. It is a proxy, not PMI
  CPI: the dataset has no earned value.
- Risk exposure: sum of score over Open and Mitigating risks.
- High risks: count of Open risks with score >= 15.
- Status trend: change of overall status across the last 4 weekly reports.
"""
from __future__ import annotations

from datetime import date

import pandas as pd

from portfolio_pulse.data import REFERENCE_DATE

ACTIVE_RISK_STATUSES = ("Open", "Mitigating")
HIGH_RISK_SCORE = 15
TREND_WEEKS = 4
RAG_SCORE = {"Green": 0, "Amber": 1, "Red": 2}


def _ts(today: date) -> pd.Timestamp:
    return pd.Timestamp(today)


def end_slip_days(programmes: pd.DataFrame) -> pd.Series:
    """Days between forecast end and baseline end, per programme (positive = late)."""
    slip = (programmes["forecast_end"] - programmes["planned_end"]).dt.days
    return pd.Series(slip.to_numpy(), index=programmes["programme_id"], name="end_slip_days")


def next_open_gate(gates: pd.DataFrame) -> pd.DataFrame:
    """First gate without an actual date, per programme, with its slip in days.

    Programmes that have passed every gate are absent from the result.
    """
    open_gates = gates[gates["actual_date"].isna()].sort_values(["programme_id", "gate"])
    first = open_gates.groupby("programme_id", sort=True).head(1)
    slip = (first["forecast_date"] - first["planned_date"]).dt.days
    return pd.DataFrame({
        "next_gate": first["gate"].to_numpy(),
        "next_gate_slip_days": slip.to_numpy(),
    }, index=pd.Index(first["programme_id"], name="programme_id"))


def elapsed_fraction(programmes: pd.DataFrame, today: date = REFERENCE_DATE) -> pd.Series:
    """Share of the baseline duration (planned_start to planned_end) elapsed, in [0, 1]."""
    duration = (programmes["planned_end"] - programmes["planned_start"]).dt.days
    elapsed = (_ts(today) - programmes["planned_start"]).dt.days
    frac = (elapsed / duration).clip(lower=0.0, upper=1.0)
    return pd.Series(frac.to_numpy(), index=programmes["programme_id"], name="elapsed_fraction")


def cost_burn_ratio(programmes: pd.DataFrame, today: date = REFERENCE_DATE) -> pd.Series:
    """actual_cost / (budget x elapsed fraction). NaN for a programme not yet started."""
    frac = elapsed_fraction(programmes, today)
    planned_spend = programmes["budget_keur"].to_numpy() * frac
    ratio = programmes["actual_cost_keur"].to_numpy() / planned_spend.where(planned_spend > 0)
    return ratio.rename("cost_burn_ratio")


def risk_exposure(risks: pd.DataFrame, programme_ids: pd.Index | list[str]) -> pd.Series:
    """Sum of score over Open and Mitigating risks; 0 for programmes with none."""
    active = risks[risks["status"].isin(ACTIVE_RISK_STATUSES)]
    total = active.groupby("programme_id")["score"].sum()
    return total.reindex(programme_ids, fill_value=0).astype(int).rename("risk_exposure")


def high_risk_count(risks: pd.DataFrame, programme_ids: pd.Index | list[str],
                    threshold: int = HIGH_RISK_SCORE) -> pd.Series:
    """Number of Open risks with score >= threshold; 0 for programmes with none."""
    high = risks[(risks["status"] == "Open") & (risks["score"] >= threshold)]
    count = high.groupby("programme_id").size()
    return count.reindex(programme_ids, fill_value=0).astype(int).rename("high_risks")


def status_trend(status_reports: pd.DataFrame, today: date = REFERENCE_DATE,
                 weeks: int = TREND_WEEKS) -> pd.DataFrame:
    """Overall status at the start and end of the last `weeks` reports, and the direction.

    Reports dated after `today` are ignored. Direction compares the last report with the
    first one in the window: Worsening (e.g. Green -> Amber), Improving or Stable.
    """
    reports = status_reports[status_reports["week_ending"] <= _ts(today)]
    window = reports.sort_values("week_ending").groupby("programme_id").tail(weeks)
    rows = {}
    for pid, grp in window.groupby("programme_id", sort=True):
        start, end = grp["overall"].iloc[0], grp["overall"].iloc[-1]
        delta = RAG_SCORE[end] - RAG_SCORE[start]
        trend = "Worsening" if delta > 0 else ("Improving" if delta < 0 else "Stable")
        rows[pid] = {"status_from": start, "status_to": end, "status_trend": trend}
    out = pd.DataFrame.from_dict(
        rows, orient="index", columns=["status_from", "status_to", "status_trend"])
    out.index.name = "programme_id"
    return out


def portfolio_health(data: dict[str, pd.DataFrame],
                     today: date = REFERENCE_DATE) -> pd.DataFrame:
    """One row per programme with every S1 metric, indexed by programme_id."""
    prg = data["programmes"]
    ids = pd.Index(prg["programme_id"], name="programme_id")
    base = prg.set_index("programme_id")[
        ["name", "status", "current_gate", "budget_keur", "actual_cost_keur"]]
    table = pd.concat([
        base,
        elapsed_fraction(prg, today),
        cost_burn_ratio(prg, today),
        end_slip_days(prg),
        next_open_gate(data["gates"]).reindex(ids),
        risk_exposure(data["risks"], ids),
        high_risk_count(data["risks"], ids),
        status_trend(data["status_reports"], today).reindex(ids),
    ], axis=1)
    table["next_gate_slip_days"] = table["next_gate_slip_days"].astype("Int64")
    table.index.name = "programme_id"
    return table


def portfolio_totals(health: pd.DataFrame) -> dict[str, float | int]:
    """Portfolio level figures from the `portfolio_health` table.

    The portfolio burn ratio weights programmes by money: total actual cost divided by
    total time-phased budget, not the average of the programme ratios.
    """
    planned_spend = (health["budget_keur"] * health["elapsed_fraction"]).sum()
    return {
        "programmes": int(len(health)),
        "budget_keur": int(health["budget_keur"].sum()),
        "actual_cost_keur": int(health["actual_cost_keur"].sum()),
        "planned_spend_keur": float(planned_spend),
        "cost_burn_ratio": float(health["actual_cost_keur"].sum() / planned_spend)
        if planned_spend > 0 else float("nan"),
        "programmes_late": int((health["end_slip_days"] > 0).sum()),
        "max_end_slip_days": int(health["end_slip_days"].max()),
        "mean_end_slip_days": float(health["end_slip_days"].mean()),
        "risk_exposure": int(health["risk_exposure"].sum()),
        "high_risks": int(health["high_risks"].sum()),
        "status_green": int((health["status"] == "Green").sum()),
        "status_amber": int((health["status"] == "Amber").sum()),
        "status_red": int((health["status"] == "Red").sum()),
        "trend_worsening": int((health["status_trend"] == "Worsening").sum()),
    }
