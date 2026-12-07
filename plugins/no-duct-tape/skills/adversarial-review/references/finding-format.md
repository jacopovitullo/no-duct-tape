# Finding format

One block per finding. Keep it factual and short.

```markdown
### TEC-007 — Duplicate alerts when the source retries
- **Kind**: demonstrated problem | improvement opportunity | hypothesis
- **Category**: correctness | security | architecture | data | ux | scope | operability | other
- **Where**: `src/ingest/normalize.py:88-120`
- **Current**: what happens now.
- **Expected**: what should happen, and why (spec, user need, standard).
- **Evidence**: what you read or ran, with the relevant output or quote.
- **Impact**: who is affected and how badly.
- **Proposal**: the smallest change that fixes it.
- **Effort**: XS | S | M | L | XL
- **Priority**: P0 | P1 | P2 | P3
- **Confidence**: high | medium | low, and what would raise it.
```

Rules:
- One problem per finding. Split compound findings.
- A finding without evidence is a hypothesis; label it so.
- Use N/A for fields that don't apply and "unknown" for what you couldn't determine. Never fill a field with a guess.
- If you scored dimensions (product mode), score 0–10 with a one-line justification and a confidence; use N/A and unknown the same way.
