"""Offline unit tests for examples/freecad_adapter (zero FreeCAD dependency)."""

from __future__ import annotations

import importlib.util
import json
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
ADAPTER_DIR = REPO_ROOT / "examples" / "freecad_adapter"
ADAPTER_PY = ADAPTER_DIR / "freecad_adapter.py"
MANIFEST_JSON = ADAPTER_DIR / "suite_manifest.json"


def _load_adapter():
    spec = importlib.util.spec_from_file_location("freecad_adapter_mod", ADAPTER_PY)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


class TestFreeCADAdapterOffline(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.adapter = _load_adapter()
        cls.conf_manifest = json.loads((REPO_ROOT / "conformance" / "manifest.json").read_text(encoding="utf-8"))
        cls.suite = json.loads(MANIFEST_JSON.read_text(encoding="utf-8"))

    def test_files_utf8_no_bom_lf(self) -> None:
        for path in sorted(ADAPTER_DIR.rglob("*")):
            if not path.is_file() or path.suffix not in (".py", ".json", ".md"):
                continue
            raw = path.read_bytes()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), f"BOM found in {path}")
            self.assertNotIn(b"\r\n", raw, f"CRLF found in {path}")
            self.assertNotIn("\ufffd", raw.decode("utf-8"), f"Replacement char found in {path}")

    def test_l1_all_58_conformance_fixtures(self) -> None:
        accepted = 0
        rejected = 0
        for item in self.conf_manifest["fixtures"]:
            fpath = REPO_ROOT / item["path"]
            graph = json.loads(fpath.read_text(encoding="utf-8-sig"))
            res = self.adapter.evaluate_offline(graph, level="L1", base_dir=fpath.parent)
            self.assertIs(res["native_called"], False)
            self.assertIs(res["compiled"], False)
            if item["expect"]["L0"] == "valid":
                self.assertTrue(res["accepted"], f"L1 should accept {item['id']}: {res}")
                accepted += 1
            else:
                self.assertFalse(res["accepted"], f"L1 should reject {item['id']}: {res}")
                rejected += 1
        self.assertEqual((accepted, rejected), (25, 33))

    def test_l2_all_58_conformance_fixtures_and_fail_closed_gaps(self) -> None:
        compiled = 0
        gapped: dict[str, list[str]] = {}
        rejected = 0
        for item in self.conf_manifest["fixtures"]:
            fpath = REPO_ROOT / item["path"]
            graph = json.loads(fpath.read_text(encoding="utf-8-sig"))
            res = self.adapter.evaluate_offline(graph, level="L2", base_dir=fpath.parent)
            self.assertIs(res["native_called"], False)
            if item["expect"]["L0"] != "valid":
                self.assertFalse(res["accepted"])
                self.assertFalse(res["compiled"])
                rejected += 1
            elif res["compiled"]:
                compiled += 1
            else:
                self.assertTrue(res["accepted"])
                gapped[item["id"]] = [g["code"] for g in res["gaps"]]
        self.assertEqual(rejected, 33)
        self.assertEqual(compiled, 19)
        self.assertEqual(
            gapped,
            {
                "core_surface_1_1_revolve": ["GAP_EXT_PRECONDITION_FAILED"],
                "surface_cut_var_fillet": ["GAP_UNSUPPORTED_NODE_V1"],
                "v13_draft_neutral_block": ["GAP_UNSUPPORTED_NODE_V1"],
                "v13_rib_parallel_diagonal": ["GAP_UNSUPPORTED_NODE_V1"],
                "v13_rib_normal_single_side": ["GAP_UNSUPPORTED_NODE_V1"],
                "v13_sheet_metal_edge_flange": ["GAP_NO_SHEET_METAL_GEOMETRY", "GAP_NO_SHEET_METAL_GEOMETRY"],
            },
        )

    def test_br03_extrude_directions_and_warnings(self) -> None:
        expected_dirs = {
            "conformance/valid/frame/F1_creo_sketchframe_flipped_revFalse.ir.json": ([0.0, 0.0, -1.0], []),
            "conformance/valid/frame/F2_creo_sketchframe_flipped_revTrue.ir.json": ([0.0, 0.0, 1.0], []),
            "conformance/valid/frame/F3_sw_canonical_flipped_revFalse.ir.json": ([0.0, 0.0, 1.0], []),
            "conformance/valid/frame/F4_control_normal_revFalse.ir.json": ([0.0, 0.0, 1.0], []),
            "conformance/valid/frame/F5_backface_creo_sketchframe_revFalse.ir.json": ([0.0, 0.0, -1.0], []),
            "conformance/valid/frame/F6_backface_sw_canonical_revTrue.ir.json": ([0.0, 0.0, 1.0], ["CROSSCAD_OFFSET_FACE_FLIPPED_FRAME_KEPT"]),
            "conformance/valid/frame/N1_sketchframe_aligned_revTrue.ir.json": ([0.0, 0.0, -1.0], []),
            "conformance/valid/frame/N2_canonical_aligned_revFalse.ir.json": ([0.0, 0.0, 1.0], []),
            "conformance/valid/frame/N3_canonical_aligned_revTrue.ir.json": ([0.0, 0.0, -1.0], []),
            "conformance/valid/frame/N4_canonical_flipped_revTrue.ir.json": ([0.0, 0.0, -1.0], ["CROSSCAD_FLIPPED_FRAME_REVERSED_ALIGNED"]),
        }
        for rel, (want_dir, want_warns) in expected_dirs.items():
            fpath = REPO_ROOT / rel
            graph = json.loads(fpath.read_text(encoding="utf-8-sig"))
            plan = self.adapter._compile_plan(graph, base_dir=fpath.parent)
            self.assertTrue(plan["compiled"], rel)
            extrudes = [s for s in plan["steps"] if s["op"] == "occt_extrude"]
            last_dir = extrudes[-1]["world_dir"]
            for a, b in zip(last_dir, want_dir):
                self.assertAlmostEqual(a, b, delta=1e-9, msg=f"{rel}: {last_dir} != {want_dir}")
            for w in want_warns:
                self.assertIn(w, plan["warnings"], msg=f"{rel}: missing warning {w} in {plan['warnings']}")

    def test_suite_manifest_19_handoff_packages_compile_l2(self) -> None:
        packages = self.suite["handoff_packages"]
        self.assertEqual(len(packages), 19)
        for item in packages:
            ir_path = REPO_ROOT / item["ir"]
            bl_path = REPO_ROOT / item["baseline"]
            self.assertTrue(ir_path.is_file(), f"Missing {ir_path}")
            self.assertTrue(bl_path.is_file(), f"Missing {bl_path}")
            graph = json.loads(ir_path.read_text(encoding="utf-8-sig"))
            res = self.adapter.evaluate_offline(graph, level="L2", base_dir=ir_path.parent)
            self.assertTrue(res["accepted"], f"{item['id']} rejected: {res}")
            self.assertTrue(res["compiled"], f"{item['id']} not compiled: {res}")
            self.assertEqual(res["gaps"], [], f"{item['id']} unexpected gaps: {res['gaps']}")
            self.assertIs(res["native_called"], False)

        self.assertEqual(len(self.suite["conformance_3d_checks"]), 18)


if __name__ == "__main__":
    unittest.main()
