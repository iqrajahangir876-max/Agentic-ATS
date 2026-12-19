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


def test_checkpoint_resume_continues_from_saved_state(client, auth):
    """Simulate a crash after RERANK: a run whose checkpoint is at SCORE resumes there, not from PLAN."""
    import copy
    import uuid

    from app.agents import runner
    from app.db import SessionLocal
    from app.models import RankingRun, TraceStep

    db = SessionLocal()
    done = db.query(RankingRun).filter(RankingRun.result.isnot(None)).first()
    cp = copy.deepcopy(done.checkpoint)
    for k in ("items", "critic", "compliance", "judges_used"):
        cp.pop(k, None)
    rid = str(uuid.uuid4())
    db.add(RankingRun(id=rid, job_id=done.job_id, status="running", state="SCORE",
                      state_history=["PLAN", "EXTRACT_JD", "RETRIEVE", "RERANK", "SCORE"], checkpoint=cp,
                      weights=done.weights, filters={}, steps=4))
    db.commit()
    db.close()
    runner.execute(rid)
    db = SessionLocal()
    run = db.get(RankingRun, rid)
    steps = db.query(TraceStep).filter(TraceStep.run_id == rid).all()
    db.close()
    assert run.status == "awaiting_human" and run.result["candidates"]
    assert any("resumed from checkpoint at SCORE" in s.output_summary for s in steps)
    assert not any(s.state in ("PLAN", "RETRIEVE", "RERANK") for s in steps)  # earlier work not redone


def test_llm_sentences_without_evidence_are_dropped():
    from app.agents.agents import _validate_sentences

    kept, dropped = _validate_sentences(
        [{"text": "Has Python [E1].", "evidence_ids": ["E1"]},
         {"text": "Great culture fit.", "evidence_ids": []},
         {"text": "Knows Rust [E99].", "evidence_ids": ["E99"]}],
        {"E1", "E2"})
    assert [k["text"] for k in kept] == ["Has Python."] and dropped == 2


def test_llm_failure_falls_back_to_rule_judge(monkeypatch, seeded):
    from app.agents import agents, llm
    from app.agents.agents import tool_explain
    from app.agents.jd_extractor import extract_jd
    from app.db import SessionLocal
    from app.models import Candidate

    def boom(*a, **k):
        raise llm.LLMUnavailable("402 insufficient OpenRouter credits")

    monkeypatch.setattr(llm, "llm_active", lambda: True)
    monkeypatch.setattr(llm, "chat", boom)
    db = SessionLocal()
    cid = db.query(Candidate).first().id
    db.close()
    jd = extract_jd("Backend", "Requirements\n- Python")
    item = {"candidate_id": cid, "final_score": 70, "subscores": {"must_have_skills": 100}, "gaps": [],
            "evidence": [{"id": "E1", "criterion": "Must-have: Python", "matched": True, "resume_span_text": "Python",
                          "context": "Python", "page": 1, "char_start": 0, "char_end": 6}]}
    out = tool_explain([item], jd)
    exp = out["explanations"][str(cid)]
    assert exp["judge"] == llm.RULE_JUDGE_ID and "402" in exp["fallback_reason"]
    assert out["llm_fallbacks"] == 1


def test_rate_limiting_returns_429_in_standard_format(client):
    codes = []
    for i in range(14):
        r = client.post("/api/v1/auth/register", json={"email": f"rl{i}@test.local", "password": "secret123"})
        codes.append(r.status_code)
        if r.status_code == 429:
            assert r.json()["error"]["code"] == "rate_limited"
            break
    assert 429 in codes
