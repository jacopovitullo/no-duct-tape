#!/usr/bin/env python3
"""No Duct Tape stop gate: a Stop hook for Claude Code and Codex.

When the agent tries to end its turn, this script:
  0. checks the final reply for defects passed off as done (always; see ndt_answer.py);
  1. scans the lines added this session for unfinished work (TODOs, stubs,
     skipped tests, swallowed errors, suppressed checks) and leftovers
     (debug output, commented-out code);
  2. asks for a definition of done when a sizeable change has none, and in
     design work for real options in it;
  3. requires the project's test suite in the Verify block;
  4. runs the Verify commands from .ndt/contract.md and, if one fails,
     sends the agent back to work with the failing output;
  5. after the user corrected the agent, asks once for a proposed lesson in the
     reply, and runs the checks of the repository's approved lessons
     (NDT_LESSONS.md, see ndt_lessons.py).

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
from ndt_lib import (ALL_SCANS, detect_checks, detect_test_suites, ensure_ndt_dir,  # noqa: E402
                     is_test_command, load_settings, ndt_home)
import ndt_answer  # noqa: E402
import ndt_lessons  # noqa: E402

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

# Leftovers (rule 6): debug output outside tests, and blocks of commented-out code.
DEBUG_PRINT = re.compile(
    r"^\s*(print\(|pprint\(|console\.(log|debug|dir|trace)\(|dbg!\(|fmt\.Print(ln|f)?\(|"
    r"breakpoint\(\)|debugger\s*;?\s*$|import pdb\b|pdb\.set_trace\(\))")
COMMENTED_CODE = re.compile(
    r"^\s*(#|//)\s*(def |class |if .+:\s*$|for .+:\s*$|while |return\b|import |from \S+ import |"
    r"const |let |var |function\b|[\w.\[\]]+\s*(=|\+=|-=)\s*\S|[\w.]+\(.*\)\s*;?\s*$|[{}]\s*$)")
NOT_CODE_COMMENT = re.compile(r"^\s*(#!|#\s*(noqa|type:|pragma|-\*-)|//\s*(eslint|@ts-|nolint))")
TEST_PATH = re.compile(r"(^|/)(tests?|__tests__|spec|specs|testing)/|(^|/)(test_[^/]*|[^/]*_test\.\w+|"
                       r"[^/]*\.(test|spec)\.\w+|conftest\.py)$")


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

def scan_unfinished(added, scans=ALL_SCANS, leftovers=True):
    findings = []
    prev = {}
    comment_run = {}  # path -> (first line of the current run of commented-out code, length)
    for path, text in added:
        if Path(path).suffix.lower() in TEXT_EXTS_SKIPPED_FOR_SCAN:
            continue
        stripped = text.strip()
        if leftovers:
            if COMMENTED_CODE.match(text) and not NOT_CODE_COMMENT.match(text):
                first, n = comment_run.get(path, (stripped, 0))
                comment_run[path] = (first, n + 1)
                if n + 1 == 2:  # two or more consecutive lines: a block, reported once
                    findings.append((path, "commented-out code", first[:160]))
            else:
                comment_run.pop(path, None)
            if DEBUG_PRINT.match(text) and not TEST_PATH.search(path):
                findings.append((path, "debug output left in", stripped[:160]))
                prev[path] = text
                continue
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
    """Sections of .ndt/contract.md: goal, criteria, options, chosen, verify commands."""
    c = {"goal": "", "criteria": [], "unchecked": [], "has_boxes": False,
         "options": [], "chosen": "", "has_options": False, "commands": []}
    section, in_block, fence = None, False, ""
    for line in text.splitlines():
        s = line.strip()
        if not in_block and s.startswith("#"):
            section = s.lstrip("#").strip().lower()
            if section in ("options", "opzioni"):
                c["has_options"] = True
            continue
        if section == "goal" and not c["goal"] and s:
            c["goal"] = s
        elif section in ("criteria", "criteri") and re.match(r"^[-*+]\s+", s):
            box = re.match(r"^[-*+]\s+\[([ xX])\]\s*(.*)$", s)
            if box:
                c["has_boxes"] = True
                item = box.group(2).strip()
                if box.group(1) == " ":
                    c["unchecked"].append(item)
            else:
                item = re.sub(r"^[-*+]\s+", "", s)
            if item:
                c["criteria"].append(item)
        elif section in ("options", "opzioni"):
            if re.match(r"^(chosen|scelta)\s*:", s, re.I):
                c["chosen"] = s
            elif re.match(r"^[-*+]\s+", s):
                c["options"].append(s)
        elif section == "verify":
            if not in_block and (s.startswith("```") or s.startswith("~~~")):
                in_block, fence = True, s[:3]
                continue
            if in_block and s.startswith(fence):
                in_block = False
                section = "verify-done"
                continue
            if in_block and s and not s.startswith("#"):
                c["commands"].append(s)
    return c


def option_words(option):
    option = re.sub(r"\b(cost|costo|risk|rischio|smallest|minimal|minimum|minim\w*|opzione|option)\b\s*:?",
                    " ", option, flags=re.I)
    filler = {"the", "and", "for", "one", "with", "that", "una", "uno", "per", "con", "del", "che"}
    return {w for w in re.findall(r"[a-z0-9]{3,}", option.lower()) if w not in filler}


SMALLEST = re.compile(r"smallest|minimal|minimum|più piccola|minima|minimo", re.I)


def options_problems(c):
    """What a design contract's ## Options section is missing (rule 4)."""
    if not c["has_options"]:
        return ["there is no `## Options` section"]
    problems = []
    if len(c["options"]) < 3:
        problems.append(f"it lists {len(c['options'])} option(s); at least 3 are needed")
    incomplete = [o for o in c["options"]
                  if not (re.search(r"\b(cost|costo)\b", o, re.I) and re.search(r"\b(risk|rischio)\b", o, re.I))]
    if incomplete:
        problems.append("these options lack a cost or a risk: " + "; ".join(f"`{o[:80]}`" for o in incomplete[:3]))
    if c["options"] and not any(SMALLEST.search(o) for o in c["options"]):
        problems.append("none of them is marked as the smallest, e.g. `- A (smallest): …`")
    for i, a in enumerate(c["options"]):
        wa = option_words(a)
        for b in c["options"][i + 1:]:
            wb = option_words(b)
            if wa and wb and len(wa & wb) / min(len(wa), len(wb)) >= 0.7:
                problems.append(f"two options say nearly the same thing: `{a[:60]}` and `{b[:60]}`")
                break
        else:
            continue
        break
    chosen = re.sub(r"^(chosen|scelta)\s*:\s*", "", c["chosen"], flags=re.I)
    if not chosen:
        problems.append("there is no `Chosen: <option> — <reason>` line")
    elif len(chosen.split()) < 4:
        problems.append("`Chosen:` gives no reason")
    return problems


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


ANSWER_BLOCKS_PER_TURN = 3  # loop guard: replies are checked once each, and at most this many per turn


def answer_store_path(sid):
    return ndt_home() / "answers" / f"{sha(str(sid))[:24]}.json"


def check_final_answer(event, sid, criteria, cfg):
    """Rule 3: the final reply must not leave defects. Returns (reason or None, kinds)."""
    if not cfg["answer_check"]:
        return None, []
    text, _source = ndt_answer.final_message(event)
    if text is None:
        return None, ["answer-check-skipped"]  # no reply text from this agent: skipped, never guessed
    path = answer_store_path(sid)
    try:
        store = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        store = {"acked": [], "turn_blocks": 0}
    if not event.get("stop_hook_active"):
        store["turn_blocks"] = 0
    key = sha(text)
    if key in store.get("acked", []):
        return None, ["answer-seen"]
    found = ndt_answer.check_answer(text, criteria)
    if not found:
        return None, []
    store["acked"] = (store.get("acked", []) + [key])[-200:]
    capped = store.get("turn_blocks", 0) >= ANSWER_BLOCKS_PER_TURN
    if not capped:
        store["turn_blocks"] = store.get("turn_blocks", 0) + 1
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(store), encoding="utf-8")
    except OSError:
        pass
    if capped:
        return None, ["answer-cap"]
    shown = "\n".join(f"- {problem}" for _, problem in found[:MAX_FINDINGS_SHOWN])
    reason = ("Your final reply doesn't read as complete work:\n" + shown + "\n" + ndt_answer.ANSWER_HELP)
    return reason, sorted({k for k, _ in found})


def check_lesson_proposed(event, sid, cfg):
    """After a correction (marked by ndt_prompt.py), the reply must propose a lesson. Asked once."""
    if not cfg["lessons"] or not ndt_lessons.take_correction(sid):
        return None, []
    text, _source = ndt_answer.final_message(event)
    if text is None:
        return None, ["lesson-check-skipped"]
    if ndt_lessons.proposed_lessons(text):
        return None, ["lesson-proposed"]
    return ndt_lessons.GATE_REASON, ["no-lesson"]


def run_lesson_checks(s, root, changes, contract_commands, reasons, kinds, cfg, stop_hook_active):
    """Run the checks of the repository's lessons on this session's work (git repositories only).

    Returns a system message when the attempt cap is passed, else None."""
    checks = [(rule, cmd) for rule, cmd in ndt_lessons.repo_checks(root) if cmd not in contract_commands]
    if not checks:
        return None
    try:
        lessons_text = (root / ndt_lessons.REPO_FILE).read_text(encoding="utf-8", errors="replace")
    except OSError:
        lessons_text = ""

    def fingerprint(current):
        return sha(current["fingerprint"], lessons_text)

    if not stop_hook_active:
        s["lesson_attempts"] = 0
    fp = fingerprint(changes)
    if fp == s.get("lesson_fp"):
        if s.get("lesson_ok"):
            kinds.append("lesson-verified-cached")
            return None
        if not stop_hook_active:
            kinds.append("known-failure")  # already reported; don't hold a new, unrelated turn
            return None
        failed = s.get("lesson_failed") or {}
        rule, cmd, code, output = failed.get("rule"), failed.get("cmd"), failed.get("code"), failed.get("output", "")
        unchanged = True
    else:
        ok, cmd, code, output = run_verify(root, [c for _, c in checks], cfg["verify_timeout"], cfg["verify_budget"])
        if ok:
            s.update(lesson_ok=True, lesson_failed=None, lesson_attempts=0)
            s["lesson_fp"] = fingerprint(collect_changes(root))  # checks may rewrite files (formatters)
            kinds.append("lesson-verified")
            return None
        rule = next((r for r, c in checks if c == cmd), "")
        s.update(lesson_ok=False, lesson_fp=fp,
                 lesson_failed={"rule": rule, "cmd": cmd, "code": code, "output": output})
        unchanged = False
    s["lesson_attempts"] = s.get("lesson_attempts", 0) + 1
    if s["lesson_attempts"] > cfg["max_attempts"]:
        kinds.append("lesson-gave-up")
        return (f"No Duct Tape: the check of the lesson “{rule}” (`{cmd}`) still fails after "
                f"{cfg['max_attempts']} attempts; letting the agent stop so you can decide.")
    lead = "Nothing has changed since it failed, so it still fails" if unchanged else "It fails"
    reasons.append(
        f"Your work breaks a lesson the user approved in {ndt_lessons.REPO_FILE}: “{rule}”. "
        f"{lead} (attempt {s['lesson_attempts']}/{cfg['max_attempts']}).\n"
        f"Command: `{cmd}` (exit {code})\n"
        f"Last lines of output:\n```\n{output}\n```\n"
        "Fix the work so the lesson holds. Do not edit or remove the lesson to get past this: if it no longer "
        "fits, say so under **Open** as `Decision: <what> — <why>`.")
    kinds.append("lesson-failed")
    return None


def has_commits(git_root):
    return run(["git", "rev-parse", "--verify", "-q", "HEAD"], git_root)[0] == 0


def decide(event):
    cwd = Path(event.get("cwd") or os.getcwd())
    git_root = repo_root(cwd)
    root = git_root or cwd
    ndt_dir = root / ".ndt"
    cfg = load_settings(root)
    if not cfg["enabled"]:
        return {}, {"event": "off", "_log": cfg["log"]}

    sid = str(event.get("session_id") or "default")
    contract_path = ndt_dir / "contract.md"
    contract = contract_path.read_text(encoding="utf-8", errors="replace") if contract_path.exists() else None
    c = parse_contract(contract) if contract is not None else None
    changes = collect_changes(git_root) if git_root else None
    reasons, kinds, system_message = [], [], None

    baseline = load_baseline(sid, root)
    # The contract's criteria apply to this reply only if the contract was written in this session.
    criteria_current = False
    if c is not None:
        try:
            started = baseline_path(sid, root).stat().st_mtime if baseline else 0
            criteria_current = contract_path.stat().st_mtime >= started - 1
        except OSError:
            criteria_current = baseline is None

    # Rule 3: the final reply, checked on every stop, everyday work and questions included.
    answer_reason, answer_kinds = check_final_answer(event, sid, c["criteria"] if criteria_current else [], cfg)
    kinds += answer_kinds
    if answer_reason:
        reasons.append(answer_reason)
    lesson_reason, lesson_kinds = check_lesson_proposed(event, sid, cfg)
    kinds += lesson_kinds
    if lesson_reason:
        reasons.append(lesson_reason)

    # Nothing changed in this session: no work to judge beyond the reply.
    idle = False
    if baseline:
        current = changes["fingerprint"] if changes else tree_fingerprint(root)
        idle = current == baseline.get("fingerprint")
    else:
        baseline = {"fingerprint": None, "changed_lines": 0, "findings": []}
    if contract is None and (changes is None or changes["changed_lines"] == 0):
        idle = True
    if idle:
        return finish(reasons, kinds, None, root, changes, {}, cfg, idle=True)

    state = load_state(ndt_dir / "state.json")
    s = state.setdefault("sessions", {}).setdefault(sid, {})
    s["touched"] = time.time()
    if not event.get("stop_hook_active"):
        s["attempts"] = 0  # a fresh turn, not a continuation forced by this gate
        s["criteria_attempts"] = 0

    # 1. Unfinished work and leftovers in the lines added this session.
    if changes:
        findings = scan_unfinished(changes["added"], cfg["scans"], cfg["leftovers"])
        acked = set(s.get("ack", [])) | set(baseline.get("findings", []))
        new = [f for f in findings if sha(*f) not in acked]
        if new:
            s["ack"] = sorted(set(s.get("ack", [])) | {sha(*f) for f in new})[-500:]
            shown = "\n".join(f"- {p} — {label}: `{line}`" for p, label, line in new[:MAX_FINDINGS_SHOWN])
            more = f"\n- …and {len(new) - MAX_FINDINGS_SHOWN} more" if len(new) > MAX_FINDINGS_SHOWN else ""
            reasons.append(
                "Possible unfinished work or leftovers in the lines you added:\n"
                f"{shown}{more}\n"
                "Finish or remove each one now. If a flagged line is intended (for example a command-line "
                "tool's real output), keep it: each line is raised only once. If it is a problem outside "
                "this task, put it under **Open** as `Out of scope: <what> — <why>`.")
            kinds.append("unfinished")

    # 2. Design work: a contract, and (rule 4) real options in it.
    session_lines = changes["changed_lines"] - baseline.get("changed_lines", 0) if changes else 0
    new_repo = bool(git_root) and not has_commits(git_root)
    design = cfg["design_options"] and (session_lines >= cfg["contract_threshold"] or new_repo)
    needs_contract = session_lines >= cfg["contract_threshold"] or design
    if changes and contract is None and needs_contract and not s.get("nudged"):
        s["nudged"] = True
        detected = detect_checks(root)
        hint = (" Checks this repository defines: " + ", ".join(f"`{x}`" for x in detected) + "."
                if detected else "")
        what = "Goal, Criteria, Options, Verify" if design else "Goal, Criteria, Verify"
        options = (" This is design work, so the contract needs `## Options`: at least three, the smallest "
                   "among them, one line each with cost and risk, and `Chosen: <option> — <reason>`."
                   if design else "")
        reasons.append(
            f"You changed about {session_lines} lines in this session"
            + (" of a repository with no commits yet" if new_repo else "")
            + f", but there is no definition of done. Write `.ndt/contract.md` ({what}) for this task, "
            f"run the checks, then finish.{options}{hint} If nothing can be checked automatically, "
            "leave Verify empty and say under **Proof** how you checked.")
        kinds.append("no-contract")
    if changes and c is not None and design:
        problems = options_problems(c)
        key = sha(*problems) if problems else None
        if problems and key != s.get("options_flagged"):
            s["options_flagged"] = key
            reasons.append(
                "This is design work, but the contract's options are incomplete: " + "; ".join(problems) + ". "
                "Compare at least three options, the smallest among them, one line each with cost and risk, "
                "and write `Chosen: <option> — <why it is the smallest that meets every criterion>`.")
            kinds.append("no-options")

    # 3. Rule 5: the project's test suite must be in Verify.
    if c is not None and cfg["require_tests"]:
        suites = detect_test_suites(root)
        if suites and not any(is_test_command(cmd) for cmd in c["commands"]):
            key = sha(*suites, *c["commands"])
            if key != s.get("tests_flagged"):
                s["tests_flagged"] = key
                reasons.append(
                    "The Verify block doesn't run this repository's test suite. Add "
                    + " or ".join(f"`{x}`" for x in suites)
                    + " (a targeted run of the relevant tests counts), run it, then finish.")
                kinds.append("no-test-suite")

    # 4. Rule 7: the definition of done must be ticked off, criterion by criterion.
    if c is not None and criteria_current and cfg["require_ticked"] and c["criteria"]:
        if not c["has_boxes"]:
            missing = ("the Criteria are not checkboxes, so there is nothing to tick off; write each one as "
                       "`- [ ] …` and tick it only once you have run the check that proves it")
        elif c["unchecked"]:
            missing = ("these criteria are still unticked: "
                       + "; ".join(f"`{x[:80]}`" for x in c["unchecked"][:MAX_FINDINGS_SHOWN]))
        else:
            missing = None
        if missing:
            s["criteria_attempts"] = s.get("criteria_attempts", 0) + 1
            if s["criteria_attempts"] > cfg["max_attempts"]:
                kinds.append("criteria-gave-up")
            else:
                reasons.append(
                    "The contract's definition of done is not met: " + missing + ". Do the work each one "
                    "describes, run its check and tick it. If one is genuinely the user's call, raise it under "
                    "**Open** as `Decision: <what> — <why>` and take it out of the Criteria.")
                kinds.append("criteria-unticked")

    # 5. Run the contract's checks.
    if c is not None:
        commands = c["commands"]
        last_failed = s.get("last_failed")
        if last_failed and last_failed not in commands and not s.get("weaken_flagged"):
            s["weaken_flagged"] = True
            reasons.append(
                f"The check that was failing (`{last_failed}`) is no longer in the Verify block. "
                "If you removed it to get past the failure, put it back and fix the cause. "
                "If you are sure it is wrong, ask the user under **Open** as `Decision: … — …`.")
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

    # 6. The checks of the lessons the user approved for this repository.
    lessons_ran = False
    if cfg["lessons"] and git_root:
        before = len(kinds)
        message = run_lesson_checks(s, root, changes, c["commands"] if c else [], reasons, kinds, cfg,
                                    event.get("stop_hook_active"))
        system_message = system_message or message
        lessons_ran = len(kinds) > before

    if reasons or contract is not None or lessons_ran:
        save_state(ndt_dir, state)
    return finish(reasons, kinds, system_message, root, changes, s, cfg)


def finish(reasons, kinds, system_message, root, changes, s, cfg, idle=False):
    event = "block" if reasons else ("idle" if idle else "allow")
    info = {"event": event, "kinds": kinds, "repo": root.name,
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
