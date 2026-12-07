"""Tests for settings, profiles, check detection and the `ndt` control script."""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from test_hooks import HookCase, contract

ROOT = Path(__file__).resolve().parent.parent
NDT = ROOT / "plugins" / "no-duct-tape" / "skills" / "ndt" / "scripts" / "ndt.py"
sys.path.insert(0, str(ROOT / "plugins" / "no-duct-tape" / "hooks"))
import ndt_lib  # noqa: E402


class ControlCase(HookCase):
    def ndt(self, *args, ok=True, **env):
        full_env = dict(os.environ, NDT_HOME=str(self.home), **{k: str(v) for k, v in env.items()})
        p = subprocess.run([sys.executable, str(NDT), *args], cwd=self.repo, capture_output=True,
                           text=True, env=full_env, timeout=60)
        if ok:
            self.assertEqual(p.returncode, 0, p.stderr + p.stdout)
        return p

    def big_change(self, lines=60):
        self.write("big.py", "".join(f"X{i} = {i}\n" for i in range(lines)))


class OnOffTests(ControlCase):
    def test_off_in_repo_disables_gate_and_on_restores_it(self):
        self.write(".ndt/contract.md", contract("false"))
        self.assertIn("turned off in repo", self.ndt("off").stdout)
        self.assertEqual(self.stop(), {})
        self.ndt("on")
        self.assertBlocked(self.stop(), "Verification failed")

    def test_repo_config_is_git_ignored(self):
        self.ndt("off")
        status = subprocess.run(["git", "status", "--porcelain"], cwd=self.repo,
                                capture_output=True, text=True).stdout
        self.assertNotIn(".ndt", status)

    def test_global_off_and_repo_override(self):
        self.write(".ndt/contract.md", contract("false"))
        self.ndt("off", "--global")
        self.assertEqual(self.stop(), {})
        out = self.ndt("on").stdout  # repo setting wins over global
        self.assertIn("turned on in repo", out)
        self.assertBlocked(self.stop())

    def test_on_removes_legacy_off_file(self):
        self.write(".ndt/off", "")
        self.ndt("on")
        self.assertFalse((self.repo / ".ndt" / "off").exists())

    def test_status_explains_why_it_is_off(self):
        out = self.ndt("status", NDT_DISABLE=1).stdout
        self.assertIn("is OFF", out)
        self.assertIn("NDT_DISABLE=1", out)

    def test_session_hook_is_silent_when_off(self):
        self.ndt("off")
        self.assertEqual(self.session(), "")


class ProfileTests(ControlCase):
    def test_relaxed_ignores_todo_but_still_catches_stubs(self):
        self.ndt("profile", "relaxed")
        self.write("a.py", "x = 1  # TODO later\n")
        self.assertAllowed(self.stop())
        self.write("b.py", "def f():\n    raise NotImplementedError\n")
        self.assertBlocked(self.stop(active=True), "not implemented")

    def test_relaxed_raises_the_contract_threshold(self):
        self.ndt("profile", "relaxed")
        self.big_change(60)
        self.assertAllowed(self.stop())

    def test_strict_lowers_the_contract_threshold(self):
        self.ndt("profile", "strict")
        self.big_change(12)
        self.assertBlocked(self.stop(), "no definition of done")

    def test_strict_allows_more_attempts(self):
        self.ndt("profile", "strict")
        self.write(".ndt/contract.md", contract("false"))
        self.assertBlocked(self.stop(), "attempt 1/8")

    def test_explicit_setting_overrides_profile_and_reset_restores_it(self):
        self.ndt("set", "max_attempts", "2")
        self.write(".ndt/contract.md", contract("false"))
        self.assertBlocked(self.stop(), "attempt 1/2")
        self.ndt("reset", "max_attempts")
        self.write("app.py", "def add(a, b):\n    return b + a\n")
        self.assertBlocked(self.stop(), "attempt 1/5")

    def test_environment_overrides_config(self):
        self.ndt("set", "max_attempts", "2")
        self.write(".ndt/contract.md", contract("false"))
        self.assertBlocked(self.stop(NDT_MAX_ATTEMPTS=7), "attempt 1/7")

    def test_bad_values_are_rejected(self):
        p = self.ndt("set", "max_attempts", "zero", ok=False)
        self.assertNotEqual(p.returncode, 0)
        p = self.ndt("set", "colour", "blue", ok=False)
        self.assertIn("unknown setting", p.stderr)

    def test_hand_edited_bad_config_does_not_break_the_gate(self):
        self.write(".ndt/config.json", '{"max_attempts": "lots", "profile": "nope"}')
        self.write(".ndt/contract.md", contract("false"))
        self.assertBlocked(self.stop(), "attempt 1/5")

    def test_log_off(self):
        self.ndt("set", "log", "off")
        self.write("a.py", "x = 1  # TODO\n")
        self.stop()
        self.assertFalse((self.home / "events.jsonl").exists())


class StatusAndStatsTests(ControlCase):
    def test_status_reports_profile_contract_and_last_check(self):
        self.write(".ndt/contract.md", contract("true", goal="Ship CSV export"))
        self.write("app.py", "def add(a, b):\n    return a + b + 0\n")
        self.stop()
        out = self.ndt("status").stdout
        self.assertIn("is ON", out)
        self.assertIn("Profile: standard", out)
        self.assertIn("Ship CSV export", out)
        self.assertIn("Last verification: passed", out)

    def test_stats_counts_blocks_and_filters_by_repo(self):
        self.write("a.py", "x = 1  # TODO\n")
        self.stop()
        out = self.ndt("stats", "--here").stdout
        self.assertIn("Stops evaluated with work in progress in repo: 1", out)
        self.assertIn("Stops blocked (agent sent back to work): 1", out)
        self.assertIn("unfinished work caught", out)
        self.assertIn(": 0", self.ndt("stats", "--repo", "other").stdout)

    def test_stats_without_log(self):
        self.assertIn("No activity recorded yet", self.ndt("stats").stdout)


class DetectionTests(ControlCase):
    def detect(self):
        return ndt_lib.detect_checks(self.repo)

    def test_python(self):
        self.write("tests/test_x.py", "def test_x():\n    pass\n")
        self.write("pyproject.toml", "[tool.ruff]\nline-length = 100\n")
        self.assertEqual(self.detect(), ["python3 -m pytest -q", "ruff check ."])

    def test_node_with_pnpm(self):
        self.write("package.json", json.dumps({"scripts": {"test": "vitest run", "lint": "eslint ."}}))
        self.write("pnpm-lock.yaml", "")
        self.assertEqual(self.detect(), ["pnpm test", "pnpm run lint"])

    def test_npm_placeholder_test_script_is_ignored(self):
        self.write("package.json", json.dumps({"scripts": {
            "test": "echo \"Error: no test specified\" && exit 1"}}))
        self.assertEqual(self.detect(), [])

    def test_go_rust_make(self):
        self.write("go.mod", "module x\n")
        self.write("Cargo.toml", "[package]\nname='x'\n")
        self.write("Makefile", "build:\n\techo\ntest:\n\techo\n")
        self.assertEqual(self.detect(), ["cargo test", "go test ./...", "go vet ./...", "make test"])

    def test_nothing_detected(self):
        self.assertEqual(self.detect(), [])

    def test_session_hook_suggests_checks(self):
        self.write("package.json", json.dumps({"scripts": {"test": "jest"}}))
        self.assertIn("Checks it defines, for the Verify block: `npm test`", self.session())

    def test_contract_nudge_suggests_checks(self):
        self.write("go.mod", "module x\n")
        self.git("add", ".")
        self.git("commit", "-qm", "go")
        self.big_change(60)
        self.assertBlocked(self.stop(), "`go test ./...`")

    def test_checks_command(self):
        self.write("go.mod", "module x\n")
        self.assertIn("go test ./...", self.ndt("checks").stdout)


if __name__ == "__main__":
    unittest.main()


class HelpTests(ControlCase):
    def test_no_arguments_prints_the_help(self):
        out = self.ndt().stdout
        self.assertIn("control commands", out)
        self.assertIn("require_ticked", out)

    def test_help_lists_every_setting_with_its_value(self):
        self.ndt("profile", "relaxed")
        out = self.ndt("help").stdout
        for key in ndt_lib.SETTABLE:
            self.assertIn(key, out)
        self.assertRegex(out, r"profile\s+relaxed")
        self.assertRegex(out, r"require_ticked\s+off")
