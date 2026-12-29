"""Profile 1.3 (RFC-001 frozen) contract regression & normalization tests (MIT)."""

from __future__ import annotations

import json
import math
import unittest
from copy import deepcopy
from pathlib import Path

from jsonschema import Draft202012Validator

from crosscad_ir import normalize, profiles, validate

REPO_ROOT = Path(__file__).resolve().parents[1]


class TestProfile13(unittest.TestCase):
    def setUp(self) -> None:
        self.draft_graph = json.loads(
            (REPO_ROOT / "conformance/valid/core/draft_neutral_block.json").read_text(encoding="utf-8")
        )
        self.rib_diag_graph = json.loads(
            (REPO_ROOT / "conformance/valid/core/rib_parallel_diagonal.json").read_text(encoding="utf-8")
        )
        self.rib_norm_graph = json.loads(
            (REPO_ROOT / "conformance/valid/core/rib_normal_single_side.json").read_text(encoding="utf-8")
        )
        self.flange_graph = json.loads(
            (REPO_ROOT / "conformance/valid/core/sheet_metal_edge_flange_v13.json").read_text(encoding="utf-8")
        )
        self.sf_off_graph = json.loads(
            (REPO_ROOT / "conformance/valid/core/surface_offset_open_v13.json").read_text(encoding="utf-8")
        )

    def test_profile_13_metadata_and_non_breaking_diff(self) -> None:
        self.assertIn("1.3", profiles.PROFILES_SUPPORTED)
        p12 = profiles.load("1.2")
        p13 = profiles.load("1.3")
        self.assertEqual(p13["profile_version"], "1.3.0")
        self.assertEqual(p13["schema_version"], "crosscad-ir/1.3")
        self.assertEqual(p13["status"], "frozen")
        self.assertEqual(p13["node_count"], 39)
        self.assertEqual(len(p13["by_type"]), 39)
        self.assertEqual(set(p13["by_type"]) - set(p12["by_type"]), {"draft"})
        diff = profiles.diff_profile_dicts(p12, p13)
        # Frozen 1.2 -> 1.3 draft has zero wire-breaking changes; the only set-diff items on
        # required_fields are the 3 documented errata alignments (revolve.operation was already
        # required by schema since 1.0; fillet/chamfer topology keys were already forbidden).
        self.assertEqual(
            diff["breaking"],
            [
                "Node 'chamfer' added required_field 'edges'",
                "Node 'fillet' added required_field 'edges|face_sets'",
                "Node 'revolve' added required_field 'operation'",
            ],
        )
        self.assertIn("Added node_type 'draft'", diff["non_breaking"])

    def test_profile_13_contract_errata_alignment(self) -> None:
        from crosscad_ir.validate import FORBIDDEN_TOPOLOGY_KEYS

        p13 = profiles.load("1.3")
        by_type = p13["by_type"]
        schema = Draft202012Validator(profiles.load_schema())

        # 1. revolve requires operation (aligned with schema)
        self.assertIn("operation", by_type["revolve"]["required_fields"])
        shaft = json.loads(
            (REPO_ROOT / "handoff/creo/creo_revolved_flanged_shaft/model.ir.json").read_text(encoding="utf-8")
        )
        next(n for n in shaft["nodes"] if n["type"] == "revolve").pop("operation")
        self.assertFalse(validate(shaft).ok)

        # 2. Zero forbidden Layer 1 topology keys anywhere in profile-1.3.0 required_fields
        for nt, spec in by_type.items():
            for rf in spec["required_fields"]:
                for bad_key in FORBIDDEN_TOPOLOGY_KEYS:
                    self.assertNotIn(bad_key, rf, f"profile-1.3.0 {nt}.required_fields leaked forbidden key {bad_key}")
        self.assertIn("edges|face_sets", by_type["fillet"]["required_fields"])
        self.assertIn("edges", by_type["chamfer"]["required_fields"])
        for ntype, bad_key, bad_val in (
            ("fillet", "edge_indices", [0]),
            ("fillet", "select_all_edges", True),
            ("chamfer", "edge_conditions", {"near": [0.01, 0.01, 0.01]}),
        ):
            with self.subTest(ntype=ntype, bad_key=bad_key):
                g_bad = {
                    "schema_version": "crosscad-ir/1.3",
                    "units": "meters",
                    "extrude_direction_basis": "sketch_frame",
                    "nodes": [
                        {"id": "b1", "type": "box", "width": 0.04, "depth": 0.04, "height": 0.02},
                        {"id": "f1", "type": ntype, ("radius" if ntype == "fillet" else "distance"): 0.002, bad_key: bad_val},
                    ],
                }
                rep = validate(g_bad)
                self.assertFalse(rep.ok)
                self.assertIn("TOPOLOGY_INDEX_IN_EXCHANGE", {e["code"] for e in rep.errors})

        # 3. surface_revolve.axis: legacy 1.1 fixture stays valid; 1.3 requires explicit non-degenerate 2D axis
        rev11 = json.loads(
            (REPO_ROOT / "conformance/valid/core/surface_1_1_revolve.json").read_text(encoding="utf-8")
        )
        self.assertTrue(validate(rev11).ok)
        self.assertTrue(schema.is_valid(rev11))

        rev13_no_axis = deepcopy(rev11)
        rev13_no_axis["schema_version"] = "crosscad-ir/1.3"
        rep_no_axis = validate(rev13_no_axis)
        self.assertFalse(rep_no_axis.ok)
        self.assertIn("CROSSCAD_PROFILE_INVALID", {e["code"] for e in rep_no_axis.errors})
        self.assertFalse(schema.is_valid(rev13_no_axis))

        rev13_ok = deepcopy(rev13_no_axis)
        rev13_ok["nodes"][-1]["axis"] = {"x1": 0.0, "y1": 0.0, "x2": 0.0, "y2": 0.04}
        self.assertTrue(validate(rev13_ok).ok)
        self.assertTrue(schema.is_valid(rev13_ok))

        rev13_degen = deepcopy(rev13_ok)
        rev13_degen["nodes"][-1]["axis"] = {"x1": 0.0, "y1": 0.0, "x2": 0.0, "y2": 0.0}
        rep_degen = validate(rev13_degen)
        self.assertFalse(rep_degen.ok)
        self.assertIn("CROSSCAD_PROFILE_INVALID", {e["code"] for e in rep_degen.errors})

        # 4. thicken notes reflect calibrated D6 (2T) semantics
        thicken_notes = by_type["thicken"]["notes"]
        self.assertIn("D6 calibrated", thicken_notes)
        self.assertIn("2T", thicken_notes)
        self.assertNotIn("pending", thicken_notes.lower())

        # 5. mate tier/notes distinguish 8 verified mate_types vs approximated width vs GAP-v1 gear
        mate_spec = by_type["mate"]
        self.assertEqual(mate_spec["tier"], "Core")
        self.assertEqual(mate_spec["secondary_tier"], "Ext/GAP-v1")
        for mtype in ("lock", "concentric", "coincident", "distance", "parallel", "perpendicular", "tangent", "angle"):
            self.assertIn(mtype, mate_spec["notes"])
        self.assertIn("MATE_MAPPING.md", mate_spec["notes"])
        self.assertIn("gear remains GAP-v1", mate_spec["notes"])
        self.assertNotIn("D8 alignment calibration pending", mate_spec["notes"])

    def test_draft_version_gate(self) -> None:
        self.assertTrue(validate(self.draft_graph).ok)
        schema = Draft202012Validator(profiles.load_schema())
        for version in ("1.0", "1.1", "1.2"):
            with self.subTest(version=version):
                rep = validate(self.draft_graph, profile=version)
                unknown = {e["node_id"] for e in rep.errors if e["code"] == "UNKNOWN_NODE_TYPE"}
                self.assertEqual(unknown, {"draft_1"})
                legacy = dict(self.draft_graph, schema_version="crosscad-ir/" + version)
                self.assertFalse(schema.is_valid(legacy))

    def test_draft_neutral_plane_variants_and_guards(self) -> None:
        # Offset datum neutral plane
        g_off = deepcopy(self.draft_graph)
        g_off["nodes"][1]["neutral_plane"] = {"datum": "front", "offset": 0.015}
        self.assertTrue(validate(g_off).ok)

        # Planar BRep face anchor neutral plane
        g_face = deepcopy(self.draft_graph)
        g_face["nodes"][1]["neutral_plane"] = {
            "kind": "plane",
            "near": [0.0, 0.0, 0.03],
            "dir": [0.0, 0.0, 1.0],
        }
        self.assertTrue(validate(g_face).ok)

        # Zero anchor on neutral_plane without origin_anchor_verified rejected
        g_zero_np = deepcopy(self.draft_graph)
        g_zero_np["nodes"][1]["neutral_plane"] = {"kind": "plane", "near": [0.0, 0.0, 0.0]}
        self.assertIn("FAKE_ZERO_ANCHOR", {e["code"] for e in validate(g_zero_np).errors})

        # Verified origin planar face anchor accepted
        g_zero_np["nodes"][1]["neutral_plane"]["origin_anchor_verified"] = True
        self.assertTrue(validate(g_zero_np).ok)

        # Bad draft parameters rejected
        for patch in (
            {"angle": 0.0},
            {"angle": -0.05},
            {"angle": math.pi / 2.0},
            {"pull_direction": [0.0, 0.0, 2.0]},
            {"pull_direction": [0.0, 0.0, 0.0]},
            {"faces": []},
            {"neutral_plane": {"datum": "front", "near": [0.0, 0.0, 0.03]}},
            {"neutral_plane": {"datum": "invalid_datum"}},
            {"neutral_plane": {"kind": "cylinder", "near": [0.02, 0.0, 0.015]}},
        ):
            with self.subTest(patch=patch):
                bad = deepcopy(self.draft_graph)
                bad["nodes"][1].update(patch)
                self.assertFalse(validate(bad).ok)

        # Topology index forbidden inside draft.faces and neutral_plane
        g_topo = deepcopy(self.draft_graph)
        g_topo["nodes"][1]["faces"][0]["face_index"] = 3
        self.assertIn("TOPOLOGY_INDEX_IN_EXCHANGE", {e["code"] for e in validate(g_topo).errors})

    def test_rib_v13_dual_modes_and_vector_guards(self) -> None:
        # Both positive fixtures pass
        self.assertTrue(validate(self.rib_diag_graph).ok)
        self.assertTrue(validate(self.rib_norm_graph).ok)

        # parallel_to_sketch with single-side thickness_side + agreeing thickness_direction
        g_p_s1 = deepcopy(self.rib_diag_graph)
        g_p_s1["nodes"][-1]["thickness_side"] = "side1"
        # sk_rib normal = [1,0,0] x [0,0,1] = [0,-1,0]
        g_p_s1["nodes"][-1]["thickness_direction"] = [0.0, -1.0, 0.0]
        self.assertTrue(validate(g_p_s1).ok)

        # parallel_to_sketch with disagreeing thickness_direction rejected
        g_p_bad_td = deepcopy(g_p_s1)
        g_p_bad_td["nodes"][-1]["thickness_direction"] = [0.0, 1.0, 0.0]
        self.assertFalse(validate(g_p_bad_td).ok)

        # normal_to_sketch single-side accepts BOTH side1 and side2 with direct thickness_direction (no double negation)
        g_n_s2 = deepcopy(self.rib_norm_graph)
        g_n_s2["nodes"][-1]["thickness_side"] = "side2"
        g_n_s2["nodes"][-1]["thickness_direction"] = [-1.0, 0.0, 0.0]
        self.assertTrue(validate(g_n_s2).ok)

        # Invalid rib mutations in 1.3
        for base, mutate in (
            (self.rib_diag_graph, lambda n: n.pop("direction")),
            (self.rib_diag_graph, lambda n: n.update(mode="from_side")),
            (self.rib_diag_graph, lambda n: n.update(flip_material=False)),
            (self.rib_diag_graph, lambda n: n.pop("material_direction")),
            # Out-of-plane material_direction for parallel_to_sketch (sketch_normal is [0,-1,0])
            (self.rib_diag_graph, lambda n: n.update(material_direction=[0.0, -1.0, 0.0])),
            (self.rib_diag_graph, lambda n: n.update(thickness_direction=[0.0, -1.0, 0.0])),  # forbidden with both
            (self.rib_norm_graph, lambda n: n.pop("thickness_direction")),
            # Out-of-plane thickness_direction for normal_to_sketch (sketch_normal is [0,0,1])
            (self.rib_norm_graph, lambda n: n.update(thickness_direction=[0.0, 0.0, 1.0])),
            # Non-collinear material_direction for normal_to_sketch
            (self.rib_norm_graph, lambda n: n.update(material_direction=[1.0, 0.0, 0.0])),
            # Contradictory symmetric=True + thickness_side='side1'
            (self.rib_norm_graph, lambda n: n.update(symmetric=True)),
        ):
            with self.subTest(base=base["nodes"][-1]["id"]):
                bad = deepcopy(base)
                mutate(bad["nodes"][-1])
                self.assertFalse(validate(bad).ok)

        # Legacy 1.2 rib without 'direction' stays 100% backward-compatible
        legacy_rib = deepcopy(self.rib_norm_graph)
        legacy_rib["schema_version"] = "crosscad-ir/1.2"
        legacy_rib["profile_version"] = "1.2.0"
        rib = legacy_rib["nodes"][-1]
        for k in ("direction", "thickness_side", "material_direction", "thickness_direction"):
            rib.pop(k, None)
        rib["symmetric"] = True
        self.assertTrue(validate(legacy_rib).ok)

    def test_sheet_metal_and_surface_offset_v13(self) -> None:
        self.assertTrue(validate(self.flange_graph).ok)
        for bpos in ("material_inside", "material_outside", "bend_outside"):
            g = deepcopy(self.flange_graph)
            g["nodes"][-1]["bend_position"] = bpos
            self.assertTrue(validate(g).ok)
        g_bad_bp = deepcopy(self.flange_graph)
        g_bad_bp["nodes"][-1]["bend_position"] = "unknown_pos"
        self.assertIn("INVALID_ENUM", {e["code"] for e in validate(g_bad_bp).errors})

        self.assertTrue(validate(self.sf_off_graph).ok)
        g_closed = deepcopy(self.sf_off_graph)
        g_closed["nodes"][-1]["closed"] = True
        self.assertFalse(validate(g_closed).ok)

    def test_v13_transparent_normalizations(self) -> None:
        # 1. Negative draft angle -> flips pull_direction and uses positive angle
        g_neg = deepcopy(self.draft_graph)
        g_neg["nodes"][1]["angle"] = -0.0872664626
        out_d, applied_d = normalize(g_neg, target_profile="1.3")
        self.assertIn("draft.negative_angle_to_pull_direction", {a["rule"] for a in applied_d})
        self.assertEqual(out_d["nodes"][1]["pull_direction"], [0.0, 0.0, -1.0])
        self.assertAlmostEqual(out_d["nodes"][1]["angle"], 0.0872664626, places=10)
        self.assertTrue(validate(out_d).ok)

        # 2. Legacy 1.2 rib with symmetric=True and SW flip_material=False -> clean 1.3 rib
        g_leg = deepcopy(self.rib_norm_graph)
        g_leg["schema_version"] = "crosscad-ir/1.2"
        g_leg["profile_version"] = "1.2.0"
        g_leg["source_cad"] = "solidworks"
        rib = g_leg["nodes"][-1]
        for k in ("direction", "thickness_side", "material_direction", "thickness_direction"):
            rib.pop(k, None)
        rib["symmetric"] = True
        rib["flip_material"] = False
        out_r, applied_r = normalize(g_leg, target_profile="1.3")
        rules = {a["rule"] for a in applied_r}
        self.assertIn("schema.target_profile_upgrade", rules)
        self.assertIn("rib.symmetric_to_thickness_side", rules)
        self.assertIn("rib.default_direction_for_v13", rules)
        self.assertIn("rib.flip_material_to_material_direction", rules)
        self.assertEqual(out_r["schema_version"], "crosscad-ir/1.3")
        self.assertEqual(out_r["nodes"][-1]["direction"], "normal_to_sketch")
        self.assertEqual(out_r["nodes"][-1]["thickness_side"], "both")
        self.assertEqual(out_r["nodes"][-1]["material_direction"], [0.0, 0.0, -1.0])
        self.assertTrue(validate(out_r).ok)

    def test_node_anchor_unresolved_and_extrude_end_condition_guards(self) -> None:
        schema = Draft202012Validator(profiles.load_schema())
        plate = json.loads(
            (REPO_ROOT / "handoff/catia/catia_plate_with_hole_fillet/model.ir.json").read_text(encoding="utf-8")
        )
        self.assertTrue(validate(plate).ok)

        # 1. Node-level anchor_unresolved=True must fail with ANCHOR_UNRESOLVED gap on all versions
        for target_id in ("pad_1", "pkt_2"):
            with self.subTest(node_id=target_id):
                g_unres = deepcopy(plate)
                next(n for n in g_unres["nodes"] if n["id"] == target_id)["anchor_unresolved"] = True
                rep = validate(g_unres)
                self.assertFalse(rep.ok)
                self.assertIn("ANCHOR_UNRESOLVED", {g["code"] for g in rep.gaps})

        g_v13_unres = deepcopy(self.draft_graph)
        g_v13_unres["nodes"][1]["anchor_unresolved"] = True
        rep_v13 = validate(g_v13_unres)
        self.assertFalse(rep_v13.ok)
        self.assertIn("ANCHOR_UNRESOLVED", {g["code"] for g in rep_v13.gaps})

        # 2. Nested §5.4 anchor paths must trigger ANCHOR_UNRESOLVED
        nested_cases = [
            (
                "shell.remove_faces",
                {
                    "schema_version": "crosscad-ir/1.2",
                    "units": "meters",
                    "extrude_direction_basis": "sketch_frame",
                    "nodes": [
                        {"id": "b1", "type": "box", "width": 0.04, "depth": 0.04, "height": 0.02},
                        {"id": "sh1", "type": "shell", "thickness": 0.002, "remove_faces": [{"near": [0.0, 0.0, 0.02], "anchor_unresolved": True}]},
                    ],
                },
            ),
            (
                "fillet.face_sets",
                {
                    "schema_version": "crosscad-ir/1.2",
                    "units": "meters",
                    "extrude_direction_basis": "sketch_frame",
                    "nodes": [
                        {"id": "b1", "type": "box", "width": 0.04, "depth": 0.04, "height": 0.02},
                        {"id": "f1", "type": "fillet", "radius": 0.002, "face_sets": [[{"near": [0.02, 0.0, 0.01], "anchor_unresolved": True}]]},
                    ],
                },
            ),
            (
                "extrude.region_anchors",
                {
                    "schema_version": "crosscad-ir/1.2",
                    "units": "meters",
                    "extrude_direction_basis": "sketch_frame",
                    "nodes": [
                        {
                            "id": "s1",
                            "type": "sketch",
                            "frame": {"origin": [0.0, 0.0, 0.0], "xdir": [1.0, 0.0, 0.0], "ydir": [0.0, 1.0, 0.0]},
                            "profile": [{"kind": "rectangle", "cx": 0.0, "cy": 0.0, "width": 0.04, "height": 0.04}],
                        },
                        {
                            "id": "e1",
                            "type": "extrude",
                            "sketch": "s1",
                            "operation": "boss",
                            "end": "blind",
                            "depth": 0.01,
                            "region_anchors": [{"center": [0.0, 0.0, 0.0], "anchor_unresolved": True}],
                        },
                    ],
                },
            ),
            (
                "extrude.up_to.face",
                {
                    "schema_version": "crosscad-ir/1.2",
                    "units": "meters",
                    "extrude_direction_basis": "sketch_frame",
                    "nodes": [
                        {
                            "id": "s1",
                            "type": "sketch",
                            "frame": {"origin": [0.0, 0.0, 0.0], "xdir": [1.0, 0.0, 0.0], "ydir": [0.0, 1.0, 0.0]},
                            "profile": [{"kind": "rectangle", "cx": 0.0, "cy": 0.0, "width": 0.04, "height": 0.04}],
                        },
                        {
                            "id": "e1",
                            "type": "extrude",
                            "sketch": "s1",
                            "operation": "boss",
                            "end": "up_to_surface",
                            "up_to": {"face": {"near": [0.0, 0.0, 0.02], "anchor_unresolved": True}},
                        },
                    ],
                },
            ),
            (
                "sketch.ref.face",
                {
                    "schema_version": "crosscad-ir/1.2",
                    "units": "meters",
                    "extrude_direction_basis": "sketch_frame",
                    "nodes": [
                        {
                            "id": "s1",
                            "type": "sketch",
                            "ref": {"face": {"near": [0.0, 0.0, 0.02], "anchor_unresolved": True}},
                            "frame": {"origin": [0.0, 0.0, 0.02], "xdir": [1.0, 0.0, 0.0], "ydir": [0.0, 1.0, 0.0]},
                            "profile": [{"kind": "rectangle", "cx": 0.0, "cy": 0.0, "width": 0.04, "height": 0.04}],
                        },
                    ],
                },
            ),
            (
                "mirror.plane.face",
                {
                    "schema_version": "crosscad-ir/1.2",
                    "units": "meters",
                    "extrude_direction_basis": "sketch_frame",
                    "nodes": [
                        {"id": "b1", "type": "box", "width": 0.04, "depth": 0.04, "height": 0.02},
                        {"id": "m1", "type": "mirror", "features": ["b1"], "plane": {"face": {"near": [0.02, 0.0, 0.01], "anchor_unresolved": True}}},
                    ],
                },
            ),
            (
                "mate.sides.anchor",
                {
                    "schema_version": "crosscad-ir/1.2",
                    "units": "meters",
                    "extrude_direction_basis": "sketch_frame",
                    "document_type": "assembly",
                    "nodes": [
                        {
                            "id": "c1",
                            "type": "component",
                            "source": {"part": "parts/a.ir.json"},
                            "transform": [1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1],
                        },
                        {
                            "id": "mt1",
                            "type": "mate",
                            "mate_type": "coincident",
                            "sides": [{"component": "c1", "kind": "face", "anchor": {"near": [0.0, 0.0, 0.02], "anchor_unresolved": True}}],
                        },
                    ],
                },
            ),
        ]
        for label, g_nested in nested_cases:
            with self.subTest(anchor_path=label):
                rep_n = validate(g_nested)
                self.assertFalse(rep_n.ok)
                self.assertIn("ANCHOR_UNRESOLVED", {g["code"] for g in rep_n.gaps})

        # 3. extrude.end vs legacy extrude.end_condition checks
        g_alias_ok = deepcopy(plate)
        cut = next(n for n in g_alias_ok["nodes"] if n["id"] == "pkt_2")
        cut["end_condition"] = cut.pop("end")
        self.assertTrue(validate(g_alias_ok).ok)
        self.assertTrue(schema.is_valid(g_alias_ok))

        # Invalid enum on legacy end_condition must fail in both validate() and schema
        g_bad_ec = deepcopy(plate)
        cut_bad = next(n for n in g_bad_ec["nodes"] if n["id"] == "pkt_2")
        cut_bad.pop("end")
        cut_bad["end_condition"] = "unknown_limit"
        rep_bad = validate(g_bad_ec)
        self.assertFalse(rep_bad.ok)
        self.assertIn("INVALID_ENUM", {e["code"] for e in rep_bad.errors})
        self.assertFalse(schema.is_valid(g_bad_ec))

        # Conflicting end and end_condition must fail and refuse to rewrite
        g_conflict = deepcopy(plate)
        cut_conf = next(n for n in g_conflict["nodes"] if n["id"] == "pkt_2")
        cut_conf.update(end_condition="blind", depth=0.01)
        rep_conf = validate(g_conflict)
        self.assertFalse(rep_conf.ok)
        self.assertIn("CROSSCAD_PROFILE_INVALID", {e["code"] for e in rep_conf.errors})
        out_conf, applied_conf = normalize(g_conflict)
        self.assertNotIn("extrude.end_condition_to_end", {a["rule"] for a in applied_conf})
        cut_after_conf = next(n for n in out_conf["nodes"] if n["id"] == "pkt_2")
        self.assertEqual(cut_after_conf["end"], "through_all")
        self.assertEqual(cut_after_conf["end_condition"], "blind")
        self.assertFalse(validate(out_conf).ok)

        # Identical dual keys deduplicate cleanly via normalize()
        g_same = deepcopy(plate)
        cut_same = next(n for n in g_same["nodes"] if n["id"] == "pkt_2")
        cut_same["end_condition"] = "through_all"
        out_same, applied_same = normalize(g_same)
        self.assertIn("extrude.end_condition_to_end", {a["rule"] for a in applied_same})
        self.assertNotIn("end_condition", next(n for n in out_same["nodes"] if n["id"] == "pkt_2"))
        self.assertTrue(validate(out_same).ok)

        # Profile 1.3 forbids end_condition in both validate() and schema; normalize --target 1.3 upgrades cleanly
        g_v13_ec = deepcopy(g_alias_ok)
        g_v13_ec["schema_version"] = "crosscad-ir/1.3"
        g_v13_ec["extrude_direction_basis"] = "sketch_frame"
        rep_v13_ec = validate(g_v13_ec)
        self.assertFalse(rep_v13_ec.ok)
        self.assertIn("CROSSCAD_PROFILE_INVALID", {e["code"] for e in rep_v13_ec.errors})
        self.assertFalse(schema.is_valid(g_v13_ec))

        out_v13, applied_v13 = normalize(g_alias_ok, target_profile="1.3")
        self.assertIn("extrude.end_condition_to_end", {a["rule"] for a in applied_v13})
        self.assertNotIn("end_condition", next(n for n in out_v13["nodes"] if n["id"] == "pkt_2"))
        self.assertEqual(next(n for n in out_v13["nodes"] if n["id"] == "pkt_2")["end"], "through_all")
        self.assertTrue(validate(out_v13).ok)


if __name__ == "__main__":
    unittest.main()
