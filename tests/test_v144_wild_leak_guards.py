"""Regression tests for CrossCAD-IR v1.4.4 wild-model leak guards and baseline normalization (MIT)."""

from __future__ import annotations

import json
import math
import unittest
from pathlib import Path

import crosscad_ir as cx
from crosscad_ir import baseline
from crosscad_ir.export_verify import verify_export
from crosscad_ir.validate import validate

REPO_ROOT = Path(__file__).resolve().parents[1]
F_TOP = {"origin": [0.0, 0.0, 0.0], "xdir": [1.0, 0.0, 0.0], "ydir": [0.0, 0.0, -1.0]}


class TestV144WildLeakGuards(unittest.TestCase):
    def test_bolt_nut_leaks_and_ambiguous_draft_caught(self) -> None:
        graph = {
            "fillet_policy": "legacy",
            "schema_version": "crosscad-ir/1.4",
            "profile_version": "1.4.0",
            "units": "meters",
            "source_cad": "solidworks",
            "extrude_direction_basis": "canonical_datum",
            "document_type": "part",
            "nodes": [
                {
                    "id": "n1",
                    "type": "sketch",
                    "ref": {"datum": "top", "offset": 0.0},
                    "frame": F_TOP,
                    "profile": [{"kind": "circle", "cx": 0.0, "cy": 0.0, "diameter": 0.0045}],
                },
                {
                    "id": "n2",
                    "type": "extrude",
                    "sketch": "n1",
                    "operation": "cut",
                    "end": "blind",
                    "depth": 0.0015,
                    "reversed": False,
                    "flip_side_to_cut": True,
                    "draft_angle": 1.047197551,
                },
            ],
        }
        rep = validate(graph, profile="1.4")
        self.assertFalse(rep.ok)
        err_codes = {e["code"] for e in rep.errors}
        gap_codes = {g["code"] for g in rep.gaps}
        self.assertIn("UNDECLARED_VENDOR_FIELD", err_codes)
        self.assertIn("GAP_UNSUPPORTED_SUBMODE", gap_codes)
        self.assertIn("GAP_EXT_PRECONDITION_FAILED", gap_codes)

        # Invalid draft_angle >= pi/2 or negative fails cleanly
        for bad_angle in (-0.1, math.pi / 2.0):
            bad_g = json.loads(json.dumps(graph))
            bad_g.pop("fillet_policy")
            bad_g["nodes"][1]["flip_side_to_cut"] = False
            bad_g["nodes"][1]["draft_angle"] = bad_angle
            bad_g["nodes"][1]["draft_outward"] = True
            rep_bad = validate(bad_g, profile="1.4")
            self.assertFalse(rep_bad.ok)
            self.assertIn("CROSSCAD_PROFILE_INVALID", {e["code"] for e in rep_bad.errors})

    def test_spider_region_indices_and_layer0_region_anchors_rejected(self) -> None:
        graph = {
            "schema_version": "crosscad-ir/1.4",
            "units": "meters",
            "extrude_direction_basis": "sketch_frame",
            "nodes": [
                {
                    "id": "n1",
                    "type": "sketch",
                    "frame": F_TOP,
                    "profile": [{"kind": "rectangle", "cx": 0.0, "cy": 0.0, "width": 0.02, "height": 0.02}],
                },
                {
                    "id": "n2",
                    "type": "extrude",
                    "sketch": "n1",
                    "operation": "boss",
                    "end": "blind",
                    "depth": 0.01,
                    "region_indices": [0],
                    "region_anchors": [
                        {
                            "center": [0.0, 0.00125, 0.006485],
                            "interior_point": [-0.00378, -0.00489],
                            "owner_feature": "inner_boss",
                            "region_index": 3,
                            "loops": [
                                {
                                    "role": "outer",
                                    "index": 0,
                                    "edges": [
                                        {
                                            "kind": "line",
                                            "curve_id": "skseg:8",
                                            "segment_index": 8,
                                            "segment_id": [13, 14],
                                            "edge_id": 0,
                                        }
                                    ],
                                }
                            ],
                        }
                    ],
                },
            ],
        }
        rep = validate(graph, profile="1.4")
        self.assertFalse(rep.ok)
        self.assertIn("TOPOLOGY_INDEX_IN_EXCHANGE", {e["code"] for e in rep.errors})
        err_msgs = " ".join(e["message"] for e in rep.errors)
        for leak in ("region_indices", "owner_feature", "region_index", "loops", "curve_id", "segment_index", "segment_id", "edge_id"):
            self.assertIn(leak, err_msgs)

    def test_clean_region_anchors_and_explicit_draft_outward_warn_only(self) -> None:
        graph = {
            "schema_version": "crosscad-ir/1.4",
            "units": "meters",
            "extrude_direction_basis": "sketch_frame",
            "nodes": [
                {
                    "id": "n1",
                    "type": "sketch",
                    "frame": {"origin": [0.0, 0.0, 0.0], "xdir": [1.0, 0.0, 0.0], "ydir": [0.0, 1.0, 0.0]},
                    "profile": [{"kind": "circle", "cx": 0.0, "cy": 0.0, "diameter": 0.04}],
                },
                {
                    "id": "n2",
                    "type": "extrude",
                    "sketch": "n1",
                    "operation": "boss",
                    "end": "blind",
                    "depth": 0.01,
                    "draft_angle": math.radians(10.0),
                    "draft_outward": True,
                    "region_anchors": [
                        {
                            "point_2d": [0.01, 0.0],
                            "point_3d": [0.01, 0.0, 0.0],
                            "near": [0.01, 0.0, 0.0],
                            "excluded_regions": [{"point_2d": [0.0, 0.0]}],
                        }
                    ],
                },
            ],
        }
        rep = validate(graph, profile="1.4")
        self.assertTrue(rep.ok, msg=rep.to_dict())
        warn_codes = [w["code"] for w in rep.warnings]
        self.assertEqual(warn_codes.count("UNCALIBRATED_EXTRUDE_SUBMODE"), 2)

        # Missing both 2D and 3D points on non-unresolved region anchor fails
        bad_ra = json.loads(json.dumps(graph))
        bad_ra["nodes"][1]["region_anchors"] = [{"edge_count": 4}]
        rep_bad = validate(bad_ra, profile="1.4")
        self.assertFalse(rep_bad.ok)
        self.assertIn("CROSSCAD_PROFILE_INVALID", {e["code"] for e in rep_bad.errors})

        # surface_extrude with flip_side_to_cut rejected
        bad_se = {
            "schema_version": "crosscad-ir/1.4",
            "units": "meters",
            "extrude_direction_basis": "sketch_frame",
            "nodes": [
                {
                    "id": "s1",
                    "type": "sketch",
                    "frame": {"origin": [0.0, 0.0, 0.0], "xdir": [1.0, 0.0, 0.0], "ydir": [0.0, 1.0, 0.0]},
                    "profile": [{"kind": "rectangle", "cx": 0.0, "cy": 0.0, "width": 0.04, "height": 0.02}],
                },
                {"id": "se1", "type": "surface_extrude", "sketch": "s1", "depth": 0.01, "flip_side_to_cut": True},
            ],
        }
        self.assertFalse(validate(bad_se, profile="1.4").ok)

    def test_node_unknown_field_warns_in_validate_and_fails_strict_export_verify(self) -> None:
        graph = {
            "schema_version": "crosscad-ir/1.4",
            "units": "meters",
            "extrude_direction_basis": "sketch_frame",
            "nodes": [
                {"id": "b1", "type": "box", "width": 0.02, "depth": 0.03, "height": 0.04, "vendor_hack": 1}
            ],
        }
        rep = validate(graph, profile="1.4")
        self.assertTrue(rep.ok)
        self.assertIn("UNDECLARED_VENDOR_FIELD", {w["code"] for w in rep.warnings})

        ev_strict = verify_export(graph, profile="1.4")
        self.assertFalse(ev_strict["ok"])
        self.assertEqual(ev_strict["code"], "EXPORT_UNDECLARED_VENDOR_FIELD")

        ev_relaxed = verify_export(graph, profile="1.4", strict_fields=False)
        self.assertTrue(ev_relaxed["ok"])

    def test_baseline_normalizes_nested_mass_properties_and_conservative_bbox(self) -> None:
        nested_expected = {
            "units": "SI (meters, kg, kg*m^2)",
            "source_cad": "solidworks",
            "mass_properties": {
                "volume_m3": 5.4463e-08,
                "surface_area_m2": 0.000113509,
                "center_of_mass_m": [0.0, 0.00347134, 0.0],
                "inertia_com_kg_m2": None,
            },
        }
        wrong_actual = {
            "volume_m3": 3.06785e-08,
            "surface_area_m2": 0.0001,
            "center_of_mass_m": [0.0, 0.003, 0.0],
            "tight_bbox_m": {"min": [-0.002, 0.0, -0.002], "max": [0.002, 0.01, 0.002]},
        }
        # Wrong volume must return FAIL (not UNKNOWN!)
        res_fail = baseline.compare(nested_expected, wrong_actual)
        self.assertEqual(res_fail["verdict"], "FAIL")
        self.assertTrue(any("volume_rel" in f for f in res_fail["failures"]))

        # Matching volume/area/CG but missing tight_bbox_m must return UNKNOWN (never false PASS)
        matching_no_bbox = {
            "volume_m3": 5.4463e-08,
            "surface_area_m2": 0.000113509,
            "center_of_mass_m": {"x": 0.0, "y": 0.00347134, "z": 0.0},
        }
        res_unk = baseline.compare(nested_expected, matching_no_bbox)
        self.assertEqual(res_unk["verdict"], "UNKNOWN")
        self.assertEqual(res_unk["failures"], [])
        self.assertIn("tight_bbox_m missing", res_unk["unknowns"])

        # Conservative body_box marker must yield UNKNOWN
        cons_expected = {
            "volume_m3": 1e-6,
            "surface_area_m2": 6e-4,
            "center_of_mass_m": [0.0, 0.0, 0.0],
            "bbox_meters": {"min_x": -0.005, "min_y": -0.005, "min_z": -0.005, "max_x": 0.005, "max_y": 0.005, "max_z": 0.005, "bbox_method": "body_box_conservative"},
        }
        cons_actual = {
            "volume_m3": 1e-6,
            "surface_area_m2": 6e-4,
            "center_of_mass_m": [0.0, 0.0, 0.0],
            "tight_bbox_m": {"min": [-0.005, -0.005, -0.005], "max": [0.005, 0.005, 0.005]},
        }
        self.assertEqual(baseline.compare(cons_expected, cons_actual)["verdict"], "UNKNOWN")

    def test_all_archived_handoff_graphs_have_zero_undeclared_fields(self) -> None:
        handoff_files = sorted((REPO_ROOT / "handoff").rglob("*.ir.json"))
        self.assertGreaterEqual(len(handoff_files), 29)
        for path in handoff_files:
            with self.subTest(file=path.relative_to(REPO_ROOT).as_posix()):
                doc = json.loads(path.read_text(encoding="utf-8-sig"))
                rep = validate(doc)
                self.assertTrue(rep.ok, msg=f"{path}: {rep.errors} {rep.gaps}")
                undeclared = [w for w in rep.warnings if w["code"] == "UNDECLARED_VENDOR_FIELD"]
                self.assertEqual(undeclared, [], msg=f"{path}: {undeclared}")

    def test_version_is_144_or_newer_patch(self) -> None:
        self.assertTrue(cx.__version__.startswith("1.4."))
        self.assertGreaterEqual(int(cx.__version__.split(".")[2]), 4)


if __name__ == "__main__":
    unittest.main()
