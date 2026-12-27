"""Check version consistency across crosscad_ir.__init__, pyproject.toml, README.md, and git tags."""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

_INIT_VER_RE = re.compile(r'^__version__\s*=\s*["\'](\d+\.\d+\.\d+)["\']\s*$', re.MULTILINE)
_PYPROJECT_PROJECT_RE = re.compile(r"(?ms)^\[project\]\s*(.*?)(?=^\[|\Z)")
_STATIC_VER_RE = re.compile(r'^version\s*=\s*["\'](\d+\.\d+\.\d+)["\']\s*$', re.MULTILINE)
_BADGE_VER_RE = re.compile(r"badge/version-(\d+\.\d+\.\d+)-")
_INSTALL_TAG_RE = re.compile(r"CrossCAD-IR@v(\d+\.\d+\.\d+)")


def _parse_tuple(ver: str) -> tuple[int, int, int]:
    parts = ver.split(".")
    return (int(parts[0]), int(parts[1]), int(parts[2]))


def check(
    pyproject_text: str,
    init_text: str,
    readme_text: str,
    existing_tags: set[str],
    release_tag: str | None = None,
) -> list[str]:
    errors: list[str] = []

    m_init = _INIT_VER_RE.search(init_text)
    if not m_init:
        return ["crosscad_ir/__init__.py missing __version__ = 'X.Y.Z'"]
    init_ver = m_init.group(1)

    m_proj = _PYPROJECT_PROJECT_RE.search(pyproject_text)
    if m_proj:
        m_static = _STATIC_VER_RE.search(m_proj.group(1))
        if m_static and m_static.group(1) != init_ver:
            errors.append(
                f"pyproject.toml static version '{m_static.group(1)}' != __version__ '{init_ver}'"
            )

    m_badge = _BADGE_VER_RE.search(readme_text)
    if not m_badge:
        errors.append("README.md missing version badge (badge/version-X.Y.Z-)")
    elif m_badge.group(1) != init_ver:
        errors.append(f"README.md badge version '{m_badge.group(1)}' != __version__ '{init_ver}'")

    install_tags = _INSTALL_TAG_RE.findall(readme_text)
    if not install_tags:
        errors.append("README.md missing install command with CrossCAD-IR@vA.B.C")
    else:
        install_ver = install_tags[0]
        install_tag = f"v{install_ver}"
        if release_tag is not None:
            if not release_tag.startswith("v"):
                errors.append(f"Release tag '{release_tag}' must start with 'v'")
            else:
                rel_ver = release_tag[1:]
                if rel_ver != init_ver:
                    errors.append(f"Release tag '{release_tag}' != __version__ '{init_ver}'")
                if install_tag != release_tag:
                    errors.append(
                        f"README.md install tag '{install_tag}' != release tag '{release_tag}'"
                    )
        else:
            current_tag = f"v{init_ver}"
            if install_tag != current_tag and install_tag not in existing_tags:
                errors.append(
                    f"README.md install tag '{install_tag}' does not exist in git tags"
                )
            if _parse_tuple(install_ver) > _parse_tuple(init_ver):
                errors.append(
                    f"README.md install version '{install_ver}' > __version__ '{init_ver}'"
                )

    return errors


def _git_tags(repo_root: Path) -> set[str]:
    proc = subprocess.run(
        ["git", "-C", str(repo_root), "tag", "-l"],
        capture_output=True,
        text=True,
        check=True,
    )
    return {line.strip() for line in proc.stdout.splitlines() if line.strip()}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release-tag", default=None, help="Validate for a release tag (e.g. v1.2.0)")
    args = parser.parse_args(argv)

    pyproject_text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    init_text = (ROOT / "crosscad_ir" / "__init__.py").read_text(encoding="utf-8")
    readme_text = (ROOT / "README.md").read_text(encoding="utf-8")
    tags = set() if args.release_tag is not None else _git_tags(ROOT)

    errors = check(pyproject_text, init_text, readme_text, tags, release_tag=args.release_tag)
    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1
    print("Version consistency check PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
