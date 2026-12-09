# Configuration

You don't need to configure anything: the defaults are the `standard` profile. To change something, ask the agent, or run the `ndt` skill directly.

## Ask the agent

| You say | What happens |
|---|---|
| "turn no duct tape off in this repo" / "turn it back on" | `ndt off` / `ndt on` |
| "turn it off everywhere" | `ndt off --global` |
| "make it stricter" / "more relaxed" / "back to normal" | `ndt profile strict` / `relaxed` / `standard` |
| "give up after 3 failed attempts" | `ndt set max_attempts 3` |
| "stop checking your final reply" / "stop flagging debug prints" | `ndt set answer_check off` / `ndt set leftovers off` |
| "don't require options" / "don't require the test suite" | `ndt set design_options off` / `ndt set require_tests off` |
| "stop requiring ticked criteria" | `ndt set require_ticked off` |
| "what can I change?" | `ndt help`: every command and setting, with the value in force here |
| "is it on? what's the current contract?" | `ndt status` |
| "how many times did it stop you this week?" | `ndt stats --days 7` |
| "which checks does this repo have?" | `ndt checks` |
| "yes, save that lesson" | `ndt lesson add "<rule>" --check "<command>"` |
| "save it for every repo" | `ndt lesson add "<rule>" --global` |
| "show the lessons" / "remove lesson 2" | `ndt lessons` / `ndt lesson remove 2` |
| "stop learning from my corrections" | `ndt set lessons off` |

To call it by name:
- **Claude Code:** `/no-duct-tape:ndt status`
- **Codex:** `$ndt status`

Changes apply from the next time the agent stops; there's nothing to restart.

The agent never turns the gate off on its own initiative: both the standard and the skill forbid it.

## Profiles

| Profile | Attempts | Contract above | Options in design work | Test suite in Verify | Unfinished-work patterns |
|---|---|---|---|---|---|
| `relaxed` | 3 | 150 changed lines | not required | not required | stubs, skipped tests, swallowed errors |
| `standard` | 5 | 40 changed lines | required | required | all |
| `strict` | 8 | 10 changed lines | required | required | all |

Two checks are on in **every** profile and change only with an explicit setting:
- the final-reply check (`answer_check`);
- the leftover scan for debug prints and commented-out code (`leftovers`).

## Settings

| Setting | Values | Default |
|---|---|---|
| `enabled` | on / off | on |
| `profile` | relaxed, standard, strict | standard |
| `max_attempts` | a number | from the profile |
| `contract_threshold` | a number of changed lines | from the profile |
| `design_options` | on / off: design work needs `## Options` in the contract | from the profile |
| `require_tests` | on / off: the detected test suite must be in Verify | from the profile |
| `require_ticked` | on / off: every contract criterion must be ticked before the reply | from the profile |
| `answer_check` | on / off: check the final reply | on, in every profile |
| `leftovers` | on / off: flag debug prints and commented-out code | on, in every profile |
| `lessons` | on / off: notice corrections, ask for a lesson, load approved lessons and run their checks | on, in every profile |
| `max_lessons` | how many lessons each lessons file may hold | 20 |
| `verify_timeout` | seconds per check | 300 |
| `verify_budget` | seconds for all checks together | 840 |
| `log` | on / off | on |

### Where settings live

Settings are applied in this order; later ones win:

1. the profile's defaults;
2. `~/.ndt/config.json`, for everywhere (`--global`);
3. `<repo>/.ndt/config.json`, for one repository. This folder is git-ignored, so your settings stay personal;
4. environment variables, useful in CI:

| Variable | Effect |
|---|---|
| `NDT_DISABLE=1` | turns it off |
| `NDT_MAX_ATTEMPTS` | sets `max_attempts` |
| `NDT_CONTRACT_THRESHOLD` | sets `contract_threshold` |
| `NDT_VERIFY_TIMEOUT` | sets `verify_timeout` |
| `NDT_VERIFY_BUDGET` | sets `verify_budget` |
| `NDT_LOG=0` | turns the log off |
| `NDT_HOME` | moves `~/.ndt` somewhere else |

`ndt status` shows the effective profile, and says why the gate is on or off.

## Stats and privacy

Each time the gate evaluates a stop, it adds a line to `~/.ndt/events.jsonl`. A line contains:
- the event type;
- what was caught;
- the size of the change;
- the profile;
- the repository folder name.

When a message of yours reads as a correction, a `correction` line is added too, with the same fields and without your text.

It contains **no code, no prompts and no file contents**, and it never leaves your machine.

Note that the repository folder name can itself be sensitive, for example if it is a client's name. To stop logging, say "turn the log off" (`ndt set log off --global`).

`ndt stats` summarises the log:

```
Stops evaluated with work in progress in the last 7 days: 41
Stops blocked (agent sent back to work): 12
      5  unfinished work caught (TODO, stub, skipped test, swallowed error…)
      6  sent back because a check failed
     29  checks ran and passed
```
*(illustrative numbers)*

It accepts `--days N`, `--here` for the current repository only, and `--repo NAME`.
