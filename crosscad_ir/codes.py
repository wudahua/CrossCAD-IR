"""Unified CrossCAD-IR error and GAP code registry (MIT)."""

from __future__ import annotations

import functools
import json
from typing import Any

from crosscad_ir._paths import data_root


@functools.lru_cache(maxsize=1)
def load_registry() -> dict[str, Any]:
    path = data_root() / "codes" / "codes.json"
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw["by_code"] = {item["code"]: item for item in raw.get("codes", [])}
    return raw


def lookup(code: str) -> dict[str, Any] | None:
    return load_registry()["by_code"].get(code)


def all_codes() -> list[dict[str, Any]]:
    return list(load_registry().get("codes", []))
