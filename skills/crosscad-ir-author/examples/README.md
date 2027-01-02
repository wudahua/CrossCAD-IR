# `CrossCAD-IR 1.4` 黄金 Few-Shot 示例集

全部 6 套示例均采用 `"schema_version": "crosscad-ir/1.4"`、`"profile_version": "1.4.0"`、`"units": "meters"`、`"extrude_direction_basis": "sketch_frame"`，并在可控几何草图上示范 **2.0 双轨设计意图层**（`"sketch_mode": "hybrid"` + `eid` + `constraints[]` + `dimensions[]` + `intent_summary`），由仓库单测 [`tests/test_author_skill.py`](../../../tests/test_author_skill.py) 强制校验零错误、零 GAP、零警告且通过 `verify_export(..., strict_intent=True, strict_fields=True)`。

| 编号 | 文件 / 目录 | 对应自然语言需求 | 核心 `Profile 1.4.0` 与 2.0 意图特性 | 物理自检与跨端兼容性 |
| --- | --- | --- | --- | --- |
| **01** | [`01_mounting_plate_multipoint_holes.ir.json`](01_mounting_plate_multipoint_holes.ir.json) | 80×50×12 mm 安装底板，四角打 Ø6 mm 通孔，四角竖边倒 R4 圆角 | `hole.points[]`、`fillet` 几何边锚点、居中 4 线草图（`8c/4d` 全约束 `source_is_fully_defined: true`） | 约 `4.648e-5 m³`，XY 对称 `COG_x = COG_y = 0`；四端全通 |
| **02** | [`02_threaded_flanged_shaft.ir.json`](02_threaded_flanged_shaft.ir.json) | Ø40×8 mm 法兰接 Ø12×24 mm 轴；法兰圆周 4×M5×0.8 盲螺纹孔，轴顶 M12×1.75 外螺纹与 1 mm 倒角 | `hole.thread` + `hole.points[]`、`cosmetic_thread`（盲端 `start_face`）、`chamfer` 圆边锚点、双同心圆驱动直径（各 `1c/1d`） | 螺纹体积中性（`ΔV=0`）；底孔 `4.2 < 5.0`；四端全通 |
| **03** | [`03_drafted_rib_housing.ir.json`](03_drafted_rib_housing.ir.json) | 60×40×25 mm 外壳，四外壁 5° 拔模，顶挖 48×28×18 mm 腔，中间加 4 mm 单侧竖筋，侧面耳座布尔合并 | `box` 显式 `ref`、`draft`、`rib`（`normal_to_sketch` + 单位向量）、`extrude(merge_result: false)` + `combine`、竖筋中点与长度意图（`2c/1d`） | `pull_direction=[0,0,1]` 向上收窄；工具体独立防吞并；四端全通 |
| **04** | [`04_sheet_metal_bracket.ir.json`](04_sheet_metal_bracket.ir.json) | 80×50×2 mm 钣金基板，+X 边折 90° 长 25 mm 翻边（R2，`material_outside`），板心 Ø6 mm 安装孔 | `sheet_metal`、`edge_flange`（`bend_position` / `length_type`）、`hole` | SW/Creo 互通；**CATIA / FreeCAD 显式报 `GAP_NO_SHEET_METAL_GEOMETRY`** |
| **05** | [`05_associative_curved_arm_v14.ir.json`](05_associative_curved_arm_v14.ir.json) | 半径 60 mm 四分之一圆弧路径扫掠弧形截面并加厚 4 mm，端头沿路径挂靠闭合样条凸台 | `driving_radius: true`、`sketch.ref.attach`（`curve_normal` / `point_on_curve`）、`surface_sweep`、`thicken(both)`、`spline(closed: true)`、双圆弧驱动半径意图（各 `1c/1d`） | 支持无状态 L4 改半径随动；闭合样条按 `approximated` 档对拍 |
| **06** | [`06_slider_assembly_v14/`](06_slider_assembly_v14/) | 80×50×20 mm 带 Ø12 中心通孔底座 + Ø12×40 mm 顶部 M12 外螺纹导柱，同轴并沿 Z 偏置 5 mm | `crosscad-package/1`、`document_type: "assembly"`、`lock` + `concentric`（省 `alignment`）+ `distance(value)`、导柱同心圆驱动直径（`1c/1d`） | `det(R)=+1`、`scale=1.0`；基准面含 `origin_anchor_verified: true`；四端全通 |

## 批量自检与整包体检命令

```bash
python skills/crosscad-ir-author/scripts/self_heal_check.py skills/crosscad-ir-author/examples --batch --json
crosscad-ir package verify skills/crosscad-ir-author/examples/06_slider_assembly_v14 --strict-export --strict-intent --strict-fields
```
