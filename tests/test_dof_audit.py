"""Tests for zero-CAD offline 6-DOF assembly constraint auditor (crosscad_ir.dof_audit) (MIT)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import crosscad_ir as cx
from crosscad_ir.cli import main as cli_main

REPO_ROOT = Path(__file__).resolve().parents[1]


def _write_json(path: Path, obj: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _identity_t(tx: float = 0.0, ty: float = 0.0, tz: float = 0.0) -> list[float]:
    return [1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0, tx, ty, tz, 1.0]


class TestDofAuditRealAssemblies(unittest.TestCase):
    def test_all_10_repo_assembly_packages_audit_cleanly(self) -> None:
        expected = {
            "handoff/catia/catia_block_pin_assembly": (2, 1, 1, 0),
            "handoff/catia/catia_nested_subasm_datum_assembly": (3, 0, 0, 0),
            "handoff/catia/catia_tangent_angle_assembly": (3, 0, 0, 0),
            "handoff/creo/creo_stepped_bushing_assembly": (2, 1, 1, 0),
            "handoff/solidworks/sw_8bar_elevator_assembly_v14": (23, 10, 5, 5),
            "handoff/solidworks/sw_flanged_bushing_assembly": (2, 1, 1, 0),
            "handoff/solidworks/sw_multi_mate_bracket_assembly": (3, 0, 0, 0),
            "skills/crosscad-ir-author/examples/06_slider_assembly_v14": (2, 1, 1, 0),
            "trials/pilot_03_adjustable_asm": (2, 0, 0, 0),
            "trials/route2_complex_cases/cases/r2_03_floating_arm_subasm": (10, 0, 0, 0),
        }
        for rel, (leaves, sys_dof, spin_dof, mech_dof) in expected.items():
            pkg_dir = REPO_ROOT / rel
            rep = cx.audit_assembly_dof(pkg_dir)
            self.assertTrue(rep.ok, f"{rel}: {rep.to_dict()}")
            self.assertEqual(rep.scope, "instantaneous_first_order_kinematics")
            self.assertFalse(rep.finite_motion_certified)
            self.assertTrue(rep.has_ground, rel)
            self.assertEqual(rep.geometric_inconsistencies, [], rel)
            self.assertEqual(rep.unresolved_mates, [], rel)
            self.assertEqual(rep.unsupported_mates, [], rel)
            self.assertEqual(rep.floating_components, [], rel)
            self.assertEqual(rep.leaf_component_count, leaves, rel)
            self.assertEqual(rep.constraint_rank + rep.system_dof, 6 * leaves, rel)
            self.assertEqual(rep.system_dof, sys_dof, rel)
            self.assertEqual(rep.isolated_axial_spin_dof, spin_dof, rel)
            self.assertEqual(rep.coupled_mechanism_dof, mech_dof, rel)
            self.assertEqual(cli_main(["dof-audit", str(pkg_dir), "--strict"]), 0, rel)

    def test_what_if_unlocking_matches_real_kinematics(self) -> None:
        # 1. 8Bar_Elevator: removing mate_angle3 increases instantaneous DOF by exactly +1 (10 -> 11)
        r_8bar = cx.audit_assembly_dof(REPO_ROOT / "handoff/solidworks/sw_8bar_elevator_assembly_v14")
        r_8bar_open = cx.audit_assembly_dof(
            REPO_ROOT / "handoff/solidworks/sw_8bar_elevator_assembly_v14",
            exclude_mates={"mate_angle3"},
        )
        self.assertEqual(r_8bar.system_dof, 10)
        self.assertEqual(r_8bar_open.system_dof, 11)
        self.assertEqual(r_8bar.constraint_rank - r_8bar_open.constraint_rank, 1)
        self.assertIn("pivot_26_1", r_8bar.isolated_spin_components)
        self.assertIn("washer_24", r_8bar.isolated_spin_components)

        # 2. Route 2 floating_arm_subasm: removing carriage Z distance unlocks exact 1 translation_z DOF
        r_r2 = cx.audit_assembly_dof(
            REPO_ROOT / "trials/route2_complex_cases/cases/r2_03_floating_arm_subasm",
            exclude_mates={"mate_dist_carriage_z"},
        )
        self.assertTrue(r_r2.ok)
        self.assertEqual(r_r2.status_classification, "mechanism_movable")
        self.assertEqual(r_r2.system_dof, 1)
        self.assertEqual(r_r2.coupled_mechanism_dof, 1)

        # 3. CATIA tangent_angle_assembly: removing angle_arm30 unlocks arm spin (1 DOF);
        #    removing coinc_rollerzx unlocks roller translation/rotation (2 DOF)
        r_tan_arm = cx.audit_assembly_dof(
            REPO_ROOT / "handoff/catia/catia_tangent_angle_assembly",
            exclude_mates={"angle_arm30"},
        )
        self.assertEqual(r_tan_arm.system_dof, 1)
        self.assertEqual(r_tan_arm.isolated_spin_components, ["angled_arm_1"])

        r_tan_rol = cx.audit_assembly_dof(
            REPO_ROOT / "handoff/catia/catia_tangent_angle_assembly",
            exclude_mates={"coinc_rollerzx"},
        )
        self.assertEqual(r_tan_rol.system_dof, 2)

        # 4. Creo stepped_bushing: fixed=true + mate_lock_1 on n1 is detected as redundant
        r_creo = cx.audit_assembly_dof(REPO_ROOT / "handoff/creo/creo_stepped_bushing_assembly")
        self.assertIn("mate_lock_1", r_creo.redundant_mate_ids)

    def test_package_verify_check_dof_integration(self) -> None:
        rep = cx.verify_package(
            REPO_ROOT / "handoff/solidworks/sw_8bar_elevator_assembly_v14",
            check_dof=True,
        )
        self.assertTrue(rep.ok)
        self.assertIsNotNone(rep.dof_audit)
        assert rep.dof_audit is not None
        self.assertEqual(rep.dof_audit["system_dof"], 10)
        self.assertEqual(
            cli_main(["package", "verify", str(REPO_ROOT / "skills/crosscad-ir-author/examples/06_slider_assembly_v14"), "--check-dof"]),
            0,
        )


class TestDofAuditFaultInjection(unittest.TestCase):
    def test_ungrounded_and_floating_components(self) -> None:
        doc = {
            "schema_version": "crosscad-ir/1.4",
            "document_type": "assembly",
            "units": "meters",
            "nodes": [
                {"id": "c1", "type": "component", "source": {"path": "parts/a.ir.json"}, "transform": _identity_t()},
                {"id": "c2", "type": "component", "source": {"path": "parts/b.ir.json"}, "transform": _identity_t(0.1, 0.0, 0.0)},
            ],
        }
        rep = cx.audit_assembly_dof(doc)
        self.assertFalse(rep.ok)
        self.assertFalse(rep.has_ground)
        self.assertEqual(rep.status_classification, "under_constrained_floating")
        self.assertEqual(rep.system_dof, 12)
        self.assertEqual(sorted(rep.floating_components), ["c1", "c2"])
        self.assertTrue(any("NO_GROUNDED_COMPONENT" in w for w in rep.warnings))

        # Ground c1, leave c2 floating
        doc["nodes"][0]["fixed"] = True
        rep2 = cx.audit_assembly_dof(doc)
        self.assertTrue(rep2.has_ground)
        self.assertEqual(rep2.system_dof, 6)
        self.assertEqual(rep2.floating_components, ["c2"])
        self.assertEqual(rep2.status_classification, "under_constrained_floating")

    def test_geometric_inconsistency_and_redundant_mates(self) -> None:
        doc = {
            "schema_version": "crosscad-ir/1.4",
            "document_type": "assembly",
            "units": "meters",
            "nodes": [
                {"id": "c1", "type": "component", "source": {"path": "parts/a.ir.json"}, "transform": _identity_t(), "fixed": True},
                {"id": "c2", "type": "component", "source": {"path": "parts/b.ir.json"}, "transform": _identity_t(0.05, 0.0, 0.0)},
                {
                    "id": "m_bad_conc",
                    "type": "mate",
                    "mate_type": "concentric",
                    "sides": [
                        {"component": "c1", "kind": "axis", "anchor": {"kind": "cylinder", "near": [0.0, 0.0, 0.01], "dir": [0.0, 0.0, 1.0]}},
                        {"component": "c2", "kind": "axis", "anchor": {"kind": "cylinder", "near": [0.0, 0.0, 0.01], "dir": [1.0, 0.0, 0.0]}},
                    ],
                },
                {
                    "id": "m_lock_dup",
                    "type": "mate",
                    "mate_type": "lock",
                    "sides": [{"component": "c1", "kind": "component"}],
                },
            ],
        }
        rep = cx.audit_assembly_dof(doc)
        self.assertFalse(rep.ok)
        self.assertTrue(any(i["reason"] == "axes_not_parallel" for i in rep.geometric_inconsistencies))
        self.assertIn("m_lock_dup", rep.redundant_mate_ids)

        with tempfile.TemporaryDirectory() as td:
            asm_p = Path(td) / "bad.ir.json"
            _write_json(asm_p, doc)
            self.assertEqual(cli_main(["dof-audit", str(asm_p)]), 1)

    def test_missing_anchor_dir_and_unsupported_gear_mate(self) -> None:
        doc = {
            "schema_version": "crosscad-ir/1.4",
            "document_type": "assembly",
            "units": "meters",
            "nodes": [
                {"id": "c1", "type": "component", "source": {"path": "parts/a.ir.json"}, "transform": _identity_t(), "fixed": True},
                {"id": "c2", "type": "component", "source": {"path": "parts/b.ir.json"}, "transform": _identity_t(0.05, 0.0, 0.0)},
                {
                    "id": "m_nodir",
                    "type": "mate",
                    "mate_type": "concentric",
                    "sides": [
                        {"component": "c1", "kind": "axis", "anchor": {"kind": "cylinder", "near": [0.0, 0.0, 0.01]}},
                        {"component": "c2", "kind": "axis", "anchor": {"kind": "cylinder", "near": [0.0, 0.0, 0.01]}},
                    ],
                },
                {
                    "id": "m_gear",
                    "type": "mate",
                    "mate_type": "gear",
                    "sides": [
                        {"component": "c1", "kind": "axis", "anchor": {"kind": "cylinder", "near": [0.0, 0.0, 0.01], "dir": [0.0, 0.0, 1.0]}},
                        {"component": "c2", "kind": "axis", "anchor": {"kind": "cylinder", "near": [0.0, 0.0, 0.01], "dir": [0.0, 0.0, 1.0]}},
                    ],
                },
            ],
        }
        rep = cx.audit_assembly_dof(doc)
        self.assertFalse(rep.ok)
        self.assertEqual([u["id"] for u in rep.unresolved_mates], ["m_nodir"])
        self.assertEqual([u["id"] for u in rep.unsupported_mates], ["m_gear"])

    def _make_cylinder_part(self, radius: float = 0.022, height: float = 0.1) -> dict:
        return {
            "schema_version": "crosscad-ir/1.4",
            "document_type": "part",
            "units": "meters",
            "extrude_direction_basis": "sketch_frame",
            "nodes": [
                {
                    "id": "sk1",
                    "type": "sketch",
                    "frame": {"origin": [0.0, 0.0, 0.0], "xdir": [1.0, 0.0, 0.0], "ydir": [0.0, 1.0, 0.0]},
                    "profile": [{"kind": "circle", "cx": 0.0, "cy": 0.0, "radius": radius}],
                },
                {"id": "ext1", "type": "extrude", "sketch": "sk1", "operation": "boss", "end": "blind", "depth": height},
            ],
        }

    def test_sw_r3_surface_point_recovered_from_part_graph(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            part_a = self._make_cylinder_part(radius=0.022, height=0.1)
            part_b = self._make_cylinder_part(radius=0.022, height=0.08)
            _write_json(root / "parts/a.ir.json", part_a)
            _write_json(root / "parts/b.ir.json", part_b)
            asm = {
                "schema_version": "crosscad-ir/1.4",
                "document_type": "assembly",
                "units": "meters",
                "extrude_direction_basis": "sketch_frame",
                "nodes": [
                    {"id": "c1", "type": "component", "source": {"path": "parts/a.ir.json"}, "transform": _identity_t(), "fixed": True},
                    {"id": "c2", "type": "component", "source": {"path": "parts/b.ir.json"}, "transform": _identity_t()},
                    {
                        "id": "m_conc",
                        "type": "mate",
                        "mate_type": "concentric",
                        "sides": [
                            {"component": "c1", "kind": "face", "anchor": {"kind": "cylinder", "near": [0.022, 0.0, 0.05], "dir": [0.0, 0.0, 1.0], "radius": 0.022}},
                            {"component": "c2", "kind": "face", "anchor": {"kind": "cylinder", "near": [-0.022, 0.0, 0.02], "dir": [0.0, 0.0, 1.0], "radius": 0.022}},
                        ],
                    },
                    {
                        "id": "m_z",
                        "type": "mate",
                        "mate_type": "coincident",
                        "sides": [
                            {"component": "c1", "kind": "face", "anchor": {"kind": "plane", "near": [0.0, 0.0, 0.05], "dir": [0.0, 0.0, 1.0]}},
                            {"component": "c2", "kind": "point", "anchor": {"kind": "point", "near": [0.0, 0.0, 0.05], "dir": [0.0, 0.0, 1.0]}},
                        ],
                    },
                ],
            }
            asm_path = root / "asm.ir.json"
            _write_json(asm_path, asm)
            rep = cx.audit_assembly_dof(asm_path, base_dir=root)
            self.assertTrue(rep.ok, rep.to_dict())
            self.assertEqual(rep.geometric_inconsistencies, [])
            self.assertEqual(rep.unresolved_mates, [])
            self.assertEqual(rep.system_dof, 1)
            self.assertEqual(rep.isolated_axial_spin_dof, 1)
            self.assertEqual(rep.redundant_mate_ids, [])

    def test_explicit_axis_point_without_part_graph(self) -> None:
        doc = {
            "schema_version": "crosscad-ir/1.4",
            "document_type": "assembly",
            "units": "meters",
            "nodes": [
                {"id": "c1", "type": "component", "source": {"path": "parts/missing_a.ir.json"}, "transform": _identity_t(), "fixed": True},
                {"id": "c2", "type": "component", "source": {"path": "parts/missing_b.ir.json"}, "transform": _identity_t()},
                {
                    "id": "m_conc",
                    "type": "mate",
                    "mate_type": "concentric",
                    "sides": [
                        {
                            "component": "c1",
                            "kind": "face",
                            "anchor": {"kind": "cylinder", "near": [0.022, 0.0, 0.05], "axis_point": [0.0, 0.0, 0.05], "dir": [0.0, 0.0, 1.0], "radius": 0.022},
                        },
                        {
                            "component": "c2",
                            "kind": "face",
                            "anchor": {"kind": "cylinder", "near": [-0.022, 0.0, 0.02], "axis_point": [0.0, 0.0, 0.02], "dir": [0.0, 0.0, 1.0], "radius": 0.022},
                        },
                    ],
                },
                {
                    "id": "m_z",
                    "type": "mate",
                    "mate_type": "coincident",
                    "sides": [
                        {"component": "c1", "kind": "face", "anchor": {"kind": "plane", "near": [0.0, 0.0, 0.05], "dir": [0.0, 0.0, 1.0]}},
                        {"component": "c2", "kind": "point", "anchor": {"kind": "point", "near": [0.0, 0.0, 0.05], "dir": [0.0, 0.0, 1.0]}},
                    ],
                },
            ],
        }
        rep = cx.audit_assembly_dof(doc)
        self.assertTrue(rep.ok, rep.to_dict())
        self.assertEqual(rep.geometric_inconsistencies, [])
        self.assertEqual(rep.unresolved_mates, [])
        self.assertEqual(rep.system_dof, 1)
        self.assertEqual(rep.isolated_axial_spin_dof, 1)

    def test_surface_point_without_part_graph_or_axis_point(self) -> None:
        def _build(near1: list[float]) -> dict:
            return {
                "schema_version": "crosscad-ir/1.4",
                "document_type": "assembly",
                "units": "meters",
                "nodes": [
                    {"id": "c1", "type": "component", "source": {"path": "parts/missing_a.ir.json"}, "transform": _identity_t(), "fixed": True},
                    {"id": "c2", "type": "component", "source": {"path": "parts/missing_b.ir.json"}, "transform": _identity_t()},
                    {
                        "id": "m_conc",
                        "type": "mate",
                        "mate_type": "concentric",
                        "sides": [
                            {"component": "c1", "kind": "face", "anchor": {"kind": "cylinder", "near": [0.022, 0.0, 0.05], "dir": [0.0, 0.0, 1.0], "radius": 0.022}},
                            {"component": "c2", "kind": "face", "anchor": {"kind": "cylinder", "near": near1, "dir": [0.0, 0.0, 1.0], "radius": 0.022}},
                        ],
                    },
                ],
            }

        # Within r0 + r1 = 0.044 -> classified as unresolved (no fake radial gap)
        rep_wall = cx.audit_assembly_dof(_build([-0.022, 0.0, 0.02]))
        self.assertFalse(rep_wall.ok)
        self.assertEqual(rep_wall.geometric_inconsistencies, [])
        self.assertEqual(len(rep_wall.unresolved_mates), 1)
        self.assertEqual(rep_wall.unresolved_mates[0]["reason"], "cylinder_surface_point_missing_axis_point")

        # Beyond r0 + r1 = 0.044 -> real concentric_radial_gap
        rep_real_gap = cx.audit_assembly_dof(_build([-0.04, 0.0, 0.02]))
        self.assertFalse(rep_real_gap.ok)
        self.assertEqual(rep_real_gap.unresolved_mates, [])
        self.assertEqual(len(rep_real_gap.geometric_inconsistencies), 1)
        self.assertEqual(rep_real_gap.geometric_inconsistencies[0]["reason"], "concentric_radial_gap")

    def test_extrude_arc_and_slot_cylinder_extraction(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            part_arc = {
                "schema_version": "crosscad-ir/1.4",
                "document_type": "part",
                "units": "meters",
                "extrude_direction_basis": "sketch_frame",
                "nodes": [
                    {
                        "id": "sk_arc",
                        "type": "sketch",
                        "frame": {"origin": [0.0, 0.0, 0.0], "xdir": [1.0, 0.0, 0.0], "ydir": [0.0, 1.0, 0.0]},
                        "profile": [{"kind": "arc", "cx": 0.0, "cy": 0.0, "x1": 0.015, "y1": 0.0, "x2": 0.0, "y2": 0.015, "dir": 1}],
                    },
                    {"id": "ext_arc", "type": "extrude", "sketch": "sk_arc", "operation": "boss", "end": "blind", "depth": 0.05},
                ],
            }
            part_slot = {
                "schema_version": "crosscad-ir/1.4",
                "document_type": "part",
                "units": "meters",
                "extrude_direction_basis": "sketch_frame",
                "nodes": [
                    {
                        "id": "sk_slot",
                        "type": "sketch",
                        "frame": {"origin": [0.0, 0.0, 0.0], "xdir": [1.0, 0.0, 0.0], "ydir": [0.0, 1.0, 0.0]},
                        "profile": [{"kind": "slot", "x1": 0.0, "y1": 0.0, "x2": 0.04, "y2": 0.0, "width": 0.02}],
                    },
                    {"id": "ext_slot", "type": "extrude", "sketch": "sk_slot", "operation": "boss", "end": "blind", "depth": 0.05},
                ],
            }
            _write_json(root / "parts/arc.ir.json", part_arc)
            _write_json(root / "parts/slot.ir.json", part_slot)
            asm = {
                "schema_version": "crosscad-ir/1.4",
                "document_type": "assembly",
                "units": "meters",
                "extrude_direction_basis": "sketch_frame",
                "nodes": [
                    {"id": "c1", "type": "component", "source": {"path": "parts/arc.ir.json"}, "transform": _identity_t(), "fixed": True},
                    {"id": "c2", "type": "component", "source": {"path": "parts/slot.ir.json"}, "transform": _identity_t()},
                    {
                        "id": "m_conc",
                        "type": "mate",
                        "mate_type": "concentric",
                        "sides": [
                            {"component": "c1", "kind": "face", "anchor": {"kind": "cylinder", "near": [0.015, 0.0, 0.02], "dir": [0.0, 0.0, 1.0], "radius": 0.015}},
                            {"component": "c2", "kind": "face", "anchor": {"kind": "cylinder", "near": [-0.01, 0.0, 0.02], "dir": [0.0, 0.0, 1.0], "radius": 0.01}},
                        ],
                    },
                ],
            }
            asm_path = root / "asm.ir.json"
            _write_json(asm_path, asm)
            rep = cx.audit_assembly_dof(asm_path, base_dir=root)
            self.assertTrue(rep.ok, rep.to_dict())
            self.assertEqual(rep.geometric_inconsistencies, [])
            self.assertEqual(rep.unresolved_mates, [])

    def test_verify_package_emits_diagnostic_dof_audit_with_broken_ref(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            part_a = self._make_cylinder_part()
            _write_json(root / "parts/a.ir.json", part_a)
            asm = {
                "schema_version": "crosscad-ir/1.4",
                "document_type": "assembly",
                "units": "meters",
                "extrude_direction_basis": "sketch_frame",
                "nodes": [
                    {"id": "c1", "type": "component", "source": {"path": "parts/a.ir.json"}, "transform": _identity_t(), "fixed": True},
                    {"id": "c2", "type": "component", "source": {"path": "parts/missing_b.ir.json"}, "transform": _identity_t(0.1, 0.0, 0.0)},
                ],
            }
            _write_json(root / "assemblies/asm.ir.json", asm)
            _write_json(
                root / "manifest.json",
                {
                    "package_schema": "crosscad-package/1",
                    "package_version": "crosscad-package/1",
                    "kind": "assembly",
                    "schema_version": "crosscad-ir/1.4",
                    "entry": "assemblies/asm.ir.json",
                    "parts": [{"path": "parts/a.ir.json"}],
                },
            )
            rep = cx.verify_package(root, check_dof=True)
            self.assertFalse(rep.ok)
            self.assertTrue(any(e["code"] == "PACKAGE_COMPONENT_REF_BROKEN" for e in rep.errors))
            self.assertIsNotNone(rep.dof_audit)
            assert rep.dof_audit is not None
            self.assertEqual(rep.dof_audit["leaf_component_count"], 2)
            self.assertEqual(rep.dof_audit["floating_components"], ["c2"])

    def test_validate_face_anchor_axis_point_schema(self) -> None:
        base_doc = {
            "schema_version": "crosscad-ir/1.4",
            "document_type": "assembly",
            "units": "meters",
            "extrude_direction_basis": "sketch_frame",
            "nodes": [
                {"id": "c1", "type": "component", "source": {"path": "parts/a.ir.json"}, "transform": _identity_t(), "fixed": True},
                {"id": "c2", "type": "component", "source": {"path": "parts/b.ir.json"}, "transform": _identity_t()},
                {
                    "id": "m1",
                    "type": "mate",
                    "mate_type": "concentric",
                    "sides": [
                        {"component": "c1", "kind": "face", "anchor": {"kind": "cylinder", "near": [0.022, 0.0, 0.05], "axis_point": [0.0, 0.0, 0.05], "dir": [0.0, 0.0, 1.0]}},
                        {"component": "c2", "kind": "face", "anchor": {"kind": "cylinder", "near": [-0.022, 0.0, 0.02], "dir": [0.0, 0.0, 1.0]}},
                    ],
                },
            ],
        }
        rep_ok = cx.validate(base_doc)
        self.assertTrue(rep_ok.ok, rep_ok.to_dict())

        bad_doc = json.loads(json.dumps(base_doc))
        bad_doc["nodes"][2]["sides"][0]["anchor"]["axis_point"] = [0.0, 0.0]
        rep_bad = cx.validate(bad_doc)
        self.assertFalse(rep_bad.ok)
        self.assertTrue(any(e["code"] == "CROSSCAD_PROFILE_INVALID" for e in rep_bad.errors), rep_bad.errors)


if __name__ == "__main__":
    unittest.main()
