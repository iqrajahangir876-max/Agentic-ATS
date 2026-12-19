import re
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ...audit.audit import log_event
from ...audit.erasure import erase_candidate
from ...auth.deps import get_current_user
from ...config import UPLOAD_DIR
from ...db import get_db
from ...errors import APIError
from ...models import Candidate, User
from ...parsing.ingest import ingest_file
from ...retrieval.index_versioning import index_manager
from ...schemas import CandidateDetail, CandidateSummary

router = APIRouter(prefix="/candidates", tags=["candidates"])
MAX_BYTES = 10 * 1024 * 1024
ALLOWED = {".pdf", ".docx"}


@router.get("", response_model=list[CandidateSummary])
def list_candidates(q: str | None = None, skill: str | None = None, db: Session = Depends(get_db),
                    user: User = Depends(get_current_user)):
    rows = db.query(Candidate).order_by(Candidate.id.desc()).all()
    if q:
        ql = q.lower()
        rows = [c for c in rows if ql in (c.name or "").lower() or ql in " ".join(c.titles or []).lower()]
    if skill:
        rows = [c for c in rows if skill.lower() in [s.lower() for s in c.skills or []]]
    return rows


@router.post("/upload", status_code=201)
async def upload(files: list[UploadFile] = File(...), db: Session = Depends(get_db),
                 user: User = Depends(get_current_user)):
    results = []
    for f in files:
        name = f.filename or "resume"
        ext = Path(name).suffix.lower()
        if ext not in ALLOWED:
            results.append({"file_name": name, "status": "error", "error": "Only PDF and DOCX files are supported"})
            continue
        data = await f.read()
        if len(data) > MAX_BYTES:
            results.append({"file_name": name, "status": "error", "error": "File larger than 10 MB"})
            continue
        safe = re.sub(r"[^A-Za-z0-9._-]", "_", Path(name).name)
        dest = UPLOAD_DIR / f"{uuid.uuid4().hex[:8]}_{safe}"
        dest.write_bytes(data)
        try:
            c = ingest_file(db, dest, original_name=name)
            log_event(db, user, "upload", "candidate", c.id, name)
            results.append({"file_name": name, "status": "parsed", "candidate": CandidateDetail.model_validate(c).model_dump(mode="json")})
        except Exception as exc:
            db.rollback()
            dest.unlink(missing_ok=True)
            results.append({"file_name": name, "status": "error", "error": f"Could not parse file: {type(exc).__name__}"})
    if any(r["status"] == "parsed" for r in results):
        from ...registry.latency import flush_to_db

        iv = index_manager.build(reason="upload")
        flush_to_db()
        for r in results:
            r["index_version"] = iv.version
    return {"results": results}


@router.get("/{cid}", response_model=CandidateDetail)
def get_candidate(cid: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    c = db.get(Candidate, cid)
    if not c:
        raise APIError(404, "not_found", f"Candidate {cid} not found")
    log_event(db, user, "view", "candidate", cid)
    return c


@router.get("/{cid}/file")
def get_file(cid: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    c = db.get(Candidate, cid)
    if not c or not Path(c.file_path).exists():
        raise APIError(404, "not_found", "File not available")
    log_event(db, user, "export", "candidate_file", cid)
    media = "application/pdf" if c.file_type == "pdf" else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return FileResponse(c.file_path, media_type=media, filename=c.file_name)


@router.delete("/{cid}")
def delete_candidate(cid: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Right to erasure: DB rows, uploaded file, embeddings and index entries."""
    if not db.get(Candidate, cid):
        raise APIError(404, "not_found", f"Candidate {cid} not found")
    report = erase_candidate(db, cid)
    log_event(db, user, "erase", "candidate", cid, f"index={report.get('new_index_version')}")
    return report


@router.get("/search/debug")
def search_debug(q: str = Query(..., min_length=2), mode: str = "hybrid", db: Session = Depends(get_db),
                 user: User = Depends(get_current_user)):
    """Raw hybrid search (used by tests and the deletion check)."""
    res = index_manager.search(q, mode=mode, top_k=50)
    return {"index_version": res["index_version"], "results": [{"candidate_id": d, "rrf": s} for d, s in res["fused"]]}
