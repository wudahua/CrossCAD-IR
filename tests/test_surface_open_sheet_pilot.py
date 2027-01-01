"""Tests for Phase 6.5 minimal open-sheet pilot suite & task card (MIT)."""

from __future__ import annotations

import json
import unittest
from copy import deepcopy
from pathlib import Path

import crosscad_ir as cx

REPO_ROOT = Path(__file__).resolve().parents[1]
PILOT_DIR = REPO_ROOT / "trials" / "surface_open_sheet_pilot"
TASK_CARD = REPO_ROOT / "docs" / "tasks" / "任务卡_Phase6.5_四端升锁v1.4.2与曲面P0对齐及开放片体试点.md"


def _assert_utf8_lf(test: unittest.TestCase, path: Path) -> None:
    raw = path.read_bytes()
    test.assertFalse(raw.startswith(b"\xef\xbb\xbf"), f"BOM found in {path}")
    test.assertNotIn(b"\r\n", raw, f"CRLF found in {path}")
    text = raw.decode("utf-8")
    test.assertNotIn("\ufffd", text, f"garbled U+FFFD found in {path}")


class TestSurfaceOpenSheetPilot(unittest.TestCase):
    def test_files_encoding_and_no_premature_receipts(self) -> None:
        files = sorted(p for p in PILOT_DIR.rglob("*") if p.is_file())
        self.assertGreaterEqual(len(files), 14)
        for p in files:
            _assert_utf8_lf(self, p)
        _assert_utf8_lf(self, TASK_CARD)
        # All pilot receipts under PILOT_DIR must be UTF-8 LF and pass edit_trial.verify_file
        pilot_receipts = sorted(PILOT_DIR.rglob("*.trial.json"))
        self.assertGreaterEqual(len(pilot_receipts), 6)
        for rp in pilot_receipts:
            self.assertEqual(cx.edit_trial.verify_file(rp, repo_root=REPO_ROOT), [], str(rp))
        sw_receipts = sorted((PILOT_DIR / "receipts" / "solidworks").glob("*.trial.json"))
        self.assertEqual(len(sw_receipts), 6)

    def test_spec_hashes_validation_and_open_sheet_baselines(self) -> None:
        spec = json.loads((PILOT_DIR / "spec.json").read_text(encoding="utf-8"))
        self.assertEqual(spec["spec_schema"], "crosscad-open-sheet-pilot/1")
        cases = spec["cases"]
        self.assertEqual(len(cases), 6)

        for slug, info in cases.items():
            ir_path = REPO_ROOT / info["ir_path"]
            bl_path = REPO_ROOT / info["baseline_path"]
            self.assertEqual(cx.evidence.sha256_file(ir_path), info["ir_sha256_lf"], slug)
            self.assertEqual(cx.evidence.sha256_file(bl_path), info["baseline_sha256_lf"], slug)

            ir_doc = json.loads(ir_path.read_text(encoding="utf-8"))
            rep = cx.validate(ir_doc, profile="1.4")
            self.assertTrue(rep.ok, msg=f"{slug}: {rep.to_dict()}")
            self.assertEqual(rep.errors, [], slug)
            self.assertEqual(rep.gaps, [], slug)
            self.assertEqual(rep.warnings, [], slug)
            self.assertEqual(cx.baseline.infer_graph_output_kind(ir_doc), "open_sheet", slug)

            bl_doc = json.loads(bl_path.read_text(encoding="utf-8"))
            act = deepcopy(bl_doc)
            act["volume_m3"] = 0.0
            res = cx.baseline.compare(bl_doc, act, output_kind="open_sheet")
            self.assertEqual(res["verdict"], "PASS_CORE_STRICT", msg=f"{slug}: {res}")

    def test_fault_injection_guards(self) -> None:
        s02a = json.loads((PILOT_DIR / "cases" / "s02a_offset_pos5.baseline.json").read_text(encoding="utf-8"))
        s02b = json.loads((PILOT_DIR / "cases" / "s02b_offset_neg5.baseline.json").read_text(encoding="utf-8"))
        s06b = json.loads((PILOT_DIR / "cases" / "s06b_knit_gap_0p02_fail_closed.baseline.json").read_text(encoding="utf-8"))

        # Wrong offset direction (pos vs neg) fails closed
        self.assertEqual(cx.baseline.compare(s02a, deepcopy(s02b), output_kind="open_sheet")["verdict"], "FAIL")

        # Fake solid rejected
        fake_solid = deepcopy(s02a)
        fake_solid["solid_count"] = 1
        self.assertEqual(cx.baseline.compare(s02a, fake_solid, output_kind="open_sheet")["verdict"], "FAIL")

        # Reversed normal rejected
        rev_norm = deepcopy(s02a)
        rev_norm["normal_dir"] = [0.0, 0.0, -1.0]
        self.assertEqual(cx.baseline.compare(s02a, rev_norm, output_kind="open_sheet")["verdict"], "FAIL")

        # S06b auto-widened tolerance (falsely merged into 1 component / 1 loop) fails
        bad_merge = deepcopy(s06b)
        bad_merge["connected_components"] = 1
        bad_merge["boundary_loops"] = 1
        self.assertEqual(cx.baseline.compare(s06b, bad_merge, output_kind="open_sheet")["verdict"], "FAIL")

        # Missing area_centroid_m yields UNKNOWN
        missing_cg = deepcopy(s02a)
        missing_cg.pop("area_centroid_m")
        self.assertEqual(cx.baseline.compare(s02a, missing_cg, output_kind="open_sheet")["verdict"], "UNKNOWN")

    def test_trials_summary_unchanged(self) -> None:
        cnt, errs = cx.edit_trial.verify_dir(REPO_ROOT / "trials", repo_root=REPO_ROOT)
        self.assertEqual((cnt, errs), (233, []))

    def test_phase65_sw_open_sheet_evidence_strict_completeness(self) -> None:
        sw_dir = REPO_ROOT / "evidence" / "sw"
        names = [
            "20261231-s01_planar_sheet-hand_authored-sw.json",
            "20261231-s02a_offset_pos5-hand_authored-sw.json",
            "20261231-s02b_offset_neg5-hand_authored-sw.json",
            "20261231-s03_open_extrude_sheet-hand_authored-sw.json",
            "20261231-s06a_knit_two_sheets_zero_gap-hand_authored-sw.json",
            "20261231-s06b_knit_gap_0p02_fail_closed-hand_authored-sw.json",
            "20261231-v13_surface_offset_open-hand_authored_to_sw.json",
        ]
        for nm in names:
            p = sw_dir / nm
            self.assertTrue(p.is_file(), f"Missing {p}")
            _assert_utf8_lf(self, p)
            self.assertEqual(
                cx.evidence.verify_file(p, repo_root=REPO_ROOT, strict_completeness=True),
                [],
                nm,
            )
            obj = json.loads(p.read_text(encoding="utf-8"))
            self.assertEqual(obj["output_kind"], "open_sheet", nm)
            self.assertEqual(obj["result"], "PASS_CORE_STRICT", nm)
            self.assertIsInstance(obj.get("open_sheet_metrics"), dict, nm)

    def test_phase65_catia_open_sheet_evidence_strict_completeness(self) -> None:
        catia_dir = REPO_ROOT / "evidence" / "catia"
        names = [
            "20261231-s01_planar_sheet-hand_authored-catia.json",
            "20261231-s02a_offset_pos5-hand_authored-catia.json",
            "20261231-s02b_offset_neg5-hand_authored-catia.json",
            "20261231-s03_open_extrude_sheet-hand_authored-catia.json",
            "20261231-s06a_knit_two_sheets_zero_gap-hand_authored-catia.json",
            "20261231-s06b_knit_gap_0p02_fail_closed-hand_authored-catia.json",
        ]
        for nm in names:
            p = catia_dir / nm
            self.assertTrue(p.is_file(), f"Missing {p}")
            _assert_utf8_lf(self, p)
            self.assertEqual(
                cx.evidence.verify_file(p, repo_root=REPO_ROOT, strict_completeness=True),
                [],
                nm,
            )
            obj = json.loads(p.read_text(encoding="utf-8"))
            self.assertEqual(obj["output_kind"], "open_sheet", nm)
            self.assertEqual(obj["result"], "PASS_CORE_STRICT", nm)
            self.assertIsInstance(obj.get("open_sheet_metrics"), dict, nm)

    def test_phase65_creo_open_sheet_evidence_and_l4_strict_completeness(self) -> None:
        creo_dir = REPO_ROOT / "evidence" / "creo"
        names = [
            "20261231-s01_planar_sheet-hand_authored-creo.json",
            "20261231-s02a_offset_pos5-hand_authored-creo.json",
            "20261231-s02b_offset_neg5-hand_authored-creo.json",
            "20261231-s03_open_extrude_sheet-hand_authored-creo.json",
            "20261231-s06a_knit_two_sheets_zero_gap-hand_authored-creo.json",
            "20261231-s06b_knit_gap_0p02_fail_closed-hand_authored-creo.json",
        ]
        for nm in names:
            p = creo_dir / nm
            self.assertTrue(p.is_file(), f"Missing {p}")
            _assert_utf8_lf(self, p)
            self.assertEqual(
                cx.evidence.verify_file(p, repo_root=REPO_ROOT, strict_completeness=True),
                [],
                nm,
            )
            obj = json.loads(p.read_text(encoding="utf-8"))
            self.assertEqual(obj["output_kind"], "open_sheet", nm)
            self.assertEqual(obj["result"], "PASS_CORE_STRICT", nm)
            self.assertIsInstance(obj.get("open_sheet_metrics"), dict, nm)
            self.assertEqual(obj["open_sheet_metrics"].get("solid_count"), 0, nm)

        l4_dir = REPO_ROOT / "trials" / "surface_open_sheet_pilot" / "receipts" / "creo"
        l4_files = sorted(l4_dir.glob("*.trial.json"))
        self.assertEqual(len(l4_files), 6)
        for p in l4_files:
            _assert_utf8_lf(self, p)
            tr = json.loads(p.read_text(encoding="utf-8"))
            self.assertEqual(cx.edit_trial.verify_dict(tr, repo_root=REPO_ROOT), [], p.name)
            self.assertEqual(tr["verdict"], "task_satisfied", p.name)

    def test_phase65_freecad_open_sheet_evidence_and_l4_strict_completeness(self) -> None:
        fc_dir = REPO_ROOT / "evidence" / "freecad"
        names = [
            "20261231-s01_planar_sheet-hand_authored-freecad.json",
            "20261231-s02a_offset_pos5-hand_authored-freecad.json",
            "20261231-s02b_offset_neg5-hand_authored-freecad.json",
            "20261231-s03_open_extrude_sheet-hand_authored-freecad.json",
            "20261231-s06a_knit_two_sheets_zero_gap-hand_authored-freecad.json",
            "20261231-s06b_knit_gap_0p02_fail_closed-hand_authored-freecad.json",
        ]
        for nm in names:
            p = fc_dir / nm
            self.assertTrue(p.is_file(), f"Missing {p}")
            _assert_utf8_lf(self, p)
            self.assertEqual(
                cx.evidence.verify_file(p, repo_root=REPO_ROOT, strict_completeness=True),
                [],
                nm,
            )
            obj = json.loads(p.read_text(encoding="utf-8"))
            self.assertEqual(obj["output_kind"], "open_sheet", nm)
            self.assertEqual(obj["result"], "PASS_CORE_STRICT", nm)
            self.assertIsInstance(obj.get("open_sheet_metrics"), dict, nm)
            self.assertEqual(obj["open_sheet_metrics"].get("solid_count"), 0, nm)

        l4_dir = REPO_ROOT / "trials" / "surface_open_sheet_pilot" / "receipts" / "freecad"
        l4_files = sorted(l4_dir.glob("*.trial.json"))
        self.assertEqual(len(l4_files), 6)
        for p in l4_files:
            _assert_utf8_lf(self, p)
            tr = json.loads(p.read_text(encoding="utf-8"))
            self.assertEqual(cx.edit_trial.verify_dict(tr, repo_root=REPO_ROOT), [], p.name)
            self.assertEqual(tr["verdict"], "task_satisfied", p.name)


if __name__ == "__main__":
    unittest.main()
