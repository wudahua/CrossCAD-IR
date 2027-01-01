"""Phase 4 Route 2 Batch 1 tests: Clean-Room cases r2_01..r2_04, registry, SHA-256 & analytic baselines (MIT)."""

from __future__ import annotations

import json
import math
import unittest
from pathlib import Path

import crosscad_ir as cx
from crosscad_ir.cli import main as cli_main

REPO_ROOT = Path(__file__).resolve().parents[1]
R2_DIR = REPO_ROOT / "trials/route2_complex_cases"


def _assert_utf8_lf(testcase: unittest.TestCase, path: Path) -> None:
    raw = path.read_bytes()
    testcase.assertFalse(raw.startswith(b"\xef\xbb\xbf"), f"UTF-8 BOM found in {path}")
    testcase.assertNotIn(b"\r\n", raw, f"CRLF found in {path}")
    testcase.assertTrue(raw.endswith(b"\n"), f"Missing trailing LF in {path}")


class TestRoute2Batch1(unittest.TestCase):
    def test_registry_and_hashes_clean(self) -> None:
        reg_path = R2_DIR / "registry.json"
        _assert_utf8_lf(self, reg_path)
        reg = json.loads(reg_path.read_text(encoding="utf-8"))
        self.assertEqual(reg["registry_schema"], "crosscad-route2-cases/0")
        self.assertEqual(reg["status"], "frozen_batch_1")
        self.assertEqual(reg["receipt_schema_required"], "crosscad-edit-trial/1")
        self.assertEqual(len(reg["cases"]), 4)
        self.assertIn("profile14_tri_cad_poll_summary", reg)

        ids = [c["case_id"] for c in reg["cases"]]
        self.assertEqual(
            ids,
            [
                "r2_01_twin_cavity_housing",
                "r2_02_multi_bend_bracket",
                "r2_03_floating_arm_subasm",
                "r2_04_curved_frame_probe",
            ],
        )

        for case in reg["cases"]:
            self.assertTrue(case["deidentified_verified"])
            self.assertEqual(case["license_clean_room"], "MIT")
            self.assertGreaterEqual(len(case["chained_l4_edits"]), 2)
            for key_path, key_sha in (("fixture", "fixture_sha256"), ("spec", "spec_sha256")):
                fpath = REPO_ROOT / case[key_path]
                self.assertTrue(fpath.is_file(), f"Missing {fpath}")
                _assert_utf8_lf(self, fpath)
                self.assertEqual(cx.evidence.sha256_file(fpath), case[key_sha], f"SHA mismatch {fpath}")
            if "manifest" in case:
                mpath = REPO_ROOT / case["manifest"]
                _assert_utf8_lf(self, mpath)
                self.assertEqual(cx.evidence.sha256_file(mpath), case["manifest_sha256"])

        # Keep template untouched and valid
        tpl = json.loads((R2_DIR / "registry.template.json").read_text(encoding="utf-8"))
        self.assertEqual(tpl["registry_schema"], "crosscad-route2-cases/0")
        self.assertEqual(tpl["status"], "intake_open")

    def test_all_12_ir_files_strict_profile_13_valid(self) -> None:
        reg = json.loads((R2_DIR / "registry.json").read_text(encoding="utf-8"))
        batch1_ids = {c["case_id"] for c in reg["cases"]}
        ir_files = sorted(
            p for p in (R2_DIR / "cases").rglob("*.ir.json")
            if p.relative_to(R2_DIR / "cases").parts[0] in batch1_ids
        )
        self.assertEqual(len(ir_files), 12)
        for fpath in ir_files:
            _assert_utf8_lf(self, fpath)
            doc = json.loads(fpath.read_text(encoding="utf-8"))
            self.assertEqual(doc["schema_version"], "crosscad-ir/1.3", msg=fpath)
            self.assertEqual(doc["profile_version"], "1.3.0", msg=fpath)
            self.assertEqual(doc["extrude_direction_basis"], "sketch_frame", msg=fpath)
            rep = cx.validate(doc, profile="1.3")
            self.assertTrue(rep.ok, msg=f"{fpath}: {rep.to_dict()}")
            self.assertEqual(rep.errors, [], msg=fpath)
            self.assertEqual(rep.gaps, [], msg=fpath)
            self.assertEqual(rep.warnings, [], msg=fpath)
            _, applied = cx.normalize(doc, target_profile="1.3")
            self.assertEqual(applied, [], msg=f"{fpath}: {applied}")

    def test_r2_01_twin_cavity_housing_analytic(self) -> None:
        spec = json.loads((R2_DIR / "cases/r2_01_twin_cavity_housing/spec.json").read_text(encoding="utf-8"))
        W, H, T = 0.100, 0.120, 0.040
        R_boss, h_boss = 0.020, 0.012
        R_cav, c_cc = 0.022, 0.018
        d_idler = 0.014
        r_bolt, h_bolt = 0.0035, 0.018
        r_cbore, h_cbore = 0.006, 0.004
        R_port = 0.006
        R_f, d_ch = 0.006, 0.002

        a_seg = R_cav * R_cav * math.acos(c_cc / R_cav) - c_cc * math.sqrt(R_cav * R_cav - c_cc * c_cc)
        a_cav = 2.0 * math.pi * R_cav * R_cav - 2.0 * a_seg
        v_fillet = (4.0 - math.pi) * R_f * R_f * T
        p_str = 2.0 * (W - 2.0 * R_f) + 2.0 * (H - 2.0 * R_f)
        v_ch = p_str * (0.5 * d_ch * d_ch) + math.pi * d_ch * d_ch * (R_f - d_ch / 3.0)
        v_boss = math.pi * R_boss * R_boss * h_boss
        v_bolt_1 = math.pi * r_bolt * r_bolt * h_bolt + math.pi * (r_cbore * r_cbore - r_bolt * r_bolt) * h_cbore

        n_q = 4000
        dy = (2.0 * R_port) / n_q
        v_port = sum(
            (W - 2.0 * math.sqrt(R_cav * R_cav - (abs(-R_port + (i + 0.5) * dy) - c_cc) ** 2))
            * 2.0
            * math.sqrt(max(0.0, R_port * R_port - (-R_port + (i + 0.5) * dy) ** 2))
            * dy
            for i in range(n_q)
        )

        for idx, (d_cav, d_drive, sp) in enumerate(((0.024, 0.016, 0.034), (0.028, 0.016, 0.034), (0.028, 0.020, 0.034), (0.028, 0.020, 0.030))):
            st = spec["edit_sequence"][idx]["expected_metrics"]
            fz = T - d_cav
            v_exp = (
                W * H * T - v_fillet - v_ch + v_boss
                - a_cav * d_cav
                - math.pi * (d_drive / 2.0) ** 2 * (h_boss + fz)
                - math.pi * (d_idler / 2.0) ** 2 * fz
                - 6.0 * v_bolt_1
                - v_port
            )
            xs = [-0.034, -0.034 + sp, -0.034 + 2.0 * sp]
            cg_x_exp = (-2.0 * v_bolt_1 * sum(xs)) / v_exp
            self.assertAlmostEqual(st["volume_m3"], v_exp, delta=1e-12)
            self.assertAlmostEqual(st["cavity_floor_z_m"], fz, delta=1e-12)
            self.assertAlmostEqual(st["counterbore_bottom_z_m"], 0.036, delta=1e-12)
            self.assertAlmostEqual(st["cg_x_m"], cg_x_exp, delta=1e-12)
        self.assertNotAlmostEqual(spec["edit_sequence"][3]["expected_metrics"]["cg_x_m"], 0.0, delta=1e-7)

    def test_r2_02_multi_bend_bracket_analytic(self) -> None:
        spec = json.loads((R2_DIR / "cases/r2_02_multi_bend_bracket/spec.json").read_text(encoding="utf-8"))
        self.assertEqual(spec["expected_gaps"]["catia"], "GAP_NO_SHEET_METAL_GEOMETRY")
        L, W, R = 0.120, 0.060, 0.002
        a_cut = (0.024 * 0.010 + math.pi * 0.005 ** 2) + 5.0 * (math.pi * 0.004 ** 2) + (0.016 * 0.008)
        for idx, (t, hp, hn, hr) in enumerate(((0.002, 0.030, 0.025, 0.018), (0.002, 0.040, 0.025, 0.018), (0.003, 0.040, 0.025, 0.018), (0.003, 0.040, 0.025, 0.026))):
            st = spec["edit_sequence"][idx]["expected_metrics"]
            v_gross = (
                (L - 2.0 * R) * W * t
                + 3.0 * 0.25 * math.pi * ((R + t) ** 2 - R ** 2) * W
                + (hn - (R + t)) * W * t
                + (hp - (R + t) - R) * W * t
                + (hr - (R + t)) * W * t
            )
            self.assertAlmostEqual(st["volume_m3"], v_gross - a_cut * t, delta=1e-12)
            self.assertAlmostEqual(st["bbox_dx_m"], L + t + hr, delta=1e-12)
            self.assertAlmostEqual(st["bbox_dz_m"], hp + t, delta=1e-12)

    def test_r2_03_floating_arm_subasm_package_and_analytic(self) -> None:
        cdir = R2_DIR / "cases/r2_03_floating_arm_subasm"
        manifest = json.loads((cdir / "manifest.json").read_text(encoding="utf-8"))
        spec = json.loads((cdir / "spec.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["package_schema"], "crosscad-package/1")
        self.assertEqual(manifest["component_count"], 8)
        self.assertEqual(manifest["leaf_component_count"], 10)
        self.assertEqual(manifest["mate_count"], 22)
        self.assertEqual(manifest["total_mate_count"], 26)
        self.assertEqual(manifest["gaps"], [])

        for item in manifest["assemblies"] + manifest["parts"]:
            fpath = cdir / item["path"]
            self.assertEqual(cx.evidence.sha256_file(fpath), item["sha256"])

        # Ensure zero forbidden angle/width/gear mates in either assembly file
        allowed_mates = {"lock", "concentric", "coincident", "parallel", "distance"}
        for asm_entry in manifest["assemblies"]:
            adoc = json.loads((cdir / asm_entry["path"]).read_text(encoding="utf-8"))
            for node in adoc["nodes"]:
                if node["type"] == "mate":
                    self.assertIn(node["mate_type"], allowed_mates)
                    if node["mate_type"] == "concentric":
                        self.assertNotIn("alignment", node)
                    if node["mate_type"] == "distance":
                        self.assertIn("value", node)
                        self.assertNotIn("distance", node)

        # Symmetry check at steps 0, 1, 3 vs asymmetric shift at step 2
        self.assertAlmostEqual(spec["edit_sequence"][0]["expected_metrics"]["cg_m"][0], 0.0, delta=1e-12)
        self.assertAlmostEqual(spec["edit_sequence"][1]["expected_metrics"]["cg_m"][0], 0.0, delta=1e-12)
        self.assertAlmostEqual(spec["edit_sequence"][1]["expected_metrics"]["jaw_left_origin_m"][2], 0.064, delta=1e-12)
        self.assertLess(spec["edit_sequence"][2]["expected_metrics"]["cg_m"][0], -1e-4)
        self.assertAlmostEqual(spec["edit_sequence"][3]["expected_metrics"]["cg_m"][0], 0.0, delta=1e-12)
        self.assertAlmostEqual(spec["edit_sequence"][3]["expected_metrics"]["jaw_span_x_m"], 0.072, delta=1e-12)

    def test_r2_04_curved_frame_probe_structure_and_analytic(self) -> None:
        doc = json.loads((R2_DIR / "cases/r2_04_curved_frame_probe/model.ir.json").read_text(encoding="utf-8"))
        spec = json.loads((R2_DIR / "cases/r2_04_curved_frame_probe/spec.json").read_text(encoding="utf-8"))
        by_type = {}
        for n in doc["nodes"]:
            by_type.setdefault(n["type"], []).append(n)
        for req in ("surface_sweep", "surface_planar", "trim_surface", "thicken", "combine", "mirror_body"):
            self.assertIn(req, by_type)
        sk_win = next(n for n in doc["nodes"] if n["id"] == "sk_window_cut")
        self.assertEqual(sk_win["profile"][0]["kind"], "spline")
        self.assertTrue(sk_win["profile"][0]["closed"])

        # Cross-check toroidal visor area & symmetric thickened volume (2*T)
        for idx, (r_p, t) in enumerate(((0.080, 0.002), (0.080, 0.003), (0.090, 0.003))):
            st = spec["edit_sequence"][idx]["expected_metrics"]
            r_v = (0.015 ** 2 + 0.002 ** 2) / (2.0 * 0.002)
            x_c = r_p + 0.002 - r_v
            alpha = math.asin(0.015 / r_v)
            a_trim = (math.pi / 4.0) * r_v * (2.0 * alpha * x_c + 2.0 * r_v * math.sin(alpha))
            v_half = (math.pi / 4.0) * (
                2.0 * alpha * x_c * (2.0 * r_v * t)
                + 2.0 * math.sin(alpha) * (2.0 * r_v * r_v * t + (2.0 / 3.0) * (t ** 3))
            )
            self.assertAlmostEqual(st["surf_visor_trimmed_45deg_area_m2"], a_trim, delta=1e-12)
            self.assertAlmostEqual(st["solid_visor_half_pre_cut_volume_m3"], v_half, delta=1e-13)
            self.assertAlmostEqual(st["wall_thickness_m"], 2.0 * t, delta=1e-12)
            self.assertEqual(st["cg_y_m"], 0.0)

    def test_route2_batch1_catia_receipts_valid_and_analytic(self) -> None:
        rdir = R2_DIR / "receipts/catia"
        files = sorted(rdir.glob("*.trial.json"))
        self.assertEqual(len(files), 15)
        for fpath in files:
            _assert_utf8_lf(self, fpath)
        cnt, errs = cx.edit_trial.verify_dir(rdir, repo_root=REPO_ROOT)
        self.assertEqual((cnt, errs), (15, []))

        docs = {
            d["trial_id"]: d
            for d in (json.loads(p.read_text(encoding="utf-8")) for p in files)
            if d["case_id"] not in (
                "route2_complex_cases:r2_04_v14_associative_curved_frame",
                "route2_complex_cases:sw_assoc_curved_bracket_v14",
                "route2_complex_cases:creo_assoc_curved_mount_v14",
                "route2_complex_cases:freecad_assoc_curved_bracket_v14",
            )
        }
        self.assertEqual(len(docs), 10)
        for d in docs.values():
            self.assertEqual(d["trial_schema"], "crosscad-edit-trial/1")
            self.assertEqual(d["link"], {"source_cad": "hand_authored", "target_cad": "catia"})
            self.assertEqual(d["target"]["crosscad_ir_package"], "1.3.2")
            self.assertFalse(d["silent_loss_detected"])

        # r2_01: 3/3 task_satisfied with chained SHAs and analytic tolerances
        r1s = [
            docs["catia-r2-01-step1-cavity-depth"],
            docs["catia-r2-01-step2-drive-bore"],
            docs["catia-r2-01-step3-bolt-spacing"],
        ]
        s1_spec = json.loads((R2_DIR / "cases/r2_01_twin_cavity_housing/spec.json").read_text(encoding="utf-8"))
        for idx, doc in enumerate(r1s, start=1):
            exp = s1_spec["edit_sequence"][idx]["expected_metrics"]
            self.assertEqual(doc["verdict"], "task_satisfied")
            self.assertTrue(doc["native_write"]["saved_reloaded"])
            self.assertIsNotNone(doc["native_write"]["readback_after"])
            self.assertAlmostEqual(doc["metrics"]["volume_m3"], exp["volume_m3"], delta=1e-7)
            self.assertAlmostEqual(doc["metrics"]["cg_x_m"], exp["cg_x_m"], delta=1e-5)
            self.assertEqual(doc["metrics"]["bolt_hole_count"], 6)
            self.assertTrue(doc["metrics"]["side_port_through"])
            if idx >= 2:
                self.assertTrue(doc["session_cleared"])
                self.assertEqual(doc["previous_trial_id"], r1s[idx - 2]["trial_id"])
                self.assertEqual(
                    doc["source_baseline"]["initial_target_file_sha256"],
                    r1s[idx - 2]["native_write"]["post_edit_target_file_sha256"],
                )

        # r2_02: honest sheet-metal GAP
        g2 = docs["catia-r2-02-step1-gap-sheet-metal"]
        self.assertEqual(g2["verdict"], "explicitly_unsupported")
        self.assertFalse(g2["native_write"]["write_called"])
        self.assertEqual(g2["dependency_audit"]["issue_class"], "B_adapter_codec")
        self.assertEqual(g2["metrics"]["gap_code"], "GAP_NO_SHEET_METAL_GEOMETRY")

        # r2_03: 4/4 task_satisfied (26 unique / 30 expanded constraints + 6-DOF probe)
        r3s = [
            docs["catia-r2-03-step1-carriage-z"],
            docs["catia-r2-03-step2-jaw-left-x"],
            docs["catia-r2-03-step3-jaw-right-x"],
        ]
        s3_spec = json.loads((R2_DIR / "cases/r2_03_floating_arm_subasm/spec.json").read_text(encoding="utf-8"))
        for idx, doc in enumerate(r3s, start=1):
            exp = s3_spec["edit_sequence"][idx]["expected_metrics"]
            self.assertEqual(doc["verdict"], "task_satisfied")
            self.assertEqual(doc["metrics"]["constraints_solved"], 26)
            self.assertEqual(doc["metrics"]["leaf_component_count"], 10)
            self.assertFalse(doc["metrics"]["interference"])
            self.assertAlmostEqual(doc["metrics"]["carriage_origin_z_m"], exp["carriage_origin_z_m"], delta=1e-5)
            self.assertAlmostEqual(doc["metrics"]["jaw_span_x_m"], exp["jaw_span_x_m"], delta=1e-5)
            self.assertAlmostEqual(doc["metrics"]["cg_m"][0], exp["cg_m"][0], delta=1e-5)
            if idx >= 2:
                self.assertTrue(doc["session_cleared"])
                self.assertEqual(doc["previous_trial_id"], r3s[idx - 2]["trial_id"])
                self.assertEqual(
                    doc["source_baseline"]["initial_target_file_sha256"],
                    r3s[idx - 2]["native_write"]["post_edit_target_file_sha256"],
                )
        dof = docs["catia-r2-03-step4-dof-probe"]
        self.assertEqual(dof["verdict"], "task_satisfied")
        self.assertEqual(dof["previous_trial_id"], r3s[-1]["trial_id"])
        self.assertEqual(dof["metrics"]["free_dofs"], ["translation_z"])
        self.assertEqual(len(dof["metrics"]["locked_dofs"]), 5)
        self.assertAlmostEqual(dof["metrics"]["reset_carriage_origin_z_m"], 0.048, delta=1e-5)

        # r2_04: step1 task_satisfied + step2 honest stop-write (B_adapter_codec + RFC-003 note)
        r4s1 = docs["catia-r2-04-step1-wall-thickness"]
        r4s2 = docs["catia-r2-04-step2-path-radius"]
        self.assertEqual(r4s1["verdict"], "task_satisfied")
        self.assertAlmostEqual(r4s1["metrics"]["wall_thickness_m"], 0.006, delta=1e-5)
        self.assertAlmostEqual(r4s1["metrics"]["surf_visor_trimmed_45deg_area_m2"], 0.001938966596963484, delta=1e-7)
        self.assertEqual(r4s1["metrics"]["body_count"], 1)
        self.assertAlmostEqual(r4s1["metrics"]["cg_y_m"], 0.0, delta=1e-6)
        self.assertEqual(r4s2["verdict"], "explicitly_unsupported")
        self.assertFalse(r4s2["native_write"]["write_called"])
        self.assertEqual(r4s2["previous_trial_id"], r4s1["trial_id"])
        self.assertEqual(
            r4s2["source_baseline"]["initial_target_file_sha256"],
            r4s1["native_write"]["post_edit_target_file_sha256"],
        )
        self.assertEqual(r4s2["dependency_audit"]["issue_class"], "B_adapter_codec")

    def test_route2_batch1_creo_receipts_valid_and_analytic(self) -> None:
        rdir = R2_DIR / "receipts/creo"
        files = sorted(rdir.glob("*.trial.json"))
        self.assertEqual(len(files), 16)
        for fpath in files:
            _assert_utf8_lf(self, fpath)
        cnt, errs = cx.edit_trial.verify_dir(rdir, repo_root=REPO_ROOT)
        self.assertEqual((cnt, errs), (16, []))

        docs = {
            d["trial_id"]: d
            for d in (json.loads(p.read_text(encoding="utf-8")) for p in files)
            if d["case_id"]
            not in {
                "route2_complex_cases:r2_04_v14_associative_curved_frame",
                "route2_complex_cases:sw_assoc_curved_bracket_v14",
                "handoff:solidworks/sw_assoc_curved_bracket_v14",
                "handoff:freecad/freecad_assoc_curved_bracket_v14",
            }
        }
        self.assertEqual(len(docs), 12)
        for d in docs.values():
            self.assertEqual(d["trial_schema"], "crosscad-edit-trial/1")
            self.assertEqual(d["link"], {"source_cad": "hand_authored", "target_cad": "creo"})
            self.assertEqual(d["target"]["crosscad_ir_package"], "1.3.2")
            self.assertFalse(d["silent_loss_detected"])

        # r2_01: 3/3 task_satisfied with chained SHAs and analytic tolerances
        r1s = [
            docs["creo-r2-01-step1-cavity-depth"],
            docs["creo-r2-01-step2-drive-bore"],
            docs["creo-r2-01-step3-bolt-spacing"],
        ]
        s1_spec = json.loads((R2_DIR / "cases/r2_01_twin_cavity_housing/spec.json").read_text(encoding="utf-8"))
        for idx, doc in enumerate(r1s, start=1):
            exp = s1_spec["edit_sequence"][idx]["expected_metrics"]
            self.assertEqual(doc["verdict"], "task_satisfied")
            self.assertTrue(doc["native_write"]["saved_reloaded"])
            self.assertIsNotNone(doc["native_write"]["readback_after"])
            self.assertAlmostEqual(doc["metrics"]["volume_m3"], exp["volume_m3"], delta=1e-7)
            if idx >= 2:
                self.assertTrue(doc["session_cleared"])
                self.assertEqual(doc["previous_trial_id"], r1s[idx - 2]["trial_id"])
                self.assertEqual(
                    doc["source_baseline"]["initial_target_file_sha256"],
                    r1s[idx - 2]["native_write"]["post_edit_target_file_sha256"],
                )
        self.assertAlmostEqual(r1s[2]["metrics"]["cg_x_m"], s1_spec["edit_sequence"][3]["expected_metrics"]["cg_x_m"], delta=1e-5)

        # r2_02: 3/3 task_satisfied native Creo multi-bend sheet metal (SW <-> Creo)
        r2s = [
            docs["creo-r2-02-step1-flange-length"],
            docs["creo-r2-02-step2-thickness"],
            docs["creo-r2-02-step3-return-flange"],
        ]
        s2_spec = json.loads((R2_DIR / "cases/r2_02_multi_bend_bracket/spec.json").read_text(encoding="utf-8"))
        for idx, doc in enumerate(r2s, start=1):
            exp = s2_spec["edit_sequence"][idx]["expected_metrics"]
            self.assertEqual(doc["verdict"], "task_satisfied")
            self.assertAlmostEqual(doc["metrics"]["volume_m3"], exp["volume_m3"], delta=1e-7)
            self.assertAlmostEqual(doc["metrics"]["bbox_dx_m"], exp["bbox_dx_m"], delta=1e-5)
            self.assertAlmostEqual(doc["metrics"]["bbox_dz_m"], exp["bbox_dz_m"], delta=1e-5)
            if idx >= 2:
                self.assertTrue(doc["session_cleared"])
                self.assertEqual(doc["previous_trial_id"], r2s[idx - 2]["trial_id"])
                self.assertEqual(
                    doc["source_baseline"]["initial_target_file_sha256"],
                    r2s[idx - 2]["native_write"]["post_edit_target_file_sha256"],
                )

        # r2_03: 4/4 task_satisfied (26 unique solved constraints + 6-DOF probe)
        r3s = [
            docs["creo-r2-03-step1-carriage-z"],
            docs["creo-r2-03-step2-jaw-left-x"],
            docs["creo-r2-03-step3-jaw-right-x"],
        ]
        s3_spec = json.loads((R2_DIR / "cases/r2_03_floating_arm_subasm/spec.json").read_text(encoding="utf-8"))
        for idx, doc in enumerate(r3s, start=1):
            exp = s3_spec["edit_sequence"][idx]["expected_metrics"]
            self.assertEqual(doc["verdict"], "task_satisfied")
            self.assertFalse(doc["metrics"]["interference"])
            self.assertAlmostEqual(doc["metrics"]["total_volume_m3"], exp["total_volume_m3"], delta=1e-7)
            self.assertAlmostEqual(doc["metrics"]["cg_m"][0], exp["cg_m"][0], delta=1e-5)
            if idx >= 2:
                self.assertTrue(doc["session_cleared"])
                self.assertEqual(doc["previous_trial_id"], r3s[idx - 2]["trial_id"])
                self.assertEqual(
                    doc["source_baseline"]["initial_target_file_sha256"],
                    r3s[idx - 2]["native_write"]["post_edit_target_file_sha256"],
                )
        dof = docs["creo-r2-03-step4-dof-probe"]
        self.assertEqual(dof["verdict"], "task_satisfied")
        self.assertEqual(dof["previous_trial_id"], r3s[-1]["trial_id"])
        self.assertEqual(dof["metrics"]["free_dofs"], ["translation_z"])
        self.assertEqual(len(dof["metrics"]["locked_dofs"]), 5)
        self.assertAlmostEqual(dof["metrics"]["reset_carriage_origin_z_m"], 0.048, delta=1e-5)

        # r2_04: step1 task_satisfied + step2 honest A_protocol_semantic stop-write
        r4s1 = docs["creo-r2-04-step1-thickness"]
        r4s2 = docs["creo-r2-04-step2-path-radius"]
        self.assertEqual(r4s1["verdict"], "task_satisfied")
        self.assertAlmostEqual(r4s1["metrics"]["wall_thickness_m"], 0.006, delta=1e-5)
        self.assertEqual(r4s1["metrics"]["body_count"], 1)
        self.assertAlmostEqual(r4s1["metrics"]["cg_y_m"], 0.0, delta=1e-6)
        self.assertEqual(r4s2["verdict"], "explicitly_unsupported")
        self.assertFalse(r4s2["native_write"]["write_called"])
        self.assertEqual(r4s2["previous_trial_id"], r4s1["trial_id"])
        self.assertEqual(
            r4s2["source_baseline"]["initial_target_file_sha256"],
            r4s1["native_write"]["post_edit_target_file_sha256"],
        )
        self.assertEqual(r4s2["dependency_audit"]["issue_class"], "A_protocol_semantic")

    def test_verify_dir_on_trials_root_and_rfc003_draft(self) -> None:
        cnt, errs = cx.edit_trial.verify_dir(REPO_ROOT / "trials", repo_root=REPO_ROOT)
        self.assertEqual((cnt, errs), (231, []))
        self.assertEqual(cli_main(["edit-trial", "verify", str(REPO_ROOT / "trials")]), 0)

        rfc_path = REPO_ROOT / "spec/rfc/RFC-003-profile-1.4.md"
        self.assertTrue(rfc_path.is_file())
        _assert_utf8_lf(self, rfc_path)
        text = rfc_path.read_text(encoding="utf-8")
        for token in (
            "crosscad-ir/1.4",
            "cosmetic_thread",
            "driving_radius",
            "curve_normal",
            "point_on_curve",
            "points",
        ):
            self.assertIn(token, text)


if __name__ == "__main__":
    unittest.main()
