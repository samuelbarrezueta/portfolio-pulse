"""Tests for S3 lessons search, offline: a fake embedder and a fake Claude client."""
from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import yaml

from portfolio_pulse.lessons_rag import (
    NO_ANSWER,
    Lesson,
    LessonIndex,
    answer_question,
    build_prompt,
    load_lessons,
)

VOCAB = ["order", "supplier", "lab", "certification", "risk", "register", "pilot", "yield"]


class WordEmbedder:
    """Counts vocabulary words: enough to make search results predictable in tests."""

    name = "test-words"

    def __init__(self):
        self.calls = 0

    def encode(self, texts):
        self.calls += 1
        return np.array([[len(re.findall(rf"\b{w}\w*", t.lower())) + 1e-3 * i
                          for i, w in enumerate(VOCAB)] for t in texts], dtype=float)


def lesson(i, category, text, phase="QG1"):
    return Lesson(f"LL-{i:04d}", "PRG-ATL", category, phase, f"Title {i}", text, "High",
                  "2026-01-01")


LESSONS = [
    lesson(1, "Supply chain", "Order long lead parts early; the supplier order took weeks."),
    lesson(2, "Certification", "Book the certification lab early; lab capacity drove the date."),
    lesson(3, "Governance", "Review the risk register every week, not only before gates."),
    lesson(4, "Industrialisation", "The pilot run yield was low; plan a second pilot.", "QG3"),
]


class FakeClient:
    """Mimics client.beta.messages.create and records what it was sent."""

    def __init__(self, text="", stop_reason="end_turn"):
        self.sent = []
        self._text, self._stop = text, stop_reason
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.sent.append(kwargs)
        return SimpleNamespace(
            content=[SimpleNamespace(type="thinking", thinking=""),
                     SimpleNamespace(type="text", text=self._text)],
            stop_reason=self._stop,
            usage=SimpleNamespace(input_tokens=1000, output_tokens=100))


def index(tmp_path=None):
    return LessonIndex.build(LESSONS, WordEmbedder(), cache_dir=tmp_path)


def test_search_ranks_the_matching_lesson_first():
    hits = index().search("Which supplier order was late?", k=2)
    assert [h.lesson.lesson_id for h in hits][0] == "LL-0001"
    assert len(hits) == 2
    assert hits[0].score >= hits[1].score


def test_search_filters_by_category_and_phase():
    idx = index()
    assert [h.lesson.lesson_id for h in idx.search("anything", category="Certification")] == [
        "LL-0002"]
    assert [h.lesson.lesson_id for h in idx.search("anything", phase="QG3")] == ["LL-0004"]
    assert idx.search("anything", category="Scope") == []


def test_vectors_are_cached_on_disk(tmp_path):
    first = WordEmbedder()
    LessonIndex.build(LESSONS, first, cache_dir=tmp_path)
    second = WordEmbedder()
    LessonIndex.build(LESSONS, second, cache_dir=tmp_path)
    assert first.calls == 1 and second.calls == 0
    assert len(list(tmp_path.glob("lesson_vectors_*.npy"))) == 1


def test_prompt_contains_only_the_retrieved_lessons_with_ids():
    hits = index().search("risk register", k=1)
    prompt = build_prompt("How often?", hits)
    assert 'id="LL-0003"' in prompt and "LL-0001" not in prompt
    assert prompt.endswith("Question: How often?")


def test_answer_with_valid_citations_is_grounded():
    client = FakeClient("Review the register weekly [LL-0003].")
    answer = answer_question("How often should the risk register be reviewed?", index(),
                             client=client, k=2)
    assert answer.grounded and answer.citations.cited == ("LL-0003",)
    sent = client.sent[0]
    assert sent["model"] == "claude-opus-5-6"
    assert sent["fallbacks"] == "default"
    assert "LL-0003" in sent["messages"][0]["content"]


def test_answer_citing_a_lesson_it_was_not_given_is_not_grounded():
    client = FakeClient("Order early [LL-0001]. Also [LL-0099].")
    answer = answer_question("risk register review", index(), client=client, k=1)
    assert not answer.grounded
    assert answer.citations.unknown == ("LL-0099",)
    assert answer.citations.outside_context == ("LL-0001",)


def test_answer_without_any_citation_is_not_grounded():
    answer = answer_question("risk register", index(), client=FakeClient("Just do it."))
    assert answer.citations.valid and not answer.grounded


def test_no_answer_sentence_is_grounded():
    answer = answer_question("GDPR policy?", index(), client=FakeClient(NO_ANSWER))
    assert answer.is_no_answer and answer.grounded


def test_refusal_is_reported_without_citations():
    answer = answer_question("risk", index(), client=FakeClient("", stop_reason="refusal"))
    assert answer.stop_reason == "refusal" and answer.citations.cited == ()


def test_no_retrieved_lessons_means_no_model_call():
    client = FakeClient("should not be used")
    answer = answer_question("anything", index(), client=client, category="Scope")
    assert answer.is_no_answer and client.sent == []


def test_eval_questions_reference_real_lessons():
    path = Path(__file__).resolve().parents[1] / "eval" / "questions.yaml"
    questions = yaml.safe_load(path.read_text())["questions"]
    ids = {l.lesson_id for l in load_lessons()}
    assert len(questions) == 15
    assert len({q["id"] for q in questions}) == 15
    for q in questions:
        assert set(q["expected"]) <= ids, q["id"]
    assert sum(1 for q in questions if not q["expected"]) >= 1


def test_stored_embedder_uses_stored_vectors_and_loads_the_model_only_for_new_text(tmp_path):
    from portfolio_pulse.lessons_rag import StoredEmbedder, save_vectors

    class CountingEmbedder:
        name = "test-model"
        calls: list[list[str]] = []

        def encode(self, texts):
            self.calls.append(list(texts))
            return np.full((len(texts), 2), 9.0)

    path = tmp_path / "vectors.npz"
    save_vectors(path, ["a", "b"], np.array([[1.0, 0.0], [0.0, 1.0]]), "test-model")
    fallback = CountingEmbedder()
    emb = StoredEmbedder(path, fallback=lambda: fallback, model_name="test-model")

    assert emb.encode(["b", "a"]).tolist() == [[0.0, 1.0], [1.0, 0.0]]
    assert not emb.loaded_model and fallback.calls == []
    assert emb.encode(["a", "new", "new"]).tolist() == [[1.0, 0.0], [9.0, 9.0], [9.0, 9.0]]
    assert fallback.calls == [["new"]]
    emb.encode(["new"])
    assert fallback.calls == [["new"]]  # remembered


def test_stored_embedder_ignores_vectors_from_another_model(tmp_path):
    from portfolio_pulse.lessons_rag import StoredEmbedder, save_vectors

    path = tmp_path / "vectors.npz"
    save_vectors(path, ["a"], np.array([[1.0, 0.0]]), "old-model")
    emb = StoredEmbedder(path, fallback=lambda: None, model_name="new-model")
    assert emb._store == {}
