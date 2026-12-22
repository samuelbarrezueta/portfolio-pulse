"""Citation checker shared by S3 (lessons search) and S4 (steering brief).

Generated text cites records by ID: PRG-ATL, R-0001, CR-0001, LL-0001. A citation is
valid only if the record exists in the data AND was part of the context the model was
given; anything else means the model invented or wandered off its sources.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import pandas as pd

ID_PATTERN = re.compile(r"\b(?:PRG-[A-Z]{3}|R-\d{4}|CR-\d{4}|LL-\d{4})\b")


def extract_ids(text: str) -> list[str]:
    """Record IDs in order of first appearance, without duplicates."""
    return list(dict.fromkeys(ID_PATTERN.findall(text)))


@dataclass(frozen=True)
class CitationCheck:
    cited: tuple[str, ...]
    unknown: tuple[str, ...]          # not in the data at all: invented
    outside_context: tuple[str, ...]  # real records the model was not given

    @property
    def valid(self) -> bool:
        return not self.unknown and not self.outside_context


def check_citations(text: str, known_ids: set[str],
                    context_ids: set[str] | None = None) -> CitationCheck:
    """Check every ID cited in `text` against the data and, if given, the context."""
    cited = extract_ids(text)
    unknown = [i for i in cited if i not in known_ids]
    outside = [] if context_ids is None else [
        i for i in cited if i in known_ids and i not in context_ids]
    return CitationCheck(tuple(cited), tuple(unknown), tuple(outside))


def known_record_ids(data: dict[str, pd.DataFrame]) -> set[str]:
    """Every citable ID in the dataset: programmes, risks, changes and lessons."""
    ids: set[str] = set()
    for table, column in [("programmes", "programme_id"), ("risks", "risk_id"),
                          ("changes", "change_id"), ("lessons", "lesson_id")]:
        if table in data:
            ids.update(data[table][column].astype(str))
    return ids
