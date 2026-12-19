"""Runs the agent state machine for a ranking job.

* Checkpoint (state + context) is saved to the DB after every transition, so a
  run interrupted by a restart resumes from its last state.
* Caps: max steps per run, max retries per tool (registry), overall timeout.
* Every step is written as a TraceStep row (agent, tool, model, latency, tokens, cost).
"""
from __future__ import annotations

import json
import logging
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from ..config import get_settings, load_default_weights
from ..db import SessionLocal
from ..models import Application, Job, RankingRun, TraceStep
from ..parsing.ocr import tesseract_version
from ..registry.latency import flush_to_db
from ..security.pii import redact
from . import llm
from .agents import build_agents, build_registry
from .state_machine import S, StateMachine

log = logging.getLogger("ats.runner")
_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="ranker")


class Tracer:
    def __init__(self, run_id: str):
        self.run_id = run_id
        self.total_ms = 0.0
        self.total_cost = 0.0

    def step(self, state, agent, tool, model_id, input_summary, output_summary, latency_ms, tokens=0, cost=0.0,
             status="ok", attempts=1):
        db = SessionLocal()
        try:
            n = db.query(TraceStep).filter(TraceStep.run_id == self.run_id).count()
            db.add(TraceStep(
                run_id=self.run_id, step_no=n + 1, state=state, agent=agent, tool=tool, model_id=model_id,
                input_summary=redact(str(input_summary))[:1000],
                output_summary=redact(str(output_summary))[:1000] + (f" (attempts={attempts})" if attempts > 1 else ""),
                latency_ms=round(latency_ms, 2), tokens=int(tokens), cost_usd=float(cost), status=status))
            db.commit()
        finally:
            db.close()
        self.total_ms += latency_ms
        self.total_cost += cost


def create_run(db, job: Job, weights: dict | None, filters: dict | None, user_id: int | None) -> RankingRun:
    from ..api.v1.settings import get_weights

    run = RankingRun(
        id=str(uuid.uuid4()), job_id=job.id, status="queued", state=S.PLAN.value, state_history=[S.PLAN.value],
        weights=weights or get_weights(db), filters=filters or {}, created_by=user_id,
        checkpoint={"job": {"id": job.id, "title": job.title, "description": job.description,
                            "structured": job.structured, "structured_edited": job.structured_edited}},
    )
    db.add(run)
    db.commit()
    return run


def submit(run_id: str) -> None:
    _executor.submit(execute, run_id)


def _save(run_id: str, sm: StateMachine, ctx: dict, status: str, **extra) -> None:
    db = SessionLocal()
    try:
        run = db.get(RankingRun, run_id)
        run.state = sm.state.value
        run.state_history = list(sm.history)
        run.checkpoint = json.loads(json.dumps(ctx, default=str))  # deep copy -> JSON column change detected
        run.status = status
        run.steps = (run.steps or 0) + 1
        for k, v in extra.items():
            setattr(run, k, v)
        db.commit()
    finally:
        db.close()


def execute(run_id: str) -> None:
    s = get_settings()
    db = SessionLocal()
    try:
        run = db.get(RankingRun, run_id)
        if not run or run.status in ("done", "failed", "awaiting_human"):
            return
        ctx = dict(run.checkpoint or {})
        ctx.setdefault("weights", run.weights or load_default_weights())
        ctx.setdefault("filters", run.filters or {})
        ctx.setdefault("critic_loops", 0)
        sm = StateMachine(run.state, run.state_history, ctx["critic_loops"])
        steps_done = run.steps or 0
        resumed = steps_done > 0
        run.status = "running"
        db.commit()
    finally:
        db.close()

    tracer = Tracer(run_id)
    if resumed:
        tracer.step(sm.state.value, "Runner", None, None, "resume", f"resumed from checkpoint at {sm.state.value}", 0.0)
    agents = build_agents(build_registry())
    started = time.perf_counter()
    while not sm.terminal and sm.state != S.AWAIT_HUMAN:
        if steps_done >= s.max_agent_steps:
            _fail(run_id, sm, ctx, tracer, f"step cap reached ({s.max_agent_steps})")
            return
        if time.perf_counter() - started > s.run_timeout_s:
            _fail(run_id, sm, ctx, tracer, f"timeout after {s.run_timeout_s}s")
            return
        agent = agents[sm.state]
        try:
            nxt = agent.run(ctx, tracer)
        except Exception as exc:
            log.exception("agent %s failed", agent.name)
            _fail(run_id, sm, ctx, tracer, f"{agent.name} failed: {exc}")
            return
        sm.transition(nxt)
        ctx["critic_loops"] = sm.critic_loops
        steps_done += 1
        _save(run_id, sm, ctx, "running")

    result = build_result(run_id, ctx)
    _save(run_id, sm, ctx, "awaiting_human", result=result, index_version=ctx.get("index_version"),
          total_latency_ms=round(tracer.total_ms, 2), total_cost_usd=round(tracer.total_cost, 6))
    _sync_pipeline(ctx)
    tracer.step(S.AWAIT_HUMAN.value, "Runner", None, None, "ranking complete",
                "waiting for a human to review the shortlist (no automatic decisions)", 0.0)
    try:
        flush_to_db()
    except Exception:
        pass


def _fail(run_id, sm, ctx, tracer, reason):
    tracer.step(sm.state.value, "Runner", None, None, "failure", reason, 0.0, status="error")
    if sm.can(S.FAILED):
        sm.transition(S.FAILED)
    _save(run_id, sm, ctx, "failed", error=redact(reason)[:1000], finished_at=datetime.utcnow())


def models_used(ctx: dict) -> list[str]:
    ids = ["pymupdf (parser)", f"tesseract {tesseract_version()} (OCR)", ctx.get("embedding_model"),
           ctx.get("reranker_model")]
    ids += ctx.get("judges_used") or [llm.RULE_JUDGE_ID]
    return [i for i in ids if i]


def build_result(run_id: str, ctx: dict) -> dict:
    items = ctx.get("items", [])
    r = ctx.get("retrieval", {})
    used = models_used(ctx)
    reranked = {x["candidate_id"]: x for x in ctx.get("reranked", [])}
    out = []
    for rank, it in enumerate(items, start=1):
        cid = it["candidate_id"]
        exp = it.get("explanation") or {}
        cand_models = [m for m in used if m not in (ctx.get("judges_used") or [])] + [exp.get("judge", llm.RULE_JUDGE_ID)]
        out.append({
            **it, "rank": rank, "models_used": cand_models,
            "must_have_pass": not it["gaps"],
            "retrieval": {"bm25_rank": r.get("bm25_rank", {}).get(str(cid)), "dense_rank": r.get("dense_rank", {}).get(str(cid)),
                          "rrf_score": r.get("rrf", {}).get(str(cid)),
                          "reranker_logit": reranked.get(cid, {}).get("logit")},
        })
    return {
        "run_id": run_id, "job": {k: ctx["job"][k] for k in ("id", "title")}, "jd": ctx.get("jd"),
        "plan": ctx.get("plan"), "weights": ctx.get("weights"), "filters": ctx.get("filters"),
        "index_version": ctx.get("index_version"), "judge_mode": ctx.get("judge_mode"),
        "judges_used": ctx.get("judges_used"), "llm_fallbacks": ctx.get("llm_fallbacks", 0),
        "llm_error": ctx.get("llm_error"),
        "models_used": used, "critic": ctx.get("critic"), "compliance": ctx.get("compliance"),
        "critic_loops": ctx.get("critic_loops", 0), "candidates": out,
    }


def _sync_pipeline(ctx: dict, top: int = 20) -> None:
    """Add the top recommended candidates to the job's pipeline as 'applied' (never adverse)."""
    db = SessionLocal()
    try:
        job_id = ctx["job"]["id"]
        existing = {a.candidate_id: a for a in db.query(Application).filter(Application.job_id == job_id).all()}
        for it in ctx.get("items", [])[:top]:
            a = existing.get(it["candidate_id"])
            if a:
                a.last_score = it["final_score"]
            else:
                db.add(Application(candidate_id=it["candidate_id"], job_id=job_id, stage="applied",
                                   last_score=it["final_score"]))
        db.commit()
    finally:
        db.close()


def resume_interrupted() -> int:
    """Called on startup: resume runs left in queued/running state by a restart."""
    db = SessionLocal()
    try:
        ids = [r.id for r in db.query(RankingRun).filter(RankingRun.status.in_(["queued", "running"])).all()]
    finally:
        db.close()
    for rid in ids:
        submit(rid)
    return len(ids)


def run_sync(job_id: int, weights: dict | None = None, filters: dict | None = None) -> dict:
    """Synchronous helper used by eval scripts and tests."""
    db = SessionLocal()
    try:
        job = db.get(Job, job_id)
        run = create_run(db, job, weights, filters, None)
        rid = run.id
    finally:
        db.close()
    execute(rid)
    db = SessionLocal()
    try:
        run = db.get(RankingRun, rid)
        return {"id": rid, "status": run.status, "result": run.result, "error": run.error}
    finally:
        db.close()
