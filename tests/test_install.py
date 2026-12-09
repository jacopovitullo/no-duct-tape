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
        for var in ("CODEX_HOME", "NDT_HOME", "COPILOT_HOME", "XDG_CONFIG_HOME"):
            self.env.pop(var, None)
        # Only python and git on PATH, so `all` finds agents by their folders alone.
        self.env["PATH"] = os.pathsep.join(sorted({str(Path(sys.executable).parent), "/usr/bin", "/bin"}))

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

    def manifest(self):
        return json.loads((self.home / ".ndt" / "installed.json").read_text())["targets"]

    def test_all_sets_up_every_agent_found(self):
        for d in (".codex", ".gemini", ".copilot", ".config/opencode", ".cursor", ".codeium/windsurf"):
            (self.home / d).mkdir(parents=True)
        out = self.run_install("all")
        self.assertIn("Set up: codex, gemini, copilot, opencode, cursor, windsurf.", out)
        self.assertIn("Standard and skills only", out)
        self.assertNotIn("claude", self.manifest())
        self.assertIn("no-duct-tape:start", (self.home / ".gemini" / "GEMINI.md").read_text())
        self.assertIn("no-duct-tape:start", (self.home / ".copilot" / "copilot-instructions.md").read_text())
        self.assertIn("alwaysApply: true", (self.home / ".cursor" / "rules" / "no-duct-tape.mdc").read_text())
        self.assertIn("no-duct-tape:start",
                      (self.home / ".codeium" / "windsurf" / "memories" / "global_rules.md").read_text())
        self.assertTrue((self.home / ".codeium" / "windsurf" / "skills" / "ndt" / "SKILL.md").exists())
        oc = json.loads((self.home / ".config" / "opencode" / "opencode.json").read_text())
        self.assertEqual([i for i in oc["instructions"] if i.endswith("STANDARD.md")],
                         [str(self.home / ".ndt" / "dist" / "core" / "STANDARD.md")])
        self.assertFalse((self.home / ".config" / "opencode" / "AGENTS.md").exists())
        for skill in SKILLS:
            self.assertTrue((self.home / ".agents" / "skills" / skill / "SKILL.md").exists())
        self.run_install("all")  # idempotent
        self.assertEqual((self.home / ".gemini" / "GEMINI.md").read_text().count("no-duct-tape:start"), 1)
        self.assertEqual(len(json.loads((self.home / ".config" / "opencode" / "opencode.json").read_text())
                             ["instructions"]), 1)

        self.run_install("all", "--uninstall")
        self.assertEqual(self.manifest(), [])
        self.assertFalse((self.home / ".agents" / "skills" / "ndt").exists())
        self.assertNotIn("no-duct-tape", (self.home / ".gemini" / "GEMINI.md").read_text())
        self.assertFalse((self.home / ".cursor" / "rules" / "no-duct-tape.mdc").exists())
        self.assertNotIn("instructions", json.loads((self.home / ".config" / "opencode" / "opencode.json").read_text()))

    def test_shared_skills_stay_while_another_agent_uses_them(self):
        self.run_install("codex")
        self.run_install("gemini")
        self.run_install("codex", "--uninstall")
        self.assertTrue((self.home / ".agents" / "skills" / "ndt").exists())
        self.run_install("gemini", "--uninstall")
        self.assertFalse((self.home / ".agents" / "skills" / "ndt").exists())

    def test_all_skips_agents_with_the_plugin_and_skip_list(self):
        (self.home / ".claude" / "plugins").mkdir(parents=True)
        (self.home / ".claude" / "plugins" / "installed_plugins.json").write_text(
            json.dumps({"plugins": {"no-duct-tape@no-duct-tape": [{}]}}))
        (self.home / ".gemini").mkdir()
        (self.home / ".cursor").mkdir()
        out = self.run_install("all", "--skip", "cursor")
        self.assertIn("skip: the No Duct Tape plugin is already installed here.", out)
        self.assertFalse((self.home / ".claude" / "settings.json").exists())
        self.assertFalse((self.home / ".cursor" / "rules").exists())
        self.assertEqual(self.manifest(), ["gemini"])

    def test_all_with_no_agent(self):
        self.assertIn("No supported agent found", self.run_install("all"))

    def test_opencode_keeps_user_config_and_leaves_jsonc_alone(self):
        oc = self.home / ".config" / "opencode"
        oc.mkdir(parents=True)
        (oc / "opencode.json").write_text(json.dumps({"model": "x", "instructions": ["CONTRIBUTING.md"]}))
        self.run_install("opencode")
        data = json.loads((oc / "opencode.json").read_text())
        self.assertEqual(data["model"], "x")
        self.assertEqual(data["instructions"][0], "CONTRIBUTING.md")
        self.run_install("opencode", "--uninstall")
        self.assertEqual(json.loads((oc / "opencode.json").read_text())["instructions"], ["CONTRIBUTING.md"])
        (oc / "opencode.json").unlink()
        (oc / "opencode.jsonc").write_text("{ // mine\n}\n")
        out = self.run_install("opencode")
        self.assertIn("by hand", out)
        self.assertEqual((oc / "opencode.jsonc").read_text(), "{ // mine\n}\n")

    def test_windsurf_respects_the_character_limit(self):
        rules = self.home / ".codeium" / "windsurf" / "memories" / "global_rules.md"
        rules.parent.mkdir(parents=True)
        rules.write_text("x" * 3000)
        out = self.run_install("windsurf")
        self.assertIn("was NOT added", out)
        self.assertEqual(rules.read_text(), "x" * 3000)

    def test_copilot_home_is_respected(self):
        self.env["COPILOT_HOME"] = str(self.home / "cop")
        self.run_install("copilot")
        self.assertIn("no-duct-tape:start", (self.home / "cop" / "copilot-instructions.md").read_text())


if __name__ == "__main__":
    unittest.main()
