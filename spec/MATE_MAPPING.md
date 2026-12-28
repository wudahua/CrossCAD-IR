# 三方装配配合映射真值表（SW / Creo / CATIA）

> 来源：Creo 10 实机标定（`MCP_CREO_MechDog` `MATE_ALIGNMENT_CALIBRATION.md` 与 `v0.128.8` / `FEAT-262` 二期进阶装配实测，MIT）、CATIA V5-6R2022 B32 SP6 两轮探针实测（2026-12-26，ADR-009）、**CATIA V5-6R2020 B30 SP0（简体中文，`sys_Version=5, sys_Release=30, sys_ServicePack=0`）探针与 `v1.9.3` 二期装配实测**，以及 **SolidWorks 2024 SP4（32.4.0，`MCP_Solidworks_Mechdog v0.33.3`）二期装配实测（2026-12-28）**。

## 1. 三方配合映射表

| IR `mate_type` | SolidWorks 原生（SW2024 SP4 实测） | Creo 落点（Creo 10 实测） | CATIA V5 落点（B32 SP6 + B30 SP0 实测） |
|---|---|---|---|
| `concentric` | 同轴 ✅（无向同轴，三端 6/6 装配通关） | `insert` ✅（`coaxial="any"`，无向同轴） | `AddBiEltCst(2, Axis:(face1), Axis:(face2))` ✅（**禁 code 3**，实测 E_FAIL；B30/B32 均已实测通过） |
| `coincident` | 重合 ✅（含 `datum_plane` 方向推断） | `mate`（anti_aligned）/ `align`（aligned）✅（`v0.128.8` 补齐原点 `datum_plane` 方向推断） | 平面法向相反用 `AddBiEltCst(20, ...)` 面接触 ✅；基准面/同向用 `AddBiEltCst(2, ...)` ✅。**B30 SP0 `Orientation` 实测**：`0`=`aligned`（`pin_z_axis=-1.0`）、`1`=`anti_aligned`（`pin_z_axis=+1.0`）、`2`=`undefined`（保持近解，实测 `pin_z_axis=+1.0`） |
| `distance` | 距离 ✅（`value` 米制；多配合与嵌套子装配通关） | `mate_offset` / `align_offset` ✅（`value` 米制；跨层级子装配 10 mm 实测通关） | `AddBiEltCst(1, ...)` + `Dimension.Value`（mm）✅。**B30 SP0 正负号实测**（相对 `z=20.0` 顶面）：`+20 mm → origin_z=40.0`、`-20 mm → origin_z=0.0`；`Orientation=0/1/2` 分别控制 `pin_z_axis=-1.0/+1.0/+1.0` |
| `parallel` | 平行 ✅（`sw_multi_mate_bracket_assembly` 三端通关） | `align_offset` / `mate_offset` + 基线距 ✅（角度收束 ≤0.01°） | `AddBiEltCst(8, ...)` ✅（B30 SP0 平面-平面实测 `Status=0`, `Orientation=0`；B32 待交叉复测） |
| `perpendicular` | 垂直 ✅（`sw_multi_mate_bracket_assembly` 三端通关） | `perpendicular` ✅（受限 PASS，不自动拉正 10° 初始偏角） | `AddBiEltCst(11, ...)` ✅（B30 SP0 平面-平面实测 `Status=0`, `Orientation=2`；B32 待交叉复测） |
| `tangent` | 相切 ✅（`catia_tangent_angle_assembly` 外切 `anti_aligned` 位姿误差 `0.0 m / 0.0°`） | `tangent` ✅（禁 `coaxial="any"`；`v0.128.8` 增加柱面壁点避缝选面，`catia_tangent_angle_assembly` 实测 `PASS_CORE_STRICT`） | `AddBiEltCst(4, ...)` ✅（**B30 SP0 实测极性**：`aligned` = **内切**、`anti_aligned` = **外切**；`catia_tangent_angle_assembly` 外切 `anti_aligned` 三端通关；B32 待交叉复测） |
| `angle` | 角度 ✅（`value` 弧度；`catia_tangent_angle_assembly` `30°` `final_reload` 位姿误差 `0.0°`） | **`PRO_ASM_ALIGN_NODEP_ANGLE` ✅（`v0.128.8` / `FEAT-262` 破局）**——原 `PRO_ASM_ALIGN_ANG_OFF` 在平面配合下存在 D8 回读限制（旧版本 Fail-Closed 报 `ANGLE_READBACK_UNVERIFIED_IN_CREO10`）；切至 `PRO_ASM_ALIGN_NODEP_ANGLE` 后已在 `catia_tangent_angle_assembly`（`30°`）实机 `final_reload` 通关（位姿误差 `0.0 m / 0.0°`） | `AddBiEltCst(6, ...)` + `Dimension.Value`（deg）✅⚠️——**基准面 vs BRep 面差异**：原点基准面上 B32/B30 确定性反向（`+30° → -30.000012°`、`-30° → +30.000012°`、`+45° → -45.0°`）；但在 **BRep 外法向实体平面**上 B30 实测无反向（`catia_tangent_angle_assembly` `30.0° → rotZ = +30.0°`）。因两类几何面符号行为不同，**仍强制回读位姿确认正负号** |
| `lock` / 固定 | 锁定 / 固定 ✅（单侧 `sides=[{component, kind:"component"}]`） | `lock`（`PRO_ASM_FIX`）✅ | `AddMonoEltCst(0, ref)` ✅（路径 `<root>/<inst>/!<root>/<inst>/`；注：B30 读取 `Fix.Orientation` 返回 `0x8000FFFF` 属正常） |
| `width` | 宽度 | 近似（结论封顶 `approximated_geometry`） | GAP（暂不映射） |
| `gear` | 齿轮 | GAP（`GEAR_MATE_GAP_V1`，保 fixed） | GAP |

### 1.1 Layer 1 装配配合字段与锚点铁律（PR #34 / #39 / #40 / #41 / #44 实机沉淀）

1. **数值字段统一为 `"value"`**：`distance`（单位：米）与 `angle`（单位：弧度）配合的数值字段统一写作 `"value"`，**严禁**使用私有 `"distance"` / `"angle"` 键（对应 `spec/EXCHANGE_PROFILE.md` §3.2）。
2. **`concentric` 为无向同轴**：`concentric` 配合**省略 `"alignment"`**（避免与 `coincident anti_aligned` 冲突翻转），`sides[].kind` 写 `"axis"`，圆柱轴 `anchor.dir` 建议归一化至正半空间（如 `[0, 0, 1.0]`）。
3. **平面锚点法向必须为实体外法向**：`coincident` / `tangent` 的平面面锚点 `sides[].kind` 写 `"face"`，`anchor.dir` 必须指向**实体外部**（Creo 导出须按 `ProSurfacedata.orient` 修正内法向），确保与 `aligned` / `anti_aligned` 几何自洽。
4. **原点 `datum_plane` 配合**：须显式提供 `kind: "datum_plane"`、单位法向 `dir` 与 `origin_anchor_verified: true`，三端均支持按 `dir` 推断对应标准基准面（`[1,0,0]`→YZ / `[0,1,0]`→ZX / `[0,0,1]`→XY）。
5. **跨层级嵌套子装配路径**：父装配引用子装配内部组件使用 `"<sub_component_id>/<child_component_id>"`（如 `"sub_module_1/sub_block_1"`），已在 `catia_nested_subasm_datum_assembly` 上达成 SW / Creo / CATIA 三端 `final_reload` `PASS_CORE_STRICT`。

## 2. CATIA 装配引用路径格式（B32 + B30 实测验证）

CATIA 的 `AddMonoEltCst` / `AddBiEltCst` **不能直接传 `Product` 实例对象**（否则全线 `E_FAIL`），必须传 `owner_product.CreateReferenceFromName(...)` 构造的引用：

- **固定组件**：`<root>/<inst>/!<root>/<inst>/`
- **基准面**：`<root>/<inst>/!<plane_name>`（`plane_name` 须从 `OriginElements.PlaneXY.Name` 读取，中文版为 `xy 平面`）
- **实体面**：`<root>/<inst>/!<nls_face_name>`（须在**零件文档**中搜索 `Topology.Face,sel` / `拓扑.面,sel` 获得 `Value.Name`；在装配文档里搜索返回 0。注意 `SPAWorkbench.GetMeasurable(face).Area` 返回 `m²`，而 `GetCOG` 返回 `mm`）
- **圆柱轴**：`<root>/<inst>/!Axis:(<nls_face_name>)`
- **嵌套子装配兄弟约束（B30 SP0 实测纠偏）**：在根装配 `root.Connections("CATIAConstraints")` 上用 `<root>/<sub.1>/<part.1>/!...` 调用 `AddBiEltCst` **实测报 `E_FAIL`（`0x80020009`）**；正确做法是在子装配所属对象 **`sub.ReferenceProduct.Connections("CATIAConstraints")`** 上添加，并以子装配 `ReferenceProduct.Name` 为前缀 `<sub_ref_name>/<part.1>/!...`（B30 v3b 实测 3 条约束均 `Status=0`，求解至 `(0, 0, 20.0)`）。

## 3. 分阶段求解顺序

建议所有执行端按确定性分阶段顺序施加配合，每阶段 `Update` 并核验约束状态与组件位姿：
0. `fix` / `lock`（基准件接地，`MCP_CATIA_MechDog v1.0.0` 实测优先）
1. `concentric` / `coaxial`
2. `coincident` / `contact`
3. `distance` / `parallel` / `perpendicular`
4. `ext`（`tangent` / `angle` 等）

## 4. 实测完成度与待交叉验证项（CATIA）

### B30 SP0（R2020，简体中文）已实测完成（2026-12-27）
- R2020（B30 SP0）全套 9 类约束复测确认（与 B32 SP6 行为一致）；
- 平行（`code 8`）/ 垂直（`code 11`）/ 相切（`code 4`）类型码实测全部 `Status=0`；
- `Orientation`（`0/1/2`）与 `offset(1)` 正负号实测确认（见第 1 节）；
- 嵌套子装配约束归属容器与路径规则实测纠偏（见第 2 节）；
- **保存→关闭→重开持久性**：`3 → 3` 条约束全部 `Status=0`，重新打开后 `PIN` 位姿保持 `(0.0, 0.0, 20.0)`。
  - *操作提示*：关闭文档时须**先关闭父 `.CATProduct`**，再关闭剩余独立文档；若在父装配打开时强关子 `.CATPart`，B30 COM 可能进入长时间阻塞。

### 待后续交叉复测（B32 SP6）
- 在 R2022（B32 SP6）上交叉复测 `parallel(8)` / `perpendicular(11)` / `tangent(4)` 与子装配 `ReferenceProduct.Connections` 路径。
