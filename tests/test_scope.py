"""Tests for the "minimum but complete" rules (branch scopo-completo).

Rule 3: the final reply is checked on every stop (everyday work and questions included).
Rule 4: design work needs real options in the contract.
Rule 5: the project's test suite must be in Verify.
Rule 6: leftovers (debug output, commented-out code) are flagged.
Rule 7: every contract criterion is ticked, with its proof, before the reply.
Plus coexistence with a minimalist standard in the context (ponytail style).
"""

import json
import os
import subprocess
import sys
import tempfile
import textwrap
import time
from pathlib import Path

from test_hooks import STOP, HookCase

CLEAN = "**Done** — added `parse_duration`.\n**Proof** — `pytest -q`: 12 passed.\n**Open** — none"


def design_contract(options=None, chosen="Chosen: A — smallest option that meets every criterion",
                    verify="true", criteria=("Malformed input raises ValueError",)):
    if options is None:
        options = ["- A (smallest): one regex — cost: 20 lines — risk: harder to extend",
                   "- B: hand-written tokenizer — cost: 80 lines — risk: more code to test",
                   "- C: third-party parser — cost: new dependency — risk: supply chain"]
    body = "## Goal\nParse durations\n\n## Criteria\n" + "".join(f"- [x] {c}\n" for c in criteria)
    if options is not False:
        body += "\n## Options\n" + "\n".join(options) + "\n" + (chosen + "\n" if chosen else "")
    return body + f"\n## Verify\n```sh\n{verify}\n```\n"


class ScopeCase(HookCase):
    def ndt(self, *args):
        script = Path(__file__).resolve().parent.parent / "plugins/no-duct-tape/skills/ndt/scripts/ndt.py"
        p = subprocess.run([sys.executable, str(script), *args], cwd=self.repo, capture_output=True, text=True,
                           env=dict(os.environ, NDT_HOME=str(self.home)))
        self.assertEqual(p.returncode, 0, p.stderr)

    def big_change(self, lines=60, name="big.py"):
        self.write(name, "".join(f"X{i} = {i}\n" for i in range(lines)))

    def kinds_logged(self):
        log = self.home / "events.jsonl"
        return [k for line in log.read_text().splitlines() for k in json.loads(line).get("kinds", [])]


# ---------------------------------------------------------------- rule 3: the final reply

class AnswerCheckTests(ScopeCase):
    def test_clean_reply_to_a_question_passes(self):
        self.assertEqual(self.stop(message=CLEAN), {})

    def test_residual_defect_phrase_blocks_even_without_changes(self):
        out = self.stop(message="Done: fixed the parser. There is a known issue with leap seconds.")
        self.assertBlocked(out, "known issue")

    def test_same_message_is_blocked_only_once(self):
        msg = "Fixed it. Could be improved later."
        self.assertBlocked(self.stop(message=msg))
        self.assertEqual(self.stop(active=True, message=msg), {})

    def test_italian_phrases(self):
        self.assertBlocked(self.stop(message="Fatto. Per ora gli errori di rete non sono gestiti."), "per ora")
        self.assertBlocked(self.stop(session="s2", message="Ho aggiunto la funzione; limitazione nota: niente fusi orari."),
                           "limitazione nota")

    def test_phrase_inside_a_quote_of_the_user_passes(self):
        msg = 'Hai scritto "per ora va bene così", quindi ho lasciato il formato invariato.\n\n' + CLEAN
        self.assertEqual(self.stop(message=msg), {})

    def test_note_in_a_normal_sentence_passes(self):
        msg = "Note: the function returns seconds as an int.\n\n" + CLEAN
        self.assertEqual(self.stop(message=msg), {})

    def test_phrases_in_code_blocks_pass(self):
        msg = "Here's the config:\n```python\n# for now this is the default\nTIMEOUT = 5\n```\n" + CLEAN
        self.assertEqual(self.stop(message=msg), {})

    def test_open_none_variants_pass(self):
        for i, open_line in enumerate(["**Open** — none", "Open: none.", "**Open**: nessuno", "Open — niente"]):
            self.assertEqual(self.stop(session=f"n{i}", message=f"**Done** — x\n**Proof** — y\n{open_line}"), {})

    def test_open_item_that_is_a_defect_blocks(self):
        msg = "**Done** — export\n**Proof** — tests pass\n**Open**\n- the CSV export is slow on big files"
        self.assertBlocked(self.stop(message=msg), "not a user decision or an out-of-scope problem")

    def test_open_decision_and_out_of_scope_with_reason_pass(self):
        msg = ("**Done** — export\n**Proof** — tests pass\n**Open**\n"
               "- Decision: Postgres or SQLite — it depends on where you host it\n"
               "- Out of scope: `billing/test_tax.py` is flaky — it fails on CI about once a day\n\n"
               "Let me know if you want me to look at the billing test next.")
        self.assertEqual(self.stop(message=msg), {})

    def test_open_item_without_reason_blocks(self):
        msg = "**Done** — x\n**Proof** — y\n**Open**\n- Decision: pick a database"
        self.assertBlocked(self.stop(message=msg), "has no reason")

    def test_sentence_starting_with_open_is_not_a_section(self):
        msg = "Open the settings page and you'll see the new toggle.\n\n" + CLEAN
        self.assertEqual(self.stop(message=msg), {})

    def test_skipped_item_in_criteria_blocks(self):
        self.write(".ndt/contract.md", design_contract(options=False, criteria=["CSV headers are escaped"]))
        msg = CLEAN + "\nSkipped: escaping of CSV headers."
        self.assertBlocked(self.stop(message=msg), "leaves out a contract criterion")

    def test_skipped_item_not_in_criteria_passes(self):
        self.write(".ndt/contract.md", design_contract(options=False, criteria=["CSV headers are escaped"]))
        msg = CLEAN + "\nSkipped: a caching layer (not requested)."
        self.assertAllowed(self.stop(message=msg))

    def test_criteria_of_an_older_contract_are_not_applied(self):
        self.write(".ndt/contract.md", design_contract(options=False, criteria=["CSV headers are escaped"]))
        old = time.time() - 3600
        os.utime(self.repo / ".ndt" / "contract.md", (old, old))
        self.session()
        self.assertEqual(self.stop(message="Skipped: CSV headers escaping, you asked only about dates."), {})

    def test_transcript_fallback(self):
        transcript = self.tmp / "t.jsonl"
        lines = [
            {"type": "user", "message": {"role": "user", "content": "fix the parser"}},
            {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "Looking."},
                                                                              {"type": "tool_use", "id": "1"}]}},
            {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "1"}]}},
            {"type": "assistant", "message": {"role": "assistant",
                                              "content": [{"type": "text", "text": "Done. Known issue: no leap years."}]}},
        ]
        transcript.write_text("\n".join(json.dumps(x) for x in lines) + "\n")
        self.assertBlocked(self.stop(transcript=transcript), "known issue")

    def test_transcript_only_the_last_reply_counts(self):
        transcript = self.tmp / "t.jsonl"
        lines = [
            {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "For now, reading."}]}},
            {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "1"}]}},
            {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": CLEAN}]}},
        ]
        transcript.write_text("\n".join(json.dumps(x) for x in lines) + "\n")
        self.assertEqual(self.stop(transcript=transcript), {})

    def test_no_reply_available_skips_explicitly(self):
        self.assertEqual(self.stop(), {})
        self.assertIn("answer-check-skipped", self.kinds_logged())

    def test_active_in_relaxed_profile_and_off_only_explicitly(self):
        self.ndt("profile", "relaxed")
        self.assertBlocked(self.stop(message="Done, as a follow-up we can add retries."), "as a follow-up")
        self.ndt("set", "answer_check", "off")
        self.assertEqual(self.stop(session="s2", message="Done, as a follow-up we can add retries."), {})

    def test_loop_guard_caps_blocks_per_turn(self):
        msgs = [f"Attempt {i}: done for now." for i in range(4)]
        self.assertBlocked(self.stop(message=msgs[0]))
        self.assertBlocked(self.stop(active=True, message=msgs[1]))
        self.assertBlocked(self.stop(active=True, message=msgs[2]))
        self.assertEqual(self.stop(active=True, message=msgs[3]), {})
        self.assertIn("answer-cap", self.kinds_logged())


    def test_phrase_in_the_explanation_before_the_blocks_passes(self):
        msg = ("Per ora il parser accetta solo secondi, come avevi chiesto: la nota che segue spiega il formato.\n\n"
               + CLEAN)
        self.assertEqual(self.stop(message=msg), {})

    def test_phrase_inside_the_blocks_still_blocks(self):
        msg = "**Done** — parser\n**Proof** — `pytest -q`: ok\n**Open** — none\n\nPer ora i fusi orari no."
        self.assertBlocked(self.stop(message=msg), "per ora")


# ---------------------------------------------------------------- rule 7: criteria ticked off

class TickedCriteriaTests(ScopeCase):
    def unticked(self, **kw):
        return design_contract(options=False, **kw).replace("- [x]", "- [ ]")

    def test_unticked_criterion_blocks(self):
        self.write("app.py", "def f():\n    return 1\n")
        self.write(".ndt/contract.md", self.unticked())
        self.assertBlocked(self.stop(message=CLEAN), "still unticked", "Malformed input raises ValueError")

    def test_all_ticked_passes(self):
        self.write("app.py", "def f():\n    return 1\n")
        self.write(".ndt/contract.md", design_contract(options=False))
        self.assertAllowed(self.stop(message=CLEAN))

    def test_criteria_without_checkboxes_block(self):
        self.write("app.py", "def f():\n    return 1\n")
        self.write(".ndt/contract.md", design_contract(options=False).replace("- [x] ", "- "))
        self.assertBlocked(self.stop(message=CLEAN), "not checkboxes")

    def test_relaxed_does_not_require_ticking(self):
        self.ndt("profile", "relaxed")
        self.write("app.py", "def f():\n    return 1\n")
        self.write(".ndt/contract.md", self.unticked())
        self.assertAllowed(self.stop(message=CLEAN))

    def test_an_older_contract_is_not_applied(self):
        self.write("app.py", "def f():\n    return 1\n")
        self.write(".ndt/contract.md", self.unticked())
        old = time.time() - 3600
        os.utime(self.repo / ".ndt" / "contract.md", (old, old))
        self.session()
        self.assertAllowed(self.stop(message=CLEAN))

    def test_it_gives_up_after_max_attempts(self):
        self.ndt("set", "max_attempts", "2")
        self.write("app.py", "def f():\n    return 1\n")
        self.write(".ndt/contract.md", self.unticked())
        self.assertBlocked(self.stop(message=CLEAN), "still unticked")
        self.assertBlocked(self.stop(active=True, message=CLEAN + " "), "still unticked")
        self.assertAllowed(self.stop(active=True, message=CLEAN + "  "))
        self.assertIn("criteria-gave-up", self.kinds_logged())


# ---------------------------------------------------------------- everyday work

class EverydayTests(ScopeCase):
    def test_small_edit_with_clean_reply_needs_no_contract_or_options(self):
        self.write("app.py", "def add(a, b):\n    return a + b\n\n\ndef sub(a, b):\n    return a - b\n")
        self.assertEqual(self.stop(message=CLEAN), {})

    def test_small_edit_with_done_but_reply_blocks(self):
        self.write("app.py", "def add(a, b):\n    return a + b + 0\n")
        self.assertBlocked(self.stop(message="Fixed. For now negative numbers aren't handled."), "for now")

    def test_small_edit_with_debug_print_blocks(self):
        self.write("app.py", "def add(a, b):\n    print(a, b)\n    return a + b\n")
        self.assertBlocked(self.stop(message=CLEAN), "debug output left in")


# ---------------------------------------------------------------- rule 4: options in design work

class DesignOptionsTests(ScopeCase):
    def test_design_contract_without_options_blocks(self):
        self.big_change()
        self.write(".ndt/contract.md", design_contract(options=False))
        self.assertBlocked(self.stop(message=CLEAN), "no `## Options` section")

    def test_valid_options_pass(self):
        self.big_change()
        self.write(".ndt/contract.md", design_contract())
        self.assertAllowed(self.stop(message=CLEAN))

    def test_incomplete_options_are_named(self):
        self.big_change()
        self.write(".ndt/contract.md", design_contract(
            options=["- A: regex — cost: low", "- B: tokenizer — cost: medium — risk: more code"], chosen=""))
        out = self.stop(message=CLEAN)
        self.assertBlocked(out, "at least 3 are needed", "lack a cost or a risk", "marked as the smallest",
                           "no `Chosen:")

    def test_chosen_without_reason_blocks(self):
        self.big_change()
        self.write(".ndt/contract.md", design_contract(chosen="Chosen: A"))
        self.assertBlocked(self.stop(message=CLEAN), "gives no reason")

    def test_same_options_problem_is_raised_once(self):
        self.big_change()
        self.write(".ndt/contract.md", design_contract(options=False))
        self.assertBlocked(self.stop(message=CLEAN))
        self.assertAllowed(self.stop(active=True, message=CLEAN + " "))

    def test_missing_contract_in_design_work_asks_for_options(self):
        self.big_change()
        self.assertBlocked(self.stop(message=CLEAN), "no definition of done", "## Options")

    def test_repo_without_commits_is_design_work_even_when_small(self):
        fresh = self.tmp / "fresh"
        fresh.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=fresh, check=True)
        (fresh / "main.py").write_text("print('hello')\n")
        event = {"session_id": "f", "cwd": str(fresh), "stop_hook_active": False, "last_assistant_message": CLEAN}
        p = subprocess.run([sys.executable, str(STOP)], input=json.dumps(event), text=True, capture_output=True,
                           env=dict(os.environ, NDT_HOME=str(self.home)))
        out = json.loads(p.stdout)
        self.assertBlocked(out, "no commits yet", "## Options")

    def test_everyday_edit_with_contract_needs_no_options(self):
        self.write("app.py", "def add(a, b):\n    return a + b + 0\n")
        self.write(".ndt/contract.md", design_contract(options=False))
        self.assertAllowed(self.stop(message=CLEAN))

    def test_near_duplicate_options_block(self):
        self.big_change()
        self.write(".ndt/contract.md", design_contract(options=[
            "- A (smallest): one regex for the durations — cost: 20 lines — risk: harder to extend",
            "- B: a single regex for durations — cost: 20 lines — risk: hard to extend",
            "- C: third-party parser — cost: new dependency — risk: supply chain"]))
        self.assertBlocked(self.stop(message=CLEAN), "nearly the same thing")

    def test_relaxed_does_not_require_options(self):
        self.ndt("profile", "relaxed")
        self.big_change(200)
        self.write(".ndt/contract.md", design_contract(options=False))
        self.assertAllowed(self.stop(message=CLEAN))


# ---------------------------------------------------------------- rule 5: test suite in Verify

class TestSuiteTests(ScopeCase):
    def setUp(self):
        super().setUp()
        self.write("tests/test_app.py", "from app import add\n\n\ndef test_add():\n    assert add(1, 2) == 3\n")
        self.git("add", ".")
        self.git("commit", "-qm", "tests")

    def test_verify_without_the_suite_blocks(self):
        self.write(".ndt/contract.md", design_contract(options=False, verify="ruff check ."))
        self.assertBlocked(self.stop(message=CLEAN), "doesn't run this repository's test suite",
                           "python3 -m pytest -q")

    def test_targeted_run_of_the_suite_passes(self):
        # `echo` stands in for pytest so the test doesn't depend on pytest being installed.
        self.write(".ndt/contract.md", design_contract(options=False, verify="echo pytest -q tests/test_app.py"))
        self.assertAllowed(self.stop(message=CLEAN))

    def test_relaxed_does_not_require_the_suite(self):
        self.ndt("profile", "relaxed")
        self.write(".ndt/contract.md", design_contract(options=False, verify="true"))
        self.assertAllowed(self.stop(message=CLEAN))

    def test_repo_without_a_suite_is_not_affected(self):
        (self.repo / "tests" / "test_app.py").unlink()
        self.git("commit", "-qam", "drop tests")
        self.write(".ndt/contract.md", design_contract(options=False, verify="true"))
        self.assertAllowed(self.stop(message=CLEAN))


# ---------------------------------------------------------------- rule 6: leftovers

class LeftoverTests(ScopeCase):
    def test_debug_output_in_app_code(self):
        self.write("src/app.js", "export function f(x) {\n  console.log('x is', x);\n  return x;\n}\n")
        self.assertBlocked(self.stop(), "debug output left in")
        self.write("lib.rs", "fn f(x: i32) -> i32 {\n    dbg!(x);\n    x\n}\n")
        self.assertBlocked(self.stop(active=True), "dbg!(x)")

    def test_print_inside_tests_is_fine(self):
        self.write("tests/test_x.py", "def test_x():\n    print('debugging the fixture')\n    assert True\n")
        self.write("app_test.go", "func TestX(t *testing.T) {\n\tfmt.Println(\"x\")\n}\n")
        self.assertEqual(self.stop(), {})

    def test_commented_out_code_block(self):
        self.write("app.py", "def add(a, b):\n    # result = a + b\n    # return result\n    return a + b\n")
        self.assertBlocked(self.stop(), "commented-out code")

    def test_prose_comments_are_fine(self):
        self.write("app.py", "def add(a, b):\n    # Add two numbers; callers pass ints.\n"
                             "    # Overflow can't happen in Python.\n    return a + b\n")
        self.assertEqual(self.stop(), {})

    def test_single_commented_line_is_fine(self):
        self.write("app.py", "def add(a, b):\n    # return early when both are zero\n    return a + b\n")
        self.assertEqual(self.stop(), {})

    def test_active_in_relaxed_and_off_only_explicitly(self):
        self.ndt("profile", "relaxed")
        self.write("app.py", "def add(a, b):\n    print(a)\n    return a + b\n")
        self.assertBlocked(self.stop(), "debug output left in")
        self.ndt("set", "leftovers", "off")
        self.write("other.py", "def f(x):\n    print(x)\n    return x\n")
        self.assertEqual(self.stop(session="s2"), {})


# ---------------------------------------------------------------- coexistence with a minimalist standard

PONYTAIL_STYLE = textwrap.dedent("""\
    Ponytail rules: write only what the task needs. Before writing code, stop at the first rung that holds:
    does this need to exist, is it already in the codebase, does the standard library do it.
    Every reply ends by stating what was skipped or not checked, plus any risk the user should know.
    Mark deliberate shortcuts with `shortcut:` comments.""")


class CoexistenceTests(ScopeCase):
    def transcript_with(self, final):
        path = self.tmp / "ponytail.jsonl"
        lines = [
            {"type": "system", "message": {"role": "system", "content": PONYTAIL_STYLE}},
            {"type": "user", "message": {"role": "user", "content": "Add parse_duration; malformed input must fail."}},
            {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": final}]}},
        ]
        path.write_text("\n".join(json.dumps(x) for x in lines) + "\n")
        return path

    def setUp(self):
        super().setUp()
        self.write("durations.py", "import re\n\n\ndef parse_duration(s):\n    return int(re.fullmatch(r'(\\d+)s', s)[1])\n")
        self.write(".ndt/contract.md", design_contract(options=False, criteria=[
            "parse_duration('90s') returns 90", "Malformed input raises ValueError"]))

    def test_minimal_complete_reply_passes(self):
        final = (CLEAN + "\nSkipped: a cache for parsed values (not requested). Not checked: Windows line endings "
                 "(no input file involved).")
        self.assertAllowed(self.stop(message=final, transcript=self.transcript_with(final)))

    def test_skipping_a_requested_criterion_is_blocked(self):
        final = CLEAN + "\nSkipped: raising ValueError on malformed input."
        out = self.stop(message=final, transcript=self.transcript_with(final))
        self.assertBlocked(out, "leaves out a contract criterion", "Malformed input raises ValueError")

    def test_minimalist_rules_in_context_are_not_checked(self):
        # The minimalist standard lives in the context; only the final reply is read.
        self.assertAllowed(self.stop(transcript=self.transcript_with(CLEAN)))


if __name__ == "__main__":
    import unittest
    unittest.main()
