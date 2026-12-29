# CrossCAD-IR Phase 3 工程试点与 L4 编辑试验基准（`trials/`）

本目录存放 **Phase 3**（Issue #53）独立试行的工程试点基准包与 `crosscad-edit-trial/0` 回执示例。

## 隔离红线

- 本目录**完全独立于**已冻结的 `conformance/`（48 件 L0/L1/L2 夹具）、`handoff/`（18 套跨端交接包）与 `evidence/`（`crosscad-evidence/1`）。
- 试行 L4 回执校验使用：
  ```bash
  crosscad-ir edit-trial verify trials/pilot_00_ab_hole_plate/examples/
  crosscad-ir edit-trial verify trials/pilot_00_ab_hole_plate/receipts/catia/
  crosscad-ir edit-trial verify trials/pilot_00_ab_hole_plate/receipts/creo/
  crosscad-ir edit-trial verify trials/pilot_01_mounting_plate/receipts/catia/
  crosscad-ir edit-trial verify trials/pilot_02_bent_pipe/receipts/catia/
  crosscad-ir edit-trial verify trials/pilot_03_adjustable_asm/receipts/catia/
  ```
- 规范见 [`spec/EDIT_TRIAL_L4.md`](../spec/EDIT_TRIAL_L4.md)。

## 当前试点清单

| 编号 | 目录 | 目标 | 实机回执 |
| --- | --- | --- | --- |
| **0 号（探路）** | [`pilot_00_ab_hole_plate/`](pilot_00_ab_hole_plate/) | A/B 单变量孔板对照（贯穿 vs `10 mm` 定深）+ 4 项防错拒写反例 | [`receipts/catia/`](pilot_00_ab_hole_plate/receipts/catia/)（8/8，CATIA B30 SP0 / `MCP_CATIA_MechDog 1.13.0`）；[`receipts/creo/`](pilot_00_ab_hole_plate/receipts/creo/)（8/8，Creo 10.0.0.0 / `MCP_CREO_MechDog 0.130.1`） |
| **1 号** | [`pilot_01_mounting_plate/`](pilot_01_mounting_plate/) | 组合安装板（`linear_pattern` + `mirror` + 沉孔分阶 + 圆角/倒角） | [`receipts/catia/`](pilot_01_mounting_plate/receipts/catia/)（10/10，CATIA B30 SP0 / `MCP_CATIA_MechDog 1.13.1`） |
| **2 号** | [`pilot_02_bent_pipe/`](pilot_02_bent_pipe/) | 弯管曲面工序（`surface_sweep` → `trim_surface` → `thicken`） | [`receipts/catia/`](pilot_02_bent_pipe/receipts/catia/)（2/2，CATIA B30 SP0 / `MCP_CATIA_MechDog 1.13.1`） |
| **3 号** | [`pilot_03_adjustable_asm/`](pilot_03_adjustable_asm/) | 可调距离装配与自由度验证（`crosscad-package/1`） | [`receipts/catia/`](pilot_03_adjustable_asm/receipts/catia/)（3/3，CATIA B30 SP0 / `MCP_CATIA_MechDog 1.13.1`） |
