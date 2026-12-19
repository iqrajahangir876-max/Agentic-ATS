"""DOCX parsing with python-docx. DOCX has no fixed pages; we count explicit page breaks."""
from __future__ import annotations

import docx
from docx.oxml.ns import qn

from .document import Line, ParsedDocument


def parse_docx(path: str) -> ParsedDocument:
    doc = ParsedDocument()
    d = docx.Document(path)
    page = 1
    for para in d.paragraphs:
        text = para.text.strip()
        if text:
            doc.lines.append(Line(page=page, text=text, bbox=None))
        for br in para._element.iter(qn("w:br")):
            if br.get(qn("w:type")) == "page":
                page += 1
    for table in d.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                doc.lines.append(Line(page=page, text=" | ".join(cells), bbox=None))
    if d.inline_shapes:
        doc.has_images = True
    doc.pages = [{"page": p, "width": None, "height": None, "ocr": False} for p in range(1, page + 1)]
    doc.warnings.append("DOCX has no fixed layout: page numbers come from explicit page breaks only.")
    return doc.finalize()
