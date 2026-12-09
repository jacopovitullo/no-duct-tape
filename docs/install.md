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

## Every agent at once

```sh
git clone https://github.com/jacopovitullo/no-duct-tape && cd no-duct-tape
python3 install.py all             # --dry-run to preview, --skip cursor,windsurf to leave some out
```

`all` looks for each agent's configuration folder (or its command on your `PATH`) and sets up every one it finds, globally:

| Agent | Standard | Skills | Stop gate and lessons hooks |
|---|---|---|---|
| Claude Code | import in `~/.claude/CLAUDE.md` | `~/.claude/skills` | yes, in `~/.claude/settings.json` |
| Codex | block in `~/.codex/AGENTS.md` | `~/.agents/skills` | yes, in `~/.codex/hooks.json` |
| Gemini CLI | block in `~/.gemini/GEMINI.md` | `~/.agents/skills` | no |
| GitHub Copilot CLI | block in `~/.copilot/copilot-instructions.md` | `~/.agents/skills` | no |
| OpenCode | entry in `instructions` of `~/.config/opencode/opencode.json` | `~/.agents/skills` | no |
| Cursor | `~/.cursor/rules/no-duct-tape.mdc`, always applied | `~/.agents/skills` | no |
| Windsurf | block in `~/.codeium/windsurf/memories/global_rules.md` | `~/.codeium/windsurf/skills` | no |

Good to know:
- **Plugin already installed:** if the No Duct Tape plugin is installed in Claude Code or Codex, `all` leaves that agent alone, so the hooks don't run twice. If detection misses it, run `python3 install.py claude --uninstall` (or `codex`).
- **Shared skills:** `~/.agents/skills` is read by several agents. Uninstalling one agent keeps the skills while another still uses them. Agents that also read `~/.claude/skills` (Cursor, OpenCode) may list each skill twice when Claude Code is set up too.
- **OpenCode:** the standard goes in `opencode.json`, not in a global `AGENTS.md`, because creating that file would make OpenCode stop reading `~/.claude/CLAUDE.md`. An `opencode.jsonc` with comments is left alone, and the script tells you the line to add.
- **Cursor:** Cursor keeps User Rules in its settings, not in a file. The rule file in `~/.cursor/rules` is read by the local agent; if the agent doesn't follow the standard, paste the file into **Settings → Rules → User Rules**.
- **Windsurf:** `global_rules.md` is read up to 6,000 characters. If your rules plus the standard don't fit, the standard isn't added and the script says so; use a workspace `AGENTS.md` instead.
- **Without the stop gate**, the standard and skills are instructions: they make good behaviour more likely, but nothing enforces them.

To remove everything `all` set up: `python3 install.py all --uninstall`. Each agent also has its own target: `python3 install.py gemini` (or `copilot`, `opencode`, `cursor`, `windsurf`).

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

## Other agents

For an agent not in the table above, or for one repository only:

```sh
python3 install.py agents-md path/to/AGENTS.md
```

This adds the working standard to an `AGENTS.md` file. If your agent supports the Agent Skills format (a folder with a `SKILL.md`), copy the folders in `plugins/no-duct-tape/skills/` into its skills directory.

The stop gate works only with agents whose stop hook uses the same JSON protocol as Claude Code and Codex.

## Update

- **Claude Code:** `claude plugin marketplace update no-duct-tape`, then `claude plugin update no-duct-tape@no-duct-tape`, then `/reload-plugins`.
- **Codex:** `codex plugin marketplace upgrade no-duct-tape`, then trust the updated hooks in `/hooks`.
- **Manual install:** run `git pull`, then run `install.py` again with the same target (or `all`).

## Uninstall

- **Claude Code:** `claude plugin uninstall no-duct-tape@no-duct-tape`.
- **Codex:** `codex plugin remove no-duct-tape@no-duct-tape`.
- **Manual install:** `python3 install.py all --uninstall`, or one target: `python3 install.py codex --uninstall` (or `claude`, `gemini`, `copilot`, `opencode`, `cursor`, `windsurf`, `agents-md PATH`).

To remove everything it stored, delete `~/.ndt` (settings, event log and session snapshots) and the `.ndt/` folder in each repository. The `.ndt/` folders are git-ignored, so they never reach your commits either way.
