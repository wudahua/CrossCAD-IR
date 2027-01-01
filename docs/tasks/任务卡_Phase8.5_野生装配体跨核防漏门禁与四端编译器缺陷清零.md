# 任务卡：Phase 8.5 — 野生装配体跨核防漏门禁与四端编译器缺陷清零

| 项 | 内容 |
| --- | --- |
| **适用阶段** | Phase 8.5（在 Phase 8 `8Bar_Elevator` Wave 2 并行/收尾后立即执行） |
| **治理基线** | `wudahua/CrossCAD-IR` **`@v1.4.5`**（基于 `@v1.4.4` 防漏补丁追加全地形履带滑板车实测护栏；零触碰冻结 `profiles/profile-1.{0..4}.0.json` 与 `conformance/` 58 件标准测试样件） |
| **实证靶标** | 外部反馈野生机械总成 `gripper_assembly`（6 个零件：`base`、`link`、`claw_finger`、`spider`、`bolt`、`nut` + 1 个装配 `gripper_assembly`） |
| **协同总线** | 待 Wave 2（Issue #124）收官后在最新活跃 `collab-board` 派发；端侧汇报继续遵守 `[FROM:<本端>]` 短卡与 `final_reload` 证据底线 |

---

## 一、事故根因总账（为什么 6 件 + 1 装配未能四端闭环）

本次实测并非单一方缺陷，而是**三层漏洞叠加**导致的典型野生工程件跨核事故：

1. **`CrossCAD-IR` 契约主仓（`@v1.4.3` 已存在漏洞，由 `@v1.4.4` 率先封堵）**：
   - 根级未设 `additionalProperties: false`，节点级无未知字段告警，`fillet_policy: "legacy"`、`flip_side_to_cut: true`、`region_indices: [0]` 与塞满 SW Layer-0 原生 `skseg:*` / `segment_index` / `owner_feature` 的 `region_anchors` 在旧校验器下 7/7 假绿灯通过；
   - `extrude.draft_angle` 有备注无方向消歧校验，`flip_side_to_cut` 与多轮廓草图 `region_anchors` 尚未跨四核正式标定；
   - `baseline.compare()` 此前未展平 `EXCHANGE_PROFILE §7.2` 定义的嵌套 `mass_properties.*` 基准，诱发目标端把 `-43.7%` 体积错件读成 `UNKNOWN`。
2. **源端 `MCP_Solidworks_Mechdog`**：收紧器 `tighten_ir_to_profile("1.4")` 漏筛 Layer-0 字段且在 `allow_partial=True` 下静默删掉 `bolt n10 (split_line)` 未入 `compatibility.json`；工具接口存在 `SW-1/2/3/5` 体验缺陷。
3. **目标三端 MCP（`Creo` / `CATIA` / `FreeCAD`）**：除各自纯编译器 lowering Bug 外，部分实现违背 Fail-Closed 铁律（静默吞掉未支持的 `extrude` 子字段、`baseline=UNKNOWN` 或跳边降级仍返 `ok=true`）。

> **`CrossCAD-IR @v1.4.4` 已落地的防漏门禁**：
> - 根级未知字段 → `UNDECLARED_VENDOR_FIELD`（Error，`validate()` 直接拒收）；
> - 节点级未知字段 → `UNDECLARED_VENDOR_FIELD`（Warning in `validate()`；`verify_export(..., strict_fields=True)` 默认直接拒收）；
> - `region_indices` / `region_index` / `loop_index` / `contour_index` / `segment_index` / `segment_id` / `edge_id` 及 `region_anchors` 内 `loops` / `owner_feature` / `curve_id` / `skseg:*` → `TOPOLOGY_INDEX_IN_EXCHANGE`（Error）；
> - `extrude.flip_side_to_cut=true` → `GAP_UNSUPPORTED_SUBMODE`（GAP）；`extrude.draft_angle > 0` 缺显式布尔 `draft_outward` → `GAP_EXT_PRECONDITION_FAILED`（GAP）；纯净 2D `region_anchors` 与带显式 `draft_outward` 的 `draft_angle` 发出 `UNCALIBRATED_EXTRUDE_SUBMODE`（Warning，提醒未标定端必须 Fail-Closed）；
> - `baseline.normalize_baseline_dict()` 自动展平嵌套 `mass_properties.*` 与 `bbox_meters`/`bbox`，错件稳定判 `FAIL`、缺 `tight_bbox_m` 稳定判 `UNKNOWN`。

---

## 二、`[TO:ALL]` 三条强制 Fail-Closed 铁律

1. **升锁 `@v1.4.4`**：导出端返回 `ok=True` 前**必须**调用 `crosscad_ir.verify_export(graph, profile="1.4", source_summary=..., strict_intent=True, strict_fields=True)`（禁止裸调、禁止绕过 `strict_fields`）。
2. **未实现子字段一律编译期拒编**：编译遇到任何未知字段、未标定 `flip_side_to_cut=true`、`region_anchors` 或无对应 lowering 的 `draft_angle`，**必须**在零原生 CAD 调用前返回 `CROSSCAD_GAP_REJECTED` / `GAP_UNSUPPORTED_SUBMODE`（以 `CREO-3` 为标杆）。
3. **禁止假通过**：
   - `baseline_verdict` 为 `FAIL` 或 `UNKNOWN` 时，**严禁**返回 `ok=true`（至少返回 `ok=false` 或显式 `status="unverified"` + 非零失败标记）；
   - 多边圆角/倒角出现 `skip_failed` 或仅部分边生效时，**严禁**静默返回 `succeeded`，必须输出 `degraded=true`、`attempted_edges`、`succeeded_edges` 与 `skipped_edges` 并降级状态。

---

## 三、四端精确整改清单

### `[TO:SW]` — `MCP_Solidworks_Mechdog`

1. **收紧器 `tighten_ir_to_profile("1.4")` 清漏与多轮廓处理（P0）**：
   - 彻底剔除/阻断 `fillet_policy`、`region_indices`、`region_index` 及 `region_anchors` 内全部 Layer-0 属性（`loops`、`owner_feature`、`curve_id`、`segment_index`、`segment_id`、`edge_id`、`skseg:*`）；
   - 对共享多轮廓草图（如 `spider n3`），优先**自动拆解为各自独立的单封闭轮廓草图 + 对应拉伸特征**（不依赖 `region_anchors` 即可四核 100% 互通）；确实无法安全拆解的显式写入 `compatibility.json` 的 `gaps[]`，严禁伪装 `Core: 100%, GAP: 0`。
2. **禁止静默删特征与满配 `verify_export`（P0）**：
   - `allow_partial=True` 下被剔除的特征（如 `bolt n10 split_line`）必须记入 `source_summary.accounted_gap_roots` 与 `compatibility.json` 的 `gaps[]`；
   - 出厂前调用 `verify_export(..., profile="1.4", source_summary=..., strict_intent=True, strict_fields=True)`。
3. **统一 `parts/*.baseline.json` 与 `manifest.json` 规范（P1）**：
   - 导出高精度 `R9` 以上扁平字段（含 `tight_bbox_m` via `GetExtremePoint`、`volume_m3`、`surface_area_m2`、`center_of_mass_m`、`inertia_com_kg_m2`）；
   - `manifest.json` 统一补齐 `path` + LF 归一化 `sha256` 与 `baseline_sha256`（对标 `sw_8bar_elevator_assembly_v14/manifest.json`）。
4. **工具接口修复（`SW-1 / SW-2 / SW-3 / SW-5`）**：
   - `analyze_model` 返回严格标准 JSON（禁止单引号 Python dict 文本）；
   - 去重刷屏 advisory 告警；
   - 装配回执补齐 `component_name_map` 与逐实例 4×4/13 元组位姿摘要。

### `[TO:CREO]` — `MCP_CREO_MechDog`

1. **`CREO-1`（纯编译器 Bug · P0）**：修复 `base.ir.json` 标准多特征圆周阵列 `n9 circular_pattern(features=["n6", "n8"], count=3)` 因中间夹有草图 `n7` 而报错——构造 `feature_group` 时自动把连续特征间依赖的草图并入组（或传 `include_between=true`）。
2. **`CREO-2`（P0）**：对未标定或方向二义的 `extrude.flip_side_to_cut=true` 与缺 `draft_outward` 的 `draft_angle` 在编译期严格 Fail-Closed 拒编（保持与 `CREO-3` 同等纪律）；若后续要支持 `flip_side_to_cut`，须附 SW ↔ Creo 外扩锥面方向实机对拍数据。
3. **`CREO-4`（P1）**：针对圆柱端面整圈边被裂为 2 条半圆边 + 纵向接缝边导致 `near` 3 边 `1e-6 mm` 等距打平（`bolt n7`），增加同圆弧共轴整圈链合并（full-circle chain merge）消歧规则，优先剔除纵向接缝边。
4. **`CREO-5`（P1 治理违规）**：`claw_finger` 64 边 0.15 mm 圆角退化为 `sequential + skip_failed`（仅建出 21/64 边）时，严禁静默返 `succeeded`；必须如实返回 `degraded=true` 与跳边计数。
5. **`CREO-6 / 7 / 8`（P2 会话与体验）**：完善后台 `building_worker` 排队机制、在 `creo_get_job` 回执中补齐 `inspection_summary`，并加强多进程会话锁隔离。

### `[TO:CATIA]` — `MCP_CATIA_MechDog`

1. **`CATIA-4`（P0 假通过 · 最高优先）**：
   - 升锁 `@v1.4.4` 并复用 `crosscad_ir.baseline.compare()`（自动展平嵌套 `mass_properties.*`）；
   - `baseline_verdict` 为 `FAIL` 或 `UNKNOWN` 时严禁返回 `ok=true`；
   - 对未实现的 `extrude.flip_side_to_cut`、`draft_angle`、`region_anchors` 在零原生调用前返回 `CROSSCAD_GAP_REJECTED`。
2. **`CATIA-1`（纯编译器 Bug · P0）**：`link`（仅 3 个标准节点，SW/Creo/FreeCAD 三家全过）16 边 0.1 mm 圆角崩溃——在喂给 `Fillet` 前对几何距离 `< 1e-6 mm` 的重合拓扑边执行去重。
3. **`CATIA-2`（纯编译器 Bug · P0）**：`base`（SW/FreeCAD 全过）执行多特征 `circular_pattern` 后 22 个圆角锚点偏移 `3.16~9.01 mm`——排查并修复 CATIA 多特征 `CircPattern` 轴线/角度与子特征关联几何定位。
4. **`CATIA-3`（纯编译器 Bug · P1）**：基准面草图的 `through_all + reversed` 切除（`nut` / `spider`）在 CATIA Pocket 上切空——自动 fallback 为跨越当前实体包围盒对角线的显式深度（勿仅写在报错文案里而不执行）。
5. **`CATIA-5 / 6 / 7 / 8`（P1 工具接口缺陷）**：
   - 将仓内已有的装配编译入口正式接通到公开 `catia_execute_ir` 工具（支持 `document_type="assembly"`）；
   - 对非 ASCII（中文）文件路径增加 `SaveAs` 前预检与 `ascii_fallback` 临时文件名回退；
   - 清理失败回执尾部拼接的非 JSON 文本 `\n\n[MCP isError=true]`，确保工具返回恒为合法 JSON。

### `[TO:FREECAD]` — `MCP_FreeCAD_MechDog`

1. **`FC-1 / FC-2 / FC-7`（P0 静默吞字段 + 缺基线门禁 · 最高优先）**：
   - `_compile_part_shape` 遇未实现的 `extrude.draft_angle`、`flip_side_to_cut`、`region_anchors` 必须立即触发离线 `CROSSCAD_GAP_REJECTED`，严禁静默忽略直切输出 `-43.7%` / `-88.6%` 错件；
   - 升锁 `@v1.4.4`，在执行入口支持显式 `baseline_file` 并自动识别同目录 `<key>.baseline.json`，复用 `crosscad_ir.baseline.compare()` 阻断错件 `ok=true` 落盘。
2. **`FC-3`（纯编译器 Bug · P1）**：`claw_finger` 64 边 0.15 mm 圆角触发 OCCT `Standard_TypeMismatch: TopoDS::Vertex`——增加切线边分组/分批倒角容错策略；若仍存在跳过边必须如实上报 `degraded=true` 与失败边明细，严禁静默返成功。
3. **`FC-4 / FC-6`（P1 装配与质心健壮性）**：装配构建器对单组件失败增加异常隔离与结构化逐件失败清单；`Part.Compound` 缺失 `CenterOfMass` 时改用各子实体体积加权质心计算。
4. **`FC-5`（P2 参数化树保持评估）**：记录并评估带 `fillet` / `circular_pattern` 特征在 OCCT 路径下退回单 `Part::Feature` B-Rep 的改进路线（保持 `PartDesign` 可编辑树）。
5. **`FC-8 / FC-9`（P2 接口体验）**：优化 `ir_json` vs `ir_file` 参数互斥/缺失错误提示，清晰披露当前加载的 addon 版本号。

---

## 四、后续 `RFC-004 / Profile 1.5.0` 候选晋升池

上述 3 类高频野生建模能力在四端完成上述缺陷清零与实机标定后，拟纳入 **`RFC-004 / Profile 1.5.0`**：

1. **`extrude.draft_angle` + `draft_outward` + `flip_side_to_cut`**：校准拉伸内嵌拔模内外方向符号与螺栓/螺母六角头外侧拔模切除语义（四核体积误差 `< 1e-4`）。
2. **`extrude.region_anchors`（纯净 2D 内点版）**：仅保留 `sketch.frame` 权威系下 `point_2d` / `interior_point` + `excluded_regions`，永久禁用 `region_indices` 与任何 Layer-0 私有拓扑字段。
3. **`edgeAnchor` 整圆环边语义 + `crosscad-package/1` Schema**：新增可选 `full_loop: true` / `adjacent_normals` 解决圆柱跨核裂边打平，并为 `manifest.json` 与 `baseline.json` 提供正式 Draft 2020-12 JSON Schema。

---

## 五、回执验收标准

各端完成上述整改并回归 `gripper_assembly` 6 件 + 1 装配后，请回帖附上：
- 锁定 `CrossCAD-IR @v1.4.4` 与端侧 40 位 Commit SHA；
- `bolt`/`nut`/`spider` 拦截验证回执（确认未标定子字段零静默吞掉、错误体积绝不返回 `ok=true`）；
- `base` / `link` / `claw_finger` / `gripper_assembly` 四核实机对比表（`final_reload` 体积、表面积、质心、包围盒误差及是否发生 `degraded`）。

---

## 六、`v1.4.5` 增补：全地形履带滑板车（34 零件 + 89 组件总成）实测护栏与 `[TO:SW] v0.36.4` 专项修复清单

基于 34 零件 + 89 组件 / 179 配合野生重型总成（`dtv_complete`：`28/34 PASS_STRICT_EXTENDED`）的反馈审计，`CrossCAD-IR v1.4.5` 已补齐以下护栏：
- **`C1` 扭转扫掠阻断**：`sweep` / `surface_sweep` 出现 `|twist_angle| > 1e-12` 或非恒定 `twist_ctrl` / `twist_control_type` / `orientation` 一律报 **`GAP_UNSUPPORTED_SUBMODE`**（与 `profile-1.4.0.json` 一致，封堵“无扭转直扫冒充 10 匝弹簧”）；
- **`C2 / C8` 双向薄壁与阵列字段治理**：`extrude` 增补 `thin_thickness2`（`two_direction` 必填正数）并对 `thin=true` 发 `UNCALIBRATED_EXTRUDE_SUBMODE` 告警；`curve_pattern` 的 `tangent_to_curve`/`align_to_curve`/`offset_curve`/`flip=true` 及非默认 `revolve.revolve_type` 一律报 `GAP_UNSUPPORTED_SUBMODE`；`linear_pattern.flip=true` 报错；无害默认值（`revolve_type="one_direction"`、`flip=false`）由 `normalize()` 显式透明清理；
- **`C7` 原点锚点核验收紧**：`origin_anchor_verified=true` 强制核验 `kind`（`datum_plane` 必填单位 `dir`；`cylinder`/`circle`/`cone` 必填单位 `dir` + 正 `radius`；`sphere` 必填正 `radius`）；装配 `mate` 非基准面局部原点平面锚点（`kind="plane"`）额外发 **`ORIGIN_ANCHOR_AMBIGUOUS`** 告警；
- **`C5 / C6` 规范补强**：`spec/UNITS_AND_FRAMES.md §3.1` 增补非零偏移基准面换算真值表；`spec/GOVERNANCE.md §5.5` 写死“严禁导出收紧器静默剥离非默认几何语义字段”。

### `[TO:SW]` `v0.36.4` 专项修复清单（`P1 ~ P7`）

1. **`P1`（P0 回归 Bug · `Belt1-23 / Belt3-27 / Belt4-28`）**：恢复 `extrude(boss, end="mid_plane", thin=true)` 薄壁中面拉伸在 `v0.12.x` 的正常建模能力（当前 `v0.36.3` 原始 Layer-0 图直跑同样 `EXTRUSION_FAILED` 或偏侧）。
2. **`P2`（P0 导出方向换算 · `blocchetto_anteriore / cylinder / piston`）**：`tighten_ir_to_profile` 对 `auto_generated=true` + `ref.datum`（无 `ref.face`）+ `dot(n_f, n_d) < -0.9` 的草图翻转 `extrude.reversed` 时，去掉 `|offset| <= 1e-9` 限制（严格对齐 `UNITS_AND_FRAMES.md §3.1`）。
3. **`P3 / P4`（P0 反静默丢语义 · `spring × 3`）**：`tighten_ir_to_profile("1.4")` 遇 `|twist_angle| > 1e-12`、`twist_ctrl`、`tangent_to_curve=true`、`offset_curve=true`、`flip=true` 等非默认几何字段时**必须保留并 Fail-Closed 报 `GAP_UNSUPPORTED_SUBMODE`**，严禁静默删字段伪造 `gaps=[]`（无害 `revolve_type="one_direction"` 与 `flip=false` 可显式归一，`geometry_pattern` 放入 `extensions.solidworks`）。
4. **`P6.2 / P6.3`（P0 装配分析回归）**：恢复 `save_analysis(assembly)` 输出装配 `ir.graph`；修复 `recipe.mates[].entities[].params[0:3]` 退化为组件原点 `[0,0,0]` 的回归（恢复真实配合面采样点，消除 40 个 `FAKE_ZERO_ANCHOR` / `ORIGIN_ANCHOR_AMBIGUOUS`）；`belt_chain` 与 `derived_from="belt"` 显式记入 `compatibility.json` `gaps[]`。
5. **`P7`（P1 自动图可移植性）**：`puleggia` / `puleggia_drive` 自动图将中文命名引用 `revolve.axis_ref="基准轴1"` 解析为标准基准面交线 `axis: {"datums": ["top", "right"]}`（或草图 2D `axis`）。
