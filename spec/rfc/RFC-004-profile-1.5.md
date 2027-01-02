# RFC-004：CrossCAD-IR Profile 1.5（`crosscad-ir/1.5`）野生工程特征与混合基座规范提案

| 项目 | 内容 |
| --- | --- |
| **RFC 编号** | `RFC-004` |
| **状态** | **Draft（草案，待 Phase 8 / 8.5 四核收官 + `BENCH-M6` 基线 + 四端 SDK 可行性会签）** |
| **变更分级** | **`change:A-minor`（拟议，严格向后兼容；零改动已冻结的 `profiles/profile-1.{0,1,2,3,4}.0.json` 与 58 件 L0 标准测试样件）** |
| **目标契约** | `schema_version: "crosscad-ir/1.5"` · `profiles/profile-1.5.0.json`（草案阶段暂不创建） |
| **关联议题** | [Issue #124](https://github.com/wudahua/CrossCAD-IR/issues/124)（Phase 8 & 8.5 动态总看板） |
| **起草日期** | 2027-01-02 |

> [!NOTE]
> 本文为 **`RFC-004` 前置架构草案**，在 `CATIA` 完成 Phase 8 & 8.5 收官及 `CrossCAD-IR-Bench` 完成 `BENCH-M6`（`@v1.4.5` + `FreeCAD v0.6.3`）复测前，**不触碰**任何已冻结 Profile、Schema 或标准测试样件。

---

## 1. 三大真实战场与压测实证输入

继 `v1.4.0`（`RFC-003`）冻结 40 节点、`v1.4.3` 转正 2.0 二维草图设计意图层以及 `v1.4.4/v1.4.5` 补齐野生防漏门禁后，以下四组真实工程实证精确锁定了下一批高频缺口：

| 实证来源 | 规模与通过基线 | 暴露的核心协议缺口（直接驱动本 RFC） |
| --- | --- | --- |
| **`CrossCAD-IR-Bench M5`**（开源千件无头压测） | 有效总榜 **`931/962 = 96.78%`**（`DeepCAD 500/500 = 100%`、`Fusion 193/195 = 98.97%`、`FreeCAD-library 238/267 = 89.14%`、`A_protocol_semantic = 0`） | 2 份沉淀候选（周期三次样条细节、非对称双侧切除 `two_sides_asymmetric_cut`）与第三方脚本化 `Part::FeaturePython` 混合毛坯需求 |
| **`gripper_assembly`**（三爪机械手野生总成） | `6` 零件 + `1` 总成（`v1.4.4` 审计） | 螺栓/螺母 **`extrude.draft_angle + draft_outward + flip_side_to_cut`** 外侧拔模切除、多环选区纯净 2D **`region_anchors[]`**、圆柱整圆环边裂边（`edgeAnchor`）、以及缺失 **`crosscad-package/1`** 官方 Schema（已在 `v1.4.6` 候选前置落地） |
| **`dtv_complete`**（全地形履带滑板车总成） | `34` 零件 + `89` 组件（`v1.4.5` 审计） | 双向薄壁 **`extrude.thin_thickness2`**、螺旋扭簧 **`sweep` 沿程常量扭转（`twist_angle`）**、履带 **`curve_pattern.tangent_to_curve`** 切向跟随及装配皮带传动副披露边界 |
| **`8Bar_Elevator`**（八杆升降机构） | `13` 零件 / `23` 组件 / `31` 配合（Phase 8 审计） | 19 张草图中存在 **`22` 处 `virtual_sharp` 虚拟交点锚点**（两条斜边延长线交点），当前受“宁丢不假”铁律约束只能记入 `dropped_unsupported_anchors` |

---

## 2. 分级纳入范围（`P0` / `P1` / `Non-Goals`）

### 2.1 `P0` 优先纳入项（高频刚需、跨四核语义清晰）

#### `P0-1`：`extrude` 野生高频子模式转正与符号标定
将 `v1.4.4/v1.4.5` 中暂处于 Fail-Closed / 告警态的四组 `extrude` 子模式完成四核实机标定后正式转正：
1. **拔模与外侧切除**：`draft_angle`（弧度 `(0, π/2)`）、显式必填 `draft_outward: bool`（消除内外锥面二义）、`flip_side_to_cut: bool`（保留轮廓外部材料切除，用于六角螺栓/螺母头削顶倒角）。
2. **非对称双侧拉伸**：显式 `end2`（枚举同 `end`）与 `depth2`（`> 0` 米），严格区分于对称 `mid_plane`。
3. **双向薄壁拉伸**：`thin: true` + `thin_thickness`（正向/外侧壁厚）+ `thin_thickness2`（反向/内侧壁厚，已在 `v1.4.5` 预留字段），明确 `thin_type ∈ {"one_direction", "mid_plane", "two_direction"}` 符号真值表。

#### `P0-2`：纯净 2D `extrude.region_anchors[]` 与整包 Schema 收紧
1. 永久封禁 Layer-0 拓扑泄漏字段（`region_index`、`region_indices`、`loop_index`、`loops`、`owner_feature`、`curve_id`、`skseg:*`）。
2. 正式标准化 **`sketch.frame` 局部 2D 坐标**下的纯净选区锚点：
   ```json
   {
     "interior_point": [0.012, 0.008],
     "excluded_points": [[0.012, 0.002]],
     "expected_area_m2": 0.00018
   }
   ```
   允许可选 `expected_area_m2` 供目标端选区歧义校验，消除 3D 质心偏移失配。
3. 将 `schema/crosscad-package.schema.json`（`crosscad-package/1`）与 `crosscad-ir package verify` 纳入四端导出器出厂门禁，要求 `gaps[]` 与 `compatibility.json` 强同步。

#### `P0-3`：二维草图设计意图 `virtual_sharp` 虚拟交点锚点
在不违背 Phase 8 **“宁丢不假”** 红线前提下，为 `sketch.constraints[]` / `sketch.dimensions[]` 的 `refs[]` 扩展可选复合锚点形态（与现有 `{eid, point}` 并存，向后兼容）：
```json
{
  "virtual_sharp": {
    "eid1": "e3",
    "eid2": "e7"
  }
}
```
- **几何一致性校验（L0）**：要求 `e3` 与 `e7` 均为非平行直线（`|sin θ| > 1e-4`），校验器离线解析两无限延长线唯一交点 `(x_vs, y_vs)` 并按既有 `1e-5 m` 容差核验约束/尺寸；
- **降级铁律**：若目标内核求解器不支持原生虚拟交点，允许单条记入回滚告警，**严禁**近似改挂到邻近线段端点。

### 2.2 `P1` 条件纳入项（取决于 Stage 1 四核 SDK 可行性会签）

#### `P1-1`：`sweep` 沿程常量扭转（`twist_angle`）
- 定义 `twist_ctrl: "constant_twist_along_path"` 与 `twist_angle`（弧度，右手螺旋法则绕路径前向切向量旋转，非零值在 `v1.4.5` 当前触发 `GAP_UNSUPPORTED_SUBMODE`）。
- 若某一端（如老版 FreeCAD 或 CATIA）原生扫掠角控制不完备，必须在 `profile-1.5.0.json` 标为 `Ext` 并在该端保留显式 `GAP_UNSUPPORTED_SUBMODE`。

#### `P1-2`：`curve_pattern.tangent_to_curve` 与 `edgeAnchor` 整圆环边语义
- `curve_pattern` 显式区分 `"alignment": "parallel" | "tangent_to_curve"`（配合可选 `offset_curve: bool` 语义标定）。
- `edgeAnchor` 新增可选 `"full_loop": true`（标记完整闭合圆周/周期边）与 `"adjacent_normals"`（两相邻面外法向），解决圆柱接缝跨核裂边导致 `1` 条语义边被拆成 `2` 条半圆边的问题（延续 `SW v0.36.4` 与 `FreeCAD v0.6.3` 的 `180°` G1 光滑缝净化经验）。

#### `P1-3`：半参数化混合基座（`base_brep`）
- 面向工业高频“外来无历史毛坯 STEP + 内部二次活特征加工”场景，允许在 `crosscad-package/1` 包内携带只读中立基座文件 `base/part.step` + SHA-256 摘要，并引入可选 `"base_brep"` 根节点，其后紧接普通 `extrude` / `hole` / `fillet` / `cosmetic_thread` 活参数特征。
- 严格标注 `transfer_tier: "hybrid_brep"`，与纯参数化 `L3` 统计严格隔离，绝不混入纯特征图通过率。

### 2.3 明确暂缓项（Non-Goals — 继续保留披露边界）

以下能力本期**明确不纳入 `Profile 1.5.0`**，导出端遇到时统一走 `gaps[]` 或 `extensions.<cad>` 显式披露：
1. **带传动 / 齿轮 / 凸轮机构动力学副**（`belt_chain`、`gear`、`cam`）：保留 `mate` 静态配合或 `gaps[]` 披露；动力学仿真由下游 `Solidworks_ClashMate_MechDog` 承担。
2. **跨特征代数方程式与多配置族表**（`Configurations` / `Family Tables`）：延续 `v8.0 §1.3` 第 3 层“零静默丢失、显式披露 + 扩展承载”口径。
3. **A 级曲面 G2 连续性多片光顺网络**（`S10–S12` 高阶曲面变体）：待 `P0` 野生实体与 `virtual_sharp` 全面收口后再单独立项评估。

---

## 3. 四核 SDK 映射可行性矩阵（待 Stage 1 会签填写）

| 候选项 | SolidWorks 2024 | Creo 10 | CATIA V5 (B30/B32) | FreeCAD 26.3 (OCCT) | Stage 1 结论 |
| --- | --- | --- | --- | --- | --- |
| **`P0-1`** `draft_angle + draft_outward + flip_side_to_cut` | 原生 `FeatureExtrusion3` | 待会签（拔模/外切） | 待会签（`Pad/Pocket` 组合） | `PartDesign::Pad/Pocket` + `TaperAngle` | 待会签 |
| **`P0-1`** `end2/depth2` + `thin_thickness2` | 原生双侧/双向薄壁 | 待会签（双侧深度/加厚） | 待会签（`SecondLimit`/`Thick`） | `Type=TwoLengths` + 薄壁评估 | 待会签 |
| **`P0-2`** 纯净 2D `region_anchors[]` | `Selected Contours` 2D 点 | 待会签（内环选区） | 待会签（多域 `Pad`） | Wire 内点投影匹配 | 待会签 |
| **`P0-3`** `virtual_sharp` 草图锚点 | 原生支持 | 待会签（`Intent Manager`） | 待会签（交点辅助点） | PlaneGCS 辅助交点约束 | 待会签 |
| **`P1-1`** `sweep.twist_angle` | `ISweepFeatureData.TwistAngle` | 待会签（`Trajpar`/可变扫描） | 待会签（`Rib` 参考面扭转） | `Part::Sweep` + `Frenet`/AuxSpine | 待会签 |
| **`P1-2`** `curve_pattern.tangent_to_curve` / `full_loop` | 原生支持 | 待会签 | 待会签 | `Draft::PathArray` + OCCT 整边 | 待会签 |
| **`P1-3`** `base_brep` 混合基座 | STEP 导入 + 后续特征 | STEP 导入 + 后续特征 | STEP 导入 + 后续特征 | `Part.Shape` 导入 + 后续特征 | 待会签 |

---

## 4. 三阶段准入与冻结门槛（沿用 `RFC-003` 纪律）

1. **Stage 1（前置输入与四核会签）**：
   - `CATIA` 完成 Phase 8 & 8.5 收官并升锁 `@v1.4.5`；
   - `CrossCAD-IR-Bench` 完成 **`BENCH-M6`**（`@v1.4.5` + `FreeCAD v0.6.3`）千件复测并回传 `rfc004_empirical_assessment_v145.md`；
   - 四端在 `RFC-004` 专属看板逐项签认第 3 节映射可行性矩阵，裁定 `P1` 各项去留。
2. **Stage 2（草案实现与 L0/L1 黑盒校验）**：
   - 以 `"status": "draft"` 合入 `profiles/profile-1.5.0.json` 与 `crosscad-ir/1.5` 校验规则；
   - 补齐 5–8 套 MIT Clean-Room `conformance/` 新增标准测试样件与故障注入单测（零破坏既有 58 件冻结样件）。
3. **Stage 3（四核 L3/L4 实机闭环后冻结）**：
   - 每项 `P0` 特征在适用端取得 `final_reload` L3 `PASS_CORE_STRICT` 证据与至少 1 份 L4 原位改参回执（`saved_reloaded=true`）；
   - 全项通过后将 `profile-1.5.0.json` 切换为 `"status": "frozen"` 并发布 `v1.5.0`。
