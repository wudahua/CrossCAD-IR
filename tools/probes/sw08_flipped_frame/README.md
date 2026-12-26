# SW-08 翻转帧实机验证与 SW-03 回归指南（`tools/probes/sw08_flipped_frame/`）

> **目的**：实机验证「Creo 导出的翻转帧 IR（`extrude_direction_basis: "sketch_frame"`）发给 SolidWorks 执行时，会不会出现拉伸方向静默拉反」，并在完成 **SW-03** 修复后复用同一批夹具做实机回归。
> **夹具位置**：仓内 [`conformance/valid/frame/`](../../../conformance/valid/frame/) 下的 6 个 `.ir.json` 文件（F1~F6）。
> **历史实测结果**：首批双端（SW 2026 `v0.26.13` vs Creo 10 `v0.120.0`）基线证据已归档于 [`evidence/`](../../../evidence/)。

---

## 一、6 个夹具测什么、怎么判对错

所有夹具都是极简长方体，只要看 **3 个数**就能一秒判定方向有没有拉反：**体积 `volume`、Z 向包围盒 `[z_min, z_max]`、质心 Z 坐标 `COG_z`**（单位均为米 `m`）。

| 夹具 | 场景 | `source_cad` / `basis` | 草图法向 `n_f` | `reversed` | 几何期望方向 | 期望 `COG_z` / `bbox_z`（m） | SW-08 修复前基线（SW `v0.26.13`） |
|---|---|---|---|---|---|---|---|
| **F1** | 零偏移 `front` 翻转帧 | `creo` / `sketch_frame` | `−Z` | `false` | **−Z** | `COG_z = −0.010`；`[−0.020, 0]` | **拉反（+Z）** |
| **F2** | 零偏移 `front` 翻转帧 | `creo` / `sketch_frame` | `−Z` | `true` | **+Z** | `COG_z = +0.010`；`[0, +0.020]` | **拉反（−Z）** |
| **F3** | 零偏移 `front` 翻转帧 | `solidworks` / `canonical_datum` | `−Z` | `false` | **+Z** | `COG_z = +0.010`；`[0, +0.020]` | +Z（一致） |
| **F4** | 零偏移 `front` 未翻转（对照组） | `creo` / `sketch_frame` | `+Z` | `false` | **+Z** | `COG_z = +0.010`；`[0, +0.020]` | +Z（一致） |
| **F5** | 已有实体背面（`offset=−0.01`）翻转帧 | `creo` / `sketch_frame` | `−Z`（外法向） | `false` | **−Z（外凸）** | `vol = 1.02e-4`；`z_min = −0.025` | 外凸（一致） |
| **F6** | 已有实体背面（`offset=−0.01`）翻转帧 | `solidworks` / `canonical_datum` | `−Z`（外法向） | `true` | 看实测口径 | 外凸 `1.02e-4` vs 内埋 `0.96e-4` | 内埋；SW 静默吞告警 |

> **如何判断「静默拉反」**：
> - 对 F1~F4：两端体积都是 `4.80e-5 m³`，只要 `COG_z` **一正一负**，就是实锤的「静默拉反」。
> - 对 F5~F6：外凸体积是 `1.02e-4 m³`（`z_min = −0.025`），内埋体积是 `0.96e-4 m³`（`z_min = −0.010`）。

---

## 二、准备夹具

在测试机上克隆本仓库：

```powershell
git clone https://github.com/wudahua/CrossCAD-IR.git
cd CrossCAD-IR
```

夹具目录为 `<仓库根目录>/conformance/valid/frame/`，临时输出目录建议设为 `<仓库根目录>/tools/probes/sw08_flipped_frame/out/`（已在 `.gitignore` 中忽略）。

---

## 三、粘贴给 SolidWorks 电脑上 AI 的指令（含 SW-03 回归）

> 先确认本机 SolidWorks 已打开且 `MCP_Solidworks_Mechdog` 服务正常连接。

---

请帮我执行 **SW-08 翻转帧实机验证 / SW-03 实机回归**。所有夹具都在本仓库的 `conformance/valid/frame/` 目录下，共 6 个 `.ir.json` 文件（F1~F6）。

### 安全规则
1. **不要修改任何仓库源码**，不要改任何 `.ir.json` 夹具文件。
2. 不要保存、修改或关闭我原本已打开的 SolidWorks 文档；每次测试都新建独立零件文档，测完后关闭该测试文档（不保存，或保存到临时目录 `tools/probes/sw08_flipped_frame/out/out_sw/`）。
3. 遇到报错或卡住超过 2 分钟就记录原文，不要自行改参数重试。

### 执行步骤
1. 调用 `server_info`，记录当前 `MCP_Solidworks_Mechdog` 版本号和 SolidWorks 版本号。
2. 按顺序遍历以下 6 个文件：
   - `F1_creo_sketchframe_flipped_revFalse.ir.json`
   - `F2_creo_sketchframe_flipped_revTrue.ir.json`
   - `F3_sw_canonical_flipped_revFalse.ir.json`
   - `F4_control_normal_revFalse.ir.json`
   - `F5_backface_creo_sketchframe_revFalse.ir.json`
   - `F6_backface_sw_canonical_revTrue.ir.json`
3. 对每个文件依次执行：
   - 调用 `submit_feature_graph(graph_file=<该文件绝对路径>, sketch_mode="frozen", discard_on_failure=True)`。
   - 如果构建成功，立刻调用：
     - `analyze_model(analysis_type="mass_properties")`（记录 `volume` 和质心 `cx, cy, cz`）；
     - `analyze_model(analysis_type="geometry")`（记录 `bbox_min`、`bbox_max`，特别是 `z_min`、`z_max`）。
   - 记录 `submit_feature_graph` 回执原文（特别是 `status`、`warnings=` 以及是否有 `sketch_normal_flipped` / `extrude_direction_compensated` 字段）。
   - 关闭当前测试新建的零件文档（`close_document`，不保存），再进入下一个夹具。
4. 全部 6 个跑完后，把原始结果写到 `tools/probes/sw08_flipped_frame/out/sw08_sw_results.json`，并在 `tools/probes/sw08_flipped_frame/out/SW08_SW实机摘要.md` 输出汇总表，包含列：
   `夹具 | status | volume (m³) | z_min (m) | z_max (m) | COG_z (m) | 实际拉伸方向(+Z/-Z/内埋) | warnings原文`
5. 只写实测数据，**不要自己推测修复方案**。

---

## 四、粘贴给 Creo 电脑上 AI 的指令

> 先确认本机 Creo 已打开且 `MCP_CREO_MechDog` 服务正常连接（Creo 单通道严禁并行调用工具）。

---

请帮我执行 **SW-08 翻转帧实机验证（Creo 对照侧）**。所有夹具都在本仓库的 `conformance/valid/frame/` 目录下，共 6 个 `.ir.json` 文件（F1~F6）。

### 安全规则
1. **严格串行调用工具**，同一回合绝不并行发多个 MCP 请求。
2. **不要修改任何仓库源码**，不要修改任何 `.ir.json` 夹具文件；不要动我原本已打开的 Creo 模型。
3. 遇到 GAP、错误或 `zero_material_delta` 直接原文记录，**不要修改 IR 参数重试**。

### 执行步骤
1. 调用 `creo_server_info`，记录当前 `MCP_CREO_MechDog` 版本号和 Creo 版本号。
2. 按顺序逐个处理 F1~F6（每个用不同的 `model_name`，如 `SW08_F1` ~ `SW08_F6`）。
3. 对每个文件：
   - 调用 `creo_execute_ir(ir_file=<该文件绝对路径>, model_name="SW08_F<k>", verify_mode="final_reload")`；如返回排队回执，用 `creo_get_job` 轮询至结束。
   - 从回执或测量工具读取：最终 `status`、`saved_file_reloaded_and_verified`、`volume`（m³）、`bbox` 的 `z_min` / `z_max`（m）、质心 `COG_z`（m），以及顶层 `warnings` 与报错原文。
4. 全部 6 个跑完后，把原始结果写到 `tools/probes/sw08_flipped_frame/out/sw08_creo_results.json`，并在 `tools/probes/sw08_flipped_frame/out/SW08_Creo实机摘要.md` 输出汇总表，包含列：
   `夹具 | status | volume (m³) | z_min (m) | z_max (m) | COG_z (m) | 实际拉伸方向(+Z/-Z/内埋) | warnings或报错原文`
5. 只写实测数据，不要自行修补夹具重试。

---

## 五、SW-03 修复后的回归验收标准

详见 [`docs/tasks/任务卡_SW-03_拉伸方向基准与回执告警.md`](../../../docs/tasks/任务卡_SW-03_拉伸方向基准与回执告警.md)：
- **F1**：`volume = 4.80e-5 m³`，`bbox_z = [−0.020, 0]`，`COG_z = −0.010 m`
- **F2**：`volume = 4.80e-5 m³`，`bbox_z = [0, +0.020]`，`COG_z = +0.010 m`
- **F3 / F4**：`COG_z = +0.010 m`
- **F5**：`volume = 1.02e-4 m³`，`z_min = −0.025 m`
- **F6**：`submit_feature_graph` 回执文本**必须包含 `warnings=`**（不再静默吞掉 `sketch_normal_flipped` 告警）
