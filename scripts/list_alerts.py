"""Print the S2 early warning alerts as Markdown tables (used for the README).

Usage:
    python scripts/list_alerts.py                 # counts per programme and every alert
    python scripts/list_alerts.py --programme PRG-EMB
"""
from __future__ import annotations

import argparse

import pandas as pd

from portfolio_pulse.data import load_all
from portfolio_pulse.early_warning import alerts_by_programme, alerts_table, early_warnings


def markdown(df: pd.DataFrame) -> str:
    """A plain Markdown table, no extra dependency."""
    cols = list(df.columns)
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    lines += ["| " + " | ".join(str(v) for v in row) + " |" for row in df.itertuples(index=False)]
    return "\n".join(lines)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--programme", help="only list alerts for this programme_id")
    a = p.parse_args()

    data = load_all()
    alerts = early_warnings(data)
    names = data["programmes"].set_index("programme_id")["name"]

    counts = alerts_by_programme(alerts, list(names.index)).reset_index()
    counts.insert(1, "name", counts["programme_id"].map(names))
    print(markdown(counts))
    print()

    table = alerts_table(alerts)
    if a.programme:
        table = table[table["programme_id"] == a.programme]
    print(markdown(table))


if __name__ == "__main__":
    main()
