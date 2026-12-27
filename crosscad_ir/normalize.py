"""Transparent CrossCAD-IR dialect normalizer (MIT).

Always works on a deep copy and returns `(normalized_graph, applied_rules)` so
no rewrite is ever silent.
"""

from __future__ import annotations

import copy
from typing import Any

from crosscad_ir.units import is_positive_number

_SOURCE_CAD_BASIS_DEFAULTS: dict[str, str] = {
    "solidworks": "canonical_datum",
    "creo": "sketch_frame",
    "catia": "sketch_frame",
}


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
    eff_target = target_profile or (
        "1.2" if out.get("schema_version") == "crosscad-ir/1.2" else None
    )
    if eff_target in ("1.2", "1.2.0", "crosscad-ir/1.2"):
        if out.get("schema_version") in ("crosscad-ir/1.0", "crosscad-ir/1.1"):
            old_sv = out["schema_version"]
            out["schema_version"] = "crosscad-ir/1.2"
            applied.append(
                {
                    "rule": "schema.target_profile_upgrade",
                    "path": "$.schema_version",
                    "from": old_sv,
                    "to": "crosscad-ir/1.2",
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
        for idx, node in enumerate(nodes):
            if not isinstance(node, dict):
                continue
            ntype = node.get("type")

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

    return out, applied
