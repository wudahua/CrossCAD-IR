"""Unit tests for Phase 8 Step 8.1: sketch design-intent layer & outbound export-verify gate (MIT)."""

from __future__ import annotations

import copy
import json
import math
import tempfile
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

import crosscad_ir as cx
from crosscad_ir.cli import main as cli_main
from crosscad_ir.profiles import load_schema

REPO_ROOT = Path(__file__).resolve().parents[1]
TASK_CARD = REPO_ROOT / "docs" / "tasks" / "任务卡_Phase8_草图几何约束与驱动尺寸无损互通及导出自检门禁.md"


def _make_link_arm_graph() -> dict:
    """8Bar_Elevator-style link arm sketch with geometric constraints & SI driving dimensions."""
    return {
        "schema_version": "crosscad-ir/1.4",
        "profile_version": "1.4.0",
        "units": "meters",
        "source_cad": "solidworks",
        "extrude_direction_basis": "sketch_frame",
        "nodes": [
            {
                "id": "sk_arm_outer",
                "type": "sketch",
                "ref": {"datum": "front", "offset": 0.0},
                "frame": {
                    "origin": [0.0, 0.0, 0.0],
                    "xdir": [1.0, 0.0, 0.0],
                    "ydir": [0.0, 1.0, 0.0],
                },
                "sketch_mode": "hybrid",
                "profile": [
                    {"eid": "c_left", "kind": "circle", "cx": 0.0, "cy": 0.0, "diameter": 0.012},
                    {"eid": "c_right", "kind": "circle", "cx": 0.12, "cy": 0.0, "diameter": 0.012},
                    {
                        "eid": "a_left",
                        "kind": "arc",
                        "cx": 0.0,
                        "cy": 0.0,
                        "x1": 0.0,
                        "y1": 0.015,
                        "x2": 0.0,
                        "y2": -0.015,
                        "dir": 1,
                    },
                    {
                        "eid": "a_right",
                        "kind": "arc",
                        "cx": 0.12,
                        "cy": 0.0,
                        "x1": 0.12,
                        "y1": -0.015,
                        "x2": 0.12,
                        "y2": 0.015,
                        "dir": 1,
                    },
                    {"eid": "l_top", "kind": "line", "x1": 0.0, "y1": 0.015, "x2": 0.12, "y2": 0.015},
                    {"eid": "l_bot", "kind": "line", "x1": 0.12, "y1": -0.015, "x2": 0.0, "y2": -0.015},
                    {
                        "eid": "axis_mid",
                        "kind": "line",
                        "x1": -0.02,
                        "y1": 0.0,
                        "x2": 0.14,
                        "y2": 0.0,
                        "construction": True,
                    },
                    {
                        "eid": "l_vert",
                        "kind": "line",
                        "x1": 0.0,
                        "y1": -0.015,
                        "x2": 0.0,
                        "y2": 0.015,
                        "construction": True,
                    },
                    {
                        "eid": "l_diag",
                        "kind": "line",
                        "x1": 0.0,
                        "y1": 0.0,
                        "x2": 0.01,
                        "y2": 0.01,
                        "construction": True,
                    },
                    {
                        "eid": "l_col",
                        "kind": "line",
                        "x1": 0.02,
                        "y1": 0.0,
                        "x2": 0.06,
                        "y2": 0.0,
                        "construction": True,
                    },
                ],
                "constraints": [
                    {
                        "type": "coincident",
                        "refs": [{"eid": "c_left", "point": "center"}, {"eid": "@origin", "point": "center"}],
                    },
                    {"type": "fix", "refs": [{"eid": "c_left", "point": "center"}]},
                    {"type": "concentric", "refs": [{"eid": "c_left"}, {"eid": "a_left"}]},
                    {"type": "concentric", "refs": [{"eid": "c_right"}, {"eid": "a_right"}]},
                    {
                        "type": "coincident",
                        "refs": [{"eid": "l_top", "point": "start"}, {"eid": "a_left", "point": "start"}],
                    },
                    {
                        "type": "coincident",
                        "refs": [{"eid": "l_top", "point": "end"}, {"eid": "a_right", "point": "end"}],
                    },
                    {"type": "tangent", "refs": [{"eid": "l_top"}, {"eid": "a_left"}]},
                    {"type": "tangent", "refs": [{"eid": "l_top"}, {"eid": "a_right"}]},
                    {"type": "equal_radius", "refs": [{"eid": "a_left"}, {"eid": "a_right"}]},
                    {"type": "equal_length", "refs": [{"eid": "l_top"}, {"eid": "l_bot"}]},
                    {"type": "parallel", "refs": [{"eid": "l_top"}, {"eid": "l_bot"}]},
                    {"type": "perpendicular", "refs": [{"eid": "l_top"}, {"eid": "l_vert"}]},
                    {"type": "collinear", "refs": [{"eid": "axis_mid"}, {"eid": "l_col"}]},
                    {"type": "horizontal", "refs": [{"eid": "axis_mid"}]},
                    {"type": "vertical", "refs": [{"eid": "l_vert"}]},
                    {
                        "type": "midpoint",
                        "refs": [{"eid": "c_left", "point": "center"}, {"eid": "l_vert"}],
                    },
                    {
                        "type": "point_on",
                        "refs": [{"eid": "c_right", "point": "center"}, {"eid": "axis_mid"}],
                    },
                    {
                        "type": "symmetric",
                        "refs": [
                            {"eid": "l_top", "point": "mid"},
                            {"eid": "l_bot", "point": "mid"},
                            {"eid": "axis_mid"},
                        ],
                    },
                ],
                "dimensions": [
                    {
                        "name": "D_hole_pitch",
                        "type": "horizontal_distance",
                        "value": 0.12,
                        "unit": "m",
                        "driving": True,
                        "refs": [
                            {"eid": "c_left", "point": "center"},
                            {"eid": "c_right", "point": "center"},
                        ],
                        "position": [0.06, -0.025],
                    },
                    {
                        "name": "D_pin_dia",
                        "type": "diameter",
                        "value": 0.012,
                        "unit": "m",
                        "driving": True,
                        "refs": [{"eid": "c_left"}],
                    },
                    {
                        "name": "D_outer_r",
                        "type": "radius",
                        "value": 0.015,
                        "unit": "m",
                        "driving": True,
                        "refs": [{"eid": "a_left"}],
                    },
                    {
                        "name": "D_arm_len",
                        "type": "length",
                        "value": 0.12,
                        "unit": "m",
                        "refs": [{"eid": "l_top"}],
                    },
                    {
                        "name": "D_arm_width",
                        "type": "line_distance",
                        "value": 0.03,
                        "unit": "m",
                        "refs": [{"eid": "l_top"}, {"eid": "l_bot"}],
                    },
                    {
                        "name": "D_center_dist",
                        "type": "distance",
                        "value": 0.12,
                        "unit": "m",
                        "refs": [
                            {"eid": "c_left", "point": "center"},
                            {"eid": "c_right", "point": "center"},
                        ],
                    },
                    {
                        "name": "D_vert_span",
                        "type": "vertical_distance",
                        "value": 0.03,
                        "unit": "m",
                        "refs": [
                            {"eid": "l_top", "point": "mid"},
                            {"eid": "l_bot", "point": "mid"},
                        ],
                    },
                    {
                        "name": "D_diag_angle",
                        "type": "angle",
                        "value": math.pi / 4.0,
                        "unit": "rad",
                        "refs": [{"eid": "axis_mid"}, {"eid": "l_diag"}],
                    },
                ],
                "intent_summary": {
                    "source_is_fully_defined": True,
                    "source_constraint_count": 18,
                    "source_dimension_count": 8,
                    "exported_constraint_count": 18,
                    "exported_dimension_count": 8,
                    "dropped_external_relations": 0,
                    "dropped_drift_constraints": 0,
                    "dropped_drift_dimensions": 0,
                },
            },
            {
                "id": "ext_arm",
                "type": "extrude",
                "sketch": "sk_arm_outer",
                "operation": "boss",
                "end": "blind",
                "depth": 0.008,
            },
        ],
    }


class TestPhase8SketchIntent(unittest.TestCase):
    def test_full_link_arm_sketch_intent_valid_cleanly(self) -> None:
        graph = _make_link_arm_graph()
        rep = cx.validate(graph, profile="1.4")
        self.assertTrue(rep.ok, f"errors={rep.errors} gaps={rep.gaps}")
        self.assertEqual(rep.errors, [])
        self.assertEqual(rep.gaps, [])
        self.assertEqual(rep.warnings, [])

    def test_stripping_intent_keeps_geometry_valid(self) -> None:
        graph = _make_link_arm_graph()
        sk = graph["nodes"][0]
        for key in ("sketch_mode", "constraints", "dimensions", "intent_summary"):
            sk.pop(key, None)
        for p in sk["profile"]:
            p.pop("eid", None)
        rep = cx.validate(graph, profile="1.4")
        self.assertTrue(rep.ok, f"errors={rep.errors} gaps={rep.gaps}")
        self.assertEqual(rep.warnings, [])

    def test_creo_feat235_dual_refs_and_tangent_role_compat(self) -> None:
        graph = {
            "schema_version": "crosscad-ir/1.4",
            "units": "meters",
            "source_cad": "creo",
            "extrude_direction_basis": "sketch_frame",
            "nodes": [
                {
                    "id": "sk1",
                    "type": "sketch",
                    "frame": {"origin": [0.0, 0.0, 0.0], "xdir": [1.0, 0.0, 0.0], "ydir": [0.0, 1.0, 0.0]},
                    "profile": [
                        {"eid": "e1", "kind": "circle", "cx": 0.02, "cy": 0.0, "diameter": 0.02},
                        {"eid": "e2", "kind": "line", "x1": 0.01, "y1": -0.02, "x2": 0.01, "y2": 0.02},
                    ],
                    "constraints": [
                        {
                            "type": "tangent",
                            "refs": [{"eid": "e1", "point": "left_tangent"}, {"eid": "e2", "point": "whole"}],
                            "entity_index1": 0,
                            "entity_index2": 1,
                        },
                        {
                            "type": "coincident",
                            "refs": [{"eid": "e1", "point": "left_tangent"}, {"eid": "e2", "point": "mid"}],
                            "entity_index1": 0,
                            "entity_index2": 1,
                        },
                    ],
                    "dimensions": [
                        {
                            "type": "diameter",
                            "value": 0.02,
                            "unit": "m",
                            "refs": [{"eid": "e1", "point": "whole"}],
                            "entity_index": 0,
                            "position": [0.025, 0.015],
                        }
                    ],
                },
                {
                    "id": "ext1",
                    "type": "extrude",
                    "sketch": "sk1",
                    "operation": "boss",
                    "end": "blind",
                    "depth": 0.01,
                },
            ],
        }
        rep = cx.validate(graph, profile="1.4")
        self.assertTrue(rep.ok, f"errors={rep.errors} gaps={rep.gaps}")

    def test_structural_negative_guards(self) -> None:
        # Duplicate eid
        g_dup = _make_link_arm_graph()
        g_dup["nodes"][0]["profile"][1]["eid"] = "c_left"
        codes_dup = {e["code"] for e in cx.validate(g_dup, profile="1.4").errors}
        self.assertIn("CROSSCAD_PROFILE_INVALID", codes_dup)

        # Dangling ref.eid
        g_dang = _make_link_arm_graph()
        g_dang["nodes"][0]["constraints"][0]["refs"][0]["eid"] = "nonexistent"
        codes_dang = {e["code"] for e in cx.validate(g_dang, profile="1.4").errors}
        self.assertIn("CROSSCAD_PROFILE_INVALID", codes_dang)

        # Conflicting entity_index1 vs refs[0].eid
        g_conf = _make_link_arm_graph()
        g_conf["nodes"][0]["constraints"][2]["entity_index1"] = 4
        codes_conf = {e["code"] for e in cx.validate(g_conf, profile="1.4").errors}
        self.assertIn("CROSSCAD_PROFILE_INVALID", codes_conf)

        # Wrong arity for symmetric
        g_arity = _make_link_arm_graph()
        g_arity["nodes"][0]["constraints"] = [
            {"type": "symmetric", "refs": [{"eid": "l_top"}, {"eid": "l_bot"}]}
        ]
        g_arity["nodes"][0].pop("intent_summary")
        codes_arity = {e["code"] for e in cx.validate(g_arity, profile="1.4").errors}
        self.assertIn("CROSSCAD_PROFILE_INVALID", codes_arity)

        # Unit mismatch (angle with "m")
        g_unit = _make_link_arm_graph()
        g_unit["nodes"][0]["dimensions"] = [
            {"type": "angle", "value": 0.5, "unit": "m", "refs": [{"eid": "axis_mid"}, {"eid": "l_diag"}]}
        ]
        g_unit["nodes"][0].pop("intent_summary")
        codes_unit = {e["code"] for e in cx.validate(g_unit, profile="1.4").errors}
        self.assertIn("CROSSCAD_PROFILE_INVALID", codes_unit)

    def test_sketch_intent_drift_detection(self) -> None:
        cases = [
            ("horizontal", [{"eid": "l_diag"}]),
            ("vertical", [{"eid": "l_diag"}]),
            ("coincident", [{"eid": "c_left", "point": "center"}, {"eid": "c_right", "point": "center"}]),
            ("concentric", [{"eid": "c_left"}, {"eid": "c_right"}]),
            ("parallel", [{"eid": "axis_mid"}, {"eid": "l_diag"}]),
            ("perpendicular", [{"eid": "axis_mid"}, {"eid": "l_diag"}]),
            ("tangent", [{"eid": "axis_mid"}, {"eid": "a_left"}]),
            (
                "symmetric",
                [{"eid": "l_top", "point": "start"}, {"eid": "l_bot", "point": "start"}, {"eid": "axis_mid"}],
            ),
        ]
        for ctype, refs in cases:
            g = _make_link_arm_graph()
            g["nodes"][0]["constraints"] = [{"type": ctype, "refs": refs}]
            g["nodes"][0].pop("intent_summary")
            codes = {e["code"] for e in cx.validate(g, profile="1.4").errors}
            self.assertIn("SKETCH_INTENT_DRIFT", codes, f"Expected drift error for {ctype}")

        dim_cases = [
            {"type": "length", "value": 0.99, "unit": "m", "refs": [{"eid": "l_top"}]},
            {"type": "radius", "value": 0.05, "unit": "m", "refs": [{"eid": "a_left"}]},
            {"type": "diameter", "value": 0.05, "unit": "m", "refs": [{"eid": "c_left"}]},
            {
                "type": "distance",
                "value": 0.25,
                "unit": "m",
                "refs": [{"eid": "c_left", "point": "center"}, {"eid": "c_right", "point": "center"}],
            },
            {
                "type": "horizontal_distance",
                "value": 0.13,
                "unit": "m",
                "refs": [{"eid": "c_left", "point": "center"}, {"eid": "c_right", "point": "center"}],
            },
            {"type": "angle", "value": 1.0, "unit": "rad", "refs": [{"eid": "axis_mid"}, {"eid": "l_diag"}]},
        ]
        for dim in dim_cases:
            g = _make_link_arm_graph()
            g["nodes"][0]["dimensions"] = [dim]
            g["nodes"][0].pop("intent_summary")
            codes = {e["code"] for e in cx.validate(g, profile="1.4").errors}
            self.assertIn("SKETCH_INTENT_DRIFT", codes, f"Expected drift error for {dim['type']}")

    def test_sketch_intent_unexported_warning(self) -> None:
        g = _make_link_arm_graph()
        g["nodes"][0]["constraints"] = []
        g["nodes"][0]["dimensions"] = []
        g["nodes"][0]["intent_summary"] = {
            "source_is_fully_defined": True,
            "source_constraint_count": 10,
            "source_dimension_count": 4,
            "exported_constraint_count": 0,
            "exported_dimension_count": 0,
            "dropped_external_relations": 0,
            "dropped_drift_constraints": 0,
            "dropped_drift_dimensions": 0,
        }
        rep = cx.validate(g, profile="1.4")
        self.assertTrue(rep.ok)
        self.assertIn("SKETCH_INTENT_UNEXPORTED", {w["code"] for w in rep.warnings})

    def test_verify_export_and_cli_modes(self) -> None:
        g = _make_link_arm_graph()
        res_ok = cx.verify_export(
            g,
            profile="1.4",
            source_summary={"source_roots": ["Body"], "exported_roots": ["Body"]},
            strict_intent=True,
        )
        self.assertTrue(res_ok["ok"])
        self.assertEqual(res_ok["code"], "OK")
        self.assertEqual(res_ok["intent_audit"]["constraints_exported"], 18)
        self.assertEqual(res_ok["intent_audit"]["dimensions_exported"], 8)

        # Incomplete root coverage
        res_cov = cx.verify_export(
            g,
            profile="1.4",
            source_summary={"source_roots": ["Body", "ExtraPart"], "exported_roots": ["Body"]},
        )
        self.assertFalse(res_cov["ok"])
        self.assertEqual(res_cov["code"], "EXPORT_INCOMPLETE_ROOT_COVERAGE")

        # L0 invalid
        g_bad = _make_link_arm_graph()
        g_bad["nodes"][0]["dimensions"][0]["value"] = 0.2
        res_bad = cx.verify_export(g_bad, profile="1.4")
        self.assertFalse(res_bad["ok"])
        self.assertEqual(res_bad["code"], "L0_EXPORT_INVALID:SKETCH_INTENT_DRIFT")

        # Silent intent loss under strict_intent
        g_sil = _make_link_arm_graph()
        g_sil["nodes"][0]["dimensions"] = []
        g_sil["nodes"][0]["intent_summary"]["exported_dimension_count"] = 0
        res_sil = cx.verify_export(g_sil, profile="1.4", strict_intent=True)
        self.assertFalse(res_sil["ok"])
        self.assertEqual(res_sil["code"], "EXPORT_SILENT_INTENT_LOSS")

        # Baseline mismatch
        bl_exp = {
            "units": "meters",
            "density_kg_m3": 1000.0,
            "volume_m3": 1.0e-5,
            "surface_area_m2": 5.0e-3,
            "center_of_mass_m": [0.0, 0.0, 0.0],
            "tight_bbox_m": {"min": [0.0, 0.0, 0.0], "max": [0.1, 0.03, 0.008]},
            "bbox_is_conservative": False,
        }
        bl_act = copy.deepcopy(bl_exp)
        bl_act["volume_m3"] = 2.0e-5
        res_bl = cx.verify_export(g, profile="1.4", expected_baseline=bl_exp, rebuilt_baseline=bl_act)
        self.assertFalse(res_bl["ok"])
        self.assertEqual(res_bl["code"], "EXPORT_BASELINE_MISMATCH")

        # CLI single file & package dir
        with tempfile.TemporaryDirectory() as td:
            pkg = Path(td) / "pkg"
            parts = pkg / "parts"
            parts.mkdir(parents=True)
            ir_path = parts / "arm.ir.json"
            ir_path.write_text(json.dumps(g, indent=2) + "\n", encoding="utf-8")
            self.assertEqual(cli_main(["export-verify", str(ir_path), "--profile", "1.4", "--strict-intent"]), 0)
            self.assertEqual(cli_main(["export-verify", str(pkg), "--profile", "1.4", "--strict-intent"]), 0)

    def test_evidence_and_trial_design_intent_metrics_schema(self) -> None:
        ev_schema = Draft202012Validator(load_schema("crosscad-evidence.schema.json"))
        ev = {
            "evidence_schema": "crosscad-evidence/1",
            "fixture": "arm",
            "fixture_sha256": "0" * 64,
            "link": {"source_cad": "solidworks", "target_cad": "creo"},
            "target": {"cad_version": "Creo 10", "server": "MCP_CREO_MechDog 0.145.0", "crosscad_ir_package": "1.4.2"},
            "level": "L3",
            "verify_mode": "final_reload",
            "transfer_tier": "feature",
            "result": "PASS_CORE_STRICT",
            "metrics": {"volume_rel": 0.0},
            "design_intent_metrics": {
                "sketches_total": 19,
                "fully_defined_sketches": 18,
                "constraints_source": 120,
                "constraints_exported": 115,
                "constraints_retained": 112,
                "constraints_rolled_back": 3,
                "dimensions_source": 44,
                "dimensions_exported": 44,
                "dimensions_retained": 43,
                "dimensions_rolled_back": 1,
                "dropped_external_relations": 5,
            },
            "run_at": "2027-01-01T00:00:00Z",
            "operator": "test",
        }
        self.assertEqual(list(ev_schema.iter_errors(ev)), [])

        tr_schema = Draft202012Validator(load_schema("crosscad-edit-trial.schema.json"))
        sample_path = sorted((REPO_ROOT / "trials").rglob("*.trial.json"))[0]
        sample_trial = json.loads(sample_path.read_text(encoding="utf-8"))
        sample_trial["design_intent_metrics"] = ev["design_intent_metrics"]
        self.assertEqual(list(tr_schema.iter_errors(sample_trial)), [])

    def test_phase8_task_card_hygiene(self) -> None:
        self.assertTrue(TASK_CARD.is_file())
        raw = TASK_CARD.read_bytes()
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
        self.assertNotIn(b"\r\n", raw)
        text = raw.decode("utf-8")
        self.assertNotIn("\ufffd", text)
        self.assertNotIn("夹具", text)


if __name__ == "__main__":
    unittest.main()
