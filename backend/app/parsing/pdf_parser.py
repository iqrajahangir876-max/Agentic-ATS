"""PDF parsing with PyMuPDF: text lines with page numbers and bounding boxes."""
from __future__ import annotations

import pymupdf as fitz  # PyMuPDF

from .document import Line, ParsedDocument
from .ocr import ocr_page, tesseract_available

MIN_TEXT_CHARS = 40  # below this a page is treated as scanned


def parse_pdf(path: str) -> ParsedDocument:
    doc = ParsedDocument()
    with fitz.open(path) as pdf:
        for pno, page in enumerate(pdf, start=1):
            page_lines: list[Line] = []
            d = page.get_text("dict")
            page_area = page.rect.width * page.rect.height
            small_images = 0  # images smaller than half the page (e.g. a profile photo)
            for block in d.get("blocks", []):
                if block.get("type") == 1:  # image block
                    x0, y0, x1, y1 = block["bbox"]
                    if (x1 - x0) * (y1 - y0) < 0.5 * page_area:
                        small_images += 1
                    continue
                for line in block.get("lines", []):
                    text = "".join(span.get("text", "") for span in line.get("spans", [])).strip()
                    if text:
                        page_lines.append(Line(page=pno, text=text, bbox=[round(v, 1) for v in line["bbox"]]))
            if small_images:  # a full-page scan is not a photo
                doc.has_images = True
            used_ocr = False
            if sum(len(ln.text) for ln in page_lines) < MIN_TEXT_CHARS:
                if tesseract_available():
                    try:
                        page_lines = ocr_page(page, pno)
                        used_ocr = True
                        doc.used_ocr = True
                    except Exception as exc:  # pragma: no cover
                        doc.warnings.append(f"OCR failed on page {pno}: {exc}")
                else:
                    doc.warnings.append(
                        f"Page {pno} has almost no text (likely scanned) and Tesseract is not installed; skipped OCR."
                    )
            page_lines.sort(key=lambda ln: (round(ln.bbox[1] / 4) if ln.bbox else 0, ln.bbox[0] if ln.bbox else 0))
            doc.lines.extend(page_lines)
            doc.pages.append({"page": pno, "width": page.rect.width, "height": page.rect.height, "ocr": used_ocr})
    return doc.finalize()
