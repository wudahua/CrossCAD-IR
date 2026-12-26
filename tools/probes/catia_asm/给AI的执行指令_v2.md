# 给 Antigravity 的执行指令（第二版）：CATIA 真实几何装配约束测试

> **怎么用**：在那台电脑上拉取 `https://github.com/wudahua/CrossCAD-IR.git` 并切换到 `tools/probes/catia_asm/` 目录（上次建的 `.venv` 可以直接用）。**先手动打开 CATIA V5，并关掉所有未保存的文档**，再把下面分隔线以下的全部内容粘贴给 Antigravity。

---

你是这台电脑上的执行助手。上一轮你已经运行过 `mechdog_asm_probe.py`，证明用 `CreateReferenceFromName` 在**基准平面**之间建装配约束是可行的。这一轮要测**实体上的面和轴**：脚本会自动建一个带 Ø10 通孔的方块和一根 Ø10 的销，先试几种「同轴」和「面接触」约束的写法，再把故意放歪的销约束回孔上，检查 CATIA 求解后的位置对不对。

## 安全规则（和上一轮一样，必须遵守）

1. 只允许脚本**新建**文档；**不得保存、修改或关闭**用户已打开的任何文档。如果有未保存的文档，脚本会拒绝运行，这时请用户自己保存或关闭，**不要替用户处理**。
2. **不得修改**许可证、CATIA 设置、注册表或系统配置，也不得尝试任何绕过手段。
3. 除了已经装好的 `pywin32`，不要安装其他东西。
4. 不要自己启动或关闭 CATIA。
5. 任何一步卡住超过 3 分钟（很可能弹出了对话框），就停下来，请用户看一眼 CATIA 窗口并截图，**不要盲目重试**。

## 执行步骤

### 第 1 步：确认环境

```powershell
Get-Process CNEXT -ErrorAction SilentlyContinue | Select-Object Id, Path
Test-Path .\.venv\Scripts\python.exe
.\.venv\Scripts\python -m py_compile mechdog_asm_probe_v2.py
```

- `.venv` 不存在：按上一轮的方法重建（`python -m venv .venv`，然后 `.\.venv\Scripts\python -m pip install pywin32`）。

### 第 2 步：运行测试

```powershell
.\.venv\Scripts\python mechdog_asm_probe_v2.py --out .\mechdog_asm_probe_v2_result.json
```

- 正常情况下 1~2 分钟内结束，最后会打印 `VERDICT: ...`。
- 返回码 4，表示有未保存的文档：请用户处理后再运行。
- 卡住：按安全规则第 5 条处理。

### 第 3 步：写结果摘要

读取 `mechdog_asm_probe_v2_result.json`，在同一文件夹里写 `结果摘要_v2.md`，内容包括：

1. **环境**：CATIA 版本（`sys_Version` / `sys_Release` / `sys_ServicePack`）。
2. **面识别**：`stage=TRIAL` 中 `faces of BLOCK` 和 `faces of PIN` 两步的面数（`raw_count`、`solid_faces`）；`classify faces` 这一步是否 PASS，以及 `picked` 里每个面的 NLS 名称（**原文完整照抄**）。
3. **写法试验表**：`trials` 里 `coaxial_A~D`、`contact_A~C` 每种写法是否成功，以及对应 TRIAL 步骤的 HRESULT 和约束 Type。
4. **求解结果**：`solve` 里的 `pin_pose`、`pin_z_axis`、`pin_origin_mm`、`moved_from_initial`、`coaxial_solved`、`contact_solved`；以及 `constraint status after Update` 里每个约束的 Status。
5. **DIAG**：`product-context face search on PIN` 的 `raw_count` 和 `first_items`，**原文照抄**。
6. **VERDICT 原文**。
7. **文档检查**：`preexisting_documents_missing_after` 和 `created_documents_still_open`（理想情况下两个都是空列表）。
8. **异常**：弹窗、卡住、报错等。

只写数据和观察到的现象，**不要推测原因**。

### 第 4 步：告诉用户要发回哪些文件

- `mechdog_asm_probe_v2_result.json`
- `结果摘要_v2.md`
- 如果有弹窗或报错，附上截图
