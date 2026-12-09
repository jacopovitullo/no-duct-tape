# No Duct Tape plugin

Your coding agent fixes the root cause, not the symptom. This plugin loads a short working standard at session start: define done first, compare real options, fix causes, back claims with evidence, and end with Done / Proof / Open. It also adds a stop gate that runs the checks in `.ndt/contract.md` and flags unfinished work before the agent is allowed to finish.

When you correct the agent, it proposes a lesson; the ones you approve are saved in `NDT_LESSONS.md`, loaded every session, and their checks are run by the stop gate.

Skills: `design-first`, `root-cause`, `adversarial-review`, `security-lens`, and `ndt` for the controls ("turn it off in this repo", "make it stricter", "how many times did it stop you?").

Install in Claude Code with `claude plugin marketplace add jacopovitullo/no-duct-tape`, then `claude plugin install no-duct-tape@no-duct-tape`. In Codex, run `codex plugin marketplace add jacopovitullo/no-duct-tape`, then `codex plugin add no-duct-tape@no-duct-tape`, then trust the hooks with `/hooks`.

Requires `python3` 3.10+ and `git`. Full documentation: https://github.com/jacopovitullo/no-duct-tape
