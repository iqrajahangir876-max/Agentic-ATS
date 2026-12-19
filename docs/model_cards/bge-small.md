# Model card — BAAI/bge-small-en-v1.5 (dense embeddings)

| Field | Value |
|---|---|
| Task | Turn a resume / job query into a 384-number vector so that similar meaning = nearby vectors |
| Version | v1.5 (Hugging Face `BAAI/bge-small-en-v1.5`) |
| Size | ~33M parameters, ~130 MB on disk |
| Licence | MIT |
| Owner (in this project) | Agentic ATS team |
| Runs on | CPU (sentence-transformers), batch 16, normalised vectors, cosine similarity via FAISS `IndexFlatIP` |
| Fallback | `hashing-bow-384 (fallback)` — deterministic hashed bag-of-words, used only if the model cannot load |

## Training data (summary, from the authors)
Pre-trained by BAAI on large English text-pair corpora (web pages, QA pairs, retrieval datasets) with contrastive learning, then fine-tuned for retrieval. Not trained on resumes specifically.

## How we use it
Queries are prefixed with the BGE retrieval instruction ("Represent this sentence for searching relevant passages: "). Resume text is the **masked, injection-stripped** text (protected attributes replaced by `[MASKED:…]`), truncated to 4,000 characters.

## Evaluation
See `backend/eval/results.md` (dense-only variant) — numbers are filled automatically into `/api/v1/models/{id}/card` from `eval/results.json`.

## Known limits
- 512-token window: long resumes are truncated, later sections may be ignored.
- English only. Paraphrases help recall but exact skill names (e.g. "Terraform") are matched better by BM25 — that is why we fuse both.
- Can encode social bias present in web text; we mitigate by masking protected attributes before embedding.
