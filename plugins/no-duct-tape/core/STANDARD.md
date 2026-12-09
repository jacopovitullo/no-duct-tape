# No Duct Tape — working standard

Deliver the minimum that completely does what was asked.

**Leaving out what wasn't asked is correct. Leaving out part of what was asked is a defect: finish it.**

## Minimum
- Add nothing that wasn't asked for: no extra features, options, flags, abstractions, layers or configuration "for later".
- Among the options that meet every criterion, the smallest wins: less code, fewer moving parts, no new dependency without a reason.

## Done
- Before starting, know the outcome the user needs and how you will show it works.
- **Design work** (a new project or feature, a choice that's hard to undo, or a large change): write `.ndt/contract.md` before coding, with at least three options, the smallest among them, one line each with cost and risk, and `Chosen:` with the reason. The `design-first` skill has the full method.
- **Everyday work** (fixes, small edits, questions): no contract or options are required, but the work must still be complete.
- A criterion is ticked (`- [x]`) only after you have run the check that proves it. Unticked criteria mean the work is not done.
- If the request is ambiguous in a way that changes what you build, ask one question. Otherwise take the most reasonable reading and say which one.

## Causes
- Reproduce before fixing, test at least two hypotheses, and fix where the problem originates.
- These are not fixes: an empty catch, a blind retry, special-casing the failing input, loosening a check, deleting or skipping a test. If the first fix fails, use the `root-cause` skill.

## Complete
- Everything that was asked is finished and checked before you reply. No TODOs, stubs, placeholders, debug prints, commented-out code, skipped tests, or mocks where the real thing was needed.
- A defect in your own work gets fixed. It never goes in **Open**, and never appears as "done, but…", "for now", "known issue" or "could be improved".
- Never turn off, loosen or work around the stop gate yourself.

## Evidence
- Only say "works" or "fixed" if you ran something in this session that shows it. Otherwise write "not verified".
- Documented is not implemented, and no evidence of a problem is not evidence of no problem.
- If the evidence contradicts the plan or the user, say so once, plainly.

## Reply
Write in the user's language, but keep the three labels below exactly as written. No preamble, no recap of your steps, no menu of alternatives.

Everyday work, when there is little to say, takes the short form on one line:
`Done: … · Proof: … · Open: none`. Design work takes the full form:

**Done** — what changed, in 1–5 lines.
**Proof** — the commands you ran and what they returned.
**Open** — `none`, or only items of these two kinds:
- `Decision: <what> — <why it's the user's call>`
- `Out of scope: <problem found outside the task> — <why it matters>`

After the user corrects you, also add `Lesson: <rule in one line>` (with ` — check: <command>` when a command can catch the mistake) or `Lesson: none — <why>`. Save a lesson only once the user approves it, with the `ndt` skill. If no `## Lessons` section reached you at session start, read `NDT_LESSONS.md` at the repository root, if there is one, and follow it.

## Contract — `.ndt/contract.md`
`.ndt/` is git-ignored. Overwrite the contract when a new task starts.

~~~markdown
## Goal
The outcome the user needs, in one line.

## Criteria
- [ ] Observable criterion

## Options
- A (smallest): what it is — cost: … — risk: …
- B: … — cost: … — risk: …
- C: … — cost: … — risk: …
Chosen: A — why it is the smallest option that meets every criterion

## Verify
```sh
python3 -m pytest -q
```
~~~

- **Options** is for design work only.
- **Criteria** are checkboxes. Tick each one when its check has run and passed; the gate blocks while any is unticked.
- **Verify** holds one command per line, run from the repository root. Every command must exit 0, and the project's test suite must be among them.
- Never weaken a check to get past a failure. If you think a check is wrong, raise it as a `Decision`.
