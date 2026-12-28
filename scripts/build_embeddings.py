"""Compute in advance every embedding the app needs and save data/embeddings/vectors.npz.

Covers the lessons, the example questions, the "similar lessons" query of every risk and
the lesson queries of every steering brief. With this file the app shows all of that
without loading the embedding model; it loads the model only for a visitor's own question.
Run again after regenerating the dataset.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import yaml

from portfolio_pulse.brief import portfolio_context, programme_context
from portfolio_pulse.data import load_all
from portfolio_pulse.lessons_rag import (
    EMBEDDING_MODEL,
    STORED_VECTORS,
    LessonIndex,
    SentenceTransformerEmbedder,
    load_lessons,
    save_vectors,
)

ROOT = Path(__file__).resolve().parents[1]


class RecordingEmbedder:
    """The real model, remembering every text it embeds."""

    def __init__(self) -> None:
        self.name = EMBEDDING_MODEL
        self._model = SentenceTransformerEmbedder()
        self.seen: dict[str, np.ndarray] = {}

    def encode(self, texts: list[str]) -> np.ndarray:
        new = [t for t in dict.fromkeys(texts) if t not in self.seen]
        if new:
            self.seen.update(zip(new, self._model.encode(new)))
        return np.stack([self.seen[t] for t in texts])


def risk_query(title: str, mitigation: str) -> str:
    """Must match the query the app's risk card uses (app/ui.py)."""
    return f"{title}. {mitigation}"


def main() -> None:
    recorder = RecordingEmbedder()
    index = LessonIndex.build(load_lessons(), recorder, cache_dir=None)
    data = load_all()

    questions = [q["question"] for q in yaml.safe_load(
        (ROOT / "eval" / "questions.yaml").read_text())["questions"]]
    results = ROOT / "eval" / "results.json"
    if results.exists():
        questions += [a["question"] for a in json.loads(results.read_text())
                      .get("answers", {}).get("answers", [])]
    for q in questions:
        index.search(q)
    for _, r in data["risks"].iterrows():
        index.search(risk_query(r["title"], r["mitigation"]))
    for pid in data["programmes"]["programme_id"]:
        programme_context(data, pid, index)
    portfolio_context(data, index)

    texts = list(recorder.seen)
    save_vectors(STORED_VECTORS, texts, np.stack([recorder.seen[t] for t in texts]),
                 EMBEDDING_MODEL)
    size = STORED_VECTORS.stat().st_size / 1e3
    print(f"Saved {len(texts)} vectors to {STORED_VECTORS.relative_to(ROOT)} ({size:.0f} kB)")


if __name__ == "__main__":
    main()
