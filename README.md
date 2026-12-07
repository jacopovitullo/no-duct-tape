<p align="center">
  <img src="assets/banner.png" alt="No Duct Tape: a plugin for AI coding agents. Better decisions for any AI agent. Real fixes, not quick patches." width="100%">
</p>

<p align="center">
  <a href="https://github.com/jacopovitullo/no-duct-tape/actions/workflows/test.yml"><img src="https://github.com/jacopovitullo/no-duct-tape/actions/workflows/test.yml/badge.svg" alt="test"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="License: MIT"></a>
  <img src="https://img.shields.io/badge/works%20with-Claude%20Code%20%C2%B7%20Codex%20%C2%B7%20AGENTS.md-informational" alt="Works with Claude Code, Codex and AGENTS.md">
</p>

**Your coding agent fixes the root cause, not the symptom.**

Coding agents tend to stop as soon as a task *looks* done. They take the first idea, tape over the symptom, leave a TODO where the hard part was, and close with "there are also these other problems…", which you then pay for in correction rounds.

No Duct Tape makes the agent work like a senior engineer who owns the result. Before starting, it defines what "done" means. On real decisions, it compares options instead of grabbing the first one. It fixes causes, and it can't end its turn until the checks pass.

## Quick start

**Claude Code**
```sh
claude plugin marketplace add jacopovitullo/no-duct-tape
claude plugin install no-duct-tape@no-duct-tape
```

**Codex**
```sh
codex plugin marketplace add jacopovitullo/no-duct-tape
codex plugin add no-duct-tape@no-duct-tape
```
Then run `/hooks` in Codex and trust the two No Duct Tape hooks: Codex asks you to approve plugin hooks once.

That's it. There's nothing to configure, and you keep working the way you already do. Requires `python3` and `git`, which you almost certainly have. For other agents and manual setups, see [Install](docs/install.md).

## What you'll notice

- **A definition of done first.** On any real task, the agent writes a short contract in `.ndt/contract.md` before coding: goal, criteria, and the commands that prove them. It picks up the checks your repo already defines (`pytest`, `npm test`, `cargo test`, `go test`, `make test`…).
- **It can't stop on a red check.** When the agent tries to finish, a stop gate runs those commands. If one fails, the agent gets the failing output and goes back to work.
- **No half-finished work slips through.** The gate catches what the agent added this session: TODOs, stubs, `NotImplementedError`, skipped tests, swallowed errors. The agent must finish them, or explain why under **Open**.
- **Real options on real decisions.** For new features, design choices and stubborn bugs, built-in skills make it compare alternatives and find the actual cause.
- **Short, honest replies.** Every task ends with three blocks:
  ```
  Done  — what changed
  Proof — what was run, and the result
  Open  — what's left or needs your decision
  ```

## Controls: just ask

No config files and no environment variables. Tell the agent what you want:

> "turn no duct tape off in this repo" · "make it stricter" · "go back to normal" · "is no duct tape on?" · "how many times did it stop you this week?" · "which checks does this repo have?"

These requests go through the built-in `ndt` skill. You can also call it directly: `/no-duct-tape:ndt status` in Claude Code, `$ndt status` in Codex.

There are three profiles:

| Profile | Attempts before giving up | Contract required above | Flags |
|---|---|---|---|
| `relaxed` | 3 | 150 changed lines | stubs, skipped tests, swallowed errors |
| `standard` (default) | 5 | 40 changed lines | everything, including TODOs and suppressed checks |
| `strict` | 8 | 10 changed lines | everything |

Every setting can be set per repository or for everywhere. See [Configuration](docs/configuration.md).

## Skills

The agent uses these on its own when the task matches. You can also call them by name:

| Skill | For |
|---|---|
| `design-first` | New features, projects, choices that are hard to undo: at least three real options, a decision, a pre-mortem, and a plan traced to criteria |
| `root-cause` | Bugs and fixes that didn't work: reproduce, competing hypotheses, fix the cause, regression test, sweep for the same bug elsewhere |
| `adversarial-review` | Checkpoints only: two independent reviewers (product and technical), ideally on two different models, who then challenge each other. Modes: before a merge, before a big build, or a full product assessment with a backlog and roadmap. [Details](docs/review.md) |
| `security-lens` | Authentication, input, secrets, sensitive data, AI agents: a quick threat model and tests that prove each protection |
| `ndt` | Turning it on or off, profiles, settings, status, stats |

## How it works

The working standard is a page of rules the agent receives at the start of every session and after each compaction. The stop gate is a script, not a prompt, so the agent can't talk its way past it. The gate only judges work done in the current session: uncommitted work that was already in your repo is left alone. The full mechanics are in [How it works](docs/how-it-works.md).

```mermaid
flowchart LR
    A[Session starts] --> B[Standard loaded<br/>repo snapshot taken]
    B --> C[Agent writes the contract<br/>Goal · Criteria · Verify]
    C --> D[Agent works]
    D --> E{Agent tries to stop}
    E --> F[Stop gate]
    F -->|check fails or<br/>unfinished work| D
    F -->|all clear| G[Done · Proof · Open]
```

## Limits

- **The rules are instructions.** They make good behaviour much more likely, not certain. The stop gate is the enforced part, and it is only as strong as the checks in the contract.
- **The unfinished-work scan is a heuristic.** It raises each line once, and the agent can justify a deliberate TODO.
- **Each task takes a bit longer**, because checks run when the agent stops. The bet is that this costs less than the correction rounds it saves. Ask "how many times did you get stopped this week?" to see what it caught.
- **Codex coverage is partial.** Installation from the marketplace was tested in Codex; full working sessions were tested in Claude Code.

## Docs

- [Install](docs/install.md): Claude Code, Codex, other agents, manual setup, uninstall
- [How it works](docs/how-it-works.md): the standard, the contract, the stop gate, session snapshots
- [Configuration](docs/configuration.md): the `ndt` controls, profiles, settings, stats and privacy
- [Adversarial review](docs/review.md): modes, process and outputs
- [Troubleshooting](docs/troubleshooting.md)

## Development

```sh
python3 -m unittest discover -s tests -v    # the full suite: gate, controls, detection, installer
claude plugin validate .                     # marketplace and plugin manifests
```

The tests create throwaway git repositories and drive the hooks the way Claude Code and Codex do: JSON in on stdin, JSON out on stdout. CI runs them on Linux and macOS. Issues and pull requests are welcome. Keep the standard short, because every line of it is loaded into every session.

## License

[MIT](LICENSE) © 2026 Jacopo Vitullo
