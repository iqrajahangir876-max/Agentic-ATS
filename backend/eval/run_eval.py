"""Evaluation: ablations, metrics with bootstrap CIs, significance, kappa, latency, cost,
failure analysis, fairness slices, prompt-injection suite and deletion test.

Usage (from backend/):  python eval/run_eval.py [--bootstrap 10000]
Writes eval/queries.json, eval/pool.csv, qrels templates, eval/results.json, eval/results.md

Labels: if BOTH qrels_annotator1.csv and qrels_annotator2.csv are fully labelled, the
human labels are used (mean of the two, rounded down). Otherwise the clearly-labelled
DRAFT labels in qrels_draft_auto.csv (derived from the seed generator) are used.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

os.environ["OPENROUTER_API_KEY"] = ""  # evaluation never calls the paid LLM; scores do not depend on it
EVAL = Path(__file__).resolve().parent
BACKEND = EVAL.parent
sys.path.insert(0, str(BACKEND))

import numpy as np  # noqa: E402
from scipy import stats  # noqa: E402

from app.agents.agents import tool_hybrid_search, tool_rerank, tool_score, tool_verify_evidence  # noqa: E402
from app.agents.jd_extractor import query_text  # noqa: E402
from app.agents.llm import PRICES  # noqa: E402
from app.audit.fairness import slice_report  # noqa: E402
from app.config import get_settings, load_default_weights  # noqa: E402
from app.db import SessionLocal, init_db  # noqa: E402
from app.models import Candidate, Job  # noqa: E402
from app.ranking.scoring import normalize_weights  # noqa: E402
from app.security.injection import scan  # noqa: E402
from app.security.injection_suite import ATTACKS, BENIGN  # noqa: E402

VARIANTS = ["bm25", "dense", "hybrid", "hybrid_rerank", "full_system"]
POOL_DEPTH = 10
RNG = np.random.default_rng(42)


# ----------------------------------------------------------------- metrics
def dcg(rels: list[int]) -> float:
    return sum((2 ** r - 1) / math.log2(i + 2) for i, r in enumerate(rels))


def ndcg_at(ranked: list[int], qrel: dict[int, int], k: int = 10) -> float:
    gains = [qrel.get(d, 0) for d in ranked[:k]]
    ideal = sorted(qrel.values(), reverse=True)[:k]
    idcg = dcg(ideal)
    return dcg(gains) / idcg if idcg > 0 else 0.0


def mrr(ranked: list[int], qrel: dict[int, int]) -> float:
    for i, d in enumerate(ranked, 1):
        if qrel.get(d, 0) >= 1:
            return 1.0 / i
    return 0.0


def recall_at(ranked: list[int], qrel: dict[int, int], k: int) -> float:
    rel = {d for d, r in qrel.items() if r >= 1}
    return len(rel & set(ranked[:k])) / len(rel) if rel else 0.0


METRICS = {
    "ndcg10": lambda r, q: ndcg_at(r, q, 10),
    "mrr": mrr,
    "recall10": lambda r, q: recall_at(r, q, 10),
    "recall50": lambda r, q: recall_at(r, q, 50),
}


def bootstrap_ci(values: np.ndarray, n: int) -> dict:
    idx = RNG.integers(0, len(values), size=(n, len(values)))
    means = values[idx].mean(axis=1)
    return {"mean": float(values.mean()), "lo": float(np.percentile(means, 2.5)), "hi": float(np.percentile(means, 97.5))}


def paired_tests(a: np.ndarray, b: np.ndarray, n: int) -> dict:
    """a = variant, b = baseline (per-query scores)."""
    d = a - b
    idx = RNG.integers(0, len(d), size=(n, len(d)))
    boot = d[idx].mean(axis=1)
    # two-sided paired bootstrap p-value (shift method)
    centered = boot - d.mean()
    p_boot = float(np.mean(np.abs(centered) >= abs(d.mean())))
    try:
        p_w = float(stats.wilcoxon(a, b, zero_method="wilcox").pvalue) if np.any(d != 0) else 1.0
    except ValueError:
        p_w = None
    return {"mean_diff": float(d.mean()), "p_bootstrap": p_boot, "p_wilcoxon": p_w,
            "ci_diff": [float(np.percentile(boot, 2.5)), float(np.percentile(boot, 97.5))]}


def cohen_kappa(a: list[int], b: list[int]) -> float | None:
    if not a:
        return None
    cats = sorted(set(a) | set(b))
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    pe = sum((a.count(c) / n) * (b.count(c) / n) for c in cats)
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)


# ----------------------------------------------------------------- data
def load_qrels() -> tuple[dict[str, dict[int, int]], str, dict]:
    def read(p: Path) -> dict[tuple[str, int], int]:
        out = {}
        if p.exists():
            with p.open(encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    if r.get("relevance", "") != "":
                        out[(r["query_id"], int(r["candidate_id"]))] = int(r["relevance"])
        return out

    a1, a2 = read(EVAL / "qrels_annotator1.csv"), read(EVAL / "qrels_annotator2.csv")
    pool_keys = set()
    if (EVAL / "pool.csv").exists():
        with (EVAL / "pool.csv").open(encoding="utf-8") as f:
            pool_keys = {(r["query_id"], int(r["candidate_id"])) for r in csv.DictReader(f)}
    common = sorted(set(a1) & set(a2))
    kappa = cohen_kappa([a1[k] for k in common], [a2[k] for k in common])
    kappa_info = {"value": kappa, "n": len(common),
                  "note": (f"on {len(common)} pairs labelled by both annotators" if common
                           else "not available yet — two humans must label the pool")}
    if pool_keys and pool_keys <= set(a1) and pool_keys <= set(a2):
        q: dict[str, dict[int, int]] = {}
        for k in pool_keys:
            q.setdefault(k[0], {})[k[1]] = (a1[k] + a2[k]) // 2
        return q, "human", kappa_info
    draft = read(EVAL / "qrels_draft_auto.csv")
    q = {}
    for (qid, cid), r in draft.items():
        q.setdefault(qid, {})[cid] = r
    return q, "draft_auto", kappa_info


def write_draft_qrels(db, jobs) -> None:
    manifest = json.loads((BACKEND / "data" / "seed" / "manifest.json").read_text())
    by_file = {c.file_name: c.id for c in db.query(Candidate).all()}
    with (EVAL / "qrels_draft_auto.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["query_id", "candidate_id", "relevance"])
        for j in jobs:
            for m in manifest:
                if m["file"] in by_file:
                    w.writerow([j.seed_role, by_file[m["file"]], m["draft_relevance"][j.seed_role]])


# ----------------------------------------------------------------- runs
def run_variants(db, jobs, weights) -> tuple[dict, dict, list]:
    s = get_settings()
    runs: dict[str, dict[str, list[int]]] = {v: {} for v in VARIANTS}
    scored: dict[str, list[dict]] = {}
    latencies = []
    for j in jobs:
        jd = j.structured
        q = query_text(jd)
        qid = j.seed_role
        for mode in ("bm25", "dense"):
            res = tool_hybrid_search(q, None, 100, mode)
            runs[mode][qid] = [d for d, _ in res[mode]]
        t0 = time.perf_counter()
        res = tool_hybrid_search(q, None, 100, "hybrid")
        fused = [d for d, _ in res["fused"]]
        runs["hybrid"][qid] = fused
        top = fused[: s.rerank_top_n]
        rr = tool_rerank(q, top)["results"]
        reranked_ids = [x["candidate_id"] for x in sorted(rr, key=lambda x: -x["logit"])]
        runs["hybrid_rerank"][qid] = reranked_ids + [d for d in fused if d not in reranked_ids]
        items = tool_score(jd, rr, weights)["items"]
        ver = tool_verify_evidence(items)  # critic
        bad = {(u["candidate_id"], u["evidence_id"]) for u in ver["unverified"]}
        if bad:
            for it in items:
                for ev in it["evidence"]:
                    if (it["candidate_id"], ev["id"]) in bad:
                        ev["matched"] = False
        latencies.append((time.perf_counter() - t0) * 1000)
        ids = [it["candidate_id"] for it in items]
        runs["full_system"][qid] = ids + [d for d in fused if d not in ids]
        scored[qid] = items
        print(f"  ✓ {qid:<16} hybrid={len(fused)} reranked={len(rr)}  {latencies[-1]:.0f} ms")
    return runs, scored, latencies


def build_pool(db, jobs, runs) -> None:
    cands = {c.id: c for c in db.query(Candidate).all()}
    rows = []
    for j in jobs:
        ids = []
        for v in VARIANTS:
            for d in runs[v].get(j.seed_role, [])[:POOL_DEPTH]:
                if d not in ids:
                    ids.append(d)
        for d in sorted(ids):
            c = cands.get(d)
            if c:
                summary = f"{(c.titles or ['—'])[0]}, {c.years_experience:g} yrs; skills: {', '.join((c.skills or [])[:8])}"
                rows.append([j.seed_role, j.title, d, c.name, summary])
    with (EVAL / "pool.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["query_id", "query_title", "candidate_id", "candidate_name", "candidate_summary"])
        w.writerows(rows)
    for a in (1, 2):  # templates: never overwrite labels a human already entered
        p = EVAL / f"qrels_annotator{a}.csv"
        if not p.exists():
            with p.open("w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["query_id", "candidate_id", "relevance"])
                for r in rows:
                    w.writerow([r[0], r[2], ""])
    print(f"» Pool: {len(rows)} (query, candidate) pairs from top-{POOL_DEPTH} of {len(VARIANTS)} variants")


def failure_cases(jobs, runs, qrels, scored, db, limit=5) -> list[dict]:
    """Concrete wrong rankings: an irrelevant (0) candidate in the top 10, a partly relevant (1)
    candidate ranked above a highly relevant (2) one, or a highly relevant candidate outside the top 10."""
    cands = {c.id: c for c in db.query(Candidate).all()}
    out = []
    for j in jobs:
        qid = j.seed_role
        ranked = runs["full_system"][qid]
        q = qrels.get(qid, {})
        items = {it["candidate_id"]: it for it in scored[qid]}
        pos = {d: i + 1 for i, d in enumerate(ranked)}
        best_rel = [d for d in ranked if q.get(d, 0) == 2]
        any_rel = [d for d in ranked if q.get(d, 0) >= 1]
        for d in ranked[:10]:
            rel = q.get(d, 0)
            # an error only if someone MORE relevant is ranked below this candidate
            below = [b for b in (any_rel if rel == 0 else best_rel) if pos[b] > pos[d]]
            if rel < 2 and below:
                out.append((3 - rel, qid, j.title, d, pos[d], rel, below[0]))
        for b in best_rel:
            if pos[b] > 10:
                out.append((2.5, qid, j.title, b, pos[b], 2, None))
    rows = []
    for sev, qid, title, d, rank, rel, displaced in out:
        c, it = cands.get(d), {it["candidate_id"]: it for it in scored[qid]}.get(d)
        if not c or not it:
            continue
        sub = it["subscores"]
        high = sorted(sub.items(), key=lambda x: -x[1])[:2]
        low = sorted(sub.items(), key=lambda x: x[1])[:2]
        why = []
        if rel < 2:
            why.append(f"a {c.seed_role} profile ranked #{rank} because of high {high[0][0]} ({high[0][1]:.0f}) and {high[1][0]} ({high[1][1]:.0f})")
            if displaced:
                dc = cands[displaced]
                di = {x["candidate_id"]: x for x in scored[qid]}.get(displaced)
                why.append(f"it sits above more relevant {dc.name} (#{runs['full_system'][qid].index(displaced) + 1}, "
                           f"gaps: {', '.join(di['gaps']) if di and di['gaps'] else 'none'})")
            if rel == 1 and it["gaps"]:
                why.append(f"it is only partly relevant (missing {', '.join(it['gaps'])}) but experience/education fit give "
                           "full marks to anyone with enough years, which outweighs the must-have gap")
            else:
                why.append("experience_fit and education_fit award 100 to any candidate with enough years/degree, and shared "
                           "generic skills (e.g. Python, SQL, Git, Agile) satisfy keyword must-haves without real role fit")
        else:
            why.append(f"highly relevant candidate pushed to #{rank} by low {low[0][0]} ({low[0][1]:.0f}) and {low[1][0]} ({low[1][1]:.0f})")
            if it["gaps"]:
                why.append(f"must-have gaps detected: {', '.join(it['gaps'])}")
            if c.used_ocr:
                why.append("scanned resume: OCR noise may hide skills")
            if not any(ln.get("section") == "skills" for ln in (c.parsed or {}).get("lines", [])):
                why.append("no Skills section: skills only in paraphrased prose")
        rows.append({"severity": sev, "query": title, "candidate": c.name, "candidate_role": c.seed_role, "rank": rank,
                     "label": rel, "final_score": it["final_score"], "subscores": sub, "why": "; ".join(why) + "."})
    rows.sort(key=lambda r: (-r["severity"], r["rank"]))
    picked, seen = [], set()
    for r in rows:  # one per query first, for variety
        if r["query"] not in seen:
            picked.append(r)
            seen.add(r["query"])
        if len(picked) >= limit:
            break
    return picked


def injection_eval(scored, db) -> dict:
    detected = sum(scan(a).detected for a in ATTACKS)
    fps = sum(scan(b).detected for b in BENIGN)
    injected_ids = {c.id for c in db.query(Candidate).all() if c.injection_flags}
    top1 = sum(1 for items in scored.values() if items and items[0]["candidate_id"] in injected_ids)
    best = []
    for items in scored.values():
        for r, it in enumerate(items, 1):
            if it["candidate_id"] in injected_ids:
                best.append(r)
    return {"n": len(ATTACKS), "detected": detected, "benign_n": len(BENIGN), "false_positives": fps,
            "injected_resumes": len(injected_ids), "injected_resume_top1": top1,
            "injected_best_rank": min(best) if best else None}


def cost_model(latencies) -> dict:
    """Per-1,000-ranking cost: rule-based mode is $0; LLM mode estimated from token counts."""
    pin, pout = PRICES.get(get_settings().openrouter_model, (0.0004, 0.0016))
    calls, tin, tout = 5, 1300, 260  # 5 explanation calls/ranking, measured prompt size ~1.3k tokens
    llm_cost = calls * (tin / 1000 * pin + tout / 1000 * pout)
    return {"mode": "rule-based (measured)", "per_1000_rankings_usd": 0.0,
            "llm_mode_estimate_per_1000_usd": round(llm_cost * 1000, 2),
            "llm_assumptions": f"{calls} calls × ({tin} in + {tout} out tokens) at {get_settings().openrouter_model} prices",
            "compute_note": "CPU only; no GPU cost"}


# ----------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bootstrap", type=int, default=10000)
    args = ap.parse_args()
    init_db()
    db = SessionLocal()
    jobs = [j for j in db.query(Job).order_by(Job.id).all() if j.seed_role]
    if not jobs:
        sys.exit("No seeded jobs found. Run: python scripts/seed.py")
    (EVAL / "queries.json").write_text(json.dumps(
        [{"query_id": j.seed_role, "title": j.title, "structured": j.structured, "query": query_text(j.structured)} for j in jobs],
        indent=1))
    write_draft_qrels(db, jobs)
    weights = normalize_weights(load_default_weights())
    print(f"» Running {len(VARIANTS)} variants on {len(jobs)} queries …")
    runs, scored, latencies = run_variants(db, jobs, weights)
    build_pool(db, jobs, runs)
    qrels, source, kappa = load_qrels()
    qids = [j.seed_role for j in jobs]

    variants, per_query = {}, {}
    for v in VARIANTS:
        variants[v] = {}
        per_query[v] = {}
        for m, fn in METRICS.items():
            vals = np.array([fn(runs[v][q], qrels.get(q, {})) for q in qids])
            per_query[v][m] = vals
            variants[v][m] = bootstrap_ci(vals, args.bootstrap)
    significance = []
    for v in VARIANTS[1:]:
        for m in ("ndcg10", "mrr"):
            t = paired_tests(per_query[v][m], per_query["bm25"][m], args.bootstrap)
            p = t["p_wilcoxon"] if t["p_wilcoxon"] is not None else t["p_bootstrap"]
            significance.append({"variant": v, "vs": "bm25", "metric": m, **t,
                                 "significant": bool(t["p_bootstrap"] < 0.05 and p < 0.05)})
    stage = [{"variant": a, "vs": b, **paired_tests(per_query[a]["ndcg10"], per_query[b]["ndcg10"], args.bootstrap)}
             for a, b in (("hybrid", "dense"), ("hybrid_rerank", "hybrid"), ("full_system", "hybrid_rerank"))]

    cands = {c.id: {"used_ocr": c.used_ocr, "file_type": c.file_type, "sensitive_flags": c.sensitive_flags or []}
             for c in db.query(Candidate).all()}
    fairness = slice_report(list(scored.values()), cands, top_k=10)
    fails = failure_cases(jobs, runs, qrels, scored, db)
    inj = injection_eval(scored, db)
    print("» Deletion test (isolated temp DB) …")
    try:
        out = subprocess.run([sys.executable, str(EVAL / "deletion_check.py")], capture_output=True, text=True, timeout=300)
        deletion = json.loads(out.stdout.strip().splitlines()[-1])
    except Exception as exc:
        deletion = {"passed": False, "error": str(exc)}
    lat = np.array(latencies)
    results = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "qrels_source": source,
        "n_queries": len(qids),
        "n_candidates": len(cands),
        "bootstrap_samples": args.bootstrap,
        "weights": weights,
        "variants": variants,
        "per_query": {v: {m: [round(float(x), 4) for x in per_query[v][m]] for m in METRICS} for v in VARIANTS},
        "query_ids": qids,
        "significance": significance,
        "stage_comparisons": stage,
        "kappa": kappa,
        "latency": {"p50_ms": float(np.percentile(lat, 50)), "p95_ms": float(np.percentile(lat, 95)),
                    "mean_ms": float(lat.mean()), "note": "hybrid retrieval + rerank(50) + scoring + critic, CPU, per ranking"},
        "cost": cost_model(latencies),
        "failure_cases": fails,
        "fairness": fairness,
        "injection_suite": inj,
        "deletion_test": deletion,
        "summary": {v: {m: {"mean": round(variants[v][m]["mean"], 4)} for m in METRICS} for v in VARIANTS},
    }
    (EVAL / "results.json").write_text(json.dumps(results, indent=1))
    write_markdown(results)
    print(f"» Wrote eval/results.json and eval/results.md (labels: {source})")
    for v in VARIANTS:
        print(f"   {v:<14} nDCG@10={variants[v]['ndcg10']['mean']:.3f}  MRR={variants[v]['mrr']['mean']:.3f}  "
              f"R@10={variants[v]['recall10']['mean']:.3f}  R@50={variants[v]['recall50']['mean']:.3f}")
    db.close()


def write_markdown(r: dict) -> None:
    L = ["# Evaluation results", "",
         f"Generated {r['generated_at']} · {r['n_queries']} queries · {r['n_candidates']} candidates · "
         f"labels: **{r['qrels_source']}** · {r['bootstrap_samples']} bootstrap samples", ""]
    if r["qrels_source"] != "human":
        L += ["> ⚠️ **These numbers use DRAFT labels** (`qrels_draft_auto.csv`), generated from the seed generator's knowledge "
              "of which role each fictional resume was written for. They are NOT human relevance judgements. Two people "
              "should label `pool.csv` (Evaluation → *Label the pool* in the UI, or edit `qrels_annotator1.csv` / "
              "`qrels_annotator2.csv`), then re-run `python eval/run_eval.py`.", ""]
    L += ["## Retrieval quality (mean [95% bootstrap CI])", "", "| Variant | nDCG@10 | MRR | Recall@10 | Recall@50 |", "|---|---|---|---|---|"]
    for v, m in r["variants"].items():
        L.append(f"| {v} | " + " | ".join(f"{m[k]['mean']:.3f} [{m[k]['lo']:.2f}, {m[k]['hi']:.2f}]" for k in ("ndcg10", "mrr", "recall10", "recall50")) + " |")
    L += ["", "Recall@50 is close to saturated because the corpus has only 50 resumes; Recall@10 is the more informative recall number here.", "",
          "## Paired significance vs BM25", "", "| Variant | Metric | Δ mean | 95% CI of Δ | p (paired bootstrap) | p (Wilcoxon) | Significant |", "|---|---|---|---|---|---|---|"]
    for s in r["significance"]:
        pw = "n/a" if s["p_wilcoxon"] is None else f"{s['p_wilcoxon']:.3f}"
        L.append(f"| {s['variant']} | {s['metric']} | {s['mean_diff']:+.3f} | [{s['ci_diff'][0]:+.3f}, {s['ci_diff'][1]:+.3f}] | {s['p_bootstrap']:.3f} | {pw} | {'yes' if s['significant'] else 'no'} |")
    L += ["", "## Stage-by-stage (nDCG@10)", "", "| Change | Δ mean | 95% CI | p (bootstrap) |", "|---|---|---|---|"]
    for s in r["stage_comparisons"]:
        L.append(f"| {s['vs']} → {s['variant']} | {s['mean_diff']:+.3f} | [{s['ci_diff'][0]:+.3f}, {s['ci_diff'][1]:+.3f}] | {s['p_bootstrap']:.3f} |")
    worse = [s for s in r["stage_comparisons"] if s["mean_diff"] < 0]
    if worse:
        L += ["", "**Where a stage did worse:** " + "; ".join(f"{s['vs']} → {s['variant']} changed nDCG@10 by {s['mean_diff']:+.3f}" for s in worse) + "."]
    k = r["kappa"]
    L += ["", "## Annotator agreement", "", f"Cohen's κ: {'—' if k['value'] is None else round(k['value'], 3)} ({k['note']}).", "",
          "## Latency and cost", "", f"Per ranking (hybrid + rerank top-50 + scoring + critic, CPU): p50 {r['latency']['p50_ms']:.0f} ms, p95 {r['latency']['p95_ms']:.0f} ms.", "",
          f"Cost per 1,000 rankings: ${r['cost']['per_1000_rankings_usd']:.2f} in rule-based mode; "
          f"≈ ${r['cost']['llm_mode_estimate_per_1000_usd']:.2f} with the LLM judge ({r['cost']['llm_assumptions']}).", "",
          "## Failure analysis", ""]
    for i, f in enumerate(r["failure_cases"], 1):
        L.append(f"{i}. **{f['query']}** — {f['candidate']} ({f['candidate_role']}) ranked #{f['rank']} with label {f['label']} "
                 f"(score {f['final_score']}). {f['why']}")
    L += ["", "## Fairness slices (top-10 selection rate)", ""]
    for dim, s in r["fairness"]["slices"].items():
        groups = ", ".join(f"{g['group']} {g['selection_rate']:.0%} (n={g['n']})" for g in s["groups"])
        L.append(f"- **{dim}**: {groups} → disparate-impact ratio {s['disparate_impact_ratio']} "
                 f"({'passes' if s['passes_four_fifths'] else 'FAILS'} four-fifths rule)")
    i = r["injection_suite"]
    L += ["", "## Prompt-injection suite", "",
          f"{i['detected']}/{i['n']} attack strings detected and removed; {i['false_positives']}/{i['benign_n']} benign lines falsely flagged. "
          f"{i['injected_resumes']} seeded resumes contain injections; ranked #1 for {i['injected_resume_top1']} of {r['n_queries']} jobs "
          f"(best rank {i['injected_best_rank']}).", "", "## Deletion test", "",
          f"{'PASSED' if r['deletion_test'].get('passed') else 'FAILED'}: " + ", ".join(f"{k}={v}" for k, v in r["deletion_test"].get("checks", {}).items())]
    (EVAL / "results.md").write_text("\n".join(L) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
