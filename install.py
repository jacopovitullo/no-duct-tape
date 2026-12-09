#!/usr/bin/env python3
"""Install No Duct Tape without a plugin manager.

Use the plugin when your agent supports it (Claude Code, Codex desktop). Use this
script for Codex CLI, for a manual Claude Code setup, or to add the working
standard to any agent that reads an AGENTS.md file.

    python3 install.py codex                 # skills + AGENTS.md block + hooks
    python3 install.py claude                # skills + CLAUDE.md import + hooks
    python3 install.py agents-md PATH        # standard only, into the AGENTS.md at PATH
    python3 install.py <target> --uninstall  # remove what the target installed
    python3 install.py <target> --dry-run    # show what would change

Files are copied to ~/.ndt/dist (or $NDT_HOME/dist), so the clone can be deleted.
Every change is idempotent and limited to No Duct Tape's own entries.
"""

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent / "plugins" / "no-duct-tape"
HOME = Path.home()
NDT_HOME = Path(os.environ.get("NDT_HOME") or HOME / ".ndt")
DIST = NDT_HOME / "dist"
START, END = "<!-- no-duct-tape:start -->", "<!-- no-duct-tape:end -->"
HOOK_MARKS = ("ndt_stop.py", "ndt_session.py", "ndt_prompt.py")
SKILLS = sorted(p.name for p in (SRC / "skills").iterdir() if p.is_dir())

DRY = False


def say(msg):
    print(("[dry-run] " if DRY else "") + msg)


# ---------------------------------------------------------------- primitives

def copy_dist():
    say(f"copy plugin files -> {DIST}")
    if DRY:
        return
    if DIST.exists():
        shutil.rmtree(DIST)
    shutil.copytree(SRC, DIST, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))


def install_skills(target_dir, uninstall=False):
    for name in SKILLS:
        dest = target_dir / name
        if uninstall:
            if dest.exists():
                say(f"remove skill {dest}")
                if not DRY:
                    shutil.rmtree(dest)
            continue
        say(f"install skill {dest}")
        if not DRY:
            target_dir.mkdir(parents=True, exist_ok=True)
            if dest.exists():
                shutil.rmtree(dest)
            shutil.copytree(SRC / "skills" / name, dest)


def set_block(path, body, uninstall=False):
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    if START in text and END in text:
        before, rest = text.split(START, 1)
        after = rest.split(END, 1)[1]
        text = before.rstrip("\n") + ("\n\n" if before.strip() else "") + after.lstrip("\n")
    if uninstall:
        say(f"remove No Duct Tape block from {path}")
    else:
        sep = "\n\n" if text.strip() else ""
        text = text.rstrip("\n") + sep + f"{START}\n{body.strip()}\n{END}\n"
        say(f"write No Duct Tape block to {path}")
    if not DRY and (path.exists() or not uninstall):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def set_hooks(path, uninstall=False):
    """Stop gate, a SessionStart hook that records the session baseline and prints the
    approved lessons (the standard itself is loaded from AGENTS.md / CLAUDE.md in this
    setup), and a UserPromptSubmit hook that notices corrections."""
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except ValueError:
        sys.exit(f"error: {path} is not valid JSON; fix it or edit it by hand.")
    hooks = data.setdefault("hooks", {})
    wanted = {
        "Stop": {"hooks": [{"type": "command", "timeout": 900,
                            "command": f'python3 "{DIST / "hooks" / "ndt_stop.py"}"'}]},
        "SessionStart": {"matcher": "startup|resume|clear|compact",
                         "hooks": [{"type": "command", "timeout": 30,
                                    "command": f'python3 "{DIST / "hooks" / "ndt_session.py"}" --baseline-only'}]},
        "UserPromptSubmit": {"hooks": [{"type": "command", "timeout": 10,
                                        "command": f'python3 "{DIST / "hooks" / "ndt_prompt.py"}"'}]},
    }
    for event, group in wanted.items():
        groups = [g for g in hooks.get(event, [])
                  if not any(m in h.get("command", "") for h in g.get("hooks", []) for m in HOOK_MARKS)]
        if not uninstall:
            groups.append(group)
        if groups:
            hooks[event] = groups
        else:
            hooks.pop(event, None)
    if not hooks:
        data.pop("hooks", None)
    say(("remove" if uninstall else "add") + f" No Duct Tape hooks in {path}")
    if not DRY and (path.exists() or not uninstall):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def core_text():
    return (SRC / "core" / "STANDARD.md").read_text(encoding="utf-8")


# ---------------------------------------------------------------- targets

def codex(uninstall):
    codex_home = Path(os.environ.get("CODEX_HOME") or HOME / ".codex")
    if not uninstall:
        copy_dist()
    install_skills(HOME / ".agents" / "skills", uninstall)
    set_block(codex_home / "AGENTS.md", core_text(), uninstall)
    set_hooks(codex_home / "hooks.json", uninstall)
    if not uninstall:
        print("\nNext: start Codex and run /hooks to review and trust the No Duct Tape hooks.")


def claude(uninstall):
    claude_home = HOME / ".claude"
    if not uninstall:
        copy_dist()
    install_skills(claude_home / "skills", uninstall)
    set_block(claude_home / "CLAUDE.md", f"@{DIST / 'core' / 'STANDARD.md'}", uninstall)
    set_hooks(claude_home / "settings.json", uninstall)
    if not uninstall:
        print("\nNext: restart Claude Code and check /hooks. "
              "If you also install the plugin, remove this setup first to avoid running it twice.")


def agents_md(path, uninstall):
    set_block(Path(path).expanduser(), core_text(), uninstall)
    if not uninstall:
        print("\nThis adds the working standard only. Skills and the stop gate need an agent that "
              "supports them; see the README.")


def main():
    global DRY
    ap = argparse.ArgumentParser(description="Install No Duct Tape without a plugin manager.")
    ap.add_argument("target", choices=["codex", "claude", "agents-md"])
    ap.add_argument("path", nargs="?", help="AGENTS.md path (agents-md target only)")
    ap.add_argument("--uninstall", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    DRY = args.dry_run

    if args.target == "agents-md":
        if not args.path:
            ap.error("agents-md needs the path of the AGENTS.md file")
        agents_md(args.path, args.uninstall)
    elif args.path:
        ap.error(f"{args.target} takes no path")
    elif args.target == "codex":
        codex(args.uninstall)
    else:
        claude(args.uninstall)

    if args.uninstall and args.target != "agents-md":
        print(f"\n{DIST} was left in place; delete {NDT_HOME} to remove the copied files and the event log.")


if __name__ == "__main__":
    main()
