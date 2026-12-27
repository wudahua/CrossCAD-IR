"""Build CrossCAD-IR capability matrix (JSON + Markdown) from verified L3 evidence (MIT)."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

MARKER_START = "<!-- MATRIX:START -->"
MARKER_END = "<!-- MATRIX:END -->"


def _load_latest_evidence(evidence_dir: Path) -> list[dict[str, Any]]:
    """Keep the newest evidence entry (by run_at) per (source_cad, target_cad, fixture)."""
    latest: dict[tuple[str, str, str], dict[str, Any]] = {}
    for p in sorted(evidence_dir.rglob("*.json")):
        if not p.is_file():
            continue
        data = json.loads(p.read_text(encoding="utf-8-sig"))
        if data.get("evidence_schema") != "crosscad-evidence/1":
            continue
        key = (data["link"]["source_cad"], data["link"]["target_cad"], data["fixture"])
        prev = latest.get(key)
        if prev is None or str(data.get("run_at", "")) >= str(prev.get("run_at", "")):
            latest[key] = data
    return list(latest.values())


def build_matrix(
    evidence_dir: Path,
    out_dir: Path,
    *,
    update_readme: Path | None = None,
) -> dict[str, Any]:
    entries = _load_latest_evidence(evidence_dir)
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

    matrix = {
        "matrix_schema": "crosscad-matrix/1",
        "evidence_records": len(entries),
        "links": by_link,
    }

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "matrix.json").write_text(json.dumps(matrix, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        "| 链路（源 → 目标） | 夹具数 | 严格通过 | 近似通过 | GAP | 失败 | 未知 | 目标版本 |",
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
    md_table = "\n".join(lines) + "\n"
    md_full = "# CrossCAD-IR 实机互通能力矩阵（L3）\n\n" + md_table
    (out_dir / "MATRIX.md").write_text(md_full, encoding="utf-8")

    if update_readme and update_readme.is_file():
        readme = update_readme.read_text(encoding="utf-8")
        if MARKER_START in readme and MARKER_END in readme:
            head, rest = readme.split(MARKER_START, 1)
            _, tail = rest.split(MARKER_END, 1)
            new_readme = f"{head}{MARKER_START}\n{md_table}{MARKER_END}{tail}"
            update_readme.write_text(new_readme, encoding="utf-8")

    return matrix
