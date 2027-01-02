"""Transparent CrossCAD-IR dialect normalizer (MIT).

Always works on a deep copy and returns `(normalized_graph, applied_rules)` so
no rewrite is ever silent.
"""

from __future__ import annotations

import copy
import math
from typing import Any

from crosscad_ir.units import is_finite_number, is_positive_number, is_vec3, vec_cross, vec_dot, vec_norm


def _clean_vec3(v: list[float]) -> list[float]:
    return [0.0 if abs(float(c)) == 0.0 else float(c) for c in v]

_SOURCE_CAD_BASIS_DEFAULTS: dict[str, str] = {
    "solidworks": "canonical_datum",
    "creo": "sketch_frame",
    "catia": "sketch_frame",
    "freecad": "sketch_frame",
}

_EXTRUDE_END_CONDITIONS = frozenset({
    "blind", "through_all", "mid_plane", "up_to_surface",
    "offset_from_surface", "up_to_body", "up_to_next", "through_all_both",
})


def normalize(
    graph: Any,
    *,
    target_profile: str | None = None,
) -> tuple[Any, list[dict[str, Any]]]:
    """Normalize known legacy/dialect encodings transparently.

    Returns ``(new_graph, applied)`` where each item in ``applied`` documents
    ``rule``, ``path``, ``from``, and ``to``.
    """
    if not isinstance(graph, dict):
        return graph, []

    out = copy.deepcopy(graph)
    applied: list[dict[str, Any]] = []

    # 1. Legacy schema alias 0.8.0-draft -> 0.8.0-mechdog-draft
    sv = out.get("schema_version")
    if sv == "0.8.0-draft":
        out["schema_version"] = "0.8.0-mechdog-draft"
        applied.append(
            {
                "rule": "schema.0_8_0_draft_alias",
                "path": "$.schema_version",
                "from": "0.8.0-draft",
                "to": "0.8.0-mechdog-draft",
            }
        )

    # 2. Target profile upgrade / extrude_direction_basis inference for >= 1.2
    eff_target = target_profile
    if eff_target is None:
        if out.get("schema_version") == "crosscad-ir/1.5":
            eff_target = "1.5"
        elif out.get("schema_version") == "crosscad-ir/1.4":
            eff_target = "1.4"
        elif out.get("schema_version") == "crosscad-ir/1.3":
            eff_target = "1.3"
        elif out.get("schema_version") == "crosscad-ir/1.2":
            eff_target = "1.2"
    target_v15 = eff_target in ("1.5", "1.5.0", "crosscad-ir/1.5")
    target_v14 = eff_target in ("1.4", "1.4.0", "crosscad-ir/1.4")
    target_v13 = eff_target in ("1.3", "1.3.0", "crosscad-ir/1.3")
    target_v12 = eff_target in ("1.2", "1.2.0", "crosscad-ir/1.2")
    if target_v12 or target_v13 or target_v14 or target_v15:
        desired_sv = (
            "crosscad-ir/1.5"
            if target_v15
            else ("crosscad-ir/1.4" if target_v14 else ("crosscad-ir/1.3" if target_v13 else "crosscad-ir/1.2"))
        )
        upgradable = (
            ("crosscad-ir/1.0", "crosscad-ir/1.1", "crosscad-ir/1.2", "crosscad-ir/1.3", "crosscad-ir/1.4")
            if target_v15
            else (
                ("crosscad-ir/1.0", "crosscad-ir/1.1", "crosscad-ir/1.2", "crosscad-ir/1.3")
                if target_v14
                else (("crosscad-ir/1.0", "crosscad-ir/1.1", "crosscad-ir/1.2") if target_v13 else ("crosscad-ir/1.0", "crosscad-ir/1.1"))
            )
        )
        if out.get("schema_version") in upgradable:
            old_sv = out["schema_version"]
            out["schema_version"] = desired_sv
            applied.append(
                {
                    "rule": "schema.target_profile_upgrade",
                    "path": "$.schema_version",
                    "from": old_sv,
                    "to": desired_sv,
                }
            )
        if out.get("extrude_direction_basis") is None:
            src = str(out.get("source_cad") or "").strip().lower()
            inferred = _SOURCE_CAD_BASIS_DEFAULTS.get(src)
            if inferred:
                out["extrude_direction_basis"] = inferred
                applied.append(
                    {
                        "rule": "extrude_direction_basis.infer",
                        "path": "$.extrude_direction_basis",
                        "from": None,
                        "to": inferred,
                    }
                )

    # 3. Per-node transparent normalizations
    nodes = out.get("nodes")
    if isinstance(nodes, list):
        sketch_normals: dict[str, list[float]] = {}
        for idx, node in enumerate(nodes):
            if not isinstance(node, dict):
                continue
            ntype = node.get("type")

            if ntype == "sketch" and isinstance(node.get("id"), str) and isinstance(node.get("frame"), dict):
                fr = node["frame"]
                xd, yd = fr.get("xdir"), fr.get("ydir")
                if is_vec3(xd) and is_vec3(yd):
                    if abs(vec_norm(xd) - 1.0) <= 1e-6 and abs(vec_norm(yd) - 1.0) <= 1e-6 and abs(vec_dot(xd, yd)) <= 1e-6:
                        sketch_normals[node["id"]] = _clean_vec3(vec_cross(xd, yd))

            # circle.radius -> diameter (when diameter is absent)
            if ntype == "sketch" and isinstance(node.get("profile"), list):
                for pidx, prim in enumerate(node["profile"]):
                    if (
                        isinstance(prim, dict)
                        and prim.get("kind") == "circle"
                        and prim.get("diameter") is None
                        and is_positive_number(prim.get("radius"))
                    ):
                        diam = float(prim["radius"]) * 2.0
                        prim["diameter"] = diam
                        applied.append(
                            {
                                "rule": "circle.radius_to_diameter",
                                "path": f"$.nodes[{idx}].profile[{pidx}]",
                                "from": {"radius": prim["radius"]},
                                "to": {"diameter": diam},
                            }
                        )

            # helix.reverse -> reverse_direction (preserve original key)
            if ntype == "helix" and "reverse" in node and "reverse_direction" not in node:
                val = bool(node["reverse"])
                node["reverse_direction"] = val
                applied.append(
                    {
                        "rule": "helix.reverse_alias",
                        "path": f"$.nodes[{idx}].reverse_direction",
                        "from": {"reverse": node["reverse"]},
                        "to": {"reverse_direction": val},
                    }
                )

            # extrude.end_condition (legacy SW alias) -> canonical extrude.end
            if ntype == "extrude" and "end_condition" in node:
                raw_ec = node["end_condition"]
                if isinstance(raw_ec, str) and raw_ec in _EXTRUDE_END_CONDITIONS:
                    if "end" not in node or node.get("end") is None:
                        node.pop("end_condition")
                        node["end"] = raw_ec
                        applied.append(
                            {
                                "rule": "extrude.end_condition_to_end",
                                "path": f"$.nodes[{idx}].end",
                                "from": {"end_condition": raw_ec},
                                "to": {"end": raw_ec},
                            }
                        )
                    elif node.get("end") == raw_ec:
                        node.pop("end_condition")
                        applied.append(
                            {
                                "rule": "extrude.end_condition_to_end",
                                "path": f"$.nodes[{idx}].end",
                                "from": {"end": raw_ec, "end_condition": raw_ec},
                                "to": {"end": raw_ec},
                            }
                        )

            # surface_cut legacy direction aliases -> canonical side ('positive'|'negative')
            if ntype == "surface_cut":
                resolved_values: list[str] = []
                raw_from: dict[str, Any] = {}
                needs_rewrite = False
                if "side" in node:
                    raw_side = node["side"]
                    raw_from["side"] = raw_side
                    if raw_side in ("positive", "side1"):
                        resolved_values.append("positive")
                        if raw_side != "positive":
                            needs_rewrite = True
                    elif raw_side in ("negative", "flip", "side2"):
                        resolved_values.append("negative")
                        if raw_side != "negative":
                            needs_rewrite = True
                    else:
                        resolved_values = []
                if "flip_side" in node and isinstance(node["flip_side"], bool):
                    raw_from["flip_side"] = node["flip_side"]
                    resolved_values.append("negative" if node["flip_side"] else "positive")
                    needs_rewrite = True
                if "flip" in node and isinstance(node["flip"], bool):
                    # Calibrated on SW 2026 SP0.0 (34.0.0.5070): InsertCutSurface(flip=True)
                    # removes +normal side (canonical side='positive'), flip=False removes -normal ('negative').
                    raw_from["flip"] = node["flip"]
                    resolved_values.append("positive" if node["flip"] else "negative")
                    needs_rewrite = True
                if needs_rewrite and resolved_values and len(set(resolved_values)) == 1:
                    # Only rewrite when all present direction indicators agree (never guess on conflict).
                    if "side" in node and node["side"] not in ("positive", "side1", "negative", "flip", "side2"):
                        pass
                    else:
                        canon_side = resolved_values[0]
                        node.pop("flip_side", None)
                        node.pop("flip", None)
                        node["side"] = canon_side
                        applied.append(
                            {
                                "rule": "surface_cut.direction_to_side",
                                "path": f"$.nodes[{idx}].side",
                                "from": raw_from,
                                "to": {"side": canon_side},
                            }
                        )

            # surface_offset.reverse (legacy CATIA alias) -> canonical reversed
            if ntype == "surface_offset" and "reverse" in node:
                raw_rev = node.get("reverse")
                has_canon = "reversed" in node and node.get("reversed") is not None
                if isinstance(raw_rev, bool):
                    if not has_canon:
                        node.pop("reverse")
                        node["reversed"] = raw_rev
                        applied.append(
                            {
                                "rule": "surface_offset.reverse_to_reversed",
                                "path": f"$.nodes[{idx}].reversed",
                                "from": {"reverse": raw_rev},
                                "to": {"reversed": raw_rev},
                            }
                        )
                    elif isinstance(node.get("reversed"), bool) and node["reversed"] == raw_rev:
                        node.pop("reverse")
                        applied.append(
                            {
                                "rule": "surface_offset.reverse_to_reversed",
                                "path": f"$.nodes[{idx}].reversed",
                                "from": {"reversed": raw_rev, "reverse": raw_rev},
                                "to": {"reversed": raw_rev},
                            }
                        )

            # var_fillet.radii -> control_points (SW 2-float list or Creo draft object list)
            if (
                ntype == "var_fillet"
                and "radii" in node
                and "control_points" not in node
                and "start_radius" not in node
                and "end_radius" not in node
            ):
                raw_radii = node["radii"]
                if (
                    isinstance(raw_radii, list)
                    and len(raw_radii) == 2
                    and all(is_positive_number(r) for r in raw_radii)
                ):
                    cps = [
                        {"radius": float(raw_radii[0]), "ratio": 0.0},
                        {"radius": float(raw_radii[1]), "ratio": 1.0},
                    ]
                    node.pop("radii")
                    node["control_points"] = cps
                    applied.append(
                        {
                            "rule": "var_fillet.radii_to_control_points",
                            "path": f"$.nodes[{idx}].control_points",
                            "from": {"radii": raw_radii},
                            "to": {"control_points": cps},
                        }
                    )
                elif (
                    isinstance(raw_radii, list)
                    and len(raw_radii) >= 2
                    and all(isinstance(it, dict) and is_positive_number(it.get("radius")) for it in raw_radii)
                ):
                    cps = node.pop("radii")
                    node["control_points"] = cps
                    applied.append(
                        {
                            "rule": "var_fillet.radii_to_control_points",
                            "path": f"$.nodes[{idx}].control_points",
                            "from": {"radii": copy.deepcopy(cps)},
                            "to": {"control_points": copy.deepcopy(cps)},
                        }
                    )

            # draft negative angle -> negate pull_direction and use positive angle
            if ntype == "draft":
                ang = node.get("angle")
                pdir = node.get("pull_direction")
                if (
                    is_finite_number(ang)
                    and -(math.pi / 2.0) < float(ang) < 0.0
                    and is_vec3(pdir)
                ):
                    new_dir = _clean_vec3([-float(c) for c in pdir])
                    new_ang = abs(float(ang))
                    node["pull_direction"] = new_dir
                    node["angle"] = new_ang
                    applied.append(
                        {
                            "rule": "draft.negative_angle_to_pull_direction",
                            "path": f"$.nodes[{idx}]",
                            "from": {"pull_direction": pdir, "angle": ang},
                            "to": {"pull_direction": new_dir, "angle": new_ang},
                        }
                    )

            # hole single-element points[] -> point (for legacy < 1.4 targets)
            if (
                ntype == "hole"
                and (not (target_v14 or target_v15))
                and "point" not in node
                and isinstance(node.get("points"), list)
                and len(node["points"]) == 1
                and is_vec3(node["points"][0])
            ):
                pt = node.pop("points")[0]
                node["point"] = [float(c) for c in pt]
                applied.append(
                    {
                        "rule": "hole.single_points_to_point",
                        "path": f"$.nodes[{idx}].point",
                        "from": {"points": [pt]},
                        "to": {"point": node["point"]},
                    }
                )

            # rib transparent normalizations for Profile >= 1.3
            if ntype == "rib":
                if node.get("symmetric") is True and "thickness_side" not in node:
                    node.pop("symmetric")
                    node["thickness_side"] = "both"
                    applied.append(
                        {
                            "rule": "rib.symmetric_to_thickness_side",
                            "path": f"$.nodes[{idx}].thickness_side",
                            "from": {"symmetric": True},
                            "to": {"thickness_side": "both"},
                        }
                    )
                if (target_v13 or target_v14 or target_v15) and "direction" not in node and "mode" not in node:
                    node["direction"] = "normal_to_sketch"
                    applied.append(
                        {
                            "rule": "rib.default_direction_for_v13",
                            "path": f"$.nodes[{idx}].direction",
                            "from": None,
                            "to": "normal_to_sketch",
                        }
                    )
                if (
                    "flip_material" in node
                    and isinstance(node["flip_material"], bool)
                    and node.get("direction", "normal_to_sketch") == "normal_to_sketch"
                    and "material_direction" not in node
                    and isinstance(node.get("sketch"), str)
                    and node["sketch"] in sketch_normals
                ):
                    sk_n = sketch_normals[node["sketch"]]
                    raw_flip = node.pop("flip_material")
                    # SW calibration: flip_material=False -> -sketch_normal, True -> +sketch_normal
                    mdir = _clean_vec3(sk_n if raw_flip else [-c for c in sk_n])
                    node["material_direction"] = mdir
                    applied.append(
                        {
                            "rule": "rib.flip_material_to_material_direction",
                            "path": f"$.nodes[{idx}].material_direction",
                            "from": {"flip_material": raw_flip},
                            "to": {"material_direction": mdir},
                        }
                    )

            # Strip harmless default Layer-0 flags (never strip non-default geometric semantics!)
            if ntype == "revolve" and isinstance(node.get("revolve_type"), str):
                rt = node["revolve_type"].strip().lower()
                if rt in ("one_direction", "blind"):
                    old_rt = node.pop("revolve_type")
                    applied.append(
                        {
                            "rule": "revolve.strip_default_revolve_type",
                            "path": f"$.nodes[{idx}].revolve_type",
                            "from": {"revolve_type": old_rt},
                            "to": None,
                        }
                    )

            if ntype == "linear_pattern" and node.get("flip") is False:
                node.pop("flip")
                applied.append(
                    {
                        "rule": "linear_pattern.strip_noop_flip_false",
                        "path": f"$.nodes[{idx}].flip",
                        "from": {"flip": False},
                        "to": None,
                    }
                )

            if ntype in ("linear_pattern", "circular_pattern", "curve_pattern") and node.get("geometry_pattern") is False:
                node.pop("geometry_pattern")
                applied.append(
                    {
                        "rule": f"{ntype}.strip_noop_geometry_pattern_false",
                        "path": f"$.nodes[{idx}].geometry_pattern",
                        "from": {"geometry_pattern": False},
                        "to": None,
                    }
                )

            if ntype == "curve_pattern":
                if target_v15 and "alignment" not in node:
                    if node.get("tangent_to_curve") is True:
                        node.pop("tangent_to_curve")
                        node["alignment"] = "tangent_to_curve"
                        applied.append(
                            {
                                "rule": "curve_pattern.tangent_to_curve_to_alignment",
                                "path": f"$.nodes[{idx}].alignment",
                                "from": {"tangent_to_curve": True},
                                "to": {"alignment": "tangent_to_curve"},
                            }
                        )
                    elif node.get("align_to_curve") is True:
                        node.pop("align_to_curve")
                        node["alignment"] = "tangent_to_curve"
                        applied.append(
                            {
                                "rule": "curve_pattern.align_to_curve_to_alignment",
                                "path": f"$.nodes[{idx}].alignment",
                                "from": {"align_to_curve": True},
                                "to": {"alignment": "tangent_to_curve"},
                            }
                        )
                removed_cp: dict[str, Any] = {}
                for ckey in ("tangent_to_curve", "align_to_curve", "offset_curve", "flip"):
                    if node.get(ckey) is False:
                        removed_cp[ckey] = node.pop(ckey)
                if removed_cp:
                    applied.append(
                        {
                            "rule": "curve_pattern.strip_noop_false_flags",
                            "path": f"$.nodes[{idx}]",
                            "from": removed_cp,
                            "to": None,
                        }
                    )

    return out, applied
