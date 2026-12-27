"""Unit tests for tools/check_version_consistency.py."""

from __future__ import annotations

import importlib.util
import subprocess
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPO_ROOT / "tools" / "check_version_consistency.py"

_SPEC = importlib.util.spec_from_file_location("check_version_consistency", SCRIPT_PATH)
assert _SPEC and _SPEC.loader
_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MOD)

check = _MOD.check

_BASE_PYPROJECT = '[project]\nname = "crosscad-ir"\ndynamic = ["version"]\n'
_BASE_INIT = '__version__ = "1.1.1"\n'
_BASE_README = (
    "![version](https://img.shields.io/badge/version-1.1.1-blue)\n"
    'pip install "crosscad-ir @ git+https://github.com/wudahua/CrossCAD-IR@v1.1.1"\n'
)


class TestVersionConsistency(unittest.TestCase):
    def test_real_repo_passes(self) -> None:
        pyproject_text = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
        init_text = (REPO_ROOT / "crosscad_ir" / "__init__.py").read_text(encoding="utf-8")
        readme_text = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        proc = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "tag", "-l"],
            capture_output=True,
            text=True,
            check=True,
        )
        tags = {line.strip() for line in proc.stdout.splitlines() if line.strip()}
        errors = check(pyproject_text, init_text, readme_text, tags)
        self.assertEqual(errors, [])

    def test_badge_mismatch(self) -> None:
        readme = _BASE_README.replace("version-1.1.1-blue", "version-1.1.0-blue")
        errors = check(_BASE_PYPROJECT, _BASE_INIT, readme, {"v1.1.1"})
        self.assertTrue(any("badge version" in e for e in errors))

    def test_pre_release_current_tag_passes(self) -> None:
        readme = (
            "![version](https://img.shields.io/badge/version-1.1.2-blue)\n"
            'pip install "crosscad-ir @ git+https://github.com/wudahua/CrossCAD-IR@v1.1.2"\n'
        )
        errors = check(_BASE_PYPROJECT, '__version__ = "1.1.2"\n', readme, {"v1.1.0", "v1.1.1"})
        self.assertEqual(errors, [])

    def test_nonexistent_install_tag(self) -> None:
        readme = (
            "![version](https://img.shields.io/badge/version-1.1.2-blue)\n"
            'pip install "crosscad-ir @ git+https://github.com/wudahua/CrossCAD-IR@v1.1.1"\n'
        )
        errors = check(_BASE_PYPROJECT, '__version__ = "1.1.2"\n', readme, {"v1.1.0"})
        self.assertTrue(any("does not exist" in e for e in errors))

    def test_install_tag_greater_than_init_version(self) -> None:
        readme = _BASE_README.replace("@v1.1.1", "@v1.2.0")
        errors = check(_BASE_PYPROJECT, _BASE_INIT, readme, {"v1.1.1", "v1.2.0"})
        self.assertTrue(any("> __version__" in e for e in errors))

    def test_release_mode_tag_mismatch(self) -> None:
        errors = check(_BASE_PYPROJECT, _BASE_INIT, _BASE_README, set(), release_tag="v1.2.0")
        self.assertTrue(any("Release tag 'v1.2.0' != __version__" in e for e in errors))

    def test_release_mode_readme_tag_mismatch(self) -> None:
        readme = _BASE_README.replace("@v1.1.1", "@v1.1.0")
        errors = check(_BASE_PYPROJECT, _BASE_INIT, readme, set(), release_tag="v1.1.1")
        self.assertTrue(any("README.md install tag" in e for e in errors))

    def test_static_pyproject_mismatch(self) -> None:
        pyproject = '[project]\nname = "crosscad-ir"\nversion = "1.1.0"\n'
        errors = check(pyproject, _BASE_INIT, _BASE_README, {"v1.1.1"})
        self.assertTrue(any("pyproject.toml static version" in e for e in errors))


if __name__ == "__main__":
    unittest.main()
