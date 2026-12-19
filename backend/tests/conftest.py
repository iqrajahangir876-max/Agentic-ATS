"""Test setup: isolated temp DB/index, offline (no LLM key), light models for speed.

Set ATS_TEST_REAL_MODELS=1 to run the suite with the real neural models.
"""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="ats_test_"))
os.environ["ATS_RUNTIME_ROOT"] = str(TMP)
os.environ["DATABASE_URL"] = f"sqlite:///{(TMP / 'test.db').as_posix()}"
os.environ["OPENROUTER_API_KEY"] = ""  # tests must prove the app works offline
os.environ.setdefault("ATS_LIGHT_MODELS", "0" if os.environ.get("ATS_TEST_REAL_MODELS") else "1")
os.environ["RATE_LIMIT"] = "10000/minute"
(TMP / "runtime").mkdir(parents=True, exist_ok=True)

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
SEED = BACKEND / "data" / "seed"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

SEED_FILES = 16  # subset of seed resumes ingested for API tests


@pytest.fixture(scope="session")
def seeded():
    if not (SEED / "manifest.json").exists():
        import subprocess

        subprocess.check_call([sys.executable, str(SEED / "generate.py")])
    from app.agents.jd_extractor import extract_jd
    from app.auth.security import hash_password
    from app.db import SessionLocal, init_db
    from app.models import Job, User
    from app.parsing.ingest import ingest_file
    from app.retrieval.index_versioning import index_manager

    init_db()
    db = SessionLocal()
    manifest = json.loads((SEED / "manifest.json").read_text())
    # make sure the subset contains special cases: scanned (8), injection (5), sensitive (0,3,9,14)
    for m in manifest[:SEED_FILES]:
        ingest_file(db, SEED / "resumes" / m["file"], original_name=m["file"], seed_role=m["role"])
    for j in json.loads((SEED / "jobs.json").read_text())[:3]:
        db.add(Job(title=j["title"], description=j["description"], location=j["location"],
                   structured=extract_jd(j["title"], j["description"]), seed_role=j["key"]))
    db.add(User(email="admin@test.local", full_name="Admin", hashed_password=hash_password("Admin@123"), role="admin"))
    db.commit()
    db.close()
    index_manager.build("test")
    return manifest


@pytest.fixture(scope="session")
def client(seeded):
    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def token(client):
    r = client.post("/api/v1/auth/login", json={"email": "admin@test.local", "password": "Admin@123"})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


@pytest.fixture(scope="session")
def auth(token):
    return {"Authorization": f"Bearer {token}"}


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(TMP, ignore_errors=True)
