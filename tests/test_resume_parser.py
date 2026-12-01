from io import BytesIO
from shutil import which

import pytest
from docx import Document
from reportlab.pdfgen.canvas import Canvas

from resume_parser import ResumeReadError, extract_resume


def test_two_column_pdf_keeps_sections_together():
    pdf = BytesIO()
    page = Canvas(pdf)
    left = ["Experience", "Maintained batch ETL", "Backfilled failed jobs", "Reviewed production alerts"]
    right = ["Education", "Data Science degree", "Applied Statistics", "Database Systems"]
    for index, (left_line, right_line) in enumerate(zip(left, right)):
        y = 720 - 20 * index
        page.drawString(45, y, left_line)
        page.drawString(330, y, right_line)
    page.save()

    result = extract_resume("two-column.pdf", pdf.getvalue())
    assert result.text.splitlines() == left + right
    assert result.ocr_pages == ()


@pytest.mark.skipif(not which("tesseract"), reason="Requires Tesseract with English language data")
def test_image_only_pdf_uses_ocr():
    from PIL import Image, ImageDraw, ImageFont

    image = Image.new("RGB", (900, 450), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=34)
    draw.text((45, 45), "Data Analyst", font=font, fill="black")
    draw.text((45, 110), "Built reporting dashboards with Python", font=font, fill="black")
    draw.text((45, 175), "Validated monthly revenue totals", font=font, fill="black")
    pdf = BytesIO()
    image.save(pdf, format="PDF", resolution=120)

    result = extract_resume("scanned.pdf", pdf.getvalue())
    assert result.text.splitlines() == [
        "Data Analyst", "Built reporting dashboards with Python", "Validated monthly revenue totals",
    ]
    assert result.ocr_pages == (1,)


@pytest.mark.parametrize("encoding", ["utf-8-sig", "utf-16", "utf-16-be", "utf-32", "cp1252"])
def test_text_upload_repairs_encoding(encoding):
    resume = "Analyste — résumé\nConsolidated dashboard métrics"
    assert "Analyste — résumé" in extract_resume("resume.txt", resume.encode(encoding)).text


def test_mojibake_and_ligatures_are_repaired():
    result = extract_resume("resume.txt", "RÃ©sumÃ©\nAnalyzed ﬁnancial reports".encode())
    assert result.text == "Résumé\nAnalyzed financial reports"


def test_docx_tables_stay_in_document_order():
    doc = Document()
    doc.add_paragraph("Experience")
    doc.add_table(rows=1, cols=2).rows[0].cells[0].text = "Maintained ETL"
    doc.add_paragraph("Education")
    binary = BytesIO()
    doc.save(binary)
    result = extract_resume("table.docx", binary.getvalue())
    assert result.text.index("Experience") < result.text.index("Maintained ETL") < result.text.index("Education")


@pytest.mark.parametrize(("name", "data"), [("empty.txt", b""), ("broken.pdf", b"not a PDF"),
                                            ("broken.docx", b"broken zip"), ("empty.txt", b"\n\t")])
def test_unreadable_upload_has_no_candidate_text(name, data):
    with pytest.raises(ResumeReadError):
        extract_resume(name, data)
