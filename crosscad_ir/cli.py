"""Command-line interface for CrossCAD-IR (`crosscad-ir`) (MIT)."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from crosscad_ir._paths import repo_root_or_cwd
from crosscad_ir.baseline import compare as compare_baseline
from crosscad_ir.baseline import infer_graph_output_kind, normalize_baseline_dict
from crosscad_ir.conformance import run_conformance
from crosscad_ir.dof_audit import audit_assembly_dof
from crosscad_ir.edit_trial import render_summary_markdown, summarize_trials
from crosscad_ir.edit_trial import verify_dir as verify_edit_trial_dir
from crosscad_ir.edit_trial import verify_file as verify_edit_trial_file
from crosscad_ir.evidence import verify_dir
from crosscad_ir.export_verify import verify_export
from crosscad_ir.matrix import build_matrix, build_version_view, render_version_view_markdown
from crosscad_ir.normalize import normalize
from crosscad_ir.package import verify_package, verify_packages_batch
from crosscad_ir.profiles import diff_profile_dicts, load_schema
from crosscad_ir.validate import validate


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _cmd_validate(args: argparse.Namespace) -> int:
    target = Path(args.path)
    if target.is_dir():
        files = sorted(target.glob("parts/*.ir.json")) + sorted(target.glob("assemblies/*.ir.json"))
        if not files:
            print(f"No .ir.json files found in package directory: {target}", file=sys.stderr)
            return 2
        overall_ok = True
        reports = {}
        for f in files:
            rep = validate(_load_json(f), profile=args.profile)
            reports[str(f.relative_to(target))] = rep.to_dict()
            if not rep.ok:
                overall_ok = False
        if args.json:
            print(json.dumps({"ok": overall_ok, "files": reports}, ensure_ascii=False, indent=2))
        else:
            for rel, rd in reports.items():
                status = "VALID" if rd["ok"] else "INVALID"
                print(f"[{status}] {rel} (errors={len(rd['errors'])}, gaps={len(rd['gaps'])})")
        return 0 if overall_ok else 1

    rep = validate(_load_json(target), profile=args.profile)
    if args.json:
        print(json.dumps(rep.to_dict(), ensure_ascii=False, indent=2))
    else:
        status = "VALID" if rep.ok else "INVALID"
        print(f"{status} | schema={rep.schema_version} | profile={rep.profile_version} | errors={len(rep.errors)} | gaps={len(rep.gaps)} | warnings={len(rep.warnings)}")
        for e in rep.errors:
            print(f"  ERROR [{e['code']}] {e['path']}: {e['message']}")
        for g in rep.gaps:
            print(f"  GAP   [{g['code']}] {g['path']}: {g['message']}")
        for w in rep.warnings:
            print(f"  WARN  [{w['code']}] {w['path']}: {w['message']}")
    return 0 if rep.ok else 1


def _cmd_normalize(args: argparse.Namespace) -> int:
    graph = _load_json(Path(args.input))
    out_graph, applied = normalize(graph, target_profile=args.target)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out_graph, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"written": str(out_path), "normalizations_applied": applied}, ensure_ascii=False, indent=2))
    return 0


def _cmd_baseline(args: argparse.Namespace) -> int:
    res = compare_baseline(
        _load_json(Path(args.expected)),
        _load_json(Path(args.actual)),
        tier=args.tier,
        approximated=args.approximated,
        output_kind=args.output_kind,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    if res["verdict"].startswith("PASS"):
        return 0
    if res["verdict"] == "UNKNOWN":
        return 3
    return 1


def _cmd_conformance(args: argparse.Namespace) -> int:
    rep = run_conformance(
        level=args.level,
        manifest_path=Path(args.manifest) if args.manifest else None,
        adapter_cmd=args.adapter,
        cad=args.cad,
        report_path=Path(args.report) if args.report else None,
    )
    print(f"CONFORMANCE {rep['level']} | total={rep['total']} passed={rep['passed']} failed={rep['failed']} skipped={rep['skipped']}")
    for r in rep["results"]:
        if not r["ok"]:
            print(f"  FAIL {r['id']}: {r['detail']}")
    return 0 if rep["ok"] else 1


def _cmd_evidence(args: argparse.Namespace) -> int:
    count, errors = verify_dir(Path(args.dir), strict_completeness=bool(args.strict_completeness))
    print(f"EVIDENCE VERIFY | files={count} errors={len(errors)}")
    for e in errors:
        print(f"  ERROR {e}")
    return 0 if not errors else 1


def _cmd_matrix(args: argparse.Namespace) -> int:
    m = build_matrix(
        Path(args.evidence),
        Path(args.out),
        update_readme=Path(args.update_readme) if args.update_readme else None,
    )
    extra = (
        f" hybrid_records={m['hybrid_evidence_records']}"
        if "hybrid_evidence_records" in m
        else ""
    )
    print(f"MATRIX BUILT | records={m['evidence_records']} links={len(m['links'])}{extra}")
    return 0


def _cmd_matrix_view(args: argparse.Namespace) -> int:
    view = build_version_view(
        Path(args.evidence),
        server=args.server,
        package=args.package,
        cad_version=args.cad_version,
        fixture_sha256=args.fixture_sha256,
        link=args.link,
        include_history=args.include_history,
    )
    if args.out_json:
        oj = Path(args.out_json)
        oj.parent.mkdir(parents=True, exist_ok=True)
        oj.write_text(json.dumps(view, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.out_md:
        om = Path(args.out_md)
        om.parent.mkdir(parents=True, exist_ok=True)
        om.write_text(render_version_view_markdown(view), encoding="utf-8")
    if args.json:
        print(json.dumps(view, ensure_ascii=False, indent=2))
    else:
        print(render_version_view_markdown(view), end="")
    return 0


def _cmd_edit_trial_verify(args: argparse.Namespace) -> int:
    target = Path(args.path)
    if target.is_dir():
        count, errors = verify_edit_trial_dir(target)
        print(f"EDIT-TRIAL VERIFY | files={count} errors={len(errors)}")
    else:
        errors = verify_edit_trial_file(target)
        print(f"EDIT-TRIAL VERIFY | files=1 errors={len(errors)}")
    for e in errors:
        print(f"  ERROR {e}")
    return 0 if not errors else 1


def _cmd_edit_trial_summary(args: argparse.Namespace) -> int:
    summary = summarize_trials(Path(args.dir), include_examples=bool(args.include_examples))
    if args.out_json:
        oj = Path(args.out_json)
        oj.parent.mkdir(parents=True, exist_ok=True)
        oj.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    if args.out_md:
        om = Path(args.out_md)
        om.parent.mkdir(parents=True, exist_ok=True)
        om.write_text(render_summary_markdown(summary), encoding="utf-8", newline="\n")
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print(render_summary_markdown(summary), end="")
    return 0 if summary["invalid_receipts"] == 0 else 1


def _check_sibling_baseline_completeness(ir_path: Path, graph: Any) -> list[str]:
    """Warn when a package sibling baseline.json lacks solid volume or tight_bbox_m."""
    stem = ir_path.name[:-8] if ir_path.name.endswith(".ir.json") else ir_path.stem
    bl_path = ir_path.with_name(f"{stem}.baseline.json")
    if not bl_path.is_file():
        return []
    try:
        raw_bl = _load_json(bl_path)
    except Exception:  # noqa: BLE001
        return [f"BASELINE_READ_FAILED: could not parse {bl_path.name}"]
    if not isinstance(raw_bl, dict):
        return [f"BASELINE_READ_FAILED: {bl_path.name} is not a JSON object"]
    norm = normalize_baseline_dict(raw_bl)
    kind = infer_graph_output_kind(graph) if isinstance(graph, dict) else "solid"
    warns: list[str] = []
    if kind != "open_sheet" and norm.get("volume_m3") is None:
        warns.append(f"BASELINE_MISSING_VOLUME: {bl_path.name} omits volume_m3 (flat or mass_properties.volume_m3)")
    if not isinstance(norm.get("tight_bbox_m"), dict):
        warns.append(f"BASELINE_MISSING_TIGHT_BBOX: {bl_path.name} omits tight_bbox_m")
    return warns


def _cmd_export_verify(args: argparse.Namespace) -> int:
    target = Path(args.path)
    src_sum = _load_json(Path(args.source_summary)) if args.source_summary else None
    exp_bl = _load_json(Path(args.expected_baseline)) if args.expected_baseline else None
    reb_bl = _load_json(Path(args.rebuilt_baseline)) if args.rebuilt_baseline else None
    strict_fields = not bool(args.allow_vendor_warnings)

    if target.is_dir():
        files = sorted(target.glob("parts/*.ir.json")) + sorted(target.glob("assemblies/*.ir.json"))
        if not files:
            print(f"No .ir.json files found in package directory: {target}", file=sys.stderr)
            return 2
        overall_ok = True
        reports = {}
        for f in files:
            g = _load_json(f)
            res = verify_export(
                g,
                profile=args.profile,
                source_summary=src_sum,
                expected_baseline=exp_bl,
                rebuilt_baseline=reb_bl,
                strict_intent=bool(args.strict_intent),
                strict_fields=strict_fields,
            )
            res["warnings"].extend(_check_sibling_baseline_completeness(f, g))
            reports[str(f.relative_to(target))] = res
            if not res["ok"]:
                overall_ok = False
        if args.json:
            print(json.dumps({"ok": overall_ok, "files": reports}, ensure_ascii=False, indent=2))
        else:
            for rel, res in reports.items():
                status = "OK" if res["ok"] else "FAIL"
                ia = res["intent_audit"]
                print(
                    f"[{status}] {rel} | code={res['code']} | "
                    f"intent=({ia['constraints_exported']}c/{ia['dimensions_exported']}d)"
                )
                for e in res["errors"]:
                    print(f"  ERROR {e}")
                for w in res["warnings"]:
                    print(f"  WARN  {w}")
        return 0 if overall_ok else 1

    g = _load_json(target)
    res = verify_export(
        g,
        profile=args.profile,
        source_summary=src_sum,
        expected_baseline=exp_bl,
        rebuilt_baseline=reb_bl,
        strict_intent=bool(args.strict_intent),
        strict_fields=strict_fields,
    )
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        status = "OK" if res["ok"] else "FAIL"
        ia = res["intent_audit"]
        print(
            f"EXPORT-VERIFY {status} | code={res['code']} | "
            f"sketches={ia['sketches_total']} intent=({ia['constraints_exported']}c/{ia['dimensions_exported']}d) | "
            f"errors={len(res['errors'])} warnings={len(res['warnings'])}"
        )
        for e in res["errors"]:
            print(f"  ERROR {e}")
        for w in res["warnings"]:
            print(f"  WARN  {w}")
    return 0 if res["ok"] else 1


def _cmd_package_verify(args: argparse.Namespace) -> int:
    target = Path(args.path)
    if args.batch:
        res = verify_packages_batch(
            target,
            profile=args.profile,
            strict_export=bool(args.strict_export),
            strict_intent=bool(args.strict_intent),
            strict_fields=bool(args.strict_fields),
            check_dof=bool(args.check_dof),
        )
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            st = "OK" if res["ok"] else "FAIL"
            print(f"PACKAGE VERIFY BATCH {st} | packages={res['package_count']}")
            for rel, rd in res["packages"].items():
                pst = "OK" if rd["ok"] else "FAIL"
                dof_s = ""
                if rd.get("dof_audit"):
                    da = rd["dof_audit"]
                    dof_s = f" dof={da['system_dof']}(mech={da['coupled_mechanism_dof']},spin={da['isolated_axial_spin_dof']})"
                print(
                    f"  [{pst}] {rel} | kind={rd['kind']} files={len(rd['files_checked'])} "
                    f"errors={len(rd['errors'])} warnings={len(rd['warnings'])}{dof_s}"
                )
                for err in rd["errors"]:
                    print(f"    ERROR [{err['code']}] {err['path']}: {err['message']}")
                for warn in rd["warnings"]:
                    print(f"    WARN  [{warn['code']}] {warn['path']}: {warn['message']}")
        return 0 if res["ok"] else 1

    rep = verify_package(
        target,
        profile=args.profile,
        strict_export=bool(args.strict_export),
        strict_intent=bool(args.strict_intent),
        strict_fields=bool(args.strict_fields),
        check_dof=bool(args.check_dof),
    )
    if args.json:
        print(json.dumps(rep.to_dict(), ensure_ascii=False, indent=2))
    else:
        st = "OK" if rep.ok else "FAIL"
        dof_s = ""
        if rep.dof_audit is not None:
            da = rep.dof_audit
            dof_s = f" dof={da['system_dof']}(mech={da['coupled_mechanism_dof']},spin={da['isolated_axial_spin_dof']})"
        print(
            f"PACKAGE VERIFY {st} | kind={rep.kind} files={len(rep.files_checked)} "
            f"errors={len(rep.errors)} warnings={len(rep.warnings)}{dof_s}"
        )
        for err in rep.errors:
            print(f"  ERROR [{err['code']}] {err['path']}: {err['message']}")
        for warn in rep.warnings:
            print(f"  WARN  [{warn['code']}] {warn['path']}: {warn['message']}")
    return 0 if rep.ok else 1


def _cmd_dof_audit(args: argparse.Namespace) -> int:
    rep = audit_assembly_dof(Path(args.path), exclude_mates=args.exclude_mate or ())
    if args.json:
        print(json.dumps(rep.to_dict(), ensure_ascii=False, indent=2))
    else:
        st = "OK" if rep.ok else "FAIL"
        print(
            f"DOF-AUDIT {st} | status={rep.status_classification} | leaves={rep.leaf_component_count} "
            f"rank={rep.constraint_rank}/{rep.total_coordinates} | "
            f"system_dof={rep.system_dof} (mechanism_dof={rep.coupled_mechanism_dof}, "
            f"isolated_spin_dof={rep.isolated_axial_spin_dof}) | "
            f"redundant_mates={len(rep.redundant_mate_ids)} "
            f"partially_redundant_mates={len(rep.partially_redundant_mate_ids)}"
        )
        for w in rep.warnings:
            print(f"  WARN  {w}")
        for inc in rep.geometric_inconsistencies:
            print(f"  ERROR [INCONSISTENT] {inc['id']} ({inc['mate_type']}): {inc['reason']}")
        for unres in rep.unresolved_mates:
            print(f"  WARN  [UNRESOLVED] {unres['id']} ({unres['mate_type']}): {unres['reason']}")
    if args.strict:
        return 0 if (rep.ok and not rep.floating_components) else 1
    return 0 if rep.ok else 1


def _cmd_schema_selfcheck(_args: argparse.Namespace) -> int:
    for name in (
        "crosscad-ir.schema.json",
        "crosscad-evidence.schema.json",
        "crosscad-edit-trial.schema.json",
        "crosscad-package.schema.json",
    ):
        Draft202012Validator.check_schema(load_schema(name))
        print(f"SCHEMA OK | {name}")
    return 0


def _git_show_json(ref: str, rel_path: str, cwd: Path) -> dict[str, Any] | None:
    proc = subprocess.run(
        ["git", "show", f"{ref}:{rel_path}"],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return None
    return json.loads(proc.stdout)


def _cmd_diff_profile(args: argparse.Namespace) -> int:
    root = repo_root_or_cwd()
    profile_files = sorted(p.relative_to(root).as_posix() for p in (root / "profiles").glob("profile-*.json"))
    any_breaking = False
    report: dict[str, Any] = {}
    for rel in profile_files:
        base_obj = _git_show_json(args.base, rel, root)
        head_obj = _git_show_json(args.head, rel, root) if args.head != "HEAD" else _load_json(root / rel)
        if base_obj is None or head_obj is None:
            continue
        diff = diff_profile_dicts(base_obj, head_obj)
        report[rel] = diff
        if diff["is_breaking"]:
            any_breaking = True
    print(json.dumps({"any_breaking": any_breaking, "profiles": report}, ensure_ascii=False, indent=2))
    return 1 if any_breaking else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="crosscad-ir", description="CrossCAD-IR contract & conformance CLI")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_val = sub.add_parser("validate", help="Validate an IR file or crosscad-package/1 directory")
    p_val.add_argument("path")
    p_val.add_argument("--profile", default=None)
    p_val.add_argument("--json", action="store_true")
    p_val.set_defaults(fn=_cmd_validate)

    p_norm = sub.add_parser("normalize", help="Transparently normalize legacy/dialect IR")
    p_norm.add_argument("input")
    p_norm.add_argument("--out", required=True)
    p_norm.add_argument("--target", default=None)
    p_norm.set_defaults(fn=_cmd_normalize)

    p_bl = sub.add_parser("baseline", help="Geometric baseline operations")
    bl_sub = p_bl.add_subparsers(dest="subcmd", required=True)
    p_bl_cmp = bl_sub.add_parser("compare", help="Compare two SI baseline JSON files")
    p_bl_cmp.add_argument("expected")
    p_bl_cmp.add_argument("actual")
    p_bl_cmp.add_argument("--tier", default="core_strict", choices=["core_strict", "approximated"])
    p_bl_cmp.add_argument("--approximated", action="store_true")
    p_bl_cmp.add_argument("--output-kind", default=None, choices=["solid", "open_sheet", "assembly"])
    p_bl_cmp.set_defaults(fn=_cmd_baseline)

    p_conf = sub.add_parser("conformance", help="Conformance runner")
    conf_sub = p_conf.add_subparsers(dest="subcmd", required=True)
    p_conf_run = conf_sub.add_parser("run", help="Run L0/L1/L2 conformance suite")
    p_conf_run.add_argument("--level", default="L0", choices=["L0", "L1", "L2"])
    p_conf_run.add_argument("--manifest", default=None)
    p_conf_run.add_argument("--adapter", default=None)
    p_conf_run.add_argument("--cad", default=None, choices=["sw", "creo", "catia", "freecad"])
    p_conf_run.add_argument("--report", default=None)
    p_conf_run.set_defaults(fn=_cmd_conformance)

    p_ev = sub.add_parser("evidence", help="L3 real-machine evidence operations")
    ev_sub = p_ev.add_subparsers(dest="subcmd", required=True)
    p_ev_ver = ev_sub.add_parser("verify", help="Verify evidence directory")
    p_ev_ver.add_argument("dir")
    p_ev_ver.add_argument("--strict-completeness", action="store_true")
    p_ev_ver.set_defaults(fn=_cmd_evidence)

    p_exp = sub.add_parser("export-verify", help="Run outbound exporter self-check (L0 + intent audit + coverage/baseline)")
    p_exp.add_argument("path")
    p_exp.add_argument("--profile", default=None)
    p_exp.add_argument("--source-summary", default=None)
    p_exp.add_argument("--expected-baseline", default=None)
    p_exp.add_argument("--rebuilt-baseline", default=None)
    p_exp.add_argument("--strict-intent", action="store_true")
    p_exp.add_argument("--allow-vendor-warnings", action="store_true")
    p_exp.add_argument("--json", action="store_true")
    p_exp.set_defaults(fn=_cmd_export_verify)

    p_mat = sub.add_parser("matrix", help="Capability matrix operations")
    mat_sub = p_mat.add_subparsers(dest="subcmd", required=True)
    p_mat_b = mat_sub.add_parser("build", help="Rebuild matrix from evidence")
    p_mat_b.add_argument("--evidence", required=True)
    p_mat_b.add_argument("--out", required=True)
    p_mat_b.add_argument("--update-readme", default=None)
    p_mat_b.set_defaults(fn=_cmd_matrix)
    p_mat_v = mat_sub.add_parser("view", help="Build a version/package/hash-filtered matrix view")
    p_mat_v.add_argument("--evidence", required=True)
    p_mat_v.add_argument("--server", default=None)
    p_mat_v.add_argument("--package", default=None)
    p_mat_v.add_argument("--cad-version", default=None)
    p_mat_v.add_argument("--fixture-sha256", default=None)
    p_mat_v.add_argument("--link", default=None)
    p_mat_v.add_argument("--include-history", action="store_true")
    p_mat_v.add_argument("--out-json", default=None)
    p_mat_v.add_argument("--out-md", default=None)
    p_mat_v.add_argument("--json", action="store_true")
    p_mat_v.set_defaults(fn=_cmd_matrix_view)

    p_et = sub.add_parser("edit-trial", help="Independent L4 edit-trial receipt operations (crosscad-edit-trial/0)")
    et_sub = p_et.add_subparsers(dest="subcmd", required=True)
    p_et_v = et_sub.add_parser("verify", help="Verify an edit-trial JSON file or directory")
    p_et_v.add_argument("path")
    p_et_v.set_defaults(fn=_cmd_edit_trial_verify)
    p_et_s = et_sub.add_parser("summary", help="Aggregate edit-trial receipts into scoreboard & triage board")
    p_et_s.add_argument("dir")
    p_et_s.add_argument("--json", action="store_true")
    p_et_s.add_argument("--out-md", default=None)
    p_et_s.add_argument("--out-json", default=None)
    p_et_s.add_argument("--include-examples", action="store_true")
    p_et_s.set_defaults(fn=_cmd_edit_trial_summary)

    p_pkg = sub.add_parser("package", help="crosscad-package/1 directory operations")
    pkg_sub = p_pkg.add_subparsers(dest="subcmd", required=True)
    p_pkg_v = pkg_sub.add_parser("verify", help="Verify a crosscad-package/1 directory (or batch of packages)")
    p_pkg_v.add_argument("path")
    p_pkg_v.add_argument("--batch", action="store_true")
    p_pkg_v.add_argument("--profile", default=None)
    p_pkg_v.add_argument("--strict-export", action="store_true")
    p_pkg_v.add_argument("--strict-intent", action="store_true")
    p_pkg_v.add_argument("--strict-fields", action="store_true")
    p_pkg_v.add_argument("--check-dof", action="store_true")
    p_pkg_v.add_argument("--json", action="store_true")
    p_pkg_v.set_defaults(fn=_cmd_package_verify)

    p_dof = sub.add_parser("dof-audit", help="Zero-CAD instantaneous 6-DOF constraint & null-space audit for an assembly")
    p_dof.add_argument("path")
    p_dof.add_argument("--exclude-mate", action="append", default=None, help="Exclude a mate id for what-if unlocking analysis")
    p_dof.add_argument("--strict", action="store_true", help="Exit non-zero if any component is floating or unconstrained")
    p_dof.add_argument("--json", action="store_true")
    p_dof.set_defaults(fn=_cmd_dof_audit)

    p_sch = sub.add_parser("schema", help="JSON Schema checks")
    sch_sub = p_sch.add_subparsers(dest="subcmd", required=True)
    p_sch_sc = sch_sub.add_parser("selfcheck", help="Validate shipped JSON Schemas")
    p_sch_sc.set_defaults(fn=_cmd_schema_selfcheck)

    p_diff = sub.add_parser("diff-profile", help="Detect breaking (B-major) profile changes between git refs")
    p_diff.add_argument("--base", required=True)
    p_diff.add_argument("--head", default="HEAD")
    p_diff.set_defaults(fn=_cmd_diff_profile)

    ns = ap.parse_args(argv)
    return int(ns.fn(ns))


if __name__ == "__main__":
    sys.exit(main())
