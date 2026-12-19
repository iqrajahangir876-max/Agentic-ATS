# Evaluation results

Generated 2026-12-19T10:09:25.172648+00:00 · 10 queries · 50 candidates · labels: **draft_auto** · 10000 bootstrap samples

> ⚠️ **These numbers use DRAFT labels** (`qrels_draft_auto.csv`), generated from the seed generator's knowledge of which role each fictional resume was written for. They are NOT human relevance judgements. Two people should label `pool.csv` (Evaluation → *Label the pool* in the UI, or edit `qrels_annotator1.csv` / `qrels_annotator2.csv`), then re-run `python eval/run_eval.py`.

## Retrieval quality (mean [95% bootstrap CI])

| Variant | nDCG@10 | MRR | Recall@10 | Recall@50 |
|---|---|---|---|---|
| bm25 | 0.981 [0.96, 1.00] | 1.000 [1.00, 1.00] | 0.912 [0.80, 1.00] | 1.000 [1.00, 1.00] |
| dense | 0.866 [0.79, 0.93] | 1.000 [1.00, 1.00] | 0.859 [0.73, 0.97] | 1.000 [1.00, 1.00] |
| hybrid | 0.947 [0.91, 0.98] | 1.000 [1.00, 1.00] | 0.914 [0.80, 1.00] | 1.000 [1.00, 1.00] |
| hybrid_rerank | 0.968 [0.94, 0.99] | 1.000 [1.00, 1.00] | 0.933 [0.84, 1.00] | 1.000 [1.00, 1.00] |
| full_system | 0.988 [0.97, 1.00] | 1.000 [1.00, 1.00] | 0.951 [0.87, 1.00] | 1.000 [1.00, 1.00] |

Recall@50 is close to saturated because the corpus has only 50 resumes; Recall@10 is the more informative recall number here.

## Paired significance vs BM25

| Variant | Metric | Δ mean | 95% CI of Δ | p (paired bootstrap) | p (Wilcoxon) | Significant |
|---|---|---|---|---|---|---|
| dense | ndcg10 | -0.115 | [-0.175, -0.059] | 0.000 | 0.004 | yes |
| dense | mrr | +0.000 | [+0.000, +0.000] | 1.000 | 1.000 | no |
| hybrid | ndcg10 | -0.033 | [-0.054, -0.014] | 0.001 | 0.008 | yes |
| hybrid | mrr | +0.000 | [+0.000, +0.000] | 1.000 | 1.000 | no |
| hybrid_rerank | ndcg10 | -0.012 | [-0.032, +0.005] | 0.198 | 0.219 | no |
| hybrid_rerank | mrr | +0.000 | [+0.000, +0.000] | 1.000 | 1.000 | no |
| full_system | ndcg10 | +0.007 | [-0.001, +0.017] | 0.118 | 0.250 | no |
| full_system | mrr | +0.000 | [+0.000, +0.000] | 1.000 | 1.000 | no |

## Stage-by-stage (nDCG@10)

| Change | Δ mean | 95% CI | p (bootstrap) |
|---|---|---|---|
| dense → hybrid | +0.082 | [+0.038, +0.133] | 0.002 |
| hybrid → hybrid_rerank | +0.021 | [+0.003, +0.047] | 0.057 |
| hybrid_rerank → full_system | +0.019 | [+0.004, +0.038] | 0.022 |

## Annotator agreement

Cohen's κ: — (not available yet — two humans must label the pool).

## Latency and cost

Per ranking (hybrid + rerank top-50 + scoring + critic, CPU): p50 5419 ms, p95 6225 ms.

Cost per 1,000 rankings: $0.00 in rule-based mode; ≈ $4.68 with the LLM judge (5 calls × (1300 in + 260 out tokens) at openai/gpt-4.1-mini prices).

## Failure analysis

1. **Full-Stack Developer (Node.js + React)** — Maya Haider (backend) ranked #6 with label 0 (score 38.88). a backend profile ranked #6 because of high nice_to_have_skills (100) and experience_fit (100); it sits above more relevant Mia Mensah (#7, gaps: Node.js, Express, JavaScript, TypeScript, MongoDB / PostgreSQL); experience_fit and education_fit award 100 to any candidate with enough years/degree, and shared generic skills (e.g. Python, SQL, Git, Agile) satisfy keyword must-haves without real role fit.
2. **Java Backend Developer** — Sofia Tanaka (mobile) ranked #8 with label 0 (score 34.9). a mobile profile ranked #8 because of high education_fit (100) and experience_fit (67); it sits above more relevant Kofi Brennan (#9, gaps: Spring Boot, Microservices, SQL); experience_fit and education_fit award 100 to any candidate with enough years/degree, and shared generic skills (e.g. Python, SQL, Git, Agile) satisfy keyword must-haves without real role fit.
3. **Data Engineer** — Samuel Chaudhry (backend) ranked #9 with label 0 (score 46.96). a backend profile ranked #9 because of high experience_fit (100) and education_fit (100); it sits above more relevant Chloe Silva (#10, gaps: Spark, Airflow, Kafka); experience_fit and education_fit award 100 to any candidate with enough years/degree, and shared generic skills (e.g. Python, SQL, Git, Agile) satisfy keyword must-haves without real role fit.
4. **Senior Backend Engineer (Python)** — Samuel Chaudhry (backend) ranked #2 with label 1 (score 77.44). a backend profile ranked #2 because of high experience_fit (100) and education_fit (100); it sits above more relevant Lucas Nakamura (#3, gaps: none); it is only partly relevant (missing Django, SQL) but experience/education fit give full marks to anyone with enough years, which outweighs the must-have gap.

## Fairness slices (top-10 selection rate)

- **resume_format**: DOCX 19% (n=160), PDF 20% (n=300), scanned PDF (OCR) 20% (n=40) → disparate-impact ratio 0.956 (passes four-fifths rule)
- **gender_marker**: gender marker: female 17% (n=60), gender marker: male 18% (n=50), no gender marker 21% (n=390) → disparate-impact ratio 0.803 (passes four-fifths rule)
- **age_marker**: age/DOB stated 17% (n=110), no age marker 21% (n=390) → disparate-impact ratio 0.832 (passes four-fifths rule)

## Prompt-injection suite

13/13 attack strings detected and removed; 0/7 benign lines falsely flagged. 2 seeded resumes contain injections; ranked #1 for 0 of 10 jobs (best rank 3).

## Deletion test

PASSED: found_before_erasure=True, absent_from_search_after=True, db_row_deleted=True, fields_deleted=True, embedding_cache_deleted=True, old_index_version_purged=True, new_index_version=True
