"""Evaluate S3 lessons search on eval/questions.yaml.

Usage:
    python eval/run_eval.py                # retrieval only: free, runs offline
    python eval/run_eval.py --with-claude  # also asks Claude (costs a few cents)

Metrics
- Retrieval hit rate: share of answerable questions with at least one expected lesson in
  the top k.
- Retrieval recall: share of all expected lessons found in the top k, averaged.
- Citation validity: share of answers whose cited IDs all exist and were retrieved.
- Answer hit rate: share of answerable questions whose answer cites an expected lesson.
- No-answer handling: share of unanswerable questions answered with "No relevant lessons
  found." and no citations.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

from portfolio_pulse.lessons_rag import (
    DEFAULT_K,
    MODEL,
    LessonIndex,
    SentenceTransformerEmbedder,
    answer_question,
    load_lessons,
)

HERE = Path(__file__).resolve().parent
QUESTIONS = HERE / "questions.yaml"
RESULTS = HERE / "results.json"
PRICE_PER_MTOK = {"claude-opus-5-6": (4.00, 20.00)}  # input, output in USD


def load_questions(path: Path = QUESTIONS) -> list[dict]:
    return yaml.safe_load(path.read_text())["questions"]


def retrieval_metrics(index: LessonIndex, questions: list[dict], k: int) -> dict:
    rows, hits, recalls = [], 0, []
    for q in questions:
        found = [h.lesson.lesson_id for h in index.search(q["question"], k=k)]
        expected = set(q["expected"])
        rows.append({"id": q["id"], "top_k": found, "expected": sorted(expected)})
        if expected:
            hit = bool(expected & set(found))
            hits += hit
            recalls.append(len(expected & set(found)) / len(expected))
    answerable = sum(1 for q in questions if q["expected"])
    return {"k": k, "answerable": answerable, "hit_rate": hits / answerable,
            "recall": sum(recalls) / len(recalls), "rows": rows}


def answer_metrics(index: LessonIndex, questions: list[dict], k: int, model: str) -> dict:
    answers, valid, hits, no_answer_ok, cost = [], 0, 0, 0, 0.0
    price_in, price_out = PRICE_PER_MTOK.get(model, (0.0, 0.0))
    for q in questions:
        a = answer_question(q["question"], index, k=k, model=model)
        expected = set(q["expected"])
        valid += a.citations.valid
        if expected:
            hits += bool(expected & set(a.citations.cited))
        else:
            no_answer_ok += a.is_no_answer and not a.citations.cited
        cost += (a.usage.get("input_tokens", 0) * price_in
                 + a.usage.get("output_tokens", 0) * price_out) / 1e6
        answers.append({"id": q["id"], **a.to_dict()})
    answerable = sum(1 for q in questions if q["expected"])
    unanswerable = len(questions) - answerable
    return {"model": model, "citation_validity": valid / len(questions),
            "answer_hit_rate": hits / answerable,
            "no_answer_handling": no_answer_ok / unanswerable if unanswerable else None,
            "cost_usd": round(cost, 4), "answers": answers}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--with-claude", action="store_true", help="also generate answers (paid)")
    p.add_argument("-k", type=int, default=DEFAULT_K)
    p.add_argument("--model", default=MODEL)
    a = p.parse_args()

    questions = load_questions()
    index = LessonIndex.build(load_lessons(), SentenceTransformerEmbedder())
    results = {"retrieval": retrieval_metrics(index, questions, a.k)}
    r = results["retrieval"]
    print(f"Retrieval (top {r['k']}): hit rate {r['hit_rate']:.0%}, recall {r['recall']:.0%} "
          f"on {r['answerable']} answerable questions")

    if a.with_claude:
        results["answers"] = answer_metrics(index, questions, a.k, a.model)
        m = results["answers"]
        nah = "n/a" if m["no_answer_handling"] is None else f"{m['no_answer_handling']:.0%}"
        print(f"Answers ({m['model']}): citation validity {m['citation_validity']:.0%}, "
              f"answer hit rate {m['answer_hit_rate']:.0%}, no-answer handling {nah}, "
              f"cost ${m['cost_usd']:.2f}")

    RESULTS.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n")
    print(f"details in {RESULTS.relative_to(Path.cwd()) if RESULTS.is_relative_to(Path.cwd()) else RESULTS}")


if __name__ == "__main__":
    main()
