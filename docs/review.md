# Adversarial review

The `adversarial-review` skill is the thorough, expensive layer. Use it at checkpoints, not on every change. It is a generalised version of a two-agent product review that turned a messy plan into a much stronger one.

## Modes

| Mode | When | Output | Verdict |
|---|---|---|---|
| `diff` | Before merging a significant change | `.ndt/review.md` and a short summary | APPROVE / APPROVE WITH CHANGES / REJECT |
| `plan` | Before implementing a design or plan | Findings, and an updated design | APPROVE / APPROVE WITH CHANGES / REJECT |
| `product` | Assessing a whole product or repository | The `ndt-review/` folder (see below) | GO / CONDITIONAL GO / PIVOT / NO-GO |

Examples:
- `/no-duct-tape:adversarial-review product` in Claude Code, or `$adversarial-review product` in Codex;
- "review this branch before I merge it";
- "review the design in docs/design/export.md".

If you don't name a mode, the skill uses `diff` when there are changes on the branch, and `product` otherwise.

## Process

1. **Reconnaissance.** The coordinating agent collects the facts both reviewers need: goals, structure, what is implemented and what is only planned, user types, test status, and gaps between the docs and the code.
2. **Independent reviews.** Two reviewers look at the same work, in isolation:
   - the **product reviewer** asks about value, users and their workflows, scope, alternatives, and the right minimum scope;
   - the **technical reviewer** checks domain correctness, architecture, data, security, operability and any AI components.

   Isolation, from best to acceptable:
   1. one reviewer runs on **another model** through the other vendor's CLI, read-only (`codex exec` from Claude Code, `claude -p` from Codex);
   2. **subagents**;
   3. **sequential passes**, where the first report is written before the second is read.

   The coordinating agent never writes a reviewer's report itself.
3. **Cross-review.** Each reviewer challenges the other's findings: agree, disagree with evidence, or ask for more evidence. Consensus is not forced. The coordinating agent checks disputed evidence itself, and records any disagreement that remains.
4. **Consolidation.**
   - Duplicates are merged.
   - Each finding gets a priority: P0 blocking, P1 needed, P2 high value, P3 later.
   - Every P0–P2 finding becomes at least one task with objective acceptance criteria and ready-to-run checks, or has a written reason for exclusion.
5. **Stop.** The review ends with a verdict and asks for your approval. It never implements the plan in the same run unless you asked it to.

## Rules both reviewers follow

- Don't assume existing choices are right, or that the work should go ahead at all.
- Every finding cites evidence: `file:line`, command output or a source. Anything without evidence is labelled a hypothesis.
- Keep apart what is documented and what is implemented, and "no evidence of a problem" and "evidence of no problem".
- Prefer the smallest correct change. Unnecessary complexity and feature creep count as findings too.

## The `product` mode folder

```
ndt-review/
├── SUMMARY.md          verdict, scorecard, counts by priority, top issues, first milestone, decisions needed
├── assessment/         inventory, product review, technical review, cross-review, scorecard, gaps
├── plan/               requirements, technical plan, plan cross-review, backlog, roadmap,
│                       dependency graph (Mermaid), execution notes, quality gates
├── tasks/TASK-001.md   one file per task, with a self-contained implementation prompt
└── data/*.json         gaps, backlog, dependencies, roadmap, scorecard: valid JSON with the same IDs
```

The full specification is in the skill's [references](../plugins/no-duct-tape/skills/adversarial-review/references/).
