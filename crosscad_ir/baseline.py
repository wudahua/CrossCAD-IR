"""Pure-Python geometric & physical baseline comparator for CrossCAD-IR (MIT).

Zero numpy dependency. Implements symmetric 3x3 Jacobi eigendecomposition,
dual tolerance tiers (`core_strict` and `approximated`), approximated verdict
capping, and SW 2026 <-> Creo 10 3-sigma noise floor calibration metadata.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any

from crosscad_ir.units import is_finite_number, is_vec3, vec_cross, vec_dot, vec_norm


@dataclass(frozen=True)
class ToleranceProfile:
    name: str
    volume_rel: float
    surface_area_rel: float
    bbox_abs_m: float
    cg_dist_m: float
    principal_inertia_rel: float
    principal_axis_deg: float
    principal_degeneracy_rel: float = 1e-3

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


DEFAULT_CORE_TOLERANCES = ToleranceProfile(
    name="core_strict",
    volume_rel=1e-4,
    surface_area_rel=1e-4,
    bbox_abs_m=1e-5,
    cg_dist_m=1e-5,
    principal_inertia_rel=1e-4,
    principal_axis_deg=0.01,
    principal_degeneracy_rel=1e-3,
)

APPROX_TOLERANCES = ToleranceProfile(
    name="approximated",
    volume_rel=2e-3,
    surface_area_rel=3e-3,
    bbox_abs_m=5e-5,
    cg_dist_m=5e-5,
    principal_inertia_rel=2e-3,
    principal_axis_deg=0.5,
    principal_degeneracy_rel=1e-3,
)

CALIBRATION_METADATA: dict[str, Any] = {
    "status": "calibrated_sw2026_creo10",
    "sw_version": "34.0.0",
    "creo_version": "Creo Parametric 10.0.0.0 (release_numeric=42)",
    "calibrated_at": "2026-12-23T11:09:51.626682+00:00",
    "multiplier": 3.0,
    "noise_floor": {
        "volume_rel": 8.790608226695507e-08,
        "surface_area_rel": 3.1140685493025314e-09,
        "bbox_abs_m": 1.3732910156202816e-06,
        "cg_dist_m": 2.245198616840831e-09,
        "principal_inertia_rel": 2.5385417955011527e-07,
        "principal_axis_deg": 5.263014220319208e-06,
    },
}


def symmetric_eigen_3x3(mat: list[list[float]], *, max_iter: int = 50) -> tuple[list[float], list[list[float]]]:
    """Jacobi eigendecomposition of a 3x3 real symmetric matrix.

    Returns ``(eigenvalues_sorted_asc, eigenvectors_as_columns_sorted)``.
    """
    a = [[float(mat[i][j]) for j in range(3)] for i in range(3)]
    v = [[1.0 if i == j else 0.0 for j in range(3)] for i in range(3)]
    for _ in range(max_iter):
        # Find largest off-diagonal
        p, q, best = 0, 1, abs(a[0][1])
        for i, j in ((0, 2), (1, 2)):
            if abs(a[i][j]) > best:
                p, q, best = i, j, abs(a[i][j])
        if best <= 1e-15:
            break
        diff = a[q][q] - a[p][p]
        if abs(diff) <= 1e-30:
            t = 1.0 if a[p][q] >= 0.0 else -1.0
        else:
            tau = diff / (2.0 * a[p][q])
            t = (1.0 if tau >= 0.0 else -1.0) / (abs(tau) + math.sqrt(1.0 + tau * tau))
        c = 1.0 / math.sqrt(1.0 + t * t)
        s = t * c
        app, aqq, apq = a[p][p], a[q][q], a[p][q]
        a[p][p] = app - t * apq
        a[q][q] = aqq + t * apq
        a[p][q] = a[q][p] = 0.0
        for k in range(3):
            if k != p and k != q:
                akp, akq = a[k][p], a[k][q]
                a[k][p] = a[p][k] = c * akp - s * akq
                a[k][q] = a[q][k] = s * akp + c * akq
        for k in range(3):
            vkp, vkq = v[k][p], v[k][q]
            v[k][p] = c * vkp - s * vkq
            v[k][q] = s * vkp + c * vkq
    pairs = sorted(((a[i][i], [v[0][i], v[1][i], v[2][i]]) for i in range(3)), key=lambda x: x[0])
    return [p[0] for p in pairs], [p[1] for p in pairs]


def _extract_tensor(d: dict[str, Any]) -> list[list[float]] | None:
    ic = d.get("inertia_com_kg_m2") or d.get("inertia")
    if not isinstance(ic, dict):
        return None
    if not all(is_finite_number(ic.get(k)) for k in ("Ixx", "Iyy", "Izz")):
        return None
    ixx, iyy, izz = float(ic["Ixx"]), float(ic["Iyy"]), float(ic["Izz"])
    ixy = float(ic.get("Ixy") or 0.0)
    ixz = float(ic.get("Ixz") or 0.0)
    iyz = float(ic.get("Iyz") or 0.0)
    sign_mode = str(ic.get("inertia_product_sign") or "").strip().lower()
    if any(abs(v) > 1e-18 for v in (ixy, ixz, iyz)) and not sign_mode:
        raise ValueError("Non-zero products of inertia require explicit inertia_product_sign.")
    # Convert engineering (+int xy dm) to physics tensor (-int xy dm)
    s = -1.0 if sign_mode == "solidworks_engineering" else 1.0
    return [[ixx, s * ixy, s * ixz], [s * ixy, iyy, s * iyz], [s * ixz, s * iyz, izz]]


def _extract_bbox(d: dict[str, Any]) -> tuple[list[float], list[float]] | None:
    bb = d.get("tight_bbox_m") or d.get("bounding_box")
    if isinstance(bb, dict) and is_vec3(bb.get("min")) and is_vec3(bb.get("max")):
        return [float(c) for c in bb["min"]], [float(c) for c in bb["max"]]
    return None


def _extract_cg(d: dict[str, Any]) -> list[float] | None:
    cg = d.get("center_of_mass_m") or d.get("cog_m")
    if is_vec3(cg):
        return [float(c) for c in cg]
    return None


def compare(
    expected: dict[str, Any],
    actual: dict[str, Any],
    *,
    tier: str = "core_strict",
    approximated: bool = False,
) -> dict[str, Any]:
    """Compare two SI geometric baselines and return structured verdict & metrics."""
    tol = APPROX_TOLERANCES if (tier == "approximated" or approximated) else DEFAULT_CORE_TOLERANCES
    metrics: dict[str, float | None] = {
        "volume_rel": None,
        "surface_area_rel": None,
        "bbox_abs_m": None,
        "cg_dist_m": None,
        "principal_inertia_rel": None,
        "principal_axis_deg": None,
    }
    failures: list[str] = []
    unknowns: list[str] = []

    # Reject conservative bbox mismatch
    if expected.get("bbox_is_conservative") is True or actual.get("bbox_is_conservative") is True:
        unknowns.append("bbox_is_conservative=true cannot be compared against tight_bbox_m")

    # Volume
    ev, av = expected.get("volume_m3"), actual.get("volume_m3")
    if is_finite_number(ev) and is_finite_number(av) and abs(float(ev)) > 1e-18:
        vrel = abs(float(av) - float(ev)) / abs(float(ev))
        metrics["volume_rel"] = vrel
        if vrel > tol.volume_rel:
            failures.append(f"volume_rel={vrel:.3e} > {tol.volume_rel:.3e}")
    else:
        unknowns.append("volume_m3 missing or zero")

    # Surface area (optional if both absent, unknown if only one present)
    ea, aa = expected.get("surface_area_m2"), actual.get("surface_area_m2")
    if is_finite_number(ea) and is_finite_number(aa) and abs(float(ea)) > 1e-18:
        arel = abs(float(aa) - float(ea)) / abs(float(ea))
        metrics["surface_area_rel"] = arel
        if arel > tol.surface_area_rel:
            failures.append(f"surface_area_rel={arel:.3e} > {tol.surface_area_rel:.3e}")
    elif (ea is not None) != (aa is not None):
        unknowns.append("surface_area_m2 present on only one side")

    # Bounding box
    ebb, abb = _extract_bbox(expected), _extract_bbox(actual)
    if ebb and abb:
        bdiff = max(
            max(abs(a - b) for a, b in zip(ebb[0], abb[0])),
            max(abs(a - b) for a, b in zip(ebb[1], abb[1])),
        )
        metrics["bbox_abs_m"] = bdiff
        if bdiff > tol.bbox_abs_m:
            failures.append(f"bbox_abs_m={bdiff:.3e} > {tol.bbox_abs_m:.3e}")
    else:
        unknowns.append("tight_bbox_m missing")

    # Center of mass
    ecg, acg = _extract_cg(expected), _extract_cg(actual)
    if ecg and acg:
        cdist = math.sqrt(sum((a - b) ** 2 for a, b in zip(ecg, acg)))
        metrics["cg_dist_m"] = cdist
        if cdist > tol.cg_dist_m:
            failures.append(f"cg_dist_m={cdist:.3e} > {tol.cg_dist_m:.3e}")
    else:
        unknowns.append("center_of_mass_m missing")

    # Principal inertia (optional when both omit inertia)
    try:
        et = _extract_tensor(expected)
        at = _extract_tensor(actual)
    except ValueError as exc:
        et, at = None, None
        unknowns.append(str(exc))
    if et is not None and at is not None:
        em, evec = symmetric_eigen_3x3(et)
        am, avec = symmetric_eigen_3x3(at)
        scale = max(abs(x) for x in em) or 1.0
        irel = max(abs(a - b) / scale for a, b in zip(am, em))
        metrics["principal_inertia_rel"] = irel
        if irel > tol.principal_inertia_rel:
            failures.append(f"principal_inertia_rel={irel:.3e} > {tol.principal_inertia_rel:.3e}")
        # Axis angle check only for non-degenerate axes
        max_ang = 0.0
        for i in range(3):
            degen = any(
                abs(em[i] - em[j]) / scale < tol.principal_degeneracy_rel
                for j in range(3) if j != i
            )
            if degen:
                continue
            dot = abs(vec_dot(evec[i], avec[i]))
            cross_n = vec_norm(vec_cross(evec[i], avec[i]))
            ang = math.degrees(math.atan2(cross_n, dot))
            max_ang = max(max_ang, ang)
        metrics["principal_axis_deg"] = max_ang
        if max_ang > tol.principal_axis_deg:
            failures.append(f"principal_axis_deg={max_ang:.4f} > {tol.principal_axis_deg:.4f}")

    if failures:
        verdict = "FAIL"
    elif unknowns:
        verdict = "UNKNOWN"
    else:
        verdict = "PASS_APPROXIMATED" if (tier == "approximated" or approximated) else "PASS_CORE_STRICT"

    return {
        "verdict": verdict,
        "tier": tol.name,
        "capped": bool(approximated),
        "metrics": metrics,
        "failures": failures,
        "unknowns": unknowns,
    }
