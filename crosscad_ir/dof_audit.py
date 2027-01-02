"""Zero-CAD offline 6-DOF instantaneous assembly constraint & null-space auditor (MIT).

Clean-room implementation inspired by the pure-Python instantaneous spatial-twist
``SparseBasis`` approach in ``wudahua/Solidworks_ClashMate_MechDog`` (MIT).
Analyzes ``crosscad-package/1`` directories, assembly ``.ir.json`` files, or
in-memory IR dicts without launching any CAD kernel or requiring ``numpy``.

Important scope disclaimer:
    This module computes *instantaneous first-order linearized* kinematics at the
    current assembly pose. Its null space is a static planning & sanity-check aid,
    never a proof of finite-stroke mobility, collision freedom, or CAD solver health.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

_DIST_TOL_M = 2.5e-4
_ALIGN_TOL = 2.5e-3
_PIVOT_TOL = 1e-8
_ELIM_TOL = 1e-12
_LOCAL_MATCH_TOL_M = 1.5e-4

_UNSUPPORTED_MATE_TYPES = frozenset({"gear", "width", "cam", "rack_pinion", "screw", "belt"})
_OMITTED_MATE_TYPES = frozenset({"belt_chain", "belt", "lock_to_sketch", "gear", "cam", "rack_pinion", "slot_mate"})
_OMITTED_NODE_TYPES = frozenset({"belt_chain"})
_OMITTED_KEYWORD_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("belt_chain", re.compile(r"\bbelt_chain\b")),
    ("lock_to_sketch", re.compile(r"\block_to_sketch\b")),
    ("rack_pinion", re.compile(r"\brack_pinion\b")),
    ("slot_mate", re.compile(r"\bslot_mate\b")),
    ("gear", re.compile(r"\bgear\b")),
    ("cam", re.compile(r"\bcam\b")),
    ("belt", re.compile(r"\bbelt\b")),
)


def _classify_gap_omitted_type(gap: Any) -> str | None:
    """Classify an omitted transmission/lock type without letting ``reason`` (e.g. ``derived_from_belt``) hijack ``gear``."""
    if isinstance(gap, dict):
        for key in ("mate_type", "type"):
            raw = gap.get(key)
            if isinstance(raw, str):
                norm = raw.strip().lower()
                if norm in _OMITTED_MATE_TYPES:
                    return norm
        fields = " ".join(str(gap.get(k) or "") for k in ("code", "message")).lower()
    elif isinstance(gap, str):
        fields = gap.lower()
    else:
        return None
    for mtype, pat in _OMITTED_KEYWORD_PATTERNS:
        if pat.search(fields):
            return mtype
    return None


def _dot(a: list[float] | tuple[float, ...], b: list[float] | tuple[float, ...]) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _dot_n(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def _cross(a: list[float], b: list[float]) -> list[float]:
    return [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ]


def _norm(a: list[float]) -> float:
    return math.sqrt(_dot(a, a))


def _unit(a: list[float]) -> list[float]:
    n = _norm(a)
    if n < 1e-12 or not math.isfinite(n):
        raise ValueError("zero_or_invalid_vector")
    return [a[0] / n, a[1] / n, a[2] / n]


def _perpendiculars(axis: list[float]) -> tuple[list[float], list[float]]:
    u = _unit(axis)
    seed = min(([1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]), key=lambda v: abs(_dot(u, v)))
    e1 = _unit(_cross(u, seed))
    e2 = _unit(_cross(u, e1))
    return e1, e2


def _orthonormal_basis_n(rows: list[list[float]]) -> list[list[float]]:
    """Twice-reorthogonalized Gram-Schmidt basis for dense N-element vectors."""
    found: list[list[float]] = []
    for row in rows:
        n = math.sqrt(_dot_n(row, row))
        if n < 1e-14:
            continue
        v = [x / n for x in row]
        for _ in range(2):
            for b in found:
                k = _dot_n(v, b)
                v = [x - k * y for x, y in zip(v, b)]
        n = math.sqrt(_dot_n(v, v))
        if n > _PIVOT_TOL:
            found.append([x / n for x in v])
    return found


def _complement_6(rows: list[list[float]]) -> list[list[float]]:
    """Orthogonal complement of ``rows`` in R^6."""
    basis = _orthonormal_basis_n(rows)
    free: list[list[float]] = []
    for i in range(6):
        v = [1.0 if j == i else 0.0 for j in range(6)]
        for _ in range(2):
            for b in basis + free:
                k = _dot_n(v, b)
                v = [x - k * y for x, y in zip(v, b)]
        n = math.sqrt(_dot_n(v, v))
        if n > _PIVOT_TOL:
            free.append([x / n for x in v])
    return free


class _SparseBasis:
    """Full-row-pivoting sparse RREF basis over global 6*N twist coordinates."""

    def __init__(self) -> None:
        self.pivots: dict[int, dict[int, float]] = {}

    def reduce(self, row: dict[int, float]) -> dict[int, float]:
        v = {col: float(val) for col, val in row.items() if abs(val) > _ELIM_TOL}
        for pcol, prow in self.pivots.items():
            factor = v.get(pcol, 0.0)
            if abs(factor) <= _ELIM_TOL:
                v.pop(pcol, None)
                continue
            for col, x in prow.items():
                nv = v.get(col, 0.0) - factor * x
                if abs(nv) > _ELIM_TOL:
                    v[col] = nv
                else:
                    v.pop(col, None)
        return v

    def add(self, row: dict[int, float]) -> bool:
        v = self.reduce(row)
        if not v:
            return False
        pcol = max(v, key=lambda c: abs(v[c]))
        pval = v[pcol]
        if abs(pval) < _PIVOT_TOL:
            return False
        new_row = {c: x / pval for c, x in v.items()}
        for ocol, orow in list(self.pivots.items()):
            factor = orow.get(pcol, 0.0)
            if abs(factor) > _ELIM_TOL:
                updated = dict(orow)
                for c, x in new_row.items():
                    nv = updated.get(c, 0.0) - factor * x
                    if abs(nv) > _ELIM_TOL:
                        updated[c] = nv
                    else:
                        updated.pop(c, None)
                self.pivots[ocol] = updated
        self.pivots[pcol] = new_row
        return True

    def is_in_nullspace(self, vec: dict[int, float], tol: float = 1e-6) -> bool:
        """Return True when ``A * vec == 0`` for every pivot row."""
        for prow in self.pivots.values():
            s = 0.0
            for c, val in vec.items():
                pv = prow.get(c)
                if pv is not None:
                    s += pv * val
            if abs(s) > tol:
                return False
        return True

    @property
    def rank(self) -> int:
        return len(self.pivots)


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _rt_from_transform(transform: list[float], order: str = "row_major") -> tuple[list[list[float]], list[float]]:
    if order == "column_major":
        rot = [
            [float(transform[0]), float(transform[3]), float(transform[6])],
            [float(transform[1]), float(transform[4]), float(transform[7])],
            [float(transform[2]), float(transform[5]), float(transform[8])],
        ]
    else:
        rot = [
            [float(transform[0]), float(transform[1]), float(transform[2])],
            [float(transform[3]), float(transform[4]), float(transform[5])],
            [float(transform[6]), float(transform[7]), float(transform[8])],
        ]
    trans = [float(transform[9]), float(transform[10]), float(transform[11])]
    return rot, trans


def _compose_rt(
    r1: list[list[float]], t1: list[float], r2: list[list[float]], t2: list[float]
) -> tuple[list[list[float]], list[float]]:
    rot = [[sum(r1[i][k] * r2[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
    trans = [sum(r1[i][k] * t2[k] for k in range(3)) + t1[i] for i in range(3)]
    return rot, trans


def _apply_pt(rot: list[list[float]], trans: list[float], p: list[float]) -> list[float]:
    return [rot[i][0] * p[0] + rot[i][1] * p[1] + rot[i][2] * p[2] + trans[i] for i in range(3)]


def _apply_dir(rot: list[list[float]], d: list[float]) -> list[float]:
    return _unit([rot[i][0] * d[0] + rot[i][1] * d[1] + rot[i][2] * d[2] for i in range(3)])


def _pt_line_dist(pt: list[float], line_pt: list[float], line_dir: list[float]) -> float:
    delta = [pt[i] - line_pt[i] for i in range(3)]
    return _norm(_cross(delta, line_dir))


def _project_pt_to_line(pt: list[float], line_pt: list[float], line_dir: list[float]) -> list[float]:
    t = _dot([pt[i] - line_pt[i] for i in range(3)], line_dir)
    return [line_pt[i] + t * line_dir[i] for i in range(3)]


def _datum_frame(datum: str, offset: float = 0.0) -> tuple[list[float], list[float], list[float], list[float]]:
    if datum == "top":
        xdir, ydir = [1.0, 0.0, 0.0], [0.0, 0.0, -1.0]
    elif datum == "right":
        xdir, ydir = [0.0, 0.0, -1.0], [0.0, 1.0, 0.0]
    else:
        xdir, ydir = [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]
    nf = _unit(_cross(xdir, ydir))
    origin = [offset * nf[i] for i in range(3)]
    return origin, xdir, ydir, nf


def _extract_part_primitives(part_graph: dict[str, Any]) -> tuple[list[tuple[list[float], list[float]]], list[tuple[list[float], list[float], float | None]]]:
    """Extract candidate analytical planes ``(point, normal)`` and cylinders ``(center, axis, radius)``."""
    planes: list[tuple[list[float], list[float]]] = []
    cylinders: list[tuple[list[float], list[float], float | None]] = []
    nodes = part_graph.get("nodes")
    if not isinstance(nodes, list):
        return planes, cylinders

    sketches: dict[str, dict[str, Any]] = {}
    for node in nodes:
        if not isinstance(node, dict):
            continue
        ntype = node.get("type")
        nid = node.get("id")
        if ntype == "sketch" and isinstance(nid, str):
            sketches[nid] = node
        elif ntype == "box":
            w = float(node.get("width") or 0.0)
            d = float(node.get("depth") or 0.0)
            h = float(node.get("height") or 0.0)
            ref = node.get("ref") or {}
            origin, xdir, ydir, nf = _datum_frame(str(ref.get("datum") or "front"), float(ref.get("offset") or 0.0))
            if w > 0.0 and d > 0.0 and h > 0.0:
                planes.append((origin, [-nf[0], -nf[1], -nf[2]]))
                planes.append(([origin[i] + h * nf[i] for i in range(3)], nf))
                planes.append(([origin[i] + 0.5 * w * xdir[i] for i in range(3)], xdir))
                planes.append(([origin[i] - 0.5 * w * xdir[i] for i in range(3)], [-xdir[0], -xdir[1], -xdir[2]]))
                planes.append(([origin[i] + 0.5 * d * ydir[i] for i in range(3)], ydir))
                planes.append(([origin[i] - 0.5 * d * ydir[i] for i in range(3)], [-ydir[0], -ydir[1], -ydir[2]]))
        elif ntype == "extrude":
            sk = sketches.get(str(node.get("sketch") or ""))
            if not sk or not isinstance(sk.get("frame"), dict):
                continue
            fr = sk["frame"]
            try:
                orig = [float(x) for x in fr["origin"]]
                xdir = _unit([float(x) for x in fr["xdir"]])
                ydir = _unit([float(x) for x in fr["ydir"]])
                nf = _unit(_cross(xdir, ydir))
            except Exception:  # noqa: BLE001
                continue
            depth = float(node.get("depth") or 0.0)
            sign = -1.0 if node.get("reversed") is True else 1.0
            end_orig = [orig[i] + sign * depth * nf[i] for i in range(3)]
            mid_orig = [orig[i] + 0.5 * sign * depth * nf[i] for i in range(3)]
            planes.append((orig, [-sign * nf[0], -sign * nf[1], -sign * nf[2]]))
            if depth > 0.0:
                planes.append((end_orig, [sign * nf[0], sign * nf[1], sign * nf[2]]))

            for prim in sk.get("profile") or []:
                if not isinstance(prim, dict):
                    continue
                pk = prim.get("kind")
                if pk == "circle":
                    cx = float(prim.get("cx") or 0.0)
                    cy = float(prim.get("cy") or 0.0)
                    rad = float(prim["radius"]) if "radius" in prim else (float(prim["diameter"]) * 0.5 if "diameter" in prim else None)
                    c_pt = [mid_orig[i] + cx * xdir[i] + cy * ydir[i] for i in range(3)]
                    cylinders.append((c_pt, nf, rad))
                elif pk == "arc":
                    if all(isinstance(prim.get(k), (int, float)) for k in ("cx", "cy", "x1", "y1")):
                        cx = float(prim["cx"])
                        cy = float(prim["cy"])
                        rad = math.hypot(float(prim["x1"]) - cx, float(prim["y1"]) - cy)
                        if rad > 1e-12:
                            c_pt = [mid_orig[i] + cx * xdir[i] + cy * ydir[i] for i in range(3)]
                            cylinders.append((c_pt, nf, rad))
                elif pk == "arc_3point":
                    if all(isinstance(prim.get(k), (int, float)) for k in ("x1", "y1", "xm", "ym", "x2", "y2")):
                        x1, y1 = float(prim["x1"]), float(prim["y1"])
                        xm, ym = float(prim["xm"]), float(prim["ym"])
                        x2, y2 = float(prim["x2"]), float(prim["y2"])
                        denom = 2.0 * (x1 * (ym - y2) + xm * (y2 - y1) + x2 * (y1 - ym))
                        if abs(denom) > 1e-12:
                            a1 = x1 * x1 + y1 * y1
                            am = xm * xm + ym * ym
                            a2 = x2 * x2 + y2 * y2
                            cx = (a1 * (ym - y2) + am * (y2 - y1) + a2 * (y1 - ym)) / denom
                            cy = (a1 * (x2 - xm) + am * (x1 - x2) + a2 * (xm - x1)) / denom
                            rad = math.hypot(x1 - cx, y1 - cy)
                            if rad > 1e-12:
                                c_pt = [mid_orig[i] + cx * xdir[i] + cy * ydir[i] for i in range(3)]
                                cylinders.append((c_pt, nf, rad))
                elif pk == "slot":
                    if all(isinstance(prim.get(k), (int, float)) for k in ("x1", "y1", "x2", "y2", "width")):
                        rad = float(prim["width"]) * 0.5
                        if rad > 1e-12:
                            for sx, sy in ((float(prim["x1"]), float(prim["y1"])), (float(prim["x2"]), float(prim["y2"]))):
                                c_pt = [mid_orig[i] + sx * xdir[i] + sy * ydir[i] for i in range(3)]
                                cylinders.append((c_pt, nf, rad))
                elif pk == "rectangle":
                    cx = float(prim.get("cx") or 0.0)
                    cy = float(prim.get("cy") or 0.0)
                    w = float(prim.get("width") or 0.0)
                    h = float(prim.get("height") or 0.0)
                    if w > 0.0 and h > 0.0:
                        rc = [mid_orig[i] + cx * xdir[i] + cy * ydir[i] for i in range(3)]
                        planes.append(([rc[i] + 0.5 * w * xdir[i] for i in range(3)], xdir))
                        planes.append(([rc[i] - 0.5 * w * xdir[i] for i in range(3)], [-xdir[0], -xdir[1], -xdir[2]]))
                        planes.append(([rc[i] + 0.5 * h * ydir[i] for i in range(3)], ydir))
                        planes.append(([rc[i] - 0.5 * h * ydir[i] for i in range(3)], [-ydir[0], -ydir[1], -ydir[2]]))
                elif pk == "line":
                    x1, y1 = float(prim.get("x1") or 0.0), float(prim.get("y1") or 0.0)
                    x2, y2 = float(prim.get("x2") or 0.0), float(prim.get("y2") or 0.0)
                    dx, dy = x2 - x1, y2 - y1
                    ln = math.hypot(dx, dy)
                    if ln > 1e-12:
                        nx, ny = dy / ln, -dx / ln
                        nvec = _unit([nx * xdir[i] + ny * ydir[i] for i in range(3)])
                        p_mid = [mid_orig[i] + 0.5 * (x1 + x2) * xdir[i] + 0.5 * (y1 + y2) * ydir[i] for i in range(3)]
                        planes.append((p_mid, nvec))
        elif ntype == "hole":
            rad = float(node["diameter"]) * 0.5 if isinstance(node.get("diameter"), (int, float)) else None
            on = node.get("on")
            axis: list[float] | None = None
            pts_3d: list[list[float]] = []
            if isinstance(node.get("axis"), list) and len(node["axis"]) == 3:
                try:
                    axis = _unit([float(x) for x in node["axis"]])
                except ValueError:
                    axis = None
            if isinstance(on, dict) and on.get("datum"):
                orig, xdir, ydir, nf = _datum_frame(str(on["datum"]), float(on.get("offset") or 0.0))
                axis = axis or [-nf[0], -nf[1], -nf[2]]
                center = node.get("center")
                if isinstance(center, list) and len(center) == 2:
                    pts_3d.append([orig[i] + float(center[0]) * xdir[i] + float(center[1]) * ydir[i] for i in range(3)])
            if isinstance(node.get("point"), list) and len(node["point"]) == 3:
                pts_3d.append([float(x) for x in node["point"]])
            if isinstance(node.get("points"), list):
                for pt in node["points"]:
                    if isinstance(pt, list) and len(pt) == 3:
                        pts_3d.append([float(x) for x in pt])
            if axis is not None:
                for p3 in pts_3d:
                    cylinders.append((p3, axis, rad))
                    if isinstance(node.get("depth"), (int, float)) and float(node["depth"]) > 0.0 and not node.get("through"):
                        bot = [p3[i] + float(node["depth"]) * axis[i] for i in range(3)]
                        planes.append((bot, axis))
        elif ntype == "revolve":
            ax = node.get("axis")
            if isinstance(ax, dict):
                sk = sketches.get(str(node.get("sketch") or ""))
                if sk and isinstance(sk.get("frame"), dict):
                    fr = sk["frame"]
                    try:
                        orig = [float(x) for x in fr["origin"]]
                        xdir = _unit([float(x) for x in fr["xdir"]])
                        ydir = _unit([float(x) for x in fr["ydir"]])
                        p1 = [orig[i] + float(ax["x1"]) * xdir[i] + float(ax["y1"]) * ydir[i] for i in range(3)]
                        p2 = [orig[i] + float(ax["x2"]) * xdir[i] + float(ax["y2"]) * ydir[i] for i in range(3)]
                        cylinders.append((p1, _unit([p2[i] - p1[i] for i in range(3)]), None))
                    except Exception:  # noqa: BLE001
                        pass
    return planes, cylinders


def _infer_local_anchor(
    anchor: dict[str, Any],
    side_kind: str | None,
    part_graph: dict[str, Any] | None,
) -> tuple[list[float], list[float], float | None, bool] | None:
    """Resolve ``(local_ref_point, local_dir, radius, axis_verified)`` from anchor or analytical part fallback."""
    near = anchor.get("near")
    if not isinstance(near, list) or len(near) != 3:
        return None
    p_near = [float(x) for x in near]
    ak = str(anchor.get("kind") or side_kind or "")
    radius = float(anchor["radius"]) if isinstance(anchor.get("radius"), (int, float)) else None

    u_hint: list[float] | None = None
    raw_dir = anchor.get("dir")
    if isinstance(raw_dir, list) and len(raw_dir) == 3:
        try:
            u_hint = _unit([float(x) for x in raw_dir])
        except ValueError:
            return None

    # Prefer explicit analytical axis_point when supplied (e.g., ISurface.CylinderParams[0..2])
    raw_ax_pt = anchor.get("axis_point")
    if isinstance(raw_ax_pt, list) and len(raw_ax_pt) == 3:
        ax_pt = [float(x) for x in raw_ax_pt]
        if u_hint is not None:
            return ax_pt, u_hint, radius, True
        if part_graph is not None:
            _, cylinders = _extract_part_primitives(part_graph)
            matches: list[tuple[list[float], list[float], float | None]] = []
            for cp, ca, cr in cylinders:
                if _pt_line_dist(ax_pt, cp, ca) <= _LOCAL_MATCH_TOL_M:
                    if not any(abs(_dot(ca, m[1])) >= 1.0 - _ALIGN_TOL and _pt_line_dist(cp, m[0], m[1]) <= _LOCAL_MATCH_TOL_M for m in matches):
                        matches.append((cp, ca, cr))
            if len(matches) == 1:
                _, ca, cr = matches[0]
                return ax_pt, ca, (radius if radius is not None else cr), True
        return None

    planes: list[tuple[list[float], list[float]]] = []
    cylinders: list[tuple[list[float], list[float], float | None]] = []
    if part_graph is not None:
        planes, cylinders = _extract_part_primitives(part_graph)

    # Always attempt analytical cylinder recovery even when anchor["dir"] is present,
    # because some CAD exporters emit a cylinder *surface* point in `near` rather than an axis point.
    if ak in ("cylinder", "cone", "axis", "circle") and part_graph is not None:
        axis_matches: list[tuple[list[float], list[float], float | None]] = []
        wall_matches: list[tuple[list[float], list[float], float | None]] = []
        for cp, ca, cr in cylinders:
            if u_hint is not None and abs(_dot(ca, u_hint)) < 1.0 - _ALIGN_TOL:
                continue
            d_axis = _pt_line_dist(p_near, cp, ca)
            if d_axis <= _LOCAL_MATCH_TOL_M:
                if not any(abs(_dot(ca, m[1])) >= 1.0 - _ALIGN_TOL and _pt_line_dist(cp, m[0], m[1]) <= _LOCAL_MATCH_TOL_M for m in axis_matches):
                    axis_matches.append((cp, ca, cr))
            else:
                match_r = cr if cr is not None else radius
                if match_r is not None and abs(d_axis - match_r) <= _LOCAL_MATCH_TOL_M:
                    if not any(abs(_dot(ca, m[1])) >= 1.0 - _ALIGN_TOL and _pt_line_dist(cp, m[0], m[1]) <= _LOCAL_MATCH_TOL_M for m in wall_matches):
                        wall_matches.append((cp, ca, cr))
        if len(axis_matches) == 1:
            cp, ca, cr = axis_matches[0]
            out_dir = u_hint if u_hint is not None else ca
            out_pt = _project_pt_to_line(p_near, cp, ca)
            return out_pt, out_dir, (radius if radius is not None else cr), True
        if not axis_matches and len(wall_matches) == 1:
            cp, ca, cr = wall_matches[0]
            out_dir = u_hint if u_hint is not None else ca
            out_pt = _project_pt_to_line(p_near, cp, ca)
            return out_pt, out_dir, (radius if radius is not None else cr), True

    if u_hint is not None:
        if ak in ("cylinder", "cone") and radius is not None and radius > _DIST_TOL_M:
            return p_near, u_hint, radius, False
        return p_near, u_hint, radius, True

    if part_graph is None:
        return None

    if ak in ("plane", "datum_plane"):
        matched_dirs: list[list[float]] = []
        for pp, pn in planes:
            dist = abs(_dot([p_near[i] - pp[i] for i in range(3)], pn))
            if dist <= _LOCAL_MATCH_TOL_M:
                if not any(abs(_dot(pn, md)) >= 1.0 - _ALIGN_TOL for md in matched_dirs):
                    matched_dirs.append(pn)
        if len(matched_dirs) == 1:
            return p_near, matched_dirs[0], radius, True
        return None

    return None


@dataclass
class DofAuditReport:
    """Result returned by :func:`audit_assembly_dof`."""

    ok: bool
    source: str
    status_classification: str
    has_ground: bool
    leaf_component_count: int
    total_coordinates: int
    constraint_rank: int
    system_dof: int
    isolated_axial_spin_dof: int
    coupled_mechanism_dof: int
    floating_components: list[str] = field(default_factory=list)
    isolated_spin_components: list[str] = field(default_factory=list)
    redundant_mate_ids: list[str] = field(default_factory=list)
    partially_redundant_mate_ids: list[str] = field(default_factory=list)
    components: list[dict[str, Any]] = field(default_factory=list)
    mates: list[dict[str, Any]] = field(default_factory=list)
    geometric_inconsistencies: list[dict[str, Any]] = field(default_factory=list)
    unresolved_mates: list[dict[str, Any]] = field(default_factory=list)
    unsupported_mates: list[dict[str, Any]] = field(default_factory=list)
    omitted_mates_hint: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    scope: str = "instantaneous_first_order_kinematics"
    finite_motion_certified: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "source": self.source,
            "scope": self.scope,
            "finite_motion_certified": self.finite_motion_certified,
            "status_classification": self.status_classification,
            "has_ground": self.has_ground,
            "leaf_component_count": self.leaf_component_count,
            "total_coordinates": self.total_coordinates,
            "constraint_rank": self.constraint_rank,
            "system_dof": self.system_dof,
            "isolated_axial_spin_dof": self.isolated_axial_spin_dof,
            "coupled_mechanism_dof": self.coupled_mechanism_dof,
            "floating_components": self.floating_components,
            "isolated_spin_components": self.isolated_spin_components,
            "redundant_mate_ids": self.redundant_mate_ids,
            "partially_redundant_mate_ids": self.partially_redundant_mate_ids,
            "components": self.components,
            "mates": self.mates,
            "geometric_inconsistencies": self.geometric_inconsistencies,
            "unresolved_mates": self.unresolved_mates,
            "unsupported_mates": self.unsupported_mates,
            "omitted_mates_hint": self.omitted_mates_hint,
            "warnings": self.warnings,
        }


def _lift_rows(
    rows6: list[list[float]],
    idx_of: dict[str, int],
    comp_a: str,
    comp_b: str | None,
) -> list[dict[int, float]]:
    lifted: list[dict[int, float]] = []
    ia = idx_of[comp_a]
    ib = idx_of[comp_b] if comp_b is not None else None
    for row in rows6:
        entry: dict[int, float] = {}
        for j, val in enumerate(row):
            if abs(val) > _ELIM_TOL:
                entry[6 * ia + j] = float(val)
        if ib is not None:
            for j, val in enumerate(row):
                if abs(val) > _ELIM_TOL:
                    col = 6 * ib + j
                    entry[col] = entry.get(col, 0.0) - float(val)
        lifted.append(entry)
    return lifted


def _compute_relative_dof(sb: _SparseBasis, idx_of: dict[str, int], comp_a: str, comp_b: str | None = None) -> tuple[int, list[list[float]]]:
    """Compute instantaneous DOF & free-twist basis of ``comp_a`` relative to ``comp_b`` (or world).

    For each of the 6 relative coordinates ``j``, reducing the coordinate row
    modulo RREF pivots expresses ``xi_j`` as a linear combination of the global
    free variables. The column space of that ``6 x |F|`` matrix in ``R^6`` is
    the exact projection of ``ker(A)`` onto the relative twist subspace.
    """
    eye6 = [[1.0 if i == j else 0.0 for j in range(6)] for i in range(6)]
    residual = [sb.reduce(r) for r in _lift_rows(eye6, idx_of, comp_a, comp_b)]
    cols: set[int] = set()
    for r in residual:
        cols.update(r.keys())
    if not cols:
        return 0, []
    sorted_cols = sorted(cols)
    free_basis = _orthonormal_basis_n([[r.get(c, 0.0) for r in residual] for c in sorted_cols])
    return len(free_basis), free_basis


def audit_assembly_dof(
    target: Path | str | dict[str, Any],
    *,
    base_dir: Path | str | None = None,
    exclude_mates: Iterable[str] | None = None,
) -> DofAuditReport:
    """Run a zero-CAD instantaneous 6-DOF constraint audit on an assembly IR or package."""
    excluded = set(exclude_mates or ())
    pkg_root: Path | None = None
    source_label = "<dict>"
    root_doc: dict[str, Any]

    if isinstance(target, dict):
        root_doc = target
        pkg_root = Path(base_dir) if base_dir is not None else None
    else:
        path = Path(target)
        source_label = str(path)
        if path.is_dir():
            manifest = _load_json(path / "manifest.json")
            entry_rel = manifest.get("entry") or manifest.get("assembly")
            if not isinstance(entry_rel, str):
                raise ValueError(f"Package {path} manifest lacks an assembly entry.")
            pkg_root = path
            root_doc = _load_json(path / entry_rel)
            source_label = str(path / entry_rel)
        else:
            root_doc = _load_json(path)
            if base_dir is not None:
                pkg_root = Path(base_dir)
            elif (path.parent.parent / "manifest.json").is_file():
                pkg_root = path.parent.parent
            else:
                pkg_root = path.parent

    leaves: dict[str, dict[str, Any]] = {}
    part_graphs: dict[str, dict[str, Any]] = {}
    collected_mates: list[tuple[str, bool, dict[str, Any]]] = []
    subasm_local_locks: dict[str, list[str]] = {}
    subasm_world_fixed: dict[str, bool] = {}

    def _expand(
        doc: dict[str, Any],
        prefix: str,
        r_parent: list[list[float]],
        t_parent: list[float],
        is_root: bool,
        parent_fixed: bool,
    ) -> None:
        nodes = doc.get("nodes") or []
        for node in nodes:
            if not isinstance(node, dict) or node.get("type") != "component":
                continue
            raw_id = str(node["id"])
            cid = f"{prefix}{raw_id}" if prefix else raw_id
            r_c, t_c = _rt_from_transform(node["transform"], str(node.get("rotation_order") or "row_major"))
            r_w, t_w = _compose_rt(r_parent, t_parent, r_c, t_c)
            is_fixed = bool(node.get("fixed") is True)
            sp = (node.get("source") or {}).get("path") if isinstance(node.get("source"), dict) else None
            sub_doc: dict[str, Any] | None = None
            if isinstance(sp, str) and pkg_root is not None:
                sp_path = pkg_root / sp.replace("\\", "/")
                if sp_path.is_file():
                    loaded = _load_json(sp_path)
                    if loaded.get("document_type") == "assembly" or any(
                        isinstance(sn, dict) and sn.get("type") in ("component", "mate")
                        for sn in (loaded.get("nodes") or [])
                    ):
                        sub_doc = loaded
                    else:
                        part_graphs[cid] = loaded
            if sub_doc is not None:
                sub_prefix = f"{cid}/"
                subasm_world_fixed[sub_prefix] = bool((is_root and is_fixed) or parent_fixed)
                subasm_local_locks[sub_prefix] = []
                _expand(sub_doc, sub_prefix, r_w, t_w, False, subasm_world_fixed[sub_prefix])
            else:
                leaves[cid] = {
                    "id": cid,
                    "rot": r_w,
                    "trans": t_w,
                    "fixed_world": bool((is_root and is_fixed) or (parent_fixed and is_fixed)),
                    "fixed_local_prefix": prefix if (not is_root and is_fixed) else None,
                    "part_graph": part_graphs.get(cid),
                    "axial_points": [],
                }
        for node in nodes:
            if not isinstance(node, dict) or node.get("type") != "mate":
                continue
            collected_mates.append((prefix, is_root, node))

    eye3 = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
    _expand(root_doc, "", eye3, [0.0, 0.0, 0.0], True, False)

    leaf_ids = list(leaves.keys())
    if not leaf_ids:
        return DofAuditReport(
            ok=False,
            source=source_label,
            status_classification="empty_assembly",
            has_ground=False,
            leaf_component_count=0,
            total_coordinates=0,
            constraint_rank=0,
            system_dof=0,
            isolated_axial_spin_dof=0,
            coupled_mechanism_dof=0,
            warnings=["Assembly contains zero leaf components."],
        )

    idx_of = {cid: i for i, cid in enumerate(leaf_ids)}
    all_pts = [leaves[cid]["trans"] for cid in leaf_ids]
    origin = [sum(p[i] for p in all_pts) / len(all_pts) for i in range(3)]
    scale = max([math.dist(p, origin) for p in all_pts] + [0.001])

    # Pre-seed ground constraints from component.fixed=true
    ground_constraints: list[tuple[str, str, list[dict[int, float]]]] = []
    has_ground = False
    eye6 = [[1.0 if i == j else 0.0 for j in range(6)] for i in range(6)]
    for cid in leaf_ids:
        if leaves[cid]["fixed_world"]:
            has_ground = True
            ground_constraints.append((f"fixed:{cid}", cid, _lift_rows(eye6, idx_of, cid, None)))
        elif leaves[cid]["fixed_local_prefix"] is not None:
            subasm_local_locks[leaves[cid]["fixed_local_prefix"]].append(cid)

    # Resolve mates into constraint blocks
    mate_blocks: list[dict[str, Any]] = []
    geometric_inconsistencies: list[dict[str, Any]] = []
    unresolved_mates: list[dict[str, Any]] = []
    unsupported_mates: list[dict[str, Any]] = []
    warnings: list[str] = []

    def _resolve_comp(prefix: str, raw_comp: str) -> str | None:
        if raw_comp == "@assembly":
            return "@assembly"
        cand = f"{prefix}{raw_comp}" if prefix else raw_comp
        if cand in leaves:
            return cand
        if raw_comp in leaves:
            return raw_comp
        # If raw_comp references a subassembly prefix, pick its first locally locked child
        sub_pref = f"{cand}/"
        if sub_pref in subasm_local_locks and subasm_local_locks[sub_pref]:
            return subasm_local_locks[sub_pref][0]
        return None

    def _world_side(cid: str, side: dict[str, Any]) -> tuple[list[float], list[float], float | None, str, str, bool] | None:
        sk = str(side.get("kind") or "")
        anc = side.get("anchor")
        if not isinstance(anc, dict):
            return None
        ak = str(anc.get("kind") or sk)
        if cid == "@assembly":
            pt_src = anc.get("axis_point") if isinstance(anc.get("axis_point"), list) and len(anc["axis_point"]) == 3 else anc.get("near")
            raw_dir = anc.get("dir")
            if not isinstance(pt_src, list) or len(pt_src) != 3 or not isinstance(raw_dir, list) or len(raw_dir) != 3:
                return None
            rad = float(anc["radius"]) if isinstance(anc.get("radius"), (int, float)) else None
            return [float(x) for x in pt_src], _unit([float(x) for x in raw_dir]), rad, sk, ak, True
        info = leaves[cid]
        res = _infer_local_anchor(anc, sk, info["part_graph"])
        if res is None:
            return None
        loc_pt, loc_dir, rad, ax_ok = res
        return _apply_pt(info["rot"], info["trans"], loc_pt), _apply_dir(info["rot"], loc_dir), rad, sk, ak, ax_ok

    for prefix, is_root, mate in collected_mates:
        mid = str(mate.get("id") or "<unnamed>")
        if mid in excluded:
            mate_blocks.append({"id": mid, "mate_type": mate.get("mate_type"), "status": "excluded", "rows": [], "raw_row_count": 0, "added_rank": 0})
            continue
        mt = str(mate.get("mate_type") or "")
        if mt in _UNSUPPORTED_MATE_TYPES:
            unsupported_mates.append({"id": mid, "mate_type": mt, "reason": "non_equality_or_transmission_mate_not_linearized"})
            mate_blocks.append({"id": mid, "mate_type": mt, "status": "unsupported", "rows": [], "raw_row_count": 0, "added_rank": 0})
            continue
        sides = mate.get("sides")
        if not isinstance(sides, list) or not sides:
            unresolved_mates.append({"id": mid, "mate_type": mt, "reason": "missing_sides"})
            continue

        if mt == "lock":
            if len(sides) == 1:
                raw_c = str(sides[0].get("component") or "")
                cid = _resolve_comp(prefix, raw_c)
                if cid is None or cid == "@assembly":
                    unresolved_mates.append({"id": mid, "mate_type": mt, "reason": f"unknown_component:{raw_c}"})
                    continue
                if is_root:
                    has_ground = True
                    lifted = _lift_rows(eye6, idx_of, cid, None)
                    mate_blocks.append({"id": mid, "mate_type": mt, "components": [cid], "status": "resolved", "rows": lifted, "raw_row_count": 6})
                else:
                    # Subassembly internal lock anchors that child to the subassembly reference frame
                    locked_list = subasm_local_locks.setdefault(prefix, [])
                    if cid not in locked_list:
                        locked_list.append(cid)
                    if subasm_world_fixed.get(prefix):
                        has_ground = True
                        lifted = _lift_rows(eye6, idx_of, cid, None)
                        mate_blocks.append({"id": mid, "mate_type": mt, "components": [cid], "status": "resolved", "rows": lifted, "raw_row_count": 6})
                    elif len(locked_list) > 1:
                        lifted = _lift_rows(eye6, idx_of, cid, locked_list[0])
                        mate_blocks.append({"id": mid, "mate_type": mt, "components": [locked_list[0], cid], "status": "resolved", "rows": lifted, "raw_row_count": 6})
                    else:
                        mate_blocks.append({"id": mid, "mate_type": mt, "components": [cid], "status": "subassembly_datum", "rows": [], "raw_row_count": 0})
                continue
            elif len(sides) == 2:
                c0 = _resolve_comp(prefix, str(sides[0].get("component") or ""))
                c1 = _resolve_comp(prefix, str(sides[1].get("component") or ""))
                if c0 is None or c1 is None or (c0 == "@assembly" and c1 == "@assembly"):
                    unresolved_mates.append({"id": mid, "mate_type": mt, "reason": "unresolved_lock_pair"})
                    continue
                a, b = (c1, None) if c0 == "@assembly" else ((c0, None) if c1 == "@assembly" else (c0, c1))
                if b is None:
                    has_ground = True
                lifted = _lift_rows(eye6, idx_of, a, b)
                mate_blocks.append({"id": mid, "mate_type": mt, "components": [c0, c1], "status": "resolved", "rows": lifted, "raw_row_count": 6})
                continue

        if len(sides) != 2:
            unresolved_mates.append({"id": mid, "mate_type": mt, "reason": f"expected_2_sides_got_{len(sides)}"})
            continue
        c0 = _resolve_comp(prefix, str(sides[0].get("component") or ""))
        c1 = _resolve_comp(prefix, str(sides[1].get("component") or ""))
        if c0 is None or c1 is None or (c0 == c1):
            unresolved_mates.append({"id": mid, "mate_type": mt, "reason": "unresolved_or_identical_components"})
            continue

        ws0 = _world_side(c0, sides[0])
        ws1 = _world_side(c1, sides[1])
        if ws0 is None or ws1 is None:
            unresolved_mates.append({"id": mid, "mate_type": mt, "reason": "missing_anchor_dir"})
            continue
        p0, u0, r0, sk0, ak0, ax_ok0 = ws0
        p1, u1, r1, sk1, ak1, ax_ok1 = ws1

        def _ps(pt: list[float]) -> list[float]:
            return [(pt[i] - origin[i]) / scale for i in range(3)]

        def _loc(nvec: list[float], pt_world: list[float]) -> list[float]:
            return list(nvec) + _cross(_ps(pt_world), nvec)

        p_mid = [0.5 * (p0[i] + p1[i]) for i in range(3)]
        rows6: list[list[float]] = []

        if mt == "concentric":
            if abs(_dot(u0, u1)) < 1.0 - _ALIGN_TOL:
                geometric_inconsistencies.append({"id": mid, "mate_type": mt, "reason": "axes_not_parallel", "abs_dot": abs(_dot(u0, u1))})
            else:
                rad_err = _pt_line_dist(p1, p0, u0)
                if rad_err > _DIST_TOL_M:
                    if not (ax_ok0 and ax_ok1):
                        r_bound = (r0 or 0.0) + (r1 or 0.0)
                        if rad_err <= r_bound + _DIST_TOL_M:
                            unresolved_mates.append({
                                "id": mid,
                                "mate_type": mt,
                                "reason": "cylinder_surface_point_missing_axis_point",
                                "gap_m": rad_err,
                                "radius_bound_m": r_bound,
                            })
                            continue
                    geometric_inconsistencies.append({"id": mid, "mate_type": mt, "reason": "concentric_radial_gap", "gap_m": rad_err})
            if c0 != "@assembly":
                leaves[c0]["axial_points"].append(p0)
            if c1 != "@assembly":
                leaves[c1]["axial_points"].append(p1)
            e1, e2 = _perpendiculars(u0)
            rows6 = [[0.0, 0.0, 0.0] + e1, [0.0, 0.0, 0.0] + e2, _loc(e1, p_mid), _loc(e2, p_mid)]

        elif mt == "coincident":
            if ak0 == "circle" and ak1 == "circle":
                if c0 != "@assembly":
                    leaves[c0]["axial_points"].append(p0)
                if c1 != "@assembly":
                    leaves[c1]["axial_points"].append(p1)
                if abs(_dot(u0, u1)) < 1.0 - _ALIGN_TOL:
                    geometric_inconsistencies.append({"id": mid, "mate_type": mt, "reason": "circles_not_coplanar_orientation", "abs_dot": abs(_dot(u0, u1))})
                gap = math.dist(p0, p1)
                if gap > _DIST_TOL_M:
                    geometric_inconsistencies.append({"id": mid, "mate_type": mt, "reason": "circle_center_gap", "gap_m": gap})
                e1, e2 = _perpendiculars(u0)
                rows6 = [[0.0, 0.0, 0.0] + e1, [0.0, 0.0, 0.0] + e2, _loc(e1, p_mid), _loc(e2, p_mid), _loc(u0, p_mid)]
            elif ak0 in ("plane", "datum_plane") and ak1 in ("plane", "datum_plane"):
                if abs(_dot(u0, u1)) < 1.0 - _ALIGN_TOL:
                    geometric_inconsistencies.append({"id": mid, "mate_type": mt, "reason": "planes_not_parallel", "abs_dot": abs(_dot(u0, u1))})
                sep = abs(_dot([p1[i] - p0[i] for i in range(3)], u0))
                if sep > _DIST_TOL_M:
                    geometric_inconsistencies.append({"id": mid, "mate_type": mt, "reason": "coincident_plane_gap", "gap_m": sep})
                e1, e2 = _perpendiculars(u0)
                rows6 = [[0.0, 0.0, 0.0] + e1, [0.0, 0.0, 0.0] + e2, _loc(u0, p_mid)]
            elif {ak0, ak1} & {"circle"} and {ak0, ak1} & {"plane", "datum_plane"}:
                pl_p, pl_u = (p0, u0) if ak0 in ("plane", "datum_plane") else (p1, u1)
                ci_p = p1 if ak0 in ("plane", "datum_plane") else p0
                sep = abs(_dot([ci_p[i] - pl_p[i] for i in range(3)], pl_u))
                if sep > _DIST_TOL_M:
                    geometric_inconsistencies.append({"id": mid, "mate_type": mt, "reason": "circle_plane_gap", "gap_m": sep})
                e1, e2 = _perpendiculars(pl_u)
                rows6 = [[0.0, 0.0, 0.0] + e1, [0.0, 0.0, 0.0] + e2, _loc(pl_u, ci_p)]
            elif ak0 in ("cylinder", "axis", "line") and ak1 in ("cylinder", "axis", "line"):
                e1, e2 = _perpendiculars(u0)
                rows6 = [[0.0, 0.0, 0.0] + e1, [0.0, 0.0, 0.0] + e2, _loc(e1, p_mid), _loc(e2, p_mid)]
            elif ak0 == "point" and ak1 == "point":
                rows6 = [_loc([1.0, 0.0, 0.0], p_mid), _loc([0.0, 1.0, 0.0], p_mid), _loc([0.0, 0.0, 1.0], p_mid)]
            elif "point" in (ak0, ak1) and ({ak0, ak1} & {"plane", "datum_plane"}):
                pl_u = u0 if ak0 in ("plane", "datum_plane") else u1
                rows6 = [_loc(pl_u, p_mid)]
            elif "point" in (ak0, ak1):
                ax_u = u0 if ak0 != "point" else u1
                e1, e2 = _perpendiculars(ax_u)
                rows6 = [_loc(e1, p_mid), _loc(e2, p_mid)]
            else:
                unsupported_mates.append({"id": mid, "mate_type": mt, "reason": f"unsupported_anchor_pair:{ak0}/{ak1}"})
                continue

        elif mt == "distance":
            if ak0 in ("plane", "datum_plane") and ak1 in ("plane", "datum_plane"):
                if abs(_dot(u0, u1)) < 1.0 - _ALIGN_TOL:
                    geometric_inconsistencies.append({"id": mid, "mate_type": mt, "reason": "distance_planes_not_parallel", "abs_dot": abs(_dot(u0, u1))})
                if isinstance(mate.get("value"), (int, float)):
                    expected_d = abs(float(mate["value"]))
                    actual_d = abs(_dot([p1[i] - p0[i] for i in range(3)], u0))
                    if abs(actual_d - expected_d) > _DIST_TOL_M:
                        geometric_inconsistencies.append({"id": mid, "mate_type": mt, "reason": "distance_value_mismatch", "expected_m": expected_d, "actual_m": actual_d})
                e1, e2 = _perpendiculars(u0)
                rows6 = [[0.0, 0.0, 0.0] + e1, [0.0, 0.0, 0.0] + e2, _loc(u0, p_mid)]
            else:
                unsupported_mates.append({"id": mid, "mate_type": mt, "reason": f"unsupported_distance_anchors:{ak0}/{ak1}"})
                continue

        elif mt == "parallel":
            if abs(_dot(u0, u1)) < 1.0 - _ALIGN_TOL:
                geometric_inconsistencies.append({"id": mid, "mate_type": mt, "reason": "not_parallel", "abs_dot": abs(_dot(u0, u1))})
            e1, e2 = _perpendiculars(u0)
            rows6 = [[0.0, 0.0, 0.0] + e1, [0.0, 0.0, 0.0] + e2]

        elif mt == "perpendicular":
            if abs(_dot(u0, u1)) > _ALIGN_TOL:
                geometric_inconsistencies.append({"id": mid, "mate_type": mt, "reason": "not_perpendicular", "abs_dot": abs(_dot(u0, u1))})
            cr = _cross(u0, u1)
            if _norm(cr) < 1e-6:
                unsupported_mates.append({"id": mid, "mate_type": mt, "reason": "degenerate_perpendicular"})
                continue
            rows6 = [[0.0, 0.0, 0.0] + _unit(cr)]

        elif mt == "angle":
            dot_val = max(-1.0, min(1.0, _dot(u0, u1)))
            if isinstance(mate.get("value"), (int, float)):
                target_ang = abs(float(mate["value"]))
                a_pos = math.acos(dot_val)
                a_sup = math.pi - a_pos
                ang_err = min(abs(a_pos - target_ang), abs(a_sup - target_ang))
                if ang_err > 5e-3:
                    # Also allow complementary angle for perpendicular-face normal definitions (e.g. pi/2 - theta)
                    comp_err = min(abs(abs(math.pi * 0.5 - a_pos) - target_ang), abs(abs(math.pi * 0.5 - a_sup) - target_ang))
                    if comp_err > 5e-3:
                        geometric_inconsistencies.append({"id": mid, "mate_type": mt, "reason": "angle_value_mismatch", "expected_rad": target_ang, "actual_rad": a_pos})
            cr = _cross(u0, u1)
            if _norm(cr) > 1e-5:
                rows6 = [[0.0, 0.0, 0.0] + _unit(cr)]
            else:
                e1, e2 = _perpendiculars(u0)
                rows6 = [[0.0, 0.0, 0.0] + e1, [0.0, 0.0, 0.0] + e2]

        elif mt == "tangent":
            if {ak0, ak1} == {"plane", "cylinder"} or ({ak0, ak1} == {"datum_plane", "cylinder"}):
                pl_p, pl_n = (p0, u0) if ak0 in ("plane", "datum_plane") else (p1, u1)
                cy_p, cy_u, cy_r = (p1, u1, r1) if ak0 in ("plane", "datum_plane") else (p0, u0, r0)
                if abs(_dot(pl_n, cy_u)) > _ALIGN_TOL:
                    geometric_inconsistencies.append({"id": mid, "mate_type": mt, "reason": "cylinder_axis_not_parallel_to_plane", "abs_dot": abs(_dot(pl_n, cy_u))})
                cr = _cross(cy_u, pl_n)
                rows6 = [_loc(pl_n, cy_p)]
                if _norm(cr) > 1e-6:
                    rows6.insert(0, [0.0, 0.0, 0.0] + _unit(cr))
            else:
                unsupported_mates.append({"id": mid, "mate_type": mt, "reason": f"unsupported_tangent_anchors:{ak0}/{ak1}"})
                continue

        else:
            unsupported_mates.append({"id": mid, "mate_type": mt, "reason": "unsupported_mate_type"})
            continue

        a_arg, b_arg = (c1, None) if c0 == "@assembly" else ((c0, None) if c1 == "@assembly" else (c0, c1))
        if b_arg is None:
            has_ground = True
        lifted = _lift_rows(rows6, idx_of, a_arg, b_arg)
        mate_blocks.append(
            {
                "id": mid,
                "mate_type": mt,
                "components": [c0, c1],
                "status": "resolved",
                "rows": lifted,
                "raw_row_count": len(lifted),
            }
        )

    # Build global sparse basis
    def _build_basis(skip_block_idx: int | None = None) -> tuple[_SparseBasis, list[int]]:
        sb = _SparseBasis()
        for _, _, g_rows in ground_constraints:
            for r in g_rows:
                sb.add(r)
        added_counts: list[int] = []
        for bidx, blk in enumerate(mate_blocks):
            if skip_block_idx is not None and bidx == skip_block_idx:
                added_counts.append(0)
                continue
            added = 0
            for r in blk["rows"]:
                if sb.add(r):
                    added += 1
            added_counts.append(added)
        return sb, added_counts

    sb_full, added_counts = _build_basis(skip_block_idx=None)
    total_coords = 6 * len(leaf_ids)
    full_rank = sb_full.rank
    system_dof = total_coords - full_rank

    # Order-independent leave-one-mate-out redundancy check.
    # Strictly redundant (safe to remove without changing system_dof): drop == 0.
    # Partially overlapping in a closed/parallel loop (removing increases system_dof by drop): 0 < drop < raw_row_count.
    redundant_mate_ids: list[str] = []
    partially_redundant_mate_ids: list[str] = []
    mate_reports: list[dict[str, Any]] = []
    for bidx, blk in enumerate(mate_blocks):
        entry: dict[str, Any] = {
            "id": blk["id"],
            "mate_type": blk["mate_type"],
            "status": blk["status"],
            "raw_row_count": blk["raw_row_count"],
            "added_rank": added_counts[bidx],
            "is_redundant": False,
            "is_redundant_in_loop": False,
            "is_partially_redundant_in_loop": False,
        }
        if blk["status"] == "resolved" and blk["raw_row_count"] > 0:
            sb_wo, _ = _build_basis(skip_block_idx=bidx)
            drop = full_rank - sb_wo.rank
            entry["rank_contribution_alone"] = drop
            if drop == 0:
                entry["is_redundant"] = True
                entry["is_redundant_in_loop"] = True
                redundant_mate_ids.append(blk["id"])
            elif drop < blk["raw_row_count"]:
                entry["is_partially_redundant_in_loop"] = True
                partially_redundant_mate_ids.append(blk["id"])
        mate_reports.append(entry)

    # Per-component remaining DOF & name-independent isolated axial spin detection
    component_reports: list[dict[str, Any]] = []
    floating_components: list[str] = []
    isolated_spin_components: list[str] = []
    for cid in leaf_ids:
        rem_dof, free_basis = _compute_relative_dof(sb_full, idx_of, cid, None)
        is_isolated_spin = False
        if rem_dof == 1 and has_ground:
            xi = free_basis[0]
            ia = idx_of[cid]
            local_vec = {6 * ia + j: xi[j] for j in range(6) if abs(xi[j]) > _ELIM_TOL}
            if sb_full.is_in_nullspace(local_vec):
                omega = [xi[3], xi[4], xi[5]]
                w_norm = _norm(omega)
                if w_norm > 1e-6:
                    # Check pure rotation (zero helical pitch) around an axial anchor or component origin
                    v_origin = [xi[0] * scale, xi[1] * scale, xi[2] * scale]
                    ref_pt = leaves[cid]["axial_points"][0] if leaves[cid]["axial_points"] else leaves[cid]["trans"]
                    r_rel = [ref_pt[i] - origin[i] for i in range(3)]
                    v_at_pt = [v_origin[i] + _cross(omega, r_rel)[i] for i in range(3)]
                    pitch = abs(_dot(v_at_pt, omega)) / (w_norm * w_norm)
                    if pitch <= 1e-4:
                        is_isolated_spin = True
                        isolated_spin_components.append(cid)
        if rem_dof == 6 and not leaves[cid]["fixed_world"]:
            floating_components.append(cid)
        component_reports.append(
            {
                "id": cid,
                "fixed_world": leaves[cid]["fixed_world"],
                "remaining_dof": rem_dof,
                "is_isolated_axial_spin": is_isolated_spin,
            }
        )

    isolated_spin_dof = len(isolated_spin_components)
    coupled_mechanism_dof = max(0, system_dof - isolated_spin_dof)

    if not has_ground:
        warnings.append("NO_GROUNDED_COMPONENT: assembly has no fixed component or world lock mate.")
    if floating_components:
        warnings.append(f"FLOATING_COMPONENTS: {len(floating_components)} component(s) retain full 6 DOF: {', '.join(floating_components[:5])}")
    if geometric_inconsistencies:
        warnings.append(f"GEOMETRIC_INCONSISTENCY: {len(geometric_inconsistencies)} mate(s) disagree with current component poses.")
    if unresolved_mates:
        warnings.append(f"UNRESOLVED_MATES: {len(unresolved_mates)} mate(s) could not be linearized (missing anchor dir/component).")

    # Scan manifest.json / compatibility.json for omitted transmission or sketch-lock mates/nodes.
    # Structured omitted_mates entries take precedence over fallback gaps[], with full deduplication.
    omitted_mates_hint: list[dict[str, Any]] = []
    seen_struct_keys: set[tuple[str, str, str]] = set()
    seen_struct_name_keys: set[tuple[str, str]] = set()
    seen_struct_types: set[str] = set()
    seen_gap_keys: set[tuple[str, str, str]] = set()

    def _add_structured_omitted(entry: Any, source: str) -> None:
        if isinstance(entry, str) and entry.strip():
            mtype = entry.strip().lower()
            key = (mtype, "", "")
            if key in seen_struct_keys:
                return
            seen_struct_keys.add(key)
            seen_struct_types.add(mtype)
            omitted_mates_hint.append(
                {
                    "source": source,
                    "mate_type": mtype,
                    "entry_kind": "node" if mtype in _OMITTED_NODE_TYPES else "mate",
                }
            )
            return
        if not isinstance(entry, dict):
            return
        raw_t = entry.get("mate_type") or entry.get("type")
        if not isinstance(raw_t, str) or not raw_t.strip():
            return
        mtype = raw_t.strip().lower()
        name_val = str(entry.get("name") or entry.get("node_id") or entry.get("id") or "").strip()
        reason_val = str(entry.get("reason") or "").strip()
        key = (mtype, name_val.lower(), reason_val.lower())
        if key in seen_struct_keys:
            return
        seen_struct_keys.add(key)
        seen_struct_types.add(mtype)
        if name_val:
            seen_struct_name_keys.add((mtype, name_val.lower()))
        raw_ek = str(entry.get("kind") or "").strip().lower()
        ek = "node" if (mtype in _OMITTED_NODE_TYPES or raw_ek in ("node", "feature")) else "mate"
        item: dict[str, Any] = {"source": source, "mate_type": mtype, "entry_kind": ek}
        if name_val:
            item["name"] = name_val
        if isinstance(entry.get("count"), int):
            item["count"] = entry["count"]
        if reason_val:
            item["reason"] = reason_val
        omitted_mates_hint.append(item)

    def _add_gap_omitted(gap: Any, source: str) -> None:
        mtype = _classify_gap_omitted_type(gap)
        if mtype is None:
            return
        if isinstance(gap, dict):
            name_val = str(gap.get("node_id") or gap.get("name") or gap.get("id") or "").strip()
            scope_val = str(gap.get("scope") or "").strip()
            code_val = str(gap.get("code") or "").strip()
            if name_val:
                if (mtype, name_val.lower()) in seen_struct_name_keys:
                    return
                gkey = (mtype, name_val.lower(), scope_val.lower())
            else:
                if mtype in seen_struct_types:
                    return
                gkey = (mtype, code_val.lower(), scope_val.lower())
            if gkey in seen_gap_keys:
                return
            seen_gap_keys.add(gkey)
            raw_ek = str(gap.get("kind") or "").strip().lower()
            ek = "node" if (mtype in _OMITTED_NODE_TYPES or raw_ek in ("node", "feature")) else "mate"
            item: dict[str, Any] = {
                "source": source,
                "mate_type": mtype,
                "entry_kind": ek,
                "detail": code_val or str(gap.get("message") or mtype),
            }
            if name_val:
                item["name"] = name_val
            if isinstance(gap.get("reason"), str) and gap["reason"].strip():
                item["reason"] = gap["reason"].strip()
            omitted_mates_hint.append(item)
        else:
            if mtype in seen_struct_types:
                return
            gkey = (mtype, str(gap).strip().lower(), "")
            if gkey in seen_gap_keys:
                return
            seen_gap_keys.add(gkey)
            omitted_mates_hint.append(
                {
                    "source": source,
                    "mate_type": mtype,
                    "entry_kind": "node" if mtype in _OMITTED_NODE_TYPES else "mate",
                    "detail": str(gap),
                }
            )

    if pkg_root is not None:
        manifest_path = pkg_root / "manifest.json"
        compat_candidates: list[Path] = []
        man_gaps: list[Any] = []
        if manifest_path.is_file():
            try:
                man = _load_json(manifest_path)
            except Exception:  # noqa: BLE001
                man = None
            if isinstance(man, dict):
                for entry in man.get("omitted_mates") or []:
                    _add_structured_omitted(entry, "manifest.omitted_mates")
                man_gaps = list(man.get("gaps") or [])
                if isinstance(man.get("compatibility_file"), str):
                    cp = pkg_root / man["compatibility_file"].replace("\\", "/")
                    if cp.is_file():
                        compat_candidates.append(cp)
        default_compat = pkg_root / "compatibility.json"
        if default_compat.is_file() and default_compat not in compat_candidates:
            compat_candidates.append(default_compat)
        compat_docs: list[tuple[Path, dict[str, Any]]] = []
        for cp in compat_candidates:
            try:
                cdoc = _load_json(cp)
            except Exception:  # noqa: BLE001
                continue
            if isinstance(cdoc, dict):
                compat_docs.append((cp, cdoc))
                for entry in cdoc.get("omitted_mates") or []:
                    _add_structured_omitted(entry, f"{cp.name}.omitted_mates")
                asms = cdoc.get("assemblies")
                if isinstance(asms, dict):
                    for akey in sorted(asms.keys()):
                        ainfo = asms[akey]
                        if isinstance(ainfo, dict):
                            for entry in ainfo.get("omitted_mates") or []:
                                _add_structured_omitted(entry, f"{cp.name}.assemblies.{akey}.omitted_mates")
        # Fallback gaps scan (deduplicated against structured omitted_mates and across manifest/compatibility mirrors)
        for gap in man_gaps:
            _add_gap_omitted(gap, "manifest.gaps")
        for cp, cdoc in compat_docs:
            for gap in cdoc.get("gaps") or []:
                _add_gap_omitted(gap, f"{cp.name}.gaps")

    if omitted_mates_hint and system_dof > 0:
        kinds = sorted({str(h["mate_type"]) for h in omitted_mates_hint})
        mate_cnt = sum(int(h.get("count", 1)) for h in omitted_mates_hint if h.get("entry_kind") != "node")
        node_cnt = sum(int(h.get("count", 1)) for h in omitted_mates_hint if h.get("entry_kind") == "node")
        warnings.append(
            f"OMITTED_MATES_HINT: {mate_cnt} omitted mate(s) and {node_cnt} omitted feature node(s) "
            f"({', '.join(kinds)}) may explain residual DOF ({system_dof})."
        )

    if not has_ground or floating_components:
        status_cls = "under_constrained_floating"
    elif system_dof == 0 and not redundant_mate_ids and not partially_redundant_mate_ids:
        status_cls = "fully_constrained_exact"
    elif system_dof == 0 and (redundant_mate_ids or partially_redundant_mate_ids):
        status_cls = "fully_constrained_over_constrained"
    elif coupled_mechanism_dof == 0 and isolated_spin_dof > 0:
        status_cls = "locked_with_isolated_spin"
    else:
        status_cls = "mechanism_movable"

    ok = len(geometric_inconsistencies) == 0 and len(unresolved_mates) == 0 and has_ground
    return DofAuditReport(
        ok=ok,
        source=source_label,
        status_classification=status_cls,
        has_ground=has_ground,
        leaf_component_count=len(leaf_ids),
        total_coordinates=total_coords,
        constraint_rank=full_rank,
        system_dof=system_dof,
        isolated_axial_spin_dof=isolated_spin_dof,
        coupled_mechanism_dof=coupled_mechanism_dof,
        floating_components=floating_components,
        isolated_spin_components=isolated_spin_components,
        redundant_mate_ids=redundant_mate_ids,
        partially_redundant_mate_ids=partially_redundant_mate_ids,
        components=component_reports,
        mates=mate_reports,
        geometric_inconsistencies=geometric_inconsistencies,
        unresolved_mates=unresolved_mates,
        unsupported_mates=unsupported_mates,
        omitted_mates_hint=omitted_mates_hint,
        warnings=warnings,
    )
