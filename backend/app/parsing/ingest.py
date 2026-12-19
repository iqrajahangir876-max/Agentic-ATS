"""Ingest one resume file: parse -> extract fields -> injection guard -> mask sensitive -> store."""
from __future__ import annotations

import time
from pathlib import Path

from sqlalchemy.orm import Session

from ..models import Candidate, ExtractedField
from ..registry.latency import record
from ..security import sensitive
from ..security.injection import scan
from .extractor import parse_and_extract


def ingest_file(db: Session, path: Path, original_name: str | None = None, seed_role: str | None = None,
                commit: bool = True) -> Candidate:
    t = time.perf_counter()
    res = parse_and_extract(str(path))
    ms = (time.perf_counter() - t) * 1000
    record("pymupdf+python-docx parser", ms)
    if res.doc.used_ocr:
        record("tesseract-ocr", ms)
    full = res.doc.full_text
    inj = scan(full)
    sens = sensitive.detect(full, has_photo=res.doc.has_images)
    clean = sensitive.mask(inj.clean_text, sensitive.detect(inj.clean_text))
    warnings = list(res.doc.warnings)
    if inj.detected:
        warnings.append(f"Prompt-injection guard removed {len(inj.flags)} instruction-like line(s).")
    c = Candidate(
        name=res.name, email=res.email, phone=res.phone, location=res.location,
        years_experience=res.years_experience, skills=res.skills, titles=res.titles,
        education_level=res.education_level, file_name=original_name or path.name, file_path=str(path),
        file_type=path.suffix.lower().lstrip("."), full_text=full, clean_text=clean, parsed=res.doc.to_json(),
        parse_warnings=warnings, used_ocr=res.doc.used_ocr, injection_flags=inj.flags, sensitive_flags=sens,
        seed_role=seed_role,
    )
    c.fields = [ExtractedField(**f) for f in res.fields_json()]
    db.add(c)
    if commit:
        db.commit()
        db.refresh(c)
    else:
        db.flush()
    return c
