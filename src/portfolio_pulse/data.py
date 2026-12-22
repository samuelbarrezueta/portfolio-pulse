"""Load the S0 dataset, parse dates and check that every required column is present.

All data is synthetic and comes from `scripts/generate_dataset.py`.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "raw"

# Fixed "today" of the dataset. Metrics use it so results never depend on the clock.
REFERENCE_DATE = date(2026, 12, 1)

# table name -> (required columns, columns parsed as dates)
SCHEMA: dict[str, tuple[list[str], list[str]]] = {
    "programmes": (
        ["programme_id", "name", "product", "company", "programme_manager", "budget_keur",
         "planned_start", "planned_end", "forecast_end", "actual_cost_keur", "status",
         "current_gate"],
        ["planned_start", "planned_end", "forecast_end"],
    ),
    "gates": (
        ["programme_id", "gate", "gate_name", "planned_date", "forecast_date", "actual_date",
         "outcome", "slip_days"],
        ["planned_date", "forecast_date", "actual_date"],
    ),
    "risks": (
        ["risk_id", "programme_id", "category", "title", "mitigation", "probability", "impact",
         "score", "owner_role", "raised_date", "last_review_date", "status", "linked_gate"],
        ["raised_date", "last_review_date"],
    ),
    "changes": (
        ["change_id", "programme_id", "title", "requested_by", "schedule_impact_days",
         "cost_impact_keur", "decision", "raised_date"],
        ["raised_date"],
    ),
    "lessons": (
        ["lesson_id", "programme_id", "category", "phase", "title", "lesson", "impact",
         "recorded_date"],
        ["recorded_date"],
    ),
    "status_reports": (
        ["programme_id", "week_ending", "overall", "schedule", "cost", "summary"],
        ["week_ending"],
    ),
}


class DataValidationError(ValueError):
    """A data file is missing or does not have the expected columns."""


def validate_columns(name: str, df: pd.DataFrame) -> None:
    """Raise DataValidationError if `df` lacks any required column for table `name`."""
    required, _ = SCHEMA[name]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise DataValidationError(f"{name}: missing required columns {missing}")


def parse_dates(name: str, df: pd.DataFrame) -> pd.DataFrame:
    """Return a copy of `df` with the table's date columns as datetimes (empty -> NaT)."""
    _, date_cols = SCHEMA[name]
    out = df.copy()
    for col in date_cols:
        out[col] = pd.to_datetime(out[col], format="%Y-%m-%d", errors="raise")
    return out


def load_table(name: str, data_dir: Path = DATA_DIR) -> pd.DataFrame:
    """Load one table, check its columns and parse its dates."""
    if name not in SCHEMA:
        raise KeyError(f"unknown table {name!r}; expected one of {sorted(SCHEMA)}")
    path = Path(data_dir) / f"{name}.csv"
    if not path.exists():
        raise DataValidationError(
            f"{path} not found; run `python scripts/generate_dataset.py` first")
    df = pd.read_csv(path)
    validate_columns(name, df)
    return parse_dates(name, df)


def load_all(data_dir: Path = DATA_DIR) -> dict[str, pd.DataFrame]:
    """Load the six S0 tables, keyed by table name."""
    return {name: load_table(name, data_dir) for name in SCHEMA}
