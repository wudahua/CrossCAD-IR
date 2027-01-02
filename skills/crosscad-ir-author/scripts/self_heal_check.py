"""Offline validator & self-healing repair-plan helper for CrossCAD-IR 1.4 authoring (MIT).

Zero CAD dependency. Strictly separates ``validate`` (read-only, zero implicit
normalization) from explicit ``--apply-safe-normalize``.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

# Support direct script invocation without editable install.
try:
    import crosscad_ir as cx
except ModuleNotFoundError:  # pragma: no cover - fallback for standalone runs
    _REPO_ROOT = Path(__file__).resolve().parents[3]
    if str(_REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(_REPO_ROOT))
    import crosscad_ir as cx

_EXACT_CODE_FIXES: dict[str, tuple[str, bool]] = {
    "ANCHOR_UNRESOLVED": (
        "Re-sample a real non-zero geometric anchor (near/dir/radius) on the source model and remove anchor_unresolved=true.",
        False,
    ),
    "CHIRAL_MIRROR_TRANSFORM": (
        "Do NOT flip signs to force det(R)=+1. Create a dedicated mirrored part file and reference it from the assembly.",
        False,
    ),
    "COMPONENT_AFTER_MATE": (
        "Reorder nodes[] so every 'component' node appears strictly before every 'mate' node.",
        False,
    ),
    "EXTENSION_UNDECLARED": (
        "Declare every lowercase extension namespace used in extensions/extensions_required inside top-level extensions_used[].",
        False,
    ),
    "FAKE_ZERO_ANCHOR": (
        "Sample a real non-origin point on the geometry, or set origin_anchor_verified=true if the origin anchor is verified.",
        False,
    ),
    "FORWARD_OR_UNKNOWN_REF": (
        "Fix the node id spelling or move the referenced node earlier in nodes[] so all references point backward.",
        False,
    ),
    "FRAME_NOT_ORTHONORMAL": (
        "Normalize frame.xdir and Gram-Schmidt orthogonalize/normalize frame.ydir (unit/ortho tolerance 1e-6).",
        False,
    ),
    "INVALID_ENUM": (
        "Replace the field value with a documented enum value from references/node_catalog_1_4.md.",
        False,
    ),
    "INVALID_NODE_ID": (
        "Rename node id to a unique lowercase ASCII identifier matching ^[a-z][a-z0-9_]{0,27}$.",
        False,
    ),
    "INVALID_NUMBER": (
        "Replace with a finite valid number in SI units (meters / radians; degrees only for circular_pattern.angle_deg).",
        False,
    ),
    "IR_SCHEMA_VERSION_REMOVED": (
        "Replace the deprecated private schema_version (e.g. creo-ir/1.0) with 'crosscad-ir/1.4'.",
        False,
    ),
    "MISSING_EXTRUDE_DIRECTION_BASIS": (
        "Set top-level extrude_direction_basis to 'sketch_frame' (recommended for all new Profile >= 1.2 exports).",
        True,
    ),
    "MISSING_SKETCH_FRAME": (
        "Add explicit right-handed frame: {origin: [x,y,z], xdir: [...], ydir: [...]} in meters.",
        False,
    ),
    "MIXED_VOCABULARY": (
        "Split part nodes and assembly nodes (component/mate) into separate .ir.json files (crosscad-package/1).",
        False,
    ),
    "SKETCH_INTENT_DRIFT": (
        "Align the constraint/dimension value and refs with the exact 2D profile coordinates (tolerances: 1e-5 m / 1e-4 rad), or drop unexpressible items into intent_summary.dropped_drift_*.",
        False,
    ),
    "SKETCH_INTENT_UNEXPORTED": (
        "Export every expressible constraint/dimension, or explicitly account for dropped external/unsupported items inside intent_summary.dropped_external_relations / dropped_drift_*.",
        False,
    ),
    "SKETCH_NOT_PRECEDING": (
        "Move the referenced sketch immediately before this consumer node (index idx - 1).",
        False,
    ),
    "TOPOLOGY_INDEX_IN_EXCHANGE": (
        "Remove face_index/edge_index/edge_indices/edge_conditions/select_all_edges and use geometric anchors {kind, near, dir?, length?, radius?}.",
        False,
    ),
    "TRANSFORM_NOT_ORTHONORMAL": (
        "Fix component.transform to 13 finite numbers with proper orthogonal 3x3 R (tol 1e-5), det(R)=+1, and scale=1.0.",
        False,
    ),
    "GAP_UNSUPPORTED_SUBMODE": (
        "Remove the uncalibrated submode (e.g. flip_side_to_cut=true) or let the target compiler fail closed with GAP_UNSUPPORTED_SUBMODE.",
        False,
    ),
    "ORIGIN_ANCHOR_AMBIGUOUS": (
        "Re-sample a non-origin interior point on the actual mating face, or use kind='datum_plane' with unit dir for canonical datum mates.",
        False,
    ),
    "UNCALIBRATED_EXTRUDE_SUBMODE": (
        "Verify whether the target CAD calibrates this extrude submode (region_anchors or draft_angle+draft_outward); otherwise fail closed with GAP_UNSUPPORTED_SUBMODE.",
        False,
    ),
    "UNDECLARED_VENDOR_FIELD": (
        "Remove non-standard root/node fields or move them under extensions.<cad> and declare the namespace in extensions_used[].",
        False,
    ),
    "UNKNOWN_NODE_TYPE": (
        "Use a registered Profile 1.4.0 node type or set schema_version='crosscad-ir/1.4' when using 1.4 nodes.",
        False,
    ),
    "UNSUPPORTED_SCHEMA_VERSION": (
        "Set top-level schema_version to 'crosscad-ir/1.4' (only legacy '0.8.0-draft' can be aliased via normalize).",
        False,
    ),
}

_LENGTH_KEYS = (
    "width",
    "depth",
    "height",
    "diameter",
    "major_diameter",
    "minor_diameter",
    "pitch",
    "radius",
    "start_radius",
    "end_radius",
    "distance",
    "distance2",
    "thickness",
    "length",
    "spacing",
    "bend_radius",
)

_SHEET_METAL_TYPES = frozenset({"sheet_metal", "sketched_bend", "edge_flange"})


def _is_num(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool)


def _fix_for_issue(issue: dict[str, Any], can_norm: bool) -> tuple[str, bool]:
    code = str(issue.get("code") or "")
    msg = str(issue.get("message") or "")
    path = str(issue.get("path") or "")

    if code in _EXACT_CODE_FIXES:
        fix_text, norm_hint = _EXACT_CODE_FIXES[code]
        return fix_text, bool(norm_hint and can_norm)

    if code == "CROSSCAD_PROFILE_INVALID":
        ml = msg.lower()
        if "end_condition" in path or "end_condition" in ml:
            return "Rename legacy extrude.end_condition to canonical extrude.end.", can_norm
        if "flip_side" in ml or "'flip'" in ml or path.endswith(".flip") or path.endswith(".flip_side"):
            return "Replace surface_cut flip/flip_side with canonical side ('positive' | 'negative').", can_norm
        if "radii" in ml or path.endswith(".radii"):
            return "Remove var_fillet.radii; use control_points (>=2) XOR start_radius+end_radius.", False
        if "rib" in ml and ("mode" in ml or "flip_material" in ml or "direction" in ml):
            return "Use explicit rib.direction with in-plane unit material_direction/thickness_direction; remove mode/flip_material.", can_norm
        if "surface_offset" in ml and "closed" in ml:
            return "Set surface_offset.closed to false (or omit) for open offset surface sheet.", False
        if "surface_offset" in ml and "reverse" in ml:
            if "conflicting" in ml:
                return "Resolve conflicting surface_offset.reversed vs legacy reverse and keep only canonical boolean 'reversed'.", False
            return "Rename legacy surface_offset.reverse to canonical boolean 'reversed'.", can_norm
        if code == "GAP_EXT_PRECONDITION_FAILED" and "continuity" in ml:
            return "Cross-CAD G1/G2 continuity is not yet calibrated; remove uncalibrated continuity request or fail closed with explicit GAP (never silently downgrade G2 to G1).", False
        if "surface_revolve" in ml and "axis" in ml:
            return "Provide non-degenerate 2D surface_revolve.axis {x1, y1, x2, y2} in sketch coordinates.", False
        if "hole.thread" in ml:
            return "Ensure major_diameter > hole.diameter, pitch > 0, and blind depth <= hole.depth XOR through_thread=true (with hole.through=true).", False
        if "hole.points" in ml:
            return "Use points[] XOR point; deduplicate points (>1e-6 m) and keep them coplanar orthogonal to hole.axis (<=1e-5 m).", False
        if "cosmetic_thread" in ml and "start_face" in ml:
            return "Provide planar start_face (kind='plane') for blind cosmetic_thread, or use through=true without depth.", False
        if "ref.attach" in path or "curve_normal" in ml or "point_on_curve" in ml:
            return "Keep sketch.ref.attach exclusive from datum/face/plane, omit normal_offset for curve_normal, and match frame.origin (<=1e-5 m) & normal (<=1e-4) to curve evaluation.", False
        return "Inspect message and path against references/node_catalog_1_4.md and fix the reported constraint.", False

    if code == "GAP_EXT_PRECONDITION_FAILED" and "continuity" in msg.lower():
        return "Cross-CAD G1/G2 continuity is not yet calibrated; remove uncalibrated continuity request or fail closed with explicit GAP (never silently downgrade G2 to G1).", False

    return "Inspect message and references/error_self_heal_playbook.md to fix this issue.", False


def _collect_advisories(graph: Any) -> list[dict[str, Any]]:
    advisories: list[dict[str, Any]] = []
    if not isinstance(graph, dict):
        return advisories
    nodes = graph.get("nodes")
    if not isinstance(nodes, list):
        return advisories

    by_id: dict[str, dict[str, Any]] = {
        str(n["id"]): n for n in nodes if isinstance(n, dict) and isinstance(n.get("id"), str)
    }

    for idx, node in enumerate(nodes):
        if not isinstance(node, dict):
            continue
        nid = str(node.get("id") or "")
        ntype = str(node.get("type") or "")
        npath = f"$.nodes[{idx}]"

        # 1. Suspicious mm-scale numeric values (> 10.0 meters)
        for key in _LENGTH_KEYS:
            val = node.get(key)
            if _is_num(val) and float(val) > 10.0:
                advisories.append(
                    {
                        "code": "ADVISORY_SUSPICIOUS_MM_SCALE",
                        "path": f"{npath}.{key}",
                        "node_id": nid,
                        "message": f"Value {val} looks like millimeters instead of SI meters (> 10.0 m). Divide by 1000 if intended as mm.",
                    }
                )
        if ntype == "sketch" and isinstance(node.get("profile"), list):
            for pidx, prim in enumerate(node["profile"]):
                if not isinstance(prim, dict):
                    continue
                for pkey in ("width", "height", "diameter", "radius"):
                    pval = prim.get(pkey)
                    if _is_num(pval) and float(pval) > 10.0:
                        advisories.append(
                            {
                                "code": "ADVISORY_SUSPICIOUS_MM_SCALE",
                                "path": f"{npath}.profile[{pidx}].{pkey}",
                                "node_id": nid,
                                "message": f"Sketch primitive value {pval} looks like millimeters instead of SI meters (> 10.0 m).",
                            }
                        )
        if ntype == "sketch" and isinstance(node.get("dimensions"), list):
            for didx, dim in enumerate(node["dimensions"]):
                if not isinstance(dim, dict):
                    continue
                if dim.get("type") != "angle" and dim.get("unit", "m") == "m":
                    dval = dim.get("value")
                    if _is_num(dval) and float(dval) > 10.0:
                        advisories.append(
                            {
                                "code": "ADVISORY_SUSPICIOUS_MM_SCALE",
                                "path": f"{npath}.dimensions[{didx}].value",
                                "node_id": nid,
                                "message": f"Linear sketch dimension {dval} looks like millimeters instead of SI meters (> 10.0 m).",
                            }
                        )

        # 2. combine tool_bodies referencing extrude without merge_result=false
        if ntype == "combine" and isinstance(node.get("tool_bodies"), list):
            for tidx, tid in enumerate(node["tool_bodies"]):
                tool_node = by_id.get(str(tid))
                if isinstance(tool_node, dict) and tool_node.get("type") == "extrude":
                    if tool_node.get("merge_result") is not False:
                        advisories.append(
                            {
                                "code": "ADVISORY_COMBINE_TOOL_MERGE_RESULT",
                                "path": f"{npath}.tool_bodies[{tidx}]",
                                "node_id": nid,
                                "message": f"Combine tool body '{tid}' is an extrude without merge_result=false; it may merge prematurely.",
                            }
                        )

        # 3. box omitting ref / ref.datum
        if ntype == "box":
            ref = node.get("ref")
            if not isinstance(ref, dict) or not ref.get("datum"):
                advisories.append(
                    {
                        "code": "ADVISORY_BOX_OMITTED_REF",
                        "path": f"{npath}.ref",
                        "node_id": nid,
                        "message": "box omits ref.datum (defaults to 'front' / +Z); declare ref explicitly for clarity across kernels.",
                    }
                )

        # 4. sheet metal cross-CAD GAP warning
        if ntype in _SHEET_METAL_TYPES:
            advisories.append(
                {
                    "code": "ADVISORY_SHEET_METAL_CROSS_CAD_GAP",
                    "path": f"{npath}.type",
                    "node_id": nid,
                    "message": f"'{ntype}' works on SolidWorks/Creo but emits explicit GAP_NO_SHEET_METAL_GEOMETRY on CATIA and FreeCAD.",
                }
            )

        # 5. sweep / surface_sweep arc path missing driving_radius=true
        if ntype in ("sweep", "surface_sweep"):
            pref = node.get("path")
            pnode = by_id.get(str(pref)) if isinstance(pref, str) else None
            if isinstance(pnode, dict) and pnode.get("type") == "sketch" and isinstance(pnode.get("profile"), list):
                for pidx, prim in enumerate(pnode["profile"]):
                    if (
                        isinstance(prim, dict)
                        and prim.get("kind") in ("arc", "arc_3point")
                        and prim.get("driving_radius") is not True
                    ):
                        advisories.append(
                            {
                                "code": "ADVISORY_SWEEP_ARC_DRIVING_RADIUS",
                                "path": f"{npath}.path({pref}.profile[{pidx}])",
                                "node_id": nid,
                                "message": f"Sweep path arc in '{pref}' lacks driving_radius=true; add it in Profile 1.4 for unambiguous L4 radius edits.",
                            }
                        )

        # 6. thicken omitting explicit side (Creo defaults to both=2T vs SW/CATIA/FC side1=T)
        if ntype == "thicken" and not node.get("side"):
            advisories.append(
                {
                    "code": "ADVISORY_THICKEN_SIDE_OMITTED",
                    "path": f"{npath}.side",
                    "node_id": nid,
                    "message": "thicken omits explicit 'side'; adapter defaults diverge (Creo='both'=2T vs SW/CATIA/FreeCAD='side1'=T). Always set 'side' explicitly.",
                }
            )

    return advisories


def analyze_graph(graph: Any, *, profile: str = "1.4") -> dict[str, Any]:
    """Validate ``graph`` strictly (no implicit rewrite) and produce a structured repair plan."""
    rep = cx.validate(graph, profile=profile)
    suggested_normalizations: list[dict[str, Any]] = []
    try:
        _, applied = cx.normalize(graph, target_profile=profile)
        suggested_normalizations = applied
    except Exception:
        suggested_normalizations = []

    can_auto_normalize = len(suggested_normalizations) > 0
    repair_plan: list[dict[str, Any]] = []
    for severity, bucket in (("error", rep.errors), ("gap", rep.gaps)):
        for issue in bucket:
            exact_fix, can_norm = _fix_for_issue(issue, can_auto_normalize)
            repair_plan.append(
                {
                    "severity": severity,
                    "code": issue.get("code"),
                    "path": issue.get("path"),
                    "node_id": issue.get("node_id"),
                    "message": issue.get("message"),
                    "exact_fix": exact_fix,
                    "can_normalize": can_norm,
                }
            )

    advisories = _collect_advisories(graph)
    return {
        "ok": rep.ok,
        "schema_version": rep.schema_version,
        "profile_version": rep.profile_version,
        "error_count": len(rep.errors),
        "gap_count": len(rep.gaps),
        "warning_count": len(rep.warnings),
        "advisory_count": len(advisories),
        "repair_plan": repair_plan,
        "advisories": advisories,
        "can_auto_normalize": can_auto_normalize,
        "suggested_normalizations": suggested_normalizations,
    }


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def check_path(target: Path, *, profile: str = "1.4", batch: bool = False) -> dict[str, Any]:
    """Analyze a single IR file, a ``crosscad-package/1`` dir, or a batch dir of ``*.ir.json``."""
    if target.is_file():
        res = analyze_graph(_load_json(target), profile=profile)
        res["file"] = str(target)
        return res

    if not target.is_dir():
        raise FileNotFoundError(f"path not found: {target}")

    if batch:
        files = sorted(target.rglob("*.ir.json"))
    else:
        files = sorted(target.glob("parts/*.ir.json")) + sorted(target.glob("assemblies/*.ir.json"))

    if not files:
        raise FileNotFoundError(f"no .ir.json files found under: {target}")

    file_reports: dict[str, dict[str, Any]] = {}
    all_ok = True
    total_advisories = 0
    for f in files:
        rel = f.relative_to(target).as_posix()
        rep = analyze_graph(_load_json(f), profile=profile)
        file_reports[rel] = rep
        if not rep["ok"]:
            all_ok = False
        total_advisories += int(rep["advisory_count"])

    out: dict[str, Any] = {
        "ok": all_ok,
        "mode": "batch" if batch else "package",
        "path": str(target),
        "file_count": len(files),
        "advisory_count": total_advisories,
        "files": file_reports,
    }
    if not batch and (target / "manifest.json").is_file():
        pkg_rep = cx.verify_package(target, profile=profile)
        out["package_verify"] = pkg_rep.to_dict()
        if not pkg_rep.ok:
            out["ok"] = False
    return out


def _print_text(report: dict[str, Any]) -> None:
    if "files" in report:
        print(
            f"{'OK' if report['ok'] else 'FAILED'} | mode={report['mode']} | "
            f"files={report['file_count']} | advisories={report['advisory_count']}"
        )
        for rel, rep in report["files"].items():
            st = "VALID" if rep["ok"] else "INVALID"
            print(
                f"  [{st}] {rel} (errors={rep['error_count']}, gaps={rep['gap_count']}, "
                f"advisories={rep['advisory_count']})"
            )
            for item in rep["repair_plan"]:
                print(f"    {item['severity'].upper()} [{item['code']}] {item['path']}: {item['exact_fix']}")
            for adv in rep["advisories"]:
                print(f"    ADVISORY [{adv['code']}] {adv['path']}: {adv['message']}")
        return

    st = "VALID" if report["ok"] else "INVALID"
    print(
        f"{st} | schema={report['schema_version']} | profile={report['profile_version']} | "
        f"errors={report['error_count']} | gaps={report['gap_count']} | "
        f"advisories={report['advisory_count']} | can_auto_normalize={report['can_auto_normalize']}"
    )
    for item in report["repair_plan"]:
        print(f"  {item['severity'].upper()} [{item['code']}] {item['path']}: {item['message']}")
        print(f"    FIX (normalize={item['can_normalize']}): {item['exact_fix']}")
    for adv in report["advisories"]:
        print(f"  ADVISORY [{adv['code']}] {adv['path']}: {adv['message']}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Offline CrossCAD-IR 1.4 self-healing checker")
    ap.add_argument("path", help="IR JSON file, crosscad-package/1 dir, or directory with --batch")
    ap.add_argument("--profile", default="1.4", help="Target Profile version (default: 1.4)")
    ap.add_argument("--batch", action="store_true", help="Recursively check all *.ir.json files")
    ap.add_argument("--json", action="store_true", help="Print structured JSON output")
    ap.add_argument("--strict-advisories", action="store_true", help="Exit non-zero if advisories > 0")
    ap.add_argument(
        "--apply-safe-normalize",
        default=None,
        metavar="OUT_FILE",
        help="Single-file mode only: explicitly normalize to OUT_FILE and re-analyze the result",
    )
    args = ap.parse_args(argv)

    target = Path(args.path)
    if args.apply_safe_normalize:
        if not target.is_file():
            print("ERROR: --apply-safe-normalize only supports a single input file.", file=sys.stderr)
            return 2
        graph = _load_json(target)
        norm_graph, applied = cx.normalize(graph, target_profile=args.profile)
        out_path = Path(args.apply_safe_normalize)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps(norm_graph, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        post = analyze_graph(norm_graph, profile=args.profile)
        payload = {
            "written": str(out_path),
            "applied_normalizations": applied,
            "report": post,
            "ok": post["ok"],
            "advisory_count": post["advisory_count"],
        }
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"NORMALIZED -> {out_path} (rules={len(applied)})")
            _print_text(post)
        ok = bool(post["ok"]) and (not args.strict_advisories or post["advisory_count"] == 0)
        return 0 if ok else 1

    try:
        report = check_path(target, profile=args.profile, batch=args.batch)
    except FileNotFoundError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        _print_text(report)

    ok = bool(report["ok"]) and (not args.strict_advisories or int(report["advisory_count"]) == 0)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
