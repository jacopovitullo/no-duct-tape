"""Tests for install.py, using a throwaway HOME."""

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
SKILLS = ["root-cause", "design-first", "adversarial-review", "security-lens", "ndt"]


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
        prompts = [h["command"] for g in json.loads((codex / "hooks.json").read_text())["hooks"]["UserPromptSubmit"]
                   for h in g["hooks"]]
        self.assertEqual(len(prompts), 1)
        self.assertIn("ndt_prompt.py", prompts[0])
        for name in SKILLS:
            self.assertTrue((self.home / ".agents" / "skills" / name / "SKILL.md").exists(), name)
        self.assertTrue((self.home / ".ndt" / "dist" / "hooks" / "ndt_stop.py").exists())

        self.run_install("codex", "--uninstall")
        agents = (codex / "AGENTS.md").read_text()
        self.assertNotIn("no-duct-tape:start", agents)
        self.assertIn("Use tabs.", agents)
        self.assertEqual(self.stop_commands(codex / "hooks.json"), ["echo mine"])
        self.assertNotIn("UserPromptSubmit", json.loads((codex / "hooks.json").read_text())["hooks"])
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

    def test_installed_prompt_hook_runs(self):
        self.run_install("codex")
        hook = self.home / ".ndt" / "dist" / "hooks" / "ndt_prompt.py"
        p = subprocess.run([sys.executable, str(hook)],
                           input=json.dumps({"cwd": str(self.home), "prompt": "no, that's wrong"}),
                           capture_output=True, text=True, env=self.env)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("Lesson:", json.loads(p.stdout)["hookSpecificOutput"]["additionalContext"])

    def test_installed_control_script_finds_the_hooks(self):
        self.run_install("codex")
        script = self.home / ".agents" / "skills" / "ndt" / "scripts" / "ndt.py"
        repo = self.home / "proj"
        repo.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        p = subprocess.run([sys.executable, str(script), "off"], cwd=repo, capture_output=True,
                           text=True, env=self.env)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("turned off in proj", p.stdout)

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


if __name__ == "__main__":
    unittest.main()
