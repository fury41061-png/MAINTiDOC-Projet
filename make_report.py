"""Exporte 'explanation of project.md' en PDF.

Petit convertisseur maison, juste pour ce rapport : titres, paragraphes,
listes, tableaux et blocs de code.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from xml.sax.saxutils import escape

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    HRFlowable,
    ListFlowable,
    ListItem,
    Paragraph,
    Preformatted,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

ROOT = Path(__file__).resolve().parent
SOURCE = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "explanation of project.md"
TARGET = Path(sys.argv[2]) if len(sys.argv) > 2 else SOURCE.with_suffix(".pdf")

styles = getSampleStyleSheet()
BODY = ParagraphStyle("Body", parent=styles["BodyText"], fontSize=9.2, leading=13, alignment=TA_LEFT, spaceAfter=5)
SMALL = ParagraphStyle("Small", parent=BODY, fontSize=8, leading=10.5)
CELL = ParagraphStyle("Cell", parent=BODY, fontSize=7.8, leading=10, spaceAfter=0)
HEAD = ParagraphStyle("Head", parent=CELL, fontName="Helvetica-Bold", textColor=colors.white)
CODE = ParagraphStyle("Code", parent=styles["Code"], fontSize=8, leading=11, backColor=colors.HexColor("#f2f2f2"))
H1 = ParagraphStyle("H1", parent=styles["Heading1"], fontSize=17, spaceAfter=10)
H2 = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=12, spaceBefore=12, spaceAfter=5)
H3 = ParagraphStyle("H3", parent=styles["Heading3"], fontSize=10, spaceBefore=8, spaceAfter=4)
QUOTE = ParagraphStyle("Quote", parent=BODY, leftIndent=12, textColor=colors.HexColor("#444444"),
                       fontName="Helvetica-Oblique")


def inline(text: str) -> str:
    text = escape(text.strip())
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)


def make_table(rows: list[list[str]]) -> Table:
    header = rows[0]
    body = [r for r in rows[1:] if not all(re.fullmatch(r":?-{2,}:?", c.strip()) for c in r)]
    data = [[Paragraph(inline(c), HEAD) for c in header]]
    data += [[Paragraph(inline(c), CELL) for c in r] for r in body]
    n = len(header)
    width = A4[0] - 3.4 * cm
    if n == 3:
        widths = [width * 0.20, width * 0.42, width * 0.38]
    elif n == 2:
        widths = [width * 0.35, width * 0.65]
    else:
        widths = [width / n] * n
    table = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2f4f6f")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#b8c4d0")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f4f7fa")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return table


def build() -> None:
    lines = SOURCE.read_text(encoding="utf-8").splitlines()
    story: list = []
    i = 0
    bullets: list[str] = []

    def flush_bullets() -> None:
        nonlocal bullets
        if bullets:
            story.append(ListFlowable(
                [ListItem(Paragraph(inline(b), BODY), leftIndent=10) for b in bullets],
                bulletType="bullet", start="•", leftIndent=12,
            ))
            story.append(Spacer(1, 4))
            bullets = []

    while i < len(lines):
        line = lines[i].rstrip()
        stripped = line.strip()

        if stripped.startswith("```"):
            flush_bullets()
            block: list[str] = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                block.append(lines[i])
                i += 1
            story.append(Preformatted("\n".join(block), CODE))
            story.append(Spacer(1, 6))
            i += 1
            continue

        if stripped.startswith("|") and stripped.endswith("|"):
            flush_bullets()
            rows: list[list[str]] = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            story.append(make_table(rows))
            story.append(Spacer(1, 8))
            continue

        if not stripped:
            flush_bullets()
            i += 1
            continue

        if stripped.startswith("# "):
            flush_bullets()
            story.append(Paragraph(inline(stripped[2:]), H1))
            story.append(HRFlowable(width="100%", color=colors.HexColor("#2f4f6f"), thickness=1))
        elif stripped.startswith("## "):
            flush_bullets()
            story.append(Paragraph(inline(stripped[3:]), H2))
        elif stripped.startswith("### "):
            flush_bullets()
            story.append(Paragraph(inline(stripped[4:]), H3))
        elif stripped.startswith("- "):
            bullets.append(stripped[2:])
        else:
            flush_bullets()
            # Les paragraphes du .md sont coupés sur plusieurs lignes : je les
            # recolle, sinon le gras (**...**) reste coupé en deux.
            paragraph = [stripped.lstrip("> ")]
            quoted = stripped.startswith(">")
            while i + 1 < len(lines):
                nxt = lines[i + 1].strip()
                if not nxt or nxt.startswith(("#", "|", "```", "- ")):
                    break
                paragraph.append(nxt.lstrip("> "))
                i += 1
            text = " ".join(paragraph)
            story.append(Paragraph(inline(text), QUOTE if quoted else BODY))
        i += 1

    flush_bullets()
    doc = SimpleDocTemplate(
        str(TARGET), pagesize=A4,
        leftMargin=1.7 * cm, rightMargin=1.7 * cm,
        topMargin=1.6 * cm, bottomMargin=1.6 * cm,
        title="Explication du projet — MAINTiDOC",
        author="Rendu projet intégrateur",
    )
    doc.build(story)
    print(f"PDF écrit : {TARGET}")


if __name__ == "__main__":
    build()
