#!/usr/bin/env python3
"""Clean-Room MIT FreeCAD / OpenCASCADE (OCCT) reference adapter for CrossCAD-IR.

Supports two strictly separated execution modes:

1. Offline black-box conformance protocol (`--level L1|L2 --in <ir> --out <json>`):
   Never imports FreeCAD or OpenCASCADE (`native_called: false`). Validates
   CrossCAD-IR graphs and compiles deterministic lowered plans with explicit
   fail-closed `GAP_*` diagnostics for unsupported features.

2. Headless FreeCAD / OpenCASCADE 3D kernel verification (`--mode execute` /
   `--mode verify-suite`): Dynamically imports `FreeCAD` and `Part`, builds
   real B-Rep solids/surfaces/assemblies in millimeters, performs true disk
   round-trip `.brep` save+reload (`final_reload`), extracts 6 SI physical
   metrics, and verifies against `baseline.json` using `crosscad_ir.baseline`.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import tempfile
from pathlib import Path
from typing import Any

try:
    import crosscad_ir as cx
    from crosscad_ir.units import vec_cross, vec_dot, vec_norm
except ModuleNotFoundError:  # Allow running directly from repo checkout
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    import crosscad_ir as cx
    from crosscad_ir.units import vec_cross, vec_dot, vec_norm

ADAPTER_NAME = "FreeCADOCCTReference"
ADAPTER_VERSION = "0.1.0"
ADAPTER_LABEL = f"{ADAPTER_NAME} {ADAPTER_VERSION}"
REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SUITE_MANIFEST = Path(__file__).resolve().parent / "suite_manifest.json"
DEFAULT_DENSITY_KG_M3 = 1000.0

SUPPORTED_PART_NODES = frozenset(
    {
        "box",
        "sketch",
        "extrude",
        "revolve",
        "sweep",
        "hole",
        "cosmetic_thread",
        "fillet",
        "chamfer",
        "circular_pattern",
        "surface_planar",
        "surface_extrude",
        "surface_revolve",
        "surface_sweep",
        "surface_offset",
        "surface_cut",
        "thicken",
        "combine",
    }
)
SUPPORTED_ASSEMBLY_NODES = frozenset({"component", "mate"})
SHEET_METAL_NODES = frozenset({"sheet_metal", "edge_flange", "sketched_bend", "hem"})
SUPPORTED_2D_PRIMITIVES = frozenset(
    {"rectangle", "circle", "line", "arc", "arc_3point", "ellipse", "slot", "spline", "point"}
)

CANONICAL_DATUMS: dict[str, tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]] = {
    "front": ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
    "top": ((1.0, 0.0, 0.0), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0)),
    "right": ((0.0, 0.0, -1.0), (0.0, 1.0, 0.0), (1.0, 0.0, 0.0)),
}

_AXIS_FROM_DATUM_PAIR: dict[frozenset[str], tuple[float, float, float]] = {
    frozenset({"top", "right"}): (0.0, 0.0, 1.0),
    frozenset({"front", "right"}): (0.0, 1.0, 0.0),
    frozenset({"front", "top"}): (1.0, 0.0, 0.0),
}


def _norm_vec(v: list[float] | tuple[float, float, float]) -> tuple[float, float, float]:
    n = vec_norm(v)
    if n <= 1e-12:
        raise ValueError(f"Zero-length vector: {v!r}")
    return (float(v[0]) / n, float(v[1]) / n, float(v[2]) / n)


def _get_sketch_frame(node: dict[str, Any]) -> dict[str, list[float]]:
    ref = node.get("ref") if isinstance(node.get("ref"), dict) else {}
    frame = node.get("frame") if isinstance(node.get("frame"), dict) else ref.get("frame")
    if isinstance(frame, dict):
        return {
            "origin": [float(c) for c in frame["origin"]],
            "xdir": list(_norm_vec([float(c) for c in frame["xdir"]])),
            "ydir": list(_norm_vec([float(c) for c in frame["ydir"]])),
        }
    datum = str(ref.get("datum") or "front").lower()
    xdir, ydir, n_d = CANONICAL_DATUMS.get(datum, CANONICAL_DATUMS["front"])
    offset = float(ref.get("offset") or 0.0)
    return {
        "origin": [offset * n_d[0], offset * n_d[1], offset * n_d[2]],
        "xdir": list(xdir),
        "ydir": list(ydir),
    }


def _resolve_extrude_direction(
    graph: dict[str, Any],
    sketch_node: dict[str, Any],
    extrude_node: dict[str, Any],
) -> tuple[tuple[float, float, float], list[str]]:
    """Compute exact world extrude direction per BR-03 and sketch_frame/canonical_datum rules."""
    frame = _get_sketch_frame(sketch_node)
    n_f = _norm_vec(vec_cross(frame["xdir"], frame["ydir"]))
    basis = str(graph.get("extrude_direction_basis") or "canonical_datum").strip().lower()
    ref = sketch_node.get("ref") if isinstance(sketch_node.get("ref"), dict) else {}
    datum = str(ref.get("datum") or "").strip().lower()
    reversed_flag = bool(extrude_node.get("reversed", False))
    warnings: list[str] = []

    base_dir = n_f
    if basis == "canonical_datum" and datum in CANONICAL_DATUMS:
        n_d = CANONICAL_DATUMS[datum][2]
        offset = float(ref.get("offset") or 0.0)
        dot_nd = vec_dot(n_f, n_d)
        if offset * dot_nd > 1e-12:
            base_dir = n_f
            warnings.append("CROSSCAD_OFFSET_FACE_FLIPPED_FRAME_KEPT")
        else:
            base_dir = n_d
            if dot_nd < -1e-6 and reversed_flag:
                warnings.append("CROSSCAD_FLIPPED_FRAME_REVERSED_ALIGNED")

    world_dir = (-base_dir[0], -base_dir[1], -base_dir[2]) if reversed_flag else base_dir
    return world_dir, warnings


def _resolve_sub_path(rel_path: str, ir_dir: Path) -> Path | None:
    rel = Path(rel_path)
    if rel.is_absolute() or ".." in rel.parts:
        return None
    candidates = [ir_dir / rel]
    if ir_dir.name == "assemblies":
        candidates.append(ir_dir.parent / rel)
    for cand in candidates:
        if cand.is_file():
            return cand
    return None


def _compile_plan(graph: Any, *, base_dir: Path | None = None, _visited: set[Path] | None = None) -> dict[str, Any]:
    """Offline deterministic L2 planner (zero FreeCAD imports)."""
    rep = cx.validate(graph)
    codes = [str(e.get("code")) for e in rep.errors]
    gaps = list(rep.gaps)
    warnings = [str(w.get("code")) for w in rep.warnings]
    steps: list[dict[str, Any]] = []

    if len(rep.errors) > 0:
        return {
            "accepted": False,
            "compiled": False,
            "codes": codes,
            "gaps": gaps,
            "warnings": warnings,
            "steps": [],
        }

    nodes = graph.get("nodes") or []
    by_id: dict[str, dict[str, Any]] = {}
    is_assembly = str(graph.get("document_type") or "").lower() == "assembly" or any(
        isinstance(n, dict) and n.get("type") in SUPPORTED_ASSEMBLY_NODES for n in nodes
    )
    visited = set(_visited or ())

    for idx, node in enumerate(nodes):
        if not isinstance(node, dict):
            continue
        nid = str(node.get("id") or "")
        ntype = str(node.get("type") or "")
        npath = f"$.nodes[{idx}]"

        if is_assembly:
            if ntype not in SUPPORTED_ASSEMBLY_NODES:
                gaps.append(
                    {
                        "code": "GAP_UNSUPPORTED_NODE_V1",
                        "path": npath,
                        "node_id": nid,
                        "message": f"Unsupported assembly node type {ntype!r} in {ADAPTER_LABEL}.",
                    }
                )
                continue
            if ntype == "component":
                src = node.get("source") if isinstance(node.get("source"), dict) else {}
                rel = src.get("path")
                sub_info: dict[str, Any] = {"path": rel}
                if base_dir is not None and isinstance(rel, str):
                    sub_path = _resolve_sub_path(rel, base_dir)
                    if sub_path is not None:
                        sub_resolved = sub_path.resolve()
                        if sub_resolved not in visited:
                            visited.add(sub_resolved)
                            sub_graph = json.loads(sub_path.read_text(encoding="utf-8-sig"))
                            sub_plan = _compile_plan(sub_graph, base_dir=sub_path.parent, _visited=visited)
                            if not sub_plan["accepted"]:
                                codes.extend(sub_plan["codes"])
                            for sg in sub_plan["gaps"]:
                                gaps.append(sg)
                            warnings.extend(sub_plan["warnings"])
                            sub_info["sub_compiled"] = sub_plan["compiled"]
                            sub_info["sub_steps"] = len(sub_plan["steps"])
                steps.append(
                    {
                        "id": nid,
                        "op": "occt_place_component",
                        "rotation_order": node.get("rotation_order", "row_major"),
                        "transform": node.get("transform"),
                        "source": sub_info,
                    }
                )
            else:
                steps.append(
                    {
                        "id": nid,
                        "op": "audit_mate_metadata",
                        "mate_type": node.get("mate_type"),
                    }
                )
            by_id[nid] = node
            continue

        if ntype in SHEET_METAL_NODES:
            gaps.append(
                {
                    "code": "GAP_NO_SHEET_METAL_GEOMETRY",
                    "path": npath,
                    "node_id": nid,
                    "message": f"Sheet-metal node {ntype!r} is outside FreeCADOCCTReference {ADAPTER_VERSION}.",
                }
            )
            continue

        if ntype not in SUPPORTED_PART_NODES:
            gaps.append(
                {
                    "code": "GAP_UNSUPPORTED_NODE_V1",
                    "path": npath,
                    "node_id": nid,
                    "message": f"Node type {ntype!r} is not implemented in FreeCADOCCTReference {ADAPTER_VERSION}.",
                }
            )
            continue

        if ntype == "surface_revolve" and not isinstance(node.get("axis"), dict):
            gaps.append(
                {
                    "code": "GAP_EXT_PRECONDITION_FAILED",
                    "path": f"{npath}.axis",
                    "node_id": nid,
                    "message": "surface_revolve requires an explicit 2D axis {x1,y1,x2,y2} in FreeCADOCCTReference.",
                }
            )
            continue

        if ntype == "sketch":
            bad_prims = [
                p.get("kind")
                for p in (node.get("profile") or [])
                if isinstance(p, dict) and p.get("kind") not in SUPPORTED_2D_PRIMITIVES
            ]
            if bad_prims:
                gaps.append(
                    {
                        "code": "GAP_UNSUPPORTED_NODE_V1",
                        "path": f"{npath}.profile",
                        "node_id": nid,
                        "message": f"Unsupported 2D sketch primitive(s): {bad_prims}.",
                    }
                )
                continue
            steps.append({"id": nid, "op": "occt_sketch", "frame": _get_sketch_frame(node)})
        elif ntype == "extrude":
            sk_node = by_id.get(str(node.get("sketch") or ""))
            if sk_node is None:
                gaps.append(
                    {
                        "code": "GAP_EXT_PRECONDITION_FAILED",
                        "path": f"{npath}.sketch",
                        "node_id": nid,
                        "message": "extrude references an unavailable sketch node.",
                    }
                )
                continue
            world_dir, dir_warns = _resolve_extrude_direction(graph, sk_node, node)
            warnings.extend(dir_warns)
            end = node.get("end") or node.get("end_condition") or "blind"
            steps.append(
                {
                    "id": nid,
                    "op": "occt_extrude",
                    "operation": node.get("operation", "boss"),
                    "end": end,
                    "world_dir": list(world_dir),
                    "depth_m": node.get("depth"),
                    "merge_result": node.get("merge_result", True),
                }
            )
        else:
            steps.append({"id": nid, "op": f"occt_{ntype}"})

        by_id[nid] = node

    compiled = (len(codes) == 0) and (len(gaps) == 0)
    return {
        "accepted": len(codes) == 0,
        "compiled": compiled,
        "codes": codes,
        "gaps": gaps,
        "warnings": list(dict.fromkeys(warnings)),
        "steps": steps if compiled else [],
    }


def evaluate_offline(graph: Any, *, level: str, base_dir: Path | None = None) -> dict[str, Any]:
    """Run offline L1/L2 black-box conformance check (`native_called: false`)."""
    lv = level.upper()
    if lv not in ("L1", "L2"):
        raise ValueError(f"Unsupported conformance level: {level!r}")

    if lv == "L1":
        rep = cx.validate(graph)
        return {
            "adapter": ADAPTER_LABEL,
            "crosscad_ir": cx.__version__,
            "level": "L1",
            "accepted": len(rep.errors) == 0,
            "compiled": False,
            "codes": [str(e.get("code")) for e in rep.errors],
            "gaps": list(rep.gaps),
            "warnings": [str(w.get("code")) for w in rep.warnings],
            "native_called": False,
        }

    plan = _compile_plan(graph, base_dir=base_dir)
    return {
        "adapter": ADAPTER_LABEL,
        "crosscad_ir": cx.__version__,
        "level": "L2",
        "accepted": plan["accepted"],
        "compiled": plan["compiled"],
        "codes": plan["codes"],
        "gaps": plan["gaps"],
        "warnings": plan["warnings"],
        "steps_count": len(plan["steps"]),
        "native_called": False,
    }


# ---------------------------------------------------------------------------
# Headless FreeCAD / OpenCASCADE (OCCT) 3D execution (dynamically imported)
# ---------------------------------------------------------------------------


def _import_freecad() -> tuple[Any, Any]:
    try:
        import FreeCAD  # type: ignore[import-not-found]
        import Part  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError(
            "FreeCAD / OpenCASCADE Python bindings are not available in this interpreter. "
            "Install via conda-forge (`micromamba create -n freecad-env python=3.11 freecad -c conda-forge`) "
            "or run inside `.github/workflows/freecad-kernel-gate.yml`."
        ) from exc
    return FreeCAD, Part


def _pt_mm(FreeCAD: Any, frame: dict[str, list[float]], u_m: float, v_m: float) -> Any:
    ox, oy, oz = frame["origin"]
    xx, xy, xz = frame["xdir"]
    yx, yy, yz = frame["ydir"]
    return FreeCAD.Vector(
        (ox + u_m * xx + v_m * yx) * 1000.0,
        (oy + u_m * xy + v_m * yy) * 1000.0,
        (oz + u_m * xz + v_m * yz) * 1000.0,
    )


def _dir_vec(FreeCAD: Any, v: list[float] | tuple[float, float, float]) -> Any:
    u = _norm_vec(v)
    return FreeCAD.Vector(u[0], u[1], u[2])


def _slot_wire(FreeCAD: Any, Part: Any, frame: dict[str, list[float]], prim: dict[str, Any]) -> Any:
    x1, y1 = float(prim["x1"]), float(prim["y1"])
    x2, y2 = float(prim["x2"]), float(prim["y2"])
    r = float(prim["width"]) * 0.5
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy)
    if length <= 1e-12:
        raise ValueError("Degenerate slot primitive with zero length.")
    ux, uy = dx / length, dy / length
    nx, ny = -uy, ux

    p1a = _pt_mm(FreeCAD, frame, x1 + r * nx, y1 + r * ny)
    p2a = _pt_mm(FreeCAD, frame, x2 + r * nx, y2 + r * ny)
    p2m = _pt_mm(FreeCAD, frame, x2 + r * ux, y2 + r * uy)
    p2b = _pt_mm(FreeCAD, frame, x2 - r * nx, y2 - r * ny)
    p1b = _pt_mm(FreeCAD, frame, x1 - r * nx, y1 - r * ny)
    p1m = _pt_mm(FreeCAD, frame, x1 - r * ux, y1 - r * uy)

    edges = [
        Part.LineSegment(p1a, p2a).toShape(),
        Part.Arc(p2a, p2m, p2b).toShape(),
        Part.LineSegment(p2b, p1b).toShape(),
        Part.Arc(p1b, p1m, p1a).toShape(),
    ]
    return Part.Wire(edges)


def _spline_wire(FreeCAD: Any, Part: Any, frame: dict[str, list[float]], prim: dict[str, Any]) -> Any:
    closed = bool(prim.get("closed", False))
    ctrl = prim.get("control_points")
    knots = prim.get("knots")
    degree = prim.get("degree")
    if isinstance(ctrl, list) and isinstance(knots, list) and isinstance(degree, int):
        poles = [_pt_mm(FreeCAD, frame, float(p[0]), float(p[1])) for p in ctrl]
        uniq_knots: list[float] = []
        mults: list[int] = []
        for kv in knots:
            kf = float(kv)
            if uniq_knots and abs(kf - uniq_knots[-1]) <= 1e-12:
                mults[-1] += 1
            else:
                uniq_knots.append(kf)
                mults.append(1)
        bs = Part.BSplineCurve()
        bs.buildFromPolesMultsKnots(poles, mults, uniq_knots, closed, int(degree))
        return Part.Wire([bs.toShape()])

    flat = prim.get("points") or []
    pts = [_pt_mm(FreeCAD, frame, float(flat[i]), float(flat[i + 1])) for i in range(0, len(flat), 2)]
    if closed and len(pts) >= 2 and (pts[0] - pts[-1]).Length <= 1e-6:
        pts = pts[:-1]
    bs = Part.BSplineCurve()
    bs.interpolate(Points=pts, PeriodicFlag=closed, Tolerance=1e-6)
    return Part.Wire([bs.toShape()])


def _build_sketch_wires(FreeCAD: Any, Part: Any, sketch_node: dict[str, Any]) -> tuple[list[Any], dict[str, list[float]]]:
    frame = _get_sketch_frame(sketch_node)
    n_f = _dir_vec(FreeCAD, vec_cross(frame["xdir"], frame["ydir"]))
    wires: list[Any] = []
    loose_edges: list[Any] = []

    for prim in sketch_node.get("profile") or []:
        if not isinstance(prim, dict) or prim.get("construction"):
            continue
        kind = str(prim.get("kind") or "")
        if kind == "point":
            continue
        if kind == "rectangle":
            cx, cy = float(prim.get("cx") or 0.0), float(prim.get("cy") or 0.0)
            hw, hh = float(prim["width"]) * 0.5, float(prim["height"]) * 0.5
            pts = [
                _pt_mm(FreeCAD, frame, cx - hw, cy - hh),
                _pt_mm(FreeCAD, frame, cx + hw, cy - hh),
                _pt_mm(FreeCAD, frame, cx + hw, cy + hh),
                _pt_mm(FreeCAD, frame, cx - hw, cy + hh),
            ]
            wires.append(Part.makePolygon(pts + [pts[0]]))
        elif kind == "circle":
            cx, cy = float(prim.get("cx") or 0.0), float(prim.get("cy") or 0.0)
            r_m = float(prim["diameter"]) * 0.5 if prim.get("diameter") is not None else float(prim["radius"])
            c_edge = Part.Circle(_pt_mm(FreeCAD, frame, cx, cy), n_f, r_m * 1000.0).toShape()
            wires.append(Part.Wire([c_edge]))
        elif kind == "ellipse":
            cx, cy = float(prim["cx"]), float(prim["cy"])
            x1, y1 = float(prim["x1"]), float(prim["y1"])
            x2, y2 = float(prim["x2"]), float(prim["y2"])
            r1 = math.hypot(x1 - cx, y1 - cy)
            r2 = math.hypot(x2 - cx, y2 - cy)
            center = _pt_mm(FreeCAD, frame, cx, cy)
            p1 = _pt_mm(FreeCAD, frame, x1, y1)
            p2 = _pt_mm(FreeCAD, frame, x2, y2)
            if r1 >= r2:
                ell = Part.Ellipse(p1, p2, center)
            else:
                ell = Part.Ellipse(p2, p1, center)
            wires.append(Part.Wire([ell.toShape()]))
        elif kind == "slot":
            wires.append(_slot_wire(FreeCAD, Part, frame, prim))
        elif kind == "spline":
            wires.append(_spline_wire(FreeCAD, Part, frame, prim))
        elif kind == "line":
            p1 = _pt_mm(FreeCAD, frame, float(prim["x1"]), float(prim["y1"]))
            p2 = _pt_mm(FreeCAD, frame, float(prim["x2"]), float(prim["y2"]))
            if (p2 - p1).Length > 1e-6:
                loose_edges.append(Part.LineSegment(p1, p2).toShape())
        elif kind == "arc_3point":
            p1 = _pt_mm(FreeCAD, frame, float(prim["x1"]), float(prim["y1"]))
            pm = _pt_mm(FreeCAD, frame, float(prim["xm"]), float(prim["ym"]))
            p2 = _pt_mm(FreeCAD, frame, float(prim["x2"]), float(prim["y2"]))
            loose_edges.append(Part.Arc(p1, pm, p2).toShape())
        elif kind == "arc":
            cx, cy = float(prim["cx"]), float(prim["cy"])
            x1, y1 = float(prim["x1"]), float(prim["y1"])
            x2, y2 = float(prim["x2"]), float(prim["y2"])
            direction = int(prim["dir"])
            th1 = math.atan2(y1 - cy, x1 - cx)
            th2 = math.atan2(y2 - cy, x2 - cx)
            if direction > 0:
                dth = (th2 - th1) % (2.0 * math.pi)
            else:
                dth = -((th1 - th2) % (2.0 * math.pi))
            r = math.hypot(x1 - cx, y1 - cy)
            thm = th1 + 0.5 * dth
            p1 = _pt_mm(FreeCAD, frame, x1, y1)
            pm = _pt_mm(FreeCAD, frame, cx + r * math.cos(thm), cy + r * math.sin(thm))
            p2 = _pt_mm(FreeCAD, frame, x2, y2)
            loose_edges.append(Part.Arc(p1, pm, p2).toShape())
        else:
            raise ValueError(f"Unsupported sketch primitive kind: {kind!r}")

    if loose_edges:
        for group in Part.sortEdges(loose_edges):
            wires.append(Part.Wire(group))

    return wires, frame


def _make_sketch_face(Part: Any, wires: list[Any]) -> Any:
    if not wires:
        raise ValueError("Sketch contains no drawable profile wires.")
    if len(wires) == 1:
        return Part.Face(wires[0])
    return Part.makeFace(wires, "Part::FaceMakerBullseye")


def _clean_solid(shape: Any) -> Any:
    if hasattr(shape, "removeSplitter"):
        try:
            shape = shape.removeSplitter()
        except Exception:  # noqa: BLE001
            pass
    return shape


def _match_edges(FreeCAD: Any, Part: Any, body: Any, anchors: list[dict[str, Any]]) -> list[Any]:
    matched: list[Any] = []
    for anc in anchors:
        near = anc["near"]
        near_pt = FreeCAD.Vector(float(near[0]) * 1000.0, float(near[1]) * 1000.0, float(near[2]) * 1000.0)
        near_vtx = Part.Vertex(near_pt)
        want_kind = str(anc.get("kind") or "").lower()
        want_radius_mm = float(anc["radius"]) * 1000.0 if anc.get("radius") is not None else None
        want_len_mm = float(anc["length"]) * 1000.0 if anc.get("length") is not None else None

        scored: list[tuple[float, float, Any]] = []
        for edge in body.Edges:
            dist = float(edge.distToShape(near_vtx)[0])
            ctype = type(edge.Curve).__name__.lower()
            is_circle = "circle" in ctype or "arc" in ctype
            penalty = 0.0
            if want_kind == "line" and is_circle:
                penalty += 10.0
            elif want_kind in ("circle", "arc") and not is_circle:
                penalty += 10.0
            if want_radius_mm is not None and is_circle:
                penalty += abs(float(edge.Curve.Radius) - want_radius_mm) * 5.0
            if want_len_mm is not None:
                penalty += abs(float(edge.Length) - want_len_mm) * 0.5
            scored.append((dist, penalty, edge))

        if not scored:
            raise ValueError("Body has no edges to match anchor.")
        scored.sort(key=lambda x: (round(x[0], 3), x[1], x[0]))
        best_dist, _best_pen, best_edge = scored[0]
        if best_dist > 0.5:
            raise ValueError(f"Edge anchor near={near} failed to match within 0.5 mm (min_dist={best_dist:.4f} mm).")
        matched.append(best_edge)
    return matched


def _verify_thread_face_anchor(FreeCAD: Any, Part: Any, body: Any, face_anc: dict[str, Any]) -> None:
    near = face_anc["near"]
    near_pt = FreeCAD.Vector(float(near[0]) * 1000.0, float(near[1]) * 1000.0, float(near[2]) * 1000.0)
    near_vtx = Part.Vertex(near_pt)
    want_r_mm = float(face_anc["radius"]) * 1000.0 if face_anc.get("radius") is not None else None
    best_dist = math.inf
    for face in body.Faces:
        stype = type(face.Surface).__name__.lower()
        if "cylinder" not in stype:
            continue
        if want_r_mm is not None and abs(float(face.Surface.Radius) - want_r_mm) > 0.05:
            continue
        dist = float(face.distToShape(near_vtx)[0])
        best_dist = min(best_dist, dist)
    if best_dist > 0.5:
        raise ValueError(
            f"cosmetic_thread cylinder face anchor near={near} not found on body (min_dist={best_dist:.4f} mm)."
        )


def _matrix_from_transform13(FreeCAD: Any, tf: list[float], rotation_order: str) -> Any:
    r00, r01, r02, r10, r11, r12, r20, r21, r22, tx, ty, tz, scale = [float(x) for x in tf]
    if abs(scale - 1.0) > 1e-6:
        raise ValueError(f"Non-unit component scale {scale} is unsupported.")
    if str(rotation_order or "row_major").lower() == "column_major":
        r01, r10 = r10, r01
        r02, r20 = r20, r02
        r12, r21 = r21, r12
    mat = FreeCAD.Matrix(
        r00, r01, r02, tx * 1000.0,
        r10, r11, r12, ty * 1000.0,
        r20, r21, r22, tz * 1000.0,
        0.0, 0.0, 0.0, 1.0,
    )
    return mat


def _build_part_shape(FreeCAD: Any, Part: Any, graph: dict[str, Any]) -> tuple[Any, list[str], bool]:
    """Execute a validated Layer 1 part graph in FreeCAD/OCCT and return (shape, warnings, is_open_surface)."""
    nodes = graph["nodes"]
    by_id: dict[str, dict[str, Any]] = {}
    sketch_wires_map: dict[str, tuple[list[Any], dict[str, list[float]]]] = {}
    named_bodies: dict[str, Any] = {}
    named_surfaces: dict[str, Any] = {}
    feature_tools: dict[str, tuple[str, Any]] = {}
    main_body: Any = None
    last_surface: Any = None
    warnings: list[str] = []

    def _extent_mm() -> float:
        if main_body is not None and not main_body.isNull():
            return max(200.0, 3.0 * float(main_body.BoundBox.DiagonalLength))
        return 200.0

    for node in nodes:
        nid = str(node["id"])
        ntype = str(node["type"])

        if ntype == "sketch":
            wires, frame = _build_sketch_wires(FreeCAD, Part, node)
            sketch_wires_map[nid] = (wires, frame)

        elif ntype == "box":
            ref = node.get("ref") if isinstance(node.get("ref"), dict) else {}
            datum = str(ref.get("datum") or "front").lower()
            xdir, ydir, n_d = CANONICAL_DATUMS.get(datum, CANONICAL_DATUMS["front"])
            offset = float(ref.get("offset") or 0.0)
            frame = {
                "origin": [offset * n_d[0], offset * n_d[1], offset * n_d[2]],
                "xdir": list(xdir),
                "ydir": list(ydir),
            }
            hw = float(node["width"]) * 0.5
            hd = float(node["depth"]) * 0.5
            h_mm = float(node["height"]) * 1000.0
            pts = [
                _pt_mm(FreeCAD, frame, -hw, -hd),
                _pt_mm(FreeCAD, frame, hw, -hd),
                _pt_mm(FreeCAD, frame, hw, hd),
                _pt_mm(FreeCAD, frame, -hw, hd),
            ]
            face = Part.Face(Part.makePolygon(pts + [pts[0]]))
            tool = face.extrude(_dir_vec(FreeCAD, n_d) * h_mm)
            merge = bool(node.get("merge_result", True))
            if main_body is None or not merge:
                named_bodies[nid] = tool
                if main_body is None:
                    main_body = tool
            else:
                main_body = _clean_solid(main_body.fuse(tool))
                named_bodies[nid] = main_body
            feature_tools[nid] = ("boss", tool)

        elif ntype == "extrude":
            sk_id = str(node["sketch"])
            wires, _frame = sketch_wires_map[sk_id]
            face = _make_sketch_face(Part, wires)
            world_dir, dir_warns = _resolve_extrude_direction(graph, by_id[sk_id], node)
            warnings.extend(dir_warns)
            dvec = _dir_vec(FreeCAD, world_dir)
            end = str(node.get("end") or node.get("end_condition") or "blind").lower()
            op = str(node.get("operation") or "boss").lower()

            if end == "mid_plane":
                depth_mm = float(node["depth"]) * 1000.0
                shifted = face.copy()
                shifted.translate(dvec * (-0.5 * depth_mm))
                tool = shifted.extrude(dvec * depth_mm)
            elif end == "through_all_both":
                ext = _extent_mm()
                shifted = face.copy()
                shifted.translate(dvec * (-ext))
                tool = shifted.extrude(dvec * (2.0 * ext))
            elif end == "through_all":
                ext = _extent_mm()
                tool = face.extrude(dvec * ext)
            else:
                depth_mm = float(node["depth"]) * 1000.0
                tool = face.extrude(dvec * depth_mm)

            if op == "boss":
                merge = bool(node.get("merge_result", True))
                if not merge:
                    named_bodies[nid] = tool
                elif main_body is None:
                    main_body = _clean_solid(tool)
                    named_bodies[nid] = main_body
                else:
                    main_body = _clean_solid(main_body.fuse(tool))
                    named_bodies[nid] = main_body
                feature_tools[nid] = ("boss", tool)
            elif op == "cut":
                if main_body is None:
                    raise ValueError(f"extrude(cut) {nid!r} has no target solid body.")
                main_body = _clean_solid(main_body.cut(tool))
                named_bodies[nid] = main_body
                feature_tools[nid] = ("cut", tool)
            else:
                raise ValueError(f"Unsupported extrude operation: {op!r}")

        elif ntype == "revolve":
            sk_id = str(node["sketch"])
            wires, frame = sketch_wires_map[sk_id]
            face = _make_sketch_face(Part, wires)
            ax = node["axis"]
            p1 = _pt_mm(FreeCAD, frame, float(ax["x1"]), float(ax["y1"]))
            p2 = _pt_mm(FreeCAD, frame, float(ax["x2"]), float(ax["y2"]))
            axis_dir = p2 - p1
            axis_dir.normalize()
            angle_deg = math.degrees(float(node.get("angle", 2.0 * math.pi)))
            tool = face.revolve(p1, axis_dir, angle_deg)
            op = str(node.get("operation") or "boss").lower()
            if op == "boss":
                merge = bool(node.get("merge_result", True))
                if not merge:
                    named_bodies[nid] = tool
                elif main_body is None:
                    main_body = _clean_solid(tool)
                    named_bodies[nid] = main_body
                else:
                    main_body = _clean_solid(main_body.fuse(tool))
                    named_bodies[nid] = main_body
                feature_tools[nid] = ("boss", tool)
            else:
                if main_body is None:
                    raise ValueError(f"revolve(cut) {nid!r} has no target solid body.")
                main_body = _clean_solid(main_body.cut(tool))
                named_bodies[nid] = main_body
                feature_tools[nid] = ("cut", tool)

        elif ntype == "sweep":
            path_wire = sketch_wires_map[str(node["path"])][0][0]
            prof_wire = sketch_wires_map[str(node["sketch"])][0][0]
            tool = path_wire.makePipeShell([prof_wire], True, False, 0)
            op = str(node.get("operation") or "boss").lower()
            if op == "boss":
                main_body = _clean_solid(tool) if main_body is None else _clean_solid(main_body.fuse(tool))
                named_bodies[nid] = main_body
                feature_tools[nid] = ("boss", tool)
            else:
                main_body = _clean_solid(main_body.cut(tool))
                named_bodies[nid] = main_body
                feature_tools[nid] = ("cut", tool)

        elif ntype == "hole":
            if main_body is None:
                raise ValueError(f"hole {nid!r} has no target solid body.")
            if "points" in node:
                centers_m = [[float(c) for c in p] for p in node["points"]]
                axis_u = _norm_vec([float(c) for c in node["axis"]])
            elif "point" in node:
                centers_m = [[float(c) for c in node["point"]]]
                axis_u = _norm_vec([float(c) for c in node["axis"]])
            else:
                on = node["on"]
                datum = str(on.get("datum") or "front").lower()
                xdir, ydir, n_d = CANONICAL_DATUMS[datum]
                offset = float(on.get("offset") or 0.0)
                u, v = float(node["center"][0]), float(node["center"][1])
                centers_m = [
                    [
                        offset * n_d[0] + u * xdir[0] + v * ydir[0],
                        offset * n_d[1] + u * xdir[1] + v * ydir[1],
                        offset * n_d[2] + u * xdir[2] + v * ydir[2],
                    ]
                ]
                axis_u = (-n_d[0], -n_d[1], -n_d[2])

            r_mm = float(node["diameter"]) * 500.0
            is_through = bool(node.get("through", False))
            depth_mm = _extent_mm() if is_through else float(node["depth"]) * 1000.0
            axis_v = FreeCAD.Vector(*axis_u)

            cyls: list[Any] = []
            for pt_m in centers_m:
                pt_mm = FreeCAD.Vector(pt_m[0] * 1000.0, pt_m[1] * 1000.0, pt_m[2] * 1000.0)
                cyl = Part.makeCylinder(r_mm, depth_mm, pt_mm, axis_v)
                cb = node.get("counterbore")
                if isinstance(cb, dict):
                    cb_r = float(cb["diameter"]) * 500.0
                    cb_d = float(cb["depth"]) * 1000.0
                    cyl = cyl.fuse(Part.makeCylinder(cb_r, cb_d, pt_mm, axis_v))
                cs = node.get("countersink")
                if isinstance(cs, dict):
                    cs_r = float(cs["diameter"]) * 500.0
                    cs_ang = float(cs.get("angle", math.pi / 2.0))
                    cs_d = (cs_r - r_mm) / math.tan(0.5 * cs_ang)
                    cyl = cyl.fuse(Part.makeCone(cs_r, r_mm, cs_d, pt_mm, axis_v))
                cyls.append(cyl)

            tool = cyls[0]
            for extra in cyls[1:]:
                tool = tool.fuse(extra)
            main_body = _clean_solid(main_body.cut(tool))
            named_bodies[nid] = main_body
            feature_tools[nid] = ("cut", tool)

        elif ntype == "cosmetic_thread":
            if main_body is None:
                raise ValueError(f"cosmetic_thread {nid!r} has no target solid body.")
            _verify_thread_face_anchor(FreeCAD, Part, main_body, node["face"])

        elif ntype == "fillet":
            if main_body is None:
                raise ValueError(f"fillet {nid!r} has no target solid body.")
            edges = _match_edges(FreeCAD, Part, main_body, node["edges"])
            main_body = _clean_solid(main_body.makeFillet(float(node["radius"]) * 1000.0, edges))
            named_bodies[nid] = main_body

        elif ntype == "chamfer":
            if main_body is None:
                raise ValueError(f"chamfer {nid!r} has no target solid body.")
            edges = _match_edges(FreeCAD, Part, main_body, node["edges"])
            ctype = str(node.get("chamfer_type") or "equal_distance").lower()
            d1_mm = float(node["distance"]) * 1000.0
            if ctype == "two_distances" and node.get("distance2") is not None:
                d2_mm = float(node["distance2"]) * 1000.0
                main_body = _clean_solid(main_body.makeChamfer(d1_mm, d2_mm, edges))
            elif ctype == "distance_angle" and node.get("angle") is not None:
                ang = float(node["angle"])
                if abs(ang - math.pi / 4.0) <= 1e-6:
                    main_body = _clean_solid(main_body.makeChamfer(d1_mm, edges))
                else:
                    main_body = _clean_solid(main_body.makeChamfer(d1_mm, d1_mm * math.tan(ang), edges))
            else:
                main_body = _clean_solid(main_body.makeChamfer(d1_mm, edges))
            named_bodies[nid] = main_body

        elif ntype == "circular_pattern":
            if main_body is None:
                raise ValueError(f"circular_pattern {nid!r} has no target solid body.")
            datums = frozenset(str(d).lower() for d in node["axis"]["datums"])
            axis_u = _AXIS_FROM_DATUM_PAIR[datums]
            if node.get("reverse"):
                axis_u = (-axis_u[0], -axis_u[1], -axis_u[2])
            count = int(node["count"])
            angle_deg = float(node["angle_deg"])
            equal = bool(node.get("equal_spacing", True))
            if equal and abs(angle_deg - 360.0) <= 1e-6:
                step = 360.0 / count
            elif equal:
                step = angle_deg / (count - 1)
            else:
                step = angle_deg
            origin = FreeCAD.Vector(0.0, 0.0, 0.0)
            axis_v = FreeCAD.Vector(*axis_u)
            seed_ids = [str(node["feature"])] if "feature" in node else [str(x) for x in node.get("features") or []]
            for sid in seed_ids:
                op, seed_tool = feature_tools[sid]
                for k in range(1, count):
                    inst = seed_tool.copy()
                    inst.rotate(origin, axis_v, k * step)
                    if op == "cut":
                        main_body = _clean_solid(main_body.cut(inst))
                    else:
                        main_body = _clean_solid(main_body.fuse(inst))
            named_bodies[nid] = main_body

        elif ntype == "surface_planar":
            wires, _frame = sketch_wires_map[str(node["sketch"])]
            surf = _make_sketch_face(Part, wires)
            named_surfaces[nid] = surf
            last_surface = surf

        elif ntype == "surface_extrude":
            sk_id = str(node["sketch"])
            wires, _frame = sketch_wires_map[sk_id]
            world_dir, dir_warns = _resolve_extrude_direction(graph, by_id[sk_id], node)
            warnings.extend(dir_warns)
            dvec = _dir_vec(FreeCAD, world_dir) * (float(node["depth"]) * 1000.0)
            surf = Part.makeCompound([w.extrude(dvec) for w in wires]) if len(wires) > 1 else wires[0].extrude(dvec)
            named_surfaces[nid] = surf
            last_surface = surf

        elif ntype == "surface_revolve":
            sk_id = str(node["sketch"])
            wires, frame = sketch_wires_map[sk_id]
            ax = node["axis"]
            p1 = _pt_mm(FreeCAD, frame, float(ax["x1"]), float(ax["y1"]))
            p2 = _pt_mm(FreeCAD, frame, float(ax["x2"]), float(ax["y2"]))
            axis_dir = p2 - p1
            axis_dir.normalize()
            angle_deg = math.degrees(float(node.get("angle", 2.0 * math.pi)))
            surf = wires[0].revolve(p1, axis_dir, angle_deg)
            named_surfaces[nid] = surf
            last_surface = surf

        elif ntype == "surface_sweep":
            path_wire = sketch_wires_map[str(node["path"])][0][0]
            prof_wire = sketch_wires_map[str(node["sketch"])][0][0]
            surf = path_wire.makePipeShell([prof_wire], False, False, 0)
            named_surfaces[nid] = surf
            last_surface = surf

        elif ntype == "surface_offset":
            src_surf = named_surfaces[str(node["surface"])]
            d_mm = float(node["distance"]) * 1000.0
            if node.get("reversed"):
                d_mm = -d_mm
            surf = src_surf.makeOffsetShape(d_mm, 1e-5, False, False, 0, 2, False)
            named_surfaces[nid] = surf
            last_surface = surf

        elif ntype == "surface_cut":
            if main_body is None:
                raise ValueError(f"surface_cut {nid!r} has no target solid body.")
            surf_id = str(node["surface"])
            surf = named_surfaces[surf_id]
            face = surf.Faces[0]
            u_mid = 0.5 * (face.ParameterRange[0] + face.ParameterRange[1])
            v_mid = 0.5 * (face.ParameterRange[2] + face.ParameterRange[3])
            normal = face.normalAt(u_mid, v_mid)
            normal.normalize()
            # Align surface normal with originating sketch frame normal when known
            snode = by_id.get(surf_id)
            if isinstance(snode, dict) and snode.get("sketch") in sketch_wires_map:
                _w, sframe = sketch_wires_map[str(snode["sketch"])]
                fn = _dir_vec(FreeCAD, vec_cross(sframe["xdir"], sframe["ydir"]))
                if normal.dot(fn) < 0.0:
                    normal = normal * -1.0
            sign = 1.0 if str(node.get("side") or "positive").lower() == "positive" else -1.0
            ext = _extent_mm()
            halfspace = face.extrude(normal * (sign * ext))
            main_body = _clean_solid(main_body.cut(halfspace))
            named_bodies[nid] = main_body

        elif ntype == "thicken":
            surf = named_surfaces[str(node["surface"])]
            t_mm = float(node["thickness"]) * 1000.0
            side = str(node.get("side") or "side1").lower()
            if side == "both":
                # D6 convention: side="both" adds T on EACH side (total 2T).
                s_pos = surf.makeOffsetShape(t_mm, 1e-5, False, False, 0, 2, True)
                s_neg = surf.makeOffsetShape(-t_mm, 1e-5, False, False, 0, 2, True)
                sol = _clean_solid(s_pos.fuse(s_neg))
            elif side in ("side2", "negative"):
                sol = _clean_solid(surf.makeOffsetShape(-t_mm, 1e-5, False, False, 0, 2, True))
            else:
                sol = _clean_solid(surf.makeOffsetShape(t_mm, 1e-5, False, False, 0, 2, True))
            named_bodies[nid] = sol
            if main_body is None or not bool(node.get("merge_result", True)):
                if main_body is None:
                    main_body = sol
            else:
                main_body = _clean_solid(main_body.fuse(sol))

        elif ntype == "combine":
            base = named_bodies[str(node["main_body"])]
            tools = [named_bodies[str(tid)] for tid in node["tool_bodies"]]
            ctype = str(node.get("combine_type") or "add").lower()
            res = base
            for tool in tools:
                if ctype == "add":
                    res = res.fuse(tool)
                elif ctype == "subtract":
                    res = res.cut(tool)
                elif ctype == "intersect":
                    res = res.common(tool)
                else:
                    raise ValueError(f"Unsupported combine_type: {ctype!r}")
            main_body = _clean_solid(res)
            named_bodies[nid] = main_body

        else:
            raise ValueError(f"Unsupported node type during FreeCAD execution: {ntype!r}")

        by_id[nid] = node

    if main_body is not None:
        return main_body, warnings, False
    if last_surface is not None:
        return last_surface, warnings, True
    raise ValueError("Graph produced no solid or surface geometry.")


def _build_assembly_solids(FreeCAD: Any, Part: Any, ir_path: Path) -> tuple[list[Any], list[str]]:
    graph = json.loads(ir_path.read_text(encoding="utf-8-sig"))
    warnings: list[str] = []
    solids: list[Any] = []
    for node in graph["nodes"]:
        if node.get("type") != "component":
            continue
        rel = str(node["source"]["path"])
        sub_path = _resolve_sub_path(rel, ir_path.parent)
        if sub_path is None:
            raise FileNotFoundError(f"Assembly component source not found: {rel!r} (from {ir_path})")
        sub_graph = json.loads(sub_path.read_text(encoding="utf-8-sig"))
        sub_is_asm = str(sub_graph.get("document_type") or "").lower() == "assembly" or any(
            n.get("type") == "component" for n in sub_graph.get("nodes") or []
        )
        if sub_is_asm:
            sub_solids, sub_warns = _build_assembly_solids(FreeCAD, Part, sub_path)
            warnings.extend(sub_warns)
        else:
            shape, sub_warns, _is_open = _build_part_shape(FreeCAD, Part, sub_graph)
            warnings.extend(sub_warns)
            sub_solids = list(shape.Solids) if shape.Solids else [shape]
        mat = _matrix_from_transform13(FreeCAD, node["transform"], str(node.get("rotation_order") or "row_major"))
        for sol in sub_solids:
            solids.append(sol.transformGeometry(mat))
    return solids, warnings


def _tight_bbox_m(shape: Any) -> dict[str, list[float]]:
    if hasattr(shape, "optimalBoundingBox"):
        try:
            bb = shape.optimalBoundingBox()
            return {
                "min": [bb.XMin * 1e-3, bb.YMin * 1e-3, bb.ZMin * 1e-3],
                "max": [bb.XMax * 1e-3, bb.YMax * 1e-3, bb.ZMax * 1e-3],
            }
        except Exception:  # noqa: BLE001
            pass
    pts, _tris = shape.tessellate(0.005)
    xs = [p.x * 1e-3 for p in pts]
    ys = [p.y * 1e-3 for p in pts]
    zs = [p.z * 1e-3 for p in pts]
    return {"min": [min(xs), min(ys), min(zs)], "max": [max(xs), max(ys), max(zs)]}


def _extract_si_baseline(reloaded: Any, *, is_assembly: bool, is_open_surface: bool) -> dict[str, Any]:
    bbox = _tight_bbox_m(reloaded)
    if is_open_surface or len(reloaded.Solids) == 0:
        return {
            "source_cad": "freecad",
            "units": "meters",
            "surface_area_m2": float(reloaded.Area) * 1e-6,
            "tight_bbox_m": bbox,
        }

    solids = list(reloaded.Solids)
    if is_assembly or len(solids) > 1:
        total_v_mm3 = 0.0
        total_a_mm2 = 0.0
        weighted_c = [0.0, 0.0, 0.0]
        for s in solids:
            v = float(s.Volume)
            a = float(s.Area)
            cm = s.CenterOfMass
            total_v_mm3 += v
            total_a_mm2 += a
            weighted_c[0] += v * float(cm.x)
            weighted_c[1] += v * float(cm.y)
            weighted_c[2] += v * float(cm.z)
        cg_mm = [c / total_v_mm3 for c in weighted_c]
        # Parallel axis theorem in physics sign convention at 1000 kg/m^3 (1e-6 kg/mm^3)
        rho = DEFAULT_DENSITY_KG_M3 * 1e-9  # kg / mm^3
        ixx = iyy = izz = ixy = ixz = iyz = 0.0
        for s in solids:
            m = float(s.Volume) * rho
            cm = s.CenterOfMass
            dx = float(cm.x) - cg_mm[0]
            dy = float(cm.y) - cg_mm[1]
            dz = float(cm.z) - cg_mm[2]
            mat = s.MatrixOfInertia
            # FreeCAD MatrixOfInertia is unit-density in mm^5; multiply by rho -> kg*mm^2
            ixx += float(mat.A11) * rho + m * (dy * dy + dz * dz)
            iyy += float(mat.A22) * rho + m * (dx * dx + dz * dz)
            izz += float(mat.A33) * rho + m * (dx * dx + dy * dy)
            ixy += float(mat.A12) * rho - m * dx * dy
            ixz += float(mat.A13) * rho - m * dx * dz
            iyz += float(mat.A23) * rho - m * dy * dz
        return {
            "source_cad": "freecad",
            "units": "meters",
            "volume_m3": total_v_mm3 * 1e-9,
            "surface_area_m2": total_a_mm2 * 1e-6,
            "center_of_mass_m": [c * 1e-3 for c in cg_mm],
            "inertia_com_kg_m2": {
                "Ixx": ixx * 1e-6,
                "Iyy": iyy * 1e-6,
                "Izz": izz * 1e-6,
                "Ixy": ixy * 1e-6,
                "Ixz": ixz * 1e-6,
                "Iyz": iyz * 1e-6,
                "inertia_product_sign": "physics",
            },
            "tight_bbox_m": bbox,
            "solid_count": len(solids),
        }

    s0 = solids[0]
    cm = s0.CenterOfMass
    mat = s0.MatrixOfInertia
    rho_m = DEFAULT_DENSITY_KG_M3 * 1e-15  # (mm^5 -> m^5) * 1000 kg/m^3
    return {
        "source_cad": "freecad",
        "units": "meters",
        "volume_m3": float(s0.Volume) * 1e-9,
        "surface_area_m2": float(s0.Area) * 1e-6,
        "center_of_mass_m": [float(cm.x) * 1e-3, float(cm.y) * 1e-3, float(cm.z) * 1e-3],
        "inertia_com_kg_m2": {
            "Ixx": float(mat.A11) * rho_m,
            "Iyy": float(mat.A22) * rho_m,
            "Izz": float(mat.A33) * rho_m,
            "Ixy": float(mat.A12) * rho_m,
            "Ixz": float(mat.A13) * rho_m,
            "Iyz": float(mat.A23) * rho_m,
            "inertia_product_sign": "physics",
        },
        "tight_bbox_m": bbox,
        "solid_count": 1,
    }


def execute_ir(ir_path: Path, *, baseline_path: Path | None = None) -> dict[str, Any]:
    FreeCAD, Part = _import_freecad()
    graph = json.loads(ir_path.read_text(encoding="utf-8-sig"))
    plan = _compile_plan(graph, base_dir=ir_path.parent)
    if not plan["accepted"] or not plan["compiled"]:
        return {
            "adapter": ADAPTER_LABEL,
            "ir": str(ir_path),
            "verdict": "GAP" if plan["accepted"] else "FAIL",
            "verify_mode": "final_reload",
            "codes": plan["codes"],
            "gaps": plan["gaps"],
            "warnings": plan["warnings"],
        }

    is_assembly = str(graph.get("document_type") or "").lower() == "assembly" or any(
        n.get("type") == "component" for n in graph.get("nodes") or []
    )
    if is_assembly:
        solids, run_warnings = _build_assembly_solids(FreeCAD, Part, ir_path)
        built_shape = Part.makeCompound(solids)
        is_open_surface = False
    else:
        built_shape, run_warnings, is_open_surface = _build_part_shape(FreeCAD, Part, graph)

    # True disk save & reload (`final_reload`) via native OCCT B-Rep
    with tempfile.TemporaryDirectory() as td:
        brep_file = Path(td) / "model.brep"
        built_shape.exportBrep(str(brep_file))
        reloaded = Part.Shape()
        reloaded.read(str(brep_file))
        actual = _extract_si_baseline(reloaded, is_assembly=is_assembly, is_open_surface=is_open_surface)

    result: dict[str, Any] = {
        "adapter": ADAPTER_LABEL,
        "freecad_version": ".".join(FreeCAD.Version()[:3]),
        "ir": str(ir_path),
        "verify_mode": "final_reload",
        "actual": actual,
        "warnings": list(dict.fromkeys(plan["warnings"] + run_warnings)),
    }
    if baseline_path is not None:
        expected = json.loads(baseline_path.read_text(encoding="utf-8-sig"))
        cmp_res = cx.baseline.compare(expected, actual, tier="core_strict")
        result["comparison"] = cmp_res
        result["verdict"] = cmp_res["verdict"]
    else:
        result["verdict"] = "BUILT"
    return result


def _check_analytical_expectation(actual: dict[str, Any], expect: dict[str, Any]) -> list[str]:
    errs: list[str] = []
    if expect.get("open_surface"):
        if "volume_m3" in actual and actual["volume_m3"] is not None:
            errs.append(f"Expected open surface (no solid), got volume_m3={actual['volume_m3']}")
        ea = expect.get("surface_area_m2")
        if ea is not None:
            aa = actual.get("surface_area_m2")
            tol = float(expect.get("area_rel_tol", 1e-5))
            if aa is None or abs(aa - ea) / ea > tol:
                errs.append(f"surface_area_m2={aa} != {ea} (tol={tol})")
    else:
        if "body_count" in expect and actual.get("solid_count") != expect["body_count"]:
            errs.append(f"solid_count={actual.get('solid_count')} != {expect['body_count']}")
        if "volume_m3" in expect:
            ev = float(expect["volume_m3"])
            av = actual.get("volume_m3")
            tol = float(expect.get("volume_rel_tol", 1e-4))
            if av is None or abs(av - ev) / ev > tol:
                errs.append(f"volume_m3={av} != {ev} (tol={tol})")
        if "min_volume_m3" in expect:
            av = actual.get("volume_m3") or 0.0
            if av < float(expect["min_volume_m3"]):
                errs.append(f"volume_m3={av} < min {expect['min_volume_m3']}")
        if "center_of_mass_m" in expect:
            ec = expect["center_of_mass_m"]
            ac = actual.get("center_of_mass_m") or [math.nan] * 3
            tol = float(expect.get("cg_abs_tol", 1e-5))
            dist = math.sqrt(sum((a - b) ** 2 for a, b in zip(ac, ec)))
            if dist > tol:
                errs.append(f"center_of_mass_m={ac} != {ec} (dist={dist:.3e} > {tol})")
        if "cg_z_m" in expect:
            ac = actual.get("center_of_mass_m") or [math.nan] * 3
            tol = float(expect.get("cg_abs_tol", 1e-5))
            if abs(ac[2] - float(expect["cg_z_m"])) > tol:
                errs.append(f"cg_z_m={ac[2]} != {expect['cg_z_m']}")
        if expect.get("cg_xy_zero"):
            ac = actual.get("center_of_mass_m") or [math.nan] * 3
            if abs(ac[0]) > 1e-5 or abs(ac[1]) > 1e-5:
                errs.append(f"cg_xy={ac[:2]} not centered near zero")

    if "tight_bbox_m" in expect:
        ebb = expect["tight_bbox_m"]
        abb = actual["tight_bbox_m"]
        tol = float(expect.get("bbox_abs_tol", 1e-5))
        bdiff = max(
            max(abs(a - b) for a, b in zip(abb["min"], ebb["min"])),
            max(abs(a - b) for a, b in zip(abb["max"], ebb["max"])),
        )
        if bdiff > tol:
            errs.append(f"tight_bbox_m diff={bdiff:.3e} > {tol} (actual={abb}, expect={ebb})")
    if "tight_bbox_z" in expect:
        ez = expect["tight_bbox_z"]
        abb = actual["tight_bbox_m"]
        tol = float(expect.get("bbox_abs_tol", 1e-5))
        if abs(abb["min"][2] - ez[0]) > tol or abs(abb["max"][2] - ez[1]) > tol:
            errs.append(f"tight_bbox_z=[{abb['min'][2]}, {abb['max'][2]}] != {ez}")
    return errs


def verify_suite(manifest_path: Path, *, repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    FreeCAD, _Part = _import_freecad()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    fc_ver = ".".join(FreeCAD.Version()[:3])
    handoff_results: list[dict[str, Any]] = []
    conf_results: list[dict[str, Any]] = []
    failures = 0

    for item in manifest["handoff_packages"]:
        res = execute_ir(repo_root / item["ir"], baseline_path=repo_root / item["baseline"])
        ok = res.get("verdict") == item["expected_verdict"]
        if not ok:
            failures += 1
        handoff_results.append(
            {
                "id": item["id"],
                "source_cad": item["source_cad"],
                "kind": item["kind"],
                "ok": ok,
                "verdict": res.get("verdict"),
                "metrics": (res.get("comparison") or {}).get("metrics"),
                "failures": (res.get("comparison") or {}).get("failures"),
                "unknowns": (res.get("comparison") or {}).get("unknowns"),
            }
        )
        m = (res.get("comparison") or {}).get("metrics") or {}
        print(
            f"[HANDOFF] {'PASS' if ok else 'FAIL'} {item['id']} ({item['source_cad']} {item['kind']}) "
            f"verdict={res.get('verdict')} vol_rel={m.get('volume_rel')} bbox={m.get('bbox_abs_m')} cg={m.get('cg_dist_m')}"
        )
        if not ok:
            print(f"          details={res.get('comparison') or res.get('gaps') or res.get('codes')}")

    for item in manifest["conformance_3d_checks"]:
        res = execute_ir(repo_root / item["ir"])
        errs = _check_analytical_expectation(res["actual"], item["expect"]) if res.get("verdict") == "BUILT" else [str(res)]
        ok = len(errs) == 0
        if not ok:
            failures += 1
        conf_results.append({"id": item["id"], "ok": ok, "errors": errs, "actual": res.get("actual")})
        print(f"[FIXTURE] {'PASS' if ok else 'FAIL'} {item['id']}" + ("" if ok else f" errs={errs}"))

    return {
        "adapter": ADAPTER_LABEL,
        "freecad_version": fc_ver,
        "handoff_total": len(handoff_results),
        "handoff_passed": sum(1 for r in handoff_results if r["ok"]),
        "conformance_total": len(conf_results),
        "conformance_passed": sum(1 for r in conf_results if r["ok"]),
        "failed": failures,
        "ok": failures == 0,
        "handoff_results": handoff_results,
        "conformance_results": conf_results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Clean-Room FreeCAD / OCCT reference adapter for CrossCAD-IR")
    parser.add_argument("--level", choices=["L1", "L2"], default=None, help="Offline conformance level (native_called=false)")
    parser.add_argument("--mode", choices=["execute", "verify-suite"], default=None, help="Headless FreeCAD 3D execution mode")
    parser.add_argument("--in", dest="in_path", type=Path, default=None)
    parser.add_argument("--baseline", type=Path, default=None)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_SUITE_MANIFEST)
    parser.add_argument("--out", dest="out_path", type=Path, default=None)
    parser.add_argument("--report", type=Path, default=None)
    args = parser.parse_args(argv)

    if args.level is not None:
        if args.in_path is None or args.out_path is None:
            parser.error("--level requires both --in and --out")
        graph = json.loads(args.in_path.read_text(encoding="utf-8-sig"))
        res = evaluate_offline(graph, level=args.level, base_dir=args.in_path.parent)
        args.out_path.parent.mkdir(parents=True, exist_ok=True)
        args.out_path.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        return 0

    if args.mode == "execute":
        if args.in_path is None:
            parser.error("--mode execute requires --in")
        res = execute_ir(args.in_path, baseline_path=args.baseline)
        payload = json.dumps(res, ensure_ascii=False, indent=2) + "\n"
        if args.out_path is not None:
            args.out_path.parent.mkdir(parents=True, exist_ok=True)
            args.out_path.write_text(payload, encoding="utf-8", newline="\n")
        else:
            print(payload, end="")
        return 0 if res.get("verdict") in ("BUILT", "PASS_CORE_STRICT", "PASS_APPROXIMATED") else 1

    if args.mode == "verify-suite":
        summary = verify_suite(args.manifest)
        if args.report is not None:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(
                json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
            )
        print(
            f"FREECAD SUITE | handoff={summary['handoff_passed']}/{summary['handoff_total']} "
            f"| fixtures={summary['conformance_passed']}/{summary['conformance_total']} | failed={summary['failed']}"
        )
        return 0 if summary["ok"] else 1

    parser.error("Specify either --level L1|L2 or --mode execute|verify-suite")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
