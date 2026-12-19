"""A parsed resume is a *document*: lines with page number + bounding box + char offsets."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Line:
    page: int
    text: str
    bbox: list[float] | None  # [x0, y0, x1, y1] in PDF points (None for DOCX)
    char_start: int = 0
    char_end: int = 0
    section: str = "header"
    ocr: bool = False


@dataclass
class ParsedDocument:
    lines: list[Line] = field(default_factory=list)
    pages: list[dict] = field(default_factory=list)  # [{page, width, height, ocr}]
    warnings: list[str] = field(default_factory=list)
    used_ocr: bool = False
    has_images: bool = False

    def finalize(self) -> "ParsedDocument":
        """Assign char offsets so that full_text[char_start:char_end] == line.text."""
        pos = 0
        for ln in self.lines:
            ln.char_start = pos
            ln.char_end = pos + len(ln.text)
            pos = ln.char_end + 1  # newline separator
        return self

    @property
    def full_text(self) -> str:
        return "\n".join(ln.text for ln in self.lines)

    def page_of(self, char_pos: int) -> int:
        for ln in self.lines:
            if ln.char_start <= char_pos <= ln.char_end:
                return ln.page
        return self.lines[-1].page if self.lines else 1

    def line_at(self, char_pos: int) -> Line | None:
        for ln in self.lines:
            if ln.char_start <= char_pos <= ln.char_end:
                return ln
        return None

    def to_json(self) -> dict:
        return {
            "pages": self.pages,
            "lines": [
                {
                    "page": ln.page,
                    "text": ln.text,
                    "bbox": ln.bbox,
                    "char_start": ln.char_start,
                    "char_end": ln.char_end,
                    "section": ln.section,
                    "ocr": ln.ocr,
                }
                for ln in self.lines
            ],
            "sections": self.section_spans(),
        }

    def section_spans(self) -> dict:
        spans: dict[str, dict] = {}
        for ln in self.lines:
            s = spans.setdefault(ln.section, {"char_start": ln.char_start, "char_end": ln.char_end, "page": ln.page})
            s["char_end"] = ln.char_end
        return spans

    @classmethod
    def from_json(cls, data: dict) -> "ParsedDocument":
        doc = cls(pages=data.get("pages", []))
        for d in data.get("lines", []):
            doc.lines.append(
                Line(
                    page=d["page"], text=d["text"], bbox=d.get("bbox"), char_start=d["char_start"],
                    char_end=d["char_end"], section=d.get("section", "header"), ocr=d.get("ocr", False),
                )
            )
        return doc
