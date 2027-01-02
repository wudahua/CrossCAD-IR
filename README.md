# CrossCAD-IR

![version](https://img.shields.io/badge/version-1.4.6-blue) ![license](https://img.shields.io/badge/license-MIT-green) ![python](https://img.shields.io/badge/python-3.10%2B-blue) ![schema](https://img.shields.io/badge/JSON%20Schema-Draft%202020--12-informational) ![CAD](https://img.shields.io/badge/CAD-SolidWorks%20%7C%20Creo%20%7C%20CATIA%20%7C%20FreeCAD-orange)

当前正式版 **`v1.4.6`**（2027-01-02，零触碰历史冻结 Profile `1.0.0–1.4.0` 与 58 件 L0 标准测试样件，对 `@v1.4.0`–`@v1.4.5` 100% 向后兼容）：在 `v1.4.4/v1.4.5` 野生模型与履带滑板车防漏护栏基础上，正式发布 **`crosscad-package/1` 官方 JSON Schema 与 `crosscad-ir package verify` 整包体检器**（32/32 现存包 0 错 0 警）、**纯标准库零 CAD 离线装配 6-DOF 自由度静态体检器 `crosscad-ir dof-audit`**（Clean-Room 借鉴 MIT `Solidworks_ClashMate_MechDog`，10/10 真实装配实证零冲突零未解析）、**AI 建模 Skill 2.0 双轨草图设计意图升级**（[`skills/crosscad-ir-author/`](skills/crosscad-ir-author/)）及 **[RFC-004 (`Profile 1.5`) 草案](spec/rfc/RFC-004-profile-1.5.md)**；至此 **四核六仓全员对齐 `@v1.4.5` 完成 Phase 8 / 8.5 / 8.6 大满贯收官**！基于已冻结的 [RFC-003](spec/rfc/RFC-003-profile-1.4.md) / **`Profile 1.4.0`（40 节点）**，四端已完成 **`58/58`** L0–L2 标准测试样件、**`204` 份 L3 实机证据 / `193` 条纯参数化矩阵（另 `3` 条独立 `hybrid_brep` 矩阵）**（含 `8Bar_Elevator` 四核 `13/13` 单件 + 总成全 **`PASS_CORE_STRICT`**，SW/Creo/FreeCAD/CATIA 全绿）与 **`243`** 份已验真 L4 回执（Pilot #0–#3 **`92/92`**、MVP-10 **`35/35`** 适用对 [`68` 份回执，非 GAP **`33/33`** 零降级]、Route 2 **`49/49`**、Phase 8 `8Bar_Elevator` `8` 份回执 [SW `2/2`、Creo `2` 份、FreeCAD `2/2`、CATIA `1/2`]、Phase 9 `RFC-004` Stage 3 CATIA `2/2`、Creo `2/2`、SW `2/2`），并经独立裁判仓 [**CrossCAD-IR-Bench**](https://github.com/wudahua/CrossCAD-IR-Bench) 完成 **`BENCH-M6`（`@v1.4.5` + `FreeCAD v0.6.4`）千件防漏与 2.0 草图意图覆盖基线复测**（有效总榜 **`930/962 = 96.67%`**、`DeepCAD 500/500 = 100%`、`Fusion 193/195 = 98.97%`、`FreeCAD-library 237/267 = 88.76%`、野生草图约束保留 **`95.15%`** / 驱动尺寸保留 **`98.22% (0 RB)`**、**`SKETCH_INTENT_UNEXPORTED = 0`**、全量 `A_protocol_semantic = 0`）。[更新日志](CHANGELOG.md) · [千件压测与裁判仓](https://github.com/wudahua/CrossCAD-IR-Bench) · [GitHub Release v1.4.6](https://github.com/wudahua/CrossCAD-IR/releases/tag/v1.4.6) · [L4 认证看板](trials/SUMMARY.md) · [合规分级 L0–L4](spec/CONFORMANCE.md) · [交换 Profile 规范](spec/EXCHANGE_PROFILE.md)

> 让 SolidWorks、Creo、CATIA、FreeCAD 四个建模 MCP 说同一种「特征图普通话」——实现**可编辑参数化特征互通**，而不是只能看的死网格。

**CrossCAD-IR** 是由 **[机械狗社区](https://mechdog.cn/about.html)** 发起并开源的跨 CAD 特征图交换协议与合规治理仓。它为 **SolidWorks / Creo / CATIA / FreeCAD** 四个建模 MCP 提供中立、可离线校验、可量化验收的 Layer 1 交换契约，并沉淀统一 JSON Schema、合规测试集、实机 L3 证据与自动生成的能力矩阵。

- **适合**：跨 CAD 特征级互通规范制定、导出器/执行器离线强校验与归一化、几何基线防「静默拉反」验收、以实机证据驱动维护四方互通能力矩阵。
- **不适合**：直接在本仓内寻找各家 CAD 的执行编译器或 COM/Toolkit 源码——本仓**只放契约与纯 Python 离线工具**，不含任何 AGPL-3.0 源码（详见 [NOTICE.md](NOTICE.md)）。

---

## 架构总览

![CrossCAD-IR 星形互通架构](docs/assets/crosscad-ir-architecture.svg)

---

## 核心亮点

- **两层 IR 解耦（ADR-002）**：把各仓自管的 Layer 0 原生特征图/计划与本仓治理的 Layer 1 交换 Profile 明确分层，既不束缚本家内核能力，又守住跨内核几何等价底线。
- **零 CAD 依赖离线两段强校验**：纯 Python 实现（仅依赖 `jsonschema`），Windows/Linux 均可运行；`validate` 与 `normalize` 严格分离（零隐式归一化），一次性返回全量错误、GAP 与警告。
- **量化几何基线防「静默出错」**：内置 `baseline.compare`（`core_strict` / `approximated` 两档容差），除体积与表面积外强制比对包围盒、质心与主惯量/主轴，精准拦截「体积相同但拉伸方向拉反」的静默错误（已在 SW-08 F1/F2 实测坐实）。
- **实机证据驱动与 Clean-Room 隔离**：能力矩阵由 `evidence/` 下带 LF 归一化 `fixture_sha256` 的 JSON 证据自动重建；仓库采用 MIT 许可，与 AGPL-3.0 上游实现严格隔离。
- **`L0–L4` 原位编辑与 AI 无状态二改认证**：不仅验证静态几何重建（`L3` `final_reload`），更以局部特征不变量量化核验跨内核特征树原位改参与清会话续改（`L4`），严防静默丢失特征。
- **2.0 设计意图双轨保真与出厂门禁（Phase 8）**：在精确 `profile` 坐标保底之上正式转正可选的 `sketch.constraints[]` / `dimensions[]`（`eid`/`point` 锚点、`1e-5 m / 1e-4 rad` 几何自洽核验、`intent_summary` 反静默丢意图披露）与 `crosscad-ir export-verify` 导出器出厂门禁，兼顾几何稳定性与可编辑设计意图。

---

## 仓库与能力一览

| 目录 / 文件 | 说明 |
| --- | --- |
| [`spec/`](spec/) | 交换 Profile、两层 IR、单位与坐标架、三方配合真值表、扩展声明、合规分级、治理规则及 ADR-001 ~ ADR-009 |
| [`schema/`](schema/) | Draft 2020-12 JSON Schema（`crosscad-ir.schema.json`、`crosscad-evidence.schema.json`、`crosscad-edit-trial.schema.json`、`crosscad-package.schema.json`） |
| [`profiles/`](profiles/) | `profile-1.0.0.json`（32 节点，frozen）、`profile-1.1.0.json`（36 节点）、`profile-1.2.0.json`（38 节点，frozen）、`profile-1.3.0.json`（39 节点，frozen，RFC-001）、`profile-1.4.0.json`（40 节点，**frozen**，RFC-003） |
| [`codes/codes.json`](codes/codes.json) | 39 项统一错误码、GAP 码与告警码注册表 |
| [`crosscad_ir/`](crosscad_ir/) | 纯 Python 核心包（`validate`、`normalize`、`baseline`、`export_verify`、`package`、`dof_audit`、`evidence`、`edit_trial`、`matrix`、`conformance`、`profiles`、`codes`、`units`）与 CLI |
| [`conformance/`](conformance/) | L0/L1/L2 合规标准测试样件（58 个冻结样件：38 件 `1.0–1.2` + 10 件 `1.3` + 10 件 `1.4`，含 BR-03 翻转帧、RFC-001 与 RFC-003 样板）及 `manifest.json` |
| [`handoff/`](handoff/) | 跨仓只读外部交接包归档（`crosscad-package/1`，共 29 套，含 7 个装配样板。其中 `handoff/catia/` 13 件（10 零件 + 3 装配）、`handoff/solidworks/` 9 件（6 零件 + 3 装配）、`handoff/creo/` 5 件（4 零件 + 1 装配）、`handoff/freecad/` 2 件（2 零件，Profile 1.4.0）；不计入已冻结 L0 标准测试样件集） |
| [`evidence/`](evidence/) | 按目标 CAD 归档的 `crosscad-evidence/1` L3 实机证据 JSON（当前 192 份） |
| [`matrix/`](matrix/) | 由 `evidence/` 自动生成的 `matrix.json` 与 `matrix.md` |
| [`trials/`](trials/) | 正式 L4 原位编辑试验基准（**`237`** 份已验真回执，**四端 `L4 ✅ CERTIFIED` 全满贯**：商用三端 Pilot #0–#3 `69/69` + MVP-10 `49/49` [非 GAP `24/24` 零降级] + Route 2 `47/47` + Phase 6.5 开放片体试点 SW `6/6` + Creo `6/6` + Phase 8 `8Bar_Elevator` 试验 SW `2/2` & Creo `2` 份 & FreeCAD `2/2` & CATIA `1/2`；FreeCAD Pilot #0–#3 `23/23` + MVP-10 **`19/19`** [`9/10` 通过 + `1` 显式 GAP] + Route 2 跨端 `1.4` `2/2` + 开放片体试点 `6/6`；零漂移看板 [`trials/SUMMARY.md`](trials/SUMMARY.md)） |
| [`examples/minimal_adapter/`](examples/minimal_adapter/) | Hello Plate 最小 L1/L2 黑盒离线适配器示例与快速入门 |
| [`skills/crosscad-ir-author/`](skills/crosscad-ir-author/) | 面向 AI 建模的 `LLM → CrossCAD-IR 1.4` 编写 Skill（40 节点速查、27 校验码自愈手册、离线修复脚本与 6 套通过 CI 的黄金 Few-Shot 示例） |
| [`tools/probes/`](tools/probes/) | 独立实机探针与复跑指南（CATIA V5 装配约束探针 + B32 SP6 实测结果；SW-08 翻转帧复跑指南） |
| [`docs/tasks/`](docs/tasks/) | 面向各 MCP 仓库分发的跨仓实施任务卡（如 SW-03、[Phase 6.5 曲面试点](docs/tasks/任务卡_Phase6.5_四端升锁v1.4.2与曲面P0对齐及开放片体试点.md)、[Phase 8 草图约束与驱动尺寸互通](docs/tasks/任务卡_Phase8_草图几何约束与驱动尺寸无损互通及导出自检门禁.md)、[Phase 8.5 野生总成防漏门禁与四端清零](docs/tasks/任务卡_Phase8.5_野生装配体跨核防漏门禁与四端编译器缺陷清零.md)、[Phase 8.6 `BENCH-M6` 千件复测](docs/tasks/任务卡_Phase8.6_BENCH_M6_v145防漏门禁与2.0草图意图千件基线复测.md)） |

### 命名约定（ADR-001）

| 用途 | 规范写法 |
| --- | --- |
| 项目名、规范名、GitHub 仓库名 | **CrossCAD-IR**（`wudahua/CrossCAD-IR`） |
| IR 文件内 `schema_version` 标识 | `crosscad-ir/1.0`、`crosscad-ir/1.1`、`crosscad-ir/1.2`、`crosscad-ir/1.3`、`crosscad-ir/1.4`（保持小写） |
| 跨机交换包结构标识 | `crosscad-package/1`（保持小写） |
| L3 实机证据格式标识 | `crosscad-evidence/1`（保持小写） |
| 正式 L4 原位编辑回执格式标识 | `crosscad-edit-trial/1`（兼容 `/0`，保持小写） |
| Python 包 | 发布名 `crosscad-ir`，导入名 `crosscad_ir` |

---

## 快速开始

### 1. 环境要求与安装

- **环境要求**：Python `3.10+`（纯 Python，仅依赖 `jsonschema>=4.20,<5`，无需安装任何 CAD 软件）。
- **锁定正式版安装**（推荐各 MCP 仓使用 PEP 508 git tag 直链，本期不上 PyPI）：

```bash
pip install "crosscad-ir @ git+https://github.com/wudahua/CrossCAD-IR@v1.4.6"
# 本地开发：
pip install -e ".[dev]"
```

### 2. 常用 CLI 命令

```bash
# 校验单份 IR 或 crosscad-package/1 目录（零隐式归一化）
crosscad-ir validate conformance/valid/core/dual_verified_plate.json

# 导出器出厂自检（L0 + 草图设计意图审计 + 可选根覆盖率/基线对拍）
crosscad-ir export-verify input.ir.json --profile 1.4 --strict-intent

# 整包离线体检（Manifest Schema / 路径穿越 / SHA-256 / 断链 / 域隔离 / 6-DOF 预检）
crosscad-ir package verify path/to/pkg_dir --strict-export --strict-intent --strict-fields --check-dof

# 零 CAD 离线装配 6-DOF 自由度静态体检（支持假设解锁指定配合）
crosscad-ir dof-audit path/to/pkg_or_assembly.ir.json [--exclude-mate MATE_ID]

# 透明归一化旧方言并输出变更清单（再单独 validate）
crosscad-ir normalize input.ir.json --out normalized.ir.json --target 1.4

# 量化对比几何基线（支持 core_strict / approximated）
crosscad-ir baseline compare expected.baseline.json actual.baseline.json --tier core_strict

# Schema 自检与 L0 合规测试全集
crosscad-ir schema selfcheck
crosscad-ir conformance run --level L0 --report build/l0.json

# 校验 L3 实机证据并重建能力矩阵 / 查看按版本筛选视图
crosscad-ir evidence verify evidence/
crosscad-ir matrix build --evidence evidence/ --out matrix/ --update-readme README.md
crosscad-ir matrix view --evidence evidence/ --target-cad creo

# 校验与汇总正式 L4 原位编辑回执看板
crosscad-ir edit-trial verify trials/
crosscad-ir edit-trial summary trials/ --out-md trials/SUMMARY.md

# 检测两个版本 Profile 是否存在破坏性变更
crosscad-ir diff-profile --base origin/main --head HEAD
```

### 3. Python API 示例

<details>
<summary>查看 <code>crosscad_ir</code> 常用 API 调用示例（点击展开）</summary>

```python
import crosscad_ir as cx

# 1. 两段强校验（不修改入参，不隐式归一化）
report = cx.validate(graph, profile="1.4")
if not report.ok:
    print(report.errors, report.gaps)

# 2. 显式透明归一化旧方言
graph_v14, applied = cx.normalize(graph, target_profile="1.4")

# 3. 几何基线对比（体积 / 面积 / 包围盒 / 质心 / 主惯量与主轴）
res = cx.baseline.compare(expected_baseline, actual_baseline, tier="core_strict")
print(res["verdict"], res["metrics"])
```

</details>

---

## 实机互通能力矩阵（由 `evidence/` 自动生成）

> **证据来源与 CI 边界说明**：本矩阵由 `crosscad-ir matrix build` 根据 `evidence/` 目录自动汇总。本仓 CI **不运行任何实机 CAD**，仅校验每份证据的 JSON Schema、规范化（LF）后的 `fixture_sha256` 以及 `metrics` 与 `result` 的自洽性；实机执行真实性由提交者负责，并由维护者定期抽检复现。原始实测记录与环境元数据见 [`evidence/`](evidence/)。

<!-- MATRIX:START -->
| 链路（源 → 目标） | 夹具数 | 严格通过 | 近似通过 | GAP | 失败 | 未知 | 目标版本 |
|---|---:|---:|---:|---:|---:|---:|---|
| `catia -> creo` | 13 | 12 | 1 | 0 | 0 | 0 | MCP_CREO_MechDog 0.127.0, MCP_CREO_MechDog 0.128.1, MCP_CREO_MechDog 0.128.2, MCP_CREO_MechDog 0.128.3, MCP_CREO_MechDog 0.128.8, MCP_CREO_MechDog 0.135.1 |
| `catia -> freecad` | 13 | 12 | 1 | 0 | 0 | 0 | MCP_FreeCAD_MechDog 0.1.35 |
| `catia -> solidworks` | 13 | 12 | 1 | 0 | 0 | 0 | MCP_Solidworks_Mechdog 0.30.1, MCP_Solidworks_Mechdog 0.33.0+dev, MCP_Solidworks_Mechdog 0.33.3, MCP_Solidworks_Mechdog 0.34.3, MCP_Solidworks_Mechdog 0.35.0 |
| `creo -> catia` | 5 | 5 | 0 | 0 | 0 | 0 | MCP_CATIA_MechDog 1.20.1, MCP_CATIA_MechDog 1.8.1, MCP_CATIA_MechDog 1.9.3 |
| `creo -> freecad` | 5 | 5 | 0 | 0 | 0 | 0 | MCP_FreeCAD_MechDog 0.1.35 |
| `creo -> solidworks` | 9 | 9 | 0 | 0 | 0 | 0 | MCP_Solidworks_Mechdog 0.30.0, MCP_Solidworks_Mechdog 0.33.1, MCP_Solidworks_Mechdog 0.33.3, MCP_Solidworks_Mechdog 0.35.1 |
| `freecad -> catia` | 2 | 2 | 0 | 0 | 0 | 0 | MCP_CATIA_MechDog 1.20.1 |
| `freecad -> creo` | 2 | 2 | 0 | 0 | 0 | 0 | MCP_CREO_MechDog 0.141.0, MCP_CREO_MechDog 0.141.1 |
| `freecad -> solidworks` | 2 | 2 | 0 | 0 | 0 | 0 | MCP_Solidworks_Mechdog 0.35.2 |
| `hand_authored -> catia` | 29 | 29 | 0 | 0 | 0 | 0 | MCP_CATIA_MechDog 1.1.0, MCP_CATIA_MechDog 1.10.0, MCP_CATIA_MechDog 1.18.0, MCP_CATIA_MechDog 1.21.0, MCP_CATIA_MechDog 1.23.2, MCP_CATIA_MechDog 1.3.0 |
| `hand_authored -> creo` | 32 | 32 | 0 | 0 | 0 | 0 | MCP_CREO_MechDog 0.125.0, MCP_CREO_MechDog 0.127.0, MCP_CREO_MechDog 0.128.2, MCP_CREO_MechDog 0.128.9+dev (999394ba), MCP_CREO_MechDog 0.135.1, MCP_CREO_MechDog 0.143.0, MCP_CREO_MechDog 0.157.0+stage3 |
| `hand_authored -> freecad` | 11 | 11 | 0 | 0 | 0 | 0 | MCP_FreeCAD_MechDog 0.4.0, MCP_FreeCAD_MechDog 0.6.8+stage3.8d2b3ff, MCP_FreeCAD_MechDog 0.6.8+stage3.d6662c9 |
| `hand_authored -> solidworks` | 30 | 30 | 0 | 0 | 0 | 0 | MCP_Solidworks_Mechdog 0.30.0, MCP_Solidworks_Mechdog 0.31.0, MCP_Solidworks_Mechdog 0.34.0+dev (60173fd), MCP_Solidworks_Mechdog 0.35.0, MCP_Solidworks_Mechdog 0.35.4, MCP_Solidworks_Mechdog 0.36.7+stage3.98b100c |
| `solidworks -> catia` | 11 | 11 | 0 | 0 | 0 | 0 | MCP_CATIA_MechDog 1.1.0, MCP_CATIA_MechDog 1.19.0, MCP_CATIA_MechDog 1.23.1, MCP_CATIA_MechDog 1.4.1, MCP_CATIA_MechDog 1.4.2, MCP_CATIA_MechDog 1.8.1, MCP_CATIA_MechDog 1.9.1 |
| `solidworks -> creo` | 11 | 11 | 0 | 0 | 0 | 0 | MCP_CREO_MechDog 0.125.0, MCP_CREO_MechDog 0.128.1, MCP_CREO_MechDog 0.128.2, MCP_CREO_MechDog 0.128.4, MCP_CREO_MechDog 0.135.1, MCP_CREO_MechDog 0.149.0 |
| `solidworks -> freecad` | 9 | 9 | 0 | 0 | 0 | 0 | MCP_FreeCAD_MechDog 0.1.35, MCP_FreeCAD_MechDog 0.6.2 |
| `solidworks -> solidworks` | 1 | 1 | 0 | 0 | 0 | 0 | MCP_Solidworks_Mechdog 0.36.0 |

### 半参数化混合基座独立矩阵（`transfer_tier: hybrid_brep`，与纯参数化 L3 统计严格隔离）

| 链路（源 → 目标） | 样件数 | 严格通过 | 近似通过 | GAP | 失败 | 未知 | 目标版本 |
|---|---:|---:|---:|---:|---:|---:|---|
| `freecad -> freecad` | 1 | 1 | 0 | 0 | 0 | 0 | MCP_FreeCAD_MechDog 0.6.8+stage3.d6662c9 |
| `hand_authored -> catia` | 1 | 1 | 0 | 0 | 0 | 0 | MCP_CATIA_MechDog 1.23.2 |
| `hand_authored -> creo` | 1 | 1 | 0 | 0 | 0 | 0 | MCP_CREO_MechDog 0.157.0+stage3 |
| `hand_authored -> solidworks` | 1 | 1 | 0 | 0 | 0 | 0 | MCP_Solidworks_Mechdog 0.36.7+stage3.98b100c |
<!-- MATRIX:END -->

> L0 – L4 完整合规认证状态以 [`spec/CONFORMANCE.md`](spec/CONFORMANCE.md) 与 [`trials/SUMMARY.md`](trials/SUMMARY.md) 为准（**SolidWorks / Creo / CATIA / FreeCAD 四端均已完成官方合规认证并全列点亮 `L0–L4 ✅`**）。

---

## 关于我们 · 机械狗社区

本项目由 **[机械狗社区](https://mechdog.cn/about.html)** 发起人 **David（[@wudahua](https://github.com/wudahua)）** 发起维护。

**机械狗社区** 是一个专注于机械领域的互联网社群，通过分享「AI + 机械」工具与实践、设计图纸、技术文档、机械视频、招聘信息与采购/设计需求，已汇聚 **40 万+** 机械行业从业者。

### 社区平台矩阵（扫码入口见 [mechdog.cn/about.html](https://mechdog.cn/about.html)）

| 平台 | 名称 | 主要内容 |
| --- | --- | --- |
| **官网** | [机械狗社区（mechdog.cn）](https://mechdog.cn/) | 社区导航、AI+机械专题与官方扫码入口 |
| **微信公众号** | `机械图纸狗` / `机械视频狗` | 每日免费分享机械设计图纸、精选机械视频 |
| **微信小程序** | `极客共享` | 机械图纸搜索下载、视频学习、机械知识库 |
| **视频号 / 抖音 / B 站** | `机械狗社区` | 机械设计图纸与 AI+CAD 实战演示视频 |
| **微信交流群** | 社区微信群 | 每日图纸/视频分享与 AI 建模交流答疑 |
| **知识星球** | `机械狗 VIP 社区` | 机械加工、设备采购、委托设计等需求对接与深度资源 |

### 机械狗社区「AI + 机械」开源矩阵

| 方向 | 项目仓库 | 简介 | 许可证 |
| --- | --- | --- | --- |
| **跨 CAD 协议治理** | [CrossCAD-IR](https://github.com/wudahua/CrossCAD-IR)（本项目） | 跨 CAD 特征图交换契约、Schema、校验包、合规测试集与能力矩阵 | MIT |
| **Creo 建模** | [MCP_CREO_MechDog](https://github.com/wudahua/MCP_CREO_MechDog) | 一句话生成可编辑原生特征树（草图/实体/钣金/装配/工程图/曲面），官方 Toolkit 驱动 | MIT |
| **SOLIDWORKS 建模** | [MCP_Solidworks_Mechdog](https://github.com/wudahua/MCP_Solidworks_Mechdog) | 逆向重建与三维建模：特征级 IR、确定性编译、装配与回环验证 | AGPL-3.0 |
| **SOLIDWORKS 仿真** | [Solidworks_ClashMate_MechDog](https://github.com/wudahua/Solidworks_ClashMate_MechDog) | 本机自动运行 Motion Analysis 运动仿真与姿态核验 | MIT |
| **SOLIDWORKS 工程图** | [Solidworks_AssetMate_MechDog](https://github.com/wudahua/Solidworks_AssetMate_MechDog) | 一条命令出工程图，覆盖出图、标注、自检与原生 BOM 明细表 | MIT |
| **CATIA V5 建模** | [MCP_CATIA_MechDog](https://github.com/wudahua/MCP_CATIA_MechDog) | 一句话生成可编辑原生特征树，COM Automation 驱动 | MIT |
| **FreeCAD 建模** | [MCP_FreeCAD_MechDog](https://github.com/wudahua/MCP_FreeCAD_MechDog) | 开源免费第 4 核，基于 OpenCASCADE（OCCT）实现可编辑参数化建模与跨核互通 | MIT |
| **千件压测与几何裁判** | [CrossCAD-IR-Bench](https://github.com/wudahua/CrossCAD-IR-Bench) | 1,000 份开源参数化模型无头长尾压测（有效总榜 `96.78%`：DeepCAD `100%` / Fusion `98.97%` / 野生 FreeCAD `89.14%`）与第三方 OCCT 中立几何裁判 | MIT |

---

## 文档导航

| 我想… | 查看文档 |
| --- | --- |
| 了解交换 Profile 节点定义与约束细则 | [spec/EXCHANGE_PROFILE.md](spec/EXCHANGE_PROFILE.md) |
| 区分 Layer 0 原生 IR 与 Layer 1 交换契约 | [spec/LAYERS.md](spec/LAYERS.md) |
| 查单位、右手系坐标架与 `extrude_direction_basis` 规则 | [spec/UNITS_AND_FRAMES.md](spec/UNITS_AND_FRAMES.md) |
| 对照三方装配配合映射真值表（SW / Creo 10 / CATIA B32/B30） | [spec/MATE_MAPPING.md](spec/MATE_MAPPING.md) |
| 查阅 Profile 1.3 RFC 提案（`draft` / `rib` / 钣金曲面三方标定） | [spec/rfc/RFC-001-profile-1.3.md](spec/rfc/RFC-001-profile-1.3.md) |
| 查阅 L4 原位编辑合规分级转正 RFC（已冻结） | [spec/rfc/RFC-002-conformance-l4.md](spec/rfc/RFC-002-conformance-l4.md) |
| 查阅 Profile 1.4 RFC 提案（`A2`/`A5`/`A1`，已随 `v1.4.0` 正式冻结） | [spec/rfc/RFC-003-profile-1.4.md](spec/rfc/RFC-003-profile-1.4.md) |
| 使用 `extensions_used` / `extensions_required` 扩展声明 | [spec/EXTENSIONS.md](spec/EXTENSIONS.md) |
| 了解 L0~L4 合规分级、适配器协议与各端状态 | [spec/CONFORMANCE.md](spec/CONFORMANCE.md) |
| 了解正式 L4 原位编辑规范与认证看板 | [spec/EDIT_TRIAL_L4.md](spec/EDIT_TRIAL_L4.md)、[trials/SUMMARY.md](trials/SUMMARY.md) |
| 参与 Phase 4 路线 2 真实复杂工程件压测 | [trials/route2_complex_cases/README.md](trials/route2_complex_cases/README.md) |
| 查阅 1,000 份开源模型无头压测终榜与 `RFC-004` 实证评估 | [CrossCAD-IR-Bench 终局评估报告](https://github.com/wudahua/CrossCAD-IR-Bench/blob/main/reports/rfc004_empirical_assessment_v142.md) |
| 运行 Hello Plate 最小离线适配器示例 | [examples/minimal_adapter/README.md](examples/minimal_adapter/README.md) |
| 用大模型编写并离线自愈 `CrossCAD-IR 1.4`（AI Skill） | [skills/crosscad-ir-author/SKILL.md](skills/crosscad-ir-author/SKILL.md) |
| 查看变更分级（A/B/C）、发版与分支治理规则 | [spec/GOVERNANCE.md](spec/GOVERNANCE.md) |
| 查阅 9 条关键架构决策记录 | [spec/adr/](spec/adr/) |
| 运行 CATIA 装配约束探针 / 复跑 SW-08 翻转帧验证 | [tools/probes/catia_asm/README.md](tools/probes/catia_asm/README.md)、[tools/probes/sw08_flipped_frame/README.md](tools/probes/sw08_flipped_frame/README.md) |
| 查看待分发的跨仓任务卡（SW-03 / Phase 6.5 曲面试点 / Phase 8 草图设计意图 / Phase 8.5 野生总成清零） | [任务卡_SW-03_拉伸方向基准与回执告警.md](docs/tasks/任务卡_SW-03_拉伸方向基准与回执告警.md)、[任务卡_Phase6.5_四端升锁v1.4.2与曲面P0对齐及开放片体试点.md](docs/tasks/任务卡_Phase6.5_四端升锁v1.4.2与曲面P0对齐及开放片体试点.md)、[任务卡_Phase8_草图几何约束与驱动尺寸无损互通及导出自检门禁.md](docs/tasks/任务卡_Phase8_草图几何约束与驱动尺寸无损互通及导出自检门禁.md)、[任务卡_Phase8.5_野生装配体跨核防漏门禁与四端编译器缺陷清零.md](docs/tasks/任务卡_Phase8.5_野生装配体跨核防漏门禁与四端编译器缺陷清零.md)、[`trials/surface_open_sheet_pilot/`](trials/surface_open_sheet_pilot/README.md) |
| 查看版本更新记录 / 安全策略 / 文件来源声明 | [CHANGELOG.md](CHANGELOG.md)、[SECURITY.md](SECURITY.md)、[NOTICE.md](NOTICE.md) |

---

## 已知边界

- 本仓库**不包含**任何 CAD 执行编译器，也不会在 CI 中启动真实 CAD；各建模端当前 L0–L4 真实状态见 [spec/CONFORMANCE.md](spec/CONFORMANCE.md)、[`trials/SUMMARY.md`](trials/SUMMARY.md) 与上方自动矩阵。
- Profile `1.0.0–1.4.0` 均已正式冻结（覆盖 40 类草图/实体/曲面/钣金/装配配合/装饰螺纹节点，并完成四核 L0–L4 实机认证）；
- 本期暂不发布到 PyPI，请通过 GitHub Tag 直链（如 `@v1.4.5`）锁定依赖；请勿锁定 `main` 分支。
- 严禁修改 IR 文件内的协议标识大小写（`crosscad-ir/1.x`、`crosscad-package/1`、`crosscad-evidence/1`、`crosscad-edit-trial/0`、`crosscad-edit-trial/1`）。

---

## 参与开发与许可证

- **提交 PR 前请先阅读 [`AGENTS.md`](AGENTS.md)**（沉淀了 9 条跨内核契约红线、防 `GH013` 矩阵同步规则、物理复算清单与本地 AI Agent 自检指引）。
- **提交 PR 前本地门禁**：
  ```bash
  python -m unittest discover -s tests -q  # 或 python -m pytest -q
  crosscad-ir schema selfcheck
  crosscad-ir conformance run --level L0 --report build/l0.json
  crosscad-ir evidence verify evidence/
  crosscad-ir edit-trial verify trials/
  python tools/check_version_consistency.py
  crosscad-ir diff-profile --base origin/main --head HEAD
  ```
- **治理与分支规则**：`main` 受分支保护，所有变更须走 PR、通过 `gate (3.10)` / `gate (3.12)` 并在 [spec/GOVERNANCE.md](spec/GOVERNANCE.md) 规则下审批合并；问题与提案请提交至 [GitHub Issues](https://github.com/wudahua/CrossCAD-IR/issues)。
- **许可证**：[MIT](LICENSE)。第三方与 Clean-Room 来源声明见 [NOTICE.md](NOTICE.md)。
