"""Field extraction. Every field carries source_page, char_start, char_end and confidence."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

from .docx_parser import parse_docx
from .document import ParsedDocument
from .pdf_parser import parse_pdf
from .sections import assign_sections
from .skills import find_skills

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{2,4}\)?[\s.-]?)\d{3,4}[\s.-]?\d{3,4}")
LOCATION_RE = re.compile(r"(?:location|based in|address)\s*[:\-]\s*([A-Za-z .,'-]{3,60})", re.I)
YEARS_RE = re.compile(r"(\d{1,2}(?:\.\d)?)\s*\+?\s*(?:years|yrs)(?:\s+of)?(?:\s+\w+){0,3}\s+experience", re.I)
MONTHS = "jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec"
DATE_TOKEN = rf"(?:(?:{MONTHS})[a-z]*\.?\s+)?(?:19|20)\d{{2}}"
RANGE_RE = re.compile(rf"({DATE_TOKEN})\s*(?:-|–|—|to)\s*({DATE_TOKEN}|present|current|now|today)", re.I)
DEGREES = [
    ("PhD", re.compile(r"\b(ph\.?d\.?|doctor of philosophy|doctorate)\b", re.I)),
    ("Master", re.compile(r"\b(master'?s?|m\.?sc\.?|m\.?s\.?|mba|m\.?eng|m\.?tech|ms in|ms,)\b", re.I)),
    ("Bachelor", re.compile(r"\b(bachelor'?s?|b\.?sc\.?|b\.?s\.?|b\.?e\.?|b\.?tech|b\.?a\.?|bs in|bscs|bba)\b", re.I)),
    ("Associate", re.compile(r"\b(associate degree|associate of)\b", re.I)),
    ("Diploma", re.compile(r"\b(diploma|certificate program|bootcamp)\b", re.I)),
]
EDU_RANK = {"PhD": 5, "Master": 4, "Bachelor": 3, "Associate": 2, "Diploma": 1}
TITLE_WORDS = re.compile(
    r"\b(engineer|developer|scientist|manager|analyst|designer|architect|tester|consultant|intern|specialist|"
    r"administrator|lead|director|owner|programmer|devops|sre|qa)\b",
    re.I,
)
KNOWN_CITIES = [
    "Lahore", "Karachi", "Islamabad", "Rawalpindi", "Faisalabad", "Peshawar", "London", "Manchester", "Berlin",
    "Munich", "Amsterdam", "Dublin", "Paris", "Toronto", "Vancouver", "New York", "San Francisco", "Seattle",
    "Austin", "Boston", "Chicago", "Dubai", "Abu Dhabi", "Riyadh", "Singapore", "Sydney", "Melbourne", "Remote",
    "Bangalore", "Mumbai", "Delhi", "Stockholm", "Lisbon", "Madrid", "Warsaw", "Cairo", "Nairobi", "Doha",
]
CITY_RE = re.compile(r"\b(" + "|".join(re.escape(c) for c in KNOWN_CITIES) + r")\b")


@dataclass
class Field:
    field: str
    value: str
    source_page: int
    char_start: int
    char_end: int
    confidence: float


@dataclass
class ExtractionResult:
    doc: ParsedDocument
    fields: list[Field]
    name: str
    email: str | None
    phone: str | None
    location: str | None
    skills: list[str]
    years_experience: float
    education_level: str | None
    titles: list[str]

    def fields_json(self) -> list[dict]:
        return [asdict(f) for f in self.fields]


def _mk(doc: ParsedDocument, field: str, value: str, start: int, end: int, conf: float) -> Field:
    return Field(field, value, doc.page_of(start), start, end, round(conf, 2))


def _parse_date(tok: str, end: bool = False) -> date | None:
    tok = tok.strip().lower()
    if tok in ("present", "current", "now", "today"):
        return date.today()
    m = re.search(r"((?:19|20)\d{2})", tok)
    if not m:
        return None
    year = int(m.group(1))
    month = 12 if end else 1
    for i, mon in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1):
        if tok.startswith(mon):
            month = i
            break
    return date(year, month, 1)


def _years_from_ranges(ranges: list[tuple[date, date]]) -> float:
    if not ranges:
        return 0.0
    ranges = sorted(ranges)
    merged = [list(ranges[0])]
    for s, e in ranges[1:]:
        if s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    months = sum((e.year - s.year) * 12 + (e.month - s.month) + 1 for s, e in merged)
    return round(months / 12, 1)


def parse_file(path: str) -> ParsedDocument:
    ext = Path(path).suffix.lower()
    if ext == ".pdf":
        doc = parse_pdf(path)
    elif ext == ".docx":
        doc = parse_docx(path)
    else:
        raise ValueError(f"Unsupported file type: {ext}")
    return assign_sections(doc)


def extract(doc: ParsedDocument) -> ExtractionResult:
    text = doc.full_text
    fields: list[Field] = []

    # --- name: first short header line without digits / @ ---
    name = "Unknown"
    for ln in doc.lines[:6]:
        t = ln.text.strip()
        if 1 < len(t.split()) <= 5 and not re.search(r"[\d@|:/]", t) and not TITLE_WORDS.search(t) and t[0].isupper():
            name = t
            fields.append(_mk(doc, "name", t, ln.char_start, ln.char_end, 0.85 if ln.section == "header" else 0.6))
            break

    # --- contact ---
    email = phone = location = None
    m = EMAIL_RE.search(text)
    if m:
        email = m.group(0)
        fields.append(_mk(doc, "email", email, m.start(), m.end(), 0.99))
    for m in PHONE_RE.finditer(text):
        digits = re.sub(r"\D", "", m.group(0))
        if 9 <= len(digits) <= 15 and not RANGE_RE.search(m.group(0)):
            phone = m.group(0).strip()
            fields.append(_mk(doc, "phone", phone, m.start(), m.end(), 0.9))
            break
    m = LOCATION_RE.search(text)
    if m:
        location = m.group(1).strip().rstrip(".,")
        fields.append(_mk(doc, "location", location, m.start(1), m.start(1) + len(location), 0.9))
    else:
        header_end = next((ln.char_end for ln in doc.lines if ln.section != "header"), min(len(text), 400))
        m = CITY_RE.search(text[: max(header_end, 300)])
        if m:
            location = m.group(1)
            fields.append(_mk(doc, "location", location, m.start(), m.end(), 0.65))

    # --- skills (with span of first mention) ---
    skills: dict[str, Field] = {}
    for ln in doc.lines:
        in_skills = ln.section == "skills"
        for canon, s, e, matched in find_skills(ln.text, skills_context=in_skills):
            if canon in skills and skills[canon].confidence >= (0.95 if in_skills else 0.75):
                continue
            conf = 0.95 if in_skills else 0.75
            f = _mk(doc, "skill", canon, ln.char_start + s, ln.char_start + e, conf)
            if canon not in skills or skills[canon].confidence < conf:
                skills[canon] = f
    fields.extend(skills.values())

    # --- years of experience ---
    years = 0.0
    m = YEARS_RE.search(text)
    ranges: list[tuple[date, date]] = []
    range_fields: list[Field] = []
    for ln in doc.lines:
        if ln.section not in ("experience", "header", "summary"):
            continue
        for rm in RANGE_RE.finditer(ln.text):
            s, e = _parse_date(rm.group(1)), _parse_date(rm.group(2), end=True)
            if s and e and s <= e:
                ranges.append((s, e))
                range_fields.append(
                    _mk(doc, "date_range", rm.group(0), ln.char_start + rm.start(), ln.char_start + rm.end(), 0.8)
                )
    computed = _years_from_ranges(ranges)
    if m:
        years = float(m.group(1))
        fields.append(_mk(doc, "years_experience", str(years), m.start(), m.end(), 0.9))
    elif computed:
        years = computed
        first = range_fields[0]
        fields.append(Field("years_experience", str(years), first.source_page, first.char_start, first.char_end, 0.7))
    fields.extend(range_fields)

    # --- education ---
    edu_level = None
    best = 0
    for ln in doc.lines:
        if ln.section not in ("education", "header", "summary", "certifications"):
            continue
        for level, pat in DEGREES:
            dm = pat.search(ln.text)
            if dm and EDU_RANK[level] > best:
                best = EDU_RANK[level]
                edu_level = level
                fields.append(_mk(doc, "education", f"{level}: {ln.text.strip()[:120]}", ln.char_start, ln.char_end,
                                  0.9 if ln.section == "education" else 0.6))
                break

    # --- job titles (experience lines that look like titles) ---
    titles: list[str] = []
    for ln in doc.lines:
        if ln.section in ("experience", "header", "summary") and TITLE_WORDS.search(ln.text):
            t = re.split(r"\s+(?:at|@|\||,|-|–|—)\s+", ln.text.strip())[0].strip()
            t = RANGE_RE.sub("", t).strip(" |,-–—")
            if 2 <= len(t) <= 60 and len(t.split()) <= 6 and t not in titles:
                titles.append(t)
                fields.append(_mk(doc, "job_title", t, ln.char_start, ln.char_start + len(t),
                                  0.8 if ln.section == "experience" else 0.6))
        if len(titles) >= 6:
            break

    return ExtractionResult(
        doc=doc, fields=fields, name=name, email=email, phone=phone, location=location,
        skills=list(skills.keys()), years_experience=years, education_level=edu_level, titles=titles,
    )


def parse_and_extract(path: str) -> ExtractionResult:
    return extract(parse_file(path))
