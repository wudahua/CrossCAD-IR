"""Profile 1.4.0 (RFC-003 frozen) contract, validation, conformance & r2_04_v14 tests (MIT)."""

from __future__ import annotations

import copy
import json
import math
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

import crosscad_ir as cx

REPO_ROOT = Path(__file__).resolve().parents[1]
F_XY = {"origin": [0.0, 0.0, 0.0], "xdir": [1.0, 0.0, 0.0], "ydir": [0.0, 1.0, 0.0]}


def _assert_utf8_lf(tc: unittest.TestCase, path: Path) -> None:
    raw = path.read_bytes()
    tc.assertFalse(raw.startswith(b"\xef\xbb\xbf"), f"BOM in {path}")
    tc.assertNotIn(b"\r\n", raw, f"CRLF in {path}")
    tc.assertTrue(raw.endswith(b"\n"), f"Missing trailing LF in {path}")


class TestProfile14(unittest.TestCase):
    def test_profile_14_metadata_and_non_breaking_diff(self) -> None:
        self.assertIn("1.4", cx.profiles.PROFILES_SUPPORTED)
        p13 = cx.profiles.load("1.3")
        p14 = cx.profiles.load("1.4")
        self.assertEqual(p14["profile_version"], "1.4.0")
        self.assertEqual(p14["schema_version"], "crosscad-ir/1.4")
        self.assertEqual(p14["status"], "frozen")
        self.assertEqual(p14["node_count"], 40)
        self.assertEqual(len(p14["by_type"]), 40)
        self.assertEqual(set(p14["by_type"]) - set(p13["by_type"]), {"cosmetic_thread"})

        diff = cx.profiles.diff_profile_dicts(p13, p14)
        self.assertFalse(diff["is_breaking"], msg=diff)
        self.assertEqual(diff["classification"], "A-minor")
        self.assertIn("Added node_type 'cosmetic_thread'", diff["non_breaking"])
        self.assertTrue(any("widened required_field" in item for item in diff["non_breaking"]), msg=diff)

        Draft202012Validator.check_schema(cx.profiles.load_schema("crosscad-ir.schema.json"))

    def test_p0_a2_hole_thread_and_cosmetic_thread_rules(self) -> None:
        base_hole = json.loads(
            (REPO_ROOT / "conformance/valid/core/hole_threaded_blind_v14.json").read_text(encoding="utf-8")
        )
        rep = cx.validate(base_hole, profile="1.4")
        self.assertTrue(rep.ok, msg=rep.to_dict())

        # Thread major <= drill rejected
        bad_maj = copy.deepcopy(base_hole)
        bad_maj["nodes"][1]["thread"]["major_diameter"] = 0.0085
        self.assertFalse(cx.validate(bad_maj, profile="1.4").ok)

        # Thread depth > blind hole depth rejected
        bad_dep = copy.deepcopy(base_hole)
        bad_dep["nodes"][1]["thread"]["depth"] = 0.016
        self.assertFalse(cx.validate(bad_dep, profile="1.4").ok)

        # through_thread=true on blind hole rejected
        bad_thru = copy.deepcopy(base_hole)
        del bad_thru["nodes"][1]["thread"]["depth"]
        bad_thru["nodes"][1]["thread"]["through_thread"] = True
        self.assertFalse(cx.validate(bad_thru, profile="1.4").ok)

        # hole.thread rejected in 1.3
        v13_hole = copy.deepcopy(base_hole)
        v13_hole["schema_version"] = "crosscad-ir/1.3"
        v13_hole.pop("profile_version", None)
        self.assertFalse(cx.validate(v13_hole, profile="1.3").ok)

        # External cosmetic_thread valid & negative mutations
        base_ct = json.loads(
            (REPO_ROOT / "conformance/valid/core/cosmetic_thread_external_v14.json").read_text(encoding="utf-8")
        )
        self.assertTrue(cx.validate(base_ct, profile="1.4").ok)

        # Blind cosmetic_thread missing start_face rejected (3/3 RFC-003 convergence)
        bad_sf = copy.deepcopy(base_ct)
        del bad_sf["nodes"][4]["start_face"]
        self.assertFalse(cx.validate(bad_sf, profile="1.4").ok)

        # Fake zero anchor on start_face rejected
        bad_zero = copy.deepcopy(base_ct)
        bad_zero["nodes"][4]["start_face"]["near"] = [0.0, 0.0, 0.0]
        rep_z = cx.validate(bad_zero, profile="1.4")
        self.assertIn("FAKE_ZERO_ANCHOR", {e["code"] for e in rep_z.errors})

        # Through cosmetic_thread without start_face accepted; with depth rejected
        ok_thru = copy.deepcopy(base_ct)
        del ok_thru["nodes"][4]["depth"]
        del ok_thru["nodes"][4]["start_face"]
        ok_thru["nodes"][4]["through"] = True
        self.assertTrue(cx.validate(ok_thru, profile="1.4").ok)

        bad_mix = copy.deepcopy(ok_thru)
        bad_mix["nodes"][4]["depth"] = 0.01
        self.assertFalse(cx.validate(bad_mix, profile="1.4").ok)

        # minor_diameter >= major_diameter rejected
        bad_mn = copy.deepcopy(base_ct)
        bad_mn["nodes"][4]["minor_diameter"] = 0.010
        self.assertFalse(cx.validate(bad_mn, profile="1.4").ok)

    def test_p0_a5_driving_radius_and_sketch_attach_rules(self) -> None:
        base_swp = json.loads(
            (REPO_ROOT / "conformance/valid/core/associative_arc_sweep_v14.json").read_text(encoding="utf-8")
        )
        rep = cx.validate(base_swp, profile="1.4")
        self.assertTrue(rep.ok, msg=rep.to_dict())

        # Multi-segment open line + arc chain at exact midpoint Ratio 0.5
        chain_len_line = 0.04
        chain_len_arc = 0.03 * (math.pi / 2.0)
        s_mid = 0.5 * (chain_len_line + chain_len_arc)
        theta = (s_mid - chain_len_line) / 0.03
        px = 0.04 + 0.03 * math.sin(theta)
        py = 0.03 * (1.0 - math.cos(theta))
        tx = math.cos(theta)
        ty = math.sin(theta)
        g_chain = {
            "schema_version": "crosscad-ir/1.4",
            "units": "meters",
            "extrude_direction_basis": "sketch_frame",
            "nodes": [
                {
                    "id": "sk_chain",
                    "type": "sketch",
                    "frame": F_XY,
                    "profile": [
                        {"kind": "line", "x1": 0.0, "y1": 0.0, "x2": 0.04, "y2": 0.0},
                        {
                            "kind": "arc",
                            "cx": 0.04,
                            "cy": 0.03,
                            "x1": 0.04,
                            "y1": 0.0,
                            "x2": 0.07,
                            "y2": 0.03,
                            "dir": 1,
                            "radius": 0.03,
                            "driving_radius": True,
                        },
                    ],
                },
                {
                    "id": "sk_mid",
                    "type": "sketch",
                    "ref": {"attach": {"kind": "curve_normal", "curve": "sk_chain", "at": 0.5}},
                    "frame": {"origin": [px, py, 0.0], "xdir": [0.0, 0.0, 1.0], "ydir": [-ty, tx, 0.0]},
                    "profile": [{"kind": "circle", "cx": 0.0, "cy": 0.0, "diameter": 0.008}],
                },
            ],
        }
        rep_c = cx.validate(g_chain, profile="1.4")
        self.assertTrue(rep_c.ok, msg=rep_c.to_dict())

        # Wrong redundant arc.radius rejected
        bad_rad = copy.deepcopy(g_chain)
        bad_rad["nodes"][0]["profile"][1]["radius"] = 0.031
        self.assertFalse(cx.validate(bad_rad, profile="1.4").ok)

        # Wrong tangent normal for curve_normal rejected
        bad_n = copy.deepcopy(g_chain)
        bad_n["nodes"][1]["frame"] = {"origin": [px, py, 0.0], "xdir": [1.0, 0.0, 0.0], "ydir": [0.0, 1.0, 0.0]}
        self.assertFalse(cx.validate(bad_n, profile="1.4").ok)

        # normal_offset forbidden on curve_normal
        bad_off = copy.deepcopy(base_swp)
        bad_off["nodes"][1]["ref"]["attach"]["normal_offset"] = 0.005
        self.assertFalse(cx.validate(bad_off, profile="1.4").ok)

        # Mixing attach with datum forbidden
        bad_mix = copy.deepcopy(base_swp)
        bad_mix["nodes"][1]["ref"]["datum"] = "front"
        self.assertFalse(cx.validate(bad_mix, profile="1.4").ok)

        # Closed profile as curve rejected
        g_closed = {
            "schema_version": "crosscad-ir/1.4",
            "units": "meters",
            "extrude_direction_basis": "sketch_frame",
            "nodes": [
                {"id": "sk_loop", "type": "sketch", "frame": F_XY, "profile": [{"kind": "rectangle", "cx": 0, "cy": 0, "width": 0.02, "height": 0.02}]},
                {
                    "id": "sk_att",
                    "type": "sketch",
                    "ref": {"attach": {"kind": "curve_normal", "curve": "sk_loop", "at": "start"}},
                    "frame": {"origin": [0.01, 0.0, 0.0], "xdir": [0, 0, 1], "ydir": [1, 0, 0]},
                    "profile": [{"kind": "circle", "cx": 0, "cy": 0, "diameter": 0.004}],
                },
            ],
        }
        self.assertFalse(cx.validate(g_closed, profile="1.4").ok)

        # Attach rejected in 1.3
        v13_att = copy.deepcopy(base_swp)
        v13_att["schema_version"] = "crosscad-ir/1.3"
        v13_att.pop("profile_version", None)
        self.assertFalse(cx.validate(v13_att, profile="1.3").ok)

    def test_p1_a1_hole_points_and_normalize(self) -> None:
        base_mp = json.loads(
            (REPO_ROOT / "conformance/valid/core/hole_multipoint_plate_v14.json").read_text(encoding="utf-8")
        )
        self.assertTrue(cx.validate(base_mp, profile="1.4").ok)

        # Duplicate point rejected
        bad_dup = copy.deepcopy(base_mp)
        bad_dup["nodes"][1]["points"][1] = list(bad_dup["nodes"][1]["points"][0])
        self.assertFalse(cx.validate(bad_dup, profile="1.4").ok)

        # Non-coplanar point rejected
        bad_plane = copy.deepcopy(base_mp)
        bad_plane["nodes"][1]["points"][2][2] = 0.013
        self.assertFalse(cx.validate(bad_plane, profile="1.4").ok)

        # Single-element points[] normalizes down to point for legacy target=1.3
        single_pt = copy.deepcopy(base_mp)
        single_pt["nodes"][1]["points"] = [[0.01, 0.02, 0.012]]
        out, applied = cx.normalize(single_pt, target_profile="1.3")
        self.assertIn("hole.single_points_to_point", {a["rule"] for a in applied})
        self.assertNotIn("points", out["nodes"][1])
        self.assertEqual(out["nodes"][1]["point"], [0.01, 0.02, 0.012])

        # Inherit 1.3 strictness: end_condition forbidden in 1.4
        g_ec = {
            "schema_version": "crosscad-ir/1.4",
            "units": "meters",
            "extrude_direction_basis": "sketch_frame",
            "nodes": [
                {"id": "sk1", "type": "sketch", "frame": F_XY, "profile": [{"kind": "rectangle", "cx": 0, "cy": 0, "width": 0.02, "height": 0.02}]},
                {"id": "e1", "type": "extrude", "sketch": "sk1", "operation": "boss", "end_condition": "blind", "depth": 0.01},
            ],
        }
        self.assertFalse(cx.validate(g_ec, profile="1.4").ok)

    def test_conformance_58_fixtures_and_r2_04_v14(self) -> None:
        rep = cx.conformance.run_conformance(level="L0")
        self.assertTrue(rep["ok"], msg=json.dumps(rep, indent=2))
        self.assertGreaterEqual(rep["total"], 58)
        self.assertEqual((rep["passed"], rep["failed"]), (rep["total"], 0))
        manifest = json.loads((REPO_ROOT / "conformance/manifest.json").read_text(encoding="utf-8"))
        legacy_count = sum(1 for it in manifest["fixtures"] if it.get("profile") in ("1.0", "1.1", "1.2", "1.3", "1.4") and not it["id"].startswith(("v15_", "invalid_v15_")))
        self.assertEqual(legacy_count, 58)

        # Verify r2_04_v14 benchmark & registry_v14 integrity
        reg_path = REPO_ROOT / "trials/route2_complex_cases/registry_v14.json"
        _assert_utf8_lf(self, reg_path)
        reg = json.loads(reg_path.read_text(encoding="utf-8"))
        self.assertEqual(reg["status"], "frozen_v14")
        self.assertEqual(len(reg["cases"]), 1)
        entry = reg["cases"][0]
        ir_path = REPO_ROOT / entry["path"]
        spec_path = REPO_ROOT / entry["spec_path"]
        _assert_utf8_lf(self, ir_path)
        _assert_utf8_lf(self, spec_path)
        self.assertEqual(cx.evidence.sha256_file(ir_path), entry["sha256_lf"])
        self.assertEqual(cx.evidence.sha256_file(spec_path), entry["spec_sha256_lf"])

        ir = json.loads(ir_path.read_text(encoding="utf-8"))
        self.assertEqual(ir["schema_version"], "crosscad-ir/1.4")
        vrep = cx.validate(ir, profile="1.4")
        self.assertTrue(vrep.ok, msg=vrep.to_dict())
        self.assertEqual(vrep.warnings, [])

        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        self.assertAlmostEqual(
            spec["stage_analytic_baselines"]["step2_R90_t3"]["surf_visor_trimmed_45deg_area_m2"],
            0.0021773687187123187,
            delta=1e-12,
        )

    def test_stage3_catia_r2_04_v14_and_l3_evidence(self) -> None:
        rdir = REPO_ROOT / "trials/route2_complex_cases/receipts/catia"
        s1_path = rdir / "catia_r2_04_v14_step1_wall_thickness.trial.json"
        s2_path = rdir / "catia_r2_04_v14_step2_path_radius.trial.json"
        for p in (s1_path, s2_path):
            _assert_utf8_lf(self, p)
        s1 = json.loads(s1_path.read_text(encoding="utf-8"))
        s2 = json.loads(s2_path.read_text(encoding="utf-8"))
        self.assertEqual(cx.edit_trial.verify_dict(s1, repo_root=REPO_ROOT), [])
        self.assertEqual(cx.edit_trial.verify_dict(s2, repo_root=REPO_ROOT), [])
        self.assertEqual(s1["verdict"], "task_satisfied")
        self.assertEqual(s2["verdict"], "task_satisfied")
        self.assertTrue(s2["session_cleared"])
        self.assertEqual(s2["targeting"]["candidate_count"], 1)
        self.assertEqual(s2["previous_trial_id"], s1["trial_id"])
        self.assertEqual(
            s2["source_baseline"]["initial_target_file_sha256"],
            s1["native_write"]["post_edit_target_file_sha256"],
        )
        self.assertAlmostEqual(s2["metrics"]["surf_visor_trimmed_45deg_area_m2"], 0.0021773687187123187, delta=1e-7)
        self.assertAlmostEqual(s2["metrics"]["wall_thickness_m"], 0.006, delta=1e-5)
        self.assertAlmostEqual(s2["metrics"]["bbox_dx_m"], 0.07182485578727797, delta=5e-5)
        self.assertAlmostEqual(s2["metrics"]["bbox_dy_m"], 0.13435028842544405, delta=5e-5)
        self.assertEqual(s2["metrics"]["body_count"], 1)
        self.assertEqual(s2["metrics"]["through_windows"], 2)
        self.assertAlmostEqual(s2["metrics"]["cg_y_m"], 0.0, delta=1e-6)

        for ev_name in (
            "20261230-hole_threaded_blind_v14-hand_authored-catia.json",
            "20261230-cosmetic_thread_external_v14-hand_authored-catia.json",
            "20261230-hole_multipoint_plate_v14-hand_authored-catia.json",
        ):
            ep = REPO_ROOT / "evidence/catia" / ev_name
            _assert_utf8_lf(self, ep)
            ev = json.loads(ep.read_text(encoding="utf-8"))
            self.assertEqual(ev["result"], "PASS_CORE_STRICT")
            self.assertEqual(ev["verify_mode"], "final_reload")
            self.assertEqual(cx.evidence.verify_file(ep, repo_root=REPO_ROOT), [])

    def test_stage3_creo_r2_04_v14_and_l3_evidence(self) -> None:
        rdir = REPO_ROOT / "trials/route2_complex_cases/receipts/creo"
        s1_path = rdir / "creo_r2_04_v14_step1_thickness.trial.json"
        s2_path = rdir / "creo_r2_04_v14_step2_path_radius.trial.json"
        for p in (s1_path, s2_path):
            _assert_utf8_lf(self, p)
        s1 = json.loads(s1_path.read_text(encoding="utf-8"))
        s2 = json.loads(s2_path.read_text(encoding="utf-8"))
        self.assertEqual(cx.edit_trial.verify_dict(s1, repo_root=REPO_ROOT), [])
        self.assertEqual(cx.edit_trial.verify_dict(s2, repo_root=REPO_ROOT), [])
        self.assertEqual(s1["verdict"], "task_satisfied")
        self.assertEqual(s2["verdict"], "task_satisfied")
        self.assertTrue(s2["session_cleared"])
        self.assertEqual(s2["targeting"]["candidate_count"], 1)
        self.assertEqual(s2["previous_trial_id"], s1["trial_id"])
        self.assertEqual(
            s2["source_baseline"]["initial_target_file_sha256"],
            s1["native_write"]["post_edit_target_file_sha256"],
        )
        self.assertAlmostEqual(s2["metrics"]["surf_visor_trimmed_45deg_area_m2"], 0.0021773687187123187, delta=1e-7)
        self.assertAlmostEqual(s2["metrics"]["wall_thickness_m"], 0.006, delta=1e-5)
        self.assertAlmostEqual(s2["metrics"]["bbox_dx_m"], 0.07182485578727797, delta=5e-5)
        self.assertAlmostEqual(s2["metrics"]["bbox_dy_m"], 0.13435028842544405, delta=5e-5)
        self.assertEqual(s2["metrics"]["body_count"], 1)
        self.assertEqual(s2["metrics"]["through_windows"], 2)
        self.assertAlmostEqual(s2["metrics"]["cg_y_m"], 0.0, delta=1e-6)

        for ev_name in (
            "20261230-hole_threaded_blind_v14-hand_authored-creo.json",
            "20261230-cosmetic_thread_external_v14-hand_authored-creo.json",
            "20261230-hole_multipoint_plate_v14-hand_authored-creo.json",
            "20261230-associative_arc_sweep_v14-hand_authored-creo.json",
            "20261230-closed_spline_boss_v14-hand_authored-creo.json",
        ):
            ep = REPO_ROOT / "evidence/creo" / ev_name
            _assert_utf8_lf(self, ep)
            ev = json.loads(ep.read_text(encoding="utf-8"))
            self.assertEqual(ev["result"], "PASS_CORE_STRICT")
            self.assertEqual(ev["verify_mode"], "final_reload")
            self.assertEqual(cx.evidence.verify_file(ep, repo_root=REPO_ROOT), [])

        for pkg_name, exp_nodes in (
            ("creo_threaded_manifold_block_v14", 7),
            ("creo_assoc_curved_mount_v14", 6),
        ):
            pdir = REPO_ROOT / "handoff/creo" / pkg_name
            for fn in ("manifest.json", "model.ir.json", "baseline.json"):
                _assert_utf8_lf(self, pdir / fn)
            man = json.loads((pdir / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(man["schema_version"], "crosscad-ir/1.4")
            self.assertEqual(man["source_cad"], "creo")
            self.assertEqual(man["node_count"], exp_nodes)
            self.assertEqual(man["ir_sha256"], cx.evidence.sha256_file(pdir / "model.ir.json"))
            self.assertEqual(man["baseline_sha256"], cx.evidence.sha256_file(pdir / "baseline.json"))
            ir = json.loads((pdir / "model.ir.json").read_text(encoding="utf-8"))
            rep = cx.validate(ir, profile="1.4")
            self.assertTrue(rep.ok, msg=f"{pkg_name}: {rep.errors}")
            self.assertEqual(rep.gaps, [])
            self.assertEqual(rep.warnings, [])

    def test_stage3_sw_r2_04_v14_receipts(self) -> None:
        rdir = REPO_ROOT / "trials/route2_complex_cases/receipts/solidworks"
        s1_path = rdir / "sw_r2_04_v14_step1_thickness.trial.json"
        s2_path = rdir / "sw_r2_04_v14_step2_sweep_radius.trial.json"
        for p in (s1_path, s2_path):
            _assert_utf8_lf(self, p)
        s1 = json.loads(s1_path.read_text(encoding="utf-8"))
        s2 = json.loads(s2_path.read_text(encoding="utf-8"))
        self.assertEqual(cx.edit_trial.verify_dict(s1, repo_root=REPO_ROOT), [])
        self.assertEqual(cx.edit_trial.verify_dict(s2, repo_root=REPO_ROOT), [])
        self.assertEqual(s1["verdict"], "task_satisfied")
        self.assertEqual(s2["verdict"], "task_satisfied")
        self.assertTrue(s2["session_cleared"])
        self.assertEqual(s2["targeting"]["candidate_count"], 1)
        self.assertEqual(s2["previous_trial_id"], s1["trial_id"])
        self.assertEqual(
            s2["source_baseline"]["initial_target_file_sha256"],
            s1["native_write"]["post_edit_target_file_sha256"],
        )
        self.assertAlmostEqual(s2["metrics"]["surf_visor_trimmed_45deg_area_m2"], 0.0021773687187123187, delta=1e-5)
        self.assertAlmostEqual(s2["metrics"]["wall_thickness_m"], 0.006, delta=1e-5)
        self.assertAlmostEqual(s2["metrics"]["bbox_dx_m"], 0.07182485578727797, delta=1e-5)
        self.assertAlmostEqual(s2["metrics"]["bbox_dy_m"], 0.13435028842544405, delta=1e-5)
        self.assertEqual(s2["metrics"]["body_count"], 1)
        self.assertEqual(s2["metrics"]["through_windows"], 2)
        self.assertAlmostEqual(s2["metrics"]["cg_y_m"], 0.0, delta=1e-5)

        for ev_name, want_result in (
            ("20261230-hole_threaded_blind_v14-hand_authored_to_sw.json", "PASS_CORE_STRICT"),
            ("20261230-cosmetic_thread_external_v14-hand_authored_to_sw.json", "PASS_CORE_STRICT"),
            ("20261230-hole_multipoint_plate_v14-hand_authored_to_sw.json", "PASS_CORE_STRICT"),
            ("20261230-associative_arc_sweep_v14-hand_authored_to_sw.json", "PASS_CORE_STRICT"),
            ("20261230-closed_spline_boss_v14-hand_authored_to_sw.json", "PASS_CORE_STRICT"),
            ("20261230-catia_threaded_flanged_hub_v14-catia_to_sw.json", "PASS_CORE_STRICT"),
            ("20261230-catia_assoc_curved_visor_v14-catia_to_sw.json", "PASS_APPROXIMATED"),
        ):
            ep = REPO_ROOT / "evidence/sw" / ev_name
            _assert_utf8_lf(self, ep)
            ev = json.loads(ep.read_text(encoding="utf-8"))
            self.assertEqual(ev["result"], want_result)
            self.assertEqual(ev["verify_mode"], "final_reload")
            self.assertEqual(cx.evidence.verify_file(ep, repo_root=REPO_ROOT), [])

        for pkg_name, exp_nodes in (
            ("sw_threaded_manifold_plate_v14", 7),
            ("sw_assoc_curved_bracket_v14", 6),
        ):
            pdir = REPO_ROOT / "handoff/solidworks" / pkg_name
            for fn in ("manifest.json", "model.ir.json", "baseline.json"):
                _assert_utf8_lf(self, pdir / fn)
            man = json.loads((pdir / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(man["schema_version"], "crosscad-ir/1.4")
            self.assertEqual(man["source_cad"], "solidworks")
            self.assertEqual(man["node_count"], exp_nodes)
            ir = json.loads((pdir / "model.ir.json").read_text(encoding="utf-8"))
            rep = cx.validate(ir, profile="1.4")
            self.assertTrue(rep.ok, msg=f"{pkg_name}: {rep.errors}")

    def test_phase5_catia_sw_v14_cross_cad_l3_and_l4(self) -> None:
        for ev_name in (
            "20261230-sw_threaded_manifold_plate_v14-solidworks-catia.json",
            "20261230-sw_assoc_curved_bracket_v14-solidworks-catia.json",
        ):
            ep = REPO_ROOT / "evidence/catia" / ev_name
            _assert_utf8_lf(self, ep)
            ev = json.loads(ep.read_text(encoding="utf-8"))
            self.assertEqual(ev["link"], {"source_cad": "solidworks", "target_cad": "catia"})
            self.assertEqual(ev["result"], "PASS_CORE_STRICT")
            self.assertEqual(ev["verify_mode"], "final_reload")
            self.assertEqual(ev["target"]["server"], "MCP_CATIA_MechDog 1.19.0")
            self.assertEqual(ev["target"]["crosscad_ir_package"], "1.4.0")
            self.assertEqual(cx.evidence.verify_file(ep, repo_root=REPO_ROOT), [])

        tr_path = (
            REPO_ROOT
            / "trials/route2_complex_cases/receipts/catia"
            / "catia_sw_assoc_curved_bracket_v14_path_radius.trial.json"
        )
        _assert_utf8_lf(self, tr_path)
        tr = json.loads(tr_path.read_text(encoding="utf-8"))
        self.assertEqual(cx.edit_trial.verify_dict(tr, repo_root=REPO_ROOT), [])
        self.assertEqual(tr["link"], {"source_cad": "solidworks", "target_cad": "catia"})
        self.assertEqual(tr["verdict"], "task_satisfied")
        self.assertTrue(tr["session_cleared"])
        self.assertEqual(tr["targeting"]["candidate_count"], 1)
        self.assertAlmostEqual(tr["metrics"]["surf_bracket_area_m2"], 0.002111268782, delta=1e-7)
        self.assertAlmostEqual(tr["metrics"]["bbox_max_x_m"], 0.0855, delta=5e-5)
        self.assertAlmostEqual(tr["metrics"]["hole_radial_shift_m"], 0.01, delta=1e-4)

    def test_phase5_catia_creo_v14_cross_cad_l3_and_l4(self) -> None:
        for ev_name in (
            "20261230-creo_threaded_manifold_block_v14-creo-catia.json",
            "20261230-creo_assoc_curved_mount_v14-creo-catia.json",
        ):
            ep = REPO_ROOT / "evidence/catia" / ev_name
            _assert_utf8_lf(self, ep)
            ev = json.loads(ep.read_text(encoding="utf-8"))
            self.assertEqual(ev["link"], {"source_cad": "creo", "target_cad": "catia"})
            self.assertEqual(ev["result"], "PASS_CORE_STRICT")
            self.assertEqual(ev["verify_mode"], "final_reload")
            self.assertEqual(ev["target"]["server"], "MCP_CATIA_MechDog 1.20.1")
            self.assertEqual(ev["target"]["crosscad_ir_package"], "1.4.0")
            self.assertEqual(cx.evidence.verify_file(ep, repo_root=REPO_ROOT), [])

        tr_path = (
            REPO_ROOT
            / "trials/route2_complex_cases/receipts/catia"
            / "catia_creo_assoc_curved_mount_v14_path_radius.trial.json"
        )
        _assert_utf8_lf(self, tr_path)
        tr = json.loads(tr_path.read_text(encoding="utf-8"))
        self.assertEqual(cx.edit_trial.verify_dict(tr, repo_root=REPO_ROOT), [])
        self.assertEqual(tr["link"], {"source_cad": "creo", "target_cad": "catia"})
        self.assertEqual(tr["verdict"], "task_satisfied")
        self.assertTrue(tr["session_cleared"])
        self.assertEqual(tr["targeting"]["candidate_count"], 1)
        self.assertAlmostEqual(tr["metrics"]["surf_mount_area_m2"], 0.002032457636, delta=1e-7)
        self.assertAlmostEqual(tr["metrics"]["bbox_max_x_m"], 0.0895, delta=5e-5)
        self.assertAlmostEqual(tr["metrics"]["hole_radial_shift_m"], 0.01, delta=1e-4)

    def test_phase5_sw_creo_v14_cross_cad_l3_and_l4(self) -> None:
        for ev_name in (
            "20261230-creo_threaded_manifold_block_v14-creo_to_sw.json",
            "20261230-creo_assoc_curved_mount_v14-creo_to_sw.json",
        ):
            ep = REPO_ROOT / "evidence/sw" / ev_name
            _assert_utf8_lf(self, ep)
            ev = json.loads(ep.read_text(encoding="utf-8"))
            self.assertEqual(ev["link"], {"source_cad": "creo", "target_cad": "solidworks"})
            self.assertEqual(ev["result"], "PASS_CORE_STRICT")
            self.assertEqual(ev["verify_mode"], "final_reload")
            self.assertEqual(ev["target"]["server"], "MCP_Solidworks_Mechdog 0.35.1")
            self.assertEqual(ev["target"]["crosscad_ir_package"], "1.4.0")
            self.assertEqual(cx.evidence.verify_file(ep, repo_root=REPO_ROOT), [])

        tr_path = (
            REPO_ROOT
            / "trials/route2_complex_cases/receipts/solidworks"
            / "sw_creo_assoc_curved_mount_v14_path_radius.trial.json"
        )
        _assert_utf8_lf(self, tr_path)
        tr = json.loads(tr_path.read_text(encoding="utf-8"))
        self.assertEqual(cx.edit_trial.verify_dict(tr, repo_root=REPO_ROOT), [])
        self.assertEqual(tr["link"], {"source_cad": "creo", "target_cad": "solidworks"})
        self.assertEqual(tr["verdict"], "task_satisfied")
        self.assertTrue(tr["session_cleared"])
        self.assertEqual(tr["targeting"]["candidate_count"], 1)
        self.assertAlmostEqual(tr["metrics"]["surf_mount_area_m2"], 0.002032457636, delta=1e-6)
        self.assertAlmostEqual(tr["metrics"]["bbox_max_x_m"], 0.0895, delta=5e-5)
        self.assertAlmostEqual(tr["metrics"]["hole_radial_shift_m"], 0.01, delta=1e-4)

    def test_phase6_sw_freecad_v14_cross_cad_l3_and_l4(self) -> None:
        for ev_name in (
            "20261231-freecad_threaded_flange_block_v14-freecad_to_sw.json",
            "20261231-freecad_assoc_curved_bracket_v14-freecad_to_sw.json",
        ):
            ep = REPO_ROOT / "evidence/sw" / ev_name
            _assert_utf8_lf(self, ep)
            ev = json.loads(ep.read_text(encoding="utf-8"))
            self.assertEqual(ev["link"], {"source_cad": "freecad", "target_cad": "solidworks"})
            self.assertEqual(ev["result"], "PASS_CORE_STRICT")
            self.assertEqual(ev["verify_mode"], "final_reload")
            self.assertEqual(ev["target"]["server"], "MCP_Solidworks_Mechdog 0.35.2")
            self.assertEqual(ev["target"]["crosscad_ir_package"], "1.4.1")
            self.assertEqual(cx.evidence.verify_file(ep, repo_root=REPO_ROOT), [])

        tr_path = (
            REPO_ROOT
            / "trials/route2_complex_cases/receipts/solidworks"
            / "sw_freecad_assoc_curved_bracket_v14_path_radius.trial.json"
        )
        _assert_utf8_lf(self, tr_path)
        tr = json.loads(tr_path.read_text(encoding="utf-8"))
        self.assertEqual(cx.edit_trial.verify_dict(tr, repo_root=REPO_ROOT), [])
        self.assertEqual(tr["link"], {"source_cad": "freecad", "target_cad": "solidworks"})
        self.assertEqual(tr["verdict"], "task_satisfied")
        self.assertTrue(tr["session_cleared"])
        self.assertEqual(tr["targeting"]["candidate_count"], 1)
        self.assertAlmostEqual(tr["metrics"]["surf_bracket_area_m2"], 0.001982, delta=1e-5)
        self.assertAlmostEqual(tr["metrics"]["bbox_max_x_m"], 0.0805, delta=5e-5)
        self.assertAlmostEqual(tr["metrics"]["hole_radial_shift_m"], 0.01, delta=1e-4)

    def test_phase6_creo_freecad_v14_cross_cad_l3_and_l4(self) -> None:
        for ev_name in (
            "20261231-freecad_threaded_flange_block_v14-freecad-creo.json",
            "20261231-freecad_assoc_curved_bracket_v14-freecad-creo.json",
        ):
            ep = REPO_ROOT / "evidence/creo" / ev_name
            _assert_utf8_lf(self, ep)
            ev = json.loads(ep.read_text(encoding="utf-8"))
            self.assertEqual(ev["link"], {"source_cad": "freecad", "target_cad": "creo"})
            self.assertEqual(ev["result"], "PASS_CORE_STRICT")
            self.assertEqual(ev["verify_mode"], "final_reload")
            self.assertEqual(ev["target"]["crosscad_ir_package"], "1.4.1")
            self.assertEqual(cx.evidence.verify_file(ep, repo_root=REPO_ROOT), [])

        tr_path = (
            REPO_ROOT
            / "trials/route2_complex_cases/receipts/creo"
            / "creo_cross_freecad_assoc_curved_bracket_v14_r65_to_r75.trial.json"
        )
        _assert_utf8_lf(self, tr_path)
        tr = json.loads(tr_path.read_text(encoding="utf-8"))
        self.assertEqual(cx.edit_trial.verify_dict(tr, repo_root=REPO_ROOT), [])
        self.assertEqual(tr["link"], {"source_cad": "freecad", "target_cad": "creo"})
        self.assertEqual(tr["verdict"], "task_satisfied")
        self.assertTrue(tr["session_cleared"])
        self.assertEqual(tr["targeting"]["candidate_count"], 1)
        self.assertEqual(tr["native_write"]["readback_after"], 0.075)
        self.assertAlmostEqual(tr["metrics"]["quilt_area_after_m2"], 0.001982, delta=1e-5)
        self.assertAlmostEqual(tr["metrics"]["bbox_xmax_after_m"], 0.0805, delta=5e-5)
        self.assertAlmostEqual(tr["metrics"]["hole_radial_r_delta_m"], 0.01, delta=1e-4)

    def test_phase6_catia_freecad_v14_cross_cad_l3_and_l4(self) -> None:
        for ev_name in (
            "20261231-freecad_threaded_flange_block_v14-freecad-catia.json",
            "20261231-freecad_assoc_curved_bracket_v14-freecad-catia.json",
        ):
            ep = REPO_ROOT / "evidence/catia" / ev_name
            _assert_utf8_lf(self, ep)
            ev = json.loads(ep.read_text(encoding="utf-8"))
            self.assertEqual(ev["link"], {"source_cad": "freecad", "target_cad": "catia"})
            self.assertEqual(ev["result"], "PASS_CORE_STRICT")
            self.assertEqual(ev["verify_mode"], "final_reload")
            self.assertEqual(ev["target"]["server"], "MCP_CATIA_MechDog 1.20.1")
            self.assertEqual(ev["target"]["crosscad_ir_package"], "1.4.1")
            self.assertEqual(cx.evidence.verify_file(ep, repo_root=REPO_ROOT), [])

        tr_path = (
            REPO_ROOT
            / "trials/route2_complex_cases/receipts/catia"
            / "catia_freecad_assoc_curved_bracket_v14_path_radius.trial.json"
        )
        _assert_utf8_lf(self, tr_path)
        tr = json.loads(tr_path.read_text(encoding="utf-8"))
        self.assertEqual(cx.edit_trial.verify_dict(tr, repo_root=REPO_ROOT), [])
        self.assertEqual(tr["link"], {"source_cad": "freecad", "target_cad": "catia"})
        self.assertEqual(tr["verdict"], "task_satisfied")
        self.assertTrue(tr["session_cleared"])
        self.assertEqual(tr["targeting"]["candidate_count"], 1)
        self.assertEqual(tr["native_write"]["readback_after"], 0.075)
        self.assertAlmostEqual(tr["metrics"]["surf_bracket_area_m2"], 0.001982, delta=1e-5)
        self.assertAlmostEqual(tr["metrics"]["bbox_max_x_m"], 0.0805, delta=5e-5)
        self.assertAlmostEqual(tr["metrics"]["hole_radial_shift_m"], 0.01, delta=1e-4)


if __name__ == "__main__":
    unittest.main()
