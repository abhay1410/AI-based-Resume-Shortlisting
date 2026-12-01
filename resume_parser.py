"""Extract readable resume text from PDF, DOCX and TXT uploads."""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pdfplumber
import pypdfium2
import pytesseract
from docx import Document
from docx.table import Table
from ftfy import fix_text
from pdfminer.pdfexceptions import PDFException
from pdfplumber.utils.exceptions import PdfminerException

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt"}
MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_PDF_PAGES = 15
CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u200b\ufeff]")
CID_MARKER = re.compile(r"\(cid:\d+\)|\ufffd")


class ResumeReadError(Exception):
    """An upload could not be read reliably enough to score."""


@dataclass(frozen=True)
class ExtractedResume:
    text: str
    ocr_pages: tuple[int, ...] = ()


@dataclass(frozen=True)
class TextLine:
    left: float
    right: float
    top: float
    text: str


def normalize_text(text: str) -> str:
    text = fix_text(text, normalization="NFKC").replace("\u00ad", "")
    return CONTROL_CHARS.sub("", text).strip()


def extract_resume(file_name: str, data: bytes) -> ExtractedResume:
    suffix = Path(file_name).suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise ResumeReadError("Upload a PDF, DOCX or TXT file.")
    if not data or len(data) > MAX_FILE_BYTES:
        raise ResumeReadError("The file must contain data and be at most 10 MB.")

    try:
        if suffix == ".pdf":
            result = _read_pdf(data)
        elif suffix == ".docx":
            result = ExtractedResume(normalize_text(_read_docx(data)))
        else:
            result = ExtractedResume(normalize_text(_decode_text(data)))
    except ResumeReadError:
        raise
    except (OSError, ValueError, TypeError, RuntimeError, PDFException, PdfminerException) as exc:
        raise ResumeReadError("The file could not be opened. Export it again and retry.") from exc

    if not any(character.isalnum() for character in result.text):
        raise ResumeReadError("No readable text was found in the file.")
    return result


def _read_docx(data: bytes) -> str:
    try:
        with ZipFile(BytesIO(data)) as package:
            if sum(item.file_size for item in package.infolist()) > 50 * 1024 * 1024:
                raise ResumeReadError("The expanded DOCX is too large.")
        document = Document(BytesIO(data))
        parts = []
        for block in document.iter_inner_content():
            if isinstance(block, Table):
                for row in block.rows:
                    parts.append(" | ".join(dict.fromkeys(cell.text for cell in row.cells)))
            else:
                parts.append(block.text)
        return "\n".join(parts)
    except ResumeReadError:
        raise
    except Exception as exc:
        # ZIP, package and XML errors use different exception types.
        raise ResumeReadError("The DOCX could not be opened. Export it again and retry.") from exc


def _decode_text(data: bytes) -> str:
    if data.startswith((b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff")):
        return data.decode("utf-32")
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16")
    pair_count = len(data) // 2
    if pair_count and data[1::2].count(0) > pair_count / 2:
        return data.decode("utf-16-le")
    if pair_count and data[::2].count(0) > pair_count / 2:
        return data.decode("utf-16-be")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252")


def _read_pdf(data: bytes) -> ExtractedResume:
    pages = []
    ocr_pages = []
    with pdfplumber.open(BytesIO(data)) as pdf:
        if len(pdf.pages) > MAX_PDF_PAGES:
            raise ResumeReadError(f"PDFs must be {MAX_PDF_PAGES} pages or fewer.")

        for index, page in enumerate(pdf.pages):
            text = _layout_text(_pdf_rows(page.extract_words()), page.width, page.bbox[0])
            glyph_error = bool(CID_MARKER.search(text))
            visible_chars = sum(character.isalnum() for character in text)
            has_large_image = any(
                (image["x1"] - image["x0"]) * (image["bottom"] - image["top"])
                > page.width * page.height * 0.6
                for image in page.images
            )
            has_visual_content = page.images or page.curves or page.rects or page.lines
            needs_ocr = glyph_error or (not text and has_visual_content) or (has_large_image and visible_chars < 160)
            if needs_ocr:
                recovered = _ocr_pdf_page(data, index)
                if recovered:
                    text = recovered
                    ocr_pages.append(index + 1)
                elif glyph_error or has_large_image:
                    raise ResumeReadError(f"OCR could not recover readable text on page {index + 1}.")
            pages.append(text)
    return ExtractedResume(normalize_text("\n\n".join(filter(None, pages))), tuple(ocr_pages))


def _ocr_pdf_page(data: bytes, index: int) -> str:
    pdf = pypdfium2.PdfDocument(data)
    try:
        page = pdf[index]
        page_width = page.get_width()
        scale = min(3, 2400 / max(page.get_size()))
        bitmap = page.render(scale=scale)
        try:
            recognized = pytesseract.image_to_data(
                bitmap.to_pil(), lang="eng", config="--psm 3", timeout=30,
                output_type=pytesseract.Output.DICT,
            )
        finally:
            bitmap.close()
    except pytesseract.TesseractNotFoundError as exc:
        raise ResumeReadError("This PDF needs OCR. Install Tesseract and expose it on PATH.") from exc
    except (OSError, RuntimeError) as exc:
        raise ResumeReadError(f"OCR could not read page {index + 1}. Check the scan quality and OCR setup.") from exc
    finally:
        pdf.close()

    lines = {}
    for i, word in enumerate(recognized["text"]):
        if not word.strip() or float(recognized["conf"][i]) < 30:
            continue
        left = recognized["left"][i]
        line_id = tuple(recognized[key][i] for key in ("block_num", "par_num", "line_num"))
        lines.setdefault(line_id, []).append({
            "x0": left / scale,
            "x1": (left + recognized["width"][i]) / scale,
            "top": recognized["top"][i] / scale,
            "text": word,
        })
    return _layout_text(lines.values(), page_width)


def _pdf_rows(words: list[dict]) -> list[list[dict]]:
    rows = []
    for word in sorted(words, key=lambda item: (item["top"], item["x0"])):
        if not rows or word["top"] - rows[-1][0]["top"] > 4:
            rows.append([])
        rows[-1].append(word)
    return rows


def _layout_text(rows: Iterable[list[dict]], page_width: float, page_left: float = 0) -> str:
    lines = []
    for row in rows:
        segment = []
        for word in sorted(row, key=lambda item: item["x0"]):
            if segment and word["x0"] - segment[-1]["x1"] > max(24, page_width * 0.045):
                lines.append(_as_line(segment))
                segment = []
            segment.append(word)
        lines.append(_as_line(segment))

    lines.sort(key=lambda line: (line.top, line.left))
    gutter = _find_gutter(lines, page_width, page_left)
    if gutter is None:
        return "\n".join(line.text for line in lines)

    left_column, right_column, ordered = [], [], []
    for line in lines:
        if line.right < gutter:
            left_column.append(line.text)
        elif line.left > gutter:
            right_column.append(line.text)
        else:
            ordered.extend(left_column + right_column + [line.text])
            left_column.clear()
            right_column.clear()
    return "\n".join(ordered + left_column + right_column)


def _as_line(words: list[dict]) -> TextLine:
    return TextLine(words[0]["x0"], max(word["x1"] for word in words), min(word["top"] for word in words),
                    " ".join(word["text"] for word in words))


def _find_gutter(lines: list[TextLine], page_width: float, page_left: float) -> float | None:
    best_gutter = None
    best_score = 0
    meaningful = [line for line in lines if sum(char.isalpha() for char in line.text) >= 6]
    for percentage in range(22, 79, 2):
        gutter = page_left + page_width * percentage / 100
        left = [line for line in meaningful if line.right < gutter - 5]
        right = [line for line in meaningful if line.left > gutter + 5]
        if min(len(left), len(right)) < 3:
            continue
        overlap = min(left[-1].top, right[-1].top) - max(left[0].top, right[0].top)
        if overlap < 20:
            continue
        crossings = len(meaningful) - len(left) - len(right)
        score = min(len(left), len(right)) - crossings
        if score > best_score:
            best_score, best_gutter = score, gutter
    return best_gutter
