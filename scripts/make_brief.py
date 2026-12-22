"""Generate a checked steering brief with Claude.

Usage:
    python scripts/make_brief.py PRG-ATL                 # one programme, printed
    python scripts/make_brief.py portfolio               # the whole portfolio
    python scripts/make_brief.py PRG-EMB --out docs/examples/steering_brief_ember.md
    python scripts/make_brief.py PRG-ATL --facts         # show the fact sheet only (free)

Needs ANTHROPIC_API_KEY (or `ant auth login`) unless --facts is used. About 5 cents a brief.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from portfolio_pulse.brief import (
    MODEL,
    portfolio_brief,
    portfolio_context,
    programme_brief,
    programme_context,
)
from portfolio_pulse.data import load_all
from portfolio_pulse.lessons_rag import LessonIndex, SentenceTransformerEmbedder, load_lessons

PRICE_PER_MTOK = {"claude-opus-5-6": (4.00, 20.00)}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("target", help="a programme_id such as PRG-ATL, or 'portfolio'")
    p.add_argument("--out", type=Path, help="write the brief to this Markdown file")
    p.add_argument("--facts", action="store_true", help="print the fact sheet, no Claude call")
    a = p.parse_args()

    data = load_all()
    index = LessonIndex.build(load_lessons(), SentenceTransformerEmbedder())
    portfolio = a.target.lower() == "portfolio"
    if a.target != "portfolio" and a.target not in set(data["programmes"]["programme_id"]):
        p.error(f"unknown programme {a.target!r}")

    if a.facts:
        ctx = portfolio_context(data, index) if portfolio else programme_context(data, a.target, index)
        print(json.dumps(ctx, indent=2, ensure_ascii=False))
        return

    brief = portfolio_brief(data, index) if portfolio else programme_brief(data, a.target, index)
    md = brief.markdown()
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(md, encoding="utf-8")
        print(f"wrote {a.out}")
    else:
        print(md)

    price_in, price_out = PRICE_PER_MTOK.get(MODEL, (0.0, 0.0))
    cost = (brief.usage.get("input_tokens", 0) * price_in
            + brief.usage.get("output_tokens", 0) * price_out) / 1e6
    verdict = "accepted" if brief.accepted else "REJECTED"
    print(f"{verdict} after {brief.attempts} draft(s); {len(brief.check.cited_ids)} IDs cited; "
          f"cost ${cost:.3f}")


if __name__ == "__main__":
    main()
