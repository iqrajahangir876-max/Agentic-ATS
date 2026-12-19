"""Dense retrieval with sentence-transformers (BAAI/bge-small-en-v1.5).

If the neural model cannot be loaded (no internet on first run, or tests in
light mode), we fall back to a deterministic hashed bag-of-words embedding so the
system keeps working. The registry reports which one is active.
"""
from __future__ import annotations

import hashlib
import logging
import re
import threading

import numpy as np

from ..config import get_settings
from ..registry.latency import measure

log = logging.getLogger("ats.dense")
_lock = threading.Lock()
_model = None
_active_id: str | None = None
HASH_DIM = 384
FALLBACK_ID = "hashing-bow-384 (fallback)"
BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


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
            from sentence_transformers import SentenceTransformer

            _model = SentenceTransformer(s.embedding_model, device="cpu")
            _active_id = s.embedding_model
        except Exception as exc:  # pragma: no cover - depends on environment
            log.warning("Embedding model unavailable (%s); using hashing fallback", exc)
            _active_id = FALLBACK_ID


def active_model_id() -> str:
    _load()
    return _active_id  # type: ignore[return-value]


def _hash_embed(texts: list[str]) -> np.ndarray:
    out = np.zeros((len(texts), HASH_DIM), dtype=np.float32)
    for i, t in enumerate(texts):
        for tok in re.findall(r"[a-z0-9+#]+", t.lower()):
            h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
            out[i, h % HASH_DIM] += 1.0 if (h >> 8) & 1 else -1.0
    norms = np.linalg.norm(out, axis=1, keepdims=True)
    norms[norms == 0] = 1
    return out / norms


def embed(texts: list[str], is_query: bool = False) -> np.ndarray:
    _load()
    with measure(_active_id):  # type: ignore[arg-type]
        if _model is None:
            return _hash_embed(texts)
        if is_query:
            texts = [BGE_QUERY_PREFIX + t for t in texts]
        vecs = _model.encode(texts, batch_size=16, normalize_embeddings=True, show_progress_bar=False)
        return np.asarray(vecs, dtype=np.float32)
