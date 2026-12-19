"""Sensitive-attribute detection and masking (used by the Compliance agent).

Protected attributes (age, gender, religion, marital status, nationality, photo)
must never influence the score. We detect them, record a flag with the span, and
replace them with a mask token in the text that the scoring models see.
"""
from __future__ import annotations

import re

SENSITIVE_PATTERNS: dict[str, re.Pattern] = {
    "age": re.compile(r"\b(age\s*[:\-]?\s*\d{2}|\d{2}\s*(years|yrs)\s*old|date of birth\s*[:\-]?\s*[\w ,/.-]{4,20}|d\.?o\.?b\.?\s*[:\-]?\s*[\w ,/.-]{4,20}|born (in|on)\s+[\w ,]{4,20})", re.I),
    "gender": re.compile(r"\b(gender\s*[:\-]\s*\w+|sex\s*[:\-]\s*\w+|\bmale\b|\bfemale\b|non-binary)", re.I),
    "religion": re.compile(r"\b(religion\s*[:\-]\s*\w+|muslim|christian|hindu|sikh|buddhist|jewish|catholic|atheist)\b", re.I),
    "marital_status": re.compile(r"\b(marital status\s*[:\-]\s*\w+|married|single|divorced|widowed|unmarried)\b", re.I),
    "nationality": re.compile(r"\b(nationality\s*[:\-]\s*\w+|citizenship\s*[:\-]\s*\w+)", re.I),
}


def detect(text: str, has_photo: bool = False) -> list[dict]:
    flags = []
    for attr, pat in SENSITIVE_PATTERNS.items():
        for m in pat.finditer(text):
            # "single" / "male" inside skill phrases like "single page app" -> skip
            ctx = text[max(0, m.start() - 15): m.end() + 15].lower()
            if attr == "marital_status" and re.search(r"single[- ](page|sign|source|thread)", ctx):
                continue
            flags.append({"attribute": attr, "text": m.group(0)[:60], "char_start": m.start(), "char_end": m.end()})
    if has_photo:
        flags.append({"attribute": "photo", "text": "embedded image/photo", "char_start": -1, "char_end": -1})
    return flags


def mask(text: str, flags: list[dict]) -> str:
    """Replace sensitive spans with [MASKED:<attr>] keeping the rest of the text."""
    spans = sorted((f for f in flags if f["char_start"] >= 0), key=lambda f: f["char_start"], reverse=True)
    out = text
    last_start = len(text) + 1
    for f in spans:
        if f["char_end"] > last_start:  # overlapping
            continue
        out = out[: f["char_start"]] + f"[MASKED:{f['attribute']}]" + out[f["char_end"]:]
        last_start = f["char_start"]
    return out
