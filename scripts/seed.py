"""One command to set everything up:  python scripts/seed.py [--reset]

1. generates the fictional seed dataset (if missing)
2. creates the DB, the demo admin + recruiter accounts
3. parses + ingests all 50 resumes, creates the 10 jobs
4. builds the versioned hybrid index
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

ADMIN = ("admin@ats.local", "Admin@123", "Demo Admin", "admin")
RECRUITER = ("recruiter@ats.local", "Recruiter@123", "Demo Recruiter", "recruiter")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true", help="delete the database and index first")
    ap.add_argument("--regenerate", action="store_true", help="regenerate the seed resumes")
    args = ap.parse_args()

    seed_dir = BACKEND / "data" / "seed"
    if args.regenerate or not (seed_dir / "manifest.json").exists():
        print("» Generating fictional seed dataset …")
        subprocess.check_call([sys.executable, str(seed_dir / "generate.py")])

    from app.config import INDEX_DIR, RUNTIME_DIR

    if args.reset:
        for p in RUNTIME_DIR.glob("ats.db*"):
            p.unlink()
        shutil.rmtree(INDEX_DIR, ignore_errors=True)
        INDEX_DIR.mkdir(parents=True, exist_ok=True)
        (INDEX_DIR / "emb_cache").mkdir(exist_ok=True)

    from app.agents.jd_extractor import extract_jd
    from app.auth.security import hash_password
    from app.db import SessionLocal, init_db
    from app.models import Candidate, Job, User
    from app.parsing.ingest import ingest_file
    from app.retrieval.index_versioning import index_manager

    init_db()
    db = SessionLocal()
    try:
        for email, pw, name, role in (ADMIN, RECRUITER):
            if not db.query(User).filter(User.email == email).first():
                db.add(User(email=email, full_name=name, hashed_password=hash_password(pw), role=role))
        db.commit()

        manifest = json.loads((seed_dir / "manifest.json").read_text())
        existing = {c.file_name for c in db.query(Candidate).all()}
        t = time.perf_counter()
        n = 0
        for m in manifest:
            if m["file"] in existing:
                continue
            c = ingest_file(db, seed_dir / "resumes" / m["file"], original_name=m["file"], seed_role=m["role"])
            n += 1
            flags = []
            if c.used_ocr:
                flags.append("OCR")
            if c.injection_flags:
                flags.append(f"injection×{len(c.injection_flags)}")
            if c.sensitive_flags:
                flags.append(f"sensitive×{len(c.sensitive_flags)}")
            print(f"  ✓ {m['file']:<40} skills={len(c.skills):>2} years={c.years_experience:<4} {' '.join(flags)}")
        print(f"» Ingested {n} resumes in {time.perf_counter() - t:.1f}s")

        jobs = json.loads((seed_dir / "jobs.json").read_text())
        have = {j.title for j in db.query(Job).all()}
        for j in jobs:
            if j["title"] not in have:
                db.add(Job(title=j["title"], description=j["description"], location=j["location"],
                           structured=extract_jd(j["title"], j["description"]), seed_role=j["key"]))
        db.commit()
        print(f"» {db.query(Job).count()} jobs in database")
    finally:
        db.close()

    t = time.perf_counter()
    iv = index_manager.build(reason="seed")
    print(f"» Built index {iv.version} ({iv.doc_count} docs, {iv.embedding_model}) in {time.perf_counter() - t:.1f}s")
    from app.registry.latency import flush_to_db

    flush_to_db()  # persist measured parser/OCR/embedding latencies for the model registry
    print("\nDemo logins:\n  admin@ats.local / Admin@123   (admin)\n  recruiter@ats.local / Recruiter@123   (recruiter)")


if __name__ == "__main__":
    main()
