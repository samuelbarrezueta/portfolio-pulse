"""Tests for loading and validating the S0 dataset."""
from __future__ import annotations

import pandas as pd
import pytest

from portfolio_pulse.data import (
    REFERENCE_DATE,
    SCHEMA,
    DataValidationError,
    load_all,
    load_table,
)


def test_load_all_returns_six_tables_with_parsed_dates():
    data = load_all()
    assert set(data) == set(SCHEMA)
    for name, (_, date_cols) in SCHEMA.items():
        for col in date_cols:
            assert pd.api.types.is_datetime64_any_dtype(data[name][col]), (name, col)


def test_programme_end_matches_final_gate_forecast():
    data = load_all()
    qg5 = data["gates"][data["gates"]["gate"] == "QG5"].set_index("programme_id")
    prg = data["programmes"].set_index("programme_id")
    assert (prg["forecast_end"] == qg5["forecast_date"]).all()


def test_missing_column_is_reported(tmp_path):
    pd.DataFrame({"programme_id": ["PRG-X"]}).to_csv(tmp_path / "programmes.csv", index=False)
    with pytest.raises(DataValidationError, match="missing required columns"):
        load_table("programmes", tmp_path)


def test_missing_file_is_reported(tmp_path):
    with pytest.raises(DataValidationError, match="not found"):
        load_table("risks", tmp_path)


def test_risk_review_dates_are_between_raised_date_and_today():
    risks = load_all()["risks"]
    assert (risks["last_review_date"] >= risks["raised_date"]).all()
    assert (risks["last_review_date"] <= pd.Timestamp(REFERENCE_DATE)).all()
