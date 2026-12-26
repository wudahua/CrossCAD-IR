"""Locate schema/, profiles/, codes/ whether running from repo checkout or installed wheel (MIT)."""

from __future__ import annotations

from pathlib import Path

_PKG_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _PKG_DIR.parent
_BUNDLED_DIR = _PKG_DIR / "_data"


def data_root() -> Path:
    """Return directory containing schema/, profiles/, and codes/."""
    if (_REPO_ROOT / "schema").is_dir() and (_REPO_ROOT / "profiles").is_dir():
        return _REPO_ROOT
    if (_BUNDLED_DIR / "schema").is_dir():
        return _BUNDLED_DIR
    raise FileNotFoundError(
        "CrossCAD-IR contract data directories (schema/, profiles/, codes/) not found."
    )


def repo_root_or_cwd() -> Path:
    if (_REPO_ROOT / "conformance").is_dir():
        return _REPO_ROOT
    return Path.cwd()
