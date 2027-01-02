"""Phase 3 foundation tests: P3-A matrix view & minimal adapter, P3-B Pilot #0, P3-C edit-trial/0 (MIT)."""

from __future__ import annotations

import json
import math
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

import crosscad_ir as cx
from crosscad_ir.cli import main as cli_main

REPO_ROOT = Path(__file__).resolve().parents[1]


class TestPhase3Foundation(unittest.TestCase):
    def test_matrix_version_view_and_3state_metrics(self) -> None:
        ev_dir = REPO_ROOT / "evidence"
        full_view = cx.matrix.build_version_view(ev_dir)
        self.assertEqual(full_view["view_schema"], "crosscad-matrix-view/1")
        self.assertEqual(full_view["total_matched_records"], 190)
        self.assertEqual(len(full_view["links"]), 17)
        for info in full_view["links"].values():
            self.assertEqual(info["untested_fixtures_count"], 0)

        # Filtering by a specific server version must expose untested fixtures explicitly
        creo_v13 = cx.matrix.build_version_view(ev_dir, server="0.128.9+dev")
        self.assertEqual(creo_v13["total_matched_records"], 5)
        hc = creo_v13["links"]["hand_authored -> creo"]
        self.assertEqual(hc["tested_fixtures_count"], 5)
        self.assertEqual(hc["untested_fixtures_count"], 28)
        self.assertEqual(hc["total_known_fixtures"], 33)

        md = cx.matrix.render_version_view_markdown(creo_v13)
        self.assertIn("hand_authored -> creo", md)
        self.assertIn("| 33 | 5 | 28 |", md)

        # 3-state metric classification
        open_states = cx.matrix.classify_metric_states(
            "conformance/valid/core/surface_offset_open_v13.json",
            {"volume_rel": None, "surface_area_rel": 0.0, "bbox_abs_m": 0.0, "cg_dist_m": 0.0, "principal_inertia_rel": None, "principal_axis_deg": None},
        )
        self.assertEqual(open_states["volume_rel"], "not_applicable")
        self.assertEqual(open_states["surface_area_rel"], "measured")
        self.assertEqual(open_states["principal_axis_deg"], "not_applicable")

        asm_states = cx.matrix.classify_metric_states(
            "handoff/catia/catia_block_pin_assembly/assemblies/block_pin.ir.json",
            {"volume_rel": 0.0, "surface_area_rel": None, "bbox_abs_m": 0.0, "cg_dist_m": 0.0, "principal_inertia_rel": None, "principal_axis_deg": None},
        )
        self.assertEqual(asm_states["principal_inertia_rel"], "not_applicable")
        self.assertEqual(asm_states["surface_area_rel"], "unmeasured")

        # CLI smoke check
        self.assertEqual(cli_main(["matrix", "view", "--evidence", str(ev_dir), "--server", "0.128.9+dev"]), 0)

    def test_pilot_00_ab_hole_plate_valid_and_analytic(self) -> None:
        pilot_dir = REPO_ROOT / "trials/pilot_00_ab_hole_plate"
        spec = json.loads((pilot_dir / "spec.json").read_text(encoding="utf-8"))

        for key in ("plate_a_through", "plate_b_blind_10mm"):
            entry = spec["fixtures"][key]
            fpath = REPO_ROOT / entry["path"]
            self.assertEqual(cx.evidence.sha256_file(fpath), entry["sha256_lf"])
            rep = cx.validate(json.loads(fpath.read_text(encoding="utf-8")))
            self.assertTrue(rep.ok, msg=rep.to_dict())
            self.assertEqual(rep.warnings, [])

        # Analytic check: dV = pi * r^2 * (T - h)
        r = 0.005
        step1 = next(s for s in spec["edit_sequence"] if s["step_index"] == 1)
        step2 = next(s for s in spec["edit_sequence"] if s["step_index"] == 2)
        self.assertAlmostEqual(step1["volume_delta_b_minus_a_m3"], math.pi * r * r * 0.01, places=12)
        self.assertAlmostEqual(step2["volume_delta_b_minus_a_m3"], math.pi * r * r * 0.005, places=12)
        self.assertEqual(len(spec["guard_negative_cases"]), 4)

    def test_edit_trial_schema_and_semantic_guards(self) -> None:
        ex_dir = REPO_ROOT / "trials/pilot_00_ab_hole_plate/examples"
        count, errors = cx.edit_trial.verify_dir(ex_dir, repo_root=REPO_ROOT)
        self.assertEqual(count, 2)
        self.assertEqual(errors, [])

        base = json.loads((ex_dir / "example_pass_plate_b_step1.trial.json").read_text(encoding="utf-8"))

        # 1. Silent loss forbids task_satisfied
        g_silent = deepcopy(base)
        g_silent["silent_loss_detected"] = True
        self.assertTrue(any("silent_loss_detected" in e for e in cx.edit_trial.verify_dict(g_silent, repo_root=REPO_ROOT)))

        # 2. Stale cached invariant forbids task_satisfied
        g_stale = deepcopy(base)
        g_stale["dependency_audit"]["invariants"][0]["measured_on_state"] = "stale_cached"
        self.assertTrue(any("post_reload" in e for e in cx.edit_trial.verify_dict(g_stale, repo_root=REPO_ROOT)))

        # 3. AI stateless second edit requires session_cleared=True, step_index>=2, previous_trial_id
        g_ai = deepcopy(base)
        g_ai["edit_track"] = "ai_stateless_second_edit"
        g_ai["session_cleared"] = False
        g_ai["step_index"] = 1
        g_ai["previous_trial_id"] = None
        ai_errs = "\n".join(cx.edit_trial.verify_dict(g_ai, repo_root=REPO_ROOT))
        self.assertIn("session_cleared", ai_errs)
        self.assertIn("step_index", ai_errs)
        self.assertIn("previous_trial_id", ai_errs)

        # 4. Ambiguous write without stop-write triggers error
        g_ambig = deepcopy(base)
        g_ambig["targeting"]["candidate_count"] = 2
        g_ambig["verdict"] = "geometry_only"
        self.assertTrue(any("ambiguity stop-write" in e for e in cx.edit_trial.verify_dict(g_ambig, repo_root=REPO_ROOT)))

        # 5. Guard negative claiming guard_refused_as_expected after clean unchecked write fails
        g_bad_guard = deepcopy(base)
        g_bad_guard["trial_kind"] = "guard_negative"
        g_bad_guard["verdict"] = "guard_refused_as_expected"
        self.assertTrue(any("guard_refused_as_expected" in e for e in cx.edit_trial.verify_dict(g_bad_guard, repo_root=REPO_ROOT)))

        # CLI check
        self.assertEqual(cli_main(["edit-trial", "verify", str(ex_dir)]), 0)

    def test_pilot_00_catia_receipts_valid_and_analytic(self) -> None:
        receipt_dir = REPO_ROOT / "trials/pilot_00_ab_hole_plate/receipts/catia"
        count, errors = cx.edit_trial.verify_dir(receipt_dir, repo_root=REPO_ROOT)
        self.assertEqual(count, 8)
        self.assertEqual(errors, [])

        spec = json.loads((REPO_ROOT / "trials/pilot_00_ab_hole_plate/spec.json").read_text(encoding="utf-8"))
        docs = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(receipt_dir.glob("*.json"))]
        by_id = {d["trial_id"]: d for d in docs}

        main_edits = [d for d in docs if d["trial_kind"] == "main_edit"]
        guards = [d for d in docs if d["trial_kind"] == "guard_negative"]
        self.assertEqual(len(main_edits), 4)
        self.assertEqual(len(guards), 4)

        for d in main_edits:
            self.assertEqual(d["verdict"], "task_satisfied")
            self.assertFalse(d["silent_loss_detected"])
            self.assertTrue(d["native_write"]["saved_reloaded"])
            self.assertEqual(d["link"], {"source_cad": "hand_authored", "target_cad": "catia"})

        # Step 2 stateless hash chaining check
        for plate in ("a", "b"):
            s1 = by_id[f"catia-pilot00-plate-{plate}-step1"]
            s2 = by_id[f"catia-pilot00-plate-{plate}-step2"]
            self.assertTrue(s2["session_cleared"])
            self.assertEqual(s2["previous_trial_id"], s1["trial_id"])
            self.assertEqual(
                s2["source_baseline"]["initial_target_file_sha256"],
                s1["native_write"]["post_edit_target_file_sha256"],
            )

        # Analytic delta check: B - A = 250*pi mm^3 (step 1) and 125*pi mm^3 (step 2)
        r = 0.005
        dv1 = by_id["catia-pilot00-plate-b-step1"]["metrics"]["volume_m3"] - by_id["catia-pilot00-plate-a-step1"]["metrics"]["volume_m3"]
        dv2 = by_id["catia-pilot00-plate-b-step2"]["metrics"]["volume_m3"] - by_id["catia-pilot00-plate-a-step2"]["metrics"]["volume_m3"]
        self.assertAlmostEqual(dv1, math.pi * r * r * 0.01, delta=1e-9)
        self.assertAlmostEqual(dv2, math.pi * r * r * 0.005, delta=1e-9)

        # All 4 guard_negative cases covered
        expected_guard_cases = {f"pilot_00_ab_hole_plate:{g['guard_id']}" for g in spec["guard_negative_cases"]}
        actual_guard_cases = {d["case_id"] for d in guards}
        self.assertEqual(actual_guard_cases, expected_guard_cases)
        for d in guards:
            self.assertEqual(d["verdict"], "guard_refused_as_expected")

        g1 = by_id["catia-pilot00-guard-01-ambiguous-instance"]
        g2 = by_id["catia-pilot00-guard-02-human-edit-conflict-18mm"]
        g3 = by_id["catia-pilot00-guard-03-stale-or-failed-regen"]
        g4 = by_id["catia-pilot00-guard-04-through-flattened-to-blind"]
        self.assertFalse(g1["native_write"]["write_called"])
        self.assertFalse(g2["native_write"]["write_called"])
        self.assertIn(g3["native_write"]["regen_status"], ("failed", "stale"))
        self.assertTrue(g3["native_write"]["previous_file_preserved"])
        self.assertTrue(g4["silent_loss_detected"])

    def test_pilot_00_creo_receipts_valid_and_analytic(self) -> None:
        receipt_dir = REPO_ROOT / "trials/pilot_00_ab_hole_plate/receipts/creo"
        count, errors = cx.edit_trial.verify_dir(receipt_dir, repo_root=REPO_ROOT)
        self.assertEqual(count, 8)
        self.assertEqual(errors, [])

        spec = json.loads((REPO_ROOT / "trials/pilot_00_ab_hole_plate/spec.json").read_text(encoding="utf-8"))
        docs = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(receipt_dir.glob("*.json"))]
        by_id = {d["trial_id"]: d for d in docs}

        main_edits = [d for d in docs if d["trial_kind"] == "main_edit"]
        guards = [d for d in docs if d["trial_kind"] == "guard_negative"]
        self.assertEqual(len(main_edits), 4)
        self.assertEqual(len(guards), 4)

        for d in main_edits:
            self.assertEqual(d["verdict"], "task_satisfied")
            self.assertFalse(d["silent_loss_detected"])
            self.assertTrue(d["native_write"]["saved_reloaded"])
            self.assertEqual(d["link"], {"source_cad": "hand_authored", "target_cad": "creo"})
            self.assertEqual(d["target"]["crosscad_ir_package"], "1.3.0")

        # Step 2 stateless hash chaining check
        for plate in ("a", "b"):
            s1 = by_id[f"creo-pilot00-plate-{plate}-step1"]
            s2 = by_id[f"creo-pilot00-plate-{plate}-step2"]
            self.assertTrue(s2["session_cleared"])
            self.assertEqual(s2["previous_trial_id"], s1["trial_id"])
            self.assertEqual(
                s2["source_baseline"]["initial_target_file_sha256"],
                s1["native_write"]["post_edit_target_file_sha256"],
            )

        # Analytic delta check: B - A = 250*pi mm^3 (step 1) and 125*pi mm^3 (step 2)
        r = 0.005
        dv1 = by_id["creo-pilot00-plate-b-step1"]["metrics"]["volume_m3"] - by_id["creo-pilot00-plate-a-step1"]["metrics"]["volume_m3"]
        dv2 = by_id["creo-pilot00-plate-b-step2"]["metrics"]["volume_m3"] - by_id["creo-pilot00-plate-a-step2"]["metrics"]["volume_m3"]
        self.assertAlmostEqual(dv1, math.pi * r * r * 0.01, delta=1e-9)
        self.assertAlmostEqual(dv2, math.pi * r * r * 0.005, delta=1e-9)

        # All 4 guard_negative cases covered
        expected_guard_cases = {f"pilot_00_ab_hole_plate:{g['guard_id']}" for g in spec["guard_negative_cases"]}
        actual_guard_cases = {d["case_id"] for d in guards}
        self.assertEqual(actual_guard_cases, expected_guard_cases)
        for d in guards:
            self.assertEqual(d["verdict"], "guard_refused_as_expected")

        g1 = by_id["creo-pilot00-guard-01-ambiguous-instance"]
        g2 = by_id["creo-pilot00-guard-02-human-edit-conflict-18mm"]
        g3 = by_id["creo-pilot00-guard-03-stale-or-failed-regen"]
        g4 = by_id["creo-pilot00-guard-04-through-flattened-to-blind"]
        self.assertEqual(g1["targeting"]["unresolved_reason"], "MultipleCandidates")
        self.assertFalse(g1["native_write"]["write_called"])
        self.assertEqual(g2["targeting"]["unresolved_reason"], "ConflictingIdentities")
        self.assertAlmostEqual(g2["targeting"]["readback_before"], 0.018, delta=1e-6)
        self.assertFalse(g2["native_write"]["write_called"])
        self.assertIn(g3["native_write"]["regen_status"], ("failed", "stale"))
        self.assertFalse(g3["native_write"]["saved_reloaded"])
        self.assertTrue(g3["native_write"]["previous_file_preserved"])
        self.assertTrue(g4["silent_loss_detected"])
        self.assertEqual(g4["dependency_audit"]["issue_class"], "B_adapter_codec")

    def test_pilot_00_solidworks_receipts_valid_and_analytic(self) -> None:
        receipt_dir = REPO_ROOT / "trials/pilot_00_ab_hole_plate/receipts/solidworks"
        count, errors = cx.edit_trial.verify_dir(receipt_dir, repo_root=REPO_ROOT)
        self.assertEqual(count, 8)
        self.assertEqual(errors, [])

        spec = json.loads((REPO_ROOT / "trials/pilot_00_ab_hole_plate/spec.json").read_text(encoding="utf-8"))
        docs = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(receipt_dir.glob("*.json"))]
        by_id = {d["trial_id"]: d for d in docs}

        main_edits = [d for d in docs if d["trial_kind"] == "main_edit"]
        guards = [d for d in docs if d["trial_kind"] == "guard_negative"]
        self.assertEqual(len(main_edits), 4)
        self.assertEqual(len(guards), 4)

        for d in main_edits:
            self.assertEqual(d["verdict"], "task_satisfied")
            self.assertFalse(d["silent_loss_detected"])
            self.assertTrue(d["native_write"]["saved_reloaded"])
            self.assertEqual(d["link"], {"source_cad": "hand_authored", "target_cad": "solidworks"})
            self.assertEqual(d["target"]["crosscad_ir_package"], "1.3.0")

        # Step 2 stateless hash chaining check
        for plate in ("a", "b"):
            s1 = by_id[f"sw-pilot00-plate-{plate}-step1"]
            s2 = by_id[f"sw-pilot00-plate-{plate}-step2"]
            self.assertTrue(s2["session_cleared"])
            self.assertEqual(s2["previous_trial_id"], s1["trial_id"])
            self.assertEqual(
                s2["source_baseline"]["initial_target_file_sha256"],
                s1["native_write"]["post_edit_target_file_sha256"],
            )

        # Analytic delta check: B - A = 250*pi mm^3 (step 1) and 125*pi mm^3 (step 2)
        r = 0.005
        dv1 = by_id["sw-pilot00-plate-b-step1"]["metrics"]["volume_m3"] - by_id["sw-pilot00-plate-a-step1"]["metrics"]["volume_m3"]
        dv2 = by_id["sw-pilot00-plate-b-step2"]["metrics"]["volume_m3"] - by_id["sw-pilot00-plate-a-step2"]["metrics"]["volume_m3"]
        self.assertAlmostEqual(dv1, math.pi * r * r * 0.01, delta=1e-9)
        self.assertAlmostEqual(dv2, math.pi * r * r * 0.005, delta=1e-9)

        # All 4 guard_negative cases covered
        expected_guard_cases = {f"pilot_00_ab_hole_plate:{g['guard_id']}" for g in spec["guard_negative_cases"]}
        actual_guard_cases = {d["case_id"] for d in guards}
        self.assertEqual(actual_guard_cases, expected_guard_cases)
        for d in guards:
            self.assertEqual(d["verdict"], "guard_refused_as_expected")

        g1 = by_id["sw-pilot00-guard-01-ambiguous-instance"]
        g2 = by_id["sw-pilot00-guard-02-human-edit-conflict-18mm"]
        g3 = by_id["sw-pilot00-guard-03-stale-or-failed-regen"]
        g4 = by_id["sw-pilot00-guard-04-through-flattened-to-blind"]
        self.assertEqual(g1["targeting"]["unresolved_reason"], "MultipleCandidates")
        self.assertFalse(g1["native_write"]["write_called"])
        self.assertEqual(g2["targeting"]["unresolved_reason"], "ConflictingIdentities")
        self.assertAlmostEqual(g2["targeting"]["readback_before"], 0.018, delta=1e-6)
        self.assertFalse(g2["native_write"]["write_called"])
        self.assertIn(g3["native_write"]["regen_status"], ("failed", "stale"))
        self.assertFalse(g3["native_write"]["saved_reloaded"])
        self.assertTrue(g3["native_write"]["previous_file_preserved"])
        self.assertTrue(g4["silent_loss_detected"])
        self.assertEqual(g4["dependency_audit"]["issue_class"], "B_adapter_codec")

    def test_pilot_01_mounting_plate_fixtures_and_analytic(self) -> None:
        pilot_dir = REPO_ROOT / "trials/pilot_01_mounting_plate"
        spec = json.loads((pilot_dir / "spec.json").read_text(encoding="utf-8"))
        self.assertEqual(len(spec["fixtures"]), 5)

        for key, entry in spec["fixtures"].items():
            fpath = REPO_ROOT / entry["path"]
            self.assertEqual(cx.evidence.sha256_file(fpath), entry["sha256_lf"], msg=key)
            doc = json.loads(fpath.read_text(encoding="utf-8"))
            rep = cx.validate(doc, profile="1.3")
            self.assertTrue(rep.ok, msg=f"{key}: {rep.to_dict()}")
            self.assertEqual(rep.errors, [], msg=key)
            self.assertEqual(rep.gaps, [], msg=key)
            self.assertEqual(rep.warnings, [], msg=key)
            _, applied = cx.normalize(doc, target_profile="1.3")
            self.assertEqual(applied, [], msg=f"{key}: {applied}")
            if key in ("step03_mirror", "mounting_plate_base", "mounting_plate_counterbore"):
                by_id = {n["id"]: n for n in doc["nodes"]}
                self.assertEqual(set(by_id["mir_row2"]["features"]), {"cut_hole_seed", "pat_row1"})
                if key == "mounting_plate_counterbore":
                    self.assertEqual(set(by_id["mir_cbore_row2"]["features"]), {"cut_cbore_seed", "pat_cbore_row1"})

        # Analytic cross-check for base and counterbore variants
        L, W, R, d = 0.160, 0.100, 0.003, 0.001
        a_fp = L * W - (4.0 - math.pi) * R * R
        p_straight = 2.0 * (L - 2.0 * R) + 2.0 * (W - 2.0 * R)
        v_chamfer = p_straight * (0.5 * d * d) + math.pi * d * d * (R - d / 3.0)
        for step in spec["edit_sequence"]:
            T = step["plate_thickness_m"] if step["step_index"] == 0 else step["base"]["plate_thickness_m"]
            for variant, has_cb in (("base", False), ("counterbore", True)):
                st = step[variant]
                n_row = len(st["hole_x_positions_m"])
                N = 2 * n_row
                r_h = st["hole_diameter_m"] / 2.0
                v_hole_one = math.pi * r_h * r_h * T
                v_cb_one = (math.pi * (0.006 ** 2 - r_h * r_h) * 0.003) if has_cb else 0.0
                v_exp = a_fp * T - v_chamfer - N * (v_hole_one + v_cb_one)
                cg_x_exp = (-2.0 * (v_hole_one + v_cb_one) * sum(st["hole_x_positions_m"])) / v_exp
                self.assertAlmostEqual(st["volume_m3"], v_exp, delta=1e-12)
                self.assertAlmostEqual(st["cg_x_m"], cg_x_exp, delta=1e-12)
                if has_cb:
                    self.assertAlmostEqual(st["counterbore_bottom_z_m"], T - 0.003, delta=1e-9)

        self.assertEqual(len(spec["guard_negative_cases"]), 2)

    def test_pilot_02_bent_pipe_fixtures_and_analytic(self) -> None:
        pilot_dir = REPO_ROOT / "trials/pilot_02_bent_pipe"
        spec = json.loads((pilot_dir / "spec.json").read_text(encoding="utf-8"))
        self.assertEqual(len(spec["fixtures"]), 3)

        for key, entry in spec["fixtures"].items():
            fpath = REPO_ROOT / entry["path"]
            self.assertEqual(cx.evidence.sha256_file(fpath), entry["sha256_lf"], msg=key)
            doc = json.loads(fpath.read_text(encoding="utf-8"))
            rep = cx.validate(doc, profile="1.3")
            self.assertTrue(rep.ok, msg=f"{key}: {rep.to_dict()}")
            self.assertEqual(rep.errors, [], msg=key)
            self.assertEqual(rep.gaps, [], msg=key)
            self.assertEqual(rep.warnings, [], msg=key)
            _, applied = cx.normalize(doc, target_profile="1.3")
            self.assertEqual(applied, [], msg=f"{key}: {applied}")

        pi2 = math.pi * math.pi
        self.assertAlmostEqual(spec["stage_baselines"]["stage1_sweep"]["surface_area_m2"], 600.0 * pi2 * 1e-6, delta=1e-12)
        self.assertAlmostEqual(spec["stage_baselines"]["stage2_trim"]["surface_area_m2"], 400.0 * pi2 * 1e-6, delta=1e-12)
        self.assertAlmostEqual(spec["stage_baselines"]["stage3_thicken"]["volume_m3"], 880.0 * pi2 * 1e-9, delta=1e-13)
        self.assertAlmostEqual(spec["stage_baselines"]["stage3_thicken"]["wrong_inward_volume_m3"], 720.0 * pi2 * 1e-9, delta=1e-13)
        self.assertAlmostEqual(spec["edit_sequence"][0]["volume_m3"], 880.0 * pi2 * 1e-9, delta=1e-13)
        self.assertAlmostEqual(spec["edit_sequence"][1]["volume_m3"], 1100.0 * pi2 * 1e-9, delta=1e-13)
        self.assertAlmostEqual(spec["edit_sequence"][2]["volume_m3"], 1300.0 * pi2 * 1e-9, delta=1e-13)

    def test_pilot_03_adjustable_asm_package_and_analytic(self) -> None:
        pilot_dir = REPO_ROOT / "trials/pilot_03_adjustable_asm"
        manifest = json.loads((pilot_dir / "manifest.json").read_text(encoding="utf-8"))
        spec = json.loads((pilot_dir / "spec.json").read_text(encoding="utf-8"))

        self.assertEqual(manifest["package_schema"], "crosscad-package/1")
        self.assertEqual(manifest["kind"], "assembly")
        self.assertEqual(manifest["component_count"], 2)
        self.assertEqual(manifest["mate_count"], 4)
        self.assertEqual(manifest["gaps"], [])
        self.assertEqual(cx.evidence.sha256_file(pilot_dir / "manifest.json"), spec["package_files"]["manifest"]["sha256_lf"])

        ir_paths = [manifest["entry"]] + [p["path"] for p in manifest["parts"]]
        for rel in ir_paths:
            fpath = pilot_dir / rel
            doc = json.loads(fpath.read_text(encoding="utf-8"))
            rep = cx.validate(doc, profile="1.3")
            self.assertTrue(rep.ok, msg=f"{rel}: {rep.to_dict()}")
            self.assertEqual(rep.errors, [], msg=rel)
            self.assertEqual(rep.gaps, [], msg=rel)
            self.assertEqual(rep.warnings, [], msg=rel)
            _, applied = cx.normalize(doc, target_profile="1.3")
            self.assertEqual(applied, [], msg=f"{rel}: {applied}")

        # Verify manifest & spec SHA-256s match files
        self.assertEqual(cx.evidence.sha256_file(pilot_dir / manifest["entry"]), manifest["entry_sha256"])
        self.assertEqual(cx.evidence.sha256_file(pilot_dir / manifest["entry"]), spec["package_files"]["entry"]["sha256_lf"])
        for entry in manifest["parts"]:
            self.assertEqual(cx.evidence.sha256_file(pilot_dir / entry["path"]), entry["sha256"])
        for entry in spec["package_files"]["parts"]:
            self.assertEqual(cx.evidence.sha256_file(REPO_ROOT / entry["path"]), entry["sha256_lf"])

        # Check 2 components + 4 mates and origin_anchor_verified=True on datum planes
        asm_doc = json.loads((pilot_dir / manifest["entry"]).read_text(encoding="utf-8"))
        comps = [n for n in asm_doc["nodes"] if n["type"] == "component"]
        mates = [n for n in asm_doc["nodes"] if n["type"] == "mate"]
        self.assertEqual(len(comps), 2)
        self.assertEqual(len(mates), 4)
        for m in mates:
            for side in m["sides"]:
                if side.get("kind") == "datum_plane":
                    self.assertTrue(side["anchor"]["origin_anchor_verified"])

        # Analytic combined volume, surface area, and CGs at d = 10, 25, 5 mm
        v1, a1, cg1x = 1.6e-5, 4.8e-3, -0.02
        v2, a2, cg2x_loc = 6.0e-6, 2.2e-3, 0.015
        for idx, dist in ((0, 0.010), (1, 0.025), (2, 0.005)):
            st = spec["edit_sequence"][idx]
            self.assertAlmostEqual(st["total_volume_m3"], v1 + v2, delta=1e-12)
            self.assertAlmostEqual(st["total_surface_area_m2"], a1 + a2, delta=1e-12)
            cgx_exp = (v1 * cg1x + v2 * (dist + cg2x_loc)) / (v1 + v2)
            self.assertAlmostEqual(st["cg_m"][0], cgx_exp, delta=1e-12)
            self.assertEqual(st["slider_origin_m"], [dist, 0.0, 0.0])

    def test_pilots_01_02_03_catia_receipts_valid_and_analytic(self) -> None:
        # Pilot 01: 10 receipts (4 base + 4 counterbore + 2 guard negatives)
        p1_dir = REPO_ROOT / "trials/pilot_01_mounting_plate"
        p1_rdir = p1_dir / "receipts/catia"
        c1, e1 = cx.edit_trial.verify_dir(p1_rdir, repo_root=REPO_ROOT)
        self.assertEqual((c1, e1), (10, []))
        p1_spec = json.loads((p1_dir / "spec.json").read_text(encoding="utf-8"))
        p1_docs = {d["trial_id"]: d for d in (json.loads(p.read_text(encoding="utf-8")) for p in sorted(p1_rdir.glob("*.json")))}
        for var, pfx in (("base", "base"), ("counterbore", "cbore")):
            for step in range(1, 5):
                d = p1_docs[f"catia-pilot01-{pfx}-step{step}"]
                exp = p1_spec["edit_sequence"][step][var]
                self.assertEqual(d["verdict"], "task_satisfied")
                self.assertFalse(d["silent_loss_detected"])
                self.assertTrue(d["native_write"]["saved_reloaded"])
                self.assertAlmostEqual(d["metrics"]["volume_m3"], exp["volume_m3"], delta=1e-8)
                self.assertAlmostEqual(d["metrics"]["surface_area_m2"], exp["surface_area_m2"], delta=1e-6)
                self.assertAlmostEqual(d["metrics"]["cg_x_m"], exp["cg_x_m"], delta=1e-5)
                if var == "counterbore":
                    self.assertAlmostEqual(d["metrics"]["counterbore_bottom_z_m"], exp["counterbore_bottom_z_m"], delta=1e-5)
                if step >= 2:
                    prev = p1_docs[f"catia-pilot01-{pfx}-step{step - 1}"]
                    self.assertTrue(d["session_cleared"])
                    self.assertEqual(d["previous_trial_id"], prev["trial_id"])
                    self.assertEqual(d["source_baseline"]["initial_target_file_sha256"], prev["native_write"]["post_edit_target_file_sha256"])
        g1 = p1_docs["catia-pilot01-guard-01-ambiguous-mirror-plane"]
        g2 = p1_docs["catia-pilot01-guard-02-counterbore-decoupled"]
        self.assertEqual(g1["verdict"], "guard_refused_as_expected")
        self.assertFalse(g1["native_write"]["write_called"])
        self.assertEqual(g2["verdict"], "guard_refused_as_expected")
        self.assertTrue(g2["silent_loss_detected"])

        # Pilot 02: 2 receipts (R 60->75 mm, r 10->12 mm)
        p2_dir = REPO_ROOT / "trials/pilot_02_bent_pipe"
        p2_rdir = p2_dir / "receipts/catia"
        c2, e2 = cx.edit_trial.verify_dir(p2_rdir, repo_root=REPO_ROOT)
        self.assertEqual((c2, e2), (2, []))
        p2_spec = json.loads((p2_dir / "spec.json").read_text(encoding="utf-8"))
        p2_docs = {d["trial_id"]: d for d in (json.loads(p.read_text(encoding="utf-8")) for p in sorted(p2_rdir.glob("*.json")))}
        for step in (1, 2):
            d = p2_docs[f"catia-pilot02-step{step}"]
            exp = p2_spec["edit_sequence"][step]
            self.assertEqual(d["verdict"], "task_satisfied")
            self.assertFalse(d["silent_loss_detected"])
            self.assertAlmostEqual(d["metrics"]["volume_m3"], exp["volume_m3"], delta=1e-8)
            self.assertAlmostEqual(d["metrics"]["surface_area_m2"], exp["surface_area_m2"], delta=1e-6)
        self.assertTrue(p2_docs["catia-pilot02-step2"]["session_cleared"])
        self.assertEqual(
            p2_docs["catia-pilot02-step2"]["source_baseline"]["initial_target_file_sha256"],
            p2_docs["catia-pilot02-step1"]["native_write"]["post_edit_target_file_sha256"],
        )

        # Pilot 03: 3 receipts (distance 10->25->5 mm + 6-DOF probe)
        p3_dir = REPO_ROOT / "trials/pilot_03_adjustable_asm"
        p3_rdir = p3_dir / "receipts/catia"
        c3, e3 = cx.edit_trial.verify_dir(p3_rdir, repo_root=REPO_ROOT)
        self.assertEqual((c3, e3), (3, []))
        p3_spec = json.loads((p3_dir / "spec.json").read_text(encoding="utf-8"))
        p3_docs = {d["trial_id"]: d for d in (json.loads(p.read_text(encoding="utf-8")) for p in sorted(p3_rdir.glob("*.json")))}
        for step in (1, 2):
            d = p3_docs[f"catia-pilot03-step{step}"]
            exp = p3_spec["edit_sequence"][step]
            self.assertEqual(d["verdict"], "task_satisfied")
            self.assertAlmostEqual(d["metrics"]["slider_origin_m"][0], exp["slider_origin_m"][0], delta=1e-6)
            self.assertAlmostEqual(d["metrics"]["cg_m"][0], exp["cg_m"][0], delta=1e-6)
            self.assertFalse(d["metrics"]["interference"])
        self.assertTrue(p3_docs["catia-pilot03-step2"]["session_cleared"])
        self.assertEqual(
            p3_docs["catia-pilot03-step2"]["source_baseline"]["initial_target_file_sha256"],
            p3_docs["catia-pilot03-step1"]["native_write"]["post_edit_target_file_sha256"],
        )
        dof = p3_docs["catia-pilot03-step3-dof-probe"]
        self.assertEqual(dof["verdict"], "task_satisfied")
        self.assertEqual(dof["metrics"]["free_dofs"], ["translation_x"])
        self.assertEqual(len(dof["metrics"]["locked_dofs"]), 5)
        self.assertAlmostEqual(dof["metrics"]["reset_state"]["slider_origin_m"][0], 0.005, delta=1e-6)

    def test_pilots_01_02_03_creo_receipts_valid_and_analytic(self) -> None:
        # Pilot 01: 10 receipts (4 base + 4 counterbore + 2 guard negatives)
        p1_dir = REPO_ROOT / "trials/pilot_01_mounting_plate"
        p1_rdir = p1_dir / "receipts/creo"
        c1, e1 = cx.edit_trial.verify_dir(p1_rdir, repo_root=REPO_ROOT)
        self.assertEqual((c1, e1), (10, []))
        p1_spec = json.loads((p1_dir / "spec.json").read_text(encoding="utf-8"))
        p1_docs = {d["trial_id"]: d for d in (json.loads(p.read_text(encoding="utf-8")) for p in sorted(p1_rdir.glob("*.json")))}
        for var, pfx in (("base", "base"), ("counterbore", "cbore")):
            for step in range(1, 5):
                d = p1_docs[f"creo-pilot01-{pfx}-step{step}"]
                exp = p1_spec["edit_sequence"][step][var]
                self.assertEqual(d["verdict"], "task_satisfied")
                self.assertFalse(d["silent_loss_detected"])
                self.assertTrue(d["native_write"]["saved_reloaded"])
                self.assertEqual(d["link"], {"source_cad": "hand_authored", "target_cad": "creo"})
                self.assertEqual(d["target"]["crosscad_ir_package"], "1.3.0")
                self.assertAlmostEqual(d["metrics"]["volume_m3"], exp["volume_m3"], delta=1e-8)
                self.assertAlmostEqual(d["metrics"]["surface_area_m2"], exp["surface_area_m2"], delta=1e-6)
                self.assertAlmostEqual(d["metrics"]["cg_x_m"], exp["cg_x_m"], delta=1e-5)
                self.assertEqual(d["metrics"]["hole_count"], exp["hole_count"])
                if var == "counterbore":
                    self.assertAlmostEqual(d["metrics"]["counterbore_bottom_z_m"], exp["counterbore_bottom_z_m"], delta=1e-5)
                if step >= 2:
                    prev = p1_docs[f"creo-pilot01-{pfx}-step{step - 1}"]
                    self.assertTrue(d["session_cleared"])
                    self.assertEqual(d["previous_trial_id"], prev["trial_id"])
                    self.assertEqual(d["source_baseline"]["initial_target_file_sha256"], prev["native_write"]["post_edit_target_file_sha256"])
        g1 = p1_docs["creo-pilot01-guard-01-ambiguous-mirror-plane"]
        g2 = p1_docs["creo-pilot01-guard-02-counterbore-decoupled"]
        self.assertEqual(g1["verdict"], "guard_refused_as_expected")
        self.assertFalse(g1["native_write"]["write_called"])
        self.assertEqual(g2["verdict"], "guard_refused_as_expected")
        self.assertTrue(g2["silent_loss_detected"])

        # Pilot 02: 2 receipts (R 60->75 mm, r 10->12 mm)
        p2_dir = REPO_ROOT / "trials/pilot_02_bent_pipe"
        p2_rdir = p2_dir / "receipts/creo"
        c2, e2 = cx.edit_trial.verify_dir(p2_rdir, repo_root=REPO_ROOT)
        self.assertEqual((c2, e2), (2, []))
        p2_spec = json.loads((p2_dir / "spec.json").read_text(encoding="utf-8"))
        p2_docs = {d["trial_id"]: d for d in (json.loads(p.read_text(encoding="utf-8")) for p in sorted(p2_rdir.glob("*.json")))}
        for step in (1, 2):
            d = p2_docs[f"creo-pilot02-step{step}"]
            exp = p2_spec["edit_sequence"][step]
            self.assertEqual(d["verdict"], "task_satisfied")
            self.assertFalse(d["silent_loss_detected"])
            self.assertTrue(d["native_write"]["saved_reloaded"])
            self.assertEqual(d["link"], {"source_cad": "hand_authored", "target_cad": "creo"})
            self.assertEqual(d["target"]["crosscad_ir_package"], "1.3.0")
            self.assertAlmostEqual(d["metrics"]["volume_m3"], exp["volume_m3"], delta=1e-8)
            self.assertAlmostEqual(d["metrics"]["surface_area_m2"], exp["surface_area_m2"], delta=1e-6)
            subs = d["dependency_audit"]["feature_substitutions"]
            self.assertTrue(any(s.get("source_node_id") == "surf_pipe" for s in subs))
        self.assertTrue(p2_docs["creo-pilot02-step2"]["session_cleared"])
        self.assertEqual(p2_docs["creo-pilot02-step2"]["previous_trial_id"], "creo-pilot02-step1")
        self.assertEqual(
            p2_docs["creo-pilot02-step2"]["source_baseline"]["initial_target_file_sha256"],
            p2_docs["creo-pilot02-step1"]["native_write"]["post_edit_target_file_sha256"],
        )

        # Pilot 03: 3 receipts (distance 10->25->5 mm + 6-DOF probe)
        p3_dir = REPO_ROOT / "trials/pilot_03_adjustable_asm"
        p3_rdir = p3_dir / "receipts/creo"
        c3, e3 = cx.edit_trial.verify_dir(p3_rdir, repo_root=REPO_ROOT)
        self.assertEqual((c3, e3), (3, []))
        p3_spec = json.loads((p3_dir / "spec.json").read_text(encoding="utf-8"))
        p3_docs = {d["trial_id"]: d for d in (json.loads(p.read_text(encoding="utf-8")) for p in sorted(p3_rdir.glob("*.json")))}
        for step in (1, 2):
            d = p3_docs[f"creo-pilot03-step{step}"]
            exp = p3_spec["edit_sequence"][step]
            self.assertEqual(d["verdict"], "task_satisfied")
            self.assertEqual(d["link"], {"source_cad": "hand_authored", "target_cad": "creo"})
            self.assertEqual(d["target"]["crosscad_ir_package"], "1.3.0")
            self.assertAlmostEqual(d["metrics"]["slider_origin_m"][0], exp["slider_origin_m"][0], delta=1e-6)
            self.assertAlmostEqual(d["metrics"]["cg_m"][0], exp["cg_m"][0], delta=1e-6)
            self.assertFalse(d["metrics"]["interference"])
        self.assertTrue(p3_docs["creo-pilot03-step2"]["session_cleared"])
        self.assertEqual(
            p3_docs["creo-pilot03-step2"]["source_baseline"]["initial_target_file_sha256"],
            p3_docs["creo-pilot03-step1"]["native_write"]["post_edit_target_file_sha256"],
        )
        dof = p3_docs["creo-pilot03-step3"]
        self.assertEqual(dof["verdict"], "task_satisfied")
        self.assertEqual(dof["metrics"]["free_dofs"], ["translation_x"])
        self.assertEqual(len(dof["metrics"]["locked_dofs"]), 5)
        self.assertAlmostEqual(dof["metrics"]["reset_state"]["slider_origin_m"][0], 0.005, delta=1e-6)

    def test_pilots_01_02_03_solidworks_receipts_valid_and_analytic(self) -> None:
        # Pilot 01: 10 receipts (4 base + 4 counterbore + 2 guard negatives)
        p1_dir = REPO_ROOT / "trials/pilot_01_mounting_plate"
        p1_rdir = p1_dir / "receipts/solidworks"
        c1, e1 = cx.edit_trial.verify_dir(p1_rdir, repo_root=REPO_ROOT)
        self.assertEqual((c1, e1), (10, []))
        p1_spec = json.loads((p1_dir / "spec.json").read_text(encoding="utf-8"))
        p1_docs = {d["trial_id"]: d for d in (json.loads(p.read_text(encoding="utf-8")) for p in sorted(p1_rdir.glob("*.json")))}
        for var, pfx in (("base", "base"), ("counterbore", "cbore")):
            for step in range(1, 5):
                d = p1_docs[f"sw-pilot01-{pfx}-step{step}"]
                exp = p1_spec["edit_sequence"][step][var]
                self.assertEqual(d["verdict"], "task_satisfied")
                self.assertFalse(d["silent_loss_detected"])
                self.assertTrue(d["native_write"]["saved_reloaded"])
                self.assertEqual(d["link"], {"source_cad": "hand_authored", "target_cad": "solidworks"})
                self.assertEqual(d["target"]["crosscad_ir_package"], "1.3.0")
                self.assertAlmostEqual(d["metrics"]["volume_m3"], exp["volume_m3"], delta=1e-8)
                self.assertAlmostEqual(d["metrics"]["surface_area_m2"], exp["surface_area_m2"], delta=1e-6)
                self.assertAlmostEqual(d["metrics"]["cg_x_m"], exp["cg_x_m"], delta=1e-5)
                self.assertEqual(d["metrics"]["hole_count"], exp["hole_count"])
                if var == "counterbore":
                    self.assertAlmostEqual(d["metrics"]["counterbore_bottom_z_m"], exp["counterbore_bottom_z_m"], delta=1e-5)
                if step >= 2:
                    prev = p1_docs[f"sw-pilot01-{pfx}-step{step - 1}"]
                    self.assertTrue(d["session_cleared"])
                    self.assertEqual(d["previous_trial_id"], prev["trial_id"])
                    self.assertEqual(d["source_baseline"]["initial_target_file_sha256"], prev["native_write"]["post_edit_target_file_sha256"])
        g1 = p1_docs["sw-pilot01-guard-01-ambiguous-mirror-plane"]
        g2 = p1_docs["sw-pilot01-guard-02-counterbore-decoupled"]
        self.assertEqual(g1["verdict"], "guard_refused_as_expected")
        self.assertFalse(g1["native_write"]["write_called"])
        self.assertEqual(g2["verdict"], "guard_refused_as_expected")
        self.assertTrue(g2["silent_loss_detected"])
        self.assertAlmostEqual(g2["metrics"]["counterbore_bottom_z_m"], 0.007, delta=1e-5)

        # Pilot 02: 2 receipts (R 60->75 mm, D 20->24 mm)
        p2_dir = REPO_ROOT / "trials/pilot_02_bent_pipe"
        p2_rdir = p2_dir / "receipts/solidworks"
        c2, e2 = cx.edit_trial.verify_dir(p2_rdir, repo_root=REPO_ROOT)
        self.assertEqual((c2, e2), (2, []))
        p2_spec = json.loads((p2_dir / "spec.json").read_text(encoding="utf-8"))
        p2_docs = {d["trial_id"]: d for d in (json.loads(p.read_text(encoding="utf-8")) for p in sorted(p2_rdir.glob("*.json")))}
        for step in (1, 2):
            d = p2_docs[f"sw-pilot02-step{step}"]
            exp = p2_spec["edit_sequence"][step]
            self.assertEqual(d["verdict"], "task_satisfied")
            self.assertFalse(d["silent_loss_detected"])
            self.assertTrue(d["native_write"]["saved_reloaded"])
            self.assertEqual(d["link"], {"source_cad": "hand_authored", "target_cad": "solidworks"})
            self.assertEqual(d["target"]["crosscad_ir_package"], "1.3.0")
            self.assertAlmostEqual(d["metrics"]["volume_m3"], exp["volume_m3"], delta=1e-8)
            self.assertAlmostEqual(d["metrics"]["surface_area_m2"], exp["surface_area_m2"], delta=1e-6)
        self.assertTrue(p2_docs["sw-pilot02-step2"]["session_cleared"])
        self.assertEqual(p2_docs["sw-pilot02-step2"]["previous_trial_id"], "sw-pilot02-step1")
        self.assertEqual(
            p2_docs["sw-pilot02-step2"]["source_baseline"]["initial_target_file_sha256"],
            p2_docs["sw-pilot02-step1"]["native_write"]["post_edit_target_file_sha256"],
        )

        # Pilot 03: 3 receipts (distance 10->25->5 mm + 6-DOF probe)
        p3_dir = REPO_ROOT / "trials/pilot_03_adjustable_asm"
        p3_rdir = p3_dir / "receipts/solidworks"
        c3, e3 = cx.edit_trial.verify_dir(p3_rdir, repo_root=REPO_ROOT)
        self.assertEqual((c3, e3), (3, []))
        p3_spec = json.loads((p3_dir / "spec.json").read_text(encoding="utf-8"))
        p3_docs = {d["trial_id"]: d for d in (json.loads(p.read_text(encoding="utf-8")) for p in sorted(p3_rdir.glob("*.json")))}
        for step in (1, 2):
            d = p3_docs[f"sw-pilot03-step{step}"]
            exp = p3_spec["edit_sequence"][step]
            self.assertEqual(d["verdict"], "task_satisfied")
            self.assertEqual(d["link"], {"source_cad": "hand_authored", "target_cad": "solidworks"})
            self.assertEqual(d["target"]["crosscad_ir_package"], "1.3.0")
            self.assertAlmostEqual(d["metrics"]["slider_origin_m"][0], exp["slider_origin_m"][0], delta=1e-6)
            self.assertAlmostEqual(d["metrics"]["cg_m"][0], exp["cg_m"][0], delta=1e-6)
            self.assertFalse(d["metrics"]["interference"])
        self.assertTrue(p3_docs["sw-pilot03-step2"]["session_cleared"])
        self.assertEqual(
            p3_docs["sw-pilot03-step2"]["source_baseline"]["initial_target_file_sha256"],
            p3_docs["sw-pilot03-step1"]["native_write"]["post_edit_target_file_sha256"],
        )
        dof = p3_docs["sw-pilot03-step3-dof-probe"]
        self.assertEqual(dof["verdict"], "task_satisfied")
        self.assertEqual(dof["metrics"]["free_dofs"], ["translation_x"])
        self.assertEqual(len(dof["metrics"]["locked_dofs"]), 5)
        self.assertAlmostEqual(dof["metrics"]["reset_state"]["slider_origin_m"][0], 0.005, delta=1e-6)

    def test_mvp_10_solidworks_receipts_valid_and_analytic(self) -> None:
        rdir = REPO_ROOT / "trials/mvp_10_tasks/receipts/solidworks"
        cnt, errs = cx.edit_trial.verify_dir(rdir, repo_root=REPO_ROOT)
        self.assertEqual((cnt, errs), (18, []))

        reg = json.loads((REPO_ROOT / "trials/mvp_10_tasks/registry.json").read_text(encoding="utf-8"))
        sw_tasks = {t["task_id"]: t for t in reg["tasks"] if "solidworks" in t["applicable_targets"]}
        self.assertEqual(len(sw_tasks), 9)

        docs = {
            d["trial_id"]: d
            for d in (json.loads(p.read_text(encoding="utf-8")) for p in sorted(rdir.glob("*.json")))
        }
        self.assertEqual(len(docs), 18)

        for tid, task in sw_tasks.items():
            kebab = tid.replace("_", "-")
            s1 = docs[f"sw-{kebab}-step1"]
            s2 = docs[f"sw-{kebab}-step2"]
            self.assertEqual(s1["case_id"], f"mvp_10_tasks:{tid}")
            self.assertEqual(s2["case_id"], f"mvp_10_tasks:{tid}")
            self.assertEqual(s1["link"], {"source_cad": task["source_cad"], "target_cad": "solidworks"})
            self.assertEqual(s2["link"], {"source_cad": task["source_cad"], "target_cad": "solidworks"})
            self.assertEqual(s1["target"]["crosscad_ir_package"], "1.3.0")
            self.assertEqual(s2["target"]["crosscad_ir_package"], "1.3.0")
            self.assertEqual(s1["verdict"], "task_satisfied")
            self.assertEqual(s2["verdict"], "task_satisfied")
            self.assertFalse(s1["silent_loss_detected"])
            self.assertFalse(s2["silent_loss_detected"])
            self.assertTrue(s1["native_write"]["saved_reloaded"])
            self.assertTrue(s2["native_write"]["saved_reloaded"])
            self.assertTrue(s2["session_cleared"])
            self.assertEqual(s2["previous_trial_id"], s1["trial_id"])
            self.assertEqual(
                s2["source_baseline"]["initial_target_file_sha256"],
                s1["native_write"]["post_edit_target_file_sha256"],
            )
            if tid == "mvp_09_surface_offset_assoc":
                for step_idx, doc in ((0, s1), (1, s2)):
                    exp = task["steps"][step_idx]["expected_metrics"]
                    self.assertTrue(doc["metrics"]["open_sheet"])
                    self.assertAlmostEqual(doc["metrics"]["offset_surface_area_m2"], exp["offset_surface_area_m2"], delta=1e-7)
                    self.assertAlmostEqual(doc["metrics"]["offset_z_m"], exp["offset_z_m"], delta=1e-6)
            else:
                for step_idx, doc in ((0, s1), (1, s2)):
                    exp = task["steps"][step_idx]["expected_metrics"]
                    self.assertAlmostEqual(doc["metrics"]["volume_m3"], exp["volume_m3"], delta=1e-8, msg=f"{tid} s{step_idx + 1}")
                    if "bbox_dx_m" in exp:
                        self.assertAlmostEqual(doc["metrics"]["bbox_dx_m"], exp["bbox_dx_m"], delta=1e-5)

    def test_edit_trial_summary_triage_and_zero_drift(self) -> None:
        trials_dir = REPO_ROOT / "trials"
        summary = cx.edit_trial.summarize_trials(trials_dir, repo_root=REPO_ROOT)
        self.assertEqual(summary["summary_schema"], "crosscad-edit-trial-summary/0")
        self.assertEqual(summary["total_receipts"], 239)
        self.assertEqual(summary["valid_receipts"], 239)
        self.assertEqual(summary["invalid_receipts"], 0)
        self.assertEqual(summary["verification_errors"], [])

        suites = summary["suites"]
        self.assertEqual(suites["pilot_00_ab_hole_plate"]["catia"]["total"], 8)
        self.assertEqual(suites["pilot_00_ab_hole_plate"]["creo"]["total"], 8)
        self.assertEqual(suites["pilot_00_ab_hole_plate"]["solidworks"]["total"], 8)
        self.assertEqual(suites["pilot_00_ab_hole_plate"]["freecad"]["total"], 8)
        self.assertEqual(suites["pilot_01_mounting_plate"]["catia"]["total"], 10)
        self.assertEqual(suites["pilot_01_mounting_plate"]["creo"]["total"], 10)
        self.assertEqual(suites["pilot_01_mounting_plate"]["solidworks"]["total"], 10)
        self.assertEqual(suites["pilot_01_mounting_plate"]["freecad"]["total"], 10)
        self.assertEqual(suites["pilot_02_bent_pipe"]["catia"]["total"], 2)
        self.assertEqual(suites["pilot_02_bent_pipe"]["creo"]["total"], 2)
        self.assertEqual(suites["pilot_02_bent_pipe"]["solidworks"]["total"], 2)
        self.assertEqual(suites["pilot_02_bent_pipe"]["freecad"]["total"], 2)
        self.assertEqual(suites["pilot_03_adjustable_asm"]["catia"]["total"], 3)
        self.assertEqual(suites["pilot_03_adjustable_asm"]["creo"]["total"], 3)
        self.assertEqual(suites["pilot_03_adjustable_asm"]["solidworks"]["total"], 3)
        self.assertEqual(suites["pilot_03_adjustable_asm"]["freecad"]["total"], 3)
        self.assertEqual(suites["mvp_10_tasks"]["catia"]["total"], 15)
        self.assertEqual(suites["mvp_10_tasks"]["creo"]["total"], 16)
        self.assertEqual(suites["mvp_10_tasks"]["solidworks"]["total"], 18)
        self.assertEqual(suites["mvp_10_tasks"]["freecad"]["total"], 19)
        self.assertEqual(suites["route2_complex_cases"]["catia"]["total"], 15)
        self.assertEqual(suites["route2_complex_cases"]["catia"]["task_satisfied"], 13)
        self.assertEqual(suites["route2_complex_cases"]["catia"]["explicitly_unsupported"], 2)
        self.assertEqual(suites["route2_complex_cases"]["creo"]["total"], 16)
        self.assertEqual(suites["route2_complex_cases"]["creo"]["task_satisfied"], 15)
        self.assertEqual(suites["route2_complex_cases"]["creo"]["explicitly_unsupported"], 1)
        self.assertEqual(suites["route2_complex_cases"]["solidworks"]["total"], 16)
        self.assertEqual(suites["route2_complex_cases"]["solidworks"]["task_satisfied"], 15)
        self.assertEqual(suites["route2_complex_cases"]["solidworks"]["explicitly_unsupported"], 1)
        self.assertEqual(suites["route2_complex_cases"]["freecad"]["total"], 2)
        self.assertEqual(suites["route2_complex_cases"]["freecad"]["task_satisfied"], 2)
        self.assertEqual(suites["phase8_sketch_intent_8bar"]["creo"]["total"], 2)
        self.assertEqual(suites["phase8_sketch_intent_8bar"]["solidworks"]["total"], 2)
        self.assertEqual(suites["phase8_sketch_intent_8bar"]["freecad"]["total"], 2)
        self.assertEqual(suites["phase8_sketch_intent_8bar"]["freecad"]["task_satisfied"], 2)
        self.assertEqual(suites["phase9_profile15_stage3"]["creo"]["total"], 2)
        self.assertEqual(suites["phase9_profile15_stage3"]["creo"]["task_satisfied"], 2)

        sub_nodes = {s["source_node_id"] for s in summary["feature_substitutions"]}
        self.assertIn("mir_row2", sub_nodes)
        self.assertIn("surf_pipe", sub_nodes)
        self.assertIn("sf_1", sub_nodes)

        issue_classes = {it["issue_class"] for it in summary["triage_items"]}
        self.assertIn("B_adapter_codec", issue_classes)
        self.assertIn("verification_gap", issue_classes)
        self.assertEqual(
            summary["triage_counts_by_class"],
            {"A_protocol_semantic": 1, "B_adapter_codec": 14, "verification_gap": 5},
        )

        mvp = summary["mvp_10_scoreboard"]
        self.assertIsNotNone(mvp)
        self.assertEqual(mvp["total_applicable_pairs"], 35)
        self.assertEqual(mvp["total_tested_pairs"], 35)
        self.assertEqual(mvp["total_untested_pairs"], 0)
        self.assertEqual(mvp["by_cad"]["catia"]["applicable_tasks"], 8)
        self.assertEqual(mvp["by_cad"]["catia"]["tested_tasks"], 8)
        self.assertEqual(mvp["by_cad"]["catia"]["untested_tasks"], 0)
        self.assertEqual(mvp["by_cad"]["catia"]["in_place_l4_passed"], 7)
        self.assertEqual(mvp["by_cad"]["catia"]["ai_stateless_passed"], 7)
        self.assertEqual(mvp["by_cad"]["catia"]["geometry_only"], 0)
        self.assertEqual(mvp["by_cad"]["catia"]["explicitly_unsupported"], 1)
        self.assertEqual(mvp["by_cad"]["catia"]["failed_or_silent_loss"], 0)
        self.assertEqual(mvp["by_cad"]["creo"]["applicable_tasks"], 8)
        self.assertEqual(mvp["by_cad"]["creo"]["tested_tasks"], 8)
        self.assertEqual(mvp["by_cad"]["creo"]["in_place_l4_passed"], 8)
        self.assertEqual(mvp["by_cad"]["creo"]["ai_stateless_passed"], 8)
        self.assertEqual(mvp["by_cad"]["creo"]["geometry_only"], 0)
        self.assertEqual(mvp["by_cad"]["creo"]["explicitly_unsupported"], 0)
        self.assertEqual(mvp["by_cad"]["creo"]["failed_or_silent_loss"], 0)
        self.assertEqual(mvp["by_cad"]["solidworks"]["applicable_tasks"], 9)
        self.assertEqual(mvp["by_cad"]["solidworks"]["tested_tasks"], 9)
        self.assertEqual(mvp["by_cad"]["solidworks"]["untested_tasks"], 0)
        self.assertEqual(mvp["by_cad"]["solidworks"]["in_place_l4_passed"], 9)
        self.assertEqual(mvp["by_cad"]["solidworks"]["ai_stateless_passed"], 9)
        self.assertEqual(mvp["by_cad"]["solidworks"]["geometry_only"], 0)
        self.assertEqual(mvp["by_cad"]["solidworks"]["explicitly_unsupported"], 0)
        self.assertEqual(mvp["by_cad"]["solidworks"]["failed_or_silent_loss"], 0)
        self.assertEqual(mvp["by_cad"]["freecad"]["applicable_tasks"], 10)
        self.assertEqual(mvp["by_cad"]["freecad"]["tested_tasks"], 10)
        self.assertEqual(mvp["by_cad"]["freecad"]["untested_tasks"], 0)
        self.assertEqual(mvp["by_cad"]["freecad"]["in_place_l4_passed"], 9)
        self.assertEqual(mvp["by_cad"]["freecad"]["ai_stateless_passed"], 9)
        self.assertEqual(mvp["by_cad"]["freecad"]["geometry_only"], 0)
        self.assertEqual(mvp["by_cad"]["freecad"]["explicitly_unsupported"], 1)
        self.assertEqual(mvp["by_cad"]["freecad"]["failed_or_silent_loss"], 0)

        md_rendered = cx.edit_trial.render_summary_markdown(summary)
        md_disk = (trials_dir / "SUMMARY.md").read_text(encoding="utf-8")
        self.assertEqual(md_rendered, md_disk)

        l4_cert = summary["l4_certification"]
        self.assertTrue(l4_cert["solidworks"]["certified"])
        self.assertTrue(l4_cert["creo"]["certified"])
        self.assertTrue(l4_cert["catia"]["certified"])
        self.assertTrue(l4_cert["freecad"]["certified"])
        self.assertEqual(l4_cert["solidworks"]["badge"], "L4 CERTIFIED (MVP-10: 9/9)")
        self.assertEqual(l4_cert["creo"]["badge"], "L4 CERTIFIED (MVP-10: 8/8)")
        self.assertEqual(l4_cert["catia"]["badge"], "L4 CERTIFIED (MVP-10: 7/8, 1 GAP)")
        self.assertEqual(l4_cert["freecad"]["badge"], "L4 CERTIFIED (MVP-10: 9/10, 1 GAP)")

        r2_reg = json.loads((REPO_ROOT / "trials/route2_complex_cases/registry.template.json").read_text(encoding="utf-8"))
        self.assertEqual(r2_reg["registry_schema"], "crosscad-route2-cases/0")
        self.assertEqual(r2_reg["receipt_schema_required"], "crosscad-edit-trial/1")

        self.assertEqual(cli_main(["edit-trial", "summary", str(trials_dir), "--json"]), 0)

    def test_edit_trial_v1_strict_rules_and_v0_compat(self) -> None:
        base_path = REPO_ROOT / "trials/pilot_00_ab_hole_plate/receipts/solidworks/sw_pilot00_plate_a_step1_in_place.trial.json"
        base = json.loads(base_path.read_text(encoding="utf-8"))
        self.assertEqual(cx.edit_trial.verify_dict(base, repo_root=REPO_ROOT), [])

        import copy
        v1 = copy.deepcopy(base)
        v1["trial_schema"] = "crosscad-edit-trial/1"
        v1["native_write"]["readback_after"] = 0.02
        v1["dependency_audit"]["invariants"][0]["scope"] = "local_feature"
        v1["dependency_audit"]["feature_substitutions"] = [
            {
                "source_node_id": "cut_hole",
                "source_type": "extrude",
                "target_op": "Cut-Extrude1",
                "valid_edit_domain": "plate_thickness > 0",
                "breaks_on": "switching end condition to blind",
            }
        ]
        self.assertEqual(cx.edit_trial.verify_dict(v1, repo_root=REPO_ROOT), [])

        # Missing readback_after
        bad_rb = copy.deepcopy(v1)
        del bad_rb["native_write"]["readback_after"]
        errs_rb = cx.edit_trial.verify_dict(bad_rb, repo_root=REPO_ROOT)
        self.assertTrue(any("readback_after" in e for e in errs_rb), errs_rb)

        # Only global_mass invariant scope
        bad_scope = copy.deepcopy(v1)
        for inv in bad_scope["dependency_audit"]["invariants"]:
            inv["scope"] = "global_mass"
        errs_scope = cx.edit_trial.verify_dict(bad_scope, repo_root=REPO_ROOT)
        self.assertTrue(any("local_feature" in e for e in errs_scope), errs_scope)

        # Substitution missing breaks_on
        bad_sub = copy.deepcopy(v1)
        del bad_sub["dependency_audit"]["feature_substitutions"][0]["breaks_on"]
        errs_sub = cx.edit_trial.verify_dict(bad_sub, repo_root=REPO_ROOT)
        self.assertTrue(any("breaks_on" in e for e in errs_sub), errs_sub)

    def test_mvp_10_catia_receipts_valid_and_analytic(self) -> None:
        receipt_dir = REPO_ROOT / "trials/mvp_10_tasks/receipts/catia"
        count, errors = cx.edit_trial.verify_dir(receipt_dir, repo_root=REPO_ROOT)
        self.assertEqual((count, errors), (15, []))

        reg = json.loads((REPO_ROOT / "trials/mvp_10_tasks/registry.json").read_text(encoding="utf-8"))
        by_task = {t["task_id"]: t for t in reg["tasks"]}
        docs = {d["trial_id"]: d for d in (json.loads(p.read_text(encoding="utf-8")) for p in sorted(receipt_dir.glob("*.json")))}

        satisfied = [d for d in docs.values() if d["verdict"] == "task_satisfied"]
        unsupported = [d for d in docs.values() if d["verdict"] == "explicitly_unsupported"]
        self.assertEqual(len(satisfied), 14)
        self.assertEqual(len(unsupported), 1)
        gap_doc = unsupported[0]
        self.assertEqual(gap_doc["trial_id"], "catia-mvp-08-sheet-metal-flange-step1")
        self.assertFalse(gap_doc["native_write"]["write_called"])
        self.assertFalse(gap_doc["silent_loss_detected"])
        self.assertEqual(gap_doc["metrics"]["gap_code"], "GAP_NO_SHEET_METAL_GEOMETRY")

        vol_tasks = (
            "mvp_01_flanged_shaft",
            "mvp_03_creo_hole_plate",
            "mvp_05_diag_rib_bracket",
            "mvp_06_drafted_housing",
            "mvp_07_slotted_mount",
        )
        for tid in vol_tasks + ("mvp_09_surface_offset_assoc", "mvp_10_sw_multi_mate_asm"):
            pfx = f"catia-{tid.replace('_', '-')}"
            s1, s2 = docs[f"{pfx}-step1"], docs[f"{pfx}-step2"]
            t_spec = by_task[tid]
            self.assertEqual(s1["link"], {"source_cad": t_spec["source_cad"], "target_cad": "catia"})
            self.assertEqual(s2["link"], {"source_cad": t_spec["source_cad"], "target_cad": "catia"})
            self.assertEqual(s1["target"]["crosscad_ir_package"], "1.3.0")
            self.assertEqual(s2["target"]["crosscad_ir_package"], "1.3.0")
            self.assertFalse(s1["silent_loss_detected"])
            self.assertFalse(s2["silent_loss_detected"])
            self.assertTrue(s1["native_write"]["saved_reloaded"])
            self.assertTrue(s2["native_write"]["saved_reloaded"])
            self.assertTrue(s2["session_cleared"])
            self.assertEqual(s2["previous_trial_id"], s1["trial_id"])
            self.assertEqual(
                s2["source_baseline"]["initial_target_file_sha256"],
                s1["native_write"]["post_edit_target_file_sha256"],
            )
            if tid in vol_tasks:
                for step_idx, doc in ((0, s1), (1, s2)):
                    exp_v = t_spec["steps"][step_idx]["expected_metrics"]["volume_m3"]
                    self.assertAlmostEqual(doc["metrics"]["volume_m3"], exp_v, delta=1e-8, msg=f"{tid} s{step_idx + 1}")
            elif tid == "mvp_09_surface_offset_assoc":
                for step_idx, doc in ((0, s1), (1, s2)):
                    exp = t_spec["steps"][step_idx]["expected_metrics"]
                    self.assertTrue(doc["metrics"]["open_sheet"])
                    self.assertAlmostEqual(doc["metrics"]["offset_surface_area_m2"], exp["offset_surface_area_m2"], delta=1e-7)
                    self.assertAlmostEqual(doc["metrics"]["offset_z_m"], exp["offset_z_m"], delta=1e-6)
                self.assertEqual(s1["dependency_audit"]["feature_substitutions"][0]["source_node_id"], "sf_1")
            elif tid == "mvp_10_sw_multi_mate_asm":
                for step_idx, doc in ((0, s1), (1, s2)):
                    exp = t_spec["steps"][step_idx]["expected_metrics"]
                    self.assertAlmostEqual(doc["metrics"]["spacer_origin_z_m"], exp["spacer_origin_z_m"], delta=1e-6)
                    self.assertEqual(doc["metrics"]["constraints_solved"], 7)
                    self.assertFalse(doc["metrics"]["interference"])

    def test_mvp_10_tasks_registry_frozen_denominator_and_fixtures(self) -> None:
        reg_path = REPO_ROOT / "trials/mvp_10_tasks/registry.json"
        reg = json.loads(reg_path.read_text(encoding="utf-8"))
        tasks = reg["tasks"]
        self.assertEqual(reg["registry_schema"], "crosscad-mvp-tasks/0")
        self.assertEqual(reg["status"], "frozen_denominator")
        self.assertEqual(len(tasks), 10)

        ids = [t["task_id"] for t in tasks]
        self.assertEqual(len(set(ids)), 10)
        for tid in ids:
            self.assertFalse(tid.startswith(("pilot_00", "pilot_01", "pilot_02", "pilot_03")))

        counts = {"catia": 0, "creo": 0, "solidworks": 0, "freecad": 0}
        for t in tasks:
            src = t["source_cad"]
            targets = t["applicable_targets"]
            self.assertNotIn(src, targets, msg=f"Self-loop forbidden in {t['task_id']}")
            for cad in targets:
                counts[cad] += 1
            fpath = REPO_ROOT / t["fixture"]
            self.assertTrue(fpath.is_file(), msg=t["fixture"])
            self.assertEqual(cx.evidence.sha256_file(fpath), t["fixture_sha256"], msg=t["task_id"])
            doc = json.loads(fpath.read_text(encoding="utf-8"))
            if t["fixture"].startswith("trials/mvp_10_tasks/tasks/"):
                rep = cx.validate(doc, profile="1.3")
                self.assertTrue(rep.ok, msg=f"{t['task_id']}: {rep.to_dict()}")
                self.assertEqual(rep.errors, [])
                self.assertEqual(rep.gaps, [])
                self.assertEqual(rep.warnings, [])
                _, applied = cx.normalize(doc, target_profile="1.3")
                self.assertEqual(applied, [], msg=f"{t['task_id']}: {applied}")
            else:
                rep = cx.validate(doc)
                self.assertTrue(rep.ok, msg=f"{t['task_id']}: {rep.to_dict()}")

        self.assertEqual(counts, {"catia": 8, "creo": 8, "solidworks": 9, "freecad": 10})
        self.assertEqual(sum(counts.values()), 35)

    def test_mvp_10_creo_receipts_valid_and_analytic(self) -> None:
        rdir = REPO_ROOT / "trials/mvp_10_tasks/receipts/creo"
        cnt, errs = cx.edit_trial.verify_dir(rdir, repo_root=REPO_ROOT)
        self.assertEqual((cnt, errs), (16, []))

        reg = json.loads((REPO_ROOT / "trials/mvp_10_tasks/registry.json").read_text(encoding="utf-8"))
        creo_tasks = {t["task_id"]: t for t in reg["tasks"] if "creo" in t["applicable_targets"]}
        self.assertEqual(len(creo_tasks), 8)

        docs = {
            d["trial_id"]: d
            for d in (json.loads(p.read_text(encoding="utf-8")) for p in sorted(rdir.glob("*.json")))
        }
        self.assertEqual(len(docs), 16)

        full_pass = {
            "mvp_02_bolt_circle_flange",
            "mvp_04_shelled_rib_bracket",
            "mvp_10_sw_multi_mate_asm",
            "mvp_05_diag_rib_bracket",
            "mvp_06_drafted_housing",
            "mvp_07_slotted_mount",
            "mvp_08_sheet_metal_flange",
            "mvp_09_surface_offset_assoc",
        }
        self.assertEqual(full_pass, set(creo_tasks))

        for tid, task in creo_tasks.items():
            kebab = tid.replace("_", "-")
            s1 = docs[f"creo-{kebab}-step1"]
            s2 = docs[f"creo-{kebab}-step2"]
            self.assertEqual(s1["case_id"], f"mvp_10_tasks:{tid}")
            self.assertEqual(s2["case_id"], f"mvp_10_tasks:{tid}")
            self.assertEqual(s1["link"], {"source_cad": task["source_cad"], "target_cad": "creo"})
            self.assertEqual(s2["link"], {"source_cad": task["source_cad"], "target_cad": "creo"})
            self.assertEqual(s1["target"]["crosscad_ir_package"], "1.3.0")
            self.assertEqual(s2["target"]["crosscad_ir_package"], "1.3.0")
            self.assertEqual(s1["verdict"], "task_satisfied")
            self.assertFalse(s1["silent_loss_detected"])
            self.assertTrue(s1["native_write"]["saved_reloaded"])
            self.assertTrue(s2["session_cleared"])
            self.assertEqual(s2["previous_trial_id"], s1["trial_id"])
            self.assertEqual(
                s2["source_baseline"]["initial_target_file_sha256"],
                s1["native_write"]["post_edit_target_file_sha256"],
            )
            self.assertTrue(s2["native_write"]["saved_reloaded"])
            self.assertEqual(s2["verdict"], "task_satisfied")
            self.assertFalse(s2["silent_loss_detected"])
            if tid.startswith(("mvp_08_", "mvp_09_")):
                for rec in (s1, s2):
                    self.assertEqual(rec["target"]["cad_adapter_version"], "0.134.0")
                    self.assertFalse(rec["dependency_audit"]["lost_relations"])
                metrics = s2["metrics"]
                if tid.startswith("mvp_08_"):
                    self.assertAlmostEqual(metrics["volume_m3"] * 1e9, 17024.6681, delta=0.01)
                    self.assertAlmostEqual(metrics["bbox_dx_m"], 0.083)
                else:
                    self.assertTrue(metrics["open_sheet"])
                    self.assertAlmostEqual(metrics["offset_z_m"], 0.012)
                    for key in ("source_surface_area_m2", "offset_surface_area_m2"):
                        self.assertAlmostEqual(metrics[key], 0.0024)
                    subs = s2["dependency_audit"]["feature_substitutions"]
                    self.assertTrue(any("RELATION_LINKED_PLANAR_OFFSET" in sub["target_op"] for sub in subs))

    def test_minimal_hello_plate_adapter_example(self) -> None:
        adapter = REPO_ROOT / "examples/minimal_adapter/hello_plate_adapter.py"
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td)

            def run_case(level: str, fixture_rel: str) -> dict:
                out_json = out_dir / f"{level}_{Path(fixture_rel).stem}.json"
                proc = subprocess.run(
                    [sys.executable, str(adapter), "--level", level, "--in", str(REPO_ROOT / fixture_rel), "--out", str(out_json)],
                    capture_output=True,
                    text=True,
                    check=True,
                )
                del proc
                return json.loads(out_json.read_text(encoding="utf-8"))

            r1 = run_case("L1", "conformance/valid/core/dual_verified_plate.json")
            self.assertTrue(r1["accepted"])
            self.assertFalse(r1["compiled"])
            self.assertFalse(r1["native_called"])

            r2 = run_case("L2", "conformance/valid/core/dual_verified_plate.json")
            self.assertTrue(r2["accepted"])
            self.assertTrue(r2["compiled"])
            self.assertFalse(r2["native_called"])

            r_bad = run_case("L1", "conformance/invalid/fake_zero_anchor.json")
            self.assertFalse(r_bad["accepted"])
            self.assertFalse(r_bad["native_called"])

            r_gap = run_case("L2", "conformance/valid/core/draft_neutral_block.json")
            self.assertTrue(r_gap["accepted"])
            self.assertFalse(r_gap["compiled"])
            self.assertIn("GAP_UNSUPPORTED_NODE_V1", {g["code"] for g in r_gap["gaps"]})
            self.assertFalse(r_gap["native_called"])

    def test_mvp_10_freecad_receipts_valid_and_analytic(self) -> None:
        receipt_dir = REPO_ROOT / "trials/mvp_10_tasks/receipts/freecad"
        count, errors = cx.edit_trial.verify_dir(receipt_dir, repo_root=REPO_ROOT)
        self.assertEqual((count, errors), (19, []))

        reg = json.loads((REPO_ROOT / "trials/mvp_10_tasks/registry.json").read_text(encoding="utf-8"))
        by_task = {t["task_id"]: t for t in reg["tasks"]}
        docs = {
            d["trial_id"]: d
            for d in (json.loads(p.read_text(encoding="utf-8")) for p in sorted(receipt_dir.glob("*.json")))
        }
        satisfied = [d for d in docs.values() if d["verdict"] == "task_satisfied"]
        unsupported = [d for d in docs.values() if d["verdict"] == "explicitly_unsupported"]
        self.assertEqual(len(satisfied), 18)
        self.assertEqual(len(unsupported), 1)
        gap_doc = unsupported[0]
        self.assertEqual(gap_doc["trial_id"], "freecad-mvp-08-sheet-metal-flange-step1")
        self.assertFalse(gap_doc["native_write"]["write_called"])
        self.assertEqual(gap_doc["metrics"]["gap_code"], "GAP_NO_SHEET_METAL_GEOMETRY")

        for tid, t_spec in by_task.items():
            if tid == "mvp_08_sheet_metal_flange":
                continue
            pfx = f"freecad-{tid.replace('_', '-')}"
            s1, s2 = docs[f"{pfx}-step1"], docs[f"{pfx}-step2"]
            self.assertEqual(s1["trial_schema"], "crosscad-edit-trial/1")
            self.assertEqual(s2["trial_schema"], "crosscad-edit-trial/1")
            self.assertEqual(s1["link"], {"source_cad": t_spec["source_cad"], "target_cad": "freecad"})
            self.assertEqual(s2["previous_trial_id"], s1["trial_id"])
            self.assertEqual(
                s2["source_baseline"]["initial_target_file_sha256"],
                s1["native_write"]["post_edit_target_file_sha256"],
            )
            for idx, doc in ((0, s1), (1, s2)):
                exp = t_spec["steps"][idx]["expected_metrics"]
                if "volume_m3" in exp:
                    self.assertAlmostEqual(doc["metrics"]["volume_m3"], exp["volume_m3"], delta=1e-8)
                if "offset_surface_area_m2" in exp:
                    self.assertTrue(doc["metrics"]["open_sheet"])
                    self.assertAlmostEqual(doc["metrics"]["offset_surface_area_m2"], exp["offset_surface_area_m2"], delta=1e-7)
                    self.assertAlmostEqual(doc["metrics"]["offset_z_m"], exp["offset_z_m"], delta=1e-6)
                if "spacer_origin_z_m" in exp:
                    self.assertAlmostEqual(doc["metrics"]["spacer_origin_z_m"], exp["spacer_origin_z_m"], delta=1e-6)
                    self.assertFalse(doc["metrics"]["interference"])


if __name__ == "__main__":
    unittest.main()
