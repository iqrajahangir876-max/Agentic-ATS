# Model card — Document parser (PyMuPDF + python-docx)

| Field | Value |
|---|---|
| Task | Turn PDF/DOCX into lines with page number, bounding box and character offsets; detect sections; extract fields |
| Libraries | PyMuPDF (AGPL-3.0), python-docx (MIT) |
| Owner | Agentic ATS team |
| Fallback | Tesseract OCR when a PDF page has < 40 characters of text |

Each extracted field stores `source_page`, `char_start`, `char_end` and a `confidence` (0–1): e.g. email 0.99, skill in a Skills section 0.95, skill only in prose 0.75, name 0.85, years computed from date ranges 0.7.

**Limits:** multi-column layouts can interleave lines; DOCX has no real pages (we count explicit page breaks); section detection relies on common heading words.
