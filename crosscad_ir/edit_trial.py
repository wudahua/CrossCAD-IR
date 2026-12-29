"""Verifier for independent Phase 3 L4 edit-trial receipts (crosscad-edit-trial/0) (MIT)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from crosscad_ir._paths import repo_root_or_cwd
from crosscad_ir.evidence import sha256_file
from crosscad_ir.profiles import load_schema


def verify_dict(
    data: Any,
    *,
    label: str = "<dict>",
    repo_root: Path | None = None,
) -> list[str]:
    """Validate one parsed crosscad-edit-trial/0 dict and return human-readable error strings."""
    errors: list[str] = []
    if not isinstance(data, dict):
        return [f"{label}: root document must be a JSON object"]

    validator = Draft202012Validator(load_schema("crosscad-edit-trial.schema.json"))
    for err in sorted(validator.iter_errors(data), key=lambda e: list(e.absolute_path)):
        path = "$" + "".join(f"[{p}]" if isinstance(p, int) else f".{p}" for p in err.absolute_path)
        errors.append(f"{label}: schema {path}: {err.message}")
    if errors:
        return errors

    root = (repo_root or repo_root_or_cwd()).resolve()
    sb = data["source_baseline"]
    fix_rel = sb["fixture"]
    fix_path = (root / fix_rel).resolve()
    try:
        fix_path.relative_to(root)
        inside_repo = True
    except ValueError:
        inside_repo = False
    if inside_repo and fix_path.is_file():
        actual_sha = sha256_file(fix_path)
        if actual_sha != sb["fixture_sha256"]:
            errors.append(
                f"{label}: source_baseline.fixture_sha256 mismatch for {fix_rel} "
                f"(recorded={sb['fixture_sha256']}, actual={actual_sha})"
            )

    kind = data["trial_kind"]
    track = data["edit_track"]
    verdict = data["verdict"]
    silent_loss = bool(data["silent_loss_detected"])
    targeting = data["targeting"]
    nw = data["native_write"]
    da = data["dependency_audit"]
    invariants = da["invariants"]

    # Write-call consistency
    if nw["write_called"] and nw["write_call_count"] < 1:
        errors.append(f"{label}: native_write.write_called=true requires write_call_count >= 1")
    if (not nw["write_called"]) and nw["write_call_count"] != 0:
        errors.append(f"{label}: native_write.write_called=false requires write_call_count == 0")

    # Silent-loss blocker
    if silent_loss and verdict == "task_satisfied":
        errors.append(f"{label}: silent_loss_detected=true forbids verdict='task_satisfied'")

    # AI stateless second edit contract
    if track == "ai_stateless_second_edit":
        if not data["session_cleared"]:
            errors.append(f"{label}: ai_stateless_second_edit requires session_cleared=true")
        if data["step_index"] < 2:
            errors.append(f"{label}: ai_stateless_second_edit requires step_index >= 2")
        if not (isinstance(data["previous_trial_id"], str) and data["previous_trial_id"].strip()):
            errors.append(f"{label}: ai_stateless_second_edit requires non-empty previous_trial_id")

    # Ambiguity stop-write rule
    if targeting["candidate_count"] != 1 and nw["write_called"]:
        if verdict not in ("execution_or_regen_failed", "guard_refused_as_expected") and not silent_loss:
            errors.append(
                f"{label}: write_called=true with candidate_count={targeting['candidate_count']} "
                "violates ambiguity stop-write rule (must refuse or report failure/silent_loss)"
            )

    # Strict requirements for task_satisfied
    if verdict == "task_satisfied":
        if kind != "main_edit":
            errors.append(f"{label}: verdict='task_satisfied' requires trial_kind='main_edit'")
        if not nw["write_called"]:
            errors.append(f"{label}: verdict='task_satisfied' requires native_write.write_called=true")
        if not nw["saved_reloaded"]:
            errors.append(f"{label}: verdict='task_satisfied' requires native_write.saved_reloaded=true")
        if nw["regen_status"] != "current":
            errors.append(
                f"{label}: verdict='task_satisfied' requires native_write.regen_status='current' "
                f"(got {nw['regen_status']!r})"
            )
        if targeting["candidate_count"] != 1:
            errors.append(
                f"{label}: verdict='task_satisfied' requires targeting.candidate_count == 1 "
                f"(got {targeting['candidate_count']})"
            )
        if not invariants:
            errors.append(f"{label}: verdict='task_satisfied' requires non-empty dependency_audit.invariants")
        for idx, inv in enumerate(invariants):
            if inv["measured_on_state"] != "post_reload":
                errors.append(
                    f"{label}: dependency_audit.invariants[{idx}] ({inv['name']}) must have "
                    f"measured_on_state='post_reload' for task_satisfied (got {inv['measured_on_state']!r})"
                )
            if not inv["passed"]:
                errors.append(
                    f"{label}: dependency_audit.invariants[{idx}] ({inv['name']}) failed; "
                    "cannot claim verdict='task_satisfied'"
                )

    # Guard negative checks
    if verdict == "guard_refused_as_expected":
        if kind != "guard_negative":
            errors.append(f"{label}: verdict='guard_refused_as_expected' requires trial_kind='guard_negative'")
        prevented_before_write = not nw["write_called"]
        isolated_after_regen = (
            nw["regen_status"] in ("failed", "stale") and nw.get("previous_file_preserved") is True
        )
        caught_relation_loss = silent_loss or any(inv["passed"] is False for inv in invariants)
        if not (prevented_before_write or isolated_after_regen or caught_relation_loss):
            errors.append(
                f"{label}: guard_refused_as_expected requires write_called=false, OR "
                "(regen_status in {failed,stale} and previous_file_preserved=true), OR caught relation failure/silent_loss"
            )

    return errors


def verify_file(path: Path, *, repo_root: Path | None = None) -> list[str]:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    return verify_dict(data, label=str(path), repo_root=repo_root)


def verify_dir(directory: Path, *, repo_root: Path | None = None) -> tuple[int, list[str]]:
    if not directory.is_dir():
        return 0, [f"{directory}: not a directory"]
    files = sorted(directory.rglob("*.json"))
    errors: list[str] = []
    for f in files:
        errors.extend(verify_file(f, repo_root=repo_root))
    return len(files), errors
