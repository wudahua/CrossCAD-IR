"""Tests for crosscad-package/1 schema, package verifier, RFC-004 draft, and BENCH-M6 task card (MIT)."""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

import crosscad_ir as cx
from crosscad_ir.cli import main as cli_main
from crosscad_ir.profiles import load_schema

REPO_ROOT = Path(__file__).resolve().parents[1]


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_json(path: Path, obj: object) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    path.write_bytes(raw)
    return _sha256_bytes(raw)


def _minimal_part_ir() -> dict:
    return {
        "schema_version": "crosscad-ir/1.4",
        "profile_version": "1.4.0",
        "units": "meters",
        "extrude_direction_basis": "sketch_frame",
        "nodes": [
            {
                "id": "b1",
                "type": "box",
                "ref": {"datum": "front", "offset": 0.0},
                "width": 0.04,
                "depth": 0.03,
                "height": 0.01,
            }
        ],
    }


def _minimal_assembly_ir(part_rel: str = "parts/p1.ir.json") -> dict:
    return {
        "schema_version": "crosscad-ir/1.4",
        "profile_version": "1.4.0",
        "document_type": "assembly",
        "units": "meters",
        "extrude_direction_basis": "sketch_frame",
        "nodes": [
            {
                "id": "c1",
                "type": "component",
                "source": {"path": part_rel},
                "transform": [1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0],
                "rotation_order": "row_major",
                "fixed": True,
            }
        ],
    }


class TestPackageVerify(unittest.TestCase):
    def test_package_schema_selfcheck_and_cli(self) -> None:
        schema = load_schema("crosscad-package.schema.json")
        Draft202012Validator.check_schema(schema)
        self.assertEqual(cli_main(["schema", "selfcheck"]), 0)

    def test_all_32_repo_packages_pass_verify_package(self) -> None:
        batch = cx.package.verify_packages_batch(REPO_ROOT)
        self.assertEqual(batch["package_count"], 33)
        failing = {k: v["errors"] for k, v in batch["packages"].items() if not v["ok"]}
        self.assertTrue(batch["ok"], f"Packages failed: {failing}")
        for rel, rep in batch["packages"].items():
            self.assertEqual(rep["errors"], [], rel)
            self.assertEqual(rep["warnings"], [], rel)
        self.assertEqual(cli_main(["package", "verify", str(REPO_ROOT), "--batch"]), 0)

    def test_fault_injection_errors_and_warnings(self) -> None:
        # 1. Missing manifest.json
        with tempfile.TemporaryDirectory() as td:
            rep = cx.verify_package(td)
            self.assertFalse(rep.ok)
            self.assertEqual(rep.errors[0]["code"], "PACKAGE_MANIFEST_MISSING")
            self.assertEqual(cli_main(["package", "verify", td]), 1)

        # 2. Invalid manifest schema (undeclared key)
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            _write_json(p / "manifest.json", {"package_schema": "crosscad-package/1", "ir_file": "a.ir.json", "oops": 1})
            rep = cx.verify_package(p)
            self.assertFalse(rep.ok)
            self.assertIn("PACKAGE_MANIFEST_INVALID", {e["code"] for e in rep.errors})

        # 3. Path escape via '..'
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            _write_json(p / "manifest.json", {"package_schema": "crosscad-package/1", "ir_file": "../escape.ir.json"})
            rep = cx.verify_package(p)
            self.assertFalse(rep.ok)
            self.assertIn("PACKAGE_PATH_ESCAPE", {e["code"] for e in rep.errors})

        # 4. Missing file
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            _write_json(p / "manifest.json", {"package_schema": "crosscad-package/1", "ir_file": "missing.ir.json"})
            rep = cx.verify_package(p)
            self.assertFalse(rep.ok)
            self.assertIn("PACKAGE_FILE_MISSING", {e["code"] for e in rep.errors})

        # 5. SHA-256 mismatch & node_count mismatch
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            _write_json(p / "part.ir.json", _minimal_part_ir())
            _write_json(
                p / "manifest.json",
                {
                    "package_schema": "crosscad-package/1",
                    "ir_file": "part.ir.json",
                    "ir_sha256": "0" * 64,
                    "node_count": 99,
                },
            )
            rep = cx.verify_package(p)
            self.assertFalse(rep.ok)
            codes = {e["code"] for e in rep.errors}
            self.assertIn("PACKAGE_SHA256_MISMATCH", codes)
            self.assertIn("PACKAGE_COUNT_MISMATCH", codes)

        # 6. Empty / unwrapped IR graph (scooter P6 regression guard)
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            _write_json(p / "assemblies/asm.ir.json", {"schema_version": "crosscad-ir/1.4", "document_type": "assembly"})
            _write_json(
                p / "manifest.json",
                {
                    "package_schema": "crosscad-package/1",
                    "kind": "assembly",
                    "entry": "assemblies/asm.ir.json",
                    "assemblies": ["assemblies/asm.ir.json"],
                    "parts": [],
                    "gaps": [],
                },
            )
            rep = cx.verify_package(p)
            self.assertFalse(rep.ok)
            self.assertIn("PACKAGE_EMPTY_IR_GRAPH", {e["code"] for e in rep.errors})

        # 7. Broken component.source.path + count mismatch
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            asm_sha = _write_json(p / "assemblies/asm.ir.json", _minimal_assembly_ir("parts/missing_part.ir.json"))
            _write_json(
                p / "manifest.json",
                {
                    "package_schema": "crosscad-package/1",
                    "kind": "assembly",
                    "entry": "assemblies/asm.ir.json",
                    "entry_sha256": asm_sha,
                    "assemblies": [{"path": "assemblies/asm.ir.json", "sha256": asm_sha}],
                    "parts": [],
                    "component_count": 5,
                    "mate_count": 2,
                    "gaps": [],
                },
            )
            rep = cx.verify_package(p)
            self.assertFalse(rep.ok)
            codes = {e["code"] for e in rep.errors}
            self.assertIn("PACKAGE_COMPONENT_REF_BROKEN", codes)
            self.assertIn("PACKAGE_COUNT_MISMATCH", codes)

        # 8. Unlisted component source & compatibility.json gaps out of sync warnings
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            p_sha = _write_json(p / "parts/p1.ir.json", _minimal_part_ir())
            a_sha = _write_json(p / "assemblies/asm.ir.json", _minimal_assembly_ir("parts/p1.ir.json"))
            _write_json(p / "compatibility.json", {"gaps": [{"code": "GAP_BELT_CHAIN", "message": "omitted"}]})
            _write_json(
                p / "manifest.json",
                {
                    "package_schema": "crosscad-package/1",
                    "kind": "assembly",
                    "entry": "assemblies/asm.ir.json",
                    "entry_sha256": a_sha,
                    "assemblies": [{"path": "assemblies/asm.ir.json", "sha256": a_sha}],
                    "parts": [],
                    "component_count": 1,
                    "mate_count": 0,
                    "gaps": [],
                },
            )
            rep = cx.verify_package(p)
            self.assertTrue(rep.ok, rep.errors)
            wcodes = {w["code"] for w in rep.warnings}
            self.assertIn("PACKAGE_UNLISTED_COMPONENT_SOURCE", wcodes)
            self.assertIn("PACKAGE_GAPS_OUT_OF_SYNC", wcodes)
            self.assertTrue(p_sha)

        # 9. Domain mismatch (part listed under entry)
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            _write_json(p / "assemblies/bad.ir.json", _minimal_part_ir())
            _write_json(
                p / "manifest.json",
                {
                    "package_schema": "crosscad-package/1",
                    "kind": "assembly",
                    "entry": "assemblies/bad.ir.json",
                    "gaps": [],
                },
            )
            rep = cx.verify_package(p)
            self.assertFalse(rep.ok)
            self.assertIn("PACKAGE_DOMAIN_MISMATCH", {e["code"] for e in rep.errors})

    def test_strict_export_blocks_undeclared_vendor_field_in_package(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            bad = _minimal_part_ir()
            bad["vendor_secret"] = 123
            _write_json(p / "part.ir.json", bad)
            _write_json(p / "manifest.json", {"package_schema": "crosscad-package/1", "ir_file": "part.ir.json"})
            rep = cx.verify_package(p, strict_export=True, strict_fields=True)
            self.assertFalse(rep.ok)
            self.assertIn("PACKAGE_IR_INVALID", {e["code"] for e in rep.errors})
            self.assertEqual(cli_main(["package", "verify", td, "--strict-export", "--strict-fields"]), 1)

    def test_rfc004_draft_and_bench_m6_task_card_hygiene(self) -> None:
        bad_word = "\u5939\u5177"
        targets = [
            REPO_ROOT / "spec" / "rfc" / "RFC-004-profile-1.5.md",
            REPO_ROOT / "docs" / "tasks" / "任务卡_Phase8.6_BENCH_M6_v145防漏门禁与2.0草图意图千件基线复测.md",
        ]
        for path in targets:
            self.assertTrue(path.is_file(), f"Missing {path}")
            raw = path.read_bytes()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), f"BOM found in {path}")
            self.assertNotIn(b"\r\n", raw, f"CRLF found in {path}")
            text = raw.decode("utf-8")
            self.assertNotIn("\ufffd", text, f"U+FFFD found in {path}")
            self.assertNotIn(bad_word, text, f"Forbidden term found in {path}")


if __name__ == "__main__":
    unittest.main()
