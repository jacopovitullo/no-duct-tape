"""End-to-end tests for the No Duct Tape hooks, run against throwaway git repositories.

    python3 -m unittest discover -s tests -v
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STOP = ROOT / "plugins" / "no-duct-tape" / "hooks" / "ndt_stop.py"
SESSION = ROOT / "plugins" / "no-duct-tape" / "hooks" / "ndt_session.py"


def contract(*commands, goal="Make the thing work"):
    body = "\n".join(commands)
    return f"## Goal\n{goal}\n\n## Criteria\n- [x] it works\n\n## Verify\n```sh\n{body}\n```\n"


class HookCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ndt-test-"))
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        self.home = self.tmp / "home"
        self.git("init", "-q")
        self.git("config", "user.email", "t@example.com")
        self.git("config", "user.name", "t")
        (self.repo / "app.py").write_text("def add(a, b):\n    return a + b\n")
        self.git("add", ".")
        self.git("commit", "-qm", "init")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.repo, check=True, capture_output=True)

    def write(self, rel, text):
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(text))

    def stop(self, active=False, session="s1", message=None, transcript=None, **env):
        event = {"session_id": session, "cwd": str(self.repo), "hook_event_name": "Stop",
                 "stop_hook_active": active}
        if message is not None:
            event["last_assistant_message"] = message  # sent by Claude Code and Codex
        if transcript is not None:
            event["transcript_path"] = str(transcript)
        full_env = dict(os.environ, NDT_HOME=str(self.home), **{k: str(v) for k, v in env.items()})
        p = subprocess.run([sys.executable, str(STOP)], input=json.dumps(event), text=True,
                           capture_output=True, env=full_env, cwd=self.repo, timeout=120)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def session(self, session="s1", source="startup", *args):
        event = {"session_id": session, "cwd": str(self.repo), "hook_event_name": "SessionStart",
                 "source": source}
        p = subprocess.run([sys.executable, str(SESSION), *args], input=json.dumps(event), text=True,
                           capture_output=True, timeout=30, env=dict(os.environ, NDT_HOME=str(self.home)))
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def assertBlocked(self, out, *fragments):
        self.assertEqual(out.get("decision"), "block", out)
        for f in fragments:
            self.assertIn(f, out["reason"])

    def assertAllowed(self, out):
        self.assertNotEqual(out.get("decision"), "block", out)


class StopGateTests(HookCase):
    def test_no_changes_allows_and_writes_nothing(self):
        self.assertEqual(self.stop(), {})
        self.assertFalse((self.repo / ".ndt").exists())

    def test_small_clean_change_without_contract_allows(self):
        self.write("app.py", "def add(a, b):\n    return a + b\n\n\ndef sub(a, b):\n    return a - b\n")
        self.assertEqual(self.stop(), {})

    def test_large_change_without_contract_asks_once(self):
        self.write("big.py", "".join(f"X{i} = {i}\n" for i in range(60)))
        self.assertBlocked(self.stop(), "no definition of done", ".ndt/contract.md")
        self.assertAllowed(self.stop(active=True))

    def test_threshold_is_configurable(self):
        self.write("big.py", "".join(f"X{i} = {i}\n" for i in range(60)))
        self.assertAllowed(self.stop(NDT_CONTRACT_THRESHOLD=1000))

    def test_passing_contract_allows(self):
        self.write(".ndt/contract.md", contract("python3 -c 'import app; assert app.add(1, 2) == 3'"))
        self.assertAllowed(self.stop())
        self.assertTrue((self.repo / ".ndt" / ".gitignore").exists())

    def test_ndt_dir_is_ignored_by_git(self):
        self.write(".ndt/contract.md", contract("true"))
        self.stop()
        status = subprocess.run(["git", "status", "--porcelain"], cwd=self.repo,
                                capture_output=True, text=True).stdout
        self.assertNotIn(".ndt", status)

    def test_failing_contract_blocks_with_output_then_gives_up(self):
        self.write(".ndt/contract.md", contract("python3 -c 'import sys; print(\"boom 42\"); sys.exit(3)'"))
        out = self.stop(NDT_MAX_ATTEMPTS=2)
        self.assertBlocked(out, "Verification failed (attempt 1/2)", "boom 42", "exit 3")
        self.write("app.py", "def add(a, b):\n    return b + a\n")  # agent changes something, still failing
        self.assertBlocked(self.stop(active=True, NDT_MAX_ATTEMPTS=2), "attempt 2/2")
        self.write("app.py", "def add(a, b):\n    return a + b  # again\n")
        out = self.stop(active=True, NDT_MAX_ATTEMPTS=2)
        self.assertAllowed(out)
        self.assertIn("still fails after 2 attempts", out.get("systemMessage", ""))

    def test_fix_after_failure_allows(self):
        self.write(".ndt/contract.md", contract("python3 -c 'import app; assert app.add(2, 2) == 5'"))
        self.assertBlocked(self.stop())
        self.write("app.py", "def add(a, b):\n    return 5\n")
        self.assertAllowed(self.stop(active=True))

    def test_stopping_again_without_changes_still_blocks(self):
        self.write(".ndt/contract.md", contract("false"))
        self.assertBlocked(self.stop(), "Verification failed")
        self.assertBlocked(self.stop(active=True), "Nothing has changed")

    def test_known_failure_does_not_hold_a_new_turn(self):
        self.write(".ndt/contract.md", contract("false"))
        self.assertBlocked(self.stop())
        self.assertAllowed(self.stop(active=False))  # new user turn, nothing changed

    def test_removing_the_failing_check_is_flagged(self):
        self.write(".ndt/contract.md", contract("false", "true"))
        self.assertBlocked(self.stop())
        self.write(".ndt/contract.md", contract("true"))
        self.assertBlocked(self.stop(active=True), "no longer in the Verify block")

    def test_unchanged_tree_is_not_reverified(self):
        counter = self.repo.parent / "count.txt"
        self.write(".ndt/contract.md", contract(f"echo x >> '{counter}'"))
        self.stop()
        self.stop()
        self.assertEqual(counter.read_text().count("x"), 1)
        self.write("app.py", "def add(a, b):\n    return a + b + 0\n")
        self.stop()
        self.assertEqual(counter.read_text().count("x"), 2)

    def test_formatter_in_verify_does_not_cause_rerun_loop(self):
        self.write(".ndt/contract.md", contract("python3 -c \"open('fmt.txt','w').write('formatted')\""))
        self.assertAllowed(self.stop())
        self.assertAllowed(self.stop())


class UnfinishedWorkTests(HookCase):
    def check_flagged(self, rel, text, label):
        self.write(rel, text)
        out = self.stop()
        self.assertBlocked(out, label, rel)
        self.assertAllowed(self.stop(active=True))  # acknowledged: no second block for the same lines

    def test_todo(self):
        self.check_flagged("app.py", "def add(a, b):\n    # TODO handle overflow\n    return a + b\n",
                           "TODO left in code")

    def test_not_implemented(self):
        self.check_flagged("export.py", "def export():\n    raise NotImplementedError\n", "not implemented")

    def test_skipped_test(self):
        self.check_flagged("test_app.py", "import pytest\n\n@pytest.mark.skip\ndef test_x():\n    assert 0\n",
                           "skipped or focused test")

    def test_focused_js_test(self):
        self.check_flagged("app.test.js", "it.only('works', () => {});\n", "skipped or focused test")

    def test_swallowed_error_two_lines(self):
        self.check_flagged("app.py", "def f():\n    try:\n        g()\n    except Exception:\n        pass\n",
                           "swallowed error")

    def test_llm_placeholder_tell(self):
        self.check_flagged("svc.py", "def charge():\n    # In a real implementation this would call Stripe\n"
                                     "    return True\n", "placeholder logic")

    def test_markdown_is_not_scanned(self):
        self.write("NOTES.md", "TODO: write docs\n")
        self.assertAllowed(self.stop())

    def test_html_placeholder_attribute_is_not_flagged(self):
        self.write("form.html", '<input type="email" placeholder="Email">\n')
        self.assertAllowed(self.stop())

    def test_new_finding_after_ack_blocks_again(self):
        self.write("a.py", "x = 1  # TODO one\n")
        self.assertBlocked(self.stop())
        self.write("b.py", "y = 2  # FIXME two\n")
        out = self.stop(active=True)
        self.assertBlocked(out, "b.py")
        self.assertNotIn("a.py", out["reason"])


class SwitchesTests(HookCase):
    def test_env_disable(self):
        self.write(".ndt/contract.md", contract("false"))
        self.assertEqual(self.stop(NDT_DISABLE=1), {})

    def test_repo_off_file(self):
        self.write(".ndt/contract.md", contract("false"))
        self.write(".ndt/off", "")
        self.assertEqual(self.stop(), {})

    def test_events_are_logged_without_code(self):
        self.write("a.py", "secret_line = 1  # TODO x\n")
        self.stop()
        log = (self.home / "events.jsonl").read_text()
        event = json.loads(log.strip().splitlines()[-1])
        self.assertEqual(event["event"], "block")
        self.assertIn("unfinished", event["kinds"])
        self.assertNotIn("secret_line", log)

    def test_bad_input_fails_open(self):
        p = subprocess.run([sys.executable, str(STOP)], input="not json", text=True,
                           capture_output=True, cwd=self.repo,
                           env=dict(os.environ, NDT_HOME=str(self.home)))
        self.assertEqual(p.returncode, 0)
        json.loads(p.stdout)

    def test_non_git_folder_with_contract(self):
        plain = self.tmp / "plain"
        plain.mkdir()
        (plain / ".ndt").mkdir()
        (plain / ".ndt" / "contract.md").write_text(contract("false"))
        event = {"session_id": "s", "cwd": str(plain), "stop_hook_active": False}
        p = subprocess.run([sys.executable, str(STOP)], input=json.dumps(event), text=True,
                           capture_output=True, env=dict(os.environ, NDT_HOME=str(self.home)))
        self.assertEqual(json.loads(p.stdout).get("decision"), "block")


class SessionHookTests(HookCase):
    def test_prints_core(self):
        out = self.session()
        self.assertIn("No Duct Tape — working standard", out)
        self.assertIn("**Open**", out)

    def test_mentions_active_contract(self):
        self.write(".ndt/contract.md", contract("true", goal="Ship CSV export"))
        self.assertIn("Goal: Ship CSV export", self.session())

    def test_core_fits_codex_context_limit(self):
        # Codex previews hook context over ~2,500 tokens; keep the core well under it.
        words = len(self.session().split())
        self.assertLess(words, 1300, words)

    def test_says_so_outside_a_git_repository(self):
        plain = self.tmp / "plain"
        plain.mkdir()
        event = {"session_id": "s9", "cwd": str(plain), "hook_event_name": "SessionStart", "source": "startup"}
        p = subprocess.run([sys.executable, str(SESSION)], input=json.dumps(event), text=True,
                           capture_output=True, timeout=30, env=dict(os.environ, NDT_HOME=str(self.home)))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("Not a git repository", p.stdout)
        self.assertIn("No Duct Tape — working standard", p.stdout)

    def test_a_git_repository_gets_no_such_note(self):
        self.assertNotIn("Not a git repository", self.session())

    def test_baseline_only_prints_nothing(self):
        self.assertEqual(self.session("s1", "startup", "--baseline-only"), "")
        self.assertTrue(list((self.home / "baselines").glob("*.json")))


class SessionBaselineTests(HookCase):
    """The gate judges only the work done in the current session."""

    def test_preexisting_uncommitted_work_does_not_block_a_new_session(self):
        self.write("wip.py", "".join(f"X{i} = {i}  # TODO later\n" for i in range(60)))
        self.session()
        self.assertEqual(self.stop(), {})
        self.assertFalse((self.repo / ".ndt").exists())

    def test_preexisting_failing_contract_does_not_hold_a_question(self):
        self.write(".ndt/contract.md", contract("false"))
        self.session()
        self.assertEqual(self.stop(), {})

    def test_only_new_findings_are_reported(self):
        self.write("old.py", "a = 1  # TODO from yesterday\n")
        self.session()
        self.write("new.py", "b = 2  # FIXME added now\n")
        out = self.stop()
        self.assertBlocked(out, "new.py")
        self.assertNotIn("old.py", out["reason"])

    def test_contract_threshold_counts_only_this_session(self):
        self.write("wip.py", "".join(f"X{i} = {i}\n" for i in range(60)))
        self.session()
        self.write("small.py", "y = 1\n")
        self.assertAllowed(self.stop())

    def test_resume_and_compaction_keep_the_original_baseline(self):
        self.session(source="startup")
        self.write("big.py", "".join(f"X{i} = {i}\n" for i in range(60)))
        self.session(source="compact")  # must not forgive the work done so far
        self.assertBlocked(self.stop(), "no definition of done")

    def test_other_sessions_have_their_own_baseline(self):
        self.session(session="a")
        self.write("big.py", "".join(f"X{i} = {i}\n" for i in range(60)))
        self.session(session="b")
        self.assertBlocked(self.stop(session="a"), "no definition of done")
        self.assertEqual(self.stop(session="b"), {})


if __name__ == "__main__":
    unittest.main()
