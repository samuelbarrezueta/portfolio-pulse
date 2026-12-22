"""Draw the S1 portfolio health chart for the README.

Usage:
    python scripts/make_charts.py     # writes docs/img/portfolio_health.png
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # file output only, no window
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

from portfolio_pulse.data import REFERENCE_DATE, load_all  # noqa: E402
from portfolio_pulse.health import portfolio_health, portfolio_totals  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "docs" / "img" / "portfolio_health.png"

# Status colours are reserved for RAG and always shown with a text label too.
RAG = {"Green": "#0aac23", "Amber": "#fbb315", "Red": "#dc3c3d"}
INK, INK_2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
SIZE_PER_POINT = 9.0  # marker area (pt^2) per point of risk exposure

# Label placement (dx, dy in points) chosen by hand so labels clear the bubbles and each
# other; dx != 0 puts the label beside the bubble, otherwise above (dy > 0) or below.
LABEL_OFFSET = {"PRG-ATL": (0, 24), "PRG-BOR": (0, -26), "PRG-CIR": (0, 18),
                "PRG-DEL": (-30, 0), "PRG-EMB": (30, 0), "PRG-FJO": (0, 24)}


def draw(health, totals, out: Path = OUT) -> Path:
    plt.rcParams.update({"font.family": "sans-serif", "font.size": 10})
    fig, ax = plt.subplots(figsize=(9, 5.6), dpi=150)
    fig.patch.set_facecolor("white")

    ax.axhline(1.0, color=AXIS, lw=1, zorder=1)
    ax.text(1.0, 1.0, "on budget pace ", transform=ax.get_yaxis_transform(),
            ha="right", va="bottom", color=INK_2, fontsize=9)

    for pid, row in health.iterrows():
        ax.scatter(row["end_slip_days"], row["cost_burn_ratio"],
                   s=row["risk_exposure"] * SIZE_PER_POINT, color=RAG[row["status"]],
                   alpha=0.85, edgecolors="white", linewidths=2, zorder=3)
        note = " (done)" if pd.isna(row["next_gate"]) else ""
        dx, dy = LABEL_OFFSET.get(pid, (0, 20))
        ax.annotate(f"{row['name']}{note}\n{row['status']} · exposure {row['risk_exposure']}",
                    (row["end_slip_days"], row["cost_burn_ratio"]), xytext=(dx, dy),
                    textcoords="offset points",
                    ha="center" if dx == 0 else ("left" if dx > 0 else "right"),
                    va="center" if dx else ("bottom" if dy > 0 else "top"),
                    fontsize=8.5, color=INK, zorder=4)

    ax.set_xlim(0, health["end_slip_days"].max() * 1.15)
    lo, hi = health["cost_burn_ratio"].min(), health["cost_burn_ratio"].max()
    pad = (hi - lo) * 0.45
    ax.set_ylim(min(lo - pad, 0.97), hi + pad)
    ax.set_xlabel("Schedule slip at programme end (days late vs baseline)", color=INK_2)
    ax.set_ylabel("Cost burn ratio (actual / time-phased budget)", color=INK_2)
    ax.grid(color=GRID, lw=0.8, zorder=0)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(AXIS)
    ax.tick_params(colors=INK_2)

    handles = [Line2D([], [], ls="", marker="o", ms=9, color=RAG[s], label=f"{s} status")
               for s in RAG]
    handles.append(Line2D([], [], ls="", marker="o", ms=0, label="Bubble area = risk exposure"))
    ax.legend(handles=handles, loc="lower right", frameon=False, fontsize=8.5,
              labelcolor=INK_2)

    fig.suptitle(f"All {totals['programmes']} programmes are late; "
                 f"the portfolio burns {totals['cost_burn_ratio']:.2f}x its time-phased budget",
                 x=0.06, ha="left", fontsize=12.5, color=INK, fontweight="bold")
    ax.set_title(f"Northwind Devices (synthetic data), as of {REFERENCE_DATE:%d %b %Y}",
                 loc="left", fontsize=9.5, color=INK_2)
    fig.tight_layout()
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, facecolor="white")
    plt.close(fig)
    return out


def main() -> None:
    health = portfolio_health(load_all())
    path = draw(health, portfolio_totals(health))
    print(f"wrote {path.relative_to(Path.cwd()) if path.is_relative_to(Path.cwd()) else path}")


if __name__ == "__main__":
    main()
