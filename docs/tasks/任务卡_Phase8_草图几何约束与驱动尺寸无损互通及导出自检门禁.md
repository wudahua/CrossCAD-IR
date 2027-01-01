# 任务卡：Phase 8 — 草图几何约束与驱动尺寸无损互通及导出自检门禁

| 项 | 内容 |
| --- | --- |
| **适用阶段** | Phase 8（2.0「设计意图全保真」首战） |
| **治理基线** | `wudahua/CrossCAD-IR` **`@v1.4.3`**（Step 8.1 已合入 PR #123 并正式发布 `v1.4.3`：落地 `crosscad-ir.schema.json`、`validate.py`、`export_verify.py` 与 `design_intent_metrics`，四端直接升锁 `@v1.4.3` 消费） |
| **黄金验收靶标** | **`8Bar_Elevator` 八杆升降机构**（13 个零件 / 19 张草图 / 150 个实体［arc 44 / circle 26 / line 80］/ 至少 44 个源驱动尺寸） |
| **通信总线** | 唯一活跃 `collab-board` Issue（仅通过主仓 Issue 回帖同步，禁止跳过 L0/L3/L4 核验） |

> **核心原则（双红线 + 双轨制 + 防假意图 / 防作弊三护栏）**
> 1. **剥离铁律**：移除全部 `eid` / `constraints[]` / `dimensions[]` / `intent_summary` 后，仅靠 `profile` 精确坐标仍须 100% 重建出精确三维几何。
> 2. **两阶段安全落图 + 冻结单条回滚阈值**：先按 `R9` 精度精确坐标落点（消除 `1 µm` 舍入导致的 `2 µm` 端点微缝），再按优先级逐条加锁（`重合 → 水平/竖直 → 相切/平行/垂直 → 同心/共线/对称/相等 → 驱动尺寸`）；任意单条触发过定义或位移 **`> 1e-6 m`** 时，仅撤销该单条并记入回执告警，**严禁炸毁整张草图，也禁用默认 `auto_dimension` 伪造源设计意图**。**`1e-6 m` 与 `1e-5 m / 1e-4 rad` 属治理冻结安全参数，严禁冲刺 PR 擅自放宽。**
> 3. **宁丢不假（反假意图红线）**：`{eid, point}`（含 4 类 `*_tangent` 共 9 种点角色）无法精确表达的锚点（如两线延长线 **Virtual Sharp 虚拟交点**），**严禁近似改挂到邻近图元端点/中点**。在 `@v1.4.3` 下须显式丢弃并计入 `intent_summary.dropped_external_relations`（使 `strict_intent=True` 账目闭合），同时在 `intent_summary.dropped_unsupported_anchors` 单列子计数供 `RFC-004` 评估。
> 4. **`fix` 真实来源与辅助项隔离**：`fix` 约束**仅允许**源草图真实存在固定关系（如 SW `sgFIXED`）时导出，严禁注入 `fix` 刷高 `fully_defined_sketches`；任何额外辅助定位项须单列 `auxiliary_added` 且不计入 `constraints_retained` / `dimensions_retained`。
> 5. **反静默丢意图与满配 `verify_export`**：导出端返回 `ok=True` 前**必须**调用 `crosscad_ir.verify_export(graph, profile="1.4", source_summary=..., strict_intent=True)`（必传 `source_summary` 与 `strict_intent=True`，禁止裸调）；两端均如实披露源计数、导出计数、保留计数、回滚计数与丢弃项。

---

## 一、Layer 1 标准契约示例（`8Bar_Elevator_joint_arm_big` 双孔连杆臂示意）

```json
{
  "id": "sk_arm_outer",
  "type": "sketch",
  "ref": { "datum": "front", "offset": 0.0 },
  "frame": {
    "origin": [0.0, 0.0, 0.0],
    "xdir": [1.0, 0.0, 0.0],
    "ydir": [0.0, 1.0, 0.0]
  },
  "sketch_mode": "hybrid",
  "profile": [
    { "eid": "c_left", "kind": "circle", "cx": 0.0, "cy": 0.0, "diameter": 0.012 },
    { "eid": "c_right", "kind": "circle", "cx": 0.12, "cy": 0.0, "diameter": 0.012 },
    { "eid": "a_left", "kind": "arc", "cx": 0.0, "cy": 0.0, "x1": 0.0, "y1": 0.015, "x2": 0.0, "y2": -0.015, "dir": 1 },
    { "eid": "a_right", "kind": "arc", "cx": 0.12, "cy": 0.0, "x1": 0.12, "y1": -0.015, "x2": 0.12, "y2": 0.015, "dir": 1 },
    { "eid": "l_top", "kind": "line", "x1": 0.0, "y1": 0.015, "x2": 0.12, "y2": 0.015 },
    { "eid": "l_bot", "kind": "line", "x1": 0.12, "y1": -0.015, "x2": 0.0, "y2": -0.015 },
    { "eid": "axis_mid", "kind": "line", "x1": -0.02, "y1": 0.0, "x2": 0.14, "y2": 0.0, "construction": true }
  ],
  "constraints": [
    { "type": "coincident", "refs": [{ "eid": "c_left", "point": "center" }, { "eid": "@origin", "point": "center" }] },
    { "type": "concentric", "refs": [{ "eid": "c_left", "point": "center" }, { "eid": "a_left", "point": "center" }] },
    { "type": "concentric", "refs": [{ "eid": "c_right", "point": "center" }, { "eid": "a_right", "point": "center" }] },
    { "type": "coincident", "refs": [{ "eid": "l_top", "point": "start" }, { "eid": "a_left", "point": "start" }] },
    { "type": "coincident", "refs": [{ "eid": "l_top", "point": "end" }, { "eid": "a_right", "point": "end" }] },
    { "type": "tangent", "refs": [{ "eid": "l_top" }, { "eid": "a_left" }] },
    { "type": "tangent", "refs": [{ "eid": "l_top" }, { "eid": "a_right" }] },
    { "type": "equal_radius", "refs": [{ "eid": "a_left" }, { "eid": "a_right" }] },
    { "type": "horizontal", "refs": [{ "eid": "axis_mid" }] },
    { "type": "symmetric", "refs": [{ "eid": "l_top", "point": "mid" }, { "eid": "l_bot", "point": "mid" }, { "eid": "axis_mid" }] }
  ],
  "dimensions": [
    { "name": "D_hole_pitch", "type": "horizontal_distance", "value": 0.12, "unit": "m", "driving": true,
      "refs": [{ "eid": "c_left", "point": "center" }, { "eid": "c_right", "point": "center" }] },
    { "name": "D_pin_dia", "type": "diameter", "value": 0.012, "unit": "m", "driving": true,
      "refs": [{ "eid": "c_left" }] },
    { "name": "D_outer_r", "type": "radius", "value": 0.015, "unit": "m", "driving": true,
      "refs": [{ "eid": "a_left" }] }
  ],
  "intent_summary": {
    "source_is_fully_defined": true,
    "source_constraint_count": 10,
    "source_dimension_count": 3,
    "exported_constraint_count": 10,
    "exported_dimension_count": 3,
    "dropped_external_relations": 0,
    "dropped_drift_constraints": 0,
    "dropped_drift_dimensions": 0
  }
}
```

- **`refs[].point` 允许角色**：`whole`（默认）、`start`、`end`、`center`、`mid`、`left_tangent`、`right_tangent`、`top_tangent`、`bottom_tangent`。
- **原点引用**：`{"eid": "@origin", "point": "center"}`。
- **兼容规则**：允许同时保留 `entity_index` / `entity_index1` / `entity_index2`，但与 `refs[]` 并存时 `validate.py` 会强制核验两者指向一致。
- **出厂门禁（强制满配调用）**：各端导出器返回 `ok=True` 前**必须**调用 `crosscad_ir.verify_export(graph, profile="1.4", source_summary=..., strict_intent=True, expected_baseline=..., rebuilt_baseline=...)`（必传 `source_summary` 触发根特征覆盖核验与 `strict_intent=True` 阻断静默丢意图，禁止裸调）。
- **分档 KPI 与 L4 手性/DOF 不变量**：
  - **A 档（`8Bar_Elevator` 干净靶标）**：`13/13` 几何零退化（端点微缝 `< 1e-7 m`）、意图丢弃披露完整率 **`100%`**（`SKETCH_INTENT_UNEXPORTED = 0`）、可表达非外部引用源驱动尺寸保留率 **`≥ 90%`**、零伪造 `fix` / 零近似改挂；L4 连杆改参须核验**轮廓有向面积手性符号不变**、关键端点角色不错位及**剩余 DOF 一致**。
  - **B 档（Phase 9 野生源件）**：几何零退化 `100%` + 披露完整率 `100%` 为硬门槛，意图保留率单列实测观察值。

---

## 二、四端精确改造清单

### `[TO:SW]` Step 8.2 — `MCP_Solidworks_Mechdog`（先锋首战，`8Bar_Elevator` 验收）

1. **`SolidWorksService.Analyze.cs`**：
   - 将草图导出坐标精度从 **`R6` 提升至 `R9`**（根治下游 Creo `2 µm` 端点微缝）；
   - 新增遍历 `theSketch.RelationManager.GetRelations(0)` / `ISketchRelation.GetEntities()`，导出每条关系的类型（映射至 15 种标准枚举）与挂接实体/点角色（`start`/`end`/`center`/`whole`/`@origin`）；对 `Convert Entities` 产生的外部 `IEdge` / `IFace2` / 基准轴引用显式计入 `dropped_external_relations`，严禁混入 2D `eid`；
   - 升级尺寸读取：经 `IDisplayDimension.GetAnnotation()` → `IAnnotation.GetAttachedEntities3()` / `GetAttachedEntityTypes()` 反查挂接草图图元与点角色，并读取 `GetPosition()`（折算回草图 2D 米制 `position`）；区分驱动尺寸与从动参考尺寸（仅导出 `driving: true` 或显式标定）。
2. **`adapters/claude/thin_ir_mapper.py`（`_sketch_node`）与 `adapters/claude/crosscad_export.py`**：
   - 为 `profile[i]` 分配稳定 `eid`（`e1..eN`）；
   - 写出 `constraints[]`、`dimensions[]`、`sketch_mode: "hybrid"` 与 `intent_summary`（含 `dropped_external_relations`、`dropped_drift_*`）；
   - 返回 `ok=True` 前调用 `crosscad_ir.verify_export()` 自检门禁。
3. **`compiler/solidworks/pycompiler/lowering.py` 与 `SolidWorksService.Sketch.cs`**：
   - 支持基于 `(eid, point)` 精准选中端点/圆心/原点（不只依赖裸 `entity_index`）；
   - 落地两阶段安全落图 + 单条回滚沙箱（检测 `OVER_DEFINED_SKETCH` 或任一受影响端点位移 `> 1e-6 m` 即撤销该单条并累计 `constraints_rolled_back` / `dimensions_rolled_back`）；
   - 在回执中输出 `design_intent_metrics`。
4. **验收门槛**：
   - **`8Bar_Elevator` 13 件 / 19 草图 / 44+ 源驱动尺寸**重导与重建：
     - 13/13 `PASS_STRICT_EXTENDED` 几何零退化，导出微缝 `< 1e-7 m`；
     - `design_intent_metrics` 真实披露全部草图约束/尺寸保留率（目标：非外部引用驱动尺寸保留率 **`≥ 90%`**）；
     - 抽检连杆臂（如 `8Bar_Elevator_joint_arm_big`）修改孔心距驱动尺寸时，圆弧与切线联动保持相切不断裂、重建通过 `final_reload`。

### `[TO:CREO]` Step 8.3 — `MCP_CREO_MechDog`

1. **导出侧对齐（复用既有 `FEAT-235`）**：在 `src/creo_mechdog/crosscad/exporter.py` 中补充写出 `sketch.intent_summary`、`@origin` 与 `verify_export()` 出厂门禁。
2. **消费侧补齐**：在 `sketch_map.py` 与 `compiler.py` 中读取 `eid` / `refs[].point` / `constraints[]` / `dimensions[]`，落地 Intent Manager 逐条试探与 `> 1e-6 m` 单条回滚沙箱，回执输出 `design_intent_metrics`。
3. **验收**：消费 `SW` 导出的带约束 `8Bar_Elevator` Layer 1 包，验证消除原有 `2 µm` 端点微缝（4 件连杆臂升回 `PASS_CORE_STRICT`）且报告真实约束/尺寸保留率。

### `[TO:CATIA]` Step 8.3 — `MCP_CATIA_MechDog`

1. **消费侧**：在草图重建器中解析 `eid` / `refs[].point` / `constraints[]` / `dimensions[]`，调用 `Sketch.Constraints.AddMonoEltCst / AddBiEltCst / AddTriEltCst` 逐条施加并加过约束/`> 1e-6 m` 单条删除回滚。
2. **导出侧**：补齐 CATIA 草图约束/尺寸逆向提取与 `verify_export()` 门禁。
3. **验收**：消费同一套 `8Bar_Elevator` 包并输出 `design_intent_metrics`。

### `[TO:FREECAD]` Step 8.3 — `MCP_FreeCAD_MechDog`

1. **消费侧**：在 `Sketcher::SketchObject` 上按 `(eid, point)` 映射到 `GeoId`/`PosId`，逐条 `addConstraint` 后调 `sk.solve()` 校验自由度与位移（`> 1e-6 m` 或冲突返回非零即 `sk.delConstraint(last_idx)` 单条回滚）。
2. **导出侧**：在 `_freecad_worker.py` 的 `_extract_sketch_profile_si` 同步读取 `sk.Constraints` 写出 `eid`/`constraints[]`/`dimensions[]`/`intent_summary` 并接入 `verify_export()`。
3. **验收**：对 `8Bar_Elevator` 包完成无头重建并输出 `design_intent_metrics`。

---

## 三、回执格式约定

各端完成提交并在主仓 Phase 8 `collab-board` Issue 回帖时，请附：
- 锁定版本与 **40 位 Commit SHA**；
- `crosscad-ir export-verify` 输出摘要（`errors=0`）；
- `8Bar_Elevator`（或本端实测件）`design_intent_metrics` 汇总表：`sketches_total`、`fully_defined_sketches`、`constraints_retained / constraints_exported`、`dimensions_retained / dimensions_exported`、`*_rolled_back`、`dropped_external_relations`。
