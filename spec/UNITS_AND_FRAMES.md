# 单位、坐标架、装配变换与拉伸方向基准

> 对应决策：ADR-003；结合 2026-12-26 SW-08 双端实机验证（SW 2026 `v0.26.13` vs Creo 10 `v0.120.0`）定稿。

## 1. SI 单位约定

- **长度**：一律 **米（m）**。仅在调用底层 CAD API 边界换算毫米（×1000），避免多次舍入。
- **角度**：除 `circular_pattern.angle_deg` 明确使用 **度 `(0, 360]`** 外，其余所有角度（`revolve.angle`、`extrude.draft_angle`、`chamfer.angle`、`mate` 角度等）一律使用 **弧度（rad）**。
- **面积与质心**：跨内核测量须警惕 API 单位混用（如 CATIA `Measurable.Area` 返回 m² 而 `GetCOG` 返回 mm），进入 `baseline.json` 前统一归一为 SI（m³ / m² / m / kg·m²）。

## 2. 标准基准面与草图坐标架 `frame`

标准基准面采用 Y-up 右手系约定：

| `ref.datum` | 单位 `xdir` | 单位 `ydir` | 正法向 `n_d = xdir × ydir` |
|---|---|---|---|
| `front` | `[1, 0, 0]` | `[0, 1, 0]` | `[0, 0, 1]`（+Z） |
| `top` | `[1, 0, 0]` | `[0, 0, -1]` | `[0, 1, 0]`（+Y） |
| `right` | `[0, 0, -1]` | `[0, 1, 0]` | `[1, 0, 0]`（+X） |

- `sketch.frame = {"origin": [ox, oy, oz], "xdir": [...], "ydir": [...]}` 在 Layer 1 **必填且为唯一权威**。
- 正交与单位长度容差：`||xdir|| - 1 <= 1e-6`、`||ydir|| - 1 <= 1e-6`、`|xdir · ydir| <= 1e-6`。
- 草图法向由右手叉积派生：`n_f = xdir × ydir`。
- **世界坐标朝上约定**：IR 不做 Z-up（CATIA）与 Y-up（SW）之间的旋转换算；模型在目标软件中视口朝向不同属正常现象。

### 2.1 `box` 节点缺省基准面约定（`front` / `+Z`）

- **缺省语义**：Layer 1 `box` 节点省略 `ref` 或省略 `ref.datum` 时，默认等价于 `{"datum": "front", "offset": 0.0}`——即在 XY 平面（`xdir = [1, 0, 0]`, `ydir = [0, 1, 0]`）居中放置 `width × depth` 矩形，沿 `+Z` 正向拉伸 `height`。该约定与官方组合样例 [`conformance/valid/core/surface_cut_var_fillet.json`](../conformance/valid/core/surface_cut_var_fillet.json)、`MCP_CATIA_MechDog 1.1.0` 及 `MCP_CREO_MechDog 0.127.0` 实机行为一致。
- **显式 `top` 基准面不变**：当 `box` 显式声明 `ref: {"datum": "top"}` 时，仍按上表 `top` 基准面（`n_d = [0, 1, 0]`）沿 `+Y` 正向拉伸 `height`，语义保持不变。
- **SolidWorks Layer 0 历史差异**：`MCP_Solidworks_Mechdog` 内部 `lowering.py:_datum` 在缺省 `ref.datum` 时历史上默认解析为 `"top"`（沿 `+Y` 拉伸）。因此 SolidWorks Layer 1 适配器在导入 Layer 1 交换图时，须将省略 `ref` 或省略 `ref.datum` 的 `box` 显式按 `front`（`+Z`）展开，避免与 Layer 1 规范及 Creo / CATIA 实机产生 `+Y` / `+Z` 轴向漂移。
- **编写建议**：建议新编写或导出的 Layer 1 IR 始终显式声明 `box.ref.datum`（如 `{"datum": "front", "offset": 0.0}`），或直接使用带显式 `frame` 的 `sketch` + `extrude` 节点以彻底消除缺省基准面歧义。

## 3. 拉伸方向基准 `extrude_direction_basis`（经 SW-08 实测澄清）

合法枚举：`{"sketch_frame", "canonical_datum"}`（自 Profile 1.2 起必填）。

| 取值 | `reversed = false` 时的世界拉伸方向 | 定位与实测依据 |
|---|---|---|
| **`sketch_frame`** | **一律沿 `n_f = xdir × ydir`**（`reversed = true` 沿 `−n_f`），零例外、无偏移面分叉 | **CrossCAD-IR 1.2 起三家新导出器的唯一推荐基准**（Creo、CATIA 与 SW-04 统一导出此值） |
| `canonical_datum` | 零偏移基准面沿标准正法向 `n_d`（SW-08 F3 实测）；外偏移实面（`offset · (n_f · n_d) > 0`）沿外法向 `n_f`（SW-08 F6 实测确认 SW 原生与 Creo BUG-367 均按此行为） | **历史兼容模式**，仅用于承接旧版 SW 1.0/1.1 导出物；不建议新导出器再产出 |

### 执行器通用解析算法（`sketch_frame` 模式）

对任意 `extrude`（`end` 非 `mid_plane` / `through_all_both`）：

1. 计算期望世界方向：`d = -n_f if reversed else +n_f`；
2. 获取本家内核实际建立的草图法向 `n_native`（SW 为 `create_sketch` 回读的 `measured_frame` 法向；CATIA 为 `GetAbsoluteAxisData` 读回的 `H × V`；Creo 为解析平面法向）；
3. 计算点积 `dot(d, n_native)`：**若 `< 0`，向底层传 `reverse = True`，否则传 `reverse = False`**。

### 3.1 `canonical_datum → sketch_frame` 导出方向换算真值表（防偏移基准面漏翻）

导出端将源端 `canonical_datum` 语义图转换为推荐的 `extrude_direction_basis = "sketch_frame"` 时，必须按以下三类草图支撑面分别处理（严禁仅对 `|offset| <= 1e-9` 翻转 `reversed`）：

| 草图支撑面类别 | 判定条件 | 源端 `reversed=false` 真实方向 | 转为 `sketch_frame` 时的 `reversed` 换算 |
| --- | --- | --- | --- |
| **零偏移标准基准面** | `ref.datum ∈ {front,top,right}` 且无 `ref.face` 且 `offset == 0` | 沿规范正法向 `n_d` | 若 `dot(n_f, n_d) < -0.9` 则翻转 `reversed = not reversed` |
| **非零偏移基准面（`RefPlane`）** | `ref.datum ∈ {front,top,right}` 且无 `ref.face` 且 `offset != 0` | 仍沿父基准面规范正法向 `n_d`（**注意**：SW 等内核对 `offset < 0` 偏移基准面常写出反向 `n_f`） | 若 `dot(n_f, n_d) < -0.9` 同样**必须**翻转 `reversed = not reversed`（修复 `blocchetto_anteriore`/`cylinder`/`piston` 案例） |
| **实体平面（`IFace2`）** | 存在 `ref.face`（外偏移或模型表面） | 沿实体表面法向 `n_f` | 保持 `reversed` 不变（若发现源 `n_f` 与实面法向反向，先矫正 `frame` 再核验 `baseline`） |

### SW-08 双端实测证据摘要（2026-12-26）

- **F1 / F2**（零偏移翻转帧 `n_f = -Z`，`sketch_frame`）：Creo 10（`v0.120.0`）严格按 `n_f` 走 `−Z / +Z`，而未升级的 SW `v0.26.13` 按 `measured_frame (+Z)` 走 `+Z / −Z`——体积同为 `4.80e-5 m³` 但 `COG_z` 反号（静默拉反）。
- **F5**（偏移背面 `offset = -0.01`, `n_f = -Z`, `sketch_frame`, `reversed = false`）：双端完全一致外凸 `−Z`（`1.02e-4 m³`, `z_min = -0.025 m`）。
- **F6**（同偏移背面，`canonical_datum`, `reversed = true`）：双端均内埋（`0.96e-4 m³`），证实 `canonical_datum` 在偏移背面上具有分叉语义，因此新导出器应统一改用 `sketch_frame`。

## 4. 装配变换矩阵 `component.transform`

- 13 元组 `[r00, r01, r02, r10, r11, r12, r20, r21, r22, tx, ty, tz, scale]`，默认 `rotation_order = "row_major"`。
- 映射公式：`P_parent = R · P_local + T`，平移 `[tx, ty, tz]` 单位为米。
- 正交误差 `<= 1e-5`，`det(R)` 须满足 `|det(R) - 1| <= 1e-5`；遇 `det(R) ≈ -1` 报 `CHIRAL_MIRROR_TRANSFORM`（严禁改符号凑 `+1`，须新建镜像零件）。
- 常规装配 `scale` 须为 `1.0`（`<= 0` 或非 1 缩放离线拒收）。
