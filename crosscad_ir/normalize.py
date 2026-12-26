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

    return out, applied
