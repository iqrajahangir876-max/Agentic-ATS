"""Models registry, audit/privacy, evaluation and dashboard endpoints."""
import csv
import json
from collections import Counter

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from ...audit.audit import log_event
from ...audit.erasure import run_retention
from ...audit.fairness import slice_report
from ...auth.deps import get_current_user, require_admin
from ...config import EVAL_DIR
from ...db import get_db
from ...errors import APIError
from ...models import Application, AuditLog, Candidate, IndexVersion, Job, RankingRun, User
from ...registry import models_registry
from ...agents.tools import ToolRegistry  # noqa: F401
from pydantic import BaseModel

router = APIRouter()


# ---------------- models ----------------
@router.get("/models", tags=["models"])
def list_models(user: User = Depends(get_current_user)):
    return models_registry.list_models()


@router.get("/models/{model_id:path}/card", tags=["models"])
def model_card(model_id: str, user: User = Depends(get_current_user)):
    card = models_registry.model_card(model_id)
    if not card:
        raise APIError(404, "not_found", f"Model {model_id} not in registry")
    return card


@router.get("/tools", tags=["models"])
def list_tools(user: User = Depends(get_current_user)):
    from ...agents.agents import build_registry

    return build_registry().describe()


@router.get("/index/versions", tags=["models"])
def index_versions(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return [{"version": v.version, "embedding_model": v.embedding_model, "doc_count": v.doc_count, "is_active": v.is_active,
             "created_at": v.created_at, "purged": not v.path} for v in db.query(IndexVersion).order_by(IndexVersion.id.desc()).limit(50)]


# ---------------- audit / privacy ----------------
@router.get("/audit", tags=["audit"])
def audit_log(q: str | None = None, action: str | None = None, limit: int = 200, db: Session = Depends(get_db),
              user: User = Depends(get_current_user)):
    qry = db.query(AuditLog)
    if action:
        qry = qry.filter(AuditLog.action == action)
    if q:
        like = f"%{q}%"
        qry = qry.filter((AuditLog.details.ilike(like)) | (AuditLog.user_email.ilike(like)) |
                         (AuditLog.resource_type.ilike(like)) | (AuditLog.resource_id.ilike(like)))
    rows = qry.order_by(AuditLog.id.desc()).limit(min(limit, 1000)).all()
    return [{"id": r.id, "user_email": r.user_email, "action": r.action, "resource_type": r.resource_type,
             "resource_id": r.resource_id, "details": r.details, "created_at": r.created_at} for r in rows]


@router.post("/audit/retention/run", tags=["audit"])
def retention_run(db: Session = Depends(get_db), user: User = Depends(require_admin)):
    rep = run_retention(db)
    log_event(db, user, "retention", "candidates", None, f"deleted {rep['deleted']}")
    return rep


def _latest_rankings(db: Session) -> list[list[dict]]:
    out = []
    for job in db.query(Job).all():
        run = (db.query(RankingRun).filter(RankingRun.job_id == job.id, RankingRun.result.isnot(None))
               .order_by(RankingRun.created_at.desc()).first())
        if run and run.result:
            out.append(run.result.get("candidates", []))
    return out


@router.get("/audit/fairness", tags=["audit"])
def fairness(top_k: int = 10, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    cands = {c.id: {"used_ocr": c.used_ocr, "file_type": c.file_type, "sensitive_flags": c.sensitive_flags or []}
             for c in db.query(Candidate).all()}
    rankings = _latest_rankings(db)
    rep = slice_report(rankings, cands, top_k)
    rep["rankings_used"] = len(rankings)
    return rep


# ---------------- evaluation ----------------
@router.get("/eval/results", tags=["evaluation"])
def eval_results(user: User = Depends(get_current_user)):
    p = EVAL_DIR / "results.json"
    if not p.exists():
        return {"available": False, "message": "No evaluation run yet. Run: python eval/run_eval.py"}
    data = json.loads(p.read_text(encoding="utf-8"))
    data["available"] = True
    return data


@router.get("/eval/pool", tags=["evaluation"])
def eval_pool(annotator: int = 1, user: User = Depends(get_current_user)):
    pool = EVAL_DIR / "pool.csv"
    if not pool.exists():
        return {"rows": [], "message": "Pool not built yet. Run: python eval/run_eval.py"}
    labels = _read_labels(annotator)
    rows = []
    with pool.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            r["label"] = labels.get((r["query_id"], r["candidate_id"]))
            rows.append(r)
    return {"rows": rows, "annotator": annotator, "labelled": sum(1 for r in rows if r["label"] not in (None, ""))}


def _qrels_path(annotator: int):
    return EVAL_DIR / f"qrels_annotator{annotator}.csv"


def _read_labels(annotator: int) -> dict:
    p = _qrels_path(annotator)
    out = {}
    if p.exists():
        with p.open(encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r.get("relevance", "") != "":
                    out[(r["query_id"], r["candidate_id"])] = r["relevance"]
    return out


class LabelIn(BaseModel):
    annotator: int
    query_id: str
    candidate_id: str
    relevance: int


@router.post("/eval/labels", tags=["evaluation"])
def save_label(body: LabelIn, user: User = Depends(get_current_user)):
    if body.annotator not in (1, 2) or body.relevance not in (0, 1, 2):
        raise APIError(422, "invalid_label", "annotator must be 1|2 and relevance 0|1|2")
    labels = _read_labels(body.annotator)
    labels[(body.query_id, body.candidate_id)] = str(body.relevance)
    p = _qrels_path(body.annotator)
    with p.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["query_id", "candidate_id", "relevance"])
        for (q, c), rel in sorted(labels.items(), key=lambda x: (x[0][0], int(x[0][1]) if x[0][1].isdigit() else 0)):
            w.writerow([q, c, rel])
    return {"saved": True, "count": len(labels)}


# ---------------- dashboard ----------------
@router.get("/dashboard", tags=["dashboard"])
def dashboard(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    runs = db.query(RankingRun).order_by(RankingRun.created_at.desc()).all()
    scores = []
    for r in runs[:10]:
        if r.result:
            scores += [c["final_score"] for c in r.result.get("candidates", [])[:50]]
    bins = [0] * 10
    for s in scores:
        bins[min(9, int(s // 10))] += 1
    stage_counts = dict(db.query(Application.stage, func.count()).group_by(Application.stage).all())
    funnel_order = ["applied", "screening", "shortlisted", "interview", "offer"]
    # funnel = candidates that reached at least this stage
    cum = []
    for i, st in enumerate(funnel_order):
        cum.append({"stage": st, "count": sum(stage_counts.get(s, 0) for s in funnel_order[i:])})
    latency = [{"model": m["id"], "p50": m["p50_latency_ms"], "p95": m["p95_latency_ms"]}
               for m in models_registry.list_models() if m["p95_latency_ms"] is not None]
    recent = db.query(AuditLog).order_by(AuditLog.id.desc()).limit(12).all()
    return {
        "kpis": {
            "jobs": db.query(Job).count(), "candidates": db.query(Candidate).count(), "rankings_run": len(runs),
            "pending_approvals": sum(1 for r in runs if r.status == "awaiting_human"),
            "rejected": stage_counts.get("rejected", 0),
        },
        "score_distribution": [{"bucket": f"{i * 10}-{i * 10 + 9}", "count": b} for i, b in enumerate(bins)],
        "funnel": cum,
        "model_latency": latency,
        "status_counts": dict(Counter(r.status for r in runs)),
        "recent_activity": [{"action": a.action, "resource_type": a.resource_type, "resource_id": a.resource_id,
                             "user_email": a.user_email, "details": a.details, "created_at": a.created_at} for a in recent],
    }
