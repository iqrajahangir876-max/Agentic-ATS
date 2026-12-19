"""Skill normalisation via a synonym map (skills_synonyms.json)."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

_FILE = Path(__file__).with_name("skills_synonyms.json")

# Short / ambiguous aliases that only count when written in a skills-like context
# or with exact casing, to avoid false positives ("go" the verb, "r", "pm", "cv").
AMBIGUOUS = {"go", "r", "pm", "cv", "dl", "ml", "rn", "ts", "py", "tf", "shell", "security", "spring",
             "rest", "compose", "node", "analytics", "visualization", "containers", "stats", "ux", "rails", "unix", "kube"}
CASE_SENSITIVE = {"go": "Go", "r": "R", "pm": "PM", "cv": "CV", "dl": "DL", "ml": "ML", "rn": "RN", "ts": "TS", "tf": "TF"}


@lru_cache
def _data() -> dict:
    return json.loads(_FILE.read_text(encoding="utf-8"))


def synonyms() -> dict[str, str]:
    return _data()["synonyms"]


def canonical_skills() -> list[str]:
    return _data()["canonical"]


def normalize_skill(raw: str) -> str | None:
    key = raw.strip().lower().strip(".,;:()")
    return synonyms().get(key)


@lru_cache
def _pattern() -> re.Pattern:
    keys = sorted(synonyms().keys(), key=len, reverse=True)
    alt = "|".join(re.escape(k) for k in keys)
    return re.compile(rf"(?<![A-Za-z0-9+#.])({alt})(?![A-Za-z0-9+#])", re.I)


def find_skills(text: str, skills_context: bool = False) -> list[tuple[str, int, int, str]]:
    """Return (canonical, start, end, matched_text) for every skill mention in text."""
    out = []
    for m in _pattern().finditer(text):
        matched = m.group(1)
        key = matched.lower()
        if key in CASE_SENSITIVE:
            # short acronyms count only with exact casing ("ML", "Go", "R")
            if matched != CASE_SENSITIVE[key]:
                continue
            if key in ("go", "r", "pm", "cv") and not skills_context:
                continue
        elif key in AMBIGUOUS and not skills_context:
            continue
        canon = synonyms()[key]
        out.append((canon, m.start(1), m.end(1), matched))
    return out


def normalize_list(items: list[str]) -> list[str]:
    seen, out = set(), []
    for it in items:
        parts = [p for p in (x.strip() for x in it.split("/")) if p] if " / " in it else [it]
        c = " / ".join(normalize_skill(p) or p for p in parts) if len(parts) > 1 else (normalize_skill(it) or it.strip())
        if c and c.lower() not in seen:
            seen.add(c.lower())
            out.append(c)
    return out
