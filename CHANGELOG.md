# Changelog

All notable changes to **CrossCAD-IR** are documented in this file.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and Semantic Versioning.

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
