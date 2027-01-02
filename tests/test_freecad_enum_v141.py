"""Tests for CrossCAD-IR v1.4.1 non-breaking ``freecad`` 4th-CAD enum support (MIT)."""

from __future__ import annotations

import json
import shlex
import sys
import tempfile
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

import crosscad_ir as cx
from crosscad_ir.cli import main as cli_main
from crosscad_ir.conformance import _resolve_cad_expect, run_conformance
from crosscad_ir.edit_trial import render_summary_markdown, summarize_trials

REPO_ROOT = Path(__file__).resolve().parents[1]

_MOCK_ADAPTER_SRC = '''import argparse
import json
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--level", required=True)
parser.add_argument("--in", dest="inp", required=True)
parser.add_argument("--out", dest="out", required=True)
args = parser.parse_args()

expect_map = json.loads(Path(__file__).with_name("expect_map.json").read_text(encoding="utf-8"))
inp = Path(args.inp).resolve()
exp = expect_map[inp.name]

if args.level == "L1":
    accepted = exp == "accept"
    compiled = False
    gaps = []
    codes = [] if accepted else ["ERR_MOCK_REJECT"]
else:
    if exp == "reject":
        accepted = False
        compiled = False
        gaps = []
        codes = ["ERR_MOCK_REJECT"]
    elif exp.startswith("gap:"):
        accepted = True
        compiled = False
        gaps = [{"code": exp.split(":", 1)[1]}]
        codes = []
    else:
        accepted = True
        compiled = True
        gaps = []
        codes = []

out = {
    "adapter": "mock-freecad-adapter 0.0.1",
    "crosscad_ir": "1.4.1",
    "level": args.level,
    "accepted": accepted,
    "compiled": compiled,
    "codes": codes,
    "gaps": gaps,
    "warnings": [],
    "native_called": False,
}
Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
'''


def _load_schema(name: str) -> dict:
    return json.loads((REPO_ROOT / "schema" / name).read_text(encoding="utf-8"))


class TestFreeCADEnumV141(unittest.TestCase):
    def test_version_and_schema_id(self) -> None:
        self.assertEqual(cx.__version__, "1.4.6")
        ir_schema = _load_schema("crosscad-ir.schema.json")
        self.assertEqual(
            ir_schema["$id"],
            "https://raw.githubusercontent.com/wudahua/CrossCAD-IR/v1.4.6/schema/crosscad-ir.schema.json",
        )
        self.assertIn("freecad", ir_schema["properties"]["source_cad"]["enum"])
        ev_schema = _load_schema("crosscad-evidence.schema.json")
        self.assertEqual(
            ev_schema["$id"],
            "https://raw.githubusercontent.com/wudahua/CrossCAD-IR/v1.4.6/schema/crosscad-evidence.schema.json",
        )
        self.assertIn("freecad", ev_schema["properties"]["link"]["properties"]["source_cad"]["enum"])
        self.assertIn("freecad", ev_schema["properties"]["link"]["properties"]["target_cad"]["enum"])
        et_schema = _load_schema("crosscad-edit-trial.schema.json")
        self.assertIn("freecad", et_schema["properties"]["link"]["properties"]["source_cad"]["enum"])
        self.assertIn("freecad", et_schema["properties"]["link"]["properties"]["target_cad"]["enum"])

    def test_validate_and_normalize_source_cad_freecad(self) -> None:
        graph = {
            "schema_version": "crosscad-ir/1.4",
            "profile_version": "1.4.0",
            "units": "meters",
            "source_cad": "freecad",
            "nodes": [
                {
                    "id": "b1",
                    "type": "box",
                    "params": {"size": [0.02, 0.03, 0.04], "origin": [0.0, 0.0, 0.0]},
                }
            ],
        }
        norm_graph, applied = cx.normalize(graph, target_profile="1.4")
        self.assertEqual(norm_graph["extrude_direction_basis"], "sketch_frame")
        self.assertTrue(any(r.get("to") == "sketch_frame" for r in applied))

        rep = cx.validate(norm_graph, profile="1.4")
        self.assertTrue(rep.ok, msg=f"unexpected validation errors: {rep.errors}")

    def test_evidence_and_edit_trial_schemas_accept_freecad(self) -> None:
        ev_validator = Draft202012Validator(_load_schema("crosscad-evidence.schema.json"))
        ev_sample = {
            "evidence_schema": "crosscad-evidence/1",
            "fixture": "conformance/valid/core/dual_verified_plate.json",
            "fixture_sha256": "0" * 64,
            "link": {"source_cad": "solidworks", "target_cad": "freecad"},
            "target": {
                "cad_version": "FreeCAD 1.0",
                "server": "MCP_FreeCAD_MechDog 0.1.0",
                "crosscad_ir_package": "1.4.1",
            },
            "level": "L3",
            "verify_mode": "final_reload",
            "transfer_tier": "feature",
            "result": "PASS_CORE_STRICT",
            "metrics": {"vol_rel": 0.0},
            "run_at": "2026-12-31T00:00:00Z",
            "operator": "test",
        }
        self.assertEqual(list(ev_validator.iter_errors(ev_sample)), [])
        ev_reverse = json.loads(json.dumps(ev_sample))
        ev_reverse["link"] = {"source_cad": "freecad", "target_cad": "solidworks"}
        self.assertEqual(list(ev_validator.iter_errors(ev_reverse)), [])

        et_validator = Draft202012Validator(_load_schema("crosscad-edit-trial.schema.json"))
        et_sample = json.loads(
            (
                REPO_ROOT
                / "trials/pilot_00_ab_hole_plate/receipts/sw/pilot00_sw_s1_hole_dia.trial.json"
            ).read_text(encoding="utf-8")
        ) if (
            REPO_ROOT / "trials/pilot_00_ab_hole_plate/receipts/sw/pilot00_sw_s1_hole_dia.trial.json"
        ).is_file() else json.loads(
            next((REPO_ROOT / "trials/pilot_00_ab_hole_plate/receipts").rglob("*.trial.json")).read_text(
                encoding="utf-8"
            )
        )
        et_sample["link"] = {"source_cad": "solidworks", "target_cad": "freecad"}
        self.assertEqual(list(et_validator.iter_errors(et_sample)), [])

    def test_edit_trial_summary_dynamically_includes_freecad(self) -> None:
        sample_path = next((REPO_ROOT / "trials/pilot_00_ab_hole_plate/receipts").rglob("*.trial.json"))
        sample = json.loads(sample_path.read_text(encoding="utf-8"))
        sample["trial_id"] = "mock_freecad_pilot00_s1"
        sample["link"] = {"source_cad": "solidworks", "target_cad": "freecad"}
        sample["target"]["cad_version"] = "FreeCAD 1.0"
        sample["target"]["server"] = "MCP_FreeCAD_MechDog 0.1.0"
        sample["target"]["crosscad_ir_package"] = "1.4.1"

        with tempfile.TemporaryDirectory() as td:
            troot = Path(td)
            rdir = troot / "pilot_00_ab_hole_plate" / "receipts" / "freecad"
            rdir.mkdir(parents=True, exist_ok=True)
            (rdir / "mock_freecad_pilot00_s1.trial.json").write_text(
                json.dumps(sample, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            summary = summarize_trials(troot, repo_root=REPO_ROOT)
            self.assertEqual(summary["total_receipts"], 1)
            self.assertEqual(summary["valid_receipts"], 1)
            self.assertIn("freecad", summary["suites"]["pilot_00_ab_hole_plate"])
            self.assertIn("solidworks -> freecad", summary["by_link"])
            self.assertIn("freecad", summary["l4_certification"])
            md = render_summary_markdown(summary)
            self.assertIn("| `pilot_00_ab_hole_plate` | `freecad` | 1 |", md)
            self.assertIn("| `solidworks -> freecad` | 1 |", md)
            self.assertIn("| `freecad` |", md)

    def test_conformance_freecad_l1_l2_all_58_fixtures_and_cli(self) -> None:
        manifest = json.loads((REPO_ROOT / "conformance/manifest.json").read_text(encoding="utf-8"))
        fixtures = manifest["fixtures"]
        self.assertGreaterEqual(len(fixtures), 58)
        total = len(fixtures)

        l1_map: dict[str, str] = {}
        l2_map: dict[str, str] = {}
        for item in fixtures:
            fname = Path(item["path"]).name
            exp1 = _resolve_cad_expect(item, "L1", "freecad")
            exp2 = _resolve_cad_expect(item, "L2", "freecad")
            self.assertIsNotNone(exp1, msg=f"missing L1 freecad expectation for {item['id']}")
            self.assertIsNotNone(exp2, msg=f"missing L2 freecad expectation for {item['id']}")
            l1_map[fname] = str(exp1)
            l2_map[fname] = str(exp2)

        self.assertEqual(
            _resolve_cad_expect(
                next(it for it in fixtures if it["id"] == "v13_sheet_metal_edge_flange"),
                "L2",
                "freecad",
            ),
            "gap:GAP_NO_SHEET_METAL_GEOMETRY",
        )
        self.assertEqual(
            _resolve_cad_expect(
                next(it for it in fixtures if it["id"] == "core_surface_1_1_revolve"),
                "L2",
                "freecad",
            ),
            "gap:GAP_EXT_PRECONDITION_FAILED",
        )

        with tempfile.TemporaryDirectory() as td:
            tdir = Path(td)
            adapter_py = tdir / "mock_adapter.py"
            adapter_py.write_text(_MOCK_ADAPTER_SRC, encoding="utf-8")
            expect_path = tdir / "expect_map.json"
            adapter_cmd = f"{shlex.quote(Path(sys.executable).as_posix())} {shlex.quote(adapter_py.as_posix())}"

            expect_path.write_text(json.dumps(l1_map), encoding="utf-8")
            rep_l1 = run_conformance(level="L1", adapter_cmd=adapter_cmd, cad="freecad")
            self.assertTrue(rep_l1["ok"], msg=rep_l1)
            self.assertEqual(rep_l1["total"], total)
            self.assertEqual(rep_l1["passed"], total)
            self.assertEqual(rep_l1["failed"], 0)
            self.assertEqual(rep_l1["skipped"], 0)

            report_file = tdir / "cli_l1.json"
            rc = cli_main(
                [
                    "conformance",
                    "run",
                    "--level",
                    "L1",
                    "--cad",
                    "freecad",
                    "--adapter",
                    adapter_cmd,
                    "--report",
                    str(report_file),
                ]
            )
            self.assertEqual(rc, 0)
            self.assertTrue(report_file.is_file())

            expect_path.write_text(json.dumps(l2_map), encoding="utf-8")
            rep_l2 = run_conformance(level="L2", adapter_cmd=adapter_cmd, cad="freecad")
            self.assertTrue(rep_l2["ok"], msg=rep_l2)
            self.assertEqual(rep_l2["total"], total)
            self.assertEqual(rep_l2["passed"], total)
            self.assertEqual(rep_l2["failed"], 0)
            self.assertEqual(rep_l2["skipped"], 0)


if __name__ == "__main__":
    unittest.main()
