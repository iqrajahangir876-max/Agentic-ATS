"""Job-description extractor: free text -> {title, must_have, nice_to_have, min_years, education}.

Rule-based (deterministic, offline). Section headers like "Requirements" / "Must have"
mark must-haves; "Nice to have" / "Preferred" / "Bonus" mark nice-to-haves.
"""
from __future__ import annotations

import re

from ..parsing.extractor import DEGREES
from ..parsing.skills import find_skills

MUST_HDR = re.compile(r"^\s*(requirements?|required( skills| qualifications)?|must[- ]haves?|must have|what you('ll)? need|"
                      r"minimum qualifications|essential|key skills|qualifications)\s*:?\s*$", re.I)
NICE_HDR = re.compile(r"^\s*(nice[- ]to[- ]haves?|nice to have|preferred( qualifications| skills)?|bonus( points)?|"
                      r"pluses|good to have|desirable|would be a plus)\s*:?\s*$", re.I)
OTHER_HDR = re.compile(r"^\s*(about (us|the role|the company)|responsibilities|what you('ll)? do|benefits|perks|"
                       r"the role|overview|location)\s*:?\s*$", re.I)
NICE_INLINE = re.compile(r"\b(nice to have|preferred|bonus|a plus|is a plus|desirable|familiarity with|exposure to)\b", re.I)
MUST_INLINE = re.compile(r"\b(must|required|requires|essential|strong|proficien|expert|solid|hands-on)\w*", re.I)
YEARS = re.compile(r"(\d{1,2})\s*\+?\s*(?:-\s*\d{1,2}\s*)?(?:years|yrs)", re.I)


def extract_jd(title: str, description: str) -> dict:
    must: list[str] = []
    nice: list[str] = []
    mode = None  # None | must | nice | other
    for raw in description.splitlines():
        line = raw.strip()
        if not line:
            continue
        if MUST_HDR.match(line):
            mode = "must"
            continue
        if NICE_HDR.match(line):
            mode = "nice"
            continue
        if OTHER_HDR.match(line):
            mode = "other"
            continue
        found = list(dict.fromkeys(c for c, *_ in find_skills(line, skills_context=True)))
        if not found:
            continue
        if mode == "other" and not (NICE_INLINE.search(line) or MUST_INLINE.search(line)):
            continue  # descriptive prose ("About the role") is not a requirement
        if mode == "nice" or (mode in (None, "other") and NICE_INLINE.search(line)):
            target = nice
        elif mode == "must" or (mode in (None, "other") and MUST_INLINE.search(line)):
            target = must
        else:
            target = must
        taken = {x for item in must + nice for x in item.split(" / ")}
        found = [sk for sk in found if sk not in taken]
        if not found:
            continue
        # "Selenium or Cypress" -> one alternative group: either skill satisfies it
        if len(found) > 1 and re.search(r"\bor\b", line, re.I) and not re.search(r"\band\b|,", line):
            target.append(" / ".join(found))
        else:
            target.extend(found)

    years = [int(m.group(1)) for m in YEARS.finditer(description)]
    min_years = min(years) if years else 0
    # Degree requirements are stated as minimums ("Bachelor's or Master's"): take the lowest
    # university degree mentioned; fall back to Diploma/Associate only if nothing else is mentioned.
    mentioned = [lvl for lvl, pat in DEGREES if pat.search(description)]
    university = [m for m in mentioned if m in ("PhD", "Master", "Bachelor")]
    education = university[-1] if university else (mentioned[-1] if mentioned else None)
    return {
        "title": title.strip(),
        "must_have": must[:12],
        "nice_to_have": nice[:12],
        "min_years": min_years,
        "education": education,
        "extractor": "rule-based-jd-extractor-v1",
    }


def query_text(jd: dict) -> str:
    """Compact query used for retrieval and reranking."""
    parts = [jd.get("title", "")]
    if jd.get("must_have"):
        parts.append("Required: " + ", ".join(jd["must_have"]))
    if jd.get("nice_to_have"):
        parts.append("Nice to have: " + ", ".join(jd["nice_to_have"]))
    if jd.get("min_years"):
        parts.append(f"{jd['min_years']}+ years experience")
    return ". ".join(p for p in parts if p)
