# Changelog

All notable changes to **CrossCAD-IR** are documented in this file.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and Semantic Versioning.

## [Unreleased]

### Added
- Pre-03 expands the Profile 1.2 draft to 38 nodes. The new part features are surface cuts and variable-radius fillets. Profiles 1.0 and 1.1 are unchanged.
- Added schema constraints, surface reference checks and three conformance fixtures for L0 and the Creo offline adapter.
- Archived seven Creo 10 final-reload results from five hand-authored fixtures and two SolidWorks exports. The matrix now summarizes 13 evidence files as 11 distinct fixture and link pairs.

### Fixed
- Reject topology selectors using `edge_index` on all nodes and checked anchors.
- Include profiles, schemas and error codes in the source distribution so wheels built from it carry the contract data.

### Changed
- `README.md`: restructured in the MechDog community style (matching `MCP_CREO_MechDog`), adding current release summary, highlights, repo overview, 3-step quick start, Python API example, MechDog community & open-source matrix, documentation navigation, and known boundaries while keeping the auto-generated matrix and CI disclaimer intact.

## [1.1.2] - 2026-12-27

### Fixed
- `crosscad_ir/validate.py`: aligned `ADJACENT_SKETCH_CONSUMERS` with Creo `profile.py` (exact 8 items: removed `sweep`, added `helix`). Added backward-ref and target-type checks for non-adjacent `sketch` consumers (`sweep`, `surface_sweep`, `surface_planar`), plus `path` type and `sketch != path` checks for `sweep` / `surface_sweep`.
- `spec/EXCHANGE_PROFILE.md` and `profiles/profile-1.{0,1,2}.0.json`: synced adjacent-sketch consumer list (8 items including `helix` and `surface_revolve`, excluding `sweep`) and documented non-adjacent `sweep` / `surface_sweep` reference rules.
- `tools/check_version_consistency.py`: allow README install tag to match `__version__` during pre-release bump PRs (before the new tag is pushed) while keeping `--release-tag` strict.

### Changed
- `README.md`: updated version badge and install command tag to `1.1.2` / `@v1.1.2`, and added CI boundary disclaimer above the auto-generated L3 matrix block.
- `spec/CONFORMANCE.md`: updated L0~L3 compliance table to honestly reflect current adapter status (`◐` / `🚧` / `—`), added legend and `conformance_level` restriction (L1/L2 only), and documented `validate`/`normalize` ordering contract and optional diagnostic fields.
- `spec/LAYERS.md`: clarified that `0.8.0-mechdog-draft` is validated strictly as Layer 1 (Profile 1.0, no lenient mode) and `"1.0.0"` is a SW Layer 0 internal alias.
- `.github/pull_request_template.md`: added checklist item for syncing `spec/CONFORMANCE.md` with `conformance run` summary.
- `pyproject.toml`: switched to single-source dynamic version from `crosscad_ir.__version__`.
- `.github/workflows/release.yml`: enforced version/tag consistency and non-empty `CHANGELOG.md` release notes (fail instead of fallback).

### Added
- Conformance fixtures & unit tests for non-adjacent `sweep` (`sketch != path`, forward `sketch` ref, `circular_diameter`, `surface_sweep`) and adjacent `helix` (`SKETCH_NOT_PRECEDING`).
- `tools/check_version_consistency.py` and `tests/test_version_consistency.py`, wired into `.github/workflows/contract-gate.yml` and `.github/workflows/release.yml`.
- `tools/probes/catia_asm/`: archived CATIA V5 assembly constraint probes (v1, v2.1, VBScript), B32 SP6 results (`results/`), AI/manual guides, and `README.md`.
- `tools/probes/sw08_flipped_frame/README.md`: repo-path rerun guide for SW-08 verification and SW-03 regression against `conformance/valid/frame/`.
- `docs/tasks/任务卡_SW-03_拉伸方向基准与回执告警.md`: published SW-03 task card with graph-level warning bubbling and truncation details.

## [1.1.1] - 2026-12-26

### Fixed
- Normalize CRLF to LF in `crosscad_ir.evidence.sha256_file` for text/JSON fixtures and enforce LF via `.gitattributes` so fixture SHA-256 hashes are identical across Windows and Linux CI runners.

## [1.1.0] - 2026-12-26

### Added
- Initial standalone MIT contract repository `wudahua/CrossCAD-IR` (ADR-001 ~ ADR-009).
- Migrated clean-room `spec/EXCHANGE_PROFILE.md` and `profiles/profile-1.0.0.json`, `profile-1.1.0.json`, plus `profile-1.2.0.json` preview contract.
- Added `spec/LAYERS.md`, `spec/UNITS_AND_FRAMES.md` (incorporating SW-08 flipped-frame live findings), `spec/MATE_MAPPING.md` (SW / Creo 10 / CATIA B32), `spec/EXTENSIONS.md`, `spec/CONFORMANCE.md`, `spec/GOVERNANCE.md`, and 9 ADRs.
- Added Draft 2020-12 JSON Schemas (`schema/crosscad-ir.schema.json`, `schema/crosscad-evidence.schema.json`) and unified error/GAP registry (`codes/codes.json`).
- Implemented pure-Python `crosscad_ir` package (`validate`, `normalize`, `baseline`, `evidence`, `matrix`, `conformance`, `profiles`, `codes`, `units`) and `crosscad-ir` CLI.
- Added initial conformance suite (`conformance/valid/`, `conformance/invalid/`, `conformance/manifest.json`), including the dual-verified example and SW-08 F1~F6 flipped-frame fixtures.
- Recorded initial L3 real-machine evidence from SW-08 (`evidence/sw/`, `evidence/creo/`) and generated `matrix/matrix.json` & `matrix/matrix.md`.
- Added GitHub Actions workflows: `contract-gate.yml`, `evidence-check.yml`, `release.yml`.
