# 合规分级（L0~L4）、适配器协议与 L3/L4 实机证据

> 对应决策：ADR-005、ADR-007、[RFC-002](rfc/RFC-002-conformance-l4.md)。

## 1. 五级合规定义

| 级别 | 含义 | 运行环境 | SW | Creo | CATIA | FreeCAD |
|---|---|---|---|---|---|---|
| **L0** | 通过 `CrossCAD-IR` schema 与 Profile 规则校验（导出端自检） | 本仓 CI（Ubuntu） / 导出端 | ✅（58/58，含 38 件 1.0–1.2 + 10 件 1.3 + 10 件 1.4 冻结标准测试样件；`handoff/solidworks/` 8/8 通过） | ✅（58/58，含 38 件 1.0–1.2 + 10 件 1.3 + 10 件 1.4 冻结标准测试样件；`handoff/creo/` 5/5 通过） | ✅（58/58，含 38 件 1.0–1.2 + 10 件 1.3 + 10 件 1.4 冻结标准测试样件；`handoff/catia/` 13/13 通过） | ✅（58/58，含 38 件 1.0–1.2 + 10 件 1.3 + 10 件 1.4 冻结标准测试样件；`handoff/freecad/` 2/2 通过） |
| **L1** | 通过目标端离线校验器 | 各仓 CI（适配器报告） | ✅（`python -m adapters.claude.crosscad_adapter --level L1`，58/58） | ✅（`python -m creo_mechdog.crosscad conformance-adapter --level L1`，58/58） | ✅（`python -m catia_mcp.crosscad.adapter --level L1`，58/58） | ✅（`python -m freecad_mcp.crosscad.adapter --level L1`，58/58） |
| **L2** | 目标端离线编译成功（产出确定性原生计划） | 各仓 CI（适配器报告） | — 架构不适用（边解析边执行） | ✅（`python -m creo_mechdog.crosscad conformance-adapter --level L2`，58/58） | ✅（`python -m catia_mcp.crosscad.adapter --level L2`，58/58，`v13_sheet_metal_edge_flange` 显式报 `GAP_NO_SHEET_METAL_GEOMETRY`） | ✅（`python -m freecad_mcp.crosscad.adapter --level L2`，58/58，`v13_sheet_metal_edge_flange` 显式报 `GAP_NO_SHEET_METAL_GEOMETRY`，`core_surface_1_1_revolve` 显式报 `GAP_EXT_PRECONDITION_FAILED`） |
| **L3** | 真机 CAD 执行 + 保存重载 + `baseline` 误差在容差内 | 实机电脑，提交证据 JSON | ✅（见 README 自动矩阵，41/41：40 `PASS_CORE_STRICT` + 1 `PASS_APPROXIMATED`） | ✅（见 README 自动矩阵，44/44：43 `PASS_CORE_STRICT` + 1 `PASS_APPROXIMATED`） | ✅（见 README 自动矩阵，33/33 `PASS_CORE_STRICT`） | ✅（见 README 自动矩阵，26/26：25 `PASS_CORE_STRICT` + 1 `PASS_APPROXIMATED`） |
| **L4** | 真机原位参数编辑 + 无状态跨会话二改 + 防错护栏（[RFC-002](rfc/RFC-002-conformance-l4.md)） | 实机电脑，提交 `crosscad-edit-trial/1`（兼容 `/0`） | ✅（Pilot 23/23，MVP-10: 9/9，Route 2: 14/15 含 `r2_04_v14` 2/2 与跨端 `creo_assoc_curved_mount_v14` 1/1，56 份回执） | ✅（Pilot 23/23，MVP-10: 8/8，Route 2: 14/15 含 `r2_04_v14` 2/2 与跨端 `sw_assoc_curved_bracket_v14` 1/1，54 份回执） | ✅（Pilot 23/23，MVP-10: 7/8 [1 显式 GAP]，Route 2: 12/14 含 `r2_04_v14` 2/2 及 SW/Creo→CATIA `1.4` 2/2，52 份回执） | ◐（Pilot #0: 8/8 [4/4 主改参 + 4/4 反例]，Route 2 跨端 `1.4`: 2/2 [`sw -> freecad` + `creo -> freecad`]，共 10 份 `crosscad-edit-trial/1` 回执已验真；待补 Pilot #1–#3 & MVP-10 后点亮 `✅`） |

`v1.4.0` 冻结说明：`conformance/manifest.json` 全部 **58 个标准测试样件**（38 件 `1.0–1.2` + 10 件 `1.3` + 10 件 `1.4`）随 [`v1.4.0`](https://github.com/wudahua/CrossCAD-IR/releases/tag/v1.4.0) 正式冻结只读；[RFC-003](rfc/RFC-003-profile-1.4.md) 三端 Stage 3 L1–L4 全满贯通关（CATIA PR #83 ｜ SW PR #85 ｜ Creo PR #86，`r2_04_v14` Step 2 `80→90 mm` 三端 `6/6 task_satisfied`）。

状态图例：
- `✅`：已接入适配器并由 `crosscad-ir conformance run` 产出通过报告（附于对应 PR）。
- `◐`：仓库内已存在部分离线校验/编译能力，但黑盒适配器或 `conformance run` 报告尚未接入验收。
- `🚧`：待开发（括号内为对应任务 ID 与目标里程碑）。
- `—`：架构不适用（SolidWorks 编译器边解析边执行，无独立离线原生计划阶段）。

> **说明**：适配器协议与报告中的 `conformance_level` 字段**只允许填写 `L1` 或 `L2`**，不允许填写 `L3` 或 `L4`（`L3` 仅通过 `crosscad-evidence/1` 证据 JSON 提交并经 `evidence verify` 校验；`L4` 仅通过 `crosscad-edit-trial/1` 或兼容的 `/0` 回执提交并经 `edit-trial verify/summary` 校验）。

## 2. L1 / L2 黑盒适配器协议

各建模仓提供一条离线命令，`crosscad-ir conformance run` 按如下方式调用：

```bash
<adapter-cmd> --level L1|L2 --in <fixture.json> --out <result.json>
```

输出 `result.json`：

```json
{
  "adapter": "MCP_CREO_MechDog 0.120.0",
  "crosscad_ir": "1.1.0",
  "level": "L2",
  "accepted": true,
  "compiled": true,
  "codes": [],
  "gaps": [],
  "warnings": [],
  "native_called": false
}
```

要求：`native_called` 必须为 `false`，超时上限 30 秒，进程退出码 0 表示适配器自身运行正常。

### 2.1 状态变更与校验/归一化顺序契约

1. **状态置为 `✅` 的门槛**：将上表任一 L1/L2 单元格从 `◐`/`🚧` 改为 `✅` 的 PR，必须在 PR 描述中粘贴对应 `crosscad-ir conformance run --level L1|L2` 的报告摘要。
2. **`validate` 与 `normalize` 严格分离（零隐式归一化）**：`crosscad_ir.validate()`、`crosscad-ir validate` 及 L0 合规测试集**绝不**对输入做隐式归一化；如需先升级旧方言，必须显式执行两步：`crosscad-ir normalize input.ir.json --out normalized.ir.json --target <ver>`，再执行 `crosscad-ir validate normalized.ir.json`。
3. **适配器 `accepted` 语义**：`result.json` 中的 `accepted` 始终表示**原始未归一化输入**是否被目标端离线校验器直接接受；L1 级别下 `compiled` 必须为 `false`。
4. **可选诊断字段**：适配器可额外输出 `normalizations_applied`（字符串数组，记录若执行归一化会触发的步骤）与 `accepted_after_normalize`（布尔值）作为诊断信息；`conformance run` 判定器默认忽略这两个字段，不因归一化后可通过而将原始输入判为通过。
5. **负样例期望语法**：合规测试集 `manifest.json` 中负样例使用 `"expect": "reject"`（可选配合 `expect_codes` 指定必须命中的错误码），适配器返回 `accepted: false` 且错误码匹配即视为符合预期。

## 3. L3 实机证据格式（`crosscad-evidence/1`）

JSON Schema 见 `schema/crosscad-evidence.schema.json`。每份证据必须绑定 `fixture` 相对路径与 `fixture_sha256`，并包含实测指标 `metrics` 和结论 `result`：

- `PASS_CORE_STRICT`：所有给出的指标均在 `core_strict` 严格档内；
- `PASS_APPROXIMATED`：在 `approximated` 近似档内（或图含近似节点封顶）；
- `GAP`：离线/前置条件明确拒收，附 `gaps[]`；
- `FAIL`：执行失败或实测指标超差（含方向拉反、静默内埋等）；
- `UNKNOWN`：缺失关键度量或未完成保存重载。

`crosscad-ir evidence verify evidence/` 会强制校验：
1. 符合证据 JSON Schema；
2. `fixture` 文件存在且 SHA-256 一致；
3. `result` 与 `metrics` 自洽（例如 `PASS_CORE_STRICT` 不允许任一指标超严格阈值）；
4. 若给出了可选的 `assembly_metrics`，同时校验子件哈希、配合统计与逐实例位姿误差自洽。

### 3.1 装配级实机证据可选扩展（`assembly_metrics`）

为支撑二期多配合与嵌套子装配 L3 验收，`crosscad-evidence/1` 提供向后兼容的可选字段 `assembly_metrics`（可省略或置 `null`，不影响所有既有证据文件）：

```json
"assembly_metrics": {
  "component_pose_errors": [
    {
      "component": "SPACER_BLOCK.1",
      "translation_abs_m": 0.0,
      "rotation_deg": 0.0,
      "expected_origin_m": [0.0, 0.0, 0.025],
      "actual_origin_m": [0.0, 0.0, 0.025]
    }
  ],
  "constraint_summary": {
    "total": 7,
    "solved": 7,
    "failed": 0,
    "gapped": 0,
    "mate_types": ["lock", "concentric", "coincident", "distance", "parallel", "perpendicular"]
  },
  "part_sha256_map": {
    "parts/base_plate.ir.json": "200b0d99961bd2ed7d236201d99db89bab0f31d0ab8eaba48b402fd8e56152b1"
  }
}
```

`crosscad-ir evidence verify` 对 `assembly_metrics` 执行以下一致性检查：
- **`part_sha256_map`**：支持仓内相对路径或相对装配包根目录的路径（例如 `parts/*.ir.json`），目标文件必须位于仓内且 LF 归一化 SHA-256 与记录一致；
- **`constraint_summary`**：必须满足 `solved + failed + gapped <= total`；声明 `PASS_CORE_STRICT` / `PASS_APPROXIMATED` 时 `failed` 必须为 `0`（`failed_ids` 为空）；声明 `PASS_CORE_STRICT` 时还要求 `solved == total` 且 `gapped == 0`；
- **`component_pose_errors`**：组件名不可重复；声明 `PASS_CORE_STRICT` 时每项须满足 `translation_abs_m <= 1e-5`（`0.01 mm`）且 `rotation_deg <= 0.01°`；声明 `PASS_APPROXIMATED` 时须满足 `translation_abs_m <= 5e-5`（`0.05 mm`）且 `rotation_deg <= 0.5°`。

### 3.2 正式 `L4` 原位编辑与 AI 无状态连续编辑（`crosscad-edit-trial/1`，兼容 `/0`）

经 [RFC-002](rfc/RFC-002-conformance-l4.md) 三方全票签字（CATIA / SolidWorks / Creo，[Issue #69](https://github.com/wudahua/CrossCAD-IR/issues/69)），`L4` 自 `v1.3.2` 起纳入正式合规分级，并与冻结的 `conformance/`、`crosscad-evidence/1` 保持物理隔离（详情与实时看板见 [`spec/EDIT_TRIAL_L4.md`](EDIT_TRIAL_L4.md) 与 [`trials/SUMMARY.md`](../trials/SUMMARY.md)）：

- **校验与汇总命令**：`crosscad-ir edit-trial verify trials/` 与 `crosscad-ir edit-trial summary trials/ --out-md trials/SUMMARY.md`（永久兼容既有 `/0` 回执）。
- **三端点亮 `L4 ✅` 最低门槛**：前置 `L0–L3` 全绿且锁版 `@vX.Y.Z`；Pilot #0–#3 主改参 `17/17` & 防错反例 `6/6` 全拒写；MVP-10 冻结分母 `100%` 已测、`0` 失败/`0` 未捕获静默丢失、`task_satisfied >= 75%`（须在表格括号内透明披露显式 GAP 与 `geometry_only` 数量）。

## 4. 三档降级路径（ADR-007）

| 档位 | `transfer_tier` | 含义 |
|---|---|---|
| Tier 1 完整特征级 | `"feature"` | 全部节点映射为原生可编辑特征 |
| Tier 2 混合 | `"hybrid"` | 核心节点建原生特征，其余用局部 STEP 或原生 plan 补齐 |
| Tier 3 纯几何 | `"brep"` | 整件 STEP 哑实体，保证几何等价 |

几何验收容差不随档位放宽；降级必须在回执中如实标注。
