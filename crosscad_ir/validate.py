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
    {"0.8.0-mechdog-draft", "crosscad-ir/1.0", "crosscad-ir/1.1", "crosscad-ir/1.2", "crosscad-ir/1.3"}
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

        # Sketch frame check
        if ntype == "sketch":
            sk_normal = _check_frame(node.get("frame"), f"{npath}.frame", nid_ok, frame_tol, errors)
            if nid_ok and sk_normal is not None:
                seen_sketch_normals[nid_ok] = sk_normal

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
                if prof_key == "1.3":
                    _add(
                        errors,
                        code="CROSSCAD_PROFILE_INVALID",
                        path=f"{npath}.end_condition",
                        node_id=nid_ok,
                        message="Profile 1.3 extrude forbids legacy alias 'end_condition'; use canonical 'end' (or run crosscad-ir normalize --target 1.3).",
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

        if ntype == "rib":
            tside = node.get("thickness_side")
            if node.get("symmetric") is True and tside in ("side1", "side2"):
                _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.thickness_side", node_id=nid_ok,
                     message="rib cannot combine symmetric=true with single-sided thickness_side.")
            if tside is not None and tside not in ("both", "side1", "side2"):
                _add(errors, code="INVALID_ENUM", path=f"{npath}.thickness_side", node_id=nid_ok,
                     message=f"rib.thickness_side must be one of ['both', 'side1', 'side2'] (got {tside!r}).")
            if prof_key == "1.3":
                for bad_rib_key in ("mode", "flip_material"):
                    if bad_rib_key in node:
                        _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.{bad_rib_key}", node_id=nid_ok,
                             message=f"Profile 1.3 rib forbids '{bad_rib_key}'; use explicit direction + material_direction (or run crosscad-ir normalize --target 1.3).")
                rdir = node.get("direction")
                if rdir not in ("normal_to_sketch", "parallel_to_sketch"):
                    _add(errors, code="CROSSCAD_PROFILE_INVALID" if rdir is None else "INVALID_ENUM",
                         path=f"{npath}.direction", node_id=nid_ok,
                         message=f"Profile 1.3 rib requires direction in ['normal_to_sketch', 'parallel_to_sketch'] (got {rdir!r}).")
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

        if ntype == "surface_offset" and prof_key == "1.3":
            if node.get("closed") is True:
                _add(errors, code="CROSSCAD_PROFILE_INVALID", path=f"{npath}.closed", node_id=nid_ok,
                     message="Profile 1.3 surface_offset represents an open offset surface sheet (closed must be false, not a closed thickened box).")

        if ntype == "surface_revolve":
            axis_val = node.get("axis")
            if axis_val is None:
                if prof_key == "1.3":
                    _add(
                        errors,
                        code="CROSSCAD_PROFILE_INVALID",
                        path=f"{npath}.axis",
                        node_id=nid_ok,
                        message="Profile 1.3 surface_revolve requires explicit 2D 'axis' {x1, y1, x2, y2} (omitting axis is tolerated only on legacy 1.1/1.2 graphs).",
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
        for single_anchor_key in ("face", "edge", "fixed", "up_to_surface", "target_face"):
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
