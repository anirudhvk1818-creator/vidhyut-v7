"""Create real documents on the user's PC: PDF, Word (.docx), Excel (.xlsx) and PowerPoint (.pptx).

The AI sends plain text; these helpers turn it into a properly formatted file on the Desktop
(or wherever the user asks for it). Nothing is opened or uploaded automatically.

Content markup understood by the PDF / Word / PowerPoint builders:
    "# Heading 1"      "## Heading 2"      "### Heading 3"
    "- bullet"         "1. numbered item"  "" (blank line = small gap)
    anything else = normal paragraph
"""
import re
import time
from pathlib import Path

from core.tooling import safe_once

_MISSING = {
    "reportlab": "pip install reportlab",
    "docx": "pip install python-docx",
    "openpyxl": "pip install openpyxl",
    "pptx": "pip install python-pptx",
}


def _blocks(content: str):
    """Plain text -> [(kind, text)] where kind is h1/h2/h3/bullet/num/p/gap."""
    out = []
    for raw in (content or "").splitlines():
        s = raw.strip()
        if not s:
            out.append(("gap", ""))
        elif s.startswith("### "):
            out.append(("h3", s[4:].strip()))
        elif s.startswith("## "):
            out.append(("h2", s[3:].strip()))
        elif s.startswith("# "):
            out.append(("h1", s[2:].strip()))
        elif s.startswith(("- ", "* ", "• ")):
            out.append(("bullet", s[2:].strip()))
        elif re.match(r"^\d+[.)]\s+", s):
            out.append(("num", re.sub(r"^\d+[.)]\s+", "", s)))
        else:
            out.append(("p", s))
    return out


def _target(path: str, ext: str, fallback: str) -> Path:
    """'report' / 'desktop/report' / full path -> absolute Path with the right extension.
    A bare name means the Desktop. Refused system folders raise."""
    from services import pc_service as pc

    raw = (path or "").strip().strip('"').strip("'")
    if not raw:
        raw = f"{fallback}_{time.strftime('%Y%m%d_%H%M')}"
    if not raw.lower().endswith(ext):
        raw += ext
    p = pc._resolve(raw)
    err = pc._guard(p)
    if err:
        raise RuntimeError(err)
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _clean(text: str) -> str:
    """Strip characters Windows does not allow in file names."""
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", str(text)).strip() or "document"


# ----------------------------------------------------------------- PDF
@safe_once
def create_pdf(path: str, title: str, content: str) -> str:
    """Create a PDF file on the user's PC (reports, notes, letters, invoices, study material, resumes).
    path: 'report' or 'desktop/report.pdf' (a bare name = Desktop).
    title: the heading printed at the top of page 1.
    content: the body text. Use "# Heading", "## Sub heading", "- bullet point", "1. numbered point",
    and a blank line between sections. Keep lines as normal sentences; do not use markdown tables."""
    try:
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_LEFT
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib.units import cm
        from reportlab.platypus import (ListFlowable, ListItem, Paragraph, SimpleDocTemplate,
                                        Spacer, Table, TableStyle)
    except ImportError:
        return f"PDF banane ke liye ek library chahiye. Terminal mein chalao: {_MISSING['reportlab']}"

    out = _target(path, ".pdf", _clean(title) or "document")

    # Helvetica has no ₹ glyph -> write "Rs" so nothing turns into a black box.
    def safe(t: str) -> str:
        return (str(t).replace("₹", "Rs ").replace("&", "&amp;")
                .replace("<", "&lt;").replace(">", "&gt;"))

    base = ParagraphStyle("b", fontName="Helvetica", fontSize=10.5, leading=15.5,
                          textColor=colors.HexColor("#1a1a1a"), alignment=TA_LEFT, spaceAfter=6)
    h1s = ParagraphStyle("h1", parent=base, fontName="Helvetica-Bold", fontSize=14, leading=18,
                         spaceBefore=10, spaceAfter=5, textColor=colors.HexColor("#123f5c"))
    h2s = ParagraphStyle("h2", parent=h1s, fontSize=12, leading=15.5, spaceBefore=8, spaceAfter=4)
    h3s = ParagraphStyle("h3", parent=base, fontName="Helvetica-Bold", fontSize=11, leading=14,
                         spaceBefore=6, spaceAfter=3)
    ts = ParagraphStyle("t", parent=base, fontName="Helvetica-Bold", fontSize=20, leading=24,
                        textColor=colors.HexColor("#123f5c"), spaceAfter=4)
    ss = ParagraphStyle("s", parent=base, fontSize=9, leading=12,
                        textColor=colors.HexColor("#5a6b78"), spaceAfter=10)

    doc = SimpleDocTemplate(str(out), pagesize=A4,
                            leftMargin=2 * cm, rightMargin=2 * cm,
                            topMargin=2 * cm, bottomMargin=2 * cm,
                            title=str(title or out.stem), author="VIDHYUT")
    story = [Paragraph(safe(title or out.stem), ts),
             Paragraph(safe(time.strftime("Generated %d %b %Y, %H:%M")), ss)]
    rule = Table([[""]], colWidths=[doc.width], rowHeights=[2])
    rule.setStyle(TableStyle([("LINEABOVE", (0, 0), (-1, -1), 1.6, colors.HexColor("#123f5c"))]))
    story += [rule, Spacer(1, 12)]

    pending_bullets, pending_nums = [], []

    def flush():
        if pending_bullets:
            story.append(ListFlowable([ListItem(Paragraph(safe(b), base)) for b in pending_bullets],
                                      bulletType="bullet", leftIndent=16, bulletFontSize=7))
            story.append(Spacer(1, 5))
            pending_bullets.clear()
        if pending_nums:
            story.append(ListFlowable([ListItem(Paragraph(safe(b), base)) for b in pending_nums],
                                      bulletType="1", leftIndent=18, bulletFontSize=10))
            story.append(Spacer(1, 5))
            pending_nums.clear()

    for kind, text in _blocks(content):
        if kind not in ("bullet", "num"):
            flush()
        if kind == "h1":
            story.append(Paragraph(safe(text), h1s))
        elif kind == "h2":
            story.append(Paragraph(safe(text), h2s))
        elif kind == "h3":
            story.append(Paragraph(safe(text), h3s))
        elif kind == "bullet":
            pending_bullets.append(text)
        elif kind == "num":
            pending_nums.append(text)
        elif kind == "gap":
            story.append(Spacer(1, 5))
        else:
            story.append(Paragraph(safe(text), base))
    flush()

    doc.build(story)
    return f"PDF ban gaya: {out}  ({doc.page} page)"


# ----------------------------------------------------------------- Word
@safe_once
def create_word_document(path: str, title: str, content: str) -> str:
    """Create a Microsoft Word (.docx) file (letters, reports, notes, resumes, contracts).
    path: 'letter' or 'documents/letter.docx' (a bare name = Desktop).
    title: document heading. content: same markup as create_pdf ('# Heading', '- bullet', '1. item')."""
    try:
        from docx import Document
        from docx.shared import Pt
    except ImportError:
        return f"Word file ke liye ek library chahiye. Terminal mein chalao: {_MISSING['docx']}"

    out = _target(path, ".docx", _clean(title) or "document")
    doc = Document()

    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11.5)

    doc.add_heading(str(title or out.stem), level=0)
    for kind, text in _blocks(content):
        if kind == "h1":
            doc.add_heading(text, level=1)
        elif kind == "h2":
            doc.add_heading(text, level=2)
        elif kind == "h3":
            doc.add_heading(text, level=3)
        elif kind == "bullet":
            doc.add_paragraph(text, style="List Bullet")
        elif kind == "num":
            doc.add_paragraph(text, style="List Number")
        elif kind == "gap":
            continue
        else:
            doc.add_paragraph(text)

    doc.save(str(out))
    return f"Word document ban gaya: {out}"


# ----------------------------------------------------------------- Excel
@safe_once
def create_excel_sheet(path: str, sheet_name: str, rows: str) -> str:
    """Create a Microsoft Excel (.xlsx) spreadsheet.
    path: 'expenses' or 'documents/expenses.xlsx' (a bare name = Desktop).
    sheet_name: name of the sheet tab, e.g. 'January'.
    rows: one row per line, cells separated by ' | '. The FIRST line is the header row.
    Example: "Date | Item | Amount\\n01-11 | Milk | 60\\n02-11 | Bread | 40"."""
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter
    except ImportError:
        return f"Excel file ke liye ek library chahiye. Terminal mein chalao: {_MISSING['openpyxl']}"

    out = _target(path, ".xlsx", _clean(sheet_name) or "sheet")

    table = []
    for line in (rows or "").splitlines():
        if not line.strip():
            continue
        cells = line.split("|") if "|" in line else line.split("\t")
        table.append([c.strip() for c in cells])

    if not table:
        return "Excel file nahi bani — rows khaali thi. 'Header | Header' format mein data do."

    wb = Workbook()
    ws = wb.active
    ws.title = _clean(sheet_name or "Sheet1")[:31] or "Sheet1"

    head_fill = PatternFill("solid", fgColor="123F5C")
    for r_i, row in enumerate(table, start=1):
        for c_i, val in enumerate(row, start=1):
            cell = ws.cell(row=r_i, column=c_i, value=val)
            cell.alignment = Alignment(vertical="top", wrap_text=False)
            if r_i == 1:
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = head_fill

    # column widths from the longest cell in each column
    for c_i in range(1, len(table[0]) + 1):
        longest = 0
        for row in table:
            if c_i <= len(row):
                longest = max(longest, len(str(row[c_i - 1])))
        ws.column_dimensions[get_column_letter(c_i)].width = min(max(10, longest + 2), 55)

    if len(table) > 1:
        ws.freeze_panes = "A2"

    wb.save(str(out))
    return f"Excel sheet ban gayi: {out}  ({len(table) - 1} data row, {len(table[0])} column)"


# ----------------------------------------------------------------- PowerPoint
@safe_once
def create_presentation(path: str, title: str, slides: str) -> str:
    """Create a PowerPoint (.pptx) presentation.
    path: 'pitch' or 'desktop/pitch.pptx' (a bare name = Desktop).
    title: text of the opening title slide.
    slides: slides separated by a line containing only '---'. In each slide the FIRST line is the
    slide title and the following '- ' lines are its bullet points.
    Example: "Why us\\n- Fast\\n- Cheap\\n---\\nNext steps\\n- Call on Monday"."""
    try:
        from pptx import Presentation
        from pptx.util import Inches, Pt
    except ImportError:
        return f"PowerPoint file ke liye ek library chahiye. Terminal mein chalao: {_MISSING['pptx']}"

    out = _target(path, ".pptx", _clean(title) or "presentation")

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    # opening slide
    cover = prs.slides.add_slide(prs.slide_layouts[0])
    cover.shapes.title.text = str(title or out.stem)
    if len(cover.placeholders) > 1:
        cover.placeholders[1].text = time.strftime("%d %B %Y")

    # split blocks on '---'
    chunks, cur = [], []
    for line in (slides or "").splitlines():
        if line.strip() in ("---", "***", "___"):
            chunks.append(cur)
            cur = []
        else:
            cur.append(line)
    chunks.append(cur)

    made = 0
    for chunk in chunks:
        lines = [ln.strip() for ln in chunk if ln.strip()]
        if not lines:
            continue
        head = re.sub(r"^#+\s*", "", lines[0])
        body = [re.sub(r"^[-*•]\s*", "", ln) for ln in lines[1:]]

        slide = prs.slides.add_slide(prs.slide_layouts[1])
        slide.shapes.title.text = head
        frame = slide.placeholders[1]
        frame.text = body[0] if body else ""
        for extra in body[1:]:
            frame.text_frame.add_paragraph().text = extra
        for para in frame.text_frame.paragraphs:
            para.font.size = Pt(18)
        made += 1

    prs.save(str(out))
    return f"Presentation ban gayi: {out}  ({made + 1} slide, title slide ke saath)"
