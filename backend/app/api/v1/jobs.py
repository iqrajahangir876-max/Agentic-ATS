from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ...agents.jd_extractor import extract_jd
from ...audit.audit import log_event
from ...auth.deps import get_current_user
from ...db import get_db
from ...errors import APIError
from ...models import Job, RankingRun, User
from ...parsing.skills import normalize_list
from ...schemas import JobIn, JobOut, StructuredJD

router = APIRouter(prefix="/jobs", tags=["jobs"])


def _get(db: Session, job_id: int) -> Job:
    job = db.get(Job, job_id)
    if not job:
        raise APIError(404, "not_found", f"Job {job_id} not found")
    return job


@router.get("", response_model=list[JobOut])
def list_jobs(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return db.query(Job).order_by(Job.id.desc()).all()


@router.post("", response_model=JobOut, status_code=201)
def create_job(body: JobIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    job = Job(title=body.title, description=body.description, location=body.location,
              structured=extract_jd(body.title, body.description), created_by=user.id)
    db.add(job)
    db.commit()
    log_event(db, user, "create", "job", job.id, body.title)
    return job


@router.get("/{job_id}", response_model=JobOut)
def get_job(job_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    job = _get(db, job_id)
    log_event(db, user, "view", "job", job_id)
    return job


@router.put("/{job_id}", response_model=JobOut)
def update_job(job_id: int, body: JobIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    job = _get(db, job_id)
    job.title, job.description, job.location = body.title, body.description, body.location
    if not job.structured_edited:
        job.structured = extract_jd(body.title, body.description)
    db.commit()
    log_event(db, user, "update", "job", job_id)
    return job


@router.put("/{job_id}/structured", response_model=JobOut)
def edit_structured(job_id: int, body: StructuredJD, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Recruiter edits the must-haves the extractor found."""
    job = _get(db, job_id)
    job.structured = {"title": job.title, "must_have": normalize_list(body.must_have),
                      "nice_to_have": normalize_list(body.nice_to_have), "min_years": body.min_years,
                      "education": body.education, "extractor": "recruiter-edited"}
    job.structured_edited = True
    db.commit()
    log_event(db, user, "update", "job_requirements", job_id, f"must={job.structured['must_have']}")
    return job


@router.post("/{job_id}/re-extract", response_model=JobOut)
def re_extract(job_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    job = _get(db, job_id)
    job.structured = extract_jd(job.title, job.description)
    job.structured_edited = False
    db.commit()
    return job


@router.delete("/{job_id}", status_code=204)
def delete_job(job_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    job = _get(db, job_id)
    db.query(RankingRun).filter(RankingRun.job_id == job_id).delete()
    db.delete(job)
    db.commit()
    log_event(db, user, "delete", "job", job_id)
