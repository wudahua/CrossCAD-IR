# Changelog

All notable changes to **CrossCAD-IR** are documented in this file.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and Semantic Versioning.

## [1.5.1] - 2027-01-02

> Non-breaking `change:A-minor` patch release fixing **F1–F4 & C6** surfaced by the 34-part / 89-component `dtv_complete` (All-Terrain Tracked Scooter) production audit (PR #147). **100% backward compatible with `@v1.5.0` and `@v1.4.x`. Zero changes to frozen `profiles/profile-1.{0,1,2,3,4}.0.json`, 70 `conformance/` models, `evidence/`, `matrix/`, or `trials/`.**

### Fixed
- **F1 — `Profile 1.5.0` self-consistency & machine-readable rules (`profiles/profile-1.5.0.json`, `crosscad_ir/normalize.py`)**:
  - Removed legacy `"non-twisted"` / `"twisted sweep falls back to GAP-v1"` contradictions from `sweep` and `surface_sweep`.
  - Documented both canonical `curve_pattern.alignment` and equivalent boolean aliases (`tangent_to_curve` / `align_to_curve`), and extended `normalize(..., target_profile="1.5")` to canonicalize `align_to_curve=true` → `alignment="tangent_to_curve"`.
  - Added optional machine-readable `conditional_rules` on `sweep`, `surface_sweep`, and `curve_pattern`.
- **F2 — Strict kinematic redundancy vs partial closed-loop overlap (`crosscad_ir/dof_audit.py`, `crosscad_ir/cli.py`)**:
  - Restricted `redundant_mate_ids` / `is_redundant` / `is_redundant_in_loop` strictly to **`drop == 0`** (true zero-DOF-impact removal).
  - Added `partially_redundant_mate_ids` / `is_partially_redundant_in_loop` for parallel closed-loop mates with `0 < drop < raw_row_count` (removing them increases `system_dof` by `drop`).
  - Updated `status_classification` and `dof-audit` CLI summary (`partially_redundant_mates=...`).
- **F3 — Deduplicated, structured-first `omitted_mates_hint` (`crosscad_ir/dof_audit.py`)**:
  - Prioritized structured `omitted_mates` across `manifest.json`, `compatibility.json`, and nested `compatibility.json.assemblies.*.omitted_mates` (accepting `mate_type` or `type`), deduplicated across mirrored files and against structured entries.
  - Separated omitted feature nodes (`belt_chain`) from omitted mates via `entry_kind`.
  - Replaced blind `json.dumps` substring matching with exact `mate_type`/`type` lookup and word-boundary patterns on `code`/`message` only (never `reason`, preventing `derived_from_belt` from hijacking `gear`).
- **F4 — `omitted_mates` sync check & DOF warning forwarding (`crosscad_ir/package.py`)**:
  - Added `PACKAGE_OMITTED_MATES_OUT_OF_SYNC` warning when `omitted_mates` is missing from `manifest.json` or disagrees with `compatibility.json` / transmission-mate `gaps[]`.
  - Forwarded every `dof_rep.warnings` item into `PackageReport.warnings` as `PACKAGE_DOF_AUDIT_DETAIL` regardless of `dof_rep.ok`.
- **C6 — Pattern `geometry_pattern=true` Fail-Closed directly in `validate()` (`crosscad_ir/validate.py`, `crosscad_ir/normalize.py`)**:
  - Added `geometry_pattern` to `KNOWN_NODE_KEYS` for `linear_pattern`, `circular_pattern`, and `curve_pattern`: `true` emits `GAP_UNSUPPORTED_SUBMODE` in `validate()`; `false` is transparently stripped by `normalize()`.

### Changed
- `crosscad_ir/__init__.py`, `schema/crosscad-{ir,evidence,package}.schema.json`, `README.md`, `skills/crosscad-ir-author/SKILL.md`, `tests/test_freecad_enum_v141.py`, `tests/test_crosscad_ir.py`: bumped version / `$id` / `@v1.5.1` references (`unittest 163/163`).

## [1.5.0] - 2027-01-02

> Non-breaking `change:A-minor` milestone release freezing **`Profile 1.5.0` (`crosscad-ir/1.5`, `41` nodes)** after **4/4 CAD engine Stage 3 closure** (CATIA #140, Creo #144, SolidWorks #145, FreeCAD #141) and **`BENCH-M6.2`** (`940/962 = 97.71%`). **100% backward compatible with `@v1.4.x`. All frozen `profiles/profile-1.{0,1,2,3,4}.0.json` and 58 legacy `conformance/` fixtures remain completely untouched.**

### Added
- **Frozen `Profile 1.5.0` (`crosscad-ir/1.5`, `41` nodes, `profiles/profile-1.5.0.json`, `RFC-004`, PR #139 / #142)**:
  - Core **`P0-1a`**: explicit `extrude.draft_outward` when `draft_angle > 0` and calibrated four-quadrant `flip_side_to_cut=true` (cut-only) semantics.
  - Core **`P0-1b`**: asymmetric two-sided extrude (`end2` / `depth2`) and explicit bidirectional thin-wall extrude (`thin_type` / `thin_thickness2`).
  - Core **`P0-2`**: pure local 2D `extrude.region_anchors[]` (`interior_point` / `point_2d`, optional `excluded_points`, `expected_area_m2`) with strict Layer-0 topology-key rejection.
  - Core **`P0-3`**: `virtual_sharp` virtual intersection anchor inside sketch `constraints[]` / `dimensions[]` `refs[]` with `intent_summary.auxiliary_added` accounting and rollback hygiene.
  - Core **`P0-4`**: `edgeAnchor.full_loop` (boolean) and `adjacent_normals` (`1–2` outward unit 3D normals, backward-compatible across legacy `1.1`/`1.2` packages) to disambiguate 180-degree cylindrical seam splits.
  - Optional `Ext` **`P1-1`** (`sweep.twist_angle` paired with `twist_ctrl: "constant_twist_along_path"`) and **`P1-2b`** (`curve_pattern.alignment` + `offset_curve`).
  - Independent **`hybrid_brep` track `P1-3`**: new node type **`base_brep`** (`nodes[0]` only, root `transfer_tier: "hybrid_brep"`, STEP path/SHA-256/units checks in `package verify`) isolated from the pure-parametric L3 matrix (`hybrid_evidence_records`).
  - Tilted-plane datum guard (`|cross(sketch_normal, datum_normal)| > 1e-4` forbidden when pairing `ref.datum` + `frame`) and `dof-audit` `omitted_mates_hint` scanning `manifest.omitted_mates` / `compatibility.json`.
  - Added 12 MIT Clean-Room L0 conformance test models (`58 → 70`).
- **Offline `dof-audit` Cylinder Axis Recovery & Optional `faceAnchor.axis_point` (PR #143)**:
  - Added optional backward-compatible `faceAnchor.axis_point` (`vec3`) in `schema/crosscad-ir.schema.json` and `crosscad_ir/validate.py`.
  - Updated `crosscad_ir/dof_audit.py` to extract analytical cylinder axes from `extrude(arc / arc_3point / slot)` and recover true axis points from `part_graph` or explicit `axis_point` even when `anchor["dir"]` is present; prevents fake `concentric_radial_gap`s and spurious spin locking when CAD exporters emit cylinder surface points.
  - Updated `crosscad_ir/package.py` so `verify_package(..., check_dof=True)` emits diagnostic `dof_audit` output even when `len(errors) > 0` (keeping `ok=False` Fail-Closed).
- **4/4 Stage 3 Real-Machine Closure & `BENCH-M6.2` (PR #140, #141, #144, #145)**:
  - **CATIA** B32 SP6 (#140, `4796525`), **Creo** 10.0 (#144, `88449b1`), **SolidWorks** 2024 SP4 (#145, `1003edc`, incl. `sw_v15_hybrid_base_brep/` & `FeatureCut4` `flip_side_to_cut` draft-flip calibration), **FreeCAD** 26.3.0 (#141, `a8877f6`, incl. `freecad_v15_hybrid_base_brep/`): **`24/24` L3 `PASS_CORE_STRICT`**, **`8/8` L4 `task_satisfied`**, **`70/70` L0–L2**.
  - Repo totals: **`210` L3 evidences / `198` pure-parametric matrix records (`17` directed links) + `4` isolated `hybrid_brep` records**, **`245` verified L4 receipts (`243` summary)**, **`34/34` packages**, **`159/159` unit tests**.
  - **`CrossCAD-IR-Bench` `BENCH-M6.2`** (`@v1.4.6` + `FreeCAD v0.6.8`, `9ce8547`): `S4 940/962 = 97.71%` (`DeepCAD 500/500`, `Fusion 193/195`, `FreeCAD-library 247/267 = 92.51%`, `A=0`, `SKETCH_INTENT_UNEXPORTED=0`, `EXPORT_UNDECLARED_VENDOR_FIELD=0`) + 8/8 ISO 4762 OCCT `7.8.1` recompute audit (`core_strict 1e-4` unchanged).

### Changed
- `profiles/profile-1.5.0.json`: switched `"status"` from `"draft"` to `"frozen"`.
- `crosscad_ir/__init__.py`, `schema/crosscad-{ir,evidence,package}.schema.json`: bumped version / `$id` to `1.5.0`.
- `spec/rfc/RFC-004-profile-1.5.md`, `README.md`, `skills/crosscad-ir-author/SKILL.md`, `tests/test_freecad_enum_v141.py`, `tests/test_profile_15.py`, `tests/test_crosscad_ir.py`: finalized status, Stage 3 closure table, `@v1.5.0` badge/install/release links, and version assertions.

## [1.4.6] - 2027-01-02

> Non-breaking `A-patch` milestone release completing **Phase 8 (`8Bar_Elevator` 4-CAD design-intent interoperability)**, **Phase 8.5 (all 4 CADs & Bench aligned to `@v1.4.5`)**, and **Phase 8.6 (whole-package verification, zero-CAD 6-DOF kinematics audit, AI Skill 2.0, `RFC-004` Draft & `BENCH-M6`)**. **100% backward compatible with `@v1.4.0`–`@v1.4.5`. All frozen `profiles/profile-1.{0,1,2,3,4}.0.json` and 58 `conformance/` fixtures remain completely untouched.**

### Added
- **Official `crosscad-package/1` JSON Schema & Whole-Package Verifier (`schema/crosscad-package.schema.json`, `crosscad_ir/package.py`, PR #135)**:
  - Registered `crosscad-package.schema.json` (Draft 2020-12) in `crosscad-ir schema selfcheck` (`4/4` schemas OK).
  - Added `crosscad_ir.verify_package()` / `PackageReport` and CLI `crosscad-ir package verify <path> [--batch] [--strict-export] [--strict-intent] [--strict-fields] [--check-dof] [--json]`, verifying manifest schema, path-escape guards, SHA-256 digests, non-empty IR graphs, part/assembly domain isolation, `component.source.path` closure, counts, baseline completeness, and `compatibility.json` gap sync (**32/32** existing repo packages pass with `0` errors and `0` warnings).
- **Zero-CAD Offline 6-DOF Assembly Constraint & Null-Space Auditor (`crosscad_ir/dof_audit.py`, PR #135)**:
  - Pure-stdlib (zero `numpy`) clean-room implementation inspired by MIT `Solidworks_ClashMate_MechDog` (`SparseBasis` full-row-pivoting RREF + spatial-twist projection).
  - Exposed `crosscad_ir.audit_assembly_dof()`, `DofAuditReport`, CLI `crosscad-ir dof-audit <path> [--exclude-mate ...] [--strict] [--json]`, and `package verify --check-dof`.
  - Handles recursive nested subassemblies, legacy `1.2` analytical `anchor.dir` fallback from sibling `parts/*.ir.json`, order-independent leave-one-mate-out loop redundancy detection, and name-independent isolated axial spin vs coupled mechanism DOF separation (**10/10** real repo assembly packages pass with `0` inconsistencies, `0` unresolved, `0` unsupported).
- **AI Authoring Skill Upgraded to 2.0 Dual-Track Sketch Design Intent (`skills/crosscad-ir-author/`, PR #135)**:
  - Upgraded golden examples `01`, `02`, `03`, `05`, and `06/parts/slide_pin` with `sketch_mode: "hybrid"`, `eid`, `constraints[]`, `dimensions[]`, and `intent_summary` (`verify_export(..., strict_intent=True, strict_fields=True)` clean).
  - Expanded `SKILL.md` (12 rules + `export-verify` / `package verify` / `dof-audit` commands), `references/node_catalog_1_4.md`, and `scripts/self_heal_check.py`.
- **`RFC-004` Draft & `BENCH-M6` Empirical Baseline (PR #135 + `CrossCAD-IR-Bench` PR #5)**:
  - Added `spec/rfc/RFC-004-profile-1.5.md` (`Status: Draft`) and `docs/tasks/任务卡_Phase8.6_BENCH_M6_v145防漏门禁与2.0草图意图千件基线复测.md`.
  - `CrossCAD-IR-Bench` `BENCH-M6` (`@v1.4.5` + `FreeCAD v0.6.4`): `sample_1000` `930/962 = 96.67%` (`DeepCAD 500/500`, `Fusion 193/195`, `A_protocol_semantic = 0`) and first 1,000-model 2.0 sketch-intent baseline on wild `FreeCAD-library` (`223` models / `400` sketches / `138` FD; constraints retained `95.15%`, dimensions retained **`98.22%` / `0 RB`**, **`SKETCH_INTENT_UNEXPORTED = 0`**).
- **4-CAD `8Bar_Elevator` Wave 2 & Phase 8.5 Closure (PR #134, PR #136)**:
  - `FreeCAD v0.6.2` (`PR #134`): `13/13` parts + 23-inst assembly `PASS_CORE_STRICT` (`bbox_abs_m=0.584 nm`), `c=194/205`, `d=37/37`, L4 `2/2 task_satisfied`.
  - `CATIA v1.23.1` (`PR #136`): `13/13` parts + 23/23 poses (`0.0 m / 0.0°`) + 31/31 mates solved `PASS_CORE_STRICT` (`bbox_abs_m=1.00 nm`), `c=191/205`, `d=37/37`, L4 `base` `task_satisfied` & `joint_arm_big` honest `execution_or_regen_failed`.
  - Totals: **`186` L3 evidences / `178` deduplicated matrix records / `17` directed links / `235/235` verified L4 receipts / `142/142` unit tests**.

### Changed
- `crosscad_ir/__init__.py`, `schema/crosscad-{ir,evidence,package}.schema.json`: bumped version / `$id` to `1.4.6`.
- `README.md`, `skills/crosscad-ir-author/SKILL.md`, `tests/test_freecad_enum_v141.py`, `tests/test_crosscad_ir.py`, `tests/test_v145_scooter_audit_guards.py`: bumped version badge, `@v1.4.6` install/release links, CLI references, and version assertions.

## [1.4.5] - 2027-01-01

> Non-breaking `A-patch` hardening release prompted by the 34-part + 89-component `dtv_complete` (All-Terrain Tracked Scooter) Layer 1 export & rebuild audit. **100% backward compatible with `@v1.4.0`–`@v1.4.4`. All frozen `profiles/profile-1.{0,1,2,3,4}.0.json` and 58 `conformance/` fixtures remain completely untouched.**

### Added
- **Non-Twisted Sweep & Curve-Pattern / Revolve Fail-Closed Guards (`C1` / `C2` / `C8`, `crosscad_ir/validate.py`, `crosscad_ir/normalize.py`)**:
  - `sweep` / `surface_sweep`: recognized `twist_ctrl` / `twist_control_type`, validated `twist_angle`, and enforced **`GAP_UNSUPPORTED_SUBMODE`** when `|twist_angle| > 1e-12` or non-constant twist controls are requested (aligning validator with `profile-1.4.0.json`).
  - `extrude`: added `thin_thickness2` to `KNOWN_NODE_KEYS["extrude"]`, validated positive `thin_thickness` / `thin_thickness2` (required for `two_direction`), and emitted `UNCALIBRATED_EXTRUDE_SUBMODE` warning when `thin=true`.
  - `curve_pattern` / `revolve` / `linear_pattern`: flagged `curve_pattern.{tangent_to_curve,align_to_curve,offset_curve,flip}=true` and non-default `revolve.revolve_type` with `GAP_UNSUPPORTED_SUBMODE`; rejected `linear_pattern.flip=true` with `CROSSCAD_PROFILE_INVALID`; kept `geometry_pattern` undeclared so strict `verify_export` blocks silent omission.
  - Added explicit transparent `normalize()` cleanup rules for harmless defaults only: `revolve.strip_default_revolve_type`, `linear_pattern.strip_noop_flip_false`, and `curve_pattern.strip_noop_false_flags`.
- **Tightened Zero-Origin Anchor Verification (`C7`, `crosscad_ir/validate.py`, `codes/codes.json` `38 → 39`)**:
  - Required non-empty `kind` for `origin_anchor_verified=true` at `[0,0,0]`, unit `dir` for `datum_plane`, unit `dir` + positive `radius` for `cylinder`/`circle`/`cone`, and positive `radius` for `sphere` (validating `dir` norm whenever provided).
  - Added warning code **`ORIGIN_ANCHOR_AMBIGUOUS`** on assembly `mate` non-datum `kind="plane"` anchors at local `[0,0,0]`.
- **Spec, Governance & Task Card Hardening (`C5` / `C6`)**:
  - `spec/UNITS_AND_FRAMES.md` §3.1: added explicit `canonical_datum → sketch_frame` reversal truth table covering zero-offset datums, non-zero offset reference planes (`ref.datum + offset`), and planar B-Rep faces (`ref.face`).
  - `spec/GOVERNANCE.md` §5.5: codified anti-silent-stripping rule for non-default geometric fields (`semantic_vs_metadata`).
  - Updated `docs/tasks/任务卡_Phase8.5_野生装配体跨核防漏门禁与四端编译器缺陷清零.md` with Section 六 (`v1.4.5` guards & `[TO:SW] v0.36.4` `P1~P7` checklist) and `skills/crosscad-ir-author/` (`26 → 27` validator codes).
- **Regression tests**: added `tests/test_v145_scooter_audit_guards.py`.

### Changed
- `crosscad_ir/__init__.py`, `schema/crosscad-ir.schema.json`, `schema/crosscad-evidence.schema.json`: bumped version / `$id` to `1.4.5`.
- `README.md`, `tests/test_freecad_enum_v141.py`, `tests/test_v144_wild_leak_guards.py`, `tests/test_crosscad_ir.py`: bumped version badge, `@v1.4.5` install/release links, `codes/codes.json` count (`39`), and accepted version assertions.

## [1.4.4] - 2027-01-01

> Non-breaking `A-patch` wild-model leak-guard & baseline-compatibility hardening release prompted by the 6-part + 1-assembly `gripper_assembly` cross-CAD feedback audit. **100% backward compatible with `@v1.4.0`–`@v1.4.3`. All frozen `profiles/profile-1.{0,1,2,3,4}.0.json` and 58 `conformance/` fixtures remain completely untouched.**

### Added
- **Layer-1 Unknown/Vendor-Field & Topology-Leak Guards (`crosscad_ir/validate.py`, `schema/crosscad-ir.schema.json`, `codes/codes.json` `36 → 38`)**:
  - Root document schema now sets `"additionalProperties": false` (adding the 4 documented optional root fields `require_sketch_frame`, `auto_generated`, `status`, `prefer_plane`), and `validate()` emits error **`UNDECLARED_VENDOR_FIELD`** on undeclared root keys (blocking leaked fields such as `"fillet_policy": "legacy"`).
  - Node-level undeclared keys emit warning **`UNDECLARED_VENDOR_FIELD`** in `validate()`, and `crosscad_ir.verify_export(..., strict_fields=True)` (default `True`; CLI `--allow-vendor-warnings` opt-out) promotes them to outbound export failure `EXPORT_UNDECLARED_VENDOR_FIELD`.
  - Expanded `FORBIDDEN_TOPOLOGY_KEYS` and schema bans to reject `region_index`, `region_indices`, `loop_index`, `contour_index`, `segment_index`, `segment_id`, and `edge_id`; recursively scanned `region_anchors[]` to block Layer-0 keys (`loops`, `owner_feature`, `curve_id`) and native `skseg:*` identifiers with `TOPOLOGY_INDEX_IN_EXCHANGE`.
  - Added fail-closed guards for uncalibrated `extrude` submodes: `flip_side_to_cut=true` emits `GAP_UNSUPPORTED_SUBMODE`; `draft_angle > 0` without explicit boolean `draft_outward` emits `GAP_EXT_PRECONDITION_FAILED`; clean 2D `region_anchors` and `draft_angle + draft_outward` emit warning **`UNCALIBRATED_EXTRUDE_SUBMODE`**.
- **Nested `crosscad-package/1` Baseline Normalization (`crosscad_ir/baseline.py`, `crosscad_ir/cli.py`)**:
  - Added `normalize_baseline_dict()` implementing `spec/EXCHANGE_PROFILE.md §7.2` lifting (`mass_properties.{volume_m3,surface_area_m2,center_of_mass_m,inertia_com_kg_m2}`, `{x,y,z}` vectors, `bbox_meters`/`bbox` `min_x..max_z`, and conservative `body_box`/`GetBodyBox` detection) so wrong nested baselines yield `FAIL` instead of `UNKNOWN`, while missing `tight_bbox_m` stays `UNKNOWN`.
  - `crosscad-ir export-verify <package_dir>` now checks sibling `<stem>.baseline.json` completeness and warns on missing solid `volume_m3` or `tight_bbox_m`.
- **4-CAD Joint Remediation Task Card**: added [`docs/tasks/任务卡_Phase8.5_野生装配体跨核防漏门禁与四端编译器缺陷清零.md`](docs/tasks/任务卡_Phase8.5_野生装配体跨核防漏门禁与四端编译器缺陷清零.md) covering `SW-1..5`, `CREO-1..8`, `CATIA-1..8`, `FC-1..9`, and `RFC-004 / Profile 1.5.0` wild-feature promotion candidates.
- **Regression tests**: added `tests/test_v144_wild_leak_guards.py` and updated `skills/crosscad-ir-author/` self-heal playbook (`23 → 26` validator codes).

### Changed
- `crosscad_ir/__init__.py`, `schema/crosscad-ir.schema.json`, `schema/crosscad-evidence.schema.json`: bumped version / `$id` to `1.4.4`.
- `README.md`, `spec/GOVERNANCE.md`, `tests/test_freecad_enum_v141.py`, `tests/test_crosscad_ir.py`: bumped version badge, `@v1.4.4` install/release links, `codes/codes.json` count (`38`), and accepted version assertions.

## [1.4.3] - 2027-01-01

> Non-breaking **2.0 Design-Intent Fidelity** patch release introducing the optional **2D sketch geometric constraint & driving-dimension layer**, **`crosscad-ir export-verify` exporter pre-flight gate**, and **`design_intent_metrics`** audit blocks, alongside archiving **Phase 6.5 open-sheet surface pilot closure (`16` directed links / `181` L3 / `227` L4)** and **Phase 7 & 7.5 1,000-model headless benchmark results (`931/962 = 96.78%` clean S4, `FreeCAD-library 238/267 = 89.14%`)**. **100% backward compatible with `@v1.4.0`–`@v1.4.2`. All frozen `profiles/profile-1.{0,1,2,3,4}.0.json` and 58 `conformance/` fixtures remain completely untouched.**

### Added
- **2D Sketch Design-Intent Fidelity Layer & Anti-Silent-Intent-Loss Guards (Phase 8 Step 8.1, PR #123)**:
  - `schema/crosscad-ir.schema.json`: added optional `$defs` (`sketchEntityRef`, `sketchConstraint`, `sketchDimension`, `sketchIntentSummary`) and optional `sketch` properties (`profile[].eid`, `sketch_mode` [`coordinate_locked` / `constraint_driven` / `hybrid`], `constraints[]` with 15 constraint types and sub-point `refs[]` supporting `whole|start|end|center|mid|*_tangent` & `@origin` plus Creo `FEAT-235` `entity_index*` compatibility, `dimensions[]` with 8 SI types in `m`/`rad`, `driving`, `name`, `position`, and `intent_summary`).
  - `codes/codes.json` (`34 → 36`): added **`SKETCH_INTENT_DRIFT`** (`error`, enforcing `1e-5 m` / `1e-4 rad` coordinate-vs-intent consistency, `eid` uniqueness, and `refs[]` closure in `crosscad_ir/validate.py`) and **`SKETCH_INTENT_UNEXPORTED`** (`warning`, flagging silent constraint/dimension drops against `intent_summary`).
  - `crosscad_ir/export_verify.py`, `crosscad_ir/__init__.py`, and `crosscad_ir/cli.py`: added exporter pre-flight self-check API `crosscad_ir.verify_export()` and CLI command `crosscad-ir export-verify <ir_or_package.json> [--strict-intent] [--report out.json]`.
  - `schema/crosscad-evidence.schema.json` & `schema/crosscad-edit-trial.schema.json`: added optional `design_intent_metrics` audit object (`sketches_total`, `fully_defined_sketches`, `constraints_*`, `dimensions_*`, `dropped_external_relations`).
  - Updated `spec/EXCHANGE_PROFILE.md` §8, `skills/crosscad-ir-author/references/{node_catalog_1_4.md,error_self_heal_playbook.md}`, `docs/tasks/任务卡_Phase8_草图几何约束与驱动尺寸无损互通及导出自检门禁.md`, and `tests/test_phase8_sketch_intent.py` (`unittest 118/118`).
- **Phase 6.5 Open-Sheet Surface Pilot Closure & Phase 7 / 7.5 1,000-Model Benchmark Evidence (PR #113–#122)**:
  - All 4 kernels (`SolidWorks`, `CATIA`, `Creo`, `FreeCAD`) completed the `S01/S02a/S02b/S03/S06a/S06b` open-sheet pilot (`24/24` L3 `--strict-completeness` zero errors + `18/18` L4 `task_satisfied` + `S12` spline root-cause attribution), unlocking the **16th directed link** (`hand_authored -> freecad`; **`181` L3 evidences / `174` deduplicated matrix records / `16` links / `227/227` verified L4 receipts**).
  - Standalone neutral referee [`wudahua/CrossCAD-IR-Bench`](https://github.com/wudahua/CrossCAD-IR-Bench) completed the 1,000-model open-source parametric headless stress benchmark: effective `S4` pass rate **`931/962 = 96.78%`** (`S1–S3 960/962 = 99.79%`, `0` `L0_EXPORT_INVALID`): `DeepCAD 500/500 = 100.00%`, `Fusion 360 193/195 = 98.97%`, wild community `FreeCAD-library 238/267 = 89.14%` (up `+74.10 pp` from `15.04%`), `B_transpiler_or_exporter: 212 → 2 (-99.06%)`, and **`A_protocol_semantic = 0`**.

### Changed
- `crosscad_ir/__init__.py`, `schema/crosscad-ir.schema.json`, `schema/crosscad-evidence.schema.json`: bumped version / `$id` to `1.4.3`.
- `README.md`, `tests/test_freecad_enum_v141.py`, `tests/test_crosscad_ir.py`: bumped version badge, `@v1.4.3` install link, release link, navigation link to the Phase 8 task card, and accepted version assertions.

## [1.4.2] - 2026-12-31

> Milestone non-breaking patch release completing **four-kernel $K_4$ full bidirectional connectivity (`15` directed links = 12 CAD↔CAD + 3 `hand_authored`)**, **four-kernel `L0–L4 ✅` certification**, the **AI modeling Skill**, and **Tier-1 surface hygiene & open-sheet comparator/evidence guards**. **100% backward compatible with `@v1.4.0` / `@v1.4.1`. All frozen `profiles/profile-1.{0,1,2,3,4}.0.json` and 58 `conformance/` fixtures remain completely untouched.**

### Added
- **Four-Kernel $K_4$ Bidirectional Connectivity & `L0–L4 ✅` Grand Slam (PR #100–#106, #108, #109, #111)**:
  - Open-source 4th kernel [`MCP_FreeCAD_MechDog`](https://github.com/wudahua/MCP_FreeCAD_MechDog) achieved full **`L0–L4 ✅` certification** (`58/58` L1/L2, `26/26` commercial handoff L3 replays, `2` native `Profile 1.4.0` handoffs, Pilot #0–#3 `23/23`, MVP-10 `9/10` + `1` explicit GAP, `2/2` cross-CAD `1.4` L4 edits).
  - Commercial tri-CAD reverse replay of `handoff/freecad/` closed the final 3 links (`freecad -> solidworks` [PR #108], `freecad -> creo` [PR #109], `freecad -> catia` [PR #111]): **`156` L3 evidences / `150` deduplicated matrix records / `15` directed links / `28` handoffs / `209/209` verified L4 receipts**.
  - Four-kernel cold-start stateless L4 cross-check (`freecad_assoc_curved_bracket_v14`, `R = 65 → 75 mm`, `candidate_count = 1`, `task_satisfied`): CATIA (CGM) **`11,224.4870 mm³`**, Creo (Granite) **`11,224.4918 mm³`** (`0.43 ppm` vs CATIA), SolidWorks (Parasolid) **`11,224.5279 mm³`** (`3.65 ppm` vs CATIA).
- **AI Authoring Skill (`skills/crosscad-ir-author/`, PR #99)**: `SKILL.md`, 40-node Profile `1.4.0` catalog, 21-code self-heal playbook, offline repair script `self_heal_check.py`, and 6 CI-verified golden `1.4` Few-Shot examples.
- **Tier-1 Surface Hygiene Guards & Open-Sheet Comparator/Evidence Unification (PR #110)**:
  - `surface_offset.reverse_to_reversed` transparent normalization rule (`1.3/1.4` rejects legacy `reverse`; conflicting booleans fail closed across all versions).
  - `THICKEN_SIDE_OMITTED` warning code (`codes/codes.json`, `validate.py`) and `ADVISORY_THICKEN_SIDE_OMITTED` (`self_heal_check.py`); `normalize` never guesses omitted `thicken.side`.
  - Fail-closed `GAP_EXT_PRECONDITION_FAILED` guard on `loft` / `surface_loft` / `surface_fill` for uncalibrated G1/G2/tangent/curvature continuity requests.
  - Shared `output_kind` (`solid` / `open_sheet` / `assembly`) graph-based inference in `crosscad_ir/baseline.py` (eliminating filename-token reliance in `matrix.py`), open-sheet strict comparison (zero volume, fake-solid rejection, normal-reversal failure, missing-metric `UNKNOWN`), backward-compatible `output_kind` & `open_sheet_metrics` in `crosscad-evidence/1`, `audit_evidence_completeness()`, and CLI flags `baseline compare --output-kind` & `evidence verify --strict-completeness`.

### Changed
- `crosscad_ir/__init__.py`, `schema/crosscad-ir.schema.json`, `schema/crosscad-evidence.schema.json`: bumped version / `$id` to `1.4.2`.
- `README.md` & `tests/test_freecad_enum_v141.py`: bumped badges, `@v1.4.2` install link, directory counts (`codes/codes.json` 34 entries, `skills/crosscad-ir-author/` 21 validator codes), and version assertions.

## [1.4.1] - 2026-12-31

> Non-breaking patch release enabling **`"freecad"`** as the 4th CAD enum across CrossCAD-IR schemas, CLI, normalizer, conformance runner, and edit-trial summary tooling so standalone open-source repository [`wudahua/MCP_FreeCAD_MechDog`](https://github.com/wudahua/MCP_FreeCAD_MechDog) can submit `evidence/freecad/`, `handoff/freecad/`, and `trials/` PRs against [Issue #96](https://github.com/wudahua/CrossCAD-IR/issues/96). **100% backward compatible with commercial tri-CAD `@v1.4.0` locks (no forced re-lock). All frozen `profiles/profile-1.{0,1,2,3,4}.0.json`, 58 `conformance/` fixtures & `manifest.json`, `handoff/`, `evidence/`, `matrix/`, and `trials/` remain completely untouched.**

### Added
- **4th CAD enum `"freecad"`**:
  - `schema/crosscad-ir.schema.json`: bumped `$id` to `v1.4.1` and added `"freecad"` to `source_cad` enum.
  - `schema/crosscad-evidence.schema.json` & `schema/crosscad-edit-trial.schema.json`: added `"freecad"` to `link.source_cad` and `link.target_cad` enums.
  - `crosscad_ir/normalize.py`: added `"freecad": "sketch_frame"` to `_SOURCE_CAD_BASIS_DEFAULTS`.
  - `crosscad_ir/cli.py`: added `"freecad"` to `conformance run --cad` choices (`sw`, `creo`, `catia`, `freecad`).
  - `crosscad_ir/conformance.py`: added `_resolve_cad_expect()` fallback for `cad == "freecad"` across all 58 frozen fixtures without editing `conformance/manifest.json` (`L1`: `valid -> accept`, `invalid:* -> reject`; `L2`: `invalid:* -> reject`, `v13_sheet_metal_edge_flange -> gap:GAP_NO_SHEET_METAL_GEOMETRY`, `core_surface_1_1_revolve -> gap:GAP_EXT_PRECONDITION_FAILED`, others `compiled`).
  - `crosscad_ir/edit_trial.py`: dynamically computes `extra_cads` from `suites` in `summarize_trials()` and `render_summary_markdown()` so `trials/SUMMARY.md` stays zero-drift today and automatically includes `freecad` once receipts arrive.
- **Regression tests (`tests/test_freecad_enum_v141.py`)**: covers `__version__`, schema self-check, `validate`/`normalize` with `source_cad="freecad"`, evidence/edit-trial schema validation & dynamic `freecad` summary rendering in a temp directory, `run_conformance(level="L1"|"L2", cad="freecad")` on all 58 fixtures (`skipped == 0`), and `cli.main(["conformance", "run", "--level", "L1", "--cad", "freecad", ...])`.

### Changed
- `crosscad_ir/__init__.py` & `pyproject.toml`: bumped `__version__` to `1.4.1` and added `"freecad"` keyword.
- `README.md`, `spec/CONFORMANCE.md`, and `AGENTS.md`: updated version badges / `@v1.4.1` install links, added the `FreeCAD` column (L0 `✅` pending `handoff/freecad/`, L1/L2 `◐`, L3/L4 `🚧` until official PR reports arrive), and added `[TO:FREECAD]` / `[FROM:FREECAD]` routing rules.

## [1.4.0] - 2026-12-30

> **Frozen `Profile 1.4.0` (`change:A-minor`, [RFC-003](spec/rfc/RFC-003-profile-1.4.md))**: unanimously signed 3/3 by SolidWorks, CATIA, and Creo on [Issue #73](https://github.com/wudahua/CrossCAD-IR/issues/73) and verified across all three live CAD kernels (`L1–L4` closure: CATIA [PR #83](https://github.com/wudahua/CrossCAD-IR/pull/83) `8744c22`, SolidWorks [PR #85](https://github.com/wudahua/CrossCAD-IR/pull/85) `227c95d`, Creo [PR #86](https://github.com/wudahua/CrossCAD-IR/pull/86) `1736c53`). **All historical frozen Profile `1.0.0–1.3.0` JSON files and the original 48 L0 conformance fixtures remain untouched.**

### Added
- **Frozen `Profile 1.4.0` (40 nodes, `profiles/profile-1.4.0.json`, `schema/crosscad-ir.schema.json`, `crosscad_ir/validate.py`, `crosscad_ir/normalize.py`)**:
  - **`P0-A2` volume-neutral thread metadata (`ΔV = 0`, `ΔA = 0`)**: inline `hole.thread` (tap drill stays `hole.diameter`; requires `major_diameter > hole.diameter`, `pitch > 0`, and mutually exclusive `through_thread` / `depth <= hole.depth`) plus new node #40 **`cosmetic_thread`** (`external`/`internal`, cylindrical `face`, planar `start_face` mandatory on blind depth per 3/3 consensus).
  - **`P0-A5` parametric editability & associative sketch attachment**: explicit `driving_radius: true` on `arc`/`arc_3point` (eliminating ambiguous/missing arc radius parameters), `sketch.ref.attach` (`curve_normal` / `point_on_curve` + optional `normal_offset` with `1e-5 m` / `1e-4` snapshot validation), and formal `Ext` promotions for `spline(closed: true)`, coplanar-chain `surface_sweep`, and non-planar `trim_surface` chaining into solids.
  - **`P1-A1` multi-point holes (`hole.points[]`)**: coplanar, axis-orthogonal multi-center hole sets sharing a single diameter/depth/thread definition (mutually exclusive with `hole.point`).
- **10 frozen `1.4` L0 conformance fixtures (`conformance/manifest.json` `48 → 58`)**: 5 valid (`hole_threaded_blind_v14`, `cosmetic_thread_external_v14`, `hole_multipoint_plate_v14`, `associative_arc_sweep_v14`, `closed_spline_boss_v14`) and 5 negative guards.
- **Route 2 Batch 1 (`34/34` `/1` receipts, PR #74–#77) & `r2_04_v14` tri-CAD closure (`6/6 task_satisfied`, PR #83/#85/#86)**:
  - All 3 kernels resolved `r2_04_v14` Step 2 (`80 → 90 mm` stateless second edit) with **`candidate_count = 1`**, associative downstream tracking, `body_count = 1`, `through_windows = 2`, `cg_y ≈ 0`, and exact Pappus 45° trimmed area (`0.002177369 m²`; SW ↔ Creo solid volume delta `1.26 ppm`).
  - Total verified L4 receipts: **`158/158`** (`Pilot #0–#3` `69/69`, `MVP-10` `49/49` [non-GAP `24/24` zero degradation], `Route 2` `40/40`).
- **CATIA `1.3` native handoffs & symmetric cross-CAD L3 replay (PR #78, #80, #84)**: archived `catia_drafted_rib_housing_v13` and `catia_curved_visor_shell_v13` (`handoff/` `18 → 20`), both `PASS_CORE_STRICT` on SW and Creo (`catia -> solidworks` & `catia -> creo` both **`11/11`**); plus 8 new `1.4` `final_reload` L3 evidences (`evidence/` **`107` files**, `matrix/` **`101` deduplicated records**).
- **Minimalist star-topology architecture diagram (`docs/assets/crosscad-ir-architecture.svg`, PR #82)**: embedded in `README.md` alongside refreshed `L0–L4` README and GitHub `About` metadata.

### Fixed
- `crosscad_ir/edit_trial.py` (PR #79): tightened `verify_dir()` from `rglob("*.json")` to `rglob("*.trial.json")` so `crosscad-ir edit-trial verify trials/` cleanly validates all `160` trial JSON files without tripping on benchmark `spec.json`/`registry*.json` files.

### Changed
- Promoted `profiles/profile-1.4.0.json` and `trials/route2_complex_cases/registry_v14.json` from `draft` to `frozen` / `frozen_v14`; bumped `$id` in `schema/crosscad-ir.schema.json` and `__version__` to `1.4.0`; updated `spec/rfc/RFC-003-profile-1.4.md`, `spec/EXCHANGE_PROFILE.md`, `spec/CONFORMANCE.md` (`58/58` L0–L2), and `README.md`.

## [1.3.2] - 2026-12-29

> Formal **`L4`** conformance release implementing [RFC-002](spec/rfc/RFC-002-conformance-l4.md) (unanimously signed 3/3 by CATIA, SolidWorks, and Creo on [Issue #69](https://github.com/wudahua/CrossCAD-IR/issues/69)) and staging the Phase 4 Route 2 complex engineering stress-test framework. **All frozen Profile `1.0.0–1.3.0` JSON files, `crosscad-ir` / `crosscad-evidence` schemas, 48 L0 conformance fixtures, 18 `handoff/` packages, 95 L3 evidences, and `matrix/` remain completely untouched.**

### Added
- **Formal `L4` conformance level (`RFC-002` Frozen, `spec/CONFORMANCE.md`)**: promoted `L4` (in-place edit + AI stateless second edit + stop-write guards) to an official conformance row with all three CADs certified **`✅`** (`SolidWorks: 9/9`, `Creo: 8/8`, `CATIA: 7/8, 1 explicit GAP`; Pilot #0–#3 `69/69`, non-GAP MVP-10 **`24/24 = 100%`** zero-degradation).
- **`crosscad-edit-trial/1` schema & validator (`schema/crosscad-edit-trial.schema.json`, `crosscad_ir/edit_trial.py`)**: permanently backward compatible with `/0` (all 118 existing receipts pass unchanged). Adds 3 `/1` hard rules: `native_write.readback_after` (anti-fake-success), at least one non-`global_mass` invariant `scope` (anti-volume-only silent-loss miss), and non-empty `feature_substitutions[].breaks_on`.
- **Automated `l4_certification` summary (`crosscad_ir/edit_trial.py` & `trials/SUMMARY.md` §6)**: computes per-CAD `L4` certification badges directly from verified receipts.
- **Route 2 complex engineering case framework (`trials/route2_complex_cases/`)**: isolated MIT Clean-Room de-identified intake README and `registry.template.json` to empirically drive any future `Profile 1.4` RFC (Route 1 downstream ecosystem demo explicitly deferred to furthest long-term).

### Changed
- **Creo MVP-10 upgraded to `8/8 (100%)` (PR #71, `6c3bf89`)**: `MCP_CREO_MechDog 0.134.0` passed `mvp_08` (`SMT_THICKNESS` linked) and `mvp_09` (`RELATION_LINKED_PLANAR_OFFSET`), reducing tri-CAD `geometry_only` count to **`0`** and triage items from `11` to `9` (`A_protocol_semantic: 0`, `B_adapter_codec: 7`, `verification_gap: 2`).
- `spec/EDIT_TRIAL_L4.md`, `spec/rfc/RFC-002-conformance-l4.md`, and `README.md`: promoted `RFC-002` to `Frozen / Accepted in v1.3.2` and refreshed `L0–L4` / `@v1.3.2` docs.

## [1.3.1] - 2026-12-29

> Patch release packaging Phase 3 L4 edit-trial tooling, `118/118` tri-CAD grand-slam receipts, and the `RFC-002` draft. **All frozen Profile `1.0.0–1.3.0` JSON files, `crosscad-ir` / `crosscad-evidence` schemas, 48 L0 conformance fixtures, 18 `handoff/` packages, 95 L3 evidences, and `matrix/` remain completely untouched.**

### Added
- **Phase 3 `P3-A/B/C/D` tooling & benchmark suites (PR #54, #56, #59, #66)**:
  - `crosscad-ir matrix view` with version/package/fixture-hash filtering and three-state null reporting (`measured` / `not_applicable` / `unmeasured`).
  - `examples/minimal_adapter/` ("Hello Plate" minimal offline L1/L2 black-box adapter & quickstart).
  - Experimental standalone `crosscad-edit-trial/0` schema (`schema/crosscad-edit-trial.schema.json`), `spec/EDIT_TRIAL_L4.md`, and deterministic CLI commands (`edit-trial verify` & `edit-trial summary`).
  - Official Phase 3 benchmark suites (`trials/pilot_00_ab_hole_plate/` through `trials/pilot_03_adjustable_asm/`) and frozen 10-task MVP registry (`trials/mvp_10_tasks/registry.json`, 25 applicable task×direction pairs).
- **118/118 Tri-CAD real-machine L4 edit-trial receipts (PR #55, #57, #58, #61, #63, #64, #65, #67, #68)**:
  - Pilot #0–#3: **69/69 (100%)** across CATIA B30 (`23`), Creo 10 (`23`), and SolidWorks 2024 (`23`).
  - MVP-10 frozen denominator: **25/25 (100% tested)** — SolidWorks `9/9 (100%)`, CATIA `7/8 (88%) + 1 explicit GAP`, Creo `6/8 (75%) + 2 honest geometry_only`, `0` failed or uncaught silent loss, `A_protocol_semantic = 0`.
- **GitHub Issue/PR async collaboration bus (PR #60, #62)**: `AGENTS.md` §7 dynamic `collab-board` protocol and zero-secret `.github/workflows/pr-collab-notify.yml` (`workflow_run` + `push: [main]`, replacing `pull_request_target`).
- **`RFC-002` Draft (`spec/rfc/RFC-002-conformance-l4.md`, [#69](https://github.com/wudahua/CrossCAD-IR/issues/69))**: proposes promoting experimental `L4` in-place editing to a formal conformance level (`crosscad-edit-trial/1`, backward compatible with `/0`).

### Changed
- `crosscad_ir/edit_trial.py` & `trials/SUMMARY.md`: separated `geometry_only` from `failed_or_silent_loss` in the MVP-10 scoreboard and added `triage_counts_by_class` summary counts (PR #66).
- `README.md`: surfaced `trials/`, `trials/SUMMARY.md`, `examples/minimal_adapter/`, `crosscad-edit-trial/0`, `spec/EDIT_TRIAL_L4.md`, and `RFC-002`.

### Fixed
- `crosscad_ir/edit_trial.py` & `trials/SUMMARY.md`: aligned `triage_counts_by_class` key `"A_protocol_gap"` with `schema/crosscad-edit-trial.schema.json` enum `"A_protocol_semantic"`.

## [1.3.0] - 2026-12-29

### Added
- **Frozen Profile 1.3.0 (39 nodes, `change:A-minor`, [RFC-001](spec/rfc/RFC-001-profile-1.3.md))**: promoted `profiles/profile-1.3.0.json` from `draft` to `frozen` after unanimous 3/3 tri-CAD sign-off and Stage 3 real-machine verification across SolidWorks (PR #47), CATIA (PR #48), and Creo (PR #51). Profiles `1.0.0`, `1.1.0`, and `1.2.0` remain frozen and untouched.
  - New core node **`draft`** (neutral-plane draft with world-space unit `pull_direction`, strictly positive `angle` in `(0, pi/2)`, inward-taper invariant along `+pull_direction`).
  - Explicit **`rib`** dual modes (`normal_to_sketch` / `parallel_to_sketch`) with `thickness_side`, world-space `material_direction` / `thickness_direction` (never double-negated by `side1`/`side2`), banning vendor-private `mode` and raw `flip_material` in `1.3`.
  - **`edge_flange.bend_position`** / `length_type` disambiguation (SW ↔ Creo dual-CAD C1 verified at `10,371.2389 mm³`; CATIA explicitly reports `GAP_NO_SHEET_METAL_GEOMETRY`).
  - **`surface_offset`** open-sheet contract (`closed: false` in `1.3`, rejecting closed thickened boxes).
- **10 Profile 1.3 conformance fixtures (48 total, full L0/L1/L2 expectations)**: added 5 positive and 5 negative fixtures (`draft_neutral_block`, `rib_parallel_diagonal`, `rib_normal_single_side`, `sheet_metal_edge_flange_v13`, `surface_offset_open_v13`, and 5 negative guards) and populated tri-CAD `L1`/`L2` expectations in `conformance/manifest.json` (original 38 frozen fixtures untouched).
- **Optional `assembly_metrics` in `crosscad-evidence/1` (PR #38)**: backward-compatible `component_pose_errors`, `constraint_summary`, and `part_sha256_map` (with path-traversal protection) plus consistency validation in `crosscad_ir/evidence.py`.
- **Governance & CI automation (PR #32)**: added `AGENTS.md`, PR template, and PR-time `matrix/` + `README.md` zero-drift check in `.github/workflows/evidence-check.yml`.
- **Tri-CAD Phase 2 assembly & evidence expansion (PR #29–#51)**: archived 5 additional pure Layer 1 `handoff/` packages (total **18**: 12 parts + 6 assemblies, all 6/6 assemblies tri-CAD `PASS_CORE_STRICT`, including `tangent`/`angle` and 2-level nested subassembly) and 31 new `final_reload` L3 evidences (total **95 files / 89 deduplicated records**, **9/9 links 100% `PASS_CORE_STRICT`**; SW 30/30, Creo 33/33, CATIA 26/26).

### Changed
- `spec/MATE_MAPPING.md`: updated with Phase 2 tri-CAD calibrations including Creo 10 `PRO_ASM_ALIGN_NODEP_ANGLE`, CATIA B30 `tangent` polarity and BRep vs datum `angle` behavior, and §1.1 Layer 1 mate/anchor rules (PR #45).
- `spec/CONFORMANCE.md`: updated L0/L1/L2/L3 table to reflect 48/48 compliance across SW (L1; L2 N/A), Creo (L1/L2), and CATIA (L1/L2 with explicit sheet-metal GAP).
- `schema/crosscad-ir.schema.json`: bumped `$id` to `v1.3.0`; added `crosscad-ir/1.3` validation rules (`draft`, `rib`, `surface_offset`, `surface_revolve.axis`, `extrude.end_condition` ban).

### Fixed
- **5 Profile 1.3 contract table errata (PR #49)**: aligned `profiles/profile-1.3.0.json` (and `1.3`-gated schema/validator) without touching frozen `1.0–1.2` JSON files (`revolve.operation` required; removed forbidden Layer 1 topology keys from `fillet`/`chamfer`; enforced explicit non-degenerate 2D `surface_revolve.axis` on `1.3` while preserving frozen `1.1` fixture; synced `thicken` D6 `2T` note; tiered `mate` 8 verified types vs `width`/`gear`).
- **Node-level / nested `anchor_unresolved` & `extrude.end_condition` L0 gaps (PR #50)**: enforced node-level `anchor_unresolved: true` and all §5.4 nested anchor paths (`remove_faces[]`, `face_sets[][]`, `region_anchors[]`, `up_to.face`, `ref.face`, `plane.face`, `sides[].anchor`); added enum & conflict checks for legacy `extrude.end_condition` on `1.0–1.2`, transparent `extrude.end_condition_to_end` normalization, and banned `end_condition` in `1.3`.

## [1.2.1] - 2026-12-28

### Fixed
- `crosscad_ir/normalize.py`: split `surface_cut.direction_to_side` handling between SW-calibrated `flip` (`True -> "positive"`, `False -> "negative"`) and legacy draft `flip_side` (`True -> "negative"`, `False -> "positive"`), preserving conflict refusal when multiple direction fields disagree (PR #16).

### Changed
- `spec/EXCHANGE_PROFILE.md`: recorded `surface_cut.side` Option A semantics and CATIA B30 / SW 2026 SP0.0 calibrations (PR #12, PR #16), `var_fillet` canonical world-space `(x, y, z)` ascending `ratio` edge-direction rule (PR #16), §5.5 `region_anchors` 2D alias alignment (`point_2d`/`interior_point`, `excluded_regions`/`exclude_points`, PR #16), and §3.5 `circular_pattern.equal_spacing` default `true` (PR #27).
- `spec/UNITS_AND_FRAMES.md` §2.1: documented `box` omitted `ref` default datum as `front` (`+Z`), keeping explicit `top` (`+Y`) unchanged (PR #15).
- `spec/MATE_MAPPING.md`: added CATIA V5-6R2020 (B30 SP0) calibrations across all 9 constraint types (`parallel`/`perpendicular`/`tangent`, `Orientation 0/1/2`, `offset(1)` signs, `angle(6)` deterministic negation, `ReferenceProduct.Connections` subassembly path, save-reopen persistence; PR #10).
- `spec/CONFORMANCE.md` & `conformance/manifest.json`: certified all three modeling MCPs (`SolidWorks`, `Creo`, `CATIA`) L0–L3 officially green (PR #19, PR #21, PR #26, PR #27; SW L2 marked `—` as architecture N/A). No changes to frozen `profiles/*.json` node constraints or `schema/*.json`.

### Added
- `handoff/`: archived 13 read-only `crosscad-package/1` handoff packages (`handoff/catia/` 6 parts + 1st pure Layer 1 assembly `catia_block_pin_assembly`, `handoff/solidworks/` 4 parts, `handoff/creo/` 2 parts) with strict offline validation in `tests/test_crosscad_ir.py` (PR #15, #17, #21, #23, #25, #27).
- `evidence/` & `matrix/`: added 51 `final_reload` L3 real-machine evidence records across SolidWorks, Creo, and CATIA (total **64 files / 58 deduplicated records**, **8/8 active links 100% `PASS_CORE_STRICT`**, including the first tri-CAD pure Layer 1 assembly L3 replay `catia_block_pin_assembly` on SolidWorks; PR #9, #13, #14, #15, #17, #20, #21, #22, #23, #24, #26, #27).

## [1.2.0] - 2026-12-27

### Added
- **Frozen Profile 1.2.0 (38 nodes, A-minor)**: promoted `profiles/profile-1.2.0.json` from `draft` to `frozen` with `surface_cut` and `var_fillet` (Profiles 1.0 and 1.1 remain unchanged).
- **BR-03 complete (10/10 flipped-frame fixtures)**: added `N1_sketchframe_aligned_revTrue`, `N2_canonical_aligned_revFalse`, `N3_canonical_aligned_revTrue`, and `N4_canonical_flipped_revTrue` on `crosscad-ir/1.2` under `conformance/valid/frame/`.
- **Contract-tightening negative fixtures (4 new, 38 total)**: `surface_cut_flip_side_forbidden`, `var_fillet_radii_forbidden`, `var_fillet_missing_edges`, and `var_fillet_mixed_radius_forms`.
- **Transparent normalizer rules**: `surface_cut.direction_to_side` (canonicalizes `flip` / `flip_side` / legacy `side` aliases to `side: "positive"|"negative"`, never guessing on conflicting fields) and `var_fillet.radii_to_control_points` (converts SW 2-element `radii: [r0, r1]` or Creo draft object array into `control_points`, refusing >2-element float arrays).
- Archived seven Creo 10 final-reload L3 evidence records (from Pre-03 PR #7: five `hand_authored -> creo`, two `solidworks -> creo`); matrix now deduplicates 13 files into 11 link×fixture entries.

### Changed
- **`surface_cut` finalized**: single canonical Layer 1 field `side ∈ {"positive", "negative"}`; `flip_side`, `flip`, and ambiguous `side` aliases (`"flip"`, `"side1"`, `"side2"`) are forbidden in Layer 1.
- **`var_fillet` finalized (Option A)**: `edges` is required and non-empty; `radii` is forbidden in Layer 1 (resolving type conflict with SW Layer 0 `float[]`); `control_points` and `start_radius`+`end_radius` are strictly mutually exclusive (`oneOf`).
- `crosscad_ir/profiles.py`: `diff_profile_dicts` treats tightening against an unfrozen `status: "draft"` base profile as pre-freeze non-breaking (`A-minor`), keeping frozen profiles strictly guarded against B-major changes.
- `README.md`: restructured in the MechDog community style and updated to `v1.2.0` (frozen 38-node Profile 1.2, 38 L0 fixtures, 13 L3 evidence records).

### Fixed
- Reject topology selectors using `edge_index` on all nodes and checked anchors.
- Added `MANIFEST.in` to include profiles, schemas, and error codes in sdist/wheel builds (and removed unused `package-data` from `pyproject.toml`).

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
