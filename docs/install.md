# Install

Requirements: `python3` 3.10 or later, and `git`. The hooks use only the Python standard library, so there is nothing else to install.

## Claude Code

```sh
claude plugin marketplace add jacopovitullo/no-duct-tape
claude plugin install no-duct-tape@no-duct-tape
```

You can also install from inside a session:
1. Run `/plugin marketplace add jacopovitullo/no-duct-tape`.
2. Run `/plugin install no-duct-tape@no-duct-tape`.
3. Run `/reload-plugins`, or start a new session.

To check it loaded, run `/hooks`: you should see a `SessionStart`, a `UserPromptSubmit` and a `Stop` hook from no-duct-tape.

## Codex

```sh
codex plugin marketplace add jacopovitullo/no-duct-tape
codex plugin add no-duct-tape@no-duct-tape
```

Open Codex, run `/hooks` and trust the three No Duct Tape hooks. Codex doesn't run plugin hooks until you have reviewed them, and asks again after each update.

If the hooks don't appear in `/hooks` in your Codex version, use the manual install below.

## Manual install (Codex CLI, or Claude Code without plugins)

```sh
git clone https://github.com/jacopovitullo/no-duct-tape && cd no-duct-tape
python3 install.py codex     # or: python3 install.py claude
```

| Target | What it writes |
|---|---|
| `codex` | Files copied to `~/.ndt/dist`, the standard in `~/.codex/AGENTS.md` between markers, skills in `~/.agents/skills`, hooks in `~/.codex/hooks.json` |
| `claude` | Files copied to `~/.ndt/dist`, an import of the standard in `~/.claude/CLAUDE.md`, skills in `~/.claude/skills`, hooks in `~/.claude/settings.json` |

Use either the manual install or the plugin, not both, or the hooks run twice.

The installer:
- only touches its own entries;
- can be run twice without duplicating anything;
- supports `--dry-run`, which shows what it would change without changing it.

## Other agents (Cursor, Gemini CLI, Copilot…)

```sh
python3 install.py agents-md path/to/AGENTS.md
```

This adds the working standard to an `AGENTS.md` file. If your agent supports the Agent Skills format (a folder with a `SKILL.md`), copy the folders in `plugins/no-duct-tape/skills/` into its skills directory.

The stop gate works only with agents whose stop hook uses the same JSON protocol as Claude Code and Codex.

## Update

- **Claude Code:** `claude plugin marketplace update no-duct-tape`, then `claude plugin update no-duct-tape@no-duct-tape`, then `/reload-plugins`.
- **Codex:** `codex plugin marketplace upgrade no-duct-tape`, then trust the updated hooks in `/hooks`.
- **Manual install:** run `git pull`, then run `install.py` again with the same target.

## Uninstall

- **Claude Code:** `claude plugin uninstall no-duct-tape@no-duct-tape`.
- **Codex:** `codex plugin remove no-duct-tape@no-duct-tape`.
- **Manual install:** `python3 install.py codex --uninstall` (or `claude`, or `agents-md PATH`).

To remove everything it stored, delete `~/.ndt` (settings, event log and session snapshots) and the `.ndt/` folder in each repository. The `.ndt/` folders are git-ignored, so they never reach your commits either way.
