---
name: adversarial-review
description: Adversarial review at a checkpoint by two independent reviewers (product and technical) who then challenge each other, producing evidence-backed findings, priorities and a task plan. Use before merging a significant change, before implementing a large design, or to assess a whole product or repository. Not for routine edits.
---

# Adversarial review

Two independent reviewers look at the same work from different angles, then attack each other's conclusions. You coordinate, verify the evidence yourself, and consolidate. This is expensive: use it at checkpoints, not on every change.

## Pick the mode
| Mode | Use when | Reviews | Output |
|---|---|---|---|
| `diff` | before merging a significant change | the current changes against the base branch, plus the code they touch | findings in `.ndt/review.md`, summary in chat |
| `plan` | before implementing a design or plan | the design doc or plan, against the code it will change | findings in `.ndt/review.md`; the design is updated |
| `product` | assessing a whole product or repository | everything: goals, code, docs, tests, behaviour | the `ndt-review/` folder described in `references/product-mode.md` |

If the user didn't say, infer from the request; when unclear, `diff` if there are uncommitted or branch changes, else `product`.

## Principles (bind both reviewers and you)
- Don't assume existing choices are right, and don't assume the work should go ahead at all.
- Don't justify a feature or a design because it already exists.
- Every finding cites evidence: `file:line`, a command and its output, a doc passage, a source. No evidence, no finding; label guesses as hypotheses.
- Keep apart: documented vs implemented, demonstrated problem vs improvement opportunity, absence of evidence vs evidence of absence.
- Prefer the simplest change that fully solves the problem. Flag unnecessary complexity and feature creep as findings too.
- Never invent data, numbers or sources. Unknown is a valid answer.

## Step 1 — Reconnaissance (you)
Collect the facts both reviewers need and put them in `.ndt/review-context.md`: stated goals; structure and stack; what is implemented vs only planned; workflows and user types; data sources and integrations; test status (run the tests); differences between docs and code. In `diff` mode include the diff summary and the intent of the change. Run the software where it's safe to (never against production).

## Step 2 — Independent reviews
Run the two reviewers in isolation so neither sees the other's conclusions:
- **Product reviewer**: brief in `references/product-reviewer.md`.
- **Technical reviewer**: brief in `references/technical-reviewer.md`.

How to isolate them, best first:
1. **Another model, when available.** Independent models have less correlated blind spots. If the other vendor's CLI is installed, run one reviewer through it, read-only, for example `codex exec -s read-only "<brief>"` or `claude -p "<brief>" --permission-mode plan`. Check the CLI's own help for the current flags. Report which model ran which reviewer.
2. **Subagents**, if your environment can spawn them: one per reviewer, in parallel, each given only its brief, the context file and the mode.
3. **Sequential passes** otherwise: write the full product review to `.ndt/review-product.md` before you start the technical one, and don't revise the first after reading the second.

Never write a reviewer's report yourself and present it as independent. If a reviewer could not run, say so.

Each reviewer writes findings in the format of `references/finding-format.md`.

## Step 3 — Cross-review
Follow `references/cross-review.md`: each reviewer receives the other's report and challenges it. Do not force consensus. Then verify the contested evidence yourself by reading the code or running it, and record the disagreements that remain.

## Step 4 — Consolidate (you)
- Merge duplicates, keep the stronger evidence, keep stable IDs.
- Assign priority: **P0** blocks (broken, unsafe, data loss, wrong results); **P1** needed for a reliable result; **P2** high-value improvement; **P3** later.
- Turn each P0–P2 finding into tasks using `references/task-schema.md`. Every finding maps to at least one task or carries an explicit reason for exclusion.
- Give a verdict: `diff` and `plan`: **APPROVE**, **APPROVE WITH CHANGES** or **REJECT**. `product`: **GO**, **CONDITIONAL GO**, **PIVOT** or **NO-GO**. State the conditions that would change it.

## Step 5 — Final check and stop
Before answering, confirm: both reviewers actually ran; the cross-review happened; every finding has evidence and a confidence level; every finding is handled; tasks have objective acceptance criteria and declared dependencies; there are no duplicates. Fix anything that fails.

Then stop and ask for approval. Do not implement the plan in the same run unless the user asked for that.

## Reply format
Verdict and the one-line reason. Counts of findings by priority. The P0 and P1 findings in one line each (ID, what, where). Decisions that need the user. Link to the full report. Nothing else.
