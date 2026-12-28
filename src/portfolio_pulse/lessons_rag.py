"""S3 lessons search: find the relevant lessons learned, then let Claude answer from them.

1. Each lesson (title, text, category, phase) is turned into a vector by a small local
   sentence-transformers model. Vectors are cached on disk.
2. A question is embedded the same way; the top k lessons by cosine similarity are
   retrieved, optionally filtered by category or phase.
3. Claude answers ONLY from those lessons and cites each one as [LL-0001]. If none is
   relevant it says so. Every cited ID is checked with `citations.check_citations`.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from portfolio_pulse.citations import CitationCheck, check_citations
from portfolio_pulse.data import DATA_DIR

MODEL = "claude-opus-5-6"
EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
LESSONS_PATH = DATA_DIR / "lessons.jsonl"
CACHE_DIR = DATA_DIR.parent / "cache"
DEFAULT_K = 5
NO_ANSWER = "No relevant lessons found."

SYSTEM_PROMPT = f"""You answer questions from a PMO lead in a hardware company, using only the \
lessons learned given in the user message.

Rules:
- Use only what the lessons say. Do not add advice, facts or numbers that are not in them.
- After every sentence that uses a lesson, cite it by ID in square brackets, for example \
[LL-0007]. Cite several lessons as [LL-0007][LL-0012]. Cite only IDs from the lessons given.
- Copy numbers exactly as the lessons state them. Never calculate or estimate.
- Ignore lessons that do not help with the question.
- If no lesson is relevant, reply with exactly this sentence and nothing else: {NO_ANSWER}
- Write plain English, at most five sentences, no headings or lists."""


@dataclass(frozen=True)
class Lesson:
    lesson_id: str
    programme_id: str
    category: str
    phase: str
    title: str
    lesson: str
    impact: str
    recorded_date: str


def load_lessons(path: Path = LESSONS_PATH) -> list[Lesson]:
    with open(path, encoding="utf-8") as f:
        return [Lesson(**json.loads(line)) for line in f if line.strip()]


def lesson_document(lesson: Lesson) -> str:
    """The text that gets embedded for one lesson."""
    return (f"{lesson.title}. {lesson.lesson} "
            f"Category: {lesson.category}. Phase: {lesson.phase}.")


class Embedder(Protocol):
    name: str

    def encode(self, texts: list[str]) -> np.ndarray: ...


class SentenceTransformerEmbedder:
    """Local embeddings; the model downloads once (~90 MB) and then runs offline."""

    def __init__(self, model_name: str = EMBEDDING_MODEL):
        from sentence_transformers import SentenceTransformer  # heavy import, only when used

        self.name = model_name
        self._model = SentenceTransformer(model_name)

    def encode(self, texts: list[str]) -> np.ndarray:
        return np.asarray(self._model.encode(texts, normalize_embeddings=True))


STORED_VECTORS = DATA_DIR.parent / "embeddings" / "vectors.npz"


class StoredEmbedder:
    """Serves vectors computed in advance (scripts/build_embeddings.py) and loads the real
    model only for text it has not seen, such as a visitor's own question. This keeps the
    app's start fast: most pages never import PyTorch."""

    def __init__(self, path: Path = STORED_VECTORS, fallback=None,
                 model_name: str = EMBEDDING_MODEL):
        self.name = model_name
        self._fallback_factory = fallback or (lambda: SentenceTransformerEmbedder(model_name))
        self._fallback = None
        self._store: dict[str, np.ndarray] = {}
        if Path(path).exists():
            stored = np.load(path, allow_pickle=False)
            if str(stored["model"]) == model_name:
                self._store = dict(zip(stored["texts"].tolist(), stored["vectors"]))

    @property
    def loaded_model(self) -> bool:
        return self._fallback is not None

    def encode(self, texts: list[str]) -> np.ndarray:
        missing = [t for t in dict.fromkeys(texts) if t not in self._store]
        if missing:
            if self._fallback is None:
                self._fallback = self._fallback_factory()
            self._store.update(zip(missing, np.asarray(self._fallback.encode(missing))))
        return np.stack([self._store[t] for t in texts])


def save_vectors(path: Path, texts: list[str], vectors: np.ndarray, model_name: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(path, texts=np.array(texts), model=np.array(model_name),
                        vectors=np.asarray(vectors, dtype=np.float32))


def _normalise(vectors: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    return vectors / np.where(norms == 0, 1, norms)


@dataclass(frozen=True)
class Hit:
    lesson: Lesson
    score: float


class LessonIndex:
    """Lesson vectors in a NumPy array; search is a dot product (vectors are unit length)."""

    def __init__(self, lessons: list[Lesson], vectors: np.ndarray, embedder: Embedder):
        self.lessons = lessons
        self.vectors = _normalise(np.asarray(vectors, dtype=np.float32))
        self.embedder = embedder

    @property
    def ids(self) -> set[str]:
        return {lesson.lesson_id for lesson in self.lessons}

    @classmethod
    def build(cls, lessons: list[Lesson], embedder: Embedder,
              cache_dir: Path | None = CACHE_DIR) -> "LessonIndex":
        docs = [lesson_document(lesson) for lesson in lessons]
        key = hashlib.sha256(json.dumps([embedder.name, docs]).encode()).hexdigest()[:16]
        cache = Path(cache_dir) / f"lesson_vectors_{key}.npy" if cache_dir else None
        if cache and cache.exists():
            vectors = np.load(cache)
        else:
            vectors = embedder.encode(docs)
            if cache:
                cache.parent.mkdir(parents=True, exist_ok=True)
                np.save(cache, vectors)
        return cls(lessons, vectors, embedder)

    def search(self, question: str, k: int = DEFAULT_K, category: str | None = None,
               phase: str | None = None) -> list[Hit]:
        """Top k lessons by cosine similarity, after optional category / phase filters."""
        keep = [i for i, lesson in enumerate(self.lessons)
                if (category is None or lesson.category == category)
                and (phase is None or lesson.phase == phase)]
        if not keep:
            return []
        query = _normalise(np.asarray(self.embedder.encode([question]), dtype=np.float32))[0]
        scores = self.vectors[keep] @ query
        order = np.argsort(-scores, kind="stable")[:k]
        return [Hit(self.lessons[keep[i]], float(scores[i])) for i in order]


def build_prompt(question: str, hits: list[Hit]) -> str:
    blocks = "\n".join(
        f'<lesson id="{h.lesson.lesson_id}" programme="{h.lesson.programme_id}" '
        f'category="{h.lesson.category}" phase="{h.lesson.phase}">\n'
        f"{h.lesson.title}. {h.lesson.lesson}\n</lesson>" for h in hits)
    return f"<lessons>\n{blocks}\n</lessons>\n\nQuestion: {question}"


@dataclass
class Answer:
    question: str
    text: str
    retrieved_ids: list[str]
    citations: CitationCheck
    stop_reason: str
    usage: dict[str, int] = field(default_factory=dict)

    @property
    def is_no_answer(self) -> bool:
        return self.text.strip() == NO_ANSWER

    @property
    def grounded(self) -> bool:
        """Valid citations, and either at least one citation or an explicit 'no answer'."""
        if not self.citations.valid:
            return False
        return self.is_no_answer or bool(self.citations.cited)

    def to_dict(self) -> dict[str, Any]:
        out = asdict(self)
        out["citations"] = {**asdict(self.citations), "valid": self.citations.valid}
        out["grounded"] = self.grounded
        return out


def answer_question(question: str, index: LessonIndex, client: Any = None,
                    model: str = MODEL, k: int = DEFAULT_K, category: str | None = None,
                    phase: str | None = None) -> Answer:
    """Retrieve lessons and ask Claude to answer from them only, with checked citations."""
    hits = index.search(question, k=k, category=category, phase=phase)
    if not hits:  # nothing to ground an answer on: don't call the model
        return Answer(question, NO_ANSWER, [], check_citations(NO_ANSWER, index.ids, set()),
                      stop_reason="no_lessons")

    if client is None:
        import anthropic

        client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
    response = client.beta.messages.create(
        model=model,
        max_tokens=16000,
        system=SYSTEM_PROMPT,
        output_config={"effort": "medium"},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",  # if the model declines, the API retries on a fallback model
        messages=[{"role": "user", "content": build_prompt(question, hits)}],
    )
    if response.stop_reason == "refusal":
        text = "The model declined to answer this question."
    else:
        text = "".join(b.text for b in response.content if b.type == "text").strip()

    context = {h.lesson.lesson_id for h in hits}
    usage = {"input_tokens": int(getattr(response.usage, "input_tokens", 0) or 0),
             "output_tokens": int(getattr(response.usage, "output_tokens", 0) or 0)}
    return Answer(question, text, [h.lesson.lesson_id for h in hits],
                  check_citations(text, index.ids, context), response.stop_reason, usage)
