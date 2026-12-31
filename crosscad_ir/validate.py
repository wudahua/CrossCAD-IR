"""Two-stage Layer 1 CrossCAD-IR validator (MIT).

Stage 1: Draft 2020-12 JSON Schema validation.
Stage 2: Semantic & geometric checks that JSON Schema cannot express
         (orthonormality, chiral determinant, node ordering, adjacent sketch
          consumption, forward refs, zero-anchor guard, topology-index ban,
          profile-version node gating, extension declaration consistency).
"""

from __future__ import annotations

import math
import re
from dataclasses import asdict, dataclass, field
from typing import Any

from jsonschema import Draft202012Validator

from crosscad_ir.profiles import load as load_profile
from crosscad_ir.profiles import load_schema, resolve_profile_key
from crosscad_ir.units import det3, is_finite_number, is_vec3, vec_cross, vec_dot, vec_norm

NODE_ID_RE = re.compile(r"^[a-z][a-z0-9_]{0,27}$")
NAMESPACE_RE = re.compile(r"^[a-z][a-z0-9_]{1,31}$")

ALLOWED_SCHEMA_VERSIONS = frozenset(
    {
        "0.8.0-mechdog-draft",
        "crosscad-ir/1.0",
        "crosscad-ir/1.1",
        "crosscad-ir/1.2",
        "crosscad-ir/1.3",
        "crosscad-ir/1.4",
    }
)
REMOVED_SCHEMA_VERSIONS = frozenset({"creo-ir/1.0"})
SURFACE_NODE_TYPES = frozenset({
    "surface_extrude", "surface_loft", "surface_planar", "knit_surface", "trim_surface",
    "surface_revolve", "surface_sweep", "surface_offset", "surface_fill",
})
ASSEMBLY_NODE_TYPES = frozenset({"component", "mate"})
ADJACENT_SKETCH_CONSUMERS = frozenset(
    {"extrude", "revolve", "rib", "helix", "sheet_metal", "sketched_bend", "surface_extrude", "surface_revolve"}
)
FORBIDDEN_TOPOLOGY_KEYS = ("face_index", "edge_index", "edge_indices", "edge_conditions", "select_all_edges")
EXTRUDE_DIRECTION_BASES = frozenset({"canonical_datum", "sketch_frame"})
EXTRUDE_END_CONDITIONS = frozenset({
    "blind", "through_all", "mid_plane", "up_to_surface",
    "offset_from_surface", "up_to_body", "up_to_next", "through_all_both",
})
_CONTINUITY_KEYS = (
    "continuity",
    "start_continuity",
    "end_continuity",
    "boundary_continuity",
    "tangency",
    "start_tangency",
    "end_tangency",
)
_TRIVIAL_CONTINUITY_VALUES = frozenset({"", "none", "free", "g0", "position"})


def _requests_uncalibrated_continuity(val: Any) -> bool:
    if val is None or val is False:
        return False
    if val is True:
        return True
    if isinstance(val, str):
        return val.strip().lower() not in _TRIVIAL_CONTINUITY_VALUES
    if isinstance(val, list):
        return any(_requests_uncalibrated_continuity(x) for x in val)
    if isinstance(val, dict):
        return any(_requests_uncalibrated_continuity(v) for v in val.values())
    return True


@dataclass
class Issue:
    code: str
    path: str
    message: str
    node_id: str | None = None
    hint: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ValidationReport:
    ok: bool
    schema_version: str | None
    profile_version: str
    errors: list[dict[str, Any]] = field(default_factory=list)
    gaps: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _add(
    bucket: list[dict[str, Any]],
    *,
    code: str,
    path: str,
    message: str,
    node_id: str | None = None,
    hint: str | None = None,
) -> None:
    bucket.append(Issue(code=code, path=path, message=message, node_id=node_id, hint=hint).to_dict())


def _check_unit_vec3(
    vec: Any,
    path: str,
    node_id: str | None,
    tol: float,
    errors: list[dict[str, Any]],
    label: str,
) -> list[float] | None:
    if not is_vec3(vec):
        _add(
            errors,
            code="CROSSCAD_PROFILE_INVALID",
            path=path,
            node_id=node_id,
            message=f"{label} must be a finite 3D unit vector [dx, dy, dz].",
        )
        return None
    norm = vec_norm(vec)
    if abs(norm - 1.0) > tol:
        _add(
            errors,
            code="CROSSCAD_PROFILE_INVALID",
            path=path,
            node_id=node_id,
            message=f"{label} must be a unit vector (|v|={norm:.8f}, tol={tol}).",
        )
        return None
    return [float(vec[0]), float(vec[1]), float(vec[2])]


def _check_frame(frame: Any, path: str, node_id: str | None, tol: float, errors: list[dict[str, Any]]) -> list[float] | None:
    if not isinstance(frame, dict):
        _add(errors, code="MISSING_SKETCH_FRAME", path=path, node_id=node_id,
             message="Sketch node requires an explicit frame {origin, xdir, ydir}.")
        return None
    origin, xdir, ydir = frame.get("origin"), frame.get("xdir"), frame.get("ydir")
    if not (is_vec3(origin) and is_vec3(xdir) and is_vec3(ydir)):
        _add(errors, code="FRAME_NOT_ORTHONORMAL", path=path, node_id=node_id,
             message="frame.origin, frame.xdir, and frame.ydir must be finite 3D vectors.")
        return None
    nx, ny, dot_xy = vec_norm(xdir), vec_norm(ydir), vec_dot(xdir, ydir)
    if abs(nx - 1.0) > tol or abs(ny - 1.0) > tol or abs(dot_xy) > tol:
        _add(
            errors,
            code="FRAME_NOT_ORTHONORMAL",
            path=path,
            node_id=node_id,
            message=f"Sketch frame not orthonormal (|x|={nx:.8f}, |y|={ny:.8f}, x·y={dot_xy:.8f}, tol={tol}).",
        )
        return None
    return vec_cross(xdir, ydir)


def _check_anchor(
    anchor: Any,
    path: str,
    node_id: str | None,
    zero_tol: float,
    errors: list[dict[str, Any]],
    gaps: list[dict[str, Any]],
) -> None:
    if not isinstance(anchor, dict):
        return
    for bad_key in FORBIDDEN_TOPOLOGY_KEYS:
        if bad_key in anchor:
            _add(
                errors,
                code="TOPOLOGY_INDEX_IN_EXCHANGE",
                path=f"{path}.{bad_key}",
                node_id=node_id,
                message=f"Layer 1 exchange graph forbids topology selector '{bad_key}'.",
            )
    if anchor.get("anchor_unresolved") is True:
        _add(
            gaps,
            code="ANCHOR_UNRESOLVED",
            path=path,
            node_id=node_id,
            message="Anchor marked anchor_unresolved=true.",
        )
        return
    near = anchor.get("near")
    if is_vec3(near):
        if vec_norm(near) <= zero_tol and anchor.get("origin_anchor_verified") is not True:
            _add(
                errors,
                code="FAKE_ZERO_ANCHOR",
                path=f"{path}.near",
                node_id=node_id,
                message="Anchor near=[0,0,0] rejected without origin_anchor_verified=true.",
            )


def _check_transform_13(
    tf: Any, path: str, node_id: str | None, ortho_tol: float, errors: list[dict[str, Any]]
) -> None:
    if not (isinstance(tf, list) and len(tf) == 13 and all(is_finite_number(v) for v in tf)):
        _add(errors, code="TRANSFORM_NOT_ORTHONORMAL", path=path, node_id=node_id,
             message="component.transform must be a 13-element finite number array.")
        return
    r = [[float(tf[0]), float(tf[1]), float(tf[2])],
         [float(tf[3]), float(tf[4]), float(tf[5])],
         [float(tf[6]), float(tf[7]), float(tf[8])]]
    scale = float(tf[12])
    if abs(scale - 1.0) > 1e-6:
        _add(errors, code="TRANSFORM_NOT_ORTHONORMAL", path=f"{path}[12]", node_id=node_id,
             message=f"component.transform scale must be 1.0 (got {scale}).")
    # Check R^T R ≈ I
    max_err = 0.0
    for i in range(3):
        for j in range(3):
            val = sum(r[k][i] * r[k][j] for k in range(3))
            target = 1.0 if i == j else 0.0
            max_err = max(max_err, abs(val - target))
    if max_err > ortho_tol:
        _add(errors, code="TRANSFORM_NOT_ORTHONORMAL", path=path, node_id=node_id,
             message=f"Rotation matrix failed orthogonality check (max |R^T R - I| = {max_err:.2e} > {ortho_tol}).")
        return
    d = det3(r)
    if abs(d + 1.0) <= ortho_tol:
        _add(errors, code="CHIRAL_MIRROR_TRANSFORM", path=path, node_id=node_id,
             message=f"Chiral mirror transform detected (det(R)={d:.6f}); author a dedicated mirrored part instead.")
    elif abs(d - 1.0) > ortho_tol:
        _add(errors, code="TRANSFORM_NOT_ORTHONORMAL", path=path, node_id=node_id,
             message=f"Rotation matrix determinant must be +1 (got {d:.6f}).")


def _arc_3point_params(prim: dict[str, Any]) -> tuple[str | None, tuple[float, float, float, float, float, float] | None]:
    """Compute (cx, cy, r, th1, dth, arc_len) for an arc_3point primitive."""
    keys = ("x1", "y1", "xm", "ym", "x2", "y2")
    vals = [prim.get(k) for k in keys]
    if not all(is_finite_number(v) for v in vals):
        return "arc_3point requires finite coordinates {x1,y1,xm,ym,x2,y2}.", None
    x1, y1, xm, ym, x2, y2 = (float(v) for v in vals)
    denom = 2.0 * (x1 * (ym - y2) + xm * (y2 - y1) + x2 * (y1 - ym))
    if abs(denom) <= 1e-12:
        return "arc_3point points are collinear/degenerate.", None
    a1 = x1 * x1 + y1 * y1
    am = xm * xm + ym * ym
    a2 = x2 * x2 + y2 * y2
    cx = (a1 * (ym - y2) + am * (y2 - y1) + a2 * (y1 - ym)) / denom
    cy = (a1 * (x2 - xm) + am * (x1 - x2) + a2 * (xm - x1)) / denom
    radius = math.hypot(x1 - cx, y1 - cy)
    if radius <= 1e-12 or math.hypot(x2 - x1, y2 - y1) <= 1e-12:
        return "arc_3point is degenerate (zero radius or coincident endpoints).", None
    th1 = math.atan2(y1 - cy, x1 - cx)
    thm = math.atan2(ym - cy, xm - cx)
    th2 = math.atan2(y2 - cy, x2 - cx)
    tau = 2.0 * math.pi
    ccw_m = (thm - th1) % tau
    ccw_2 = (th2 - th1) % tau
    dth = ccw_2 if (0.0 < ccw_m < ccw_2) else -(tau - ccw_2)
    return None, (cx, cy, radius, th1, dth, radius * abs(dth))


def _eval_open_curve_node(
    curve_node: dict[str, Any],
    t_ratio: float,
    zero_tol: float,
) -> tuple[str | None, list[float] | None, list[float] | None]:
    """Evaluate (err, P_3d, unit_tangent_3d) on an earlier open curve node at arc-length ratio in [0,1]."""
    ctype = curve_node.get("type")
    if ctype in ("sketch_3d", "helix"):
        return None, None, None
    if ctype != "sketch":
        return f"curve node type '{ctype}' is not a valid curve producer.", None, None

    fr = curve_node.get("frame")
    if not isinstance(fr, dict) or not (is_vec3(fr.get("origin")) and is_vec3(fr.get("xdir")) and is_vec3(fr.get("ydir"))):
        return None, None, None
    orig = [float(c) for c in fr["origin"]]
    xd = [float(c) for c in fr["xdir"]]
    yd = [float(c) for c in fr["ydir"]]

    prims = [
        p for p in (curve_node.get("profile") or [])
        if isinstance(p, dict) and p.get("construction") is not True
    ]
    if not prims:
        return "sketch.ref.attach curve sketch has no non-construction primitives.", None, None

    closed_kinds = {"rectangle", "circle", "ellipse", "slot", "slot_arc"}
    for p in prims:
        pk = p.get("kind")
        if pk in closed_kinds or (pk == "spline" and p.get("closed") is True):
            return f"sketch.ref.attach curve must be an open curve, not closed primitive '{pk}'.", None, None

    if len(prims) == 1 and prims[0].get("kind") == "spline":
        pts = prims[0].get("points")
        if t_ratio in (0.0, 1.0) and isinstance(pts, list) and len(pts) >= 4 and all(is_finite_number(v) for v in pts):
            px, py = (float(pts[0]), float(pts[1])) if t_ratio == 0.0 else (float(pts[-2]), float(pts[-1]))
            p3 = [orig[i] + px * xd[i] + py * yd[i] for i in range(3)]
            return None, p3, None
        return None, None, None

    if not all(p.get("kind") in ("line", "arc", "arc_3point") for p in prims):
        return None, None, None

    segs: list[tuple[tuple[float, float], tuple[float, float], float, Any]] = []
    for p in prims:
        pk = p.get("kind")
        if pk == "line":
            vals = [p.get(k) for k in ("x1", "y1", "x2", "y2")]
            if not all(is_finite_number(v) for v in vals):
                return "curve line requires finite coordinates {x1,y1,x2,y2}.", None, None
            x1, y1, x2, y2 = (float(v) for v in vals)
            length = math.hypot(x2 - x1, y2 - y1)
            if length <= zero_tol:
                return "curve line has zero length.", None, None
            tx, ty = (x2 - x1) / length, (y2 - y1) / length
            segs.append(
                (
                    (x1, y1),
                    (x2, y2),
                    length,
                    lambda u, _x1=x1, _y1=y1, _x2=x2, _y2=y2, _tx=tx, _ty=ty: (
                        (_x1 + u * (_x2 - _x1), _y1 + u * (_y2 - _y1)),
                        (_tx, _ty),
                    ),
                )
            )
        elif pk == "arc":
            vals = [p.get(k) for k in ("cx", "cy", "x1", "y1", "x2", "y2")]
            dir_v = p.get("dir")
            if not all(is_finite_number(v) for v in vals) or dir_v not in (1, -1):
                return "curve arc requires finite {cx,cy,x1,y1,x2,y2} and dir in {1,-1}.", None, None
            cx_a, cy_a, x1, y1, x2, y2 = (float(v) for v in vals)
            r1 = math.hypot(x1 - cx_a, y1 - cy_a)
            r2 = math.hypot(x2 - cx_a, y2 - cy_a)
            if r1 <= zero_tol or abs(r1 - r2) > 1e-5 or math.hypot(x2 - x1, y2 - y1) <= zero_tol:
                return "curve arc is degenerate or endpoints do not share a radius.", None, None
            th1 = math.atan2(y1 - cy_a, x1 - cx_a)
            th2 = math.atan2(y2 - cy_a, x2 - cx_a)
            tau = 2.0 * math.pi
            dth = ((th2 - th1) % tau) if dir_v == 1 else -((th1 - th2) % tau)
            length = r1 * abs(dth)
            sign = 1.0 if dth > 0 else -1.0
            segs.append(
                (
                    (x1, y1),
                    (x2, y2),
                    length,
                    lambda u, _cx=cx_a, _cy=cy_a, _r=r1, _th1=th1, _dth=dth, _s=sign: (
                        (_cx + _r * math.cos(_th1 + u * _dth), _cy + _r * math.sin(_th1 + u * _dth)),
                        (-_s * math.sin(_th1 + u * _dth), _s * math.cos(_th1 + u * _dth)),
                    ),
                )
            )
        else:
            err, params = _arc_3point_params(p)
            if err or params is None:
                return err or "invalid arc_3point", None, None
            cx_a, cy_a, radius, th1, dth, length = params
            sign = 1.0 if dth > 0 else -1.0
            x1, y1 = float(p["x1"]), float(p["y1"])
            x2, y2 = float(p["x2"]), float(p["y2"])
            segs.append(
                (
                    (x1, y1),
                    (x2, y2),
                    length,
                    lambda u, _cx=cx_a, _cy=cy_a, _r=radius, _th1=th1, _dth=dth, _s=sign: (
                        (_cx + _r * math.cos(_th1 + u * _dth), _cy + _r * math.sin(_th1 + u * _dth)),
                        (-_s * math.sin(_th1 + u * _dth), _s * math.cos(_th1 + u * _dth)),
                    ),
                )
            )

    for idx_s in range(1, len(segs)):
        prev_end = segs[idx_s - 1][1]
        cur_start = segs[idx_s][0]
        if math.hypot(prev_end[0] - cur_start[0], prev_end[1] - cur_start[1]) > 1e-5:
            return "sketch.ref.attach curve segments are disconnected.", None, None

    first_start = segs[0][0]
    last_end = segs[-1][1]
    if math.hypot(last_end[0] - first_start[0], last_end[1] - first_start[1]) <= 1e-5:
        return "sketch.ref.attach curve must be an open chain, not a closed loop.", None, None

    total_len = sum(seg[2] for seg in segs)
    target_s = max(0.0, min(1.0, t_ratio)) * total_len
    acc = 0.0
    chosen = segs[-1]
    local_u = 1.0
    for seg in segs:
        seg_len = seg[2]
        if target_s <= acc + seg_len + 1e-12:
            chosen = seg
            local_u = max(0.0, min(1.0, (target_s - acc) / seg_len))
            break
        acc += seg_len

    (px, py), (tx, ty) = chosen[3](local_u)
    p3 = [orig[i] + px * xd[i] + py * yd[i] for i in range(3)]
    t3 = [tx * xd[i] + ty * yd[i] for i in range(3)]
    tn = vec_norm(t3)
    if tn > zero_tol:
        t3 = [c / tn for c in t3]
    else:
        t3 = None
    return None, p3, t3


def _collect_extension_namespaces(graph: dict[str, Any]) -> list[tuple[str, str, str | None]]:
    found: list[tuple[str, str, str | None]] = []
    if isinstance(graph.get("extensions"), dict):
        for ns in graph["extensions"]:
            found.append((str(ns), f"$.extensions.{ns}", None))
    for idx, node in enumerate(graph.get("nodes") or []):
        if isinstance(node, dict) and isinstance(node.get("extensions"), dict):
            nid = node.get("id") if isinstance(node.get("id"), str) else None
            for ns in node["extensions"]:
                found.append((str(ns), f"$.nodes[{idx}].extensions.{ns}", nid))
    return found


def validate(
    graph: Any,
    profile: str | None = None,
    *,
    level: str = "L0",
    allow_external_refs: bool = False,
) -> ValidationReport:
    """Validate a CrossCAD-IR Layer 1 graph against schema and Profile semantic rules."""
    del level, allow_external_refs  # reserved for future L0 sub-modes
    errors: list[dict[str, Any]] = []
    gaps: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    if not isinstance(graph, dict):
        _add(errors, code="CROSSCAD_PROFILE_INVALID", path="$", message="Root document must be a JSON object.")
        return ValidationReport(ok=False, schema_version=None, profile_version="1.1.0", errors=errors)

    sv = graph.get("schema_version")
    if sv in REMOVED_SCHEMA_VERSIONS:
        _add(errors, code="IR_SCHEMA_VERSION_REMOVED", path="$.schema_version",
             message=f"Legacy private schema_version {sv!r} has been removed; migrate to crosscad-ir/1.x.")
        return ValidationReport(ok=False, schema_version=str(sv), profile_version="1.1.0", errors=errors)
    if sv not in ALLOWED_SCHEMA_VERSIONS:
        _add(errors, code="UNSUPPORTED_SCHEMA_VERSION", path="$.schema_version",
             message=f"Unsupported schema_version {sv!r}; allowed: {sorted(ALLOWED_SCHEMA_VERSIONS)}.")
        return ValidationReport(ok=False, schema_version=str(sv) if sv is not None else None,
                                profile_version="1.1.0", errors=errors)

    prof_key = resolve_profile_key(profile or str(sv))
    prof = load_profile(prof_key)
    prof_ver = prof["profile_version"]
    by_type: dict[str, dict[str, Any]] = prof["by_type"]
    tols = prof["tolerances"]
    frame_tol = float(tols["frame_ortho_tol"])
    tf_tol = float(tols["transform_ortho_tol"])
    zero_tol = float(tols["zero_anchor_tol"])

    # Units & direction basis
    if graph.get("units") != "meters":
        _add(errors, code="CROSSCAD_PROFILE_INVALID", path="$.units",
             message=f"units must be 'meters' (got {graph.get('units')!r}).")

    basis = graph.get("extrude_direction_basis")
    if basis is not None and basis not in EXTRUDE_DIRECTION_BASES:
        _add(errors, code="INVALID_ENUM", path="$.extrude_direction_basis",
             message=f"extrude_direction_basis must be one of {sorted(EXTRUDE_DIRECTION_BASES)} (got {basis!r}).")
    elif basis is None and "extrude_direction_basis" in prof.get("required_graph_fields", []):
        _add(errors, code="MISSING_EXTRUDE_DIRECTION_BASIS", path="$.extrude_direction_basis",
             message="Profile >= 1.2 requires explicit extrude_direction_basis ('sketch_frame' recommended).")

    # Extension declaration consistency
    used_raw = graph.get("extensions_used")
    req_raw = graph.get("extensions_required")
    used_set = set(used_raw) if isinstance(used_raw, list) else set()
    req_set = set(req_raw) if isinstance(req_raw, list) else set()
    for ns in sorted(req_set - used_set):
        _add(errors, code="EXTENSION_UNDECLARED", path="$.extensions_required",
             message=f"Namespace '{ns}' in extensions_required must also appear in extensions_used.")
    for ns, epath, nid in _collect_extension_namespaces(graph):
        if not NAMESPACE_RE.match(ns):
            _add(errors, code="INVALID_ENUM", path=epath, node_id=nid,
                 message=f"Extension namespace '{ns}' must match ^[a-z][a-z0-9_]{{1,31}}$.")
        elif ns not in used_set:
            if prof.get("require_extension_declaration"):
                _add(errors, code="EXTENSION_UNDECLARED", path=epath, node_id=nid,
                     message=f"Extension namespace '{ns}' used without declaring it in extensions_used.")
            else:
                _add(warnings, code="EXTENSION_UNDECLARED", path=epath, node_id=nid,
                     message=f"Extension namespace '{ns}' not listed in extensions_used (required in Profile >= 1.2).")

    # Nodes semantic pass
    nodes = graph.get("nodes")
    if not isinstance(nodes, list) or len(nodes) == 0:
        _add(errors, code="CROSSCAD_PROFILE_INVALID", path="$.nodes",
             message="nodes must be a non-empty array.")
        return ValidationReport(ok=False, schema_version=str(sv), profile_version=prof_ver,
                                errors=errors, gaps=gaps, warnings=warnings)

    domains: set[str] = set()
    seen_ids: dict[str, tuple[int, str]] = {}
    seen_nodes: dict[str, dict[str, Any]] = {}
    seen_sketch_normals: dict[str, list[float]] = {}
    seen_mate = False

    for idx, node in enumerate(nodes):
        npath = f"$.nodes[{idx}]"
        if not isinstance(node, dict):
            _add(errors, code="CROSSCAD_PROFILE_INVALID", path=npath, message="Node must be a JSON object.")
            continue

        nid = node.get("id")
        if not isinstance(nid, str) or not NODE_ID_RE.match(nid):
            _add(errors, code="INVALID_NODE_ID", path=f"{npath}.id", node_id=str(nid) if nid else None,
                 message=f"Node id {nid!r} must match ^[a-z][a-z0-9_]{{0,27}}$.")
            nid_ok = None
        elif nid in seen_ids:
            _add(errors, code="INVALID_NODE_ID", path=f"{npath}.id", node_id=nid,
                 message=f"Duplicate node id '{nid}'.")
            nid_ok = nid
        else:
            nid_ok = nid

        # Layer 1 ban on topology selectors
        ntype = node.get("type")
        for bad_key in FORBIDDEN_TOPOLOGY_KEYS:
            if bad_key in node:
                _add(errors, code="TOPOLOGY_INDEX_IN_EXCHANGE", path=f"{npath}.{bad_key}", node_id=nid_ok,
                     message=f"Layer 1 exchange graph forbids topology selector '{bad_key}'.")

        # Node-level unresolved anchor flag (spec/EXCHANGE_PROFILE.md §5.3)
        if node.get("anchor_unresolved") is True:
            _add(
                gaps,
                code="ANCHOR_UNRESOLVED",
                path=f"{npath}.anchor_unresolved",
                node_id=nid_ok,
                message="Node marked anchor_unresolved=true.",
            )

        if ntype not in by_type:
            _add(errors, code="UNKNOWN_NODE_TYPE", path=f"{npath}.type", node_id=nid_ok,
                 message=f"Node type {ntype!r} is not registered in Profile {prof_ver}.")
            if nid_ok:
                seen_ids[nid_ok] = (idx, str(ntype))
            continue

        domain = by_type[ntype]["domain"]
        domains.add(domain)

        # Assembly ordering: all components before mates
        if ntype == "mate":
            seen_mate = True
        elif ntype == "component" and seen_mate:
            _add(errors, code="COMPONENT_AFTER_MATE", path=npath, node_id=nid_ok,
                 message="All component nodes must precede mate nodes.")

        # Sketch frame check & Profile 1.4 arc driving_radius / ref.attach checks
        if ntype == "sketch":
            sk_normal = _check_frame(node.get("frame"), f"{npath}.frame", nid_ok, frame_tol, errors)
            if nid_ok and sk_normal is not None:
                seen_sketch_normals[nid_ok] = sk_normal

            if isinstance(node.get("profile"), list):
                for pidx, prim in enumerate(node["profile"]):
                    if not isinstance(prim, dict):
                        continue
                    pk = prim.get("kind")
                    has_v14_arc_key = (
                        any(k in prim for k in ("driving_radius", "lock_center", "lock_angles"))
                        or (pk == "arc" and "radius" in prim)
                    )
                    if not has_v14_arc_key:
                        continue
                    ppath = f"{npath}.profile[{pidx}]"
                    if prof_key != "1.4":
                        _add(errors, code="CROSSCAD_PROFILE_INVALID", path=ppath, node_id=nid_ok,
                             message="Arc driving_radius / lock_center / lock_angles / arc.radius require crosscad-ir/1.4.")
                        continue
                    if pk not in ("arc", "arc_3point"):
                        _add(errors, code="CROSSCAD_PROFILE_INVALID", path=ppath, node_id=nid_ok,
                             message=f"driving_radius / lock_center / lock_angles only apply to 'arc' or 'arc_3point' (got {pk!r}).")
                        continue
                    for bkey in ("driving_radius", "lock_center", "lock_angles"):
                        if bkey in prim and not isinstance(prim[bkey], bool):
                            _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{ppath}.{bkey}", node_id=nid_ok,
                                 message=f"{pk}.{bkey} must be a boolean.")
                    if pk == "arc_3point":
                        aerr, _ = _arc_3point_params(prim)
                        if aerr:
                            _add(errors, code="CROSSCAD_PROFILE_INVALID", path=ppath, node_id=nid_ok, message=aerr)
                    elif pk == "arc" and "radius" in prim:
                        rad = prim.get("radius")
                        coords = [prim.get(k) for k in ("cx", "cy", "x1", "y1", "x2", "y2")]
                        if not is_finite_number(rad) or float(rad) <= 0.0:
                            _add(errors, code="INVALID_NUMBER", path=f"{ppath}.radius", node_id=nid_ok,
                                 message="arc.radius must be a positive finite number (meters).")
                        elif all(is_finite_number(v) for v in coords):
                            cx_a, cy_a, x1, y1, x2, y2 = (float(v) for v in coords)
                            r1 = math.hypot(x1 - cx_a, y1 - cy_a)
                            r2 = math.hypot(x2 - cx_a, y2 - cy_a)
                            if abs(float(rad) - r1) > 1e-6 or abs(float(rad) - r2) > 1e-6:
                                _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{ppath}.radius", node_id=nid_ok,
                                     message=f"arc.radius ({rad}) disagrees with endpoint radii (r1={r1:.8f}, r2={r2:.8f}, tol=1e-6).")

            sk_ref_obj = node.get("ref")
            if isinstance(sk_ref_obj, dict) and "attach" in sk_ref_obj:
                apath = f"{npath}.ref.attach"
                if prof_key != "1.4":
                    _add(errors, code="CROSSCAD_PROFILE_INVALID", path=apath, node_id=nid_ok,
                         message="sketch.ref.attach requires crosscad-ir/1.4.")
                else:
                    for conflict_key in ("datum", "face", "plane"):
                        if conflict_key in sk_ref_obj:
                            _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.ref.{conflict_key}", node_id=nid_ok,
                                 message=f"sketch.ref.attach cannot be combined with '{conflict_key}'.")
                    att = sk_ref_obj.get("attach")
                    if not isinstance(att, dict):
                        _add(errors, code="CROSSCAD_PROFILE_INVALID", path=apath, node_id=nid_ok,
                             message="sketch.ref.attach must be an object {kind, curve, at, normal_offset?}.")
                    else:
                        akind = att.get("kind")
                        acurve = att.get("curve")
                        aat = att.get("at")
                        att_ok = True
                        if akind not in ("curve_normal", "point_on_curve"):
                            _add(errors, code="INVALID_ENUM" if akind is not None else "CROSSCAD_PROFILE_INVALID",
                                 path=f"{apath}.kind", node_id=nid_ok,
                                 message=f"sketch.ref.attach.kind must be 'curve_normal' or 'point_on_curve' (got {akind!r}).")
                            att_ok = False
                        if not isinstance(acurve, str) or not acurve:
                            _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{apath}.curve", node_id=nid_ok,
                                 message="sketch.ref.attach.curve must be a non-empty earlier node id.")
                            att_ok = False
                        elif acurve not in seen_ids:
                            _add(errors, code="FORWARD_OR_UNKNOWN_REF", path=f"{apath}.curve", node_id=nid_ok,
                                 message=f"Attach curve reference '{acurve}' is unknown or appears later.")
                            att_ok = False
                        elif seen_ids[acurve][1] not in ("sketch", "sketch_3d", "helix"):
                            _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{apath}.curve", node_id=nid_ok,
                                 message=f"sketch.ref.attach.curve '{acurve}' must reference sketch, sketch_3d, or helix (got '{seen_ids[acurve][1]}').")
                            att_ok = False
                        t_ratio: float | None = None
                        if aat == "start":
                            t_ratio = 0.0
                        elif aat == "end":
                            t_ratio = 1.0
                        elif is_finite_number(aat) and 0.0 <= float(aat) <= 1.0:
                            t_ratio = float(aat)
                        else:
                            _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{apath}.at", node_id=nid_ok,
                                 message=f"sketch.ref.attach.at must be 'start', 'end', or a finite number in [0, 1] (got {aat!r}).")
                            att_ok = False
                        n_off = 0.0
                        if "normal_offset" in att:
                            if akind == "curve_normal":
                                _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{apath}.normal_offset", node_id=nid_ok,
                                     message="sketch.ref.attach.normal_offset is forbidden for kind='curve_normal'.")
                                att_ok = False
                            elif not is_finite_number(att.get("normal_offset")):
                                _add(errors, code="INVALID_NUMBER", path=f"{apath}.normal_offset", node_id=nid_ok,
                                     message="sketch.ref.attach.normal_offset must be a finite number (meters).")
                                att_ok = False
                            else:
                                n_off = float(att["normal_offset"])
                        if att_ok and t_ratio is not None and sk_normal is not None and isinstance(acurve, str) and acurve in seen_nodes:
                            cerr, p_curve, t_curve = _eval_open_curve_node(seen_nodes[acurve], t_ratio, zero_tol)
                            if cerr:
                                _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{apath}.curve", node_id=nid_ok, message=cerr)
                            elif p_curve is not None:
                                fr_orig = [float(c) for c in node["frame"]["origin"]]
                                if akind == "curve_normal":
                                    dist = vec_norm([fr_orig[i] - p_curve[i] for i in range(3)])
                                    if dist > 1e-5:
                                        _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.frame.origin", node_id=nid_ok,
                                             message=f"curve_normal frame.origin mismatch with P(at) (dist={dist:.2e} m > 1e-5 m).")
                                    if t_curve is not None and abs(vec_dot(sk_normal, t_curve)) < 1.0 - 1e-4:
                                        _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.frame", node_id=nid_ok,
                                             message=f"curve_normal sketch normal must be collinear with +-tangent(at) (|dot|={abs(vec_dot(sk_normal, t_curve)):.6f}).")
                                elif akind == "point_on_curve":
                                    exp_orig = [p_curve[i] + n_off * sk_normal[i] for i in range(3)]
                                    dist = vec_norm([fr_orig[i] - exp_orig[i] for i in range(3)])
                                    if dist > 1e-5:
                                        _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.frame.origin", node_id=nid_ok,
                                             message=f"point_on_curve frame.origin mismatch with P(at)+normal_offset*normal (dist={dist:.2e} m > 1e-5 m).")

        # Adjacent sketch consumption
        if ntype in ADJACENT_SKETCH_CONSUMERS and node.get("sketch") is not None:
            sk_ref = node.get("sketch")
            if sk_ref not in seen_ids:
                _add(errors, code="FORWARD_OR_UNKNOWN_REF", path=f"{npath}.sketch", node_id=nid_ok,
                     message=f"Sketch reference '{sk_ref}' is unknown or appears later.")
            else:
                sk_idx, sk_type = seen_ids[sk_ref]
                if sk_type != "sketch" or sk_idx != idx - 1:
                    _add(errors, code="SKETCH_NOT_PRECEDING", path=f"{npath}.sketch", node_id=nid_ok,
                         message=f"Node '{nid_ok}' ({ntype}) must immediately follow sketch '{sk_ref}' (at index {sk_idx}, expected {idx - 1}).")
        elif isinstance(node.get("sketch"), str):
            sk_ref = node["sketch"]
            if sk_ref not in seen_ids:
                _add(errors, code="FORWARD_OR_UNKNOWN_REF", path=f"{npath}.sketch", node_id=nid_ok,
                     message=f"Sketch reference '{sk_ref}' is unknown or appears later.")
            else:
                _, sk_type = seen_ids[sk_ref]
                if ntype in ("sweep", "surface_planar") and sk_type != "sketch":
                    _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.sketch", node_id=nid_ok,
                         message=f"Node '{nid_ok}' ({ntype}) requires 'sketch' to reference a sketch node (got '{sk_type}').")
                elif ntype == "surface_sweep" and sk_type not in ("sketch", "sketch_3d"):
                    _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.sketch", node_id=nid_ok,
                         message=f"Node '{nid_ok}' (surface_sweep) requires 'sketch' to reference a sketch or sketch_3d node (got '{sk_type}').")

        # Sweep / surface_sweep path type and distinctness checks
        if ntype in ("sweep", "surface_sweep"):
            path_ref = node.get("path")
            if isinstance(path_ref, str) and path_ref in seen_ids:
                _, path_type = seen_ids[path_ref]
                if path_type not in ("sketch", "sketch_3d", "helix"):
                    _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.path", node_id=nid_ok,
                         message=f"Node '{nid_ok}' ({ntype}) requires 'path' to reference a sketch, sketch_3d, or helix node (got '{path_type}').")
            if isinstance(node.get("sketch"), str) and isinstance(path_ref, str) and node["sketch"] == path_ref:
                _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.path", node_id=nid_ok,
                     message=f"Node '{nid_ok}' ({ntype}) requires 'sketch' and 'path' to reference distinct nodes (both '{path_ref}').")

        if ntype == "extrude":
            has_end = "end" in node and node.get("end") is not None
            has_end_cond = "end_condition" in node and node.get("end_condition") is not None
            end_val = node.get("end")
            end_cond_val = node.get("end_condition")
            if has_end and end_val not in EXTRUDE_END_CONDITIONS:
                _add(
                    errors,
                    code="INVALID_ENUM",
                    path=f"{npath}.end",
                    node_id=nid_ok,
                    message=f"extrude.end must be one of {sorted(EXTRUDE_END_CONDITIONS)} (got {end_val!r}).",
                )
            if has_end_cond:
                if prof_key in ("1.3", "1.4"):
                    _add(
                        errors,
                        code="CROSSCAD_PROFILE_INVALID",
                        path=f"{npath}.end_condition",
                        node_id=nid_ok,
                        message=f"Profile {prof_key} extrude forbids legacy alias 'end_condition'; use canonical 'end' (or run crosscad-ir normalize --target {prof_key}).",
                    )
                if end_cond_val not in EXTRUDE_END_CONDITIONS:
                    _add(
                        errors,
                        code="INVALID_ENUM",
                        path=f"{npath}.end_condition",
                        node_id=nid_ok,
                        message=f"extrude.end_condition must be one of {sorted(EXTRUDE_END_CONDITIONS)} (got {end_cond_val!r}).",
                    )
                elif has_end and end_val in EXTRUDE_END_CONDITIONS and end_val != end_cond_val:
                    _add(
                        errors,
                        code="CROSSCAD_PROFILE_INVALID",
                        path=f"{npath}.end_condition",
                        node_id=nid_ok,
                        message=f"Conflicting extrude termination keys: end={end_val!r} disagrees with legacy end_condition={end_cond_val!r}.",
                    )

        if ntype == "surface_cut":
            if isinstance(node.get("surface"), str):
                surface = node["surface"]
                if surface not in seen_ids:
                    _add(errors, code="FORWARD_OR_UNKNOWN_REF", path=f"{npath}.surface", node_id=nid_ok,
                         message=f"Surface '{surface}' must precede the cut.")
                elif seen_ids[surface][1] not in SURFACE_NODE_TYPES:
                    _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.surface", node_id=nid_ok,
                         message=f"Node '{surface}' does not produce a surface.")
            for bad_dir in ("flip_side", "flip"):
                if bad_dir in node:
                    _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.{bad_dir}", node_id=nid_ok,
                         message=f"surface_cut forbids '{bad_dir}' in Layer 1; use canonical side ('positive'|'negative') or run crosscad-ir normalize first.")
            side_val = node.get("side")
            if side_val is not None and side_val not in ("positive", "negative"):
                _add(errors, code="INVALID_ENUM", path=f"{npath}.side", node_id=nid_ok,
                     message=f"surface_cut.side must be 'positive' or 'negative' (got {side_val!r}).")

        if ntype == "var_fillet":
            if "radii" in node:
                _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.radii", node_id=nid_ok,
                     message="var_fillet forbids 'radii' in Layer 1 (conflicts with SW Layer 0 float[]); use 'control_points' or 'start_radius'+'end_radius', or run crosscad-ir normalize first.")
            edges_val = node.get("edges")
            if not isinstance(edges_val, list) or len(edges_val) == 0:
                _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.edges", node_id=nid_ok,
                     message="var_fillet requires a non-empty 'edges' geometric anchor array.")
            has_cp = "control_points" in node
            has_ends = ("start_radius" in node) or ("end_radius" in node)
            if has_cp and has_ends:
                _add(errors, code="CROSSCAD_PROFILE_INVALID", path=npath, node_id=nid_ok,
                     message="var_fillet forbids mixing 'control_points' with 'start_radius'/'end_radius'; pick exactly one form.")

        if ntype == "draft":
            np_val = node.get("neutral_plane")
            if not isinstance(np_val, dict):
                _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.neutral_plane", node_id=nid_ok,
                     message="draft.neutral_plane must be a datum object or planar face anchor.")
            elif "datum" in np_val and "near" in np_val:
                _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.neutral_plane", node_id=nid_ok,
                     message="draft.neutral_plane cannot mix 'datum' and face anchor 'near'.")
            elif "datum" in np_val:
                if np_val.get("datum") not in ("front", "top", "right"):
                    _add(errors, code="INVALID_ENUM", path=f"{npath}.neutral_plane.datum", node_id=nid_ok,
                         message=f"draft.neutral_plane.datum must be one of ['front', 'top', 'right'] (got {np_val.get('datum')!r}).")
                if "offset" in np_val and not is_finite_number(np_val.get("offset")):
                    _add(errors, code="INVALID_NUMBER", path=f"{npath}.neutral_plane.offset", node_id=nid_ok,
                         message="draft.neutral_plane.offset must be a finite number (meters).")
            else:
                _check_anchor(np_val, f"{npath}.neutral_plane", nid_ok, zero_tol, errors, gaps)
                if not is_vec3(np_val.get("near")):
                    _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.neutral_plane.near", node_id=nid_ok,
                         message="draft.neutral_plane face anchor requires finite 3D 'near'.")
                if np_val.get("kind") != "plane":
                    _add(errors, code="INVALID_ENUM", path=f"{npath}.neutral_plane.kind", node_id=nid_ok,
                         message=f"draft.neutral_plane face anchor requires kind='plane' (got {np_val.get('kind')!r}).")
            _check_unit_vec3(node.get("pull_direction"), f"{npath}.pull_direction", nid_ok, frame_tol, errors, "draft.pull_direction")
            ang = node.get("angle")
            if not is_finite_number(ang) or not (0.0 < float(ang) < (math.pi / 2.0)):
                _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.angle", node_id=nid_ok,
                     message=f"draft.angle must be finite radians strictly in (0, pi/2) (got {ang!r}); negate pull_direction to reverse taper.")
            faces_val = node.get("faces")
            if not isinstance(faces_val, list) or len(faces_val) == 0:
                _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.faces", node_id=nid_ok,
                     message="draft requires a non-empty 'faces' geometric anchor array.")

        if ntype == "hole":
            if prof_key != "1.4":
                for v14_key in ("points", "thread"):
                    if v14_key in node:
                        _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.{v14_key}", node_id=nid_ok,
                             message=f"hole.{v14_key} requires crosscad-ir/1.4.")
            if "point" in node and "points" in node:
                _add(errors, code="CROSSCAD_PROFILE_INVALID", path=npath, node_id=nid_ok,
                     message="hole forbids combining 'point' and 'points'; use exactly one.")
            if prof_key == "1.4" and "points" in node:
                pts = node.get("points")
                if not isinstance(pts, list) or len(pts) == 0:
                    _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.points", node_id=nid_ok,
                         message="hole.points must be a non-empty array of finite 3D points.")
                else:
                    valid_pts: list[list[float]] = []
                    for pidx, pt in enumerate(pts):
                        if not is_vec3(pt):
                            _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.points[{pidx}]", node_id=nid_ok,
                                 message="Each hole.points entry must be a finite 3D vector [x, y, z].")
                        else:
                            valid_pts.append([float(pt[0]), float(pt[1]), float(pt[2])])
                    for i in range(len(valid_pts)):
                        for j in range(i + 1, len(valid_pts)):
                            if vec_norm([valid_pts[j][k] - valid_pts[i][k] for k in range(3)]) <= 1e-6:
                                _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.points[{j}]", node_id=nid_ok,
                                     message=f"Duplicate hole.points entry at index {j} (within 1e-6 m of index {i}).")
                    axis_v = node.get("axis")
                    if len(valid_pts) >= 2 and is_vec3(axis_v) and vec_norm(axis_v) > zero_tol:
                        an = vec_norm(axis_v)
                        u_axis = [float(c) / an for c in axis_v]
                        p0 = valid_pts[0]
                        for pidx, pt in enumerate(valid_pts[1:], start=1):
                            off = abs(vec_dot([pt[k] - p0[k] for k in range(3)], u_axis))
                            if off > 1e-5:
                                _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.points[{pidx}]", node_id=nid_ok,
                                     message=f"hole.points must be coplanar orthogonal to hole.axis (offset={off:.2e} m > 1e-5 m).")
            if prof_key == "1.4" and "thread" in node:
                th = node.get("thread")
                tpath = f"{npath}.thread"
                if not isinstance(th, dict):
                    _add(errors, code="CROSSCAD_PROFILE_INVALID", path=tpath, node_id=nid_ok,
                         message="hole.thread must be an object.")
                else:
                    if not (isinstance(th.get("designation"), str) and th["designation"].strip()):
                        _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{tpath}.designation", node_id=nid_ok,
                             message="hole.thread.designation must be a non-empty string.")
                    maj = th.get("major_diameter")
                    drill = node.get("diameter")
                    if not is_finite_number(maj) or float(maj) <= 0.0:
                        _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{tpath}.major_diameter", node_id=nid_ok,
                             message="hole.thread.major_diameter must be a positive finite number (meters).")
                    elif is_finite_number(drill) and float(maj) <= float(drill):
                        _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{tpath}.major_diameter", node_id=nid_ok,
                             message=f"hole.thread.major_diameter ({maj}) must exceed physical drill hole.diameter ({drill}).")
                    pit = th.get("pitch")
                    if not is_finite_number(pit) or float(pit) <= 0.0:
                        _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{tpath}.pitch", node_id=nid_ok,
                             message="hole.thread.pitch must be a positive finite number (meters).")
                    hand = th.get("handedness")
                    if hand is not None and hand not in ("right", "left"):
                        _add(errors, code="INVALID_ENUM", path=f"{tpath}.handedness", node_id=nid_ok,
                             message=f"hole.thread.handedness must be 'right' or 'left' (got {hand!r}).")
                    t_thru = th.get("through_thread")
                    if t_thru is not None and not isinstance(t_thru, bool):
                        _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{tpath}.through_thread", node_id=nid_ok,
                             message="hole.thread.through_thread must be a boolean.")
                    elif t_thru is True:
                        if "depth" in th:
                            _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{tpath}.depth", node_id=nid_ok,
                                 message="hole.thread cannot specify both through_thread=true and depth.")
                        if node.get("through") is not True:
                            _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{tpath}.through_thread", node_id=nid_ok,
                                 message="hole.thread.through_thread=true requires hole.through=true.")
                    else:
                        t_dep = th.get("depth")
                        if not is_finite_number(t_dep) or float(t_dep) <= 0.0:
                            _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{tpath}.depth", node_id=nid_ok,
                                 message="Blind hole.thread requires positive finite 'depth' (meters).")
                        elif node.get("through") is not True and is_finite_number(node.get("depth")) and float(t_dep) > float(node["depth"]) + 1e-9:
                            _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{tpath}.depth", node_id=nid_ok,
                                 message=f"hole.thread.depth ({t_dep}) cannot exceed hole.depth ({node['depth']}).")

        if ntype == "cosmetic_thread":
            pl = node.get("placement")
            if pl not in ("external", "internal"):
                _add(errors, code="INVALID_ENUM" if pl is not None else "CROSSCAD_PROFILE_INVALID",
                     path=f"{npath}.placement", node_id=nid_ok,
                     message=f"cosmetic_thread.placement must be 'external' or 'internal' (got {pl!r}).")
            face_val = node.get("face")
            if not isinstance(face_val, dict):
                _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.face", node_id=nid_ok,
                     message="cosmetic_thread.face must be a cylindrical face anchor object.")
            else:
                if not is_vec3(face_val.get("near")):
                    _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.face.near", node_id=nid_ok,
                         message="cosmetic_thread.face requires finite 3D 'near'.")
                if face_val.get("kind") != "cylinder":
                    _add(errors, code="INVALID_ENUM", path=f"{npath}.face.kind", node_id=nid_ok,
                         message=f"cosmetic_thread.face requires kind='cylinder' (got {face_val.get('kind')!r}).")
            if not (isinstance(node.get("designation"), str) and node["designation"].strip()):
                _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.designation", node_id=nid_ok,
                     message="cosmetic_thread.designation must be a non-empty string.")
            maj = node.get("major_diameter")
            if not is_finite_number(maj) or float(maj) <= 0.0:
                _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.major_diameter", node_id=nid_ok,
                     message="cosmetic_thread.major_diameter must be a positive finite number (meters).")
            if "minor_diameter" in node:
                mn = node.get("minor_diameter")
                if not is_finite_number(mn) or float(mn) <= 0.0:
                    _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.minor_diameter", node_id=nid_ok,
                         message="cosmetic_thread.minor_diameter must be a positive finite number (meters).")
                elif is_finite_number(maj) and float(mn) >= float(maj):
                    _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.minor_diameter", node_id=nid_ok,
                         message=f"cosmetic_thread.minor_diameter ({mn}) must be strictly less than major_diameter ({maj}).")
            pit = node.get("pitch")
            if not is_finite_number(pit) or float(pit) <= 0.0:
                _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.pitch", node_id=nid_ok,
                     message="cosmetic_thread.pitch must be a positive finite number (meters).")
            hand = node.get("handedness")
            if hand is not None and hand not in ("right", "left"):
                _add(errors, code="INVALID_ENUM", path=f"{npath}.handedness", node_id=nid_ok,
                     message=f"cosmetic_thread.handedness must be 'right' or 'left' (got {hand!r}).")
            sf = node.get("start_face")
            if sf is not None:
                if not isinstance(sf, dict):
                    _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.start_face", node_id=nid_ok,
                         message="cosmetic_thread.start_face must be a planar face anchor object.")
                else:
                    if not is_vec3(sf.get("near")):
                        _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.start_face.near", node_id=nid_ok,
                             message="cosmetic_thread.start_face requires finite 3D 'near'.")
                    if sf.get("kind") != "plane":
                        _add(errors, code="INVALID_ENUM", path=f"{npath}.start_face.kind", node_id=nid_ok,
                             message=f"cosmetic_thread.start_face requires kind='plane' (got {sf.get('kind')!r}).")
            ct_thru = node.get("through")
            if ct_thru is not None and not isinstance(ct_thru, bool):
                _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.through", node_id=nid_ok,
                     message="cosmetic_thread.through must be a boolean.")
            elif ct_thru is True:
                if "depth" in node:
                    _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.depth", node_id=nid_ok,
                         message="cosmetic_thread cannot specify both through=true and depth.")
            else:
                dep = node.get("depth")
                if not is_finite_number(dep) or float(dep) <= 0.0:
                    _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.depth", node_id=nid_ok,
                         message="Blind cosmetic_thread requires positive finite 'depth' (meters) or through=true.")
                if sf is None:
                    _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.start_face", node_id=nid_ok,
                         message="Blind cosmetic_thread requires planar 'start_face' anchor to lock axial start edge.")

        if ntype == "rib":
            tside = node.get("thickness_side")
            if node.get("symmetric") is True and tside in ("side1", "side2"):
                _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.thickness_side", node_id=nid_ok,
                     message="rib cannot combine symmetric=true with single-sided thickness_side.")
            if tside is not None and tside not in ("both", "side1", "side2"):
                _add(errors, code="INVALID_ENUM", path=f"{npath}.thickness_side", node_id=nid_ok,
                     message=f"rib.thickness_side must be one of ['both', 'side1', 'side2'] (got {tside!r}).")
            if prof_key in ("1.3", "1.4"):
                for bad_rib_key in ("mode", "flip_material"):
                    if bad_rib_key in node:
                        _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.{bad_rib_key}", node_id=nid_ok,
                             message=f"Profile {prof_key} rib forbids '{bad_rib_key}'; use explicit direction + material_direction (or run crosscad-ir normalize --target {prof_key}).")
                rdir = node.get("direction")
                if rdir not in ("normal_to_sketch", "parallel_to_sketch"):
                    _add(errors, code="CROSSCAD_PROFILE_INVALID" if rdir is None else "INVALID_ENUM",
                         path=f"{npath}.direction", node_id=nid_ok,
                         message=f"Profile {prof_key} rib requires direction in ['normal_to_sketch', 'parallel_to_sketch'] (got {rdir!r}).")
                eff_tside = tside if tside is not None else "both"
                sk_ref = node.get("sketch")
                sk_n = seen_sketch_normals.get(sk_ref) if isinstance(sk_ref, str) else None
                mdir = None
                if "material_direction" in node:
                    mdir = _check_unit_vec3(
                        node.get("material_direction"), f"{npath}.material_direction", nid_ok, frame_tol, errors, "rib.material_direction"
                    )
                tdir = None
                if "thickness_direction" in node:
                    tdir = _check_unit_vec3(
                        node.get("thickness_direction"), f"{npath}.thickness_direction", nid_ok, frame_tol, errors, "rib.thickness_direction"
                    )
                    if eff_tside == "both":
                        _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.thickness_direction", node_id=nid_ok,
                             message="rib.thickness_direction is forbidden when thickness_side='both'.")
                if rdir == "parallel_to_sketch":
                    if "material_direction" not in node:
                        _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.material_direction", node_id=nid_ok,
                             message="Profile 1.3 rib with direction='parallel_to_sketch' requires unit vector 'material_direction'.")
                    elif mdir is not None and sk_n is not None and abs(vec_dot(mdir, sk_n)) > 1e-4:
                        _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.material_direction", node_id=nid_ok,
                             message=f"parallel_to_sketch rib.material_direction must lie in sketch plane (|dot(v, n_sk)|={abs(vec_dot(mdir, sk_n)):.6f} > 1e-4).")
                    if tdir is not None and sk_n is not None and eff_tside in ("side1", "side2"):
                        want_n = sk_n if eff_tside == "side1" else [-c for c in sk_n]
                        if vec_dot(tdir, want_n) < 1.0 - 1e-4:
                            _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.thickness_direction", node_id=nid_ok,
                                 message=f"parallel_to_sketch rib.thickness_direction disagrees with {eff_tside} ({'+sketch_normal' if eff_tside == 'side1' else '-sketch_normal'}).")
                elif rdir == "normal_to_sketch":
                    if mdir is not None and sk_n is not None and abs(vec_dot(mdir, sk_n)) < 1.0 - 1e-4:
                        _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.material_direction", node_id=nid_ok,
                             message=f"normal_to_sketch rib.material_direction must be collinear with +-sketch_normal (|dot(v, n_sk)|={abs(vec_dot(mdir, sk_n)):.6f}).")
                    if eff_tside in ("side1", "side2"):
                        if "thickness_direction" not in node:
                            _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.thickness_direction", node_id=nid_ok,
                                 message="Profile 1.3 normal_to_sketch rib with single-sided thickness_side requires in-plane unit vector 'thickness_direction'.")
                        elif tdir is not None and sk_n is not None and abs(vec_dot(tdir, sk_n)) > 1e-4:
                            _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.thickness_direction", node_id=nid_ok,
                                 message=f"normal_to_sketch rib.thickness_direction must lie in sketch plane (|dot(v, n_sk)|={abs(vec_dot(tdir, sk_n)):.6f} > 1e-4).")

        if ntype == "edge_flange":
            bpos = node.get("bend_position")
            if bpos is not None and bpos not in ("material_inside", "material_outside", "bend_outside"):
                _add(errors, code="INVALID_ENUM", path=f"{npath}.bend_position", node_id=nid_ok,
                     message=f"edge_flange.bend_position must be one of ['material_inside', 'material_outside', 'bend_outside'] (got {bpos!r}).")
            ltype = node.get("length_type")
            if ltype is not None and ltype not in ("outer_virtual_sharp", "inner_virtual_sharp", "tangent_bend"):
                _add(errors, code="INVALID_ENUM", path=f"{npath}.length_type", node_id=nid_ok,
                     message=f"edge_flange.length_type must be one of ['outer_virtual_sharp', 'inner_virtual_sharp', 'tangent_bend'] (got {ltype!r}).")

        if ntype == "surface_offset":
            if "reversed" in node and node.get("reversed") is not None and not isinstance(node["reversed"], bool):
                _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.reversed", node_id=nid_ok,
                     message=f"surface_offset.reversed must be a boolean (got {node['reversed']!r}).")
            if "reverse" in node:
                rev_alias = node.get("reverse")
                if not isinstance(rev_alias, bool):
                    _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.reverse", node_id=nid_ok,
                         message=f"surface_offset.reverse must be a boolean (got {rev_alias!r}).")
                elif "reversed" in node and isinstance(node.get("reversed"), bool) and node["reversed"] != rev_alias:
                    _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.reverse", node_id=nid_ok,
                         message=f"Conflicting surface_offset direction keys: reversed={node['reversed']!r} disagrees with legacy reverse={rev_alias!r}.")
                elif prof_key in ("1.3", "1.4"):
                    _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.reverse", node_id=nid_ok,
                         message=f"Profile {prof_key} surface_offset forbids legacy 'reverse'; use canonical 'reversed' (or run crosscad-ir normalize --target {prof_key}).")
                else:
                    _add(warnings, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.reverse", node_id=nid_ok,
                         message="Legacy surface_offset.reverse alias detected; use canonical 'reversed' (run crosscad-ir normalize to migrate cleanly).")
            if prof_key in ("1.3", "1.4") and node.get("closed") is True:
                _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.closed", node_id=nid_ok,
                     message=f"Profile {prof_key} surface_offset represents an open offset surface sheet (closed must be false, not a closed thickened box).")

        if ntype == "thicken":
            if "side" in node and node.get("side") is not None:
                if node["side"] not in ("side1", "side2", "both"):
                    _add(errors, code="INVALID_ENUM", path=f"{npath}.side", node_id=nid_ok,
                         message=f"thicken.side must be one of ['side1', 'side2', 'both'] (got {node['side']!r}).")
            else:
                _add(
                    warnings,
                    code="THICKEN_SIDE_OMITTED",
                    path=f"{npath}.side",
                    node_id=nid_ok,
                    message="thicken omits explicit 'side'; adapter defaults diverge (Creo defaults to 'both'=2T while SW/CATIA/FreeCAD default to 'side1'=T). Always export explicit 'side'.",
                )

        if ntype in ("loft", "surface_loft", "surface_fill"):
            for ckey in _CONTINUITY_KEYS:
                if ckey in node and _requests_uncalibrated_continuity(node[ckey]):
                    _add(
                        gaps,
                        code="GAP_EXT_PRECONDITION_FAILED",
                        path=f"{npath}.{ckey}",
                        node_id=nid_ok,
                        message=f"Profile {prof_key} has not calibrated cross-CAD G1/G2 continuity on '{ntype}'; adapters must fail closed rather than silently downgrading G2 to G1.",
                    )

        if ntype == "surface_revolve":
            axis_val = node.get("axis")
            if axis_val is None:
                if prof_key in ("1.3", "1.4"):
                    _add(
                        errors,
                        code="CROSSCAD_PROFILE_INVALID",
                        path=f"{npath}.axis",
                        node_id=nid_ok,
                        message=f"Profile {prof_key} surface_revolve requires explicit 2D 'axis' {{x1, y1, x2, y2}} (omitting axis is tolerated only on legacy 1.1/1.2 graphs).",
                    )
            elif isinstance(axis_val, dict):
                coords = [axis_val.get(k) for k in ("x1", "y1", "x2", "y2")]
                if not all(is_finite_number(c) for c in coords):
                    _add(
                        errors,
                        code="CROSSCAD_PROFILE_INVALID",
                        path=f"{npath}.axis",
                        node_id=nid_ok,
                        message="surface_revolve.axis requires finite numbers {x1, y1, x2, y2} (meters).",
                    )
                elif math.hypot(float(coords[2]) - float(coords[0]), float(coords[3]) - float(coords[1])) <= zero_tol:
                    _add(
                        errors,
                        code="CROSSCAD_PROFILE_INVALID",
                        path=f"{npath}.axis",
                        node_id=nid_ok,
                        message="surface_revolve.axis endpoints (x1,y1) and (x2,y2) must not coincide.",
                    )
            else:
                _add(
                    errors,
                    code="CROSSCAD_PROFILE_INVALID",
                    path=f"{npath}.axis",
                    node_id=nid_ok,
                    message="surface_revolve.axis must be an object {x1, y1, x2, y2}.",
                )

        # Backward-only node reference fields
        for ref_field in ("path", "feature", "seed", "body"):
            ref_val = node.get(ref_field)
            if isinstance(ref_val, str) and ref_val not in seen_ids:
                _add(errors, code="FORWARD_OR_UNKNOWN_REF", path=f"{npath}.{ref_field}", node_id=nid_ok,
                     message=f"Reference '{ref_val}' in '{ref_field}' is unknown or appears later.")
        for list_field in ("profiles", "features", "surfaces", "bodies"):
            val = node.get(list_field)
            if isinstance(val, list):
                for j, item in enumerate(val):
                    if isinstance(item, str) and item not in seen_ids:
                        _add(errors, code="FORWARD_OR_UNKNOWN_REF", path=f"{npath}.{list_field}[{j}]",
                             node_id=nid_ok, message=f"Reference '{item}' is unknown or appears later.")

        # Anchors (spec/EXCHANGE_PROFILE.md §5.4)
        for edge_list_key in ("edges", "faces", "remove_faces"):
            arr = node.get(edge_list_key)
            if isinstance(arr, list):
                for j, anc in enumerate(arr):
                    _check_anchor(anc, f"{npath}.{edge_list_key}[{j}]", nid_ok, zero_tol, errors, gaps)
        if isinstance(node.get("face_sets"), list):
            for j, fset in enumerate(node["face_sets"]):
                if isinstance(fset, list):
                    for k, anc in enumerate(fset):
                        _check_anchor(anc, f"{npath}.face_sets[{j}][{k}]", nid_ok, zero_tol, errors, gaps)
        if isinstance(node.get("region_anchors"), list):
            for j, anc in enumerate(node["region_anchors"]):
                rpath = f"{npath}.region_anchors[{j}]"
                _check_anchor(anc, rpath, nid_ok, zero_tol, errors, gaps)
                if (
                    isinstance(anc, dict)
                    and anc.get("anchor_unresolved") is not True
                    and anc.get("origin_anchor_verified") is not True
                ):
                    center = anc.get("center")
                    if is_vec3(center) and vec_norm(center) <= zero_tol:
                        _add(
                            errors,
                            code="FAKE_ZERO_ANCHOR",
                            path=f"{rpath}.center",
                            node_id=nid_ok,
                            message="Anchor center=[0,0,0] rejected without origin_anchor_verified=true.",
                        )
        for single_anchor_key in ("face", "start_face", "edge", "fixed", "up_to_surface", "target_face"):
            if isinstance(node.get(single_anchor_key), dict):
                _check_anchor(node[single_anchor_key], f"{npath}.{single_anchor_key}", nid_ok, zero_tol, errors, gaps)
        for nested_parent_key in ("on", "up_to", "ref", "plane"):
            if isinstance(node.get(nested_parent_key), dict) and isinstance(node[nested_parent_key].get("face"), dict):
                _check_anchor(
                    node[nested_parent_key]["face"],
                    f"{npath}.{nested_parent_key}.face",
                    nid_ok,
                    zero_tol,
                    errors,
                    gaps,
                )
        if isinstance(node.get("sides"), list):
            for j, side_obj in enumerate(node["sides"]):
                if isinstance(side_obj, dict) and isinstance(side_obj.get("anchor"), dict):
                    _check_anchor(side_obj["anchor"], f"{npath}.sides[{j}].anchor", nid_ok, zero_tol, errors, gaps)

        # Component transform
        if ntype == "component":
            _check_transform_13(node.get("transform"), f"{npath}.transform", nid_ok, tf_tol, errors)

        if nid_ok:
            seen_ids[nid_ok] = (idx, str(ntype))
            seen_nodes[nid_ok] = node

    if len(domains) > 1:
        _add(errors, code="MIXED_VOCABULARY", path="$.nodes",
             message="Graph mixes part and assembly vocabulary nodes.")

    # Stage 1 (Schema validation): run after semantic checks so specific codes come first;
    # only append schema errors if no semantic error already covers the same path.
    covered_paths = {e["path"] for e in errors}
    schema_validator = Draft202012Validator(load_schema("crosscad-ir.schema.json"))
    for err in sorted(schema_validator.iter_errors(graph), key=lambda e: list(e.absolute_path)):
        epath = "$" + "".join(
            f"[{p}]" if isinstance(p, int) else f".{p}" for p in err.absolute_path
        )
        if epath in covered_paths or any(epath.startswith(cp) or cp.startswith(epath) for cp in covered_paths if cp != "$"):
            continue
        code = "INVALID_ENUM" if err.validator == "enum" else "CROSSCAD_PROFILE_INVALID"
        _add(errors, code=code, path=epath, message=err.message)

    return ValidationReport(
        ok=(len(errors) == 0 and len(gaps) == 0),
        schema_version=str(sv),
        profile_version=prof_ver,
        errors=errors,
        gaps=gaps,
        warnings=warnings,
    )
