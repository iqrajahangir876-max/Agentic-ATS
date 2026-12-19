"""Optional LLM via OpenRouter (OpenAI-compatible, openai SDK).

* Enabled only when OPENROUTER_API_KEY is set AND the "llm_enabled" setting is on.
* Retries with exponential backoff; on any failure callers fall back to the
  local rule-based judge. The app never crashes because the key is missing.
* The key is read from the environment only and is never logged.
"""
from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass

from ..config import get_settings
from ..registry.latency import record

log = logging.getLogger("ats.llm")

RULE_JUDGE_ID = "rule-based-judge-v1"
# USD per 1K tokens (input, output) - published OpenRouter prices, used when the API does not return cost.
PRICES = {
    "openai/gpt-4.1-mini": (0.0004, 0.0016),
    "openai/gpt-4.1-nano": (0.0001, 0.0004),
    "openai/gpt-4o-mini": (0.00015, 0.0006),
}


@dataclass
class LLMResponse:
    text: str
    model_id: str
    prompt_tokens: int
    completion_tokens: int
    cost_usd: float
    latency_ms: float


class LLMUnavailable(Exception):
    pass


def runtime_settings() -> dict:
    """LLM on/off and model name can be changed from the UI (stored in app_settings)."""
    s = get_settings()
    enabled, model = True, s.openrouter_model
    try:
        from ..db import SessionLocal
        from ..models import AppSetting

        db = SessionLocal()
        try:
            row = db.get(AppSetting, "llm_enabled")
            if row is not None:
                enabled = bool(row.value)
            row = db.get(AppSetting, "openrouter_model")
            if row is not None and row.value:
                model = str(row.value)
        finally:
            db.close()
    except Exception:
        pass
    return {"key_present": s.llm_enabled, "enabled": enabled and s.llm_enabled, "user_toggle": enabled, "model": model}


def llm_active() -> bool:
    return runtime_settings()["enabled"]


def active_judge_id() -> str:
    rs = runtime_settings()
    return rs["model"] if rs["enabled"] else RULE_JUDGE_ID


_client = None


def _get_client():
    global _client
    if _client is None:
        from openai import OpenAI

        s = get_settings()
        _client = OpenAI(api_key=s.openrouter_api_key, base_url=s.openrouter_base_url, timeout=s.llm_timeout_s,
                         max_retries=0)
    return _client


NON_RETRYABLE = {400, 401, 402, 403, 404}
BREAKER_SECONDS = 300
_state = {"last_error": None, "last_error_at": 0.0, "open_until": 0.0, "last_ok_at": 0.0}


def status() -> dict:
    """Health of the LLM path, shown in the UI (never includes the key)."""
    now = time.time()
    return {"last_error": _state["last_error"], "breaker_open": now < _state["open_until"],
            "breaker_seconds_left": max(0, round(_state["open_until"] - now)),
            "last_ok_at": _state["last_ok_at"] or None}


def _describe(exc: Exception) -> tuple[int | None, str]:
    code = getattr(exc, "status_code", None)
    msg = ""
    body = getattr(exc, "body", None)
    if isinstance(body, dict):
        msg = str(body.get("message", ""))[:160]
    reason = {401: "invalid API key", 402: "insufficient OpenRouter credits", 403: "forbidden",
              404: "model not found", 429: "rate limited"}.get(code or 0, type(exc).__name__)
    return code, f"{code or ''} {reason}{': ' + msg if msg and code not in (402,) else ''}".strip()


def chat(system: str, user: str, max_tokens: int = 600, retries: int = 2, json_mode: bool = True) -> LLMResponse:
    rs = runtime_settings()
    if not rs["enabled"]:
        raise LLMUnavailable("LLM disabled or OPENROUTER_API_KEY not set")
    if time.time() < _state["open_until"]:
        raise LLMUnavailable(f"LLM circuit breaker open after: {_state['last_error']}")
    model = rs["model"]
    last_exc: Exception | None = None
    for attempt in range(retries):
        t = time.perf_counter()
        try:
            kwargs = dict(
                model=model,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                max_tokens=max_tokens,
                temperature=0,
                extra_body={"usage": {"include": True}},
            )
            if json_mode:
                kwargs["response_format"] = {"type": "json_object"}
            resp = _get_client().chat.completions.create(**kwargs)
            ms = (time.perf_counter() - t) * 1000
            record(model, ms)
            u = resp.usage
            pt = getattr(u, "prompt_tokens", 0) or 0
            ct = getattr(u, "completion_tokens", 0) or 0
            cost = getattr(u, "cost", None)
            if cost is None:
                pin, pout = PRICES.get(model, (0.0004, 0.0016))
                cost = pt / 1000 * pin + ct / 1000 * pout
            content = resp.choices[0].message.content
            if not content:
                raise LLMUnavailable("empty completion")
            _state["last_error"] = None
            _state["last_ok_at"] = time.time()
            return LLMResponse(content, model, pt, ct, float(cost), ms)
        except Exception as exc:
            last_exc = exc
            code, desc = _describe(exc)
            _state["last_error"], _state["last_error_at"] = desc, time.time()
            log.warning("LLM call failed (attempt %d/%d): %s", attempt + 1, retries, desc)
            if code in NON_RETRYABLE:
                _state["open_until"] = time.time() + BREAKER_SECONDS  # don't hammer a failing account
                break
            if attempt < retries - 1:
                time.sleep(min(8.0, 0.8 * (2 ** attempt)))  # exponential backoff
    else:
        # transient errors exhausted all retries: short breaker so the rest of the run falls back fast
        _state["open_until"] = time.time() + 60
    raise LLMUnavailable(f"LLM failed: {_state['last_error']}")


def reset_breaker() -> None:
    _state["open_until"] = 0.0


def parse_json(text: str) -> dict:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            return json.loads(m.group(0))
        raise
