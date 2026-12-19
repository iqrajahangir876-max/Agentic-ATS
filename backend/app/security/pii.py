"""PII redaction for logs, traces and LLM prompts."""
from __future__ import annotations

import logging
import re

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?<!\w)(?:\+?\d[\d\s().-]{7,}\d)(?!\w)")
URL_RE = re.compile(r"https?://\S+|(?:www\.)?linkedin\.com/\S+", re.I)
CNIC_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b|\b\d{5}-\d{7}-\d\b")


IP_RE = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}(?::\d{1,5})?\b")


def redact(text: str) -> str:
    if not text:
        return text
    text = EMAIL_RE.sub("[EMAIL]", text)
    text = CNIC_SSN_RE.sub("[ID]", text)
    text = URL_RE.sub("[URL]", text)
    text = IP_RE.sub("[IP]", text)
    text = PHONE_RE.sub("[PHONE]", text)
    return text


class PIIRedactingFilter(logging.Filter):
    """Logging filter that scrubs emails / phones / ids / IPs from every log record.

    Redacts the message template and each string argument separately so that
    formatters expecting a specific args tuple (e.g. uvicorn access logs) keep working.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact(record.msg)
        if isinstance(record.args, tuple):
            record.args = tuple(redact(a) if isinstance(a, str) else a for a in record.args)
        elif isinstance(record.args, dict):
            record.args = {k: redact(v) if isinstance(v, str) else v for k, v in record.args.items()}
        return True


def install_log_redaction() -> None:
    f = PIIRedactingFilter()
    for name in ("", "uvicorn", "uvicorn.access", "uvicorn.error", "ats"):
        logger = logging.getLogger(name)
        logger.addFilter(f)
        for h in logger.handlers:
            h.addFilter(f)
