# Agentic ATS — evidence-first applicant tracking

![Python](https://img.shields.io/badge/Python-3.10%2B-8b5cf6)
![FastAPI](https://img.shields.io/badge/FastAPI-0.110%2B-ec4899)
![React](https://img.shields.io/badge/React-19-fb7185)
![Tests](https://img.shields.io/badge/tests-58%20passing-10b981)
![Offline](https://img.shields.io/badge/runs-fully%20offline-f59e0b)
![License](https://img.shields.io/badge/license-MIT-8b5cf6)

Given a job description, Agentic ATS finds the right resumes and ranks them in a way a recruiter can defend.

- It uses hybrid search (BM25 + embeddings + RRF), a cross-encoder reranker and six transparent subscores.
- Every claim links to the exact highlighted text and page in the resume.
- Seven agents run through an explicit, checkpointed state machine, with a full trace of every step.
- The machine never makes an adverse decision: reject and offer always need a logged-in human and a written reason.

It runs fully offline on a laptop CPU. An optional LLM judge (OpenRouter) words the explanations. If no API key is set, or the call fails, a local rule-based judge takes over.

## Screenshots

| | |
|---|---|
| ![Dashboard](docs/screenshots/dashboard.jpg) | ![Ranking](docs/screenshots/ranking.jpg) |
| Dashboard | Ranking with live agent stepper and weight sliders |
| ![Explanation drawer](docs/screenshots/ranking_why.jpg) | ![Compare](docs/screenshots/ranking_compare.jpg) |
| Explanation drawer with highlighted evidence | Why rank 3 beats rank 4 |
| ![Pipeline](docs/screenshots/pipeline.jpg) | ![Traces](docs/screenshots/traces.jpg) |
| Kanban pipeline with approval modal | Agent trace viewer |
| ![Evaluation](docs/screenshots/evaluation.jpg) | ![Audit](docs/screenshots/audit.jpg) |
| Evaluation with CIs and significance | Audit, erasure, retention, fairness |

More: `docs/screenshots/login.jpg`, `jobs.jpg`, `upload.jpg`, `models.jpg`, `settings.jpg`, `dashboard_palette.jpg`.

## Features

- **Resume parsing as a document:**
  - PDF via PyMuPDF (page + bounding box per line), DOCX, and Tesseract OCR fallback for scanned pages.
  - Section detection.
  - Every field stores `source_page`, `char_start`, `char_end` and `confidence`.
  - A skill synonym map with 435 entries for 135 skills.
- **Hybrid retrieval:** BM25 + `BAAI/bge-small-en-v1.5` in FAISS, fused with Reciprocal Rank Fusion (k = 60).
  - Filters for minimum years, location and required skill.
  - Versioned index (id, timestamp, model id), recorded on every run.
- **Reranking and decomposed scoring:**
  - `cross-encoder/ms-marco-MiniLM-L-6-v2` on the top 50.
  - Six 0–100 subscores (must-have skills, nice-to-have skills, experience, education, semantic relevance, title) with adjustable weights.
  - Live re-rank from sliders.
- **Agents with an explicit state machine:**
  - `PLAN → EXTRACT_JD → RETRIEVE → RERANK → SCORE → CRITIC_CHECK → COMPLIANCE_CHECK → EXPLAIN → AWAIT_HUMAN → DONE` (+ `FAILED`); the critic can loop back to `RETRIEVE` once.
  - A tool registry.
  - A checkpoint after every transition, with resume after a crash.
  - Caps on steps, retries and time.
  - A full trace of every step: agent, tool, model, latency, tokens, cost and judge.
- **Evidence-based explanations:**
  - Per-criterion evidence with spans, plus must-have gaps and the models used.
  - LLM sentences without a valid evidence id are dropped.
- **Model registry:** `GET /api/v1/models` with measured p95 latency, plus model cards.
- **Human in the loop:** reject, shortlist, offer and stage moves need authentication; reject and offer need a reason, stored as an approval record.
- **API contract:**
  - `/api/v1`, JWT auth, async `202 + job_id` ranking pattern.
  - slowapi rate limiting, LLM retries with backoff plus a circuit breaker.
  - One error format: `{"error": {code, message, details}}`.
- **Privacy, security and fairness:**
  - Audit log.
  - Real erasure (DB, files, embeddings, index versions).
  - Retention job.
  - PII redaction in logs.
  - Prompt-injection guard.
  - Sensitive-attribute masking before scoring.
  - Fairness slice report (four-fifths rule).
- **Frontend:** 12 screens with a warm cream, chocolate-brown and orange theme, Framer Motion animations, a command palette (Ctrl+K), drag-and-drop upload with progress, skeletons, toasts, and empty and error states everywhere.
- **Evaluation:**
  - 4 ablations plus the full system.
  - nDCG@10, MRR, Recall@10/50, bootstrap 95% CIs, paired bootstrap + Wilcoxon, Cohen's kappa.
  - Latency and cost, failure analysis, fairness slices, a 13-attack injection suite and a deletion test.

## Architecture

```mermaid
flowchart LR
  subgraph FE["Frontend (React + Vite)"]
    UI["12 screens<br/>TanStack Query"]
  end
  subgraph BE["Backend (FastAPI /api/v1)"]
    API["Routers + JWT<br/>rate limit, errors"]
    RUN["Run executor<br/>(202 + polling)"]
    subgraph SM["State machine + agents"]
      P[Planner] --> J[JD Extractor] --> R[Retriever] --> K[Ranker<br/>rerank + score] --> C[Critic]
      C -- "too few pass (once)" --> R
      C --> CO[Compliance] --> E[Explainer] --> H[Await human]
    end
    TR[(Tool registry)]
    SEC["Security:<br/>PII filter, injection guard,<br/>sensitive masking"]
  end
  subgraph ML["Local models (CPU)"]
    BM[BM25]
    BGE["bge-small + FAISS"]
    CE[Cross-encoder]
    OCR[Tesseract]
    RJ[Rule-based judge]
  end
  LLM["OpenRouter<br/>gpt-4.1-mini (optional)"]
  DB[("SQLite: runs, checkpoints,<br/>traces, audit, approvals")]
  FS[("Files: uploads,<br/>versioned index")]

  UI -->|HTTPS + JWT| API --> RUN --> SM
  SM --> TR
  TR --> BM & BGE & CE & RJ
  E -. "fallback on error" .-> RJ
  E -->|evidence ids only| LLM
  API --> SEC
  SM --> DB
  BGE --> FS
  API -->|upload| OCR
```

## Tech stack

| Layer | Tools |
|---|---|
| Backend | Python 3.10+, FastAPI, Pydantic v2, SQLAlchemy + SQLite (WAL), python-jose (JWT), bcrypt, slowapi |
| Parsing | PyMuPDF, python-docx, pytesseract + Tesseract 5 |
| Retrieval and ranking | rank_bm25, sentence-transformers, FAISS-cpu, numpy |
| LLM (optional) | openai SDK → OpenRouter (`OPENROUTER_MODEL`, default `openai/gpt-4.1-mini`) |
| Evaluation | numpy, scipy (bootstrap, Wilcoxon), Cohen's kappa |
| Frontend | React 19, TypeScript, Vite 6, Tailwind CSS 4, Framer Motion, Recharts, TanStack Query, React Router, lucide-react |
| Tests | pytest (58 tests), Playwright for screenshot smoke tests |

## Models

p50/p95 are measured on a laptop CPU and served live by `/api/v1/models`. Model cards are in [`docs/model_cards/`](docs/model_cards/).

| Model | Task | Licence | Measured latency | Fallback |
|---|---|---|---|---|
| PyMuPDF + rule extractor | Parsing with spans | AGPL-3.0 / MIT | PDF p95 9 ms, DOCX p95 34 ms | — |
| Tesseract 5.4 | OCR for scanned pages | Apache-2.0 | p95 2.0 s per resume | skipped with warning |
| BM25 Okapi | Keyword retrieval | Apache-2.0 | ~3 ms per query | — |
| BAAI/bge-small-en-v1.5 (33M) | Dense embeddings | MIT | p95 186 ms per query | hashing embedder |
| cross-encoder/ms-marco-MiniLM-L-6-v2 (22M) | Reranker (top 50) | Apache-2.0 | p95 5.7 s per 50 pairs | RRF order |
| openai/gpt-4.1-mini via OpenRouter | Explanation wording (evidence-cited) | Proprietary | 15 s timeout, 2 retries | rule-based judge |
| rule-based-judge-v1 | Offline explanations | MIT | < 1 ms | — |

## Quick start

**Requirements:** Python 3.10+, Node 18+ (tested with 22), and optionally [Tesseract OCR](https://github.com/UB-Mannheim/tesseract/wiki) for scanned PDFs. The first run downloads two small models (~220 MB) from Hugging Face. After that, everything works offline.

### One command

```bash
# Windows
scripts\run_all.bat
# Linux / macOS
bash scripts/run_all.sh
```

These scripts create the venv, install dependencies, copy `.env.example` to `.env`, seed the demo data, and start both servers.

### Step by step — Windows (PowerShell)

```powershell
git clone <your-repo-url> ats; cd ats
copy .env.example .env                      # optionally put OPENROUTER_API_KEY in .env
python -m venv .venv
.venv\Scripts\python -m pip install -r backend\requirements.txt
.venv\Scripts\python scripts\seed.py        # 50 resumes, 10 jobs, builds the index
cd backend; ..\.venv\Scripts\python -m uvicorn app.main:app --port 8000
# new terminal
cd frontend; npm install; npm run dev
```

### Step by step — Linux

```bash
git clone <your-repo-url> ats && cd ats
cp .env.example .env                        # optionally put OPENROUTER_API_KEY in .env
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
sudo apt install tesseract-ocr              # optional, for scanned PDFs
.venv/bin/python scripts/seed.py
(cd backend && ../.venv/bin/uvicorn app.main:app --port 8000) &
cd frontend && npm install && npm run dev
```

Open **http://localhost:5173**. The API docs (OpenAPI 3.1) are at **http://localhost:8000/docs**.

### Demo login

| Role | Email | Password |
|---|---|---|
| Admin | `admin@ats.local` | `Admin@123` |
| Recruiter | `recruiter@ats.local` | `Recruiter@123` |

These are demo-only credentials. Change them and `JWT_SECRET` before any real use.

### Useful commands

```bash
cd backend
python -m pytest -q                 # 58 tests
python eval/run_eval.py             # full evaluation → eval/results.json + results.md
python eval/deletion_check.py       # isolated erasure proof
python retention.py                 # delete candidates older than RETENTION_DAYS
python ../scripts/seed.py --reset   # wipe and re-seed the demo database
```

### LLM mode

To turn on the LLM judge, set `OPENROUTER_API_KEY` (and optionally `OPENROUTER_MODEL`) in `.env`. Only `.env` holds the key, and it is git-ignored. The top bar always shows which judge is active. Every explanation and trace step records `judge` and, if the LLM failed, the reason it fell back (for example `402 insufficient credits`). You can switch the LLM off in **Settings**, and **Settings → Test connection** checks the key.

## API overview

All endpoints are under `/api/v1` and need `Authorization: Bearer <JWT>`, except auth and health. Full interactive docs are at `/docs`.

| Area | Endpoints |
|---|---|
| Auth | `POST /auth/register`, `POST /auth/login`, `POST /auth/token`, `GET /auth/me` |
| Jobs | `GET/POST /jobs`, `GET/PUT/DELETE /jobs/{id}`, `PUT /jobs/{id}/structured`, `POST /jobs/{id}/re-extract` |
| Candidates | `GET /candidates`, `POST /candidates/upload`, `GET /candidates/{id}`, `GET /candidates/{id}/file`, `DELETE /candidates/{id}` (erasure), `GET /candidates/search/debug` |
| Rankings | `POST /rankings` → **202** `{job_id}`, `GET /rankings`, `GET /rankings/{id}`, `GET /rankings/{id}/trace`, `POST /rankings/{id}/rerank`, `GET /rankings/{id}/compare`, `POST /rankings/{id}/approve`, `GET /rankings/state-machine` |
| Pipeline (HITL) | `GET /pipeline`, `POST /pipeline/{app_id}/decision`, `GET /approvals` |
| Registry | `GET /models`, `GET /models/{id}/card`, `GET /tools`, `GET /index/versions` |
| Privacy | `GET /audit`, `POST /audit/retention/run` (admin), `GET /audit/fairness` |
| Evaluation | `GET /eval/results`, `GET /eval/pool`, `POST /eval/labels` |
| Other | `GET /dashboard`, `GET/PUT /settings`, `POST /settings/llm/test`, `GET /health` |

## Evaluation results

There are 10 job descriptions × 50 fictional resumes. The pool is the top 10 of every variant (150 pairs), and the CIs use 10,000 bootstrap samples.

> ⚠️ **These numbers use DRAFT labels**, not human judgements. They come from `eval/qrels_draft_auto.csv`, which was auto-generated from the seed generator's knowledge of which role each fictional resume was written for.
>
> To replace them, **two people should label `eval/pool.csv`**: use **Evaluation → Label the pool** in the UI, or fill in `eval/qrels_annotator1.csv` and `eval/qrels_annotator2.csv` with grades 0/1/2. Then re-run `cd backend && python eval/run_eval.py`. The script switches to the human labels automatically and reports Cohen's kappa.

| Variant | nDCG@10 [95% CI] | MRR | Recall@10 | Recall@50 |
|---|---|---|---|---|
| BM25 | 0.981 [0.96, 1.00] | 1.000 | 0.912 | 1.000 |
| Dense (bge-small) | 0.866 [0.79, 0.93] | 1.000 | 0.859 | 1.000 |
| Hybrid (RRF) | 0.947 [0.91, 0.98] | 1.000 | 0.914 | 1.000 |
| Hybrid + rerank | 0.968 [0.94, 0.99] | 1.000 | 0.933 | 1.000 |
| **Full system (scored)** | **0.988 [0.97, 1.00]** | 1.000 | **0.951** | 1.000 |

**What the numbers show:**

- **Versus BM25:**
  - Dense (Δ −0.115, p < 0.001) and hybrid (Δ −0.033, p = 0.001) are **significantly worse**. The fictional resumes use exact skill names, which favours keyword search.
  - The full system is +0.007, which is **not significant** (p = 0.12).
- **Stage by stage:**
  - dense → hybrid +0.082 (p = 0.002).
  - hybrid → rerank +0.021 (p = 0.057).
  - rerank → full scoring +0.019 (p = 0.022).
- **Saturated metrics:** MRR and Recall@50 are 1.0 for every variant because the corpus is small.
- **Latency:** p50 5.4 s, p95 6.2 s per ranking on CPU.
- **Cost:** $0 per 1,000 rankings rule-based, about $4.68 with the LLM judge.
- **Injection suite:** 13/13 attacks caught, 0/7 false positives, and injected resumes never ranked #1.
- **Deletion test:** passed.
- **Fairness:** disparate-impact ratios are 0.96 (format), 0.80 (gender marker) and 0.83 (age marker).

The full report, including the failure analysis, is in [`backend/eval/results.md`](backend/eval/results.md).

## Project structure

```
ats/
├── backend/
│   ├── app/
│   │   ├── agents/        # state machine, 7 agents, tool registry, runner, LLM client + breaker
│   │   ├── api/v1/        # auth, jobs, candidates, rankings, pipeline, settings, misc routers
│   │   ├── audit/         # audit log, erasure, retention, fairness slices
│   │   ├── auth/          # JWT, bcrypt, role dependencies
│   │   ├── parsing/       # PDF, DOCX, OCR, sections, skills (+ synonyms JSON), field extractor
│   │   ├── ranking/       # cross-encoder reranker, scoring, weights.json
│   │   ├── registry/      # model registry + measured latency
│   │   ├── retrieval/     # BM25, dense (FAISS), RRF fusion, index versioning
│   │   ├── security/      # PII redaction, injection guard + suite, sensitive masking, rate limit
│   │   └── main.py, config.py, db.py, models.py, schemas.py, errors.py
│   ├── data/seed/         # generator + 50 fictional resumes (PDF/DOCX/scanned) + 10 jobs
│   ├── eval/              # run_eval.py, deletion_check.py, queries, pool, qrels, results
│   ├── tests/             # 58 pytest tests
│   └── retention.py, requirements.txt
├── frontend/src/          # pages (12 screens), components, lib (API client, auth)
├── docs/                  # requirements.md, threat_model.md, model_cards/, screenshots/
├── scripts/               # seed.py, run_all.sh, run_all.bat
├── .env.example, LICENSE, README.md
```

## Documentation

- [`docs/requirements.md`](docs/requirements.md): 20 functional and 10 non-functional requirements, each traced to tests.
- [`docs/threat_model.md`](docs/threat_model.md): STRIDE threat model.
- [`docs/model_cards/`](docs/model_cards/): one card per model.

## Team and contributions

| Name | Role | Contributions |
|---|---|---|
| _Your name_ | _e.g. Backend & ML_ | _..._ |
| _Teammate_ | _e.g. Frontend & evaluation_ | _..._ |

## Limitations

- **LLM judge currently falls back:** the configured OpenRouter account returns `402 insufficient credits`, so explanations come from the rule-based judge. The fallback is shown in the UI and traces. Adding credit enables the LLM with no code change.
- **Draft relevance labels:** human labelling of `eval/pool.csv` is still needed, so Cohen's kappa is not reported yet.
- **Small, fictional dataset:** 50 resumes and 10 jobs. MRR and Recall@50 are saturated and the CIs are wide.
- **Experience and education fit are too generous:** they give full marks regardless of field, which causes the failure cases in `results.md`. A fix would be to gate them by must-have coverage.
- **Python version:** developed and tested on Python 3.10 (the spec asked for 3.11, which was not available). No 3.11-only features are used.
- **DOCX pages:** DOCX files have no fixed pages, so page numbers only follow explicit page breaks, and DOCX lines have no bounding boxes.
- **Parsing limits:** rule-based section detection can struggle with two-column or table-heavy layouts.
- **Single-process deployment:** SQLite plus in-process worker threads suit a demo, not many concurrent users.
- **Reranker speed:** the cross-encoder takes ~5 s per ranking on CPU.
- **Fairness slices** use markers found in the resume text, not real demographic data.

## Licence

[MIT](LICENSE). The seed resumes are entirely fictional. Third-party models keep their own licences (see the model cards).
