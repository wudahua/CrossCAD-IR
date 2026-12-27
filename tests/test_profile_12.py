"""Pre-03 Profile 1.2 contract regression cases (MIT)."""

import json
import unittest
from copy import deepcopy
from pathlib import Path

from jsonschema import Draft202012Validator

from crosscad_ir import profiles, validate


class TestProfile12(unittest.TestCase):
    def setUp(self) -> None:
        path = Path(__file__).parents[1] / "conformance/valid/core/surface_cut_var_fillet.json"
        self.graph = json.loads(path.read_text(encoding="utf-8"))

    def test_version_gate(self) -> None:
        self.assertTrue(validate(self.graph).ok)
        schema = Draft202012Validator(profiles.load_schema())
        for version in ("1.0", "1.1"):
            with self.subTest(version=version):
                report = validate(self.graph, profile=version)
                unknown = {e["node_id"] for e in report.errors if e["code"] == "UNKNOWN_NODE_TYPE"}
                self.assertEqual(unknown, {"cut", "blend"})
                legacy = dict(self.graph, schema_version="crosscad-ir/" + version)
                self.assertFalse(schema.is_valid(legacy))

    def test_bad_cut(self) -> None:
        for fields in (
            {"surface": "cut"}, {"surface": "unknown"}, {"surface": "block"},
            {"surface": []}, {"flip_side": 1}, {"side": "up"},
        ):
            with self.subTest(fields=fields):
                graph = deepcopy(self.graph)
                graph["nodes"][-2].update(fields)
                self.assertFalse(validate(graph).ok)

    def test_ambiguous_body_source(self) -> None:
        for kind in ("mirror_body", "move_copy_body"):
            with self.subTest(kind=kind):
                graph = deepcopy(self.graph)
                graph["nodes"].insert(-2, {"id": "copy", "type": kind, "bodies": ["block"]})
                graph["nodes"][-2]["surface"] = "copy"
                errors = validate(graph).errors
                self.assertIn("$.nodes[4].surface", {e["path"] for e in errors})

    def test_radius_forms(self) -> None:
        blend = self.graph["nodes"][-1]
        blend["radii"] = blend.pop("control_points")
        blend["radii"][0] = {"point": [0.04, 0.03, 0], "radius": 0.001}
        self.assertTrue(validate(self.graph).ok)
        del blend["radii"]
        self.assertFalse(validate(self.graph).ok)
        blend.update(start_radius=0.001, end_radius=0.002)
        self.assertTrue(validate(self.graph).ok)
        blend["start_radius"] = 0
        self.assertFalse(validate(self.graph).ok)
        blend["start_radius"] = 0.001
        del blend["edges"]
        self.assertFalse(validate(self.graph).ok)

    def test_bad_control(self) -> None:
        for control in (
            {}, {"radius": 1}, {"radius": 0, "ratio": 0}, {"radius": -1, "ratio": 1},
            {"radius": 1, "ratio": -0.1}, {"radius": 1, "ratio": 1.1},
            {"radius": 1, "point": [0, 1]}, {"radius": 1, "point": [1, 2, 3], "ratio": 0},
        ):
            with self.subTest(control=control):
                graph = deepcopy(self.graph)
                graph["nodes"][-1]["control_points"][0] = control
                self.assertFalse(validate(graph).ok)

    def test_single_control(self) -> None:
        self.graph["nodes"][-1]["control_points"].pop()
        self.assertFalse(validate(self.graph).ok)

    def test_edge_guards(self) -> None:
        for anchor, code in (
            ({"near": [0, 0, 0]}, "FAKE_ZERO_ANCHOR"),
            ({"edge_index": 1}, "TOPOLOGY_INDEX_IN_EXCHANGE"),
            ({"edge_indices": [1]}, "TOPOLOGY_INDEX_IN_EXCHANGE"),
        ):
            with self.subTest(anchor=anchor):
                graph = deepcopy(self.graph)
                graph["nodes"][-1]["edges"][0].update(anchor)
                self.assertIn(code, {e["code"] for e in validate(graph).errors})

    def test_edge_index_on_legacy_node_and_anchor(self) -> None:
        graph = {"schema_version": "crosscad-ir/1.0", "units": "meters", "nodes": [
            self.graph["nodes"][0],
            {"id": "round", "type": "fillet", "radius": 0.001, "edges": [{"near": [0.04, 0.03, 0]}]},
        ]}
        self.assertTrue(validate(graph).ok)
        node = graph["nodes"][-1]
        node["edge_index"] = 1
        node["edges"][0]["edge_index"] = 2
        paths = {e["path"] for e in validate(graph).errors if e["code"] == "TOPOLOGY_INDEX_IN_EXCHANGE"}
        self.assertEqual(paths, {"$.nodes[1].edge_index", "$.nodes[1].edges[0].edge_index"})
