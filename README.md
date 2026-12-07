# No Duct Tape

**Your coding agent fixes the root cause, not the symptom. No duct tape.**

[![test](https://github.com/jacopovitullo/no-duct-tape/actions/workflows/test.yml/badge.svg)](https://github.com/jacopovitullo/no-duct-tape/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

A plugin for **Claude Code** and **Codex**, and a set of instructions for any agent that reads `AGENTS.md`. It makes agents work like a senior engineer who is accountable for the result: define what "done" means, compare real options, fix causes, and don't stop until the checks pass.

- [The problem](#the-problem)
- [How it works](#how-it-works)
- [Install](#install)
- [Using it](#using-it)
- [The stop gate in detail](#the-stop-gate-in-detail)
- [Configuration](#configuration)
- [Measure whether it helps](#measure-whether-it-helps)
- [Turn it off or uninstall](#turn-it-off-or-uninstall)
- [Troubleshooting](#troubleshooting)
- [Limits](#limits)
- [Development](#development)

## The problem

Coding agents tend to end a turn as soon as the task *looks* done. They:

- take the first approach that comes to mind instead of the right one;
- tape over the symptom instead of fixing the cause (an empty `catch`, a retry, a special case for the failing input);
- leave a TODO, a stub or a skipped test where the hard part was;
- finish with "I fixed X, but there are also these other problems…", which you then pay for in correction rounds;
- say "done" without having run anything.

Two reviewer agents with strict product and technical briefs, run against a plan written this way, found a large number of gaps and produced a much better plan. No Duct Tape brings that standard into everyday work, without spawning reviewers on every change.

## How it works

| Layer | When it runs | What it does |
|---|---|---|
| **Working standard**<br>`core/STANDARD.md` | Always: loaded at session start, after `/clear` and after compaction | About 650 words of rules: write a definition of done first; weigh at least two options for real decisions; reproduce before fixing; fix the cause; finish in-scope problems instead of listing them; back every claim with evidence; end with **Done / Proof / Open**. |
| **Stop gate**<br>`hooks/ndt_stop.py` | Every time the agent tries to end its turn | A script, not a prompt. Runs the checks the agent declared in `.ndt/contract.md` and sends it back with the failing output. Flags unfinished work in the lines it added. Asks for a contract when a large change has none. |
| **`design-first`** skill | New features, projects, refactors, architecture choices | Frame the problem, at least three structurally different options, a decision with a pre-mortem, criteria and a plan traced to them. |
| **`root-cause`** skill | Bugs, failing tests, a fix that didn't work | Reproduce, competing hypotheses, a check that tells them apart, fix the cause, regression test, sweep for the same bug elsewhere. |
| **`adversarial-review`** skill | Checkpoints only: before a merge, before a big build, a product assessment | Two independent reviewers (product and technical), ideally on two different models, then a cross-review where they challenge each other. Evidence-backed findings, priorities P0–P3, tasks with acceptance criteria. |
| **`security-lens`** skill | Authentication, input, secrets, sensitive data, AI agents, security products | A five-minute threat model, the usual failure points, agent-specific risks such as prompt injection, and tests that prove each protection. |

```mermaid
flowchart LR
    A[Session starts] --> B[Standard loaded<br/>repo snapshot taken]
    B --> C[Agent writes .ndt/contract.md<br/>Goal · Criteria · Verify]
    C --> D[Agent works]
    D --> E{Agent tries to stop}
    E --> F[Stop gate]
    F -->|check fails<br/>or unfinished work| D
    F -->|all clear| G[Reply: Done · Proof · Open]
```

## Install

Requirements: `python3` (3.10 or later) and `git` on the `PATH`. Nothing else: the hooks use only the Python standard library.

### Claude Code

```sh
claude plugin marketplace add jacopovitullo/no-duct-tape
claude plugin install no-duct-tape@no-duct-tape
```

Or inside a session: `/plugin marketplace add jacopovitullo/no-duct-tape`, then `/plugin install no-duct-tape@no-duct-tape`. Start a new session (or run `/reload-plugins`) to load it. Run `/hooks` to confirm the `SessionStart` and `Stop` hooks are there.

### Codex

```sh
codex plugin marketplace add jacopovitullo/no-duct-tape
codex plugin add no-duct-tape@no-duct-tape
```

Then open Codex, run `/hooks` and **trust the two No Duct Tape hooks**. Codex doesn't run plugin hooks until you review them, and asks again after each update.

If the hooks don't appear in `/hooks` in your Codex version, use the manual install, which writes them to `~/.codex/hooks.json` directly:

```sh
git clone https://github.com/jacopovitullo/no-duct-tape && cd no-duct-tape
python3 install.py codex
```

This copies the files to `~/.ndt/dist`, adds the standard to `~/.codex/AGENTS.md` between markers, installs the skills in `~/.agents/skills`, and adds the hooks.

### Any other agent (Cursor, Gemini CLI, Copilot…)

```sh
python3 install.py agents-md path/to/AGENTS.md
```

This adds the working standard. If your agent supports the Agent Skills format (a folder with a `SKILL.md`), copy the folders in `plugins/no-duct-tape/skills/` into its skills directory. The stop gate needs an agent whose stop hook uses the same JSON protocol as Claude Code and Codex.

### Without the plugin system in Claude Code

`python3 install.py claude` sets up the same thing through `~/.claude/CLAUDE.md`, `~/.claude/skills` and `~/.claude/settings.json`. Use either this or the plugin, not both.

`install.py` supports `--dry-run` to show what it would change and `--uninstall` to remove it. It only touches its own entries and leaves the rest of your files as they were.

## Using it

You don't need to change how you work. Ask for what you want; the standard and the gate do the rest.

### The contract

For any task beyond a trivial edit, the agent writes `.ndt/contract.md` before starting:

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

Each line in the Verify block is one command, run from the repository root, and all of them must exit 0. You can write or edit the contract yourself to set the bar: the gate enforces whatever is in it. `.ndt/` is local working state and git-ignores itself, so it never ends up in your commits.

### The reply

Substantive work ends with three short blocks, in your language:

```
**Done** — what changed (files, behaviour)
**Proof** — the commands that were run and their result
**Open** — what's left or needs your decision, or "none"
```

No preamble, no recap of the steps, no list of "we could also".

### Skills

Agents pick skills up on their own when the task matches. You can also call them by name:

| Skill | Claude Code | Codex | Use it for |
|---|---|---|---|
| design-first | `/no-duct-tape:design-first` | `$design-first` | A new feature or project, or a choice that's hard to undo |
| root-cause | `/no-duct-tape:root-cause` | `$root-cause` | A bug, or a fix that didn't work |
| adversarial-review | `/no-duct-tape:adversarial-review` | `$adversarial-review` | A checkpoint review (see below) |
| security-lens | `/no-duct-tape:security-lens` | `$security-lens` | Anything touching auth, input, secrets, data or agents |

### Adversarial review

This is the expensive, thorough one. Use it at checkpoints, not on every change.

| Mode | When | Output |
|---|---|---|
| `diff` | Before merging a significant change | Findings in `.ndt/review.md`, a summary in chat, and a verdict: APPROVE, APPROVE WITH CHANGES or REJECT |
| `plan` | Before implementing a design or plan | Findings, and an updated design |
| `product` | Assessing a whole product or repository | A `ndt-review/` folder with inventory, both reviews, cross-review, scorecard, gap analysis, requirements, backlog, roadmap, dependency graph, quality gates and one implementation prompt per task. Verdict: GO, CONDITIONAL GO, PIVOT or NO-GO |

Example: `/no-duct-tape:adversarial-review product`, or "review this branch before I merge it".

The two reviewers work in isolation first. If the other vendor's CLI is installed, one of them runs on a different model (`codex exec` from Claude Code, or `claude -p` from Codex), so their blind spots are less likely to overlap. Then each reviewer challenges the other's report, and the coordinating agent checks the disputed evidence itself. The review stops before implementing anything and asks for your approval.

## The stop gate in detail

When the agent tries to end its turn, the gate checks the work done **in the current session**. A snapshot taken at session start means uncommitted work that was already in the repo (yours, or another session's) is left alone. Resuming or compacting a session keeps the original snapshot.

1. **Unfinished work** in the lines added this session. Each finding is raised once. The agent then finishes it, or keeps it and explains why under **Open**.

   | Flagged | Examples |
   |---|---|
   | TODO left in code | `TODO`, `FIXME`, `XXX`, `HACK` |
   | Not implemented | `raise NotImplementedError`, `todo!()`, `throw new Error("not implemented")` |
   | Placeholder logic | "placeholder implementation", "temporary fix", "in a real implementation…" |
   | Skipped or focused test | `@pytest.mark.skip`, `it.skip`, `it.only`, `xit`, `t.Skip`, `#[ignore]`, `@Disabled` |
   | Swallowed error | `except: pass`, `catch (e) {}` |
   | Suppressed check | `# type: ignore`, `eslint-disable`, `@ts-ignore`, `# noqa`, `//nolint` |

   Markdown and text files aren't scanned.

2. **Missing definition of done.** If 40 or more lines changed this session and there's no contract, the agent is asked once to write one.

3. **Verification.** The gate runs the Verify commands. If one fails, the agent gets the command, the exit code and the last 60 lines of output as its next instruction, and goes back to work. After 5 failed rounds it is allowed to stop and you get a message saying the check still fails. If the agent removes a check that was failing, that is flagged too.

To stay fast and avoid loops:

- the checks don't run again if nothing changed since the last run;
- a failure that was already reported doesn't block a new, unrelated question;
- any internal error lets the agent stop rather than trapping it.

## Configuration

Set these as environment variables (in Claude Code, also in the `env` block of `settings.json`).

| Setting | Default | Meaning |
|---|---|---|
| `NDT_MAX_ATTEMPTS` | `5` | Failed verification rounds before the gate lets the agent stop and tells you. |
| `NDT_CONTRACT_THRESHOLD` | `40` | Lines changed in a session above which a missing contract is flagged. |
| `NDT_VERIFY_TIMEOUT` | `300` | Seconds allowed per Verify command. |
| `NDT_VERIFY_BUDGET` | `840` | Seconds allowed for all Verify commands together. |
| `NDT_LOG` | `1` | `0` stops writing the event log. |
| `NDT_HOME` | `~/.ndt` | Where the event log, session snapshots and manual-install files live. |
| `NDT_DISABLE` | unset | `1` turns everything off. |

## Measure whether it helps

Each stop that the gate evaluates is logged to `~/.ndt/events.jsonl`. The log records the event type, what was caught, the change size and the repository folder name. It contains no code, prompts or file contents.

```sh
python3 plugins/no-duct-tape/tools/stats.py            # all time
python3 plugins/no-duct-tape/tools/stats.py --days 7   # last week
python3 plugins/no-duct-tape/tools/stats.py --repo api # one repository
```

Illustrative output:

```
Stops evaluated with work in progress: 41
Stops blocked (agent sent back to work): 12
      5  unfinished work caught (TODO, stub, skipped test, swallowed error…)
      6  sent back because a check failed
     29  checks ran and passed
```

The honest test is your own work: compare how many correction rounds a task takes with and without it.

## Turn it off or uninstall

- **One repository:** create an empty `.ndt/off` file in it.
- **One session:** start the agent with `NDT_DISABLE=1`.
- **Claude Code plugin:** `claude plugin uninstall no-duct-tape@no-duct-tape`.
- **Codex plugin:** `codex plugin remove no-duct-tape@no-duct-tape`.
- **Manual installs:** `python3 install.py codex --uninstall` (or `claude`, or `agents-md PATH`). Delete `~/.ndt` to remove the copied files, snapshots and the log.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| Nothing happens when the agent stops | Run `/hooks`. In Codex, trust the hooks. In Claude Code, check the plugin is enabled with `claude plugin list`. |
| `python3: command not found` in the hook output | Install Python 3 or make `python3` available on the `PATH` (on Windows, add an alias). |
| The agent keeps getting sent back | A Verify command keeps failing. Read the output in the block message. If the check itself is wrong or flaky, fix the contract, or lower `NDT_MAX_ATTEMPTS`. |
| Stopping feels slow | The Verify block runs a slow suite. Put targeted, fast checks in it, such as the tests for the module being changed. |
| A legitimate line gets flagged | Expected occasionally: the scan is a heuristic and raises each line once. The agent explains it under **Open** and the gate lets it stop. |
| Rules seem forgotten late in a long session | The standard is reloaded after compaction. If you need it immediately, run `/clear` or start a new session. |

## Limits

- The standard and the skills are instructions. They make good behaviour much more likely, not certain, especially late in long sessions.
- The stop gate is the enforced part, and it only enforces what is in the Verify block. Weak checks give weak guarantees.
- The unfinished-work scan is a heuristic: it can miss things and it can flag legitimate lines.
- Each task takes somewhat longer, because checks run at every stop where something changed. The bet is that this costs less than the correction rounds it removes. The stats tell you whether that holds for you.
- Codex was tested up to installation from the marketplace. The hooks use the stop-hook protocol documented by both tools. End-to-end runs were done in Claude Code.

## Development

```sh
python3 -m unittest discover -s tests -v    # 43 tests
claude plugin validate .                     # marketplace and plugin manifests
```

The tests create throwaway git repositories and drive the hooks exactly as Claude Code and Codex do, through JSON on stdin and stdout. They cover the gate, session snapshots, the installer and the stats. CI runs them on Linux and macOS with Python 3.10 and 3.13.

End-to-end runs in Claude Code confirmed that:
- the agent wrote its own contract and the gate ran the tests on stop;
- a deliberately added TODO was caught and moved to **Open**;
- a new session in a repo with leftover uncommitted work was not blocked.

```
.
├── .claude-plugin/marketplace.json     Claude Code marketplace
├── .agents/plugins/marketplace.json    Codex marketplace
├── install.py                          manual installer (Codex CLI, Claude Code, AGENTS.md)
├── tests/
└── plugins/no-duct-tape/
    ├── core/STANDARD.md                the working standard
    ├── hooks/                          hooks.json, ndt_session.py, ndt_stop.py
    ├── skills/                         design-first, root-cause, adversarial-review, security-lens
    ├── tools/stats.py
    ├── .claude-plugin/plugin.json      Claude Code manifest
    └── .codex-plugin/plugin.json       Codex manifest
```

Issues and pull requests are welcome. Keep the standard short: every line in it is loaded into every session.

## License

[MIT](LICENSE) © 2026 Jacopo Vitullo
