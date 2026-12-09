"""Shared helpers for No Duct Tape: settings, profiles and check detection.

Settings are resolved in this order, later wins:
  profile defaults < ~/.ndt/config.json < <repo>/.ndt/config.json < environment variables.
Explicit settings override the profile's values. Stdlib only.
"""

import json
import os
import re
from pathlib import Path

ALL_SCANS = ["TODO left in code", "not implemented", "placeholder logic",
             "skipped or focused test", "swallowed error", "check suppressed"]

# design_options: design work needs ## Options in the contract (rule 4).
# require_tests: a detected test suite must be in Verify (rule 5).
# require_ticked: every contract criterion must be ticked before the reply (rule 7).
# answer_check (rule 3) and leftovers (rule 6) are on in every profile; only an
# explicit setting turns them off.
PROFILES = {
    "relaxed": {"max_attempts": 3, "contract_threshold": 150, "design_options": False, "require_tests": False, "require_ticked": False,
                "scans": ["not implemented", "skipped or focused test", "swallowed error"]},
    "standard": {"max_attempts": 5, "contract_threshold": 40, "design_options": True, "require_tests": True, "require_ticked": True,
                 "scans": ALL_SCANS},
    "strict": {"max_attempts": 8, "contract_threshold": 10, "design_options": True, "require_tests": True, "require_ticked": True,
               "scans": ALL_SCANS},
}
PROFILE_SUMMARY = {
    "relaxed": ("3 attempts, contract above 150 changed lines, no options, test-suite or ticked-criteria requirement, "
                "flags only stubs, skipped tests and swallowed errors"),
    "standard": ("5 attempts, contract above 40 changed lines, options required in design work, "
                 "test suite required in Verify, every criterion ticked before the reply, "
                 "flags all unfinished-work patterns"),
    "strict": ("8 attempts, contract above 10 changed lines, options required in design work, "
               "test suite required in Verify, every criterion ticked before the reply, "
               "flags all unfinished-work patterns"),
}
DEFAULTS = {"enabled": True, "profile": "standard", "verify_timeout": 300, "verify_budget": 840, "log": True,
            "answer_check": True, "leftovers": True, "lessons": True, "max_lessons": 20}
INT_KEYS = {"max_attempts", "contract_threshold", "verify_timeout", "verify_budget", "max_lessons"}
BOOL_KEYS = {"enabled", "log", "answer_check", "leftovers", "design_options", "require_tests", "require_ticked",
             "lessons"}
SETTABLE = INT_KEYS | BOOL_KEYS | {"profile"}
ENV_INTS = {"max_attempts": "NDT_MAX_ATTEMPTS", "contract_threshold": "NDT_CONTRACT_THRESHOLD",
            "verify_timeout": "NDT_VERIFY_TIMEOUT", "verify_budget": "NDT_VERIFY_BUDGET"}


def ndt_home():
    return Path(os.environ.get("NDT_HOME") or Path.home() / ".ndt")


def ensure_ndt_dir(root):
    """Create <repo>/.ndt with a .gitignore that hides it from git."""
    d = Path(root) / ".ndt"
    d.mkdir(parents=True, exist_ok=True)
    ignore = d / ".gitignore"
    if not ignore.exists():
        ignore.write_text("*\n", encoding="utf-8")
    return d


def config_path(scope, root=None):
    return ndt_home() / "config.json" if scope == "global" else Path(root) / ".ndt" / "config.json"


def read_config(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def coerce(key, value):
    """Validate and convert a setting from text or JSON. Raises ValueError."""
    if key not in SETTABLE:
        raise ValueError(f"unknown setting '{key}'; known: {', '.join(sorted(SETTABLE))}")
    if key == "profile":
        if value not in PROFILES:
            raise ValueError(f"unknown profile '{value}'; choose {', '.join(PROFILES)}")
        return value
    if key in BOOL_KEYS:
        if isinstance(value, bool):
            return value
        v = str(value).strip().lower()
        if v in {"1", "true", "on", "yes"}:
            return True
        if v in {"0", "false", "off", "no"}:
            return False
        raise ValueError(f"'{key}' must be on or off")
    n = int(value)
    if n < 1:
        raise ValueError(f"'{key}' must be a positive number")
    return n


def write_setting(scope, root, key, value):
    """Set (value not None) or remove (value None) one setting in a config file."""
    path = config_path(scope, root)
    data = read_config(path)
    if value is None:
        data.pop(key, None)
    else:
        data[key] = coerce(key, value)
    if scope == "global":
        path.parent.mkdir(parents=True, exist_ok=True)
    else:
        ensure_ndt_dir(root)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return path


def load_settings(root=None):
    """Effective settings for a repository (or globally when root is None)."""
    layers = [read_config(config_path("global"))]
    if root is not None:
        layers.append(read_config(config_path("repo", root)))
    merged = {}
    for layer in layers:
        for key, value in layer.items():
            try:
                merged[key] = coerce(key, value)
            except (ValueError, TypeError):
                continue  # ignore bad values instead of breaking the hook
    profile = merged.get("profile", DEFAULTS["profile"])
    settings = dict(DEFAULTS)
    settings.update(PROFILES[profile])
    settings.update(merged)
    settings["profile"] = profile

    for key, env in ENV_INTS.items():
        if os.environ.get(env):
            try:
                settings[key] = coerce(key, os.environ[env])
            except ValueError:
                pass
    if os.environ.get("NDT_DISABLE") == "1":
        settings["enabled"] = False
    if os.environ.get("NDT_LOG") == "0":
        settings["log"] = False
    if root is not None and (Path(root) / ".ndt" / "off").exists():
        settings["enabled"] = False
    return settings


# ---------------------------------------------------------------- check detection

def _read(path):
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def detect_checks(root):
    """Suggest verification commands for a repository, from its own files.

    Only commands the project clearly defines are suggested; nothing is invented.
    """
    root = Path(root)
    checks = []

    pkg = root / "package.json"
    if pkg.exists():
        try:
            scripts = json.loads(_read(pkg)).get("scripts", {}) or {}
        except ValueError:
            scripts = {}
        runner = ("pnpm" if (root / "pnpm-lock.yaml").exists() else
                  "yarn" if (root / "yarn.lock").exists() else
                  "bun" if (root / "bun.lockb").exists() or (root / "bun.lock").exists() else "npm")
        test = scripts.get("test", "")
        if test and "no test specified" not in test:
            checks.append(f"{runner} test" if runner != "npm" else "npm test")
        for name in ("lint", "typecheck", "type-check", "check"):
            if name in scripts:
                checks.append(f"{runner} run {name}")

    py_markers = [root / "pytest.ini", root / "conftest.py", root / "tox.ini"]
    pyproject = _read(root / "pyproject.toml")
    has_py_tests = (any(p.exists() for p in py_markers) or "[tool.pytest" in pyproject
                    or any(root.glob("tests/test_*.py")) or any(root.glob("test_*.py"))
                    or any(root.glob("tests/**/test_*.py")))
    if has_py_tests:
        checks.append("python3 -m pytest -q")
    if "[tool.ruff" in pyproject or (root / "ruff.toml").exists() or (root / ".ruff.toml").exists():
        checks.append("ruff check .")
    if "[tool.mypy" in pyproject or (root / "mypy.ini").exists():
        checks.append("mypy .")

    if (root / "Cargo.toml").exists():
        checks.append("cargo test")
    if (root / "go.mod").exists():
        checks.append("go test ./...")
        checks.append("go vet ./...")
    if (root / "pom.xml").exists():
        checks.append("mvn -q test")
    elif (root / "gradlew").exists():
        checks.append("./gradlew test")
    if (root / "Gemfile").exists() and (root / "spec").is_dir():
        checks.append("bundle exec rspec")
    if (root / "composer.json").exists() and (root / "vendor" / "bin" / "phpunit").exists():
        checks.append("vendor/bin/phpunit")

    makefile = _read(root / "Makefile")
    for target in ("test", "lint", "check"):
        if f"\n{target}:" in "\n" + makefile and f"make {target}" not in checks:
            checks.append(f"make {target}")

    seen, unique = set(), []
    for c in checks:
        if c not in seen:
            seen.add(c)
            unique.append(c)
    return unique


# Commands that run a test suite, as opposed to linters and type checkers.
TEST_RUNNERS = [
    re.compile(r"\bpytest\b"),
    re.compile(r"\b(npm|pnpm|yarn|bun)\s+(run\s+)?test\b"),
    re.compile(r"\bcargo\s+(test|nextest)\b"),
    re.compile(r"\bgo\s+test\b"),
    re.compile(r"\bmvn\b.*\btest\b"),
    re.compile(r"gradlew\b.*\btest\b"),
    re.compile(r"\brspec\b"),
    re.compile(r"\bphpunit\b"),
    re.compile(r"\bmake\s+test\b"),
]


def is_test_command(command):
    return any(rx.search(command) for rx in TEST_RUNNERS)


def detect_test_suites(root):
    """The detected checks that run a test suite."""
    return [c for c in detect_checks(root) if is_test_command(c)]
