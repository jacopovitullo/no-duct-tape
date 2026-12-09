"""Lessons: rules the user approved after correcting the agent.

  - Corrections are detected in the user's message (see ndt_prompt.py); the
    session is marked, and the stop gate asks the agent once to propose a
    lesson in its reply (`Lesson: <rule>` or `Lesson: none — <why>`).
  - The agent never saves a lesson on its own: the user approves it, then the
    `ndt` skill writes it with `lesson add`.
  - Repository lessons live in <repo>/NDT_LESSONS.md, versioned with the code,
    so every lesson shows up in a diff. Personal lessons live in
    ~/.ndt/lessons.md and apply everywhere.
  - A lesson may carry a check command. The stop gate runs repository lessons'
    checks whenever the session changed something, so those lessons are
    enforced, not only remembered. Global lessons take no check: a command
    rarely means the same thing in every repository.

Stdlib only.
"""

import hashlib
import json
import re
import time
from pathlib import Path

from ndt_answer import strip_quotes_and_code
from ndt_lib import ndt_home

REPO_FILE = "NDT_LESSONS.md"
MAX_RULE_CHARS = 200
HEADERS = {
    "repo": """# No Duct Tape lessons

Rules the user approved after correcting a coding agent in this repository. The agent loads them
at the start of every session; the stop gate runs the check of each lesson that has one.
Manage them by asking the agent ("show the lessons", "remove lesson 2") or edit this file.
""",
    "global": """# No Duct Tape lessons — everywhere

Rules the user approved after correcting a coding agent. The agent loads them at the start of every
session, in every repository. Manage them by asking the agent ("show the lessons") or edit this file.
""",
}

LINE = re.compile(r"^\s*[-*]\s+(?:(\d{4}-\d{2}-\d{2})\s*·\s*)?(.+?)"
                  r"(?:\s+[—–-]+\s*check:\s*`([^`]+)`)?\s*$")


# ---------------------------------------------------------------- files

def lessons_path(scope, root=None):
    return ndt_home() / "lessons.md" if scope == "global" else Path(root) / REPO_FILE


def read_lessons(path):
    """[{date, rule, check}] from a lessons file; missing or unreadable means none."""
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    lessons = []
    for line in text.splitlines():
        m = LINE.match(line)
        if m:
            lessons.append({"date": m.group(1) or "", "rule": m.group(2).strip(),
                            "check": (m.group(3) or "").strip()})
    return lessons


def format_lesson(lesson):
    date = f"{lesson['date']} · " if lesson.get("date") else ""
    check = f" — check: `{lesson['check']}`" if lesson.get("check") else ""
    return f"- {date}{lesson['rule']}{check}"


def _write(path, lessons, scope):
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        text = HEADERS[scope]
    # Keep everything that is not a lesson line (the header, notes the user wrote) and
    # put the lessons where the first one was, or at the end.
    kept, insert_at = [], None
    for line in text.splitlines():
        if LINE.match(line):
            if insert_at is None:
                insert_at = len(kept)
            continue
        kept.append(line)
    if insert_at is None:
        while kept and not kept[-1].strip():
            kept.pop()
        kept.append("")
        insert_at = len(kept)
    body = kept[:insert_at] + [format_lesson(l) for l in lessons] + kept[insert_at:]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(body).rstrip("\n") + "\n", encoding="utf-8")


def _norm(rule):
    return " ".join(re.sub(r"[^\w\s]", " ", rule.lower()).split())


def add_lesson(scope, root, rule, check="", cap=20):
    """Append a lesson. Raises ValueError with a message for the user."""
    rule = " ".join(str(rule).split())
    check = " ".join(str(check or "").split())
    if not rule:
        raise ValueError("the lesson is empty")
    if len(rule) > MAX_RULE_CHARS:
        raise ValueError(f"keep a lesson to one line of at most {MAX_RULE_CHARS} characters")
    if "`" in rule or "`" in check:
        raise ValueError("backticks are not allowed in a lesson or its check")
    if check and scope == "global":
        raise ValueError("global lessons take no check: a command rarely means the same thing in every "
                         "repository. Save it for this repository instead")
    path = lessons_path(scope, root)
    lessons = read_lessons(path)
    if any(_norm(l["rule"]) == _norm(rule) for l in lessons):
        raise ValueError("this lesson is already saved")
    if len(lessons) >= cap:
        raise ValueError(f"there are already {len(lessons)} lessons (the cap is {cap}). Merge or remove one "
                         "first, or raise the cap with `set max_lessons N`")
    lessons.append({"date": time.strftime("%Y-%m-%d"), "rule": rule, "check": check})
    _write(path, lessons, scope)
    return path, len(lessons)


def remove_lesson(scope, root, number):
    """Remove lesson number N (1-based). Returns the removed lesson. Raises ValueError."""
    path = lessons_path(scope, root)
    lessons = read_lessons(path)
    if not 1 <= number <= len(lessons):
        raise ValueError(f"there is no lesson {number}; there are {len(lessons)}")
    removed = lessons.pop(number - 1)
    _write(path, lessons, scope)
    return removed


def session_text(root):
    """The lessons block added to the agent's context at session start, or ''."""
    sections = []
    for scope, title in (("global", "everywhere"), ("repo", "this repository")):
        lessons = read_lessons(lessons_path(scope, root))
        if lessons:
            sections.append(f"Lessons for {title}:\n" + "\n".join(
                f"- {l['rule']}" + (f" (the stop gate runs `{l['check']}`)" if l["check"] else "")
                for l in lessons))
    if not sections:
        return ""
    return ("## Lessons\nThe user approved these after correcting earlier work. Follow them.\n\n"
            + "\n\n".join(sections))


def repo_checks(root):
    """(rule, command) for every repository lesson that has a check."""
    return [(l["rule"], l["check"]) for l in read_lessons(lessons_path("repo", root)) if l["check"]]


# ---------------------------------------------------------------- corrections

# A message that reads as the user rejecting the agent's last work. Matched on the user's
# words only (quotes and code removed), case-insensitive. Heuristic by design.
CORRECTION = [
    # a bare "no" opening the message: "no.", "no, …", "no!" or "no" alone, and "no, not that"
    r"^\s*(?:no+|non|nein|nope)\s*(?:[,.!;:]|$)",
    r"^\s*no+\s+(?:non|not|that|this|quello|questo|così|cosi|aspetta|wait|wrong|sbagli\w*)\b",
    # English
    r"\bthat(?:'s| is) (?:wrong|not (?:right|it|correct|what i (?:asked|wanted|meant)))\b",
    r"\bnot what i (?:asked|wanted|meant|said)\b", r"\b(?:this|it) is wrong\b", r"\byou got it wrong\b",
    r"\bi (?:told|asked) you (?:to|not to)\b", r"\bi said (?:not to|to)\b", r"\bwhy did you\b",
    r"\bdon'?t do that\b", r"\b(?:undo|revert) (?:that|this|it)\b", r"\byou (?:broke|ignored|missed)\b",
    r"\b(?:still|it) (?:doesn'?t|does not) work\b", r"\bstill (?:broken|wrong|failing)\b",
    # Italian
    r"\bnon va bene\b", r"\bnon (?:è|e'|e) (?:quello|questo|ciò|cio') che\b",
    r"\bnon (?:è|e'|e) (?:giusto|corretto)\b", r"\bsbagliat[oaie]\b",
    r"\bti avevo (?:detto|chiesto)\b", r"\bte l'?avevo detto\b",
    r"\bho detto (?:di|che|non)\b", r"\bnon ti ho chiesto\b", r"\bperch[eé] hai\b",
    r"\b(?:ancora non funziona|non funziona ancora|continua a non funzionare)\b",
    r"\bancora (?:rotto|non va)\b", r"\btorna indietro\b",
    r"\bannulla (?:tutto|questo|quello|la modifica)\b", r"\brifallo\b", r"\bnon così\b", r"\bnon cosi\b",
    # Spanish
    r"\bno es (?:lo que|correcto|eso)\b", r"\best[aá] mal\b", r"\bte (?:dije|ped[ií])\b",
    r"\bpor qu[eé] (?:has|hiciste)\b", r"\bsigue sin funcionar\b", r"\bdeshaz(?:lo)?\b", r"\bas[ií] no\b",
    # French
    r"\bce n'?est pas (?:ça|ca|ce que|correct|bon)\b", r"\bc'?est faux\b", r"\bje (?:t'|vous )ai dit\b",
    r"\bpourquoi (?:as-tu|tu as|avez-vous)\b", r"\bne marche (?:toujours|plus) pas\b",
    r"\bne fonctionne toujours pas\b", r"\bannule (?:ça|ca|cela)\b", r"\bpas comme ça\b",
    # German
    r"\bdas ist (?:falsch|nicht richtig)\b", r"\bnicht (?:das|was ich) (?:wollte|meinte|gemeint)\b",
    r"\bich (?:habe dir|hab dir|hatte dir) (?:doch )?gesagt\b", r"\bwarum hast du\b",
    r"\bfunktioniert (?:immer )?noch nicht\b", r"\bmach das r[üu]ckg[äa]ngig\b",
]
CORRECTION_RX = re.compile("|".join(CORRECTION), re.I | re.M)
NOT_A_CORRECTION = re.compile(r"^\s*no[- ]?duct[- ]?tape\b", re.I)


def is_correction(prompt):
    if not isinstance(prompt, str) or not prompt.strip():
        return False
    text = strip_quotes_and_code(prompt.replace("\u2019", "'"))
    if NOT_A_CORRECTION.match(text):
        return False
    return bool(CORRECTION_RX.search(text))


LESSON_LINE = re.compile(
    r"^\s*(?:[-*+]\s+)?(?:\*\*|__)?(?:lesson|lezione|lecci[oó]n|le[cç]on|lektion)(?:\*\*|__)?\s*:\s*(?:\*\*|__)?\s*(\S.*)$", re.I | re.M)


def proposed_lessons(text):
    """`Lesson:` lines in a reply, outside quotes and code."""
    return [m.group(1).strip() for m in LESSON_LINE.finditer(strip_quotes_and_code(text or ""))]


def pending_path(session_id):
    key = hashlib.sha256(str(session_id).encode("utf-8", "replace")).hexdigest()[:24]
    return ndt_home() / "corrections" / f"{key}.json"


def mark_correction(session_id, root):
    path = pending_path(session_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"repo": str(root), "ts": time.time()}), encoding="utf-8")
    cutoff = time.time() - 14 * 86400
    for old in path.parent.glob("*.json"):
        try:
            if old.stat().st_mtime < cutoff:
                old.unlink()
        except OSError:
            continue


def take_correction(session_id):
    """True if the session has a pending correction; clears it."""
    path = pending_path(session_id)
    if not path.exists():
        return False
    try:
        path.unlink()
    except OSError:
        return False
    return True


TURNED_OFF = "## Lessons\nLessons are turned off here: don't read or apply NDT_LESSONS.md, and don't propose lessons."

PROMPT_CONTEXT = (
    "No Duct Tape: the user's message reads as a correction of your earlier work. Fix it at the cause. "
    "Then, under **Open**, propose one lesson so it doesn't happen again: `Lesson: <rule in one line>`, "
    "followed by ` — check: <command>` when a command can catch the mistake (prefer that to a rule). "
    "If the message was not a correction, or the fix doesn't generalise, write `Lesson: none — <why>`. "
    "Never save a lesson yourself: the user approves it first, then use the `ndt` skill (`lesson add`).")

GATE_REASON = (
    "The user's last message read as a correction, but your reply proposes no lesson. Under **Open**, add "
    "`Lesson: <rule in one line>`, with ` — check: <command>` when a command can catch the mistake, or "
    "`Lesson: none — <why>` if it was not a correction or doesn't generalise. Don't save it: the user "
    "approves it first.")
