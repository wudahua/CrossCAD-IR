#!/usr/bin/env python3
"""Minimal CrossCAD-IR L1/L2 black-box conformance adapter example ("Hello Plate") (MIT).

Demonstrates the subprocess contract defined in spec/CONFORMANCE.md §2 without
connecting to any CAD software (`native_called: false`).

Usage:
    python examples/minimal_adapter/hello_plate_adapter.py --level L1|L2 --in fixture.json --out result.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

try:
    import crosscad_ir as cx
except ModuleNotFoundError:  # Allow running directly from a repo checkout without installing
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    import crosscad_ir as cx

SUPPORTED_HELLO_PLATE_NODES = frozenset({"sketch", "extrude", "hole", "fillet"})


def evaluate(graph: Any, *, level: str) -> dict[str, Any]:
    lv = level.upper()
    if lv not in ("L1", "L2"):
        raise ValueError(f"Unsupported conformance level: {level!r}")

    rep = cx.validate(graph)
    codes = [str(e.get("code")) for e in rep.errors]
    gaps = list(rep.gaps)
    warnings = [str(w.get("code")) for w in rep.warnings]

    accepted = len(rep.errors) == 0
    if lv == "L1":
        return {
            "adapter": "HelloPlateExample 0.1.0",
            "crosscad_ir": cx.__version__,
            "level": "L1",
            "accepted": accepted,
            "compiled": False,
            "codes": codes,
            "gaps": gaps,
            "warnings": warnings,
            "native_called": False,
        }

    # L2: pretend our minimal backend only lowers sketch/extrude/hole/fillet.
    if isinstance(graph, dict) and isinstance(graph.get("nodes"), list):
        for idx, node in enumerate(graph["nodes"]):
            if not isinstance(node, dict):
                continue
            ntype = str(node.get("type") or "")
            if ntype and ntype not in SUPPORTED_HELLO_PLATE_NODES:
                gaps.append(
                    {
                        "code": "GAP_UNSUPPORTED_NODE_V1",
                        "path": f"$.nodes[{idx}]",
                        "node_id": node.get("id"),
                        "message": f"Node type {ntype!r} is outside the Hello Plate minimal subset.",
                    }
                )

    compiled = accepted and len(gaps) == 0
    return {
        "adapter": "HelloPlateExample 0.1.0",
        "crosscad_ir": cx.__version__,
        "level": "L2",
        "accepted": accepted,
        "compiled": compiled,
        "codes": codes,
        "gaps": gaps,
        "warnings": warnings,
        "native_called": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Minimal CrossCAD-IR L1/L2 adapter example")
    parser.add_argument("--level", required=True, choices=["L1", "L2"])
    parser.add_argument("--in", dest="in_path", required=True, type=Path)
    parser.add_argument("--out", dest="out_path", required=True, type=Path)
    args = parser.parse_args(argv)

    graph = json.loads(args.in_path.read_text(encoding="utf-8-sig"))
    result = evaluate(graph, level=args.level)
    args.out_path.parent.mkdir(parents=True, exist_ok=True)
    args.out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
