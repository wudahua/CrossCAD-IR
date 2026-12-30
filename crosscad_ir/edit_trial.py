"""Verifier for formal L4 edit-trial receipts (crosscad-edit-trial/1, compatible with /0) (MIT)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from crosscad_ir._paths import repo_root_or_cwd
from crosscad_ir.evidence import sha256_file
from crosscad_ir.profiles import load_schema


def verify_dict(
    data: Any,
    *,
    label: str = "<dict>",
    repo_root: Path | None = None,
) -> list[str]:
    """Validate one parsed crosscad-edit-trial/0 or /1 dict and return human-readable error strings."""
    errors: list[str] = []
    if not isinstance(data, dict):
        return [f"{label}: root document must be a JSON object"]

    validator = Draft202012Validator(load_schema("crosscad-edit-trial.schema.json"))
    for err in sorted(validator.iter_errors(data), key=lambda e: list(e.absolute_path)):
        path = "$" + "".join(f"[{p}]" if isinstance(p, int) else f".{p}" for p in err.absolute_path)
        errors.append(f"{label}: schema {path}: {err.message}")
    if errors:
        return errors

    root = (repo_root or repo_root_or_cwd()).resolve()
    sb = data["source_baseline"]
    fix_rel = sb["fixture"]
    fix_path = (root / fix_rel).resolve()
    try:
        fix_path.relative_to(root)
        inside_repo = True
    except ValueError:
        inside_repo = False
    if inside_repo and fix_path.is_file():
        actual_sha = sha256_file(fix_path)
        if actual_sha != sb["fixture_sha256"]:
            errors.append(
                f"{label}: source_baseline.fixture_sha256 mismatch for {fix_rel} "
                f"(recorded={sb['fixture_sha256']}, actual={actual_sha})"
            )

    kind = data["trial_kind"]
    track = data["edit_track"]
    verdict = data["verdict"]
    silent_loss = bool(data["silent_loss_detected"])
    targeting = data["targeting"]
    nw = data["native_write"]
    da = data["dependency_audit"]
    invariants = da["invariants"]

    # Write-call consistency
    if nw["write_called"] and nw["write_call_count"] < 1:
        errors.append(f"{label}: native_write.write_called=true requires write_call_count >= 1")
    if (not nw["write_called"]) and nw["write_call_count"] != 0:
        errors.append(f"{label}: native_write.write_called=false requires write_call_count == 0")

    # Silent-loss blocker
    if silent_loss and verdict == "task_satisfied":
        errors.append(f"{label}: silent_loss_detected=true forbids verdict='task_satisfied'")

    # AI stateless second edit contract
    if track == "ai_stateless_second_edit":
        if not data["session_cleared"]:
            errors.append(f"{label}: ai_stateless_second_edit requires session_cleared=true")
        if data["step_index"] < 2:
            errors.append(f"{label}: ai_stateless_second_edit requires step_index >= 2")
        if not (isinstance(data["previous_trial_id"], str) and data["previous_trial_id"].strip()):
            errors.append(f"{label}: ai_stateless_second_edit requires non-empty previous_trial_id")

    # Ambiguity stop-write rule
    if targeting["candidate_count"] != 1 and nw["write_called"]:
        if verdict not in ("execution_or_regen_failed", "guard_refused_as_expected") and not silent_loss:
            errors.append(
                f"{label}: write_called=true with candidate_count={targeting['candidate_count']} "
                "violates ambiguity stop-write rule (must refuse or report failure/silent_loss)"
            )

    # Strict requirements for task_satisfied
    if verdict == "task_satisfied":
        if kind != "main_edit":
            errors.append(f"{label}: verdict='task_satisfied' requires trial_kind='main_edit'")
        if not nw["write_called"]:
            errors.append(f"{label}: verdict='task_satisfied' requires native_write.write_called=true")
        if not nw["saved_reloaded"]:
            errors.append(f"{label}: verdict='task_satisfied' requires native_write.saved_reloaded=true")
        if nw["regen_status"] != "current":
            errors.append(
                f"{label}: verdict='task_satisfied' requires native_write.regen_status='current' "
                f"(got {nw['regen_status']!r})"
            )
        if targeting["candidate_count"] != 1:
            errors.append(
                f"{label}: verdict='task_satisfied' requires targeting.candidate_count == 1 "
                f"(got {targeting['candidate_count']})"
            )
        if not invariants:
            errors.append(f"{label}: verdict='task_satisfied' requires non-empty dependency_audit.invariants")
        for idx, inv in enumerate(invariants):
            if inv["measured_on_state"] != "post_reload":
                errors.append(
                    f"{label}: dependency_audit.invariants[{idx}] ({inv['name']}) must have "
                    f"measured_on_state='post_reload' for task_satisfied (got {inv['measured_on_state']!r})"
                )
            if not inv["passed"]:
                errors.append(
                    f"{label}: dependency_audit.invariants[{idx}] ({inv['name']}) failed; "
                    "cannot claim verdict='task_satisfied'"
                )

    # Guard negative checks
    if verdict == "guard_refused_as_expected":
        if kind != "guard_negative":
            errors.append(f"{label}: verdict='guard_refused_as_expected' requires trial_kind='guard_negative'")
        prevented_before_write = not nw["write_called"]
        isolated_after_regen = (
            nw["regen_status"] in ("failed", "stale") and nw.get("previous_file_preserved") is True
        )
        caught_relation_loss = silent_loss or any(inv["passed"] is False for inv in invariants)
        if not (prevented_before_write or isolated_after_regen or caught_relation_loss):
            errors.append(
                f"{label}: guard_refused_as_expected requires write_called=false, OR "
                "(regen_status in {failed,stale} and previous_file_preserved=true), OR caught relation failure/silent_loss"
            )

    # RFC-002 strict rules for crosscad-edit-trial/1 (backward compatible with /0)
    if data.get("trial_schema") == "crosscad-edit-trial/1":
        if verdict == "task_satisfied" and nw["write_called"]:
            post_sha = nw.get("post_edit_target_file_sha256")
            if not (isinstance(post_sha, str) and post_sha.strip()):
                errors.append(
                    f"{label}: crosscad-edit-trial/1 task_satisfied requires non-empty "
                    "native_write.post_edit_target_file_sha256"
                )
            if nw.get("readback_after") is None:
                errors.append(
                    f"{label}: crosscad-edit-trial/1 task_satisfied requires "
                    "native_write.readback_after (Pilot #0 guard_03 anti-fake-success rule)"
                )
            has_local_scope = any(
                inv.get("scope") in ("local_feature", "assembly_dof", "topology_count")
                for inv in invariants
            )
            if not has_local_scope:
                errors.append(
                    f"{label}: crosscad-edit-trial/1 task_satisfied requires at least one invariant "
                    "with scope in {'local_feature', 'assembly_dof', 'topology_count'} "
                    "(Pilot #1 guard_02 non-volume-only rule)"
                )
        for idx, sub in enumerate(da.get("feature_substitutions") or []):
            breaks_on = sub.get("breaks_on")
            if not (isinstance(breaks_on, str) and breaks_on.strip()):
                errors.append(
                    f"{label}: crosscad-edit-trial/1 feature_substitutions[{idx}] "
                    "requires non-empty breaks_on"
                )

    return errors


def verify_file(path: Path, *, repo_root: Path | None = None) -> list[str]:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    return verify_dict(data, label=str(path), repo_root=repo_root)


def verify_dir(directory: Path, *, repo_root: Path | None = None) -> tuple[int, list[str]]:
    """Recursively verify all *.trial.json files under directory."""
    if not directory.is_dir():
        return 0, [f"{directory}: not a directory"]
    files = sorted(directory.rglob("*.trial.json"))
    errors: list[str] = []
    for f in files:
        errors.extend(verify_file(f, repo_root=repo_root))
    return len(files), errors


_DEFAULT_PILOT_SUITES = (
    "pilot_00_ab_hole_plate",
    "pilot_01_mounting_plate",
    "pilot_02_bent_pipe",
    "pilot_03_adjustable_asm",
)
_TARGET_CADS = ("catia", "creo", "solidworks")


def _empty_suite_stats() -> dict[str, Any]:
    return {
        "total": 0,
        "main_edit": 0,
        "task_satisfied": 0,
        "guard_negative": 0,
        "guard_refused_as_expected": 0,
        "explicitly_unsupported": 0,
        "geometry_only": 0,
        "execution_or_regen_failed": 0,
        "insufficient_evidence": 0,
        "silent_loss_count": 0,
        "stateless_second_edit_count": 0,
        "substitution_count": 0,
        "servers": [],
        "links": [],
    }


def _pct(num: int, den: int) -> str:
    if den <= 0:
        return "—"
    return f"{num}/{den} ({100.0 * num / den:.0f}%)"


def summarize_trials(
    trials_root: Path,
    *,
    repo_root: Path | None = None,
    include_examples: bool = False,
) -> dict[str, Any]:
    """Aggregate verified crosscad-edit-trial/0 and /1 receipts into a deterministic summary dict."""
    root = (repo_root or repo_root_or_cwd()).resolve()
    troot = trials_root.resolve()
    if not troot.is_dir():
        raise FileNotFoundError(f"trials directory not found: {trials_root}")

    candidates: list[Path] = []
    for p in sorted(troot.rglob("*.trial.json")):
        rel_posix = p.relative_to(troot).as_posix()
        if (not include_examples) and ("/receipts/" not in f"/{rel_posix}"):
            continue
        candidates.append(p)
    candidates.sort(key=lambda p: p.relative_to(troot).as_posix())

    verification_errors: list[str] = []
    valid_receipts = 0
    invalid_receipts = 0

    suites: dict[str, dict[str, dict[str, Any]]] = {}
    suite_sets: dict[tuple[str, str], tuple[set[str], set[str]]] = {}
    by_link: dict[str, dict[str, int]] = {}
    subs_map: dict[tuple[str, str, str, str, str, str, str], set[str]] = {}
    triage_items: list[dict[str, Any]] = []
    mvp_receipts_by_cad_task: dict[tuple[str, str], list[dict[str, Any]]] = {}
    total_silent_loss = 0

    for fpath in candidates:
        rel_posix = fpath.relative_to(troot).as_posix()
        suite = rel_posix.split("/", 1)[0]
        try:
            data = json.loads(fpath.read_text(encoding="utf-8-sig"))
        except Exception as exc:  # pragma: no cover - defensive
            invalid_receipts += 1
            verification_errors.append(f"{rel_posix}: invalid JSON ({exc})")
            continue

        errs = verify_dict(data, label=rel_posix, repo_root=root)
        if errs:
            invalid_receipts += 1
            verification_errors.extend(errs)
            continue
        valid_receipts += 1

        link = data["link"]
        src_cad = str(link["source_cad"])
        tgt_cad = str(link["target_cad"])
        link_key = f"{src_cad} -> {tgt_cad}"
        kind = str(data["trial_kind"])
        verdict = str(data["verdict"])
        track = str(data["edit_track"])
        silent = bool(data["silent_loss_detected"])
        tid = str(data["trial_id"])
        server = str(data["target"]["server"])
        da = data["dependency_audit"]
        issue_class = da.get("issue_class")
        lost_rels = [str(x) for x in (da.get("lost_relations") or [])]

        if silent:
            total_silent_loss += 1

        s_bucket = suites.setdefault(suite, {})
        st = s_bucket.setdefault(tgt_cad, _empty_suite_stats())
        srv_set, lnk_set = suite_sets.setdefault((suite, tgt_cad), (set(), set()))
        srv_set.add(server)
        lnk_set.add(link_key)

        st["total"] += 1
        if kind == "main_edit":
            st["main_edit"] += 1
        elif kind == "guard_negative":
            st["guard_negative"] += 1
        if verdict in (
            "task_satisfied",
            "guard_refused_as_expected",
            "explicitly_unsupported",
            "geometry_only",
            "execution_or_regen_failed",
            "insufficient_evidence",
        ):
            st[verdict] += 1
        if silent:
            st["silent_loss_count"] += 1
        if track == "ai_stateless_second_edit":
            st["stateless_second_edit_count"] += 1

        subs = da.get("feature_substitutions") or []
        st["substitution_count"] += len(subs)
        for sub in subs:
            skey = (
                suite,
                tgt_cad,
                str(sub["source_node_id"]),
                str(sub["source_type"]),
                str(sub["target_op"]),
                str(sub["valid_edit_domain"]),
                str(sub.get("breaks_on") or ""),
            )
            subs_map.setdefault(skey, set()).add(tid)

        lb = by_link.setdefault(
            link_key,
            {
                "total": 0,
                "main_edit": 0,
                "task_satisfied": 0,
                "guard_negative": 0,
                "guard_refused_as_expected": 0,
                "silent_loss_count": 0,
            },
        )
        lb["total"] += 1
        if kind == "main_edit":
            lb["main_edit"] += 1
        elif kind == "guard_negative":
            lb["guard_negative"] += 1
        if verdict == "task_satisfied":
            lb["task_satisfied"] += 1
        elif verdict == "guard_refused_as_expected":
            lb["guard_refused_as_expected"] += 1
        if silent:
            lb["silent_loss_count"] += 1

        if (issue_class is not None) or silent or (kind == "main_edit" and verdict != "task_satisfied"):
            diags = data.get("diagnostics") or []
            note = "; ".join(lost_rels) if lost_rels else (str(diags[0]) if diags else str(data.get("notes") or ""))
            triage_items.append(
                {
                    "trial_id": tid,
                    "suite": suite,
                    "target_cad": tgt_cad,
                    "trial_kind": kind,
                    "verdict": verdict,
                    "issue_class": issue_class,
                    "silent_loss_detected": silent,
                    "lost_relations": lost_rels,
                    "note": note,
                }
            )

        if suite == "mvp_10_tasks":
            case_id = str(data["case_id"])
            task_key = case_id.split(":", 1)[1] if case_id.startswith("mvp_10_tasks:") else case_id
            mvp_receipts_by_cad_task.setdefault((tgt_cad, task_key), []).append(data)

    for (suite, tgt_cad), (srv_set, lnk_set) in suite_sets.items():
        suites[suite][tgt_cad]["servers"] = sorted(srv_set)
        suites[suite][tgt_cad]["links"] = sorted(lnk_set)

    ordered_suites: dict[str, dict[str, dict[str, Any]]] = {}
    for sname in sorted(suites.keys()):
        ordered_suites[sname] = {cad: suites[sname][cad] for cad in sorted(suites[sname].keys())}

    extra_cads = sorted({cad for sdata in ordered_suites.values() for cad in sdata.keys() if cad not in _TARGET_CADS})
    target_cads = list(_TARGET_CADS) + extra_cads

    ordered_links = {k: by_link[k] for k in sorted(by_link.keys())}

    feature_substitutions = [
        {
            "suite": k[0],
            "target_cad": k[1],
            "source_node_id": k[2],
            "source_type": k[3],
            "target_op": k[4],
            "valid_edit_domain": k[5],
            "breaks_on": k[6],
            "trial_ids": sorted(tids),
        }
        for k, tids in sorted(subs_map.items())
    ]

    triage_items.sort(key=lambda it: (it["suite"], it["target_cad"], it["trial_id"]))
    triage_counts_by_class = {
        "A_protocol_semantic": sum(1 for it in triage_items if it.get("issue_class") == "A_protocol_semantic"),
        "B_adapter_codec": sum(1 for it in triage_items if it.get("issue_class") == "B_adapter_codec"),
        "verification_gap": sum(1 for it in triage_items if it.get("issue_class") == "verification_gap"),
    }

    mvp_scoreboard: dict[str, Any] | None = None
    reg_path = troot / "mvp_10_tasks/registry.json"
    if reg_path.is_file():
        reg = json.loads(reg_path.read_text(encoding="utf-8-sig"))
        tasks = reg.get("tasks") or []
        by_cad: dict[str, dict[str, int]] = {
            cad: {
                "applicable_tasks": 0,
                "tested_tasks": 0,
                "untested_tasks": 0,
                "in_place_l4_passed": 0,
                "ai_stateless_passed": 0,
                "geometry_only": 0,
                "explicitly_unsupported": 0,
                "failed_or_silent_loss": 0,
            }
            for cad in target_cads
        }
        total_applicable = 0
        total_tested = 0
        for task in tasks:
            tid = str(task["task_id"])
            for cad in task.get("applicable_targets") or []:
                if cad not in by_cad:
                    continue
                total_applicable += 1
                by_cad[cad]["applicable_tasks"] += 1
                recs = [
                    r for r in mvp_receipts_by_cad_task.get((cad, tid), [])
                    if r.get("trial_kind") == "main_edit"
                ]
                if not recs:
                    # Also match case_id prefix variants (e.g. task_id:step1)
                    recs = [
                        r
                        for (rcad, rkey), rlist in mvp_receipts_by_cad_task.items()
                        if rcad == cad and (rkey == tid or rkey.startswith(f"{tid}:"))
                        for r in rlist
                        if r.get("trial_kind") == "main_edit"
                    ]
                if not recs:
                    by_cad[cad]["untested_tasks"] += 1
                    continue
                total_tested += 1
                by_cad[cad]["tested_tasks"] += 1

                any_silent_or_fail = any(
                    bool(r.get("silent_loss_detected"))
                    or r.get("verdict") in ("execution_or_regen_failed", "insufficient_evidence")
                    for r in recs
                )
                any_geometry_only = any(r.get("verdict") == "geometry_only" for r in recs)
                any_unsupported = any(r.get("verdict") == "explicitly_unsupported" for r in recs)
                step1_ok = any(
                    r.get("step_index") == 1
                    and r.get("verdict") == "task_satisfied"
                    and not r.get("silent_loss_detected")
                    for r in recs
                )
                step2_ok = any(
                    int(r.get("step_index") or 0) >= 2
                    and r.get("edit_track") == "ai_stateless_second_edit"
                    and bool(r.get("session_cleared"))
                    and r.get("verdict") == "task_satisfied"
                    and not r.get("silent_loss_detected")
                    for r in recs
                )
                if any_silent_or_fail:
                    by_cad[cad]["failed_or_silent_loss"] += 1
                elif any_geometry_only:
                    by_cad[cad]["geometry_only"] += 1
                elif any_unsupported:
                    by_cad[cad]["explicitly_unsupported"] += 1
                else:
                    if step1_ok:
                        by_cad[cad]["in_place_l4_passed"] += 1
                    if step1_ok and step2_ok:
                        by_cad[cad]["ai_stateless_passed"] += 1

        mvp_scoreboard = {
            "registry_schema": reg.get("registry_schema"),
            "task_count": len(tasks),
            "total_applicable_pairs": total_applicable,
            "total_tested_pairs": total_tested,
            "total_untested_pairs": total_applicable - total_tested,
            "by_cad": by_cad,
        }

    l4_certification: dict[str, dict[str, Any]] = {}
    for cad in target_cads:
        pilot_main = sum(
            int(suites.get(s, {}).get(cad, {}).get("task_satisfied", 0))
            for s in _DEFAULT_PILOT_SUITES
        )
        pilot_guard = sum(
            int(suites.get(s, {}).get(cad, {}).get("guard_refused_as_expected", 0))
            for s in _DEFAULT_PILOT_SUITES
        )
        cs = (mvp_scoreboard or {}).get("by_cad", {}).get(cad, {})
        mvp_app = int(cs.get("applicable_tasks", 0))
        mvp_tst = int(cs.get("tested_tasks", 0))
        mvp_sat = min(int(cs.get("in_place_l4_passed", 0)), int(cs.get("ai_stateless_passed", 0)))
        mvp_geo = int(cs.get("geometry_only", 0))
        mvp_gap = int(cs.get("explicitly_unsupported", 0))
        mvp_fail = int(cs.get("failed_or_silent_loss", 0))
        certified = (
            pilot_main >= 17
            and pilot_guard >= 6
            and mvp_app > 0
            and mvp_tst == mvp_app
            and mvp_fail == 0
            and (mvp_sat / mvp_app) >= 0.75
        )
        if certified:
            extras: list[str] = []
            if mvp_gap:
                extras.append(f"{mvp_gap} GAP")
            if mvp_geo:
                extras.append(f"{mvp_geo} geometry_only")
            suffix = (", " + ", ".join(extras)) if extras else ""
            badge = f"L4 CERTIFIED (MVP-10: {mvp_sat}/{mvp_app}{suffix})"
        else:
            badge = "NOT CERTIFIED"
        l4_certification[cad] = {
            "pilot_main_passed": pilot_main,
            "pilot_guard_passed": pilot_guard,
            "mvp_applicable": mvp_app,
            "mvp_tested": mvp_tst,
            "mvp_task_satisfied": mvp_sat,
            "mvp_geometry_only": mvp_geo,
            "mvp_explicitly_unsupported": mvp_gap,
            "mvp_failed_or_silent_loss": mvp_fail,
            "certified": certified,
            "badge": badge,
        }

    return {
        "summary_schema": "crosscad-edit-trial-summary/0",
        "include_examples": include_examples,
        "total_receipts": len(candidates),
        "valid_receipts": valid_receipts,
        "invalid_receipts": invalid_receipts,
        "total_silent_loss_detected": total_silent_loss,
        "verification_errors": verification_errors,
        "suites": ordered_suites,
        "by_link": ordered_links,
        "feature_substitutions": feature_substitutions,
        "triage_items": triage_items,
        "triage_counts_by_class": triage_counts_by_class,
        "mvp_10_scoreboard": mvp_scoreboard,
        "l4_certification": l4_certification,
    }


def _md_cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\r", " ").replace("\n", " ").strip()


def render_summary_markdown(summary: dict[str, Any]) -> str:
    """Render a deterministic Chinese Markdown scoreboard from ``summarize_trials`` output."""
    tc = summary.get("triage_counts_by_class") or {}
    lines: list[str] = [
        "# CrossCAD-IR Phase 3 L4 编辑试验汇总与待证看板（`trials/SUMMARY.md`）",
        "",
        "> 本文件由 `crosscad-ir edit-trial summary trials/ --out-md trials/SUMMARY.md` 自动生成（零时钟漂移、确定性排序，独立于冻结 L0–L3 `matrix/`）。",
        "",
        f"- **总回执数**：`{summary['total_receipts']}`（合法 `{summary['valid_receipts']}` / 校验错误 `{summary['invalid_receipts']}`）",
        f"- **静默丢失拦截数**：`{summary['total_silent_loss_detected']}`",
        f"- **去重特征替代声明**：`{len(summary['feature_substitutions'])}`",
        f"- **三分类待证条目**：`{len(summary['triage_items'])}`（`A_protocol_semantic`: `{tc.get('A_protocol_semantic', 0)}` / `B_adapter_codec`: `{tc.get('B_adapter_codec', 0)}` / `verification_gap`: `{tc.get('verification_gap', 0)}`）",
        "",
        "## 1. 试点回执总览（Pilot × 目标 CAD）",
        "",
        "| 试点套件 | 目标 CAD | 总回执 | 主改参（通过） | 反例（拒写） | 无状态二改 | 静默丢失 | 服务版本 |",
        "| --- | --- | ---: | --- | --- | ---: | ---: | --- |",
    ]

    suites: dict[str, dict[str, dict[str, Any]]] = summary["suites"]
    extra_cads = sorted({cad for sdata in suites.values() for cad in sdata.keys() if cad not in _TARGET_CADS})
    render_cads = list(_TARGET_CADS) + extra_cads
    pilot_names = list(_DEFAULT_PILOT_SUITES) + [
        s for s in sorted(suites.keys()) if s not in _DEFAULT_PILOT_SUITES and s != "mvp_10_tasks"
    ]
    for sname in pilot_names:
        sdata = suites.get(sname, {})
        for cad in render_cads:
            st = sdata.get(cad)
            if not st:
                lines.append(f"| `{sname}` | `{cad}` | 未测 | — | — | — | — | — |")
                continue
            main_txt = f"{st['task_satisfied']}/{st['main_edit']}" if st["main_edit"] else "0/0"
            guard_txt = f"{st['guard_refused_as_expected']}/{st['guard_negative']}" if st["guard_negative"] else "0/0"
            srv_txt = "、".join(f"`{s}`" for s in st["servers"])
            lines.append(
                f"| `{sname}` | `{cad}` | {st['total']} | {main_txt} | {guard_txt} | "
                f"{st['stateless_second_edit_count']} | {st['silent_loss_count']} | {srv_txt} |"
            )

    lines.extend(
        [
            "",
            "## 2. 链路维度汇总（源 CAD → 目标 CAD）",
            "",
            "| 方向链路 | 总回执 | 主改参 | 满足任务 | 反例 | 拒写达标 | 静默丢失 |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for lkey, lb in summary["by_link"].items():
        lines.append(
            f"| `{lkey}` | {lb['total']} | {lb['main_edit']} | {lb['task_satisfied']} | "
            f"{lb['guard_negative']} | {lb['guard_refused_as_expected']} | {lb['silent_loss_count']} |"
        )

    lines.extend(
        [
            "",
            "## 3. 特征替代等价边界台账（Feature Substitutions）",
            "",
            "| 试点 | 目标 CAD | 源节点 | 目标替代操作 | 等价编辑域 | 失效边界 |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
    )
    if summary["feature_substitutions"]:
        for sub in summary["feature_substitutions"]:
            lines.append(
                f"| `{sub['suite']}` | `{sub['target_cad']}` | `{sub['source_node_id']}` (`{sub['source_type']}`) | "
                f"{_md_cell(sub['target_op'])} | {_md_cell(sub['valid_edit_domain'])} | {_md_cell(sub['breaks_on'] or '—')} |"
            )
    else:
        lines.append("| — | — | — | — | — | — |")

    lines.extend(
        [
            "",
            "## 4. 三分类待证看板（A / B / Verification-Gap）",
            "",
            "| 回执 ID | 试点 | 端侧 | 类型 | 判定 | 归属分类 | 静默丢失 | 摘要 |",
            "| --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
    )
    if summary["triage_items"]:
        for it in summary["triage_items"]:
            ic = f"`{it['issue_class']}`" if it["issue_class"] else "—"
            sl = "是" if it["silent_loss_detected"] else "否"
            lines.append(
                f"| `{it['trial_id']}` | `{it['suite']}` | `{it['target_cad']}` | `{it['trial_kind']}` | "
                f"`{it['verdict']}` | {ic} | {sl} | {_md_cell(it['note'])} |"
            )
    else:
        lines.append("| — | — | — | — | — | — | — | — |")

    lines.extend(
        [
            "",
            "## 5. 10 项真实改型任务 MVP（`P3-D` 冻结分母看板）",
            "",
        ]
    )
    mvp = summary.get("mvp_10_scoreboard")
    if mvp:
        lines.extend(
            [
                f"- **冻结分母**：`{mvp['task_count']}` 项独立任务 / `{mvp['total_applicable_pairs']}` 个任务×方向（已测 `{mvp['total_tested_pairs']}` / 未测 `{mvp['total_untested_pairs']}`，未测保留在分母内）",
                "",
                "| 目标 CAD | 适用任务分母 | 已测 | 未测 | 原位 L4 通过（端到端｜已测子集） | AI 连续编辑通过（端到端｜已测子集） | 仅几何满足 | 显式不支持(GAP) | 失败或静默丢失 |",
                "| --- | ---: | ---: | ---: | --- | --- | ---: | ---: | ---: |",
            ]
        )
        for cad in render_cads:
            if cad not in mvp["by_cad"]:
                continue
            cs = mvp["by_cad"][cad]
            app = cs["applicable_tasks"]
            tst = cs["tested_tasks"]
            l4_txt = f"{_pct(cs['in_place_l4_passed'], app)} ｜ {_pct(cs['in_place_l4_passed'], tst)}"
            ai_txt = f"{_pct(cs['ai_stateless_passed'], app)} ｜ {_pct(cs['ai_stateless_passed'], tst)}"
            lines.append(
                f"| `{cad}` | {app} | {tst} | {cs['untested_tasks']} | {l4_txt} | {ai_txt} | "
                f"{cs.get('geometry_only', 0)} | {cs['explicitly_unsupported']} | {cs['failed_or_silent_loss']} |"
            )
    else:
        lines.append("未检测到 `trials/mvp_10_tasks/registry.json`。")

    l4_cert = summary.get("l4_certification")
    if l4_cert:
        lines.extend(
            [
                "",
                "## 6. 正式 L4 合规认证核验（RFC-002）",
                "",
                "| 目标 CAD | Pilot 主改参 | Pilot 反例 | MVP-10 通过 | 透明披露（GAP / 仅几何） | 认证结论 |",
                "| --- | --- | --- | --- | --- | --- |",
            ]
        )
        for cad in render_cads:
            if cad not in l4_cert:
                continue
            lc = l4_cert[cad]
            disc = f"{lc['mvp_explicitly_unsupported']} GAP / {lc['mvp_geometry_only']} 仅几何"
            mark = f"✅ `{lc['badge']}`" if lc["certified"] else f"⬜ `{lc['badge']}`"
            lines.append(
                f"| `{cad}` | {lc['pilot_main_passed']}/17 | {lc['pilot_guard_passed']}/6 | "
                f"{_pct(lc['mvp_task_satisfied'], lc['mvp_applicable'])} | {disc} | {mark} |"
            )

    lines.append("")
    return "\n".join(lines)
