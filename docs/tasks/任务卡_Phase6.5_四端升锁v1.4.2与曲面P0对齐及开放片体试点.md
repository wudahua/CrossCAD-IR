# 任务卡 Phase 6.5：四端升锁 `@v1.4.2`、曲面 P0 安全补丁对齐与开放片体最小试点

- **发布基线**：[`CrossCAD-IR v1.4.2`](https://github.com/wudahua/CrossCAD-IR/releases/tag/v1.4.2)（`main @ 9d41e06`，四核 $K_4$ 15 条有向链已全连通）
- **面向对象**：`MCP_Solidworks_Mechdog`、`MCP_CREO_MechDog`、`MCP_CATIA_MechDog`、`MCP_FreeCAD_MechDog`
- **关联样件**：[`trials/surface_open_sheet_pilot/`](../../trials/surface_open_sheet_pilot/README.md)（`S01`、`S02a`、`S02b`、`S03`、`S06a`、`S06b` + `S12` 面罩 4 站归因）
- **回交原则**：各端自管仓库完成端内补丁；涉及本仓的 L3 证据（`evidence/<cad>/`）与 L4 回执（`trials/surface_open_sheet_pilot/receipts/<cad>/`）按 PR 提交并挂载 `Refs #<看板号>`。

---

## 1. 四端共同基线动作（P0 必做）

1. **升锁依赖至 `@v1.4.2`**（零破坏，向后兼容 `@v1.4.0` / `@v1.4.1`）：
   ```bash
   pip install "crosscad-ir @ git+https://github.com/wudahua/CrossCAD-IR@v1.4.2"
   ```
2. **遵守 5 条曲面交换铁律**：
   - 显式导出 `thicken.side ∈ {"side1", "side2", "both"}`、`surface_offset.reversed`（布尔，禁用 `reverse`）、`surface_cut.side ∈ {"positive", "negative"}`；
   - 未标定 G1/G2 连续性、支撑面不接触、选点等距多解、缝合超容差一律 **Fail-Closed**（报 `GAP_EXT_PRECONDITION_FAILED` 或拒绝写入），严禁静默降级或放大容差；
   - 新提交的纯片体 L3 证据显式携带 `"output_kind": "open_sheet"` 与 `open_sheet_metrics`（缺测必须报 `UNKNOWN`，不得用 `null` 凑严格通过）；
   - L2 计划与 L3 执行共享单一能力表；
   - 替代操作、关系联动与只读 `brep/Result` 必须在 `feature_substitutions[]` / `notes` 中透明披露。

---

## 2. 各端 P0 必改补丁与 P1 试点清单

### 2.1 SolidWorks（`MCP_Solidworks_Mechdog`）
- **P0**：`SolidWorksService.Surface.cs` 拆开 `g1`/`tangent` 与 `g2`/`curvature`（禁用 `swTangencyAllFaces` 合流）；边界曲面连续性设置异常立即 Fail-Closed，禁止静默回退放样；导出 `thicken` 显式写 `side`、`surface_offset` 写 `reversed`。
- **P1**：开放片体测量补齐 `area_centroid_m`（修复历史 `v13_surface_offset_open` 缺 `cg_dist_m`）、`solid_count=0`、`boundary_loops` 与关键站 `normal_dir`；跑通 `S01 / S02a / S02b / S03 / S06a / S06b`；提供 `S12` 四站快照。
- **红线**：禁把原生从边直纹面伪装成双截面线性放样。

### 2.2 Creo（`MCP_CREO_MechDog`）
- **P0**：`crosscad/compiler.py` 取消 `thicken` 省略 `side` 时静默默取 `both`（总厚 `2T`），改为告警或拒猜；未标定连续性在 L2 显式报 `GAP_EXT_PRECONDITION_FAILED`；导出 `thicken` 显式写 `side`。
- **P1**：开放片体输出真实计算的 `area_centroid_m`（禁对称性推算）与 `open_sheet_metrics`；跑通 `S01 / S02a / S02b / S03 / S06a / S06b`（重点验证 `knit_tolerance=1e-5 m` 真实传入 `quilt_merge`，`S06b` `0.02 mm` 间隙不被偷合）；补充 `S02` 正负双步改参（`5→12 mm`、源宽 `40→60 mm`）。
- **红线**：禁用实体壁 `PRO_THIN` 冒充开放片体 `surface_offset`。

### 2.3 CATIA（`MCP_CATIA_MechDog`）
- **P0**：`exporter.py` 与 `lowering/surface.py` 将 `surface_offset.reverse` 迁移为规范布尔键 `reversed`（内部法向补偿只做一次，用 `S02a` `+5` vs `S02b` `-5 mm` 质心双测确认零反转）；导出 `thicken` 显式写 `side`；无真实接触支撑面时禁传 `tangent`。
- **P1**：在 `lowering/surface.py` 实现并实测 **`surface_extrude`** 与 **`knit_surface`**（两大 Core 缺口），通过重载验收后再加入 `profile_gate.py`；补齐开放片体 `tight_bbox_m`（修复历史 `surface_offset_open_v13` 缺 `bbox_abs_m`）；导出 `S12` 无窗 / 圆窗 / 样条窗 3 变体对照基线。
- **红线**：禁把 `Heal` 消除开边等价为 G1/G2；填充先做闭合检查防退化面。

### 2.4 FreeCAD（`MCP_FreeCAD_MechDog`）
- **P0**：抽出单一能力表供 `adapter.py`（L2）与 `_freecad_worker.py`（L3）共用，对 L3 暂无处理器的节点诚实标注执行限制/GAP；导出 `thicken` 显式写 `side` 并补负法向偏移（`normal_offset < 0`）往返测试；回执明确披露 `parametric_mode`（`partdesign` / `assoc_sweep` / `brep_result`）。
- **P1**：解除通用分支无实体即抛错限制，支持终态纯片体 `Face/Shell` `.FCStd` 落盘重载并输出 `open_sheet_metrics`；按 `S01 → S03 → S02a/S02b → S06a/S06b` 顺序补齐最小处理器；原型化无头 **OCCT 中立几何裁判脚本**（服务 `S12` 与 Phase 7 大批量开源模型压测）。
- **红线**：严格可编辑任务不得无提示退回单 `Part::Feature` Result；关联扫掠须校验真实引用而非固定节点下标。

---

## 3. 提交前自检命令

```bash
python -m unittest discover -s tests -q
crosscad-ir evidence verify evidence/<cad>/ --strict-completeness
crosscad-ir edit-trial verify trials/
crosscad-ir matrix build --evidence evidence/ --out matrix/ --update-readme README.md
crosscad-ir edit-trial summary trials/ --out-md trials/SUMMARY.md
```
