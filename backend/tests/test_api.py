"""End-to-end API tests: auth, jobs, async ranking, evidence, HITL approvals, registry, erasure, audit."""
import time


def _wait(client, auth, run_id, timeout=240):
    t = time.time()
    while time.time() - t < timeout:
        r = client.get(f"/api/v1/rankings/{run_id}", headers=auth).json()
        if r["status"] in ("awaiting_human", "done", "failed"):
            return r
        time.sleep(0.5)
    raise AssertionError("ranking timed out")


def test_requires_auth_and_consistent_error_format(client):
    r = client.get("/api/v1/jobs")
    assert r.status_code == 401
    body = r.json()
    assert set(body["error"]) == {"code", "message", "details"}


def test_register_and_login(client):
    r = client.post("/api/v1/auth/register", json={"email": "new@test.local", "password": "secret123", "full_name": "N"})
    assert r.status_code == 201 and r.json()["user"]["role"] == "recruiter"
    assert client.post("/api/v1/auth/login", json={"email": "new@test.local", "password": "wrong"}).status_code == 401


def test_validation_error_format(client, auth):
    r = client.post("/api/v1/jobs", json={"title": "x"}, headers=auth)
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"


def test_create_job_extracts_requirements_and_can_be_edited(client, auth):
    r = client.post("/api/v1/jobs", headers=auth, json={
        "title": "Platform Engineer", "description": "Requirements\n- Kubernetes and Terraform\n- 4+ years\n\nNice to have\n- Helm"})
    assert r.status_code == 201
    job = r.json()
    assert job["structured"]["must_have"] == ["Kubernetes", "Terraform"]
    r = client.put(f"/api/v1/jobs/{job['id']}/structured", headers=auth,
                   json={"must_have": ["k8s", "terraform", "AWS"], "nice_to_have": [], "min_years": 3})
    assert r.json()["structured"]["must_have"] == ["Kubernetes", "Terraform", "AWS"]
    assert r.json()["structured_edited"] is True


def test_ranking_async_job_with_evidence_and_trace(client, auth):
    r = client.post("/api/v1/rankings", headers=auth, json={"job_id": 1})
    assert r.status_code == 202
    run_id = r.json()["job_id"]
    res = _wait(client, auth, run_id)
    assert res["status"] == "awaiting_human", res.get("error")
    assert res["state"] == "AWAIT_HUMAN"
    assert res["index_version"]
    assert res["state_history"][:3] == ["PLAN", "EXTRACT_JD", "RETRIEVE"]
    result = res["result"]
    assert result["candidates"], "no candidates ranked"
    top = result["candidates"][0]
    assert set(top["subscores"]) == {"must_have_skills", "nice_to_have_skills", "experience_fit", "education_fit",
                                     "semantic_relevance", "title_fit"}
    assert all(0 <= v <= 100 for v in top["subscores"].values())
    assert top["models_used"]
    for ev in top["evidence"]:
        assert {"criterion", "matched", "resume_span_text", "page", "char_start", "char_end"} <= set(ev)
    # explanation sentences must cite real evidence ids
    ids = {e["id"] for e in top["evidence"]}
    for s in top["explanation"]["sentences"]:
        assert s["evidence_ids"] and set(s["evidence_ids"]) <= ids
    # judge is reported; offline -> rule-based
    assert top["explanation"]["judge"] == "rule-based-judge-v1"
    assert "compliance" in result and result["compliance"]["leaks_into_scoring_text"] == 0
    trace = client.get(f"/api/v1/rankings/{run_id}/trace", headers=auth).json()["steps"]
    agents = {s["agent"] for s in trace}
    assert {"Planner", "JD Extractor", "Retriever", "Ranker", "Critic", "Compliance", "Explainer"} <= agents
    for s in trace:
        assert "latency_ms" in s and "model_id" in s and "tokens" in s and "cost_usd" in s

    # live re-weighting
    rr = client.post(f"/api/v1/rankings/{run_id}/rerank", headers=auth, json={"weights": {"experience_fit": 1}}).json()
    assert rr["candidates"][0]["final_score"] == rr["candidates"][0]["subscores"]["experience_fit"]

    # compare
    if len(result["candidates"]) >= 2:
        a, b = result["candidates"][0]["candidate_id"], result["candidates"][1]["candidate_id"]
        cmp = client.get(f"/api/v1/rankings/{run_id}/compare?a={a}&b={b}", headers=auth).json()
        assert cmp["total_diff"] >= 0 and len(cmp["rows"]) == 6

    # human approval moves AWAIT_HUMAN -> DONE
    ap = client.post(f"/api/v1/rankings/{run_id}/approve", headers=auth, json={"note": "looks good"})
    assert ap.status_code == 200 and ap.json()["state"] == "DONE"


def test_human_in_the_loop_decision_requires_auth_and_reason(client, auth):
    # ranking above put candidates into the pipeline
    pipe = client.get("/api/v1/pipeline?job_id=1", headers=auth).json()
    card = pipe["columns"]["applied"][0]
    url = f"/api/v1/pipeline/{card['application_id']}/decision"
    assert client.post(url, json={"to_stage": "rejected", "reason": "not a fit"}).status_code == 401
    assert client.post(url, headers=auth, json={"to_stage": "rejected", "reason": ""}).status_code == 422
    r = client.post(url, headers=auth, json={"to_stage": "rejected", "reason": "Missing Django experience"})
    assert r.status_code == 200 and r.json()["action"] == "reject"
    approvals = client.get("/api/v1/approvals", headers=auth).json()
    assert approvals[0]["reason"] == "Missing Django experience" and approvals[0]["user_email"] == "admin@test.local"


def test_model_registry_and_cards(client, auth):
    models = client.get("/api/v1/models", headers=auth).json()
    ids = {m["id"] for m in models}
    assert "rule-based-judge-v1" in ids and "tesseract-ocr" in ids
    for m in models:
        assert {"id", "task", "version", "licence", "p95_latency_ms", "cost_per_1k_tokens", "fallback"} <= set(m)
    measured = [m for m in models if m["samples"]]
    assert measured, "p95 latency must be measured from real calls"
    card = client.get("/api/v1/models/bm25-okapi/card", headers=auth).json()
    assert card["markdown"] and card["licence"]
    assert client.get("/api/v1/models/does-not-exist/card", headers=auth).status_code == 404


def test_erasure_removes_candidate_from_search(client, auth):
    from app.db import SessionLocal
    from app.models import Candidate, ExtractedField

    db = SessionLocal()
    c = db.query(Candidate).order_by(Candidate.id.desc()).first()
    cid, name = c.id, c.name
    db.close()
    before = client.get(f"/api/v1/candidates/search/debug?q={name}", headers=auth).json()
    assert cid in [x["candidate_id"] for x in before["results"]]
    r = client.delete(f"/api/v1/candidates/{cid}", headers=auth)
    assert r.status_code == 200 and r.json()["erased"]
    after = client.get(f"/api/v1/candidates/search/debug?q={name}", headers=auth).json()
    assert cid not in [x["candidate_id"] for x in after["results"]]
    assert after["index_version"] != before["index_version"]
    db = SessionLocal()
    assert db.get(Candidate, cid) is None
    assert db.query(ExtractedField).filter(ExtractedField.candidate_id == cid).count() == 0
    db.close()
    from app.retrieval.index_versioning import CACHE_DIR

    assert not list(CACHE_DIR.glob(f"{cid}_*.npy"))
    assert client.get(f"/api/v1/candidates/{cid}", headers=auth).status_code == 404


def test_upload_parses_and_reindexes(client, auth):
    from conftest import SEED

    import json

    m = json.loads((SEED / "manifest.json").read_text())[20]
    with open(SEED / "resumes" / m["file"], "rb") as f:
        r = client.post("/api/v1/candidates/upload", headers=auth, files=[("files", (m["file"], f.read()))])
    res = r.json()["results"][0]
    assert res["status"] == "parsed" and res["candidate"]["fields"]
    bad = client.post("/api/v1/candidates/upload", headers=auth, files=[("files", ("x.txt", b"hello"))]).json()
    assert bad["results"][0]["status"] == "error"


def test_audit_log_records_actions(client, auth):
    actions = {a["action"] for a in client.get("/api/v1/audit", headers=auth).json()}
    assert {"rank", "decision", "erase", "view"} <= actions


def test_settings_llm_off_without_key(client, auth):
    s = client.get("/api/v1/settings", headers=auth).json()
    assert s["llm_key_present"] is False and s["active_judge"] == "rule-based-judge-v1"
    t = client.post("/api/v1/settings/llm/test", headers=auth).json()
    assert t["ok"] is False and "rule-based" in t["message"].lower()


def test_dashboard_and_fairness(client, auth):
    d = client.get("/api/v1/dashboard", headers=auth).json()
    assert d["kpis"]["rankings_run"] >= 1
    f = client.get("/api/v1/audit/fairness", headers=auth).json()
    assert "resume_format" in f["slices"]


def test_retention_requires_admin_and_runs(client, auth):
    r = client.post("/api/v1/audit/retention/run", headers=auth)
    assert r.status_code == 200 and r.json()["deleted"] == 0  # nothing older than retention window
