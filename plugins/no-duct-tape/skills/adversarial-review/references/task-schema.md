# Task schema

Every task produced by a review uses this shape. Keep it small enough that one agent can complete and verify it in one sitting; split larger ones.

```yaml
id: TASK-001
title: Deduplicate retried alerts at ingestion
related_findings: [TEC-007]
priority: P1                  # P0 | P1 | P2 | P3
type: bugfix                  # feature | bugfix | refactor | security | testing | ux | docs
problem: Retries from the source create duplicate alerts.
objective: Each source event produces exactly one alert, however often it is delivered.
user_value: Analysts stop triaging the same event twice.
requirements:
  - Idempotency key derived from source id + event id
affected_files: [src/ingest/normalize.py, tests/test_normalize.py]
dependencies: []              # task ids that must finish first
implementation_steps:
  - Write a failing test that delivers the same event twice
  - Add the key and a uniqueness check at insert
acceptance_criteria:
  - Delivering the same event 3 times yields 1 alert (test)
  - Distinct events with equal content yield distinct alerts (test)
verify:
  - pytest tests/test_normalize.py -q
security_considerations: []
regression_risks: [Events without an id from legacy sources]
rollback: Revert the commit; no schema change.
effort: S                     # XS | S | M | L | XL
confidence: high              # high | medium | low
parallelizable: true
```

Rules:
- Every task traces to at least one finding; every P0–P2 finding traces to at least one task or has a written reason for exclusion.
- Acceptance criteria are objective and checkable; `verify` holds the commands that check them, ready to paste into `.ndt/contract.md`.
- A task touches only what its objective needs.
- Don't invent time estimates. Effort is relative size only.
