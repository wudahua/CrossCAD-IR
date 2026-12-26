# CATIA V5 装配约束能力探针（`tools/probes/catia_asm/`）

本目录归档用于验证 **CATIA V5 COM Automation 装配约束能力** 的独立探针脚本、实测结果与执行指南。

## 目的

定位开源项目 `MCP_CATIA_MechDog` 在 CATIA V5 上调用 `AddMonoEltCst` / `AddBiEltCst` 返回 `E_FAIL` 的根因（究竟是许可证/环境限制，还是调用方式错误），并在真实几何（带 Ø10 通孔的方块与 Ø10 销）上验证同轴、面接触等约束的引用格式与求解结果。

## 目录内容

| 文件 | 说明 |
|---|---|
| `mechdog_asm_probe.py` | v1 探针：对比 `MCP_CATIA_MechDog` 原写法（R1）与宏录制器标准引用写法（R2，基准平面） |
| `mechdog_asm_probe_v2.py` | v2.1 探针：在实体面与轴上测试同轴（`code 2` + `Axis:()`）和面接触（`code 20`），并做故意放歪后的求解验证 |
| `mechdog_asm_probe.catvbs` | VBScript 宏版基础探针（无 Python 环境时使用） |
| `给AI的执行指令.md` / `给AI的执行指令_v2.md` | 分别对应 v1 / v2.1 探针的实机 AI 执行指令 |
| `操作说明.md` | 人工在 CATIA 界面手工验证、录宏及运行 VBScript 宏的说明 |
| `实测结论.md` | 基于 B32 SP6 两轮实测整理的结论与 `MCP_CATIA_MechDog` 修复方案 |
| `results/` | B32 SP6（V5-6R2022）实测原始 JSON 与结果摘要（`v1_*`、`v2_*`） |

## 环境与安全要求

- **操作系统**：Windows（需安装并**手动启动**已授权的 CATIA V5，终端权限级别须与 `CNEXT.exe` 一致）。
- **Python 依赖**：仅需在本地虚拟环境中安装 `pywin32`（`python -m venv .venv`）。
- **安全规则**：
  - 探针只允许**新建**装配文档，结束时自动不保存关闭；
  - 存在未保存文档时 `mechdog_asm_probe_v2.py` 会直接拒绝运行（退出码 4）；
  - **不得**修改许可证、CATIA 设置、注册表或系统配置，许可证仅做只读检查。

## 运行命令

```powershell
git clone https://github.com/wudahua/CrossCAD-IR.git
cd CrossCAD-IR\tools\probes\catia_asm

python -m venv .venv
.\.venv\Scripts\python -m pip install pywin32

# 查看参数
.\.venv\Scripts\python mechdog_asm_probe.py --help
.\.venv\Scripts\python mechdog_asm_probe_v2.py --help

# v1：基准平面约束对比
.\.venv\Scripts\python mechdog_asm_probe.py --out .\out\v1_result.json

# v2.1：实体面/轴同轴与面接触求解验证
.\.venv\Scripts\python mechdog_asm_probe_v2.py --out .\out\v2_result.json
```

> 默认输出目录 `out/` 及根目录下临时 `mechdog_asm_probe*_result.json` 已在仓根 `.gitignore` 中忽略，不会污染工作区。

## 版本演进与 B32 SP6 实测摘要

- **v1（基准平面）**：在 CATIA V5-6R2022（B32 SP6，简体中文）上证明 `CreateReferenceFromName` + 正确类型码可正常创建固定（`0`）、相合（`2`）、偏移（`1`）、角度（`6`），原 MCP 写法在同一台机器上同样 `E_FAIL`。
- **v2.0 → v2.1 修复**：修复 `Measurable.Area` 返回 **m²** 而 `GetCOG` 返回 **mm** 导致的面分类失败；同时增加运行前未保存文档保护（`list_docs()` 与拒绝退出码 4）。
- **v2.1（实体几何）**：`VERDICT: BREP_MATES_WORK`。销从故意偏置位姿经「固定 + 同轴（`code 2` + `Axis:()`）+ 面接触（`code 20`）」求解后精确回到 `(0, 0, 20)`、轴线朝 `+Z`，三个约束 `Status = 0`。

## 后续（CA-02 / v3 探针放置位置）

按实施方案任务 **CA-02**，请在 R2020 B30 实机上复测 v1 与 v2.1，并在此目录新增 v3 探针脚本（如 `mechdog_asm_probe_v3.py`）补测：平行/垂直/相切类型码、`Orientation` 写入与对齐语义、偏移/角度正负号、子装配多层实例路径，以及保存重载后约束状态保持。

## 许可证与来源（Clean-Room）

本目录所有文件均以 **MIT** 许可证发布，由机械狗社区贡献者独立编写（详见仓根 [`NOTICE.md`](../../../NOTICE.md)）。**不包含**任何 `MCP_Solidworks_Mechdog`（AGPL-3.0）源码、注释或报错文本。
