#!/usr/bin/env python3
"""Install No Duct Tape without a plugin manager.

Use the plugin when your agent supports it (Claude Code, Codex desktop). Use this
script for Codex CLI, for a manual Claude Code setup, or to add the working
standard and skills to other agents.

    python3 install.py all                   # every agent found on this machine
    python3 install.py codex                 # skills + AGENTS.md block + hooks
    python3 install.py claude                # skills + CLAUDE.md import + hooks
    python3 install.py gemini|copilot|opencode|cursor|windsurf
                                             # standard + skills (no stop gate)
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
WINDSURF_LIMIT = 6000  # Windsurf reads at most this many characters of global_rules.md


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

def env_dir(var, default):
    return Path(os.environ.get(var) or default).expanduser()


def codex_home():
    return env_dir("CODEX_HOME", HOME / ".codex")


def copilot_home():
    return env_dir("COPILOT_HOME", HOME / ".copilot")


def opencode_home():
    return env_dir("XDG_CONFIG_HOME", HOME / ".config") / "opencode"


SHARED_SKILLS = HOME / ".agents" / "skills"  # read by Codex, Gemini CLI, Copilot CLI, OpenCode and Cursor
SHARED_SKILL_USERS = {"codex", "gemini", "copilot", "opencode", "cursor"}
MANIFEST = NDT_HOME / "installed.json"


def installed_targets():
    try:
        return set(json.loads(MANIFEST.read_text(encoding="utf-8")).get("targets", []))
    except (OSError, ValueError):
        return set()


def record(target, uninstall):
    targets = installed_targets()
    (targets.discard if uninstall else targets.add)(target)
    if DRY:
        return
    if targets or MANIFEST.exists():
        MANIFEST.parent.mkdir(parents=True, exist_ok=True)
        MANIFEST.write_text(json.dumps({"targets": sorted(targets)}, indent=2) + "\n", encoding="utf-8")


def shared_skills(target, uninstall):
    """Skills in ~/.agents/skills, shared by several agents: removed only when the last one goes."""
    if uninstall and (installed_targets() - {target}) & SHARED_SKILL_USERS:
        say(f"keep skills in {SHARED_SKILLS}: another installed agent uses them")
        return
    install_skills(SHARED_SKILLS, uninstall)


def codex(uninstall):
    shared_skills("codex", uninstall)
    set_block(codex_home() / "AGENTS.md", core_text(), uninstall)
    set_hooks(codex_home() / "hooks.json", uninstall)
    return "start Codex and run /hooks to review and trust the No Duct Tape hooks."


def claude(uninstall):
    claude_home = HOME / ".claude"
    install_skills(claude_home / "skills", uninstall)
    set_block(claude_home / "CLAUDE.md", f"@{DIST / 'core' / 'STANDARD.md'}", uninstall)
    set_hooks(claude_home / "settings.json", uninstall)
    return ("restart Claude Code and check /hooks. "
            "If you also install the plugin, remove this setup first to avoid running it twice.")


def gemini(uninstall):
    shared_skills("gemini", uninstall)
    set_block(HOME / ".gemini" / "GEMINI.md", core_text(), uninstall)
    return "restart Gemini CLI; /skills list shows the skills."


def copilot(uninstall):
    shared_skills("copilot", uninstall)
    set_block(copilot_home() / "copilot-instructions.md", core_text(), uninstall)
    return "restart Copilot CLI: instructions are read when it starts."


def opencode(uninstall):
    """The standard goes in opencode.json `instructions`, not in a global AGENTS.md: creating that
    file would make OpenCode stop reading ~/.claude/CLAUDE.md, which you may rely on."""
    shared_skills("opencode", uninstall)
    path = opencode_home() / "opencode.json"
    entry = str(DIST / "core" / "STANDARD.md")
    if not path.exists() and (opencode_home() / "opencode.jsonc").exists():
        return (f"add \"{entry}\" to the `instructions` list in {opencode_home() / 'opencode.jsonc'} by hand "
                "(this script edits plain JSON only).")
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except ValueError:
        return f"{path} is not plain JSON, so it was left alone: add \"{entry}\" to its `instructions` by hand."
    if not path.exists() and uninstall:
        return ""
    data.setdefault("$schema", "https://opencode.ai/config.json")
    kept = [i for i in data.get("instructions", []) if "STANDARD.md" not in str(i) or str(NDT_HOME) not in str(i)]
    data["instructions"] = kept if uninstall else kept + [entry]
    if not data["instructions"]:
        data.pop("instructions")
    say(("remove the standard from" if uninstall else "add the standard to") + f" `instructions` in {path}")
    if not DRY:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return "restart OpenCode."


def cursor(uninstall):
    shared_skills("cursor", uninstall)
    path = HOME / ".cursor" / "rules" / "no-duct-tape.mdc"
    if uninstall:
        if path.exists():
            say(f"remove {path}")
            if not DRY:
                path.unlink()
        return ""
    say(f"write {path}")
    if not DRY:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("---\ndescription: No Duct Tape working standard\nalwaysApply: true\n---\n\n"
                        + core_text(), encoding="utf-8")
    return ("restart Cursor. Cursor keeps User Rules in its settings, not in a file: if the agent doesn't "
            f"follow the standard, paste {path} into Settings → Rules → User Rules.")


def windsurf(uninstall):
    base = HOME / ".codeium" / "windsurf"
    install_skills(base / "skills", uninstall)
    path = base / "memories" / "global_rules.md"
    if not uninstall:
        current = path.read_text(encoding="utf-8") if path.exists() else ""
        if START in current and END in current:
            before, rest = current.split(START, 1)
            current = before + rest.split(END, 1)[1]
        size = len(current.strip()) + len(core_text()) + len(START) + len(END) + 4
        if size > WINDSURF_LIMIT:
            return (f"the standard was NOT added to {path}: with your rules it would be {size} characters, and "
                    f"Windsurf reads only {WINDSURF_LIMIT}. Put it in a workspace rule instead: "
                    f"python3 install.py agents-md <repo>/AGENTS.md")
    set_block(path, core_text(), uninstall)
    return "restart Windsurf."


TARGETS = {"claude": claude, "codex": codex, "gemini": gemini, "copilot": copilot,
           "opencode": opencode, "cursor": cursor, "windsurf": windsurf}
HOOKED = {"claude", "codex"}  # the others get the standard and skills, without the stop gate


def detect():
    """Agents found on this machine: their config folder exists, or their command is on PATH."""
    found = {
        "claude": (HOME / ".claude").is_dir() or shutil.which("claude"),
        "codex": codex_home().is_dir() or shutil.which("codex"),
        "gemini": (HOME / ".gemini").is_dir() or shutil.which("gemini"),
        "copilot": copilot_home().is_dir() or shutil.which("copilot"),
        "opencode": opencode_home().is_dir() or shutil.which("opencode"),
        "cursor": (HOME / ".cursor").is_dir() or shutil.which("cursor-agent"),
        "windsurf": (HOME / ".codeium" / "windsurf").is_dir(),
    }
    return [name for name in TARGETS if found[name]]


def plugin_installed(name):
    """True when No Duct Tape is already installed as a plugin, so a manual setup would run the hooks twice."""
    if name == "claude":
        files = [HOME / ".claude" / "plugins" / "installed_plugins.json", HOME / ".claude" / "settings.json"]
    elif name == "codex":
        files = [codex_home() / "config.toml"]
        plugins = codex_home() / "plugins"
        if plugins.is_dir() and any("no-duct-tape" in p.name for p in plugins.rglob("*")):
            return True
    else:
        return False
    for f in files:
        try:
            if "no-duct-tape@" in f.read_text(encoding="utf-8", errors="replace"):
                return True
        except OSError:
            continue
    return False


def run_target(name, uninstall):
    print(f"\n== {name} ==")
    note = TARGETS[name](uninstall)
    record(name, uninstall)
    return note


def install_all(uninstall, skip):
    if uninstall:
        names = [n for n in TARGETS if n in installed_targets() and n not in skip]
        if not names:
            print("Nothing to remove: no agent was set up with `install.py all` or a single target.")
            return
    else:
        names = [n for n in detect() if n not in skip]
        if not names:
            print("No supported agent found. Targets: " + ", ".join(TARGETS) + ".")
            return
        copy_dist()
    notes = {}
    for name in names:
        if not uninstall and name in HOOKED and plugin_installed(name):
            print(f"\n== {name} ==\nskip: the No Duct Tape plugin is already installed here.")
            continue
        notes[name] = run_target(name, uninstall)
    print("\n" + ("Removed from: " if uninstall else "Set up: ") + ", ".join(notes) + ".")
    if not uninstall:
        gateless = [n for n in notes if n not in HOOKED]
        if gateless:
            print("Standard and skills only (these agents have no stop gate here): " + ", ".join(gateless) + ".")
    for name, note in notes.items():
        if note:
            print(f"- {name}: {note}")


def agents_md(path, uninstall):
    set_block(Path(path).expanduser(), core_text(), uninstall)
    if not uninstall:
        print("\nThis adds the working standard only. Skills and the stop gate need an agent that "
              "supports them; see the README.")


def main():
    global DRY
    ap = argparse.ArgumentParser(description="Install No Duct Tape without a plugin manager.")
    ap.add_argument("target", choices=["all", *TARGETS, "agents-md"])
    ap.add_argument("path", nargs="?", help="AGENTS.md path (agents-md target only)")
    ap.add_argument("--uninstall", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--skip", default="", help="with `all`: comma-separated agents to leave alone")
    args = ap.parse_args()
    DRY = args.dry_run

    if args.target == "agents-md":
        if not args.path:
            ap.error("agents-md needs the path of the AGENTS.md file")
        agents_md(args.path, args.uninstall)
        return
    if args.path:
        ap.error(f"{args.target} takes no path")
    if args.target == "all":
        install_all(args.uninstall, {s.strip() for s in args.skip.split(",") if s.strip()})
        return
    if not args.uninstall:
        copy_dist()
    note = run_target(args.target, args.uninstall)
    if note:
        print(f"\nNext: {note}")


if __name__ == "__main__":
    main()
