#!/usr/bin/env python3
"""No Duct Tape session hook: a SessionStart hook for Claude Code and Codex.

1. Records a snapshot of the repository when the session starts, so the stop
   gate judges only the work done in this session (see ndt_stop.py).
2. Prints the working standard (core/STANDARD.md) to stdout, which both tools
   add to the agent's context. It runs on startup, resume, clear and
   compaction, so the standard survives long sessions. If the repository has an
   active contract, its goal is appended so the agent picks the task back up;
   otherwise the checks the repository defines (tests, lint) are suggested.
3. Appends the lessons the user approved (see ndt_lessons.py), unless they are
   turned off.

With --baseline-only it skips step 2: for setups where the standard is already
loaded from AGENTS.md or CLAUDE.md. Lessons are still printed.
"""

import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CORE = HERE.parent / "core" / "STANDARD.md"
sys.path.insert(0, str(HERE))
import ndt_lessons  # noqa: E402
import ndt_stop  # noqa: E402  (shared git and snapshot helpers)
from ndt_lib import detect_checks, load_settings  # noqa: E402


def main():
    try:
        raw = sys.stdin.read()
        event = json.loads(raw) if raw.strip() else {}
    except (OSError, ValueError):
        event = {}

    cwd = Path(event.get("cwd") or os.getcwd())
    git_root = ndt_stop.repo_root(cwd)
    root = git_root or cwd
    cfg = load_settings(root)
    if not cfg["enabled"]:
        return

    try:
        ndt_stop.record_baseline(event.get("session_id") or "default", cwd)
    except Exception:  # never break session start over a snapshot
        pass

    lessons = ndt_lessons.session_text(root) if cfg["lessons"] else ndt_lessons.TURNED_OFF
    if "--baseline-only" in sys.argv:
        if lessons:
            sys.stdout.write(lessons)
        return

    try:
        text = CORE.read_text(encoding="utf-8")
    except OSError:
        return

    contract = root / ".ndt" / "contract.md"
    if contract.exists():
        goal = ""
        lines = contract.read_text(encoding="utf-8", errors="replace").splitlines()
        for i, line in enumerate(lines):
            if line.strip().lower().lstrip("#").strip() == "goal":
                goal = next((l.strip() for l in lines[i + 1:] if l.strip()), "")
                break
        text += ("\n\n## Active contract\n"
                 f"`.ndt/contract.md` exists. Goal: {goal or '(not stated)'}\n"
                 "If the user's next request is a different task, overwrite it.")
    else:
        try:
            checks = detect_checks(root)
        except OSError:
            checks = []
        if checks:
            text += ("\n\n## This repository\n"
                     "Checks it defines, for the Verify block: "
                     + ", ".join(f"`{c}`" for c in checks)
                     + ". Use the ones relevant to the task; add targeted ones where they are missing.")

    if not git_root:
        text += ("\n\n## Not a git repository\n"
                 f"`{root.name}` is not a git repository, so the gate cannot tell which lines you added: "
                 "the scan for unfinished work and leftovers does not run here, and neither does the "
                 "contract threshold. Only the final reply and the contract's checks are enforced. "
                 "The rules above still apply to you.")
    if lessons:
        text += "\n\n" + lessons
    sys.stdout.write(text)


if __name__ == "__main__":
    main()
