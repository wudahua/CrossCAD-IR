"""Pre-03 Profile 1.2 contract regression cases (MIT)."""

import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from crosscad_ir import profiles, validate


@pytest.fixture
def graph():
    path = Path(__file__).parents[1] / "conformance/valid/surface_cut_var_fillet.json"
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("version", ["1.0", "1.1"])
def test_version_gate(graph, version):
    assert validate(graph).ok
    report = validate(graph, profile=version)
    assert {e["node_id"] for e in report.errors if e["code"] == "UNKNOWN_NODE_TYPE"} == {"cut", "blend"}
    graph["schema_version"] = "crosscad-ir/" + version
    assert not Draft202012Validator(profiles.load_schema()).is_valid(graph)


@pytest.mark.parametrize("fields", [
    {"surface": "cut"}, {"surface": "unknown"}, {"surface": "block"},
    {"surface": []}, {"flip_side": 1}, {"side": "up"},
])
def test_bad_cut(graph, fields):
    graph["nodes"][-2].update(fields)
    assert not validate(graph).ok


def test_radius_forms(graph):
    blend = graph["nodes"][-1]
    blend["radii"] = blend.pop("control_points")
    blend["radii"][0] = {"point": [0.04, 0.03, 0], "radius": 0.001}
    assert validate(graph).ok
    del blend["radii"]
    assert not validate(graph).ok
    blend.update(start_radius=0.001, end_radius=0.002)
    assert validate(graph).ok
    blend["start_radius"] = 0
    assert not validate(graph).ok
    blend["start_radius"] = 0.001
    del blend["edges"]
    assert not validate(graph).ok


@pytest.mark.parametrize("control", [
    {}, {"radius": 1}, {"radius": 0, "ratio": 0}, {"radius": -1, "ratio": 1},
    {"radius": 1, "ratio": -0.1}, {"radius": 1, "ratio": 1.1},
    {"radius": 1, "point": [0, 1]}, {"radius": 1, "point": [1, 2, 3], "ratio": 0},
])
def test_bad_control(graph, control):
    controls = graph["nodes"][-1]["control_points"]
    controls[0] = control
    assert not validate(graph).ok
    controls.pop(0)
    assert not validate(graph).ok


@pytest.mark.parametrize("anchor,code", [
    ({"near": [0, 0, 0]}, "FAKE_ZERO_ANCHOR"),
    ({"edge_index": 1}, "TOPOLOGY_INDEX_IN_EXCHANGE"),
    ({"edge_indices": [1]}, "TOPOLOGY_INDEX_IN_EXCHANGE"),
])
def test_edge_guards(graph, anchor, code):
    graph["nodes"][-1]["edges"][0].update(anchor)
    assert code in {e["code"] for e in validate(graph).errors}
