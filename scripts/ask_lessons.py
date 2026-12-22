"""Ask the lessons learned a question; Claude answers only from the lessons it retrieves.

Usage:
    python scripts/ask_lessons.py "How early should we book certification labs?"
    python scripts/ask_lessons.py "What went wrong at pilot runs?" --category Industrialisation
    python scripts/ask_lessons.py "..." --search-only     # show the lessons found, no Claude call

Needs ANTHROPIC_API_KEY (or `ant auth login`) unless --search-only is used.
"""
from __future__ import annotations

import argparse

from portfolio_pulse.lessons_rag import (
    DEFAULT_K,
    LessonIndex,
    SentenceTransformerEmbedder,
    answer_question,
    load_lessons,
)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("question")
    p.add_argument("-k", type=int, default=DEFAULT_K, help="number of lessons to retrieve")
    p.add_argument("--category", help="only search lessons of this category")
    p.add_argument("--phase", help="only search lessons from this gate phase, e.g. QG2")
    p.add_argument("--search-only", action="store_true", help="list the lessons, skip Claude")
    a = p.parse_args()

    index = LessonIndex.build(load_lessons(), SentenceTransformerEmbedder())
    if a.search_only:
        for hit in index.search(a.question, k=a.k, category=a.category, phase=a.phase):
            print(f"{hit.score:.2f}  {hit.lesson.lesson_id}  {hit.lesson.title}")
        return

    answer = answer_question(a.question, index, k=a.k, category=a.category, phase=a.phase)
    print(answer.text)
    print()
    print(f"Retrieved: {', '.join(answer.retrieved_ids) or 'none'}")
    status = "all citations checked" if answer.grounded else "CITATION PROBLEM"
    print(f"Cited: {', '.join(answer.citations.cited) or 'none'} ({status})")
    if answer.citations.unknown:
        print(f"Unknown IDs: {', '.join(answer.citations.unknown)}")
    if answer.citations.outside_context:
        print(f"Not among retrieved lessons: {', '.join(answer.citations.outside_context)}")


if __name__ == "__main__":
    main()
