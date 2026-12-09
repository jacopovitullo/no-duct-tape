<p align="center">
  <img src="assets/banner.png" alt="No Duct Tape: a plugin for AI coding agents. Better decisions for any AI agent. Real fixes, not quick patches." width="100%">
</p>

<p align="center">
  <a href="https://github.com/jacopovitullo/no-duct-tape/actions/workflows/test.yml"><img src="https://github.com/jacopovitullo/no-duct-tape/actions/workflows/test.yml/badge.svg" alt="test"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="License: MIT"></a>
  <img src="https://img.shields.io/badge/works%20with-Claude%20Code%20%C2%B7%20Codex%20%C2%B7%20AGENTS.md-informational" alt="Works with Claude Code, Codex and AGENTS.md">
</p>

**Your coding agent fixes the root cause, not the symptom.**

<p align="center">
  <img src="assets/demo.gif" alt="Demo: the agent says done with a gap left 'for now' and a failing test; the No Duct Tape stop gate sends it back; it fixes the cause and ends with Done, Proof and Open: none." width="100%">
  <br><sub>Illustrative session. The stop gate's message is the hook's real output for this change.</sub>
</p>


Coding agents tend to stop as soon as a task *looks* done. They take the first idea, tape over the symptom, leave a TODO where the hard part was, and close with "there are also these other problems…", which you then pay for in correction rounds.

No Duct Tape makes the agent deliver **the minimum that completely does what was asked**. The line it draws:

> Leaving out what wasn't asked is correct. Leaving out part of what was asked is a defect: finish it.

On real design decisions it compares options before coding and picks the smallest one that meets every criterion. It fixes causes, not symptoms. And it can't end its turn while a check fails or its reply admits unfinished work.

When you correct it anyway, the correction isn't lost: it becomes a lesson you approve, loaded in every later session and, when a command can catch the mistake, enforced by the same gate.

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
Then run `/hooks` in Codex and trust the three No Duct Tape hooks: Codex asks you to approve plugin hooks once.

**Every agent on your machine at once**
```sh
git clone https://github.com/jacopovitullo/no-duct-tape && cd no-duct-tape
python3 install.py all
```
It finds Claude Code, Codex, Gemini CLI, GitHub Copilot CLI, OpenCode, Cursor and Windsurf, and sets each one up globally. Claude Code and Codex get the full setup, stop gate included, unless the plugin is already there. The others get the working standard and the skills, without the stop gate. `python3 install.py all --uninstall` removes it all.

That's it. There's nothing to configure, and you keep working the way you already do. Requires `python3` and `git`, which you almost certainly have. For single agents and manual setups, see [Install](docs/install.md).

## Design work vs everyday work

| | **Design work** | **Everyday work** |
|---|---|---|
| What counts | A new project or feature, a choice that's hard to undo, a change over the profile's size threshold, any work in a repository with no commits yet | Fixes, small edits, questions about the code |
| Contract (`.ndt/contract.md`) | Required: goal, criteria, the commands that prove them | Not required |
| Options | At least three in the contract, the smallest among them, one line each with cost and risk, and `Chosen:` with the reason | Not required |
| Test suite in Verify | Required when the repository has one | Required whenever there is a contract |
| Final reply checked | Yes | Yes, always |
| Leftovers flagged (TODOs, stubs, debug prints, commented-out code, skipped tests) | Yes | Yes, always |

## What you'll notice

- **A criterion that isn't ticked means it isn't done.** The contract's criteria are checkboxes, and the gate won't let the agent finish while one is unticked. This is the part no rewording gets past.
- **It can't stop on a red check.** When the agent tries to finish, a stop gate runs the contract's checks, including the test suite your repo already defines (`pytest`, `npm test`, `cargo test`, `go test`, `make test`…). If one fails, the agent gets the failing output and goes back to work.
- **No "done, but…".** Every final reply is checked, in English and Italian, for:
  - phrases that admit a gap ("for now", "known issue", "could be improved", "as a follow-up", "per ora", "limitazione nota"…);
  - **Open** items that are really defects;
  - "skipped" lines about something the contract required.

  Each reply is flagged at most once, and the agent must fix the gap, not reword it.
- **No leftovers.** The gate checks the lines added this session for TODOs, stubs, `NotImplementedError`, skipped tests, swallowed errors, debug prints outside tests, and commented-out code blocks. These checks are heuristic: they can occasionally flag a legitimate line, and they raise each line only once.
- **It learns from your "no".** When you correct the agent, in English, Italian, Spanish, French or German ("no, that's not what I asked", "ti avevo detto…", "c'est faux"), it fixes the cause and proposes one lesson under **Open**, ideally with a command that catches the mistake. Nothing is saved until you approve it. Approved lessons go in `NDT_LESSONS.md`, versioned with your code, and are loaded every session; the stop gate runs their checks, so a lesson with a check is enforced, not just remembered. See [Lessons](docs/how-it-works.md#lessons).
- **Nothing extra.** No features, options or abstractions nobody asked for. It coexists with minimalist plugins such as ponytail: listing what wasn't asked is fine, but leaving out what was asked is not.
- **Short, honest replies.** Every task ends with three blocks:
  ```
  Done  — what changed
  Proof — what was run, and the result
  Open  — none, or only: Decision: … — why it's your call / Out of scope: … — why it matters
          (after a correction, also Lesson: … or Lesson: none — why)
  ```

## Controls: just ask

No config files and no environment variables. Tell the agent what you want:

> "turn no duct tape off in this repo" · "make it stricter" · "go back to normal" · "is no duct tape on?" · "how many times did it stop you this week?" · "which checks does this repo have?" · "yes, save that lesson" · "show the lessons"

These requests go through the built-in `ndt` skill. You can also call it directly: `/no-duct-tape:ndt status` in Claude Code, `$ndt status` in Codex.

There are three profiles:

| Profile | Attempts before giving up | Contract required above | Options and test suite required | Unfinished-work patterns |
|---|---|---|---|---|
| `relaxed` | 3 | 150 changed lines | no | stubs, skipped tests, swallowed errors |
| `standard` (default) | 5 | 40 changed lines | yes | all, including TODOs and suppressed checks |
| `strict` | 8 | 10 changed lines | yes | all |

The final-reply check and the leftover scan are on in every profile. Only an explicit "turn off the reply check" or "stop flagging debug prints" turns them off. Every setting can be set per repository or for everywhere. See [Configuration](docs/configuration.md).

## Skills

The agent uses these on its own when the task matches. You can also call them by name:

| Skill | For |
|---|---|
| `design-first` | New features, projects, choices that are hard to undo: at least three real options, a decision, a pre-mortem, and a plan traced to criteria |
| `root-cause` | Bugs and fixes that didn't work: reproduce, competing hypotheses, fix the cause, regression test, sweep for the same bug elsewhere |
| `adversarial-review` | Checkpoints only: two independent reviewers (product and technical), ideally on two different models, who then challenge each other. Modes: before a merge, before a big build, or a full product assessment with a backlog and roadmap. [Details](docs/review.md) |
| `security-lens` | Authentication, input, secrets, sensitive data, AI agents: a quick threat model and tests that prove each protection |
| `ndt` | Turning it on or off, profiles, settings, status, stats, and saving, listing or removing lessons |

## How it works

The working standard is a page of rules the agent receives at the start of every session and after each compaction. The stop gate is a script, not a prompt, so the agent can't talk its way past it. The gate only judges work done in the current session: uncommitted work that was already in your repo is left alone. When you correct the agent, a third hook notices it, and the lessons you approve are loaded at the next session start and checked by the gate. The full mechanics are in [How it works](docs/how-it-works.md).

```mermaid
flowchart LR
    A[Session starts] --> B[Standard loaded<br/>repo snapshot taken]
    B -->|design work| C[Contract<br/>Goal · Criteria · Options · Verify]
    B -->|everyday work| D
    C --> D[Agent works]
    D --> E{Agent tries to stop}
    E --> F[Stop gate]
    F -->|failing check, leftovers<br/>or a 'done, but…' reply| D
    F -->|all clear| G[Done · Proof · Open]
    G -->|you correct it| H[Lesson proposed]
    H -->|you approve| I[NDT_LESSONS.md]
    I -.->|loaded next session| B
    I -.->|its checks run| F
```

## Limits

- **The rules are instructions.** They make good behaviour much more likely, not certain. The stop gate is the enforced part, and it is only as strong as the checks in the contract.
- **The scans are heuristics.** Both the leftover scan and the final-reply check can miss things or flag a legitimate line. Each is raised once: an intended `print` in a command-line tool, or a phrase quoted from you, doesn't hold the agent back. Text in quotes and code blocks is never read as a claim.
- **The reply check needs the agent's final message.** Claude Code and Codex both send it to the hook. If an agent doesn't, the check is skipped and the skip is logged.
- **Each task takes a bit longer**, because checks run when the agent stops. The bet is that this costs less than the correction rounds it saves. Ask "how many times did you get stopped this week?" to see what it caught.
- **Corrections are spotted by phrasing, in five languages** (English, Italian, Spanish, French, German). A plain "no" that answers one of the agent's questions can read as a correction; the agent then answers `Lesson: none`, and it is asked only once. A correction worded unusually, or in another language, can be missed: the agent still follows the rule to propose a lesson, but nothing checks that it does. The final-reply check reads English and Italian only.
- **Only Claude Code and Codex have the stop gate.** With `install.py all`, Gemini CLI, Copilot CLI, OpenCode, Cursor and Windsurf get the standard and the skills, which are instructions only. They read `NDT_LESSONS.md` because the standard tells them to, and nothing runs the lessons' checks.
- **Codex coverage is partial.** Installation from the marketplace was tested in Codex; full working sessions were tested in Claude Code.
- **The other agents' setups follow their documentation.** The installer is tested on a throwaway home folder, not inside live Gemini CLI, Copilot CLI, OpenCode, Cursor or Windsurf sessions.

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
