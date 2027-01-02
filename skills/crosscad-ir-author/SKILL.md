---
name: crosscad-ir-author
description: Author, validate, and offline self-heal CrossCAD-IR 1.4 (Profile 1.4.0) parametric feature-graph JSON from natural-language mechanical design requirements, ready for execution and L4 in-place editing on SolidWorks, Creo, CATIA, and FreeCAD.
---

# CrossCAD-IR 1.4 建模编写与离线自愈指南

本 Skill 用于指导大模型 / AI Agent 从**自然语言机械设计需求**直接生成合法、可跨内核执行、支持 L4 原位参数修改的 **`CrossCAD-IR 1.4`（`Profile 1.4.0`，40 节点）** Layer 1 特征图 JSON，并在投递任何真实 CAD 之前完成**纯离线校验与自愈闭环**（零 CAD 依赖）。

> **核心纪律**：`validate` 与 `normalize` 严格分离（零隐式归一化）。所有新生成的 IR 必须直接通过 `crosscad-ir validate --profile 1.4`（`ok: true`、`errors: []`、`gaps: []`），严禁寄希望于执行端帮你隐式改写。

---

## 1. 四步闭环工作流

1. **需求拆解与坐标系规划**
   - 确认交付类型为**零件**或**装配**（禁止混写）。
   - 将全部尺寸从 mm 换算为 **米（m）**，将除 `circular_pattern.angle_deg` 外的所有角度换算为 **弧度（rad）**。
   - 规划特征树顺序、各草图右手系 `frame = {origin, xdir, ydir}` 与关键解析校验值（理论体积、包围盒 `[min, max]`、对称轴质心 `COG`）。
   - 查节点字段与子模式：[references/node_catalog_1_4.md](references/node_catalog_1_4.md)。

2. **生成纯 Layer 1 `crosscad-ir/1.4` JSON**
   - 严格遵守下方 **10 条生成即对铁律**；优先参考 [examples/](examples/README.md) 中最接近的黄金示例（Few-Shot）。
   - 文件统一保存为 **UTF-8（无 BOM）+ LF 换行**，装配包采用 `crosscad-package/1` 目录结构（`manifest.json` + `parts/*.ir.json` + `assemblies/*.ir.json`）。

3. **离线自愈检查（最多 3 轮修至 `ok: true`）**
   ```bash
   # 推荐：结构化诊断 + 修复计划 + 非阻塞风险提醒
   python skills/crosscad-ir-author/scripts/self_heal_check.py draft.ir.json --json

   # 等价官方校验器（支持单文件或 crosscad-package/1 目录）
   crosscad-ir validate draft.ir.json --profile 1.4 --json
   ```
   - 一次读取全部 `repair_plan[]`，按 [references/error_self_heal_playbook.md](references/error_self_heal_playbook.md) **一次性修完所有报错**再重跑，不要一次只改一条。
   - 仅在**迁移旧版 1.0–1.3 草稿**时显式执行归一化（另存新文件后再校验）：
     ```bash
     python skills/crosscad-ir-author/scripts/self_heal_check.py old.ir.json --apply-safe-normalize fixed.ir.json --json
     # 或官方命令：
     crosscad-ir normalize old.ir.json --out fixed.ir.json --target 1.4
     crosscad-ir validate fixed.ir.json --profile 1.4
     ```
   - 检查 `advisories[]` 中的非阻塞提醒（如疑似 mm 量级、`combine` 工具体漏 `merge_result: false`、钣金跨四端 GAP、扫掠圆弧缺 `driving_radius: true`）。

4. **物理量解析复算与四端投递**
   - 对照需求逐项手算核验：**体积量级**、**包围盒正负区间**（确认没拉反）、**对称轴 `COG`/`Ixy`/`Ixz` 归零**、**螺纹大径/底孔径关系**。
   - **出厂双门禁（`v1.4.4/v1.4.5`）**：单文件必过 `crosscad-ir export-verify draft.ir.json --strict-intent`（默认开启 `strict_fields=True`，拦截 `UNDECLARED_VENDOR_FIELD`）；装配/多文件交换包必过 `crosscad-ir package verify path/to/pkg_dir --strict-export --strict-intent --strict-fields`。
   - 确认通过后，投递至 SolidWorks / Creo / CATIA / FreeCAD 任一 MCP 执行（`final_reload` 保存重载 + `baseline.compare`），并在后续需要时执行 L4 原位参数改写。

---

## 2. 十二条生成即对铁律（对齐 `Profile 1.4.0`、2.0 设计意图层与 `v1.4.5` 护栏）

1. **协议头与小写标识**
   - 新图固定写：`"schema_version": "crosscad-ir/1.4"`、`"profile_version": "1.4.0"`、`"units": "meters"`、`"extrude_direction_basis": "sketch_frame"`。
   - 全部协议标识严格保持小写（`crosscad-ir/1.4`、`crosscad-package/1`、`crosscad-evidence/1`、`crosscad-edit-trial/1`）。
   - 使用扩展字段时必须同步在顶层 `extensions_used[]` 声明命名空间（关键几何扩展还要写入 `extensions_required[]`）。

2. **SI 单位与唯一角度例外**
   - 长度一律 **米（m）**（如 `80 mm → 0.08`、`M10×1.5 → major_diameter: 0.01, pitch: 0.0015`）。
   - 角度一律 **弧度（rad）**（`90° → 1.5707963268`、`5° → 0.0872664626`、`draft.angle ∈ (0, pi/2)`）。
   - **唯一例外**：`circular_pattern.angle_deg` 使用 **度 `(0, 360]`**。

3. **节点 ID、后向引用与紧邻草图**
   - `id` 必须全局唯一且匹配 `^[a-z][a-z0-9_]{0,27}$`（纯小写 ASCII）。
   - 所有节点引用（`sketch`、`path`、`surface`、`surfaces`、`feature`、`features`、`profiles`、`bodies`、`main_body`、`tool_bodies`、`ref.attach.curve`）只能指向**严格更早出现**的节点。
   - **精确 8 类紧邻草图消费节点**：`extrude`、`revolve`、`rib`、`helix`、`sheet_metal`、`sketched_bend`、`surface_extrude`、`surface_revolve`——其引用的 `sketch` 必须紧邻在上一位（`idx - 1`）。
   - `sweep` / `surface_sweep` 不要求紧邻，但要求 `sketch` 与 `path` 为两个**不同**的前序节点。

4. **零件 / 装配隔离与装配配合规范**
   - 零件节点与装配节点（`component`、`mate`）**严禁混在同一张图**。
   - 装配图推荐显式写 `"document_type": "assembly"`，且所有 `component` 必须排在所有 `mate` 之前。
   - `component.transform` 为 13 元组 `[R3x3, tx, ty, tz, scale]`（默认 `"rotation_order": "row_major"`），要求正交误差 `≤ 1e-5`、`det(R) = +1`、`scale = 1.0`；严禁手性镜像（`det(R) ≈ -1`），对称件应另建镜像零件。
   - `mate` 的 `distance`（米）与 `angle`（弧度）数值字段统一写 **`"value"`**（禁私有 `distance`/`angle` 键）；`concentric` 为无向同轴**省略 `"alignment"`**；实体平面锚点 `anchor.dir` 必须指向**实体外法向**；原点基准面配合必须提供 `kind: "datum_plane"`、单位 `dir` 与 `origin_anchor_verified: true`。

5. **禁用拓扑索引，全面使用几何锚点**
   - Layer 1 严禁在节点或锚点内出现 `face_index`、`edge_index`、`edge_indices`、`edge_conditions`、`select_all_edges`。
   - 全部边/面引用使用 `{kind, near, dir?, length?, radius?}` 几何锚点；`near` 为 `[0, 0, 0]` 时必须核实后显式标注 `"origin_anchor_verified": true`，否则触发 `FAKE_ZERO_ANCHOR`。
   - 若上游无法唯一解析几何锚点，显式标 `"anchor_unresolved": true`（触发 GAP，严禁伪造坐标）。

6. **右手系草图帧与 `sketch_frame` 方向**
   - 每个 `sketch` 必填显式 `frame: {"origin": [...], "xdir": [...], "ydir": [...]}`，`||xdir|| - 1`、`||ydir|| - 1`、`|xdir · ydir|` 均 `≤ 1e-6`。
   - 草图法向 `n_f = xdir × ydir`；在 `extrude_direction_basis: "sketch_frame"` 下，`reversed: false → +n_f`、`reversed: true → -n_f`，无偏移面分叉例外。
   - `box` 省略 `ref` 时规范默认 `front`（沿 `+Z`），但**强烈建议显式写出** `"ref": {"datum": "front", "offset": 0.0}`（或显式 `"top"`/`"right"`）。

7. **`1.3 / 1.4` 禁用旧别名与必填语义**
   - `extrude`：统一用 **`end`**，禁用 `end_condition`。
   - `surface_cut`：统一用 **`side: "positive" | "negative"`**，禁用 `flip` / `flip_side`。
   - `var_fillet`：`control_points`（`≥2` 项，`ratio` 与 `point` 互斥）**XOR** `start_radius + end_radius`，禁用 `radii`。
   - `rib`：必填 `direction`（`normal_to_sketch` / `parallel_to_sketch`），禁用 `mode` / `flip_material`；`parallel_to_sketch` 必填面内单位 `material_direction`；`normal_to_sketch` 且 `thickness_side ∈ {side1, side2}` 必填面内单位 `thickness_direction`（不得与 `symmetric: true` 混用，且 `thickness_side: "both"` 时禁写 `thickness_direction`）。
   - `surface_offset`：开放曲面片，`closed` 只能为 `false`（缺省 `false`）。
   - `surface_revolve`：必填 2D 非退化 `axis: {x1, y1, x2, y2}`。
   - `draft`：`neutral_plane` 在 `datum` 与 `faceAnchor(kind="plane")` 间严格互斥，`pull_direction` 为世界单位向量，`angle ∈ (0, pi/2)`（反向拔模请取反 `pull_direction`）。

8. **`Profile 1.4.0` 新特性精确约束**
   - **`hole.thread`**（内螺纹元数据，`ΔV = 0`、`ΔA = 0`）：必填 `designation`、`major_diameter > hole.diameter`、`pitch > 0`；**`through_thread: true`（要求 `hole.through: true`）与 `depth` 互斥**；盲螺纹必填 `0 < depth ≤ hole.depth`。
   - **`hole.points[]`**（多孔板，与 `point` 互斥）：非空 3D 点集，任意两点间距 `> 1e-6 m`；`≥2` 点且给出 `axis` 时须共面垂直于 `axis`（偏离 `≤ 1e-5 m`）。
   - **`cosmetic_thread`**（独立装饰螺纹，节点 #40，`ΔV = 0`、`ΔA = 0`）：`placement ∈ {"external", "internal"}`，`face` 须为 `kind: "cylinder"`；盲螺纹必填 `depth > 0` **且** `start_face(kind="plane")`；贯通 `through: true` 禁写 `depth`；若提供 `minor_diameter` 须 `0 < minor_diameter < major_diameter`。
   - **`sketch.ref.attach`**（关联依附草图，与 `datum`/`face`/`plane` 互斥）：`{kind: "curve_normal" | "point_on_curve", curve, at: "start" | "end" | 0..1, normal_offset?}`；`curve_normal` **禁写** `normal_offset`，且初始 `frame.origin` 与 `P(at)` 误差 `≤ 1e-5 m`、`n_f` 与 `±tangent(at)` 共线 `|dot| ≥ 1 - 1e-4`；`point_on_curve` 的 `frame.origin` 与 `P(at) + normal_offset * n_f` 误差 `≤ 1e-5 m`。
   - **可编辑圆弧**：在 `arc` / `arc_3point` 上声明 `"driving_radius": true`（可配 `"lock_center": true`、`"lock_angles": true`；`arc` 若带 `radius` 须与端点半径一致 `≤ 1e-6 m`），消除跨内核半径参数歧义。

9. **多体布尔与四端兼容策略**
   - 被 `combine.tool_bodies[]` 引用的前置 `extrude(boss)` **必须显式标注 `"merge_result": false`**，否则工具体在建出时即被吞并。
   - **钣金节点（`sheet_metal` / `sketched_bend` / `edge_flange`）**在 SolidWorks / Creo 上支持实体级互通，但在 **CATIA / FreeCAD 上会显式报 `GAP_NO_SHEET_METAL_GEOMETRY`**；若需求要求**四端全通**，优先采用纯实体 `sketch` + `extrude` 方案或明确告知用户该 GAP。
   - 闭合样条（`spline` + `closed: true`）属跨内核近似节点（Parasolid / Granite / OCCT 存在微小插值差异，需按 `approximated` 档预期误差）。

10. **防静默出错的解析自检清单**
    - 确认没有把 mm 数值直接当 m 写入（检查所有长度字段是否合理在 `1e-4 ~ 5.0 m` 量级）。
    - 确认 `cut` / `hole` 方向指向实体内部（`extrude.reversed` 或 `hole.axis`）。
    - 确认草图闭合轮廓无自交、焊缝间隙 `≤ 0.01 mm`（`1e-5 m`）。
    - 确认 `thicken` `side: "both"` 表示单侧 `T`（总厚 `2T`），而非总厚 `T`。

11. **2.0 双轨草图设计意图编写铁律（`sketch_mode: "hybrid"`）**
    - 对可改参草图，优先同时提供精确 `profile` 几何坐标（剥离后仍可 100% 重建几何）与声明式意图层：`profile[i].eid`（匹配 `^[a-z][a-z0-9_]{0,27}$` 且图内唯一）、`constraints[]`（15 类枚举）、`dimensions[]`（8 类 SI 米/弧度驱动尺寸，`driving: true`）、以及 `intent_summary`（如实对账 `source_*` / `exported_*` / `dropped_*`）。
    - 严格遵守 **`1e-5 m` / `1e-4 rad`** 几何一致性（失配报 `SKETCH_INTENT_DRIFT`）；**宁丢不假**——无法用 `{eid, point}` 精确表达的锚点（如 `virtual_sharp` 虚拟交点或外部引用）严禁近似改挂邻近端点，必须计入 `dropped_external_relations`（未披露报 `SKETCH_INTENT_UNEXPORTED`）。
    - **严禁伪造 `fix`**：仅在源模型真实存在固定关系时导出 `fix`，禁止用人工 `fix` 刷高 `fully_defined_sketches`。

12. **`v1.4.4 / v1.4.5` 野生禁区与整包门禁**
    - 严禁在根级或节点级混入未声明私有键（触发 `UNDECLARED_VENDOR_FIELD`，`export-verify` 默认阻断）；厂商元数据一律收进 `extensions.<cad>` 并在 `extensions_used[]` 声明。
    - 严禁在无校准前提下发出：`extrude.flip_side_to_cut=true`、缺显式 `draft_outward` 的 `draft_angle > 0`、`sweep`/`surface_sweep` 非零 `twist_angle` 或非恒定 `twist_ctrl`/`orientation`、`curve_pattern.{tangent_to_curve,align_to_curve,offset_curve,flip}=true` 或非默认 `revolve_type`（离线触发 `GAP_UNSUPPORTED_SUBMODE` / `GAP_EXT_PRECONDITION_FAILED`）。
    - 装配 `mate` 若采用原点 `near: [0,0,0]` 的 `kind: "plane"` 锚点会触发 `ORIGIN_ANCHOR_AMBIGUOUS`，应改为非原点真实面内采样点或标准 `kind: "datum_plane"` + 单位 `dir`。
    - 多文件交换包禁止手工拼写或漏写 `gaps[]` / `nodes` / SHA-256，提交前必跑 `crosscad-ir package verify <pkg_dir> --strict-export --strict-intent --strict-fields`。

---

## 3. 离线自愈命令速查

| 场景 | 命令 |
| --- | --- |
| 校验单份 Draft 并生成修复计划 | `python skills/crosscad-ir-author/scripts/self_heal_check.py draft.ir.json --json` |
| 校验装配包目录（含 `crosscad-package/1` 整包体检） | `python skills/crosscad-ir-author/scripts/self_heal_check.py path/to/pkg_dir --json` |
| 批量校验目录下全部 `*.ir.json` | `python skills/crosscad-ir-author/scripts/self_heal_check.py dir/ --batch --json` |
| 严格模式（提醒也视作非零退出） | `python skills/crosscad-ir-author/scripts/self_heal_check.py draft.ir.json --strict-advisories` |
| 显式归一化旧草稿并重验 | `python skills/crosscad-ir-author/scripts/self_heal_check.py old.ir.json --apply-safe-normalize fixed.ir.json --json` |
| 官方 CLI 校验（零隐式归一化） | `crosscad-ir validate draft.ir.json --profile 1.4 --json` |
| 出厂自检（L0 + 意图审计 + 禁私有字段） | `crosscad-ir export-verify draft.ir.json --strict-intent` |
| 整包离线体检（Manifest Schema / SHA-256 / 断链 / 域隔离） | `crosscad-ir package verify path/to/pkg_dir --strict-export --strict-intent --strict-fields --check-dof` |
| 零 CAD 离线装配 6-DOF 自由度静态体检（可模拟解锁指定配合） | `crosscad-ir dof-audit path/to/pkg_or_assembly.ir.json [--exclude-mate MATE_ID]` |
| 实机回读几何基线对比 | `crosscad-ir baseline compare expected.baseline.json actual.baseline.json --tier core_strict` |

---

## 4. 四端执行与 L4 无状态改参衔接

通过离线自愈后的同一份 `crosscad-ir/1.4` / `1.5` 文件可直接投递至四端 MCP（依赖锁建议 **`@v1.5.1`**，100% 向后兼容 `@v1.5.0` / `@v1.4.x`；商用三端与 FreeCAD 均支持 2.0 双轨草图意图与 `export-verify` 门禁）：

| 目标端 | 仓库 | 适用说明 |
| --- | --- | --- |
| SolidWorks | `MCP_Solidworks_Mechdog` | L0/L1/L3/L4 全通（`@v1.4.5` 已对齐）；含原生钣金、`driving_radius` + `attach` 与 `180°` 光滑缝源头净化 |
| Creo | `MCP_CREO_MechDog` | L0–L4 全通（当前锁 `@v1.4.4`）；含原生钣金与 `driving_radius` + `attach` |
| CATIA V5 | `MCP_CATIA_MechDog` | L0–L4 全通（待直升 `@v1.4.5`）；钣金显式报 `GAP_NO_SHEET_METAL_GEOMETRY`；含 `driving_radius` + `attach` |
| FreeCAD | `MCP_FreeCAD_MechDog` | 第 4 端（`@v1.4.5` 已对齐）；钣金与 `surface_revolve` 显式报 GAP；支持双轨草图意图与 `180°` 光滑缝预筛 |

**让生成件天然支持 L4 二次改参的 3 个关键习惯**：
- 可改参草图统一写 `sketch_mode: "hybrid"` 并为关键几何特征赋予命名 `dimensions[i]`（例如 `plate_width` / `flange_od` / `arm_path_radius`），使 L4 `dimensions[i].value` 原位改参具备唯一明确靶标。
- 扫掠/曲线路径圆弧一律加 `"driving_radius": true, "lock_center": true, "lock_angles": true`，避免改半径时出现 0 参数或双尺寸歧义。
- 随动截面与端头凸台草图一律用 `ref.attach`（`curve_normal` / `point_on_curve`）挂靠在前序路径曲线上，而非写死静态坐标。

---

## 5. 目录与参考导航

- **40 节点与草图图元速查表**：[references/node_catalog_1_4.md](references/node_catalog_1_4.md)
- **全部校验码与 GAP 自愈修复手册**：[references/error_self_heal_playbook.md](references/error_self_heal_playbook.md)
- **离线自愈检查脚本**：[scripts/self_heal_check.py](scripts/self_heal_check.py)
- **6 套通过门禁的黄金 Few-Shot 示例**：[examples/README.md](examples/README.md)
