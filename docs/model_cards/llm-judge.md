# Model card — LLM rubric judge (OpenRouter, default `openai/gpt-4.1-mini`)

| Field | Value |
|---|---|
| Task | (1) rubric verdict per must-have (supported / partial / not supported) and (2) wording of 3–5 explanation sentences |
| Access | OpenRouter, OpenAI-compatible API via the `openai` SDK; model name from `OPENROUTER_MODEL` or Settings page |
| Licence | Proprietary API (terms of the model provider) |
| Cost | taken from OpenRouter's `usage.cost` when returned, else the published per-token price |
| Owner | Agentic ATS team |
| Fallback | `rule-based-judge-v1` — automatic on missing key, HTTP error, timeout, empty or ungrounded output |

## Guard-rails
- Gets only: structured JD, subscores, the numbered evidence list, and a **PII-redacted, injection-stripped** excerpt.
- Every sentence must cite evidence ids like `[E3]`; sentences citing nothing or unknown ids are **dropped** (count is shown).
- The LLM **never changes the score**. Scores are deterministic and defensible; the LLM only explains.
- Retries with exponential backoff for transient errors; 401/402/403/404 open a 5-minute circuit breaker and the rule-based judge is used.

## Known limits
Can hallucinate wording (mitigated by the evidence-id check), costs money, needs internet, and the provider may log prompts.
