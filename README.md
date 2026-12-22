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
gaps between narrative and data is the job of S2.

| Metric | Definition |
|---|---|
| Schedule slip | Forecast end minus baseline end, in days; also the slip of the next open gate |
| Cost burn ratio | Actual cost / (budget × share of baseline duration elapsed). Above 1.0 = spending faster than plan. A proxy, not earned value CPI |
| Risk exposure | Sum of probability × impact over Open and Mitigating risks |
| High risks | Open risks with a score of 15 or more |
| Status trend | Overall status at the start and end of the last four weekly reports |

All metrics are computed in plain Python ([health.py](src/portfolio_pulse/health.py)) and
covered by tests on small hand made tables with known answers.

## Roadmap

| Stage | What | Status |
|---|---|---|
| S0 | Synthetic PMO dataset (programmes, gates, risks, changes, lessons, status reports) | ✅ Done |
| S1 | Portfolio health metrics: schedule slip, cost burn ratio, risk exposure, status trend | ✅ Done |
| S2 | Risk early warning: flag risks whose score or age is drifting | Next |
| S3 | Lessons learned search (RAG): ask a question, get the relevant past lessons with sources | Planned |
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
