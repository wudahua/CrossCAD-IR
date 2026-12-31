"""L3 real-machine evidence verifier (crosscad-evidence/1, MIT)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from crosscad_ir._paths import repo_root_or_cwd
from crosscad_ir.baseline import (
    APPROX_TOLERANCES,
    DEFAULT_CORE_TOLERANCES,
    STANDARD_METRICS,
    infer_fixture_output_kind,
    not_applicable_metrics_for_kind,
    required_metrics_for_kind,
)
from crosscad_ir.profiles import load_schema


def sha256_file(path: Path) -> str:
    """Compute cross-platform SHA-256 (normalizes CRLF -> LF for JSON/text files)."""
    raw = path.read_bytes()
    if path.suffix.lower() in (".json", ".md", ".txt", ".yml", ".yaml", ".toml"):
        raw = raw.replace(b"\r\n", b"\n")
    return hashlib.sha256(raw).hexdigest()


def _resolve_part_path(part_rel: str, fixture_file: Path, root: Path) -> Path | None:
    """Resolve a part path from assembly_metrics.part_sha256_map safely within repo root."""
    rel = Path(part_rel)
    if rel.is_absolute() or ".." in rel.parts:
        return None
    root_resolved = root.resolve()
    candidates = [root / rel]
    if fixture_file.parent.name == "assemblies":
        candidates.append(fixture_file.parent.parent / rel)
    candidates.append(fixture_file.parent / rel)
    for cand in candidates:
        try:
            resolved = cand.resolve()
        except OSError:
            continue
        if resolved.is_relative_to(root_resolved) and resolved.is_file():
            return resolved
    return None


def _verify_assembly_metrics(
    evidence_path: Path, data: dict[str, Any], fixture_file: Path, root: Path
) -> list[str]:
    """Verify optional assembly_metrics sub-fields and verdict self-consistency."""
    am = data.get("assembly_metrics")
    if not isinstance(am, dict):
        return []

    errors: list[str] = []
    res = data["result"]

    part_map = am.get("part_sha256_map")
    if isinstance(part_map, dict):
        for part_rel, expected_sha in part_map.items():
            resolved = _resolve_part_path(part_rel, fixture_file, root)
            if resolved is None:
                errors.append(
                    f"{evidence_path}: assembly_metrics.part_sha256_map entry '{part_rel}' not found under {root}"
                )
            else:
                actual_sha = sha256_file(resolved)
                if actual_sha != expected_sha:
                    errors.append(
                        f"{evidence_path}: assembly_metrics.part_sha256_map['{part_rel}'] sha256 mismatch "
                        f"(recorded={expected_sha}, actual={actual_sha})"
                    )

    cs = am.get("constraint_summary")
    if isinstance(cs, dict):
        total = int(cs["total"])
        solved = int(cs["solved"])
        failed = int(cs.get("failed", 0))
        gapped = int(cs.get("gapped", 0))
        failed_ids = cs.get("failed_ids")
        gap_ids = cs.get("gap_ids")
        if solved > total or (solved + failed + gapped) > total:
            errors.append(
                f"{evidence_path}: assembly_metrics.constraint_summary counts inconsistent "
                f"(total={total}, solved={solved}, failed={failed}, gapped={gapped})"
            )
        if failed_ids is not None and "failed" in cs and len(failed_ids) != failed:
            errors.append(
                f"{evidence_path}: assembly_metrics.constraint_summary.failed ({failed}) "
                f"!= len(failed_ids) ({len(failed_ids)})"
            )
        if gap_ids is not None and "gapped" in cs and len(gap_ids) != gapped:
            errors.append(
                f"{evidence_path}: assembly_metrics.constraint_summary.gapped ({gapped}) "
                f"!= len(gap_ids) ({len(gap_ids)})"
            )
        if res in ("PASS_CORE_STRICT", "PASS_APPROXIMATED"):
            if failed > 0 or (failed_ids is not None and len(failed_ids) > 0):
                errors.append(
                    f"{evidence_path}: claims {res} but assembly_metrics.constraint_summary reports failed constraints"
                )
            if res == "PASS_CORE_STRICT":
                if solved != total or gapped > 0 or (gap_ids is not None and len(gap_ids) > 0):
                    errors.append(
                        f"{evidence_path}: claims PASS_CORE_STRICT but assembly_metrics.constraint_summary "
                        f"is not fully solved (total={total}, solved={solved}, gapped={gapped})"
                    )

    poses = am.get("component_pose_errors")
    if isinstance(poses, list):
        seen: set[str] = set()
        tol = (
            DEFAULT_CORE_TOLERANCES
            if res == "PASS_CORE_STRICT"
            else APPROX_TOLERANCES
            if res == "PASS_APPROXIMATED"
            else None
        )
        for entry in poses:
            comp = entry["component"]
            if comp in seen:
                errors.append(
                    f"{evidence_path}: duplicate component '{comp}' in assembly_metrics.component_pose_errors"
                )
            seen.add(comp)
            if tol is not None:
                trans = float(entry["translation_abs_m"])
                rot = float(entry["rotation_deg"])
                if trans > tol.cg_dist_m:
                    errors.append(
                        f"{evidence_path}: claims {res} but component '{comp}' translation_abs_m={trans} "
                        f"exceeds {tol.name} limit {tol.cg_dist_m}"
                    )
                if rot > tol.principal_axis_deg:
                    errors.append(
                        f"{evidence_path}: claims {res} but component '{comp}' rotation_deg={rot} "
                        f"exceeds {tol.name} limit {tol.principal_axis_deg}"
                    )

    return errors


def audit_evidence_completeness(
    data: dict[str, Any],
    *,
    repo_root: Path | None = None,
) -> dict[str, Any]:
    """Audit metric completeness of an evidence dict without failing legacy records."""
    root = repo_root or repo_root_or_cwd()
    fixture_rel = str(data.get("fixture") or "")
    inferred = infer_fixture_output_kind(fixture_rel, repo_root=root)
    explicit = data.get("output_kind")
    eff_kind = explicit if isinstance(explicit, str) else inferred
    na = set(not_applicable_metrics_for_kind(eff_kind))
    req = required_metrics_for_kind(eff_kind)
    metrics = data.get("metrics") or {}
    states = {
        key: ("measured" if metrics.get(key) is not None else ("not_applicable" if key in na else "unmeasured"))
        for key in STANDARD_METRICS
    }
    missing_req = [key for key in req if metrics.get(key) is None]
    return {
        "output_kind": eff_kind,
        "inferred_output_kind": inferred,
        "metric_states": states,
        "missing_required": missing_req,
        "has_unmeasured_required": bool(missing_req),
    }


def _verify_open_sheet_metrics(
    evidence_path: Path,
    data: dict[str, Any],
    eff_kind: str,
) -> list[str]:
    osm = data.get("open_sheet_metrics")
    if not isinstance(osm, dict):
        return []
    errors: list[str] = []
    if eff_kind != "open_sheet":
        errors.append(
            f"{evidence_path}: open_sheet_metrics is only valid for output_kind='open_sheet' (got {eff_kind!r})"
        )
        return errors
    res = data["result"]
    if res in ("PASS_CORE_STRICT", "PASS_APPROXIMATED"):
        tol = DEFAULT_CORE_TOLERANCES if res == "PASS_CORE_STRICT" else APPROX_TOLERANCES
        if osm.get("solid_count") is not None and int(osm["solid_count"]) > 0:
            errors.append(
                f"{evidence_path}: claims {res} on open_sheet but open_sheet_metrics.solid_count={osm['solid_count']} > 0"
            )
        if osm.get("normal_reversed") is True:
            errors.append(
                f"{evidence_path}: claims {res} on open_sheet but open_sheet_metrics.normal_reversed=true"
            )
        max_n = osm.get("max_normal_deg")
        n_limit = 0.5 if res == "PASS_CORE_STRICT" else 2.0
        if max_n is not None and float(max_n) > n_limit:
            errors.append(
                f"{evidence_path}: claims {res} on open_sheet but open_sheet_metrics.max_normal_deg={max_n} exceeds {n_limit}"
            )
        shift_abs = osm.get("signed_shift_abs_m")
        if shift_abs is not None and float(shift_abs) > tol.cg_dist_m:
            errors.append(
                f"{evidence_path}: claims {res} on open_sheet but open_sheet_metrics.signed_shift_abs_m={shift_abs} exceeds {tol.cg_dist_m}"
            )
    return errors


def verify_file(
    evidence_path: Path,
    *,
    repo_root: Path | None = None,
    strict_completeness: bool = False,
) -> list[str]:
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

    inferred_kind = infer_fixture_output_kind(fixture_rel, repo_root=root)
    explicit_kind = data.get("output_kind")
    if explicit_kind is not None and fixture_file.is_file() and explicit_kind != inferred_kind:
        errors.append(
            f"{evidence_path}: output_kind={explicit_kind!r} disagrees with inferred fixture output_kind={inferred_kind!r}"
        )
    eff_kind = explicit_kind if explicit_kind is not None else inferred_kind

    # Verify result vs metrics self-consistency
    res = data["result"]
    metrics = data.get("metrics") or {}
    if res in ("PASS_CORE_STRICT", "PASS_APPROXIMATED"):
        tol = DEFAULT_CORE_TOLERANCES if res == "PASS_CORE_STRICT" else APPROX_TOLERANCES
        if data.get("verify_mode") == "memory" and res == "PASS_CORE_STRICT":
            errors.append(f"{evidence_path}: PASS_CORE_STRICT cannot use verify_mode='memory' (requires final_reload)")
        if explicit_kind is not None or strict_completeness:
            for req_key in required_metrics_for_kind(eff_kind):
                if metrics.get(req_key) is None:
                    errors.append(
                        f"{evidence_path}: claims {res} for output_kind='{eff_kind}' but required metrics.{req_key} is missing (must be UNKNOWN)"
                    )
        for key in STANDARD_METRICS:
            val = metrics.get(key)
            limit = getattr(tol, key)
            if val is not None and float(val) > limit:
                errors.append(
                    f"{evidence_path}: claims {res} but metrics.{key}={val} exceeds {tol.name} limit {limit}"
                )

    errors.extend(_verify_open_sheet_metrics(evidence_path, data, eff_kind))
    errors.extend(_verify_assembly_metrics(evidence_path, data, fixture_file, root))
    return errors


def verify_dir(
    evidence_dir: Path,
    *,
    repo_root: Path | None = None,
    strict_completeness: bool = False,
) -> tuple[int, list[str]]:
    """Verify all *.json evidence files under evidence_dir. Returns (file_count, errors)."""
    files = sorted(p for p in evidence_dir.rglob("*.json") if p.is_file())
    all_errors: list[str] = []
    for f in files:
        all_errors.extend(verify_file(f, repo_root=repo_root, strict_completeness=strict_completeness))
    return len(files), all_errors
