"""Comprehensive unit & integration tests for CrossCAD-IR (MIT).

Runs with both `python -m unittest discover -s tests` (zero extra deps) and `pytest`.
"""

from __future__ import annotations

import json
import math
import tempfile
import unittest
from pathlib import Path

import crosscad_ir as cx
from crosscad_ir.cli import main as cli_main

REPO_ROOT = Path(__file__).resolve().parents[1]
F_NORM = {"origin": [0.0, 0.0, 0.0], "xdir": [1.0, 0.0, 0.0], "ydir": [0.0, 1.0, 0.0]}


class TestProfilesAndCodes(unittest.TestCase):
    def test_profile_counts_and_diff(self) -> None:
        p10 = cx.profiles.load("1.0")
        p11 = cx.profiles.load("1.1")
        p12 = cx.profiles.load("1.2")
        self.assertEqual(p10["node_count"], 32)
        self.assertEqual(p11["node_count"], 36)
        self.assertEqual(p12["node_count"], 38)
        self.assertEqual(p12["status"], "frozen")
        self.assertEqual(set(p12["by_type"]) - set(p11["by_type"]), {"surface_cut", "var_fillet"})
        self.assertEqual(len(p12["by_type"]), 38)

        d_draft = cx.profiles.diff_profile_dicts(
            {"status": "draft", "nodes": [{"node_type": "var_fillet", "domain": "part", "required_fields": ["id", "type"]}]},
            {"status": "frozen", "nodes": [{"node_type": "var_fillet", "domain": "part", "required_fields": ["id", "type", "edges"]}]},
        )
        self.assertFalse(d_draft["is_breaking"])
        self.assertEqual(d_draft["classification"], "A-minor")

        d_frozen = cx.profiles.diff_profile_dicts(
            {"status": "frozen", "nodes": [{"node_type": "var_fillet", "domain": "part", "required_fields": ["id", "type"]}]},
            {"status": "frozen", "nodes": [{"node_type": "var_fillet", "domain": "part", "required_fields": ["id", "type", "edges"]}]},
        )
        self.assertTrue(d_frozen["is_breaking"])
        self.assertEqual(d_frozen["classification"], "B-major")

        d10_11 = cx.profiles.diff_profile_dicts(p10, p11)
        self.assertFalse(d10_11["is_breaking"])
        self.assertEqual(d10_11["classification"], "A-minor")
        self.assertEqual(len(d10_11["non_breaking"]), 4)

        d11_10 = cx.profiles.diff_profile_dicts(p11, p10)
        self.assertTrue(d11_10["is_breaking"])
        self.assertEqual(d11_10["classification"], "B-major")

    def test_code_registry_lookup(self) -> None:
        info = cx.codes.lookup("FAKE_ZERO_ANCHOR")
        self.assertIsNotNone(info)
        self.assertEqual(info["layer"], "profile")
        self.assertIsNotNone(cx.codes.lookup("EXTENSION_REQUIRED_UNSUPPORTED"))
        self.assertIsNotNone(cx.codes.lookup("TOPOLOGY_INDEX_IN_EXCHANGE"))


class TestNormalize(unittest.TestCase):
    def test_transparent_normalizations(self) -> None:
        g = {
            "schema_version": "crosscad-ir/1.0",
            "units": "meters",
            "source_cad": "creo",
            "nodes": [
                {
                    "id": "sk1",
                    "type": "sketch",
                    "frame": F_NORM,
                    "profile": [{"kind": "circle", "cx": 0.0, "cy": 0.0, "radius": 0.005}],
                },
                {"id": "h1", "type": "helix", "reverse": True},
            ],
        }
        out, applied = cx.normalize(g, target_profile="1.2")
        # Input must not be mutated
        self.assertNotIn("diameter", g["nodes"][0]["profile"][0])
        self.assertEqual(out["schema_version"], "crosscad-ir/1.2")
        self.assertEqual(out["extrude_direction_basis"], "sketch_frame")
        self.assertAlmostEqual(out["nodes"][0]["profile"][0]["diameter"], 0.01)
        self.assertTrue(out["nodes"][1]["reverse_direction"])
        rules = {a["rule"] for a in applied}
        self.assertIn("circle.radius_to_diameter", rules)
        self.assertIn("helix.reverse_alias", rules)
        self.assertIn("extrude_direction_basis.infer", rules)

    def test_v12_surface_cut_and_var_fillet_normalizations(self) -> None:
        g_sw = {
            "schema_version": "crosscad-ir/1.2",
            "units": "meters",
            "extrude_direction_basis": "sketch_frame",
            "nodes": [
                {"id": "b1", "type": "box", "width": 0.08, "depth": 0.06, "height": 0.02},
                {"id": "s1", "type": "sketch", "frame": F_NORM, "profile": [{"kind": "rectangle", "cx": 0, "cy": 0, "width": 0.1, "height": 0.1}]},
                {"id": "p1", "type": "surface_planar", "sketch": "s1"},
                {"id": "c1", "type": "surface_cut", "surface": "p1", "flip": True},
                {"id": "f1", "type": "var_fillet", "edges": [{"near": [0.04, 0.03, 0.01]}], "radii": [0.001, 0.002]},
            ],
        }
        out, applied = cx.normalize(g_sw)
        rules = {a["rule"] for a in applied}
        self.assertIn("surface_cut.direction_to_side", rules)
        self.assertIn("var_fillet.radii_to_control_points", rules)
        self.assertEqual(out["nodes"][3]["side"], "positive")
        self.assertNotIn("flip", out["nodes"][3])
        self.assertEqual(
            out["nodes"][4]["control_points"],
            [{"radius": 0.001, "ratio": 0.0}, {"radius": 0.002, "ratio": 1.0}],
        )
        self.assertNotIn("radii", out["nodes"][4])
        self.assertTrue(cx.validate(out).ok, msg=cx.validate(out).to_dict())

        # SW flip=False maps to canonical side='negative'
        g_sw_false = {
            "schema_version": "crosscad-ir/1.2",
            "units": "meters",
            "extrude_direction_basis": "sketch_frame",
            "nodes": [
                {"id": "b1", "type": "box", "width": 0.08, "depth": 0.06, "height": 0.02},
                {"id": "s1", "type": "sketch", "frame": F_NORM, "profile": [{"kind": "rectangle", "cx": 0, "cy": 0, "width": 0.1, "height": 0.1}]},
                {"id": "p1", "type": "surface_planar", "sketch": "s1"},
                {"id": "c1", "type": "surface_cut", "surface": "p1", "flip": False},
            ],
        }
        out_sf, applied_sf = cx.normalize(g_sw_false)
        self.assertEqual({a["rule"] for a in applied_sf}, {"surface_cut.direction_to_side"})
        self.assertEqual(out_sf["nodes"][3]["side"], "negative")
        self.assertNotIn("flip", out_sf["nodes"][3])
        self.assertTrue(cx.validate(out_sf).ok, msg=cx.validate(out_sf).to_dict())

        # Conflicting SW flip=True and side='negative' must NOT be rewritten
        g_sw_conflict = {
            "schema_version": "crosscad-ir/1.2",
            "units": "meters",
            "extrude_direction_basis": "sketch_frame",
            "nodes": [
                {"id": "b1", "type": "box", "width": 0.08, "depth": 0.06, "height": 0.02},
                {"id": "s1", "type": "sketch", "frame": F_NORM, "profile": [{"kind": "rectangle", "cx": 0, "cy": 0, "width": 0.1, "height": 0.1}]},
                {"id": "p1", "type": "surface_planar", "sketch": "s1"},
                {"id": "c1", "type": "surface_cut", "surface": "p1", "flip": True, "side": "negative"},
            ],
        }
        out_sc, applied_sc = cx.normalize(g_sw_conflict)
        self.assertEqual(applied_sc, [])
        self.assertFalse(cx.validate(out_sc).ok)

        # Legacy flip_side=True alone maps to canonical side='negative'
        g_fs = {
            "schema_version": "crosscad-ir/1.2",
            "units": "meters",
            "extrude_direction_basis": "sketch_frame",
            "nodes": [
                {"id": "b1", "type": "box", "width": 0.08, "depth": 0.06, "height": 0.02},
                {"id": "s1", "type": "sketch", "frame": F_NORM, "profile": [{"kind": "rectangle", "cx": 0, "cy": 0, "width": 0.1, "height": 0.1}]},
                {"id": "p1", "type": "surface_planar", "sketch": "s1"},
                {"id": "c1", "type": "surface_cut", "surface": "p1", "flip_side": True},
            ],
        }
        out_fs, applied_fs = cx.normalize(g_fs)
        self.assertEqual({a["rule"] for a in applied_fs}, {"surface_cut.direction_to_side"})
        self.assertEqual(out_fs["nodes"][3]["side"], "negative")
        self.assertNotIn("flip_side", out_fs["nodes"][3])
        self.assertTrue(cx.validate(out_fs).ok, msg=cx.validate(out_fs).to_dict())

        # Conflicting surface_cut directions must NOT be rewritten
        g_conflict = {
            "schema_version": "crosscad-ir/1.2",
            "units": "meters",
            "extrude_direction_basis": "sketch_frame",
            "nodes": [
                {"id": "b1", "type": "box", "width": 0.08, "depth": 0.06, "height": 0.02},
                {"id": "s1", "type": "sketch", "frame": F_NORM, "profile": [{"kind": "rectangle", "cx": 0, "cy": 0, "width": 0.1, "height": 0.1}]},
                {"id": "p1", "type": "surface_planar", "sketch": "s1"},
                {"id": "c1", "type": "surface_cut", "surface": "p1", "flip_side": True, "side": "positive"},
            ],
        }
        out_c, applied_c = cx.normalize(g_conflict)
        self.assertEqual(applied_c, [])
        self.assertFalse(cx.validate(out_c).ok)

        # >2 float radii must NOT guess intermediate ratios
        g_3r = {
            "schema_version": "crosscad-ir/1.2",
            "units": "meters",
            "extrude_direction_basis": "sketch_frame",
            "nodes": [
                {"id": "b1", "type": "box", "width": 0.08, "depth": 0.06, "height": 0.02},
                {"id": "f1", "type": "var_fillet", "edges": [{"near": [0.04, 0.03, 0.01]}], "radii": [0.001, 0.002, 0.003]},
            ],
        }
        out_3, applied_3 = cx.normalize(g_3r)
        self.assertEqual(applied_3, [])
        self.assertFalse(cx.validate(out_3).ok)

        # Creo draft object[] radii converts cleanly to control_points
        g_creo_r = {
            "schema_version": "crosscad-ir/1.2",
            "units": "meters",
            "extrude_direction_basis": "sketch_frame",
            "nodes": [
                {"id": "b1", "type": "box", "width": 0.08, "depth": 0.06, "height": 0.02},
                {
                    "id": "f1",
                    "type": "var_fillet",
                    "edges": [{"near": [0.04, 0.03, 0.01]}],
                    "radii": [{"radius": 0.001, "ratio": 0.0}, {"radius": 0.002, "ratio": 1.0}],
                },
            ],
        }
        out_cr, applied_cr = cx.normalize(g_creo_r)
        self.assertEqual({a["rule"] for a in applied_cr}, {"var_fillet.radii_to_control_points"})
        self.assertTrue(cx.validate(out_cr).ok)


class TestBaselineComparator(unittest.TestCase):
    def test_strict_pass_and_eigen(self) -> None:
        base = {
            "volume_m3": 4.8e-5,
            "surface_area_m2": 8.8e-3,
            "tight_bbox_m": {"min": [-0.02, -0.02, 0.0], "max": [0.04, 0.02, 0.02]},
            "center_of_mass_m": [0.01, 0.0, 0.01],
            "inertia_com_kg_m2": {
                "Ixx": 1.0e-5,
                "Iyy": 2.0e-5,
                "Izz": 3.0e-5,
                "Ixy": 1.0e-6,
                "Ixz": 0.0,
                "Iyz": 0.0,
                "inertia_product_sign": "solidworks_engineering",
            },
        }
        same_physics = json.loads(json.dumps(base))
        same_physics["inertia_com_kg_m2"]["Ixy"] = -1.0e-6
        same_physics["inertia_com_kg_m2"]["inertia_product_sign"] = "physics_iso"
        res = cx.baseline.compare(base, same_physics)
        self.assertEqual(res["verdict"], "PASS_CORE_STRICT")
        self.assertAlmostEqual(res["metrics"]["principal_axis_deg"], 0.0, places=6)

        # Approximated capping
        capped = cx.baseline.compare(base, same_physics, approximated=True)
        self.assertEqual(capped["verdict"], "PASS_APPROXIMATED")
        self.assertTrue(capped["capped"])

        # Flipped Z (like SW-08 F1) must FAIL clearly
        flipped = json.loads(json.dumps(base))
        flipped["tight_bbox_m"] = {"min": [-0.02, -0.02, -0.02], "max": [0.04, 0.02, 0.0]}
        flipped["center_of_mass_m"] = [0.01, 0.0, -0.01]
        res_fail = cx.baseline.compare(base, flipped)
        self.assertEqual(res_fail["verdict"], "FAIL")
        self.assertAlmostEqual(res_fail["metrics"]["cg_dist_m"], 0.02, places=6)


class TestConformanceEvidenceAndCLI(unittest.TestCase):
    def test_schema_selfcheck(self) -> None:
        self.assertEqual(cli_main(["schema", "selfcheck"]), 0)

    def test_l0_conformance_all_pass(self) -> None:
        rep = cx.conformance.run_conformance(level="L0")
        self.assertTrue(rep["ok"], msg=json.dumps(rep, indent=2))
        self.assertGreaterEqual(rep["passed"], 20)

    def test_evidence_verify_and_matrix_build(self) -> None:
        count, errors = cx.evidence.verify_dir(REPO_ROOT / "evidence", repo_root=REPO_ROOT)
        self.assertEqual(count, 210)
        self.assertEqual(errors, [])

        with tempfile.TemporaryDirectory() as td:
            m = cx.matrix.build_matrix(REPO_ROOT / "evidence", Path(td))
            self.assertEqual(m["evidence_records"], 198)
            self.assertEqual(m["hybrid_evidence_records"], 4)
            self.assertEqual(m["links"]["solidworks -> creo"]["counts"]["PASS_CORE_STRICT"], 11)
            self.assertEqual(m["links"]["solidworks -> creo"]["counts"]["GAP"], 0)
            self.assertEqual(m["links"]["freecad -> creo"]["counts"]["PASS_CORE_STRICT"], 2)
            self.assertEqual(m["links"]["freecad -> catia"]["counts"]["PASS_CORE_STRICT"], 2)
            self.assertEqual(m["links"]["catia -> freecad"]["counts"]["PASS_CORE_STRICT"], 12)
            self.assertEqual(m["links"]["catia -> freecad"]["counts"]["PASS_APPROXIMATED"], 1)
            self.assertEqual(m["links"]["solidworks -> freecad"]["counts"]["PASS_CORE_STRICT"], 9)
            self.assertEqual(m["links"]["creo -> freecad"]["counts"]["PASS_CORE_STRICT"], 5)
            self.assertEqual(m["links"]["hand_authored -> freecad"]["counts"]["PASS_CORE_STRICT"], 11)
            freecad_files = sorted((REPO_ROOT / "evidence/freecad").glob("*.json"))
            self.assertEqual(len(freecad_files), 39)
            for ff in freecad_files:
                frec = json.loads(ff.read_text(encoding="utf-8"))
                self.assertIn(frec["target"]["crosscad_ir_package"], {"1.4.1", "1.4.2", "1.4.3", "1.4.4", "1.4.5", "1.4.6", "1.5.0", "1.5.1"})
                self.assertEqual(frec["verify_mode"], "final_reload")
                self.assertIn(frec["result"], {"PASS_CORE_STRICT", "PASS_APPROXIMATED"})
                if "s06b_knit_gap_0p02_fail_closed" in ff.name:
                    self.assertEqual(frec["gaps"], ["GAP_EXT_PRECONDITION_FAILED"])
                else:
                    self.assertEqual(frec["gaps"], [])
                fixture_p = REPO_ROOT / frec["fixture"]
                if "surface_open_sheet_pilot/cases/" in frec["fixture"]:
                    baseline_path = fixture_p.with_name(fixture_p.name.replace(".ir.json", ".baseline.json"))
                else:
                    baseline_path = fixture_p.parent
                    if baseline_path.name == "assemblies":
                        baseline_path = baseline_path.parent
                    baseline_path = baseline_path / "baseline.json"
                if baseline_path.is_file():
                    self.assertEqual(frec["baseline_sha256"], cx.evidence.sha256_file(baseline_path))
            self.assertEqual(m["links"]["hand_authored -> catia"]["counts"]["PASS_CORE_STRICT"], 29)
            self.assertEqual(m["links"]["solidworks -> catia"]["counts"]["PASS_CORE_STRICT"], 11)
            self.assertEqual(m["links"]["creo -> catia"]["counts"]["PASS_CORE_STRICT"], 5)
            catia_files = sorted((REPO_ROOT / "evidence/catia").glob("*.json"))
            self.assertEqual(len(catia_files), 48)
            for cf in catia_files:
                rec = json.loads(cf.read_text(encoding="utf-8"))
                self.assertIn(
                    rec["target"]["server"],
                    {
                        "MCP_CATIA_MechDog 1.1.0",
                        "MCP_CATIA_MechDog 1.3.0",
                        "MCP_CATIA_MechDog 1.4.1",
                        "MCP_CATIA_MechDog 1.4.2",
                        "MCP_CATIA_MechDog 1.8.1",
                        "MCP_CATIA_MechDog 1.9.1",
                        "MCP_CATIA_MechDog 1.9.3",
                        "MCP_CATIA_MechDog 1.10.0",
                        "MCP_CATIA_MechDog 1.18.0",
                        "MCP_CATIA_MechDog 1.19.0",
                        "MCP_CATIA_MechDog 1.20.1",
                        "MCP_CATIA_MechDog 1.21.0",
                        "MCP_CATIA_MechDog 1.23.1",
                        "MCP_CATIA_MechDog 1.23.2",
                    },
                )
                self.assertEqual(rec["result"], "PASS_CORE_STRICT")
                if "surface_offset_open_v13" in rec["fixture"]:
                    req_mks: tuple[str, ...] = ("surface_area_rel", "cg_dist_m")
                elif rec.get("output_kind") == "open_sheet":
                    req_mks = ("surface_area_rel", "bbox_abs_m", "cg_dist_m")
                    self.assertEqual(rec["open_sheet_metrics"]["solid_count"], 0)
                else:
                    req_mks = ("volume_rel", "surface_area_rel", "bbox_abs_m", "cg_dist_m")
                    if "/assemblies/" not in rec["fixture"]:
                        req_mks += ("principal_inertia_rel", "principal_axis_deg")
                for mk in req_mks:
                    self.assertIsNotNone(rec["metrics"].get(mk), f"{cf.name} missing {mk}")
            sw_asm_catia = json.loads(
                (REPO_ROOT / "evidence/catia/20261228-sw_flanged_bushing_assembly-solidworks-catia.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(sw_asm_catia["target"]["server"], "MCP_CATIA_MechDog 1.8.1")
            self.assertEqual(sw_asm_catia["target"]["crosscad_ir_package"], "1.2.1")
            self.assertEqual(sw_asm_catia["verify_mode"], "final_reload")
            self.assertEqual(sw_asm_catia["result"], "PASS_CORE_STRICT")
            for mk in ("volume_rel", "surface_area_rel", "bbox_abs_m", "cg_dist_m"):
                self.assertIsNotNone(sw_asm_catia["metrics"].get(mk), f"sw_flanged_bushing_assembly missing {mk}")
            sw_asm_bl = REPO_ROOT / "handoff/solidworks/sw_flanged_bushing_assembly/baseline.json"
            self.assertEqual(sw_asm_catia["baseline_sha256"], cx.evidence.sha256_file(sw_asm_bl))
            sw_mm_catia = json.loads(
                (REPO_ROOT / "evidence/catia/20261228-sw_multi_mate_bracket_assembly-solidworks-catia.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(sw_mm_catia["target"]["server"], "MCP_CATIA_MechDog 1.9.1")
            self.assertEqual(sw_mm_catia["target"]["crosscad_ir_package"], "1.2.1")
            self.assertEqual(sw_mm_catia["verify_mode"], "final_reload")
            self.assertEqual(sw_mm_catia["result"], "PASS_CORE_STRICT")
            for mk in ("volume_rel", "surface_area_rel", "bbox_abs_m", "cg_dist_m"):
                self.assertIsNotNone(sw_mm_catia["metrics"].get(mk), f"sw_multi_mate_bracket_assembly missing {mk}")
            sw_mm_bl = REPO_ROOT / "handoff/solidworks/sw_multi_mate_bracket_assembly/baseline.json"
            self.assertEqual(sw_mm_catia["baseline_sha256"], cx.evidence.sha256_file(sw_mm_bl))
            creo_asm_catia = json.loads(
                (REPO_ROOT / "evidence/catia/20261228-creo_stepped_bushing_assembly-creo-catia.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(creo_asm_catia["target"]["server"], "MCP_CATIA_MechDog 1.9.3")
            self.assertEqual(creo_asm_catia["target"]["crosscad_ir_package"], "1.2.1")
            self.assertEqual(creo_asm_catia["verify_mode"], "final_reload")
            self.assertEqual(creo_asm_catia["result"], "PASS_CORE_STRICT")
            for mk in ("volume_rel", "surface_area_rel", "bbox_abs_m", "cg_dist_m"):
                self.assertIsNotNone(creo_asm_catia["metrics"].get(mk), f"creo_stepped_bushing_assembly missing {mk}")
            creo_asm_bl = REPO_ROOT / "handoff/creo/creo_stepped_bushing_assembly/baseline.json"
            self.assertEqual(creo_asm_catia["baseline_sha256"], cx.evidence.sha256_file(creo_asm_bl))
            creo_am = creo_asm_catia["assembly_metrics"]
            self.assertEqual(len(creo_am["component_pose_errors"]), 2)
            for pe in creo_am["component_pose_errors"]:
                self.assertEqual(pe["translation_abs_m"], 0.0)
                self.assertEqual(pe["rotation_deg"], 0.0)
            self.assertEqual(creo_am["constraint_summary"]["total"], 3)
            self.assertEqual(creo_am["constraint_summary"]["solved"], 3)
            self.assertEqual(creo_am["constraint_summary"]["failed"], 0)
            self.assertEqual(creo_am["constraint_summary"]["gapped"], 0)
            self.assertEqual(len(creo_am["part_sha256_map"]), 2)
            for fname, pkg_name in (
                ("20261228-creo_plate_with_hole_fillet-creo-catia.json", "creo_plate_with_hole_fillet"),
                ("20261228-creo_revolved_flanged_shaft-creo-catia.json", "creo_revolved_flanged_shaft"),
            ):
                rec = json.loads((REPO_ROOT / "evidence/catia" / fname).read_text(encoding="utf-8"))
                self.assertEqual(rec["target"]["server"], "MCP_CATIA_MechDog 1.8.1")
                self.assertEqual(rec["target"]["crosscad_ir_package"], "1.2.1")
                self.assertEqual(rec["verify_mode"], "final_reload")
                self.assertEqual(rec["result"], "PASS_CORE_STRICT")
                for mk in (
                    "volume_rel",
                    "surface_area_rel",
                    "bbox_abs_m",
                    "cg_dist_m",
                    "principal_inertia_rel",
                    "principal_axis_deg",
                ):
                    self.assertIsNotNone(rec["metrics"].get(mk), f"{fname} missing {mk}")
                baseline_path = REPO_ROOT / "handoff/creo" / pkg_name / "baseline.json"
                self.assertEqual(rec["baseline_sha256"], cx.evidence.sha256_file(baseline_path))
            for fname, pkg_name in (
                ("20261227-sw_plate_with_hole_fillet-solidworks-catia.json", "sw_plate_with_hole_fillet"),
                ("20261227-sw_stepped_block_with_var_fillet-solidworks-catia.json", "sw_stepped_block_with_var_fillet"),
            ):
                rec = json.loads((REPO_ROOT / "evidence/catia" / fname).read_text(encoding="utf-8"))
                self.assertEqual(rec["target"]["server"], "MCP_CATIA_MechDog 1.4.1")
                self.assertEqual(rec["target"]["crosscad_ir_package"], "1.2.0")
                self.assertEqual(rec["verify_mode"], "final_reload")
                self.assertEqual(rec["result"], "PASS_CORE_STRICT")
                for mk in (
                    "volume_rel",
                    "surface_area_rel",
                    "bbox_abs_m",
                    "cg_dist_m",
                    "principal_inertia_rel",
                    "principal_axis_deg",
                ):
                    self.assertIsNotNone(rec["metrics"].get(mk), f"{fname} missing {mk}")
                baseline_path = REPO_ROOT / "handoff/solidworks" / pkg_name / "baseline.json"
                self.assertEqual(rec["baseline_sha256"], cx.evidence.sha256_file(baseline_path))
            for fname, pkg_name in (
                ("20261227-sw_revolved_flanged_shaft-solidworks-catia.json", "sw_revolved_flanged_shaft"),
                ("20261227-sw_bolt_circle_surface_cut_flange-solidworks-catia.json", "sw_bolt_circle_surface_cut_flange"),
            ):
                rec = json.loads((REPO_ROOT / "evidence/catia" / fname).read_text(encoding="utf-8"))
                self.assertEqual(rec["target"]["server"], "MCP_CATIA_MechDog 1.4.2")
                self.assertEqual(rec["target"]["crosscad_ir_package"], "1.2.0")
                self.assertEqual(rec["verify_mode"], "final_reload")
                self.assertEqual(rec["result"], "PASS_CORE_STRICT")
                for mk in (
                    "volume_rel",
                    "surface_area_rel",
                    "bbox_abs_m",
                    "cg_dist_m",
                    "principal_inertia_rel",
                    "principal_axis_deg",
                ):
                    self.assertIsNotNone(rec["metrics"].get(mk), f"{fname} missing {mk}")
                baseline_path = REPO_ROOT / "handoff/solidworks" / pkg_name / "baseline.json"
                self.assertEqual(rec["baseline_sha256"], cx.evidence.sha256_file(baseline_path))
            sw_catia = json.loads(
                (REPO_ROOT / "evidence/catia/20261227-sweep_non_adjacent_sketch-hand_authored-catia.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(sw_catia["target"]["server"], "MCP_CATIA_MechDog 1.3.0")
            self.assertEqual(sw_catia["verify_mode"], "final_reload")
            self.assertEqual(sw_catia["result"], "PASS_CORE_STRICT")
            for mk in (
                "volume_rel",
                "surface_area_rel",
                "bbox_abs_m",
                "cg_dist_m",
                "principal_inertia_rel",
                "principal_axis_deg",
            ):
                self.assertIsNotNone(sw_catia["metrics"].get(mk), f"sweep missing {mk}")
            sc_catia = json.loads(
                (REPO_ROOT / "evidence/catia/20261227-surface_cut_var_fillet-hand_authored-catia.json").read_text(encoding="utf-8")
            )
            self.assertEqual(sc_catia["result"], "PASS_CORE_STRICT")
            f6_catia = json.loads(
                (REPO_ROOT / "evidence/catia/20261227-F6_backface_sw_canonical_revTrue.ir-solidworks-catia.json").read_text(encoding="utf-8")
            )
            self.assertEqual(f6_catia["result"], "PASS_CORE_STRICT")
            self.assertIn("CROSSCAD_OFFSET_FACE_FLIPPED_FRAME_KEPT", f6_catia["warnings"])
            self.assertIn("zero_material_delta", f6_catia["warnings"])
            self.assertEqual(m["links"]["hand_authored -> creo"]["counts"]["PASS_CORE_STRICT"], 32)
            self.assertEqual(m["hybrid_links"]["hand_authored -> creo"]["counts"]["PASS_CORE_STRICT"], 1)
            for stem in (
                "draft_neutral_block", "rib_normal_single_side", "rib_parallel_diagonal",
                "sheet_metal_edge_flange_v13", "surface_offset_open_v13",
            ):
                path = REPO_ROOT / "evidence/creo" / f"20261229-{stem}-hand_authored-creo.json"
                rec = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(rec["fixture"], f"conformance/valid/core/{stem}.json")
                self.assertEqual(rec["link"], {"source_cad": "hand_authored", "target_cad": "creo"})
                self.assertEqual(rec["verify_mode"], "final_reload")
                self.assertTrue(rec["saved_file_reloaded_and_verified"])
                self.assertRegex(rec["job_id"], r"^[0-9a-f]{32}$")
                self.assertEqual(rec["result"], "PASS_CORE_STRICT")
                self.assertEqual(rec["target"]["cad_version"], "Creo Parametric 10.0.0.0")
                for metric, value in rec["metrics"].items():
                    if stem == "surface_offset_open_v13" and metric in (
                        "volume_rel", "principal_axis_deg", "principal_inertia_rel"
                    ):
                        self.assertIsNone(value)
                    else:
                        self.assertIsNotNone(value)
            for fname in (
                "20261227-N1_sketchframe_aligned_revTrue.ir-hand_authored-creo.json",
                "20261227-N2_canonical_aligned_revFalse.ir-hand_authored-creo.json",
                "20261227-N3_canonical_aligned_revTrue.ir-hand_authored-creo.json",
                "20261227-N4_canonical_flipped_revTrue.ir-hand_authored-creo.json",
                "20261227-surface_cut_var_fillet-hand_authored-creo.json",
            ):
                rec = json.loads((REPO_ROOT / "evidence/creo" / fname).read_text(encoding="utf-8"))
                self.assertEqual(rec["target"]["server"], "MCP_CREO_MechDog 0.127.0")
                self.assertEqual(rec["target"]["crosscad_ir_package"], "1.2.0")
                self.assertEqual(rec["verify_mode"], "final_reload")
                self.assertEqual(rec["result"], "PASS_CORE_STRICT")
                for mk in (
                    "volume_rel",
                    "surface_area_rel",
                    "bbox_abs_m",
                    "cg_dist_m",
                    "principal_inertia_rel",
                    "principal_axis_deg",
                ):
                    self.assertIsNotNone(rec["metrics"].get(mk), f"{fname} missing {mk}")
            n4_creo = json.loads(
                (REPO_ROOT / "evidence/creo/20261227-N4_canonical_flipped_revTrue.ir-hand_authored-creo.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertIn("CROSSCAD_FLIPPED_FRAME_REVERSED_ALIGNED", n4_creo["warnings"])
            self.assertEqual(m["links"]["catia -> creo"]["counts"]["PASS_CORE_STRICT"], 12)
            self.assertEqual(m["links"]["catia -> creo"]["counts"]["PASS_APPROXIMATED"], 1)
            self.assertEqual(m["links"]["solidworks -> creo"]["counts"]["PASS_CORE_STRICT"], 11)
            for fname, pkg_name, want_server, want_ir_pkg in (
                ("20261227-catia_plate_with_hole_fillet-catia-creo.json", "catia_plate_with_hole_fillet", "MCP_CREO_MechDog 0.127.0", "1.2.0"),
                ("20261227-catia_stepped_flange_block-catia-creo.json", "catia_stepped_flange_block", "MCP_CREO_MechDog 0.127.0", "1.2.0"),
                ("20261228-catia_block_with_var_fillet-catia-creo.json", "catia_block_with_var_fillet", "MCP_CREO_MechDog 0.128.2", "1.2.0"),
                ("20261228-catia_bolt_circle_flange-catia-creo.json", "catia_bolt_circle_flange", "MCP_CREO_MechDog 0.128.1", "1.2.0"),
                ("20261228-catia_shelled_rib_bracket-catia-creo.json", "catia_shelled_rib_bracket", "MCP_CREO_MechDog 0.128.3", "1.2.1"),
                ("20261228-catia_loft_combine_adapter-catia-creo.json", "catia_loft_combine_adapter", "MCP_CREO_MechDog 0.128.3", "1.2.1"),
                ("20261228-catia_block_pin_assembly-catia-creo.json", "catia_block_pin_assembly", "MCP_CREO_MechDog 0.128.3", "1.2.1"),
                ("20261230-catia_drafted_rib_housing_v13-catia-creo.json", "catia_drafted_rib_housing_v13", "MCP_CREO_MechDog 0.135.1", "1.3.2"),
                ("20261230-catia_curved_visor_shell_v13-catia-creo.json", "catia_curved_visor_shell_v13", "MCP_CREO_MechDog 0.135.1", "1.3.2"),
                ("20261230-catia_threaded_flanged_hub_v14-catia-creo.json", "catia_threaded_flanged_hub_v14", "MCP_CREO_MechDog 0.135.1", "1.4.0"),
            ):
                rec = json.loads((REPO_ROOT / "evidence/creo" / fname).read_text(encoding="utf-8"))
                self.assertEqual(rec["target"]["server"], want_server)
                self.assertEqual(rec["target"]["crosscad_ir_package"], want_ir_pkg)
                self.assertEqual(rec["verify_mode"], "final_reload")
                self.assertEqual(rec["result"], "PASS_CORE_STRICT")
                req_metrics = (
                    ("volume_rel", "surface_area_rel", "bbox_abs_m", "cg_dist_m")
                    if pkg_name == "catia_block_pin_assembly"
                    else (
                        "volume_rel",
                        "surface_area_rel",
                        "bbox_abs_m",
                        "cg_dist_m",
                        "principal_inertia_rel",
                        "principal_axis_deg",
                    )
                )
                for mk in req_metrics:
                    self.assertIsNotNone(rec["metrics"].get(mk), f"{fname} missing {mk}")
                baseline_path = REPO_ROOT / "handoff/catia" / pkg_name / "baseline.json"
                self.assertEqual(rec["baseline_sha256"], cx.evidence.sha256_file(baseline_path))
            for fname, pkg_name, exp_comps, exp_mates in (
                ("20261228-catia_nested_subasm_datum_assembly-catia-creo.json", "catia_nested_subasm_datum_assembly", 2, 4),
                ("20261228-catia_tangent_angle_assembly-catia-creo.json", "catia_tangent_angle_assembly", 3, 7),
            ):
                rec = json.loads((REPO_ROOT / "evidence/creo" / fname).read_text(encoding="utf-8"))
                self.assertEqual(rec["target"]["server"], "MCP_CREO_MechDog 0.128.8")
                self.assertEqual(rec["target"]["crosscad_ir_package"], "1.2.1")
                self.assertEqual(rec["verify_mode"], "final_reload")
                self.assertEqual(rec["result"], "PASS_CORE_STRICT")
                for mk in ("volume_rel", "surface_area_rel", "bbox_abs_m", "cg_dist_m"):
                    self.assertIsNotNone(rec["metrics"].get(mk), f"{fname} missing {mk}")
                baseline_path = REPO_ROOT / "handoff/catia" / pkg_name / "baseline.json"
                self.assertEqual(rec["baseline_sha256"], cx.evidence.sha256_file(baseline_path))
                am = rec["assembly_metrics"]
                self.assertEqual(len(am["component_pose_errors"]), exp_comps)
                for pe in am["component_pose_errors"]:
                    self.assertLessEqual(pe["translation_abs_m"], 1e-6)
                    self.assertEqual(pe["rotation_deg"], 0.0)
                self.assertEqual(am["constraint_summary"]["total"], exp_mates)
                self.assertEqual(am["constraint_summary"]["solved"], exp_mates)
                self.assertEqual(am["constraint_summary"]["failed"], 0)
                self.assertEqual(am["constraint_summary"]["gapped"], 0)
            for fname, pkg_name, want_server in (
                ("20261228-sw_plate_with_hole_fillet-solidworks-creo.json", "sw_plate_with_hole_fillet", "MCP_CREO_MechDog 0.128.2"),
                ("20261228-sw_stepped_block_with_var_fillet-solidworks-creo.json", "sw_stepped_block_with_var_fillet", "MCP_CREO_MechDog 0.128.1"),
                ("20261228-sw_revolved_flanged_shaft-solidworks-creo.json", "sw_revolved_flanged_shaft", "MCP_CREO_MechDog 0.128.2"),
                ("20261228-sw_bolt_circle_surface_cut_flange-solidworks-creo.json", "sw_bolt_circle_surface_cut_flange", "MCP_CREO_MechDog 0.128.2"),
            ):
                rec = json.loads((REPO_ROOT / "evidence/creo" / fname).read_text(encoding="utf-8"))
                self.assertEqual(rec["target"]["server"], want_server)
                self.assertEqual(rec["target"]["crosscad_ir_package"], "1.2.0")
                self.assertEqual(rec["verify_mode"], "final_reload")
                self.assertEqual(rec["result"], "PASS_CORE_STRICT")
                for mk in (
                    "volume_rel",
                    "surface_area_rel",
                    "bbox_abs_m",
                    "cg_dist_m",
                    "principal_inertia_rel",
                    "principal_axis_deg",
                ):
                    self.assertIsNotNone(rec["metrics"].get(mk), f"{fname} missing {mk}")
                baseline_path = REPO_ROOT / "handoff/solidworks" / pkg_name / "baseline.json"
                self.assertEqual(rec["baseline_sha256"], cx.evidence.sha256_file(baseline_path))
            creo_sweep = json.loads(
                (REPO_ROOT / "evidence/creo/20261228-sweep_non_adjacent_sketch-hand_authored-creo.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(creo_sweep["target"]["server"], "MCP_CREO_MechDog 0.128.2")
            self.assertEqual(creo_sweep["target"]["crosscad_ir_package"], "1.2.0")
            self.assertEqual(creo_sweep["verify_mode"], "final_reload")
            self.assertEqual(creo_sweep["result"], "PASS_CORE_STRICT")
            for mk in (
                "volume_rel",
                "surface_area_rel",
                "bbox_abs_m",
                "cg_dist_m",
                "principal_inertia_rel",
                "principal_axis_deg",
            ):
                self.assertIsNotNone(creo_sweep["metrics"].get(mk), f"creo sweep missing {mk}")
            self.assertNotIn("creo -> creo", m["links"])
            self.assertIn("catia -> solidworks", m["links"])
            self.assertEqual(m["links"]["catia -> solidworks"]["counts"]["PASS_CORE_STRICT"], 12)
            self.assertEqual(m["links"]["catia -> solidworks"]["counts"]["PASS_APPROXIMATED"], 1)
            self.assertEqual(m["links"]["catia -> solidworks"]["counts"]["FAIL"], 0)
            self.assertEqual(m["links"]["catia -> solidworks"]["counts"]["UNKNOWN"], 0)
            for fname, pkg_name, exp_comps, exp_mates in (
                ("20261228-catia_tangent_angle_assembly-catia_to_sw.json", "catia_tangent_angle_assembly", 3, 7),
                ("20261228-catia_nested_subasm_datum_assembly-catia_to_sw.json", "catia_nested_subasm_datum_assembly", 2, 4),
            ):
                rec = json.loads((REPO_ROOT / "evidence/sw" / fname).read_text(encoding="utf-8"))
                self.assertEqual(rec["target"]["server"], "MCP_Solidworks_Mechdog 0.33.3")
                self.assertEqual(rec["target"]["crosscad_ir_package"], "1.2.1")
                self.assertEqual(rec["verify_mode"], "final_reload")
                self.assertEqual(rec["result"], "PASS_CORE_STRICT")
                am = rec.get("assembly_metrics")
                self.assertIsInstance(am, dict)
                self.assertEqual(len(am["component_pose_errors"]), exp_comps)
                self.assertEqual(am["constraint_summary"]["total"], exp_mates)
                self.assertEqual(am["constraint_summary"]["solved"], exp_mates)
                self.assertEqual(am["constraint_summary"]["failed"], 0)
                self.assertEqual(am["constraint_summary"]["gapped"], 0)
                baseline_path = REPO_ROOT / "handoff/catia" / pkg_name / "baseline.json"
                self.assertEqual(rec["baseline_sha256"], cx.evidence.sha256_file(baseline_path))
            for fname, pkg_name, need_inertia in (
                ("20261228-catia_shelled_rib_bracket-catia_to_sw.json", "catia_shelled_rib_bracket", True),
                ("20261228-catia_loft_combine_adapter-catia_to_sw.json", "catia_loft_combine_adapter", True),
                ("20261228-catia_block_pin_assembly-catia_to_sw.json", "catia_block_pin_assembly", False),
            ):
                rec = json.loads((REPO_ROOT / "evidence/sw" / fname).read_text(encoding="utf-8"))
                self.assertEqual(rec["target"]["server"], "MCP_Solidworks_Mechdog 0.33.0+dev")
                self.assertEqual(rec["target"]["crosscad_ir_package"], "1.2.0")
                self.assertEqual(rec["verify_mode"], "final_reload")
                self.assertEqual(rec["result"], "PASS_CORE_STRICT")
                req_mks = ("volume_rel", "surface_area_rel", "bbox_abs_m", "cg_dist_m")
                if need_inertia:
                    req_mks += ("principal_inertia_rel", "principal_axis_deg")
                for mk in req_mks:
                    self.assertIsNotNone(rec["metrics"].get(mk), f"{fname} missing {mk}")
                baseline_path = REPO_ROOT / "handoff/catia" / pkg_name / "baseline.json"
                self.assertEqual(rec["baseline_sha256"], cx.evidence.sha256_file(baseline_path))
            self.assertIn("creo -> solidworks", m["links"])
            self.assertEqual(m["links"]["creo -> solidworks"]["counts"]["PASS_CORE_STRICT"], 9)
            self.assertEqual(m["links"]["creo -> solidworks"]["counts"]["FAIL"], 0)
            self.assertEqual(m["links"]["creo -> solidworks"]["counts"]["UNKNOWN"], 0)
            creo_asm = json.loads(
                (REPO_ROOT / "evidence/sw/20261228-creo_stepped_bushing_assembly-creo_to_sw.json").read_text(encoding="utf-8")
            )
            self.assertEqual(creo_asm["target"]["server"], "MCP_Solidworks_Mechdog 0.33.3")
            self.assertEqual(creo_asm["target"]["crosscad_ir_package"], "1.2.1")
            self.assertEqual(creo_asm["verify_mode"], "final_reload")
            self.assertEqual(creo_asm["result"], "PASS_CORE_STRICT")
            self.assertEqual(len(creo_asm["assembly_metrics"]["component_pose_errors"]), 2)
            self.assertEqual(creo_asm["assembly_metrics"]["constraint_summary"]["total"], 3)
            self.assertEqual(creo_asm["assembly_metrics"]["constraint_summary"]["solved"], 3)
            self.assertEqual(creo_asm["assembly_metrics"]["constraint_summary"]["failed"], 0)
            self.assertEqual(creo_asm["assembly_metrics"]["constraint_summary"]["gapped"], 0)
            self.assertEqual(
                creo_asm["baseline_sha256"],
                cx.evidence.sha256_file(REPO_ROOT / "handoff/creo/creo_stepped_bushing_assembly/baseline.json"),
            )
            for fname, pkg_name in (
                ("20261228-creo_plate_with_hole_fillet-creo_to_sw.json", "creo_plate_with_hole_fillet"),
                ("20261228-creo_revolved_flanged_shaft-creo_to_sw.json", "creo_revolved_flanged_shaft"),
            ):
                rec = json.loads((REPO_ROOT / "evidence/sw" / fname).read_text(encoding="utf-8"))
                self.assertEqual(rec["target"]["server"], "MCP_Solidworks_Mechdog 0.33.1")
                self.assertEqual(rec["target"]["crosscad_ir_package"], "1.2.1")
                self.assertEqual(rec["verify_mode"], "final_reload")
                self.assertEqual(rec["result"], "PASS_CORE_STRICT")
                for mk in (
                    "volume_rel",
                    "surface_area_rel",
                    "bbox_abs_m",
                    "cg_dist_m",
                    "principal_inertia_rel",
                    "principal_axis_deg",
                ):
                    self.assertIsNotNone(rec["metrics"].get(mk), f"{fname} missing {mk}")
                baseline_path = REPO_ROOT / "handoff/creo" / pkg_name / "baseline.json"
                self.assertEqual(rec["baseline_sha256"], cx.evidence.sha256_file(baseline_path))
            sw_asm_dir = REPO_ROOT / "handoff/solidworks/sw_flanged_bushing_assembly"
            sw_asm_manifest = json.loads((sw_asm_dir / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(sw_asm_manifest["package_schema"], "crosscad-package/1")
            self.assertEqual(sw_asm_manifest["kind"], "assembly")
            self.assertEqual(
                sw_asm_manifest["entry_sha256"],
                cx.evidence.sha256_file(sw_asm_dir / sw_asm_manifest["entry"]),
            )
            self.assertEqual(
                sw_asm_manifest["baseline_sha256"],
                cx.evidence.sha256_file(sw_asm_dir / sw_asm_manifest["baseline_file"]),
            )
            for rel in (
                "assemblies/flanged_bushing.ir.json",
                "parts/housing_block.ir.json",
                "parts/stepped_pin.ir.json",
            ):
                rep = cx.validate(json.loads((sw_asm_dir / rel).read_text(encoding="utf-8")))
                self.assertTrue(rep.ok, msg=f"{rel}: {rep.errors}")
            sw_mm_dir = REPO_ROOT / "handoff/solidworks/sw_multi_mate_bracket_assembly"
            sw_mm_manifest = json.loads((sw_mm_dir / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(sw_mm_manifest["package_schema"], "crosscad-package/1")
            self.assertEqual(sw_mm_manifest["kind"], "assembly")
            self.assertEqual(sw_mm_manifest["component_count"], 3)
            self.assertEqual(sw_mm_manifest["mate_count"], 7)
            self.assertEqual(
                sw_mm_manifest["entry_sha256"],
                cx.evidence.sha256_file(sw_mm_dir / sw_mm_manifest["entry"]),
            )
            self.assertEqual(
                sw_mm_manifest["baseline_sha256"],
                cx.evidence.sha256_file(sw_mm_dir / sw_mm_manifest["baseline_file"]),
            )
            for prec in sw_mm_manifest["parts"]:
                self.assertEqual(
                    prec["sha256"],
                    cx.evidence.sha256_file(sw_mm_dir / prec["path"]),
                )
            for rel in (
                "assemblies/multi_mate_bracket.ir.json",
                "parts/base_plate.ir.json",
                "parts/spacer_block.ir.json",
                "parts/stop_block.ir.json",
            ):
                rep = cx.validate(json.loads((sw_mm_dir / rel).read_text(encoding="utf-8")))
                self.assertTrue(rep.ok, msg=f"{rel}: {rep.errors}")
            sw_8bar_dir = REPO_ROOT / "handoff/solidworks/sw_8bar_elevator_assembly_v14"
            sw_8bar_manifest = json.loads((sw_8bar_dir / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(sw_8bar_manifest["package_version"], "crosscad-package/1")
            self.assertEqual(sw_8bar_manifest["package_schema"], "crosscad-package/1")
            self.assertEqual(sw_8bar_manifest["kind"], "assembly")
            self.assertEqual(sw_8bar_manifest["schema_version"], "crosscad-ir/1.4")
            self.assertEqual(sw_8bar_manifest["source_cad"], "solidworks")
            self.assertEqual(sw_8bar_manifest["component_count"], 23)
            self.assertEqual(sw_8bar_manifest["mate_count"], 31)
            self.assertEqual(len(sw_8bar_manifest["parts"]), 13)
            self.assertEqual(sw_8bar_manifest["gaps"], [])
            self.assertEqual(
                sw_8bar_manifest["entry_sha256"],
                cx.evidence.sha256_file(sw_8bar_dir / sw_8bar_manifest["entry"]),
            )
            self.assertEqual(
                sw_8bar_manifest["baseline_sha256"],
                cx.evidence.sha256_file(sw_8bar_dir / sw_8bar_manifest["baseline_file"]),
            )
            for prec in sw_8bar_manifest["parts"]:
                self.assertEqual(prec["sha256"], cx.evidence.sha256_file(sw_8bar_dir / prec["path"]))
                self.assertEqual(
                    prec["baseline_sha256"],
                    cx.evidence.sha256_file(sw_8bar_dir / prec["baseline_path"]),
                )
            for fname, pkg_name in (
                ("20261228-catia_block_with_var_fillet-catia_to_sw.json", "catia_block_with_var_fillet"),
                ("20261228-catia_bolt_circle_flange-catia_to_sw.json", "catia_bolt_circle_flange"),
                ("20261228-catia_plate_with_hole_fillet-catia_to_sw.json", "catia_plate_with_hole_fillet"),
                ("20261228-catia_stepped_flange_block-catia_to_sw.json", "catia_stepped_flange_block"),
            ):
                rec = json.loads((REPO_ROOT / "evidence/sw" / fname).read_text(encoding="utf-8"))
                self.assertEqual(rec["target"]["server"], "MCP_Solidworks_Mechdog 0.30.1")
                self.assertEqual(rec["target"]["crosscad_ir_package"], "1.2.0")
                self.assertEqual(rec["verify_mode"], "final_reload")
                self.assertEqual(rec["result"], "PASS_CORE_STRICT")
                for mk in (
                    "volume_rel",
                    "surface_area_rel",
                    "bbox_abs_m",
                    "cg_dist_m",
                    "principal_inertia_rel",
                    "principal_axis_deg",
                ):
                    self.assertIsNotNone(rec["metrics"].get(mk), f"{fname} missing {mk}")
                baseline_path = REPO_ROOT / "handoff/catia" / pkg_name / "baseline.json"
                self.assertEqual(rec["baseline_sha256"], cx.evidence.sha256_file(baseline_path))
            self.assertIn("creo -> solidworks", m["links"])
            self.assertIn("hand_authored -> solidworks", m["links"])
            self.assertIn("solidworks -> creo", m["links"])
            self.assertEqual(m["links"]["creo -> solidworks"]["counts"]["PASS_CORE_STRICT"], 9)
            self.assertEqual(m["links"]["creo -> solidworks"]["counts"]["FAIL"], 0)
            self.assertEqual(m["links"]["creo -> solidworks"]["counts"]["UNKNOWN"], 0)
            self.assertEqual(m["links"]["hand_authored -> solidworks"]["counts"]["PASS_CORE_STRICT"], 30)
            self.assertEqual(m["links"]["solidworks -> creo"]["counts"]["PASS_CORE_STRICT"], 11)
            for fname, pkg_name in (
                (
                    "20261228-sw_flanged_bushing_assembly-solidworks-creo.json",
                    "sw_flanged_bushing_assembly",
                ),
                (
                    "20261228-sw_multi_mate_bracket_assembly-solidworks-creo.json",
                    "sw_multi_mate_bracket_assembly",
                ),
            ):
                rec = json.loads((REPO_ROOT / "evidence/creo" / fname).read_text(encoding="utf-8"))
                self.assertEqual(rec["target"]["server"], "MCP_CREO_MechDog 0.128.4")
                self.assertEqual(rec["target"]["crosscad_ir_package"], "1.2.1")
                self.assertEqual(rec["verify_mode"], "final_reload")
                self.assertEqual(rec["result"], "PASS_CORE_STRICT")
                for mk in ("volume_rel", "surface_area_rel", "bbox_abs_m", "cg_dist_m"):
                    self.assertIsNotNone(rec["metrics"].get(mk), f"{fname} missing {mk}")
                baseline_path = REPO_ROOT / "handoff/solidworks" / pkg_name / "baseline.json"
                self.assertEqual(rec["baseline_sha256"], cx.evidence.sha256_file(baseline_path))
            sw_sweep = json.loads(
                (REPO_ROOT / "evidence/sw/20261228-sweep_non_adjacent_sketch-hand_authored_to_sw.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual(sw_sweep["target"]["server"], "MCP_Solidworks_Mechdog 0.31.0")
            self.assertEqual(sw_sweep["target"]["crosscad_ir_package"], "1.2.0")
            self.assertEqual(sw_sweep["verify_mode"], "final_reload")
            self.assertEqual(sw_sweep["result"], "PASS_CORE_STRICT")
            for mk in (
                "volume_rel",
                "surface_area_rel",
                "bbox_abs_m",
                "cg_dist_m",
                "principal_inertia_rel",
                "principal_axis_deg",
            ):
                self.assertIsNotNone(sw_sweep["metrics"].get(mk), f"sweep missing {mk}")
            sw_v030_files = sorted(
                p for p in (REPO_ROOT / "evidence/sw").glob("20261228-*.json")
                if not p.name.endswith("-catia_to_sw.json")
                and p.name not in {
                    "20261228-creo_plate_with_hole_fillet-creo_to_sw.json",
                    "20261228-creo_revolved_flanged_shaft-creo_to_sw.json",
                    "20261228-creo_stepped_bushing_assembly-creo_to_sw.json",
                }
                and "sweep_non_adjacent_sketch" not in p.name
                and not p.name.startswith("20261228-v13_")
            )
            self.assertEqual(len(sw_v030_files), 12)
            sw_v13_files = sorted((REPO_ROOT / "evidence/sw").glob("20261228-v13_*.json"))
            self.assertEqual(len(sw_v13_files), 5)
            for v13f in sw_v13_files:
                rec = json.loads(v13f.read_text(encoding="utf-8"))
                self.assertEqual(rec["target"]["server"], "MCP_Solidworks_Mechdog 0.34.0+dev (60173fd)")
                self.assertEqual(rec["target"]["crosscad_ir_package"], "1.3.0-draft (8caf995)")
                self.assertEqual(rec["verify_mode"], "final_reload")
                self.assertEqual(rec["result"], "PASS_CORE_STRICT")
            for sf in sw_v030_files:
                rec = json.loads(sf.read_text(encoding="utf-8"))
                self.assertEqual(rec["target"]["server"], "MCP_Solidworks_Mechdog 0.30.0")
                self.assertEqual(rec["target"]["crosscad_ir_package"], "1.2.0")
                self.assertEqual(rec["verify_mode"], "final_reload")
                self.assertEqual(rec["result"], "PASS_CORE_STRICT")
            f6_sw = json.loads(
                (REPO_ROOT / "evidence/sw/20261228-F6_backface_sw_canonical_revTrue.ir-hand_authored_to_sw.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertTrue(f6_sw["warnings"], "F6 SW receipt must surface node warning")
            sc_sw = json.loads(
                (REPO_ROOT / "evidence/sw/20261228-surface_cut_var_fillet-hand_authored_to_sw.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertLess(sc_sw["metrics"]["cg_dist_m"], 1.5e-7)

    def test_creo_stepped_bushing_assembly(self) -> None:
        root = REPO_ROOT / "handoff/creo/creo_stepped_bushing_assembly"
        manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        for field in ("package_version", "package_schema"):
            self.assertEqual(manifest[field], "crosscad-package/1")
        self.assertEqual(manifest["kind"], "assembly")
        self.assertEqual(manifest["source_cad"], "creo")
        self.assertEqual(manifest["schema_version"], "crosscad-ir/1.2")
        self.assertEqual(manifest["gaps"], [])
        self.assertEqual(manifest["entry"], "assemblies/stepped_bushing.ir.json")
        self.assertEqual(manifest["baseline_file"], "baseline.json")
        self.assertEqual(manifest["baseline_sha256"], cx.evidence.sha256_file(root / "baseline.json"))
        self.assertEqual(manifest["assemblies"], [{"path": manifest["entry"], "sha256": manifest["entry_sha256"]}])
        paths = ["parts/mount_block.ir.json", "parts/collared_pin.ir.json"]
        self.assertCountEqual([p["path"] for p in manifest["parts"]], paths)
        for item in manifest["assemblies"] + manifest["parts"]:
            path = root / item["path"]
            self.assertEqual(item["sha256"], cx.evidence.sha256_file(path))
            doc = json.loads(path.read_text(encoding="utf-8"))
            report = cx.validate(doc)
            self.assertTrue(report.ok, report.to_dict())
            self.assertEqual(report.gaps, [])
            self.assertFalse(doc.get("extensions_required"))
            self.assertEqual(doc["source_cad"], "creo")
            self.assertEqual(doc["schema_version"], manifest["schema_version"])
            self.assertEqual(doc["units"], "meters")
            self.assertEqual(doc["extrude_direction_basis"], "sketch_frame")

        graph = json.loads((root / manifest["entry"]).read_text(encoding="utf-8"))
        self.assertEqual(graph["document_type"], "assembly")
        nodes = graph["nodes"]
        self.assertEqual([n["type"] for n in nodes], ["component"] * 2 + ["mate"] * 3)
        self.assertEqual(manifest["component_count"], 2)
        self.assertEqual(manifest["mate_count"], 3)
        self.assertEqual([n["source"]["path"] for n in nodes[:2]], paths)
        self.assertEqual([n["mate_type"] for n in nodes[2:]], ["lock", "concentric", "coincident"])
        self.assertNotIn("alignment", nodes[3])
        self.assertEqual([s["kind"] for s in nodes[3]["sides"]], ["axis", "axis"])
        for side in nodes[3]["sides"]:
            self.assertEqual(side["anchor"]["dir"], [0.0, 0.0, 1.0])
        self.assertEqual(nodes[-1]["alignment"], "anti_aligned")
        self.assertEqual([s["kind"] for s in nodes[-1]["sides"]], ["face", "face"])
        self.assertEqual(nodes[-1]["sides"][0]["anchor"]["dir"], [0.0, 0.0, 1.0])
        self.assertEqual(nodes[-1]["sides"][1]["anchor"]["dir"], [0.0, 0.0, -1.0])
        for node, z in zip(nodes[:2], (0.0, 0.02)):
            self.assertEqual(node["rotation_order"], "row_major")
            self.assertEqual(node["transform"], [1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, z, 1])

    def test_handoff_packages_valid_and_baselines_match(self) -> None:
        handoff_root = REPO_ROOT / "handoff"
        ir_files = sorted(handoff_root.rglob("model.ir.json"))
        self.assertGreaterEqual(len(ir_files), 10)
        sw_ir_files = sorted((handoff_root / "solidworks").rglob("model.ir.json"))
        self.assertEqual(len(sw_ir_files), 6)
        creo_ir_files = sorted((handoff_root / "creo").rglob("model.ir.json"))
        self.assertEqual(len(creo_ir_files), 4)
        freecad_ir_files = sorted((handoff_root / "freecad").rglob("model.ir.json"))
        self.assertEqual(len(freecad_ir_files), 3)
        for fc_ir in freecad_ir_files:
            fc_doc = json.loads(fc_ir.read_text(encoding="utf-8-sig"))
            self.assertEqual(fc_doc["source_cad"], "freecad")
            self.assertFalse(
                fc_doc.get("extensions_required"),
                msg=f"{fc_ir} must have empty/absent extensions_required",
            )
            mf = json.loads((fc_ir.parent / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(mf["package_schema"], "crosscad-package/1")
            self.assertEqual(mf["source_cad"], "freecad")
            self.assertEqual(mf["ir_sha256"], cx.evidence.sha256_file(fc_ir))
            self.assertEqual(mf["baseline_sha256"], cx.evidence.sha256_file(fc_ir.parent / mf["baseline_file"]))
        for creo_ir in creo_ir_files:
            creo_doc = json.loads(creo_ir.read_text(encoding="utf-8-sig"))
            self.assertFalse(
                creo_doc.get("extensions_required"),
                msg=f"{creo_ir} must have empty/absent extensions_required",
            )

        evidence_by_fixture: dict[str, list[dict]] = {}
        for ev_path in sorted((REPO_ROOT / "evidence").rglob("*.json")):
            ev = json.loads(ev_path.read_text(encoding="utf-8-sig"))
            evidence_by_fixture.setdefault(ev["fixture"], []).append(ev)

        for ir_path in ir_files:
            doc = json.loads(ir_path.read_text(encoding="utf-8-sig"))
            rep = cx.validate(doc)
            self.assertTrue(rep.ok, msg=f"{ir_path}: {rep.to_dict()}")

            baseline_path = ir_path.parent / "baseline.json"
            if baseline_path.is_file():
                rel_fixture = ir_path.relative_to(REPO_ROOT).as_posix()
                expected_sha = cx.evidence.sha256_file(baseline_path)
                for ev in evidence_by_fixture.get(rel_fixture, []):
                    if ev.get("baseline_sha256"):
                        self.assertEqual(
                            ev["baseline_sha256"],
                            expected_sha,
                            msg=f"baseline_sha256 mismatch for {rel_fixture}",
                        )

        # Validate crosscad-package/1 assembly packages (assemblies/*.ir.json + parts/*.ir.json)
        asm_ir_files = sorted(handoff_root.rglob("assemblies/*.ir.json"))
        part_ir_files = sorted(handoff_root.rglob("parts/*.ir.json"))
        self.assertGreaterEqual(len(asm_ir_files), 1)
        self.assertGreaterEqual(len(part_ir_files), 2)

        for part_path in part_ir_files:
            pdoc = json.loads(part_path.read_text(encoding="utf-8-sig"))
            prep = cx.validate(pdoc)
            self.assertTrue(prep.ok, msg=f"{part_path}: {prep.to_dict()}")
            self.assertEqual(prep.gaps, [], msg=f"{part_path}: unexpected gaps {prep.gaps}")

        for asm_path in asm_ir_files:
            pkg_dir = asm_path.parent.parent
            self.assertTrue((pkg_dir / "manifest.json").is_file(), msg=f"missing manifest.json in {pkg_dir}")
            self.assertTrue((pkg_dir / "baseline.json").is_file(), msg=f"missing baseline.json in {pkg_dir}")
            adoc = json.loads(asm_path.read_text(encoding="utf-8-sig"))
            arep = cx.validate(adoc)
            self.assertTrue(arep.ok, msg=f"{asm_path}: {arep.to_dict()}")
            self.assertEqual(arep.gaps, [], msg=f"{asm_path}: unexpected gaps {arep.gaps}")
            for node in adoc.get("nodes") or []:
                if isinstance(node, dict) and node.get("type") == "component":
                    src_rel = (node.get("source") or {}).get("path")
                    self.assertTrue(
                        src_rel and (pkg_dir / src_rel).is_file(),
                        msg=f"{asm_path}: missing component source {src_rel!r}",
                    )

        # Verify manifest & LF SHA-256 integrity for CATIA Phase 2 advanced assembly handoffs
        for pkg_name, exp_subasm, exp_comps, exp_mates in (
            ("catia_tangent_angle_assembly", 0, 3, 7),
            ("catia_nested_subasm_datum_assembly", 1, 2, 4),
        ):
            pdir = handoff_root / "catia" / pkg_name
            manifest = json.loads((pdir / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["package_version"], "crosscad-package/1")
            self.assertEqual(manifest["kind"], "assembly")
            self.assertEqual(manifest["source_cad"], "catia")
            self.assertEqual(manifest["subassembly_count"], exp_subasm)
            self.assertEqual(manifest["component_count"], exp_comps)
            self.assertEqual(manifest["mate_count"], exp_mates)
            self.assertEqual(manifest["gaps"], [])
            self.assertEqual(
                manifest["entry_sha256"],
                cx.evidence.sha256_file(pdir / manifest["entry"]),
            )
            self.assertEqual(
                manifest["baseline_sha256"],
                cx.evidence.sha256_file(pdir / manifest["baseline_file"]),
            )
            for list_key in ("assemblies", "parts"):
                for rec in manifest.get(list_key) or []:
                    self.assertEqual(
                        rec["sha256"],
                        cx.evidence.sha256_file(pdir / rec["path"]),
                    )

    def test_evidence_catches_fake_strict_memory(self) -> None:
        ev = json.loads((REPO_ROOT / "evidence/creo/20261226-sw08_f3-sw_to_creo.json").read_text(encoding="utf-8"))
        ev["verify_mode"] = "memory"
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "bad.json"
            p.write_text(json.dumps(ev), encoding="utf-8")
            errs = cx.evidence.verify_file(p, repo_root=REPO_ROOT)
            self.assertTrue(any("verify_mode='memory'" in e for e in errs))


class TestAdjacentSketchConsumers(unittest.TestCase):
    def test_exact_adjacent_sketch_consumers_set(self) -> None:
        from crosscad_ir.validate import ADJACENT_SKETCH_CONSUMERS

        self.assertEqual(
            ADJACENT_SKETCH_CONSUMERS,
            frozenset(
                {
                    "extrude",
                    "revolve",
                    "rib",
                    "helix",
                    "sheet_metal",
                    "sketched_bend",
                    "surface_extrude",
                    "surface_revolve",
                }
            ),
        )

    def test_sweep_non_adjacent_sketch_valid(self) -> None:
        g = {
            "schema_version": "crosscad-ir/1.0",
            "units": "meters",
            "nodes": [
                {
                    "id": "profile_sk",
                    "type": "sketch",
                    "frame": F_NORM,
                    "profile": [{"kind": "circle", "cx": 0.0, "cy": 0.0, "diameter": 0.01}],
                },
                {
                    "id": "path_sk",
                    "type": "sketch",
                    "frame": {"origin": [0.0, 0.0, 0.0], "xdir": [1.0, 0.0, 0.0], "ydir": [0.0, 0.0, 1.0]},
                    "profile": [{"kind": "line", "x1": 0.0, "y1": 0.0, "x2": 0.0, "y2": 0.05}],
                },
                {"id": "sw1", "type": "sweep", "sketch": "profile_sk", "path": "path_sk", "operation": "boss"},
            ],
        }
        rep = cx.validate(g)
        self.assertTrue(rep.ok, msg=rep.to_dict())

    def test_sweep_circular_diameter_valid(self) -> None:
        g = {
            "schema_version": "crosscad-ir/1.0",
            "units": "meters",
            "nodes": [
                {
                    "id": "path_sk",
                    "type": "sketch",
                    "frame": {"origin": [0.0, 0.0, 0.0], "xdir": [1.0, 0.0, 0.0], "ydir": [0.0, 0.0, 1.0]},
                    "profile": [{"kind": "line", "x1": 0.0, "y1": 0.0, "x2": 0.0, "y2": 0.05}],
                },
                {"id": "sw1", "type": "sweep", "circular_diameter": 0.006, "path": "path_sk", "operation": "boss"},
            ],
        }
        rep = cx.validate(g)
        self.assertTrue(rep.ok, msg=rep.to_dict())

    def test_surface_sweep_non_adjacent_valid_and_invalid(self) -> None:
        valid_g = {
            "schema_version": "crosscad-ir/1.1",
            "units": "meters",
            "nodes": [
                {
                    "id": "profile_sk",
                    "type": "sketch",
                    "frame": F_NORM,
                    "profile": [{"kind": "circle", "cx": 0.0, "cy": 0.0, "diameter": 0.01}],
                },
                {
                    "id": "path_sk",
                    "type": "sketch",
                    "frame": {"origin": [0.0, 0.0, 0.0], "xdir": [1.0, 0.0, 0.0], "ydir": [0.0, 0.0, 1.0]},
                    "profile": [{"kind": "line", "x1": 0.0, "y1": 0.0, "x2": 0.0, "y2": 0.05}],
                },
                {"id": "ss1", "type": "surface_sweep", "sketch": "profile_sk", "path": "path_sk"},
            ],
        }
        self.assertTrue(cx.validate(valid_g).ok)

        same_g = json.loads(json.dumps(valid_g))
        same_g["nodes"][2]["path"] = "profile_sk"
        rep_same = cx.validate(same_g)
        self.assertFalse(rep_same.ok)
        self.assertIn("CROSSCAD_PROFILE_INVALID", {e["code"] for e in rep_same.errors})

        fwd_g = json.loads(json.dumps(valid_g))
        fwd_g["nodes"] = [
            valid_g["nodes"][1],
            {"id": "ss1", "type": "surface_sweep", "sketch": "future_sk", "path": "path_sk"},
            {"id": "future_sk", **valid_g["nodes"][0]},
        ]
        rep_fwd = cx.validate(fwd_g)
        self.assertFalse(rep_fwd.ok)
        self.assertIn("FORWARD_OR_UNKNOWN_REF", {e["code"] for e in rep_fwd.errors})

    def test_sweep_forward_ref_and_same_path_rejected(self) -> None:
        fwd_g = {
            "schema_version": "crosscad-ir/1.0",
            "units": "meters",
            "nodes": [
                {
                    "id": "path_sk",
                    "type": "sketch",
                    "frame": {"origin": [0.0, 0.0, 0.0], "xdir": [1.0, 0.0, 0.0], "ydir": [0.0, 0.0, 1.0]},
                    "profile": [{"kind": "line", "x1": 0.0, "y1": 0.0, "x2": 0.0, "y2": 0.05}],
                },
                {"id": "sw1", "type": "sweep", "sketch": "future_sk", "path": "path_sk", "operation": "boss"},
                {
                    "id": "future_sk",
                    "type": "sketch",
                    "frame": F_NORM,
                    "profile": [{"kind": "circle", "cx": 0.0, "cy": 0.0, "diameter": 0.01}],
                },
            ],
        }
        rep_fwd = cx.validate(fwd_g)
        self.assertFalse(rep_fwd.ok)
        self.assertIn("FORWARD_OR_UNKNOWN_REF", {e["code"] for e in rep_fwd.errors})

        same_g = {
            "schema_version": "crosscad-ir/1.0",
            "units": "meters",
            "nodes": [
                {
                    "id": "sk1",
                    "type": "sketch",
                    "frame": F_NORM,
                    "profile": [{"kind": "circle", "cx": 0.0, "cy": 0.0, "diameter": 0.01}],
                },
                {"id": "sw1", "type": "sweep", "sketch": "sk1", "path": "sk1", "operation": "boss"},
            ],
        }
        rep_same = cx.validate(same_g)
        self.assertFalse(rep_same.ok)
        self.assertIn("CROSSCAD_PROFILE_INVALID", {e["code"] for e in rep_same.errors})

    def test_helix_adjacency_enforced(self) -> None:
        ok_g = {
            "schema_version": "crosscad-ir/1.0",
            "units": "meters",
            "nodes": [
                {
                    "id": "helix_sk",
                    "type": "sketch",
                    "frame": F_NORM,
                    "profile": [{"kind": "circle", "cx": 0.0, "cy": 0.0, "diameter": 0.02}],
                },
                {"id": "h1", "type": "helix", "sketch": "helix_sk", "pitch": 0.005, "revolutions": 4},
            ],
        }
        self.assertTrue(cx.validate(ok_g).ok)

        bad_g = {
            "schema_version": "crosscad-ir/1.0",
            "units": "meters",
            "nodes": [
                ok_g["nodes"][0],
                {
                    "id": "other_sk",
                    "type": "sketch",
                    "frame": F_NORM,
                    "profile": [{"kind": "circle", "cx": 0.0, "cy": 0.0, "diameter": 0.005}],
                },
                {"id": "h1", "type": "helix", "sketch": "helix_sk", "pitch": 0.005, "revolutions": 4},
            ],
        }
        rep_bad = cx.validate(bad_g)
        self.assertFalse(rep_bad.ok)
        self.assertIn("SKETCH_NOT_PRECEDING", {e["code"] for e in rep_bad.errors})

    def test_evidence_assembly_metrics_validation(self) -> None:
        asm_fixture = "handoff/solidworks/sw_multi_mate_bracket_assembly/assemblies/multi_mate_bracket.ir.json"
        asm_pkg_dir = REPO_ROOT / "handoff/solidworks/sw_multi_mate_bracket_assembly"
        base_ev = {
            "evidence_schema": "crosscad-evidence/1",
            "fixture": asm_fixture,
            "fixture_sha256": cx.evidence.sha256_file(REPO_ROOT / asm_fixture),
            "link": {"source_cad": "solidworks", "target_cad": "catia"},
            "target": {
                "cad_version": "CATIA V5-6R2020 (B30 SP0)",
                "server": "MCP_CATIA_MechDog 1.9.1",
                "crosscad_ir_package": "1.2.1",
            },
            "level": "L3",
            "verify_mode": "final_reload",
            "transfer_tier": "feature",
            "result": "PASS_CORE_STRICT",
            "metrics": {
                "volume_rel": 0.0,
                "surface_area_rel": 1e-9,
                "bbox_abs_m": 0.0,
                "cg_dist_m": 1e-8,
                "principal_inertia_rel": None,
                "principal_axis_deg": None,
            },
            "assembly_metrics": {
                "component_pose_errors": [
                    {
                        "component": "BASE_PLATE.1",
                        "translation_abs_m": 0.0,
                        "rotation_deg": 0.0,
                        "expected_origin_m": [0.0, 0.0, 0.0],
                        "actual_origin_m": [0.0, 0.0, 0.0],
                    },
                    {
                        "component": "SPACER_BLOCK.1",
                        "translation_abs_m": 1e-7,
                        "rotation_deg": 0.001,
                    },
                    {
                        "component": "STOP_BLOCK.1",
                        "translation_abs_m": 2e-7,
                        "rotation_deg": 0.002,
                    },
                ],
                "constraint_summary": {
                    "total": 7,
                    "solved": 7,
                    "failed": 0,
                    "gapped": 0,
                    "mate_types": [
                        "lock",
                        "concentric",
                        "coincident",
                        "distance",
                        "parallel",
                        "perpendicular",
                    ],
                },
                "part_sha256_map": {
                    "parts/base_plate.ir.json": cx.evidence.sha256_file(asm_pkg_dir / "parts/base_plate.ir.json"),
                    "parts/spacer_block.ir.json": cx.evidence.sha256_file(asm_pkg_dir / "parts/spacer_block.ir.json"),
                    "parts/stop_block.ir.json": cx.evidence.sha256_file(asm_pkg_dir / "parts/stop_block.ir.json"),
                },
            },
            "gaps": [],
            "warnings": [],
            "run_at": "2026-12-28T06:00:00+00:00",
            "operator": "test-suite",
        }

        def check(payload: dict) -> list[str]:
            with tempfile.TemporaryDirectory() as td:
                p = Path(td) / "ev.json"
                p.write_text(json.dumps(payload), encoding="utf-8")
                return cx.evidence.verify_file(p, repo_root=REPO_ROOT)

        # 1. Valid assembly_metrics passes cleanly
        self.assertEqual(check(base_ev), [])

        # 2. Explicit null assembly_metrics is backward-compatible
        null_ev = json.loads(json.dumps(base_ev))
        null_ev["assembly_metrics"] = None
        self.assertEqual(check(null_ev), [])

        # 3. Pose translation / rotation exceeding strict limit rejected
        bad_trans = json.loads(json.dumps(base_ev))
        bad_trans["assembly_metrics"]["component_pose_errors"][1]["translation_abs_m"] = 2e-5
        self.assertTrue(any("translation_abs_m" in e for e in check(bad_trans)))

        bad_rot = json.loads(json.dumps(base_ev))
        bad_rot["assembly_metrics"]["component_pose_errors"][1]["rotation_deg"] = 0.05
        self.assertTrue(any("rotation_deg" in e for e in check(bad_rot)))

        # 4. PASS_APPROXIMATED accepts within approx bounds, rejects outside
        approx_ok = json.loads(json.dumps(base_ev))
        approx_ok["result"] = "PASS_APPROXIMATED"
        approx_ok["assembly_metrics"]["component_pose_errors"][1]["translation_abs_m"] = 3e-5
        approx_ok["assembly_metrics"]["component_pose_errors"][1]["rotation_deg"] = 0.2
        self.assertEqual(check(approx_ok), [])

        approx_bad = json.loads(json.dumps(approx_ok))
        approx_bad["assembly_metrics"]["component_pose_errors"][1]["rotation_deg"] = 0.6
        self.assertTrue(any("rotation_deg" in e for e in check(approx_bad)))

        # 5. Unsolved / failed / inconsistent constraint_summary rejected
        unsolved = json.loads(json.dumps(base_ev))
        unsolved["assembly_metrics"]["constraint_summary"]["solved"] = 6
        self.assertTrue(any("not fully solved" in e for e in check(unsolved)))

        inconsistent_cs = json.loads(json.dumps(base_ev))
        inconsistent_cs["assembly_metrics"]["constraint_summary"]["failed"] = 1
        self.assertTrue(any("counts inconsistent" in e for e in check(inconsistent_cs)))

        # 6. Duplicate component name rejected
        dup_comp = json.loads(json.dumps(base_ev))
        dup_comp["assembly_metrics"]["component_pose_errors"].append(
            {"component": "BASE_PLATE.1", "translation_abs_m": 0.0, "rotation_deg": 0.0}
        )
        self.assertTrue(any("duplicate component" in e for e in check(dup_comp)))

        # 7. Part SHA-256 mismatch and path traversal rejected
        bad_sha = json.loads(json.dumps(base_ev))
        bad_sha["assembly_metrics"]["part_sha256_map"]["parts/base_plate.ir.json"] = "0" * 64
        self.assertTrue(any("sha256 mismatch" in e for e in check(bad_sha)))

        traversal = json.loads(json.dumps(base_ev))
        traversal["assembly_metrics"]["part_sha256_map"]["../../../../README.md"] = "0" * 64
        self.assertTrue(any("not found" in e for e in check(traversal)))


if __name__ == "__main__":
    unittest.main()
