"""Outbound exporter self-check helper (`verify_export`, MIT).

Provides a reusable gate for source-CAD reverse exporters (SW / Creo / CATIA / FreeCAD)
to verify before returning ``ok=True`` that:
1. The exported Layer 1 graph passes ``crosscad_ir.validate()`` (errors == 0, gaps == 0);
2. Optional root/feature coverage reports show no silently dropped unconsumed source bodies;
3. Optional ``sketch.intent_summary`` accounting reveals no unacknowledged silent intent loss;
4. Optional expected vs. rebuilt SI baselines match under ``crosscad_ir.baseline.compare()``.
"""

from __future__ import annotations

from typing import Any

from crosscad_ir.baseline import compare as compare_baseline
from crosscad_ir.validate import validate


def _audit_sketch_intent(graph: dict[str, Any], validation_warnings: list[dict[str, Any]]) -> dict[str, Any]:
    nodes = graph.get("nodes") if isinstance(graph.get("nodes"), list) else []
    sketches_total = 0
    sketches_with_intent = 0
    constraints_total = 0
    dimensions_total = 0
    source_constraints = 0
    source_dimensions = 0
    dropped_external = 0
    for node in nodes:
        if not isinstance(node, dict) or node.get("type") != "sketch":
            continue
        sketches_total += 1
        cs = node.get("constraints") if isinstance(node.get("constraints"), list) else []
        ds = node.get("dimensions") if isinstance(node.get("dimensions"), list) else []
        if cs or ds:
            sketches_with_intent += 1
        constraints_total += len(cs)
        dimensions_total += len(ds)
        summary = node.get("intent_summary") if isinstance(node.get("intent_summary"), dict) else {}
        source_constraints += int(summary.get("source_constraint_count") or 0)
        source_dimensions += int(summary.get("source_dimension_count") or 0)
        dropped_external += int(summary.get("dropped_external_relations") or 0)

    silent_drop_sketch_ids = sorted({
        str(w.get("node_id") or "")
        for w in validation_warnings
        if w.get("code") == "SKETCH_INTENT_UNEXPORTED"
    })
    return {
        "sketches_total": sketches_total,
        "sketches_with_intent": sketches_with_intent,
        "constraints_exported": constraints_total,
        "dimensions_exported": dimensions_total,
        "constraints_source": source_constraints,
        "dimensions_source": source_dimensions,
        "dropped_external_relations": dropped_external,
        "silent_drop_sketch_ids": silent_drop_sketch_ids,
    }


def _check_root_coverage(source_summary: dict[str, Any]) -> dict[str, Any]:
    src_roots = [str(x) for x in (source_summary.get("source_roots") or []) if str(x).strip()]
    exp_roots = {str(x) for x in (source_summary.get("exported_roots") or []) if str(x).strip()}
    acc_gaps = {str(x) for x in (source_summary.get("accounted_gap_roots") or []) if str(x).strip()}
    unaccounted = sorted(r for r in src_roots if r not in exp_roots and r not in acc_gaps)
    return {
        "ok": len(unaccounted) == 0,
        "source_root_count": len(src_roots),
        "exported_root_count": len(exp_roots),
        "accounted_gap_count": len(acc_gaps),
        "unaccounted_roots": unaccounted,
    }


def verify_export(
    graph: Any,
    *,
    profile: str | None = None,
    source_summary: dict[str, Any] | None = None,
    expected_baseline: dict[str, Any] | None = None,
    rebuilt_baseline: dict[str, Any] | None = None,
    tier: str = "core_strict",
    output_kind: str | None = None,
    strict_intent: bool = False,
    strict_fields: bool = True,
) -> dict[str, Any]:
    """Run standardized outbound exporter self-check against a Layer 1 IR graph."""
    rep = validate(graph, profile=profile)
    rep_dict = rep.to_dict()
    errors: list[str] = []
    warnings: list[str] = [f"{w['code']}: {w['message']}" for w in rep.warnings]
    code = "OK"

    if not rep.ok:
        first_issue = (rep.errors or rep.gaps or [{}])[0]
        inner_code = str(first_issue.get("code") or "INVALID")
        code = f"L0_EXPORT_INVALID:{inner_code}"
        for issue in rep.errors:
            errors.append(f"[{issue['code']}] {issue['path']}: {issue['message']}")
        for gap in rep.gaps:
            errors.append(f"[{gap['code']}] {gap['path']}: {gap['message']}")

    intent_audit = _audit_sketch_intent(graph if isinstance(graph, dict) else {}, rep.warnings)
    if strict_fields:
        vendor_field_warnings = [w for w in rep.warnings if w.get("code") == "UNDECLARED_VENDOR_FIELD"]
        if vendor_field_warnings:
            if code == "OK":
                code = "EXPORT_UNDECLARED_VENDOR_FIELD"
            for vw in vendor_field_warnings:
                errors.append(f"[{vw['code']}] {vw['path']}: {vw['message']}")

    if strict_intent and intent_audit["silent_drop_sketch_ids"]:
        if code == "OK":
            code = "EXPORT_SILENT_INTENT_LOSS"
        errors.append(
            f"Silent unexported sketch intent detected on sketch(es): {intent_audit['silent_drop_sketch_ids']}"
        )

    root_coverage = None
    if source_summary is not None:
        root_coverage = _check_root_coverage(source_summary)
        if not root_coverage["ok"]:
            if code == "OK":
                code = "EXPORT_INCOMPLETE_ROOT_COVERAGE"
            errors.append(
                f"Unaccounted source root feature(s) missing from export: {root_coverage['unaccounted_roots']}"
            )

    baseline_comparison = None
    if expected_baseline is not None and rebuilt_baseline is not None:
        baseline_comparison = compare_baseline(
            expected_baseline,
            rebuilt_baseline,
            tier=tier,
            output_kind=output_kind,
        )
        if not str(baseline_comparison.get("verdict", "")).startswith("PASS"):
            if code == "OK":
                code = "EXPORT_BASELINE_MISMATCH"
            errors.append(
                f"Baseline comparison verdict={baseline_comparison.get('verdict')}: "
                f"{'; '.join(baseline_comparison.get('failures') or baseline_comparison.get('unknowns') or [])}"
            )

    return {
        "ok": code == "OK" and len(errors) == 0,
        "code": code,
        "validation": rep_dict,
        "intent_audit": intent_audit,
        "root_coverage": root_coverage,
        "baseline_comparison": baseline_comparison,
        "errors": errors,
        "warnings": warnings,
    }
