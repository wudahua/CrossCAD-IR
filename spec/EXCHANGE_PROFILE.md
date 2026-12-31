> **Canonical Source**: Migrated from `wudahua/MCP_CREO_MechDog/docs/interop/MECHDOG_EXCHANGE_PROFILE.md` (MIT, clean-room) to `wudahua/CrossCAD-IR/spec/EXCHANGE_PROFILE.md` on 2026-12-26. For updated Layer 0/1 separation, `extrude_direction_basis` (SW-08 live findings), and `extensions_used/required`, also see `spec/LAYERS.md`, `spec/UNITS_AND_FRAMES.md`, and `spec/EXTENSIONS.md`.

﻿# MechDog 交换 Profile 规范（MECHDOG_EXCHANGE_PROFILE）

> **Copyright (c) 2026 MechDog Project Contributors**  
> **License**: MIT  
> **Profile Version**: `1.3.0`（frozen，向后兼容 `1.0.0` / `1.1.0` / `1.2.0`）｜ **`1.4.0`（draft，RFC-003 Stage 2）**
> **Accepted IR `schema_version` Allowlist**: `{"0.8.0-mechdog-draft", "crosscad-ir/1.0", "crosscad-ir/1.1", "crosscad-ir/1.2", "crosscad-ir/1.3", "crosscad-ir/1.4"}`
> **Status**: `1.3.0` `frozen`（随 `v1.3.0` 正式冻结，SW / CATIA / Creo 三端 Stage 3 实机证据齐备）。跨端实测范围见[能力矩阵](../matrix/matrix.md)。

---

## 1. 范围、版权声明与失败关闭原则

### 1.1 文档定位

本规范定义「SolidWorks ↔ Creo 双向特征级互转」的公共数据契约约束。它不另起新格式名称，而是直接以米/弧度特征图（Feature Graph IR）的公开互操作语义为基础，追加跨软件交换所需的严格约束（称为 **MechDog 交换 profile**），用于解决以下三类问题：

1. **收紧可选字段**：将单一 CAD 内可省的草图局部坐标系、版本字段等收紧为跨内核必填项。
2. **锁定几何语义**：明确长度、角度、右手坐标系、装配变换矩阵、草图图元参数、循环阵列角度等唯一口径。
3. **统一失败行为**：明确版本白名单、锚点有效性、引用闭合以及 GAP 错误码。

### 1.2 许可证隔离（G9）

本规范完全基于互操作数据语义独立撰写，自有版权并按 **MIT** 许可发布。任何实现本规范的校验器或编译器（例如 MIT 许可的 Creo 侧编译器）：

- **严禁**复制、改写或逐字搬运 AGPL-3.0 仓库的源码、注释、校验报错文本或 JSON Schema 文件。
- 跨仓库一致性通过公共契约样例集验证：同一批样例 JSON 在隔离进程中分别通过源端校验器与本规范校验器。

### 1.3 失败关闭与全量诊断（Fail-Closed, G7）

实现本规范的校验器必须遵守：

- **单遍全量收集**：不得在遇到第一个错误时立即中止；必须遍历完整文档和全部节点，一次性收集全部结构错误（`error`）、警告（`warning`）与能力缺口（`gap`）。
- **整件拒收**：存在任一 `error` 或 `gap` 时，整份图拒收，**零 CAD 调用**，禁止跳过缺口节点继续建模或保存半成品。
- **不猜参数**：校验器与编译器不得为提高通过率而静默猜测缺失坐标、缺失半径、缺失基准或方向符号。

---

## 2. 根对象与版本治理（D16）

### 2.1 根对象必填与可选字段

| 字段 | 必填 | 约束 | 违例错误码 |
| --- | --- | --- | --- |
| `schema_version` | 是 | 非空字符串，允许 `{"0.8.0-mechdog-draft", "crosscad-ir/1.0", "crosscad-ir/1.1", "crosscad-ir/1.2", "crosscad-ir/1.3", "crosscad-ir/1.4"}` | `MISSING_SCHEMA_VERSION` / `UNSUPPORTED_SCHEMA_VERSION` |
| `units` | 是 | 恒为字符串 `"meters"` | `INVALID_UNITS` |
| `nodes` | 是 | 非空数组，按特征树顺序排列（顺序即建模时序） | `MISSING_OR_EMPTY_NODES` |
| `require_sketch_frame` | 否 | 无论根对象是否填写或填何值，本 profile 下恒视为 `true` | — |
| `profile_version` | 否 | 与 `schema_version` 对应，1.2 使用 `1.2.0`，1.3 使用 `1.3.0` | `INVALID_PROFILE_VERSION` |
| `extrude_direction_basis` | ≥1.2 必填 | 推荐 `sketch_frame`，也允许 `canonical_datum` | `MISSING_EXTRUDE_DIRECTION_BASIS` / `INVALID_ENUM` |
| `auto_generated` | 否 | 审计字段（布尔），原样透传 | — |
| `status` | 否 | 审计字段（如 `"verified"` / `"unverified"` / `"partial_graph"`）。`"unverified"` 允许执行，最终结论仅看几何对比；若含任一 `approximated` 节点，结论最高只能封顶为 `approximated_geometry` | — |
| `material` | 否 | 仅零件图允许：`{"name": <非空字符串>, "library"?: <字符串>}`；装配图出现时拒收 | `INVALID_MATERIAL` / `MATERIAL_IN_ASSEMBLY` |
| `prefer_plane` | 否 | 布尔值，若存在则必须为 `bool` | `INVALID_FIELD_TYPE` |

### 2.2 词表隔离与装配节点顺序

[Profile 1.2](../profiles/profile-1.2.0.json)（frozen）共 38 种节点，[Profile 1.3](../profiles/profile-1.3.0.json)（frozen）扩充至 **39 种节点**，[Profile 1.4](../profiles/profile-1.4.0.json)（frozen，RFC-003）扩充至 **40 种节点**（1.0 和 1.1 分别保留 32 和 36 种），分为两个互斥词表。

- **零件词表（1.2 为 36 种，1.3 为 37 种，1.4 为 38 种）**：`box`, `sketch`, `sketch_3d`, `helix`, `extrude`, `revolve`, `sweep`, `rib`, `hole`, `fillet`, `chamfer`, `shell`, `loft`, `linear_pattern`, `circular_pattern`, `curve_pattern`, `sheet_metal`, `sketched_bend`, `mirror`, `edge_flange`, `hem`, `surface_extrude`, `surface_loft`, `surface_planar`, `knit_surface`, `thicken`, `mirror_body`, `combine`, `trim_surface`, `move_copy_body`，另有 1.1 起可用的 `surface_revolve`, `surface_sweep`, `surface_offset`, `surface_fill`，1.2 新增 `surface_cut` 和 `var_fillet`，1.3（frozen）新增独立拔模 `draft`，1.4（frozen）新增装饰螺纹 `cosmetic_thread`。
- **装配词表（2 种）**：`component`, `mate`。

硬约束：

1. 同一张图中不得混用零件词表与装配词表节点（`MIXED_VOCABULARY`）。装配体通过 `component` 引用独立零件文件或子装配件，不得内联混入零件特征。
2. 装配图中所有 `component` 节点必须排在所有 `mate` 节点之前（`COMPONENT_AFTER_MATE`）。

### 2.2.1 Profile 1.2 零件扩展（Pre-03，A 类）

两个节点都要求 `id` 和 `type`，长度和坐标均以米表示。见[组合样例](../conformance/valid/core/surface_cut_var_fillet.json)。

- `surface_cut` 用曲面切除实体的一侧。`surface` 必须指向先前的 `surface_extrude`、`surface_loft`、`surface_planar`、`knit_surface`、`trim_surface`、`surface_revolve`、`surface_sweep`、`surface_offset` 或 `surface_fill`。自引用、前向引用和未知引用报 `FORWARD_OR_UNKNOWN_REF`，引用非曲面报 `CROSSCAD_PROFILE_INVALID`。
  - **方向字段唯一规范**：Layer 1 **只允许** `side ∈ {"positive", "negative"}`（可选，默认 `"positive"`，表示**切除**曲面默认法向 `+normal` 一侧、**保留** `-normal` 一侧；`"negative"` 表示切除 `-normal` 一侧、保留 `+normal` 一侧 —— 与官方组合样例及 Creo 10 / CATIA V5 / SolidWorks 2026 实机行为一致，详见 [Issue #11](https://github.com/wudahua/CrossCAD-IR/issues/11)）；**禁止** `flip_side`、`flip` 及别名 `"flip"` / `"side1"` / `"side2"`（报错 `CROSSCAD_PROFILE_INVALID` / `INVALID_ENUM`）。映射约定：
    - **Creo 10（已实机验证）**：直接透传 `side`（`PRO_FEAT_CUT` + `PRO_SOLIDIFY_SIDE_ONE` / `PRO_SOLIDIFY_SIDE_TWO`）。
    - **CATIA V5-6R2020 B30 SP0（已实机标定，`MCP_CATIA_MechDog v1.1.0`）**：当切面草图法向与 CATIA 基准面同向时，`side="positive" → keep="back"`（`iSplitSide=1`，保留 `-normal`）、`side="negative" → keep="front"`（`iSplitSide=0`，保留 `+normal`）；法向相反时自动翻转 `keep`。
    - **SolidWorks 2026 SP0.0（已实机标定，`34.0.0.5070`）**：当切面法向与 `+Z` 同向时，`InsertCutSurface(flip=true)` 切除 `+Z` 侧并保留 `z∈[0, 0.015]`（对应 `side="positive"`），`flip=false` 切除 `-Z` 侧并保留 `z∈[0.015, 0.020]`（对应 `side="negative"`）；因此规范映射为 `flip = (side == "positive")`（切面法向反向时自动取反）。
    - 历史方言或 SW `flip` 可先经 `crosscad-ir normalize` 转换（规则 `surface_cut.direction_to_side`；多字段互相矛盾时拒绝改写）。
  - `mirror_body` 和 `move_copy_body` 可能输出实体或片体，仅凭节点类型无法确定结果是曲面，因此暂不允许作为 `surface_cut.surface` 的引用目标。
- `var_fillet` 沿边改变圆角半径（**选项 A 冻结契约**）：
  - **`edges` 必填且非空**，每项须以三维 `near` 几何锚点定位。禁止任何拓扑下标（含 `edge_index`），未经 `origin_anchor_verified=true` 确认的零锚点报 `FAKE_ZERO_ANCHOR`。
  - 半径定义采用 **`oneOf` 严格互斥**（只能二选一，禁止混用）：① `control_points` 数组（≥2 项，每项须含正数 `radius`，并在闭区间 `[0, 1]` 的 `ratio` 与三维坐标 `point` 中恰选一项定位）；② 正数 `start_radius` + `end_radius`。
  - **禁止 `radii` 字段**（避免与 SW Layer 0 的 `float[]` 产生同名类型冲突）。SW 的 2 元素 `radii: [r0, r1]` 与 Creo 草案对象数组可先经 `crosscad-ir normalize` 透明转为 `control_points`（规则 `var_fillet.radii_to_control_points`；>2 元素纯浮点数组不猜中间 `ratio`，保留报错）。
  - **跨内核 `ratio` 边向约定**：Parasolid / Granite / CGM 对同一条边的内部 `StartVertex → EndVertex` 拓扑方向未必一致（SW 2026 SP0.0 实测 `surface_cut_var_fillet.json` 边 `[0.04, 0.03, 0..0.015]` 相对 Creo 10 / CATIA B30 反向，互换端点半径后 `COG_z = 0.007499802 m`，与 Creo 10 / CATIA B30 4 项几何指标差均 `< 1.9e-6`）。规范规定：对任意非闭合边，`ratio=0 → ratio=1` 统一按两端点世界坐标字典序 `(x, y, z)` 升序定义（容差 `1e-9 m`）；若目标内核原生边起终点为降序，执行端须将 `ratio` 映射为 `1 - ratio`（等价地互换 `start_radius` / `end_radius`）。跨内核交换且对锥度方向敏感时，优先推荐使用 3D `control_points[].point` 显式锚定半径位置。

### 2.2.2 Profile 1.3 正式扩展与语义收口（[RFC-001](rfc/RFC-001-profile-1.3.md)，A 类，frozen）

以下规则适用于 `schema_version = "crosscad-ir/1.3"`（所有 1.0–1.2 既有文档保持完全向后兼容）：

- **新增核心节点 `draft`（独立中性面拔模）**：
  - 必填字段：`neutral_plane`（`{"datum": "front"|"top"|"right", "offset"?: number}` 或平面面锚点 `{"kind": "plane", "near": [x,y,z], ...}`，禁止混写）、`pull_direction`（零件世界系单位向量，`|norm - 1| <= 1e-6`）、`angle`（严格正弧度 `0 < angle < pi/2`）、`faces`（非空面锚点数组，禁用拓扑下标）。
  - **物理脱模不变量（三方一致）**：沿 `+pull_direction` 离开 `neutral_plane` 时，正拔模角始终向实体内部收缩（横截面递减）；反向统一通过取反 `pull_direction` 表达（旧负角可经 `crosscad-ir normalize` 透明折算）。
  - 边界映射：SW `reverse = (dot(pull_direction, n_neutral) < 0)`；CATIA `AddNewDraft` 拒收基准面，消费端须反查共面实体面（找不到时显式报 `GAP_EXT_PRECONDITION_FAILED`）；Creo `PRO_FEAT_DRAFT` 默认沿 `PRO_DIRECTION_FLIP_ALONG` 外扩，消费端按 `flip = (dot(pull_direction, n_pull_ref) > 0)` 翻转对齐。
- **加强筋 `rib` 显式双模式与世界系向量**：
  - `1.3` 必填 `direction ∈ {"normal_to_sketch", "parallel_to_sketch"}`，禁用厂商私有 `"mode"` 与未消歧 `"flip_material"`（`normalize --target 1.3` 可透明推断/折算旧 `1.x` 竖筋）。
  - `thickness_side ∈ {"both", "side1", "side2"}`（缺省 `"both"`，不得与 `symmetric: true` 冲突）。
  - `parallel_to_sketch`（斜筋）：必填草图面内单位向量 `material_direction`（`|dot(v, n_sk)| <= 1e-4`）指向实体长肉侧；单侧厚固定按 `side1 = +sketch_normal`、`side2 = -sketch_normal` 定义（独立于草图画线起终点方向）。
  - `normal_to_sketch`（竖筋）：可选 `material_direction` 共线于 `±sketch_normal`（缺省 `-sketch_normal`）；当 `thickness_side ∈ {"side1", "side2"}` 时必填草图面内单位向量 `thickness_direction`（`|dot(v, n_sk)| <= 1e-4`），且 **`thickness_direction` 始终直接指向实际增厚侧，不因 `thickness_side` 写作 `"side1"` 或 `"side2"` 而二次取反**（单侧厚推荐统一写作 `"side1"`）。
- **钣金与曲面 `C1` 参数消歧**：
  - `edge_flange` 新增可选 `bend_position ∈ {"material_inside", "material_outside", "bend_outside"}` 与 `length_type ∈ {"outer_virtual_sharp", "inner_virtual_sharp", "tangent_bend"}`：在 `80×50×2, R=2, 90°, L=25` 样件上，`"material_inside"` 折边外侧面齐平原边界（总长 `80 mm`、`10,171.2389 mm³`）、`"material_outside"` 折边内侧面齐平原边界（总长 `82 mm`、`10,371.2389 mm³`）、`"bend_outside"` 折弯起始切线在原边界外侧（总长 `84 mm`、`10,571.2389 mm³`）。`edge_flange` / `sketched_bend` 定位于 SW ↔ Creo 双端 C1（CATIA V5 COM 无对应创建 API，显式报 GAP）。
  - `surface_offset` 在 `1.3` / `1.4` 下明确为开放偏移片体（可选 `closed` 必须为 `false`，禁止静默输出封闭 6 面加厚盒）。**方向字段唯一规范键为 `reversed`（布尔）**：禁止使用旧别名 `reverse`（历史 `1.1/1.2` 仅发告警，可通过 `crosscad-ir normalize` 规则 `surface_offset.reverse_to_reversed` 透明归一；`reversed` 与 `reverse` 同时存在且布尔值冲突时一律 Fail-Closed 拒收）。
  - **跨端 `G1`/`G2` 连续性 Fail-Closed 守卫**：`loft` / `surface_loft` / `surface_fill` 若携带未标定的非平凡连续性请求（`continuity` / `start_continuity` / `end_continuity` / `boundary_continuity` / `tangency` 等，非 `none`/`free`/`g0`/`position`），校验器直接上报 `GAP_EXT_PRECONDITION_FAILED`；各适配器严禁将 `G2`/`curvature` 静默降级为 `G1`/`tangent` 后仍报成功。

### 2.2.3 Profile 1.3 契约表勘误与历史冻结表差异说明

为严格遵守“已冻结的 `profiles/profile-1.{0,1,2}.0.json` 与既有 `conformance/` 夹具只读不动”的治理红线，以下经审计确认的 Profile 契约表与 Schema/校验器对齐勘误仅落地于 [`profiles/profile-1.3.0.json`](../profiles/profile-1.3.0.json)（随 `v1.3.0` 正式冻结）以及 `1.3` 门控的 Schema/校验器规则，不回写已冻结的历史文件：

1. **`revolve.operation` 补列必填**：`crosscad-ir.schema.json` 自 `1.0` 起已将 `revolve.operation ∈ {"boss", "cut"}` 设为必填，但冻结的 `1.0–1.2` Profile 表漏列；`1.3.0` 已补齐 `"operation"` 至 `required_fields` 与 `preconditions`。
2. **`fillet` / `chamfer` 清理禁用拓扑键**：`validate.py` 与 `crosscad-ir.schema.json` 自 `1.0` 起即在 Layer 1 严禁 `edge_indices`、`edge_conditions`、`select_all_edges`（报 `TOPOLOGY_INDEX_IN_EXCHANGE`）；`1.3.0` 已将 `fillet` 的 `required_fields` 修正为 `edges|face_sets`、将 `chamfer` 修正为 `edges`，仅保留几何锚点写法。
3. **`surface_revolve.axis` 分版本强制**：冻结的 `1.1` 正例夹具 [`conformance/valid/core/surface_1_1_revolve.json`](../conformance/valid/core/surface_1_1_revolve.json) 历史上省略了 `axis`（L0 保持通过，Creo L2 报 `GAP_EXT_PRECONDITION_FAILED`）；为避免破坏冻结夹具与 `1.1`/`1.2` 向后兼容，`schema/crosscad-ir.schema.json` 与 `validate.py` 仅在 `crosscad-ir/1.3` 下强制要求显式非退化 2D `axis: {x1, y1, x2, y2}`（所有版本若提供了 `axis` 均校验其四坐标有限且端点不重合）。
4. **`thicken` D6 注释同步**：删除历史“待双端标定”残留文字，改为引用 §3.6 已标定的 `side="both"` 两侧各 `T`（总厚 `2T`）映射口径。
5. **`mate` 按配合类型分档**：保留 `1.0–1.2` 历史 `GAP-v1` 说明，在 `1.3.0` 中按三端 `final_reload` 实测分档列出已验证的 8 类配合（Core 6 类：`lock`/`concentric`/`coincident`/`distance`/`parallel`/`perpendicular`；Ext 2 类：`tangent`/`angle`，详见 [`MATE_MAPPING.md`](MATE_MAPPING.md)），同时明确 `width` 为近似/GAP、`gear` 仍为 `GAP-v1`，避免整类笼统升格。
6. **`extrude.end` / `end_condition` 与 `anchor_unresolved` 校验收口**：`extrude` 的规范终止条件键为 `end`；为兼容既有 `1.0–1.2` SW 交接包，`end_condition` 在 `1.0–1.2` 保留但强制执行枚举校验、**双键异值冲突即拒收**（`CROSSCAD_PROFILE_INVALID`），并可通过 `crosscad-ir normalize`（规则 `extrude.end_condition_to_end`）透明归一；`crosscad-ir/1.3` 下禁用 `end_condition`。同时按 §5.3–§5.4 补齐**节点顶层** `anchor_unresolved: true` 以及 `remove_faces[]`、`face_sets[][]`、`region_anchors[]`、`up_to.face`、`ref.face`、`plane.face`、`sides[].anchor` 全部嵌套锚点路径的 `ANCHOR_UNRESOLVED` 检查。

### 2.2.4 Profile 1.4 正式扩展与关联挂靠（[RFC-003](rfc/RFC-003-profile-1.4.md)，A 类，frozen）

以下规则适用于 `schema_version = "crosscad-ir/1.4"`（同时完整继承 `1.3` 全部严格规则，且所有 `1.0–1.3` 既有文档保持完全向后兼容）：

- **`P0-A2` 装饰螺纹与螺纹孔元数据（零体积/面积扰动 `ΔV=0, ΔA=0`）**：
  - `hole.thread`（内联可选对象）：`hole.diameter` 保持物理底孔直径；必填 `designation`、`major_diameter > hole.diameter`、`pitch > 0`，且 `through_thread: true`（仅限贯通孔）与 `depth`（盲孔须 `<= hole.depth`）严格互斥。CATIA V5 B30 普通光孔须显式重置 `Hole.ThreadingMode = 1`。
  - 新增第 40 号节点 `cosmetic_thread`（`Ext` 档）：必填 `placement ∈ {"external","internal"}`、圆柱面锚点 `face`（`kind: "cylinder"`）、`designation`、`major_diameter > 0`、`pitch > 0`，以及 `through: true` 与 `depth > 0` + 平面起始端锚点 **`start_face`（`kind: "plane"`，3/3 评审收敛为盲深 L0 必填）** 互斥；CATIA B30 外螺纹原生接口为 `ShapeFactory.AddNewThreadWithRef(iLateralFace, iLimitFace)`。
- **`P0-A5` 圆弧驱动半径、下游草图关联挂靠与自由曲面升格**：
  - `arc` / `arc_3point` 可选 `driving_radius: true`（`lock_center`/`lock_angles` 缺省 `true`；`arc` 可选 `radius` 核验误差 `<= 1e-6 m`），要求 L4 暴露唯一 `candidate_count == 1` 半径驱动尺寸。
  - 保留 `sketch.frame` 必填初始快照（D4 不变）；新增可选 `sketch.ref.attach`（`kind ∈ {"curve_normal", "point_on_curve"}`、`curve` 指向严格更早的开放曲线、`at ∈ {"start", "end", [0,1]}`、`point_on_curve` 可选 `normal_offset`），L0 核验 `frame.origin` 与 `P(at)`（`+ normal_offset * normal`）误差 `<= 1e-5 m`。
  - `spline(closed: true)`、共面弧/直线链 `surface_sweep` 与前序曲面 `trim_tool` 的 `trim_surface`（允许后续实体化链）正式升格为三端标定 `Ext`。
- **`P1-A1` 多定位点孔 `hole.points[]`**：与 `point` 严格互斥（`oneOf`），无重复点（`1e-6 m`），`len >= 2` 时须共面正交于 `axis`（`1e-5 m`）；CATIA/Creo 非原生多点实现须在 L4 回执 `feature_substitutions[]` 中声明。

### 2.3 `schema_version` 白名单与递增约定（D16）

当前源端结构校验器暂不校验 `schema_version` 字段值，因此**本 profile 校验器是 `schema_version` 的唯一权威守门人**。

- **当前允许集合** `{"0.8.0-mechdog-draft", "crosscad-ir/1.0", "crosscad-ir/1.1", "crosscad-ir/1.2", "crosscad-ir/1.3", "crosscad-ir/1.4"}`。版本声明冲突或未知时拒收。旧输入使用新增节点报 `UNKNOWN_NODE_TYPE`，不会自动升级。
- **C4 导出默认版本**：`normalize_creo_ir_source` 默认输出 `schema_version="crosscad-ir/1.0"`，调用方可显式传 `schema_version="0.8.0-mechdog-draft"` 回退；CLI `python -m creo_mechdog.crosscad normalize-creo` 对应 `--schema-version` 参数。
- **Minor 迁移** 扩展输入需显式协商，旧接收端继续用旧 schema 及原词表。
- **递增规则（SemVer 风格，两仓同步）**：
  1. **主版本（Major）**：破坏性字段结构或语义变更（如重命名字段、改变单位、移除 `-mechdog-draft` 正式定稿至 `1.0.0`），目标端校验器必须在更新实现与契约样例后再把新版本加入白名单。
  2. **次版本（Minor）**：向后兼容的词表扩展（如未来按 D10 新增 `draft` 节点）或新增可选字段。
  3. **profile 版本（`profile_version`）**：仅收紧交换约束、不改线上字段语义时递增 `profile_version`（初始 `"1.0.0"`），并附迁移说明。
- **变更门禁**：任何版本串变更或新增允许值，必须同步跑通跨仓契约样例测试。

---

## 3. 单位、坐标系与角度规则

### 3.1 数值合法性

- 所有数值字段必须为有限实数（拒绝 `bool`、`NaN`、`+Inf`、`-Inf`；错误码 `INVALID_NUMBER`）。
- 长度单位恒为**米（m）**。目标端若使用毫米（如 Creo 内部编译阶段），仅在边界转换层统一乘以 `1000.0`。

### 3.2 角度规则（关键例外显式写死）

本 profile 采用以下唯一角度口径，无例外：

- **默认规则**：除 `circular_pattern.angle_deg` 外，**全部角度字段均为弧度（rad）**。目标端需度数时仅在边界转换层做 `math.degrees(...)`。
- **唯一度数例外（D9）**：`circular_pattern.angle_deg` 为**度数（deg）**，取值范围 `(0, 360]`。

显式枚举：

| 节点类型 | 字段 | 单位 | 取值约束 |
| --- | --- | --- | --- |
| `circular_pattern` | `angle_deg` | **度（deg）** | `0 < angle_deg <= 360` |
| `revolve` | `angle`, `angle2` | 弧度（rad） | `> 0`（省略 `angle` 表示整圈 `2*pi`） |
| `extrude` | `draft_angle` | 弧度（rad） | `0 <= draft_angle < pi/2` |
| `draft` | `angle` | 弧度（rad） | `0 < angle < pi/2`（1.3 新增，反向取反 `pull_direction`） |
| `chamfer` | `angle` | 弧度（rad） | `> 0`（`distance_angle` 省略表示 `pi/4`） |
| `sketched_bend` | `angle` | 弧度（rad） | `> 0`（省略表示 `pi/2`） |
| `edge_flange` | `angle` | 弧度（rad） | `> 0`（省略表示 `pi/2`） |
| `hem` | `angle` | 弧度（rad） | `> 0` |
| `helix` | `start_angle` | 弧度（rad） | 任意有限实数 |
| `helix` | `taper_angle` | 弧度（rad） | `>= 0` |
| `mate` (`mate_type="angle"`) | `value` | 弧度（rad） | 任意有限实数 |
| `move_copy_body` | `rotate` | 弧度（rad） | 3 元有限向量（欧拉角顺序与 Creo 映射见 §3.6 D7） |

### 3.6 曲面增厚与移动/复制实体的厚度/变换口径（D6 / D7）

- **D6 `thicken(side="both")` 厚度口径与显式 `side` 要求（P2 源码与实测记录核对并修正）**：
  - 源端 SW `FeatureBossThicken(thickness=T, side="both")` 实测口径为**两侧各 `T`、总厚 `2T`**。
  - Creo 原生 `thicken` 的 `side="symmetric"`（`PRO_THICKEN_BOTH_SIDES`）中 `thickness` 字段表示**总壁厚**（即每侧 `thickness/2`；实机标定 `T=2 mm` 得外径 `R+1`、内径 `R-1` 球壳及面积×2 体积）。
  - 因此 C1 编译映射为：`side="both"` → Creo `side="symmetric"` 且 **`thickness_mm = m_to_mm(T) * 2`**；`side="side1"` / `"side2"` → `side="positive"` / `"negative"` 且 `thickness_mm = m_to_mm(T)`（单侧厚不变）。
  - **显式 `side` 护栏（防缺省分歧）**：省略 `side` 时 Creo 默取 `"both"`（总厚 `2T`）而 SW / CATIA / FreeCAD 默取 `"side1"`（总厚 `T`）。所有新导出**必须显式写入 `side ∈ {"side1", "side2", "both"}`**；校验器对缺省 `side` 发出 `THICKEN_SIDE_OMITTED` 告警，`normalize` **绝不**静默猜测补填。
- **D7 `move_copy_body` 欧拉角顺序与 `geometry_transform` 对应关系**：
  - IR `rotate=[rx, ry, rz]` 为**弧度**（`rot_x, rot_y, rot_z`），源端 lowering 转为 `rot_x_deg / rot_y_deg / rot_z_deg`（`deg = degrees(rad)`）；源端 C# 内部把参数按 `(raz, ray, rax)` 传给 `InsertMoveCopyBody2` 的 `(RotZ, RotY, RotX)` 槽位只是 SW API 槽位命名怪癖，不改变用户入参 `(rot_x, rot_y, rot_z)` 语义。
  - Creo `geometry_transform` 的 `rotation` 为**度数** `[rx_deg, ry_deg, rz_deg]`，原生执行顺序为绕固定 `coordinate_system` 轴依次 `XROT → YROT → ZROT` 再 `XMOVE → YMOVE → ZMOVE`（列向量等价矩阵 `R = Rz(z) · Ry(y) · Rx(x)`），平移单位为 mm。`GeometryTransformOp` 还要求每个分量在 `(-180, 180]` 度内。
  - **C1 守门边界（FEAT-237 起单轴放开）**：Creo `geometry_transform` 的旋转支点是坐标系原点，SW 的 `rot_origin` 由 C1 折算进平移（`t_eff = t + (o - R·o)`），因此任意 pivot 都能无损表达。单轴旋转（`rotate` 只有一个非零分量）与欧拉顺序无关，C1 直通并输出度数 `rotation`；若同时 `num_copies>1`，因 Creo 多实例旋转语义与 SW 累积语义未标定，仍 fail-closed。**多轴旋转**（两个及以上非零分量）继续 fail-closed 报 `GAP_EXT_PRECONDITION_FAILED`（整件拒收、零 Creo 调用），待 D7 多轴欧拉顺序实机标定后再放开。

### 3.3 坐标系与草图 `frame` 必填正交性（D4）

- 全部坐标采用**右手笛卡尔坐标系**。零件内节点使用零件局部坐标；装配 `mate` 锚点使用各自组件局部坐标。
- **每个 `sketch` 节点必须提供 `frame`**（优先放在 `node.frame`；兼容放在 `node.ref.frame`，两者同时存在时以 `node.frame` 为准）。缺失则报 `MISSING_SKETCH_FRAME`。
- `frame` 结构：

```json
{
  "origin": [ox, oy, oz],
  "xdir": [xx, xy, xz],
  "ydir": [yx, yy, yz]
}
```

- **正交与单位长度检验**（错误码 `INVALID_SKETCH_FRAME`）：
  1. `origin`、`xdir`、`ydir` 均必须是长度为 3 的有限实数数组。
  2. `| ||xdir|| - 1.0 | <= 1e-6`。
  3. `| ||ydir|| - 1.0 | <= 1e-6`。
  4. `| dot(xdir, ydir) | <= 1e-6`。
  5. 法向由右手定则派生：`normal = xdir × ydir`（无需额外存储，确保与 `xdir`/`ydir` 严格正交）。
- **D4 权威性决议**：`sketch.frame` 是草图平面与 2D `(u, v)` 坐标解释的**唯一权威来源**。`ref.datum` / `ref.offset` / `ref.face` 仅作审计与人类可读提示；若两者不一致，发出 warning，并以 `frame` 为准，不得靠 `"front"`/`"top"`/`"right"` 名称猜测轴向。
- **边界映射**：映射至 Creo 时直接生成解析平面 `plane = {"origin": origin * 1000, "u_axis": xdir, "v_axis": ydir}`。
- **`box` 节点缺省基准面**：Layer 1 `box` 节点省略 `ref` 或省略 `ref.datum` 时默认等价于 `{"datum": "front", "offset": 0.0}`（在 XY 平面居中放置 `width × depth` 矩形并沿 `+Z` 拉伸 `height`）；显式声明 `ref: {"datum": "top"}` 时保持沿 `+Y` 拉伸不变。SolidWorks Layer 0 历史差异（`lowering.py:_datum` 默认 `"top"`）与显式声明建议详见 [`UNITS_AND_FRAMES.md` §2.1](UNITS_AND_FRAMES.md#21-box-节点缺省基准面约定front--z)。

### 3.4 装配实例位姿 `component.transform`（D5）

- `component.transform` 为长度 **13** 的有限实数数组：
  `[r00, r01, r02, r10, r11, r12, r20, r21, r22, tx, ty, tz, scale]`。
- **变换语义（D5 已源码确认）**：默认 `rotation_order = "row_major"`，满足 `P_parent = R · P_local + T`，其中 `R` 为 3×3 行主序矩阵（其**列**为局部基向量在父系中的方向），`[tx, ty, tz]` 为米制平移，`scale` 为比例因子（常规刚体为 `1.0`）。仅当旧节点显式标记 `"rotation_order": "column_major"` 时，才需先对 `R` 转置。
- **正交与手性校验**（错误码 `INVALID_TRANSFORM`）：
  - `R^T · R` 必须逼近单位矩阵 `I`（逐元素误差 `<= 1e-5`）。
  - `det(R)` 必须逼近 `+1.0`（`|det(R) - 1.0| <= 1e-5`）。严禁静默翻转 `det = -1` 的镜像矩阵。
  - `scale` 必须为正有限数（通常 `== 1.0`）。
- **边界映射**：与 Creo `assemble_component(placement="fixed")` 的 `rotation_convention="column"` / `transform_13`（配合米制标记）直接同构。

### 3.5 循环阵列语义（D9）

- `circular_pattern` 必填字段：
  - 引用目标：`feature`（单种子）、`features`（多种子）或 `bodies` 三选一互斥；
  - `axis`: `{"datums": [d1, d2]}`，两个**互异**的规范基准面名（取值自 `{"front", "top", "right"}`）；
  - `count`: 整数且 `>= 2`（含种子实例）；
  - `angle_deg`: **度数**，满足 `0 < angle_deg <= 360`；
  - `equal_spacing`: 可选布尔，省略时默认 `true`（对齐 SolidWorks / CATIA / Creo 三端语义；显式传 `false` 时按步距角 `angle_deg` 递增）。
- **边界映射至 Creo `axis_pattern`**：
  - `equal_spacing=true` 且 `angle_deg == 360` → `full_circle = true`（每步 `360 / count`）；
  - `equal_spacing=true` 且 `angle_deg < 360` → `total_angle_deg = angle_deg`（每步 `angle_deg / (count - 1)`）；
  - `equal_spacing=false` → `increment_deg = angle_deg`。

---

### P5-B2 钣金直通子集（FEAT-231 分支，Creo 侧）

词表和映射矩阵版本不变。新建零件采用 `mmns_part_sheetmetal_abs.prt`。输入长度为米，显式 `frame` 的轴为 +X、+Y。只接受下列首壁，可单独使用或追加下列一种成形特征。

| 节点 | C1 条件和原生映射 |
| --- | --- |
| `sheet_metal` | 紧邻引用 `sketch`，原点 [0,0,0]，一枚 `rectangle` 或四条顺序闭合的轴对齐直线。正 `thickness` 小于长和宽，沿 +Z 增厚。生成 `sheetmetal_planar_wall`，轮廓对应 `<wall>_sk`，首壁 id 最长 25 字符。 |
| `sketched_bend` | 紧邻引用顶面草图，原点 [0,0,thickness]，仅一条从最小 Y 到最大 Y 的 +Y 直线。两端板段及 `fixed.near` 到折线的距离均大于内半径加板厚。固定点在顶面内部，左侧对应 one，右侧对应 two。生成 `sketch` 和 `sheetmetal_bend`。 |
| `edge_flange` | `edge` 或单项 `edges` 的 `near` 须落在顶面或底面一条边的内部，排除顶点。以两端点唯一匹配整边。映射 `sheetmetal_flange` 的 `height`，`length` 按外表面至自由端总高（含弯曲区）解释，须大于内半径加板厚。 |

成形角省略或为 π/2 弧度。内半径 `radius` 或 `bend_radius` 取正数，成形节点优先于首壁，默认板厚。XY 坐标绝对值、半径与折边总高上限 1000 m。可选首壁 `k_factor` 满足 0 < K ≤ 2/π，换算 Y = Kπ/2，缺省 Y = 0.5。**展开长度不保证等价**。材料中性层与折弯扣除算法会影响下料长度，编译回执始终给出 `SHEET_METAL_FLAT_LENGTH_NOT_EQUIVALENT`，生产前须另行核对展开尺寸。

`creo_execute_ir` 自动分阶段。折弯前先保存重载首壁和折线，验证成功后按同一模型及版本提交折弯，首阶段见 `ir_compilation.saved_sketch_stage`。`wait_seconds` 作用于末阶段。后续失败时已保存的板件仍在，遇忙不重提。离线 CLI 的钣金输出为含 `model_type`、`template_name`、`stages` 的对象，禁止合并折弯阶段。多边或多段、自定义截面、折弯释放、未知选项和混合特征链离线整图拒绝，参考 `GAP_EXT_PRECONDITION_FAILED` 的修复提示。原生 `flange_profile` 路线不自动代替交换图中的定制折边。

## 4. 节点标识与后向引用闭合

### 4.1 节点 `id` 规则

- 每个节点必须提供字符串 `id`，匹配正则：

  ```regex
  ^[a-z][a-z0-9_]{0,27}$
  ```

  （小写字母开头，仅含小写字母、数字与下划线，总长 1–28 字符；同时满足两端命名与日志归因约束。）
- `id` 在整张图的 `nodes[]` 中必须唯一。
- 不合法报 `INVALID_NODE_ID`，重复报 `DUPLICATE_NODE_ID`。**严禁**校验器或编译器静默改名。

### 4.2 零件逻辑键与文件名

- 跨软件交换包中零件逻辑键 `part_key` 遵循小写字母/数字/下划线（1–31 字符），与源文件名（如含 Unicode 字符）的映射由包 `manifest.json` 维护。

### 4.3 后向引用闭合

- 任意节点引用其他节点时，目标 `id` **必须在当前节点之前已声明**（严格满足 `target_index < current_index`），从结构上天然杜绝前向引用与循环引用。
  - 未出现或出现在当前节点之后：报 `FORWARD_OR_UNKNOWN_REF`。
  - 目标节点类型不符合引用角色：报 `INVALID_REF_TYPE`。
- **紧邻草图消费约束**（错误码 `SKETCH_NOT_PRECEDING`）：以下 8 类节点消费“当前活跃草图”，其 `sketch` 引用的节点必须就是紧邻的前一个节点（`nodes[pos - 1]`）：
  - `extrude`
  - `revolve`
  - `rib`
  - `helix`
  - `sheet_metal`
  - `sketched_bend`
  - `surface_extrude`
  - `surface_revolve`
- **`sweep` / `surface_sweep` 非紧邻约束**：`sweep`（含带 `sketch` 与带 `circular_diameter` 两种写法）与 `surface_sweep` **不强制** `sketch` 紧邻当前节点；仅要求 `sketch`（如有）与 `path` 均指向更早的合法节点（前向/未知引用报 `FORWARD_OR_UNKNOWN_REF`）且彼此不同（`sketch != path`）。
- **常见引用字段生产者约束**：
  - `sweep.path`: 必须指向更早的 `sketch` / `sketch_3d` / `helix`，且不得与 `sweep.sketch` 相同。
  - `loft.profiles` / `surface_loft.profiles`: ≥2 个更早的 `sketch`。
  - `surface_revolve.sketch` 引用紧邻的 XY 草图，仅一条沿 +Y 且位于显式竖直轴右侧的直线。`axis` 使用局部 `x1,y1,x2,y2`，`angle` 缺省或 2π，不反转。
  - `surface_sweep.sketch` 是 XY 原点圆，`path` 为另一更早的 XZ 草图，从原点沿 +Z 单线。开口恒截面，内嵌截面脱离草图关联，提示 `INLINE_SWEEP_SECTION`。
  - `surface_fill.boundaries` 只有一个更早的 XY 矩形草图 ID，不合并、不成实体。
  - `surface_offset.surface` 引用唯一的矩形 `surface_planar` 或 `surface_fill`，`distance` 大于 0.00001 m。沿 +Z，`reversed=true` 时沿 −Z。独立重建平面并提示 `INDEPENDENT_PLANAR_OFFSET`，不保留偏移关联。
  - `trim_surface.trim_tool` 为更早的 XY 草图 ID，正 X 处沿 +Y 的直线贯穿唯一矩形面。`pick_points` 仅一个面内点，距边和切线均大于 0.01 mm。`keep_or_remove` 为 keep，禁止互裁、缝合及同计划下游操作。以当前 X 建裁剪平面，提示 `TRIM_TOOL_AS_DATUM`。
  - 上述 C1 草图要求显式世界原点和正向标准轴。多段、索引、未知选项或不满足几何条件时整图离线拒收并给出修复建议。版本、引用和类型错误按契约诊断。
  - `surface_planar.sketch`: 更早的 `sketch`（不必紧邻）。
  - `linear_pattern.feature` / `circular_pattern.feature(s)` / `curve_pattern.feature(s)` / `mirror.features`: 更早的特征生成节点（`FEATURE_PRODUCERS`）。
  - `curve_pattern.curve`: 更早的 `sketch` / `sketch_3d` / `helix`。
  - `knit_surface.surfaces` / `thicken.surface`: 更早的曲面生成节点（`SURFACE_PRODUCERS`）。
  - `combine.main_body` / `combine.tool_bodies` / `mirror_body.bodies` / `move_copy_body.bodies`: 更早的实体或曲面生成节点（且 `tool_bodies` 不得包含 `main_body`）。
  - `mate.sides[].component`: 更早的 `component` 节点 id、`"<earlier_component_id>/<child_name>"` 或 `"@assembly"`。

---

## 5. 几何锚点与禁止 `[0,0,0]` 假锚点规则

### 5.1 锚点类型

- **面锚点类型**：`plane`, `cylinder`, `cone`, `sphere`, `datum_plane`, `swept_surface`, `set`, `origin`。
- **边锚点类型**：`line`, `circle`。
- 推荐的可移植锚点属性：`near`（米制 3D 采样点）、`kind`、`dir`（单位法向或轴向）、`radius`（正米）、`length`（正米）、`adjacent_normals`、`source_state`（如 `"after:n12"`）、`anchor_source`（`final` / `virtual_sharp` / `history_sample`）。
- **内核依赖提示**：`face_index`、`edge_index`、`edge_indices` 仅在同内核同拓扑顺序下有效，跨内核交换优先使用几何锚点 `near` + 附加特征过滤。

### 5.2 禁止 `[0,0,0]` 假锚点（`FAKE_ZERO_ANCHOR`）

在几何锚点中，`[0.0, 0.0, 0.0]` 常是未解析成功时落下的默认占位值，极易在目标内核误命中错误边/面。本 profile 强制规定：

- 任意几何锚点坐标 `near`（以及 `region_anchors[].center` / `region_anchors[].near`）若满足 `||p|| <= 1e-12`（米），**一律离线拒收**并报 `FAKE_ZERO_ANCHOR`，除非该锚点对象**显式携带 `"origin_anchor_verified": true`**（声明该几何特征真实经过原点且已人工或工具核验）。
- **推荐做法**：源端采样边或面锚点时优先取非原点的内部采样点（如边中点偏移、面重心偏移）。

### 5.3 未解析锚点显式拒收（`ANCHOR_UNRESOLVED`）

- 任意节点或锚点对象带有 `"anchor_unresolved": true` 时，校验器必须将该节点判为 `GAP` / 报错 `ANCHOR_UNRESOLVED`，并在诊断信息中提示重新采样或由 AI 补图。
- 严禁源端静默省略解析失败的边/面锚点或用 `[0,0,0]` 代替。

### 5.4 必须执行反假锚点与未解析检查的路径清单

- `fillet.edges[]`、`fillet.edge_conditions.near`、`fillet.edge_conditions.face.near`、`fillet.face_sets[][]`
- `chamfer.edges[]`、`chamfer.edge_conditions.near`、`chamfer.edge_conditions.face.near`
- `shell.remove_faces[]`（对象形态时）
- `extrude.up_to.face.near`、`extrude.region_anchors[].center` / `.near`
- `sketch.ref.face.near`、`box.ref.face.near`
- `hole.on.face.near`
- `mirror.plane.face.near`
- `sketched_bend.fixed.near`
- `edge_flange.edge.near`、`edge_flange.edges[].near`
- `hem.edges[].near`
- `mate.sides[].anchor.near`

### 5.5 多环草图选区锚点（`region_anchors`）2D 内点与排除点字段对齐

在多环/交叠草图的跨端交换中，`region_anchors[]` 的 2D 选区字段存在跨端命名别名，约定以下等价语义：

- **2D 内点**：`point_2d` 与 `interior_point` 等价，均表示位于目标选区内部的草图局部 2D 坐标 `[u, v]`（单位：米）。
- **2D 排除点/排除区**：`excluded_regions` 与 `exclude_points` 等价，均表示须从选区中排除的 2D 点或内孔区域位置（单位：米）。

消费端应同时兼容上述两对等价字段，并统一以 `sketch.frame` 为权威坐标系将 2D 坐标变换到原生草图局部坐标系，避免因漏读 2D 字段而退回易失配的 3D 质心（`center` / `near`）匹配。

---

## 6. 草图轮廓图元规范（D1 / D2 / D3 / D18）

### 6.1 2D 草图图元（10 种）

所有 2D 图元可选布尔字段 `construction`（构造线标志）。

| `kind` | 必填字段（米制） | 可选字段 | 跨软件语义与边界规则 |
| --- | --- | --- | --- |
| `rectangle` | `width > 0`, `height > 0` | `cx=0`, `cy=0` | **D1 已确认**：唯一合法写法为**中心 + 宽高** |
| `circle` | `diameter > 0` **或** `radius > 0`（至少其一） | `cx=0`, `cy=0` | 对齐源端 `normalize_crosscad_ir`：兼容 `radius` 与 `diameter`（米）；`diameter` 非空时优先，否则取 `radius`；C1 换算 `radius_mm = diameter*500` 或 `radius*1000`。两者均缺或非正数报 `INVALID_PROFILE_PRIMITIVE` |
| `line` | `x1, y1, x2, y2` | `construction` | 2D 直线段 |
| `arc` | `cx, cy, x1, y1, x2, y2, dir` | `construction` | `dir` 仅限 `1`（CCW）或 `-1`（CW）；编译端按源 `(u,v)` 求真实中点转三点弧，禁止按文字猜旋向 |
| `arc_3point` | `x1, y1, xm, ym, x2, y2` | `construction` | 跨软件首选圆弧表达 |
| `slot` | `x1, y1, x2, y2, width > 0` | `construction` | **D2 已确认**：两圆心 + 总宽；无原生槽口原语的目标端展开为 2 直线 + 2 半圆弧（端点焊接上限 `0.01 mm`） |
| `slot_arc` | `x1, y1, xm, ym, x2, y2, width > 0` | `construction` | **D2 已确认**：三点中线弧 + 总宽；展开规则同 `slot` |
| `ellipse` | `cx, cy, x1, y1, x2, y2` | `construction` | **D3 已确认**：中心 + 长轴端点 `(x1,y1)` + 短轴端点 `(x2,y2)`；可无损解析转换为 `(center, x_radius, y_radius, rotation_deg)` |
| `spline` | 见 **D18** | `closed`, `control_points`, `knots`, `degree`, `construction` | **D18 已确认**：显式区分精确 NURBS 与插值点两种表达（详见 §6.2） |
| `point` | `x, y` | `construction` | 2D 参考点 |

### 6.2 样条双形态约定（D18）

`spline` 图元支持两种互不混淆的数学表达：

1. **精确 NURBS 形态（目标端无损首选）**：同时提供 `control_points`（2D 控制点数组）、`knots`（非递减节点矢量）与 `degree`（正整数阶数）。目标端（如 Creo `BSpline`）直通原生控制点/节点定义。
2. **插值点形态（兼容双校验基线）**：提供平坦数组 `points = [x1, y1, x2, y2, ...]`（偶数长度且 `>= 4`，至少 2 个点）。

互操作规则：

- 严禁把控制点塞入 `points` 或把插值点塞入 `control_points`。
- 若需要同时通过尚未升级的源端校验器与实现无损 NURBS 传输，可同时提供两种形态；目标端编译器检测到完整 NURBS 三元组时**优先采用精确 NURBS**。
- `closed: true` 的周期闭合样条在 v1 标记为 `GAP` 或近似（最高判 `approximated_geometry`）。

### 6.3 3D 草图图元（4 种）

`sketch_3d.profile[]` 仅允许 `line`（`x1,y1,z1,x2,y2,z2`）、`spline`（平坦 `points` 长度 `>= 6` 且为 3 的倍数）、`arc_3point`（`x1,y1,z1,x2,y2,z2,xm,ym,zm`）、`point`（`x,y,z`）。

### 6.4 封闭性与微缝焊接上限

- 进入实体拉伸的轮廓不得自相交。
- 跨内核微缝焊接上限为 `0.01 mm`（`1e-5 m`）；超限必须报错拒收，不得强行吸合。

---

## 7. `.analysis.json` 与 `crosscad-package/1` 基准提取规范（D17 / P2 双格式）

### 7.1 旧格式 `.analysis.json`（D17）

当离线编译器或验收器读取源端导出的 `.analysis.json` 时，按以下固定路径取值：

| 逻辑内容 | JSON 路径 | 单位与口径说明 |
| --- | --- | --- |
| 特征图（IR） | `artifact["ir"]`（或根级 `ir.graph`） | 本规范定义的米/弧度特征图 |
| 质量属性 | `recipe.mass_properties` | 体积 `volume_m3`、表面积 `surface_area_m2`、质心 `cg`（或 `center_of_mass_m`）、惯性张量 `inertia_com_kg_m2`（`Ixx..Iyz`）。惯性积符号由 `inertia_product_sign`（亦兼容写在 `inertia_com_kg_m2` 内）指定：`solidworks_engineering`（`+∫xy dm`）转物理张量时非对角元取负，`physics_iso` 不变；非零惯性积缺该标志判 `UNKNOWN` |
| 包围盒 | `recipe.bbox`（或 `recipe.geometry.bounding_box`） | 米制 `min_x..max_z`（或 `min/max` 数组），`basis` / `bbox_basis` 指定口径 |

### 7.2 `crosscad-package/1` 交换包格式（P2 对齐 `crosscad_package.py`）

源端 `crosscad_package.py` 导出的目录结构为 `manifest.json`（`package_schema="crosscad-package/1"`）+ `parts/<key>.ir.json` + `parts/<key>.baseline.json`（装配另有 `assemblies/<key>.ir.json` 与 `.baseline.json`）。

- **入口 `ir_file` / `load_ir_document`**：可直接传 `parts/<key>.ir.json` 的绝对路径（根级即 graph，`schema_version="crosscad-ir/1.0"`）。加载器自动在同目录查找 `<key>.baseline.json`，并在回执 `ir_file` / `source` 记录中附带 `baseline_path`、`baseline_sha256`，在包内发现 `manifest.json` 时附带 `package_schema="crosscad-package/1"`。
- **`extract_sw_baseline` 输入兼容**：既可传 `.analysis.json` dict 或文件路径，也可传：
  1. `<key>.ir.json` 文件路径（自动定位同目录 `<key>.baseline.json`）或 `<key>.baseline.json` 文件路径；
  2. 直接传 `.baseline.json` 字典（或 `extract_sw_baseline(ir_dict, baseline_doc=...)`、`{"baseline": ..., "graph"/"ir": ...}` 包装）。
- **`.baseline.json` 字段映射**：
  - 体积/面积/密度：`mass_properties.volume_m3`（兼容 `volume`）、`mass_properties.surface_area_m2`（兼容 `surface_area`）、`material_density_kg_m3`（用于把 `kg*m^2` 惯性张量换算为 `m^5`）；
  - 质心：`mass_properties.center_of_mass_m`（`[x,y,z]` 数组或 `{x,y,z}` 字典；兼容顶层 `center_of_mass_m` 与 `cg`）；
  - 惯性积符号：顶层 `inertia_product_sign`、`mass_properties.inertia_product_sign` 或 `mass_properties.inertia_com_kg_m2.inertia_product_sign`（`crosscad_package.py` 写在 `inertia_com_kg_m2` 内）；
  - 拓扑与分体体积：顶层 `topology`（`bodies/faces/edges/vertices`）与可选 `per_body_volumes_m3_sorted`（原样提取到 `GeometricBaseline.per_body_volumes_m3_sorted`）；
  - 包围盒：`tight_bbox_m`（兼容 `bbox_meters` / `bbox`，支持 `min`/`max` 三元数组或 `min_x..max_z`），并读取 `tight_bbox_m` 或顶层的 `basis`、`bbox_method`、`bbox_is_conservative`（兼容源端 `v0.17.4` 口径名）。
- **bbox 口径归一与跨口径保护**：
  - 紧包络口径（归一为规范值 `"extreme_point"`，与 Creo 紧包络 `tessellated_solid_union` 可比）：`"extreme_point"`、`"extreme_point_tight"`、`"solidworks_GetExtremePoint_tight (faces<=300)"`（含 `GetExtremePoint_tight` 字样），或 `bbox_method="extreme_point_tight"` 且未声明 `bbox_is_conservative=true`。
  - 保守包络口径（**保留为非紧包络字符串**，如 `"body_box"`、`"body_box_conservative"`、`"solidworks_GetBodyBox (faces>300)"`）：凡 `bbox_is_conservative=true`、`bbox_method` 为 `body_box_conservative`/`body_box` 或 `basis` 含 `GetBodyBox` / 为 `body_box*` 均判保守口径，继续触发跨口径保护（`bbox` 指标 `UNKNOWN` → 总结论 `METRIC_UNKNOWN` 拒过，严禁跨口径混比）。

---

## 8. 扩展字段与设计意图层（Phase 8 非破坏性转正）

- 厂商特定扩展统一放入 `node["extensions"]["solidworks"]`、`node["extensions"]["creo"]`、`node["extensions"]["catia"]` 或 `node["extensions"]["freecad"]`。
- **剥离铁律**：移除全部 `extensions` 以及可选的 `eid`、`constraints`、`dimensions`、`intent_summary` 后，单靠 `profile` 显式坐标仍必须能够重建出几何正确的模型。
- **Phase 8 二维草图设计意图层（可选、向后兼容 `1.0–1.4`，对齐 Creo `FEAT-235` 与 `8Bar_Elevator` 实证需求）**：
  - **稳定图元标识 `profile[i].eid`**：匹配 `^[a-z][a-z0-9_]{0,27}$` 且在单张草图内唯一（如 `"e1"`）；引用锚点使用 `refs: [{"eid": "e1", "point": "whole"|"start"|"end"|"center"|"mid"|"left_tangent"|"right_tangent"|"top_tangent"|"bottom_tangent"} | {"eid": "@origin", "point": "center"}]`。允许附带兼容整数 `entity_index`/`entity_index1`/`entity_index2`，但与 `refs` 同在时必须指向同一图元索引。
  - **标准约束枚举 `sketch.constraints[]`**（15 种）：`coincident`、`tangent`、`horizontal`、`vertical`、`parallel`、`perpendicular`、`equal_length`、`equal_radius`、`equal`、`concentric`、`collinear`、`midpoint`、`point_on`、`symmetric`、`fix`。
  - **标准驱动尺寸枚举 `sketch.dimensions[]`**（8 种，严格 SI 米/弧度）：`length`、`radius`、`diameter`、`distance`、`horizontal_distance`、`vertical_distance`、`line_distance`、`angle`（必填正有限 `value`，`angle` 配 `unit: "rad"`，线性尺寸配 `unit: "m"`，可选 `name`、`id`、`driving`、`position`）。
  - **导出侧护栏与反静默丢意图**：L0 校验器对已声明约束/尺寸执行 `1e-5 m` / `1e-4 rad` 几何一致性核验（失配报 `SKETCH_INTENT_DRIFT`）；可选 `sketch.intent_summary` 记录 `source_is_fully_defined`、`source_constraint_count`、`source_dimension_count`、`exported_constraint_count`、`exported_dimension_count`、`dropped_external_relations`、`dropped_drift_constraints`、`dropped_drift_dimensions`，若存在未登记的静默缺额则告警 `SKETCH_INTENT_UNEXPORTED`。
  - **接收侧两阶段安全落图与单条防爆回滚沙箱**：① 先按 `profile` 精确坐标落点（建议源端导出采用 **`R9`** 精度消除微米级量化缝）；② 再按优先级逐条施加 `重合 → 水平/竖直 → 相切/平行/垂直 → 同心/共线/对称/相等 → 驱动尺寸`；③ 任一单条触发 `OVER_DEFINED_SKETCH` 或造成顶点位移超过 **`1e-6 m`**，必须仅撤销该单条并记入回执告警，严禁默认启用 `auto_dimension` 伪造源设计意图。
  - **出厂门禁与双轨指标**：各端导出器返回 `ok=True` 前应调用 `crosscad_ir.verify_export()` / `crosscad-ir export-verify`；`crosscad-evidence/1` 与 `crosscad-edit-trial/1` 新增可选 `design_intent_metrics` 用于上报约束/尺寸保留率与 `fully_defined_sketches`。

---

## 9. 标准错误码与 GAP 原因码表

### 9.1 Profile 结构错误码（`error`）

| 错误码 | 含义 |
| --- | --- |
| `INVALID_ROOT` | 根文档不是 JSON 对象 |
| `MISSING_SCHEMA_VERSION` | 缺少 `schema_version` |
| `UNSUPPORTED_SCHEMA_VERSION` | `schema_version` 不在允许白名单内 |
| `INVALID_PROFILE_VERSION` | `profile_version` 非法 |
| `INVALID_UNITS` | `units` 不等于 `"meters"` |
| `MISSING_OR_EMPTY_NODES` | `nodes` 缺失或为空数组 |
| `MIXED_VOCABULARY` | 混用零件词表与装配词表 |
| `COMPONENT_AFTER_MATE` | 装配图中 `component` 出现在 `mate` 之后 |
| `INVALID_MATERIAL` / `MATERIAL_IN_ASSEMBLY` | `material` 结构非法或出现在装配图 |
| `INVALID_NODE_ID` | `id` 不符合 `^[a-z][a-z0-9_]{0,27}$` |
| `DUPLICATE_NODE_ID` | 节点 `id` 重复 |
| `UNKNOWN_NODE_TYPE` | `type` 不在所选版本的节点注册表内 |
| `INVALID_FIELD_TYPE` / `INVALID_NUMBER` | 字段类型错误或非有限实数 / bool 冒充数字 |
| `MISSING_REQUIRED_FIELD` | 节点或图元缺少必填字段 |
| `INVALID_ENUM` | 枚举值非法 |
| `MUTUALLY_EXCLUSIVE_FIELDS` | 互斥字段同时出现 |
| `MISSING_SKETCH_FRAME` | `sketch` 缺少 `frame`（本 profile 恒强制） |
| `INVALID_SKETCH_FRAME` | `frame` 结构非法、非单位向量或非正交 |
| `INVALID_TRANSFORM` | `component.transform` 非 13 元组、非正交、`det != +1` 或 `scale <= 0` |
| `FORWARD_OR_UNKNOWN_REF` | 引用了未出现或更靠后的节点（前向/循环引用） |
| `INVALID_REF_TYPE` | 被引用节点类型不符合要求 |
| `SKETCH_NOT_PRECEDING` | 消费活跃草图的特征未紧邻其 `sketch` 节点 |
| `FAKE_ZERO_ANCHOR` | 锚点坐标为 `[0,0,0]` 且未声明 `origin_anchor_verified: true` |
| `INVALID_ANGLE_RANGE` | 角度超出合法区间或疑似单位混淆 |
| `INVALID_PROFILE_PRIMITIVE` | 草图图元字段缺失或类型错误 |

### 9.2 典型能力缺口码（`gap`）

| 缺口码 | 含义 |
| --- | --- |
| `ANCHOR_UNRESOLVED` | 锚点带 `anchor_unresolved: true`，无法确定目标边/面 |
| `GAP_UNSUPPORTED_NODE_V1` | v1 无原生对应节点（如 `hem`） |
| `GAP_DEFERRED_ASSEMBLY_MATE` | C1 固定编译阶段只做 `fixed` 位姿，`mate` 节点记录为延后配合，交由 `compile_assembly_mates` / 桥接分阶段配合管线在 fixed 之后处理 |
| `GAP_PERIODIC_SPLINE` | 闭合周期样条暂不直接支持 |
| `GAP_EXT_PRECONDITION_FAILED` | `Ext` 分级节点未满足白名单前置条件 |
| `GAP_ANCHOR_MATCH_FAILED` | 锚点在目标内核未能唯一匹配 |

---

## 附录

- 装配配合方向、偏置符号与 FEAT-225 锁死实机标定真值表：[`MATE_ALIGNMENT_CALIBRATION.md`](MATE_ALIGNMENT_CALIBRATION.md)（D8 实测）。
- 调用端互转手册（入口参数、GAP ≤3 轮修复、`verify_mode`、loft 两条路、30 节点迁移表）：[`crosscad_interop.md`](../../.agents/skills/creo-modeling/references/crosscad_interop.md)。

---

## 10. M7 实现状态、双向版本兼容矩阵与 D19 治理

### 10.1 实现状态与 Profile 版本治理

- `profile_version` 升级为 **`1.1.0` 草案（兼容 `1.0.0`）**，`ALLOWED_SCHEMA_VERSIONS` 为 **`{"0.8.0-mechdog-draft", "crosscad-ir/1.0", "crosscad-ir/1.1"}`**，`src/creo_mechdog/contracts/mapping_matrix.json` 扩展至 **36 节点词表**（1.0.0 原 32 项不变，1.1.0 新增 4 项自由曲面节点），仍是 SW v0.17.4 `ir_schema.NODE_TYPES`（49 项）的**子集**。新增节点受 Profile 1.1.0 版本门控，旧输入默认 `1.0.0` 不自动升级。
- **离线编译边界（C1）**：Profile 1.1.0 词表为 36 节点。0.104.0 为 18 节点，0.105.0 为 20 节点，0.107.0（`FEAT-231`+`FEAT-232`+`FEAT-233`）为 30 节点；**0.109.0 新增 `helix`（`curve_from_points` 及下游 `sweep(path=helix, circular_diameter)` → `helical_sweep`，定径无锥角）与 `curve_pattern`（2D 折线草图 + 盲深/贯穿单轮廓拉伸 → `curve_array_extrude`）**，C1 自动编译节点总数达到 **32/36**。剩余 2 个零件词表节点（`mirror_body` 因 Creo 无无损非手性体镜像 API 报 `GAP_EXT_PRECONDITION_FAILED`、`hem` 因复杂 180° 卷边无原生对应报 `GAP_UNSUPPORTED_NODE_V1`）以及偏心/多截面 `loft`、D7 `move_copy_body` 多轴旋转继续严格 Fail-Closed（`native_called=false`）；另 2 个装配词表节点（`component`/`mate`）走装配管线（已过 `FEAT-234` 24 件 MechDog 实机压测）。反向导出 `normalize_creo_ir_source` 同步补齐 `sketch.constraints[]`/`sketch.dimensions[]`/`sketch_mode`（FEAT-235）及 `surface_revolve`/`sheet_metal`/`surface_fill` 基础映射。
- **装配管线**：`compile_assembly_fixed` 仅生成 `placement="fixed"` 固定组件位姿并将 `mate` 放入 `deferred_mates`；配合由 `compile_assembly_mates` 与桥接 `orchestrator/mates_pipeline.py` 按 `concentric → coincident → distance_parallel_perp → ext` 四阶段在 fixed 之后分阶段执行与回读验收。`component.source` 推荐相对 `path`；无 `source` 的内联子装配节点（`subassembly_graph`）不被 C1 固定编译接受，报 `MISSING_PART_SOURCE`。

### 10.2 双向版本兼容矩阵（P2 对齐 SW v0.17.4）

| 维度 | SolidWorks 侧 | Creo 侧 | 守门规则 |
| --- | --- | --- | --- |
| CAD 软件版本 | SolidWorks 2026 | Creo Parametric 10.0.0.0（`release_numeric=42`） | 跨版本验收以 DEV-140 为准，Creo 9/12.4/13 非本轮门槛 |
| 包版本线 | `MCP_Solidworks_Mechdog` **0.17.x**（P2 对齐主线 `v0.17.4` @ `eb537e5`；旧 M7 0.9.x 分叉线已放弃，仅保留其离线样例作回归输入） | `MCP_CREO_MechDog` **0.10x.x**（正式版 ≥ `0.104.0`，crosscad 首发于 `0.104.0`） | 版本号以各仓 `VERSION`/`version.py` 为准 |
| `schema_version` | 包导出 `crosscad-ir/1.0`；`normalize_crosscad_ir` 兼容 `crosscad-ir/1.0` / `0.8.0-mechdog-draft` / `1.0.0`（v0.17.4 已无 `SCHEMA_VERSION_POLICY` 常量） | `ALLOWED_SCHEMA_VERSIONS = {"0.8.0-mechdog-draft", "crosscad-ir/1.0", "crosscad-ir/1.1"}`；C4 默认发 `crosscad-ir/1.0`（可选回退 `0.8.0-mechdog-draft`） | D16：本 Profile 校验器为唯一权威白名单守门人，未知版本拒收；`creo-ir/1.0` 仍按 D19 走 legacy 弃用路由 |
| Profile / 矩阵 | 49 项 | 1.0.0 为 32 项，1.1.0 为 36 项 | 桥接需更新子集及 13 项差集断言后再联调 |
| 单位 / 角度 | 米 / 弧度（`circular_pattern.angle_deg` 用度） | 边界 ×1000 → mm、度 | D9 唯一度数例外；circle 兼容 `radius`/`diameter`；D6 `thicken(both)` 原生总厚传 `2T` |
| 基线口径 | ① `.analysis.json`（`recipe.mass_properties` / `recipe.bbox`）；② `crosscad-package/1`（`<key>.ir.json` + `<key>.baseline.json`，`tight_bbox_m`/`center_of_mass_m`/`inertia_product_sign`/`bbox_method`/`bbox_is_conservative`） | `export_ir_source` → `normalize_creo_ir_source`（`bbox_basis="tessellated_solid_union"`） | 紧包络标签归一为 `extreme_point`；`body_box*` / `body_box_conservative` 跨口径或缺 `inertia_product_sign`（非零惯性积）判 `UNKNOWN` 并拒过 |

### 10.3 冻结容差与标定状态

代码常量 `src/creo_mechdog/crosscad/baseline.py` 已锁定并生效：

| 容差项 | `core_strict` | `approximated` | 单位 |
| --- | ---: | ---: | --- |
| `volume_rel` | `1e-4` | `2e-3` | 相对 |
| `surface_area_rel` | `1e-4` | `3e-3` | 相对 |
| `bbox_abs_m` | `1e-5` | `5e-5` | m |
| `cg_dist_m` | `1e-5` | `5e-5` | m |
| `principal_inertia_rel` | `1e-4` | `2e-3` | 相对 |
| `principal_axis_deg` | `0.01` | `0.5` | deg |
| `principal_degeneracy_rel` | `1e-3` | `1e-3` | 相对 |

**标定状态声明**：§8.4 跨内核噪声底标定已于 **P3 真机完成**（`CALIBRATION_METADATA.status = "calibrated_sw2026_creo10"`，`sw_version="34.0.0"` / build `34.0.0.5070`，`creo_version="Creo Parametric 10.0.0.0 (release_numeric=42)"`，`calibrated_at="2026-12-23T11:09:51.626682+00:00"`，`multiplier=3.0`）。12/12 代表件经 Creo STEP 导出+重载（`final_reload`）与 SW 2026 STEP 导入+另存 `.SLDPRT` 重开两侧测量，全部满足 `native_executed=true` 与 `saved_reloaded=true`。实测最大跨内核噪声底：体积 `8.79e-8`、面积 `3.11e-9`、bbox `1.373e-6 m`、质心 `2.245e-9 m`、主惯性矩 `2.54e-7`、主轴 `5.26e-6°`。按 `max(§8.2, 3×noise_floor)` 冻结后，因各项 `3×noise_floor` 均小于 §8.2 建议值，冻结严格容差数值保持 §8.2 不变（`frozen_strict_tolerances` 与 `core_strict` 完全一致）。完整证据见 `crosscad_bridge/reports/p3/noise_floor_calibration_sw2026_creo10.json`。精度设置：SW `precision=9`（质量属性 `G9` 输出、bbox `:G6`）、SW 固定密度 `1000 kg/m³`、Creo 惯性单位密度 `mm^5`、bbox 口径为紧包络（`tessellated_solid_union` 与 `extreme_point` 差已计入 bbox 噪声底）。辅助结构/匹配容差：草图 frame 正交 `1e-6`，变换正交与 `det` `1e-5`，假零锚点 `1e-12 m`，微缝焊接 `0.01 mm`（`1e-5 m`），默认锚点匹配 `0.5 mm`。

### 10.4 D19 `creo-ir/1.0` 弃用与删除决议（M7 定案）

- **M7 决定：保留 `creo-ir/1.0` 兼容路由与 `ir_compilation.deprecation` 警告，不删除。**
- 依据：① 该弃用提示随 crosscad M1 引入、在本版 `0.104.0` 首次随正式版发布，需经历一个完整正式发版周期后再评估删除（下一评估窗口不早于 `0.105.0`）；② `creo-ir/1.0` 30 节点与 `semantic_ref` 对照表（见 `crosscad_interop.md` §9，已配 `test_crosscad_isolation.py` 回归用例）显示独立 `datum_*`、`project_curve`、`surface_offset`、`surface_round` 等节点或精确 `bbox_mm` 窗口容差尚无 crosscad 等价直通实现，不满足“对照表全部有等价实现”。
- 下次评估条件：`0.104.0`（或实际首发版本）正式发出并经历完整下一发版周期之后（不早于 `0.105.0` 评估窗口），且补齐等价实现与回归用例，再单列删除 PR。

### 10.5 已知限制与离线门禁（R9 / R12）

1. **历史限制更新（P3 进展）**：M6 实机阶段 SolidWorks 连接失败（根因为本机未装 SW 与未启动执行服务，另有新装 SW 默认模板指向不存在的 `零件.prtdot` 导致 STEP `OpenDoc6` 报 2097152），M6 双向几何通过结论当时来自 Creo 自回环；**P3 已补齐真跨内核噪声底标定**（SW `34.0.0` ↔ Creo `10.0.0.0`，12/12 双侧重载通过并冻结容差），真 SW 2026 ↔ Creo 双向特征重建与双跳实机验收报告归档于 `crosscad_bridge/reports/p3/`（结论以该目录报告逐项 `native_executed`/`saved_reloaded` 记录为准）。C4 归一化中的非精确模式展开/省略特征最高判 `approximated_geometry`。
2. **已知结构限制**：C1 在 0.104.0 正式版为 18 节点、0.105.0 起为 20 节点，本整合分支（FEAT-231+232+233）为 **30/36** 节点；`loft` 原生仍只有 `creo_new_loft_part`（首特征种子路线）与常驻回调 plan `loft` 两条路，C1 自动编译走的是后者并受运行期回调前置门约束；内联无 `source` 子装配报 `MISSING_PART_SOURCE`；D8 `angle` GAP（`ANGLE_READBACK_UNVERIFIED_IN_CREO10`）、`width` 近似、`gear` GAP（`GEAR_MATE_GAP_V1`）、`perpendicular` 仅保持已正交基线；历史 M3/M4 桥接包 10 个装配 `.ir.json` 采用 `source.part_key` 方言，Creo Profile 与 fixed 编译通过，但当前 SW `ir_schema.validate`（要求 `source.path`）拒收，正式交换图统一用相对 `source.path`。
3. **SW 版本对齐状态**：P2 已将 Creo 白名单、桥接词表断言（32⊆49 + 显式 17 扩展节点）与双包基准格式对齐到 SW 主线 `main` **v0.17.4 @ `eb537e5`**；旧 M7 `0.9.16` 分叉分支（`feat/crosscad-m7-offline-gate`）不再作为对齐目标。SW 后续每次发版仍须重跑 R12 全量双校验。
4. **离线门禁分工**：Creo 仓 CI（纯 MIT）只跑自身 `test_crosscad_*.py`、`check_doc_links.py`、`check_doc_drift.py` 与 `tools/check_worktree_clean.py`（R9），**严禁拉取或依赖 AGPL 的 SW 仓**；SW v0.17.4 `main` 上**不含** `scripts/crosscad_offline_gate.py`（该脚本仅存在于未合入的旧 M7 分支），因此桥接层在脚本缺失时改调 SW 既有离线单测入口（README 的 adapter unittest discover 与 `test_schema_contract.py`，外加 `test_ir_schema_contract.py`）并做前后 `git status --porcelain` 零变化断言；跨仓双端全量样例校验、Mode B 对比与 SW 发版后 R12 指纹复查统一在独立桥接层 `crosscad_bridge/` 通过 `python -B tests/verify_full_drift.py` 执行。

### FEAT-239 复杂选区与 SW 重导出（0.105.0 交付）

- 在线段、圆及圆弧的交点处分段，按草图平面内的切线顺序遍历有界区域。用边数、周长、边中点的长度加权平均位置唯一匹配。多个相邻区域消去公共边，保留解析圆弧与单一拉伸标签。纯圆沿用 FEAT-238 规则。
- 混合草图限 96 条输入曲线，拒绝断开的边界、开放端点、歧义或重复锚点和非流形选区。锚点用于识别区域，不保证位于区域内部。坐标面镜像要求轴向法向与过原点的面位置一致。
- 原始 IR 仅含区域序号时，离线编译继续拒收。P5 运行器可让 SW 重建并重新导出，核对节点、草图、操作和选区数，再独立编译。报告的 original_input_pass 仅统计原输入，pass 包含通过重导出补齐的件。
- 联调使用 SW v0.17.4 的导出约定。对重导出的盲拉伸凸台补显式默认方向。对称拉伸仅在活动件路径、特征顺序与参数、单一驱动尺寸一致时读取原生米制值，限六位小数舍入范围。读取异常保留原导出精度并记录原因。原始导出文件及输入数据均保持不变。
- 对照报告中的 native_depths、explicit_boss_defaults 和 creo_input_ir_choice 可区分尺寸修正、默认方向补全与复用输入。全部按相同冻结容差验收。

### FEAT-238 真实件复测边界（0.105.0 交付）

- 选区锚点由三维坐标投影到草图坐标，单边圆用边中点到圆心的距离及周长唯一匹配。多个互不相交的圆按原几何共用一次拉伸，保留一个特征标签。仅给区域序号、相切、嵌套、重复或混合线弧均拒收。
- 仅对末端主基准面镜像一个完整直线阵列及其等深凸台，先镜像种子，再反射阵列方向，种子只计一次。单独镜像阵列仍拒收。
- 在起始 XY 矩形沿正 Z 盲拉伸且第二草图位于其顶面时，验证原点是否严格在底面内且法向为负 Z。其余零锚点仍需明确验证。单向贯穿仅在已证实的棱柱端面或未指定方向时自动选边。
- 小件的惯量分解按张量自身量级判断数值收敛。冻结验收容差不变。实机报告分列全样本、可编译子集和 SW 重新导出子集，复用输入不计为重新导出。
- SW 联调要求空会话、新输出路径。只按完整路径关闭本次使用且没有待保存改动的文档。使用已配置可用模板的 SW 会话，不自动改写默认模板。
