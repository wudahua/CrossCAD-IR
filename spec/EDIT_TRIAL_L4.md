# CrossCAD-IR 正式 L4 原位编辑与再生合规规范（`crosscad-edit-trial/1`，兼容 `/0`）

> **License**: MIT（Clean-Room 独立撰写）  
> **Status**: Frozen / Formal L4 Conformance Spec（[RFC-002](rfc/RFC-002-conformance-l4.md)，`v1.3.2`；三方 3/3 签字通过）  
> **Schema**: [`schema/crosscad-edit-trial.schema.json`](../schema/crosscad-edit-trial.schema.json)  
> **Verifier**: `crosscad-ir edit-trial verify <file-or-dir>` · `crosscad-ir edit-trial summary trials/ --out-md trials/SUMMARY.md`

## 1. 定位与冻结隔离原则

`crosscad-edit-trial/1`（永久向后兼容 `crosscad-edit-trial/0`）用于证明 **L4 原位编辑与再生** 及 **AI 无状态跨会话连续操作** 合规等级。它与已冻结的 `profiles/profile-1.{0..3}.0.json`、`conformance/` 48 件夹具、`crosscad-evidence/1` 保持**物理隔离**（既有 118 份 `/0` 历史回执免重写）。

### `crosscad-edit-trial/1` 新增 3 条强制校验规则（`RFC-002 §3`）

在保留全部 `/0` 校验的基础上，凡声明 `trial_schema: "crosscad-edit-trial/1"` 的回执额外强制执行：
1. **实测回读防假成功（Pilot #0 `guard_03`）**：当 `verdict == "task_satisfied"` 且 `write_called == true` 时，`native_write.post_edit_target_file_sha256` 必填且 `native_write.readback_after` 不得为 `null`。
2. **局部特征不变量防静默丢失（Pilot #1 `guard_02`）**：当 `verdict == "task_satisfied"` 时，`dependency_audit.invariants[]` 中至少须有 1 项声明 `scope ∈ {"local_feature", "assembly_dof", "topology_count"}`（禁止仅用 `global_mass` 总体积判定通过）。
3. **特征替代失效边界必填**：`dependency_audit.feature_substitutions[]` 的每一项均须提供非空 `breaks_on` 字符串。

## 2. 三轨独立记分（禁止混算）

| 轨道（`edit_track`） | 执行方式 | 回答什么问题 |
| --- | --- | --- |
| `ir_rebuild_control` | 改源 IR 后在全新文档重建 | 参数化生成是否可重复（仅作对照，不计 L4） |
| `in_place_l4` | 打开 L3 已重载的目标文件，定位驱动参数 → 修改 → 再生 → 保存重开 → 复测 | **L4 主判据**：能否在已交付模型上原位继续设计 |
| `ai_stateless_second_edit` | **清空会话缓存**（`session_cleared: true`、`step_index >= 2`、`previous_trial_id` 非空），仅从重载后的文件与上轮回执恢复定位并执行**第二次不同编辑** | AI 能否跨会话持续操作且不覆盖人工修改 |

## 3. 五步最小试验流程

1. **冻结独立预期**：记录源夹具与 LF SHA-256、目标文件初态 SHA-256、必改参数、预期变化与不变量（禁由被测编译器自产标准答案）。
2. **定位与核对旧值**：记录 `anchor_state`（`input` / `pinned` / `current` / `native`）、`candidate_count`、`match_basis`、可选几何 `witness` 与 `readback_before`。
3. **歧义与冲突停写**：若 `candidate_count != 1` 或 `readback_before` 与 `expected_before` 不符，**停止写入**（`write_called: false, write_call_count: 0`）并填写 `unresolved_reason`。
4. **再生与重载隔离**：修改后将旧测量标为 `stale`；若再生失败，保留上一版可用文件（`previous_file_preserved: true`）。只有 `regen_status: "current"`、`saved_reloaded: true` 且全部 `invariants[]` 的 `measured_on_state == "post_reload"` 通过，才允许判 `task_satisfied`。
5. **清缓存第二轮编辑**：切换新会话复测第一轮结果仍有效，再执行第二次不同参数变更并独立落盘。

## 4. 概念来源致谢与四项吸收原则

以下抽象思路在 Clean-Room 独立语言下参考并致谢 **`cadmpeg/cadmpeg`（commit `7843831b`，文档 CC-BY-4.0）CADIR v11**（仅吸收语义原则，不引入 B-Rep Arena、历史 delta 链或 CAM 工艺层）：

1. **特征替代等价边界**（`dependency_audit.feature_substitutions[]`）：允许目标端替换原生命令（如用圆草图 + 贯穿切除实现 `hole`），但须写明 `valid_edit_domain`（在哪些修改下等价）与 `breaks_on`（哪种修改会失效）。
2. **四态定位失败原因**（`targeting.unresolved_reason`）：细分 `NotFound` / `MultipleCandidates` / `ConflictingIdentities` / `DifferentEvaluation`，便于区分删件、对称歧义、映射冲突与跨状态错配。
3. **单一事实来源与过期传播**（`edit_request.binding_mode` + `regen_status` + `measured_on_state`）：区分 `literal` / `parameter` / `negated_parameter`；修改驱动参数后严禁拿 `stale_cached` 旧测量充当 `post_reload` 新证据。
4. **问题归属三分法**（`dependency_audit.issue_class`）：统一将新发现归类为 `A_protocol_semantic`（协议语义不足）、`B_adapter_codec`（某端编解码未对齐）或 `verification_gap`（已有声明校验漏检）。

## 5. 五类主判定、防错判定与阻断标

- **主任务判定（`trial_kind: "main_edit"`）**：
  - `task_satisfied`：唯一命中、原位写入、再生 `current`、保存重开且全部 `invariants[]` 均在 `post_reload` 通过、无静默丢失；
  - `geometry_only`：外形满足但必需关系或属性丢失/未证实；
  - `explicitly_unsupported`：执行前如实报告不支持/GAP；
  - `execution_or_regen_failed`：写入或再生失败；
  - `insufficient_evidence`：缺少关键回读或重载测量。
- **防错反例判定（`trial_kind: "guard_negative"`）**：`guard_refused_as_expected`（写入前阻止，或再生失败/过期时隔离未验证文件并保留上一版，或显式捕获关系丢失）。
- **静默丢失阻断标（`silent_loss_detected: true`）**：执行端声称成功但独立复核发现必需关系丢失时置 `true`，**严禁**同时标记 `task_satisfied`，并须暂停该具体能力的自动化承诺。
