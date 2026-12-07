# Product mode: deliverables

Product mode is a full assessment followed by an executable plan. Write everything in the user's language, keeping standard technical terms in English.

## Phase 1 — Assessment
1. Inventory (Step 1 of the skill), including differences between documentation and implementation.
2. Independent product and technical reviews, then the cross-review.
3. Scorecard: score 0–10 with evidence and confidence for: real usefulness, problem relevance, correctness of content, functional completeness, user experience, architecture quality, security, scalability, reliability, readiness for its intended context (e.g. enterprise), competitiveness, maturity. N/A where it doesn't apply, unknown where it can't be verified.
4. Gap analysis: every finding in `finding-format.md` form, P0–P3.
5. Verdict: GO, CONDITIONAL GO, PIVOT or NO-GO, with the conditions that would change it, and the recommended minimum scope for the next release.

## Phase 2 — Plan
1. Product requirements from the product reviewer: per requirement, the problem, user, user story, value, functional and non-functional requirements, acceptance criteria, success indicator, priority, risk of not doing it. Also list what to add, change, remove, and which workflows to redesign.
2. Technical plan from the technical reviewer: per item, approach, affected components and files, architecture/data/API changes, dependencies, security implications, error handling, tests, regression risks, migration and rollback, effort.
3. Second cross-review on the plan (see `cross-review.md`).
4. Backlog in `task-schema.md` form, deduplicated, every finding covered or explicitly excluded.
5. Dependency graph: blocking tasks, critical path, what can run in parallel, tasks that need an architecture decision first, tasks that touch the same files. Check there are no cycles.
6. Milestones, adapted to the project: typically stabilise (P0, security, correctness) → core (minimum usable scope) → hardening (access, scale, audit, integrations, if needed) → differentiation → continuous improvement. Per milestone: goal, tasks, exit criteria, risks, indicators. No invented dates.
7. Execution notes for coding agents: order, parallel groups, files each task may touch, checks to run, stop conditions, one branch or worktree per parallel task, independent review before merge.
8. Quality gates: per area (functional, domain correctness, security, tests, data quality, performance, UX, docs), the pass condition, how it's checked, the evidence required, and what blocks.

## Layout
```
ndt-review/
├── README.md                 how to read this folder
├── SUMMARY.md                verdict, scorecard, counts by priority, top issues, first milestone, decisions needed
├── assessment/
│   ├── 01-inventory.md
│   ├── 02-product-review.md
│   ├── 03-technical-review.md
│   ├── 04-cross-review.md
│   ├── 05-scorecard.md
│   └── 06-gaps.md
├── plan/
│   ├── 01-requirements.md
│   ├── 02-technical-plan.md
│   ├── 03-plan-cross-review.md
│   ├── 04-backlog.md
│   ├── 05-roadmap.md
│   ├── 06-dependencies.md    Mermaid graph + critical path
│   ├── 07-execution.md
│   └── 08-quality-gates.md
├── tasks/TASK-001.md …       one file per task, including a self-contained implementation prompt
└── data/                     gaps.json, backlog.json, dependencies.json, roadmap.json, scorecard.json
```

The JSON files must be valid and use the same IDs as the Markdown. Validate them (e.g. `python3 -m json.tool`) before finishing. Do not start implementing; stop and ask for approval of the plan.
