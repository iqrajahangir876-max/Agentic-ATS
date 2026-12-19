# Model card — rule-based judge v1 (default / fallback)

| Field | Value |
|---|---|
| Task | Deterministic rubric verdicts + template explanation sentences built only from evidence items |
| Version | 1.0 |
| Licence | MIT (this project) |
| Cost | 0 |
| Owner | Agentic ATS team |

Each sentence is generated from evidence items and lists their ids, so every claim maps to a resume span by construction. Rubric verdict = `supported` if the critic-verified evidence matched, else `not_supported`. Overall: strong (score ≥ 70 and ≥ 80 % must-haves), moderate (≥ 50), weak.

**Limits:** wording is repetitive; it cannot judge soft qualities that are not in the extracted fields.
