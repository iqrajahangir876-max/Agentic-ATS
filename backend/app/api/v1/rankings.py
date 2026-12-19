from datetime import datetime

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from ...agents import runner
from ...agents.state_machine import ORDER, S, StateMachine
from ...audit.audit import log_event
from ...auth.deps import get_current_user
from ...db import get_db
from ...errors import APIError
from ...models import Approval, Job, RankingRun, TraceStep, User
from ...ranking.scoring import SUBSCORES, rescore
from ...schemas import ApproveRunIn, RankingIn, RerankIn
from ...security.ratelimit import limiter

router = APIRouter(prefix="/rankings", tags=["rankings"])


def _run(db: Session, run_id: str) -> RankingRun:
    run = db.get(RankingRun, run_id)
    if not run:
        raise APIError(404, "not_found", f"Ranking job {run_id} not found")
    return run


def _summary(run: RankingRun) -> dict:
    return {"job_id": run.id, "id": run.id, "job": run.job_id, "status": run.status, "state": run.state,
            "state_history": run.state_history, "states": [s.value for s in ORDER], "index_version": run.index_version,
            "steps": run.steps, "error": run.error, "total_latency_ms": run.total_latency_ms,
            "total_cost_usd": run.total_cost_usd, "created_at": run.created_at, "finished_at": run.finished_at,
            "weights": run.weights, "filters": run.filters}


@router.post("", status_code=202)
@limiter.limit("30/minute")
def start_ranking(request: Request, body: RankingIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Async job pattern: returns 202 + job_id; poll GET /rankings/{job_id}."""
    job = db.get(Job, body.job_id)
    if not job:
        raise APIError(404, "not_found", f"Job {body.job_id} not found")
    run = runner.create_run(db, job, body.weights, body.filters, user.id)
    log_event(db, user, "rank", "job", job.id, f"run={run.id}")
    runner.submit(run.id)
    return JSONResponse(status_code=202, content={"job_id": run.id, "status": run.status,
                                                  "status_url": f"/api/v1/rankings/{run.id}"})


@router.get("")
def list_runs(job_id: int | None = None, limit: int = 20, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    q = db.query(RankingRun)
    if job_id:
        q = q.filter(RankingRun.job_id == job_id)
    return [_summary(r) for r in q.order_by(RankingRun.created_at.desc()).limit(limit).all()]


@router.get("/state-machine")
def state_machine(user: User = Depends(get_current_user)):
    return {"states": [s.value for s in S], "order": [s.value for s in ORDER], "transitions": StateMachine.table()}


@router.get("/{run_id}")
def get_ranking(run_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    run = _run(db, run_id)
    out = _summary(run)
    out["result"] = run.result
    if run.result:
        log_event(db, user, "view", "ranking", run_id)
    return out


@router.get("/{run_id}/trace")
def get_trace(run_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    run = _run(db, run_id)
    steps = db.query(TraceStep).filter(TraceStep.run_id == run_id).order_by(TraceStep.step_no).all()
    return {"run": _summary(run), "steps": [{
        "step_no": s.step_no, "state": s.state, "agent": s.agent, "tool": s.tool, "model_id": s.model_id,
        "input_summary": s.input_summary, "output_summary": s.output_summary, "latency_ms": s.latency_ms,
        "tokens": s.tokens, "cost_usd": s.cost_usd, "status": s.status, "timestamp": s.created_at} for s in steps]}


@router.post("/{run_id}/rerank")
def rerank_with_weights(run_id: str, body: RerankIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Live re-rank: re-weights stored subscores (no model calls), returns the new order."""
    run = _run(db, run_id)
    if not run.result:
        raise APIError(409, "not_ready", "Ranking has no result yet")
    cands = [rescore(c, body.weights) for c in run.result["candidates"]]
    cands.sort(key=lambda c: -c["final_score"])
    for i, c in enumerate(cands, 1):
        c["rank"] = i
    return {"weights": cands[0]["weights"] if cands else body.weights, "candidates": cands}


@router.get("/{run_id}/compare")
def compare(run_id: str, a: int, b: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Why does candidate a rank above candidate b? Side-by-side subscore diff."""
    run = _run(db, run_id)
    if not run.result:
        raise APIError(409, "not_ready", "Ranking has no result yet")
    by = {c["candidate_id"]: c for c in run.result["candidates"]}
    if a not in by or b not in by:
        raise APIError(404, "not_found", "Both candidates must be in this ranking")
    ca, cb = by[a], by[b]
    rows = []
    for k in SUBSCORES:
        rows.append({"subscore": k, "weight": ca["weights"][k], "a": ca["subscores"][k], "b": cb["subscores"][k],
                     "diff": round(ca["subscores"][k] - cb["subscores"][k], 2),
                     "weighted_diff": round(ca["contributions"][k] - cb["contributions"][k], 2)})
    rows.sort(key=lambda r: -abs(r["weighted_diff"]))
    total = round(ca["final_score"] - cb["final_score"], 2)
    leader, other = (ca, cb) if total >= 0 else (cb, ca)
    drivers = [r for r in rows if (r["weighted_diff"] > 0) == (total >= 0) and r["weighted_diff"] != 0][:3]
    reason = (f"{leader['name']} (rank {leader['rank']}) beats {other['name']} (rank {other['rank']}) by {abs(total)} points, "
              "mainly on " + ", ".join(f"{r['subscore'].replace('_', ' ')} ({abs(r['weighted_diff']):+.1f})" for r in drivers) + "."
              if drivers else "Scores are tied.")
    only_a = sorted(set(ca["skills"]) - set(cb["skills"]))[:15]
    only_b = sorted(set(cb["skills"]) - set(ca["skills"]))[:15]
    return {"a": ca, "b": cb, "rows": rows, "total_diff": total, "summary": reason, "skills_only_a": only_a,
            "skills_only_b": only_b}


@router.post("/{run_id}/approve")
def approve_run(run_id: str, body: ApproveRunIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Human reviews the recommended shortlist: AWAIT_HUMAN -> DONE (logged approval record)."""
    run = _run(db, run_id)
    if run.state != S.AWAIT_HUMAN.value:
        raise APIError(409, "invalid_state", f"Run is in state {run.state}, not AWAIT_HUMAN")
    sm = StateMachine(run.state, run.state_history, (run.checkpoint or {}).get("critic_loops", 0))
    sm.transition(S.DONE)
    run.state, run.state_history, run.status, run.finished_at = sm.state.value, sm.history, "done", datetime.utcnow()
    db.add(Approval(job_id=run.job_id, action="approve_shortlist", from_stage="AWAIT_HUMAN", to_stage="DONE",
                    reason=body.note, user_id=user.id, user_email=user.email))
    db.commit()
    db.add(TraceStep(run_id=run.id, step_no=db.query(TraceStep).filter(TraceStep.run_id == run.id).count() + 1,
                     state="DONE", agent="Human", tool=None, model_id=None, input_summary=f"reviewed by {user.email}",
                     output_summary=body.note[:500], latency_ms=0))
    db.commit()
    log_event(db, user, "decision", "ranking", run_id, f"approved shortlist: {body.note}")
    return _summary(run)
