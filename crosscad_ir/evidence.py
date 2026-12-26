"""L3 real-machine evidence verifier (crosscad-evidence/1, MIT)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from crosscad_ir._paths import repo_root_or_cwd
from crosscad_ir.baseline import APPROX_TOLERANCES, DEFAULT_CORE_TOLERANCES
from crosscad_ir.profiles import load_schema


def sha256_file(path: Path) -> str:
    """Compute cross-platform SHA-256 (normalizes CRLF -> LF for JSON/text files)."""
    raw = path.read_bytes()
    if path.suffix.lower() in (".json", ".md", ".txt", ".yml", ".yaml", ".toml"):
        raw = raw.replace(b"\r\n", b"\n")
    return hashlib.sha256(raw).hexdigest()


def verify_file(evidence_path: Path, *, repo_root: Path | None = None) -> list[str]:
    """Verify one crosscad-evidence/1 JSON file. Returns list of error messages ([] == valid)."""
    root = repo_root or repo_root_or_cwd()
    errors: list[str] = []
    try:
        data = json.loads(evidence_path.read_text(encoding="utf-8-sig"))
    except Exception as exc:  # noqa: BLE001
        return [f"{evidence_path}: invalid JSON: {exc}"]

    schema = load_schema("crosscad-evidence.schema.json")
    validator = Draft202012Validator(schema)
    for err in validator.iter_errors(data):
        epath = "$" + "".join(f"[{p}]" if isinstance(p, int) else f".{p}" for p in err.absolute_path)
        errors.append(f"{evidence_path}: schema error at {epath}: {err.message}")
    if errors:
        return errors

    # Verify fixture exists and SHA-256 matches
    fixture_rel = data["fixture"]
    fixture_file = root / fixture_rel
    if not fixture_file.is_file():
        errors.append(f"{evidence_path}: fixture '{fixture_rel}' not found under {root}")
    else:
        actual_sha = sha256_file(fixture_file)
        if actual_sha != data["fixture_sha256"]:
            errors.append(
                f"{evidence_path}: fixture_sha256 mismatch (recorded={data['fixture_sha256']}, actual={actual_sha})"
            )

    # Verify result vs metrics self-consistency
    res = data["result"]
    metrics = data.get("metrics") or {}
    if res in ("PASS_CORE_STRICT", "PASS_APPROXIMATED"):
        tol = DEFAULT_CORE_TOLERANCES if res == "PASS_CORE_STRICT" else APPROX_TOLERANCES
        if data.get("verify_mode") == "memory" and res == "PASS_CORE_STRICT":
            errors.append(f"{evidence_path}: PASS_CORE_STRICT cannot use verify_mode='memory' (requires final_reload)")
        for key in (
            "volume_rel",
            "surface_area_rel",
            "bbox_abs_m",
            "cg_dist_m",
            "principal_inertia_rel",
            "principal_axis_deg",
        ):
            val = metrics.get(key)
            limit = getattr(tol, key)
            if val is not None and float(val) > limit:
                errors.append(
                    f"{evidence_path}: claims {res} but metrics.{key}={val} exceeds {tol.name} limit {limit}"
                )
    return errors


def verify_dir(evidence_dir: Path, *, repo_root: Path | None = None) -> tuple[int, list[str]]:
    """Verify all *.json evidence files under evidence_dir. Returns (file_count, errors)."""
    files = sorted(p for p in evidence_dir.rglob("*.json") if p.is_file())
    all_errors: list[str] = []
    for f in files:
        all_errors.extend(verify_file(f, repo_root=repo_root))
    return len(files), all_errors
