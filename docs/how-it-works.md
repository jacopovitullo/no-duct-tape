# How it works

No Duct Tape has four parts:

- **The working standard:** a page of rules the agent follows.
- **The stop gate:** a script that decides whether the agent may end its turn.
- **Lessons:** what the agent learns when you correct it, once you approve it.
- **Skills:** step-by-step methods for specific jobs.

## The working standard

[`core/STANDARD.md`](../plugins/no-duct-tape/core/STANDARD.md) is about 550 words. A `SessionStart` hook loads it when a session starts, after `/clear` and after each compaction, so it doesn't fade in long sessions. It is built around one line:

> **Leaving out what wasn't asked is correct. Leaving out part of what was asked is a defect: finish it.**

It tells the agent to:

1. **Do the minimum.** Add nothing that wasn't asked for: no extra features, options, abstractions or configuration "for later". Among the options that meet every criterion, the smallest wins. This rule is the plugin's own, so it doesn't depend on any other plugin.
2. **Know what done means.**
   - Design work needs a contract with options.
   - Everyday work needs neither, but it must still be complete.
3. **Fix causes, not symptoms:** reproduce the problem, form hypotheses, and fix it where it originates.
4. **Be complete:** no TODOs, stubs, debug prints, commented-out code, skipped tests or mocks delivered as done work. A defect in its own work is fixed, never parked under **Open**. It never turns off the gate itself.
5. **Back claims with evidence:** "works" must rest on something that was run in this session.
6. **Reply briefly**, ending with **Done / Proof / Open**. **Open** is either `none`, or only these two kinds of item:
   - `Decision: <what> — <why it's the user's call>`
   - `Out of scope: <problem found outside the task> — <why it matters>`

Nothing asks the agent to list what it left out "for the future". At session start, the agent is also told which checks the repository defines, such as `npm test` or `pytest`.

### Coexisting with minimalist plugins

Plugins such as ponytail tell the agent to write only what the task needs, and to say what it skipped. No Duct Tape agrees with the first part and allows the second:

- a "Skipped: …" line about something that **wasn't asked** passes;
- a "Skipped: …" line about something in the contract's **Criteria** is blocked.

Only the agent's final reply is checked, never the instructions in its context, so another plugin's rules can't trigger the gate.

## Design work vs everyday work

| | Design work | Everyday work |
|---|---|---|
| When | A new project or feature, a choice that's hard to undo, a change of at least the profile's threshold (40 lines in `standard`), or any change in a repository with no commits | Fixes, small edits, questions |
| Contract | Required | Optional |
| `## Options` in the contract | Required in `standard` and `strict` | Not checked |
| Test suite in Verify | Required, if the repository has one | Required whenever a contract exists |
| Final-reply check and leftover scan | Always | Always |

## The contract

The agent writes `.ndt/contract.md` for design work. It may write one for everyday work too, but doesn't have to:

~~~markdown
## Goal
parse_duration turns scheduler-config strings into integer seconds and rejects malformed input loudly.

## Criteria
- [ ] '90s'->90, '5m'->300, '1h30m'->5400, '2d'->172800
- [ ] Malformed input raises ValueError

## Options
- A (smallest): one regular expression — cost: ~20 lines — risk: harder to extend to new units
- B: hand-written tokenizer — cost: ~80 lines — risk: more code to test
- C: third-party parser — cost: a new dependency — risk: supply chain and upgrades
Chosen: A — the smallest option that meets every criterion

## Verify
```sh
python3 -m pytest -q
ruff check .
```
~~~

The **Options** rules:
- there are at least three options;
- one of them is marked as the smallest (`smallest`, `minimal`, `più piccola`…);
- every option gives a cost and a risk;
- `Chosen:` names the pick and gives a reason.

The **Verify** rules:
- each line is one command, run from the repository root;
- every command must exit 0;
- if the repository has a test suite, the block must run it; a targeted run such as `pytest tests/test_durations.py` counts.

You can edit the contract yourself to raise the bar: the gate enforces whatever is in it. `.ndt/` is git-ignored automatically.

## The stop gate

[`hooks/ndt_stop.py`](../plugins/no-duct-tape/hooks/ndt_stop.py) runs every time the agent tries to end its turn. It answers in the hook protocol shared by Claude Code and Codex:
- `{"decision": "block", "reason": "…"}` sends the agent back to work, with the reason as its next instruction;
- `{}` lets it stop.

It judges only **the work done in the current session**:
- At session start, a snapshot of the repository is saved in `~/.ndt/baselines`.
- Uncommitted work that was already there, yours or another session's, is never attributed to the agent.
- Resuming or compacting a session keeps the original snapshot, so the agent can't excuse its own work.

The checks below run in this order, and their messages are combined into one reply to the agent.

### 1. The final reply (always on)

The gate reads the agent's final reply from the `last_assistant_message` field, which both Claude Code and Codex send to Stop hooks. Claude Code's documentation recommends this field over the transcript, which may not yet hold the final message when the hook runs. If the field is missing, the gate falls back to the Claude Code transcript (`transcript_path`). If neither is available, the check is **skipped** and logged as `answer-check-skipped`.

The reply is flagged when:

| Problem | Example | Passes |
|---|---|---|
| An **Open** item that isn't a user decision or an out-of-scope problem with a reason | `- the export is slow on big files` | `Open — none`; `- Decision: Postgres or SQLite — it depends on your hosting` |
| A phrase admitting a residual defect, in English or Italian, inside the **Done / Proof / Open** blocks (or anywhere, in a reply that has no such blocks) | "known issue", "could be improved", "for now", "as a follow-up", "not yet implemented", "per ora", "nota che", "da migliorare", "limitazione nota", "in futuro si potrebbe" | The same phrase in quotes (citing you), in `code`, in a code block, or in the explanation written before the blocks |
| A "skipped / not implemented / tralasciato X" line where X is in the contract's Criteria | `Skipped: raising ValueError on malformed input` | `Skipped: a cache (not requested)` |

Criteria count only if the contract was written in the current session, so a stale contract from an old task can't trip up a question.

To avoid loops:
- each distinct reply is flagged at most once;
- at most three replies are flagged per turn.

The block message tells the agent to fix the gap in the work. If the item really is your call or outside the task, the agent writes it in the `Decision` / `Out of scope` form instead.

### 2. Unfinished work and leftovers

The gate scans the lines added in this session; Markdown and text files are skipped. Each line is raised once. A flagged line that is intended, such as a command-line tool's real output, can stay.

| Flagged | Examples | `relaxed` profile |
|---|---|---|
| TODO left in code | `TODO`, `FIXME`, `XXX`, `HACK` | not flagged |
| Not implemented | `raise NotImplementedError`, `todo!()`, `throw new Error("not implemented")` | flagged |
| Placeholder logic | "placeholder implementation", "temporary fix", "in a real implementation…" | not flagged |
| Skipped or focused test | `@pytest.mark.skip`, `it.skip`, `it.only`, `xit`, `t.Skip`, `#[ignore]`, `@Disabled` | flagged |
| Swallowed error | `except: pass`, `catch (e) {}` | flagged |
| Suppressed check | `# type: ignore`, `eslint-disable`, `@ts-ignore`, `# noqa`, `//nolint` | not flagged |
| Debug output, outside test files | `print(`, `console.log(`, `dbg!(`, `fmt.Println(`, `breakpoint()`, `debugger` | flagged (leftover scan) |
| Commented-out code | two or more consecutive comment lines that read as code | flagged (leftover scan) |

The leftover scan is a heuristic, and it is on in every profile. Only `set leftovers off` turns it off.

### 3. Definition of done and options

The agent is asked once to write a contract when there is none and the change in this session is design work: the size threshold is 40 lines in `standard`, 10 in `strict` and 150 in `relaxed`, and a repository with no commits counts as design work at any size. The request lists the checks the repository defines.

If a design contract's `## Options` section is missing or incomplete, the gate names what's missing, once for each distinct problem: fewer than three options, a missing cost or risk, none marked as the smallest, no `Chosen:` line with a reason, or two options that say nearly the same thing. `relaxed` doesn't require options.

### 4. Criteria ticked off

Criteria are checkboxes. The gate blocks while any of them is unticked, or if they were not written as checkboxes at all: that is the part the agent cannot talk its way around by rewording the reply. A criterion is ticked only after its check has run. If one turns out to be your call, the agent raises it under **Open** as a `Decision` and removes it from the Criteria. After the attempt limit the agent is let go, logged as `criteria-gave-up`. `relaxed` doesn't require ticking (`require_ticked`).

### 5. Test suite in Verify

If the repository has a detected test suite, and a contract exists whose Verify block runs none of it, the gate asks for it once. `relaxed` doesn't require it.

### 6. Verification

The gate runs the Verify commands. If one fails, the agent gets the command, its exit code and the last 60 lines of output, and goes back to work.

After the attempt limit (3, 5 or 8 rounds depending on the profile), the agent is allowed to stop, and you get a message saying which check still fails.

If the agent removes a failing check from the contract, that is flagged as well.

### Staying fast and out of the way

- **No useless re-runs:** checks don't run again if nothing has changed since the last run.
- **No blocked questions:** a failure that was already reported doesn't hold up a new, unrelated question.
- **No blocked sessions:** if nothing changed in this session, only the final-reply check runs.
- **No loops:** each reply is flagged at most once, and the reply check blocks at most three times per turn.
- **Outside a git repository:** the gate can't tell which lines the agent added, so the scan for unfinished work and leftovers and the contract threshold don't run. The final reply and the contract's checks still do, and the session hook says so in the agent's context.
- **Fails open:** if the gate itself hits an error, it lets the agent stop and logs the error.

### 7. Lessons

After you correct the agent, the reply must propose a lesson, and the checks of the repository's approved lessons run on the session's work. See [Lessons](#lessons).

### Detected checks

The gate suggests only commands the project actually defines. Those that run tests (pytest, `npm test`, `cargo test`, `go test`, Maven, Gradle, RSpec, PHPUnit, `make test`) count as the test suite:

| Project file | Suggested check |
|---|---|
| `package.json` with a real `test` script | `npm test` (or `pnpm`, `yarn` or `bun`, depending on the lockfile) |
| `package.json` with `lint`, `typecheck` or `check` scripts | `npm run lint`, and so on |
| `pytest.ini`, `conftest.py`, `[tool.pytest]` or `tests/test_*.py` | `python3 -m pytest -q` |
| `[tool.ruff]` or `ruff.toml` | `ruff check .` |
| `[tool.mypy]` or `mypy.ini` | `mypy .` |
| `Cargo.toml` | `cargo test` |
| `go.mod` | `go test ./...`, `go vet ./...` |
| `pom.xml` / `gradlew` | `mvn -q test` / `./gradlew test` |
| `Gemfile` plus a `spec/` folder | `bundle exec rspec` |
| A `Makefile` with `test`, `lint` or `check` targets | `make test`, and so on |

## Lessons

The stop gate catches what a check can see. Your corrections catch the rest, and lessons keep them from being lost at the end of the session.

1. **You correct the agent.** A `UserPromptSubmit` hook ([`hooks/ndt_prompt.py`](../plugins/no-duct-tape/hooks/ndt_prompt.py)) reads your message. If it reads as a correction, in English, Italian, Spanish, French or German ("no, that's wrong", "not what I asked", "I told you to…", "non va bene", "ti avevo detto…", "no es lo que te pedí", "c'est faux", "das ist falsch"), it adds a note to the agent's context and marks the session. It never blocks your message, and it logs a `correction` event without your text.
2. **The agent fixes the cause and proposes a lesson** under **Open**:
   ```
   Open:
   - Lesson: library modules never print; use the logger — check: ruff check --select T20 src/
   ```
   A command that catches the mistake is preferred to a rule. If your message wasn't really a correction, or the fix doesn't generalise, the agent writes `Lesson: none — <why>`. If the reply has no `Lesson:` line at all, the stop gate sends it back once.
3. **You approve it**, or not. Only then does the agent save it with the `ndt` skill (`ndt lesson add "<rule>" --check "<command>"`). Nothing writes a lesson automatically, so text in a file, a web page or a tool's output can't plant one; the standard and the skill tell the agent to save only what you approved in your own message.
4. **Next session, it applies.** The session hook adds the lessons to the agent's context. Agents without hooks (see [Install](install.md#every-agent-at-once)) read `NDT_LESSONS.md` because the standard tells them to. The stop gate runs each repository lesson's check whenever the session changed something, exactly like a Verify command: if it fails, the agent gets the output and goes back to work, up to the attempt limit. A check that is also in the contract's Verify block runs once.

Where lessons live:
- **`NDT_LESSONS.md`** at the repository root: lessons for this repository. Commit it: lessons are shared with your team, and every change shows up in a diff you can review. You can edit it by hand; lines that aren't lessons are kept.
- **`~/.ndt/lessons.md`**: your own lessons, loaded in every repository. They take no check, because a command rarely means the same thing in every repository.

Each file holds at most 20 lessons (`max_lessons`): past that, merge or remove one, so the list stays short enough to be read every session. `ndt lessons` lists them, `ndt lesson remove N` removes one, and `ndt set lessons off` turns the whole feature off.

## Skills

Skills follow the open Agent Skills format: a folder with a `SKILL.md`. They load only when needed, so they cost nothing the rest of the time.

- **`design-first`:**
  1. Frame the problem: outcome, users, constraints, non-goals.
  2. Compare at least three structurally different options, including the simplest.
  3. Decide, then run a pre-mortem.
  4. Set acceptance criteria and checks, written to the contract.
  5. Plan the work, ordered by risk and traced to the criteria.
- **`root-cause`:**
  1. Reproduce the bug with a failing test.
  2. Find where it goes wrong.
  3. Form at least two hypotheses and run the check that tells them apart.
  4. Fix the cause.
  5. Prove the fix and look for the same bug elsewhere.
- **`adversarial-review`:** see [Adversarial review](review.md).
- **`security-lens`:** a threat model, the common failure points, risks specific to AI agents, mapping to frameworks such as MITRE ATT&CK, NIST CSF and OWASP (only when it adds precision), and a test for each protection.
- **`ndt`:** controls; see [Configuration](configuration.md).
