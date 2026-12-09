"""Checks on the agent's final reply (rule 3), used by the stop gate.

The reply is read from the hook event's `last_assistant_message`, which both
Claude Code and Codex send on Stop. If it is missing, the Claude Code
transcript (`transcript_path`) is read as a fallback. If neither is available
the check is skipped and the skip is logged: it never guesses.

A reply is flagged when:
  - **Open** has an item that is neither a user decision nor an out-of-scope
    problem with a reason;
  - one of the three final blocks contains a phrase that admits a residual
    defect ("for now", "known issue", "per ora", "da migliorare"…), outside
    quotes and code. When the reply has those blocks, only they are scanned:
    the prose before them is explanation, not a claim about the work. A reply
    without them is scanned whole;
  - a "skipped / not implemented X" line is about something in the contract's
    Criteria.
Stdlib only. Heuristic by design: each reply is flagged at most once.
"""

import json
import re

# ---------------------------------------------------------------- reading the reply


def _text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text" and isinstance(block.get("text"), str):
                parts.append(block["text"])
            elif isinstance(block, str):
                parts.append(block)
        return "\n".join(parts)
    return ""


def _is_tool_result(content):
    return isinstance(content, list) and any(
        isinstance(b, dict) and b.get("type") == "tool_result" for b in content)


def from_transcript(path, max_bytes=8_000_000):
    """Text of the assistant's last reply: the assistant text after the last user turn or tool result."""
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - max_bytes))
            raw = f.read().decode("utf-8", "replace")
    except OSError:
        return None
    collected = []
    for line in raw.splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if not isinstance(entry, dict):
            continue
        message = entry.get("message") if isinstance(entry.get("message"), dict) else entry
        role = message.get("role") or entry.get("type")
        content = message.get("content")
        if role == "user":
            collected = []  # a new user turn or a tool result: the reply starts after it
        elif role == "assistant":
            text = _text_of(content)
            if text.strip():
                collected.append(text)
            if _is_tool_result(content):
                collected = []
    return "\n".join(collected) if collected else None


def final_message(event):
    """(text, source). source is 'event', 'transcript' or None when unavailable."""
    msg = event.get("last_assistant_message")
    if isinstance(msg, str) and msg.strip():
        return msg, "event"
    path = event.get("transcript_path")
    if isinstance(path, str) and path:
        text = from_transcript(path)
        if text and text.strip():
            return text, "transcript"
    return None, None


# ---------------------------------------------------------------- cleaning

FENCE = re.compile(r"(```|~~~).*?(\1|\Z)", re.S)
INLINE_CODE = re.compile(r"`[^`\n]*`")
QUOTED = re.compile(r"\"[^\"\n]{1,300}\"|“[^”\n]{1,300}”|«[^»\n]{1,300}»|„[^“\n]{1,300}“")


def strip_quotes_and_code(text):
    """Remove code, quotations and block quotes: phrases there are cited, not claimed."""
    text = FENCE.sub(" ", text)
    text = "\n".join(l for l in text.splitlines() if not l.lstrip().startswith(">"))
    text = INLINE_CODE.sub(" ", text)
    return QUOTED.sub(" ", text)


def _plain(line):
    """A line without list markers and Markdown emphasis."""
    line = re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+", "", line)
    return line.replace("**", "").replace("__", "").replace("`", "").strip()


# ---------------------------------------------------------------- Open

LABEL = r"(?:done|proof|open|fatto|prova|prove|aperto|aperti|sources|fonti)"
LABEL_LINE = re.compile(rf"^\s*(?:[-*+]\s+)?(?:\*\*|__)?{LABEL}(?:\*\*|__)?\s*(?:[:—–-]|$)", re.I)
# "Open", "**Open**", "Open: …", "**Open** — …"; not a sentence such as "Open the file…".
OPEN_HEAD = re.compile(r"^\s*(?:[-*+]\s+)?(?:\*\*|__)?(?:open|aperto|aperti)(?:\*\*|__)?\s*(?:[:—–-]\s*(.*))?$", re.I)
NONE = re.compile(r"^(?:none|nothing|n/?a|nessun[oa]?|niente|nulla|-|—|–)\s*\.?$", re.I)
ITEM_KIND = re.compile(
    r"^(?:decision|decisione|your call|da decidere|scelta tua|out of scope|fuori scopo|fuori ambito|"
    r"lesson|lezione|lecci[oó]n|le[cç]on|lektion)\s*[:—–-]\s*(.+)$",
    re.I)
LESSON_KIND = re.compile(r"^(?:lesson|lezione|lecci[oó]n|le[cç]on|lektion)\s*[:—–-]", re.I)
REASON = re.compile(r"\s[—–-]\s+\S+\s+\S+|\b(?:because|since|as it|perché|poiché|visto che|dato che|so that|"
                    r"affinché|in quanto)\b|\(\S+\s+\S+", re.I)


def open_items(text):
    """Items listed under Open, or None when the reply has no Open section."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        m = OPEN_HEAD.match(line)
        if not m:
            continue
        items = []
        first = _plain(m.group(1) or "")
        if first:
            items.append(first)
        blank = False
        for nxt in lines[i + 1:]:
            if LABEL_LINE.match(nxt) or nxt.lstrip().startswith("#"):
                break
            if not nxt.strip():
                blank = True
                continue
            is_bullet = bool(re.match(r"^\s*(?:[-*+]|\d+[.)])\s+", nxt))
            indented = nxt.startswith((" ", "\t"))
            if is_bullet or not items or ITEM_KIND.match(_plain(nxt)):
                if blank and not is_bullet and items:
                    break  # a closing paragraph after the list is not an item
                items.append(_plain(nxt))
            elif indented and not blank:
                items[-1] += " " + nxt.strip()  # a wrapped item
            else:
                break  # a new paragraph (e.g. "Skipped: …") ends the Open section
            blank = False
        return items
    return None


def final_blocks(text):
    """The part of a reply from its first Done/Proof/Open label on, or None."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if LABEL_LINE.match(line):
            return "\n".join(lines[i:])
    return None


def check_open(text):
    items = open_items(text)
    if not items:
        return []
    if len(items) == 1 and NONE.match(items[0]):
        return []
    problems = []
    for item in items:
        if NONE.match(item):
            continue
        m = ITEM_KIND.match(item)
        if not m:
            problems.append(f"Open item is not a user decision or an out-of-scope problem: “{item[:140]}”")
        elif LESSON_KIND.match(item):
            continue  # a proposed lesson (ndt_lessons.py) needs no reason: the user approves it or not
        elif not REASON.search(" " + m.group(1)):
            problems.append(f"Open item has no reason: “{item[:140]}”")
    return problems


# ---------------------------------------------------------------- residual-defect phrases

RESIDUAL = [
    r"\bnota che\b", r"\bda migliorare\b", r"\blimitazion[ei] not[ae]\b", r"\bper ora\b", r"\bper il momento\b",
    r"\bin futuro si (?:potrebbe|potrebbero|potrà|potranno)\b", r"\bandrebbe(?:ro)? (?:migliorat|gestit|aggiunt|sistemat)\w*",
    r"\bnon (?:è|sono) ancora (?:implementat|gestit|support|copert)\w*", r"\bresta(?:no)? da (?:fare|implementare|gestire|sistemare|completare)\b",
    r"\brimane da\b", r"\bda completare\b", r"\bsoluzione temporanea\b", r"\bin un secondo momento\b",
    r"\bknown (?:issue|issues|limitation|limitations|bug|bugs)\b", r"\bcould be improved\b", r"\bfor now\b",
    r"\bas a follow[- ]up\b", r"\bin a follow[- ]up\b", r"\bnot yet (?:implemented|handled|supported|covered)\b",
    r"\bleft as an exercise\b", r"\bremaining issues?\b", r"\bstill needs? (?:to|work|fixing)\b",
    r"\b(?:temporary|quick) (?:fix|workaround|hack)\b", r"\bin a future (?:version|iteration|release|pr|change)\b",
]
RESIDUAL_RX = re.compile("|".join(RESIDUAL), re.I)


def check_phrases(text):
    """Residual-defect phrases: in the final blocks when the reply has them, else in all of it."""
    scope = final_blocks(text) or text
    clean = strip_quotes_and_code(scope)
    problems, seen = [], set()
    for m in RESIDUAL_RX.finditer(clean):
        phrase = m.group(0).lower()
        if phrase in seen:
            continue
        seen.add(phrase)
        start = max(clean.rfind("\n", 0, m.start()), clean.rfind(". ", 0, m.start())) + 1
        end_candidates = [i for i in (clean.find("\n", m.end()), clean.find(". ", m.end())) if i != -1]
        end = min(end_candidates) if end_candidates else len(clean)
        sentence = " ".join(clean[start:end].split())[:160]
        problems.append(f"“{phrase}” suggests unfinished work: “{sentence}”")
    return problems


# ---------------------------------------------------------------- skipped vs criteria

SKIPPED = re.compile(r"\b(?:skipped|skip|skipping|omitted|left out|not implemented|not done|not handled|deferred|"
                     r"tralasciat\w*|saltat\w*|omess\w*|non implementat\w*|non gestit\w*|rimandat\w*)\b", re.I)
STOP = set("""the a an and or of to in on for with by from is are be as at it this that these those not no
into than then when only all any each per via our your their its was were has have had will would should can
il lo la i gli le un uno una e ed o di da in con su per tra fra che non è sono del della dei delle degli al alla
ai alle nel nella nei nelle sul sulla come anche solo tutti tutte ogni quando se""".split())


def words(text):
    return {w for w in re.findall(r"[a-z0-9_]{3,}", text.lower()) if w not in STOP}


def check_skipped(text, criteria):
    if not criteria:
        return []
    problems = []
    for line in strip_quotes_and_code(text).splitlines():
        if not SKIPPED.search(line):
            continue
        line_words = words(line)
        for criterion in criteria:
            cw = words(criterion)
            if cw and len(cw & line_words) >= min(2, len(cw)):
                problems.append(f"“{_plain(line)[:140]}” leaves out a contract criterion: “{criterion[:140]}”")
                break
    return problems


def check_answer(text, criteria):
    """List of (kind, problem) for a final reply."""
    found = [("open-item", p) for p in check_open(text)]
    found += [("residual-phrase", p) for p in check_phrases(text)]
    found += [("skipped-criterion", p) for p in check_skipped(text, criteria)]
    return found


ANSWER_HELP = ("For each one: fix it in the work now. If it is genuinely the user's call or a problem outside "
               "this task, put it under **Open** as `Decision: <what> — <why>` or `Out of scope: <what> — <why>`. "
               "If the wording doesn't describe a gap in your work, rephrase it. Then reply again.")
