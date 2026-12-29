# Phase 3 10 项真实改型任务 MVP 登记表（`trials/mvp_10_tasks/`）

本目录按 `P3-D` 原则**先冻结任务分母与独立预期、后执行实测**：

- **冻结规模**：`10` 项独立机械改型任务 / `25` 个「任务 × 目标端」适用对（**`catia=8`、`creo=8`、`solidworks=9`**，零自环、与 Pilot #0–#3 零重叠）。
- **真跨端比例**：含 **5 项原生跨 CAD 交接包**（`creo -> catia/sw` 2 项、`catia -> creo/sw` 2 项、`sw -> catia/creo` 1 项）+ **5 项 `crosscad-ir/1.3` 典型零件任务**（斜筋、拔模壳体、槽口座、钣金折边 GAP 对照、开放曲面偏置关联）。
- **记分纪律**：未测任务与显式 `GAP` 任务一律保留在适用分母内；`trials/SUMMARY.md` 并列报告「端到端比例」与「已测子集比例」。
- **回执落点**：`trials/mvp_10_tasks/receipts/<cad>/*.trial.json`，`case_id` 统一填写 `"mvp_10_tasks:<task_id>"`（如 `"mvp_10_tasks:mvp_01_flanged_shaft"`）。

| 编号 | 源端 | 适用目标端 | 任务摘要 |
| --- | --- | --- | --- |
| `mvp_01_flanged_shaft` | `creo` | `catia`, `solidworks` | 回转台阶法兰轴：倒角 `2→3 mm`、内圆角 `2→3 mm` |
| `mvp_02_bolt_circle_flange` | `catia` | `creo`, `solidworks` | 螺栓圆周法兰：厚 `10→16 mm`、阵列 `4→6` 孔 |
| `mvp_03_creo_hole_plate` | `creo` | `catia`, `solidworks` | 孔板圆角：厚 `20→30 mm` 保贯穿、圆角 `3→6 mm` |
| `mvp_04_shelled_rib_bracket` | `catia` | `creo`, `solidworks` | 抽壳加强筋支架：壳厚 `3→4 mm`、筋厚 `3→5 mm` |
| `mvp_05_diag_rib_bracket` | `hand_authored` | `catia`, `creo`, `solidworks` | 1.3 斜加强筋支架：筋厚 `4→8 mm`、宽 `30→40 mm` |
| `mvp_06_drafted_housing` | `hand_authored` | `catia`, `creo`, `solidworks` | 1.3 拔模薄壁壳体：拔模 `5°→8°`、壳厚 `3→4 mm` |
| `mvp_07_slotted_mount` | `hand_authored` | `catia`, `creo`, `solidworks` | 槽口安装座：厚 `12→20 mm` 保贯穿、槽宽 `12→16 mm` |
| `mvp_08_sheet_metal_flange` | `hand_authored` | `catia` (预期 GAP), `creo`, `solidworks` | 1.3 钣金折边件：折边 `25→35 mm`、板厚 `2→3 mm` |
| `mvp_09_surface_offset_assoc` | `hand_authored` | `catia`, `creo`, `solidworks` | 1.3 开放曲面偏置：偏置距 `5→12 mm`、源面宽 `40→60 mm` |
| `mvp_10_sw_multi_mate_asm` | `solidworks` | `catia`, `creo` | 多配合装配体：`mate_distance_3` `10→20→5 mm`（7/7 约束求解） |

完整机器可读分母、LF SHA-256 与解析预期见 [`registry.json`](registry.json)。
