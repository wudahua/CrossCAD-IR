# FreeCAD / OpenCASCADE (OCCT) 开源第 4 星角参考适配器

基于 **MIT Clean-Room** 协议在本仓内建的开源第 4 端参考实现，让外部开发者无需任何商业 CAD 许可证（SolidWorks / Creo / CATIA），即可在本地或 GitHub Actions `ubuntu-latest` 上一键复现 **L1 / L2 离线合规校验** 与 **真实三维 B-Rep 编译 + `.brep` 保存重载（`final_reload`）+ 6 项 SI 几何指标对拍**。

> [!NOTE]
> 核心包 `crosscad_ir/` 保持 **零外部 CAD 依赖**；`FreeCAD` / `Part`（OpenCASCADE 内核）仅在 `--mode execute` / `--mode verify-suite` 时按需动态导入。

## 1. 支持范围（`0.1.0`）

- **零件节点（18 种）**：`box`、`sketch`（`rectangle`/`circle`/`line`/`arc`/`arc_3point`/`ellipse`/`slot`/`spline`/`point`）、`extrude`（含 `BR-03` 翻转帧与 `sketch_frame`/`canonical_datum` 双基准、`merge_result: false` 多体保留）、`revolve`、`sweep`、`hole`（单点/多点 `points[]`、`on`+`center`、`through`/`depth`、沉孔/埋头孔、`thread` 元数据）、`cosmetic_thread`（锚点核验，`ΔV=0`）、`fillet`、`chamfer`、`circular_pattern`、`surface_planar`、`surface_extrude`、`surface_revolve`（须显式 `axis`）、`surface_sweep`、`surface_offset`、`surface_cut`、`thicken`（`D6` `side="both"` 双侧各 `T`）、`combine`。
- **装配节点（2 种）**：`component`（13 元刚体矩阵 `row_major` / `column_major`，支持嵌套子装配递归加载）、`mate`（元数据审计）。
- **显式失败关闭（Fail-Closed）**：钣金节点（`sheet_metal`/`edge_flange`/`sketched_bend`/`hem`）报 `GAP_NO_SHEET_METAL_GEOMETRY`；省略 `axis` 的 `surface_revolve` 报 `GAP_EXT_PRECONDITION_FAILED`；其余未实现节点（`draft`/`rib`/`var_fillet`/`shell`/`loft` 等）统一报 `GAP_UNSUPPORTED_NODE_V1`，零部分建模。

## 2. 覆盖回归套件（[`suite_manifest.json`](suite_manifest.json)）

- **19 套三端商业 `handoff/` 交接包**（`13` 套零件 + 全部 **`6/6` 套纯 Layer 1 装配包**，覆盖 `1.1` / `1.2` / `1.4`）：`CATIA 7` 套、`SolidWorks 7` 套、`Creo 5` 套，全部要求 **`PASS_CORE_STRICT`**。
- **18 个冻结标准测试样件（`fixture`）**：涵盖 `dual_verified_plate`、`Profile 1.4` 核心正例（`associative_arc_sweep_v14`、`closed_spline_boss_v14`、`cosmetic_thread_external_v14`、`hole_multipoint_plate_v14`、`hole_threaded_blind_v14`）、`surface_offset_open_v13`、`sweep_non_adjacent_sketch` 以及全部 **10 件 `BR-03` 翻转帧样件（`F1–F6`、`N1–N4`）**，核验解析体积、包围盒与质心符号。

## 3. 快速上手

### 3.1 零依赖离线 L1 / L2（任意 Python 3.10+）

```bash
python examples/freecad_adapter/freecad_adapter.py \
  --level L1 \
  --in conformance/valid/core/dual_verified_plate.json \
  --out build/freecad_l1.json

python examples/freecad_adapter/freecad_adapter.py \
  --level L2 \
  --in conformance/valid/core/dual_verified_plate.json \
  --out build/freecad_l2.json
```

### 3.2 本地 / 云端无头三维 B-Rep 回归（`conda-forge::freecad`）

```bash
micromamba create -n freecad-env python=3.11 freecad pytest jsonschema -c conda-forge
micromamba run -n freecad-env python -m pip install --no-deps -e .
micromamba run -n freecad-env python examples/freecad_adapter/freecad_adapter.py \
  --mode verify-suite \
  --report build/freecad_l3_report.json
```

GitHub Actions 对应工作流见 [`.github/workflows/freecad-kernel-gate.yml`](../../.github/workflows/freecad-kernel-gate.yml)。
