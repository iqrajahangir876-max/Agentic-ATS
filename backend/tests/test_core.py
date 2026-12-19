"""Unit tests: RRF, state machine, scoring, tool registry, JD extraction."""
import pytest

from app.agents.jd_extractor import extract_jd
from app.agents.state_machine import S, InvalidTransition, StateMachine
from app.agents.tools import Tool, ToolError, ToolRegistry
from app.ranking.scoring import normalize_weights, rescore, score_candidate
from app.retrieval.fusion import rrf


def test_rrf_formula():
    fused = dict(rrf([[1, 2, 3], [3, 1, 4]], k=60))
    assert fused[1] == pytest.approx(1 / 61 + 1 / 62)
    assert fused[3] == pytest.approx(1 / 63 + 1 / 61)
    assert fused[4] == pytest.approx(1 / 63)
    assert list(dict(rrf([[1, 2, 3], [3, 1, 4]])).keys())[0] == 1


def test_state_machine_happy_path():
    sm = StateMachine()
    for s in [S.EXTRACT_JD, S.RETRIEVE, S.RERANK, S.SCORE, S.CRITIC_CHECK, S.COMPLIANCE_CHECK, S.EXPLAIN, S.AWAIT_HUMAN, S.DONE]:
        sm.transition(s)
    assert sm.terminal and sm.history[-1] == "DONE"


def test_state_machine_rejects_invalid_transition():
    sm = StateMachine()
    with pytest.raises(InvalidTransition):
        sm.transition(S.SCORE)
    sm2 = StateMachine(S.EXPLAIN)
    with pytest.raises(InvalidTransition):
        sm2.transition(S.DONE)  # cannot skip human review


def test_critic_can_loop_back_only_once():
    sm = StateMachine(S.CRITIC_CHECK)
    sm.transition(S.RETRIEVE)
    for s in [S.RERANK, S.SCORE, S.CRITIC_CHECK]:
        sm.transition(s)
    assert not sm.can(S.RETRIEVE)
    with pytest.raises(InvalidTransition):
        sm.transition(S.RETRIEVE)


def test_tool_registry_retries_then_fails():
    calls = {"n": 0}

    def flaky(x):
        calls["n"] += 1
        if calls["n"] < 2:
            raise RuntimeError("boom")
        return {"y": x * 2}

    reg = ToolRegistry(max_retries=2)
    reg.register(Tool("flaky", "d", {"type": "object", "required": ["x"]}, flaky))
    res = reg.call("flaky", x=2)
    assert res.output == {"y": 4} and res.attempts == 2
    reg.register(Tool("bad", "d", {"type": "object"}, lambda: 1 / 0))
    with pytest.raises(ToolError):
        reg.call("bad")
    with pytest.raises(ToolError):
        reg.call("flaky")  # missing required input


def test_weights_normalise_and_rescore():
    w = normalize_weights({"must_have_skills": 3, "semantic_relevance": 1})
    assert sum(w.values()) == pytest.approx(1.0, abs=1e-3)
    item = {"subscores": {"must_have_skills": 100, "nice_to_have_skills": 0, "experience_fit": 0, "education_fit": 0,
                          "semantic_relevance": 0, "title_fit": 0}}
    assert rescore(item, {"must_have_skills": 1})["final_score"] == 100


def _cand(skills, years=5, edu="Bachelor", titles=("Backend Engineer",)):
    text = "Skills: " + ", ".join(skills)
    fields, pos = [], 8
    for s in skills:
        fields.append({"field": "skill", "value": s, "source_page": 1, "char_start": pos, "char_end": pos + len(s), "confidence": 0.95})
        pos += len(s) + 2
    return {"id": 1, "name": "X", "years_experience": years, "education_level": edu, "titles": list(titles),
            "fields": fields, "text": text}


def test_score_candidate_subscores_and_evidence():
    jd = {"title": "Backend Engineer", "must_have": ["Python", "Django"], "nice_to_have": ["Redis"], "min_years": 4,
          "education": "Bachelor"}
    w = {"must_have_skills": 0.3, "nice_to_have_skills": 0.1, "experience_fit": 0.15, "education_fit": 0.05,
         "semantic_relevance": 0.25, "title_fit": 0.15}
    res = score_candidate(_cand(["Python", "Redis"], years=2), jd, 80.0, w)
    assert res["subscores"]["must_have_skills"] == 50
    assert res["subscores"]["nice_to_have_skills"] == 100
    assert res["subscores"]["experience_fit"] == 50
    assert res["subscores"]["title_fit"] == 100
    assert res["gaps"] == ["Django"]
    ev = {e["criterion"]: e for e in res["evidence"]}
    assert ev["Must-have: Python"]["matched"] and ev["Must-have: Python"]["resume_span_text"] == "Python"
    assert not ev["Must-have: Django"]["matched"]
    assert all(e["id"].startswith("E") for e in res["evidence"])
    expected = sum(res["weights"][k] * v for k, v in res["subscores"].items())
    assert res["final_score"] == pytest.approx(expected, abs=0.05)


def test_alternative_group_must_have():
    jd = {"title": "QA", "must_have": ["Selenium / Cypress"], "nice_to_have": [], "min_years": 0}
    res = score_candidate(_cand(["Cypress"]), jd, 50, {"must_have_skills": 1})
    assert res["subscores"]["must_have_skills"] == 100


def test_jd_extractor_sections():
    jd = extract_jd("Data Engineer", "About us\nWe love analytics.\n\nRequirements\n- 3+ years\n- Python and SQL\n"
                                     "- Spark\n\nNice to have\n- dbt\n\nBachelor's degree")
    assert jd["must_have"] == ["Python", "SQL", "Spark"]
    assert jd["nice_to_have"] == ["dbt"]
    assert jd["min_years"] == 3 and jd["education"] == "Bachelor"
