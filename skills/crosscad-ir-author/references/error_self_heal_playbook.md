# CrossCAD-IR 1.4 校验码与 GAP 离线自愈修复手册

本手册完整覆盖 [`crosscad_ir/validate.py`](../../../crosscad_ir/validate.py) 可能发出的全部 **27 个校验码**（含 `v1.4.4` 防漏护栏及 `v1.4.5` 新增的 `ORIGIN_ANCHOR_AMBIGUOUS`）、高频 `CROSSCAD_PROFILE_INVALID` 子模式，以及 [`codes/codes.json`](../../../codes/codes.json) 中常见的编译/运行期 GAP 码。

> **修复原则**：一次性读取 `errors[]` / `gaps[]` 全量列表，按表逐条修正后再重跑 `self_heal_check.py` 或 `crosscad-ir validate --profile 1.4`。仅在迁移旧版 IR 时显式执行 `normalize`。

---

## 1. 全部 27 个校验器发出码（零遗漏）

| 错误/GAP 码 | 级别 | 触发条件 | 确定性修复动作 | 可 `normalize` |
| --- | --- | --- | --- | --- |
| `ANCHOR_UNRESOLVED` | GAP | 节点或锚点显式标注 `anchor_unresolved: true` | 回到源端重新采样真实非零几何锚点（`near`/`dir`/`radius`），仅在确认已解析后移除该标志 | 否 |
| `CHIRAL_MIRROR_TRANSFORM` | Error | `component.transform` 旋转矩阵 `det(R) ≈ -1`（手性镜像） | **严禁改符号凑 `+1`**；为镜像件单独建模为独立零件文件后再装配引用 | 否 |
| `COMPONENT_AFTER_MATE` | Error | 装配图中某个 `component` 节点出现在 `mate` 节点之后 | 重排 `nodes[]`：所有 `component` 必须位于所有 `mate` 之前 | 否 |
| `CROSSCAD_PROFILE_INVALID` | Error | 违反 Profile 语义规则或 JSON Schema 结构约束（详见 §2 子模式） | 按报错 `path` 与 `message` 精确修正字段名、互斥条件、数值或向量关系 | 视子项 |
| `EXTENSION_UNDECLARED` | Error | 在顶层或节点 `extensions` / `extensions_required` 中使用了未登记的命名空间 | 在顶层 `extensions_used[]` 中补齐对应小写命名空间（`^[a-z][a-z0-9_]{1,31}$`） | 否 |
| `FAKE_ZERO_ANCHOR` | Error | 锚点 `near`（或 `region_anchors[].center`）为 `[0, 0, 0]` 且未标 `origin_anchor_verified: true` | 采样实体上真实非原点坐标；若确为原点基准面/验证原点锚点，显式加 `"origin_anchor_verified": true` | 否 |
| `FORWARD_OR_UNKNOWN_REF` | Error | 节点引用（`sketch`/`path`/`surface`/`feature`/`bodies` 等）指向不存在或位于其后的节点 | 修正拼写错误或将被引用节点前移至引用节点之前 | 否 |
| `FRAME_NOT_ORTHONORMAL` | Error | `sketch.frame` 的 `xdir`/`ydir` 非有限三维向量、非单位长或不正交（tol `1e-6`） | 重新归一化 `xdir`，并对 `ydir` 做 Gram-Schmidt 正交化与归一化 | 否 |
| `INVALID_ENUM` | Error | 枚举字段值不在允许集合内（如 `operation`、`side`、`direction`、`placement`） | 替换为报错信息或节点速查表列出的合法枚举值 | 视子项 |
| `INVALID_NODE_ID` | Error | 节点 `id` 重复或不匹配 `^[a-z][a-z0-9_]{0,27}$` | 改为唯一小写 ASCII 标识符（字母开头、仅含 `a-z0-9_`、长度 ≤ 28） | 否 |
| `INVALID_NUMBER` | Error | 期望有限正数或有限数值的字段出现 `NaN`/`Inf`/负数/非数值 | 替换为米制/弧度制有限合法数值 | 否 |
| `IR_SCHEMA_VERSION_REMOVED` | Error | 使用已废弃私有协议（如 `creo-ir/1.0`） | 重写/迁移为 `"schema_version": "crosscad-ir/1.4"` | 否 |
| `MISSING_EXTRUDE_DIRECTION_BASIS` | Error | Profile `≥ 1.2` 缺顶层 `extrude_direction_basis` | 显式添加 `"extrude_direction_basis": "sketch_frame"`（旧 SW 1.0/1.1 历史兼容才用 `canonical_datum`） | 是（有 `source_cad`） |
| `MISSING_SKETCH_FRAME` | Error | `sketch` 节点缺失 `frame` 对象 | 补全显式右手系 `frame: {"origin": [...], "xdir": [...], "ydir": [...]}` | 否 |
| `MIXED_VOCABULARY` | Error | 同一张图混用零件节点与装配节点（`component`/`mate`） | 拆分为独立零件 `.ir.json` 与装配 `.ir.json`（用 `crosscad-package/1` 目录组织） | 否 |
| `SKETCH_NOT_PRECEDING` | Error | 8 类紧邻草图消费节点（`extrude`/`revolve`/`rib`/`helix`/`sheet_metal`/`sketched_bend`/`surface_extrude`/`surface_revolve`）未紧跟所引用 `sketch` | 调整节点顺序，使 `sketch` 紧邻位于消费节点前一位（`idx - 1`） | 否 |
| `SKETCH_INTENT_DRIFT` | Error | 草图 `constraints[]` / `dimensions[]` 与求解后的 `profile[]` 几何坐标偏差超 `1e-5 m` 或 `1e-4 rad` | 修正 `profile` 坐标（推荐源端 `R9` 精度）或在导出前剔除失配约束/尺寸并记入 `intent_summary` | 否 |
| `SKETCH_INTENT_UNEXPORTED` | Warning | `sketch.intent_summary` 报告源草图有约束/尺寸，但导出为空/缺额且未记录漂移或外部引用丢弃 | 补导 `constraints[]` / `dimensions[]`，或如实登记 `dropped_external_relations` / `dropped_drift_*` | 否 |
| `TOPOLOGY_INDEX_IN_EXCHANGE` | Error | Layer 1 节点、`region_anchors` 或锚点包含禁用拓扑选择器（`face_index`/`edge_index`/`edge_indices`/`edge_conditions`/`select_all_edges`/`region_index`/`region_indices`/`loop_index`/`contour_index`/`segment_index`/`segment_id`/`edge_id`）或 Layer-0 私有键（`loops`/`owner_feature`/`curve_id`/`skseg:*`） | 删除全部拓扑索引与 Layer-0 字段，改用 `{kind, near, dir?, length?, radius?}` 几何锚点或纯净 2D `point_2d` | 否 |
| `THICKEN_SIDE_OMITTED` | Warning | `thicken` 省略显式 `side`（Creo 默取 `both=2T`，SW/CATIA/FreeCAD 默取 `side1=T`） | 显式声明 `"side": "side1" \| "side2" \| "both"`；`normalize` 不会代猜 | 否 |
| `TRANSFORM_NOT_ORTHONORMAL` | Error | `component.transform` 不是 13 元组、旋转阵非正交（`>1e-5`）、`det(R) != +1` 或 `scale != 1.0` | 修复行优先 3×3 正交旋转阵并确保 `transform[12] == 1.0` | 否 |
| `GAP_UNSUPPORTED_SUBMODE` | GAP | 节点使用跨内核未标定子模式（如 `extrude.flip_side_to_cut=true`、`sweep.twist_angle != 0`/`twist_ctrl`、`curve_pattern.tangent_to_curve/offset_curve/flip=true`、非默认 `revolve_type`） | 拆解特征或保留显式 GAP，严禁静默剥离或反向切除 | 否 |
| `ORIGIN_ANCHOR_AMBIGUOUS` | Warning | 装配 `mate` 的局部原点 `[0,0,0]` 平面锚点（`kind="plane"`）仅靠 `origin_anchor_verified: true` 放行，在多共面场景可能歧义 | 重新采样配合面上的非原点内点，或对基准面改标 `kind="datum_plane"` + 单位 `dir` | 否 |
| `UNCALIBRATED_EXTRUDE_SUBMODE` | Warning | `extrude` 携带未全核标定的 `region_anchors`、`draft_angle` + `draft_outward` 或 `thin=true` | 不支持该子模式的目标编译器须 Fail-Closed 报 `GAP_UNSUPPORTED_SUBMODE` | 否 |
| `UNDECLARED_VENDOR_FIELD` | Error/Warning | 根级（Error，直接拒收）或节点级（Warning；`export-verify` 默认 `strict_fields=True` 阻断）出现非标准字段 | 删除私货字段，或移入 `extensions.<cad>` 并在顶层 `extensions_used[]` 登记 | 否 |
| `UNKNOWN_NODE_TYPE` | Error | 节点 `type` 不在目标 Profile 注册表内（或低版本用了高版本节点如 `1.3` 用 `cosmetic_thread`） | 删除非 Layer 1 节点，或升级至 `"crosscad-ir/1.4"` | 否 |
| `UNSUPPORTED_SCHEMA_VERSION` | Error | 顶层 `schema_version` 不在允许白名单内 | 设为 `"crosscad-ir/1.4"`（`0.8.0-draft` 可先 normalize） | 仅别名 |

---

## 2. 高频 `CROSSCAD_PROFILE_INVALID` 子模式速查

| 子模式关键词 | 根因 | 修复方案 | 可 `normalize` |
| --- | --- | --- | --- |
| `extrude` + `end_condition` | `1.3/1.4` 禁用旧别名 `end_condition` | 改为规范字段 `"end"`（删除 `end_condition`） | 是 |
| `surface_cut` + `flip` / `flip_side` | Layer 1 禁用 `flip` / `flip_side` | 改为 `"side": "positive" \| "negative"` | 是（单义时） |
| `var_fillet` + `radii` / 混用 | 禁用 `radii`；禁止混用 `control_points` 与 `start_radius`+`end_radius` | 保留其一，删去冲突字段 | 部分 |
| `rib` + `mode` / `flip_material` / 向量缺失 | `1.3/1.4` 禁用旧键；缺方向单位向量 | 改写为 `direction` + 面内单位 `material_direction` 或 `thickness_direction` | 部分 |
| `surface_offset` + `closed` | `1.3/1.4` 开放曲面片不允许 `closed: true` | 改为 `"closed": false` 或省略 | 否 |
| `surface_offset` + `reverse` | `1.3/1.4` 禁用旧别名 `reverse`；冲突布尔值直接拒收 | 统一使用规范布尔键 `"reversed"`（无冲突时可 normalize） | 是（单义时） |
| `surface_revolve` + `axis` | `1.3/1.4` 必填非退化 2D `axis` | 补充 `axis: {x1, y1, x2, y2}` 且两点不重合 | 否 |
| `hole.thread` | `major_diameter ≤ diameter`、`depth > hole.depth`、或混用 `through_thread` 与 `depth` | 核对底孔径 < 螺纹大径；盲螺纹 `0 < depth ≤ hole.depth`，通孔 `through: true` + `through_thread: true`（删 `depth`） | 否 |
| `hole.points` | 与 `point` 混用、重复点（`≤1e-6 m`）、或与 `axis` 不共面垂直（`>1e-5 m`） | 删去 `point`；去重并确保所有孔口中心在同一垂面上 | 否 |
| `cosmetic_thread.start_face` | 盲螺纹缺 `start_face(kind="plane")` 或贯通 `through: true` 仍带 `depth` | 盲螺纹补齐平面起始面锚点；贯通模式删 `depth` | 否 |
| `sketch.ref.attach` | 与 `datum`/`face`/`plane` 混用；`curve_normal` 带 `normal_offset`；或初始 `frame` 偏离曲线 `>1e-5 m` / 法向偏离 `>1e-4` | 删冲突键；按 `P(at)`、`±tangent(at)` 重新精确计算初始 `frame` 快照 | 否 |
| `arc.radius` / `driving_radius` | 仅 `1.4` 的 `arc`/`arc_3point` 可用；`arc.radius` 与端点距圆心不一致 | 升至 `1.4` 并用精确 `math.hypot` 重算一致半径 | 否 |

---

## 3. 常见编译/运行期 GAP 与自愈提醒

| 码 | 阶段 | 含义与建议动作 |
| --- | --- | --- |
| `GAP_NO_SHEET_METAL_GEOMETRY` | 编译（L2/L3） | CATIA V5 与 FreeCAD 无原生钣金折弯/法兰 API：不要用普通拉伸冒充，明确保留 GAP，或对跨四端通用件改用实体方案 |
| `GAP_EXT_PRECONDITION_FAILED` | 编译（L2/L3） | 扩展节点超出某端支持子集（如 `surface_revolve` 在 FreeCAD、非共面三维扫掠、`loft`/`surface_loft`/`surface_fill` 未标定的 G1/G2 连续性请求等）：拆解特征或明确上报 GAP，严禁静默降级 |
| `GAP_UNSUPPORTED_NODE_V1` | 编译（L2/L3） | 节点超出确定性编译器子集（如 `hem`）：fail-closed 保留 GAP |
| `ZERO_MATERIAL` | 实机（L3/L4） | 拉伸增料体积增量为 0：核对 `extrude_direction_basis`、`reversed` 与 `sketch.frame` 法向 |
| `PATTERN_DIRECTION_MISMATCH` | 实机（L3/L4） | 阵列包围盒/质心漂移方向与预期不符：核对目标端阵列方向映射 |
