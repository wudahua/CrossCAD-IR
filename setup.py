"""Build hook to bundle repo-root schema/, profiles/, codes/ into wheels without duplicating files in git."""

from __future__ import annotations

import shutil
from pathlib import Path

from setuptools import setup
from setuptools.command.build_py import build_py as _build_py

ROOT = Path(__file__).resolve().parent
DATA_DIRS = ("schema", "profiles", "codes")


class build_py(_build_py):
    def run(self) -> None:
        super().run()
        target_base = Path(self.build_lib) / "crosscad_ir" / "_data"
        for name in DATA_DIRS:
            src = ROOT / name
            if src.is_dir():
                dst = target_base / name
                if dst.exists():
                    shutil.rmtree(dst)
                shutil.copytree(src, dst)


setup(cmdclass={"build_py": build_py})
