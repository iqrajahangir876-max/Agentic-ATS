"""Fairness slice metrics: does the shortlist rate differ across groups?

Slices:
* resume format: PDF (text) / DOCX / scanned PDF (OCR) - a parsing-quality bias check
* protected-attribute marker present in resume (detected + masked): gender marker, age marker, none
For each slice: count, mean score, selection rate (in top-K), and the disparate-impact
ratio (min rate / max rate; < 0.8 fails the "four-fifths rule").
"""
from __future__ import annotations

from collections import defaultdict

import numpy as np


def slice_of(c: dict) -> dict:
    fmt = "scanned PDF (OCR)" if c.get("used_ocr") else ("DOCX" if c.get("file_type") == "docx" else "PDF")
    attrs = {f.get("attribute") for f in c.get("sensitive_flags", [])}
    gender_txt = " ".join(f.get("text", "").lower() for f in c.get("sensitive_flags", []) if f.get("attribute") == "gender")
    if "female" in gender_txt:
        gender = "gender marker: female"
    elif "male" in gender_txt:
        gender = "gender marker: male"
    else:
        gender = "no gender marker"
    return {"resume_format": fmt, "gender_marker": gender,
            "age_marker": "age/DOB stated" if "age" in attrs else "no age marker"}


def slice_report(rankings: list[list[dict]], candidates: dict[int, dict], top_k: int = 10) -> dict:
    """rankings: list of ranked candidate lists [{candidate_id, final_score}], one per job."""
    stats = defaultdict(lambda: defaultdict(lambda: {"n": 0, "selected": 0, "scores": []}))
    for ranked in rankings:
        for i, it in enumerate(ranked):
            c = candidates.get(it["candidate_id"])
            if not c:
                continue
            for dim, val in slice_of(c).items():
                s = stats[dim][val]
                s["n"] += 1
                s["selected"] += int(i < top_k)
                s["scores"].append(it["final_score"])
    out = {}
    for dim, groups in stats.items():
        rows = []
        for val, s in groups.items():
            rate = s["selected"] / s["n"] if s["n"] else 0.0
            rows.append({"group": val, "n": s["n"], "selection_rate": round(rate, 3),
                         "mean_score": round(float(np.mean(s["scores"])) if s["scores"] else 0.0, 2)})
        rates = [r["selection_rate"] for r in rows if r["n"] >= 3]
        di = round(min(rates) / max(rates), 3) if rates and max(rates) > 0 else None
        out[dim] = {"groups": sorted(rows, key=lambda r: r["group"]), "disparate_impact_ratio": di,
                    "passes_four_fifths": (di is None) or di >= 0.8,
                    "note": "groups with n<3 excluded from the ratio"}
    return {"top_k": top_k, "slices": out}
