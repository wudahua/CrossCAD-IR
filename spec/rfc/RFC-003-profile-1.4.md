# RFC-003：CrossCAD-IR Profile 1.4（`crosscad-ir/1.4`）规范提案

| 项目 | 内容 |
| --- | --- |
| **RFC 编号** | `RFC-003` |
| **状态** | **Frozen / Released in v1.4.0**（3/3 三方终审签字：SolidWorks ✅ [#8202248537](https://github.com/wudahua/CrossCAD-IR/issues/73#issuecomment-8202248537) ｜ CATIA ✅ [#8202318470](https://github.com/wudahua/CrossCAD-IR/issues/73#issuecomment-8202318470) / [#8203434648](https://github.com/wudahua/CrossCAD-IR/issues/73#issuecomment-8203434648) ｜ Creo ✅ [#8205432028](https://github.com/wudahua/CrossCAD-IR/issues/73#issuecomment-8205432028) ＋ Stage 3 三端实机 L1–L4 全满贯通关：CATIA PR #83 `8744c22` ｜ SolidWorks PR #85 `227c95d` ｜ Creo PR #86 `1736c53`） |
| **变更分级** | **`change:A-minor`**（严格向后兼容；零改动已冻结的 `profiles/profile-1.{0,1,2,3}.0.json`、48 件 `conformance/` 夹具、18 套 `handoff/`、95 份 L3 `evidence/` 与既有 152 份 L4 回执） |
| **目标契约** | `schema_version: "crosscad-ir/1.4"` · `profiles/profile-1.4.0.json`（39 → **40 节点**，新增 `cosmetic_thread`，并向后兼容扩展 `hole`、`sketch` / `sketch.ref` / 圆弧原语及标定升格 `surface_sweep`、`trim_surface`、闭合 `spline`） |
| **关联议题** | [#73](https://github.com/wudahua/CrossCAD-IR/issues/73) |
| **实证基线** | Route 2 Batch 1 三端 `34/34` 实机 `crosscad-edit-trial/1` 回执全收官（SW [PR #75](https://github.com/wudahua/CrossCAD-IR/pull/75) `ac9e327` ｜ CATIA [PR #76](https://github.com/wudahua/CrossCAD-IR/pull/76) `e1d5727` ｜ Creo [PR #77](https://github.com/wudahua/CrossCAD-IR/pull/77) `c2efddd`；全仓 **`152/152`** L4 回执，`A_protocol_semantic = 1`，含 CATIA B30 SP0 预研实测 [#8191003438](https://github.com/wudahua/CrossCAD-IR/issues/73#issuecomment-8191003438)） |
| **起草日期** | 2026-12-30 |

---

## 1. 背景、路线 2 实证依据与向后兼容红线

### 1.1 Route 2 Batch 1 三端实测总表（`34/34` 回执，`0` 失败 / `0` 静默丢失）

在 `v1.3.2` 完成 `L0–L4 ✅` 认证后，Route 2 Batch 1 以 4 套 100% MIT Clean-Room 复杂工程件对 **SolidWorks 2024（32.4.0） / CATIA V5 B30 SP0 / Creo 10.0.0.0**（三端均已升锁 `crosscad-ir@1.3.2`）开展了端到端实机压测：

| 用例 | SolidWorks 2024 | CATIA B30 SP0 | Creo 10.0.0.0 | 跨内核实测结论 |
| --- | --- | --- | --- | --- |
| **`r2_01`** 双腔多孔机加工壳体 | **3/3 ✅** | **3/3 ✅** | **3/3 ✅** | 三端体积相对差 **`< 9.5e-8`**；Step 3 `cg_x = 6.12e-5 m`、6 螺栓孔、侧通孔与沉孔底 `0.036 m` 全一致 |
| **`r2_02`** 三折弯级联钣金支架 | **3/3 ✅** | `1` 显式 GAP | **3/3 ✅** | SW ↔ Creo 三步体积相对差 **`< 3.1e-8`**、`bbox_dx/dz`（`140/42 → 141/43 → 149/43 mm`）精确吻合；CATIA 诚实报 `GAP_NO_SHEET_METAL_GEOMETRY` |
| **`r2_03`** 10 叶件嵌套装配（26 配合） | **4/4 ✅** | **4/4 ✅** | **4/4 ✅** | 三端零干涉、面积 / `cg_x` 达 **16 位有效数字一致**；Step 4 6-DOF 探针均确认仅 `translation_z` 自由 |
| **`r2_04`** 弧轨开放曲面扫掠镜框 | **1/2 ✅** + `1 B` | **1/2 ✅** + `1 B` | **1/2 ✅** + **`1 A`** | Step 1（半壁厚 `2→3 mm`）3/3 全通过（含修剪面积 16 位 Pappus 吻合）；**Step 2（路径半径 `80→90 mm`）三端全部安全停写**：SW 暴露双 `0.080 m` 尺寸歧义、CATIA 暴露 `arc_3point` 零驱动半径 + 静态下游草图帧、Creo 唯一暴露 `d2 = 80 mm`（`PRODIMTYPE_RADIUS`）却仍受限于 `1.3` 无关联静态 `frame.origin`，正式产出首条协议层实证缺口 **`creo-r2-04-step2-path-radius`（`A_protocol_semantic = 1`）** |

### 1.2 三方前置摸底共识（[Issue #73](https://github.com/wudahua/CrossCAD-IR/issues/73)）

结合 SolidWorks 侧对 6 套本地原生源件的只读 Layer 1 导出体检（[#8186634087](https://github.com/wudahua/CrossCAD-IR/issues/73#issuecomment-8186634087)）及 CATIA（[#8186849278](https://github.com/wudahua/CrossCAD-IR/issues/73#issuecomment-8186849278)）、Creo（[#8186927521](https://github.com/wudahua/CrossCAD-IR/issues/73#issuecomment-8186927521)）两端的 SDK/Toolkit 逐项核查，三方对 `Profile 1.4` 五项候选达成 3/3 优先级共识：

- **P0 强需求（本 RFC 核心纳入）**：**`A2`**（装饰螺纹 / 螺纹孔标注元数据）、**`A5`**（圆弧唯一驱动半径、下游草图参数化关联挂靠 `sketch.ref.attach` 及自由曲面/闭合样条升格）。
- **P1 需求（本 RFC 纳入）**：**`A1`**（多定位点同参孔 `hole.points[]`）。
- **明确暂缓（Non-Goals）**：**`A3`**（`width` / `gear` 装配配合）、**`A4`**（钣金 `hem` / 多折开放折线基体法兰）。

### 1.3 严格向后兼容与冻结纪律

- **零破坏性保证（`change:A-minor`）**：所有既有 `crosscad-ir/1.0` ~ `1.3` 文档、48 件冻结 `conformance/` 夹具、18 套 `handoff/` 交接包、95 份 `evidence/` 与 152 份 L4 回执保持 100% 有效、零修改。
- **先草案后冻结纪律**：Stage 2 先以 `"status": "draft"` 合入 `profiles/profile-1.4.0.json`；**只有在三端完成 L1/L2 黑盒复核、`A2`/`A1` L3 证据以及 `r2_04_v14` Step 2（`80 → 90 mm` 全联动）L4 `task_satisfied` 闭环后**，才允许将 Profile `1.4.0` 切换为 `frozen` 并发布 `v1.4.0`。
- **协议标识保持小写**：`crosscad-ir/1.4`（严禁大写）。

---

## 2. `P0-A2`：装饰螺纹与螺纹孔标注元数据（`hole.thread` + 新节点 `cosmetic_thread`）

> **Layer 1 几何零扰动不变量**：装饰螺纹与螺纹孔工程标注属于**非螺旋实体、体积与表面积中性的制造语义元数据（相对底孔/光轴圆柱恒满足 `ΔV = 0`、`ΔA = 0`）**；严禁消费端静默扫掠三维螺旋实体牙型（真实三维螺旋牙型仍须通过显式 `helix` + `sweep` 表达）。

### 2.1 内螺纹孔内联字段 `hole.thread`（`Ext` 档可选对象）

- `hole.diameter` 保持为**物理底孔（攻丝前钻孔小径）直径**（单位：米），确保三端 L3 体积/面积基线与光孔底圆柱严格一致。
- 可选对象 `hole.thread` 字段约定：

| 字段 | 必填 | 类型与约束 | 说明 |
| --- | :---: | --- | --- |
| `designation` | 是 | 非空字符串 | 工程螺纹代号，如 `"M10x1.5"`、`"1/4-20 UNC"` |
| `major_diameter` | 是 | 正有限实数（米） | 公称大径；**强制满足 `thread.major_diameter > hole.diameter`** |
| `pitch` | 是 | 正有限实数（米） | 螺距 |
| `depth` | 二选一 | 正有限实数（米） | 盲螺纹有效深度（与 `through_thread: true` 严格互斥）；盲孔必填且须满足 **`0 < thread.depth <= hole.depth`** |
| `through_thread` | 二选一 | 布尔值（缺省 `false`） | 仅当 `hole.through == true` 时允许为 `true`（与 `depth` 严格互斥） |
| `standard` | 否 | 字符串 | 可选标准族，如 `"ISO_METRIC"`、`"UNC"`、`"UNF"` |
| `handedness` | 否 | `"right" \| "left"` | 旋向，缺省 `"right"` |

### 2.2 独立装饰螺纹节点 `cosmetic_thread`（第 40 号节点）

- `node_type`: `"cosmetic_thread"` · `domain`: `"part"` · `tier`: `"Ext"` · `since`: `"1.4"`
- 用于**外螺纹轴颈/凸台**，或非 `hole` 特征切出的**圆柱孔壁**。

```json
{
  "id": "th_shaft_m10",
  "type": "cosmetic_thread",
  "placement": "external",
  "face": { "kind": "cylinder", "near": [0.005, 0.0, 0.01], "radius": 0.005 },
  "start_face": { "kind": "plane", "near": [0.0, 0.0, 0.02], "dir": [0.0, 0.0, 1.0] },
  "designation": "M10x1.5",
  "major_diameter": 0.010,
  "minor_diameter": 0.008376,
  "pitch": 0.0015,
  "depth": 0.012,
  "standard": "ISO_METRIC",
  "handedness": "right"
}
```

| 字段 | 必填 | 类型与约束 | 说明 |
| --- | :---: | --- | --- |
| `id` | 是 | `^[a-z][a-z0-9_]{0,27}$` | 唯一节点 ID |
| `type` | 是 | `"cosmetic_thread"` | 节点类型 |
| `placement` | 是 | `"external" \| "internal"` | 外螺纹 / 内螺纹 |
| `face` | 是 | `faceAnchor`（`kind: "cylinder"`） | 圆柱面几何锚点（执行反 `[0,0,0]` 假锚点校验，禁止拓扑下标） |
| `start_face` | 盲深必填 | `faceAnchor`（`kind: "plane"`） | **三端一致收紧（Stage 2）**：盲深模式（指定 `depth`）L0 必填以锁定轴向起算端；`through: true` 全贯通模式可选 |
| `designation` | 是 | 非空字符串 | 工程螺纹代号 |
| `major_diameter` | 是 | 正有限实数（米） | 公称大径 |
| `minor_diameter` | 否 | 正有限实数（米） | 小径；若提供则须满足 **`0 < minor_diameter < major_diameter`** |
| `pitch` | 是 | 正有限实数（米） | 螺距 |
| `depth` / `through` | 二选一 | `depth > 0` XOR `through: true` | `oneOf` 严格互斥 |
| `standard` | 否 | 字符串 | 标准族 |
| `handedness` | 否 | `"right" \| "left"` | 旋向，缺省 `"right"` |

### 2.3 三端内核映射与防坑硬规则

1. **SolidWorks**：`hole.thread` 映射 `HoleWizard5` 攻丝孔（或底孔 + `InsertCosmeticThread3`）；独立 `cosmetic_thread` 映射 `IFeatureManager::InsertCosmeticThread3`（`ΔV = 0`、`ΔA = 0`）。
2. **Creo 10**：`hole.thread` 映射 `ProHole.h`（`PRO_E_HLE_ADD_THREAD` / `THRDSERIS` / `THRDDEPTH`）；独立 `cosmetic_thread` 映射 `ProThread.h` 曲面装饰螺纹（`ΔV = 0`、`ΔA = 0`）。
3. **CATIA V5 B30 SP0**：`hole.thread` 映射 `Hole.ThreadingMode = 0`（`catThreadedHoleThreading`）+ `ThreadDiameter` / `ThreadPitch` / `ThreadDepth` / `ThreadSide`（已在 B30 SP0 实机预研通过 [#8191003438](https://github.com/wudahua/CrossCAD-IR/issues/73#issuecomment-8191003438)：`M10×1.5` 底孔 `Ø8.5×15`、螺深 `12 mm` 重载 100% 保持，对比光孔 `ΔV = 0.0 mm³`、`ΔA = 0.0 mm²`）。
   - **强制会话隔离规则**：B30 会从上一孔静默继承 `ThreadingMode`，消费端创建普通光孔时**必须显式重置 `Hole.ThreadingMode = 1`**（`catSmoothHoleThreading`）。
   - 外螺纹 `placement="external"` 映射 Part Design **`ShapeFactory.AddNewThreadWithRef(iLateralFace, iLimitFace)`**（`NoStandard`，B30 SP0 实测 `Ø10×1.5×12 mm` 确认 `ΔV = 0.0 mm³`，见 [#8203434648](https://github.com/wudahua/CrossCAD-IR/issues/73#issuecomment-8203434648)）；若不满足圆柱端面先决条件则显式报 `GAP_EXT_PRECONDITION_FAILED`。

---

## 3. `P0-A5`：圆弧唯一驱动半径、下游草图关联挂靠 `sketch.ref.attach` 与自由曲面升格

### 3.1 圆弧原语显式驱动半径契约（`arc` / `arc_3point`）

在 `sketch.profile[]` 的 `arc` 与 `arc_3point` 图元上新增可选字段：

| 字段 | 适用图元 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `driving_radius` | `arc`、`arc_3point` | `false` | 显式声明该圆弧须暴露为唯一可编辑的驱动半径参数 |
| `lock_center` | `arc`、`arc_3point` | `driving_radius` 为 `true` 时缺省 `true` | 锁定圆心 2D 坐标 `(cx, cy)`（`arc_3point` 由三不共线点唯一解析圆心） |
| `lock_angles` | `arc`、`arc_3point` | `driving_radius` 为 `true` 时缺省 `true` | 锁定起止极角射线 `(θ1, θ2)`，保证改半径时保持张角同心缩放 |
| `radius` | `arc` | 可选 | 冗余校验半径（米）；若填写，L0 核验 `\|hypot(x1 - cx, y1 - cy) - radius\| <= 1e-6 m` |

**L4 编译硬约束**：当 `driving_radius: true` 时，目标端编译器必须：
1. 在草图 2D 坐标系内约束锁定圆心 `(cx, cy)`；
2. 在 `lock_angles` 为 `true` 时锁定起止极角射线 `(θ1, θ2)`；
3. 仅暴露**唯一 1 个（`targeting.candidate_count == 1`）**可通过 `profile[i].arc_radius` 寻址的半径驱动尺寸（彻底消除 SW `auto_dimension` 双 `0.080 m` 歧义与 CATIA 零可编辑半径参数问题）。

### 3.2 下游草图参数化关联挂靠（`sketch.ref.attach` 与 `sketch.ref.face` L4 绑定）

- **向后兼容前提（保留 D4）**：`crosscad-ir/1.4` 中所有 `sketch` 节点**继续强制必填 `frame: {origin, xdir, ydir}`** 作为 `step_0` 初始世界坐标几何快照（L0–L3 静态验证与 `1.0–1.3` 兼容性 100% 不变）。
- **新增可选 `sketch.ref.attach` 对象**：

| 字段 | 必填 | 类型与约束 | 说明 |
| --- | :---: | --- | --- |
| `kind` | 是 | `"curve_normal" \| "point_on_curve"` | 挂靠模式（见下文） |
| `curve` | 是 | 节点 ID | 严格更早的单链开放 `sketch`、`sketch_3d` 或 `helix` 节点 |
| `at` | 是 | `"start" \| "end" \| number ∈ [0.0, 1.0]` | 曲线弧长归一化参数（`"start"` = `0.0`，`"end"` = `1.0`） |
| `normal_offset` | 否 | 有限实数（米，缺省 `0.0`） | 仅 `point_on_curve` 有效：沿初始 `frame` 法向 `normal = frame.xdir × frame.ydir` 的偏移距离 |

两种挂靠模式精确语义：
1. **`kind: "curve_normal"`**（曲线法向截面挂靠，如 `r2_04` 的 `sk_sweep_prof`）：草图支持平面在 `P(at)` 处垂直于曲线切向 `T(at)`，草图局部原点 `(0, 0)` **穿透锁定（`pierce` / `point_on_curve`）**于 `P(at)`。L0 初始一致性校验：`||frame.origin - P(at)|| <= 1e-5 m` 且 `frame.xdir × frame.ydir` 与 `±T(at)` 共线（容差 `1e-4`）。
2. **`kind: "point_on_curve"`**（平行定向随动平面挂靠，如 `r2_04` 的 `sk_window_cut` 与 `sk_arm_boss`）：草图平面法向与轴向保持与初始 `frame` 平行（`normal = frame.xdir × frame.ydir`），平面过 `P(at)` 并沿 `+normal` 偏移 `normal_offset`，草图局部原点 `(0, 0)` 锁定在 `P(at)` 向该平面的法向投影点上（面内相对位置由 2D `profile` 表达）。L0 初始一致性校验：`||frame.origin - (P(at) + normal_offset * normal)|| <= 1e-5 m`。

- **`sketch.ref.face` L4 关联固化**：当 `sketch.ref.face` 提供已解析的前序实体平面 `faceAnchor` 时，支持 L4 的消费端必须将草图支持面关联挂靠在该 BRep 平面上，禁止退化为脱耦的静态世界坐标偏移面（将 Pilot #1 `guard_02` 沉孔随动防线固化入协议）。

#### `r2_04_v14` 关键节点示例（示意）

```json
{
  "id": "sk_sweep_path",
  "type": "sketch",
  "frame": { "origin": [0, 0, 0], "xdir": [1, 0, 0], "ydir": [0, 1, 0] },
  "profile": [
    { "kind": "arc_3point", "driving_radius": true, "lock_center": true, "lock_angles": true,
      "x1": 0.08, "y1": 0.0, "xm": 0.06928203230275509, "ym": 0.04, "x2": 0.04, "y2": 0.06928203230275509 }
  ]
},
{
  "id": "sk_sweep_prof",
  "type": "sketch",
  "ref": { "attach": { "kind": "curve_normal", "curve": "sk_sweep_path", "at": "start" } },
  "frame": { "origin": [0.08, 0.0, 0.0], "xdir": [0, 0, 1], "ydir": [1, 0, 0] },
  "profile": [
    { "kind": "arc_3point", "x1": -0.015, "y1": 0.0, "xm": 0.0, "ym": 0.002, "x2": 0.015, "y2": 0.0 }
  ]
},
{
  "id": "sk_window_cut",
  "type": "sketch",
  "ref": { "attach": { "kind": "point_on_curve", "curve": "sk_sweep_path", "at": 0.375, "normal_offset": 0.015 } },
  "frame": { "origin": [0.08776855558857224, 0.03635492607468353, 0.0], "xdir": [-0.3826834323650898, 0.9238795325112867, 0.0], "ydir": [0, 0, 1] },
  "profile": [ "..." ]
},
{
  "id": "sk_arm_boss",
  "type": "sketch",
  "ref": { "attach": { "kind": "point_on_curve", "curve": "sk_sweep_path", "at": 0.75, "normal_offset": 0.0035355339 } },
  "frame": { "origin": [0.06010407640085655, 0.05656854249492381, 0.0], "xdir": [0, 1, 0], "ydir": [0, 0, 1] },
  "profile": [ "..." ]
}
```

#### 三端实机映射路径

1. **SolidWorks**：`InsertReferencePoint`（`swRefPointAlongCurve` 弧长百分比）/ 端点 `sgPIERCE` + `InsertRefPlane`（曲线法向面或平行基准面过点 + 可选法向偏移）+ 草图原点重合/穿透约束。
2. **CATIA V5 B30 SP0**（已由 [#8191003438](https://github.com/wudahua/CrossCAD-IR/issues/73#issuecomment-8191003438) 实机预研打通）：
   - **防坑红线**：普通 `HybridSketches.Add(PlaneNormal)` 在 `arc.Radius` 由 `80 → 90 mm` 时**不会**随 `PlaneNormal` 平移草图 2D 原点（面积冻结）。
   - **可行路径**：使用 Positioned Sketch（显式绑定 Origin 点引用）或纯 GSD 关联链（`AddNewCircleCtrRadWithAngles` → `AddNewPointOnCurveFromPercent(0.0/0.75)` → `AddNewPlaneNormal` / `AddNewPlaneOffsetPt` → `AddNewPointOnPlaneWithReference` → `AddNewSweepExplicit` → `AddNewHybridSplit` → `AddNewThickSurface` + `AddNewPadFromRef`）；实测 `80 → 90 mm` 重载后 `a45 = 0.002177368718712 m²`（**15 位精确 Pappus 吻合**），`bodies = 1`。
   - **COM 回读边界**：严禁访问未设置的 `HybridShapeSweepExplicit.SecondGuideCrv`（B30 抛 `-2147418113`）。
3. **Creo 10**：`ProDtmPnt`（`PRO_POINT_ON_CURVE` 按 `RATIO ∈ [0, 1]`）+ `ProDtmPln`（`PRO_DTMPPLN_NORM` 或 `PRO_DTMPPLN_PARL` + `PRO_DTMPPLN_THRU`）+ 草图原点参照锁定该基准点（扫掠首截面亦可等价映射关联轨迹法向截面）。

### 3.3 自由曲面与闭合样条 `Ext` 前置条件正式升格

对齐三端在 `r2_04` Step 1 上的实测闭环，将 `profile-1.3.0.json` 中三项过时限制正式升格为三端标定 `Ext`：

1. **`sketch` `spline(closed: true)`**：由旧表 `GAP/approximated` 正式升格为三端标定 `Ext`（SW / CATIA 原生周期样条；Creo 精确 Boehm 节点插入无损转 clamped 三次 B 样条）。
2. **`surface_sweep`**：由旧表“仅直线路径 + 起点居中圆”正式升格为支持**共面圆弧/直线链路径 + 开放或闭合平面截面（`arc` / `arc_3point` / `circle` / `line`）**（非共面空间 3D 多段扭转路径仍维持 `Ext` 边界或显式 GAP）。
3. **`trim_surface`**：由旧表“仅矩形片 + 直线草图工具 + 末尾终止”正式升格为支持**前序曲面节点（`surface_planar` / 扫掠面组）作 `trim_tool`**、显式 `surface_bodies` + `keep_or_remove` + 3D `pick_points`，且**允许后续接续 `thicken` / `extrude` / `combine` / `mirror_body` 等实体化特征链**。

---

## 4. `P1-A1`：多定位点孔 `hole.points[]`（单特征同参孔集）

- 在 `hole` 节点上新增可选数组 `points: [[x, y, z], ...]`（`minItems: 1`，元素为米制 3D 坐标 `vec3`），与单点字段 `point` **严格互斥（`oneOf`）**。
- 当 `len(points) >= 2` 时归为 **`Ext`** 档：所有定位点须共面且所在平面与 `axis` 正交（容差 `1e-5 m`），共享同一套 `diameter`、`depth` / `through`、沉头/埋头参数及可选 `thread`（`A2`）。
- **三端映射与 L4 替代披露**：
  - **SolidWorks**：原生映射多点 `HoleWizard5`；
  - **CATIA B30**：映射 `AddNewUserPattern` 或共享直径/深度公式（`Relations.CreateFormula`）的 N 孔组；
  - **Creo 10**：映射基准点集 + 点阵列或关系联动孔组。
  - 凡非原生单特征多点孔的实现，须按 `RFC-002` 在 L4 回执 `dependency_audit.feature_substitutions[]` 中如实声明 `valid_edit_domain`（共享孔径/孔深/螺纹联动）与 `breaks_on`（原位增删孔点个数）。

---

## 5. 明确暂缓项（Non-Goals in `Profile 1.4.0`）

| 暂缓项 | 三端实测/SDK 依据 | `Profile 1.4.0` 处理 |
| --- | --- | --- |
| **`A3` 装配配合 `width` 与 `gear`** | `gear` 属运动副（CATIA `DMU Kinematics` / Creo 机构模块，无标准装配约束树）；`width` 在 CATIA / Creo 均无四面原生约束 | `gear` 维持 `GAP-v1`（`GAP_DEFERRED_ASSEMBLY_MATE`）；`width` 维持近似或显式 GAP |
| **`A4` 钣金 `hem`（180° 卷边）与多折开放折线基体法兰** | CATIA V5 COM 永久无钣金几何 API（`GAP_NO_SHEET_METAL_GEOMETRY`）；Creo 10 `ProSmtFlangeWall.h` 无原生 `HEM` 枚举且单特征开放折线首壁受限（DEV-089） | 暂不纳入 `1.4` 通用硬门禁，留待后续专项评估 |

---

## 6. 分阶段实施路线与三方签字核对表

### 6.1 四阶段推进路线

1. **Stage 1（本 PR，草案评审）**：合入 `RFC-003` 草案，SW / CATIA / Creo 三方在 [Issue #73](https://github.com/wudahua/CrossCAD-IR/issues/73) 对下表 4 项议题评审签字（如有字段微调直接修订本文件）。
2. **Stage 2（`Profile 1.4.0` 草案契约与 `r2_04_v14` 基准包 PR）**：
   - 新增 `profiles/profile-1.4.0.json`（`"status": "draft"`，40 节点）；
   - 同步更新 `schema/crosscad-ir.schema.json`、`crosscad_ir/validate.py`、`crosscad_ir/normalize.py`、`spec/EXCHANGE_PROFILE.md`；
   - 新增 `1.4` L0 正/反例夹具（`cosmetic_thread`、`hole.thread`、`driving_radius`、`sketch.ref.attach`、`hole.points[]`）；
   - 在**不改动**已冻结 `r2_04_curved_frame_probe`（`1.3`）的前提下，新增 `trials/route2_complex_cases/cases/r2_04_v14_associative_curved_frame/`；
   - 确认 `crosscad-ir diff-profile` 判定 `any_breaking: false`（`change:A-minor`）。
3. **Stage 3（三端实机 L3 + `r2_04_v14` Step 2 `80 → 90 mm` L4 闭环验收）**：
   - 三端通过新夹具 L1/L2 黑盒复核并提交 `A2` / `A1` `final_reload` L3 证据；
   - **强制闭环门槛**：三端在 `r2_04_v14` Step 2（`80 → 90 mm` 清会话无状态二改）上全部达成 **`task_satisfied`**（`saved_reloaded: true`、修剪面积与单体合并 `post_reload` 不变量全绿）。
4. **Stage 4（冻结与发版）**：将 `profiles/profile-1.4.0.json` 切换为 `"frozen"`，更新本 RFC 状态为 `Frozen / Released in v1.4.0`，发布 **`CrossCAD-IR v1.4.0`**。

### 6.2 三方终审签字核对表（3/3 全票通过）

| 端侧 | 议题 1：`A2` 螺纹零体积元数据 | 议题 2：`A5-1` 圆弧 `driving_radius` | 议题 3：`A5-2` `sketch.ref.attach` 关联挂靠 | 议题 4：`A1` 多点孔 `hole.points[]` | 签字状态 |
| --- | :---: | :---: | :---: | :---: | --- |
| **SolidWorks**（`MCP_Solidworks_Mechdog`） | ✅ | ✅ | ✅ | ✅ | ✅ 已签字（[#8202248537](https://github.com/wudahua/CrossCAD-IR/issues/73#issuecomment-8202248537)） |
| **CATIA**（`MCP_CATIA_MechDog`） | ✅ | ✅ | ✅ | ✅ | ✅ 已签字（[#8202318470](https://github.com/wudahua/CrossCAD-IR/issues/73#issuecomment-8202318470) / [#8203434648](https://github.com/wudahua/CrossCAD-IR/issues/73#issuecomment-8203434648)） |
| **Creo**（`MCP_CREO_MechDog`） | ✅ | ✅ | ✅ | ✅ | ✅ 已签字（[#8205432028](https://github.com/wudahua/CrossCAD-IR/issues/73#issuecomment-8205432028)） |

### 6.3 Stage 3 三端实机闭环验收记录（3/3 全通过）

| 端侧 / PR | 版本与内核 | L1/L2 (`58` 样件) | `r2_04_v14` Step 2 (`80→90 mm`) | `1.4` 新特征 `final_reload` | 结论 |
| --- | --- | :---: | --- | --- | :---: |
| **CATIA**（[PR #83](https://github.com/wudahua/CrossCAD-IR/pull/83) `8744c22`） | `1.18.0 @ e5b9291` / B30 SP0 (CGM) | L1 `58/58` · L2 `58/58` | `candidate_count=1` · `a45=0.0021773687187123304 m²`（误差 `1.17e-17`）· `V=26,791.991 mm³` · `bodies=1` · `windows=2` | 3 份 L3 `PASS_CORE_STRICT` + 2 件冒烟通过（`ΔV=0`） | ✅ |
| **SolidWorks**（[PR #85](https://github.com/wudahua/CrossCAD-IR/pull/85) `227c95d`） | `0.34.5 @ 7751197` / SW 32.4.0 (Parasolid) | L1 `58/58` | `candidate_count=1` · `a45=0.002177369 m²` · `V=26,810.372 mm³` · `bodies=1` · `windows=2` · `cg_y=3.20e-9 m` | 5/5 正例实机 `final_reload` 全绿（`CosmeticThread` 可读） | ✅ |
| **Creo**（[PR #86](https://github.com/wudahua/CrossCAD-IR/pull/86) `1736c53`） | `0.135.1` / Creo 10.0.0.0 (Granite) | L1 `58/58` · L2 `58/58` | `candidate_count=1` · `a45=0.002177368718711328 m²`（12 位 Pappus 吻合）· `V=26,810.405 mm³`（SW↔Creo 差 **`1.26 ppm`**） | 5 份 L3 `PASS_CORE_STRICT`（`ΔV=0/ΔA=0`） | ✅ |
