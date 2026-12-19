"""Measured latency per model id. p95 comes from real samples, never hardcoded."""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from contextlib import contextmanager

import numpy as np

_lock = threading.Lock()
_samples: dict[str, deque] = defaultdict(lambda: deque(maxlen=2000))
_pending: list[tuple[str, float]] = []


def record(model_id: str, ms: float) -> None:
    with _lock:
        _samples[model_id].append(ms)
        _pending.append((model_id, ms))


@contextmanager
def measure(model_id: str):
    t = time.perf_counter()
    box = {"ms": 0.0}
    try:
        yield box
    finally:
        box["ms"] = (time.perf_counter() - t) * 1000
        record(model_id, box["ms"])


def flush_to_db() -> None:
    """Persist pending samples so p95 survives restarts."""
    global _pending
    with _lock:
        pending, _pending = _pending, []
    if not pending:
        return
    from ..db import session_scope
    from ..models import ModelLatency

    with session_scope() as db:
        db.add_all([ModelLatency(model_id=m, latency_ms=ms) for m, ms in pending])


def load_from_db() -> None:
    from ..db import SessionLocal
    from ..models import ModelLatency

    db = SessionLocal()
    try:
        rows = db.query(ModelLatency).order_by(ModelLatency.id.desc()).limit(20000).all()
        with _lock:
            for r in reversed(rows):
                _samples[r.model_id].append(r.latency_ms)
    finally:
        db.close()


def stats(model_id: str) -> dict:
    with _lock:
        arr = np.array(_samples.get(model_id, []), dtype=float)
    if arr.size == 0:
        return {"p50_latency_ms": None, "p95_latency_ms": None, "samples": 0}
    return {
        "p50_latency_ms": round(float(np.percentile(arr, 50)), 2),
        "p95_latency_ms": round(float(np.percentile(arr, 95)), 2),
        "samples": int(arr.size),
    }
