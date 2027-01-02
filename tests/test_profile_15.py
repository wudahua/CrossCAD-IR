"""Profile 1.5.0 (RFC-004 Stage 2 draft) contract, validation, package & dof-audit tests (MIT)."""

from __future__ import annotations

import copy
import hashlib
import json
import math
import tempfile
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

import crosscad_ir as cx
from crosscad_ir.dof_audit import audit_assembly_dof
from crosscad_ir.normalize import normalize
from crosscad_ir.package import verify_package
from crosscad_ir.validate import validate

REPO_ROOT = Path(__file__).resolve().parents[1]
F_XY = {"origin": [0.0, 0.0, 0.0], "xdir": [1.0, 0.0, 0.0], "ydir": [0.0, 1.0, 0.0]}
F_TILT = {
    "origin": [0.0, 0.0, 0.0],
    "xdir": [math.cos(math.radians(0.3)), 0.0, math.sin(math.radians(0.3))],
    "ydir": [0.0, 1.0, 0.0],
}


def _write_json(path: Path, obj: object) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    path.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()


class TestProfile15Stage2(unittest.TestCase):
    def test_profile_15_metadata_and_non_breaking_diff(self) -> None:
        self.assertIn("1.5", cx.profiles.PROFILES_SUPPORTED)
        p14 = cx.profiles.load("1.4")
        p15 = cx.profiles.load("1.5")
        self.assertEqual(p15["profile_version"], "1.5.0")
        self.assertEqual(p15["schema_version"], "crosscad-ir/1.5")
        self.assertEqual(p15["status"], "frozen")
        self.assertEqual(p15["node_count"], 41)
        self.assertEqual(len(p15["by_type"]), 41)
        self.assertEqual(set(p15["by_type"]) - set(p14["by_type"]), {"base_brep"})

        diff = cx.profiles.diff_profile_dicts(p14, p15)
        self.assertFalse(diff["is_breaking"], msg=diff)
        self.assertEqual(diff["classification"], "A-minor")
        self.assertIn("Added node_type 'base_brep'", diff["non_breaking"])

        Draft202012Validator.check_schema(cx.profiles.load_schema("crosscad-ir.schema.json"))
        Draft202012Validator.check_schema(cx.profiles.load_schema("crosscad-package.schema.json"))

    def test_p0_1a_extrude_draft_and_flip_side_to_cut(self) -> None:
        g = json.loads((REPO_ROOT / "conformance/valid/core/extrude_draft_outer_cut_v15.json").read_text(encoding="utf-8"))
        self.assertIs(g["nodes"][2].get("reversed"), True)
        rep = validate(g, profile="1.5")
        self.assertTrue(rep.ok, msg=rep.to_dict())
        self.assertEqual(rep.warnings, [])

        # Missing draft_outward errors in 1.5
        bad_no_out = copy.deepcopy(g)
        bad_no_out["nodes"][2].pop("draft_outward")
        rep_no = validate(bad_no_out, profile="1.5")
        self.assertFalse(rep_no.ok)
        self.assertIn("CROSSCAD_PROFILE_INVALID", {e["code"] for e in rep_no.errors})

        # flip_side_to_cut=true forbidden on boss
        bad_boss = copy.deepcopy(g)
        bad_boss["nodes"][2]["operation"] = "boss"
        rep_boss = validate(bad_boss, profile="1.5")
        self.assertFalse(rep_boss.ok)
        self.assertIn("CROSSCAD_PROFILE_INVALID", {e["code"] for e in rep_boss.errors})

    def test_p0_1b_two_sided_and_thin_extrude(self) -> None:
        g = json.loads((REPO_ROOT / "conformance/valid/core/extrude_two_sided_thin_v15.json").read_text(encoding="utf-8"))
        rep = validate(g, profile="1.5")
        self.assertTrue(rep.ok, msg=rep.to_dict())
        self.assertEqual(rep.warnings, [])

        # end2 forbidden in 1.4
        g14 = copy.deepcopy(g)
        g14["schema_version"] = "crosscad-ir/1.4"
        g14["profile_version"] = "1.4.0"
        self.assertFalse(validate(g14, profile="1.4").ok)

        # Missing depth2 for end2='blind'
        bad_d2 = copy.deepcopy(g)
        bad_d2["nodes"][1].pop("depth2")
        self.assertFalse(validate(bad_d2, profile="1.5").ok)

        # end2 conflicting with mid_plane
        bad_mid = copy.deepcopy(g)
        bad_mid["nodes"][1]["end"] = "mid_plane"
        self.assertFalse(validate(bad_mid, profile="1.5").ok)

        # thin=true requires explicit thin_type in 1.5
        bad_tt = copy.deepcopy(g)
        bad_tt["nodes"][1].pop("thin_type")
        self.assertFalse(validate(bad_tt, profile="1.5").ok)

    def test_p0_2_pure_2d_region_anchors(self) -> None:
        g = json.loads((REPO_ROOT / "conformance/valid/core/extrude_region_anchors_2d_v15.json").read_text(encoding="utf-8"))
        rep = validate(g, profile="1.5")
        self.assertTrue(rep.ok, msg=rep.to_dict())
        self.assertEqual(rep.warnings, [])

        # 3D-only point rejected in 1.5
        bad_3d = copy.deepcopy(g)
        bad_3d["nodes"][1]["region_anchors"] = [{"near": [0.015, 0.0, 0.0]}]
        self.assertFalse(validate(bad_3d, profile="1.5").ok)

        # Bad excluded_points rejected
        bad_ex = copy.deepcopy(g)
        bad_ex["nodes"][1]["region_anchors"][0]["excluded_points"] = [[0.0, 0.0, 0.0]]
        self.assertFalse(validate(bad_ex, profile="1.5").ok)

        # Non-positive expected_area_m2 rejected
        bad_area = copy.deepcopy(g)
        bad_area["nodes"][1]["region_anchors"][0]["expected_area_m2"] = 0.0
        self.assertFalse(validate(bad_area, profile="1.5").ok)

    def test_p0_3_virtual_sharp_and_auxiliary_added(self) -> None:
        g = json.loads((REPO_ROOT / "conformance/valid/core/sketch_virtual_sharp_v15.json").read_text(encoding="utf-8"))
        rep = validate(g, profile="1.5")
        self.assertTrue(rep.ok, msg=rep.to_dict())
        self.assertEqual(rep.warnings, [])

        # virtual_sharp rejected in 1.4
        g14 = copy.deepcopy(g)
        g14["schema_version"] = "crosscad-ir/1.4"
        g14["profile_version"] = "1.4.0"
        self.assertFalse(validate(g14, profile="1.4").ok)

        # Same eid rejected
        bad_same = copy.deepcopy(g)
        bad_same["nodes"][0]["dimensions"][0]["refs"][1] = {"virtual_sharp": {"eid1": "e1", "eid2": "e1"}}
        self.assertFalse(validate(bad_same, profile="1.5").ok)

        # Negative auxiliary_added rejected
        bad_aux = copy.deepcopy(g)
        bad_aux["nodes"][0]["intent_summary"]["auxiliary_added"] = -1
        self.assertFalse(validate(bad_aux, profile="1.5").ok)

    def test_p0_4_edge_anchor_full_loop_and_adjacent_normals(self) -> None:
        g = json.loads((REPO_ROOT / "conformance/valid/core/fillet_full_loop_edge_anchor_v15.json").read_text(encoding="utf-8"))
        rep = validate(g, profile="1.5")
        self.assertTrue(rep.ok, msg=rep.to_dict())

        # Non-unit adjacent_normals rejected
        bad_n = copy.deepcopy(g)
        bad_n["nodes"][2]["edges"][0]["adjacent_normals"][0] = [0.0, 0.0, 2.0]
        self.assertFalse(validate(bad_n, profile="1.5").ok)

        # Rejected in 1.4
        g14 = copy.deepcopy(g)
        g14["schema_version"] = "crosscad-ir/1.4"
        g14["profile_version"] = "1.4.0"
        self.assertFalse(validate(g14, profile="1.4").ok)

    def test_p1_ext_sweep_twist_and_curve_pattern_and_normalize(self) -> None:
        swp = {
            "schema_version": "crosscad-ir/1.5",
            "profile_version": "1.5.0",
            "units": "meters",
            "extrude_direction_basis": "sketch_frame",
            "nodes": [
                {"id": "p1", "type": "sketch", "frame": F_XY, "profile": [{"kind": "line", "x1": 0.0, "y1": 0.0, "x2": 0.1, "y2": 0.0}]},
                {"id": "s1", "type": "sketch", "frame": {"origin": [0.0, 0.0, 0.0], "xdir": [0.0, 0.0, -1.0], "ydir": [0.0, 1.0, 0.0]}, "profile": [{"kind": "circle", "cx": 0.0, "cy": 0.0, "diameter": 0.01}]},
                {"id": "sw1", "type": "sweep", "sketch": "s1", "path": "p1", "twist_ctrl": "constant_twist_along_path", "twist_angle": math.pi / 2.0},
            ],
        }
        self.assertTrue(validate(swp, profile="1.5").ok)

        # Unpaired non-zero twist_angle rejected in 1.5
        bad_swp = copy.deepcopy(swp)
        bad_swp["nodes"][2].pop("twist_ctrl")
        self.assertFalse(validate(bad_swp, profile="1.5").ok)

        # curve_pattern alignment + normalize from tangent_to_curve=true
        cp = {
            "schema_version": "crosscad-ir/1.5",
            "profile_version": "1.5.0",
            "units": "meters",
            "extrude_direction_basis": "sketch_frame",
            "nodes": [
                {"id": "b1", "type": "box", "width": 0.01, "depth": 0.01, "height": 0.01},
                {"id": "c1", "type": "sketch", "frame": F_XY, "profile": [{"kind": "line", "x1": 0.0, "y1": 0.0, "x2": 0.1, "y2": 0.0}]},
                {"id": "cp1", "type": "curve_pattern", "curve": "c1", "feature": "b1", "count": 4, "spacing": 0.02, "tangent_to_curve": True, "offset_curve": True},
            ],
        }
        norm_cp, rules = normalize(cp, target_profile="1.5")
        self.assertIn("curve_pattern.tangent_to_curve_to_alignment", {r["rule"] for r in rules})
        self.assertEqual(norm_cp["nodes"][2]["alignment"], "tangent_to_curve")
        self.assertTrue(validate(norm_cp, profile="1.5").ok)

        # Conflicting alignment='parallel' + tangent_to_curve=true rejected
        bad_cp = copy.deepcopy(cp)
        bad_cp["nodes"][2]["alignment"] = "parallel"
        self.assertFalse(validate(bad_cp, profile="1.5").ok)

    def test_p1_3_hybrid_base_brep_package_gate(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            step_bytes = b"ISO-10303-21;\nHEADER;\nENDSEC;\nDATA;\nENDSEC;\nEND-ISO-10303-21;\n"
            step_path = p / "base" / "part.step"
            step_path.parent.mkdir(parents=True, exist_ok=True)
            step_path.write_bytes(step_bytes)
            step_sha = hashlib.sha256(step_bytes).hexdigest()

            ir = json.loads((REPO_ROOT / "conformance/valid/core/hybrid_base_brep_part_v15.json").read_text(encoding="utf-8"))
            ir["nodes"][0]["step_sha256"] = step_sha
            ir_sha = _write_json(p / "part.ir.json", ir)
            _write_json(
                p / "manifest.json",
                {
                    "package_schema": "crosscad-package/1",
                    "kind": "part",
                    "transfer_tier": "hybrid_brep",
                    "ir_file": "part.ir.json",
                    "ir_sha256": ir_sha,
                    "base_step_file": "base/part.step",
                    "base_step_sha256": step_sha,
                    "node_count": 2,
                },
            )
            rep_ok = verify_package(p, strict_export=True, strict_intent=True, strict_fields=True)
            self.assertTrue(rep_ok.ok, msg=rep_ok.to_dict())
            self.assertEqual(rep_ok.warnings, [])

            # Tampered STEP triggers PACKAGE_SHA256_MISMATCH
            step_path.write_bytes(step_bytes + b" ")
            rep_bad = verify_package(p)
            self.assertFalse(rep_bad.ok)
            self.assertIn("PACKAGE_SHA256_MISMATCH", {e["code"] for e in rep_bad.errors})

            # Mismatched manifest.transfer_tier='parametric' triggers PACKAGE_HYBRID_TIER_MISMATCH
            step_path.write_bytes(step_bytes)
            man = json.loads((p / "manifest.json").read_text(encoding="utf-8"))
            man["transfer_tier"] = "parametric"
            _write_json(p / "manifest.json", man)
            rep_tier = verify_package(p)
            self.assertFalse(rep_tier.ok)
            self.assertIn("PACKAGE_HYBRID_TIER_MISMATCH", {e["code"] for e in rep_tier.errors})

    def test_tilted_plane_datum_guard_and_dof_omitted_mates_hint(self) -> None:
        g_tilt = {
            "schema_version": "crosscad-ir/1.5",
            "profile_version": "1.5.0",
            "units": "meters",
            "extrude_direction_basis": "sketch_frame",
            "nodes": [
                {"id": "sk1", "type": "sketch", "ref": {"datum": "front", "offset": 0.0}, "frame": F_TILT, "profile": [{"kind": "rectangle", "cx": 0.0, "cy": 0.0, "width": 0.02, "height": 0.02}]}
            ],
        }
        self.assertFalse(validate(g_tilt, profile="1.5").ok)

        # dof-audit omitted_mates_hint surfaces belt_chain / lock_to_sketch records
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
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
                    {"id": "c1", "type": "component", "source": {"path": "parts/p.ir.json"}, "transform": [1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1], "fixed": True},
                    {"id": "c2", "type": "component", "source": {"path": "parts/p.ir.json"}, "transform": [1, 0, 0, 0, 1, 0, 0, 0, 1, 0.05, 0, 0, 1]},
                ],
            }
            _write_json(p / "parts/p.ir.json", part_ir)
            _write_json(p / "assemblies/asm.ir.json", asm_ir)
            _write_json(
                p / "compatibility.json",
                {"gaps": [{"code": "GAP_BELT_CHAIN", "message": "4 belt_chain mates omitted"}]},
            )
            _write_json(
                p / "manifest.json",
                {
                    "package_schema": "crosscad-package/1",
                    "kind": "assembly",
                    "entry": "assemblies/asm.ir.json",
                    "omitted_mates": [{"mate_type": "lock_to_sketch", "count": 4}],
                    "gaps": [{"code": "GAP_BELT_CHAIN", "message": "belt_chain"}],
                },
            )
            dof_rep = audit_assembly_dof(p)
            self.assertEqual(dof_rep.system_dof, 6)
            hint_types = {h["mate_type"] for h in dof_rep.omitted_mates_hint}
            self.assertIn("lock_to_sketch", hint_types)
            self.assertIn("belt_chain", hint_types)
            self.assertTrue(any("OMITTED_MATES_HINT" in w for w in dof_rep.warnings))

    def test_conformance_70_fixtures_and_rfc004_hygiene(self) -> None:
        rep = cx.conformance.run_conformance(level="L0")
        self.assertTrue(rep["ok"], msg=json.dumps(rep, indent=2))
        self.assertEqual((rep["total"], rep["passed"], rep["failed"]), (70, 70, 0))

        rfc = REPO_ROOT / "spec" / "rfc" / "RFC-004-profile-1.5.md"
        raw = rfc.read_bytes()
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
        self.assertNotIn(b"\r\n", raw)
        text = raw.decode("utf-8")
        self.assertNotIn("\ufffd", text)
        self.assertNotIn("\u5939\u5177", text)

    def test_matrix_isolates_hybrid_brep_from_pure_parametric(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ev_dir = Path(td) / "evidence"
            out_dir = Path(td) / "matrix"
            common = {
                "evidence_schema": "crosscad-evidence/1",
                "link": {"source_cad": "hand_authored", "target_cad": "catia"},
                "target": {"cad_version": "V5", "server": "MCP_CATIA_MechDog 1.23.2", "crosscad_ir_package": "1.4.6"},
                "level": "L3",
                "verify_mode": "final_reload",
                "result": "PASS_CORE_STRICT",
                "metrics": {
                    "volume_rel": 0.0,
                    "surface_area_rel": 0.0,
                    "bbox_abs_m": 0.0,
                    "cg_dist_m": 0.0,
                    "principal_inertia_rel": 0.0,
                    "principal_axis_deg": 0.0,
                },
                "gaps": [],
                "warnings": [],
                "run_at": "2027-01-02T10:00:00+00:00",
                "operator": "test",
            }
            _write_json(
                ev_dir / "feat.json",
                {**common, "fixture": "conformance/valid/core/extrude_draft_outer_cut_v15.json", "transfer_tier": "feature"},
            )
            _write_json(
                ev_dir / "legacy_hybrid.json",
                {**common, "fixture": "handoff/catia/catia_plate_with_hole_fillet/model.ir.json", "transfer_tier": "hybrid"},
            )
            _write_json(
                ev_dir / "hybrid_brep_fixture.json",
                {**common, "fixture": "conformance/valid/core/hybrid_base_brep_part_v15.json", "transfer_tier": "hybrid"},
            )
            _write_json(
                ev_dir / "hybrid_brep_explicit.json",
                {**common, "fixture": "handoff/freecad/custom_part/model.ir.json", "transfer_tier": "hybrid_brep"},
            )
            mat = cx.matrix.build_matrix(ev_dir, out_dir)
            # Legacy non-base_brep 'hybrid' stays with 'feature' in parametric main table
            self.assertEqual(mat["evidence_records"], 2)
            self.assertEqual(len(mat["links"]), 1)
            # Both explicit hybrid_brep and hybrid+base_brep fixture are isolated
            self.assertEqual(mat["hybrid_evidence_records"], 2)
            self.assertEqual(len(mat["hybrid_links"]), 1)
            md = (out_dir / "matrix.md").read_text(encoding="utf-8")
            self.assertIn("hybrid_brep", md)
            self.assertNotIn("\u5939\u5177", md.split("hybrid_brep", 1)[1])


if __name__ == "__main__":
    unittest.main()
