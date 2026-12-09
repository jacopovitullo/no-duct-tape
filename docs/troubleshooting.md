# Troubleshooting

Start with "is no duct tape on?" (`ndt status`). It tells you whether the gate is active, which profile is set and why, and what the last check returned.

| Symptom | Cause and fix |
|---|---|
| Nothing happens when the agent stops | Run `/hooks`. In Codex, trust the No Duct Tape hooks. In Claude Code, check the plugin is enabled with `claude plugin list`. |
| `python3: command not found` in the hook output | Install Python 3.10 or later, or make `python3` available on the `PATH` (on Windows, add an alias). |
| The agent keeps getting sent back | A Verify command keeps failing; the block message shows its output. If the check itself is wrong or flaky, fix the contract. To be stopped less often, switch to the relaxed profile or lower `max_attempts`. |
| Stopping feels slow | The Verify block runs a slow suite. Ask for targeted checks, such as the tests of the module being changed, or raise `verify_timeout`. |
| A legitimate line gets flagged | Expected now and then: the scan is a heuristic and raises each line once, so the agent can keep the line and the gate lets it stop. In the `relaxed` profile, TODOs and suppressions aren't flagged at all. |
| A reply gets sent back for a phrase like "for now" or an **Open** item | The final-reply check found wording that admits unfinished work, or an Open item that isn't a `Decision:` or `Out of scope:` with a reason. The agent should fix the gap; if the phrase was harmless, rewording is enough. Each reply is flagged once, and at most three times per turn. To turn the check off: `ndt set answer_check off`. |
| The agent is asked for a lesson after a plain "no" that wasn't a correction | Corrections are spotted by phrasing. The agent answers `Lesson: none — <why>` and is asked only once. To turn lessons off: `ndt set lessons off`. |
| A lesson's check blocks work it shouldn't | Tell the agent; it raises it as a `Decision` rather than editing the lesson. Fix or remove the lesson in `NDT_LESSONS.md`, or run `ndt lesson remove N`. |
| An intended `print` or commented line is flagged | The leftover scan is heuristic and raises each line once, so the agent can keep it. To turn the scan off: `ndt set leftovers off`. |
| It asks for options or for the test suite | It treats the change as design work (over the size threshold, or a repository with no commits). Use the relaxed profile, or `ndt set design_options off` / `ndt set require_tests off`. |
| It asks for a contract on small edits | It counts lines changed in this session. Raise the threshold (`ndt set contract_threshold 100`) or use the relaxed profile. |
| The gate is off and you don't know why | `ndt status` shows the reason: `NDT_DISABLE=1`, a repository setting, a global setting, or an old `.ndt/off` file. |
| The rules seem forgotten late in a long session | The standard is reloaded after every compaction. To reload it now, run `/clear` or start a new session. |
| The hooks run twice | You installed both the plugin and the manual setup. Remove one: `python3 install.py claude --uninstall` (or `codex`). |

To investigate a gate error, look at the last lines of `~/.ndt/events.jsonl`: errors are recorded with `"event": "error"`. When the gate itself fails, it always lets the agent stop.
