"""Decomposed scoring: six subscores (0-100) combined by a weighted sum.

final = sum_i w_i * subscore_i / sum_i w_i
Every subscore produces evidence items tied to resume spans.
"""
from __future__ import annotations

import re

from ..parsing.extractor import EDU_RANK

SUBSCORES = ["must_have_skills", "nice_to_have_skills", "experience_fit", "education_fit", "semantic_relevance", "title_fit"]
TITLE_STOP = {"senior", "junior", "sr", "jr", "lead", "principal", "staff", "mid", "level", "i", "ii", "iii", "the", "a", "of", "and", "&", "-"}


def normalize_weights(w: dict[str, float]) -> dict[str, float]:
    w = {k: max(0.0, float(w.get(k, 0.0))) for k in SUBSCORES}
    total = sum(w.values()) or 1.0
    return {k: round(v / total, 4) for k, v in w.items()}


def _skill_evidence(skills: list[str], field_index: dict[str, dict], criterion_prefix: str, text: str):
    evidence, gaps, hit = [], [], 0
    for sk in skills:
        # "A / B" is an alternative group: any one of the skills satisfies the criterion
        f = next((field_index[a.strip().lower()] for a in sk.split(" / ") if a.strip().lower() in field_index), None)
        if f:
            hit += 1
            evidence.append({
                "criterion": f"{criterion_prefix}: {sk}", "matched": True,
                "resume_span_text": text[f["char_start"]:f["char_end"]] or f["value"],
                "context": _context(text, f["char_start"], f["char_end"]),
                "page": f["source_page"], "char_start": f["char_start"], "char_end": f["char_end"],
            })
        else:
            gaps.append(sk)
            evidence.append({"criterion": f"{criterion_prefix}: {sk}", "matched": False, "resume_span_text": None,
                             "context": None, "page": None, "char_start": None, "char_end": None})
    return hit, evidence, gaps


def _context(text: str, s: int, e: int, pad: int = 60) -> str:
    a, b = max(0, s - pad), min(len(text), e + pad)
    return ("…" if a else "") + text[a:b].replace("\n", " ") + ("…" if b < len(text) else "")


def title_similarity(job_title: str, titles: list[str]) -> tuple[float, str | None]:
    jt = {t for t in re.findall(r"[a-z+#.]+", job_title.lower()) if t not in TITLE_STOP}
    if not jt:
        return 100.0, None
    best, best_t = 0.0, None
    for t in titles:
        tt = {x for x in re.findall(r"[a-z+#.]+", t.lower()) if x not in TITLE_STOP}
        if not tt:
            continue
        sim = len(jt & tt) / len(jt)
        if sim > best:
            best, best_t = sim, t
    return round(best * 100, 2), best_t


def score_candidate(cand: dict, jd: dict, semantic_logit_score: float, weights: dict[str, float]) -> dict:
    """cand: {id, name, years_experience, education_level, titles, fields: [..], text}
    jd: {title, must_have, nice_to_have, min_years, education}
    """
    text = cand["text"]
    field_index: dict[str, dict] = {}
    for f in cand["fields"]:
        if f["field"] == "skill":
            field_index.setdefault(f["value"].lower(), f)
    evidence: list[dict] = []

    must = jd.get("must_have", [])
    hit, ev, gaps = _skill_evidence(must, field_index, "Must-have", text)
    must_score = 100.0 * hit / len(must) if must else 100.0
    evidence += ev

    nice = jd.get("nice_to_have", [])
    nhit, nev, _ = _skill_evidence(nice, field_index, "Nice-to-have", text)
    nice_score = 100.0 * nhit / len(nice) if nice else 100.0
    evidence += nev

    min_years = float(jd.get("min_years") or 0)
    years = float(cand.get("years_experience") or 0)
    exp_score = 100.0 if min_years <= 0 or years >= min_years else round(100.0 * years / min_years, 2)
    yf = next((f for f in cand["fields"] if f["field"] == "years_experience"), None)
    evidence.append({
        "criterion": f"Experience ≥ {min_years:g} years", "matched": years >= min_years,
        "resume_span_text": (text[yf["char_start"]:yf["char_end"]] if yf else None),
        "context": f"Estimated {years:g} years of experience", "page": yf["source_page"] if yf else None,
        "char_start": yf["char_start"] if yf else None, "char_end": yf["char_end"] if yf else None,
    })

    req_edu = jd.get("education")
    cand_edu = cand.get("education_level")
    if not req_edu:
        edu_score = 100.0
    elif cand_edu and EDU_RANK.get(cand_edu, 0) >= EDU_RANK.get(req_edu, 0):
        edu_score = 100.0
    elif cand_edu and EDU_RANK.get(cand_edu, 0) == EDU_RANK.get(req_edu, 0) - 1:
        edu_score = 60.0
    elif cand_edu:
        edu_score = 40.0
    else:
        edu_score = 30.0
    ef = next((f for f in cand["fields"] if f["field"] == "education"), None)
    if req_edu:
        evidence.append({
            "criterion": f"Education: {req_edu} or higher", "matched": edu_score == 100.0,
            "resume_span_text": text[ef["char_start"]:ef["char_end"]] if ef else None,
            "context": f"Highest detected degree: {cand_edu or 'none'}", "page": ef["source_page"] if ef else None,
            "char_start": ef["char_start"] if ef else None, "char_end": ef["char_end"] if ef else None,
        })

    title_score, best_title = title_similarity(jd.get("title", ""), cand.get("titles", []))
    tf = next((f for f in cand["fields"] if f["field"] == "job_title" and f["value"] == best_title), None)
    evidence.append({
        "criterion": f"Title similar to '{jd.get('title', '')}'", "matched": title_score >= 50,
        "resume_span_text": best_title, "context": f"Closest previous title: {best_title or 'none'}",
        "page": tf["source_page"] if tf else None, "char_start": tf["char_start"] if tf else None,
        "char_end": tf["char_end"] if tf else None,
    })

    subscores = {
        "must_have_skills": round(must_score, 2),
        "nice_to_have_skills": round(nice_score, 2),
        "experience_fit": round(exp_score, 2),
        "education_fit": round(edu_score, 2),
        "semantic_relevance": round(semantic_logit_score, 2),
        "title_fit": round(title_score, 2),
    }
    w = normalize_weights(weights)
    final = round(sum(w[k] * subscores[k] for k in SUBSCORES), 2)
    for i, e in enumerate(evidence, start=1):
        e["id"] = f"E{i}"
    return {"final_score": final, "subscores": subscores, "weights": w, "evidence": evidence, "gaps": gaps,
            "contributions": {k: round(w[k] * subscores[k], 2) for k in SUBSCORES}}


def rescore(item: dict, weights: dict[str, float]) -> dict:
    """Re-weight an already scored item without recomputing subscores (live re-rank)."""
    w = normalize_weights(weights)
    item = dict(item)
    item["weights"] = w
    item["contributions"] = {k: round(w[k] * item["subscores"][k], 2) for k in SUBSCORES}
    item["final_score"] = round(sum(item["contributions"].values()), 2)
    return item
