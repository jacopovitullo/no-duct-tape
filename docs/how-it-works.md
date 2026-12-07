# How it works

No Duct Tape has three parts:

- **The working standard:** a page of rules the agent follows.
- **The stop gate:** a script that decides whether the agent may end its turn.
- **Skills:** step-by-step methods for specific jobs.

## The working standard

[`core/STANDARD.md`](../plugins/no-duct-tape/core/STANDARD.md) is about 700 words. A `SessionStart` hook loads it when a session starts, after `/clear` and after each compaction, so it doesn't fade in long sessions. It tells the agent to:

1. **Define done before starting:** the real goal, observable criteria, and the commands that prove them.
2. **Not stop at the first idea:** at least two real options for any non-trivial decision, and the simplest one that fully works.
3. **Fix causes, not symptoms:** reproduce, form hypotheses, fix the origin, then look for the same bug elsewhere.
4. **Finish the job:** fix in-scope problems instead of listing them. No TODOs, stubs, skipped tests or mocks delivered as done work. Never turn off the gate itself.
5. **Back claims with evidence:** "works" must rest on something that was run; when unsure, give a confidence level.
6. **Reply briefly:** in your language, ending with **Done / Proof / Open**.

At session start, the agent is also told which checks the repository defines, such as `npm test` or `pytest`, so it can write the contract straight away.

## The contract

For any non-trivial task, the agent writes `.ndt/contract.md`:

~~~markdown
## Goal
parse_duration turns scheduler-config strings into integer seconds and rejects malformed input loudly.

## Criteria
- [ ] '90s'->90, '5m'->300, '1h30m'->5400, '2d'->172800
- [ ] Malformed input raises ValueError

## Verify
```sh
python3 -m pytest -q
ruff check .
```
~~~

How the Verify block works:
- Each line in it is one command, run from the repository root.
- Every command must exit with code 0.
- You can edit the contract yourself to raise the bar: the gate enforces whatever is in it.
- `.ndt/` is git-ignored automatically.

## The stop gate

[`hooks/ndt_stop.py`](../plugins/no-duct-tape/hooks/ndt_stop.py) runs every time the agent tries to end its turn. It answers in the hook protocol shared by Claude Code and Codex:
- `{"decision": "block", "reason": "…"}` sends the agent back to work, with the reason as its next instruction;
- `{}` lets it stop.

It judges only **the work done in the current session**. At session start, a snapshot of the repository is saved in `~/.ndt/baselines`. Uncommitted work that was already there, yours or another session's, is never attributed to the agent. Resuming or compacting a session keeps the original snapshot, so the agent can't excuse its own work.

### 1. Unfinished work

The gate scans the lines added in this session; Markdown and text files are skipped. Each finding is raised once: the agent finishes the work, or keeps it and explains why under **Open**.

| Flagged | Examples | `relaxed` profile |
|---|---|---|
| TODO left in code | `TODO`, `FIXME`, `XXX`, `HACK` | not flagged |
| Not implemented | `raise NotImplementedError`, `todo!()`, `throw new Error("not implemented")` | flagged |
| Placeholder logic | "placeholder implementation", "temporary fix", "in a real implementation…" | not flagged |
| Skipped or focused test | `@pytest.mark.skip`, `it.skip`, `it.only`, `xit`, `t.Skip`, `#[ignore]`, `@Disabled` | flagged |
| Swallowed error | `except: pass`, `catch (e) {}` | flagged |
| Suppressed check | `# type: ignore`, `eslint-disable`, `@ts-ignore`, `# noqa`, `//nolint` | not flagged |

### 2. Missing definition of done

The agent is asked once to write a contract when there is none and the change in this session reaches a size threshold: 40 lines in `standard`, 10 in `strict`, 150 in `relaxed`. The request includes the checks the repository defines.

### 3. Verification

The gate runs the Verify commands. If one fails, the agent gets the command, its exit code and the last 60 lines of output, and goes back to work.

After the attempt limit (3, 5 or 8 rounds depending on the profile), the agent is allowed to stop, and you get a message saying which check still fails.

If the agent removes a failing check from the contract, that is flagged as well.

### Staying fast and out of the way

- **No useless re-runs:** checks don't run again if nothing has changed since the last run.
- **No blocked questions:** a failure that was already reported doesn't hold up a new, unrelated question.
- **No blocked sessions:** if nothing changed in this session, the gate does nothing.
- **Fails open:** if the gate itself hits an error, it lets the agent stop and logs the error.

### Detected checks

The gate suggests only commands the project actually defines:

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
