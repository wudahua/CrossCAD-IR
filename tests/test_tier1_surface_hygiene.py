"""Tier-1 surface hygiene & open-sheet comparator/evidence/matrix tests (MIT)."""

from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

import crosscad_ir as cx
from crosscad_ir.cli import main as cli_main

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPO_ROOT / "skills" / "crosscad-ir-author" / "scripts" / "self_heal_check.py"

F_NORM = {"origin": [0.0, 0.0, 0.0], "xdir": [1.0, 0.0, 0.0], "ydir": [0.0, 1.0, 0.0]}


def _load_self_heal():
    spec = importlib.util.spec_from_file_location("self_heal_check_tier1", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SELF_HEAL = _load_self_heal()


def _base_offset_graph(*, schema_version: str = "crosscad-ir/1.4", **offset_extra) -> dict:
    node = {"id": "sf_off", "type": "surface_offset", "surface": "sf_base", "distance": 0.005, "closed": False}
    node.update(offset_extra)
    return {
        "schema_version": schema_version,
        "units": "meters",
        "extrude_direction_basis": "sketch_frame",
        "nodes": [
            {
                "id": "sk_rect",
                "type": "sketch",
                "frame": F_NORM,
                "profile": [{"kind": "rectangle", "cx": 0.0, "cy": 0.0, "width": 0.04, "height": 0.02}],
            },
            {"id": "sf_base", "type": "surface_planar", "sketch": "sk_rect"},
            node,
        ],
    }


def _base_thicken_graph(*, side: str | None = "both", include_side: bool = True) -> dict:
    thk: dict = {"id": "thk_1", "type": "thicken", "surface": "sf_base", "thickness": 0.003}
    if include_side:
        thk["side"] = side
    return {
        "schema_version": "crosscad-ir/1.4",
        "units": "meters",
        "extrude_direction_basis": "sketch_frame",
        "nodes": [
            {
                "id": "sk_rect",
                "type": "sketch",
                "frame": F_NORM,
                "profile": [{"kind": "rectangle", "cx": 0.0, "cy": 0.0, "width": 0.04, "height": 0.02}],
            },
            {"id": "sf_base", "type": "surface_planar", "sketch": "sk_rect"},
            thk,
        ],
    }


def _base_open_sheet_baseline() -> dict:
    return {
        "surface_area_m2": 0.0008,
        "tight_bbox_m": {"min": [-0.02, -0.01, 0.005], "max": [0.02, 0.01, 0.005]},
        "area_centroid_m": [0.0, 0.0, 0.005],
        "boundary_loops": 1,
        "connected_components": 1,
        "signed_shift_m": 0.005,
        "normal_dir": [0.0, 0.0, 1.0],
    }


class TestTier1SurfaceHygiene(unittest.TestCase):
    def test_surface_offset_reverse_normalization_conflict_and_gating(self) -> None:
        # 1. Profile 1.3/1.4 rejects legacy 'reverse' alias
        g14_alias = _base_offset_graph(schema_version="crosscad-ir/1.4", reverse=True)
        rep = cx.validate(g14_alias)
        self.assertFalse(rep.ok)
        self.assertTrue(any(e["path"].endswith(".reverse") for e in rep.errors))

        # 2. normalize transparently converts reverse -> reversed
        norm_g, applied = cx.normalize(g14_alias, target_profile="1.4")
        self.assertEqual(applied[0]["rule"], "surface_offset.reverse_to_reversed")
        self.assertIs(norm_g["nodes"][2]["reversed"], True)
        self.assertNotIn("reverse", norm_g["nodes"][2])
        self.assertTrue(cx.validate(norm_g).ok)

        # 3. Redundant matching keys normalize cleanly
        g_match = _base_offset_graph(schema_version="crosscad-ir/1.4", reversed=False, reverse=False)
        norm_m, applied_m = cx.normalize(g_match, target_profile="1.4")
        self.assertEqual(applied_m[0]["rule"], "surface_offset.reverse_to_reversed")
        self.assertNotIn("reverse", norm_m["nodes"][2])
        self.assertTrue(cx.validate(norm_m).ok)

        # 4. Conflicting booleans are NOT rewritten and fail closed in validator
        g_conflict = _base_offset_graph(schema_version="crosscad-ir/1.4", reversed=False, reverse=True)
        out_c, applied_c = cx.normalize(g_conflict, target_profile="1.4")
        self.assertEqual(applied_c, [])
        self.assertFalse(cx.validate(out_c).ok)
        sh_c = SELF_HEAL.analyze_graph(g_conflict, profile="1.4")
        self.assertFalse(sh_c["ok"])
        self.assertTrue(any("conflicting" in r["exact_fix"].lower() for r in sh_c["repair_plan"]))

        # 5. Legacy 1.2 non-conflicting alias emits warning (non-breaking)
        g12_alias = _base_offset_graph(schema_version="crosscad-ir/1.2", reverse=True)
        rep12 = cx.validate(g12_alias)
        self.assertTrue(rep12.ok)
        self.assertTrue(any(w["path"].endswith(".reverse") for w in rep12.warnings))

    def test_thicken_explicit_side_and_omitted_warning(self) -> None:
        # 1. Explicit valid side passes with zero warnings
        for s in ("side1", "side2", "both"):
            rep = cx.validate(_base_thicken_graph(side=s))
            self.assertTrue(rep.ok)
            self.assertEqual(rep.warnings, [])

        # 2. Invalid enum rejected
        rep_bad = cx.validate(_base_thicken_graph(side="symmetric"))
        self.assertFalse(rep_bad.ok)
        self.assertIn("INVALID_ENUM", {e["code"] for e in rep_bad.errors})

        # 3. Omitted side emits non-breaking THICKEN_SIDE_OMITTED warning; normalize never guesses
        g_omit = _base_thicken_graph(include_side=False)
        rep_omit = cx.validate(g_omit)
        self.assertTrue(rep_omit.ok)
        self.assertIn("THICKEN_SIDE_OMITTED", {w["code"] for w in rep_omit.warnings})
        norm_omit, applied = cx.normalize(g_omit, target_profile="1.4")
        self.assertEqual(applied, [])
        self.assertNotIn("side", norm_omit["nodes"][2])

        # 4. AI self-heal emits ADVISORY_THICKEN_SIDE_OMITTED
        sh = SELF_HEAL.analyze_graph(g_omit, profile="1.4")
        self.assertIn("ADVISORY_THICKEN_SIDE_OMITTED", {a["code"] for a in sh["advisories"]})

    def test_continuity_fail_closed_gap_on_loft_and_fill(self) -> None:
        loft_base = {
            "schema_version": "crosscad-ir/1.4",
            "units": "meters",
            "extrude_direction_basis": "sketch_frame",
            "nodes": [
                {
                    "id": "sk_1",
                    "type": "sketch",
                    "frame": F_NORM,
                    "profile": [{"kind": "rectangle", "cx": 0.0, "cy": 0.0, "width": 0.04, "height": 0.02}],
                },
                {
                    "id": "sk_2",
                    "type": "sketch",
                    "frame": {"origin": [0.0, 0.0, 0.03], "xdir": [1.0, 0.0, 0.0], "ydir": [0.0, 1.0, 0.0]},
                    "profile": [{"kind": "rectangle", "cx": 0.0, "cy": 0.0, "width": 0.04, "height": 0.02}],
                },
                {"id": "lf_1", "type": "surface_loft", "profiles": ["sk_1", "sk_2"]},
            ],
        }
        # Omitted and trivial continuity pass cleanly
        self.assertTrue(cx.validate(loft_base).ok)
        for trivial in ("none", "free", "g0", "G0", "position"):
            g_ok = deepcopy(loft_base)
            g_ok["nodes"][2]["start_continuity"] = trivial
            self.assertTrue(cx.validate(g_ok).ok, msg=f"trivial={trivial}")

        # G1/G2/tangent/curvature emit GAP_EXT_PRECONDITION_FAILED
        for bad_val in ("g1", "G2", "tangent", "curvature", True, {"start": "g2"}):
            g_gap = deepcopy(loft_base)
            g_gap["nodes"][2]["continuity"] = bad_val
            rep = cx.validate(g_gap)
            self.assertFalse(rep.ok, msg=f"bad_val={bad_val!r}")
            self.assertIn("GAP_EXT_PRECONDITION_FAILED", {g["code"] for g in rep.gaps})

        sh_gap = SELF_HEAL.analyze_graph(
            {**deepcopy(loft_base), "nodes": loft_base["nodes"][:2] + [{**loft_base["nodes"][2], "end_continuity": "G2"}]},
            profile="1.4",
        )
        self.assertFalse(sh_gap["ok"])
        self.assertTrue(any("not yet calibrated" in r["exact_fix"].lower() for r in sh_gap["repair_plan"]))

        # Also applies to surface_fill and solid loft
        fill_gap = {
            "schema_version": "crosscad-ir/1.4",
            "units": "meters",
            "extrude_direction_basis": "sketch_frame",
            "nodes": [
                loft_base["nodes"][0],
                {"id": "fl_1", "type": "surface_fill", "boundaries": ["sk_1"], "boundary_continuity": "g2"},
            ],
        }
        self.assertIn("GAP_EXT_PRECONDITION_FAILED", {g["code"] for g in cx.validate(fill_gap).gaps})

    def test_open_sheet_baseline_compare_and_graph_inference(self) -> None:
        exp = _base_open_sheet_baseline()
        act = deepcopy(exp)
        act["volume_m3"] = 0.0

        # 1. Valid open sheet passes strict with zero volume and N/A volume/inertia
        res_ok = cx.baseline.compare(exp, act, output_kind="open_sheet")
        self.assertEqual(res_ok["verdict"], "PASS_CORE_STRICT")
        self.assertEqual(res_ok["output_kind"], "open_sheet")
        self.assertEqual(res_ok["metric_states"]["volume_rel"], "not_applicable")
        self.assertEqual(res_ok["metric_states"]["principal_inertia_rel"], "not_applicable")
        self.assertEqual(res_ok["metric_states"]["surface_area_rel"], "measured")

        # 2. Missing required open-sheet metric -> UNKNOWN
        for drop_key in ("surface_area_m2", "tight_bbox_m", "area_centroid_m"):
            act_m = deepcopy(act)
            act_m.pop(drop_key)
            res_u = cx.baseline.compare(exp, act_m, output_kind="open_sheet")
            self.assertEqual(res_u["verdict"], "UNKNOWN", msg=f"drop_key={drop_key}")

        # 3. Reversed normal, missing boundary loop, wrong signed shift, fake solid -> FAIL
        act_rev = deepcopy(act)
        act_rev["normal_dir"] = [0.0, 0.0, -1.0]
        self.assertEqual(cx.baseline.compare(exp, act_rev, output_kind="open_sheet")["verdict"], "FAIL")

        act_loop = deepcopy(act)
        act_loop["boundary_loops"] = 2
        self.assertEqual(cx.baseline.compare(exp, act_loop, output_kind="open_sheet")["verdict"], "FAIL")

        act_shift = deepcopy(act)
        act_shift["signed_shift_m"] = -0.005
        self.assertEqual(cx.baseline.compare(exp, act_shift, output_kind="open_sheet")["verdict"], "FAIL")

        act_solid = deepcopy(act)
        act_solid["solid_count"] = 1
        self.assertEqual(cx.baseline.compare(exp, act_solid, output_kind="open_sheet")["verdict"], "FAIL")

        act_vol = deepcopy(act)
        act_vol["volume_m3"] = 1e-6
        self.assertEqual(cx.baseline.compare(exp, act_vol, output_kind="open_sheet")["verdict"], "FAIL")

        # 4. Graph-based inference does not depend on filename tokens
        arbitrary_open = _base_offset_graph()
        self.assertEqual(cx.baseline.infer_graph_output_kind(arbitrary_open), "open_sheet")
        self.assertEqual(cx.baseline.infer_graph_output_kind(_base_thicken_graph()), "solid")
        self.assertEqual(
            cx.baseline.infer_graph_output_kind({"schema_version": "crosscad-ir/1.4", "document_type": "assembly", "nodes": []}),
            "assembly",
        )
        with tempfile.TemporaryDirectory() as td:
            fp = Path(td) / "plain_case_01.json"
            fp.write_text(json.dumps(arbitrary_open), encoding="utf-8")
            self.assertEqual(cx.baseline.infer_fixture_output_kind("plain_case_01.json", repo_root=Path(td)), "open_sheet")
            mstates = cx.matrix.classify_metric_states(
                "plain_case_01.json",
                {"volume_rel": None, "surface_area_rel": 0.0, "bbox_abs_m": None, "cg_dist_m": 0.0, "principal_inertia_rel": None, "principal_axis_deg": None},
                repo_root=Path(td),
            )
            self.assertEqual(mstates["volume_rel"], "not_applicable")
            self.assertEqual(mstates["bbox_abs_m"], "unmeasured")

        # 5. CLI smoke test for baseline compare --output-kind open_sheet
        with tempfile.TemporaryDirectory() as td:
            ep = Path(td) / "exp.json"
            ap = Path(td) / "act.json"
            ep.write_text(json.dumps(exp), encoding="utf-8")
            ap.write_text(json.dumps(act), encoding="utf-8")
            self.assertEqual(cli_main(["baseline", "compare", str(ep), str(ap), "--output-kind", "open_sheet"]), 0)

    def test_evidence_open_sheet_enforcement_and_legacy_audit(self) -> None:
        # 1. Default verify_dir stays 100% green on all historical evidence
        count, errs = cx.evidence.verify_dir(REPO_ROOT / "evidence", repo_root=REPO_ROOT)
        self.assertEqual((count, errs), (210, []))
        self.assertEqual(cli_main(["evidence", "verify", str(REPO_ROOT / "evidence")]), 0)

        # 2. audit_evidence_completeness flags missing required metrics on historical open-sheet evidences
        sw_off = json.loads(
            (REPO_ROOT / "evidence/sw/20261228-v13_surface_offset_open-hand_authored_to_sw.json").read_text(encoding="utf-8")
        )
        aud_sw = cx.evidence.audit_evidence_completeness(sw_off, repo_root=REPO_ROOT)
        self.assertEqual(aud_sw["output_kind"], "open_sheet")
        self.assertIn("cg_dist_m", aud_sw["missing_required"])
        self.assertTrue(aud_sw["has_unmeasured_required"])

        catia_off = json.loads(
            (REPO_ROOT / "evidence/catia/20261228-surface_offset_open_v13-hand_authored-catia.json").read_text(encoding="utf-8")
        )
        aud_c = cx.evidence.audit_evidence_completeness(catia_off, repo_root=REPO_ROOT)
        self.assertEqual(aud_c["output_kind"], "open_sheet")
        self.assertIn("bbox_abs_m", aud_c["missing_required"])

        # 3. --strict-completeness rejects missing required metrics on legacy open-sheet evidence
        with tempfile.TemporaryDirectory() as td:
            bad_ev = Path(td) / "sw_off.json"
            bad_ev.write_text(json.dumps(sw_off), encoding="utf-8")
            strict_errs = cx.evidence.verify_file(bad_ev, repo_root=REPO_ROOT, strict_completeness=True)
            self.assertTrue(any("cg_dist_m" in e for e in strict_errs))
            self.assertEqual(cli_main(["evidence", "verify", td, "--strict-completeness"]), 1)

            # 4. Explicit output_kind mismatch & fake-solid open_sheet_metrics rejected
            mism = deepcopy(sw_off)
            mism["output_kind"] = "solid"
            bad_ev.write_text(json.dumps(mism), encoding="utf-8")
            self.assertTrue(any("disagrees" in e for e in cx.evidence.verify_file(bad_ev, repo_root=REPO_ROOT)))

            good_ev = deepcopy(sw_off)
            good_ev["output_kind"] = "open_sheet"
            good_ev["metrics"]["cg_dist_m"] = 0.0
            good_ev["open_sheet_metrics"] = {"solid_count": 1, "normal_reversed": True}
            bad_ev.write_text(json.dumps(good_ev), encoding="utf-8")
            osm_errs = "\n".join(cx.evidence.verify_file(bad_ev, repo_root=REPO_ROOT))
            self.assertIn("solid_count", osm_errs)
            self.assertIn("normal_reversed", osm_errs)

            good_ev["open_sheet_metrics"] = {"solid_count": 0, "boundary_loops": 1, "max_normal_deg": 0.0, "normal_reversed": False}
            bad_ev.write_text(json.dumps(good_ev), encoding="utf-8")
            self.assertEqual(cx.evidence.verify_file(bad_ev, repo_root=REPO_ROOT), [])


if __name__ == "__main__":
    unittest.main()
