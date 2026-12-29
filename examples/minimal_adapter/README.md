# Minimal L1/L2 Adapter Example — Hello Plate

A minimal MIT reference implementation of the black-box offline adapter protocol ([`spec/CONFORMANCE.md` §2](../../spec/CONFORMANCE.md)), showing how a new CAD backend can integrate with `CrossCAD-IR` in ~80 lines of Python without launching any CAD software (`native_called: false`).

## Quickstart / 快速上手

1. Run L1 (accepts valid Layer 1 graphs, rejects invalid ones; `compiled` is always `false`):

```bash
python examples/minimal_adapter/hello_plate_adapter.py \
  --level L1 \
  --in conformance/valid/core/dual_verified_plate.json \
  --out build/hello_l1.json
```

2. Run L2 (compiles only the 4-node Hello Plate subset `sketch` / `extrude` / `hole` / `fillet`; reports `GAP_UNSUPPORTED_NODE_V1` for out-of-scope nodes such as `draft`):

```bash
python examples/minimal_adapter/hello_plate_adapter.py \
  --level L2 \
  --in conformance/valid/core/dual_verified_plate.json \
  --out build/hello_l2.json
```

3. Hook into the official conformance runner:

```bash
crosscad-ir conformance run \
  --level L1 \
  --cad creo \
  --adapter "python examples/minimal_adapter/hello_plate_adapter.py"
```

## Notes / 说明

- `validate` and `normalize` stay strictly separated (zero implicit normalization).
- Unsupported nodes fail closed with structured `gaps[]` rather than silently skipping features.
- External implementers may keep any internal Layer 0 representation as long as the JSON output matches §2.
