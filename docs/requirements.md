# Requirements and traceability

Every requirement maps to at least one automated test (`backend/tests/`) or evaluation script (`backend/eval/`).
Run all tests with `cd backend && python -m pytest -q` (58 tests).

## Functional requirements

| ID | Requirement | Verified by |
|---|---|---|
| FR-01 | Users can register and log in; protected endpoints require a valid JWT | `test_api.py::test_register_and_login`, `test_api.py::test_requires_auth_and_consistent_error_format` |
| FR-02 | Parse PDF resumes into text with page numbers; every extracted field stores `source_page`, `char_start`, `char_end` and `confidence` | `test_parsing.py::test_pdf_fields_have_valid_source_spans` |
| FR-03 | Parse DOCX resumes | `test_parsing.py::test_docx_parsing` |
| FR-04 | OCR fallback for image-only PDF pages | `test_parsing.py::test_ocr_fallback_on_scanned_pdf` |
| FR-05 | Detect resume sections (Summary, Experience, Education, Skills, Projects) | `test_parsing.py::test_sections_detected` |
| FR-06 | Normalise skills with a synonym map of at least 150 entries, including paraphrased forms | `test_parsing.py::test_skill_synonyms_map_size_and_normalisation`, `test_parsing.py::test_paraphrased_resume_skills_recovered` |
| FR-07 | Extract structured requirements (must-have, nice-to-have, min years, degree) from a job description; the recruiter can edit them | `test_core.py::test_jd_extractor_sections`, `test_core.py::test_alternative_group_must_have`, `test_api.py::test_create_job_extracts_requirements_and_can_be_edited` |
| FR-08 | Hybrid retrieval: BM25 + dense embeddings fused with RRF (k=60) | `test_core.py::test_rrf_formula`; `eval/run_eval.py` (ablation) |
| FR-09 | Versioned index: each build stores version id, timestamp and model id, and uploads trigger a re-index | `test_api.py::test_upload_parses_and_reindexes` |
| FR-10 | Rerank the top 50 with a cross-encoder and compute 6 subscores (0–100) with a weighted final score | `test_core.py::test_score_candidate_subscores_and_evidence` |
| FR-11 | The recruiter can adjust weights and re-rank without re-running the models | `test_core.py::test_weights_normalise_and_rescore` |
| FR-12 | Agents run through an explicit state machine with an allowed-transitions table; the critic may loop back to RETRIEVE only once | `test_core.py::test_state_machine_happy_path`, `test_core.py::test_state_machine_rejects_invalid_transition`, `test_core.py::test_critic_can_loop_back_only_once` |
| FR-13 | Agents call tools from a registry with retries and failure handling | `test_core.py::test_tool_registry_retries_then_fails` |
| FR-14 | State is checkpointed after every transition, and an interrupted run resumes from its checkpoint | `test_api.py::test_checkpoint_resume_continues_from_saved_state` |
| FR-15 | Ranking is asynchronous (202 + job id), and results include subscores, weights, evidence spans, gaps, models used and a full trace | `test_api.py::test_ranking_async_job_with_evidence_and_trace` |
| FR-16 | LLM explanation sentences must cite valid evidence ids, otherwise they are dropped; if the LLM fails, the rule-based judge is used and the fallback is recorded | `test_api.py::test_llm_sentences_without_evidence_are_dropped`, `test_api.py::test_llm_failure_falls_back_to_rule_judge`, `test_api.py::test_settings_llm_off_without_key` |
| FR-17 | Model registry lists every model with measured p95 latency, and serves model cards | `test_api.py::test_model_registry_and_cards` |
| FR-18 | Human-in-the-loop: reject, shortlist, offer and move-stage require an authenticated user; reject and offer require a reason; an approval record is stored | `test_api.py::test_human_in_the_loop_decision_requires_auth_and_reason` |
| FR-19 | Real erasure (DB rows, files, embeddings, index entries) and a retention job (admin only) | `test_api.py::test_erasure_removes_candidate_from_search`, `test_api.py::test_retention_requires_admin_and_runs`, `eval/deletion_check.py` |
| FR-20 | Audit log of views, rankings, decisions and exports; dashboard and fairness slice report | `test_api.py::test_audit_log_records_actions`, `test_api.py::test_dashboard_and_fairness` |

## Non-functional requirements

| ID | Requirement | Verified by |
|---|---|---|
| NFR-01 | **Security, prompt injection:** instruction-like text in resumes is detected and removed before reaching any model (≥ 10 attack strings), with no false positives on normal text | `test_security.py::test_injection_detected_and_removed`, `test_security.py::test_benign_text_not_flagged`, `test_security.py::test_attack_suite_size`, `test_security.py::test_seeded_injection_resume_is_neutralised`; `eval/run_eval.py` (13/13 detected, 0/7 FP) |
| NFR-02 | **Privacy, PII in logs:** emails, phones, URLs, IPs and ID numbers are redacted in all log output | `test_security.py::test_pii_redaction`, `test_security.py::test_pii_not_in_logs` |
| NFR-03 | **Fairness:** sensitive attributes are detected and masked before scoring; selection-rate ratios are reported with the four-fifths rule | `test_security.py::test_sensitive_attributes_detected_and_masked`, `test_security.py::test_single_page_app_not_flagged_as_marital_status`; `eval/run_eval.py` (fairness slices) |
| NFR-04 | **Abuse protection:** rate limiting returns 429 in the standard error format | `test_api.py::test_rate_limiting_returns_429_in_standard_format` |
| NFR-05 | **Consistent API errors:** every error is `{"error": {code, message, details}}`, including validation errors | `test_api.py::test_validation_error_format`, `test_api.py::test_requires_auth_and_consistent_error_format` |
| NFR-06 | **Offline operation:** the whole app works with no API key and no internet (rule-based judge, local models, hashing fallback) | `conftest.py` runs every test with `OPENROUTER_API_KEY=""`; `test_api.py::test_settings_llm_off_without_key` |
| NFR-07 | **Bounded execution:** max 25 steps per run, max 2 retries per tool, 300 s run timeout, 15 s LLM timeout | `test_core.py::test_tool_registry_retries_then_fails`, `test_core.py::test_critic_can_loop_back_only_once`; `app/config.py` |
| NFR-08 | **Performance on a laptop CPU:** a full ranking of 50 resumes finishes in under 10 s at p95 | `eval/run_eval.py` (measured p50 5.4 s, p95 6.2 s) |
| NFR-09 | **Retrieval quality is measured, not claimed:** nDCG@10, MRR, Recall@10/50 with bootstrap CIs and paired significance tests | `eval/run_eval.py` → `eval/results.json`, `eval/results.md` |
| NFR-10 | **Secret handling:** the API key lives only in `.env` (git-ignored); it is never logged or returned by the API | `.gitignore`; `test_api.py::test_settings_llm_off_without_key` (the settings API never returns the key); repository-wide search before each commit |
