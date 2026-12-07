---
name: design-first
description: Design a feature, project, refactor or architecture change before writing code, by comparing real alternatives and fixing a verifiable definition of done. Use when asked to build something new or non-trivial, choose an approach, design a system, or plan an implementation.
---

# Design first

Goal: a short, decided design that a reviewer would sign off on, not the first approach that came to mind. Spend the effort here; implementation gets cheaper.

## 1. Frame the problem (before any solution)
Read the relevant code, docs and data first. Then write down:
- **Outcome**: what changes for whom when this is done. One or two lines.
- **Users and their workflow**: who touches this and what they are trying to get done. Name each kind of user.
- **Constraints**: stack, data, performance, security, compatibility, time. Mark each one as given (stated or found in code) or assumed.
- **Non-goals**: what this deliberately does not do.
- **Unknowns**: what you could not determine. Resolve what you can by reading or running things; ask the user only about the ones that change the design.

## 2. Generate real alternatives
Write at least three approaches that differ in structure, not in details. Include:
- the simplest thing that could meet the outcome (often: change less, reuse what exists, or not build it);
- the approach an experienced engineer in this stack would pick by default;
- one that trades something (time, flexibility, cost) for a clearly better result.

For each: how it works (2–3 lines), what it costs to build and run, how it fails, what it makes harder later. Record them in the contract's `## Options` section, one line each with cost and risk, marking the smallest as `(smallest)`.

## 3. Decide
- Compare against the outcome and constraints, not against effort to write.
- The smallest option that meets every criterion wins. Pick a bigger one only when the smaller fails a criterion, and name that criterion.
- Write `Chosen: <option> — <reason>` in the contract, and say what would make you switch.
- Run a pre-mortem: it's six months later and this failed. Write the three most likely reasons, and change the design or add a check for each.
- If the evidence says the request itself is the wrong move (it duplicates something, solves a non-problem, or the cheaper option wins), say so before building.

## 4. Specify done
- Acceptance criteria: observable behaviour, including error paths, edge cases (empty, huge, malformed, concurrent, unauthorized) and non-functional requirements that matter here.
- Verification: the commands, tests or measurements that prove each criterion. Write tests for behaviour that doesn't have them yet as part of the plan.
- Write `.ndt/contract.md` (Goal, Criteria, Options, Verify) so the stop gate enforces it. Verify must include the project's test suite.

## 5. Plan the work
Break the build into steps small enough to verify one at a time. For each step: what changes, which criterion it serves, how you'll check it. Order by risk: do the uncertain part first. Every criterion maps to at least one step; every step maps to a criterion. Cut steps that serve none.

## Output
Write the design to `docs/design/<short-name>.md` when the project keeps docs, otherwise `.ndt/design.md`, with sections: Outcome, Users, Constraints, Non-goals, Options, Decision, Pre-mortem, Criteria, Plan, Open questions.

In the reply: the decision and why (3–5 lines), the link to the file, and the open questions that need the user. Then implement, unless the user asked only for the design or a decision is theirs to make.

For large or risky designs (new product, data model, auth, money, anything hard to undo), run the `adversarial-review` skill in `plan` mode on the design before implementing.
