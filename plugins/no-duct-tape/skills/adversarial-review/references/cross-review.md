# Cross-review protocol

Run this after both independent reports exist. If the reviewers ran as subagents or in another CLI and can be resumed, send the other report to the same reviewer so it keeps its context; otherwise start a fresh pass with the brief, the context file and both reports.

## Ask each reviewer to
1. Challenge the other report: which findings are wrong, overstated, missing evidence, or based on assumptions that weren't checked?
2. Name contradictions between the two reports.
3. For the product reviewer: check that each technical recommendation produces value a user would notice, and that priorities match the product's purpose.
4. For the technical reviewer: check that each product recommendation is feasible with this architecture, doesn't introduce vulnerabilities or scaling problems, and has verifiable acceptance criteria.
5. Add any gaps that only became visible after reading the other report.

Each reviewer answers per finding: **agree**, **disagree** (with evidence), or **needs evidence** (what would settle it).

## Then you
- Settle disputes by checking the evidence yourself: read the code, run the command. Record what you found.
- Where it stays unresolved, keep both positions in the report under "Unresolved disagreements" with what would settle them. Don't pick a side without evidence and don't average opinions.
- Update priorities and confidence based on the outcome.

In `diff` and `plan` modes this can be one short round. In `product` mode, repeat it once more on the task plan: the product reviewer checks every task delivers real value at the right priority without needless complexity; the technical reviewer checks every requirement is feasible, secure and testable with correct dependencies.
