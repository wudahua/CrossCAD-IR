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


if __name__ == "__main__":
    unittest.main()
