# RFC-002：将 L4 原位编辑与 AI 无状态连续编辑纳入正式合规分级提案

| 项目 | 内容 |
| --- | --- |
| **RFC 编号** | `RFC-002` |
| **状态** | **Frozen / Accepted in `v1.3.2`**（3/3 三方终审签字：CATIA ✅ [#8185052784](https://github.com/wudahua/CrossCAD-IR/issues/69#issuecomment-8185052784) ｜ SolidWorks ✅ [#8185118720](https://github.com/wudahua/CrossCAD-IR/issues/69#issuecomment-8185118720) ｜ Creo ✅ [#8185445142](https://github.com/wudahua/CrossCAD-IR/issues/69#issuecomment-8185445142)） |
| **变更分级** | **`change:A-minor`**（严格向后兼容；不改动已冻结的 `profiles/profile-1.{0,1,2,3}.0.json`、`conformance/` 48 件夹具与 `crosscad-evidence/1`） |
| **目标契约** | `spec/CONFORMANCE.md`（扩展 `L0–L3` → `L0–L4`） · `crosscad-edit-trial/1`（**永久兼容读取 `crosscad-edit-trial/0`**） |
| **关联议题** | [#69](https://github.com/wudahua/CrossCAD-IR/issues/69)（承接已收官 [Issue #53](https://github.com/wudahua/CrossCAD-IR/issues/53)） |
| **实证基线** | `wudahua/CrossCAD-IR @ 180b8f5`（Phase 3 **118/118** 份三端实机 L4 回执，`A_protocol_semantic = 0`） |
| **起草日期** | 2026-12-29 |

---

## 1. 背景与 Phase 3 实证依据

在 `v1.3.0` 完成 `L0–L3` 静态几何重建闭环（48/48 全绿、95 份 L3 证据）之后，Phase 3（[Issue #53](https://github.com/wudahua/CrossCAD-IR/issues/53)，PR #54–#68）以完全隔离的 `trials/` 目录与试行格式 `crosscad-edit-trial/0` 对 **SolidWorks / CATIA / Creo** 三端开展了原位参数编辑、再生重载、AI 清会话无状态二改与防错拒写实证：

| 实证维度 | Phase 3 实测结果（`main @ 180b8f5`） |
| --- | --- |
| **总合法回执** | **`118/118`**（SolidWorks `41` + Creo `39` + CATIA `38`，`0` 校验错误，**9/9 链路全覆盖**） |
| **Pilot #0–#3** | 三端 **`69/69`（100%）**（各端 23/23：17 主改参 + 6 防错拒写） |
| **MVP-10 冻结分母** | 三端 **`25/25`（100% 已测，未测 `0`）**：SW **`9/9 (100%)`** · Creo **`8/8 (100%)`**（PR #71 `6c3bf89`） · CATIA **`7/8 (88%) + 1 GAP`**（非 GAP 任务 **`24/24` 零降级**） |
| **静默丢失拦截** | **`6/6` 反例全拦截**（Pilot #0 `guard_04` 贯穿压扁盲孔 ×3、Pilot #1 `guard_02` 沉孔脱耦 ×3），**0 漏检** |
| **假成功/再生拦截** | **`2` 次 `verification_gap` 实证**（Creo 再生失败隔离；SW 对 `0.0 m` 返回 `COMPLETED` 但 `effective=0.02 m` 拦截） |
| **特征替代台账** | **`18` 条去重替代声明**，均明确列出 `valid_edit_domain` 与 `breaks_on` |
| **三分类待证统计** | **`A_protocol_semantic = 0`** / `B_adapter_codec = 7` / `verification_gap = 2`（**`0 geometry_only`**） |

**核心结论**：`A_protocol_semantic = 0` 说明现有 Layer 1 契约无需破坏性重构，且 `crosscad-edit-trial/0` 已经三端大规模实测证明可行、可离线校验、可零漂移汇总。因此具备立项 `RFC-002`、评估将 **L4** 升级为正式合规分级的实证条件。

---

## 2. 正式 `L4` 合规级别定义（与 `L0–L3` 严格隔离）

1. **既有边界不变**：
   - `L0–L3` 定义、`conformance/manifest.json` 既有 48 件冻结夹具与 `crosscad-evidence/1` 格式保持只读不变。
   - 离线黑盒适配器报告中的 `conformance_level` 字段**仍仅允许填写 `"L1"` 或 `"L2"`**；`L4` 仅通过独立的编辑试验回执文件（`crosscad-edit-trial/1` 或向后兼容的 `/0`）经 `crosscad-ir edit-trial verify` 与 `summary` 汇总证成。
2. **三轨严格分离（禁止混算）**：
   - `ir_rebuild_control`（改源 IR 全新重建）：仅作对照组，**不计入 `L4`**。
   - `in_place_l4`（原位参数编辑与再生）：打开 L3 已重载原生文件 → 唯一命中驱动参数 → 写入 → 再生 `current` → 保存重开（`saved_reloaded: true`）→ `post_reload` 复测全部不变量。
   - `ai_stateless_second_edit`（AI 无状态跨会话二改）：**必须 `session_cleared: true`、`step_index >= 2`、`previous_trial_id` 非空**，且 **`source_baseline.initial_target_file_sha256 == 上一步 native_write.post_edit_target_file_sha256`**（磁盘 SHA-256 链严格闭合）。
3. **物理隔离原则**：
   - `L4` 试验包与实机回执继续独立存放于 `trials/`（或其后续正式化目录），不混入 `conformance/` 或 `evidence/`。

---

## 3. `crosscad-edit-trial/0 → /1` 演进与 5 条实战硬规则

基于 118 份真实回执踩过的坑，正式版 `crosscad-edit-trial/1` 提案固化以下 5 条规则：

1. **永久向后兼容 `/0`**：`edit-trial verify` 与 `edit-trial summary` 永久兼容读取 `crosscad-edit-trial/0` 与 `/1`；**既有 118 份历史回执无需重写**。
2. **局部特征不变量防静默丢失（Pilot #1 `guard_02` 铁律）**：三端实测证实，当沉孔草图从顶面脱耦时，板件总体积可与预期**完全恒等**（`3.14669375e-4 m³`）。凡涉及贯穿/盲深/沉孔/偏移随动的 `L4` 任务，`invariants[]` 必须包含至少一项**局部几何/拓扑特征不变量**（如 `counterbore_bottom_z_m`、`through_holes`、`offset_surface_area_m2`），禁止仅用总体积判定 `task_satisfied`。
3. **再生后实测回读防假成功（Pilot #0 `guard_03` 铁律）**：SolidWorks 实测暴露出底层接口对 `0.0 m` 非法尺寸返回 `COMPLETED` 但 `effective=0.02 m` 的现象。所有写入必须回读实际生效值核验，失败或未生效时须隔离未验证产物并置 `previous_file_preserved: true`。
4. **五类主判定与 `geometry_only` 独立分列**：保留 `task_satisfied` / `geometry_only` / `explicitly_unsupported` / `execution_or_regen_failed` / `insufficient_evidence`；看板汇总中 **`geometry_only`（诚实披露关联受限但几何准确）必须与 `failed_or_silent_loss` 独立分列**，既不给通过率注水，也不惩罚诚实降级。
5. **特征替代等价边界与三分类枚举强制对齐**：任何非原生一对一映射必须写入 `dependency_audit.feature_substitutions[]`（含 `valid_edit_domain` 与 `breaks_on`）；三分类字段 `issue_class` 及所有汇总统计键严格统一为 Schema 枚举：**`A_protocol_semantic`** / **`B_adapter_codec`** / **`verification_gap`**（`v1.3.1` 已修复 `edit_trial.py` 中旧汇总键 `A_protocol_gap`）。

---

## 4. `spec/CONFORMANCE.md` 点亮 `L4 ✅` 最低门槛提案

| 门槛维度 | 拟定最低要求 | Phase 3 三端现状对照（`180b8f5`） |
| --- | --- | --- |
| **前置合规** | `L0–L3` 全部 `✅` 且正式锁版 `@vX.Y.Z`（非浮动 `main`） | SW / CATIA / Creo 均已锁 `@v1.3.0`（3/3） |
| **Pilot #0–#3** | 全部主改参通过（`17/17`）+ 防错反例 **100% 拒写达标**（`6/6`，含静默丢失捕获与失败隔离） | SW `23/23` ✅ · CATIA `23/23` ✅ · Creo `23/23` ✅ |
| **MVP-10 冻结分母** | 适用任务 **100% 已测**、`failed_or_silent_loss == 0`、`task_satisfied >= 75%`（须并列披露 `explicitly_unsupported` 与 `geometry_only` 数） | SW `9/9 (100%)` ✅ · Creo `8/8 (100%)` ✅ · CATIA `7/8 (88%) + 1 GAP` ✅ |
| **校验器零漂移** | `edit-trial verify` 0 错误、`trials/SUMMARY.md` 确定性零漂移 | `118/118` 0 错误 ✅ |

> **透明标注原则**：点亮 `L4 ✅` 时，必须在 `spec/CONFORMANCE.md` 单元格括号内如实写出适用任务分数与 GAP/`geometry_only` 数量（例如：`✅ (MVP-10: 7/8, 1 GAP)`、`✅ (MVP-10: 6/8, 2 geometry_only)`），禁止隐藏降级边界。

---

## 5. 分阶段落地路线与三方签字清单

### 5.1 落地步骤
- **Stage 1（✅ 已完成）**：`RFC-002` 草案在 [Issue #69](https://github.com/wudahua/CrossCAD-IR/issues/69) 完成三端评审与 3/3 签字。
- **Stage 2 & 3（✅ 已随 `v1.3.2` 落地）**：上线 `crosscad-edit-trial/1` Schema 补充（兼容 `/0`）、`edit_trial.py` 严格规则校验与 `l4_certification` 汇总表，并正式更新 `spec/CONFORMANCE.md` 点亮三端 **`L4 ✅`**。

### 5.2 三方终审签字核对表（3/3 全票通过）

| 端侧 | 核对议题 1（`/1` 兼容 `/0`） | 核对议题 2（`>=75%` + 透明披露门槛） | 核对议题 3（物理隔离 + 三分类枚举） | 签字状态 |
| --- | :---: | :---: | :---: | --- |
| **SolidWorks**（`MCP_Solidworks_Mechdog`） | ✅ | ✅ | ✅ | ✅ 已签字（[#8185118720](https://github.com/wudahua/CrossCAD-IR/issues/69#issuecomment-8185118720)） |
| **CATIA**（`MCP_CATIA_MechDog`） | ✅ | ✅ | ✅ | ✅ 已签字（[#8185052784](https://github.com/wudahua/CrossCAD-IR/issues/69#issuecomment-8185052784)） |
| **Creo**（`MCP_CREO_MechDog`） | ✅ | ✅ | ✅ | ✅ 已签字（[#8185445142](https://github.com/wudahua/CrossCAD-IR/issues/69#issuecomment-8185445142)） |
