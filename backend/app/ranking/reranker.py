"""Cross-encoder reranker (cross-encoder/ms-marco-MiniLM-L-6-v2), run only on the top N fused results.

Raw logits are calibrated to 0-100 with a temperature sigmoid: 100 * sigmoid(logit / T).
The calibration is per-candidate (not min-max over the batch) so a candidate's
semantic score does not change just because the pool changed.
"""
from __future__ import annotations

import logging
import math
import re
import threading

from ..config import get_settings
from ..registry.latency import measure

log = logging.getLogger("ats.reranker")
_lock = threading.Lock()
_model = None
_active_id: str | None = None
FALLBACK_ID = "token-overlap-reranker (fallback)"
TEMPERATURE = 3.0


def _load():
    global _model, _active_id
    with _lock:
        if _active_id is not None:
            return
        s = get_settings()
        if s.ats_light_models:
            _active_id = FALLBACK_ID
            return
        try:
            from sentence_transformers import CrossEncoder

            _model = CrossEncoder(s.reranker_model, device="cpu", max_length=512)
            _active_id = s.reranker_model
        except Exception as exc:  # pragma: no cover
            log.warning("Reranker unavailable (%s); using token overlap fallback", exc)
            _active_id = FALLBACK_ID


def active_model_id() -> str:
    _load()
    return _active_id  # type: ignore[return-value]


def calibrate(logit: float) -> float:
    return round(100.0 / (1.0 + math.exp(-logit / TEMPERATURE)), 2)


def _overlap(q: str, d: str) -> float:
    qt = set(re.findall(r"[a-z0-9+#]+", q.lower()))
    dt = set(re.findall(r"[a-z0-9+#]+", d.lower()))
    if not qt:
        return 0.0
    return (len(qt & dt) / len(qt)) * 8 - 4  # pseudo-logit in [-4, 4]


def rerank(query: str, docs: list[str]) -> list[float]:
    """Return raw relevance logits for each doc."""
    _load()
    if not docs:
        return []
    with measure(_active_id):  # type: ignore[arg-type]
        if _model is None:
            return [_overlap(query, d) for d in docs]
        scores = _model.predict([(query, d) for d in docs], batch_size=16, show_progress_bar=False)
        return [float(x) for x in scores]


def passage_for(text: str, max_chars: int = 1800) -> str:
    """Pick the most informative part of a resume for the 512-token cross-encoder window."""
    return re.sub(r"\s+", " ", text)[:max_chars]
