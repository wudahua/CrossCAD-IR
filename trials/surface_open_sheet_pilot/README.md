# 开放片体最小试点套件（`surface_open_sheet_pilot`）

本套件承接 **Phase 6.5 第 2 档轻量试点**，直接复用本仓既有 `evidence/` 与 `trials/` 目录（不另起平行 `surface_trials/`），用于以最低工程成本打破 `surface_offset` / `surface_extrude` / `knit_surface` 跨端顶层 L3 为 `0/12` 的空白，并落实 [PR #110](https://github.com/wudahua/CrossCAD-IR/pull/110) 上线的 `output_kind="open_sheet"` 严格校验口径。

> **注意**：本目录在实机回执合入前**不含**任何 `*.trial.json` 文件，因此不影响现有 `trials/SUMMARY.md`（`209/209` 零漂移）。

## 1. 标准样件清单（见 `spec.json`）

| 编号 | 文件 | 语义与验收重点 | 反例 / 关键断言 |
| --- | --- | --- | --- |
| `S01` | `cases/s01_planar_sheet.ir.json` | XY 40×20 mm 有界平面片（`0.0008 m²`） | 禁以无界基准面冒充；L4 改宽 `40→60 mm` 面积 `0.0012 m²` |
| `S02a` | `cases/s02a_offset_pos5.ir.json` | `surface_offset` `+5 mm`（`reversed=false`, `closed=false`） | `signed_shift_m = +0.005`；L4 改距 `5→12 mm`、改源宽 `40→60 mm` |
| `S02b` | `cases/s02b_offset_neg5.ir.json` | `surface_offset` `-5 mm`（`reversed=true`, `closed=false`） | `signed_shift_m = -0.005`；严防 CATIA 旧键 `reverse` 方向反转 |
| `S03` | `cases/s03_open_extrude_sheet.ir.json` | 40 mm 开放线段 `surface_extrude` 深 `20 mm` | 零实体（`solid_count=0`）；L4 改深 `20→30 mm` 面积 `0.0012 m²` |
| `S06a` | `cases/s06a_knit_two_sheets_zero_gap.ir.json` | 两片共面 20×20 mm 零间隙缝合（`knit_tolerance=1e-5 m`） | `boundary_loops=1`、`connected_components=1` |
| `S06b` | `cases/s06b_knit_gap_0p02_fail_closed.ir.json` | **反例**：`0.02 mm` 间隙超 `0.01 mm` 容差 | **严禁自动放大容差强合**；预期保持 2 环 2 分量或显式报错/GAP |

另含 **`S12` 误差归因协议**（详见 `spec.json`）：对 `handoff/catia/catia_assoc_curved_visor_v14/model.ir.json` 采集 4 站中间快照（扫掠后 / 裁剪后 / 加厚后 / 开窗镜像后）并对比无窗、圆窗、6 点周期样条窗 3 个变体，定位 `+12.26 / +12.27 / +17.19 mm³` 最早分叉步骤。

## 2. 提交回执与本地门禁

- **L3 实机证据**：输出至 `evidence/<cad>/YYYYMMDD-<slug>-hand_authored-<cad>.json`（或跨端源端名），**必须**显式填写：
  - `"output_kind": "open_sheet"`
  - `"verify_mode": "final_reload"`
  - `metrics` 必测：`surface_area_rel`、`bbox_abs_m`、`cg_dist_m`（面域质心 `area_centroid_m`），`volume_rel`/`principal_inertia_rel`/`principal_axis_deg` 置 `null`
  - `open_sheet_metrics`：`solid_count=0`、`boundary_loops`、`connected_components`、`max_normal_deg`、`normal_reversed`（`S02a/S02b` 加填 `signed_shift_abs_m`）
- **L4 原位改参回执**：输出至 `trials/surface_open_sheet_pilot/receipts/<cad>/*.trial.json`（`crosscad-edit-trial/1`），并在同 PR 内运行 `edit-trial summary trials/ --out-md trials/SUMMARY.md`。
- **提交前校验**：
  ```bash
  crosscad-ir baseline compare trials/surface_open_sheet_pilot/cases/s01_planar_sheet.baseline.json actual.json --output-kind open_sheet
  crosscad-ir evidence verify evidence/<cad>/ --strict-completeness
  ```
