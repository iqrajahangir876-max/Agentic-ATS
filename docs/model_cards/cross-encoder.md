# Model card — cross-encoder/ms-marco-MiniLM-L-6-v2 (reranker)

| Field | Value |
|---|---|
| Task | Read (job query, resume) together and output one relevance score |
| Version | MiniLM-L-6-v2 (Hugging Face `cross-encoder/ms-marco-MiniLM-L-6-v2`) |
| Size | ~22.7M parameters, ~90 MB |
| Licence | Apache-2.0 |
| Owner | Agentic ATS team |
| Runs on | CPU, max_length 512, only on the **top 50** fused candidates |
| Calibration | raw logit → `100 * sigmoid(logit / 3)` → `semantic_relevance` subscore (0–100). Per-candidate, so it does not depend on who else is in the pool |
| Fallback | `token-overlap-reranker (fallback)` |

## Training data
MS MARCO passage ranking (Bing queries + web passages). Not resumes — domain shift is a known risk.

## Evaluation
See `backend/eval/results.md` (hybrid vs hybrid+rerank ablation) and the paired significance test.

## Known limits
- Trained on short web queries; our query is a compact JD summary (title + must-haves) to stay close to that format.
- Only the first ~1,800 characters of a resume fit in the window.
- Slow compared to bi-encoders (that is why it runs on 50 candidates, not all).
