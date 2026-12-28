# Portfolio Pulse architecture

Portfolio Pulse is a **workflow, not an agent**: a fixed, predictable pipeline in which a
language model is used only where judgement on unstructured text adds value. Every
number is computed by deterministic code, and every generated sentence must cite the
record it comes from.

This follows Anthropic's guidance in
[Building effective agents](https://www.anthropic.com/engineering/building-effective-agents):
start with the simplest solution that works, and only add agentic behaviour when the
extra flexibility is worth the loss of control.

## Overview

```mermaid
flowchart TD
    S0["S0 · PMO data<br/>synthetic, reproducible"]
    S1["S1 · Portfolio health<br/>slip, cost, risk exposure"]
    S2["S2 · Risk early warning<br/>risks getting worse"]
    S3["S3 · Lessons search<br/>RAG with sources"]
    S4["S4 · Steering brief<br/>LLM, every sentence cited"]
    S5["S5 · Web app<br/>dashboard and chat"]
    U["PMO lead and steering committee"]

    S0 --> S1
    S0 --> S2
    S0 --> S3
    S1 --> S4
    S2 --> S4
    S3 --> S4
    S4 --> S5
    S5 --> U

    classDef det fill:#E1F5EE,stroke:#0F6E56,color:#085041
    classDef ai fill:#EEEDFE,stroke:#534AB7,color:#3C3489
    class S1,S2 det
    class S3,S4 ai
```

Green = deterministic analytics. Purple = generative AI.

## Components

### S0 · PMO data (done)
- `scripts/generate_dataset.py` writes `data/raw/*.csv` and `data/raw/lessons.jsonl`.
- Fictional company "Northwind Devices", 6 programmes, each with a "roughness" factor
  that drives slip, cost overrun and risk levels.
- Fixed seed (42) and fixed reference date (2026-12-01): the output is identical on every run.
- Field definitions: [data_dictionary.md](data_dictionary.md).

### S1 · Portfolio health (deterministic, done)
Input: `programmes`, `gates`, `risks`, `status_reports`.
Output: one table per programme plus portfolio totals, and charts for the README.
Code: `src/portfolio_pulse/data.py` (load and validate), `src/portfolio_pulse/health.py` (metrics),
`scripts/make_charts.py` (writes `docs/img/portfolio_health.png`).

| Metric | Definition |
|---|---|
| Schedule slip | `forecast_end - planned_end` in days, and slip of the next open gate |
| Cost burn ratio | `actual_cost_keur / (budget_keur × elapsed fraction)`, elapsed fraction of the baseline capped at 1. Above 1 = overspending. A proxy, not PMI CPI (no earned value in the data). Portfolio ratio is weighted by money |
| Risk exposure | Sum of `score` over open and mitigating risks |
| High risks | Count of open risks with `score >= 15` |
| Status trend | `overall` status of the first and last of the last 4 weekly reports: Worsening, Stable or Improving |

### S2 · Risk early warning (deterministic, done)
Code: `src/portfolio_pulse/early_warning.py`; `scripts/list_alerts.py` prints the alerts.
Each alert carries the rule, the programme, the risk IDs and the values that triggered it.
"Active" risks are Open or Mitigating.

Flags, each with the rule that triggered it:
- **Stale:** active risk with `last_review_date` more than 30 days before the reference date.
- **Severe and close:** active risk with `score >= 15` whose `linked_gate` is the next open gate.
- **Concentration:** one category holds more than 40 % of a programme's exposure (strictly more).
- **Silent amber:** the latest status report is Green while high risks (Open, `score >= 15`) are open.

### S3 · Lessons search (RAG, done)
Code: `src/portfolio_pulse/lessons_rag.py`, `src/portfolio_pulse/citations.py`,
`scripts/ask_lessons.py`; evaluation in `eval/`. Model: `claude-opus-5-6` with server-side
fallbacks on; embeddings: `all-MiniLM-L6-v2` (local), vectors cached in `data/cache/`.
A cited ID must exist and be among the retrieved lessons, or the answer is not grounded.

1. Embed the `lesson` field of `lessons.jsonl` (plus `title` and `category`).
2. Store vectors locally (start with a NumPy array or Chroma; no server).
3. For a question, retrieve the top k lessons by cosine similarity, optionally filtered
   by `category` or `phase`.
4. The LLM answers **only from the retrieved lessons** and cites each one by `lesson_id`.
   If nothing relevant is retrieved, it says so instead of guessing.

### S4 · Steering brief (LLM, done)
Code: `src/portfolio_pulse/brief.py`, `scripts/make_brief.py`; examples in `docs/examples/`.
The fact sheet is JSON built by code; "decisions needed" are selected by code (pending change
requests, severe-and-close risks, silent amber, stale risks), Claude only words them. The
checker (`check_brief`) also rejects uncited sentences and any number or date that is not
in the fact sheet; one retry with the problems listed, then the brief is rejected.

- Input: S1 metrics, S2 flags and S3 lessons, passed as structured context.
- Output: a one page brief per programme and for the portfolio:
  status, top risks, decisions needed, relevant lessons.
- Rules: every sentence references a record ID (`PRG-`, `R-`, `CR-`, `LL-`).
  A validator checks that every cited ID exists and rejects the brief otherwise.
  Numbers are copied from S1 and S2, never computed by the model.

### S5 · Web app and evaluation
- Streamlit app (`app/streamlit_app.py` with `app/ui.py` and one file per page in
  `app/views/`), organised by level: portfolio overview -> programme -> risk register, plus
  lessons search (S3) and steering brief (S4). Clicking a programme, risk or cited record
  opens its detail.
- "Needs attention" list (`attention.py`): the S4 decision rules applied to the whole
  portfolio (status to confirm, severe risks near a gate, change requests waiting, overdue
  reviews), most urgent first, each item naming its records.
- The app adds no logic of its own: every number, alert, search result, prompt and check
  comes from the stage modules, so the app and the scripts always agree.
- Cost control: public visitors see code output plus the pre-generated Claude answers
  (`eval/results.json`) and briefs (`docs/examples/`). Live Claude calls need both
  `ANTHROPIC_API_KEY` and `APP_PASSWORD` as Streamlit secrets and the password typed in the
  sidebar; at most 20 live calls per session and 60 per day for the whole server.
- Evaluation: the S3 evaluation (`eval/`) measures retrieval hit rate, citation validity
  and no-answer handling; the S4 checker validates every brief before it is shown.
- Steering meeting page: the attention list becomes the agenda; people record decision,
  owner, due date and note. `export.py` turns the minutes and the brief into Word files.
  Decisions live in the browser session; the downloaded minutes are the record.
- Fast start: `StoredEmbedder` (in `lessons_rag.py`) serves vectors stored in
  `data/embeddings/vectors.npz` by `scripts/build_embeddings.py` and loads the model only for
  new text, so browsing never imports PyTorch.
- Guided tour, "how these numbers are calculated" tables, a probability × impact heat map and
  shareable addresses (`?programme=`, `?risk=`) for first-time visitors.
- Demo: `scripts/make_demo_gif.py` drives the app with Playwright and writes `docs/img/demo.gif`.

## Proposed stack
| Layer | Choice | Why |
|---|---|---|
| Language | Python 3.11+ | Data and AI ecosystem |
| Data | pandas | Simple tabular analytics |
| Charts | matplotlib (README), Plotly (app) | Static images for GitHub, interactive in the app |
| Embeddings | sentence-transformers, local model | Free, no API key, runs offline |
| Vector store | NumPy, then Chroma if needed | Smallest thing that works |
| LLM | Claude API via the `anthropic` SDK | Strong at grounded, cited writing |
| App | Streamlit | One file, fast to demo |
| Tests | pytest | Metrics and validators are pure functions |

## Target repository layout
```
portfolio-pulse/
├── CLAUDE.md                 # instructions for Claude Code
├── README.md
├── data/raw/                 # S0 output (committed, small, synthetic)
├── docs/
│   ├── architecture.md       # this file
│   ├── data_dictionary.md
│   ├── examples/             # S4 example briefs
│   └── img/                  # charts for the README
├── scripts/
│   ├── generate_dataset.py   # S0
│   ├── make_charts.py        # S1 chart
│   ├── ask_lessons.py        # S3 command line question
│   ├── make_brief.py         # S4 steering brief
│   └── list_alerts.py        # S2 alerts as Markdown
├── src/portfolio_pulse/
│   ├── data.py               # load and validate the CSV files
│   ├── health.py             # S1
│   ├── early_warning.py      # S2
│   ├── lessons_rag.py        # S3
│   ├── brief.py              # S4
│   ├── attention.py          # S5 attention list for the app
│   ├── export.py             # S5 Word export: brief and meeting minutes
│   └── citations.py          # citation validator used by S3 and S4
├── eval/                     # S3 test questions, runner and results
├── app/                      # S5 web app: streamlit_app.py, ui.py, views/ (one file per page)
├── .streamlit/               # app config and a secrets template (real secrets gitignored)
└── tests/
```
