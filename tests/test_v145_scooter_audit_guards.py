"""Regression tests for CrossCAD-IR v1.4.5 scooter-audit guards (C1/C2/C7/C8, MIT)."""

from __future__ import annotations

import math
import unittest

import crosscad_ir as cx
from crosscad_ir.export_verify import verify_export
from crosscad_ir.normalize import normalize
from crosscad_ir.validate import validate

F_FRONT = {"origin": [0.0, 0.0, 0.0], "xdir": [1.0, 0.0, 0.0], "ydir": [0.0, 1.0, 0.0]}
F_RIGHT = {"origin": [0.0, 0.0, 0.0], "xdir": [0.0, 0.0, -1.0], "ydir": [0.0, 1.0, 0.0]}


def _sweep_base(stype: str = "sweep", extra: dict | None = None) -> dict:
    sw: dict = {"id": "n3", "type": stype, "sketch": "n2", "path": "n1"}
    if extra:
        sw.update(extra)
    return {
        "schema_version": "crosscad-ir/1.4",
        "units": "meters",
        "extrude_direction_basis": "sketch_frame",
        "nodes": [
            {
                "id": "n1",
                "type": "sketch",
                "frame": F_FRONT,
                "profile": [{"kind": "line", "x1": 0.0, "y1": 0.0, "x2": 0.1, "y2": 0.0}],
            },
            {
                "id": "n2",
                "type": "sketch",
                "frame": F_RIGHT,
                "profile": [{"kind": "circle", "cx": 0.0, "cy": 0.0, "diameter": 0.01}],
            },
            sw,
        ],
    }


class TestV145ScooterAuditGuards(unittest.TestCase):
    def test_c1_sweep_twist_angle_and_controls_emit_gap(self) -> None:
        for stype in ("sweep", "surface_sweep"):
            for extra in (
                {"twist_angle": 62.831853071796},
                {"twist_ctrl": "constant_twist_along_path"},
                {"twist_control_type": "twist_along_path"},
                {"orientation": "twist"},
            ):
                with self.subTest(stype=stype, extra=extra):
                    rep = validate(_sweep_base(stype, extra), profile="1.4")
                    self.assertFalse(rep.ok)
                    self.assertIn("GAP_UNSUPPORTED_SUBMODE", {g["code"] for g in rep.gaps})

            # Non-twisted explicit zero/constant_normal stays valid
            ok_rep = validate(_sweep_base(stype, {"twist_angle": 0.0, "orientation": "constant_normal"}), profile="1.4")
            self.assertTrue(ok_rep.ok, msg=ok_rep.to_dict())

    def test_c8_extrude_thin_thickness2_and_warning(self) -> None:
        base = {
            "schema_version": "crosscad-ir/1.4",
            "units": "meters",
            "extrude_direction_basis": "sketch_frame",
            "nodes": [
                {
                    "id": "n1",
                    "type": "sketch",
                    "frame": F_FRONT,
                    "profile": [{"kind": "rectangle", "cx": 0.0, "cy": 0.0, "width": 0.04, "height": 0.02}],
                },
                {
                    "id": "n2",
                    "type": "extrude",
                    "sketch": "n1",
                    "operation": "boss",
                    "end": "mid_plane",
                    "depth": 0.02,
                    "thin": True,
                    "thin_type": "two_direction",
                    "thin_thickness": 0.003,
                    "thin_thickness2": 0.002,
                },
            ],
        }
        rep = validate(base, profile="1.4")
        self.assertTrue(rep.ok, msg=rep.to_dict())
        self.assertIn("UNCALIBRATED_EXTRUDE_SUBMODE", {w["code"] for w in rep.warnings})
        ev = verify_export(base, profile="1.4", strict_fields=True)
        self.assertTrue(ev["ok"], msg=ev)

        # Missing thin_thickness2 on two_direction fails
        bad = {**base, "nodes": [base["nodes"][0], {k: v for k, v in base["nodes"][1].items() if k != "thin_thickness2"}]}
        rep_bad = validate(bad, profile="1.4")
        self.assertFalse(rep_bad.ok)
        self.assertIn("CROSSCAD_PROFILE_INVALID", {e["code"] for e in rep_bad.errors})

    def test_c2_curve_pattern_revolve_linear_pattern_guards_and_normalize(self) -> None:
        cp_base = {
            "schema_version": "crosscad-ir/1.4",
            "units": "meters",
            "extrude_direction_basis": "sketch_frame",
            "nodes": [
                {"id": "b1", "type": "box", "width": 0.01, "depth": 0.01, "height": 0.01},
                {
                    "id": "c1",
                    "type": "sketch",
                    "frame": F_FRONT,
                    "profile": [{"kind": "line", "x1": 0.0, "y1": 0.0, "x2": 0.1, "y2": 0.0}],
                },
                {"id": "p1", "type": "curve_pattern", "curve": "c1", "feature": "b1", "count": 4, "spacing": 0.02},
            ],
        }
        for flag in ("tangent_to_curve", "align_to_curve", "offset_curve", "flip"):
            g_true = {**cp_base, "nodes": [cp_base["nodes"][0], cp_base["nodes"][1], {**cp_base["nodes"][2], flag: True}]}
            rep_true = validate(g_true, profile="1.4")
            self.assertFalse(rep_true.ok)
            self.assertIn("GAP_UNSUPPORTED_SUBMODE", {g["code"] for g in rep_true.gaps})

            g_false = {**cp_base, "nodes": [cp_base["nodes"][0], cp_base["nodes"][1], {**cp_base["nodes"][2], flag: False}]}
            norm_g, applied = normalize(g_false, target_profile="1.4")
            self.assertNotIn(flag, norm_g["nodes"][2])
            self.assertIn("curve_pattern.strip_noop_false_flags", {a["rule"] for a in applied})

        # geometry_pattern=true now fails closed directly in validate() with GAP_UNSUPPORTED_SUBMODE (C6)
        g_gp = {**cp_base, "nodes": [cp_base["nodes"][0], cp_base["nodes"][1], {**cp_base["nodes"][2], "geometry_pattern": True}]}
        rep_gp = validate(g_gp, profile="1.4")
        self.assertFalse(rep_gp.ok)
        self.assertIn("GAP_UNSUPPORTED_SUBMODE", {g["code"] for g in rep_gp.gaps})
        ev_gp = verify_export(g_gp, profile="1.4", strict_fields=True)
        self.assertFalse(ev_gp["ok"])
        self.assertEqual(ev_gp["code"], "L0_EXPORT_INVALID:GAP_UNSUPPORTED_SUBMODE")

        # Truly undeclared vendor field remains blocked by strict export-verify
        g_uv = {**cp_base, "nodes": [cp_base["nodes"][0], cp_base["nodes"][1], {**cp_base["nodes"][2], "vendor_extra_pattern_mode": "fast"}]}
        ev_uv = verify_export(g_uv, profile="1.4", strict_fields=True)
        self.assertFalse(ev_uv["ok"])
        self.assertEqual(ev_uv["code"], "EXPORT_UNDECLARED_VENDOR_FIELD")

        # revolve_type guards & normalize
        rev_base = {
            "schema_version": "crosscad-ir/1.4",
            "units": "meters",
            "extrude_direction_basis": "sketch_frame",
            "nodes": [
                {
                    "id": "s1",
                    "type": "sketch",
                    "frame": F_FRONT,
                    "profile": [{"kind": "rectangle", "cx": 0.02, "cy": 0.0, "width": 0.01, "height": 0.01}],
                },
                {
                    "id": "r1",
                    "type": "revolve",
                    "sketch": "s1",
                    "operation": "boss",
                    "axis": {"x1": 0.0, "y1": 0.0, "x2": 0.0, "y2": 0.05},
                    "angle": 2.0 * math.pi,
                },
            ],
        }
        g_rev_mid = {**rev_base, "nodes": [rev_base["nodes"][0], {**rev_base["nodes"][1], "revolve_type": "mid_plane"}]}
        self.assertIn("GAP_UNSUPPORTED_SUBMODE", {g["code"] for g in validate(g_rev_mid, profile="1.4").gaps})

        g_rev_def = {**rev_base, "nodes": [rev_base["nodes"][0], {**rev_base["nodes"][1], "revolve_type": "one_direction"}]}
        norm_rev, app_rev = normalize(g_rev_def, target_profile="1.4")
        self.assertNotIn("revolve_type", norm_rev["nodes"][1])
        self.assertIn("revolve.strip_default_revolve_type", {a["rule"] for a in app_rev})

        # linear_pattern.flip guards & normalize
        lp_base = {
            "schema_version": "crosscad-ir/1.4",
            "units": "meters",
            "extrude_direction_basis": "sketch_frame",
            "nodes": [
                {"id": "b1", "type": "box", "width": 0.01, "depth": 0.01, "height": 0.01},
                {"id": "l1", "type": "linear_pattern", "feature": "b1", "direction": "x", "spacing": 0.02, "count": 3},
            ],
        }
        g_lp_t = {**lp_base, "nodes": [lp_base["nodes"][0], {**lp_base["nodes"][1], "flip": True}]}
        self.assertFalse(validate(g_lp_t, profile="1.4").ok)
        g_lp_f = {**lp_base, "nodes": [lp_base["nodes"][0], {**lp_base["nodes"][1], "flip": False}]}
        norm_lp, app_lp = normalize(g_lp_f, target_profile="1.4")
        self.assertNotIn("flip", norm_lp["nodes"][1])
        self.assertIn("linear_pattern.strip_noop_flip_false", {a["rule"] for a in app_lp})

    def test_c7_origin_anchor_verified_tightening_and_ambiguity_warning(self) -> None:
        def _asm(anchor: dict) -> dict:
            return {
                "schema_version": "crosscad-ir/1.4",
                "units": "meters",
                "extrude_direction_basis": "sketch_frame",
                "document_type": "assembly",
                "nodes": [
                    {"id": "c1", "type": "component", "source": {"path": "parts/a.ir.json"}, "transform": [1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1]},
                    {"id": "c2", "type": "component", "source": {"path": "parts/b.ir.json"}, "transform": [1, 0, 0, 0, 1, 0, 0, 0, 1, 0.02, 0, 0, 1]},
                    {
                        "id": "m1",
                        "type": "mate",
                        "mate_type": "coincident",
                        "sides": [
                            {"component": "c1", "anchor": anchor},
                            {"component": "c2", "anchor": {"near": [0.0, 0.0, 0.0], "kind": "datum_plane", "dir": [0.0, 0.0, 1.0], "origin_anchor_verified": True}},
                        ],
                    },
                ],
            }

        # Invalid zero-origin verified anchors
        for bad_anc in (
            {"near": [0.0, 0.0, 0.0], "origin_anchor_verified": True},
            {"near": [0.0, 0.0, 0.0], "kind": "datum_plane", "origin_anchor_verified": True},
            {"near": [0.0, 0.0, 0.0], "kind": "circle", "origin_anchor_verified": True},
            {"near": [0.0, 0.0, 0.0], "kind": "circle", "dir": [0.0, 0.0, 1.0], "origin_anchor_verified": True},
            {"near": [0.0, 0.0, 0.0], "kind": "plane", "dir": [0.0, 0.0, 2.0], "origin_anchor_verified": True},
        ):
            with self.subTest(bad_anc=bad_anc):
                rep = validate(_asm(bad_anc), profile="1.4")
                self.assertFalse(rep.ok)
                self.assertIn("CROSSCAD_PROFILE_INVALID", {e["code"] for e in rep.errors})

        # Non-datum plane at origin warns ORIGIN_ANCHOR_AMBIGUOUS
        rep_plane = validate(_asm({"near": [0.0, 0.0, 0.0], "kind": "plane", "dir": [0.0, 0.0, -1.0], "origin_anchor_verified": True}), profile="1.4")
        self.assertTrue(rep_plane.ok)
        self.assertIn("ORIGIN_ANCHOR_AMBIGUOUS", {w["code"] for w in rep_plane.warnings})

        # datum_plane at origin with unit dir stays warning-free
        rep_dp = validate(_asm({"near": [0.0, 0.0, 0.0], "kind": "datum_plane", "dir": [0.0, 0.0, 1.0], "origin_anchor_verified": True}), profile="1.4")
        self.assertTrue(rep_dp.ok)
        self.assertEqual(rep_dp.warnings, [])

    def test_version_is_145(self) -> None:
        ver = tuple(int(x) for x in cx.__version__.split(".")[:3])
        self.assertGreaterEqual(ver, (1, 4, 5))


if __name__ == "__main__":
    unittest.main()
