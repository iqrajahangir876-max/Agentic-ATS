"""Isolated deletion test (runs in a temp runtime so the real DB is untouched).

Ingest 6 seed resumes, build the index, erase one candidate, and check that it
no longer appears in hybrid search, its embedding cache file is gone, and the
old index version holding its vector was purged. Prints a JSON report.
"""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="ats_del_"))
os.environ["ATS_RUNTIME_ROOT"] = str(TMP)
os.environ["DATABASE_URL"] = f"sqlite:///{(TMP / 'del.db').as_posix()}"
os.environ["OPENROUTER_API_KEY"] = ""
os.environ.setdefault("ATS_LIGHT_MODELS", "1")
(TMP / "runtime").mkdir(parents=True, exist_ok=True)
BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))


def main():
    from app.audit.erasure import erase_candidate
    from app.db import SessionLocal, init_db
    from app.models import Candidate, ExtractedField
    from app.parsing.ingest import ingest_file
    from app.retrieval.index_versioning import CACHE_DIR, index_manager

    init_db()
    seed = BACKEND / "data" / "seed"
    manifest = json.loads((seed / "manifest.json").read_text())
    db = SessionLocal()
    for m in manifest[:6]:
        ingest_file(db, seed / "resumes" / m["file"], original_name=m["file"])
    first = index_manager.build("deletion-check")
    victim = db.query(Candidate).order_by(Candidate.id).first()
    vid, name = victim.id, victim.name
    before = [d for d, _ in index_manager.search(name, top_k=50)["fused"]]
    report = erase_candidate(db, vid)
    after_res = index_manager.search(name, top_k=50)
    after = [d for d, _ in after_res["fused"]]
    checks = {
        "found_before_erasure": vid in before,
        "absent_from_search_after": vid not in after,
        "db_row_deleted": db.get(Candidate, vid) is None,
        "fields_deleted": db.query(ExtractedField).filter(ExtractedField.candidate_id == vid).count() == 0,
        "embedding_cache_deleted": not list(CACHE_DIR.glob(f"{vid}_*.npy")),
        "old_index_version_purged": first.version in report.get("purged_versions", []),
        "new_index_version": after_res["index_version"] != first.version,
    }
    db.close()
    print(json.dumps({"passed": all(checks.values()), "checks": checks}))


if __name__ == "__main__":
    try:
        main()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
