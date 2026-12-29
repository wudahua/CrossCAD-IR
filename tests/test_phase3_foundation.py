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
        self.assertEqual(full_view["total_matched_records"], 89)
        self.assertEqual(len(full_view["links"]), 9)
        for info in full_view["links"].values():
            self.assertEqual(info["untested_fixtures_count"], 0)

        # Filtering by a specific server version must expose untested fixtures explicitly
        creo_v13 = cx.matrix.build_version_view(ev_dir, server="0.128.9+dev")
        self.assertEqual(creo_v13["total_matched_records"], 5)
        hc = creo_v13["links"]["hand_authored -> creo"]
        self.assertEqual(hc["tested_fixtures_count"], 5)
        self.assertEqual(hc["untested_fixtures_count"], 11)
        self.assertEqual(hc["total_known_fixtures"], 16)

        md = cx.matrix.render_version_view_markdown(creo_v13)
        self.assertIn("hand_authored -> creo", md)
        self.assertIn("| 16 | 5 | 11 |", md)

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


if __name__ == "__main__":
    unittest.main()
