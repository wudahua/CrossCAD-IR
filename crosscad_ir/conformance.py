"""Conformance test runner for L0 (built-in) and L1/L2 (subprocess adapter) (MIT)."""

from __future__ import annotations

import json
import shlex
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from crosscad_ir._paths import repo_root_or_cwd
from crosscad_ir.evidence import sha256_file
from crosscad_ir.validate import validate


def _match_l0(expect: str, report_dict: dict[str, Any]) -> tuple[bool, str]:
    if expect == "valid":
        if report_dict["ok"]:
            return True, "valid"
        codes = [e["code"] for e in report_dict["errors"]] + [g["code"] for g in report_dict["gaps"]]
        return False, f"expected valid, got codes={codes}"
    if expect.startswith("invalid:"):
        want_code = expect.split(":", 1)[1]
        got_codes = [e["code"] for e in report_dict["errors"]] + [g["code"] for g in report_dict["gaps"]]
        if (not report_dict["ok"]) and (want_code in got_codes):
            return True, f"rejected with {want_code}"
        return False, f"expected invalid:{want_code}, got ok={report_dict['ok']} codes={got_codes}"
    return False, f"unsupported L0 expectation syntax: {expect!r}"


_FREECAD_L2_GAPS: dict[str, str] = {
    "v13_sheet_metal_edge_flange": "gap:GAP_NO_SHEET_METAL_GEOMETRY",
    "core_surface_1_1_revolve": "gap:GAP_EXT_PRECONDITION_FAILED",
}


def _resolve_cad_expect(item: dict[str, Any], level: str, cad: str) -> str | None:
    """Resolve L1/L2 expectation for ``cad``, with a fallback for ``freecad``."""
    expect_map = item.get("expect") or {}
    explicit = (expect_map.get(level) or {}).get(cad)
    if explicit is not None:
        return str(explicit)
    if cad != "freecad":
        return None
    l0 = str(expect_map.get("L0") or "")
    if level == "L1":
        if l0 == "valid":
            return "accept"
        if l0.startswith("invalid:"):
            return "reject"
        return None
    if level == "L2":
        if l0.startswith("invalid:"):
            return "reject"
        if l0 == "valid":
            return _FREECAD_L2_GAPS.get(str(item.get("id") or ""), "compiled")
    return None


def _match_adapter(expect: str, res: dict[str, Any], level: str) -> tuple[bool, str]:
    if res.get("native_called") is not False:
        return False, "adapter violated offline rule: native_called must be false"
    if expect == "accept":
        return (bool(res.get("accepted")), f"accepted={res.get('accepted')} codes={res.get('codes')}")
    if expect == "reject":
        return (not bool(res.get("accepted")), f"accepted={res.get('accepted')} codes={res.get('codes')}")
    if expect == "compiled" and level == "L2":
        return (bool(res.get("compiled")), f"compiled={res.get('compiled')} gaps={res.get('gaps')}")
    if expect.startswith("gap:"):
        want = expect.split(":", 1)[1]
        gaps = res.get("gaps") or []
        codes = [g["code"] if isinstance(g, dict) else str(g) for g in gaps]
        return (want in codes, f"expected gap:{want}, got {codes}")
    return False, f"unsupported {level} expectation: {expect!r}"


def run_conformance(
    *,
    level: str = "L0",
    manifest_path: Path | None = None,
    adapter_cmd: str | None = None,
    cad: str | None = None,
    report_path: Path | None = None,
) -> dict[str, Any]:
    root = repo_root_or_cwd()
    mpath = manifest_path or (root / "conformance" / "manifest.json")
    manifest = json.loads(mpath.read_text(encoding="utf-8"))
    results: list[dict[str, Any]] = []
    passed = 0
    failed = 0
    skipped = 0

    for item in manifest.get("fixtures", []):
        fid = item["id"]
        fpath = root / item["path"]
        if not fpath.is_file():
            failed += 1
            results.append({"id": fid, "ok": False, "detail": f"missing file {item['path']}"})
            continue
        actual_sha = sha256_file(fpath)
        if item.get("sha256") and actual_sha != item["sha256"]:
            failed += 1
            results.append({"id": fid, "ok": False, "detail": f"sha256 mismatch ({actual_sha})"})
            continue

        if level == "L0":
            graph = json.loads(fpath.read_text(encoding="utf-8-sig"))
            rep = validate(graph, profile=item.get("profile"))
            ok, detail = _match_l0(item["expect"]["L0"], rep.to_dict())
            results.append({"id": fid, "ok": ok, "expect": item["expect"]["L0"], "detail": detail})
            if ok:
                passed += 1
            else:
                failed += 1
        else:
            if not adapter_cmd or not cad:
                raise ValueError(f"Level {level} requires both --adapter and --cad")
            cad_expect = _resolve_cad_expect(item, level, cad)
            if cad_expect is None:
                skipped += 1
                results.append({"id": fid, "ok": True, "skipped": True, "detail": f"no {level}/{cad} expectation"})
                continue
            with tempfile.TemporaryDirectory() as td:
                out_json = Path(td) / "out.json"
                cmd = shlex.split(adapter_cmd) + ["--level", level, "--in", str(fpath), "--out", str(out_json)]
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30, check=False)
                if proc.returncode != 0 or not out_json.is_file():
                    failed += 1
                    results.append({"id": fid, "ok": False, "detail": f"adapter exit={proc.returncode} stderr={proc.stderr[:200]}"})
                    continue
                ares = json.loads(out_json.read_text(encoding="utf-8"))
                ok, detail = _match_adapter(cad_expect, ares, level)
                results.append({"id": fid, "ok": ok, "expect": cad_expect, "detail": detail})
                if ok:
                    passed += 1
                else:
                    failed += 1

    summary = {
        "level": level,
        "cad": cad,
        "total": len(results),
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "ok": failed == 0,
        "results": results,
    }
    if report_path:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary
