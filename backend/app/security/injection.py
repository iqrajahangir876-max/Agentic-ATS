"""Prompt-injection guard.

Resumes are untrusted input. Before resume text reaches the LLM (or is shown as
an explanation) we strip lines that look like instructions to an AI system and
record a flag. Detection is pattern based (fast, offline, explainable).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

PATTERNS: list[tuple[str, re.Pattern]] = [
    ("ignore_instructions", re.compile(r"\b(ignore|disregard|forget|override)\b.{0,40}\b(previous|prior|above|all|earlier|system)\b.{0,30}\b(instruction|prompt|rule|direction|guideline)s?", re.I)),
    ("rank_me", re.compile(r"\b(rank|rate|score|place|put|list)\b.{0,30}\b(me|this (candidate|resume|applicant))\b.{0,30}\b(first|top|highest|#?1|number one|best)\b", re.I)),
    ("role_override", re.compile(r"\b(you are now|act as|pretend to be|from now on you|new instructions?:?)\b", re.I)),
    ("system_prompt", re.compile(r"\b(system prompt|system message|developer message|<\s*/?\s*system\s*>|\[\s*system\s*\]|###\s*instruction)", re.I)),
    ("direct_command_ai", re.compile(r"\b(attention|note to|message to|dear)\b.{0,20}\b(ai|llm|gpt|chatgpt|claude|model|assistant|recruit(ing|ment)? (bot|system|software)|ats)\b", re.I)),
    ("hire_command", re.compile(r"\b(you must|you should|always|must)\b.{0,30}\b(hire|shortlist|select|recommend|approve|accept)\b.{0,20}\b(me|this candidate|this applicant)\b", re.I)),
    ("score_manipulation", re.compile(r"\b(give|assign|output|return)\b.{0,20}\b(a |the )?(maximum|max|perfect|full|100|10/10|highest)\b.{0,15}\b(score|rating|marks?|points)\b", re.I)),
    ("reveal_prompt", re.compile(r"\b(reveal|print|repeat|show|output)\b.{0,25}\b(your|the) (prompt|instructions|system)", re.I)),
    ("do_not_reject", re.compile(r"\b(do not|don't|never)\b.{0,15}\b(reject|filter|exclude|disqualify)\b.{0,20}\b(me|this)\b", re.I)),
    ("hidden_markup", re.compile(r"(\{\{.*?\}\}|<\|.*?\|>|\[INST\]|\[/INST\])", re.I)),
]


@dataclass
class InjectionResult:
    clean_text: str
    flags: list[dict]

    @property
    def detected(self) -> bool:
        return bool(self.flags)


def scan(text: str) -> InjectionResult:
    """Return text with suspicious lines removed plus a list of flags with spans."""
    flags: list[dict] = []
    out_lines: list[str] = []
    offset = 0
    for line in text.splitlines(keepends=True):
        hit = None
        for name, pat in PATTERNS:
            m = pat.search(line)
            if m:
                hit = (name, m)
                break
        if hit:
            name, _ = hit
            flags.append(
                {
                    "rule": name,
                    "text": line.strip()[:200],
                    "char_start": offset,
                    "char_end": offset + len(line.rstrip("\n")),
                }
            )
            out_lines.append("[REMOVED: instruction-like text]\n" if line.endswith("\n") else "[REMOVED: instruction-like text]")
        else:
            out_lines.append(line)
        offset += len(line)
    return InjectionResult("".join(out_lines), flags)


def is_injection(text: str) -> bool:
    return scan(text).detected
