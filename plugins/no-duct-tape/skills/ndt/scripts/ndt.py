#!/usr/bin/env python3
"""Control No Duct Tape from inside the agent.

    ndt.py status                     what is active here, profile, contract, last check
    ndt.py on | off [--global]        turn it on/off for this repository (or everywhere)
    ndt.py profile relaxed|standard|strict [--global]
    ndt.py set KEY VALUE [--global]   max_attempts, contract_threshold, verify_timeout,
                                      verify_budget; on/off: answer_check, leftovers,
                                      design_options, require_tests, require_ticked, log
    ndt.py reset KEY [--global]       remove a setting, falling back to the profile
    ndt.py stats [--days N] [--repo NAME | --here]
    ndt.py checks                     verification commands this repository defines
    ndt.py help                       all commands and settings, with the values in force here

Repository settings live in <repo>/.ndt/config.json (git-ignored), global ones in
~/.ndt/config.json. Environment variables still override both.
"""

import argparse
import json
import os
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path


def _import_hooks():
    here = Path(__file__).resolve()
    home = Path(os.environ.get("NDT_HOME") or Path.home() / ".ndt")
    for candidate in (here.parents[3] / "hooks", home / "dist" / "hooks"):
        if (candidate / "ndt_lib.py").exists():
            sys.path.insert(0, str(candidate))
            import ndt_lib  # noqa: E402
            return ndt_lib
    sys.exit("No Duct Tape hooks not found next to this skill or in ~/.ndt/dist. Reinstall the plugin.")


lib = _import_hooks()

KIND_LABELS = {
    "unfinished": "unfinished work caught (TODO, stub, skipped test, swallowed error…)",
    "no-contract": "asked for a definition of done",
    "verify-failed": "sent back because a check failed",
    "check-removed": "a failing check was removed from the contract",
    "open-item": "final reply had an Open item that was really a defect",
    "residual-phrase": "final reply admitted a gap (\"for now\", \"known issue\"…)",
    "skipped-criterion": "final reply skipped something the contract required",
    "no-options": "design work without real options",
    "no-test-suite": "Verify didn't run the test suite",
    "verified": "checks ran and passed",
    "gave-up": "still failing after the attempt cap",
}


SETTING_HELP = {
    "enabled": "the whole plugin, on or off",
    "profile": "relaxed, standard or strict: the preset the other settings start from",
    "max_attempts": "how many times a failing check sends the agent back before it is let go",
    "contract_threshold": "changed lines above which a task needs `.ndt/contract.md`",
    "design_options": "design work must compare at least three options in the contract",
    "require_tests": "the repository's test suite must be in the Verify block",
    "require_ticked": "every contract criterion must be ticked before the agent replies",
    "answer_check": "check the final reply for defects passed off as done",
    "leftovers": "flag debug output and commented-out code in the lines added",
    "verify_timeout": "seconds one check may take",
    "verify_budget": "seconds all the checks together may take",
    "log": "record what the gate did, in ~/.ndt/events.jsonl",
}
COMMAND_HELP = [
    ("status", "what is active here: profile, settings, contract, last check"),
    ("on | off [--global]", "turn it on or off for this repository, or everywhere"),
    ("profile relaxed|standard|strict [--global]", "switch preset"),
    ("set KEY VALUE [--global]", "change one setting (see below)"),
    ("reset KEY [--global]", "drop a setting and go back to the profile's value"),
    ("stats [--days N] [--repo NAME | --here]", "how often it stopped the agent, and why"),
    ("checks", "the verification commands this repository defines"),
    ("help", "this page"),
]


def cmd_help(args, root):
    s = lib.load_settings(root)
    print("No Duct Tape — control commands\n")
    for usage, text in COMMAND_HELP:
        print(f"  {usage:<44} {text}")
    print("\nSettings, with the value in force in "
          f"{root.name} (numbers take a number, the rest on or off):\n")
    for key in ("enabled", "profile", "max_attempts", "contract_threshold", "design_options",
                "require_tests", "require_ticked", "answer_check", "leftovers",
                "verify_timeout", "verify_budget", "log"):
        value = s[key]
        shown = "on" if value is True else "off" if value is False else value
        print(f"  {key:<20} {str(shown):<10} {SETTING_HELP[key]}")
    print("\nSettings for this repository live in .ndt/config.json (git-ignored), global ones in "
          "~/.ndt/config.json.\nYou can also just ask the agent: \"make no duct tape stricter\", "
          "\"turn it off here\", \"how many times did it stop you this week?\".")


def repo_root():
    try:
        out = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, timeout=10)
        if out.returncode == 0 and out.stdout.strip():
            return Path(out.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        pass
    return Path.cwd()


def scope_of(args):
    return "global" if args.global_ else "repo"


def where(scope, root):
    return "everywhere" if scope == "global" else f"in {root.name}"


# ---------------------------------------------------------------- commands

def cmd_status(args, root):
    s = lib.load_settings(root)
    state = "ON" if s["enabled"] else "OFF"
    print(f"No Duct Tape is {state} in {root.name}.")
    if not s["enabled"]:
        reasons = []
        if os.environ.get("NDT_DISABLE") == "1":
            reasons.append("NDT_DISABLE=1 is set in the environment")
        if (root / ".ndt" / "off").exists():
            reasons.append(".ndt/off exists in this repository")
        if lib.read_config(lib.config_path("repo", root)).get("enabled") is False:
            reasons.append("turned off for this repository")
        elif lib.read_config(lib.config_path("global")).get("enabled") is False:
            reasons.append("turned off globally")
        if reasons:
            print("Why: " + "; ".join(reasons) + ".")
    print(f"Profile: {s['profile']} ({lib.PROFILE_SUMMARY[s['profile']]}).")
    overrides = {k: s[k] for k in ("max_attempts", "contract_threshold", "design_options", "require_tests", "require_ticked")
                 if s[k] != lib.PROFILES[s["profile"]][k]}
    if overrides:
        shown = {k: ("on" if v is True else "off" if v is False else v) for k, v in overrides.items()}
        print("Custom settings: " + ", ".join(f"{k}={v}" for k, v in shown.items()) + ".")
    for key, label in (("answer_check", "Final-reply check"), ("leftovers", "Leftover scan"), ("log", "Event log")):
        if not s[key]:
            print(f"{label}: off.")

    contract = root / ".ndt" / "contract.md"
    if contract.exists():
        goal = ""
        lines = contract.read_text(encoding="utf-8", errors="replace").splitlines()
        for i, line in enumerate(lines):
            if line.strip().lstrip("#").strip().lower() == "goal":
                goal = next((l.strip() for l in lines[i + 1:] if l.strip()), "")
                break
        print(f"Active contract: {goal or '(no goal stated)'}")
    else:
        print("Active contract: none.")

    try:
        sessions = json.loads((root / ".ndt" / "state.json").read_text(encoding="utf-8")).get("sessions", {})
        last = max(sessions.values(), key=lambda v: v.get("touched", 0)) if sessions else None
    except (OSError, ValueError):
        last = None
    if last and "last_run_ok" in last:
        when = time.strftime("%Y-%m-%d %H:%M", time.localtime(last.get("touched", 0)))
        result = "passed" if last["last_run_ok"] else f"failed (`{last.get('last_failed')}`)"
        print(f"Last verification: {result}, {when}.")

    checks = lib.detect_checks(root)
    print("Checks this repository defines: " + (", ".join(checks) if checks else "none detected") + ".")


def cmd_toggle(args, root, enabled):
    scope = scope_of(args)
    lib.write_setting(scope, root, "enabled", enabled)
    off_file = root / ".ndt" / "off"
    if enabled and scope == "repo" and off_file.exists():
        off_file.unlink()
    print(f"No Duct Tape turned {'on' if enabled else 'off'} {where(scope, root)}.")
    effective = lib.load_settings(root)["enabled"]
    if effective != enabled:
        print("Note: it is still " + ("on" if effective else "off") + " here because of "
              + ("a repository setting." if scope == "global" else "NDT_DISABLE=1 or a global setting.")
              + " Run `status` for details.")


def cmd_profile(args, root):
    scope = scope_of(args)
    lib.write_setting(scope, root, "profile", args.name)
    print(f"Profile set to {args.name} {where(scope, root)}: {lib.PROFILE_SUMMARY[args.name]}.")


def cmd_set(args, root):
    scope = scope_of(args)
    try:
        lib.write_setting(scope, root, args.key, args.value)
    except ValueError as e:
        sys.exit(f"error: {e}")
    print(f"{args.key} set to {args.value} {where(scope, root)}.")


def cmd_reset(args, root):
    scope = scope_of(args)
    if args.key not in lib.SETTABLE:
        sys.exit(f"error: unknown setting '{args.key}'")
    lib.write_setting(scope, root, args.key, None)
    print(f"{args.key} reset {where(scope, root)}.")


def cmd_stats(args, root):
    path = lib.ndt_home() / "events.jsonl"
    if not path.exists():
        print("No activity recorded yet.")
        return
    since = (time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() - args.days * 86400))
             if args.days else "")
    repo = root.name if args.here else args.repo
    events = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("ts", "") < since or (repo and e.get("repo") != repo):
            continue
        events.append(e)

    active = [e for e in events if e.get("event") in ("block", "allow")]
    blocks = [e for e in active if e["event"] == "block"]
    kinds = Counter(k for e in active for k in e.get("kinds", []))
    scope = f" in {repo}" if repo else ""
    period = f" in the last {args.days:g} days" if args.days else ""
    print(f"Stops evaluated with work in progress{scope}{period}: {len(active)}")
    print(f"Stops blocked (agent sent back to work): {len(blocks)}")
    for kind, label in KIND_LABELS.items():
        if kinds[kind]:
            print(f"  {kinds[kind]:>5}  {label}")
    errors = sum(1 for e in events if e.get("event") == "error")
    if errors:
        print(f"Hook errors (the agent was let through): {errors}")
    repos = Counter(e.get("repo") for e in active)
    if repos and not repo:
        print("By repository: " + ", ".join(f"{r} {n}" for r, n in repos.most_common(10)))


def cmd_checks(args, root):
    checks = lib.detect_checks(root)
    if checks:
        print("\n".join(checks))
    else:
        print("No checks detected. Add the project's test or lint commands to the contract by hand.")


def main():
    ap = argparse.ArgumentParser(description="Control No Duct Tape. Run `help` for commands and settings.")
    sub = ap.add_subparsers(dest="cmd")
    glob = argparse.ArgumentParser(add_help=False)
    glob.add_argument("--global", dest="global_", action="store_true", help="apply everywhere, not only this repo")

    sub.add_parser("status", help="what is active here")
    sub.add_parser("on", parents=[glob], help="turn it on")
    sub.add_parser("off", parents=[glob], help="turn it off")
    sub.add_parser("help", help="all commands and settings")
    p = sub.add_parser("profile", parents=[glob], help="switch preset")
    p.add_argument("name", choices=list(lib.PROFILES))
    p = sub.add_parser("set", parents=[glob], help="change one setting")
    p.add_argument("key", help=", ".join(sorted(lib.SETTABLE)))
    p.add_argument("value")
    p = sub.add_parser("reset", parents=[glob], help="go back to the profile's value")
    p.add_argument("key")
    p = sub.add_parser("stats", help="how often it stopped the agent, and why")
    p.add_argument("--days", type=float)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--repo")
    group.add_argument("--here", action="store_true")
    sub.add_parser("checks", help="checks this repository defines")

    args = ap.parse_args()
    root = repo_root()
    if not args.cmd:
        cmd_help(args, root)
        return
    {
        "status": cmd_status,
        "on": lambda a, r: cmd_toggle(a, r, True),
        "off": lambda a, r: cmd_toggle(a, r, False),
        "profile": cmd_profile,
        "set": cmd_set,
        "reset": cmd_reset,
        "stats": cmd_stats,
        "checks": cmd_checks,
        "help": cmd_help,
    }[args.cmd](args, root)


if __name__ == "__main__":
    main()
