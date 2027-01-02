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
        "crosscad-ir/1.5",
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
FORBIDDEN_TOPOLOGY_KEYS = (
    "face_index",
    "edge_index",
    "edge_indices",
    "edge_conditions",
    "select_all_edges",
    "region_index",
    "region_indices",
    "loop_index",
    "contour_index",
    "segment_index",
    "segment_id",
    "edge_id",
)
_REGION_ANCHOR_LAYER0_KEYS = frozenset({"loops", "owner_feature", "curve_id"})
ALLOWED_ROOT_KEYS = frozenset({
    "schema_version",
    "profile_version",
    "units",
    "document_type",
    "source_cad",
    "transfer_tier",
    "extrude_direction_basis",
    "extensions_used",
    "extensions_required",
    "extensions",
    "material",
    "nodes",
    "require_sketch_frame",
    "auto_generated",
    "status",
    "prefer_plane",
})
_BASE_NODE_KEYS = frozenset({"id", "type", "extensions", "anchor_unresolved"})
KNOWN_NODE_KEYS: dict[str, frozenset[str]] = {
    "sketch": frozenset({"frame", "profile", "ref", "sketch_mode", "constraints", "dimensions", "intent_summary"}),
    "sketch_3d": frozenset({"profile"}),
    "box": frozenset({"width", "depth", "height", "ref"}),
    "extrude": frozenset({
        "sketch", "operation", "end", "end_condition", "end2", "depth", "depth2", "reversed", "both_sides",
        "through", "merge_result", "new_body", "up_to", "up_to_surface", "offset",
        "from_offset", "from_offset_reverse", "draft_angle", "draft_outward",
        "flip_side_to_cut", "region_anchors", "thin", "thin_type", "thin_thickness", "thin_thickness2",
        "expanded_from_reference_pattern",
    }),
    "revolve": frozenset({"sketch", "operation", "axis", "axis_ref", "angle", "angle2", "reversed", "merge_result", "revolve_type"}),
    "fillet": frozenset({"radius", "edges", "face_sets", "propagate_tangent"}),
    "chamfer": frozenset({"chamfer_type", "distance", "distance2", "angle", "edges", "propagate_tangent", "flip"}),
    "hole": frozenset({
        "diameter", "depth", "through", "point", "points", "center", "axis", "on", "ref",
        "thread", "hole_type", "counterbore_diameter", "counterbore_depth",
        "countersink_diameter", "countersink_angle", "tip_angle",
    }),
    "shell": frozenset({"thickness", "remove_faces", "outward"}),
    "mirror": frozenset({"plane", "features", "bodies"}),
    "linear_pattern": frozenset({"feature", "features", "bodies", "direction", "direction2", "spacing", "spacing2", "count", "count2", "flip", "geometry_pattern"}),
    "circular_pattern": frozenset({"feature", "features", "bodies", "axis", "count", "angle_deg", "equal_spacing", "reversed", "geometry_pattern"}),
    "curve_pattern": frozenset({"curve", "feature", "features", "bodies", "count", "spacing", "equal_spacing", "align_to_seed", "alignment", "tangent_to_curve", "align_to_curve", "offset_curve", "flip", "geometry_pattern"}),
    "loft": frozenset({
        "profiles", "guide_curves", "operation", "closed", "merge_result",
        "continuity", "start_continuity", "end_continuity", "boundary_continuity",
        "tangency", "start_tangency", "end_tangency",
    }),
    "sweep": frozenset({"sketch", "circular_diameter", "path", "operation", "merge_result", "twist_angle", "orientation", "twist_ctrl", "twist_control_type"}),
    "rib": frozenset({"sketch", "thickness", "symmetric", "direction", "thickness_side", "material_direction", "thickness_direction", "mode", "flip_material"}),
    "helix": frozenset({"sketch", "defined_by", "pitch", "height", "revolutions", "start_angle", "taper_angle", "taper_outward", "clockwise", "handedness", "reverse", "reverse_direction"}),
    "sheet_metal": frozenset({"sketch", "thickness", "bend_radius", "k_factor", "relief_type", "relief_ratio", "reversed"}),
    "sketched_bend": frozenset({"sketch", "fixed", "angle", "bend_radius", "radius", "bend_position"}),
    "edge_flange": frozenset({"edge", "edges", "length", "angle", "bend_radius", "radius", "bend_position", "length_type", "frame", "profile"}),
    "hem": frozenset({"edges", "hem_type", "length", "angle", "radius", "gap", "material_inside"}),
    "surface_extrude": frozenset({"sketch", "depth", "depth2", "end", "reversed", "draft_angle", "draft_outward"}),
    "surface_loft": frozenset({
        "profiles", "guide_curves", "operation", "closed", "merge_result",
        "continuity", "start_continuity", "end_continuity", "boundary_continuity",
        "tangency", "start_tangency", "end_tangency",
    }),
    "surface_planar": frozenset({"sketch"}),
    "knit_surface": frozenset({"surfaces", "knit_tolerance", "try_form_solid", "create_solid", "gap_tolerance"}),
    "thicken": frozenset({"surface", "thickness", "side", "merge_result"}),
    "trim_surface": frozenset({"trim_tool", "surface_bodies", "pick_points", "keep", "keep_or_remove", "mutual"}),
    "mirror_body": frozenset({"plane", "bodies", "merge_solids"}),
    "combine": frozenset({"combine_type", "main_body", "tool_bodies"}),
    "move_copy_body": frozenset({"bodies", "translate", "rotate", "rot_origin", "copy", "num_copies"}),
    "component": frozenset({"source", "subassembly_graph", "subassembly_artifact", "transform", "rotation_order", "fixed", "placement"}),
    "mate": frozenset({"mate_type", "sides", "value", "alignment", "flip", "distance", "angle"}),
    "surface_revolve": frozenset({"sketch", "axis", "angle", "angle2", "reversed"}),
    "surface_sweep": frozenset({"sketch", "circular_diameter", "path", "operation", "merge_result", "twist_angle", "orientation", "twist_ctrl", "twist_control_type"}),
    "surface_offset": frozenset({"surface", "distance", "reversed", "reverse", "closed"}),
    "surface_fill": frozenset({"boundaries", "patch_boundaries", "continuity", "boundary_continuity", "tangency"}),
    "surface_cut": frozenset({"surface", "side", "flip_side", "flip"}),
    "var_fillet": frozenset({"edges", "control_points", "start_radius", "end_radius", "radii", "propagate_tangent"}),
    "draft": frozenset({"neutral_plane", "pull_direction", "angle", "faces"}),
    "cosmetic_thread": frozenset({"placement", "face", "start_face", "standard", "designation", "major_diameter", "minor_diameter", "pitch", "depth", "through", "handedness"}),
    "base_brep": frozenset({"step_file", "step_sha256", "step_units", "body_count", "frame_anchor"}),
}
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
_SKETCH_MODES = frozenset({"geometry_first", "design_intent", "hybrid", "profile_only"})
_SKETCH_CONSTRAINT_TYPES = frozenset({
    "coincident", "tangent", "horizontal", "vertical", "parallel", "perpendicular",
    "equal_length", "equal_radius", "equal", "concentric", "collinear",
    "midpoint", "point_on", "symmetric", "fix",
})
_SKETCH_DIM_TYPES = frozenset({
    "length", "radius", "diameter", "distance",
    "horizontal_distance", "vertical_distance", "line_distance", "angle",
})
_SKETCH_POINT_ROLES = frozenset({
    "whole", "start", "end", "center", "mid",
    "left_tangent", "right_tangent", "top_tangent", "bottom_tangent",
})
_INTENT_LINEAR_TOL_M = 1e-5
_INTENT_ANGLE_TOL_RAD = 1e-4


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


def _is_vec2(val: Any) -> bool:
    return isinstance(val, list) and len(val) == 2 and is_finite_number(val[0]) and is_finite_number(val[1])


def _scan_region_anchor_leaks(
    obj: Any,
    path: str,
    node_id: str | None,
    errors: list[dict[str, Any]],
    reported_kinds: set[str],
) -> bool:
    found = False
    if isinstance(obj, dict):
        for k, v in obj.items():
            kpath = f"{path}.{k}"
            if k in FORBIDDEN_TOPOLOGY_KEYS or k in _REGION_ANCHOR_LAYER0_KEYS:
                found = True
                if k not in reported_kinds:
                    reported_kinds.add(k)
                    _add(
                        errors,
                        code="TOPOLOGY_INDEX_IN_EXCHANGE",
                        path=kpath,
                        node_id=node_id,
                        message=f"Layer 1 region_anchors forbids Layer-0/topology field '{k}'.",
                    )
            if _scan_region_anchor_leaks(v, kpath, node_id, errors, reported_kinds):
                found = True
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            if _scan_region_anchor_leaks(item, f"{path}[{idx}]", node_id, errors, reported_kinds):
                found = True
    elif isinstance(obj, str) and obj.startswith("skseg:"):
        found = True
        if "skseg:*" not in reported_kinds:
            reported_kinds.add("skseg:*")
            _add(
                errors,
                code="TOPOLOGY_INDEX_IN_EXCHANGE",
                path=path,
                node_id=node_id,
                message=f"Layer 1 region_anchors forbids Layer-0 native segment id {obj!r}.",
            )
    return found


_TRIVIAL_SWEEP_TWIST_MODES = frozenset({"follow_path", "constant_normal", "keep_normal_constant", "none", ""})
_EXTRUDE_THIN_TYPES = frozenset({"one_direction", "opposite_direction", "mid_plane", "two_direction"})
_CURVE_PATTERN_ALIGNMENTS = frozenset({"parallel", "tangent_to_curve"})
_DATUM_NORMALS: dict[str, list[float]] = {
    "front": [0.0, 0.0, 1.0],
    "top": [0.0, 1.0, 0.0],
    "right": [1.0, 0.0, 0.0],
}
_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
_ORIGIN_RADIUS_KINDS = frozenset({"cylinder", "circle", "cone", "sphere"})
_ORIGIN_AXIS_AND_RADIUS_KINDS = frozenset({"cylinder", "circle", "cone"})


def _check_anchor(
    anchor: Any,
    path: str,
    node_id: str | None,
    zero_tol: float,
    errors: list[dict[str, Any]],
    gaps: list[dict[str, Any]],
    *,
    frame_tol: float = 1e-6,
    allow_v15_edge_fields: bool = False,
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
    if "full_loop" in anchor and anchor.get("full_loop") is not None:
        if not allow_v15_edge_fields:
            _add(
                errors,
                code="CROSSCAD_PROFILE_INVALID",
                path=f"{path}.full_loop",
                node_id=node_id,
                message="edgeAnchor.full_loop requires crosscad-ir/1.5.",
            )
        elif not isinstance(anchor.get("full_loop"), bool):
            _add(
                errors,
                code="CROSSCAD_PROFILE_INVALID",
                path=f"{path}.full_loop",
                node_id=node_id,
                message="edgeAnchor.full_loop must be a boolean.",
            )
    if "adjacent_normals" in anchor and anchor.get("adjacent_normals") is not None:
        ans = anchor.get("adjacent_normals")
        if not isinstance(ans, list) or not (1 <= len(ans) <= 2):
            _add(
                errors,
                code="CROSSCAD_PROFILE_INVALID",
                path=f"{path}.adjacent_normals",
                node_id=node_id,
                message="edgeAnchor.adjacent_normals must contain 1 or 2 unit 3D normal vectors.",
            )
        else:
            for nidx, nvec in enumerate(ans):
                _check_unit_vec3(
                    nvec,
                    f"{path}.adjacent_normals[{nidx}]",
                    node_id,
                    frame_tol,
                    errors,
                    f"edgeAnchor.adjacent_normals[{nidx}]",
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
    if "axis_point" in anchor and anchor.get("axis_point") is not None:
        if not is_vec3(anchor.get("axis_point")):
            _add(
                errors,
                code="CROSSCAD_PROFILE_INVALID",
                path=f"{path}.axis_point",
                node_id=node_id,
                message="faceAnchor.axis_point must be a finite 3D vector [x, y, z].",
            )
    if "origin_anchor_verified" in anchor and anchor.get("origin_anchor_verified") is not None:
        if not isinstance(anchor.get("origin_anchor_verified"), bool):
            _add(
                errors,
                code="CROSSCAD_PROFILE_INVALID",
                path=f"{path}.origin_anchor_verified",
                node_id=node_id,
                message="origin_anchor_verified must be a boolean.",
            )
    near = anchor.get("near")
    if is_vec3(near) and vec_norm(near) <= zero_tol:
        if anchor.get("origin_anchor_verified") is not True:
            _add(
                errors,
                code="FAKE_ZERO_ANCHOR",
                path=f"{path}.near",
                node_id=node_id,
                message="Anchor near=[0,0,0] rejected without origin_anchor_verified=true.",
            )
            return
        akind = anchor.get("kind")
        if not isinstance(akind, str) or not akind.strip():
            _add(
                errors,
                code="CROSSCAD_PROFILE_INVALID",
                path=f"{path}.kind",
                node_id=node_id,
                message="Zero-origin anchor with origin_anchor_verified=true requires explicit non-empty 'kind'.",
            )
            return
        has_dir = "dir" in anchor and anchor.get("dir") is not None
        if has_dir:
            _check_unit_vec3(anchor.get("dir"), f"{path}.dir", node_id, frame_tol, errors, f"{akind} anchor dir")
        if akind == "datum_plane" and not has_dir:
            _add(
                errors,
                code="CROSSCAD_PROFILE_INVALID",
                path=f"{path}.dir",
                node_id=node_id,
                message="Zero-origin datum_plane anchor requires explicit unit normal 'dir'.",
            )
        if akind in _ORIGIN_RADIUS_KINDS:
            rad = anchor.get("radius")
            if not is_finite_number(rad) or float(rad) <= 0.0:
                _add(
                    errors,
                    code="CROSSCAD_PROFILE_INVALID",
                    path=f"{path}.radius",
                    node_id=node_id,
                    message=f"Zero-origin '{akind}' anchor requires positive finite 'radius' (meters).",
                )
        if akind in _ORIGIN_AXIS_AND_RADIUS_KINDS and not has_dir:
            _add(
                errors,
                code="CROSSCAD_PROFILE_INVALID",
                path=f"{path}.dir",
                node_id=node_id,
                message=f"Zero-origin '{akind}' anchor requires explicit unit axis vector 'dir'.",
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


def _prim_line_geom(prim: dict[str, Any] | None) -> tuple[float, float, float, float, float, float, float] | None:
    if not isinstance(prim, dict) or prim.get("kind") != "line":
        return None
    vals = [prim.get(k) for k in ("x1", "y1", "x2", "y2")]
    if not all(is_finite_number(v) for v in vals):
        return None
    x1, y1, x2, y2 = (float(v) for v in vals)
    length = math.hypot(x2 - x1, y2 - y1)
    if length <= 1e-12:
        return None
    return x1, y1, x2, y2, (x2 - x1) / length, (y2 - y1) / length, length


def _prim_circle_geom(prim: dict[str, Any] | None) -> tuple[float, float, float, float | None] | None:
    """Return (cx, cy, radius, sweep_abs_rad_or_None) for circle/arc/arc_3point."""
    if not isinstance(prim, dict):
        return None
    pk = prim.get("kind")
    if pk == "circle":
        cx = float(prim.get("cx", 0.0)) if is_finite_number(prim.get("cx", 0.0)) else None
        cy = float(prim.get("cy", 0.0)) if is_finite_number(prim.get("cy", 0.0)) else None
        rad = None
        if is_finite_number(prim.get("diameter")) and float(prim["diameter"]) > 0.0:
            rad = 0.5 * float(prim["diameter"])
        elif is_finite_number(prim.get("radius")) and float(prim["radius"]) > 0.0:
            rad = float(prim["radius"])
        if cx is None or cy is None or rad is None:
            return None
        return cx, cy, rad, 2.0 * math.pi
    if pk == "arc":
        vals = [prim.get(k) for k in ("cx", "cy", "x1", "y1", "x2", "y2")]
        dir_v = prim.get("dir")
        if not all(is_finite_number(v) for v in vals) or dir_v not in (1, -1):
            return None
        cx, cy, x1, y1, x2, y2 = (float(v) for v in vals)
        r1 = math.hypot(x1 - cx, y1 - cy)
        r2 = math.hypot(x2 - cx, y2 - cy)
        if r1 <= 1e-12:
            return None
        rad = 0.5 * (r1 + r2)
        th1 = math.atan2(y1 - cy, x1 - cx)
        th2 = math.atan2(y2 - cy, x2 - cx)
        tau = 2.0 * math.pi
        dth = ((th2 - th1) % tau) if dir_v == 1 else ((th1 - th2) % tau)
        return cx, cy, rad, dth
    if pk == "arc_3point":
        err, params = _arc_3point_params(prim)
        if err or params is None:
            return None
        cx, cy, rad, _th1, dth, _length = params
        return cx, cy, rad, abs(dth)
    return None


def _prim_point_2d(prim: dict[str, Any] | None, role: str, *, is_origin: bool = False) -> tuple[float, float] | None:
    if is_origin:
        return (0.0, 0.0)
    if not isinstance(prim, dict):
        return None
    pk = prim.get("kind")
    if pk == "point":
        if is_finite_number(prim.get("x")) and is_finite_number(prim.get("y")):
            return (float(prim["x"]), float(prim["y"]))
        return None
    if pk == "rectangle":
        cx = float(prim.get("cx", 0.0)) if is_finite_number(prim.get("cx", 0.0)) else None
        cy = float(prim.get("cy", 0.0)) if is_finite_number(prim.get("cy", 0.0)) else None
        return (cx, cy) if (cx is not None and cy is not None and role in ("center", "whole")) else None
    if pk == "line":
        lg = _prim_line_geom(prim)
        if lg is None:
            return None
        x1, y1, x2, y2, _ux, _uy, _l = lg
        if role == "start":
            return (x1, y1)
        if role == "end":
            return (x2, y2)
        if role in ("mid", "center", "whole"):
            return (0.5 * (x1 + x2), 0.5 * (y1 + y2))
        return None
    cg = _prim_circle_geom(prim)
    if cg is not None:
        cx, cy, rad, _sw = cg
        if role in ("center", "whole"):
            return (cx, cy)
        if role == "left_tangent":
            return (cx - rad, cy)
        if role == "right_tangent":
            return (cx + rad, cy)
        if role == "top_tangent":
            return (cx, cy + rad)
        if role == "bottom_tangent":
            return (cx, cy - rad)
        if pk == "arc":
            if role == "start" and is_finite_number(prim.get("x1")) and is_finite_number(prim.get("y1")):
                return (float(prim["x1"]), float(prim["y1"]))
            if role == "end" and is_finite_number(prim.get("x2")) and is_finite_number(prim.get("y2")):
                return (float(prim["x2"]), float(prim["y2"]))
            if role == "mid":
                th1 = math.atan2(float(prim["y1"]) - cy, float(prim["x1"]) - cx)
                th2 = math.atan2(float(prim["y2"]) - cy, float(prim["x2"]) - cx)
                tau = 2.0 * math.pi
                dth = ((th2 - th1) % tau) if prim.get("dir") == 1 else -((th1 - th2) % tau)
                amid = th1 + 0.5 * dth
                return (cx + rad * math.cos(amid), cy + rad * math.sin(amid))
        elif pk == "arc_3point":
            if role == "start" and is_finite_number(prim.get("x1")) and is_finite_number(prim.get("y1")):
                return (float(prim["x1"]), float(prim["y1"]))
            if role == "end" and is_finite_number(prim.get("x2")) and is_finite_number(prim.get("y2")):
                return (float(prim["x2"]), float(prim["y2"]))
            if role == "mid" and is_finite_number(prim.get("xm")) and is_finite_number(prim.get("ym")):
                return (float(prim["xm"]), float(prim["ym"]))
    return None


def _point_to_inf_line_dist(pt: tuple[float, float], lg: tuple[float, float, float, float, float, float, float]) -> float:
    x1, y1, _x2, _y2, ux, uy, _l = lg
    return abs((pt[0] - x1) * uy - (pt[1] - y1) * ux)


def _check_sketch_design_intent(
    node: dict[str, Any],
    npath: str,
    nid_ok: str | None,
    errors: list[dict[str, Any]],
    warnings: list[dict[str, Any]],
    *,
    allow_virtual_sharp: bool = False,
) -> None:
    profile = node.get("profile") if isinstance(node.get("profile"), list) else []
    has_eid = any(isinstance(p, dict) and "eid" in p for p in profile)
    has_mode = "sketch_mode" in node
    has_constrs = "constraints" in node
    has_dims = "dimensions" in node
    has_summary = "intent_summary" in node
    if not (has_eid or has_mode or has_constrs or has_dims or has_summary):
        return

    # 1. Validate profile[i].eid uniqueness & pattern
    profile_by_eid: dict[str, tuple[int, dict[str, Any]]] = {}
    for pidx, prim in enumerate(profile):
        if not isinstance(prim, dict) or "eid" not in prim:
            continue
        eid = prim.get("eid")
        if not isinstance(eid, str) or not NODE_ID_RE.match(eid):
            _add(
                errors,
                code="CROSSCAD_PROFILE_INVALID",
                path=f"{npath}.profile[{pidx}].eid",
                node_id=nid_ok,
                message=f"Sketch entity eid {eid!r} must match ^[a-z][a-z0-9_]{{0,27}}$.",
            )
        elif eid in profile_by_eid:
            _add(
                errors,
                code="CROSSCAD_PROFILE_INVALID",
                path=f"{npath}.profile[{pidx}].eid",
                node_id=nid_ok,
                message=f"Duplicate sketch entity eid '{eid}' in sketch '{nid_ok}'.",
            )
        else:
            profile_by_eid[eid] = (pidx, prim)

    # 2. Validate sketch_mode
    if has_mode and node.get("sketch_mode") not in _SKETCH_MODES:
        _add(
            errors,
            code="INVALID_ENUM",
            path=f"{npath}.sketch_mode",
            node_id=nid_ok,
            message=f"sketch_mode must be one of {sorted(_SKETCH_MODES)} (got {node.get('sketch_mode')!r}).",
        )

    def _resolve_intent_refs(
        item: dict[str, Any],
        ipath: str,
        *,
        is_constraint: bool,
    ) -> list[tuple[bool, int | None, dict[str, Any] | None, str]] | None:
        """Return list of (is_origin, profile_idx, prim, point_role), or None on error."""
        raw_refs = item.get("refs")
        idx_keys = ("entity_index", "entity_index1", "entity_index2") if is_constraint else ("entity_index", "entity_index2")
        if raw_refs is not None:
            if not isinstance(raw_refs, list) or not (1 <= len(raw_refs) <= 3):
                _add(
                    errors,
                    code="CROSSCAD_PROFILE_INVALID",
                    path=f"{ipath}.refs",
                    node_id=nid_ok,
                    message="refs must be an array of 1 to 3 entity reference objects.",
                )
                return None
            resolved: list[tuple[bool, int | None, dict[str, Any] | None, str]] = []
            ok = True
            for ridx, r in enumerate(raw_refs):
                rpath = f"{ipath}.refs[{ridx}]"
                if not isinstance(r, dict):
                    _add(errors, code="CROSSCAD_PROFILE_INVALID", path=rpath, node_id=nid_ok,
                         message="Entity ref must be an object with 'eid' or 'virtual_sharp'.")
                    ok = False
                    continue
                if "virtual_sharp" in r:
                    if not allow_virtual_sharp:
                        _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{rpath}.virtual_sharp", node_id=nid_ok,
                             message="sketch ref 'virtual_sharp' requires crosscad-ir/1.5.")
                        ok = False
                        continue
                    if "eid" in r:
                        _add(errors, code="CROSSCAD_PROFILE_INVALID", path=rpath, node_id=nid_ok,
                             message="sketch ref cannot combine 'virtual_sharp' and 'eid'.")
                        ok = False
                        continue
                    vs = r.get("virtual_sharp")
                    if not isinstance(vs, dict) or set(vs.keys()) != {"eid1", "eid2"}:
                        _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{rpath}.virtual_sharp", node_id=nid_ok,
                             message="virtual_sharp must be an object with exact keys {'eid1', 'eid2'}.")
                        ok = False
                        continue
                    eid1, eid2 = vs.get("eid1"), vs.get("eid2")
                    if not isinstance(eid1, str) or not isinstance(eid2, str):
                        _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{rpath}.virtual_sharp", node_id=nid_ok,
                             message="virtual_sharp eid1 and eid2 must be strings.")
                        ok = False
                        continue
                    if eid1 == eid2:
                        _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{rpath}.virtual_sharp", node_id=nid_ok,
                             message=f"virtual_sharp requires two distinct line eids (both '{eid1}').")
                        ok = False
                        continue
                    if eid1 not in profile_by_eid or eid2 not in profile_by_eid:
                        missing = eid1 if eid1 not in profile_by_eid else eid2
                        _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{rpath}.virtual_sharp", node_id=nid_ok,
                             message=f"virtual_sharp references unknown eid '{missing}'.")
                        ok = False
                        continue
                    l1 = _prim_line_geom(profile_by_eid[eid1][1])
                    l2 = _prim_line_geom(profile_by_eid[eid2][1])
                    if l1 is None or l2 is None:
                        _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{rpath}.virtual_sharp", node_id=nid_ok,
                             message=f"virtual_sharp requires two valid non-degenerate line entities ('{eid1}', '{eid2}').")
                        ok = False
                        continue
                    x1, y1, _x1b, _y1b, u1x, u1y, _len1 = l1
                    x2, y2, _x2b, _y2b, u2x, u2y, _len2 = l2
                    denom = u1x * u2y - u1y * u2x
                    if abs(denom) <= _INTENT_ANGLE_TOL_RAD:
                        _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{rpath}.virtual_sharp", node_id=nid_ok,
                             message=f"virtual_sharp lines '{eid1}' and '{eid2}' are parallel/near-parallel (|sin(theta)|={abs(denom):.2e} <= 1e-4).")
                        ok = False
                        continue
                    dx, dy = x2 - x1, y2 - y1
                    t = (dx * u2y - dy * u2x) / denom
                    vx, vy = x1 + t * u1x, y1 + t * u1y
                    resolved.append((False, None, {"kind": "point", "x": vx, "y": vy}, "center"))
                    continue
                if not isinstance(r.get("eid"), str):
                    _add(errors, code="CROSSCAD_PROFILE_INVALID", path=rpath, node_id=nid_ok,
                         message="Entity ref requires string 'eid'.")
                    ok = False
                    continue
                reid = r["eid"]
                role = r.get("point", "whole")
                if role not in _SKETCH_POINT_ROLES:
                    _add(errors, code="INVALID_ENUM", path=f"{rpath}.point", node_id=nid_ok,
                         message=f"Unknown sketch point role {role!r}; allowed: {sorted(_SKETCH_POINT_ROLES)}.")
                    ok = False
                    continue
                if reid == "@origin":
                    resolved.append((True, None, None, "center"))
                elif reid in profile_by_eid:
                    p_i, p_obj = profile_by_eid[reid]
                    resolved.append((False, p_i, p_obj, str(role)))
                else:
                    _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{rpath}.eid", node_id=nid_ok,
                         message=f"Sketch entity ref eid '{reid}' does not exist in profile[].")
                    ok = False
            if not ok:
                return None
            # Cross-check optional compatibility entity_index* fields against refs[]
            idx_checks: list[tuple[str, int]] = []
            if "entity_index" in item:
                idx_checks.append(("entity_index", 0))
            if is_constraint and "entity_index1" in item:
                idx_checks.append(("entity_index1", 0))
            if "entity_index2" in item:
                idx_checks.append(("entity_index2", 1))
            for kname, pos in idx_checks:
                ival = item.get(kname)
                if isinstance(ival, bool) or not isinstance(ival, int) or not (0 <= ival < len(profile)):
                    _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{ipath}.{kname}", node_id=nid_ok,
                         message=f"{kname} must be an integer in [0, {len(profile) - 1}] (got {ival!r}).")
                    return None
                if pos < len(resolved) and not resolved[pos][0] and resolved[pos][1] != ival:
                    _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{ipath}.{kname}", node_id=nid_ok,
                         message=f"{kname}={ival} disagrees with refs[{pos}] pointing to profile[{resolved[pos][1]}].")
                    return None
            return resolved

        # Fallback: bare entity_index* (legacy SW lowering compatibility)
        indices: list[tuple[str, int]] = []
        for kname in idx_keys:
            if kname in item and item.get(kname) is not None:
                ival = item.get(kname)
                if isinstance(ival, bool) or not isinstance(ival, int) or not (0 <= ival < len(profile)):
                    _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{ipath}.{kname}", node_id=nid_ok,
                         message=f"{kname} must be an integer in [0, {len(profile) - 1}] (got {ival!r}).")
                    return None
                indices.append((kname, ival))
        if not indices:
            _add(errors, code="CROSSCAD_PROFILE_INVALID", path=ipath, node_id=nid_ok,
                 message="Sketch constraint/dimension requires 'refs' or valid 'entity_index*'.")
            return None
        return [(False, iv, profile[iv] if isinstance(profile[iv], dict) else None, "whole") for _, iv in indices]

    # 3. Validate constraints[]
    constrs = node.get("constraints")
    if has_constrs:
        if not isinstance(constrs, list):
            _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.constraints", node_id=nid_ok,
                 message="sketch.constraints must be an array.")
            constrs = []
        for k, con in enumerate(constrs):
            cpath = f"{npath}.constraints[{k}]"
            if not isinstance(con, dict):
                _add(errors, code="CROSSCAD_PROFILE_INVALID", path=cpath, node_id=nid_ok,
                     message="Each constraint must be an object.")
                continue
            ctype = con.get("type")
            if ctype not in _SKETCH_CONSTRAINT_TYPES:
                _add(errors, code="INVALID_ENUM", path=f"{cpath}.type", node_id=nid_ok,
                     message=f"Unsupported sketch constraint type {ctype!r}; allowed: {sorted(_SKETCH_CONSTRAINT_TYPES)}.")
                continue
            resolved = _resolve_intent_refs(con, cpath, is_constraint=True)
            if resolved is None:
                continue
            has_explicit_refs = con.get("refs") is not None
            n_refs = len(resolved)
            if ctype == "fix" and n_refs != 1:
                _add(errors, code="CROSSCAD_PROFILE_INVALID", path=cpath, node_id=nid_ok,
                     message=f"Constraint 'fix' requires exactly 1 ref (got {n_refs}).")
                continue
            if ctype in ("horizontal", "vertical") and n_refs not in (1, 2):
                _add(errors, code="CROSSCAD_PROFILE_INVALID", path=cpath, node_id=nid_ok,
                     message=f"Constraint '{ctype}' requires 1 line ref or 2 point refs (got {n_refs}).")
                continue
            if ctype == "symmetric" and n_refs != 3:
                _add(errors, code="CROSSCAD_PROFILE_INVALID", path=cpath, node_id=nid_ok,
                     message=f"Constraint 'symmetric' requires exactly 3 refs [ent1, ent2, axis_line] (got {n_refs}).")
                continue
            if ctype not in ("fix", "horizontal", "vertical", "symmetric") and n_refs != 2:
                _add(errors, code="CROSSCAD_PROFILE_INVALID", path=cpath, node_id=nid_ok,
                     message=f"Constraint '{ctype}' requires exactly 2 refs (got {n_refs}).")
                continue

            # Geometry consistency checks (only skip ambiguous curve roles on legacy index-only input)
            drift_msg: str | None = None
            if ctype == "horizontal":
                if n_refs == 1:
                    lg = _prim_line_geom(resolved[0][2])
                    if lg is not None and abs(lg[3] - lg[1]) > _INTENT_LINEAR_TOL_M:
                        drift_msg = f"horizontal line |dy|={abs(lg[3] - lg[1]):.2e} m > 1e-5 m."
                else:
                    p1 = _prim_point_2d(resolved[0][2], resolved[0][3], is_origin=resolved[0][0])
                    p2 = _prim_point_2d(resolved[1][2], resolved[1][3], is_origin=resolved[1][0])
                    if p1 is not None and p2 is not None and abs(p1[1] - p2[1]) > _INTENT_LINEAR_TOL_M:
                        drift_msg = f"horizontal points |dy|={abs(p1[1] - p2[1]):.2e} m > 1e-5 m."
            elif ctype == "vertical":
                if n_refs == 1:
                    lg = _prim_line_geom(resolved[0][2])
                    if lg is not None and abs(lg[2] - lg[0]) > _INTENT_LINEAR_TOL_M:
                        drift_msg = f"vertical line |dx|={abs(lg[2] - lg[0]):.2e} m > 1e-5 m."
                else:
                    p1 = _prim_point_2d(resolved[0][2], resolved[0][3], is_origin=resolved[0][0])
                    p2 = _prim_point_2d(resolved[1][2], resolved[1][3], is_origin=resolved[1][0])
                    if p1 is not None and p2 is not None and abs(p1[0] - p2[0]) > _INTENT_LINEAR_TOL_M:
                        drift_msg = f"vertical points |dx|={abs(p1[0] - p2[0]):.2e} m > 1e-5 m."
            elif ctype == "coincident" and has_explicit_refs:
                r0, r1 = resolved[0], resolved[1]
                r0_is_pt = r0[0] or (isinstance(r0[2], dict) and r0[2].get("kind") == "point") or r0[3] != "whole"
                r1_is_pt = r1[0] or (isinstance(r1[2], dict) and r1[2].get("kind") == "point") or r1[3] != "whole"
                if r0_is_pt and r1_is_pt:
                    p1 = _prim_point_2d(r0[2], r0[3], is_origin=r0[0])
                    p2 = _prim_point_2d(r1[2], r1[3], is_origin=r1[0])
                    if p1 is not None and p2 is not None:
                        d = math.hypot(p1[0] - p2[0], p1[1] - p2[1])
                        if d > _INTENT_LINEAR_TOL_M:
                            drift_msg = f"coincident points distance={d:.2e} m > 1e-5 m."
                elif r0_is_pt != r1_is_pt:
                    pt_r, cv_r = (r0, r1) if r0_is_pt else (r1, r0)
                    pt = _prim_point_2d(pt_r[2], pt_r[3], is_origin=pt_r[0])
                    lg = _prim_line_geom(cv_r[2])
                    cg = _prim_circle_geom(cv_r[2])
                    if pt is not None and lg is not None:
                        d = _point_to_inf_line_dist(pt, lg)
                        if d > _INTENT_LINEAR_TOL_M:
                            drift_msg = f"coincident point-to-line distance={d:.2e} m > 1e-5 m."
                    elif pt is not None and cg is not None:
                        d = abs(math.hypot(pt[0] - cg[0], pt[1] - cg[1]) - cg[2])
                        if d > _INTENT_LINEAR_TOL_M:
                            drift_msg = f"coincident point-to-circle distance={d:.2e} m > 1e-5 m."
            elif ctype == "point_on" and has_explicit_refs:
                r0, r1 = resolved[0], resolved[1]
                pt = _prim_point_2d(r0[2], r0[3], is_origin=r0[0])
                lg = _prim_line_geom(r1[2])
                cg = _prim_circle_geom(r1[2])
                if pt is not None and lg is not None:
                    d = _point_to_inf_line_dist(pt, lg)
                    if d > _INTENT_LINEAR_TOL_M:
                        drift_msg = f"point_on line distance={d:.2e} m > 1e-5 m."
                elif pt is not None and cg is not None:
                    d = abs(math.hypot(pt[0] - cg[0], pt[1] - cg[1]) - cg[2])
                    if d > _INTENT_LINEAR_TOL_M:
                        drift_msg = f"point_on circle/arc distance={d:.2e} m > 1e-5 m."
            elif ctype == "midpoint" and has_explicit_refs:
                pt = _prim_point_2d(resolved[0][2], resolved[0][3], is_origin=resolved[0][0])
                lg = _prim_line_geom(resolved[1][2])
                if pt is None or lg is None:
                    pt = _prim_point_2d(resolved[1][2], resolved[1][3], is_origin=resolved[1][0])
                    lg = _prim_line_geom(resolved[0][2])
                if pt is not None and lg is not None:
                    mid = (0.5 * (lg[0] + lg[2]), 0.5 * (lg[1] + lg[3]))
                    d = math.hypot(pt[0] - mid[0], pt[1] - mid[1])
                    if d > _INTENT_LINEAR_TOL_M:
                        drift_msg = f"midpoint distance={d:.2e} m > 1e-5 m."
            elif ctype == "concentric":
                c1 = _prim_circle_geom(resolved[0][2])
                c2 = _prim_circle_geom(resolved[1][2])
                if c1 is not None and c2 is not None:
                    d = math.hypot(c1[0] - c2[0], c1[1] - c2[1])
                    if d > _INTENT_LINEAR_TOL_M:
                        drift_msg = f"concentric center distance={d:.2e} m > 1e-5 m."
            elif ctype == "equal_length":
                l1 = _prim_line_geom(resolved[0][2])
                l2 = _prim_line_geom(resolved[1][2])
                if l1 is not None and l2 is not None and abs(l1[6] - l2[6]) > _INTENT_LINEAR_TOL_M:
                    drift_msg = f"equal_length diff={abs(l1[6] - l2[6]):.2e} m > 1e-5 m."
            elif ctype == "equal_radius":
                c1 = _prim_circle_geom(resolved[0][2])
                c2 = _prim_circle_geom(resolved[1][2])
                if c1 is not None and c2 is not None and abs(c1[2] - c2[2]) > _INTENT_LINEAR_TOL_M:
                    drift_msg = f"equal_radius diff={abs(c1[2] - c2[2]):.2e} m > 1e-5 m."
            elif ctype == "equal":
                l1, l2 = _prim_line_geom(resolved[0][2]), _prim_line_geom(resolved[1][2])
                c1, c2 = _prim_circle_geom(resolved[0][2]), _prim_circle_geom(resolved[1][2])
                if l1 is not None and l2 is not None and abs(l1[6] - l2[6]) > _INTENT_LINEAR_TOL_M:
                    drift_msg = f"equal line length diff={abs(l1[6] - l2[6]):.2e} m > 1e-5 m."
                elif c1 is not None and c2 is not None and abs(c1[2] - c2[2]) > _INTENT_LINEAR_TOL_M:
                    drift_msg = f"equal radius diff={abs(c1[2] - c2[2]):.2e} m > 1e-5 m."
            elif ctype == "parallel":
                l1, l2 = _prim_line_geom(resolved[0][2]), _prim_line_geom(resolved[1][2])
                if l1 is not None and l2 is not None:
                    cross = abs(l1[4] * l2[5] - l1[5] * l2[4])
                    if cross > _INTENT_ANGLE_TOL_RAD:
                        drift_msg = f"parallel lines |sin(theta)|={cross:.2e} > 1e-4."
            elif ctype == "perpendicular":
                l1, l2 = _prim_line_geom(resolved[0][2]), _prim_line_geom(resolved[1][2])
                if l1 is not None and l2 is not None:
                    dot = abs(l1[4] * l2[4] + l1[5] * l2[5])
                    if dot > _INTENT_ANGLE_TOL_RAD:
                        drift_msg = f"perpendicular lines |cos(theta)|={dot:.2e} > 1e-4."
            elif ctype == "collinear":
                l1, l2 = _prim_line_geom(resolved[0][2]), _prim_line_geom(resolved[1][2])
                if l1 is not None and l2 is not None:
                    cross = abs(l1[4] * l2[5] - l1[5] * l2[4])
                    off = _point_to_inf_line_dist((l2[0], l2[1]), l1)
                    if cross > _INTENT_ANGLE_TOL_RAD or off > _INTENT_LINEAR_TOL_M:
                        drift_msg = f"collinear lines |sin(theta)|={cross:.2e}, offset={off:.2e} m."
            elif ctype == "tangent":
                l1, l2 = _prim_line_geom(resolved[0][2]), _prim_line_geom(resolved[1][2])
                c1, c2 = _prim_circle_geom(resolved[0][2]), _prim_circle_geom(resolved[1][2])
                if l1 is not None and c2 is not None:
                    d = abs(_point_to_inf_line_dist((c2[0], c2[1]), l1) - c2[2])
                    if d > _INTENT_LINEAR_TOL_M:
                        drift_msg = f"tangent line-circle residual={d:.2e} m > 1e-5 m."
                elif c1 is not None and l2 is not None:
                    d = abs(_point_to_inf_line_dist((c1[0], c1[1]), l2) - c1[2])
                    if d > _INTENT_LINEAR_TOL_M:
                        drift_msg = f"tangent circle-line residual={d:.2e} m > 1e-5 m."
                elif c1 is not None and c2 is not None:
                    cd = math.hypot(c1[0] - c2[0], c1[1] - c2[1])
                    d = min(abs(cd - (c1[2] + c2[2])), abs(cd - abs(c1[2] - c2[2])))
                    if d > _INTENT_LINEAR_TOL_M:
                        drift_msg = f"tangent circle-circle residual={d:.2e} m > 1e-5 m."
            elif ctype == "symmetric":
                ax = _prim_line_geom(resolved[2][2])
                p1 = _prim_point_2d(resolved[0][2], resolved[0][3], is_origin=resolved[0][0])
                p2 = _prim_point_2d(resolved[1][2], resolved[1][3], is_origin=resolved[1][0])
                if ax is not None and p1 is not None and p2 is not None:
                    vx, vy = p1[0] - ax[0], p1[1] - ax[1]
                    proj = vx * ax[4] + vy * ax[5]
                    fx, fy = ax[0] + proj * ax[4], ax[1] + proj * ax[5]
                    reflected = (2.0 * fx - p1[0], 2.0 * fy - p1[1])
                    d = math.hypot(reflected[0] - p2[0], reflected[1] - p2[1])
                    if d > _INTENT_LINEAR_TOL_M:
                        drift_msg = f"symmetric reflection residual={d:.2e} m > 1e-5 m."

            if drift_msg is not None:
                _add(errors, code="SKETCH_INTENT_DRIFT", path=cpath, node_id=nid_ok, message=drift_msg)

    # 4. Validate dimensions[]
    dims = node.get("dimensions")
    if has_dims:
        if not isinstance(dims, list):
            _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.dimensions", node_id=nid_ok,
                 message="sketch.dimensions must be an array.")
            dims = []
        for k, dim in enumerate(dims):
            dpath = f"{npath}.dimensions[{k}]"
            if not isinstance(dim, dict):
                _add(errors, code="CROSSCAD_PROFILE_INVALID", path=dpath, node_id=nid_ok,
                     message="Each dimension must be an object.")
                continue
            val = dim.get("value")
            if not is_finite_number(val) or float(val) <= 0.0:
                _add(errors, code="INVALID_NUMBER", path=f"{dpath}.value", node_id=nid_ok,
                     message=f"sketch dimension value must be a finite positive number (got {val!r}).")
                continue
            fval = float(val)
            dtype = dim.get("type")
            if dtype is not None and dtype not in _SKETCH_DIM_TYPES:
                _add(errors, code="INVALID_ENUM", path=f"{dpath}.type", node_id=nid_ok,
                     message=f"Unsupported sketch dimension type {dtype!r}; allowed: {sorted(_SKETCH_DIM_TYPES)}.")
                continue
            unit = dim.get("unit")
            if unit is not None:
                if unit not in ("m", "rad"):
                    _add(errors, code="INVALID_ENUM", path=f"{dpath}.unit", node_id=nid_ok,
                         message=f"sketch dimension unit must be 'm' or 'rad' (got {unit!r}).")
                    continue
                if dtype == "angle" and unit != "rad":
                    _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{dpath}.unit", node_id=nid_ok,
                         message="Angular sketch dimension requires unit='rad'.")
                    continue
                if dtype is not None and dtype != "angle" and unit != "m":
                    _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{dpath}.unit", node_id=nid_ok,
                         message=f"Linear sketch dimension '{dtype}' requires unit='m'.")
                    continue
            resolved = _resolve_intent_refs(dim, dpath, is_constraint=False)
            if resolved is None or dtype is None:
                continue

            drift_msg = None
            if dtype == "length" and len(resolved) == 1:
                lg = _prim_line_geom(resolved[0][2])
                if lg is not None and abs(lg[6] - fval) > _INTENT_LINEAR_TOL_M:
                    drift_msg = f"length dimension {fval} m disagrees with line length {lg[6]:.6f} m."
            elif dtype == "radius" and len(resolved) == 1:
                cg = _prim_circle_geom(resolved[0][2])
                if cg is not None and abs(cg[2] - fval) > _INTENT_LINEAR_TOL_M:
                    drift_msg = f"radius dimension {fval} m disagrees with radius {cg[2]:.6f} m."
            elif dtype == "diameter" and len(resolved) == 1:
                cg = _prim_circle_geom(resolved[0][2])
                if cg is not None and abs(2.0 * cg[2] - fval) > _INTENT_LINEAR_TOL_M:
                    drift_msg = f"diameter dimension {fval} m disagrees with diameter {2.0 * cg[2]:.6f} m."
            elif dtype in ("distance", "horizontal_distance", "vertical_distance") and len(resolved) == 2:
                r0_whole_line = (not resolved[0][0]) and isinstance(resolved[0][2], dict) and resolved[0][2].get("kind") == "line" and resolved[0][3] == "whole"
                r1_whole_line = (not resolved[1][0]) and isinstance(resolved[1][2], dict) and resolved[1][2].get("kind") == "line" and resolved[1][3] == "whole"
                if not (r0_whole_line or r1_whole_line):
                    p1 = _prim_point_2d(resolved[0][2], resolved[0][3], is_origin=resolved[0][0])
                    p2 = _prim_point_2d(resolved[1][2], resolved[1][3], is_origin=resolved[1][0])
                    if p1 is not None and p2 is not None:
                        if dtype == "distance":
                            measured = math.hypot(p1[0] - p2[0], p1[1] - p2[1])
                        elif dtype == "horizontal_distance":
                            measured = abs(p1[0] - p2[0])
                        else:
                            measured = abs(p1[1] - p2[1])
                        if abs(measured - fval) > _INTENT_LINEAR_TOL_M:
                            drift_msg = f"{dtype} dimension {fval} m disagrees with measured {measured:.6f} m."
            elif dtype == "line_distance" and len(resolved) == 2:
                l1, l2 = _prim_line_geom(resolved[0][2]), _prim_line_geom(resolved[1][2])
                if l1 is not None and l2 is not None:
                    if abs(l1[4] * l2[5] - l1[5] * l2[4]) <= _INTENT_ANGLE_TOL_RAD:
                        measured = _point_to_inf_line_dist((l2[0], l2[1]), l1)
                        if abs(measured - fval) > _INTENT_LINEAR_TOL_M:
                            drift_msg = f"line_distance dimension {fval} m disagrees with measured {measured:.6f} m."
                else:
                    lg = l1 if l1 is not None else l2
                    pt_r = resolved[1] if l1 is not None else resolved[0]
                    pt = _prim_point_2d(pt_r[2], pt_r[3], is_origin=pt_r[0])
                    if lg is not None and pt is not None:
                        measured = _point_to_inf_line_dist(pt, lg)
                        if abs(measured - fval) > _INTENT_LINEAR_TOL_M:
                            drift_msg = f"line_distance dimension {fval} m disagrees with measured {measured:.6f} m."
            elif dtype == "angle":
                if len(resolved) == 2:
                    l1, l2 = _prim_line_geom(resolved[0][2]), _prim_line_geom(resolved[1][2])
                    if l1 is not None and l2 is not None:
                        dot = max(-1.0, min(1.0, l1[4] * l2[4] + l1[5] * l2[5]))
                        ang = math.acos(dot)
                        if min(abs(ang - fval), abs((math.pi - ang) - fval)) > _INTENT_ANGLE_TOL_RAD:
                            drift_msg = f"angle dimension {fval:.6f} rad disagrees with lines angle {ang:.6f} rad."
                elif len(resolved) == 1:
                    cg = _prim_circle_geom(resolved[0][2])
                    if cg is not None and cg[3] is not None and abs(cg[3] - fval) > _INTENT_ANGLE_TOL_RAD:
                        drift_msg = f"arc angle dimension {fval:.6f} rad disagrees with sweep {cg[3]:.6f} rad."

            if drift_msg is not None:
                _add(errors, code="SKETCH_INTENT_DRIFT", path=dpath, node_id=nid_ok, message=drift_msg)

    # 5. Validate intent_summary consistency & anti-silent-drop warning
    if has_summary:
        summary = node.get("intent_summary")
        if not isinstance(summary, dict):
            _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.intent_summary", node_id=nid_ok,
                 message="sketch.intent_summary must be an object.")
            return
        n_c = len(constrs) if isinstance(constrs, list) else 0
        n_d = len(dims) if isinstance(dims, list) else 0
        if "exported_constraint_count" in summary and summary["exported_constraint_count"] != n_c:
            _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.intent_summary.exported_constraint_count",
                 node_id=nid_ok,
                 message=f"exported_constraint_count ({summary['exported_constraint_count']}) != len(constraints) ({n_c}).")
        if "exported_dimension_count" in summary and summary["exported_dimension_count"] != n_d:
            _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.intent_summary.exported_dimension_count",
                 node_id=nid_ok,
                 message=f"exported_dimension_count ({summary['exported_dimension_count']}) != len(dimensions) ({n_d}).")
        for extra_int_key in ("dropped_unsupported_anchors", "auxiliary_added"):
            if extra_int_key in summary and summary.get(extra_int_key) is not None:
                ev = summary.get(extra_int_key)
                if isinstance(ev, bool) or not isinstance(ev, int) or ev < 0:
                    _add(
                        errors,
                        code="CROSSCAD_PROFILE_INVALID",
                        path=f"{npath}.intent_summary.{extra_int_key}",
                        node_id=nid_ok,
                        message=f"intent_summary.{extra_int_key} must be a non-negative integer (got {ev!r}).",
                    )
        src_c = int(summary.get("source_constraint_count") or 0)
        src_d = int(summary.get("source_dimension_count") or 0)
        drop_ext = int(summary.get("dropped_external_relations") or 0)
        drop_dc = int(summary.get("dropped_drift_constraints") or 0)
        drop_dd = int(summary.get("dropped_drift_dimensions") or 0)
        if src_d > n_d + drop_dd + drop_ext or (src_c > 0 and n_c == 0 and drop_dc + drop_ext == 0):
            _add(
                warnings,
                code="SKETCH_INTENT_UNEXPORTED",
                path=f"{npath}.intent_summary",
                node_id=nid_ok,
                message=(
                    f"Source sketch intent appears partially unexported without accounting: "
                    f"constraints {n_c}/{src_c}, dimensions {n_d}/{src_d}, "
                    f"dropped_external={drop_ext}, dropped_drift=({drop_dc},{drop_dd})."
                ),
            )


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
    is_v13_plus = prof_key in ("1.3", "1.4", "1.5")
    is_v14_plus = prof_key in ("1.4", "1.5")
    is_v15_plus = prof_key == "1.5"
    prof = load_profile(prof_key)
    prof_ver = prof["profile_version"]
    by_type: dict[str, dict[str, Any]] = prof["by_type"]
    tols = prof["tolerances"]
    frame_tol = float(tols["frame_ortho_tol"])
    tf_tol = float(tols["transform_ortho_tol"])
    zero_tol = float(tols["zero_anchor_tol"])

    transfer_tier = graph.get("transfer_tier")
    if transfer_tier is not None:
        if transfer_tier not in ("parametric", "hybrid_brep"):
            _add(errors, code="INVALID_ENUM", path="$.transfer_tier",
                 message=f"transfer_tier must be 'parametric' or 'hybrid_brep' (got {transfer_tier!r}).")
        elif transfer_tier == "hybrid_brep" and not is_v15_plus:
            _add(errors, code="CROSSCAD_PROFILE_INVALID", path="$.transfer_tier",
                 message="transfer_tier='hybrid_brep' requires crosscad-ir/1.5.")

    # Units & direction basis
    if graph.get("units") != "meters":
        _add(errors, code="CROSSCAD_PROFILE_INVALID", path="$.units",
             message=f"units must be 'meters' (got {graph.get('units')!r}).")

    # Root-level undeclared vendor field guard (e.g. non-standard fillet_policy)
    for rkey in sorted(set(graph.keys()) - ALLOWED_ROOT_KEYS):
        _add(
            errors,
            code="UNDECLARED_VENDOR_FIELD",
            path=f"$.{rkey}",
            message=f"Undeclared root field '{rkey}' is outside the CrossCAD-IR Layer 1 contract.",
            hint="Remove vendor-private root fields or place them under extensions.<cad> and declare the namespace in extensions_used[].",
        )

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
    has_base_brep_node = False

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

        # Node-level undeclared vendor field guard (warning in validate; error in strict verify_export)
        allowed_keys = KNOWN_NODE_KEYS.get(ntype, frozenset()) | _BASE_NODE_KEYS
        for ukey in sorted(set(node.keys()) - allowed_keys - set(FORBIDDEN_TOPOLOGY_KEYS)):
            _add(
                warnings,
                code="UNDECLARED_VENDOR_FIELD",
                path=f"{npath}.{ukey}",
                node_id=nid_ok,
                message=f"Undeclared field '{ukey}' on '{ntype}' node is outside the Layer 1 contract.",
                hint="Move vendor-private fields under extensions.<cad> and declare the namespace in extensions_used[].",
            )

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
                    if not is_v14_plus:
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
            if is_v15_plus and isinstance(sk_ref_obj, dict) and sk_ref_obj.get("datum") in _DATUM_NORMALS and sk_normal is not None:
                d_name = str(sk_ref_obj["datum"])
                d_norm = _DATUM_NORMALS[d_name]
                tilt_sin = vec_norm(vec_cross(sk_normal, d_norm))
                if tilt_sin > 1e-4:
                    _add(
                        errors,
                        code="CROSSCAD_PROFILE_INVALID",
                        path=f"{npath}.ref.datum",
                        node_id=nid_ok,
                        message=(
                            f"Tilted sketch plane (|cross(sketch_normal, {d_name}_normal)|={tilt_sin:.2e} > 1e-4) "
                            "must not be folded into ref.datum; use ref.face or ref.plane."
                        ),
                    )
            if isinstance(sk_ref_obj, dict) and "attach" in sk_ref_obj:
                apath = f"{npath}.ref.attach"
                if not is_v14_plus:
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

            _check_sketch_design_intent(node, npath, nid_ok, errors, warnings, allow_virtual_sharp=is_v15_plus)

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

        # Sweep / surface_sweep path type, distinctness, and non-twisted MVP guards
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
            if "twist_angle" in node and node.get("twist_angle") is not None:
                ta = node.get("twist_angle")
                if not is_finite_number(ta):
                    _add(errors, code="INVALID_NUMBER", path=f"{npath}.twist_angle", node_id=nid_ok,
                         message=f"{ntype}.twist_angle must be a finite number in radians (got {ta!r}).")
                elif abs(float(ta)) > 1e-12:
                    tc_val = str(node.get("twist_ctrl") or "").strip().lower()
                    if is_v15_plus:
                        if tc_val != "constant_twist_along_path":
                            _add(
                                errors,
                                code="CROSSCAD_PROFILE_INVALID",
                                path=f"{npath}.twist_ctrl",
                                node_id=nid_ok,
                                message=f"In Profile 1.5, non-zero {ntype}.twist_angle requires twist_ctrl='constant_twist_along_path'.",
                            )
                    else:
                        _add(
                            gaps,
                            code="GAP_UNSUPPORTED_SUBMODE",
                            path=f"{npath}.twist_angle",
                            node_id=nid_ok,
                            message=f"{ntype}.twist_angle ({ta} rad) requests a twisted sweep, which falls back to GAP-v1 in Profile {prof_ver}.",
                            hint="Do not silently strip twist_angle; fail closed or convert to an explicit helix path.",
                        )
            for tkey in ("twist_ctrl", "twist_control_type", "orientation"):
                if tkey in node and node.get(tkey) is not None:
                    tval = node.get(tkey)
                    if not isinstance(tval, str):
                        _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.{tkey}", node_id=nid_ok,
                             message=f"{ntype}.{tkey} must be a string (got {tval!r}).")
                    elif tval.strip().lower() not in _TRIVIAL_SWEEP_TWIST_MODES:
                        if is_v15_plus and tkey == "twist_ctrl" and tval.strip().lower() == "constant_twist_along_path":
                            if not is_finite_number(node.get("twist_angle")):
                                _add(
                                    errors,
                                    code="CROSSCAD_PROFILE_INVALID",
                                    path=f"{npath}.twist_angle",
                                    node_id=nid_ok,
                                    message=f"{ntype}.twist_ctrl='constant_twist_along_path' requires finite 'twist_angle' (radians).",
                                )
                        else:
                            _add(
                                gaps,
                                code="GAP_UNSUPPORTED_SUBMODE",
                                path=f"{npath}.{tkey}",
                                node_id=nid_ok,
                                message=f"{ntype}.{tkey}={tval!r} requests non-constant orientation/twist, which is not calibrated in Profile {prof_ver}.",
                                hint="Target compilers and exporters must fail closed rather than silently stripping twist controls.",
                            )

        if ntype == "revolve" and "revolve_type" in node and node.get("revolve_type") is not None:
            rt = node.get("revolve_type")
            if not isinstance(rt, str):
                _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.revolve_type", node_id=nid_ok,
                     message=f"revolve.revolve_type must be a string (got {rt!r}).")
            elif rt.strip().lower() not in ("one_direction", "blind"):
                _add(
                    gaps,
                    code="GAP_UNSUPPORTED_SUBMODE",
                    path=f"{npath}.revolve_type",
                    node_id=nid_ok,
                    message=f"revolve.revolve_type={rt!r} is not calibrated in Profile {prof_ver}; use explicit 'angle'/'angle2' or fail closed.",
                )

        if ntype in ("linear_pattern", "circular_pattern", "curve_pattern") and "geometry_pattern" in node and node.get("geometry_pattern") is not None:
            gp_val = node.get("geometry_pattern")
            if not isinstance(gp_val, bool):
                _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.geometry_pattern", node_id=nid_ok,
                     message=f"{ntype}.geometry_pattern must be a boolean (got {gp_val!r}).")
            elif gp_val is True:
                _add(
                    gaps,
                    code="GAP_UNSUPPORTED_SUBMODE",
                    path=f"{npath}.geometry_pattern",
                    node_id=nid_ok,
                    message=f"{ntype}.geometry_pattern=true alters pattern rebuild semantics and is not calibrated in Profile {prof_ver}.",
                    hint="Do not silently strip geometry_pattern=true; fail closed with GAP_UNSUPPORTED_SUBMODE.",
                )

        if ntype == "linear_pattern" and "flip" in node and node.get("flip") is not None:
            lp_flip = node.get("flip")
            if not isinstance(lp_flip, bool):
                _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.flip", node_id=nid_ok,
                     message=f"linear_pattern.flip must be a boolean (got {lp_flip!r}).")
            elif lp_flip is True:
                _add(
                    errors,
                    code="CROSSCAD_PROFILE_INVALID",
                    path=f"{npath}.flip",
                    node_id=nid_ok,
                    message="linear_pattern.flip=true is not supported in Layer 1; negate direction explicitly instead.",
                )

        if ntype == "curve_pattern":
            cp_align = node.get("alignment")
            if cp_align is not None:
                if not is_v15_plus:
                    _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.alignment", node_id=nid_ok,
                         message="curve_pattern.alignment requires crosscad-ir/1.5.")
                elif cp_align not in _CURVE_PATTERN_ALIGNMENTS:
                    _add(errors, code="INVALID_ENUM", path=f"{npath}.alignment", node_id=nid_ok,
                         message=f"curve_pattern.alignment must be one of {sorted(_CURVE_PATTERN_ALIGNMENTS)} (got {cp_align!r}).")
                else:
                    if cp_align == "parallel" and (node.get("tangent_to_curve") is True or node.get("align_to_curve") is True):
                        _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.alignment", node_id=nid_ok,
                             message="curve_pattern.alignment='parallel' conflicts with tangent_to_curve/align_to_curve=true.")
            for ckey in ("tangent_to_curve", "align_to_curve", "offset_curve", "flip"):
                if ckey in node and node.get(ckey) is not None:
                    cval = node.get(ckey)
                    if not isinstance(cval, bool):
                        _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.{ckey}", node_id=nid_ok,
                             message=f"curve_pattern.{ckey} must be a boolean (got {cval!r}).")
                    elif cval is True:
                        if is_v15_plus and ckey in ("tangent_to_curve", "align_to_curve", "offset_curve"):
                            continue
                        _add(
                            gaps,
                            code="GAP_UNSUPPORTED_SUBMODE",
                            path=f"{npath}.{ckey}",
                            node_id=nid_ok,
                            message=f"curve_pattern.{ckey}=true is not yet calibrated across CAD kernels in Profile {prof_ver}.",
                            hint="Do not silently strip geometry-altering curve_pattern flags; fail closed with GAP_UNSUPPORTED_SUBMODE.",
                        )

        if ntype == "base_brep":
            has_base_brep_node = True
            if idx != 0:
                _add(errors, code="CROSSCAD_PROFILE_INVALID", path=npath, node_id=nid_ok,
                     message="base_brep must appear strictly at nodes[0] before any live parametric feature.")
            sf = node.get("step_file")
            if not isinstance(sf, str) or not sf.strip():
                _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.step_file", node_id=nid_ok,
                     message="base_brep.step_file must be a non-empty relative path to a .step/.stp file.")
            else:
                sf_norm = sf.replace("\\", "/")
                if sf_norm.startswith("/") or (len(sf_norm) >= 2 and sf_norm[1] == ":") or ".." in sf_norm.split("/"):
                    _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.step_file", node_id=nid_ok,
                         message=f"base_brep.step_file must be a safe package-relative path (got {sf!r}).")
                elif not sf_norm.lower().endswith((".step", ".stp")):
                    _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.step_file", node_id=nid_ok,
                         message=f"base_brep.step_file must end with .step or .stp (got {sf!r}).")
            sha = node.get("step_sha256")
            if not isinstance(sha, str) or not _SHA256_RE.match(sha):
                _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.step_sha256", node_id=nid_ok,
                     message="base_brep.step_sha256 must be a 64-character hexadecimal SHA-256 digest.")
            su = node.get("step_units")
            if su not in ("meters", "millimeters"):
                _add(errors, code="INVALID_ENUM", path=f"{npath}.step_units", node_id=nid_ok,
                     message=f"base_brep.step_units must be 'meters' or 'millimeters' (got {su!r}).")
            if "body_count" in node and node.get("body_count") is not None:
                bc = node.get("body_count")
                if isinstance(bc, bool) or not isinstance(bc, int) or bc < 1:
                    _add(errors, code="INVALID_NUMBER", path=f"{npath}.body_count", node_id=nid_ok,
                         message=f"base_brep.body_count must be an integer >= 1 (got {bc!r}).")
            if "frame_anchor" in node and node.get("frame_anchor") is not None:
                _check_frame(node.get("frame_anchor"), f"{npath}.frame_anchor", nid_ok, frame_tol, errors)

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
                if is_v13_plus:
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

            if "end2" in node and node.get("end2") is not None:
                e2_val = node.get("end2")
                if not is_v15_plus:
                    _add(
                        errors,
                        code="CROSSCAD_PROFILE_INVALID",
                        path=f"{npath}.end2",
                        node_id=nid_ok,
                        message="extrude.end2 requires crosscad-ir/1.5.",
                    )
                elif e2_val not in EXTRUDE_END_CONDITIONS or e2_val in ("mid_plane", "through_all_both"):
                    _add(
                        errors,
                        code="INVALID_ENUM",
                        path=f"{npath}.end2",
                        node_id=nid_ok,
                        message=f"extrude.end2 must be a single-side termination condition (got {e2_val!r}).",
                    )
                else:
                    if end_val in ("mid_plane", "through_all_both") or node.get("both_sides") is True:
                        _add(
                            errors,
                            code="CROSSCAD_PROFILE_INVALID",
                            path=f"{npath}.end2",
                            node_id=nid_ok,
                            message="extrude.end2 cannot be combined with end='mid_plane'|'through_all_both' or both_sides=true.",
                        )
                    if e2_val == "blind":
                        d2 = node.get("depth2")
                        if not is_finite_number(d2) or float(d2) <= 0.0:
                            _add(
                                errors,
                                code="INVALID_NUMBER",
                                path=f"{npath}.depth2",
                                node_id=nid_ok,
                                message=f"extrude.end2='blind' requires positive finite 'depth2' in meters (got {d2!r}).",
                            )

            if "flip_side_to_cut" in node and node.get("flip_side_to_cut") is not None:
                fsc = node.get("flip_side_to_cut")
                if not isinstance(fsc, bool):
                    _add(
                        errors,
                        code="CROSSCAD_PROFILE_INVALID",
                        path=f"{npath}.flip_side_to_cut",
                        node_id=nid_ok,
                        message=f"extrude.flip_side_to_cut must be a boolean (got {fsc!r}).",
                    )
                elif fsc is True:
                    if is_v15_plus:
                        if node.get("operation") != "cut":
                            _add(
                                errors,
                                code="CROSSCAD_PROFILE_INVALID",
                                path=f"{npath}.flip_side_to_cut",
                                node_id=nid_ok,
                                message="extrude.flip_side_to_cut=true is only valid when operation='cut'.",
                            )
                    else:
                        _add(
                            gaps,
                            code="GAP_UNSUPPORTED_SUBMODE",
                            path=f"{npath}.flip_side_to_cut",
                            node_id=nid_ok,
                            message="extrude.flip_side_to_cut=true (outer-side cut) is not yet a calibrated Layer 1 Core/Ext submode across CAD kernels.",
                            hint="Target compilers must fail closed rather than silently cutting the inside of the profile.",
                        )

            if "thin_thickness2" in node and node.get("thin_thickness2") is not None:
                tt2 = node.get("thin_thickness2")
                if not is_finite_number(tt2) or float(tt2) <= 0.0:
                    _add(
                        errors,
                        code="INVALID_NUMBER",
                        path=f"{npath}.thin_thickness2",
                        node_id=nid_ok,
                        message=f"extrude.thin_thickness2 must be a positive finite number in meters (got {tt2!r}).",
                    )
            if node.get("thin") is True:
                tt1 = node.get("thin_thickness")
                ttype = node.get("thin_type")
                if not is_finite_number(tt1) or float(tt1) <= 0.0:
                    _add(
                        errors,
                        code="INVALID_NUMBER",
                        path=f"{npath}.thin_thickness",
                        node_id=nid_ok,
                        message=f"extrude.thin=true requires positive finite 'thin_thickness' in meters (got {tt1!r}).",
                    )
                if ttype is not None and ttype not in _EXTRUDE_THIN_TYPES:
                    _add(
                        errors,
                        code="INVALID_ENUM",
                        path=f"{npath}.thin_type",
                        node_id=nid_ok,
                        message=f"extrude.thin_type must be one of {sorted(_EXTRUDE_THIN_TYPES)} (got {ttype!r}).",
                    )
                elif is_v15_plus and ttype is None:
                    _add(
                        errors,
                        code="CROSSCAD_PROFILE_INVALID",
                        path=f"{npath}.thin_type",
                        node_id=nid_ok,
                        message="In Profile 1.5, extrude.thin=true requires explicit 'thin_type' in ['mid_plane', 'one_direction', 'opposite_direction', 'two_direction'].",
                    )
                if ttype == "two_direction":
                    tt2 = node.get("thin_thickness2")
                    if not is_finite_number(tt2) or float(tt2) <= 0.0:
                        _add(
                            errors,
                            code="CROSSCAD_PROFILE_INVALID",
                            path=f"{npath}.thin_thickness2",
                            node_id=nid_ok,
                            message="extrude thin_type='two_direction' requires positive finite 'thin_thickness2' in meters.",
                        )
                if not is_v15_plus:
                    _add(
                        warnings,
                        code="UNCALIBRATED_EXTRUDE_SUBMODE",
                        path=f"{npath}.thin",
                        node_id=nid_ok,
                        message="extrude.thin=true is not yet universally calibrated across all 4 CAD kernels.",
                        hint="Target compilers without thin extrude support must fail closed with GAP_UNSUPPORTED_SUBMODE.",
                    )

        if ntype in ("extrude", "surface_extrude"):
            if ntype == "surface_extrude" and "flip_side_to_cut" in node:
                _add(
                    errors,
                    code="CROSSCAD_PROFILE_INVALID",
                    path=f"{npath}.flip_side_to_cut",
                    node_id=nid_ok,
                    message="surface_extrude does not support flip_side_to_cut.",
                )
            if "draft_outward" in node and node.get("draft_outward") is not None and not isinstance(node.get("draft_outward"), bool):
                _add(
                    errors,
                    code="CROSSCAD_PROFILE_INVALID",
                    path=f"{npath}.draft_outward",
                    node_id=nid_ok,
                    message=f"{ntype}.draft_outward must be a boolean (got {node.get('draft_outward')!r}).",
                )
            if "draft_angle" in node and node.get("draft_angle") is not None:
                da = node.get("draft_angle")
                if not is_finite_number(da) or not (0.0 <= float(da) < (math.pi / 2.0)):
                    _add(
                        errors,
                        code="CROSSCAD_PROFILE_INVALID",
                        path=f"{npath}.draft_angle",
                        node_id=nid_ok,
                        message=f"{ntype}.draft_angle must be finite radians in [0, pi/2) (got {da!r}).",
                    )
                elif float(da) > 1e-12:
                    if "draft_outward" not in node or node.get("draft_outward") is None:
                        if is_v15_plus:
                            _add(
                                errors,
                                code="CROSSCAD_PROFILE_INVALID",
                                path=f"{npath}.draft_outward",
                                node_id=nid_ok,
                                message=f"In Profile 1.5, {ntype}.draft_angle > 0 requires explicit boolean 'draft_outward'.",
                            )
                        else:
                            _add(
                                gaps,
                                code="GAP_EXT_PRECONDITION_FAILED",
                                path=f"{npath}.draft_angle",
                                node_id=nid_ok,
                                message=f"{ntype}.draft_angle > 0 requires explicit boolean 'draft_outward' to disambiguate taper direction across kernels.",
                                hint="Export explicit draft_outward=true|false, or rewrite using a standalone calibrated 'draft' node.",
                            )
                    elif not is_v15_plus:
                        _add(
                            warnings,
                            code="UNCALIBRATED_EXTRUDE_SUBMODE",
                            path=f"{npath}.draft_angle",
                            node_id=nid_ok,
                            message=f"{ntype}.draft_angle with draft_outward is not yet universally calibrated across all 4 CAD kernels.",
                            hint="Target compilers without inline extrude draft support must fail closed with GAP_UNSUPPORTED_SUBMODE.",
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
                _check_anchor(np_val, f"{npath}.neutral_plane", nid_ok, zero_tol, errors, gaps, frame_tol=frame_tol)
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
            if not is_v14_plus:
                for v14_key in ("points", "thread"):
                    if v14_key in node:
                        _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.{v14_key}", node_id=nid_ok,
                             message=f"hole.{v14_key} requires crosscad-ir/1.4.")
            if "point" in node and "points" in node:
                _add(errors, code="CROSSCAD_PROFILE_INVALID", path=npath, node_id=nid_ok,
                     message="hole forbids combining 'point' and 'points'; use exactly one.")
            if is_v14_plus and "points" in node:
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
            if is_v14_plus and "thread" in node:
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
            if is_v13_plus:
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
                elif is_v13_plus:
                    _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.reverse", node_id=nid_ok,
                         message=f"Profile {prof_key} surface_offset forbids legacy 'reverse'; use canonical 'reversed' (or run crosscad-ir normalize --target {prof_key}).")
                else:
                    _add(warnings, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.reverse", node_id=nid_ok,
                         message="Legacy surface_offset.reverse alias detected; use canonical 'reversed' (run crosscad-ir normalize to migrate cleanly).")
            if is_v13_plus and node.get("closed") is True:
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
                if is_v13_plus:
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
                    _check_anchor(anc, f"{npath}.{edge_list_key}[{j}]", nid_ok, zero_tol, errors, gaps, frame_tol=frame_tol, allow_v15_edge_fields=is_v15_plus)
        if isinstance(node.get("face_sets"), list):
            for j, fset in enumerate(node["face_sets"]):
                if isinstance(fset, list):
                    for k, anc in enumerate(fset):
                        _check_anchor(anc, f"{npath}.face_sets[{j}][{k}]", nid_ok, zero_tol, errors, gaps, frame_tol=frame_tol, allow_v15_edge_fields=is_v15_plus)
        if isinstance(node.get("region_anchors"), list):
            region_leaked = False
            region_unresolved = False
            reported_leak_kinds: set[str] = set()
            for j, anc in enumerate(node["region_anchors"]):
                rpath = f"{npath}.region_anchors[{j}]"
                if isinstance(anc, dict):
                    if _scan_region_anchor_leaks(anc, rpath, nid_ok, errors, reported_leak_kinds):
                        region_leaked = True
                    if anc.get("anchor_unresolved") is True:
                        region_unresolved = True
                _check_anchor(anc, rpath, nid_ok, zero_tol, errors, gaps, frame_tol=frame_tol, allow_v15_edge_fields=is_v15_plus)
                if isinstance(anc, dict):
                    for k2d in ("point_2d", "interior_point"):
                        if k2d in anc and anc.get(k2d) is not None and not _is_vec2(anc.get(k2d)):
                            _add(
                                errors,
                                code="CROSSCAD_PROFILE_INVALID",
                                path=f"{rpath}.{k2d}",
                                node_id=nid_ok,
                                message=f"region_anchors.{k2d} must be a finite 2D point [u, v] in meters.",
                            )
                    if "excluded_points" in anc and anc.get("excluded_points") is not None:
                        ex_pts = anc.get("excluded_points")
                        if not isinstance(ex_pts, list) or not all(_is_vec2(ep) for ep in ex_pts):
                            _add(
                                errors,
                                code="CROSSCAD_PROFILE_INVALID",
                                path=f"{rpath}.excluded_points",
                                node_id=nid_ok,
                                message="region_anchors.excluded_points must be an array of finite 2D points [[u, v], ...].",
                            )
                    if "expected_area_m2" in anc and anc.get("expected_area_m2") is not None:
                        ea = anc.get("expected_area_m2")
                        if not is_finite_number(ea) or float(ea) <= 0.0:
                            _add(
                                errors,
                                code="INVALID_NUMBER",
                                path=f"{rpath}.expected_area_m2",
                                node_id=nid_ok,
                                message=f"region_anchors.expected_area_m2 must be a positive finite number in m^2 (got {ea!r}).",
                            )
                    for k3d in ("point_3d", "interior_point_3d"):
                        if k3d in anc and anc.get(k3d) is not None and not is_vec3(anc.get(k3d)):
                            _add(
                                errors,
                                code="CROSSCAD_PROFILE_INVALID",
                                path=f"{rpath}.{k3d}",
                                node_id=nid_ok,
                                message=f"region_anchors.{k3d} must be a finite 3D point [x, y, z] in meters.",
                            )
                    has_2d_pt = _is_vec2(anc.get("point_2d")) or _is_vec2(anc.get("interior_point"))
                    has_3d_pt = any(is_vec3(anc.get(k3d)) for k3d in ("point_3d", "interior_point_3d", "near", "center"))
                    if anc.get("anchor_unresolved") is not True:
                        if is_v15_plus and not has_2d_pt:
                            _add(
                                errors,
                                code="CROSSCAD_PROFILE_INVALID",
                                path=rpath,
                                node_id=nid_ok,
                                message="In Profile 1.5, region_anchors entry requires a pure local 2D interior point (interior_point or point_2d).",
                            )
                        elif not (has_2d_pt or has_3d_pt):
                            _add(
                                errors,
                                code="CROSSCAD_PROFILE_INVALID",
                                path=rpath,
                                node_id=nid_ok,
                                message="region_anchors entry requires a valid 2D interior point (point_2d/interior_point) or 3D point (point_3d/near/center).",
                            )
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
            if len(node["region_anchors"]) > 0 and not region_leaked and not region_unresolved and not is_v15_plus:
                _add(
                    warnings,
                    code="UNCALIBRATED_EXTRUDE_SUBMODE",
                    path=f"{npath}.region_anchors",
                    node_id=nid_ok,
                    message="extrude.region_anchors is not yet universally calibrated across all 4 CAD kernels.",
                    hint="Target compilers without portable 2D region selection must fail closed with GAP_UNSUPPORTED_SUBMODE.",
                )
        for single_anchor_key in ("face", "start_face", "edge", "fixed", "up_to_surface", "target_face"):
            if isinstance(node.get(single_anchor_key), dict):
                _check_anchor(node[single_anchor_key], f"{npath}.{single_anchor_key}", nid_ok, zero_tol, errors, gaps, frame_tol=frame_tol, allow_v15_edge_fields=is_v15_plus)
        for nested_parent_key in ("on", "up_to", "ref", "plane"):
            if isinstance(node.get(nested_parent_key), dict) and isinstance(node[nested_parent_key].get("face"), dict):
                _check_anchor(
                    node[nested_parent_key]["face"],
                    f"{npath}.{nested_parent_key}.face",
                    nid_ok,
                    zero_tol,
                    errors,
                    gaps,
                    frame_tol=frame_tol,
                    allow_v15_edge_fields=is_v15_plus,
                )
        if isinstance(node.get("sides"), list):
            for j, side_obj in enumerate(node["sides"]):
                if isinstance(side_obj, dict) and isinstance(side_obj.get("anchor"), dict):
                    anc = side_obj["anchor"]
                    spath = f"{npath}.sides[{j}].anchor"
                    _check_anchor(anc, spath, nid_ok, zero_tol, errors, gaps, frame_tol=frame_tol)
                    if (
                        ntype == "mate"
                        and anc.get("anchor_unresolved") is not True
                        and anc.get("origin_anchor_verified") is True
                        and anc.get("kind") == "plane"
                        and is_vec3(anc.get("near"))
                        and vec_norm(anc["near"]) <= zero_tol
                    ):
                        _add(
                            warnings,
                            code="ORIGIN_ANCHOR_AMBIGUOUS",
                            path=f"{spath}.near",
                            node_id=nid_ok,
                            message="Assembly mate uses a non-datum planar anchor at local origin [0,0,0]; multiple coplanar faces may cause ambiguity.",
                            hint="Re-sample a non-origin point on the mating face, or use kind='datum_plane' with unit dir when mating to a canonical datum plane.",
                        )

        # Component transform
        if ntype == "component":
            _check_transform_13(node.get("transform"), f"{npath}.transform", nid_ok, tf_tol, errors)

        if nid_ok:
            seen_ids[nid_ok] = (idx, str(ntype))
            seen_nodes[nid_ok] = node

    if has_base_brep_node and transfer_tier != "hybrid_brep":
        _add(
            errors,
            code="CROSSCAD_PROFILE_INVALID",
            path="$.transfer_tier",
            message="Graphs containing base_brep must declare transfer_tier='hybrid_brep'.",
        )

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
