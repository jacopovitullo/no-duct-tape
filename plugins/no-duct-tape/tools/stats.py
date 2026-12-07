#!/usr/bin/env python3
"""Summarise what the No Duct Tape stop gate did, from ~/.ndt/events.jsonl.

    python3 stats.py            # all time
    python3 stats.py --days 7   # last week
    python3 stats.py --repo api # one repository

The log holds event types, counts and the repository folder name: no code,
prompts or file contents. Set NDT_LOG=0 to stop logging.
"""

import argparse
import json
import os
import time
from collections import Counter
from pathlib import Path

LABELS = {
    "unfinished": "unfinished work caught (TODO, stub, skipped test, swallowed error…)",
    "no-contract": "asked for a definition of done",
    "verify-failed": "sent back because a check failed",
    "check-removed": "a failing check was removed from the contract",
    "verified": "checks ran and passed",
    "gave-up": "still failing after the attempt cap",
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=float)
    ap.add_argument("--repo")
    args = ap.parse_args()

    path = Path(os.environ.get("NDT_HOME") or Path.home() / ".ndt") / "events.jsonl"
    if not path.exists():
        print(f"No events yet ({path}).")
        return
    since = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() - args.days * 86400)) if args.days else ""

    events = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("ts", "") < since or (args.repo and e.get("repo") != args.repo):
            continue
        events.append(e)

    active = [e for e in events if e.get("event") in ("block", "allow")]
    blocks = [e for e in active if e["event"] == "block"]
    kinds = Counter(k for e in active for k in e.get("kinds", []))
    repos = Counter(e.get("repo") for e in active)

    print(f"Stops evaluated with work in progress: {len(active)}")
    print(f"Stops blocked (agent sent back to work): {len(blocks)}")
    for kind, label in LABELS.items():
        if kinds[kind]:
            print(f"  {kinds[kind]:>5}  {label}")
    errors = sum(1 for e in events if e.get("event") == "error")
    if errors:
        print(f"Hook errors (failed open): {errors} — see the 'error' field in {path}")
    if repos:
        print("By repository: " + ", ".join(f"{r} {n}" for r, n in repos.most_common(10)))


if __name__ == "__main__":
    main()
