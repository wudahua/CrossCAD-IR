"""Build CrossCAD-IR capability matrix (JSON + Markdown) from verified L3 evidence (MIT)."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from crosscad_ir.baseline import (
    STANDARD_METRICS,
    infer_fixture_output_kind,
    not_applicable_metrics_for_kind,
)

MARKER_START = "<!-- MATRIX:START -->"
MARKER_END = "<!-- MATRIX:END -->"


def _load_all_evidence(evidence_dir: Path) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for p in sorted(evidence_dir.rglob("*.json")):
        if not p.is_file():
            continue
        data = json.loads(p.read_text(encoding="utf-8-sig"))
        if data.get("evidence_schema") != "crosscad-evidence/1":
            continue
        entries.append(data)
    return entries


def _load_latest_evidence(evidence_dir: Path) -> list[dict[str, Any]]:
    """Keep the newest evidence entry (by run_at) per (source_cad, target_cad, fixture)."""
    latest: dict[tuple[str, str, str], dict[str, Any]] = {}
    for data in _load_all_evidence(evidence_dir):
        key = (data["link"]["source_cad"], data["link"]["target_cad"], data["fixture"])
        prev = latest.get(key)
        if prev is None or str(data.get("run_at", "")) >= str(prev.get("run_at", "")):
            latest[key] = data
    return list(latest.values())


def classify_metric_states(
    fixture: str,
    metrics: dict[str, Any],
    *,
    repo_root: Path | None = None,
    output_kind: str | None = None,
) -> dict[str, str]:
    """Classify each standard metric into measured / not_applicable / unmeasured."""
    kind = infer_fixture_output_kind(fixture, repo_root=repo_root, explicit_kind=output_kind)
    na = set(not_applicable_metrics_for_kind(kind))
    states: dict[str, str] = {}
    for key in STANDARD_METRICS:
        val = metrics.get(key)
        if val is not None:
            states[key] = "measured"
        elif key in na:
            states[key] = "not_applicable"
        else:
            states[key] = "unmeasured"
    return states


def build_version_view(
    evidence_dir: Path,
    *,
    server: str | None = None,
    package: str | None = None,
    cad_version: str | None = None,
    fixture_sha256: str | None = None,
    link: str | None = None,
    include_history: bool = False,
    repo_root: Path | None = None,
) -> dict[str, Any]:
    """Build a version/package/hash-filtered matrix view exposing untested fixtures explicitly."""
    all_entries = _load_all_evidence(evidence_dir)
    known_by_link: dict[tuple[str, str], set[str]] = defaultdict(set)
    for e in all_entries:
        known_by_link[(e["link"]["source_cad"], e["link"]["target_cad"])].add(e["fixture"])

    srv_q = server.strip().lower() if server else None
    pkg_q = package.strip().lower() if package else None
    cad_q = cad_version.strip().lower() if cad_version else None
    sha_q = fixture_sha256.strip().lower() if fixture_sha256 else None
    link_q = link.strip().lower() if link else None

    matched: list[dict[str, Any]] = []
    for e in all_entries:
        src = e["link"]["source_cad"]
        dst = e["link"]["target_cad"]
        link_name = f"{src} -> {dst}"
        tgt = e.get("target") or {}
        if link_q and link_name.lower() != link_q:
            continue
        if srv_q and srv_q not in str(tgt.get("server") or "").lower():
            continue
        if pkg_q and pkg_q not in str(tgt.get("crosscad_ir_package") or "").lower():
            continue
        if cad_q and cad_q not in str(tgt.get("cad_version") or "").lower():
            continue
        if sha_q and not str(e.get("fixture_sha256") or "").lower().startswith(sha_q):
            continue
        matched.append(e)

    if not include_history:
        latest: dict[tuple[str, str, str], dict[str, Any]] = {}
        for e in matched:
            key = (e["link"]["source_cad"], e["link"]["target_cad"], e["fixture"])
            prev = latest.get(key)
            if prev is None or str(e.get("run_at", "")) >= str(prev.get("run_at", "")):
                latest[key] = e
        selected = list(latest.values())
    else:
        selected = matched

    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for e in selected:
        grouped[(e["link"]["source_cad"], e["link"]["target_cad"])].append(e)

    target_links = sorted(
        key for key in known_by_link if (not link_q or f"{key[0]} -> {key[1]}".lower() == link_q)
    )
    links_out: dict[str, dict[str, Any]] = {}
    for key in target_links:
        src, dst = key
        items = grouped.get(key, [])
        if (srv_q or pkg_q or cad_q or sha_q) and not items and not link_q:
            continue
        known_fixtures = known_by_link[key]
        tested_fixtures = {it["fixture"] for it in items}
        untested_fixtures = sorted(known_fixtures - tested_fixtures)
        counts = {"PASS_CORE_STRICT": 0, "PASS_APPROXIMATED": 0, "GAP": 0, "FAIL": 0, "UNKNOWN": 0}
        completeness = {"all_6_measured": 0, "with_not_applicable_null": 0, "with_unmeasured_null": 0}
        ver_counts: dict[tuple[str, str, str], int] = defaultdict(int)
        records: list[dict[str, Any]] = []
        for it in sorted(items, key=lambda x: (x["fixture"], str(x.get("run_at", "")))):
            counts[it["result"]] = counts.get(it["result"], 0) + 1
            eff_kind = infer_fixture_output_kind(
                it["fixture"], repo_root=repo_root, explicit_kind=it.get("output_kind")
            )
            mstates = classify_metric_states(
                it["fixture"], it.get("metrics") or {}, repo_root=repo_root, output_kind=eff_kind
            )
            vals = set(mstates.values())
            if "unmeasured" in vals:
                completeness["with_unmeasured_null"] += 1
            elif "not_applicable" in vals:
                completeness["with_not_applicable_null"] += 1
            else:
                completeness["all_6_measured"] += 1
            tgt = it.get("target") or {}
            vkey = (
                str(tgt.get("server") or ""),
                str(tgt.get("crosscad_ir_package") or ""),
                str(tgt.get("cad_version") or ""),
            )
            ver_counts[vkey] += 1
            records.append(
                {
                    "fixture": it["fixture"],
                    "fixture_sha256": it.get("fixture_sha256"),
                    "output_kind": eff_kind,
                    "result": it["result"],
                    "verify_mode": it.get("verify_mode"),
                    "server": vkey[0],
                    "crosscad_ir_package": vkey[1],
                    "cad_version": vkey[2],
                    "run_at": it.get("run_at"),
                    "metric_states": mstates,
                }
            )
        links_out[f"{src} -> {dst}"] = {
            "source_cad": src,
            "target_cad": dst,
            "total_known_fixtures": len(known_fixtures),
            "tested_fixtures_count": len(tested_fixtures),
            "untested_fixtures_count": len(untested_fixtures),
            "untested_fixtures": untested_fixtures,
            "counts": counts,
            "metric_completeness": completeness,
            "server_versions": [
                {"server": k[0], "crosscad_ir_package": k[1], "cad_version": k[2], "count": cnt}
                for k, cnt in sorted(ver_counts.items())
            ],
            "records": records,
        }

    return {
        "view_schema": "crosscad-matrix-view/1",
        "filters": {
            "server": server,
            "package": package,
            "cad_version": cad_version,
            "fixture_sha256": fixture_sha256,
            "link": link,
            "include_history": include_history,
        },
        "total_matched_records": len(selected),
        "links": links_out,
    }


def render_version_view_markdown(view: dict[str, Any]) -> str:
    """Render a version-filtered matrix view dict as a concise Markdown table."""
    lines = [
        "# CrossCAD-IR 版本筛选能力视图（`crosscad-matrix-view/1`）",
        "",
        "| 链路（源 → 目标） | 已知夹具 | 已测 | 未测 | 严格通过 | 近似通过 | GAP | 失败 | 未知 | 漏测空值 | 匹配目标版本 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    links = view.get("links") or {}
    if not links:
        lines.append("| *(无匹配记录)* | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |")
    else:
        for link_name, info in links.items():
            c = info["counts"]
            mc = info["metric_completeness"]
            srvs = ", ".join(sorted({sv["server"] for sv in info["server_versions"] if sv["server"]})) or "—"
            lines.append(
                f"| `{link_name}` | {info['total_known_fixtures']} | {info['tested_fixtures_count']} "
                f"| {info['untested_fixtures_count']} | {c['PASS_CORE_STRICT']} | {c['PASS_APPROXIMATED']} "
                f"| {c['GAP']} | {c['FAIL']} | {c['UNKNOWN']} | {mc['with_unmeasured_null']} | {srvs} |"
            )
    return "\n".join(lines) + "\n"


def _is_hybrid_brep_entry(entry: dict[str, Any]) -> bool:
    """Distinguish RFC-004 base_brep hybrid records from legacy FreeCAD transfer_tier='hybrid' records."""
    if entry.get("transfer_tier") == "hybrid_brep":
        return True
    if entry.get("transfer_tier") == "hybrid":
        fixture_str = str(entry.get("fixture") or "")
        if "hybrid_base_brep" in fixture_str or "base_brep" in fixture_str:
            return True
    return False


def _aggregate_links(entries: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    by_link: dict[str, dict[str, Any]] = {}
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for e in entries:
        grouped[(e["link"]["source_cad"], e["link"]["target_cad"])].append(e)

    for (src, dst), items in sorted(grouped.items()):
        counts = {"PASS_CORE_STRICT": 0, "PASS_APPROXIMATED": 0, "GAP": 0, "FAIL": 0, "UNKNOWN": 0}
        servers: set[str] = set()
        for it in items:
            counts[it["result"]] = counts.get(it["result"], 0) + 1
            servers.add(it["target"]["server"])
        by_link[f"{src} -> {dst}"] = {
            "source_cad": src,
            "target_cad": dst,
            "total": len(items),
            "counts": counts,
            "servers": sorted(servers),
            "fixtures": [
                {
                    "fixture": it["fixture"],
                    "result": it["result"],
                    "run_at": it["run_at"],
                    "notes": it.get("notes", ""),
                }
                for it in sorted(items, key=lambda x: x["fixture"])
            ],
        }
    return by_link


def _render_link_table(by_link: dict[str, dict[str, Any]], *, count_header: str = "夹具数") -> str:
    lines = [
        f"| 链路（源 → 目标） | {count_header} | 严格通过 | 近似通过 | GAP | 失败 | 未知 | 目标版本 |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    if not by_link:
        lines.append("| *(暂无 L3 证据)* | 0 | 0 | 0 | 0 | 0 | 0 | — |")
    else:
        for link_name, info in by_link.items():
            c = info["counts"]
            srvs = ", ".join(info["servers"])
            lines.append(
                f"| `{link_name}` | {info['total']} | {c['PASS_CORE_STRICT']} | {c['PASS_APPROXIMATED']} "
                f"| {c['GAP']} | {c['FAIL']} | {c['UNKNOWN']} | {srvs} |"
            )
    return "\n".join(lines) + "\n"


def build_matrix(
    evidence_dir: Path,
    out_dir: Path,
    *,
    update_readme: Path | None = None,
) -> dict[str, Any]:
    entries = _load_latest_evidence(evidence_dir)
    parametric_entries = [e for e in entries if not _is_hybrid_brep_entry(e)]
    hybrid_entries = [e for e in entries if _is_hybrid_brep_entry(e)]

    by_link = _aggregate_links(parametric_entries)
    matrix: dict[str, Any] = {
        "matrix_schema": "crosscad-matrix/1",
        "evidence_records": len(parametric_entries),
        "links": by_link,
    }

    md_table = _render_link_table(by_link)
    if hybrid_entries:
        hybrid_by_link = _aggregate_links(hybrid_entries)
        matrix["hybrid_evidence_records"] = len(hybrid_entries)
        matrix["hybrid_links"] = hybrid_by_link
        hybrid_section = (
            "\n### 半参数化混合基座独立矩阵（`transfer_tier: hybrid_brep`，与纯参数化 L3 统计严格隔离）\n\n"
            + _render_link_table(hybrid_by_link, count_header="样件数")
        )
        md_table = md_table + hybrid_section

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "matrix.json").write_text(json.dumps(matrix, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    md_full = "# CrossCAD-IR 实机互通能力矩阵（L3）\n\n" + md_table
    (out_dir / "matrix.md").write_text(md_full, encoding="utf-8")

    if update_readme and update_readme.is_file():
        readme = update_readme.read_text(encoding="utf-8")
        if MARKER_START in readme and MARKER_END in readme:
            head, rest = readme.split(MARKER_START, 1)
            _, tail = rest.split(MARKER_END, 1)
            new_readme = f"{head}{MARKER_START}\n{md_table}{MARKER_END}{tail}"
            update_readme.write_text(new_readme, encoding="utf-8")

    return matrix
