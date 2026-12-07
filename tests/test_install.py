"""Tests for install.py and tools/stats.py, using a throwaway HOME."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INSTALL = ROOT / "install.py"
STATS = ROOT / "plugins" / "no-duct-tape" / "tools" / "stats.py"
SKILLS = ["root-cause", "design-first", "adversarial-review", "security-lens"]


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="ndt-home-"))
        self.env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home))
        self.env.pop("CODEX_HOME", None)
        self.env.pop("NDT_HOME", None)

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)

    def run_install(self, *args):
        p = subprocess.run([sys.executable, str(INSTALL), *args], env=self.env,
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr + p.stdout)
        return p.stdout

    def stop_commands(self, path):
        data = json.loads(path.read_text())
        return [h["command"] for g in data.get("hooks", {}).get("Stop", []) for h in g["hooks"]]

    def test_codex_install_is_idempotent_and_preserves_user_content(self):
        codex = self.home / ".codex"
        codex.mkdir()
        (codex / "AGENTS.md").write_text("# My rules\nUse tabs.\n")
        (codex / "hooks.json").write_text(json.dumps(
            {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo mine"}]}]}}))

        self.run_install("codex")
        self.run_install("codex")

        agents = (codex / "AGENTS.md").read_text()
        self.assertIn("Use tabs.", agents)
        self.assertEqual(agents.count("<!-- no-duct-tape:start -->"), 1)
        self.assertIn("No Duct Tape — working standard", agents)
        cmds = self.stop_commands(codex / "hooks.json")
        self.assertIn("echo mine", cmds)
        self.assertEqual(sum("ndt_stop.py" in c for c in cmds), 1)
        starts = [h["command"] for g in json.loads((codex / "hooks.json").read_text())["hooks"]["SessionStart"]
                  for h in g["hooks"]]
        self.assertEqual(len(starts), 1)
        self.assertIn("--baseline-only", starts[0])
        for name in SKILLS:
            self.assertTrue((self.home / ".agents" / "skills" / name / "SKILL.md").exists(), name)
        self.assertTrue((self.home / ".ndt" / "dist" / "hooks" / "ndt_stop.py").exists())

        self.run_install("codex", "--uninstall")
        agents = (codex / "AGENTS.md").read_text()
        self.assertNotIn("no-duct-tape:start", agents)
        self.assertIn("Use tabs.", agents)
        self.assertEqual(self.stop_commands(codex / "hooks.json"), ["echo mine"])
        self.assertFalse((self.home / ".agents" / "skills" / "adversarial-review").exists())

    def test_claude_install_uses_import_and_settings_hook(self):
        settings = self.home / ".claude" / "settings.json"
        settings.parent.mkdir()
        settings.write_text(json.dumps({"model": "opus", "hooks": {"PreToolUse": []}}))
        self.run_install("claude")
        claude_md = (self.home / ".claude" / "CLAUDE.md").read_text()
        self.assertIn("@" + str(self.home / ".ndt" / "dist" / "core" / "STANDARD.md"), claude_md)
        data = json.loads(settings.read_text())
        self.assertEqual(data["model"], "opus")
        self.assertIn("PreToolUse", data["hooks"])
        self.assertEqual(len(self.stop_commands(settings)), 1)
        self.run_install("claude", "--uninstall")
        self.assertEqual(json.loads(settings.read_text()), {"model": "opus", "hooks": {"PreToolUse": []}})

    def test_installed_stop_hook_runs(self):
        self.run_install("codex")
        hook = self.home / ".ndt" / "dist" / "hooks" / "ndt_stop.py"
        p = subprocess.run([sys.executable, str(hook)], input=json.dumps({"cwd": str(self.home)}),
                           capture_output=True, text=True, env=self.env)
        self.assertEqual(json.loads(p.stdout), {})

    def test_agents_md_target(self):
        target = self.home / "proj" / "AGENTS.md"
        self.run_install("agents-md", str(target))
        self.assertIn("no-duct-tape:start", target.read_text())
        self.run_install("agents-md", str(target), "--uninstall")
        self.assertNotIn("no-duct-tape:start", target.read_text())

    def test_dry_run_changes_nothing(self):
        out = self.run_install("codex", "--dry-run")
        self.assertIn("[dry-run]", out)
        self.assertEqual(list(self.home.iterdir()), [])


class StatsTests(unittest.TestCase):
    def test_summary(self):
        home = Path(tempfile.mkdtemp(prefix="ndt-stats-"))
        try:
            events = [
                {"ts": "2026-12-01T10:00:00", "event": "block", "kinds": ["unfinished"], "repo": "api"},
                {"ts": "2026-12-01T10:05:00", "event": "allow", "kinds": ["verified"], "repo": "api"},
                {"ts": "2026-12-01T10:06:00", "event": "idle"},
            ]
            (home / "events.jsonl").write_text("\n".join(json.dumps(e) for e in events) + "\n")
            p = subprocess.run([sys.executable, str(STATS)], capture_output=True, text=True,
                               env=dict(os.environ, NDT_HOME=str(home)))
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn("Stops evaluated with work in progress: 2", p.stdout)
            self.assertIn("Stops blocked (agent sent back to work): 1", p.stdout)
            self.assertIn("unfinished work caught", p.stdout)
        finally:
            shutil.rmtree(home, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
