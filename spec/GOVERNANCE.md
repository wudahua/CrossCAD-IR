# 治理规范、命名约定与发版流程

> 对应决策：ADR-001、ADR-006、ADR-008。

## 1. 命名约定（硬约束，不可擅改）

| 用途 | 规范写法 | 说明 |
|---|---|---|
| 项目名、规范名、GitHub 仓库名 | **CrossCAD-IR**（`wudahua/CrossCAD-IR`） | 品牌统一 |
| IR 文件内 `schema_version` 值 | `crosscad-ir/1.0` ~ `crosscad-ir/1.4` | **保持小写**，已被 SW / Creo / CATIA / FreeCAD 线上代码使用 |
| 跨机交换包标识 | `crosscad-package/1` | **保持小写** |
| L3 实机证据格式标识 | `crosscad-evidence/1` | **保持小写** |
| L4 原位编辑回执格式标识 | `crosscad-edit-trial/1`（兼容 `/0`） | **保持小写** |
| Python 包 | 发布名 `crosscad-ir`，导入名 `crosscad_ir` | 符合 Python 惯例 |

## 2. A / B / C 三级变更治理

| 级别 | 范围 | 流程 |
|---|---|---|
| **C 类（私有扩展）** | 单家 CAD 专有参数或排障开关 | 写进 `extensions.<cad>` 在自家仓发版，**不改动 CrossCAD-IR** |
| **A-patch 类（冻结 Profile 上的非破坏性补丁，如 `v1.3.2`、`v1.4.1`–`v1.4.3`）** | 仅新增**可选**附加字段（剥离后仍 100% 满足既有 Profile 几何有效性）、新目标 CAD 枚举值、导出/比较工具、告警或仅针对新可选字段触发的校验码；**零触碰**已冻结 `profiles/profile-*.json` 与 `conformance/` 标准测试样件 | 在 CrossCAD-IR 提 PR，附正反单测；`contract-gate` 与 `diff-profile`（`any_breaking: false`）通过后合并打 patch tag；**最低版本约束**：携带 Phase 8 二维草图意图字段（`constraints[]` / `dimensions[]` / `intent_summary`）或调用 `export-verify` 的生产/消费端必须锁定 `crosscad-ir >= 1.4.3`（`@v1.4.3`+），因 `@v1.4.0`–`@v1.4.2` 会将 `crosscad-ir/1.4` 仅按几何坐标处理并忽略上述可选字段 |
| **A-minor 类（新冻结 Profile 版本，如 `RFC-001 / 1.3.0`、`RFC-003 / 1.4.0` 及后续 `RFC-004 / 1.5.0`）** | 升 `schema_version`（`crosscad-ir/<major>.<minor>`）、新增节点、必填升级（含透明 `normalize` 推断）并在多核实机收敛后冻结新 `profiles/profile-1.X.0.json` 与 `conformance/` 标准测试样件 | 在 CrossCAD-IR 提 RFC + PR，附正反样件各 ≥1 个；要求某端直通的须附该端 L3 证据；`contract-gate` 通过后合并打 tag |
| **B 类（破坏性 Major）** | 改字段名、改单位、改已有语义、删节点 | PR 必须带 `change:B-major` 标签，附迁移指南与 `migrate` 自动迁移，执行端过渡期双版本并行 |

## 3. 版本号与依赖绑定

- `schema_version = crosscad-ir/<major>.<minor>` 与已冻结 Profile 版本一一对应；冻结 Profile 上的 `A-patch` 演进不强升 `schema_version`，但消费新可选契约的仓库必须通过 git tag 升级依赖版本（例如 `@v1.4.3`）。
- Python 包采用 semver，唯一版本源为 `crosscad_ir/__init__.py` 的 `__version__`（`pyproject.toml` 动态读取），由 `tools/check_version_consistency.py` 强制校对 `README.md` 与 Schema `$id`。
- 通过 `crosscad_ir.PROFILES_SUPPORTED` 声明支持的 Profile。
- 各 CAD 仓及压测仓**严禁跟踪浮动 `main` 分支**，须通过 git tag 锁定版本（本期采用 `crosscad-ir @ git+https://github.com/wudahua/CrossCAD-IR@vX.Y.Z`）。

## 4. 发版流程

1. 严禁直接推送 `main`；在短分支 PR 中更新 `crosscad_ir/__init__.py`、`schema/crosscad-ir.schema.json` `$id`、`schema/crosscad-evidence.schema.json` `$id`、`README.md`、`CHANGELOG.md` 及对应版本断言；
2. 本地与 CI 全量零 CAD 门禁（`unittest`、`schema selfcheck`、`conformance L0`、`evidence verify`、`edit-trial verify`、`check_version_consistency.py --release-tag vX.Y.Z`、`diff-profile`）通过并经维护者确认后合入 `main`；
3. 在合并后的 `main` 提交上打 annotated tag：`git tag -a vX.Y.Z -m "CrossCAD-IR vX.Y.Z" && git push origin vX.Y.Z`；
4. `release.yml` 自动校验一致性、构建 wheel/sdist 并创建 GitHub Release；
5. 视变更范围在 SW / Creo / CATIA / FreeCAD / Bench 各仓通过 `collab-board` 同步依赖升级。

## 5. 2.0 设计意图防爆与防作弊安全红线（Phase 8+）

1. **安全护栏阈值冻结**：二维草图重建端单条约束/尺寸回滚的顶点位移上限 **`1e-6 m`** 与校验器 `validate.py` 的源端几何自洽漂移阈值 **`1e-5 m` / `1e-4 rad`** 属治理保护安全参数；任何放宽或调整必须提交独立 RFC 并附多核实机证据，严禁在冲刺 PR 中顺手修改。
2. **宁丢不假（反假意图红线）**：当前 `{eid, point}`（含 4 类 `*_tangent` 共 9 种点角色）无法精确表达的锚点（如两线延长线 Virtual Sharp 虚拟交点、跨零件外部投影引用），**严禁近似改挂到邻近图元端点或中点**。在 `@v1.4.3` 下须显式丢弃并计入 `intent_summary.dropped_external_relations`（使 `strict_intent=True` 账目闭合），同时建议在 `intent_summary.dropped_unsupported_anchors` 单列子计数供后续 `RFC-004` 评估。
3. **`fix` 真实来源与辅助项隔离**：
   - `fix` 约束**仅允许**在源 CAD 草图真实存在固定关系（如 SolidWorks `sgFIXED`）时导出，严禁注入 `fix` 刷高 `fully_defined_sketches`；
   - 禁用默认 `auto_dimension` 伪造源设计意图；任何为稳定重建而额外添加的辅助定位项须单独披露为 `auxiliary_added`，不得计入 `constraints_retained` / `dimensions_retained`。
4. **生产导出器满配 `verify_export`**：各端导出器返回 `ok=True` 前**必须**调用 `crosscad_ir.verify_export(graph, profile="1.4", source_summary=..., strict_intent=True, strict_fields=True)`（`@v1.4.4+` 默认开启 `strict_fields=True`），必传 `source_summary`（触发根特征覆盖检查）与 `strict_intent=True`（阻断未记账的静默意图丢弃），严禁裸调 `verify_export(graph)` 或擅自绕过 `UNDECLARED_VENDOR_FIELD`；基线对比统一调用 `crosscad_ir.baseline.compare()`（`@v1.4.4+` 自动经 `normalize_baseline_dict()` 兼容展平嵌套 `mass_properties.*` 基准，遇到 `FAIL` 或 `UNKNOWN` 严禁返 `ok=True`）。
5. **反静默剥离几何语义字段红线（`semantic_vs_metadata`）**：导出收紧器（`tighten_ir_to_profile`）及后处理脚本**严禁**为通过 `strict_fields=True` 而静默删除改变几何的非默认语义字段（如 `sweep.twist_angle != 0`、`twist_ctrl`、`curve_pattern.tangent_to_curve=true` / `offset_curve=true` / `flip=true`、非默认 `revolve_type`、`linear_pattern.flip=true`）。此类字段必须保留以触发 `GAP_UNSUPPORTED_SUBMODE`（Fail-Closed）并在 `compatibility.json` 如实披露；仅允许通过显式 `normalize()` 规则清理无害默认冗余（如 `revolve_type="one_direction"`、`flip=false`）。
