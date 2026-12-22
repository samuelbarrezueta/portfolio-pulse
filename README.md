# Portfolio Pulse

An AI assistant for project and portfolio governance in hardware product development.
It answers the questions a PMO lead asks every week: which programmes are slipping,
which risks are getting worse, what did we learn last time this happened, and what
should go to the steering committee.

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

## Roadmap

| Stage | What | Status |
|---|---|---|
| S0 | Synthetic PMO dataset (programmes, gates, risks, changes, lessons, status reports) | ✅ Done |
| S1 | Portfolio health metrics: schedule slip, cost burn ratio, risk exposure, status trend | ✅ Done |
| S2 | Risk early warning: stale, severe and close, concentration and silent amber alerts | ✅ Done |
| S3 | Lessons learned search (RAG): ask a question, get the relevant past lessons with sources | Next |
| S4 | Steering committee brief generated from the data, with every claim traced to a record | Planned |
| S5 | Simple web interface and evaluation of answer quality | Planned |

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python scripts/generate_dataset.py          # writes CSV and JSONL files to data/raw/
python scripts/generate_dataset.py --seed 7 # a different but reproducible portfolio
pytest                                      # run the tests
python scripts/make_charts.py               # redraw docs/img/portfolio_health.png
python scripts/list_alerts.py               # print the early warning alerts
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
