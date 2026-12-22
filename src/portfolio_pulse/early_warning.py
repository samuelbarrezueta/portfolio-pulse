"""S2 risk early warning: deterministic rules that flag risks getting worse.

Each alert says which rule fired, which records triggered it and the values that
made it fire, so a person (or the S4 brief) can trace it back to the data.

Rules (see docs/architecture.md):
- stale: an active risk (Open or Mitigating) not reviewed for more than 30 days.
- severe_and_close: an active risk with score >= 15 that threatens the next open gate.
- concentration: one category holds more than 40% of a programme's risk exposure.
- silent_amber: the latest status report is Green while high risks (Open, score >= 15)
  are open.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

import pandas as pd

from portfolio_pulse.data import REFERENCE_DATE
from portfolio_pulse.health import ACTIVE_RISK_STATUSES, HIGH_RISK_SCORE, next_open_gate

STALE_AFTER_DAYS = 30
CONCENTRATION_SHARE = 0.40

RULES = ("stale", "severe_and_close", "concentration", "silent_amber")


@dataclass(frozen=True)
class Alert:
    rule: str
    programme_id: str
    record_ids: tuple[str, ...]
    values: dict = field(hash=False)
    detail: str = ""


def _active(risks: pd.DataFrame) -> pd.DataFrame:
    return risks[risks["status"].isin(ACTIVE_RISK_STATUSES)]


def stale_risks(risks: pd.DataFrame, today: date = REFERENCE_DATE,
                max_age_days: int = STALE_AFTER_DAYS) -> list[Alert]:
    """Active risks whose last review is more than `max_age_days` before today."""
    active = _active(risks)
    age = (pd.Timestamp(today) - active["last_review_date"]).dt.days
    alerts = []
    for (_, risk), days in zip(active[age > max_age_days].iterrows(), age[age > max_age_days]):
        alerts.append(Alert(
            rule="stale", programme_id=risk["programme_id"], record_ids=(risk["risk_id"],),
            values={"days_since_review": int(days),
                    "last_review_date": risk["last_review_date"].date().isoformat(),
                    "status": risk["status"]},
            detail=f"{risk['risk_id']} not reviewed for {int(days)} days"))
    return alerts


def severe_and_close(risks: pd.DataFrame, gates: pd.DataFrame,
                     today: date = REFERENCE_DATE,
                     threshold: int = HIGH_RISK_SCORE) -> list[Alert]:
    """Active risks with score >= threshold whose linked gate is the next open gate."""
    nxt = next_open_gate(gates)
    gate_dates = gates.set_index(["programme_id", "gate"])["forecast_date"]
    active = _active(risks)
    alerts = []
    for _, risk in active[active["score"] >= threshold].iterrows():
        pid = risk["programme_id"]
        if pid not in nxt.index or risk["linked_gate"] != nxt.loc[pid, "next_gate"]:
            continue
        forecast = gate_dates[(pid, risk["linked_gate"])]
        days_to_gate = (forecast - pd.Timestamp(today)).days
        alerts.append(Alert(
            rule="severe_and_close", programme_id=pid, record_ids=(risk["risk_id"],),
            values={"score": int(risk["score"]), "linked_gate": risk["linked_gate"],
                    "gate_forecast_date": forecast.date().isoformat(),
                    "days_to_gate": int(days_to_gate)},
            detail=f"{risk['risk_id']} scores {int(risk['score'])} and threatens "
                   f"{risk['linked_gate']}, the next gate, in {int(days_to_gate)} days"))
    return alerts


def concentration(risks: pd.DataFrame,
                  max_share: float = CONCENTRATION_SHARE) -> list[Alert]:
    """Categories holding more than `max_share` of a programme's active risk exposure."""
    active = _active(risks)
    by_cat = active.groupby(["programme_id", "category"])["score"].sum()
    total = active.groupby("programme_id")["score"].sum()
    alerts = []
    for (pid, category), exposure in by_cat.items():
        share = exposure / total[pid]
        if share <= max_share:
            continue
        ids = active[(active["programme_id"] == pid) & (active["category"] == category)]
        alerts.append(Alert(
            rule="concentration", programme_id=pid,
            record_ids=tuple(sorted(ids["risk_id"])),
            values={"category": category, "category_exposure": int(exposure),
                    "programme_exposure": int(total[pid]), "share": round(float(share), 3)},
            detail=f"{category} holds {share:.0%} of the programme's risk exposure"))
    return alerts


def silent_amber(status_reports: pd.DataFrame, risks: pd.DataFrame,
                 today: date = REFERENCE_DATE,
                 threshold: int = HIGH_RISK_SCORE) -> list[Alert]:
    """Latest report is Green while Open risks with score >= threshold exist."""
    reports = status_reports[status_reports["week_ending"] <= pd.Timestamp(today)]
    latest = reports.sort_values("week_ending").groupby("programme_id").tail(1)
    high = risks[(risks["status"] == "Open") & (risks["score"] >= threshold)]
    alerts = []
    for _, rep in latest[latest["overall"] == "Green"].iterrows():
        pid = rep["programme_id"]
        ids = tuple(sorted(high.loc[high["programme_id"] == pid, "risk_id"]))
        if not ids:
            continue
        alerts.append(Alert(
            rule="silent_amber", programme_id=pid, record_ids=ids,
            values={"week_ending": rep["week_ending"].date().isoformat(),
                    "overall": rep["overall"], "high_risks": len(ids)},
            detail=f"reported Green on {rep['week_ending'].date().isoformat()} "
                   f"with {len(ids)} high risks open"))
    return alerts


def early_warnings(data: dict[str, pd.DataFrame],
                   today: date = REFERENCE_DATE) -> list[Alert]:
    """Every alert from the four rules, ordered by programme, then rule, then record."""
    alerts = (stale_risks(data["risks"], today)
              + severe_and_close(data["risks"], data["gates"], today)
              + concentration(data["risks"])
              + silent_amber(data["status_reports"], data["risks"], today))
    return sorted(alerts, key=lambda a: (a.programme_id, RULES.index(a.rule), a.record_ids))


def alerts_table(alerts: list[Alert]) -> pd.DataFrame:
    """One row per alert, record IDs joined by commas."""
    return pd.DataFrame([{
        "programme_id": a.programme_id, "rule": a.rule,
        "record_ids": ", ".join(a.record_ids), "detail": a.detail,
    } for a in alerts], columns=["programme_id", "rule", "record_ids", "detail"])


def alerts_by_programme(alerts: list[Alert], programme_ids: list[str]) -> pd.DataFrame:
    """Count of alerts per programme and rule, with a total; zeros included."""
    counts = pd.crosstab(
        pd.Series([a.programme_id for a in alerts], name="programme_id", dtype="object"),
        pd.Series([a.rule for a in alerts], name="rule", dtype="object"))
    counts = counts.reindex(index=programme_ids, columns=list(RULES), fill_value=0)
    counts["total"] = counts.sum(axis=1)
    return counts.astype(int)
