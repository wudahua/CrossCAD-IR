# 合规分级（L0~L3）、适配器协议与实机证据

> 对应决策：ADR-005、ADR-007。

## 1. 四级合规定义

| 级别 | 含义 | 运行环境 | SW | Creo | CATIA |
|---|---|---|---|---|---|
| **L0** | 通过 `CrossCAD-IR` schema 与 Profile 规则校验 | 本仓 CI（Ubuntu） | ✅ | ✅ | ✅ |
| **L1** | 通过目标端离线校验器 | 各仓 CI | ✅ `validate` | ✅ `validate_profile` | ✅ |
| **L2** | 目标端离线编译成功（产出确定性原生计划） | 各仓 CI | 不适用（边解析边执行） | ✅ C1 | ✅ |
| **L3** | 真机 CAD 执行 + 保存重载 + `baseline` 误差在容差内 | 实机电脑，提交证据 JSON | 证据 JSON | 证据 JSON | 证据 JSON |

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
3. `result` 与 `metrics` 自洽（例如 `PASS_CORE_STRICT` 不允许任一指标超严格阈值）。

## 4. 三档降级路径（ADR-007）

| 档位 | `transfer_tier` | 含义 |
|---|---|---|
| Tier 1 完整特征级 | `"feature"` | 全部节点映射为原生可编辑特征 |
| Tier 2 混合 | `"hybrid"` | 核心节点建原生特征，其余用局部 STEP 或原生 plan 补齐 |
| Tier 3 纯几何 | `"brep"` | 整件 STEP 哑实体，保证几何等价 |

几何验收容差不随档位放宽；降级必须在回执中如实标注。
