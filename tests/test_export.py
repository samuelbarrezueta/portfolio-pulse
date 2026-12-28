"""Tests for the Word export and the steering meeting minutes."""
from __future__ import annotations

import io
from datetime import date

from docx import Document

from portfolio_pulse.attention import AttentionItem
from portfolio_pulse.export import Decision, item_key, markdown_to_docx, minutes_markdown

ITEMS = [
    AttentionItem("confirm_status", "PRG-A", ("PRG-A", "R-1"), "Alpha reported Green", "PRG-A"),
    AttentionItem("decide_change_request", "PRG-B", ("CR-1",), 'CR-1 "Audio" has waited', "CR-1"),
]
NAMES = {"PRG-A": "Alpha", "PRG-B": "Beta"}


def read(docx_bytes: bytes):
    return Document(io.BytesIO(docx_bytes))


def test_markdown_to_docx_keeps_headings_bullets_tables_and_bold():
    doc = read(markdown_to_docx(
        "# Title\n\n## Status\n- First **bold** point\n\nPlain *italic* text\n\n"
        "| A | B |\n|---|---|\n| 1 | 2 |\n"))
    paras = [(p.style.name, p.text) for p in doc.paragraphs if p.text]
    assert paras == [("Heading 1", "Title"),
                     ("Heading 2", "Status"), ("List Bullet", "First bold point"),
                     ("Normal", "Plain italic text")]
    bullet = next(p for p in doc.paragraphs if p.style.name == "List Bullet")
    assert [r.text for r in bullet.runs if r.bold] == ["bold"]
    table = doc.tables[0]
    assert [[c.text for c in row.cells] for row in table.rows] == [["A", "B"], ["1", "2"]]


def test_minutes_list_decided_items_and_what_is_still_open():
    decisions = {item_key(ITEMS[1]): Decision("Deferred", "PMO lead", date(2027, 1, 15),
                                              "Revisit | after QG2")}
    md = minutes_markdown(ITEMS, decisions, NAMES, date(2026, 12, 1))
    assert md.startswith("# Steering committee minutes, 01 December 2026")
    assert "1 of 2 items decided" in md
    assert ('| 1 | Beta | CR-1 "Audio" has waited | Deferred | PMO lead | 15 Jan 2027 | '
            'Revisit / after QG2 |') in md
    assert "- Status to confirm: Alpha reported Green" in md


def test_minutes_with_nothing_decided():
    md = minutes_markdown(ITEMS, {}, NAMES, date(2026, 12, 1))
    assert "No decisions recorded." in md and "0 of 2 items decided" in md


def test_minutes_convert_to_word():
    decisions = {item_key(i): Decision("Agreed", "PM") for i in ITEMS}
    doc = read(markdown_to_docx(minutes_markdown(ITEMS, decisions, NAMES, date(2026, 12, 1))))
    assert len(doc.tables[0].rows) == 3
    assert any(p.text == "Nothing left open." for p in doc.paragraphs)
