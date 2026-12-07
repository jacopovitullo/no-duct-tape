---
name: root-cause
description: Find and fix the root cause of a bug, failing test or unexpected behaviour instead of patching the symptom. Use when something is broken, a first fix didn't work, a test fails for unclear reasons, or behaviour differs between environments.
---

# Root cause

A fix is done when you can explain why the bug happened, show it failing before and passing after, and have checked where else the same cause lives.

## 1. Reproduce
- Get the exact failure: command, input, environment, full error and stack trace. Read the actual output; don't paraphrase it from memory.
- Make it reproducible with the smallest command or test you can. If there is no test that fails, write one now and watch it fail. That test is your proof later.
- If you cannot reproduce it, say so, and gather evidence (logs, versions, config, data) before changing code. Don't fix what you can't see.

## 2. Locate
- Narrow down where good becomes bad: bisect inputs, add temporary logging, inspect intermediate values, use `git bisect` or `git log -p` on the suspect area when it used to work.
- Read the code on the failing path end to end, including the callers and the data it receives, not only the line in the stack trace.

## 3. Hypothesise
Write at least two causes that would each explain everything you observed. For each, name the observation that would rule it out. Run the check that separates them. Repeat until one cause explains all the evidence, including the parts that seemed unrelated.

Typical causes worth considering: wrong assumption about input shape or encoding; state shared between calls, tests or threads; ordering and timing; environment or version difference; caching; off-by-one or boundary values; error swallowed earlier so the failure shows up later; the test itself being wrong.

## 4. Fix the cause
- Change the code where the wrong behaviour originates, not where it surfaces.
- These are not fixes: catching and ignoring the error, retrying until it passes, special-casing the failing value, loosening a type or validation, raising a timeout, skipping or editing the test to match the wrong behaviour.
- If the right fix is large or risky, don't ship a mitigation in its place: stop and put the choice to the user as `Decision: <options> — <why it's their call>`.

## 5. Prove it and sweep
- Run the reproducing test (now passing) and the surrounding suite (no regressions).
- Search for the same pattern elsewhere (same function used the same way, same assumption, copy-pasted code) and fix or list each occurrence.
- Remove temporary logging.
- Keep the regression test.

## Output
**Done**: the cause in one or two sentences, and the fix. **Proof**: failing-then-passing test and the suite result. **Open**: `none`, or `Out of scope:` occurrences of the same cause outside the task, each with why it matters.
