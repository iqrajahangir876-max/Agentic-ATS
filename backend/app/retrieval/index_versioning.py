"""Versioned hybrid index (BM25 + dense/FAISS).

Each build gets a version id + timestamp + embedding model id stored in the DB.
Every ranking run records which version it used. Embeddings are cached per
candidate (keyed by text hash) so rebuilding after an upload is fast; erasure
deletes the cache entry and every older index version that contained the vector.
"""
from __future__ import annotations

import hashlib
import json
import logging
import shutil
import threading
import time
from dataclasses import dataclass
from datetime import datetime

import numpy as np

from ..config import INDEX_DIR, get_settings
from ..db import SessionLocal
from ..models import Candidate, IndexVersion
from . import dense
from .bm25 import BM25Index, tokenize
from .fusion import rrf

log = logging.getLogger("ats.index")
CACHE_DIR = INDEX_DIR / "emb_cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)

try:
    import faiss  # type: ignore

    HAS_FAISS = True
except Exception:  # pragma: no cover
    HAS_FAISS = False


def doc_text(c: Candidate) -> str:
    """Text used for retrieval: injection-stripped + sensitive-masked resume text."""
    return c.clean_text or c.full_text or ""


@dataclass
class LoadedIndex:
    version: str
    model_id: str
    ids: list[int]
    bm25: BM25Index
    emb: np.ndarray
    faiss_index: object | None


class IndexManager:
    def __init__(self):
        self._lock = threading.RLock()
        self._loaded: LoadedIndex | None = None

    # ---------- build ----------
    def _cached_embeddings(self, cands: list[Candidate], model_id: str) -> np.ndarray:
        model_tag = hashlib.md5(model_id.encode()).hexdigest()[:8]
        vecs: list[np.ndarray | None] = []
        missing: list[int] = []
        for i, c in enumerate(cands):
            h = hashlib.md5(doc_text(c).encode()).hexdigest()[:12]
            p = CACHE_DIR / f"{c.id}_{model_tag}_{h}.npy"
            if p.exists():
                vecs.append(np.load(p))
            else:
                vecs.append(None)
                missing.append(i)
        if missing:
            new = dense.embed([doc_text(cands[i])[:4000] for i in missing])
            for j, i in enumerate(missing):
                c = cands[i]
                h = hashlib.md5(doc_text(c).encode()).hexdigest()[:12]
                for old in CACHE_DIR.glob(f"{c.id}_*.npy"):
                    old.unlink(missing_ok=True)
                np.save(CACHE_DIR / f"{c.id}_{model_tag}_{h}.npy", new[j])
                vecs[i] = new[j]
        if not vecs:
            return np.zeros((0, dense.HASH_DIM), dtype=np.float32)
        return np.vstack(vecs).astype(np.float32)

    def build(self, reason: str = "manual") -> IndexVersion:
        with self._lock:
            db = SessionLocal()
            try:
                cands = db.query(Candidate).order_by(Candidate.id).all()
                model_id = dense.active_model_id()
                emb = self._cached_embeddings(cands, model_id)
                version = datetime.utcnow().strftime("v%Y%m%d-%H%M%S-") + hashlib.md5(
                    str(time.time()).encode()).hexdigest()[:4]
                path = INDEX_DIR / version
                path.mkdir(parents=True, exist_ok=True)
                ids = [c.id for c in cands]
                tokenized = [tokenize(doc_text(c)) for c in cands]
                np.save(path / "embeddings.npy", emb)
                (path / "ids.json").write_text(json.dumps(ids))
                (path / "bm25_tokens.json").write_text(json.dumps(tokenized))
                fidx = None
                if HAS_FAISS and len(ids):
                    fidx = faiss.IndexFlatIP(emb.shape[1])
                    fidx.add(emb)
                    faiss.write_index(fidx, str(path / "index.faiss"))
                (path / "meta.json").write_text(json.dumps({"version": version, "model": model_id, "reason": reason,
                                                            "doc_count": len(ids)}))
                db.query(IndexVersion).update({IndexVersion.is_active: False})
                iv = IndexVersion(version=version, embedding_model=model_id, doc_count=len(ids),
                                  path=str(path), is_active=True)
                db.add(iv)
                db.commit()
                self._loaded = LoadedIndex(version, model_id, ids, BM25Index(tokenized), emb, fidx)
                log.info("Built index %s with %d docs (%s)", version, len(ids), reason)
                return iv
            finally:
                db.close()

    # ---------- load ----------
    def _load_active(self) -> LoadedIndex | None:
        db = SessionLocal()
        try:
            iv = db.query(IndexVersion).filter(IndexVersion.is_active.is_(True)).order_by(IndexVersion.id.desc()).first()
            if not iv:
                return None
            from pathlib import Path

            p = Path(iv.path)
            if not (p / "ids.json").exists():
                return None
            ids = json.loads((p / "ids.json").read_text())
            tokenized = json.loads((p / "bm25_tokens.json").read_text())
            emb = np.load(p / "embeddings.npy")
            fidx = faiss.read_index(str(p / "index.faiss")) if HAS_FAISS and (p / "index.faiss").exists() else None
            return LoadedIndex(iv.version, iv.embedding_model, ids, BM25Index(tokenized), emb, fidx)
        finally:
            db.close()

    def get(self) -> LoadedIndex:
        with self._lock:
            if self._loaded is None:
                self._loaded = self._load_active()
            if self._loaded is None:
                self.build("initial")
            return self._loaded  # type: ignore[return-value]

    def invalidate(self):
        with self._lock:
            self._loaded = None

    # ---------- search ----------
    def search(self, query: str, allowed_ids: set[int] | None = None, top_k: int | None = None,
               mode: str = "hybrid") -> dict:
        """Return ranked lists. mode in {bm25, dense, hybrid}."""
        s = get_settings()
        top_k = top_k or s.retrieve_top_k
        idx = self.get()
        n = len(idx.ids)
        result = {"index_version": idx.version, "embedding_model": idx.model_id, "bm25": [], "dense": [], "fused": [],
                  "bm25_ms": 0.0, "dense_ms": 0.0}
        if n == 0:
            return result
        mask = np.array([allowed_ids is None or i in allowed_ids for i in idx.ids])
        if mode in ("bm25", "hybrid"):
            t = time.perf_counter()
            bs = idx.bm25.scores(query)
            bs = np.where(mask, bs, -np.inf)
            order = [int(i) for i in np.argsort(-bs) if np.isfinite(bs[i]) and bs[i] > 0][:top_k]
            result["bm25"] = [(idx.ids[i], float(bs[i])) for i in order]
            result["bm25_ms"] = (time.perf_counter() - t) * 1000
            from ..registry.latency import record

            record("bm25-okapi", result["bm25_ms"])
        if mode in ("dense", "hybrid"):
            t = time.perf_counter()
            q = dense.embed([query], is_query=True)
            if idx.faiss_index is not None:
                sims_all, rows = idx.faiss_index.search(q, n)
                pairs = [(int(r), float(sc)) for r, sc in zip(rows[0], sims_all[0]) if r >= 0 and mask[r]]
            else:
                sims = idx.emb @ q[0]
                pairs = [(int(r), float(sims[r])) for r in np.argsort(-sims) if mask[r]]
            result["dense"] = [(idx.ids[r], sc) for r, sc in pairs[:top_k]]
            result["dense_ms"] = (time.perf_counter() - t) * 1000
        lists = []
        if result["bm25"]:
            lists.append([d for d, _ in result["bm25"]])
        if result["dense"]:
            lists.append([d for d, _ in result["dense"]])
        result["fused"] = rrf(lists, k=s.rrf_k)[:top_k]
        return result

    # ---------- erasure ----------
    def erase_candidate(self, candidate_id: int) -> dict:
        return self.erase_candidates([candidate_id])

    def erase_candidates(self, candidate_ids: list[int]) -> dict:
        """Remove cached embeddings, rebuild once, and delete older versions that held the vectors."""
        with self._lock:
            removed_cache = 0
            for cid in candidate_ids:
                for p in CACHE_DIR.glob(f"{cid}_*.npy"):
                    p.unlink(missing_ok=True)
                    removed_cache += 1
            erased = set(candidate_ids)
            new = self.build(reason=f"erasure of candidate(s) {sorted(erased)}")
            db = SessionLocal()
            purged = []
            try:
                for iv in db.query(IndexVersion).filter(IndexVersion.version != new.version).all():
                    from pathlib import Path

                    p = Path(iv.path)
                    if p.exists():
                        ids = json.loads((p / "ids.json").read_text()) if (p / "ids.json").exists() else []
                        if erased & set(ids):
                            shutil.rmtree(p, ignore_errors=True)
                            iv.path = ""
                            iv.doc_count = 0
                            purged.append(iv.version)
                db.commit()
            finally:
                db.close()
            return {"new_index_version": new.version, "purged_versions": purged, "removed_cache_files": removed_cache}


index_manager = IndexManager()
