"""Pure-Python geometric & physical baseline comparator for CrossCAD-IR (MIT).

Zero numpy dependency. Implements symmetric 3x3 Jacobi eigendecomposition,
dual tolerance tiers (`core_strict` and `approximated`), approximated verdict
capping, and SW 2026 <-> Creo 10 3-sigma noise floor calibration metadata.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from crosscad_ir._paths import repo_root_or_cwd
from crosscad_ir.units import is_finite_number, is_vec3, vec_cross, vec_dot, vec_norm

VALID_OUTPUT_KINDS: tuple[str, ...] = ("solid", "open_sheet", "assembly")
STANDARD_METRICS: tuple[str, ...] = (
    "volume_rel",
    "surface_area_rel",
    "bbox_abs_m",
    "cg_dist_m",
    "principal_inertia_rel",
    "principal_axis_deg",
)
_SOLID_PRODUCING_NODE_TYPES = frozenset({
    "box", "extrude", "revolve", "sweep", "loft", "thicken",
    "sheet_metal", "sketched_bend", "edge_flange", "hem", "rib", "combine",
})
_OPEN_SURFACE_PRODUCING_NODE_TYPES = frozenset({
    "surface_extrude", "surface_loft", "surface_planar", "knit_surface",
    "trim_surface", "surface_revolve", "surface_sweep", "surface_offset", "surface_fill",
})
_LEGACY_OPEN_SURFACE_TOKENS: tuple[str, ...] = ("surface_offset_open", "surface_1_1_", "surface_fill")


def _validate_output_kind(output_kind: str) -> str:
    if output_kind not in VALID_OUTPUT_KINDS:
        raise ValueError(f"Unsupported output_kind={output_kind!r}; expected one of {VALID_OUTPUT_KINDS}.")
    return output_kind


def required_metrics_for_kind(output_kind: str) -> tuple[str, ...]:
    """Return the mandatory L3 comparison metrics for the given product output_kind."""
    kind = _validate_output_kind(output_kind)
    if kind == "open_sheet":
        return ("surface_area_rel", "bbox_abs_m", "cg_dist_m")
    if kind == "assembly":
        return ("volume_rel", "bbox_abs_m", "cg_dist_m")
    return ("volume_rel", "surface_area_rel", "bbox_abs_m", "cg_dist_m")


def not_applicable_metrics_for_kind(output_kind: str) -> tuple[str, ...]:
    """Return the standard metrics that are not applicable for the given output_kind."""
    kind = _validate_output_kind(output_kind)
    if kind == "open_sheet":
        return ("volume_rel", "principal_inertia_rel", "principal_axis_deg")
    if kind == "assembly":
        return ("principal_inertia_rel", "principal_axis_deg")
    return ()


def infer_graph_output_kind(graph: dict[str, Any]) -> str:
    """Infer output_kind ('solid'|'open_sheet'|'assembly') from IR graph structure."""
    if graph.get("document_type") == "assembly":
        return "assembly"
    nodes = [n for n in (graph.get("nodes") or []) if isinstance(n, dict)]
    ntypes = {n.get("type") for n in nodes}
    if ntypes.intersection({"component", "mate"}):
        return "assembly"
    has_solid = bool(ntypes.intersection(_SOLID_PRODUCING_NODE_TYPES)) or any(
        n.get("type") == "knit_surface" and (n.get("try_form_solid") is True or n.get("create_solid") is True)
        for n in nodes
    )
    has_open_surf = bool(ntypes.intersection(_OPEN_SURFACE_PRODUCING_NODE_TYPES))
    if not has_solid and has_open_surf:
        return "open_sheet"
    return "solid"


def infer_fixture_output_kind(
    fixture: str,
    *,
    repo_root: Path | None = None,
    explicit_kind: str | None = None,
) -> str:
    """Resolve output_kind from explicit declaration, IR graph, or legacy filename fallback."""
    if explicit_kind is not None:
        return _validate_output_kind(explicit_kind)
    root = repo_root or repo_root_or_cwd()
    fixture_path = root / fixture
    if fixture_path.is_file():
        try:
            data = json.loads(fixture_path.read_text(encoding="utf-8-sig"))
        except Exception:  # noqa: BLE001
            data = None
        if isinstance(data, dict) and isinstance(data.get("nodes"), list):
            return infer_graph_output_kind(data)
    # Fallback strictly for synthetic test paths without an on-disk IR file
    if "/assemblies/" in fixture:
        return "assembly"
    if any(tok in fixture for tok in _LEGACY_OPEN_SURFACE_TOKENS):
        return "open_sheet"
    return "solid"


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


def _as_vec3_any(val: Any) -> list[float] | None:
    if is_vec3(val):
        return [float(c) for c in val]
    if isinstance(val, dict) and all(is_finite_number(val.get(k)) for k in ("x", "y", "z")):
        return [float(val["x"]), float(val["y"]), float(val["z"])]
    return None


def _is_conservative_bbox_marker(raw: dict[str, Any], bb: Any) -> bool:
    if raw.get("bbox_is_conservative") is True:
        return True
    if isinstance(bb, dict) and bb.get("bbox_is_conservative") is True:
        return True
    for src in (raw, bb if isinstance(bb, dict) else {}):
        for key in ("basis", "bbox_basis", "bbox_method"):
            val = src.get(key)
            if isinstance(val, str):
                low = val.lower()
                if "body_box" in low or "getbodybox" in low:
                    return True
    return False


def normalize_baseline_dict(raw: dict[str, Any]) -> dict[str, Any]:
    """Flatten nested ``crosscad-package/1`` baseline dialects per EXCHANGE_PROFILE §7.2.

    Supports nested ``mass_properties.{volume_m3,surface_area_m2,center_of_mass_m,inertia_com_kg_m2}``,
    ``{x,y,z}`` point dicts, ``bbox_meters``/``bbox`` with ``min_x..max_z``, and conservative
    bounding-box markers (``body_box`` / ``GetBodyBox``).
    """
    if not isinstance(raw, dict):
        return raw
    out = dict(raw)
    mp = raw.get("mass_properties")
    if isinstance(mp, dict):
        if out.get("volume_m3") is None:
            for vk in ("volume_m3", "volume"):
                if mp.get(vk) is not None:
                    out["volume_m3"] = mp[vk]
                    break
        if out.get("surface_area_m2") is None:
            for ak in ("surface_area_m2", "surface_area"):
                if mp.get(ak) is not None:
                    out["surface_area_m2"] = mp[ak]
                    break
        if _extract_cg(out) is None:
            for ck in ("center_of_mass_m", "cg", "cog_m"):
                cg_vec = _as_vec3_any(mp.get(ck))
                if cg_vec is not None:
                    out["center_of_mass_m"] = cg_vec
                    break
        if out.get("inertia_com_kg_m2") is None and out.get("inertia") is None:
            ic = mp.get("inertia_com_kg_m2")
            if isinstance(ic, dict):
                ic_copy = dict(ic)
                if not ic_copy.get("inertia_product_sign"):
                    sign_val = mp.get("inertia_product_sign") or raw.get("inertia_product_sign")
                    if sign_val:
                        ic_copy["inertia_product_sign"] = sign_val
                out["inertia_com_kg_m2"] = ic_copy

    for ck in ("center_of_mass_m", "area_centroid_m", "cog_m", "cg"):
        if isinstance(out.get(ck), dict):
            cg_vec = _as_vec3_any(out[ck])
            if cg_vec is not None:
                out[ck] = cg_vec

    if out.get("tight_bbox_m") is None:
        for bk in ("bbox_meters", "bbox", "bounding_box"):
            cand = out.get(bk)
            if isinstance(cand, dict):
                if is_vec3(cand.get("min")) and is_vec3(cand.get("max")):
                    out["tight_bbox_m"] = cand
                    break
                if all(is_finite_number(cand.get(k)) for k in ("min_x", "min_y", "min_z", "max_x", "max_y", "max_z")):
                    norm_bb = dict(cand)
                    norm_bb["min"] = [float(cand["min_x"]), float(cand["min_y"]), float(cand["min_z"])]
                    norm_bb["max"] = [float(cand["max_x"]), float(cand["max_y"]), float(cand["max_z"])]
                    out["tight_bbox_m"] = norm_bb
                    break

    bb_obj = out.get("tight_bbox_m") or out.get("bbox_meters") or out.get("bbox") or out.get("bounding_box")
    if _is_conservative_bbox_marker(out, bb_obj):
        out["bbox_is_conservative"] = True

    return out


def _extract_bbox(d: dict[str, Any]) -> tuple[list[float], list[float]] | None:
    for bk in ("tight_bbox_m", "bbox_meters", "bbox", "bounding_box"):
        bb = d.get(bk)
        if isinstance(bb, dict):
            if is_vec3(bb.get("min")) and is_vec3(bb.get("max")):
                return [float(c) for c in bb["min"]], [float(c) for c in bb["max"]]
            if all(is_finite_number(bb.get(k)) for k in ("min_x", "min_y", "min_z", "max_x", "max_y", "max_z")):
                return (
                    [float(bb["min_x"]), float(bb["min_y"]), float(bb["min_z"])],
                    [float(bb["max_x"]), float(bb["max_y"]), float(bb["max_z"])],
                )
    return None


def _extract_cg(d: dict[str, Any]) -> list[float] | None:
    for ck in ("center_of_mass_m", "area_centroid_m", "cog_m", "cg"):
        vec = _as_vec3_any(d.get(ck))
        if vec is not None:
            return vec
    return None


def _compare_open_sheet_invariants(
    expected: dict[str, Any],
    actual: dict[str, Any],
    tol: ToleranceProfile,
    failures: list[str],
    unknowns: list[str],
) -> None:
    for count_key in ("solid_count", "body_count"):
        val = actual.get(count_key)
        if is_finite_number(val) and float(val) > 0:
            failures.append(f"open_sheet fake solid: {count_key}={val} > 0")
            break
    else:
        av = actual.get("volume_m3")
        if is_finite_number(av) and float(av) > 1e-12:
            failures.append(f"open_sheet fake solid: volume_m3={float(av):.3e} > 1.000e-12")

    for int_key in ("boundary_loops", "connected_components"):
        if int_key in expected and expected.get(int_key) is not None:
            exp_i = expected[int_key]
            act_i = actual.get(int_key)
            if act_i is None or isinstance(act_i, bool) or not isinstance(act_i, int):
                unknowns.append(f"{int_key} missing")
            elif int(act_i) != int(exp_i):
                failures.append(f"{int_key}={act_i} != expected {exp_i}")

    if "signed_shift_m" in expected and is_finite_number(expected.get("signed_shift_m")):
        exp_s = float(expected["signed_shift_m"])
        act_s = actual.get("signed_shift_m")
        if not is_finite_number(act_s):
            unknowns.append("signed_shift_m missing")
        elif abs(float(act_s) - exp_s) > tol.cg_dist_m:
            failures.append(f"signed_shift_abs_m={abs(float(act_s) - exp_s):.3e} > {tol.cg_dist_m:.3e}")

    if "normal_dir" in expected and expected.get("normal_dir") is not None:
        en_raw = expected["normal_dir"]
        an_raw = actual.get("normal_dir")
        if not is_vec3(an_raw):
            unknowns.append("normal_dir missing")
        elif not is_vec3(en_raw):
            unknowns.append("expected normal_dir invalid")
        else:
            en_len = vec_norm(en_raw)
            an_len = vec_norm(an_raw)
            if en_len <= 1e-12 or an_len <= 1e-12:
                failures.append("normal_dir has zero length")
            else:
                en = [float(c) / en_len for c in en_raw]
                an = [float(c) / an_len for c in an_raw]
                dot_val = vec_dot(en, an)
                cross_n = vec_norm(vec_cross(en, an))
                ang_deg = math.degrees(math.atan2(cross_n, dot_val))
                max_ang = 0.5 if tol.name == "core_strict" else 2.0
                if dot_val < 0.0:
                    failures.append(f"normal reversed (angle={ang_deg:.4f} deg)")
                elif ang_deg > max_ang:
                    failures.append(f"normal_deg={ang_deg:.4f} > {max_ang:.4f}")


def compare(
    expected: dict[str, Any],
    actual: dict[str, Any],
    *,
    tier: str = "core_strict",
    approximated: bool = False,
    output_kind: str | None = None,
) -> dict[str, Any]:
    """Compare two SI geometric baselines and return structured verdict & metrics."""
    expected = normalize_baseline_dict(expected)
    actual = normalize_baseline_dict(actual)
    eff_kind = _validate_output_kind(
        output_kind or expected.get("output_kind") or actual.get("output_kind") or "solid"
    )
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

    if eff_kind == "open_sheet":
        # Open sheets have zero solid volume; verify no fake solid and require area/bbox/centroid.
        ea, aa = expected.get("surface_area_m2"), actual.get("surface_area_m2")
        if is_finite_number(ea) and is_finite_number(aa) and abs(float(ea)) > 1e-18:
            arel = abs(float(aa) - float(ea)) / abs(float(ea))
            metrics["surface_area_rel"] = arel
            if arel > tol.surface_area_rel:
                failures.append(f"surface_area_rel={arel:.3e} > {tol.surface_area_rel:.3e}")
        else:
            unknowns.append("surface_area_m2 missing or zero")
    else:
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

    # Center of mass / area centroid
    ecg, acg = _extract_cg(expected), _extract_cg(actual)
    if ecg and acg:
        cdist = math.sqrt(sum((a - b) ** 2 for a, b in zip(ecg, acg)))
        metrics["cg_dist_m"] = cdist
        if cdist > tol.cg_dist_m:
            failures.append(f"cg_dist_m={cdist:.3e} > {tol.cg_dist_m:.3e}")
    else:
        unknowns.append("area_centroid_m/center_of_mass_m missing" if eff_kind == "open_sheet" else "center_of_mass_m missing")

    if eff_kind == "open_sheet":
        _compare_open_sheet_invariants(expected, actual, tol, failures, unknowns)
    else:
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

    na_metrics = set(not_applicable_metrics_for_kind(eff_kind))
    metric_states = {
        key: ("measured" if metrics.get(key) is not None else ("not_applicable" if key in na_metrics else "unmeasured"))
        for key in STANDARD_METRICS
    }

    return {
        "verdict": verdict,
        "output_kind": eff_kind,
        "tier": tol.name,
        "capped": bool(approximated),
        "metrics": metrics,
        "metric_states": metric_states,
        "failures": failures,
        "unknowns": unknowns,
    }
