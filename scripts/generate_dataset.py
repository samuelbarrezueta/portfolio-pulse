"""Generate a fully synthetic PMO dataset for Portfolio Pulse.

Everything here is invented: company, programmes, people, numbers and text.
No real company data is used. The same seed always produces the same data.

Usage:
    python scripts/generate_dataset.py            # writes to data/raw/
    python scripts/generate_dataset.py --seed 7   # a different, still reproducible, dataset
"""
from __future__ import annotations

import argparse
import csv
import json
import random
from dataclasses import dataclass, asdict
from datetime import date, timedelta
from pathlib import Path

COMPANY = "Northwind Devices"  # fictional hardware company

GATES = [
    ("QG0", "Idea approved"),
    ("QG1", "Concept frozen"),
    ("QG2", "Design verified"),
    ("QG3", "Product validated"),
    ("QG4", "Ready for serial production"),
    ("QG5", "Launch and handover"),
]

WORKSTREAMS = ["Hardware", "Firmware", "Software", "Mechanics", "Industrialisation",
               "Quality", "Purchasing", "Certification"]

ROLES = ["Programme Manager", "Hardware Lead", "Firmware Lead", "Software Lead",
         "Mechanical Lead", "Industrialisation Lead", "Quality Lead", "Purchasing Lead",
         "Certification Engineer", "Product Manager"]

PROGRAMMES = [
    # code, name, product, budget k EUR, months, risk appetite (higher = rougher programme)
    ("ATL", "Atlas", "Outdoor PTZ camera", 4200, 26, 0.55),
    ("BOR", "Boreal", "Thermal bullet camera", 2600, 20, 0.35),
    ("CIR", "Cirrus", "Indoor dome camera", 1500, 14, 0.20),
    ("DEL", "Delta", "Video analytics edge box", 1900, 18, 0.45),
    ("EMB", "Ember", "Explosion proof camera", 3100, 24, 0.65),
    ("FJO", "Fjord", "Camera platform refresh (SoC change)", 3600, 22, 0.50),
]

RISK_TEMPLATES = {
    "Supply chain": [
        ("Long lead time on {part} may delay {gate}",
         "Place early buy order and qualify a second source"),
        ("Single source for {part} exposes the programme to allocation",
         "Run second source qualification in parallel"),
        ("Price increase on {part} could push BOM cost above target",
         "Negotiate volume agreement and review design to cost options"),
    ],
    "Technical": [
        ("Thermal performance of {part} not yet proven at maximum ambient",
         "Add thermal simulation and an early climate chamber test"),
        ("Driver maturity for the {part} from the supplier is below plan",
         "Weekly technical sync with the supplier and a fallback feature scope"),
        ("Image quality tuning may need an extra iteration",
         "Reserve a tuning sprint before {gate}"),
        ("EMC margin on the {part} interface is unknown",
         "Run a pre compliance EMC scan on the first prototypes"),
    ],
    "Certification": [
        ("{cert} test slot at the external lab is not yet booked",
         "Book the lab slot now with a provisional date"),
        ("Change in {cert} requirements may need extra testing",
         "Monitor the standard update and add a buffer to the plan"),
    ],
    "Resources": [
        ("Key {role} is shared with another programme",
         "Agree priority rules with the resource owner"),
        ("Loss of knowledge if the {role} leaves",
         "Pair work and document critical decisions"),
    ],
    "Industrialisation": [
        ("Manufacturing partner not ready for the pilot run before {gate}",
         "Joint readiness review four weeks before the pilot"),
        ("Test fixture for {part} may not be ready for the pilot",
         "Start fixture design from frozen interface drawings"),
        ("Yield on the first pilot run may be below target",
         "Define a yield learning plan with the manufacturing partner"),
    ],
    "Scope": [
        ("Late customer request for {feature} may change the scope",
         "Route through change control with impact analysis"),
        ("Unclear acceptance criteria for {feature}",
         "Workshop with Product Management to freeze criteria"),
    ],
}

PARTS = ["image sensor", "SoC", "PoE controller", "IR illuminator", "lens module",
         "housing", "heater", "memory", "pan tilt motor", "main board"]
CERTS = ["UL", "CE", "ATEX", "IP67", "IK10", "FCC"]
FEATURES = ["edge analytics", "a new streaming profile", "dual network ports",
            "a new mounting option", "cloud onboarding", "audio support"]

LESSON_TEMPLATES = [
    ("Supply chain", "Ordering {part} only after {gate} cost us weeks",
     "Order long lead parts at risk as soon as the concept is frozen; the cost of a cancelled order was far below the cost of the delay."),
    ("Supply chain", "Second source for {part} saved the pilot run",
     "Qualifying a second source in parallel felt expensive, but it protected the pilot when the main supplier went on allocation."),
    ("Technical", "Climate chamber testing found the {part} issue too late",
     "Run thermal tests on the first prototypes, not the validation units. Late thermal findings forced a board respin."),
    ("Technical", "SoC supplier roadmap was more optimistic than reality",
     "Treat supplier software dates as risks, not commitments. Ask for a feature maturity matrix every two weeks."),
    ("Certification", "{cert} lab slot was the critical path",
     "Book external lab slots at concept freeze. Lab capacity, not test duration, drove the date."),
    ("Certification", "Pre compliance scans paid for themselves",
     "A cheap pre compliance EMC scan on early prototypes avoided a failed formal test."),
    ("Resources", "Shared {role} became a bottleneck",
     "Agree priority rules for shared experts at programme start, and make conflicts visible in the steering meeting."),
    ("Industrialisation", "Pilot run readiness was assumed, not checked",
     "Hold a joint readiness review with the manufacturing partner four weeks before every pilot run."),
    ("Industrialisation", "Test fixture design started too late",
     "Start test fixture design from frozen interface drawings, in parallel with the design verification phase."),
    ("Scope", "Late scope change on {feature} was accepted without impact analysis",
     "Every scope change goes through change control with a schedule, cost and risk impact, even when it looks small."),
    ("Governance", "Gate review decisions were not written down",
     "Record every gate decision with conditions, owners and due dates, and review open conditions at the next steering meeting."),
    ("Governance", "Risk register was updated only before gate reviews",
     "Review the top ten risks every week. A register updated only for gates hides how risks really evolve."),
    ("Communication", "Status reports were green until they were red",
     "Use trend arrows and confidence levels, not only a colour. Ask what would have to happen for the status to turn amber."),
]


@dataclass
class Programme:
    programme_id: str
    name: str
    product: str
    company: str
    programme_manager: str
    budget_keur: int
    planned_start: str
    planned_end: str
    forecast_end: str
    actual_cost_keur: int
    status: str
    current_gate: str


def fake_person(rng: random.Random) -> str:
    first = ["Ana", "Bruno", "Carla", "Diogo", "Eva", "Filipe", "Greta", "Hugo", "Ines", "Jonas",
             "Klara", "Luis", "Marta", "Nuno", "Olga", "Pedro", "Rita", "Sven", "Tiago", "Vera"]
    last = ["Almeida", "Berg", "Costa", "Dias", "Eriksen", "Ferreira", "Gomes", "Hansen", "Iversen",
            "Jensen", "Lopes", "Moreira", "Nilsen", "Oliveira", "Pinto", "Rocha", "Silva", "Teixeira"]
    return f"{rng.choice(first)} {rng.choice(last)}"


def fill(text: str, rng: random.Random, gate: str) -> str:
    return text.format(part=rng.choice(PARTS), cert=rng.choice(CERTS), role=rng.choice(ROLES[1:]),
                       feature=rng.choice(FEATURES), gate=gate)


def generate(seed: int, today: date) -> dict[str, list[dict]]:
    rng = random.Random(seed)
    review_rng = random.Random(f"reviews-{seed}")  # separate stream for risk review dates
    programmes, gates, risks, changes, lessons, reports = [], [], [], [], [], []
    risk_n = change_n = lesson_n = 0

    for code, name, product, budget, months, roughness in PROGRAMMES:
        pid = f"PRG-{code}"
        start = today - timedelta(days=rng.randint(120, 520))
        planned_end = start + timedelta(days=months * 30)
        # Rougher programmes slip more and spend more. The end-date slip comes from the
        # gate drift below (forecast_end = QG5 forecast); this draw is kept only so the
        # random stream, and therefore every other value in the dataset, stays unchanged.
        rng.gauss(roughness * 90, 20)
        cost_factor = rng.gauss(1 + roughness * 0.12, 0.03)

        # Gate plan spread across the programme
        gate_fracs = [0.0, 0.15, 0.40, 0.65, 0.85, 1.0]
        current_gate = "QG0"
        drift = 0
        forecast_end = planned_end
        for (gcode, gname), frac in zip(GATES, gate_fracs):
            planned = start + timedelta(days=int(frac * months * 30))
            drift += int(max(0, rng.gauss(roughness * 25, 10))) if frac > 0 else 0
            forecast = planned + timedelta(days=drift)
            forecast_end = forecast  # the last gate (QG5) is the end of the programme
            if forecast <= today:
                outcome = rng.choices(["Passed", "Passed with conditions", "Failed then passed"],
                                      weights=[1 - roughness, roughness * 0.8, roughness * 0.2])[0]
                actual, status = forecast.isoformat(), outcome
                current_gate = gcode
            else:
                actual, status = "", "Planned"
            gates.append({"programme_id": pid, "gate": gcode, "gate_name": gname,
                          "planned_date": planned.isoformat(), "forecast_date": forecast.isoformat(),
                          "actual_date": actual, "outcome": status,
                          "slip_days": (forecast - planned).days})

        elapsed = min(1.0, (today - start).days / (months * 30))
        actual_cost = int(budget * elapsed * cost_factor)
        status = "Green" if roughness < 0.3 else ("Amber" if roughness < 0.6 else "Red")
        programmes.append(asdict(Programme(
            pid, name, product, COMPANY, fake_person(rng), budget, start.isoformat(),
            planned_end.isoformat(), forecast_end.isoformat(),
            actual_cost, status, current_gate)))

        # Risks: rougher programmes carry more and bigger risks
        for _ in range(int(14 + roughness * 22)):
            risk_n += 1
            cat = rng.choice(list(RISK_TEMPLATES))
            title, mitigation = rng.choice(RISK_TEMPLATES[cat])
            gate = rng.choice([g for g, _ in GATES[1:]])
            prob = min(5, max(1, round(rng.gauss(2 + roughness * 2, 1))))
            impact = min(5, max(1, round(rng.gauss(2.5 + roughness * 1.5, 1))))
            raised = start + timedelta(days=rng.randint(0, max(1, (today - start).days)))
            closed = rng.random() < 0.35
            # Draw in the original order so the main random stream is unchanged.
            title_text, mitigation_text = fill(title, rng, gate), fill(mitigation, rng, gate)
            owner = rng.choice(ROLES[1:])
            closed_after = rng.randint(0, 60)
            risk_status = "Closed" if closed else rng.choice(["Open", "Open", "Mitigating"])
            if risk_status == "Closed":
                last_review = min(raised + timedelta(days=closed_after), today)
            else:
                # Active risks: rougher programmes review less often (mean gap 10 to 21 days)
                gap = int(review_rng.expovariate(1 / (5 + roughness * 25)))
                last_review = max(raised, today - timedelta(days=gap))
            risks.append({
                "risk_id": f"R-{risk_n:04d}", "programme_id": pid, "category": cat,
                "title": title_text, "mitigation": mitigation_text,
                "probability": prob, "impact": impact, "score": prob * impact,
                "owner_role": owner, "raised_date": raised.isoformat(),
                "last_review_date": last_review.isoformat(),
                "status": risk_status,
                "linked_gate": gate,
            })

        # Change requests
        for _ in range(int(3 + roughness * 8)):
            change_n += 1
            feature = rng.choice(FEATURES)
            days = int(max(0, rng.gauss(roughness * 30, 12)))
            changes.append({
                "change_id": f"CR-{change_n:04d}", "programme_id": pid,
                "title": f"Add {feature}", "requested_by": rng.choice(["Customer", "Product Management", "Sales", "Quality"]),
                "schedule_impact_days": days, "cost_impact_keur": int(max(0, rng.gauss(roughness * 60, 25))),
                "decision": rng.choice(["Approved", "Approved", "Rejected", "Deferred", "Pending"]),
                "raised_date": (start + timedelta(days=rng.randint(30, max(31, (today - start).days)))).isoformat(),
            })

        # Lessons learned (free text, for the RAG part of the app)
        for _ in range(rng.randint(5, 9)):
            lesson_n += 1
            cat, title, body = rng.choice(LESSON_TEMPLATES)
            gate = rng.choice([g for g, _ in GATES])
            lessons.append({
                "lesson_id": f"LL-{lesson_n:04d}", "programme_id": pid, "category": cat,
                "phase": gate, "title": fill(title, rng, gate), "lesson": fill(body, rng, gate),
                "impact": rng.choice(["Low", "Medium", "High"]),
                "recorded_date": (start + timedelta(days=rng.randint(0, max(1, (today - start).days)))).isoformat(),
            })

        # Weekly status reports for the last 12 weeks
        colour = status
        for w in range(12, 0, -1):
            week = today - timedelta(weeks=w)
            if rng.random() < roughness * 0.25:
                colour = rng.choice(["Green", "Amber", "Red"])
            reports.append({
                "programme_id": pid, "week_ending": week.isoformat(), "overall": colour,
                "schedule": rng.choice([colour, colour, "Amber"]), "cost": rng.choice([colour, "Green"]),
                "summary": f"{name}: {rng.choice(['steady progress', 'progress slower than plan', 'recovery actions running', 'waiting on supplier input'])} "
                           f"on {rng.choice(WORKSTREAMS).lower()}; next milestone {current_gate} follow up.",
            })

    return {"programmes": programmes, "gates": gates, "risks": risks,
            "changes": changes, "lessons": lessons, "status_reports": reports}


def write(data: dict[str, list[dict]], out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for name, rows in data.items():
        with open(out / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    # Lessons also as JSONL, ready for embedding in the RAG step
    with open(out / "lessons.jsonl", "w", encoding="utf-8") as f:
        for row in data["lessons"]:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--today", type=date.fromisoformat, default=date(2026, 12, 1),
                   help="Reference date, fixed by default so the dataset is reproducible")
    p.add_argument("--out", type=Path, default=Path(__file__).resolve().parents[1] / "data" / "raw")
    a = p.parse_args()
    data = generate(a.seed, a.today)
    write(data, a.out)
    for k, v in data.items():
        print(f"{k:15s} {len(v):4d} rows")


if __name__ == "__main__":
    main()
