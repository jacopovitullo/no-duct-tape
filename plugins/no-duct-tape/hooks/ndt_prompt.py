#!/usr/bin/env python3
"""No Duct Tape prompt hook: a UserPromptSubmit hook for Claude Code and Codex.

When the user's message reads as a correction of the agent's earlier work
("no, that's wrong", "non va bene", "ti avevo detto…"), it:
  1. adds a note to the agent's context: fix the cause, then propose a lesson;
  2. marks the session, so the stop gate checks once that a lesson was proposed;
  3. logs a `correction` event (no prompt text is stored).

It never writes a lesson and never blocks the message. Stdlib only; any
internal error lets the message through unchanged (fail open).
"""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ndt_lessons  # noqa: E402
import ndt_stop  # noqa: E402  (git and logging helpers)
from ndt_lib import load_settings  # noqa: E402


def decide(event):
    cwd = Path(event.get("cwd") or os.getcwd())
    root = ndt_stop.repo_root(cwd) or cwd
    cfg = load_settings(root)
    if not (cfg["enabled"] and cfg["lessons"]):
        return {}, None
    if not ndt_lessons.is_correction(event.get("prompt")):
        return {}, None
    ndt_lessons.mark_correction(event.get("session_id") or "default", root)
    info = {"event": "correction", "repo": root.name, "profile": cfg["profile"], "_log": cfg["log"]}
    return {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                   "additionalContext": ndt_lessons.PROMPT_CONTEXT}}, info


def main():
    try:
        raw = sys.stdin.read()
        event = json.loads(raw) if raw.strip() else {}
        decision, info = decide(event if isinstance(event, dict) else {})
    except Exception as e:  # fail open: never get in the way of the user's message
        decision, info = {}, {"event": "error", "hook": "prompt", "error": f"{type(e).__name__}: {e}"}
    if info:
        ndt_stop.log_event(info, info.pop("_log", True))
    if decision:
        sys.stdout.write(json.dumps(decision))
        sys.stdout.flush()


if __name__ == "__main__":
    main()
