# Delivery plan

The goal is a public, working portfolio project that shows three things to a hiring
manager in under two minutes: **portfolio analytics**, **responsible use of AI** and
**delivery discipline**. Design details are in [architecture.md](architecture.md).

Effort assumes about 4 to 6 hours a week alongside a full time job and a job search.

## Milestones

| # | Milestone | Target | Done when |
|---|---|---|---|
| M0 | S0 synthetic dataset | 22 Dec 2026 | ✅ Done |
| M1 | S1 portfolio health | 4 Jan 2027 | Metrics, tests and a portfolio chart in the README |
| M2 | S2 risk early warning | 11 Jan 2027 | Four alert rules, tests, alerts listed per programme |
| M3 | S3 lessons search (RAG) | 25 Jan 2027 | Answers cite lesson IDs; retrieval hit rate measured |
| M4 | S4 steering brief | 8 Feb 2027 | Brief generated with every sentence cited and validated |
| M5 | S5 web app and launch | 22 Feb 2027 | App deployed, demo GIF in README, LinkedIn post published |

**Showcase checkpoints:** pin the repository on the GitHub profile after M1; add it to
the CV and LinkedIn after M3; publish the LinkedIn post at M5.

## Before starting (one off)
- [ ] Python 3.11+ and a virtual environment (`python -m venv .venv`)
- [ ] Claude Code installed and working in the repository folder
- [ ] Git identity set on the laptop (`git config user.name`, `git config user.email`)
- [ ] Anthropic API key in the `ANTHROPIC_API_KEY` environment variable (needed from M3; never committed)
- [ ] A monthly spend limit set in the Anthropic Console (the project should cost a few dollars at most)

## M1 · S1 portfolio health
- [ ] `src/pmo_copilot/data.py`: load the six files, parse dates, check required columns
- [ ] `src/pmo_copilot/health.py`: schedule slip, cost performance, risk exposure, high risks, status trend
- [ ] `tests/test_health.py`: tests on small hand made tables with known answers
- [ ] `scripts/make_charts.py`: one portfolio chart saved to `docs/img/portfolio_health.png`
- [ ] README: add the chart and a short "what the data shows" paragraph
- [ ] `requirements.txt` with pinned versions

## M2 · S2 risk early warning
- [ ] `src/pmo_copilot/early_warning.py`: stale, severe and close, concentration, silent amber
- [ ] Each alert carries the rule name, the record IDs and the values that triggered it
- [ ] `tests/test_early_warning.py`: one test per rule, including a case that must not trigger
- [ ] README: example alert table

## M3 · S3 lessons search (RAG)
- [ ] Decide embeddings: local sentence-transformers (default) or an API
- [ ] `src/pmo_copilot/lessons_rag.py`: build index, retrieve top k, answer with Claude
- [ ] `src/pmo_copilot/citations.py`: extract cited IDs and check they exist
- [ ] `eval/questions.yaml`: 15 test questions, each with the lesson IDs it should find
- [ ] Report retrieval hit rate and citation validity in the README
- [ ] Prompt rule: answer only from retrieved lessons; say so when nothing is relevant

## M4 · S4 steering brief
- [ ] `src/pmo_copilot/brief.py`: build structured context from S1, S2 and S3
- [ ] Brief template: status, top risks, decisions needed, relevant lessons
- [ ] Validator rejects a brief with an unknown ID or a number not present in the context
- [ ] Example brief saved to `docs/examples/steering_brief_atlas.md`

## M5 · S5 web app and launch
- [ ] `app/streamlit_app.py`: dashboard, alerts, lessons chat, brief generator
- [ ] Deploy to Streamlit Community Cloud with the API key as a secret
- [ ] Demo GIF (under 30 seconds) at the top of the README
- [ ] Final README pass: problem, solution, architecture, results, how to run
- [ ] LinkedIn post and a CV bullet that link to the repository

## Risks
| Risk | Response |
|---|---|
| Job search and interviews take the available time | Keep milestones small; M1 alone is already worth showing |
| Scope creep (agents, extra features, fancy UI) | Nothing new before M5; ideas go to a "later" list |
| LLM invents facts or numbers | Citation and number validators in M3 and M4 block the output |
| API costs | Monthly spend limit; cache embeddings; small models for development |
| Looks like a toy | README tells a business story with metrics and real PMO vocabulary |
| Real company data leaks in | Synthetic data only, enforced in `CLAUDE.md` |

## Realistic scope call
At 4 to 6 hours a week, launch lands in late February. If interviews pile up in January,
finish M1 and pause without guilt: a pinned repository with a clear portfolio chart is
already a strong signal.

## Interview talking points
- **Design principle:** "I used AI only where judgement on unstructured text adds value,
  and kept every number deterministic and every claim traceable."
- **Why a workflow, not an agent:** a fixed pipeline is predictable, auditable and cheap;
  agents only earn their place when flexibility is worth the loss of control
  (Anthropic, *Building effective agents*).
- **Governance built in:** synthetic data only, validators for citations and numbers,
  spend limits, and a risk register for the project itself.
- **PMI vocabulary on purpose:** quality gates, risk register (probability × impact),
  change control and lessons learned, as in the PMBOK Guide.

## Later (not before M5)
- Monte Carlo schedule forecast per programme
- Lessons learned capture assistant (turn meeting notes into structured lessons)
- Export the steering brief to PowerPoint
