#!/usr/bin/env python3
"""No Duct Tape stop gate: a Stop hook for Claude Code and Codex.

When the agent tries to end its turn, this script:
  1. scans the lines it added for signs of unfinished work (TODOs, stubs,
     skipped tests, swallowed errors, suppressed checks);
  2. asks for a definition of done when a sizeable change has none;
  3. runs the Verify commands from .ndt/contract.md and, if one fails,
     sends the agent back to work with the failing output.

Protocol (shared by both tools): the hook event arrives as JSON on stdin and
the decision goes to stdout as JSON. {"decision": "block", "reason": ...}
keeps the agent working with `reason` as its next instruction; {} lets it stop.

Stdlib only. Any internal error lets the agent stop (fail open).
"""

import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ndt_lib import ALL_SCANS, detect_checks, ensure_ndt_dir, load_settings, ndt_home  # noqa: E402

EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
TEXT_EXTS_SKIPPED_FOR_SCAN = {".md", ".markdown", ".txt", ".rst", ".adoc", ".lock", ".svg"}
MAX_UNTRACKED_BYTES = 1_000_000
TAIL_LINES = 60
TAIL_CHARS = 4000
MAX_FINDINGS_SHOWN = 12


# Signs of unfinished or papered-over work, checked on added lines only.
PATTERNS = [
    ("TODO left in code", re.compile(r"\b(TODO|FIXME|XXX|HACK)\b")),
    ("not implemented", re.compile(
        r"NotImplementedError|raise NotImplemented\b|unimplemented!\(|todo!\(|"
        r"throw new Error\(\s*['\"`](not implemented|todo)", re.I)),
    ("placeholder logic", re.compile(
        r"\b(dummy|fake|placeholder|stub)\b[^\n]{0,40}\b(implementation|logic|for now|until)\b|"
        r"\b(simplified|temporary|temp)\s+(implementation|version|fix|workaround|hack)\b|"
        r"\bin a real (implementation|app|application|system|scenario|world)\b", re.I)),
    ("skipped or focused test", re.compile(
        r"@pytest\.mark\.skip\b|pytest\.skip\(|@unittest\.skip|"
        r"\b(it|test|describe|context)\.(skip|only)\(|\bx(it|describe|test)\(|"
        r"\bt\.Skip(Now|f)?\(|#\[ignore\]|@Disabled\b|@Ignore\b")),
    ("swallowed error", re.compile(
        r"except(\s+[\w.]+(\s+as\s+\w+)?)?\s*:\s*(pass|\.\.\.)\s*$|"
        r"catch\s*(\([^)]*\))?\s*\{\s*\}|\.catch\(\s*\(\s*\w*\s*\)\s*=>\s*\{\s*\}\s*\)")),
    ("check suppressed", re.compile(
        r"#\s*type:\s*ignore|eslint-disable|@ts-ignore|@ts-nocheck|#\s*noqa\b|//\s*nolint")),
]
EXCEPT_ONLY = re.compile(r"^\s*except(\s+[\w.]+(\s+as\s+\w+)?)?\s*:\s*$")
PASS_ONLY = re.compile(r"^\s*(pass|\.\.\.)\s*$")


# ---------------------------------------------------------------- utilities

def run(args, cwd, timeout=60):
    try:
        p = subprocess.run(args, cwd=cwd, capture_output=True, timeout=timeout)
        return p.returncode, p.stdout.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError):
        return 1, ""


def sha(*parts):
    h = hashlib.sha256()
    for part in parts:
        h.update(part.encode("utf-8", "replace") if isinstance(part, str) else part)
        h.update(b"\0")
    return h.hexdigest()


def log_event(event, enabled=True):
    if not enabled:
        return
    try:
        home = ndt_home()
        home.mkdir(parents=True, exist_ok=True)
        event["ts"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        with open(home / "events.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(event) + "\n")
    except OSError:
        pass


def emit(obj):
    sys.stdout.write(json.dumps(obj))
    sys.stdout.flush()


# ---------------------------------------------------------------- git state

def repo_root(cwd):
    rc, out = run(["git", "rev-parse", "--show-toplevel"], cwd)
    return Path(out.strip()) if rc == 0 and out.strip() else None


def collect_changes(root):
    """Lines added since HEAD (tracked and untracked), change size, fingerprint."""
    base = "HEAD" if run(["git", "rev-parse", "--verify", "-q", "HEAD"], root)[0] == 0 else EMPTY_TREE
    _, diff = run(["git", "diff", base, "--unified=0", "--no-color", "--no-ext-diff",
                   "--", ".", ":(exclude).ndt"], root)
    added, changed, files, current = [], 0, set(), None
    for line in diff.splitlines():
        if line.startswith("+++ "):
            current = line[6:] if line.startswith("+++ b/") else None
            if current:
                files.add(current)
        elif line.startswith("--- ") or line.startswith("@@") or line.startswith("diff "):
            continue
        elif line.startswith("+"):
            changed += 1
            if current:
                added.append((current, line[1:]))
        elif line.startswith("-"):
            changed += 1

    _, out = run(["git", "ls-files", "--others", "--exclude-standard", "-z",
                  "--", ".", ":(exclude).ndt"], root)
    untracked_sig = []
    for rel in filter(None, out.split("\0")):
        path = root / rel
        try:
            st = path.stat()
        except OSError:
            continue
        files.add(rel)
        untracked_sig.append(f"{rel}:{st.st_size}:{st.st_mtime_ns}")
        if st.st_size > MAX_UNTRACKED_BYTES:
            continue
        try:
            raw = path.read_bytes()
        except OSError:
            continue
        if b"\0" in raw[:8192]:
            continue
        for text in raw.decode("utf-8", "replace").splitlines():
            changed += 1
            added.append((rel, text))

    return {
        "added": added,
        "changed_lines": changed,
        "files": sorted(files),
        "fingerprint": sha(diff, "\n".join(untracked_sig)),
    }


def tree_fingerprint(root, limit=5000):
    """Change signal for folders that are not git repositories."""
    sig, count = [], 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in {".git", ".ndt", "node_modules", ".venv",
                                                        "venv", "__pycache__", "dist", "build"}]
        for name in filenames:
            try:
                st = os.stat(os.path.join(dirpath, name))
            except OSError:
                continue
            sig.append(f"{dirpath}/{name}:{st.st_size}:{st.st_mtime_ns}")
            count += 1
            if count >= limit:
                return sha("\n".join(sorted(sig)))
    return sha("\n".join(sorted(sig)))


# ---------------------------------------------------------------- checks

def scan_unfinished(added, scans=ALL_SCANS):
    findings = []
    prev = {}
    for path, text in added:
        if Path(path).suffix.lower() in TEXT_EXTS_SKIPPED_FOR_SCAN:
            continue
        stripped = text.strip()
        if ("swallowed error" in scans and PASS_ONLY.match(text)
                and prev.get(path) and EXCEPT_ONLY.match(prev[path])):
            findings.append((path, "swallowed error", prev[path].strip() + " / " + stripped))
        prev[path] = text
        for label, rx in PATTERNS:
            if label in scans and rx.search(text):
                findings.append((path, label, stripped[:160]))
                break
    return findings


def parse_contract(text):
    goal, commands = "", []
    section, in_block, fence = None, False, ""
    for line in text.splitlines():
        s = line.strip()
        if not in_block and s.startswith("#"):
            heading = s.lstrip("#").strip().lower()
            section = heading
            continue
        if section == "goal" and not goal and s:
            goal = s
        if section == "verify":
            if not in_block and (s.startswith("```") or s.startswith("~~~")):
                in_block, fence = True, s[:3]
                continue
            if in_block and s.startswith(fence):
                in_block = False
                section = "verify-done"
                continue
            if in_block and s and not s.startswith("#"):
                commands.append(s)
    return goal, commands


def run_verify(root, commands, timeout=300, budget=840):
    started = time.time()
    for cmd in commands:
        remaining = budget - (time.time() - started)
        if remaining <= 5:
            return False, cmd, "timeout", "Verification exceeded its time budget. Use faster, targeted checks in the Verify block."
        env = dict(os.environ, NDT_VERIFY="1")
        try:
            p = subprocess.run(cmd, shell=True, cwd=root, env=env, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, timeout=min(timeout, remaining))
        except subprocess.TimeoutExpired as e:
            out = (e.output or b"").decode("utf-8", "replace")
            return False, cmd, "timeout", tail(out) or "(no output before timeout)"
        except OSError as e:
            return False, cmd, "error", str(e)
        if p.returncode != 0:
            return False, cmd, p.returncode, tail(p.stdout.decode("utf-8", "replace")) or "(no output)"
    return True, None, 0, ""


def tail(text):
    lines = text.rstrip().splitlines()[-TAIL_LINES:]
    out = "\n".join(lines)
    return out[-TAIL_CHARS:]


# ---------------------------------------------------------------- state

def load_state(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"sessions": {}}


def save_state(ndt_dir, state):
    ensure_ndt_dir(ndt_dir.parent)
    sessions = state.get("sessions", {})
    if len(sessions) > 20:
        keep = sorted(sessions.items(), key=lambda kv: kv[1].get("touched", 0))[-20:]
        state["sessions"] = dict(keep)
    (ndt_dir / "state.json").write_text(json.dumps(state, indent=1), encoding="utf-8")


# ---------------------------------------------------------------- baseline
# The session hook records the state of the repository when a session starts,
# so the gate judges only the work done in this session, not uncommitted work
# that was already there (yours, or another session's).

def baseline_path(session_id, root):
    key = sha(str(session_id), str(root))[:24]
    return ndt_home() / "baselines" / f"{key}.json"


def take_snapshot(root, is_git):
    if is_git:
        changes = collect_changes(root)
        return {"fingerprint": changes["fingerprint"],
                "changed_lines": changes["changed_lines"],
                "findings": [sha(*f) for f in scan_unfinished(changes["added"])]}
    return {"fingerprint": tree_fingerprint(root), "changed_lines": 0, "findings": []}


def record_baseline(session_id, cwd):
    """Called at session start. Never overwrites: resume and compaction keep the original."""
    cwd = Path(cwd)
    git_root = repo_root(cwd)
    root = git_root or cwd
    path = baseline_path(session_id, root)
    if path.exists():
        return
    snap = take_snapshot(root, bool(git_root))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(snap), encoding="utf-8")
    cutoff = time.time() - 14 * 86400
    for old in path.parent.glob("*.json"):
        try:
            if old.stat().st_mtime < cutoff:
                old.unlink()
        except OSError:
            pass


def load_baseline(session_id, root):
    try:
        return json.loads(baseline_path(session_id, root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


# ---------------------------------------------------------------- main

def fail(s, reasons, kinds, cmd, code, output, max_attempts, unchanged=False):
    """Record a failed check; send the agent back or, past the cap, let it stop."""
    s["attempts"] = s.get("attempts", 0) + 1
    s["last_failed"] = cmd
    if s["attempts"] > max_attempts:
        kinds.append("gave-up")
        return (f"No Duct Tape: `{cmd}` still fails after {max_attempts} attempts; "
                "letting the agent stop so you can decide.")
    lead = ("Nothing has changed since this check failed, so it still fails"
            if unchanged else "Verification failed")
    reasons.append(
        f"{lead} (attempt {s['attempts']}/{max_attempts}).\n"
        f"Command: `{cmd}` (exit {code})\n"
        f"Last lines of output:\n```\n{output}\n```\n"
        "Find and fix the root cause, then finish. Do not skip, delete or loosen tests, "
        "and do not edit the Verify block to get past this.")
    kinds.append("verify-failed")
    return None


def decide(event):
    cwd = Path(event.get("cwd") or os.getcwd())
    git_root = repo_root(cwd)
    root = git_root or cwd
    ndt_dir = root / ".ndt"
    cfg = load_settings(root)
    if not cfg["enabled"]:
        return {}, {"event": "off", "_log": cfg["log"]}

    contract_path = ndt_dir / "contract.md"
    contract = contract_path.read_text(encoding="utf-8", errors="replace") if contract_path.exists() else None
    changes = collect_changes(git_root) if git_root else None
    sid = str(event.get("session_id") or "default")

    # Nothing changed since this session started: there is no work of this session to judge.
    baseline = load_baseline(sid, root)
    if baseline:
        current = changes["fingerprint"] if changes else tree_fingerprint(root)
        if current == baseline.get("fingerprint"):
            return {}, {"event": "idle", "_log": cfg["log"]}
    else:
        baseline = {"fingerprint": None, "changed_lines": 0, "findings": []}

    if contract is None and (changes is None or changes["changed_lines"] == 0):
        return {}, {"event": "idle", "_log": cfg["log"]}

    state = load_state(ndt_dir / "state.json")
    s = state.setdefault("sessions", {}).setdefault(sid, {})
    s["touched"] = time.time()
    if not event.get("stop_hook_active"):
        s["attempts"] = 0  # a fresh turn, not a continuation forced by this gate

    reasons, kinds, system_message = [], [], None

    # 1. Unfinished work in the lines added.
    if changes:
        findings = scan_unfinished(changes["added"], cfg["scans"])
        acked = set(s.get("ack", [])) | set(baseline.get("findings", []))
        new = [f for f in findings if sha(*f) not in acked]
        if new:
            s["ack"] = sorted(set(s.get("ack", [])) | {sha(*f) for f in new})[-500:]
            shown = "\n".join(f"- {p} — {label}: `{line}`" for p, label, line in new[:MAX_FINDINGS_SHOWN])
            more = f"\n- …and {len(new) - MAX_FINDINGS_SHOWN} more" if len(new) > MAX_FINDINGS_SHOWN else ""
            reasons.append(
                "Possible unfinished or papered-over work in the lines you added:\n"
                f"{shown}{more}\n"
                "For each one: finish it properly now. If it genuinely belongs outside this task, "
                "keep it and list it under **Open** with the reason.")
            kinds.append("unfinished")

    # 2. A sizeable change with no definition of done.
    session_lines = changes["changed_lines"] - baseline.get("changed_lines", 0) if changes else 0
    if changes and contract is None and session_lines >= cfg["contract_threshold"] and not s.get("nudged"):
        s["nudged"] = True
        detected = detect_checks(root)
        hint = (" Checks this repository defines: " + ", ".join(f"`{c}`" for c in detected) + "."
                if detected else "")
        reasons.append(
            f"You changed about {session_lines} lines in this session, "
            "but there is no definition of done. Write `.ndt/contract.md` (Goal, Criteria, Verify) "
            f"for this task, run the checks, then finish.{hint} If nothing can be checked automatically, "
            "leave Verify empty and say under **Proof** how you checked.")
        kinds.append("no-contract")

    # 3. Run the contract's checks.
    if contract is not None:
        _, commands = parse_contract(contract)
        last_failed = s.get("last_failed")
        if last_failed and last_failed not in commands and not s.get("weaken_flagged"):
            s["weaken_flagged"] = True
            reasons.append(
                f"The check that was failing (`{last_failed}`) is no longer in the Verify block. "
                "If you removed it to get past the failure, put it back and fix the cause. "
                "If it was genuinely wrong, say why under **Open**.")
            kinds.append("check-removed")
        if commands:
            def fingerprint():
                return sha(changes["fingerprint"] if changes else tree_fingerprint(root), contract)

            fp = fingerprint()
            if fp == s.get("last_run_fp"):
                # Nothing changed since the last run: reuse its result instead of re-running.
                if s.get("last_run_ok"):
                    kinds.append("verified-cached")
                elif event.get("stop_hook_active"):
                    failure = (s.get("last_failed"), s.get("last_code"), s.get("last_output", ""))
                    system_message = fail(s, reasons, kinds, *failure, cfg["max_attempts"], unchanged=True)
                else:
                    kinds.append("known-failure")  # already reported; don't hold a new, unrelated turn
            else:
                ok, cmd, code, output = run_verify(root, commands, cfg["verify_timeout"], cfg["verify_budget"])
                if ok:
                    s.update(attempts=0, last_failed=None, weaken_flagged=False, last_run_ok=True)
                    if git_root:
                        changes = collect_changes(git_root)  # checks may rewrite files (formatters)
                    s["last_run_fp"] = fingerprint()
                    kinds.append("verified")
                else:
                    s.update(last_run_ok=False, last_run_fp=fp, last_code=code, last_output=output)
                    system_message = fail(s, reasons, kinds, cmd, code, output, cfg["max_attempts"])

    if reasons or contract is not None:
        save_state(ndt_dir, state)
    info = {"event": "block" if reasons else "allow", "kinds": kinds, "repo": root.name,
            "changed_lines": changes["changed_lines"] if changes else None,
            "attempts": s.get("attempts", 0), "profile": cfg["profile"], "_log": cfg["log"]}
    if reasons:
        body = "\n\n".join(f"{i}. {r}" for i, r in enumerate(reasons, 1)) if len(reasons) > 1 else reasons[0]
        return {"decision": "block", "reason": "No Duct Tape stop gate — not done yet.\n\n" + body}, info
    return ({"systemMessage": system_message} if system_message else {}), info


def main():
    try:
        raw = sys.stdin.read()
        event = json.loads(raw) if raw.strip() else {}
    except (OSError, ValueError):
        event = {}
    try:
        decision, info = decide(event)
    except Exception as e:  # fail open: never trap the agent because of a bug here
        decision, info = {}, {"event": "error", "error": f"{type(e).__name__}: {e}"}
    log_event(info, info.pop("_log", True))
    emit(decision)


if __name__ == "__main__":
    main()
