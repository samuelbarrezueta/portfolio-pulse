"""Documents for the steering committee: the brief and the meeting minutes as Word files.

Only formatting happens here. The minutes copy the attention items (chosen by code) and the
decisions people typed in; nothing is generated or calculated.
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass
from datetime import date

from docx import Document
from docx.shared import Pt

from portfolio_pulse.attention import KINDS, AttentionItem

DECISIONS = ("Agreed", "Rejected", "Deferred")
INLINE = re.compile(r"(\*\*[^*]+\*\*|\*[^*]+\*)")


@dataclass
class Decision:
    """What the committee decided on one attention item."""
    outcome: str | None = None        # one of DECISIONS, or None while open
    owner: str = ""
    due: date | None = None
    note: str = ""

    @property
    def decided(self) -> bool:
        return self.outcome is not None


def item_key(item: AttentionItem) -> str:
    return f"{item.kind}:{item.target}"


# --------------------------------------------------------------------------- Word

def _runs(paragraph, text: str) -> None:
    """Add text with **bold** and *italic* spans."""
    for part in INLINE.split(text):
        if part.startswith("**") and part.endswith("**"):
            paragraph.add_run(part[2:-2]).bold = True
        elif part.startswith("*") and part.endswith("*") and len(part) > 2:
            paragraph.add_run(part[1:-1]).italic = True
        elif part:
            paragraph.add_run(part)


def markdown_to_docx(markdown: str) -> bytes:
    """The small Markdown subset the briefs and minutes use: headings, bullets, tables,
    bold and italic. Returns the .docx file as bytes."""
    doc = Document()
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(11)
    lines = markdown.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].rstrip()
        if line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-+:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            table = doc.add_table(rows=len(rows), cols=len(rows[0]))
            table.style = "Light Grid Accent 1"
            for r, cells in enumerate(rows):
                for c, text in enumerate(cells):
                    cell = table.cell(r, c)
                    cell.text = ""
                    _runs(cell.paragraphs[0], text)
                    if r == 0:
                        for run in cell.paragraphs[0].runs:
                            run.bold = True
            continue
        heading = re.match(r"(#{1,4})\s+(.*)", line)
        if heading:
            doc.add_heading(heading.group(2), level=min(len(heading.group(1)), 3))
        elif re.match(r"\s*[-*]\s+", line):
            _runs(doc.add_paragraph(style="List Bullet"), re.sub(r"^\s*[-*]\s+", "", line))
        elif line.strip() and line.strip() != "---":
            _runs(doc.add_paragraph(), line.strip())
        i += 1
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


# --------------------------------------------------------------------------- minutes

def minutes_markdown(items: list[AttentionItem], decisions: dict[str, Decision],
                     names: dict[str, str], meeting: date) -> str:
    """Decision and action log of a steering meeting, in the order the items were taken."""
    decided = [i for i in items if decisions.get(item_key(i), Decision()).decided]
    open_items = [i for i in items if i not in decided]
    lines = [f"# Steering committee minutes, {meeting:%d %B %Y}", "",
             f"*Northwind Devices (synthetic data). {len(decided)} of {len(items)} items "
             f"decided.*", "", "## Decisions and actions", ""]
    if decided:
        lines += ["| Item | Programme | Topic | Decision | Owner | Due | Note |",
                  "|---|---|---|---|---|---|---|"]
        for n, item in enumerate(decided, 1):
            d = decisions[item_key(item)]
            due = f"{d.due:%d %b %Y}" if d.due else ""
            note = d.note.replace("|", "/").replace("\n", " ")
            lines.append(f"| {n} | {names[item.programme_id]} | {item.headline} | "
                         f"{d.outcome} | {d.owner} | {due} | {note} |")
    else:
        lines.append("No decisions recorded.")
    lines += ["", "## Still open", ""]
    if open_items:
        lines += [f"- {KINDS[i.kind][0]}: {i.headline}" for i in open_items]
    else:
        lines.append("Nothing left open.")
    return "\n".join(lines) + "\n"
