# Portfolio Pulse

An AI assistant for project and portfolio governance in hardware product development.
It answers the questions a PMO lead asks every week: which programmes are slipping,
which risks are getting worse, what did we learn last time this happened, and what
should go to the steering committee.

![Portfolio Pulse demo: portfolio dashboard, early warning alerts, lessons search and steering brief](docs/img/demo.gif)

**Numbers by code. Words by AI. Every claim traced to a record.** Python computes every
metric and alert; Claude only writes text from facts it is given, cites a record for each
claim, and code checks the citations, numbers and dates before anything is shown.

> **All data in this repository is synthetic.** The company (Northwind Devices), the
> programmes, the people and every number are invented by `scripts/generate_dataset.py`.
> No real company data is used.

## Portfolio health (S1)

![Portfolio health: schedule slip against cost burn ratio, bubble area is risk exposure](docs/img/portfolio_health.png)

**What the data shows.** As of 1 December 2026, all six programmes are forecast to finish
late, by 34 to 106 days. Fjord, the SoC platform refresh, is furthest behind at 106 days.
The portfolio has spent 7,780 kEUR against a time-phased budget of 7,360 kEUR, a cost burn
ratio of 1.06; only Boreal is spending below pace. Twelve open risks score 15 or more.
The colours do not always match the numbers. Ember is rated Red, but its last six weekly
reports were Green. Fjord has reported Red for five weeks and is still rated Amber.
Cirrus closed its last gate as Green, 34 days late and 4% over budget. Catching these
gaps between narrative and data is the job of S2, below.

| Metric | Definition |
|---|---|
| Schedule slip | Forecast end minus baseline end, in days; also the slip of the next open gate |
| Cost burn ratio | Actual cost / (budget × share of baseline duration elapsed). Above 1.0 = spending faster than plan. A proxy, not earned value CPI |
| Risk exposure | Sum of probability × impact over Open and Mitigating risks |
| High risks | Open risks with a score of 15 or more |
| Status trend | Overall status at the start and end of the last four weekly reports |

All metrics are computed in plain Python ([health.py](src/portfolio_pulse/health.py)) and
covered by tests on small hand made tables with known answers.

## Risk early warning (S2)

Four deterministic rules flag risks that are getting worse. Every alert names the rule, the
risk IDs that triggered it and the values behind it, so it can be traced back to the register.

| Rule | Fires when |
|---|---|
| Stale | An Open or Mitigating risk has not been reviewed for more than 30 days |
| Severe and close | An Open or Mitigating risk scores 15 or more and threatens the next open gate |
| Concentration | One category holds more than 40% of a programme's risk exposure |
| Silent amber | The latest weekly report is Green while high risks are open |

**What the alerts show.** The rules raise 22 alerts across the portfolio. Ember stands out
with 7: its latest report is Green while two high risks are open, three severe risks
threaten its next gate, QG2, and one of them (R-0104) has not been reviewed for 61 days.
No programme has a concentrated risk profile today; Fjord comes closest, with 39.9% of its
exposure in Scope risks, just under the threshold.

| programme_id | name | stale | severe_and_close | concentration | silent_amber | total |
|---|---|---|---|---|---|---|
| PRG-ATL | Atlas | 2 | 1 | 0 | 0 | 3 |
| PRG-BOR | Boreal | 1 | 1 | 0 | 0 | 2 |
| PRG-CIR | Cirrus | 1 | 0 | 0 | 0 | 1 |
| PRG-DEL | Delta | 4 | 0 | 0 | 0 | 4 |
| PRG-EMB | Ember | 3 | 3 | 0 | 1 | 7 |
| PRG-FJO | Fjord | 4 | 1 | 0 | 0 | 5 |

Ember's alerts in full:

| rule | record_ids | detail |
|---|---|---|
| stale | R-0092 | R-0092 not reviewed for 66 days |
| stale | R-0093 | R-0093 not reviewed for 36 days |
| stale | R-0104 | R-0104 not reviewed for 61 days |
| severe_and_close | R-0095 | R-0095 scores 15 and threatens QG2, the next gate, in 79 days |
| severe_and_close | R-0096 | R-0096 scores 15 and threatens QG2, the next gate, in 79 days |
| severe_and_close | R-0104 | R-0104 scores 15 and threatens QG2, the next gate, in 79 days |
| silent_amber | R-0095, R-0096 | reported Green on 2026-11-24 with 2 high risks open |

Code: [early_warning.py](src/portfolio_pulse/early_warning.py). Regenerate these tables with
`python scripts/list_alerts.py`.

## Lessons search (S3)

Ask a question in plain English and get an answer built **only** from past lessons learned,
with every sentence citing the lesson it comes from.

1. **Find:** a small local model ([all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2))
   turns each lesson into a vector; the five lessons closest in meaning to the question
   are retrieved. Free, offline, vectors cached on disk.
2. **Answer:** Claude (Opus 5.6) gets only those five lessons and must cite each claim as
   `[LL-0001]`, copy numbers as written, and reply "No relevant lessons found." when none fits.
3. **Check:** [citations.py](src/portfolio_pulse/citations.py) rejects any cited ID that does
   not exist or was not among the retrieved lessons. The same checker will guard the S4 brief.

**Results** on 15 test questions ([eval/questions.yaml](eval/questions.yaml)), 13 with known
right lessons and 2 that no lesson can answer:

| Metric | Result |
|---|---|
| Retrieval hit rate: a right lesson in the top 5 | 85% (11 of 13) |
| Retrieval recall: share of all right lessons found | 75% |
| Citation validity: every cited ID real and retrieved | 100% (15 of 15) |
| Answer hit rate: answer cites a right lesson | 85% (11 of 13) |
| No-answer handling: says so when nothing is relevant | 100% (2 of 2) |
| Cost of the full run with Claude Opus 5.6 | $0.10 |

The two misses are retrieval misses: "late feature requests" and "reports that look fine
until they are not" were worded too differently from the lessons for the small search model.
In both cases Claude said the retrieved lessons did not cover the question instead of
inventing an answer. Full answers are in [eval/results.json](eval/results.json).

Example (question 12):

> **Component prices went up and the product cost is now above target. Any lessons?**
> Yes, two programmes had the same problem during QG1. On Boreal, a 5% price increase on the
> main board pushed the bill of materials above target [LL-0014]. On Delta, an 8% price
> increase on the IR illuminator did the same [LL-0028]. Both lessons recommend locking volume
> agreements for the top ten BOM items before design freeze [LL-0014][LL-0028].

## Steering brief (S4)

A one-page brief for the steering committee, per programme or for the whole portfolio,
written by Claude and **checked sentence by sentence by code**.

1. **Facts by code:** [brief.py](src/portfolio_pulse/brief.py) builds a fact sheet from S1
   metrics, S2 alerts, S3 lessons and the change register. Every number is computed and
   rounded in Python. The *decisions needed* are chosen by code too: pending change
   requests, severe risks threatening the next gate, a status that contradicts the data,
   and risks nobody has reviewed.
2. **Words by Claude:** Opus 5.6 writes four sections (status, top risks, decisions needed,
   relevant lessons) from the fact sheet alone.
3. **Checked before anyone sees it:** the brief is rejected if a section is missing, a
   sentence cites no record, a cited ID is unknown or not in the fact sheet, or a number or
   date does not appear in the fact sheet. Claude gets the list of problems and one retry;
   a second failure means no brief, only the problems.

Example briefs, all accepted on the first draft (about 4 cents each):
[Atlas](docs/examples/steering_brief_atlas.md) ·
[Ember](docs/examples/steering_brief_ember.md) ·
[Portfolio](docs/examples/steering_brief_portfolio.md)

From the Atlas brief:

> - Will the committee approve or reject "Add audio support" from Product Management,
>   pending for 417 days, with an impact of 13 days and 17 kEUR [CR-0003]?

**What the checker does not catch:** it proves every fact is traceable, not that every
judgement is right. A word like "highest" or "stayed" is not verified by code, so the
brief still needs a human read before it goes to the committee.

## Web app (S5)

`streamlit run app/streamlit_app.py` opens an app organised the way a PMO works, from the
portfolio down to a single risk:

| Page | What it shows |
|---|---|
| Overview | A 60-second guided tour for first-time visitors, headline numbers with how each is calculated, programmes worst first (click one to open it) and what needs attention this week: statuses to confirm, severe risks near a gate, change requests waiting, overdue reviews |
| Programmes | Status and 12 weeks of reports, a quality gate timeline (plan vs actual and forecast), its attention items, risks, change requests and weekly reports |
| Risk register | A clickable 5 × 5 probability × impact heat map, filters and every risk; click one for its detail, the alerts on it and similar past lessons |
| Steering meeting | The attention list as the meeting agenda: record each decision, owner, due date and note, then download the minutes as Word |
| Ask the lessons | Cited answers from past lessons |
| Steering brief | The checked brief, with every cited record one click away, downloadable as Word |

The attention list is chosen by code ([attention.py](src/portfolio_pulse/attention.py)), with
the same rules as the decisions in the S4 brief. Programme and risk pages have their own
address (for example `/risks?risk=R-0104`), so a link can be shared.

**Fast start:** the vectors of every text the app already knows (lessons, example questions,
each risk's "similar lessons" query, the brief queries) are stored in
`data/embeddings/vectors.npz`, built by `scripts/build_embeddings.py`. The embedding model
only loads when a visitor types a question of their own; a test fails if the stored vectors
fall out of date with the data.

**Public by default, live AI by password.** Without a password the app shows everything
that code computes (metrics, alerts, lesson search results) plus the pre-generated Claude
answers and briefs from this repository, so a visitor costs nothing. Entering the password
turns on live Claude calls, capped at 20 per session and 60 per day for the whole server
(about $2.40), so reloading the page cannot run up the bill. The password and the API key are
Streamlit secrets, never in the repository; see
[.streamlit/secrets.toml.example](.streamlit/secrets.toml.example).

**Deploying to Streamlit Community Cloud:** create an app from this repository with
`app/streamlit_app.py` as the main file, then paste `ANTHROPIC_API_KEY` and `APP_PASSWORD`
into the app's Secrets. `requirements.txt` installs CPU-only PyTorch, which is all the
embedding model needs.

The demo GIF above is recorded by [scripts/make_demo_gif.py](scripts/make_demo_gif.py), which
starts the app and drives it with a headless browser (Playwright), using only the free examples.

## Roadmap

| Stage | What | Status |
|---|---|---|
| S0 | Synthetic PMO dataset (programmes, gates, risks, changes, lessons, status reports) | ✅ Done |
| S1 | Portfolio health metrics: schedule slip, cost burn ratio, risk exposure, status trend | ✅ Done |
| S2 | Risk early warning: stale, severe and close, concentration and silent amber alerts | ✅ Done |
| S3 | Lessons learned search (RAG): ask a question, get an answer that cites past lessons | ✅ Done |
| S4 | Steering committee brief generated from the data, with every claim traced to a record | ✅ Done |
| S5 | Web app: dashboard, alerts, lessons search and brief, public examples with password-gated live AI | ✅ Done |

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python scripts/generate_dataset.py          # writes CSV and JSONL files to data/raw/
python scripts/generate_dataset.py --seed 7 # a different but reproducible portfolio
pytest                                      # run the tests
python scripts/make_charts.py               # redraw docs/img/portfolio_health.png
python scripts/list_alerts.py               # print the early warning alerts

# S3 lessons search needs Claude credentials:
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
python scripts/ask_lessons.py "How early should we book certification labs?"
python eval/run_eval.py                     # search quality only (free)
python eval/run_eval.py --with-claude       # full evaluation (about $0.10)
python scripts/make_brief.py PRG-ATL         # steering brief for Atlas (about $0.04)
python scripts/make_brief.py portfolio --facts   # the fact sheet only (free)

python scripts/build_embeddings.py          # store search vectors for a fast app start
streamlit run app/streamlit_app.py          # the web app (S5)
pip install -r requirements-dev.txt && python -m playwright install chromium
python scripts/make_demo_gif.py             # re-record docs/img/demo.gif (free)
```

Python 3.11 or later. The dataset generator needs only the standard library.

## The dataset

Six fictional camera and edge device programmes, each with its own "roughness":
calmer programmes slip less, carry fewer and smaller risks and stay closer to budget.
That makes the portfolio realistic enough to analyse, with a clear story to find.

| File | Rows (seed 42) | Content |
|---|---|---|
| `programmes.csv` | 6 | Budget, plan, forecast, cost to date, status, current gate |
| `gates.csv` | 36 | Quality gates QG0 to QG5 with planned, forecast and actual dates |
| `risks.csv` | ~140 | Risk register: category, probability, impact, score, owner role, mitigation |
| `changes.csv` | ~37 | Change requests with schedule and cost impact and decision |
| `lessons.csv` / `lessons.jsonl` | ~42 | Lessons learned in free text, ready for embedding |
| `status_reports.csv` | 72 | Twelve weeks of status per programme |

See [docs/data_dictionary.md](docs/data_dictionary.md) for every field and [docs/architecture.md](docs/architecture.md) for the design and [docs/plan.md](docs/plan.md) for the delivery plan.

## Why this project

I am a PMP, PMI RMP and PMI ACP certified programme manager with ten years in hardware
and firmware product development. This project applies what I learned in my Executive
Master in Business Analytics and AI (Porto Business School) to the governance problems
I deal with every day.
