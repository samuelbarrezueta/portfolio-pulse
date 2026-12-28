# CLAUDE.md

Instructions for Claude Code working in this repository.

## What this project is
Portfolio Pulse is a portfolio project: an AI assistant for project and portfolio
governance in hardware product development. Read `docs/architecture.md` before making
changes; it is the source of truth for the design. `docs/plan.md` holds the milestones
and task checklists: tick tasks there as you finish them.

## Hard rules
1. **Synthetic data only.** Never add real company data, names, documents or code.
   All data comes from `scripts/generate_dataset.py`. The fictional company is
   "Northwind Devices".
2. **Numbers are deterministic.** Metrics are computed in Python (S1, S2). A language
   model never calculates, estimates or rounds a figure; it only copies numbers it is given.
3. **Every generated claim is cited.** Text produced by the LLM (S3, S4) must reference
   record IDs (`PRG-`, `R-`, `CR-`, `LL-`). Cited IDs are validated against the data.
4. **Workflow, not agent.** Keep the pipeline fixed and simple. Do not add autonomous
   agent loops unless the architecture document is updated first.
5. **Reproducible.** Keep the default seed (42) and reference date (2026-12-01) so the
   dataset and the metrics stay identical across runs.
6. No secrets in the repo. The Claude API key comes from the `ANTHROPIC_API_KEY`
   environment variable.

## Commands
```bash
pip install -r requirements.txt         # into .venv; installs the package in editable mode
python scripts/generate_dataset.py      # regenerate data/raw/
pytest                                  # run tests (from S1 onwards)
python scripts/make_charts.py           # redraw the README chart
python scripts/list_alerts.py           # print S2 alerts as Markdown
python eval/run_eval.py [--with-claude] # S3 evaluation; --with-claude costs about $0.10
python scripts/make_brief.py PRG-ATL    # S4 brief (about $0.04); `portfolio` for all
streamlit run app/streamlit_app.py      # run the app (S5)
python scripts/make_demo_gif.py         # re-record the README GIF (needs requirements-dev.txt)
python scripts/build_embeddings.py      # re-store search vectors after regenerating data
```

## Current status
- S0 synthetic dataset: done.
- S1 portfolio health: done (`data.py`, `health.py`, `scripts/make_charts.py`, tests).
- S2 risk early warning: done (`early_warning.py`, `scripts/list_alerts.py`, tests).
- S3 lessons search: done (`lessons_rag.py`, `citations.py`, `eval/`; Claude Opus 5.6).
- S4 steering brief: done (`brief.py`, `scripts/make_brief.py`, examples in `docs/examples/`).
- S5 web app: done (`app/streamlit_app.py`, `app/ui.py`, `app/views/`, `attention.py`, `export.py`; public examples, live AI behind `APP_PASSWORD`).
- Next: deploy to Streamlit Community Cloud, then the launch post.

## Conventions
- Python 3.11+, type hints, small pure functions that are easy to test.
- One module per stage under `src/portfolio_pulse/`, as listed in the architecture document.
- Update `README.md` (roadmap table) and `docs/architecture.md` when a stage is finished.
- Write in plain English. Commit messages start with the stage, for example `S1: ...`.
