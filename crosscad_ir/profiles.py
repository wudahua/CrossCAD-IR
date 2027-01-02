"""Profile loader and A/B breaking-change diff checker (MIT)."""

from __future__ import annotations

import functools
import json
from pathlib import Path
from typing import Any

from crosscad_ir._paths import data_root

PROFILES_SUPPORTED: tuple[str, ...] = ("1.0", "1.1", "1.2", "1.3", "1.4", "1.5")

_VERSION_FILES: dict[str, str] = {
    "1.0": "profile-1.0.0.json",
    "1.0.0": "profile-1.0.0.json",
    "crosscad-ir/1.0": "profile-1.0.0.json",
    "0.8.0-mechdog-draft": "profile-1.0.0.json",
    "1.1": "profile-1.1.0.json",
    "1.1.0": "profile-1.1.0.json",
    "crosscad-ir/1.1": "profile-1.1.0.json",
    "1.2": "profile-1.2.0.json",
    "1.2.0": "profile-1.2.0.json",
    "crosscad-ir/1.2": "profile-1.2.0.json",
    "1.3": "profile-1.3.0.json",
    "1.3.0": "profile-1.3.0.json",
    "crosscad-ir/1.3": "profile-1.3.0.json",
    "1.4": "profile-1.4.0.json",
    "1.4.0": "profile-1.4.0.json",
    "crosscad-ir/1.4": "profile-1.4.0.json",
    "1.5": "profile-1.5.0.json",
    "1.5.0": "profile-1.5.0.json",
    "crosscad-ir/1.5": "profile-1.5.0.json",
}


def resolve_profile_key(version: str | None) -> str:
    if not version:
        return "1.1"
    key = str(version).strip()
    if key in ("1.0", "1.0.0", "crosscad-ir/1.0", "0.8.0-mechdog-draft"):
        return "1.0"
    if key in ("1.1", "1.1.0", "crosscad-ir/1.1"):
        return "1.1"
    if key in ("1.2", "1.2.0", "crosscad-ir/1.2"):
        return "1.2"
    if key in ("1.3", "1.3.0", "crosscad-ir/1.3"):
        return "1.3"
    if key in ("1.4", "1.4.0", "crosscad-ir/1.4"):
        return "1.4"
    if key in ("1.5", "1.5.0", "crosscad-ir/1.5"):
        return "1.5"
    raise ValueError(f"Unsupported profile/schema version: {version!r}")


@functools.lru_cache(maxsize=16)
def load(version: str = "1.1") -> dict[str, Any]:
    fname = _VERSION_FILES.get(str(version).strip())
    if not fname:
        raise ValueError(f"Unsupported profile version: {version!r}")
    path = data_root() / "profiles" / fname
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw["by_type"] = {n["node_type"]: n for n in raw["nodes"]}
    return raw


def load_schema(name: str = "crosscad-ir.schema.json") -> dict[str, Any]:
    path = data_root() / "schema" / name
    return json.loads(path.read_text(encoding="utf-8"))


def diff_profile_dicts(base: dict[str, Any], head: dict[str, Any]) -> dict[str, Any]:
    """Compare two profile JSON dicts and report breaking (B-major) vs non-breaking (A-minor) changes."""
    breaking: list[str] = []
    non_breaking: list[str] = []

    base_nodes = {n["node_type"]: n for n in base.get("nodes", [])}
    head_nodes = {n["node_type"]: n for n in head.get("nodes", [])}

    for nt in sorted(set(base_nodes) - set(head_nodes)):
        breaking.append(f"Removed node_type '{nt}'")
    for nt in sorted(set(head_nodes) - set(base_nodes)):
        non_breaking.append(f"Added node_type '{nt}'")

    for nt in sorted(set(base_nodes) & set(head_nodes)):
        bn, hn = base_nodes[nt], head_nodes[nt]
        if bn.get("domain") != hn.get("domain"):
            breaking.append(f"Node '{nt}' changed domain {bn.get('domain')} -> {hn.get('domain')}")
        b_req = set(bn.get("required_fields", []))
        h_req = set(hn.get("required_fields", []))
        raw_added = sorted(h_req - b_req)
        raw_removed = set(b_req - h_req)
        matched_removed: set[str] = set()
        for added_req in raw_added:
            new_alts = set(added_req.split("|"))
            widened_from = next(
                (old_req for old_req in sorted(raw_removed - matched_removed) if set(old_req.split("|")) < new_alts),
                None,
            )
            if widened_from is not None:
                matched_removed.add(widened_from)
                non_breaking.append(f"Node '{nt}' widened required_field '{widened_from}' -> '{added_req}'")
            else:
                breaking.append(f"Node '{nt}' added required_field '{added_req}'")
        for removed_req in sorted(raw_removed - matched_removed):
            non_breaking.append(f"Node '{nt}' relaxed required_field '{removed_req}'")

    b_greq = set(base.get("required_graph_fields", []))
    h_greq = set(head.get("required_graph_fields", []))
    for added_req in sorted(h_greq - b_greq):
        breaking.append(f"Graph added required field '{added_req}' (requires B-major or normalize inference)")
    for removed_req in sorted(b_greq - h_greq):
        non_breaking.append(f"Graph relaxed required field '{removed_req}'")

    if base.get("status") == "draft" and breaking:
        # Tightening an unfrozen draft before its first formal release is not a B-major break.
        non_breaking.extend(f"[draft pre-freeze] {item}" for item in breaking)
        breaking = []

    return {
        "breaking": breaking,
        "non_breaking": non_breaking,
        "is_breaking": bool(breaking),
        "classification": "B-major" if breaking else ("A-minor" if non_breaking else "none"),
    }


def list_profile_files(root: Path | None = None) -> list[Path]:
    base = (root or data_root()) / "profiles"
    return sorted(base.glob("profile-*.json"))
