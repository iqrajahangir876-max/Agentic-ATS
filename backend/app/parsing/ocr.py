"""OCR fallback for scanned PDF pages (pytesseract). Skips gracefully if missing."""
from __future__ import annotations

import io
import logging
import shutil
from functools import lru_cache
from pathlib import Path

from .document import Line

log = logging.getLogger("ats.ocr")

_WIN_PATHS = [
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
]


@lru_cache
def tesseract_available() -> bool:
    try:
        import pytesseract
    except ImportError:
        return False
    exe = shutil.which("tesseract")
    if not exe:
        for p in _WIN_PATHS:
            if Path(p).exists():
                exe = p
                break
    if not exe:
        return False
    pytesseract.pytesseract.tesseract_cmd = exe
    try:
        pytesseract.get_tesseract_version()
        return True
    except Exception:
        return False


def tesseract_version() -> str:
    if not tesseract_available():
        return "unavailable"
    import pytesseract

    return str(pytesseract.get_tesseract_version())


def ocr_page(page, page_no: int, zoom: float = 2.5) -> list[Line]:
    """Render a PyMuPDF page to an image and OCR it into lines with bboxes (PDF points)."""
    import pytesseract
    from PIL import Image

    pix = page.get_pixmap(matrix=__import__("pymupdf").Matrix(zoom, zoom))
    img = Image.open(io.BytesIO(pix.tobytes("png")))
    data = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT)
    groups: dict[tuple, dict] = {}
    for i, word in enumerate(data["text"]):
        if not word.strip() or float(data["conf"][i]) < 0:
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        x, y, w, h = data["left"][i], data["top"][i], data["width"][i], data["height"][i]
        g = groups.setdefault(key, {"words": [], "bbox": [x, y, x + w, y + h]})
        g["words"].append(word)
        b = g["bbox"]
        g["bbox"] = [min(b[0], x), min(b[1], y), max(b[2], x + w), max(b[3], y + h)]
    lines = []
    for key in sorted(groups, key=lambda k: (groups[k]["bbox"][1], groups[k]["bbox"][0])):
        g = groups[key]
        bbox = [round(v / zoom, 1) for v in g["bbox"]]
        lines.append(Line(page=page_no, text=" ".join(g["words"]), bbox=bbox, ocr=True))
    return lines
