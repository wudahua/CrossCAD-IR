"""Tests for the ``skills/crosscad-ir-author/`` AI authoring & offline self-healing package (MIT)."""

from __future__ import annotations

import importlib.util
import json
import re
import tempfile
import unittest
from pathlib import Path

import crosscad_ir as cx
from crosscad_ir.cli import main as cli_main

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = REPO_ROOT / "skills" / "crosscad-ir-author"
EXAMPLES_DIR = SKILL_DIR / "examples"
SCRIPT_PATH = SKILL_DIR / "scripts" / "self_heal_check.py"


def _load_self_heal_module():
    spec = importlib.util.spec_from_file_location("self_heal_check", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SELF_HEAL = _load_self_heal_module()


class TestAuthorSkillPackage(unittest.TestCase):
    def test_skill_files_encoding_and_frontmatter(self) -> None:
        files = sorted(p for p in SKILL_DIR.rglob("*") if p.is_file() and p.suffix in (".md", ".json", ".py"))
        self.assertGreaterEqual(len(files), 12)
        for p in files:
            raw = p.read_bytes()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), f"BOM found in {p}")
            self.assertNotIn(b"\r\n", raw, f"CRLF found in {p}")
            text = raw.decode("utf-8")
            self.assertNotIn("\ufffd", text, f"garbled U+FFFD found in {p}")

        skill_md = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        m = re.match(r"^---\n(.*?)\n---\n", skill_md, flags=re.DOTALL)
        self.assertIsNotNone(m, "SKILL.md missing YAML frontmatter")
        fm = m.group(1) if m else ""
        self.assertIn("name: crosscad-ir-author", fm)
        self.assertRegex(fm, r"(?m)^description:\s+\S+")

    def test_node_catalog_covers_all_40_profile_14_nodes(self) -> None:
        profile = json.loads((REPO_ROOT / "profiles" / "profile-1.4.0.json").read_text(encoding="utf-8"))
        node_types = [n["node_type"] for n in profile["nodes"]]
        self.assertEqual(len(node_types), 40)

        catalog = (SKILL_DIR / "references" / "node_catalog_1_4.md").read_text(encoding="utf-8")
        missing = [nt for nt in node_types if f"`{nt}`" not in catalog]
        self.assertEqual(missing, [], f"node_catalog_1_4.md missing nodes: {missing}")

    def test_error_playbook_covers_all_validator_codes(self) -> None:
        validate_src = (REPO_ROOT / "crosscad_ir" / "validate.py").read_text(encoding="utf-8")
        emitted_codes = sorted(set(re.findall(r'code="([A-Z0-9_]+)"', validate_src)))
        self.assertGreaterEqual(len(emitted_codes), 20)

        playbook = (SKILL_DIR / "references" / "error_self_heal_playbook.md").read_text(encoding="utf-8")
        missing = [c for c in emitted_codes if f"`{c}`" not in playbook]
        self.assertEqual(missing, [], f"error_self_heal_playbook.md missing codes: {missing}")

    def test_all_six_golden_examples_validate_cleanly(self) -> None:
        part_files = [
            "01_mounting_plate_multipoint_holes.ir.json",
            "02_threaded_flanged_shaft.ir.json",
            "03_drafted_rib_housing.ir.json",
            "04_sheet_metal_bracket.ir.json",
            "05_associative_curved_arm_v14.ir.json",
        ]
        for fname in part_files:
            fpath = EXAMPLES_DIR / fname
            graph = json.loads(fpath.read_text(encoding="utf-8"))
            self.assertEqual(graph["schema_version"], "crosscad-ir/1.4", fname)
            self.assertEqual(graph["profile_version"], "1.4.0", fname)
            self.assertEqual(graph["units"], "meters", fname)
            self.assertEqual(graph["extrude_direction_basis"], "sketch_frame", fname)

            rep = cx.validate(graph, profile="1.4")
            self.assertTrue(rep.ok, f"{fname}: errors={rep.errors} gaps={rep.gaps}")
            self.assertEqual(rep.errors, [], fname)
            self.assertEqual(rep.gaps, [], fname)
            self.assertEqual(rep.warnings, [], fname)
            self.assertEqual(cli_main(["validate", str(fpath), "--profile", "1.4"]), 0, fname)

            sh = SELF_HEAL.analyze_graph(graph, profile="1.4")
            self.assertTrue(sh["ok"], f"{fname}: {sh}")
            self.assertEqual(sh["error_count"], 0, fname)
            self.assertEqual(sh["gap_count"], 0, fname)
            if fname == "04_sheet_metal_bracket.ir.json":
                adv_codes = [a["code"] for a in sh["advisories"]]
                self.assertIn("ADVISORY_SHEET_METAL_CROSS_CAD_GAP", adv_codes)
                self.assertTrue(all(c == "ADVISORY_SHEET_METAL_CROSS_CAD_GAP" for c in adv_codes))
            else:
                self.assertEqual(sh["advisory_count"], 0, f"{fname} unexpected advisories: {sh['advisories']}")

        pkg_dir = EXAMPLES_DIR / "06_slider_assembly_v14"
        self.assertEqual(cli_main(["validate", str(pkg_dir), "--profile", "1.4"]), 0)
        pkg_sh = SELF_HEAL.check_path(pkg_dir, profile="1.4", batch=False)
        self.assertTrue(pkg_sh["ok"], pkg_sh)
        self.assertEqual(pkg_sh["file_count"], 3)
        self.assertEqual(pkg_sh["advisory_count"], 0, pkg_sh)

        batch_sh = SELF_HEAL.check_path(EXAMPLES_DIR, profile="1.4", batch=True)
        self.assertTrue(batch_sh["ok"], batch_sh)
        self.assertEqual(batch_sh["file_count"], 8)

        # Verify 2.0 dual-track sketch intent across golden examples
        total_constraints = 0
        total_dimensions = 0
        for rel_file in sorted(EXAMPLES_DIR.rglob("*.ir.json")):
            g = json.loads(rel_file.read_text(encoding="utf-8"))
            exp = cx.verify_export(g, profile="1.4", strict_intent=True, strict_fields=True)
            self.assertTrue(exp["ok"], f"{rel_file.name}: {exp}")
            total_constraints += int(exp["intent_audit"]["constraints_exported"])
            total_dimensions += int(exp["intent_audit"]["dimensions_exported"])
        self.assertGreaterEqual(total_constraints, 15)
        self.assertGreaterEqual(total_dimensions, 9)

        self.assertIn("package_verify", pkg_sh)
        self.assertTrue(pkg_sh["package_verify"]["ok"], pkg_sh["package_verify"])

    def test_self_heal_detects_sketch_intent_drift_and_mm_dimension(self) -> None:
        drift_draft = {
            "schema_version": "crosscad-ir/1.4",
            "profile_version": "1.4.0",
            "units": "meters",
            "extrude_direction_basis": "sketch_frame",
            "nodes": [
                {
                    "id": "sk_drift",
                    "type": "sketch",
                    "sketch_mode": "hybrid",
                    "frame": {"origin": [0.0, 0.0, 0.0], "xdir": [1.0, 0.0, 0.0], "ydir": [0.0, 1.0, 0.0]},
                    "profile": [{"eid": "e1", "kind": "circle", "cx": 0.0, "cy": 0.0, "diameter": 0.02}],
                    "dimensions": [
                        {
                            "type": "diameter",
                            "value": 20.0,
                            "unit": "m",
                            "refs": [{"eid": "e1", "point": "whole"}],
                        }
                    ],
                }
            ],
        }
        sh = SELF_HEAL.analyze_graph(drift_draft, profile="1.4")
        self.assertFalse(sh["ok"])
        codes = {r["code"] for r in sh["repair_plan"]}
        self.assertIn("SKETCH_INTENT_DRIFT", codes)
        drift_item = next(r for r in sh["repair_plan"] if r["code"] == "SKETCH_INTENT_DRIFT")
        self.assertIn("1e-5 m", drift_item["exact_fix"])
        self.assertIn("ADVISORY_SUSPICIOUS_MM_SCALE", {a["code"] for a in sh["advisories"]})

    def test_self_heal_detects_mm_scale_and_normalizes_legacy_draft(self) -> None:
        mm_draft = {
            "schema_version": "crosscad-ir/1.4",
            "profile_version": "1.4.0",
            "units": "meters",
            "extrude_direction_basis": "sketch_frame",
            "nodes": [
                {
                    "id": "b1",
                    "type": "box",
                    "ref": {"datum": "front", "offset": 0.0},
                    "width": 80.0,
                    "depth": 50.0,
                    "height": 12.0,
                }
            ],
        }
        sh_mm = SELF_HEAL.analyze_graph(mm_draft, profile="1.4")
        self.assertTrue(sh_mm["ok"])
        self.assertTrue(any(a["code"] == "ADVISORY_SUSPICIOUS_MM_SCALE" for a in sh_mm["advisories"]))

        legacy_draft = {
            "schema_version": "crosscad-ir/1.3",
            "units": "meters",
            "source_cad": "freecad",
            "nodes": [
                {
                    "id": "sk_1",
                    "type": "sketch",
                    "frame": {"origin": [0.0, 0.0, 0.0], "xdir": [1.0, 0.0, 0.0], "ydir": [0.0, 1.0, 0.0]},
                    "profile": [{"kind": "rectangle", "cx": 0.0, "cy": 0.0, "width": 0.04, "height": 0.03}],
                },
                {
                    "id": "pad_1",
                    "type": "extrude",
                    "sketch": "sk_1",
                    "operation": "boss",
                    "end_condition": "blind",
                    "depth": 0.01,
                },
            ],
        }
        sh_leg = SELF_HEAL.analyze_graph(legacy_draft, profile="1.4")
        self.assertFalse(sh_leg["ok"])
        self.assertTrue(sh_leg["can_auto_normalize"])
        self.assertTrue(any(r["can_normalize"] for r in sh_leg["repair_plan"]))

        with tempfile.TemporaryDirectory() as td:
            in_path = Path(td) / "legacy.ir.json"
            out_path = Path(td) / "fixed.ir.json"
            in_path.write_text(json.dumps(legacy_draft, indent=2) + "\n", encoding="utf-8")
            rc = SELF_HEAL.main([str(in_path), "--apply-safe-normalize", str(out_path), "--json"])
            self.assertEqual(rc, 0)
            fixed = json.loads(out_path.read_text(encoding="utf-8"))
            self.assertEqual(fixed["schema_version"], "crosscad-ir/1.4")
            self.assertEqual(fixed["extrude_direction_basis"], "sketch_frame")
            self.assertEqual(fixed["nodes"][1]["end"], "blind")
            self.assertNotIn("end_condition", fixed["nodes"][1])
            self.assertTrue(cx.validate(fixed, profile="1.4").ok)

    def test_self_heal_detects_common_llm_structural_mistakes_and_advisories(self) -> None:
        # 1. SKETCH_NOT_PRECEDING + TOPOLOGY_INDEX_IN_EXCHANGE
        bad_order = {
            "schema_version": "crosscad-ir/1.4",
            "units": "meters",
            "extrude_direction_basis": "sketch_frame",
            "nodes": [
                {
                    "id": "sk_a",
                    "type": "sketch",
                    "frame": {"origin": [0.0, 0.0, 0.0], "xdir": [1.0, 0.0, 0.0], "ydir": [0.0, 1.0, 0.0]},
                    "profile": [{"kind": "rectangle", "cx": 0.0, "cy": 0.0, "width": 0.04, "height": 0.04}],
                },
                {
                    "id": "b_mid",
                    "type": "box",
                    "ref": {"datum": "front", "offset": 0.0},
                    "width": 0.02,
                    "depth": 0.02,
                    "height": 0.01,
                },
                {
                    "id": "pad_a",
                    "type": "extrude",
                    "sketch": "sk_a",
                    "operation": "boss",
                    "end": "blind",
                    "depth": 0.01,
                },
                {
                    "id": "fil_bad",
                    "type": "fillet",
                    "radius": 0.002,
                    "edge_indices": [0],
                    "edges": [{"kind": "line", "near": [0.02, 0.02, 0.005]}],
                },
            ],
        }
        sh1 = SELF_HEAL.analyze_graph(bad_order, profile="1.4")
        self.assertFalse(sh1["ok"])
        codes1 = {r["code"] for r in sh1["repair_plan"]}
        self.assertIn("SKETCH_NOT_PRECEDING", codes1)
        self.assertIn("TOPOLOGY_INDEX_IN_EXCHANGE", codes1)

        # 2. CHIRAL_MIRROR_TRANSFORM
        bad_asm = {
            "schema_version": "crosscad-ir/1.4",
            "units": "meters",
            "document_type": "assembly",
            "extrude_direction_basis": "sketch_frame",
            "nodes": [
                {
                    "id": "comp_mirror",
                    "type": "component",
                    "source": {"path": "parts/p.ir.json"},
                    "transform": [-1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0],
                }
            ],
        }
        sh2 = SELF_HEAL.analyze_graph(bad_asm, profile="1.4")
        self.assertFalse(sh2["ok"])
        self.assertIn("CHIRAL_MIRROR_TRANSFORM", {r["code"] for r in sh2["repair_plan"]})

        # 3. hole.thread major <= diameter & blind cosmetic_thread missing start_face
        bad_threads = {
            "schema_version": "crosscad-ir/1.4",
            "units": "meters",
            "extrude_direction_basis": "sketch_frame",
            "nodes": [
                {
                    "id": "b1",
                    "type": "box",
                    "ref": {"datum": "front", "offset": 0.0},
                    "width": 0.04,
                    "depth": 0.04,
                    "height": 0.02,
                },
                {
                    "id": "h_bad",
                    "type": "hole",
                    "point": [0.0, 0.0, 0.02],
                    "axis": [0.0, 0.0, -1.0],
                    "diameter": 0.01,
                    "depth": 0.012,
                    "through": False,
                    "thread": {
                        "designation": "M10x1.5",
                        "major_diameter": 0.009,
                        "pitch": 0.0015,
                        "depth": 0.01,
                    },
                },
                {
                    "id": "th_bad",
                    "type": "cosmetic_thread",
                    "placement": "external",
                    "face": {"kind": "cylinder", "near": [0.005, 0.0, 0.01], "radius": 0.005},
                    "designation": "M10x1.5",
                    "major_diameter": 0.01,
                    "pitch": 0.0015,
                    "depth": 0.01,
                },
            ],
        }
        sh3 = SELF_HEAL.analyze_graph(bad_threads, profile="1.4")
        self.assertFalse(sh3["ok"])
        fixes3 = " | ".join(r["exact_fix"] for r in sh3["repair_plan"])
        self.assertIn("major_diameter", fixes3)
        self.assertIn("start_face", fixes3)

        # 4. combine tool without merge_result=false & sweep arc without driving_radius=true
        adv_draft = {
            "schema_version": "crosscad-ir/1.4",
            "units": "meters",
            "extrude_direction_basis": "sketch_frame",
            "nodes": [
                {
                    "id": "sk_main",
                    "type": "sketch",
                    "frame": {"origin": [0.0, 0.0, 0.0], "xdir": [1.0, 0.0, 0.0], "ydir": [0.0, 1.0, 0.0]},
                    "profile": [{"kind": "rectangle", "cx": 0.0, "cy": 0.0, "width": 0.04, "height": 0.04}],
                },
                {
                    "id": "pad_main",
                    "type": "extrude",
                    "sketch": "sk_main",
                    "operation": "boss",
                    "end": "blind",
                    "depth": 0.01,
                },
                {
                    "id": "sk_tool",
                    "type": "sketch",
                    "frame": {"origin": [0.02, 0.0, 0.0], "xdir": [1.0, 0.0, 0.0], "ydir": [0.0, 1.0, 0.0]},
                    "profile": [{"kind": "rectangle", "cx": 0.0, "cy": 0.0, "width": 0.02, "height": 0.02}],
                },
                {
                    "id": "pad_tool",
                    "type": "extrude",
                    "sketch": "sk_tool",
                    "operation": "boss",
                    "end": "blind",
                    "depth": 0.01,
                },
                {
                    "id": "comb_1",
                    "type": "combine",
                    "combine_type": "add",
                    "main_body": "pad_main",
                    "tool_bodies": ["pad_tool"],
                },
                {
                    "id": "sk_path",
                    "type": "sketch",
                    "frame": {"origin": [0.0, 0.0, 0.0], "xdir": [1.0, 0.0, 0.0], "ydir": [0.0, 1.0, 0.0]},
                    "profile": [
                        {
                            "kind": "arc_3point",
                            "x1": 0.05,
                            "y1": 0.0,
                            "xm": 0.03535533905932738,
                            "ym": 0.03535533905932738,
                            "x2": 0.0,
                            "y2": 0.05,
                        }
                    ],
                },
                {
                    "id": "sk_sec",
                    "type": "sketch",
                    "frame": {"origin": [0.05, 0.0, 0.0], "xdir": [0.0, 0.0, 1.0], "ydir": [1.0, 0.0, 0.0]},
                    "profile": [{"kind": "circle", "cx": 0.0, "cy": 0.0, "diameter": 0.008}],
                },
                {
                    "id": "sw_1",
                    "type": "sweep",
                    "sketch": "sk_sec",
                    "path": "sk_path",
                },
            ],
        }
        sh4 = SELF_HEAL.analyze_graph(adv_draft, profile="1.4")
        adv_codes4 = {a["code"] for a in sh4["advisories"]}
        self.assertIn("ADVISORY_COMBINE_TOOL_MERGE_RESULT", adv_codes4)
        self.assertIn("ADVISORY_SWEEP_ARC_DRIVING_RADIUS", adv_codes4)


if __name__ == "__main__":
    unittest.main()
