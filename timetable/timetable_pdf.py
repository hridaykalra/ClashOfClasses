from html import escape
from io import BytesIO
from pathlib import Path

import reportlab

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A3, A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


INK = colors.HexColor("#34291d")
MUTED = colors.HexColor("#695b46")
LINE = colors.HexColor("#dac9aa")
SAND = colors.HexColor("#f1e7d0")
PAPER = colors.HexColor("#fffaf0")


# Embed the supplied fonts so the PDF looks consistent across print viewers.
FONT_DIRECTORY = Path(reportlab.__file__).parent / "fonts"
pdfmetrics.registerFont(TTFont("TimetableSans", FONT_DIRECTORY / "Vera.ttf"))
pdfmetrics.registerFont(TTFont("TimetableSansBold", FONT_DIRECTORY / "VeraBd.ttf"))
pdfmetrics.registerFontFamily("TimetableSans", normal="TimetableSans", bold="TimetableSansBold")


def render_class_pdf(grid, term):
    buffer = BytesIO()
    headers = grid["headers"]
    pagesize = landscape(A3 if len(headers) > 10 else A4)
    doc = SimpleDocTemplate(buffer, pagesize=pagesize, leftMargin=28, rightMargin=28,
                            topMargin=25, bottomMargin=32, title=grid["title"])
    base = ParagraphStyle("Timetable", fontName="TimetableSans", fontSize=8, leading=11, textColor=INK)
    label = ParagraphStyle("Label", parent=base, alignment=TA_CENTER, fontSize=8)
    title = ParagraphStyle("Title", parent=base, fontName="TimetableSansBold", fontSize=19, leading=23)
    subtitle = ParagraphStyle("Scope", parent=base, textColor=MUTED)
    scope = " | ".join(filter(None, (term.get("academic_year"), term["name"])))
    story = [Paragraph(escape(grid["title"]), title), Paragraph(escape(scope), subtitle), Spacer(1, 12)]

    heading = [Paragraph("<b>Day</b>", label)]
    for column in headers:
        if column.get("break"):
            heading.append(Paragraph("Lunch", label))
        else:
            time = escape(column["label"].replace("–", " - "))
            heading.append(Paragraph(f"<b>P{column['number']}</b><br/>{time}", label))

    rows = [heading]
    style = [
        ("BACKGROUND", (0, 0), (-1, -1), PAPER),
        ("BACKGROUND", (0, 0), (-1, 0), SAND),
        ("BACKGROUND", (0, 0), (0, -1), SAND),
        ("GRID", (0, 0), (-1, -1), 0.45, LINE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]
    for row_number, row in enumerate(grid["rows"], 1):
        cells = [Paragraph(f"<b>{escape(row['day'])}</b>", label)]
        for cell in row["cells"]:
            column = len(cells)
            if cell.get("break"):
                cells.append("")
                style.append(("BACKGROUND", (column, row_number), (column, row_number), SAND))
                continue
            session = cell.get("session")
            if session:
                subject = escape(session["subject"])
                teacher = escape(session["teacher"])
                room = escape(session.get("room") or "")
                content = f"<b>{subject}</b><br/>{teacher}"
                if room:
                    content += f"<br/>{room}"
                cells.append(Paragraph(content, base))
                style.append(("BACKGROUND", (column, row_number), (column + cell["span"] - 1, row_number),
                              colors.HexColor("#e8ebdc")))
            elif cell.get("merged"):
                cells.append(Paragraph("Merged block", base))
            else:
                cells.append("")
            if cell["span"] > 1:
                cells.extend([""] * (cell["span"] - 1))
                style.append(("SPAN", (column, row_number), (len(cells) - 1, row_number)))
        rows.append(cells)

    breaks = sum(bool(column.get("break")) for column in headers)
    width = (doc.width - 48 - 38 * breaks) / (len(headers) - breaks)
    widths = [48] + [38 if column.get("break") else width for column in headers]
    story.append(Table(rows, colWidths=widths, repeatRows=1, minRowHeights=[36] * len(rows),
                       style=TableStyle(style)))

    def footer(canvas, document):
        canvas.setFillColor(MUTED)
        canvas.setFont("TimetableSans", 8)
        canvas.drawString(document.leftMargin, 16, "ClashOFClasses | Published timetable")
        canvas.drawRightString(pagesize[0] - document.rightMargin, 16, str(document.page))

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    buffer.seek(0)
    return buffer
