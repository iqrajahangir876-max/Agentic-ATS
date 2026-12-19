"""FastAPI application entry point. OpenAPI docs at /docs."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from .api.v1 import auth, candidates, jobs, misc, pipeline, rankings, settings as settings_api
from .config import get_settings
from .db import init_db
from .errors import install_error_handlers
from .security.pii import install_log_redaction
from .security.ratelimit import limiter

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
install_log_redaction()
log = logging.getLogger("ats")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    from .registry.latency import load_from_db

    load_from_db()
    from .agents.runner import resume_interrupted

    n = resume_interrupted()
    if n:
        log.info("Resumed %d interrupted ranking run(s) from checkpoints", n)
    s = get_settings()
    import threading

    def _warmup():  # load neural models in the background so the first ranking is fast
        try:
            from .ranking import reranker
            from .retrieval import dense
            from .retrieval.index_versioning import index_manager

            dense.embed(["warm up"], is_query=True)
            reranker.rerank("warm up", ["warm up"])
            index_manager.get()
            from .agents import llm

            if llm.llm_active():  # one tiny probe so the UI shows the real LLM status from the start
                try:
                    llm.chat("Reply with JSON only.", 'Return {"ok": true}', max_tokens=10, retries=1)
                except Exception:
                    pass
        except Exception as exc:  # pragma: no cover
            log.warning("warm-up failed: %s", exc)

    threading.Thread(target=_warmup, daemon=True).start()
    log.info("LLM judge: %s", "OpenRouter (" + s.openrouter_model + ")" if s.llm_enabled else "local rule-based (no key)")
    yield
    from .registry.latency import flush_to_db

    flush_to_db()


app = FastAPI(
    title="Agentic ATS API",
    version="1.0.0",
    description="Evidence-based, human-in-the-loop applicant tracking with hybrid retrieval and agent traces.",
    lifespan=lifespan,
)
app.state.limiter = limiter


@app.exception_handler(RateLimitExceeded)
async def _rate_limited(_, exc: RateLimitExceeded):
    return JSONResponse(status_code=429, content={"error": {"code": "rate_limited", "message": f"Too many requests: {exc.detail}",
                                                            "details": None}})


app.add_middleware(SlowAPIMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
install_error_handlers(app)

API = "/api/v1"
for r in (auth.router, jobs.router, candidates.router, rankings.router, pipeline.router, settings_api.router, misc.router):
    app.include_router(r, prefix=API)


@app.get("/api/v1/health", tags=["health"])
def health():
    from .agents import llm

    st = llm.status()
    active = llm.llm_active()
    degraded = active and bool(st["last_error"])
    return {"status": "ok", "llm_active": active, "judge": llm.active_judge_id(), "llm_degraded": degraded,
            "llm_last_error": st["last_error"]}
