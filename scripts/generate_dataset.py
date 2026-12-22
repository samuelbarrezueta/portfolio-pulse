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

# Lesson templates: (earliest gate, category, title, lesson). A programme only learns a lesson
# once it has passed that gate. Placeholders are filled per programme with their own random
# stream, so every lesson reads differently.
LESSON_TEMPLATES = [
    ("QG1", "Supply chain", "Late {part} order cost {weeks} weeks",
     "On {name}, the {part} was ordered only after {gate} and supplier allocation added {weeks} weeks. "
     "Order long lead parts at risk as soon as the concept is frozen; a cancelled order costs far less than the delay."),
    ("QG3", "Supply chain", "Second source for the {part} protected the pilot run",
     "On {name}, qualifying a second {part} supplier in parallel felt expensive, but it kept the pilot run "
     "on plan when the main supplier went on allocation."),
    ("QG1", "Supply chain", "{part} price rise pushed the BOM over target",
     "On {name}, a {pct}% price increase on the {part} pushed the bill of materials above target during {gate}. "
     "Lock volume agreements for the top ten BOM items before design freeze."),
    ("QG2", "Supply chain", "Supplier changed the {part} without telling us",
     "A silent change to the {part} on {name} caused failures in validation and cost {weeks} weeks. "
     "Put a change notification clause in every supplier agreement and retest after any part change."),
    ("QG2", "Technical", "Thermal problem with the {part} found too late",
     "On {name}, climate chamber tests on validation units found the {part} overheating, which forced a board "
     "respin and {weeks} weeks of delay. Run thermal tests on the first prototypes, not the validation units."),
    ("QG1", "Technical", "SoC vendor software arrived late",
     "On {name}, the SoC vendor delivered the {part} driver {weeks} weeks after the promised date. Treat supplier "
     "software dates as risks, not commitments, and ask for a feature maturity matrix every two weeks."),
    ("QG2", "Technical", "Image tuning needed an unplanned extra round",
     "{name} needed an extra image quality tuning iteration before {gate} that nobody had planned. "
     "Reserve a tuning sprint for every new sensor or lens combination."),
    ("QG1", "Technical", "Early EMC scan found a weak margin",
     "A cheap pre compliance EMC scan on the first {name} prototypes found a weak margin on the {part} interface. "
     "It was fixed in the next board spin instead of after a failed formal test."),
    ("QG1", "Certification", "{cert} lab slot was the critical path",
     "On {name}, the external {cert} lab had no free slot for {weeks} weeks. Book lab slots at concept freeze: "
     "lab capacity, not test duration, drove the date."),
    ("QG1", "Certification", "{cert} standard update caught us off guard",
     "A revision of the {cert} requirements during {gate} on {name} meant {weeks} extra weeks of testing. "
     "Make one person responsible for watching standard updates and keep a buffer in the certification plan."),
    ("QG2", "Certification", "Late design change invalidated the {cert} pre test",
     "A small mechanical change to the {product} after {gate} invalidated the {cert} pre test results. "
     "Freeze certification relevant design items and route every change through the certification engineer."),
    ("QG0", "Resources", "Shared {role} became the bottleneck",
     "On {name}, the {role} was shared with two other programmes and became the bottleneck in {gate}. "
     "Agree priority rules for shared experts at programme start and make conflicts visible in the steering meeting."),
    ("QG0", "Resources", "Knowledge left with the {role}",
     "When the {role} left {name} during {gate}, key design decisions were not documented and recovery took "
     "{weeks} weeks. Pair people on critical topics and keep a decision log."),
    ("QG3", "Industrialisation", "Pilot run readiness was assumed, not checked",
     "On {name}, the manufacturing partner was not ready for the pilot run, which slipped {weeks} weeks. "
     "Hold a joint readiness review with the partner four weeks before every pilot run."),
    ("QG3", "Industrialisation", "Test fixture for the {part} came too late",
     "The end of line test fixture for the {part} on {name} was designed too late and delayed the pilot by "
     "{weeks} weeks. Start fixture design from frozen interface drawings, in parallel with design verification."),
    ("QG3", "Industrialisation", "First pilot run yield was only {yield_pct}%",
     "The first pilot run of the {product} reached only {yield_pct}% yield. Agree a yield learning plan with "
     "the manufacturing partner and budget for a second pilot run."),
    ("QG1", "Scope", "Late request for {feature} accepted without analysis",
     "On {name}, a late request for {feature} was accepted without an impact analysis and cost {weeks} weeks. "
     "Every scope change goes through change control with schedule, cost and risk impact, even when it looks small."),
    ("QG1", "Scope", "Unclear acceptance criteria for {feature}",
     "Acceptance criteria for {feature} on {name} were never written down, so validation in {gate} turned "
     "into a debate. Freeze acceptance criteria with Product Management before design starts."),
    ("QG0", "Governance", "{gate} decisions were not written down",
     "On {name}, the {gate} conditions were agreed verbally and three of them were forgotten. Record every gate "
     "decision with conditions, owners and due dates, and review open conditions at the next steering meeting."),
    ("QG0", "Governance", "Risk register was updated only before gates",
     "The {name} risk register was updated only before gate reviews, so the {part} risk grew unseen for "
     "{weeks} weeks. Review the top ten risks every week."),
    ("QG0", "Governance", "Change requests waited weeks for a decision",
     "On {name}, {count} change requests waited more than a month for a decision. Give the change board a fixed "
     "weekly slot and a decision deadline for every request."),
    ("QG0", "Communication", "Status was green until it was red",
     "{name} reported green for weeks and then jumped to red just before {gate}. Use trend arrows and confidence "
     "levels, not only a colour, and ask what would have to happen for the status to turn amber."),
    ("QG0", "Communication", "Supplier escalation went through too many layers",
     "An issue with the {part} on {name} took {weeks} weeks to reach the supplier's management. "
     "Agree an escalation path with every key supplier at kick off."),
    ("QG0", "Communication", "Steering committee heard about the problem too late",
     "The steering committee learned about the {part} problem on {name} only at {gate}. Send a one page brief "
     "every two weeks that lists the decisions needed, not only progress."),
]

# Size of the original 13-template list; the main random stream still draws from a list of
# this size so that every table except lessons stays identical to earlier versions.
_LEGACY_LESSON_TEMPLATE_COUNT = 13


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


def first_upper(text: str) -> str:
    """Capitalise only the first letter: 'image sensor price rise' -> 'Image sensor price rise'."""
    return text[:1].upper() + text[1:]


def fill(text: str, rng: random.Random, gate: str) -> str:
    return text.format(part=rng.choice(PARTS), cert=rng.choice(CERTS), role=rng.choice(ROLES[1:]),
                       feature=rng.choice(FEATURES), gate=gate)


def generate(seed: int, today: date) -> dict[str, list[dict]]:
    rng = random.Random(seed)
    review_rng = random.Random(f"reviews-{seed}")  # separate stream for risk review dates
    lesson_rng = random.Random(f"lessons-{seed}")  # separate stream for lesson texts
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

        # Lessons learned (free text, for the RAG part of the app). The main stream keeps its
        # original draws (count, impact, date); the text comes from the separate lesson stream.
        gate_codes = [g for g, _ in GATES]
        reached = gate_codes.index(current_gate)
        possible = [i for i, t in enumerate(LESSON_TEMPLATES) if gate_codes.index(t[0]) <= reached]
        n_lessons = rng.randint(5, 9)
        picks = lesson_rng.sample(possible, n_lessons)
        for pick in picks:
            lesson_n += 1
            rng.choice(range(_LEGACY_LESSON_TEMPLATE_COUNT))  # legacy draws, results unused
            rng.choice([g for g, _ in GATES])
            for _ in range(2):
                fill("", rng, "")
            impact = rng.choice(["Low", "Medium", "High"])
            recorded = start + timedelta(days=rng.randint(0, max(1, (today - start).days)))
            earliest, cat, title, body = LESSON_TEMPLATES[pick]
            phase = lesson_rng.choice(gate_codes[gate_codes.index(earliest):reached + 1])
            details = {
                "name": name, "product": product.lower(), "gate": phase,
                "part": lesson_rng.choice(PARTS), "cert": lesson_rng.choice(CERTS),
                "role": lesson_rng.choice(ROLES[1:]).lower(), "feature": lesson_rng.choice(FEATURES),
                "weeks": max(1, round(lesson_rng.gauss(2 + roughness * 10, 2))),
                "pct": lesson_rng.randint(5, 15), "yield_pct": lesson_rng.randint(60, 85),
                "count": lesson_rng.randint(3, 8),
            }
            lessons.append({
                "lesson_id": f"LL-{lesson_n:04d}", "programme_id": pid, "category": cat,
                "phase": phase, "title": first_upper(title.format(**details)),
                "lesson": body.format(**details),
                "impact": impact, "recorded_date": recorded.isoformat(),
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
