# 给 Antigravity 的执行指令：CATIA V5 装配约束能力测试

> **怎么用**：在那台电脑上执行 `git clone https://github.com/wudahua/CrossCAD-IR.git` 并切换到 `tools/probes/catia_asm/` 目录，**先手动打开 CATIA V5**，再把下面分隔线以下的全部内容粘贴给那台电脑上的 Antigravity。

---

你是这台电脑上的执行助手。请严格按下面的步骤，测试本机 CATIA V5 能不能**通过 COM Automation 建装配约束**，然后输出结果文件。

## 背景（只读，不需要你验证）

开源项目 MCP_CATIA_MechDog 在另一台电脑（CATIA V5-6R2020 B30）上调用装配约束接口 `AddMonoEltCst` / `AddBiEltCst`，一直返回 `E_FAIL`。我们要搞清楚是**许可证或环境**的问题，还是**调用方式**的问题。测试脚本 `mechdog_asm_probe.py` 会用两种方式测：
- **R1**：完全照搬 MCP 现在的写法（直接把零件实例对象当约束元素，类型码 0 和 2）。
- **R2**：宏录制器的标准写法（用 `CreateReferenceFromName("Product1/Part1.1/!xy 平面")` 建几何引用，类型码 固定=0、距离=1、相合=2、角度=6）。

## 安全规则（必须遵守）

1. 只允许测试脚本**新建**装配文档。**不得保存、修改或关闭**用户已经打开的任何 CATIA 文档。
2. **不得修改**许可证、CATIA 设置、注册表、环境变量或系统配置，也不得尝试任何绕过许可证的手段。许可证相关只能做**只读**查看。
3. 除了 Python 包 `pywin32`（装在本文件夹的虚拟环境里），不要安装其他东西。如果本机没有 Python，**先问用户**，得到同意后才能安装。
4. 不要自己启动或关闭 CATIA。CATIA 没开就停下来，请用户手动打开。
5. 任何一步卡住超过 3 分钟（CATIA 很可能弹出了对话框），就停下来，请用户看一眼 CATIA 窗口并截图，**不要盲目重试**。

## 执行步骤

### 第 1 步：确认环境

在 `catia_asm_probe` 文件夹里运行（PowerShell）：

```powershell
python --version
Get-Process CNEXT -ErrorAction SilentlyContinue | Select-Object Id, Path, StartTime
```

- 没有 `CNEXT` 进程：说明 CATIA 没在运行，请用户打开 CATIA V5 后再继续。
- 没有 Python：按安全规则第 3 条处理。

### 第 2 步：只读收集许可证线索

```powershell
Test-Path "C:\ProgramData\DassaultSystemes\Licenses"
Get-ChildItem "C:\ProgramData\DassaultSystemes\Licenses" -ErrorAction SilentlyContinue | Select-Object Name, Length, LastWriteTime
Get-Process | Where-Object { $_.Name -match 'DSLicSrv|i4lmd|i4lbd|lum' } | Select-Object Name, Id
(Get-Process CNEXT -ErrorAction SilentlyContinue).Path
```

只记录结果，不做任何修改。

### 第 3 步：准备 Python 环境

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install pywin32
.\.venv\Scripts\python -m py_compile mechdog_asm_probe.py
```

### 第 4 步：运行测试

```powershell
.\.venv\Scripts\python mechdog_asm_probe.py --out .\mechdog_asm_probe_result.json
```

- 正常情况下 1 分钟内结束，最后会打印 `VERDICT: ...` 和结果文件路径。
- 脚本会新建 2 个装配文档，结束时**自动关闭它们，不保存**。
- 报 `CATIA V5 is not running`，或 HRESULT 是 `0x800401E3` / `0x800401F3`：可能是 CATIA 和终端的权限级别不一致（一个是管理员、一个不是）。请告诉用户，让用户用相同的权限重新打开 CATIA 或终端，**不要自己去改权限**。
- 卡住超过 3 分钟：按安全规则第 5 条处理。

### 第 5 步：写结果摘要

读取 `mechdog_asm_probe_result.json`，在同一文件夹里写一份 `结果摘要.md`，内容包括：

1. **环境**：CATIA 版本（`sys_Version` / `sys_Release` / `sys_ServicePack`）、界面语言（可以从 `names` 里的平面名判断，比如「xy 平面」或「xy plane」）、`is_product_authorized` 里每个代码的结果、`product_names`、第 2 步查到的许可证线索。
2. **R1 结果表**：每一步的 PASS/FAIL 和 HRESULT。
3. **R2 结果表**：每一步的 PASS/FAIL、HRESULT、生效的引用路径，以及约束的 Type、Status。
4. **求解结果**：`r2_summary` 里的 `offset_solved`、`angle_solved`、`p2_origin_mm`、`p3_rotation_about_z_deg`。
5. **VERDICT 原文**。
6. **异常情况**：弹窗、卡住、文档数前后不一致（`documents_open_before` 和 `documents_open_after`）等。

只写数据和观察到的现象，**不要推测原因**。

### 第 6 步（可选，需要用户配合）：录一段宏作为对照

如果用户愿意花 5 分钟，请引导用户在 CATIA 里操作：
1. **工具 → 宏 → 开始录制**，语言选 **MS VBScript**，文件名 `mechdog_record`，保存到本文件夹。
2. **开始 → 机械设计 → 装配设计**，然后 **插入 → 新建零件** 两次，再依次建：固定 Part1；Part1 的 xy 平面与 Part2 的 xy 平面相合；Part1 的 yz 平面与 Part2 的 yz 平面偏移 20 mm；最后更新。
3. **工具 → 宏 → 停止录制**，关掉这个文档，选**不保存**。

录完后读取 `mechdog_record.catvbs`，把全文附在 `结果摘要.md` 末尾。另外请记录**界面里手工建约束是否成功**。

### 第 7 步：告诉用户要发回哪些文件

- `mechdog_asm_probe_result.json`
- `结果摘要.md`
- `mechdog_record.catvbs`（如果做了第 6 步）
- 如果有弹窗或报错，附上截图
