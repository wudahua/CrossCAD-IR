# Phase 8 Sketch Design-Intent L4 Trial Suite (`8Bar_Elevator`)

本套件固化 **Phase 8 Step 8.4** 跨端草图几何约束与驱动尺寸改参试验（基于纯 Layer 1 `crosscad-ir/1.4` 包 `handoff/solidworks/sw_8bar_elevator_assembly_v14/`）。

## 试验用例（`spec.json`）

| `case_id` | 目标零件 | 修改参数（SI 米） | 必验不变量 |
| --- | --- | --- | --- |
| `phase8_8bar_base:width_d1` | `parts/8bar_elevator_base.ir.json` | 槽宽驱动尺寸 `0.013 → 0.015 m`（`+2 mm`） | 体积/面积单调变化、外轮廓有向面积手性符号不变（`-1 → -1`）、草图状态/剩余 DOF 不退化为过约束或无解、约束/尺寸保留计数无静默丢失、`design_intent_metrics` |
| `phase8_8bar_joint_arm_big:radius_r1` | `parts/8bar_elevator_joint_arm_big.ir.json` | 端弧半径驱动尺寸 `0.004 → 0.0045 m`（`+0.5 mm`） | 体积/面积单调变化、外轮廓有向面积手性符号不变（`+1 → +1`）、草图状态/剩余 DOF 不退化、约束/尺寸保留计数无静默丢失、`design_intent_metrics` |

## 跨端复测要求（Wave 2：Creo / CATIA / FreeCAD）

1. 所有回执须为 `crosscad-edit-trial/1`，执行完整保存 → 关闭 → 重开（`saved_reloaded=true`），所有不变量标记 `measured_on_state="post_reload"`；
2. 必附 **`contour_chirality_sign`**（外轮廓有向面积符号，改参前后一致，禁止翻转）与 **`sketch_status_preserved`**（或等效 DOF 数值核验）不变量；
3. 必附完整 `design_intent_metrics`（严禁伪造 `fix`；外部/不支持锚点诚实计数至 `dropped_external_relations`）。
