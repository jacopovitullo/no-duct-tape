"""Tests for lessons: correction detection, the lesson request, the lessons files and their checks."""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from test_controls import ControlCase
from test_hooks import contract

ROOT = Path(__file__).resolve().parent.parent
PROMPT = ROOT / "plugins" / "no-duct-tape" / "hooks" / "ndt_prompt.py"
sys.path.insert(0, str(ROOT / "plugins" / "no-duct-tape" / "hooks"))
import ndt_answer  # noqa: E402
import ndt_lessons  # noqa: E402

NO_PRINT_CHECK = "! grep -n 'print(' app.py"


class LessonCase(ControlCase):
    def prompt(self, text, session="s1"):
        event = {"session_id": session, "cwd": str(self.repo), "hook_event_name": "UserPromptSubmit",
                 "prompt": text}
        p = subprocess.run([sys.executable, str(PROMPT)], input=json.dumps(event), text=True,
                           capture_output=True, env=dict(os.environ, NDT_HOME=str(self.home)), timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout) if p.stdout.strip() else {}

    def events(self):
        path = self.home / "events.jsonl"
        return [json.loads(l) for l in path.read_text().splitlines()] if path.exists() else []


class CorrectionDetectionTests(unittest.TestCase):
    def test_corrections_in_english_and_italian(self):
        for text in ["no, that's wrong", "No.", "no", "That's not what I asked for", "I told you to use tabs",
                     "why did you delete the test?", "revert that", "it still doesn't work",
                     "non va bene", "no, non così", "Ti avevo detto di non toccare il database",
                     "è sbagliato", "non è quello che ti ho chiesto", "perché hai cambiato il nome?",
                     "ancora non funziona", "torna indietro"]:
            self.assertTrue(ndt_lessons.is_correction(text), text)

    def test_corrections_in_spanish_french_and_german(self):
        for text in ["no es lo que te pedí", "está mal", "te dije que no tocaras eso", "sigue sin funcionar",
                     "Ce n\u2019est pas ce que je voulais", "c'est faux", "Non, pas comme ça",
                     "ça ne marche toujours pas", "Das ist falsch", "nein", "Ich habe dir gesagt, keine Tabs",
                     "warum hast du das gelöscht?", "funktioniert immer noch nicht"]:
            self.assertTrue(ndt_lessons.is_correction(text), text)
        for text in ["agrega una página de login", "ajoute un test", "füge einen Test hinzu",
                     "non riesco a capire il codice", "Nonostante tutto, aggiungi X"]:
            self.assertFalse(ndt_lessons.is_correction(text), text)
        self.assertEqual(ndt_lessons.proposed_lessons("- Lección: usa tabs\n- Leçon : pas de print"),
                         ["usa tabs", "pas de print"])

    def test_ordinary_prompts_are_not_corrections(self):
        for text in ["add a login page", "no duct tape status", "No Duct Tape: turn it off here",
                     "notice the bug in parse()", "il login non funziona, sistemalo", "nothing else to add",
                     "Fix the README", "write `no, that's wrong` as the error message", "", None]:
            self.assertFalse(ndt_lessons.is_correction(text), text)

    def test_quoted_words_are_not_a_correction(self):
        self.assertFalse(ndt_lessons.is_correction('make the button say "that\'s wrong"'))

    def test_lesson_lines_are_found_outside_code(self):
        reply = "Done: fixed\nProof: tests\nOpen:\n- Lesson: never print in lib — check: `ruff check`\n"
        self.assertEqual(ndt_lessons.proposed_lessons(reply), ["never print in lib — check:"])
        self.assertEqual(ndt_lessons.proposed_lessons("**Lezione:** usa i tab"), ["usa i tab"])
        self.assertEqual(ndt_lessons.proposed_lessons("```\nLesson: inside code\n```"), [])

    def test_open_accepts_lesson_items_without_a_reason(self):
        reply = "Done: x\nProof: y\nOpen:\n- Lesson: use tabs\n- Lesson: none — it was a one-off\n"
        self.assertEqual(ndt_answer.check_open(reply), [])
        reply = "Done: x\nProof: y\nOpen: none\n- Lesson: use tabs\n"
        self.assertEqual(ndt_answer.check_open(reply), [])


class PromptHookTests(LessonCase):
    def test_correction_adds_context_marks_session_and_logs_without_text(self):
        out = self.prompt("no, that's not what I asked")
        ctx = out["hookSpecificOutput"]
        self.assertEqual(ctx["hookEventName"], "UserPromptSubmit")
        self.assertIn("Lesson:", ctx["additionalContext"])
        self.assertTrue(ndt_lessons.pending_path("s1").name in
                        [p.name for p in (self.home / "corrections").glob("*.json")])
        logged = [e for e in self.events() if e["event"] == "correction"]
        self.assertEqual(len(logged), 1)
        self.assertNotIn("asked", json.dumps(logged[0]))

    def test_ordinary_prompt_outputs_nothing(self):
        self.assertEqual(self.prompt("add a login page"), {})
        self.assertFalse((self.home / "corrections").exists())

    def test_lessons_off_or_plugin_off_outputs_nothing(self):
        self.ndt("set", "lessons", "off")
        self.assertEqual(self.prompt("no, that's wrong"), {})
        self.ndt("reset", "lessons")
        self.ndt("off")
        self.assertEqual(self.prompt("no, that's wrong"), {})

    def test_bad_input_fails_open(self):
        p = subprocess.run([sys.executable, str(PROMPT)], input="not json", text=True, capture_output=True,
                           env=dict(os.environ, NDT_HOME=str(self.home)), timeout=30)
        self.assertEqual(p.returncode, 0)
        self.assertEqual(p.stdout, "")


class LessonRequestTests(LessonCase):
    DONE = "Done: renamed it back\nProof: python3 -c 'import app' ran\nOpen: none"

    def test_reply_without_lesson_after_correction_is_blocked_once(self):
        self.prompt("no, I told you to keep the old name")
        self.assertBlocked(self.stop(message=self.DONE), "proposes no lesson", "Lesson: none")
        self.assertAllowed(self.stop(active=True, message=self.DONE + "\n"))

    def test_reply_with_a_lesson_passes(self):
        self.prompt("non va bene")
        self.assertAllowed(self.stop(message=self.DONE + "\n- Lesson: keep public names stable"))
        self.assertIn("lesson-proposed", [k for e in self.events() for k in e.get("kinds", [])])

    def test_lesson_none_passes(self):
        self.prompt("no, that's wrong")
        self.assertAllowed(self.stop(message="Done: fixed\nProof: ran it\nOpen:\n- Lesson: none — a one-off typo"))

    def test_no_correction_no_request(self):
        self.prompt("rename it")
        self.assertAllowed(self.stop(message=self.DONE))

    def test_other_sessions_are_not_affected(self):
        self.prompt("no, that's wrong", session="other")
        self.assertAllowed(self.stop(message=self.DONE))

    def test_lessons_off_skips_the_request(self):
        self.prompt("no, that's wrong")
        self.ndt("set", "lessons", "off")
        self.assertAllowed(self.stop(message=self.DONE))


class LessonCommandTests(LessonCase):
    def test_add_list_remove(self):
        out = self.ndt("lesson", "add", "Never print in library code", "--check", NO_PRINT_CHECK).stdout
        self.assertIn("with a check", out)
        self.ndt("lesson", "add", "Reply in Italian", "--global")
        listing = self.ndt("lessons").stdout
        self.assertIn("1. Never print in library code  [check: " + NO_PRINT_CHECK + "]", listing)
        self.assertIn("1. Reply in Italian", listing)
        text = (self.repo / "NDT_LESSONS.md").read_text()
        self.assertIn("# No Duct Tape lessons", text)
        self.assertEqual(ndt_lessons.read_lessons(self.repo / "NDT_LESSONS.md")[0]["check"], NO_PRINT_CHECK)
        self.assertIn("Lessons: 1 in this repository (1 with a check), 1 global.", self.ndt("status").stdout)
        self.assertIn("removed", self.ndt("lesson", "remove", "1").stdout)
        self.assertEqual(ndt_lessons.read_lessons(self.repo / "NDT_LESSONS.md"), [])
        self.assertIn("# No Duct Tape lessons", (self.repo / "NDT_LESSONS.md").read_text())

    def test_refusals(self):
        self.ndt("lesson", "add", "Use tabs")
        self.assertIn("already saved", self.ndt("lesson", "add", "use tabs.", ok=False).stderr)
        self.assertIn("take no check", self.ndt("lesson", "add", "x", "--check", "true", "--global", ok=False).stderr)
        self.assertIn("backticks", self.ndt("lesson", "add", "use `x`", ok=False).stderr)
        self.assertIn("no lesson 5", self.ndt("lesson", "remove", "5", ok=False).stderr)
        self.ndt("set", "max_lessons", "2")
        self.ndt("lesson", "add", "Second")
        self.assertIn("cap is 2", self.ndt("lesson", "add", "Third", ok=False).stderr)

    def test_user_notes_in_the_file_are_kept(self):
        (self.repo / "NDT_LESSONS.md").write_text("# Ours\n\nTeam notes stay.\n\n- 2026-01-01 · Old rule\n\nFooter.\n")
        self.ndt("lesson", "add", "New rule")
        text = (self.repo / "NDT_LESSONS.md").read_text()
        self.assertIn("Team notes stay.", text)
        self.assertIn("Footer.", text)
        self.assertLess(text.index("Old rule"), text.index("New rule"))
        self.assertLess(text.index("New rule"), text.index("Footer."))

    def test_stats_count_corrections(self):
        self.prompt("no, that's wrong")
        self.assertIn("Corrections noticed in your messages: 1", self.ndt("stats").stdout)


class LessonSessionTests(LessonCase):
    def test_session_loads_lessons(self):
        self.ndt("lesson", "add", "Never print", "--check", NO_PRINT_CHECK)
        self.ndt("lesson", "add", "Reply in Italian", "--global")
        out = self.session()
        self.assertIn("## Lessons", out)
        self.assertIn("- Never print (the stop gate runs", out)
        self.assertIn("- Reply in Italian", out)
        self.assertIn("No Duct Tape — working standard", out)

    def test_baseline_only_prints_lessons_only(self):
        self.assertEqual(self.session("s9", "startup", "--baseline-only"), "")
        self.ndt("lesson", "add", "Never print")
        out = self.session("s10", "startup", "--baseline-only")
        self.assertIn("## Lessons", out)
        self.assertNotIn("working standard", out)

    def test_lessons_off_are_not_loaded(self):
        self.ndt("lesson", "add", "Never print")
        self.ndt("set", "lessons", "off")
        out = self.session()
        self.assertNotIn("Never print", out)
        self.assertIn("Lessons are turned off here", out)


class LessonCheckTests(LessonCase):
    def setUp(self):
        super().setUp()
        self.ndt("lesson", "add", "No print in app.py", "--check", NO_PRINT_CHECK)
        self.git("add", ".")
        self.git("commit", "-qm", "lessons")
        self.session()

    def test_broken_lesson_blocks_and_fix_allows(self):
        self.write("app.py", "def add(a, b):\n    print(a)\n    return a + b\n")
        out = self.stop(leftovers="off")
        self.assertBlocked(out, "breaks a lesson", "No print in app.py", NO_PRINT_CHECK)
        self.write("app.py", "def add(a, b):\n    return a + b + 0\n")
        self.assertAllowed(self.stop(active=True))
        self.assertIn("lesson-verified", [k for e in self.events() for k in e.get("kinds", [])])

    def test_no_work_in_the_session_runs_nothing(self):
        self.assertAllowed(self.stop())
        self.assertNotIn("lesson-verified", [k for e in self.events() for k in e.get("kinds", [])])

    def test_unchanged_failure_does_not_hold_a_new_turn_and_gives_up(self):
        self.write("app.py", "def add(a, b):\n    print(a)\n    return a + b\n")
        self.ndt("set", "max_attempts", "2")
        self.ndt("set", "leftovers", "off")
        self.assertBlocked(self.stop(), "breaks a lesson")
        self.assertAllowed(self.stop())  # a new turn: already reported
        self.assertBlocked(self.stop(active=True), "Nothing has changed since it failed", "attempt 1/2")
        self.assertBlocked(self.stop(active=True), "attempt 2/2")
        out = self.stop(active=True)
        self.assertAllowed(out)
        self.assertIn("still fails after 2 attempts", out.get("systemMessage", ""))

    def test_passing_result_is_cached(self):
        self.write("app.py", "def add(a, b):\n    return b + a\n")
        self.assertAllowed(self.stop())
        self.assertAllowed(self.stop())
        kinds = [k for e in self.events() for k in e.get("kinds", [])]
        self.assertIn("lesson-verified", kinds)
        self.assertIn("lesson-verified-cached", kinds)

    def test_lessons_off_skips_the_checks(self):
        self.write("app.py", "def add(a, b):\n    print(a)\n    return a + b\n")
        self.ndt("set", "lessons", "off")
        self.ndt("set", "leftovers", "off")
        self.assertAllowed(self.stop())

    def test_check_already_in_the_contract_runs_once(self):
        self.write(".ndt/contract.md", contract(NO_PRINT_CHECK))
        self.write("app.py", "def add(a, b):\n    return b + a\n")
        self.assertAllowed(self.stop())
        kinds = [k for e in self.events() for k in e.get("kinds", [])]
        self.assertIn("verified", kinds)
        self.assertNotIn("lesson-verified", kinds)


if __name__ == "__main__":
    unittest.main()
