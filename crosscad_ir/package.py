"""Whole-package offline verifier for ``crosscad-package/1`` directories (MIT).

Checks manifest schema compliance, safe relative paths, declared SHA-256 digests,
empty/unwrapped IR graphs, part vs assembly vocabulary domains, component source
closure, manifest counts, baseline normalization completeness, and compatibility
gap synchronization.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from crosscad_ir.baseline import infer_graph_output_kind, normalize_baseline_dict
from crosscad_ir.dof_audit import _classify_gap_omitted_type, audit_assembly_dof
from crosscad_ir.export_verify import verify_export
from crosscad_ir.profiles import load_schema
from crosscad_ir.validate import ASSEMBLY_NODE_TYPES, validate

_MANIFEST_VALIDATOR: Draft202012Validator | None = None


def _get_manifest_validator() -> Draft202012Validator:
    global _MANIFEST_VALIDATOR
    if _MANIFEST_VALIDATOR is None:
        _MANIFEST_VALIDATOR = Draft202012Validator(load_schema("crosscad-package.schema.json"))
    return _MANIFEST_VALIDATOR


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _issue(code: str, path: str, message: str) -> dict[str, str]:
    return {"code": code, "path": path, "message": message}


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _resolve_safe_rel(pkg_root: Path, rel_str: str) -> tuple[Path | None, str | None]:
    """Resolve a relative manifest path inside ``pkg_root``, rejecting escapes."""
    if not isinstance(rel_str, str) or not rel_str.strip():
        return None, "empty path"
    norm_str = rel_str.replace("\\", "/")
    if norm_str.startswith("/") or (len(norm_str) >= 2 and norm_str[1] == ":"):
        return None, f"absolute path disallowed: {rel_str!r}"
    if ".." in Path(norm_str).parts:
        return None, f"parent traversal '..' disallowed: {rel_str!r}"
    root_resolved = pkg_root.resolve()
    candidate = (root_resolved / norm_str).resolve()
    try:
        candidate.relative_to(root_resolved)
    except ValueError:
        return None, f"path escapes package root: {rel_str!r}"
    return candidate, None


def _infer_graph_domain(graph: dict[str, Any]) -> str:
    doc_type = graph.get("document_type")
    if doc_type in ("part", "assembly"):
        return str(doc_type)
    nodes = graph.get("nodes")
    if isinstance(nodes, list):
        node_types = {n.get("type") for n in nodes if isinstance(n, dict) and isinstance(n.get("type"), str)}
        if node_types & ASSEMBLY_NODE_TYPES:
            return "assembly"
    return "part"


def _collect_compat_omitted_mates(compat_doc: dict[str, Any]) -> list[Any]:
    out: list[Any] = []
    if isinstance(compat_doc.get("omitted_mates"), list):
        out.extend(compat_doc["omitted_mates"])
    asms = compat_doc.get("assemblies")
    if isinstance(asms, dict):
        for akey in sorted(asms.keys()):
            ainfo = asms[akey]
            if isinstance(ainfo, dict) and isinstance(ainfo.get("omitted_mates"), list):
                out.extend(ainfo["omitted_mates"])
    return out


def _summarize_omitted_entries(entries: list[Any]) -> tuple[int, set[str]]:
    total = 0
    types: set[str] = set()
    for entry in entries:
        if isinstance(entry, str) and entry.strip():
            total += 1
            types.add(entry.strip().lower())
        elif isinstance(entry, dict):
            raw_t = entry.get("mate_type") or entry.get("type")
            if isinstance(raw_t, str) and raw_t.strip():
                types.add(raw_t.strip().lower())
            cnt = entry.get("count")
            total += cnt if isinstance(cnt, int) and cnt > 0 else 1
    return total, types


_OMITTED_MATE_SYNC_TYPES = frozenset({"belt", "lock_to_sketch", "gear", "cam", "rack_pinion", "slot_mate"})


def _check_baseline_file(
    pkg_dir: Path,
    rel_path: str,
    expected_sha: str | None,
    graph: dict[str, Any] | None,
    field_path: str,
    errors: list[dict[str, str]],
    warnings: list[dict[str, str]],
) -> None:
    target, esc_err = _resolve_safe_rel(pkg_dir, rel_path)
    if esc_err or target is None:
        errors.append(_issue("PACKAGE_PATH_ESCAPE", field_path, esc_err or "invalid baseline path"))
        return
    if not target.is_file():
        errors.append(_issue("PACKAGE_FILE_MISSING", field_path, f"Baseline file not found: {rel_path}"))
        return
    if expected_sha is not None:
        actual_sha = _sha256_file(target)
        if actual_sha.lower() != expected_sha.lower():
            errors.append(
                _issue(
                    "PACKAGE_SHA256_MISMATCH",
                    field_path,
                    f"SHA-256 mismatch for {rel_path}: declared={expected_sha.lower()} actual={actual_sha.lower()}",
                )
            )
    try:
        raw_bl = _load_json(target)
    except Exception as exc:  # noqa: BLE001
        errors.append(_issue("PACKAGE_BASELINE_INVALID", field_path, f"Could not parse JSON {rel_path}: {exc}"))
        return
    if not isinstance(raw_bl, dict):
        errors.append(_issue("PACKAGE_BASELINE_INVALID", field_path, f"Baseline {rel_path} must be a JSON object."))
        return
    norm = normalize_baseline_dict(raw_bl)
    kind = infer_graph_output_kind(graph) if isinstance(graph, dict) else "solid"
    if kind != "open_sheet" and norm.get("volume_m3") is None:
        warnings.append(
            _issue(
                "BASELINE_MISSING_VOLUME",
                field_path,
                f"Baseline {rel_path} omits volume_m3 (flat or mass_properties.volume_m3).",
            )
        )
    if not isinstance(norm.get("tight_bbox_m"), dict):
        warnings.append(
            _issue(
                "BASELINE_MISSING_TIGHT_BBOX",
                field_path,
                f"Baseline {rel_path} omits tight_bbox_m.",
            )
        )


@dataclass
class PackageReport:
    """Result returned by :func:`verify_package`."""

    ok: bool
    package_dir: str
    kind: str | None
    errors: list[dict[str, str]] = field(default_factory=list)
    warnings: list[dict[str, str]] = field(default_factory=list)
    files_checked: list[str] = field(default_factory=list)
    dof_audit: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "ok": self.ok,
            "package_dir": self.package_dir,
            "kind": self.kind,
            "errors": self.errors,
            "warnings": self.warnings,
            "files_checked": self.files_checked,
        }
        if self.dof_audit is not None:
            out["dof_audit"] = self.dof_audit
        return out


def verify_package(
    pkg_dir: Path | str,
    *,
    profile: str | None = None,
    strict_export: bool = False,
    strict_intent: bool = False,
    strict_fields: bool = False,
    check_dof: bool = False,
) -> PackageReport:
    """Validate a ``crosscad-package/1`` directory offline."""
    root = Path(pkg_dir)
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    files_checked: list[str] = []

    manifest_path = root / "manifest.json"
    if not root.is_dir() or not manifest_path.is_file():
        errors.append(
            _issue(
                "PACKAGE_MANIFEST_MISSING",
                "$.manifest.json",
                f"Package directory missing manifest.json: {root}",
            )
        )
        return PackageReport(ok=False, package_dir=str(root), kind=None, errors=errors, warnings=warnings)

    try:
        manifest = _load_json(manifest_path)
    except Exception as exc:  # noqa: BLE001
        errors.append(
            _issue(
                "PACKAGE_MANIFEST_INVALID",
                "$.manifest.json",
                f"Could not parse manifest.json: {exc}",
            )
        )
        return PackageReport(ok=False, package_dir=str(root), kind=None, errors=errors, warnings=warnings)

    schema_errs = sorted(_get_manifest_validator().iter_errors(manifest), key=lambda e: list(e.absolute_path))
    if schema_errs:
        for err in schema_errs:
            jpath = "$." + ".".join(str(p) for p in err.absolute_path) if err.absolute_path else "$"
            msg = err.message
            if "Additional properties are not allowed" in msg:
                msg += " (Move vendor/export metadata such as generator, build_order, part_key, asm_key, source_name into compatibility.json.)"
            errors.append(_issue("PACKAGE_MANIFEST_INVALID", jpath, msg))
        return PackageReport(
            ok=False,
            package_dir=str(root),
            kind=manifest.get("kind") if isinstance(manifest, dict) else None,
            errors=errors,
            warnings=warnings,
        )

    pkg_kind = manifest.get("kind")
    if pkg_kind is None:
        pkg_kind = "assembly" if ("entry" in manifest or "assembly" in manifest) else "part"

    loaded_graphs: dict[str, dict[str, Any]] = {}
    listed_part_paths: set[str] = set()
    listed_asm_paths: set[str] = set()

    def _check_ir_file(
        rel_path: str,
        expected_sha: str | None,
        expected_domain: str,
        field_path: str,
    ) -> dict[str, Any] | None:
        norm_rel = rel_path.replace("\\", "/")
        target, esc_err = _resolve_safe_rel(root, rel_path)
        if esc_err or target is None:
            errors.append(_issue("PACKAGE_PATH_ESCAPE", field_path, esc_err or "invalid path"))
            return None
        if not target.is_file():
            errors.append(_issue("PACKAGE_FILE_MISSING", field_path, f"IR file not found: {rel_path}"))
            return None
        if expected_sha is not None:
            actual_sha = _sha256_file(target)
            if actual_sha.lower() != expected_sha.lower():
                errors.append(
                    _issue(
                        "PACKAGE_SHA256_MISMATCH",
                        field_path,
                        f"SHA-256 mismatch for {rel_path}: declared={expected_sha.lower()} actual={actual_sha.lower()}",
                    )
                )
        if norm_rel in loaded_graphs:
            return loaded_graphs[norm_rel]
        try:
            graph = _load_json(target)
        except Exception as exc:  # noqa: BLE001
            errors.append(_issue("PACKAGE_IR_INVALID", field_path, f"Could not parse IR JSON {rel_path}: {exc}"))
            return None
        files_checked.append(norm_rel)

        if not isinstance(graph, dict) or not isinstance(graph.get("nodes"), list) or len(graph["nodes"]) == 0:
            errors.append(
                _issue(
                    "PACKAGE_EMPTY_IR_GRAPH",
                    field_path,
                    f"IR file {rel_path} lacks a non-empty 'nodes' array (possible unwrapped/empty export).",
                )
            )
            return None

        loaded_graphs[norm_rel] = graph
        actual_domain = _infer_graph_domain(graph)
        if actual_domain != expected_domain:
            errors.append(
                _issue(
                    "PACKAGE_DOMAIN_MISMATCH",
                    field_path,
                    f"IR file {rel_path} has domain '{actual_domain}' but manifest role expects '{expected_domain}'.",
                )
            )

        # Validate IR (or run strict export_verify when requested)
        if strict_export:
            exp_res = verify_export(
                graph,
                profile=profile,
                strict_intent=strict_intent,
                strict_fields=strict_fields,
            )
            if not exp_res["ok"]:
                errors.append(
                    _issue(
                        "PACKAGE_IR_INVALID",
                        field_path,
                        f"{rel_path} failed export-verify ({exp_res['code']}): {'; '.join(exp_res['errors'][:3])}",
                    )
                )
        else:
            rep = validate(graph, profile=profile)
            if not rep.ok:
                first_msgs = [f"[{i['code']}] {i['message']}" for i in (rep.errors + rep.gaps)[:3]]
                errors.append(
                    _issue(
                        "PACKAGE_IR_INVALID",
                        field_path,
                        f"{rel_path} failed validate: {'; '.join(first_msgs)}",
                    )
                )
        return graph

    # 1. Single-part manifest (ir_file)
    entry_graph: dict[str, Any] | None = None
    if "ir_file" in manifest:
        ir_rel = str(manifest["ir_file"])
        listed_part_paths.add(ir_rel.replace("\\", "/"))
        g = _check_ir_file(ir_rel, manifest.get("ir_sha256"), "part", "$.ir_file")
        entry_graph = g
        if g is not None and "node_count" in manifest:
            if manifest["node_count"] != len(g["nodes"]):
                errors.append(
                    _issue(
                        "PACKAGE_COUNT_MISMATCH",
                        "$.node_count",
                        f"manifest node_count={manifest['node_count']} != len(nodes)={len(g['nodes'])} in {ir_rel}",
                    )
                )

    # 2. Entry assembly (entry or assembly)
    entry_rel: str | None = None
    if "entry" in manifest:
        entry_rel = str(manifest["entry"])
        listed_asm_paths.add(entry_rel.replace("\\", "/"))
        entry_graph = _check_ir_file(entry_rel, manifest.get("entry_sha256"), "assembly", "$.entry")
    elif "assembly" in manifest:
        entry_rel = str(manifest["assembly"])
        listed_asm_paths.add(entry_rel.replace("\\", "/"))
        entry_graph = _check_ir_file(entry_rel, None, "assembly", "$.assembly")

    # 3. Declared assemblies[]
    for idx, item in enumerate(manifest.get("assemblies") or []):
        if isinstance(item, str):
            a_rel, a_sha = item, None
        else:
            a_rel, a_sha = str(item["path"]), item.get("sha256")
        listed_asm_paths.add(a_rel.replace("\\", "/"))
        _check_ir_file(a_rel, a_sha, "assembly", f"$.assemblies[{idx}]")

    # 4. Declared parts[]
    for idx, item in enumerate(manifest.get("parts") or []):
        if isinstance(item, str):
            p_rel, p_sha, p_bl, p_bl_sha = item, None, None, None
        else:
            p_rel = str(item["path"])
            p_sha = item.get("sha256")
            p_bl = item.get("baseline_path")
            p_bl_sha = item.get("baseline_sha256")
        listed_part_paths.add(p_rel.replace("\\", "/"))
        p_graph = _check_ir_file(p_rel, p_sha, "part", f"$.parts[{idx}]")
        if p_bl is not None:
            _check_baseline_file(root, str(p_bl), p_bl_sha, p_graph, f"$.parts[{idx}].baseline_path", errors, warnings)

    def _check_base_step_ref(
        rel_step: str,
        expected_sha: str | None,
        field_path: str,
    ) -> None:
        target, esc_err = _resolve_safe_rel(root, rel_step)
        if esc_err or target is None:
            errors.append(_issue("PACKAGE_PATH_ESCAPE", field_path, esc_err or "invalid base STEP path"))
            return
        if not target.is_file():
            errors.append(_issue("PACKAGE_FILE_MISSING", field_path, f"Hybrid base STEP file not found: {rel_step}"))
            return
        if expected_sha is not None:
            actual_sha = _sha256_file(target)
            if actual_sha.lower() != expected_sha.lower():
                errors.append(
                    _issue(
                        "PACKAGE_SHA256_MISMATCH",
                        field_path,
                        f"SHA-256 mismatch for {rel_step}: declared={expected_sha.lower()} actual={actual_sha.lower()}",
                    )
                )

    # 5. Root baseline_file and optional hybrid base_step_file
    if "baseline_file" in manifest:
        _check_baseline_file(
            root,
            str(manifest["baseline_file"]),
            manifest.get("baseline_sha256"),
            entry_graph,
            "$.baseline_file",
            errors,
            warnings,
        )

    if "base_step_file" in manifest:
        _check_base_step_ref(
            str(manifest["base_step_file"]),
            manifest.get("base_step_sha256"),
            "$.base_step_file",
        )

    # 5b. Check base_brep nodes & hybrid_brep transfer_tier consistency across loaded part graphs
    for p_rel, p_graph in sorted(loaded_graphs.items()):
        has_base_brep = any(isinstance(n, dict) and n.get("type") == "base_brep" for n in (p_graph.get("nodes") or []))
        is_hybrid = has_base_brep or p_graph.get("transfer_tier") == "hybrid_brep"
        if is_hybrid:
            m_tier = manifest.get("transfer_tier")
            if m_tier == "parametric":
                errors.append(
                    _issue(
                        "PACKAGE_HYBRID_TIER_MISMATCH",
                        "$.transfer_tier",
                        f"IR file {p_rel} uses hybrid_brep/base_brep, but manifest.transfer_tier is 'parametric'.",
                    )
                )
            elif m_tier is None:
                warnings.append(
                    _issue(
                        "PACKAGE_HYBRID_TIER_UNDECLARED",
                        "$.transfer_tier",
                        f"IR file {p_rel} uses hybrid_brep/base_brep; declare transfer_tier='hybrid_brep' in manifest.json to keep L3 statistics isolated.",
                    )
                )
        for nidx, node in enumerate(p_graph.get("nodes") or []):
            if not isinstance(node, dict) or node.get("type") != "base_brep":
                continue
            sf = node.get("step_file")
            if isinstance(sf, str):
                _check_base_step_ref(
                    sf,
                    node.get("step_sha256") if isinstance(node.get("step_sha256"), str) else None,
                    f"{p_rel}:$.nodes[{nidx}].step_file",
                )

    # 6. Entry assembly top-level component/mate counts
    if entry_rel is not None and entry_graph is not None:
        top_comps = sum(1 for n in entry_graph["nodes"] if isinstance(n, dict) and n.get("type") == "component")
        top_mates = sum(1 for n in entry_graph["nodes"] if isinstance(n, dict) and n.get("type") == "mate")
        if "component_count" in manifest and manifest["component_count"] != top_comps:
            errors.append(
                _issue(
                    "PACKAGE_COUNT_MISMATCH",
                    "$.component_count",
                    f"manifest component_count={manifest['component_count']} != entry top-level components={top_comps}",
                )
            )
        if "mate_count" in manifest and manifest["mate_count"] != top_mates:
            errors.append(
                _issue(
                    "PACKAGE_COUNT_MISMATCH",
                    "$.mate_count",
                    f"manifest mate_count={manifest['mate_count']} != entry top-level mates={top_mates}",
                )
            )

    # 7. Assembly component.source.path closure check across all loaded assembly graphs
    all_listed = listed_part_paths | listed_asm_paths
    for asm_rel in sorted(listed_asm_paths):
        a_graph = loaded_graphs.get(asm_rel)
        if not a_graph:
            continue
        for nidx, node in enumerate(a_graph["nodes"]):
            if not isinstance(node, dict) or node.get("type") != "component":
                continue
            src = node.get("source")
            sp = src.get("path") if isinstance(src, dict) else None
            if not isinstance(sp, str) or not sp.strip():
                continue
            norm_sp = sp.replace("\\", "/")
            target, esc_err = _resolve_safe_rel(root, sp)
            if esc_err or target is None:
                errors.append(
                    _issue(
                        "PACKAGE_PATH_ESCAPE",
                        f"{asm_rel}:$.nodes[{nidx}].source.path",
                        esc_err or f"Invalid component source path: {sp!r}",
                    )
                )
                continue
            if not target.is_file():
                errors.append(
                    _issue(
                        "PACKAGE_COMPONENT_REF_BROKEN",
                        f"{asm_rel}:$.nodes[{nidx}].source.path",
                        f"Component '{node.get('id')}' references missing file: {sp}",
                    )
                )
            elif norm_sp not in all_listed:
                warnings.append(
                    _issue(
                        "PACKAGE_UNLISTED_COMPONENT_SOURCE",
                        f"{asm_rel}:$.nodes[{nidx}].source.path",
                        f"Component '{node.get('id')}' references '{sp}' which exists on disk but is not listed in manifest.json.",
                    )
                )

    # 8. Compatibility gaps synchronization warning
    compat_rel = manifest.get("compatibility_file")
    compat_path: Path | None = None
    if isinstance(compat_rel, str):
        compat_path, esc_err = _resolve_safe_rel(root, compat_rel)
        if esc_err or compat_path is None:
            errors.append(_issue("PACKAGE_PATH_ESCAPE", "$.compatibility_file", esc_err or "invalid path"))
        elif not compat_path.is_file():
            errors.append(_issue("PACKAGE_FILE_MISSING", "$.compatibility_file", f"Compatibility file not found: {compat_rel}"))
        elif manifest.get("compatibility_sha256"):
            actual_sha = _sha256_file(compat_path)
            if actual_sha.lower() != str(manifest["compatibility_sha256"]).lower():
                errors.append(
                    _issue(
                        "PACKAGE_SHA256_MISMATCH",
                        "$.compatibility_file",
                        f"SHA-256 mismatch for {compat_rel}.",
                    )
                )
    else:
        default_compat = root / "compatibility.json"
        if default_compat.is_file():
            compat_path = default_compat

    if compat_path is not None and compat_path.is_file():
        try:
            compat_doc = _load_json(compat_path)
        except Exception:  # noqa: BLE001
            compat_doc = None
        if isinstance(compat_doc, dict):
            compat_gaps = compat_doc.get("gaps")
            manifest_gaps = manifest.get("gaps") or []
            if isinstance(compat_gaps, list) and len(compat_gaps) > 0 and len(manifest_gaps) == 0:
                warnings.append(
                    _issue(
                        "PACKAGE_GAPS_OUT_OF_SYNC",
                        "$.gaps",
                        f"{compat_path.name} records {len(compat_gaps)} gap(s) while manifest.json gaps[] is empty.",
                    )
                )
            manifest_omitted = list(manifest.get("omitted_mates") or [])
            compat_omitted = _collect_compat_omitted_mates(compat_doc)
            if compat_omitted and not manifest_omitted:
                warnings.append(
                    _issue(
                        "PACKAGE_OMITTED_MATES_OUT_OF_SYNC",
                        "$.omitted_mates",
                        f"{compat_path.name} records {len(compat_omitted)} omitted_mates entry/entries while manifest.json omitted_mates[] is empty "
                        f"(canonical location is manifest.json omitted_mates[] using 'mate_type').",
                    )
                )
            elif compat_omitted and manifest_omitted:
                m_cnt, m_types = _summarize_omitted_entries(manifest_omitted)
                c_cnt, c_types = _summarize_omitted_entries(compat_omitted)
                if m_cnt != c_cnt or m_types != c_types:
                    warnings.append(
                        _issue(
                            "PACKAGE_OMITTED_MATES_OUT_OF_SYNC",
                            "$.omitted_mates",
                            f"manifest.json omitted_mates (count={m_cnt}, types={sorted(m_types)}) disagrees with "
                            f"{compat_path.name} omitted_mates (count={c_cnt}, types={sorted(c_types)}).",
                        )
                    )
            elif not manifest_omitted and not compat_omitted:
                gap_mate_types = {
                    t
                    for g in (list(manifest_gaps) + (compat_gaps if isinstance(compat_gaps, list) else []))
                    for t in [_classify_gap_omitted_type(g)]
                    if t in _OMITTED_MATE_SYNC_TYPES
                }
                if gap_mate_types:
                    warnings.append(
                        _issue(
                            "PACKAGE_OMITTED_MATES_OUT_OF_SYNC",
                            "$.omitted_mates",
                            f"gaps[] records omitted transmission/lock mate type(s) {sorted(gap_mate_types)} "
                            f"while manifest.json omitted_mates[] is empty.",
                        )
                    )
    else:
        manifest_omitted = list(manifest.get("omitted_mates") or [])
        manifest_gaps = list(manifest.get("gaps") or [])
        if not manifest_omitted:
            gap_mate_types = {
                t
                for g in manifest_gaps
                for t in [_classify_gap_omitted_type(g)]
                if t in _OMITTED_MATE_SYNC_TYPES
            }
            if gap_mate_types:
                warnings.append(
                    _issue(
                        "PACKAGE_OMITTED_MATES_OUT_OF_SYNC",
                        "$.omitted_mates",
                        f"manifest.json gaps[] records omitted transmission/lock mate type(s) {sorted(gap_mate_types)} "
                        f"while manifest.json omitted_mates[] is empty.",
                    )
                )

    dof_dict: dict[str, Any] | None = None
    if check_dof and pkg_kind == "assembly" and entry_rel is not None and entry_graph is not None:
        try:
            dof_rep = audit_assembly_dof(root)
            dof_dict = dof_rep.to_dict()
            if not dof_rep.ok:
                warnings.append(
                    _issue(
                        "PACKAGE_DOF_AUDIT_WARN",
                        entry_rel,
                        f"DOF audit flagged status={dof_rep.status_classification}, "
                        f"inconsistencies={len(dof_rep.geometric_inconsistencies)}, "
                        f"unresolved={len(dof_rep.unresolved_mates)}.",
                    )
                )
            for dof_warn in dof_rep.warnings:
                warnings.append(_issue("PACKAGE_DOF_AUDIT_DETAIL", entry_rel, dof_warn))
        except Exception as exc:  # noqa: BLE001
            warnings.append(
                _issue(
                    "PACKAGE_DOF_AUDIT_SKIPPED",
                    entry_rel,
                    f"Diagnostic DOF audit skipped due to package error: {exc}",
                )
            )

    return PackageReport(
        ok=len(errors) == 0,
        package_dir=str(root),
        kind=pkg_kind,
        errors=errors,
        warnings=warnings,
        files_checked=files_checked,
        dof_audit=dof_dict,
    )


def verify_packages_batch(
    root_dir: Path | str,
    *,
    profile: str | None = None,
    strict_export: bool = False,
    strict_intent: bool = False,
    strict_fields: bool = False,
    check_dof: bool = False,
    exclude_dirs: frozenset[str] = frozenset({"conformance"}),
) -> dict[str, Any]:
    """Discover and verify all ``crosscad-package/1`` directories under ``root_dir``."""
    base = Path(root_dir)
    manifests = sorted(
        mf for mf in base.rglob("manifest.json") if not (set(mf.relative_to(base).parts) & exclude_dirs)
    )
    reports: dict[str, dict[str, Any]] = {}
    all_ok = True
    for mf in manifests:
        pkg_dir = mf.parent
        rel = pkg_dir.relative_to(base).as_posix()
        rep = verify_package(
            pkg_dir,
            profile=profile,
            strict_export=strict_export,
            strict_intent=strict_intent,
            strict_fields=strict_fields,
            check_dof=check_dof,
        )
        reports[rel] = rep.to_dict()
        if not rep.ok:
            all_ok = False
    return {
        "ok": all_ok,
        "package_count": len(manifests),
        "packages": reports,
    }
