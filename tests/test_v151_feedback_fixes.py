"""Regression tests for v1.5.0 dtv_complete feedback fixes (F1-F4 + C6, MIT)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import crosscad_ir as cx
from crosscad_ir.dof_audit import audit_assembly_dof
from crosscad_ir.normalize import normalize
from crosscad_ir.package import verify_package
from crosscad_ir.validate import validate

F_XY = {"origin": [0.0, 0.0, 0.0], "xdir": [1.0, 0.0, 0.0], "ydir": [0.0, 1.0, 0.0]}


def _identity_t(tx: float = 0.0, ty: float = 0.0, tz: float = 0.0) -> list[float]:
    return [1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0, tx, ty, tz, 1.0]


def _write_json(path: Path, obj: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


class TestV151FeedbackFixes(unittest.TestCase):
    def test_f1_profile_15_sweep_and_curve_pattern_consistency(self) -> None:
        p14 = cx.profiles.load("1.4")
        p15 = cx.profiles.load("1.5")

        sweep = p15["by_type"]["sweep"]
        self.assertFalse(any("non-twisted" in s.lower() for s in sweep["preconditions"]))
        self.assertNotIn("or twisted sweep falls back to GAP-v1", sweep["notes"])
        self.assertTrue(any(r["id"] == "sweep.constant_twist_pair" for r in sweep.get("conditional_rules", [])))

        surf_sweep = p15["by_type"]["surface_sweep"]
        self.assertFalse(any("3D twisted trajectories remain adapter GAP" in s for s in surf_sweep["preconditions"]))
        self.assertTrue(any(r["id"] == "surface_sweep.constant_twist_pair" for r in surf_sweep.get("conditional_rules", [])))

        cp_spec = p15["by_type"]["curve_pattern"]
        joined_pre = " ".join(cp_spec["preconditions"])
        self.assertIn("tangent_to_curve", joined_pre)
        self.assertIn("align_to_curve", joined_pre)
        self.assertTrue(any(r["id"] == "curve_pattern.alignment_aliases" for r in cp_spec.get("conditional_rules", [])))

        diff = cx.profiles.diff_profile_dicts(p14, p15)
        self.assertFalse(diff["is_breaking"], msg=diff)
        self.assertEqual(diff["classification"], "A-minor")

        # align_to_curve=true normalizes cleanly to alignment='tangent_to_curve' for 1.5
        cp_doc = {
            "schema_version": "crosscad-ir/1.5",
            "profile_version": "1.5.0",
            "units": "meters",
            "extrude_direction_basis": "sketch_frame",
            "nodes": [
                {"id": "b1", "type": "box", "width": 0.01, "depth": 0.01, "height": 0.01},
                {"id": "c1", "type": "sketch", "frame": F_XY, "profile": [{"kind": "line", "x1": 0.0, "y1": 0.0, "x2": 0.1, "y2": 0.0}]},
                {"id": "cp1", "type": "curve_pattern", "curve": "c1", "feature": "b1", "count": 4, "spacing": 0.02, "align_to_curve": True},
            ],
        }
        norm_doc, rules = normalize(cp_doc, target_profile="1.5")
        self.assertIn("curve_pattern.align_to_curve_to_alignment", {r["rule"] for r in rules})
        self.assertEqual(norm_doc["nodes"][2]["alignment"], "tangent_to_curve")
        self.assertNotIn("align_to_curve", norm_doc["nodes"][2])
        self.assertTrue(validate(norm_doc, profile="1.5").ok)

    def test_f2_strict_redundancy_vs_partial_loop_overlap(self) -> None:
        base_doc = {
            "schema_version": "crosscad-ir/1.5",
            "profile_version": "1.5.0",
            "document_type": "assembly",
            "units": "meters",
            "extrude_direction_basis": "sketch_frame",
            "nodes": [
                {"id": "c1", "type": "component", "source": {"path": "parts/a.ir.json"}, "transform": _identity_t(), "fixed": True},
                {"id": "c2", "type": "component", "source": {"path": "parts/b.ir.json"}, "transform": _identity_t()},
                {
                    "id": "m_conc",
                    "type": "mate",
                    "mate_type": "concentric",
                    "sides": [
                        {"component": "c1", "kind": "axis", "anchor": {"kind": "cylinder", "near": [0.0, 0.0, 0.02], "dir": [0.0, 0.0, 1.0]}},
                        {"component": "c2", "kind": "axis", "anchor": {"kind": "cylinder", "near": [0.0, 0.0, 0.02], "dir": [0.0, 0.0, 1.0]}},
                    ],
                },
                {
                    "id": "m_coinc",
                    "type": "mate",
                    "mate_type": "coincident",
                    "sides": [
                        {"component": "c1", "kind": "face", "anchor": {"kind": "plane", "near": [0.0, 0.0, 0.01], "dir": [0.0, 0.0, 1.0]}},
                        {"component": "c2", "kind": "face", "anchor": {"kind": "plane", "near": [0.0, 0.0, 0.01], "dir": [0.0, 0.0, 1.0]}},
                    ],
                },
            ],
        }
        rep = audit_assembly_dof(base_doc)
        self.assertTrue(rep.ok)
        self.assertEqual(rep.system_dof, 1)
        self.assertEqual(rep.redundant_mate_ids, [])
        self.assertEqual(sorted(rep.partially_redundant_mate_ids), ["m_coinc", "m_conc"])

        # Removing m_coinc increases DOF (1 -> 2), proving it is NOT strictly redundant
        rep_wo = audit_assembly_dof(base_doc, exclude_mates=["m_coinc"])
        self.assertEqual(rep_wo.system_dof, 2)

        # Adding a duplicate lock on grounded c1 creates exactly one true drop==0 redundant mate
        dup_doc = json.loads(json.dumps(base_doc))
        dup_doc["nodes"].append({"id": "m_dup_lock", "type": "mate", "mate_type": "lock", "sides": [{"component": "c1", "kind": "component"}]})
        rep_dup = audit_assembly_dof(dup_doc)
        self.assertEqual(rep_dup.redundant_mate_ids, ["m_dup_lock"])
        self.assertEqual(sorted(rep_dup.partially_redundant_mate_ids), ["m_coinc", "m_conc"])
        by_id = {m["id"]: m for m in rep_dup.mates}
        self.assertTrue(by_id["m_dup_lock"]["is_redundant"])
        self.assertEqual(by_id["m_dup_lock"]["rank_contribution_alone"], 0)
        self.assertFalse(by_id["m_conc"]["is_redundant"])
        self.assertTrue(by_id["m_conc"]["is_partially_redundant_in_loop"])

    def test_f3_omitted_mates_hint_dedup_nested_and_gear_vs_belt(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            part_ir = {
                "schema_version": "crosscad-ir/1.5",
                "profile_version": "1.5.0",
                "units": "meters",
                "extrude_direction_basis": "sketch_frame",
                "nodes": [{"id": "b1", "type": "box", "width": 0.02, "depth": 0.02, "height": 0.02}],
            }
            asm_ir = {
                "schema_version": "crosscad-ir/1.5",
                "profile_version": "1.5.0",
                "document_type": "assembly",
                "units": "meters",
                "extrude_direction_basis": "sketch_frame",
                "nodes": [
                    {"id": "c1", "type": "component", "source": {"path": "parts/p.ir.json"}, "transform": _identity_t(), "fixed": True},
                    {"id": "c2", "type": "component", "source": {"path": "parts/p.ir.json"}, "transform": _identity_t(0.05, 0.0, 0.0)},
                ],
            }
            mirrored_gaps = (
                [{"type": "belt_chain", "node_id": f"bc{i}", "code": "OMITTED_NODE"} for i in range(1, 5)]
                + [{"type": "lock_to_sketch", "name": f"l2s_{i}", "code": "OMITTED_MATE"} for i in range(1, 5)]
                + [{"type": "gear", "name": f"gear_{i}", "reason": "derived_from_belt", "code": "OMITTED_MATE"} for i in range(1, 13)]
            )
            nested_omitted = (
                [{"type": "lock_to_sketch", "name": f"l2s_{i}", "reason": "sketch_lock"} for i in range(1, 5)]
                + [{"type": "gear", "name": f"gear_{i}", "reason": "derived_from_belt"} for i in range(1, 13)]
            )
            _write_json(root / "parts/p.ir.json", part_ir)
            _write_json(root / "assemblies/asm.ir.json", asm_ir)
            _write_json(
                root / "compatibility.json",
                {"gaps": mirrored_gaps, "assemblies": {"asm": {"omitted_mates": nested_omitted}}},
            )
            _write_json(
                root / "manifest.json",
                {
                    "package_schema": "crosscad-package/1",
                    "kind": "assembly",
                    "entry": "assemblies/asm.ir.json",
                    "gaps": mirrored_gaps,
                },
            )
            dof_rep = audit_assembly_dof(root)
            self.assertEqual(len(dof_rep.omitted_mates_hint), 20)
            counts: dict[str, int] = {}
            kinds: dict[str, int] = {}
            for h in dof_rep.omitted_mates_hint:
                counts[h["mate_type"]] = counts.get(h["mate_type"], 0) + 1
                kinds[h["entry_kind"]] = kinds.get(h["entry_kind"], 0) + 1
            self.assertEqual(counts.get("gear"), 12)
            self.assertEqual(counts.get("lock_to_sketch"), 4)
            self.assertEqual(counts.get("belt_chain"), 4)
            self.assertEqual(counts.get("belt", 0), 0)
            self.assertEqual(kinds, {"mate": 16, "node": 4})
            self.assertTrue(any("16 omitted mate(s) and 4 omitted feature node(s)" in w for w in dof_rep.warnings))

            # F4-a: compatibility.json omitted_mates missing from manifest.omitted_mates must warn
            pkg_rep = verify_package(root, check_dof=True)
            self.assertTrue(pkg_rep.ok)
            warn_codes = [w["code"] for w in pkg_rep.warnings]
            self.assertIn("PACKAGE_OMITTED_MATES_OUT_OF_SYNC", warn_codes)
            # F4-b: dof_rep.warnings must be forwarded even when dof_rep.ok is True
            self.assertIn("PACKAGE_DOF_AUDIT_DETAIL", warn_codes)
            self.assertTrue(any("FLOATING_COMPONENTS" in w["message"] for w in pkg_rep.warnings))
            self.assertTrue(any("OMITTED_MATES_HINT" in w["message"] for w in pkg_rep.warnings))

    def test_c6_geometry_pattern_fails_closed_in_validate_and_strips_false(self) -> None:
        base_nodes = [
            {"id": "b1", "type": "box", "width": 0.01, "depth": 0.01, "height": 0.01},
            {"id": "c1", "type": "sketch", "frame": F_XY, "profile": [{"kind": "line", "x1": 0.0, "y1": 0.0, "x2": 0.1, "y2": 0.0}]},
        ]
        cases = [
            {"id": "lp1", "type": "linear_pattern", "feature": "b1", "direction": [1.0, 0.0, 0.0], "spacing": 0.02, "count": 3},
            {"id": "cp1", "type": "circular_pattern", "feature": "b1", "axis": [0.0, 0.0, 1.0], "count": 4, "angle_deg": 360.0},
            {"id": "cv1", "type": "curve_pattern", "curve": "c1", "feature": "b1", "count": 3, "spacing": 0.02},
        ]
        for pat in cases:
            doc_true = {
                "schema_version": "crosscad-ir/1.5",
                "profile_version": "1.5.0",
                "units": "meters",
                "extrude_direction_basis": "sketch_frame",
                "nodes": base_nodes + [{**pat, "geometry_pattern": True}],
            }
            rep = validate(doc_true, profile="1.5")
            self.assertFalse(rep.ok, pat["type"])
            self.assertIn("GAP_UNSUPPORTED_SUBMODE", {g["code"] for g in rep.gaps}, pat["type"])

            doc_false = {
                "schema_version": "crosscad-ir/1.5",
                "profile_version": "1.5.0",
                "units": "meters",
                "extrude_direction_basis": "sketch_frame",
                "nodes": base_nodes + [{**pat, "geometry_pattern": False}],
            }
            norm_doc, rules = normalize(doc_false, target_profile="1.5")
            self.assertNotIn("geometry_pattern", norm_doc["nodes"][-1], pat["type"])
            self.assertIn(f"{pat['type']}.strip_noop_geometry_pattern_false", {r["rule"] for r in rules})


if __name__ == "__main__":
    unittest.main()
