# RFC-004：CrossCAD-IR Profile 1.5（`crosscad-ir/1.5`）野生工程特征与混合基座规范

| 项目 | 内容 |
| --- | --- |
| **RFC 编号** | `RFC-004` |
| **状态** | **Accepted — Frozen (`v1.5.0`)（四核 Stage 3 实机闭环 `24/24` L3 + `8/8` L4 全绿，已正式冻结）** |
| **变更分级** | **`change:A-minor`（严格向后兼容；零改动已冻结的 `profiles/profile-1.{0,1,2,3,4}.0.json` 与既有 58 件 L0 标准测试样件）** |
| **目标契约** | `schema_version: "crosscad-ir/1.5"` · `profiles/profile-1.5.0.json`（`"status": "frozen"`，`node_count: 41`） |
| **关联议题** | [Issue #138](https://github.com/wudahua/CrossCAD-IR/issues/138)（Phase 9 / `RFC-004` 总看板，承接已结项 [Issue #124](https://github.com/wudahua/CrossCAD-IR/issues/124)） |
| **定稿日期** | 2027-01-02 |

> [!NOTE]
> 本文已完成 **Stage 1 四核 SDK 可行性齐签**（`SW v0.36.6`、`Creo v0.157.0`、`CATIA v1.23.2`、`FreeCAD v0.6.7/v0.6.8`）及 **`CrossCAD-IR-Bench BENCH-M6.1`**（`@v1.4.6` + `FreeCAD v0.6.6`）千件实证复测，六仓 **`100% (6/6)` 对齐 `@v1.4.6`**。

---

## 1. 实证输入总汇

| 实证来源 | 规模与通过基线 | 锁定的核心缺口（直接驱动本 RFC） |
| --- | --- | --- |
| **`CrossCAD-IR-Bench M6.1`**（`@v1.4.6` + `FreeCAD v0.6.6`） | 有效总榜 **`931/962 = 96.78%`**（`S1 960/962 = 99.79%`、`DeepCAD 500/500`、`Fusion 193/195`、`FreeCAD-library 238/267 = 89.14%`、`A=0`、`SKETCH_INTENT_UNEXPORTED=0`、`EXPORT_UNDECLARED_VENDOR_FIELD=0`） | **`445` 条 `dropped_unsupported_anchors`**（直指 `P0-3 virtual_sharp`）；**`fc_094_sk08` 与 `fc_225_screw_tornillo_screw`** 两例边锚点 `best_dist=inf`（直指 `P0-4 edgeAnchor.full_loop`）；`2` 件 `Part::FeaturePython`（对应 `P1-3 base_brep`） |
| **`gripper_assembly`**（三爪机械手野生总成） | `6` 零件 + `1` 总成（`FreeCAD v0.6.4` 已预验亚 ppm） | `extrude.draft_angle + draft_outward + flip_side_to_cut` 外侧拔模切除、纯净 2D `region_anchors[]`、圆柱整圆环边裂边、`crosscad-package/1` Schema |
| **`dtv_complete`**（全地形履带滑板车总成） | `34` 零件 + `89` 组件（`SW v0.36.5` 闭环） | `extrude.thin_thickness2`、`sweep.twist_angle`、`curve_pattern.tangent_to_curve`、微倾平面（`0.3°`）禁折 `datum`、`dof-audit` `omitted_mates_hint`（`4` 条 `belt_chain` + `4` 条 `lock_to_sketch`） |
| **`8Bar_Elevator`**（八杆升降机构） | `13` 零件 / `23` 实例 / `31` 配合（四核全绿 `PASS_CORE_STRICT`） | `19` 张草图中存在 **`22` 处 `virtual_sharp` 虚拟交点锚点** |

---

## 2. Stage 1 四核齐签最终裁定矩阵

| 项 | SolidWorks (`v0.36.6`) | Creo (`v0.157.0`) | CATIA (`v1.23.2`) | FreeCAD (`v0.6.7/v0.6.8`) | 最终裁定 |
| --- | --- | --- | --- | --- | --- |
| **`P0-1a`** `draft_angle + draft_outward + flip_side_to_cut` | 支持（`FeatureExtrusion3`/`Cut4`） | 支持（`ProExtrude.h`） | 组合降级（`Pad+Draft`/外环/GSD 布尔） | 支持/降级（`TaperAngle`/差集） | **`P0` 核心**：锁四象限符号真值表 |
| **`P0-1b`** `end2/depth2` + `thin_thickness2 + thin_type` | 支持（双侧/薄壁） | 支持/降级（不等厚双反向） | 支持（`SecondLimit`/`IsThin`） | 支持/降级（`SideType`/双轮廓） | **`P0` 核心**：不等厚允许声明式降级 |
| **`P0-2`** 纯净 2D `region_anchors[]` + 整包门禁 | 支持（`package verify` 绿） | 支持（`5/5` 整包 0 错） | 支持（`13/13` 整包 0 错） | 支持（`package_gate.py`） | **`P0` 核心（4/4 全票）** |
| **`P0-3`** `virtual_sharp` 虚拟交点锚点 | 支持（交点关系） | 支持（构造点+双 `PNT_ON_ENT`） | 支持（构造点+双 `On`） | 支持（`PointOnObject`, `solve=0`） | **`P0` 核心（4/4 全票）** |
| **`P0-4`**（原 `P1-2a`）`edgeAnchor.full_loop + adjacent_normals` | 支持 | 支持 | 支持 | 支持（OCCT `isClosed`） | **`P0` 核心（4/4 全票升格！）** |
| **`P1-1`** `sweep.twist_angle` | 支持（`TwistAngle`） | `GAP`（ProTK 不支持） | 组合降级（建议 `Ext`） | 组合降级（`-1.19%`，建议 `Ext`） | **可选 `Ext`（4/4 一致）** |
| **`P1-2b`** `curve_pattern.alignment + offset_curve` | 支持 | 2D 降级 / 3D `GAP` | 组合降级（建议 `Ext`） | 组合降级（建议 `Ext`） | **可选 `Ext`（4/4 一致）** |
| **`P1-3`** `base_brep` 混合基座 | 支持（`LoadFile4`） | 支持（`ProImportfeatCreate`） | 支持（`Documents.Open`） | 支持（`Body.BaseFeature`） | **独立 `hybrid_brep` 赛道（4/4 全票）** |

---

## 3. 核心规范与符号真值表

### 3.1 `P0-1a`：拔模（`draft_angle + draft_outward`）与外侧切除（`flip_side_to_cut`）四象限真值表

- `draft_angle`：严格位于 `[0, π/2)` 弧度；当 `draft_angle > 0` 时，Profile 1.5 **强制要求显式布尔 `draft_outward`**（缺省报 `CROSSCAD_PROFILE_INVALID`）。
- 几何方向定义始终相对于**实际拉伸推进方向 `v_ext = (reversed ? -n_sk : +n_sk)`**：
  - **`boss` + `draft_outward=false`**：沿 `v_ext` 推进时截面**向内收窄**（顶部截面积 `<` 底部草图面积）；
  - **`boss` + `draft_outward=true`**：沿 `v_ext` 推进时截面**向外扩张**（顶部截面积 `>` 底部草图面积）；
  - **`cut` + `draft_outward=false`**：沿 `v_ext` 挖切时孔/槽截面**向内收窄**（越深越窄）；
  - **`cut` + `draft_outward=true`**：沿 `v_ext` 挖切时孔/槽截面**向外扩张**（越深越宽）。
- **FreeCAD 版本符号适配**：`FreeCAD 26.3.0`（`UseLegacyTaperDirection=False`）下 `Pad`/`Pocket` 均满足 `+TaperAngle = 外扩 (draft_outward=true)`；`FreeCAD 1.1.4` 须按 `UseLegacyTaperDirection` 开关反转 `TaperAngle` 符号。
- **`flip_side_to_cut=true`**：**仅允许 `operation="cut"`**（`boss` 报 `CROSSCAD_PROFILE_INVALID`），语义为沿 `v_ext` 切除草图闭合轮廓**外部**的全部材料（保留内部实体，例如螺栓/螺母六角头外缘削顶倒角）。目标端若无原生外切 API（如 FreeCAD / CATIA），走外包框反环差集或 GSD 拔模锥面布尔减，并保证几何与真值表一致。

### 3.2 `P0-1b`：非对称双侧（`end2` / `depth2`）与双向薄壁（`thin_type` / `thin_thickness2`）

1. **非对称双侧**：显式 `end2 ∈ {blind, through_all, up_to_surface, offset_from_surface, up_to_body, up_to_next}`；禁止与 `end ∈ {mid_plane, through_all_both}` 或 `both_sides=true` 混用；`end2="blind"` 必须提供正有限 `depth2 > 0`（米）。
2. **薄壁真值表**：`thin=true` 在 Profile 1.5 强制要求 `thin_type` 显式枚举及正有限 `thin_thickness > 0`：
   - `one_direction`：向闭合轮廓外法向（或开放曲线左侧 `n_sk × t_curve`）加厚 `thin_thickness`；
   - `opposite_direction`：向闭合轮廓内法向（或开放曲线右侧 `-n_sk × t_curve`）加厚 `thin_thickness`；
   - `mid_plane`：两侧各加厚 `thin_thickness / 2`（总壁厚 `thin_thickness`）；
   - `two_direction`：要求正有限 `thin_thickness2 > 0`，`+` 侧加厚 `thin_thickness`、`-` 侧加厚 `thin_thickness2`（Creo 等无独立第二壁厚元素的内核在不等厚时允许声明式组合降级为两条反向单侧薄壁拉伸或双偏置闭合草图拉伸）。
3. **SW 开轮廓薄壁工程纪律**：保持 `AddToDB=true` + 禁用自动推断 + `sgMERGEPOINTS` 焊接端点，防止法向翻转。

### 3.3 `P0-2`：纯净 2D `extrude.region_anchors[]` 与 `crosscad-package/1` 元数据指引

- Profile 1.5 下，非 `anchor_unresolved` 的 `region_anchors[]` 条目**必须**包含局部 `sketch.frame` 2D 坐标内点（`interior_point` 或 `point_2d`），可选 `excluded_points: [[u, v], ...]` 与 `expected_area_m2 > 0`。
- 永久封禁 Layer-0 拓扑泄漏字段：`region_index`、`region_indices`、`loop_index`、`loops`、`owner_feature`、`curve_id`、`skseg:*` 等。
- **`crosscad-package/1` `manifest.json` 严守 `additionalProperties: false`**：推荐将厂商/导出器元数据（`generator`、`build_order`、`part_key`、`asm_key`、`source_name`）统一落入 **`compatibility.json`**，并同步维护 `gaps[]`。

### 3.4 `P0-3`：二维草图设计意图 `virtual_sharp` 虚拟交点锚点

- `sketch.constraints[]` / `sketch.dimensions[]` 的 `refs[]` 扩展 `{"virtual_sharp": {"eid1": "e1", "eid2": "e2"}}`（与 `{eid, point}` 互斥 `oneOf`）。
- **L0 离线校验**：`eid1 != eid2`、均须为当前草图已声明的有效非退化 `line`、`|sin θ| = |u1 × u2| > 1e-4`；校验器解析两条无限延长线唯一交点并复用 `1e-5 m` 漂移检测（`SKETCH_INTENT_DRIFT`）。
- **`auxiliary_added` 计账与回滚铁律**：每处 `virtual_sharp` 落地所新建的 `1` 个构造点 + `2` 条辅助 `On`/`PointOnObject`/`PNT_ON_ENT` 约束必须计入 `intent_summary.auxiliary_added`，**不得混淆**原始约束保留率；触发 `1e-6 m` 位移回滚红线时必须**连带删除**游离构造点与辅助约束，**严禁**近似改挂邻近端点。

### 3.5 `P0-4`：`edgeAnchor.full_loop` 与 `adjacent_normals`

- `edgeAnchor` 新增可选 `"full_loop": bool`（标记闭合整圆/周期环边）与 `"adjacent_normals"`（`1–2` 条相邻面外法向单位向量，容差 `1e-6`；向后兼容存量 `1.1`/`1.2` Creo 包中的单平面法向记录），从协议层根治 180° 圆柱接缝跨核裂边与同点异面歧义。

### 3.6 可选 `Ext`：`P1-1`（`sweep.twist_angle`）与 `P1-2b`（`curve_pattern.alignment`）

- **`P1-1`**：Profile 1.5 允许配对的 `twist_ctrl: "constant_twist_along_path"` + 有限非零 `twist_angle`（弧度，右手螺旋法则绕路径前向切向量旋转）。无原生 SDK 支持的端（如 Creo / 未标定 CATIA / 精度超差 FreeCAD）必须继续诚实返回 `GAP_UNSUPPORTED_SUBMODE`。
- **`P1-2b`**：`curve_pattern` 新增可选 `"alignment": "parallel" | "tangent_to_curve"` 与 `"offset_curve": bool`（禁止与旧冲突旗标混用）。无原生支持端继续返回 `GAP_UNSUPPORTED_SUBMODE`。

### 3.7 独立赛道：`P1-3` 半参数化混合基座（`base_brep`）

- `base_brep` 必须且仅能位于 `nodes[0]`，根对象必须声明 `transfer_tier: "hybrid_brep"`，携带 `step_file`（安全包内相对 `.step`/`.stp` 路径）、`step_sha256`（64 位 hex）、`step_units`（`meters` | `millimeters`）及可选 `body_count >= 1`、`frame_anchor`。
- `crosscad-ir package verify` 强制校验文件存在性、防路径逃逸、SHA-256 摘要以及 `manifest.transfer_tier` 一致性，确保与纯参数化 `L3` 统计严格隔离。

### 3.8 微倾平面防误折与 `dof-audit` `omitted_mates_hint`

- **微倾平面护栏（SW 建议）**：Profile 1.5 下，若 `sketch` 同时声明 `ref.datum ∈ {"front","top","right"}` 与 `frame`，则 `|cross(sketch_normal, datum_normal)|` 必须 `<= 1e-4`；超出阈值禁止折叠为 `datum`，必须改用 `ref.face` 或 `ref.plane`。
- **`dof-audit` `omitted_mates_hint`**：离线 6-DOF 审计器自动扫描 `manifest.omitted_mates` 与 `manifest.gaps` / `compatibility.json` `gaps[]` 中记录的 `belt_chain`、`lock_to_sketch`、`gear`、`cam`、`rack_pinion` 等非静态约束，在 `system_dof > 0` 时输出透明提示，防止误报为装配漏配。

---

## 4. `RFC-005` 储备与 Non-Goals

- **`RFC-005` 重点储备（三核一致头号痛点）**：**跨特征外部投影引用（`ExternalGeometry` / `PRO_E_SEC_USE_SKETCH` / `Use Edge`）**。
- **Non-Goals**：`belt_chain` / `gear` / `cam` 动力学传动副（交下游 `Solidworks_ClashMate_MechDog`）、跨特征代数方程式/配置族表、A 级曲面 G2 多片光顺网络（`S10–S12` 变体）。

---

## 5. Stage 2 → Stage 3 → Stage 4 冻结闭环记录

1. **Stage 2 / 2.1（PR #139 / #142 + PR #143）**：落地 `profiles/profile-1.5.0.json`（`41` 节点）、`crosscad-ir/1.5` Schema 与校验/规范化/整包/`dof-audit`（含微倾平面 `>1e-4` 护栏、`omitted_mates_hint`、R3 圆柱表面点轴还原及可选 `faceAnchor.axis_point`）、`12` 件 MIT Clean-Room 新增 L0 标准测试样件（`58 → 70`），以及 `hybrid_brep` 独立矩阵隔离机制。
2. **Stage 3（4/4 四核实机闭环，`70/70` L0–L2、`24/24` L3 `PASS_CORE_STRICT`、`8/8` L4 `task_satisfied`）**：

| 引擎 | PR / 提交 | 实机环境 | `P0-1a` (`vol_rel`, `767786c2`) | `P1-3` (`hybrid_brep`, `vol_rel`) | L3 / L4 / 独立包 |
| --- | --- | --- | ---: | ---: | --- |
| **CATIA** | [#140](https://github.com/wudahua/CrossCAD-IR/pull/140) (`4796525`) | B32 SP6 (`1.23.2`) | `1.03e-8` | `7.11e-10` | `6/6` L3 · `2/2` L4 |
| **Creo** | [#144](https://github.com/wudahua/CrossCAD-IR/pull/144) (`88449b1`) | Creo 10.0 (`0.157.0+stage3`) | `3.35e-6` | `3.55e-9` | `6/6` L3 · `2/2` L4 |
| **SolidWorks** | [#145](https://github.com/wudahua/CrossCAD-IR/pull/145) (`1003edc`) | SW2024 SP4 (`0.36.7+stage3`) | `2.14e-7` | `0.0` | `6/6` L3 · `2/2` L4 · `sw_v15_hybrid_base_brep/` |
| **FreeCAD** | [#141](https://github.com/wudahua/CrossCAD-IR/pull/141) (`a8877f6`) | FreeCAD 26.3.0 (`v0.6.8+`) | `1.17e-10` | `2.20e-16` | `6/6` L3 · `2/2` L4 · `freecad_v15_hybrid_base_brep/` |

   - **实机校准沉淀**：SolidWorks 实测确认 `FeatureCut4` / `FeatureCutThin2` 在 `flip_side_to_cut=true` 时 `DraftOutward` 相对切除空腔侧定义，已在导出/重建双向按 `flipSideToCut ? !draftOutward : draftOutward` 对齐 §3.1 真值表。
   - **裁判仓复测基线**：`CrossCAD-IR-Bench` **`BENCH-M6.2`**（`@v1.4.6` + `FreeCAD v0.6.8`，`9ce8547`）有效总榜 **`S4 940/962 = 97.71%`**（`DeepCAD 500/500`、`Fusion 193/195`、`FreeCAD-library 247/267 = 92.51%`、`A=0`、`SKETCH_INTENT_UNEXPORTED=0`），并完成 8/8 ISO 4762 螺钉 OCCT `7.8.1` 原位重算审计（`core_strict 1e-4` 未放宽）。
3. **Stage 4（`v1.5.0` 正式冻结发版）**：切换 `profiles/profile-1.5.0.json` 为 `"status": "frozen"`，统升版本号与 Schema `$id` 至 `1.5.0`；全仓基线 `210/0` L3 证据（主表 `records=198, links=17`、独立隔离 `hybrid_records=4`）、`245/0` L4 回执（看板 `243`）、`34/34` 整包体检、`159/159` 单元测试、`diff-profile any_breaking=false`。
