# Phase 4 路线 2：真实复杂工程件压测（反推 `Profile 1.4`）

> **状态**：筹备框架就绪（`intake_open`，尚未计入任何冻结分母）  
> **隔离原则**：本目录**完全独立于**已冻结的 `conformance/`（48 件 L0–L2）、`handoff/`（18 套）、`evidence/`（95 份 L3）、Pilot #0–#3（69/69）与 MVP-10（25/25）。  
> **战略定位**：紧接 `RFC-002`（`L4 ✅`）之后的**近期主线（P0）**；下游生态全链路 Demo（跨 CAD → L4 → `ClashMate` → `AssetMate`）已明确延后至最远期规划（P3）。

---

## 1. 目标与 `Profile 1.4` 反推准入门槛

CrossCAD-IR `v1.3.0` / `v1.3.1` / `v1.3.2` 已在 118 份三端 L4 实机回执下验证 **`A_protocol_semantic = 0`**。本目录用于征集真实生产级脱敏复杂工程件，通过端到端 **`L3` 跨内核重建 + `L4` 连锁改参** 压测暴露真正的高频瓶颈：

- **禁止拍脑袋扩节点**：只有实测暴露出**可复现的 `A_protocol_semantic` 瓶颈**，才允许为对应节点（例如：标准螺纹/孔表、复杂多体布尔、阵列驱动、放样导引线、非平面曲面偏置）起草 `Profile 1.4` RFC。
- **单端受限≠协议缺陷**：单端 API 不支持（如 CATIA 钣金）继续走 `explicitly_unsupported` + `B_adapter_codec` 透明披露，不拉低通用契约上限。

---

## 2. 样件征集梯队与脱敏准入红线

| 梯队 | 目标类型 | 建议数量 | 重点压测内容 |
| --- | --- | ---: | --- |
| **Tier 1** | 复杂多特征机加工壳体 / 液压阀块 | 1–2 套 | 多孔系、沉孔/斜孔、多处圆角倒角、薄壁腔体、基准偏移连锁改参 |
| **Tier 2** | 复杂多折弯钣金件（SW ↔ Creo 双向） | 1–2 套 | 多级 `edge_flange` / `sketched_bend` / `hem` / 折弯孔阵与板厚联动 |
| **Tier 3** | 10+ 件多级子装配体 | 1–2 套 | 嵌套子装配、混合配合、关键安装距/角度 L4 连锁改参 + 6-DOF 校验 |

**MIT Clean-Room 与脱敏准入检查清单**：
- [ ] 已清除所有商业客户标识、零件图号、水印、版权声明与内部路径；
- [ ] 仅提交纯 Layer 1 `crosscad-package/1` 或 `.ir.json` + 独立解析/实测基准（严禁上传 AGPL-3.0 编译器源码或私有商业原生工程文件）；
- [ ] 附带 `>= 2` 步连续 `L4` 改参需求，且每步包含至少 1 项非 `global_mass` 的局部特征不变量（遵循 `crosscad-edit-trial/1`）；
- [ ] 先在 [`registry.template.json`](registry.template.json) 复制登记为正式用例（`cases[]`），冻结预期后再开测。

---

## 3. 提交回执规范

- 实机压测回执统一采用 **`crosscad-edit-trial/1`**（见 [`spec/EDIT_TRIAL_L4.md`](../../spec/EDIT_TRIAL_L4.md)），存放于 `trials/route2_complex_cases/receipts/<cad>/`。
- 凡出现失败、`geometry_only` 或 `explicitly_unsupported`，必须准确填写 `dependency_audit.issue_class`（`A_protocol_semantic` / `B_adapter_codec` / `verification_gap`），并在 `suspected_profile14_needs` 记录候选 `Profile 1.4` 需求说明。
