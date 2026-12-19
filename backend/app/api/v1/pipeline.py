from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ...audit.audit import log_event
from ...auth.deps import get_current_user
from ...db import get_db
from ...errors import APIError
from ...models import Application, Approval, Candidate, User
from ...schemas import DecisionIn

router = APIRouter(tags=["pipeline"])
STAGES = ["applied", "screening", "shortlisted", "interview", "offer", "rejected"]
ADVERSE_OR_FINAL = {"offer", "rejected"}


def _action(to_stage: str) -> str:
    return {"rejected": "reject", "offer": "offer", "shortlisted": "shortlist"}.get(to_stage, "move_stage")


@router.get("/pipeline")
def get_pipeline(job_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    apps = db.query(Application).filter(Application.job_id == job_id).all()
    cands = {c.id: c for c in db.query(Candidate).filter(Candidate.id.in_([a.candidate_id for a in apps])).all()}
    cols = {s: [] for s in STAGES}
    for a in sorted(apps, key=lambda a: -(a.last_score or 0)):
        c = cands.get(a.candidate_id)
        if not c:
            continue
        cols.setdefault(a.stage, []).append({
            "application_id": a.id, "candidate_id": c.id, "name": c.name, "titles": (c.titles or [])[:2],
            "years_experience": c.years_experience, "score": a.last_score, "stage": a.stage,
            "skills": (c.skills or [])[:6], "updated_at": a.updated_at})
    return {"stages": STAGES, "columns": cols, "requires_reason": sorted(ADVERSE_OR_FINAL)}


@router.post("/pipeline/{app_id}/decision")
def decide(app_id: int, body: DecisionIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Human-in-the-loop decision. Requires an authenticated user and a reason; creates an approval record."""
    a = db.get(Application, app_id)
    if not a:
        raise APIError(404, "not_found", "Application not found")
    if body.to_stage not in STAGES:
        raise APIError(422, "invalid_stage", f"Stage must be one of {STAGES}")
    if body.to_stage == a.stage:
        raise APIError(409, "no_change", "Candidate is already in that stage")
    appr = Approval(application_id=a.id, candidate_id=a.candidate_id, job_id=a.job_id, action=_action(body.to_stage),
                    from_stage=a.stage, to_stage=body.to_stage, reason=body.reason, user_id=user.id, user_email=user.email)
    prev = a.stage
    a.stage = body.to_stage
    db.add(appr)
    db.commit()
    log_event(db, user, "decision", "application", a.id,
              f"{appr.action}: candidate {a.candidate_id} {prev} -> {body.to_stage}; reason: {body.reason}")
    return {"application_id": a.id, "stage": a.stage, "approval_id": appr.id, "action": appr.action}


@router.get("/approvals")
def list_approvals(job_id: int | None = None, limit: int = 100, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user)):
    q = db.query(Approval)
    if job_id:
        q = q.filter(Approval.job_id == job_id)
    return [{"id": a.id, "action": a.action, "candidate_id": a.candidate_id, "job_id": a.job_id, "from_stage": a.from_stage,
             "to_stage": a.to_stage, "reason": a.reason, "user_email": a.user_email, "created_at": a.created_at}
            for a in q.order_by(Approval.id.desc()).limit(limit).all()]
