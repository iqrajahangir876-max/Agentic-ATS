"""Model registry: every model the system uses, with measured p95 latency and model cards."""
from __future__ import annotations

import json
import re

from ..agents import llm
from ..config import DOCS_DIR, EVAL_DIR, get_settings
from ..parsing.ocr import tesseract_version
from ..ranking import reranker
from ..retrieval import dense
from .latency import stats

CARDS_DIR = DOCS_DIR / "model_cards"


def _entries() -> list[dict]:
    s = get_settings()
    rs = llm.runtime_settings()
    pin, pout = llm.PRICES.get(rs["model"], (0.0004, 0.0016))
    return [
        {"id": "pymupdf+python-docx parser", "card": "parser", "task": "document parsing (PDF/DOCX → lines with page + bbox)",
         "version": _pkg_version("pymupdf") + " / python-docx " + _pkg_version("python-docx"), "licence": "AGPL-3.0 / MIT",
         "cost_per_1k_tokens": 0.0, "fallback": "tesseract-ocr", "active": True, "latency_key": "pymupdf+python-docx parser"},
        {"id": "tesseract-ocr", "card": "tesseract", "task": "OCR fallback for scanned PDF pages",
         "version": tesseract_version(), "licence": "Apache-2.0", "cost_per_1k_tokens": 0.0,
         "fallback": "skip page with warning", "active": tesseract_version() != "unavailable", "latency_key": "tesseract-ocr"},
        {"id": s.embedding_model, "card": "bge-small", "task": "dense embeddings for retrieval (384-d)",
         "version": "v1.5", "licence": "MIT", "cost_per_1k_tokens": 0.0, "fallback": dense.FALLBACK_ID,
         "active": dense.active_model_id() == s.embedding_model, "latency_key": s.embedding_model},
        {"id": "bm25-okapi", "card": "bm25", "task": "lexical retrieval (keyword ranking)",
         "version": "rank_bm25 " + _pkg_version("rank-bm25"), "licence": "Apache-2.0", "cost_per_1k_tokens": 0.0,
         "fallback": None, "active": True, "latency_key": "bm25-okapi"},
        {"id": s.reranker_model, "card": "cross-encoder", "task": "cross-encoder reranking of top-50",
         "version": "MiniLM-L-6-v2", "licence": "Apache-2.0", "cost_per_1k_tokens": 0.0, "fallback": reranker.FALLBACK_ID,
         "active": reranker.active_model_id() == s.reranker_model, "latency_key": s.reranker_model},
        {"id": rs["model"], "card": "llm-judge", "task": "rubric judge + evidence-cited explanation wording (OpenRouter)",
         "version": rs["model"].split("/")[-1], "licence": "Proprietary (API)", "cost_per_1k_tokens": round((pin + pout) / 2, 6),
         "cost_detail": {"input_per_1k": pin, "output_per_1k": pout}, "fallback": llm.RULE_JUDGE_ID,
         "active": rs["enabled"], "latency_key": rs["model"]},
        {"id": llm.RULE_JUDGE_ID, "card": "rule-judge", "task": "deterministic rubric judge + template explanations (fallback)",
         "version": "1.0", "licence": "MIT (this project)", "cost_per_1k_tokens": 0.0, "fallback": None,
         "active": not rs["enabled"], "latency_key": None},
        {"id": dense.FALLBACK_ID, "card": "hashing-fallback", "task": "fallback embedding when the neural model is unavailable",
         "version": "1.0", "licence": "MIT (this project)", "cost_per_1k_tokens": 0.0, "fallback": None,
         "active": dense.active_model_id() == dense.FALLBACK_ID, "latency_key": dense.FALLBACK_ID},
    ]


def _pkg_version(name: str) -> str:
    try:
        from importlib.metadata import version

        return version(name)
    except Exception:
        return "unknown"


def list_models() -> list[dict]:
    out = []
    for e in _entries():
        st = stats(e["latency_key"]) if e["latency_key"] else {"p50_latency_ms": None, "p95_latency_ms": None, "samples": 0}
        item = {k: v for k, v in e.items() if k not in ("latency_key", "card")}
        item.update(st)
        item["latency_note"] = "measured" if st["samples"] else "no samples yet (run a ranking)"
        out.append(item)
    return out


def _slug(model_id: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", model_id.lower()).strip("-")


def find(model_id: str) -> dict | None:
    for e in _entries():
        if e["id"] == model_id or _slug(e["id"]) == _slug(model_id) or e["card"] == model_id:
            return e
    return None


def model_card(model_id: str) -> dict | None:
    e = find(model_id)
    if not e:
        return None
    path = CARDS_DIR / f"{e['card']}.md"
    md = path.read_text(encoding="utf-8") if path.exists() else f"# {e['id']}\n\nNo card written yet."
    evaluation = None
    res = EVAL_DIR / "results.json"
    if res.exists():
        try:
            evaluation = json.loads(res.read_text(encoding="utf-8")).get("summary")
        except Exception:
            evaluation = None
    st = stats(e["latency_key"]) if e["latency_key"] else {}
    return {"id": e["id"], "task": e["task"], "version": e["version"], "licence": e["licence"], "owner": "Agentic ATS team",
            "fallback": e["fallback"], "markdown": md, "measured_latency": st, "evaluation": evaluation}
