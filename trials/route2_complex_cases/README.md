# Phase 4 路线 2：真实复杂工程件压测（反推 `Profile 1.4`）

> **状态**：**`stage2_v14_draft_ready_for_stage3`**（Batch 1 三端 **`34/34`** 回执已收官；[`RFC-003: Profile 1.4.0`](../../spec/rfc/RFC-003-profile-1.4.md) 已获 **3/3** 全票签字并落地 **Stage 2 草案契约**与闭环门禁试验件 `r2_04_v14_associative_curved_frame`，进入 **Stage 3 三端实机验证**，跟踪看板 [Issue #73](https://github.com/wudahua/CrossCAD-IR/issues/73)）  
> **隔离原则**：本目录**完全独立于**已冻结的 `conformance/`（48 件 L0–L2）、`handoff/`（18 套）、`evidence/`（95 份 L3）、Pilot #0–#3（69/69）与 MVP-10（25/25）。  
> **战略定位**：紧接 `RFC-002`（`L4 ✅`）之后的**近期主线（P0）**；下游生态全链路 Demo（跨 CAD → L4 → `ClashMate` → `AssetMate`）已明确延后至最远期规划（P3）。

---

## 1. 首批冻结基准包（Batch 1 — 登记表 [`registry.json`](registry.json)）

| 用例 ID | 梯队 | 协议特性 | 适用端 | L4 连锁改参（`crosscad-edit-trial/1`） | 关联 `Profile 1.4` 候选 |
| --- | --- | --- | --- | --- | --- |
| [`r2_01_twin_cavity_housing`](cases/r2_01_twin_cavity_housing/model.ir.json) | Tier 1 复杂机加工箱体 | 双弧 8 字腔 + 后凸台 + 异径双轴孔 + 6 沉孔阵列镜像 + 侧通孔 + 圆角倒角 | SW / Creo / CATIA | 腔深 `24→28 mm`、主动轴孔 `16→20 mm`、螺栓/沉孔距 `34→30 mm` | `A1` 多定位点孔、`A2` 装饰螺纹元数据 |
| [`r2_02_multi_bend_bracket`](cases/r2_02_multi_bend_bracket/model.ir.json) | Tier 2 多折弯钣金支架 | `sheet_metal` + 3 道级联 `edge_flange`（`material_outside`）+ 腰槽 + 4 孔阵镜像 + 侧孔/矩形切口（**首批不绑 `hem`**） | SW ↔ Creo（CATIA 显式 `GAP_NO_SHEET_METAL_GEOMETRY`） | 主折边 `30→40 mm`、板厚 `2→3 mm`、回折耳 `18→26 mm` | `A4`（延后，先稳多折弯） |
| [`r2_03_floating_arm_subasm`](cases/r2_03_floating_arm_subasm/manifest.json) | Tier 3 多级嵌套全浮动装配 | `crosscad-package/1`：**10 叶件**（7 零件 + `jaw_module` 嵌套子装配 ×2）+ **26 条纯 `1.3` 配合**（无 `angle`/`width`/`gear`） | SW / Creo / CATIA | 滑架高 `20→32 mm`（联动抬升子装配）、左爪 `39→29 mm`、右爪 `26→36 mm`（对称归零）+ 6-DOF 探针 | `A3`（延后） |
| [`r2_04_curved_frame_probe`](cases/r2_04_curved_frame_probe/model.ir.json) | Bonus 自由曲面 + 多体 | 共面弧路径开放弧截面 `surface_sweep` + `trim_surface` + 双侧 `thicken` + 闭合样条切除 + `combine` + `mirror_body` | SW / Creo / CATIA | 半壁厚 `2→3 mm`（总厚 `4→6 mm`）、扫掠路径半径 `80→90 mm` | **`A5` 自由曲面升级** |

---

### 1.1 `RFC-003` Stage 3 闭环门禁试验件（登记表 [`registry_v14.json`](registry_v14.json)）

| 用例 ID | 目标版本 | 替换瓶颈 | 必过闭环验收（`crosscad-edit-trial/1`） |
| --- | --- | --- | --- |
| [`r2_04_v14_associative_curved_frame`](cases/r2_04_v14_associative_curved_frame/model.ir.json) | `crosscad-ir/1.4` (`1.4.0` draft) | 原 `1.3` 版 `r2_04_curved_frame_probe` Step 2（`A_protocol_semantic = 1`） | Step 1 半壁厚 `2→3 mm` + **Step 2 `sk_sweep_path` `profile[0].arc_radius` `80→90 mm`（`candidate_count == 1`，清会话无状态二改，三端须全部达成 `task_satisfied` 与 `body_count = 1`）** |

---

## 2. 三方 `Profile 1.4` 五项候选摸底裁决（Issue #73，3/3 齐备）

基于 SW 侧对 6 套本地原生源件的只读导出体检与 CATIA B30 / Creo 10 Toolkit 的逐项核查：

- **P0 强候选（三端内核可达）**：
  - **`A2` 装饰螺纹 / 螺纹孔元数据**：SW 原生、Creo 原生（`ProHole.h` / `ProThread.h`）、CATIA 内孔 `Hole.ThreadingMode=0` 受限子集（外螺纹元数据）。
  - **`A5` 自由曲面升级**：SW / CATIA B30 原生支持；Creo 闭合周期样条 Boehm 无损等价、共面弧扫掠已通、`ProTrim.h` 支持面组互剪（需补接保侧校验）。
- **P1 候选**：
  - **`A1` 多定位点孔向导（`hole.points[]`）**：SW 原生、CATIA 公式联动 N 孔/多圆 Pocket 受限子集、Creo 基准点集+点阵列受限子集。
- **暂缓（不强进通用契约）**：
  - **`A3` `width` / `gear` 配合**：CATIA 显式 GAP；Creo 无原生装配约束树（`gear` 维持 `GAP-v1`）。
  - **`A4` 钣金 `hem` / 开放折线基体法兰**：CATIA 永久无钣金 COM API；Creo 无原生 `HEM` 枚举且开放折线须拆分。

---

## 3. Clean-Room 准入红线与回执规范

- **零第三方源文件**：本目录 4 套用例均为原创 MIT Clean-Room 手工建模 IR 与独立解析基准，严禁提交 `.SLDPRT` / `.SLDASM` / `.STEP` / 第三方商业标识。
- **回执格式**：统一采用 **`crosscad-edit-trial/1`**（见 [`spec/EDIT_TRIAL_L4.md`](../../spec/EDIT_TRIAL_L4.md)），存放于 `trials/route2_complex_cases/receipts/<cad>/`。
- **关键必填**：`native_write.readback_after`、至少 1 项非 `global_mass` 局部 `invariants[].scope`、非空 `feature_substitutions[].breaks_on`（若有特征替代）。
- **缺口归类**：凡失败、`geometry_only` 或 `explicitly_unsupported`，须准确填写 `dependency_audit.issue_class`（`A_protocol_semantic` / `B_adapter_codec` / `verification_gap`），并在 `suspected_profile14_needs` 注明实测证据。
- 后续如需新增 Batch 2 用例，仍参考模板 [`registry.template.json`](registry.template.json)。
