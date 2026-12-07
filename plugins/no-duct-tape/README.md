# No Duct Tape plugin

A professional working standard for coding agents. It injects a short set of rules at session start (define done first, compare real options, fix causes, back claims with evidence, end with Done / Proof / Open), and a stop gate that runs the checks in `.ndt/contract.md` and flags unfinished work before the agent is allowed to finish. Skills: `design-first`, `root-cause`, `adversarial-review` (two independent reviewers plus a cross-review, for checkpoints) and `security-lens`.

Install in Claude Code with `claude plugin marketplace add jacopovitullo/no-duct-tape` then `claude plugin install no-duct-tape@no-duct-tape`; in Codex with `codex plugin marketplace add jacopovitullo/no-duct-tape` then `codex plugin add no-duct-tape@no-duct-tape`.

Requires `python3` on the PATH. In Codex, trust the hooks with `/hooks` after installing. Full documentation, configuration and limits are in the repository README.
