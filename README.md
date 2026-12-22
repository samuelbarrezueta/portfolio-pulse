# PMO Copilot

An AI assistant for project and portfolio governance in hardware product development.
It answers the questions a PMO lead asks every week: which programmes are slipping,
which risks are getting worse, what did we learn last time this happened, and what
should go to the steering committee.

> **All data in this repository is synthetic.** The company (Northwind Devices), the
> programmes, the people and every number are invented by `scripts/generate_dataset.py`.
> No real company data is used.

## Roadmap

| Stage | What | Status |
|---|---|---|
| S0 | Synthetic PMO dataset (programmes, gates, risks, changes, lessons, status reports) | ✅ Done |
| S1 | Portfolio health metrics: schedule slip, cost variance, risk exposure trend | Next |
| S2 | Risk early warning: flag risks whose score or age is drifting | Planned |
| S3 | Lessons learned search (RAG): ask a question, get the relevant past lessons with sources | Planned |
| S4 | Steering committee brief generated from the data, with every claim traced to a record | Planned |
| S5 | Simple web interface and evaluation of answer quality | Planned |

## Quick start

```bash
python scripts/generate_dataset.py          # writes CSV and JSONL files to data/raw/
python scripts/generate_dataset.py --seed 7 # a different but reproducible portfolio
```

Only the Python standard library is needed for S0.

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
