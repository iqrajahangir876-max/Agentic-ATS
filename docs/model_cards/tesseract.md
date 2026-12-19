# Model card — Tesseract OCR (fallback for scanned PDFs)

| Field | Value |
|---|---|
| Task | Read text from page images (scanned resumes) |
| Version | reported live by `/api/v1/models` (e.g. 5.4) |
| Licence | Apache-2.0 |
| Owner | Agentic ATS team |
| Fallback | if Tesseract is not installed, the page is skipped and a warning is stored on the candidate |

Pages are rendered at 2.5× zoom, OCR'd with `image_to_data`, words grouped into lines with bounding boxes converted back to PDF points, so evidence highlighting still works on scanned files.

**Limits:** blurred or skewed scans lose characters; confidence of OCR'd fields is lower in practice.
