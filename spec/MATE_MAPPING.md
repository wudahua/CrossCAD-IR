# 三方装配配合映射真值表（SW / Creo / CATIA）

> 来源：Creo 10 实机标定（`MCP_CREO_MechDog` `MATE_ALIGNMENT_CALIBRATION.md`，MIT）与 CATIA V5-6R2022 B32 SP6 两轮探针实测（2026-12-26，ADR-009）。

## 1. 三方配合映射表

| IR `mate_type` | SolidWorks 原生 | Creo 落点（Creo 10 已标定） | CATIA V5 落点（B32 实测） |
|---|---|---|---|
| `concentric` | 同轴 | `insert`（PASS，`coaxial="any"`） | `AddBiEltCst(2, Axis:(face1), Axis:(face2))` ✅（**禁 code 3**，实测 E_FAIL） |
| `coincident` | 重合 | `mate`（anti_aligned）/ `align`（aligned），PASS | 平面法向相反用 `AddBiEltCst(20, ...)` 面接触 ✅；基准面/同向用 `AddBiEltCst(2, ...)` ✅（Orientation 对应关系待 B30/B32 补测） |
| `distance` | 距离 | `mate_offset` / `align_offset`（PASS） | `AddBiEltCst(1, ...)` + `Dimension.Value`（mm）✅（正负号规则待标定） |
| `parallel` | 平行 | `align_offset` / `mate_offset` + 基线距（PASS，角度收束 ≤0.01°） | 推测 `code 8`（待测） |
| `perpendicular` | 垂直 | `perpendicular`（受限 PASS，不自动拉正 10° 初始偏角） | 推测 `code 11`（待测） |
| `tangent` | 相切 | `tangent`（PASS，禁 `coaxial="any"`） | 推测 `code 4`（待测） |
| `angle` | 角度 | GAP（`ANGLE_READBACK_UNVERIFIED_IN_CREO10`） | `AddBiEltCst(6, ...)` + `Dimension.Value`（deg）⚠️ 能求解，但实测设 30° 转出 −30°，**必须回读角度确认正负号** |
| `lock` / 固定 | 锁定 / 固定 | `lock`（`PRO_ASM_FIX`，PASS） | `AddMonoEltCst(0, ref)` ✅（路径 `<root>/<inst>/!<root>/<inst>/`） |
| `width` | 宽度 | 近似（结论封顶 `approximated_geometry`） | GAP（暂不映射） |
| `gear` | 齿轮 | GAP（`GEAR_MATE_GAP_V1`，保 fixed） | GAP |

## 2. CATIA 装配引用路径格式（B32 实测验证）

CATIA 的 `AddMonoEltCst` / `AddBiEltCst` **不能直接传 `Product` 实例对象**（否则全线 `E_FAIL`），必须传 `root_product.CreateReferenceFromName(...)` 构造的引用：

- **固定组件**：`<root>/<inst>/!<root>/<inst>/`
- **基准面**：`<root>/<inst>/!<plane_name>`（`plane_name` 须从 `OriginElements.PlaneXY.Name` 读取，中文版为 `xy 平面`）
- **实体面**：`<root>/<inst>/!<nls_face_name>`（须在**零件文档**中搜索 `Topology.Face,sel` / `拓扑.面,sel` 获得 `Value.Name`；在装配文档里搜索返回 0）
- **圆柱轴**：`<root>/<inst>/!Axis:(<nls_face_name>)`

## 3. 分阶段求解顺序

建议所有执行端按四阶段顺序施加配合，每阶段 `Update` 并核验约束状态与组件位姿：
1. `concentric`
2. `coincident` / `contact`
3. `distance` / `parallel` / `perpendicular`
4. `ext`（`tangent` / `angle` 等）

## 4. 待补充实测项（CATIA）

- R2020（B30）复测确认；
- 平行 / 垂直 / 相切类型码实测；
- `Orientation` 写入与 `aligned` / `anti_aligned` 对应关系；
- 子装配多层路径 `<root>/<sub.1>/<part.1>/!...`；
- 保存关闭重开后约束状态保持验证。
