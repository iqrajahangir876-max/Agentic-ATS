"""Section detection: Summary, Experience, Education, Skills, Projects (+ others)."""
from __future__ import annotations

import re

from .document import ParsedDocument

SECTION_KEYWORDS = {
    "summary": ["summary", "profile", "objective", "about me", "professional summary", "career objective", "about"],
    "experience": ["experience", "work experience", "professional experience", "employment history", "work history", "employment", "career history"],
    "education": ["education", "academic background", "qualifications", "academics", "education and training"],
    "skills": ["skills", "technical skills", "core competencies", "competencies", "technologies", "tech stack", "skills & tools", "tools"],
    "projects": ["projects", "personal projects", "key projects", "selected projects", "portfolio"],
    "certifications": ["certifications", "certificates", "licenses", "courses"],
    "other": ["interests", "hobbies", "languages", "references", "awards", "achievements", "personal details", "personal information", "publications", "volunteering"],
}

_LOOKUP = {kw: sec for sec, kws in SECTION_KEYWORDS.items() for kw in kws}
_CLEAN = re.compile(r"[^a-z& ]")


def detect_header(text: str) -> str | None:
    t = text.strip()
    if len(t) > 40 or len(t.split()) > 5:
        return None
    key = _CLEAN.sub("", t.lower().rstrip(":")).strip()
    return _LOOKUP.get(key)


def assign_sections(doc: ParsedDocument) -> ParsedDocument:
    current = "header"
    for ln in doc.lines:
        sec = detect_header(ln.text)
        if sec:
            current = sec
        ln.section = current
    return doc
