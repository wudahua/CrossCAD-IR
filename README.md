# CrossCAD-IR

![version](https://img.shields.io/badge/version-1.1.1-blue) ![license](https://img.shields.io/badge/license-MIT-green) ![python](https://img.shields.io/badge/python-3.10%2B-blue)

**CrossCAD-IR** 是机械狗社区（MechDog）的跨 CAD 特征图交换协议与合规治理仓，为 **SolidWorks / Creo / CATIA** 三个建模 MCP 提供中立、可离线校验、可量化验收的 Layer 1 交换契约。

- 本仓库**只放契约**（规范、JSON Schema、Profile、错误码注册表、纯 Python 校验/归一化/基线对比包、合规测试集、实机 L3 证据与能力矩阵）。
- 本仓库**不放各家 CAD 的执行编译器**，也不含任何 AGPL-3.0 源码（详见 [NOTICE.md](NOTICE.md)）。

## 命名约定（ADR-001）

| 用途 | 规范写法 |
|---|---|
| 项目名、规范名、GitHub 仓库名 | **CrossCAD-IR**（`wudahua/CrossCAD-IR`） |
| IR 文件内 `schema_version` 标识 | `crosscad-ir/1.0`、`crosscad-ir/1.1`、`crosscad-ir/1.2`（保持小写） |
| 跨机交换包结构标识 | `crosscad-package/1`（保持小写） |
| Python 包 | 发布名 `crosscad-ir`，导入名 `crosscad_ir` |

## 两层 IR 模型（ADR-002）

- **Layer 0（各仓自管）**：SolidWorks 原生 Feature Graph IR（49+3 节点）、Creo 原生 plan、CATIA 原生 plan。
- **Layer 1（本仓治理）**：`crosscad-ir/1.x` 交换 Profile（34 零件 + 2 装配节点，米制/弧度、显式右手系 `frame`、几何锚点、禁止拓扑序号）。

## 快速开始

```bash
pip install "crosscad-ir @ git+https://github.com/wudahua/CrossCAD-IR@v1.1.1"
# 本地开发：
pip install -e ".[dev]"
```

```bash
# 校验单份 IR 或 crosscad-package/1 目录
crosscad-ir validate conformance/valid/core/dual_verified_plate.json

# 透明归一化旧方言并输出变更清单
crosscad-ir normalize input.ir.json --out normalized.ir.json --target 1.2

# 运行 L0 合规测试全集
crosscad-ir conformance run --level L0 --report build/l0.json

# 校验 L3 实机证据并重建能力矩阵
crosscad-ir evidence verify evidence/
crosscad-ir matrix build --evidence evidence/ --out matrix/ --update-readme README.md
```

## 参与方仓库

| 角色 | 仓库 | 许可证 |
|---|---|---|
| 契约与合规治理（本仓） | [wudahua/CrossCAD-IR](https://github.com/wudahua/CrossCAD-IR) | MIT |
| SolidWorks 建模 MCP | [wudahua/MCP_Solidworks_Mechdog](https://github.com/wudahua/MCP_Solidworks_Mechdog) | AGPL-3.0 |
| Creo 建模 MCP | [wudahua/MCP_CREO_MechDog](https://github.com/wudahua/MCP_CREO_MechDog) | MIT |
| CATIA V5 建模 MCP | [wudahua/MCP_CATIA_MechDog](https://github.com/wudahua/MCP_CATIA_MechDog) | MIT |

## 实机互通能力矩阵（由 `evidence/` 自动生成）

> **证据来源与 CI 边界说明**：本矩阵由 `crosscad-ir matrix build` 根据 `evidence/` 目录自动汇总。本仓 CI **不运行任何实机 CAD**，仅校验每份证据的 JSON Schema、规范化（LF）后的 `fixture_sha256` 以及 `metrics` 与 `result` 的自洽性；实机执行真实性由提交者负责，并由维护者定期抽检复现。原始实测记录与环境元数据见 [`evidence/`](evidence/)。

<!-- MATRIX:START -->
| 链路（源 → 目标） | 夹具数 | 严格通过 | 近似通过 | GAP | 失败 | 未知 | 目标版本 |
|---|---:|---:|---:|---:|---:|---:|---|
| `creo -> solidworks` | 4 | 0 | 0 | 0 | 2 | 2 | MCP_Solidworks_Mechdog 0.26.13 |
| `solidworks -> creo` | 2 | 2 | 0 | 0 | 0 | 0 | MCP_CREO_MechDog 0.120.0 |
<!-- MATRIX:END -->

## 规范导航

- [交换 Profile 规范](spec/EXCHANGE_PROFILE.md)
- [两层 IR 模型](spec/LAYERS.md)
- [单位、坐标架与拉伸方向基准](spec/UNITS_AND_FRAMES.md)
- [三方配合映射真值表](spec/MATE_MAPPING.md)
- [扩展声明机制](spec/EXTENSIONS.md)
- [合规分级与实机证据](spec/CONFORMANCE.md)
- [治理、变更分级与发版流程](spec/GOVERNANCE.md)
- [架构决策记录（ADR-001 ~ ADR-009）](spec/adr/)
