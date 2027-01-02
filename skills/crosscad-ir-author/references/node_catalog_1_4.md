# CrossCAD-IR Profile 1.4.0 完整 40 节点与草图图元速查表

> 与 [`profiles/profile-1.4.0.json`](../../../profiles/profile-1.4.0.json)（`status: "frozen"`，`node_count: 40`）严格对齐。所有长度单位为 **米（m）**，角度单位为 **弧度（rad）**（仅 `circular_pattern.angle_deg` 使用度）。

---

## 1. 完整 40 节点总表（6 大分组）

### 1.1 草图与基本体（4 节点）

| 节点 | 等级 | 引入 | 必填字段 | 关键约束与注意事项 |
| --- | --- | --- | --- | --- |
| `sketch` | Core / Ext | 1.0 | `id`, `type`, `frame`, `profile` | 右手系正交单位 `frame`（tol `1e-6`）；`1.4` 支持 `arc`/`arc_3point` 的 `driving_radius`、`ref.attach`（与 `datum`/`face`/`plane` 互斥）；`spline(closed: true)` 为已标定 Ext；Phase 8 起可选非破坏性设计意图层 `profile[].eid`、`sketch_mode`、`constraints[]`、`dimensions[]`、`intent_summary`（`1e-5 m / 1e-4 rad` 几何一致性核验） |
| `sketch_3d` | Ext | 1.0 | `id`, `type`, `profile` | 3D 线/样条/三点弧/点（米制），无单一平面 `frame` |
| `helix` | Ext | 1.0 | `id`, `type`, `sketch` | **紧邻**消费前序 `sketch`；`pitch`/`revolutions`/`height` 正值自洽；`start_angle`/`taper_angle` 弧度 |
| `box` | Expanded | 1.0 | `id`, `type`, `width`, `depth`, `height` | 三边均 `> 0`；省 `ref` 默认 `front`（`+Z`），**建议显式写** `ref: {"datum": "front", "offset": 0.0}` |

### 1.2 核心实体与修饰（10 节点）

| 节点 | 等级 | 引入 | 必填字段 | 关键约束与注意事项 |
| --- | --- | --- | --- | --- |
| `extrude` | Core | 1.0 | `id`, `type`, `sketch`, `operation` | **紧邻**前序 `sketch`；`operation ∈ {boss, cut}`；`1.3/1.4` 统一用 `end`（禁 `end_condition`）；`combine` 工具体必写 `merge_result: false`；`v1.4.4/v1.4.5`：`flip_side_to_cut=true` 与缺 `draft_outward` 的 `draft_angle>0` Fail-Closed；增补 `thin_thickness2` 字段（`thin=true` 与纯净 `region_anchors` 触发 `UNCALIBRATED_EXTRUDE_SUBMODE`） |
| `revolve` | Core | 1.0 | `id`, `type`, `sketch`, `operation`, `axis\|axis_ref` | **紧邻**前序 `sketch`；轴线两端不可重合；省略 `angle` 表示整圈 `2π`；非默认 `revolve_type` 触发 `GAP_UNSUPPORTED_SUBMODE` |
| `fillet` | Core | 1.0 | `id`, `type`, `radius\|face_sets`, `edges\|face_sets` | `edges` 与 `face_sets` 互斥；仅几何锚点（禁拓扑索引） |
| `var_fillet` | Ext | 1.2 | `id`, `type`, `edges` | `control_points`（`≥2` 项，`ratio` XOR `point`）**XOR** `start_radius+end_radius`；禁 `radii` |
| `chamfer` | Core / Ext | 1.0 | `id`, `type`, `distance`, `edges` | `distance > 0`；等距/角度（Core，`angle` 默认 `π/4`）；不对称 `distance2`（Ext） |
| `hole` | Core / Ext | 1.0 | `id`, `type`, `diameter`, `point\|points\|on\|ref` | `through: true` 或 `depth > 0`；`1.4` 新增 `points[]`（与 `point` 互斥、去重 `>1e-6 m`、共面 `≤1e-5 m`）与体积中性 `thread`（`major_diameter > diameter`、`depth ≤ hole.depth` XOR `through_thread: true`） |
| `cosmetic_thread` | Ext | 1.4 | `id`, `type`, `placement`, `face`, `designation`, `major_diameter`, `pitch`, `depth+start_face\|through` | `placement ∈ {external, internal}`；`face.kind="cylinder"`；盲螺纹必填 `depth` + `start_face(kind="plane")`；贯通 `through: true` 禁 `depth`；`ΔV = 0, ΔA = 0` |
| `shell` | Core | 1.0 | `id`, `type`, `thickness` | `thickness > 0`；`remove_faces` 为已解析非零面锚点 |
| `draft` | Core | 1.3 | `id`, `type`, `neutral_plane`, `pull_direction`, `angle`, `faces` | `neutral_plane` 在 `datum` 与 `faceAnchor(kind="plane")` 间互斥；`pull_direction` 单位向量；`angle ∈ (0, π/2)`，沿 `+pull_direction` 永远向内收窄 |
| `rib` | Core | 1.0 | `id`, `type`, `sketch`, `thickness` | **紧邻**前序 `sketch`；`1.3/1.4` 必填 `direction ∈ {normal_to_sketch, parallel_to_sketch}`，禁 `mode`/`flip_material`；`parallel_to_sketch` 必填面内 `material_direction`；`normal_to_sketch` 单侧（`side1`/`side2`）必填面内 `thickness_direction` |

### 1.3 扫掠 / 放样 / 阵列 / 镜像 / 布尔 / 移动（9 节点）

| 节点 | 等级 | 引入 | 必填字段 | 关键约束与注意事项 |
| --- | --- | --- | --- | --- |
| `sweep` | Ext | 1.0 | `id`, `type`, `sketch\|circular_diameter`, `path` | 不强制紧邻；`sketch != path`；`path` 可为 `sketch` / `sketch_3d` / `helix`；`v1.4.5`：非零 `twist_angle` 或非恒定 `twist_ctrl`/`orientation` 报 `GAP_UNSUPPORTED_SUBMODE` |
| `loft` | Ext | 1.0 | `id`, `type`, `profiles` | `profiles` 引用 `≥2` 个前序 `sketch`；MVP 限 2–6 个平行平面截面 |
| `linear_pattern` | Core | 1.0 | `id`, `type`, `feature\|bodies`, `direction`, `spacing`, `count` | `direction ∈ {x, y, z}`；`spacing > 0`；`count ≥ 2`；`flip=true` 报错 |
| `circular_pattern` | Core | 1.0 | `id`, `type`, `feature\|features\|bodies`, `axis`, `count`, `angle_deg` | **唯一度制例外**：`angle_deg ∈ (0, 360]`；`axis.datums` 含 2 个不同标准基准面 |
| `curve_pattern` | Ext | 1.0 | `id`, `type`, `curve`, `feature\|features\|bodies`, `count` | `curve` 引用前序 `sketch`/`sketch_3d`/`helix`；`count ≥ 2`；`v1.4.5`：`tangent_to_curve`/`align_to_curve`/`offset_curve`/`flip=true` 报 `GAP_UNSUPPORTED_SUBMODE` |
| `mirror` | Core | 1.0 | `id`, `type`, `plane`, `features\|bodies` | 平面为基准面或已解析平面面锚点 |
| `mirror_body` | Expanded / Ext | 1.0 | `id`, `type`, `plane`, `bodies` | `plane.datum ∈ {front, top, right}`；注意 `det=-1` 手性规则 |
| `combine` | Core | 1.0 | `id`, `type`, `main_body`, `tool_bodies` | `combine_type ∈ {add, subtract, common}`；工具体不可含 `main_body`；**前置工具体 `extrude` 必写 `merge_result: false`** |
| `move_copy_body` | Core / Ext | 1.0 | `id`, `type`, `bodies` | 纯平移为 Core；旋转（弧度）为 Ext |

### 1.4 钣金（4 节点）

| 节点 | 等级 | 引入 | 必填字段 | 关键约束与注意事项 |
| --- | --- | --- | --- | --- |
| `sheet_metal` | Ext | 1.0 | `id`, `type`, `sketch`, `thickness` | **紧邻**前序 `sketch`；`k_factor ∈ (0, 1)`；CATIA / FreeCAD 显式报 `GAP_NO_SHEET_METAL_GEOMETRY` |
| `sketched_bend` | Ext | 1.0 | `id`, `type`, `sketch`, `fixed` | **紧邻**前序 `sketch`；`fixed.near` 须为弯前固定面内非零点；CATIA / FreeCAD GAP |
| `edge_flange` | Ext | 1.0 | `id`, `type`, `edge\|edges`, `length\|frame+profile` | 强烈建议显式填写 `bend_position` 与 `length_type`；CATIA / FreeCAD GAP |
| `hem` | GAP-v1 | 1.0 | `id`, `type`, `edges` | 确定性编译器 fail-closed（`GAP_UNSUPPORTED_NODE_V1`） |

### 1.5 曲面与曲实转换（11 节点）

| 节点 | 等级 | 引入 | 必填字段 | 关键约束与注意事项 |
| --- | --- | --- | --- | --- |
| `surface_extrude` | Core | 1.0 | `id`, `type`, `sketch`, `depth` | **紧邻**前序 `sketch`；`depth > 0` |
| `surface_revolve` | Ext | 1.1 | `id`, `type`, `sketch`, `axis` | **紧邻**前序 `sketch`；`1.3/1.4` 必填非退化 2D `axis: {x1, y1, x2, y2}` |
| `surface_sweep` | Ext | 1.1 | `id`, `type`, `sketch`, `path` | 不强制紧邻；`sketch != path`；直线或共面圆弧/直线开放路径已三端标定 |
| `surface_loft` | Ext | 1.0 | `id`, `type`, `profiles` | `profiles` 引用 `≥2` 个前序 `sketch` |
| `surface_planar` | Core | 1.0 | `id`, `type`, `sketch` | 引用前序闭合平面 `sketch` |
| `surface_offset` | Ext | 1.1 | `id`, `type`, `surface`, `distance` | `1.3/1.4` 表示开放曲面片，`closed` 必须为 `false` |
| `surface_fill` | Ext | 1.1 | `id`, `type`, `boundaries` | 仅平面填充（矩形 XY 草图边界） |
| `knit_surface` | Core / Expanded | 1.0 | `id`, `type`, `surfaces` | 非空前序曲面节点列表；`knit_tolerance > 0` |
| `trim_surface` | Ext | 1.0 | `id`, `type`, `pick_points`, `trim_tool\|surface_bodies` | `mutual: true` 需 `≥2` 曲面；`1.4` 支持 `surface_bodies` + `trim_tool` + `keep_or_remove` 接续实体 |
| `thicken` | Core | 1.0 | `id`, `type`, `surface`, `thickness` | `side ∈ {side1, side2, both}`；**`both` 为每侧 `T`（总厚 `2T`）** |
| `surface_cut` | Ext | 1.2 | `id`, `type`, `surface` | 统一用 `side ∈ {positive, negative}`（`positive` 切 `+normal` 留 `-normal`）；禁 `flip`/`flip_side` |

### 1.6 装配（2 节点）

| 节点 | 等级 | 引入 | 必填字段 | 关键约束与注意事项 |
| --- | --- | --- | --- | --- |
| `component` | Core | 1.0 | `id`, `type`, `source`, `transform` | 必须全部排在 `mate` 之前；13 元组 `transform` 满足正交 `≤1e-5`、`det(R)=+1`、`scale=1.0` |
| `mate` | Core / Ext / GAP-v1 | 1.0 | `id`, `type`, `mate_type`, `sides` | 10 种枚举：`lock`/`concentric`/`coincident`/`distance`/`parallel`/`perpendicular`（Core）；`tangent`/`angle`（Ext）；`width`（近似/GAP）；`gear`（GAP-v1）；`distance`/`angle` 统一用 `value`；`concentric` 省略 `alignment` |

---

## 2. 常见 2D 草图图元（`sketch.profile[]`）

| `kind` | 关键字段（米制） | 说明 |
| --- | --- | --- |
| `rectangle` | `cx`, `cy`, `width`, `height` | 中心矩形 |
| `circle` | `cx`, `cy`, `diameter` | 推荐直接写 `diameter`（避免旧别名 `radius`） |
| `line` | `x1`, `y1`, `x2`, `y2` | 线段（端点不可重合） |
| `arc` | `cx`, `cy`, `x1`, `y1`, `x2`, `y2`, `dir` (`1` CCW / `-1` CW), `radius?`, `driving_radius?`, `lock_center?`, `lock_angles?` | `1.4` 可带 `radius`（与端点半径一致 `≤1e-6 m`）与 `driving_radius: true` |
| `arc_3point` | `x1`, `y1`, `xm`, `ym`, `x2`, `y2`, `driving_radius?`, `lock_center?`, `lock_angles?` | 三点不共线；`1.4` 可编辑圆弧路径必加 `driving_radius: true` |
| `slot` | `x1`, `y1`, `x2`, `y2`, `width` | 直腰孔（编译器展开为直线 + 圆弧） |
| `spline` | `points`（扁平偶数数组 `[x0, y0, x1, y1, ...]`）, `closed?` | `closed: true` 周期样条为 `1.4` 已标定近似 Ext |
| `ellipse` | `cx`, `cy`, `major`, `minor`, `angle?` | 椭圆（解析转换） |

---

## 3. 标准基准面右手系坐标架（Y-up）

| `ref.datum` | `xdir` | `ydir` | 法向 `n_d = xdir × ydir` |
| --- | --- | --- | --- |
| `front` | `[1, 0, 0]` | `[0, 1, 0]` | `[0, 0, 1]`（`+Z`） |
| `top` | `[1, 0, 0]` | `[0, 0, -1]` | `[0, 1, 0]`（`+Y`） |
| `right` | `[0, 0, -1]` | `[0, 1, 0]` | `[1, 0, 0]`（`+X`） |

---

## 4. Phase 8 二维草图设计意图层速查（`sketch_mode: "hybrid"`）

| 字段 | 枚举 / 结构 | 说明 |
| --- | --- | --- |
| `profile[i].eid` | `^[a-z][a-z0-9_]{0,27}$` | 图内唯一稳定标识（如 `"e1"`）；锚点引用 `{"eid": "e1", "point": role}` 或 `{"eid": "@origin", "point": "center"}` |
| `point` 角色（9 种） | `whole`, `start`, `end`, `center`, `mid`, `left_tangent`, `right_tangent`, `top_tangent`, `bottom_tangent` | 精确子点角色；无法表达的 `virtual_sharp` / 外部投影须显式丢弃并计入 `dropped_external_relations` |
| `constraints[]`（15 类） | `coincident`, `tangent`, `horizontal`, `vertical`, `parallel`, `perpendicular`, `equal_length`, `equal_radius`, `equal`, `concentric`, `collinear`, `midpoint`, `point_on`, `symmetric`, `fix` | 一致性容差：`1e-5 m` / `1e-4 rad`；禁伪造 `fix` |
| `dimensions[]`（8 类） | `length`, `radius`, `diameter`, `distance`, `horizontal_distance`, `vertical_distance`, `line_distance`, `angle` | 必填正有限 `value` + `unit: "m" \| "rad"`；推荐写 `driving: true` 与可读 `name` 供 L4 `dimensions[i].value` 定位 |
| `intent_summary` | `source_is_fully_defined`, `source_constraint_count`, `source_dimension_count`, `exported_constraint_count`, `exported_dimension_count`, `dropped_external_relations`, `dropped_drift_constraints`, `dropped_drift_dimensions` | 防静默丢意图对账表；漏账触发 `SKETCH_INTENT_UNEXPORTED` |
