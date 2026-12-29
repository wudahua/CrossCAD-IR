# CrossCAD-IR Phase 3 工程试点与 L4 编辑试验基准（`trials/`）

本目录存放 **Phase 3**（Issue #53）独立试行的工程试点基准包与 `crosscad-edit-trial/0` 回执示例。

## 隔离红线

- 本目录**完全独立于**已冻结的 `conformance/`（48 件 L0/L1/L2 夹具）、`handoff/`（18 套跨端交接包）与 `evidence/`（`crosscad-evidence/1`）。
- 试行 L4 回执校验与汇总看板生成：
  ```bash
  crosscad-ir edit-trial verify trials/pilot_00_ab_hole_plate/examples/
  crosscad-ir edit-trial verify trials/pilot_00_ab_hole_plate/receipts/catia/
  crosscad-ir edit-trial verify trials/pilot_00_ab_hole_plate/receipts/creo/
  crosscad-ir edit-trial verify trials/pilot_00_ab_hole_plate/receipts/solidworks/
  crosscad-ir edit-trial verify trials/pilot_01_mounting_plate/receipts/catia/
  crosscad-ir edit-trial verify trials/pilot_01_mounting_plate/receipts/creo/
  crosscad-ir edit-trial verify trials/pilot_01_mounting_plate/receipts/solidworks/
  crosscad-ir edit-trial verify trials/pilot_02_bent_pipe/receipts/catia/
  crosscad-ir edit-trial verify trials/pilot_02_bent_pipe/receipts/creo/
  crosscad-ir edit-trial verify trials/pilot_02_bent_pipe/receipts/solidworks/
  crosscad-ir edit-trial verify trials/pilot_03_adjustable_asm/receipts/catia/
  crosscad-ir edit-trial verify trials/pilot_03_adjustable_asm/receipts/creo/
  crosscad-ir edit-trial verify trials/pilot_03_adjustable_asm/receipts/solidworks/
  crosscad-ir edit-trial verify trials/mvp_10_tasks/receipts/catia/
  crosscad-ir edit-trial verify trials/mvp_10_tasks/receipts/creo/
  crosscad-ir edit-trial verify trials/mvp_10_tasks/receipts/solidworks/
  crosscad-ir edit-trial summary trials/ --out-md trials/SUMMARY.md
  ```
- 实时汇总、特征替代边界台账与三分类待证看板见 [`SUMMARY.md`](SUMMARY.md)。
- 规范见 [`spec/EDIT_TRIAL_L4.md`](../spec/EDIT_TRIAL_L4.md)。

## 当前试点清单

| 编号 | 目录 | 目标 | 实机回执 |
| --- | --- | --- | --- |
| **0 号（探路）** | [`pilot_00_ab_hole_plate/`](pilot_00_ab_hole_plate/) | A/B 单变量孔板对照（贯穿 vs `10 mm` 定深）+ 4 项防错拒写反例 | [`receipts/catia/`](pilot_00_ab_hole_plate/receipts/catia/)（8/8，CATIA B30 SP0 / `MCP_CATIA_MechDog 1.13.0`）；[`receipts/creo/`](pilot_00_ab_hole_plate/receipts/creo/)（8/8，Creo 10.0.0.0 / `MCP_CREO_MechDog 0.130.1`）；[`receipts/solidworks/`](pilot_00_ab_hole_plate/receipts/solidworks/)（8/8，SolidWorks 32.4.0 / `MCP_Solidworks_Mechdog 0.34.0`） |
| **1 号** | [`pilot_01_mounting_plate/`](pilot_01_mounting_plate/) | 组合安装板（`linear_pattern` + `mirror` + 沉孔分阶 + 圆角/倒角） | [`receipts/catia/`](pilot_01_mounting_plate/receipts/catia/)（10/10，CATIA B30 SP0 / `MCP_CATIA_MechDog 1.13.1`）；[`receipts/creo/`](pilot_01_mounting_plate/receipts/creo/)（10/10，Creo 10.0.0.0 / `MCP_CREO_MechDog 0.130.1`）；[`receipts/solidworks/`](pilot_01_mounting_plate/receipts/solidworks/)（10/10，SolidWorks 32.4.0 / `MCP_Solidworks_Mechdog 0.34.0`） |
| **2 号** | [`pilot_02_bent_pipe/`](pilot_02_bent_pipe/) | 弯管曲面工序（`surface_sweep` → `trim_surface` → `thicken`） | [`receipts/catia/`](pilot_02_bent_pipe/receipts/catia/)（2/2，CATIA B30 SP0 / `MCP_CATIA_MechDog 1.13.1`）；[`receipts/creo/`](pilot_02_bent_pipe/receipts/creo/)（2/2，Creo 10.0.0.0 / `MCP_CREO_MechDog 0.130.2`）；[`receipts/solidworks/`](pilot_02_bent_pipe/receipts/solidworks/)（2/2，SolidWorks 32.4.0 / `MCP_Solidworks_Mechdog 0.34.0`） |
| **3 号** | [`pilot_03_adjustable_asm/`](pilot_03_adjustable_asm/) | 可调距离装配与自由度验证（`crosscad-package/1`） | [`receipts/catia/`](pilot_03_adjustable_asm/receipts/catia/)（3/3，CATIA B30 SP0 / `MCP_CATIA_MechDog 1.13.1`）；[`receipts/creo/`](pilot_03_adjustable_asm/receipts/creo/)（3/3，Creo 10.0.0.0 / `MCP_CREO_MechDog 0.130.1`）；[`receipts/solidworks/`](pilot_03_adjustable_asm/receipts/solidworks/)（3/3，SolidWorks 32.4.0 / `MCP_Solidworks_Mechdog 0.34.0`） |

## 10 项真实改型任务 MVP（`P3-D` 冻结分母）

- [`mvp_10_tasks/`](mvp_10_tasks/)：`10` 项独立机械改型任务 / `25` 个「任务 × 目标端」适用对（`catia=8`、`creo=8`、`solidworks=9`，含 5 项跨 CAD 原生交接包 + 5 项 `crosscad-ir/1.3` 典型任务，与 Pilot #0–#3 零重叠）。
  - CATIA 实机回执：[`mvp_10_tasks/receipts/catia/`](mvp_10_tasks/receipts/catia/)（15/15 回执，CATIA B30 SP0 / `MCP_CATIA_MechDog 1.15.0` / `crosscad-ir 1.3.0`：7/8 项两步全绿 `task_satisfied`，`mvp_08` 显式上报 `GAP_NO_SHEET_METAL_GEOMETRY`）。
  - Creo 实机回执：[`mvp_10_tasks/receipts/creo/`](mvp_10_tasks/receipts/creo/)（16/16 回执，Creo 10.0.0.0 / `MCP_CREO_MechDog 0.131.1`，其中 `mvp_08` 与 `mvp_09` 用 `0.134.0` 复测 / `crosscad-ir 1.3.0`）。**8/8（100%）** 项两步均为 `task_satisfied`。折边偏移随板厚变化，开放矩形片体通过 `RELATION_LINKED_PLANAR_OFFSET` 跟随源草图。
  - SolidWorks 实机回执：[`mvp_10_tasks/receipts/solidworks/`](mvp_10_tasks/receipts/solidworks/)（18/18 回执，SolidWorks 32.4.0 / `MCP_Solidworks_Mechdog 0.34.0` / `crosscad-ir 1.3.0`：**9/9（100%）** 项两步全绿 `task_satisfied`，含 `mvp_08` 原生钣金折边件与 `mvp_09` 开放曲面偏置真随动）。
