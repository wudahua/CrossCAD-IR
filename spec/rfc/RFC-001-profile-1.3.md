# RFC-001：CrossCAD-IR Profile 1.3（`crosscad-ir/1.3`）规范提案

| 项目 | 内容 |
| --- | --- |
| **RFC 编号** | `RFC-001` |
| **状态** | **Frozen / Released in `v1.3.0`**（3/3 三方终审签字：SolidWorks ✅ [#8153023632](https://github.com/wudahua/CrossCAD-IR/issues/37#issuecomment-8153023632) ｜ CATIA ✅ [#8153067904](https://github.com/wudahua/CrossCAD-IR/issues/37#issuecomment-8153067904) ｜ Creo ✅ [#8153537318](https://github.com/wudahua/CrossCAD-IR/issues/37#issuecomment-8153537318)；Stage 3 实机 3/3 完结：SW PR #47 ｜ CATIA PR #48 ｜ Creo PR #51） |
| **变更分级** | **`change:A-minor`**（严格向后兼容，不改动已冻结的 `profile-1.{0,1,2}.0.json` 与既有 `L0` 夹具） |
| **目标契约** | `schema_version: "crosscad-ir/1.3"` · `profiles/profile-1.3.0.json`（38 → **39 节点**） |
| **关联议题** | [#37](https://github.com/wudahua/CrossCAD-IR/issues/37)（SW2024 SP4 / CATIA V5 B30 SP0 / Creo 10.0.0.0 三方实机标定齐备） |
| **起草日期** | 2026-12-28 |

---

## 1. 背景与兼容原则

一期（M0–M6、`v1.2.1`）与二期 `P2-A` 完成了 38 节点冻结、三方 L0–L3 合规全绿以及全部 6/6 套纯 Layer 1 装配样板的三端跨内核 `PASS_CORE_STRICT` 闭环（81 份 L3 证据 / 75 条去重记录）。在进入工程高频特征深水区时，三方集中暴露了以下 3 类跨内核语义缺口：

1. **`P0-1` 独立中性面拔模（`draft`）**：当前仅有 `extrude.draft_angle`，缺少独立中性面拔模节点；
2. **`P0-2` 加强筋（`rib`）显式方向与单侧厚度**：PR #25 实测暴露出厂商私有 `mode="from_side"` 及草图画线起终点翻转导致的跨内核方向分叉；
3. **`C1` 钣金与曲面参数歧义**：`edge_flange` 折弯落位在 SW 与 Creo 间默认相差 `±t×W×t`（`200 mm³`），`surface_offset` 存在开放平移片与封闭盒语义差异，且 CATIA V5 COM 硬性不支持钣金折弯。

### 严格向后兼容与冻结门槛
- **零破坏性保证（`change:A-minor`）**：所有既有 `crosscad-ir/1.0` / `1.1` / `1.2` 特征图、38 件冻结 L0 夹具、18 套 `handoff/` 交接包与 81 份 L3 证据均保持 100% 有效、零修改。
- **先草案后冻结纪律**：后续实现 PR 先以 `"status": "draft"` 合入 `profiles/profile-1.3.0.json`；**只有当每项 P0 新能力均在至少两端完成 `final_reload` 实机 `PASS_CORE_STRICT` 复核且 L0/L1/L2 夹具全绿后**，才允许冻结 Profile 1.3 并发布 `v1.3.0`。
- **协议标识保持小写**：`crosscad-ir/1.3`（严禁大写）。

---

## 2. `P0-1`：新增核心节点 `draft`（独立中性面拔模）

### 2.1 节点元数据
- `node_type`: `"draft"`
- `domain`: `"part"`
- `tier`: `"Core"`
- `since`: `"1.3"`

### 2.2 Layer 1 物理脱模极性不变量（三方实机达成一致）

> **核心不变量**：**沿 `+pull_direction` 方向离开中性面 `neutral_plane` 时，正拔模角（`angle > 0`）始终使拔模面向实体内部收缩（横截面沿 `+pull_direction` 递减）**；沿 `-pull_direction` 离开中性面时则对称向外扩张（适用于底面、顶面及中间偏移中性面）。

该定义完全独立于 `neutral_plane` 自身法向的正负朝向，且禁止用负角度表示反向（反向统一通过取反 `pull_direction` 表达），彻底消除 `(pull, +angle)` 与 `(-pull, -angle)` 的双写法冗余。

### 2.3 规范字段定义

```json
{
  "id": "draft_1",
  "type": "draft",
  "neutral_plane": { "datum": "front", "offset": 0.0 },
  "pull_direction": [0.0, 0.0, 1.0],
  "angle": 0.0872664626,
  "faces": [
    { "kind": "plane", "near": [0.02, 0.0, 0.015], "dir": [1.0, 0.0, 0.0] },
    { "kind": "plane", "near": [-0.02, 0.0, 0.015], "dir": [-1.0, 0.0, 0.0] }
  ]
}
```

| 字段 | 必填 | 类型与约束 | 说明 |
| --- | :---: | --- | --- |
| `id` | 是 | `^[a-z][a-z0-9_]{0,27}$` | 唯一节点 ID |
| `type` | 是 | `"draft"` | 节点类型 |
| `neutral_plane` | 是 | 基准面对象或平面面锚点 | 允许 `{"datum": "front"|"top"|"right", "offset"?: number}` 或 `{"kind": "plane", "near": [x,y,z], "dir"?: [dx,dy,dz], "origin_anchor_verified"?: bool}`；面锚点执行反 `[0,0,0]` 假锚点校验 |
| `pull_direction` | 是 | 3 元有限单位向量 `[dx, dy, dz]` | 零件世界系单位向量（`\| \|\|v\|\| - 1 \| <= 1e-6`） |
| `angle` | 是 | 有限实数（**弧度 rad**） | `0 < angle < pi/2`；Layer 1 禁止负角度与 `0`（`normalize` 可将旧方言负角度自动折算为 `(-pull_direction, abs(angle))`） |
| `faces` | 是 | 非空面锚点数组（`minItems: 1`） | 须为几何锚点，严禁 `face_index` / `edge_index` 等拓扑下标 |

### 2.4 三方实机标定真值表与边界映射

**标定样件**：`40 × 40 × 30 mm` 方柱（`z ∈ [0, 0.03]`），基准体积 `48,000.0 mm³`，中性面 `z = 0`，拔模角 `5° = 0.0872664626 rad`。

| 物理工况 | 解析真值（`mm³`） | SW2024 SP4（32.4.0） | CATIA V5 B30 SP0 | Creo 10.0.0.0 |
| --- | ---: | ---: | ---: | ---: |
| `pull=(0,0,+1), angle=+5°`（内收） | `41,976.369811` | `41,976.3698` | `41,976.3698` | `41,976.369811` |
| `pull=(0,0,-1), angle=+5°`（外扩） | `54,574.737359` | `54,574.7374` | `54,574.7374` | `54,574.737359` |

三端消费映射硬规则：
1. **SolidWorks**：调用 `InsertMultiFaceDraft`，`reverse = (dot(pull_direction, n_neutral) < 0.0)`；开片体分型线拔模不适用中性面 `draft`（显式报 GAP）。
2. **CATIA V5**：调用 `ShapeFactory.AddNewDraft`，极性与 Layer 1 同号；**强制 API 兼容规则**：`AddNewDraft` 拒收基准面作为中性元素（`E_FAIL`），当 `neutral_plane` 传入基准面时，CATIA 消费端须自动解析与之共面的实体 BRep 平面（若实体无共面平面，显式上报 `GAP_EXT_PRECONDITION_FAILED`）。
3. **Creo 10**：调用 `PRO_FEAT_DRAFT`，原生同时支持基准面、偏移基准面（实测 `z=15` 中间面 `48,068.888396 mm³` 通过）与 BRep 面；**强制极性翻转**：Creo `PRO_DIRECTION_FLIP_ALONG`（`flip=false, angle>0`）默认向外扩张（与 SW / CATIA 严格反号），Creo 消费端须反置 `flip`（`PRO_DIRECTION_FLIP_AGAINST`）或取反角度以严格满足 Layer 1 内收不变量。

---

## 3. `P0-2`：加强筋 `rib` 显式方向与厚度侧规范

### 3.1 问题根因（三方实测合证）
- **CATIA B30 `AddNewStiffener`（`parallel_to_sketch`）**：单侧偏置 `IsSymmetric=False` 始终落在 `-sketch_normal` 一侧，**对草图线段起终点画线方向完全不敏感**（正画 `(5,30)→(35,5)` 与反画 `(35,5)→(5,30)` 均得 `COG_y = +1.9998 mm`）。
- **Creo 10 `PRO_FEAT_RIB`（`parallel_to_sketch`）**：厚度侧 `PRO_RIB_SIDE_ONE`/`TWO` 恒对应 `+sketch_normal`/`-sketch_normal`（与画线方向无关），但**长肉方向 `PRO_E_STD_MATRLSIDE` 会随画线方向翻转**。
- **Creo 10 薄壁 `extrude(to_next)`（`normal_to_sketch`）**：拉伸方向为 `±sketch_normal`，但草图平面内的单侧厚度 `thin_side="side_one"` **会随画线方向翻转**（`N2` 得 `COG_x = -0.131868`，反画 `N4` 翻至 `+0.131868`）。

**结论**：Layer 1 **严禁**把任何单侧厚度或长肉方向绑定到「草图线段起终点左/右法则」，而须全部用**草图法向 `±sketch_normal` 与显式世界系单位向量**唯一确定。

### 3.2 规范字段定义（`crosscad-ir/1.3`）

| 字段 | `1.3` 必填性 | 类型与约束 | 说明 |
| --- | :---: | --- | --- |
| `direction` | **必填** | `"normal_to_sketch" \| "parallel_to_sketch"` | `"normal_to_sketch"` = 竖筋（沿 `±sketch_normal` 拉伸至实体）；`"parallel_to_sketch"` = 斜筋（在草图平面内延伸至实体）。替代已禁用的厂商私有 `"mode"` |
| `thickness_side` | 可选（默认 `"both"`） | `"both" \| "side1" \| "side2"` | 向后兼容旧 `symmetric` 布尔值（`symmetric: true` 等价于 `"both"`；`symmetric: true` 与 `"side1"`/`"side2"` 冲突时离线拒收） |
| `material_direction` | `parallel_to_sketch` **必填**；`normal_to_sketch` 可选 | 零件世界系单位向量 `[dx, dy, dz]` | • `parallel_to_sketch`：须位于草图平面内（`\|dot(v, n_sk)\| <= 1e-4`），由开轮廓指向目标实体（长肉方向）。<br>• `normal_to_sketch`：缺省为 `-sketch_normal`（FromTop 向下至底面）；若显式给出，须与 `±sketch_normal` 共线（`\|dot(v, n_sk)\| >= 1 - 1e-4`） |
| `thickness_direction` | `normal_to_sketch` 且 `thickness_side != "both"` **必填**；其余可选 | 零件世界系单位向量 `[dx, dy, dz]` | • `normal_to_sketch` 单侧厚：须位于草图平面内（`\|dot(v, n_sk)\| <= 1e-4`），**始终直接指向实际增厚 `t` 所在侧，绝不因 `thickness_side` 写作 `"side1"` 或 `"side2"` 而二次取反**（三方签字一致约定：单侧厚推荐统一写作 `"side1"`）。<br>• `parallel_to_sketch` 单侧厚：**固定按 `side1 = +sketch_normal`、`side2 = -sketch_normal` 定义**（若同时给出 `thickness_direction`，须与对应 `±sketch_normal` 一致） |

### 3.3 示例（两类加强筋标准写法）

```json
// 1. 斜筋（parallel_to_sketch），单侧厚在 +sketch_normal 侧
{
  "id": "rib_diagonal",
  "type": "rib",
  "sketch": "sk_diag",
  "thickness": 0.004,
  "direction": "parallel_to_sketch",
  "thickness_side": "side1",
  "material_direction": [-0.6401844, 0.0, -0.7682213]
}

// 2. 竖筋（normal_to_sketch），单侧厚朝世界 +X 方向
{
  "id": "rib_vertical",
  "type": "rib",
  "sketch": "sk_vert",
  "thickness": 0.004,
  "direction": "normal_to_sketch",
  "thickness_side": "side1",
  "material_direction": [0.0, 0.0, -1.0],
  "thickness_direction": [1.0, 0.0, 0.0]
}
```

### 3.4 向后兼容与 `normalize` 规则
- `crosscad-ir/1.0` ~ `1.2` 中仅写 `id / type / sketch / thickness / symmetric` 的既有 `rib` 节点继续合法（`1.2` 下缺省为 `direction="normal_to_sketch", thickness_side="both", material_direction=-sketch_normal`）。
- Layer 1 `1.3` **禁止**出现厂商私有 `"mode"`（如 `"from_side"`）与未消歧的 `"flip_material"`；`crosscad-ir normalize --target 1.3` 可对 `normal_to_sketch` 的旧 `flip_material`（SW：`false → -sketch_normal`、`true → +sketch_normal`）及 `symmetric: true → thickness_side: "both"` 执行透明归一化。
- **CATIA 边界**：CATIA `AddNewStiffener(IsFromTop=True)` 要求 `normal_to_sketch` 草图轮廓投影闭合于实体侧壁（参考 `handoff/catia/catia_shelled_rib_bracket`）；悬空端点无法投影闭合时显式报 GAP。

---

## 4. `C1` 高频钣金与曲面参数消歧（已有节点收口）

以下 4 个节点已在 `profile-1.1.0.json` / `1.2.0.json` 中注册，Profile 1.3 通过**新增可选显式字段**消除 SW / Creo 默认行为分歧，并如实界定 CATIA 边界：

### 4.1 `edge_flange`（折边）与 `sketched_bend`（绘制折弯）
- **实测分歧铁证（`80×50×2, R=2, 90°, L=25`）**：
  - Creo 默认 `profile_on_edge`：`V = 10,171.2389 mm³`（总长 `80 mm`）；
  - SW2024 默认落位：`V = 10,371.2389 mm³`（总长 `82 mm`，差 `+t×W×t = +200 mm³`）；
  - Creo `bend_outside`：`V = 10,571.2389 mm³`（总长 `84 mm`，差 `+400 mm³`）。
- **`edge_flange` 新增可选规范字段**（跨内核交换强烈建议显式写出）：
  - `bend_position`: `"material_inside" | "material_outside" | "bend_outside"`（三档几何落位唯一定义，以 `80×50×2, R=2, 90°, L=25` 样件标定）：
    - `"material_inside"`：折边**外侧面**与基板原边界齐平（总长 `80 mm`、`V = 10,171.2389 mm³`，对应 Creo `PRO_BEND_POSITION_PROF_ON_EDGE`）；
    - `"material_outside"`：折边**内侧面**与基板原边界齐平（总长 `82 mm`、`V = 10,371.2389 mm³`，对应 SW 默认落位）；
    - `"bend_outside"`：折弯起始切线位于基板原边界外侧（总长 `84 mm`、`V = 10,571.2389 mm³`，对应 Creo `PRO_BEND_POSITION_BEND_OUTSIDE`）。
  - `length_type`: `"outer_virtual_sharp" | "inner_virtual_sharp" | "tangent_bend"`（缺省 `"outer_virtual_sharp"`，对齐 `spec/EXCHANGE_PROFILE.md` 既有外表面至自由端总高口径）
  - 显式 `bend_radius`（米）与 `edges[]` 边锚点（排除顶点）。
- **`sketched_bend`**：SW2024 与 Creo 10 对 `80×40×2, R=2, 90°` 已达成 **8 位有效数字精确一致**（`V = 6,400.0000 mm³`, `A = 6,880.0000 mm²`）；明确 `fixed` 锚点须为折弯前固定侧片面上的 3D 内部点 `{"near": [x, y, z]}`。
- **CATIA V5 诚实边界**：CATIA V5 COM Automation（`Part.SheetMetalFactory`）仅暴露 `CreateSheetMetalParameters()`，**无原生创建钣金壁/折边/折弯 API**。因此 `edge_flange` 与 `sketched_bend` 在 Profile 1.3 中明确定位为 **SW ↔ Creo 双端 C1 能力 / CATIA 侧显式 GAP**，**不纳入三端硬门禁**。

### 4.2 `surface_offset` 与 `trim_surface`
- **`surface_offset` 开放片体语义**：Layer 1 `surface_offset` 默认定义为**开放平移/偏移曲面片体**（无侧壁、不成封闭盒，对应可选字段 `"closed": false` 默认值）。Creo 10 当前若只能产出带 6 面的封闭加厚面组（`closed=true, vol=8,000 mm³`），消费端须切换至开放曲面偏移路径，或在无法生成开放片体时显式报 `GAP_EXT_PRECONDITION_FAILED`（严禁静默输出封闭盒导致下游 `trim_surface` 失败）。
- **`trim_surface`**：强制要求非空 `pick_points` 精确落在目标片体与裁剪工具交线的保留/移除有效侧；跨端验收以**被裁片体独立表面积**（或 CATIA 上结合 `surface_cut` 实体切割体积反证，规避 `SPAWorkbench` 对 HybridSurface 退化为包络实体）为准。

---

## 5. 后续实施路线与 `v1.3.0` 冻结验收清单

1. **阶段 1（RFC 签字）**：SW / Creo / CATIA 三方在 [#37](https://github.com/wudahua/CrossCAD-IR/issues/37) 确认本 RFC 无异议（如有微调直接修订本文件）。
2. **阶段 2（Profile 1.3 草案落地 PR）**：
   - 新增 `profiles/profile-1.3.0.json`（`"status": "draft"`，39 节点）；
   - 同步 `schema/crosscad-ir.schema.json`、`crosscad_ir/validate.py`、`crosscad_ir/normalize.py`、`spec/EXCHANGE_PROFILE.md`；
   - 新增至少 6 个 L0/L1/L2 合规夹具（`draft` 正/反例、`rib` 斜筋与竖筋单侧厚正/反例、`edge_flange` 显式 `bend_position` 正例、`surface_offset` 开放片体正例）；
   - 确认 `crosscad-ir diff-profile` 判定 `any_breaking: false`（`change:A-minor`）。
3. **阶段 3（双端/三端实机 L3 验证）**：
   - 至少两端（目标三端）提交 `draft`、`rib(parallel_to_sketch)` 与 `rib(normal_to_sketch)` 的 `final_reload` `PASS_CORE_STRICT` L3 证据；
   - SW ↔ Creo 提交 `sketched_bend` 与显式 `bend_position` `edge_flange` 的双端 L3 证据；
   - 三端 L0 / L1 / L2 黑盒适配器在新夹具集上全部通过。
4. **阶段 4（冻结与发版）**：将 `profiles/profile-1.3.0.json` 状态从 `draft` 切换为 `frozen`，发布 **`CrossCAD-IR v1.3.0`**。
