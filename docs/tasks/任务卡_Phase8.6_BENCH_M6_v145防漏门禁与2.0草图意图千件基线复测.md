# 任务卡：Phase 8.6 — `BENCH-M6`（升锁 `@v1.4.5` + `FreeCAD v0.6.3` 防漏门禁与 2.0 草图意图千件基线复测）

| 项目 | 内容 |
| --- | --- |
| **任务编号** | `BENCH-M6`（Phase 8.6 云端无头压测） |
| **责任仓库** | [`wudahua/CrossCAD-IR-Bench`](https://github.com/wudahua/CrossCAD-IR-Bench)（MIT） |
| **协作看板** | [`wudahua/CrossCAD-IR` Issue #124](https://github.com/wudahua/CrossCAD-IR/issues/124)（统一星形单总线回帖，不建 `Bench ↔ 商用端` 直连） |
| **前置基线** | `CrossCAD-IR-Bench @ 66fb52a6`（`M5`：`931/962 = 96.78%`、`FreeCAD-library 238/267 = 89.14%`、`A_protocol_semantic = 0`） |
| **升级目标锁** | `crosscad-ir @ v1.4.5`（`5aa2cf794f90394cad986c5ed7f8f89a6630a21c`） + `freecad-mcp @ v0.6.3`（`a231f1aae030cee4bc0475c99d0b078a986d4583`） |
| **派发日期** | 2027-01-02 |

---

## 一、任务背景与双重目标

在 `BENCH-M5`（`@v1.4.2` + `FreeCAD v0.5.1`）取得千件有效通过率 **`96.78%`** 后，主仓与 `FreeCAD` 侧已先后完成：
- `CrossCAD-IR v1.4.3 / v1.4.4 / v1.4.5`（2.0 草图设计意图层、`verify_export(..., strict_intent=True, strict_fields=True)`、未声明私有字段阻断、扭转扫掠与曲线阵列 Fail-Closed、零原点配合锚点告警）；
- `MCP_FreeCAD_MechDog v0.6.3`（升锁 `@v1.4.5`、三条 Fail-Closed 铁律、`FC-1..9`、`180°` G1 光滑缝预筛与规范草图驱动 `helix`）。

**`BENCH-M6` 要一次性回答两个核心问题**：
1. **防漏门禁零误伤验证**：在开启最严 `strict_intent=True, strict_fields=True` 门禁后，千件开源压测通过率是否保持 **零回归**（`≥ 96.78%`）？
2. **2.0 草图设计意图真实覆盖基线**：在 `FreeCAD-library` 267 件野生真实 `.FCStd` 模型上，约束与驱动尺寸的导出率、回滚率与 `SKETCH_INTENT_UNEXPORTED` 静默丢弃计数分别是多少？为 [`RFC-004`](../../spec/rfc/RFC-004-profile-1.5.md) Stage 1 提供实证数据。

---

## 二、四项必做任务

1. **升级依赖锁与 CI 配置**
   - 在 `pyproject.toml`（含 `[tool.uv] override-dependencies`）中将 `crosscad-ir` 升至 **`v1.4.5`**（Release wheel 或 tag `5aa2cf794f90394cad986c5ed7f8f89a6630a21c`）；
   - 将可选依赖 `freecad-mcp` 升至 **`v0.6.3`**（`a231f1aae030cee4bc0475c99d0b078a986d4583`）；
   - 刷新 `uv.lock`，确保 `ci-smoke` 与 `pytest` 全绿。

2. **全量接入最严出厂门禁（`strict_intent=True, strict_fields=True`）**
   - 在 `src/crosscad_bench/runners/l0_l2_gate.py` 与各转译器自检路径中显式启用 `verify_export(..., strict_intent=True, strict_fields=True)`；
   - 重点排查 `deepcad_to_ir14.py`、`fusion_to_ir14.py` 与 `fcstd_roundtrip.py` 是否存在任何 `UNDECLARED_VENDOR_FIELD` 或 `SKETCH_INTENT_UNEXPORTED`；若有则如实分类修复或记录归因。

3. **新增 `sketch_intent_coverage` 统计口径**
   - 在 `src/crosscad_bench/triage/report_builder.py` 与 `summary.json` 中新增可选聚合字段 `sketch_intent_coverage`：
     - `models_with_sketch_intent`（含 `constraints[]` 或 `dimensions[]` 的模型数）
     - `sketches_total`、`fully_defined_sketches`
     - `constraints_source` / `constraints_exported` / `constraints_retained` / `constraints_rolled_back`
     - `dimensions_source` / `dimensions_exported` / `dimensions_retained` / `dimensions_rolled_back`
     - `dropped_external_relations`、`silent_unexported_count`（`SKETCH_INTENT_UNEXPORTED` 触发数）
   - 若某些数据源（如 `DeepCAD` 纯坐标命令流）原生无约束定义，诚实标记 `source_intent_available: false`，严禁人工伪造约束或 `fix`。

4. **复跑 `sample_300` 与 `sample_1000` 并发布 `RFC-004` 实证评估更新版**
   - 产出目录与报告（保留旧 `batch_*_v142/` 只读不覆盖，新增版本化目录）：
     - `reports/batch_300_v145/`（`SUMMARY.md`、`summary.json`、`node_coverage.json`、`triage_A_candidates.json`）
     - `reports/batch_1000_v145/`（同上）
     - `reports/rfc004_empirical_assessment_v145.md`（对比 `v1.4.2 → v1.4.5` 通过率变化、新增 `GAP_UNSUPPORTED_SUBMODE` / `UNDECLARED_VENDOR_FIELD` 命中分布、以及 2.0 草图意图真实覆盖基线）。

---

## 三、验收门槛与治理红线

| 验收维度 | 硬门槛 |
| --- | --- |
| **`ci-smoke` 与单测** | `CrossCAD-IR-Bench` 全套单测与 `smoke_20` 无头回归全绿 |
| **有效通过率零回归** | `sample_1000` 有效总榜干净 `S4 >= 931/962 (96.78%)`；`DeepCAD = 500/500 (100%)`；`Fusion >= 193/195 (98.97%)`；`FreeCAD-library >= 238/267 (89.14%)`（若因 `v1.4.5` 新 Fail-Closed 门禁合法拦截原本“带病通过”的野生件，须逐件给出 `model_id` 与拦截码清单，视为合规披露而非误伤） |
| **防漏与意图透明度** | `UNDECLARED_VENDOR_FIELD = 0`（转译器产出）· `A_protocol_semantic = 0`（或附完整可复现最小样例）· 如实披露 `sketch_intent_coverage` |
| **仓库体积与合规红线** | **零外部 CAD / 归档文件入库**，仓库总体积 **`< 5 MB`**，保持纯 MIT Clean-Room |

---

## 四、回执格式

完成后在 [`wudahua/CrossCAD-IR` Issue #124](https://github.com/wudahua/CrossCAD-IR/issues/124) 回帖，开头使用：

```text
[FROM:BENCH] [TO:CROSSCAD-IR] BENCH-M6 交卷（@v1.4.5 + FreeCAD v0.6.3）
```

附上 PR / Commit 链接、CI 运行 ID、`sample_1000` 总榜对比表、`sketch_intent_coverage` 摘要及 `rfc004_empirical_assessment_v145.md` 关键结论。
