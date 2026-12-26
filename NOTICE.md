# Third-Party & Clean-Room Provenance Notice

`CrossCAD-IR` is released under the **MIT License** (see [LICENSE](LICENSE)).

## License Isolation Principle (ADR-006)

This repository is a pure **contract, schema, validator, and conformance** repository. It contains **zero** CAD execution compilers, **zero** SolidWorks COM/C# code, and **zero** source files, comments, or error strings copied from AGPL-3.0 repositories (specifically `MCP_Solidworks_Mechdog` / upstream SolidPilot).

## Provenance of Migrated Files

| Path in `CrossCAD-IR` | Origin | Original License | Author / Notes |
|---|---|---|---|
| `spec/EXCHANGE_PROFILE.md` | `wudahua/MCP_CREO_MechDog` `docs/interop/MECHDOG_EXCHANGE_PROFILE.md` | MIT | MechDog Project Contributors (clean-room specification) |
| `profiles/profile-1.0.0.json`, `profile-1.1.0.json`, `profile-1.2.0.json` | Derived from `wudahua/MCP_CREO_MechDog` `src/creo_mechdog/contracts/mapping_matrix.json` | MIT | MechDog Project Contributors (clean-room node table) |
| `crosscad_ir/units.py`, `crosscad_ir/baseline.py` | Clean-room pure-Python math adapted from `wudahua/MCP_CREO_MechDog` `src/creo_mechdog/crosscad/` | MIT | MechDog Project Contributors (zero CAD / numpy deps) |
| `spec/MATE_MAPPING.md` | Synthesized from `MCP_CREO_MechDog` `docs/interop/MATE_ALIGNMENT_CALIBRATION.md` (MIT) and CATIA B32 empirical probe results (2026-12-26) | MIT | MechDog Project Contributors |
| `tools/probes/` | Independent CATIA V5 COM/CATScript assembly probes, B32 SP6 probe results, and SW-08 flipped-frame rerun guide | MIT | MechDog Project Contributors (zero SolidWorks / AGPL code) |
| `docs/tasks/` | Cross-repo implementation task cards (e.g. SW-03) distributed via `CrossCAD-IR` | MIT | MechDog Project Contributors (zero SolidWorks / AGPL code) |
| All other files (`schema/`, `codes/`, `crosscad_ir/`, `conformance/`, `evidence/`, `spec/adr/`, `.github/`) | Authored directly for `CrossCAD-IR` | MIT | MechDog Project Contributors |
