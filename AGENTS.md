# AGENTS.md — CrossCAD-IR 协作与 PR 自检硬规则

本文件面向所有参与 **`wudahua/CrossCAD-IR`** 开发的协作者与本地 AI Agent。**提交任何 PR 之前，必须逐条自检以下规则并跑通全部本地门禁**，减少来回打回。

---

## 1. 仓库定位与不可逾越的红线

- **MIT Clean-Room 隔离**：本仓仅存放 Layer 1 交换契约、JSON Schema、合规测试集、只读 `handoff/` 数据包、L3 实机证据与纯 Python 离线工具。**严禁**迁入任何 AGPL-3.0 源码、CAD 执行编译器、COM / Toolkit 胶水代码。
- **分支与推送纪律**：**严禁**直接推送 `main`，**严禁**对共享分支使用 `git push --force`。所有改动必须从最新 `origin/main` 切独立分支提 PR。
- **协议标识保持小写**：项目名/仓库名为 **CrossCAD-IR**；JSON 协议标识 `crosscad-ir/1.0`、`crosscad-ir/1.1`、`crosscad-ir/1.2`、`crosscad-package/1`、`crosscad-evidence/1` **严禁**改大小写。
- **冻结项保护**：未经 RFC 与明确授权，**严禁**改动已冻结的 `profiles/profile-1.{0,1,2}.0.json`、`schema/*.json` 及 `conformance/manifest.json` 中的既有 `L0` / `sha256` 字段。
- **编码与换行**：所有文本/JSON/代码/文档统一使用 **UTF-8（无 BOM）+ LF 换行**（Windows 下执行完脚本务必核验，避免跨平台 SHA-256 失配）。

---

## 2. 提交 PR 前必跑的 6 项本地门禁

```bash
python -m pytest -q                       # 或 python -m unittest discover -s tests -q
crosscad-ir schema selfcheck
crosscad-ir conformance run --level L0 --report "$TMPDIR/l0.json"
crosscad-ir evidence verify evidence/
python tools/check_version_consistency.py
crosscad-ir diff-profile --base origin/main --head HEAD
```

- **Windows PowerShell 提示**：若 `crosscad-ir` 不在 `PATH` 中，改用 `python -m crosscad_ir.cli ...`，L0 报告写到 `$env:TEMP\l0.json`；**严禁**把 `build/l0.json`、`dist/` 等临时产物提交入库。
- **破坏性变更门禁**：`diff-profile` 报 `is_breaking: true` 时，必须按 `spec/GOVERNANCE.md` 挂 `change:B-major` 标签并附迁移方案与 `migrate` 支持。

---

## 3. 防 `GH013`：矩阵与计数同步规则

`main` 分支保护不允许 `github-actions[bot]` 直接回推矩阵，且 **`evidence-check.yml` 已在 PR 阶段强制拦截漂移**。凡新增或修改 `evidence/` 下的文件，必须在**同一个 PR 分支内**完成：

1. 重建矩阵并更新 `README.md` 自动块：
   ```bash
   crosscad-ir matrix build --evidence evidence/ --out matrix/ --update-readme README.md
   ```
   （Windows 下生成后请确认 `matrix/matrix.json`、`matrix/matrix.md`、`README.md` 为 UTF-8 无 BOM + LF。）
2. 同步 `README.md` 顶部与仓库一览表的静态数量（`handoff/` 套数、`evidence/` 份数、矩阵记录数、链路数）。
3. 若 L3 通过总数或合规等级变化，同步更新 `spec/CONFORMANCE.md`。
4. 同步更新 `tests/test_crosscad_ir.py` 中的证据份数、矩阵记录数及新增证据/交接包断言。

---

## 4. 跨内核 9 条语义红线（PR 必查）

1. **拉伸方向基准与翻转帧（BR-03）**：`crosscad-ir/1.2` 必填 `extrude_direction_basis`（新导出器统一输出 `sketch_frame`）；`canonical_datum` 外偏移背面 `offset * (n_f · n_d) > 0` 保留 `n_f` 并上报 `CROSSCAD_OFFSET_FACE_FLIPPED_FRAME_KEPT`；`N4` 须报 `CROSSCAD_FLIPPED_FRAME_REVERSED_ALIGNED`。
2. **`surface_cut.side` 选项 A**：Layer 1 仅允许 `side ∈ {"positive", "negative"}`，禁用 `flip_side` / `flip`。`"positive"` 表示切除 `+normal` 侧、保留 `-normal` 侧（CATIA `keep="back"`；SW `InsertCutSurface(flip=(side=="positive"))`）；`normalize.py` 严格区分 SW `flip` 与历史 `flip_side`。
3. **`var_fillet` 选项 A 与边向约定**：Layer 1 禁用 `radii`、`edges` 必填非空、`control_points` 与 `start_radius+end_radius` 严格互斥（`oneOf`）。非闭合边 `ratio=0 → 1` 统一按两端点世界坐标 `(x, y, z)` 字典序升序定义（容差 `1e-9 m`），原生降序须映射 `1 - ratio`。
4. **`box` 缺省基准面**：省略 `ref` 时统一按 `front`（XY 平面、沿 `+Z`）解释；显式 `ref={"datum":"top"}` 保持沿 `+Y`（建议导出端显式写出 `ref`）。
5. **紧邻草图消费约束（精确 8 项）**：`ADJACENT_SKETCH_CONSUMERS = {extrude, revolve, rib, helix, sheet_metal, sketched_bend, surface_extrude, surface_revolve}`；`sweep` / `surface_sweep` 不强制紧邻，仅要求后向引用且 `sketch != path`。
6. **`region_anchors` 2D 字段对齐**：`point_2d` ↔ `interior_point` 等价，`excluded_regions` ↔ `exclude_points` 等价；消费端统一以权威 `sketch.frame` 变换到局部坐标系。
7. **多体布尔与加强筋红线**：被 `combine` 作为工具体引用的前置 `extrude(boss)` **必须显式标注 `"merge_result": false`**；`rib` **禁止**使用 CATIA 私有 `"mode": "from_side"`，须使用方向唯一可判定的标准竖向筋。
8. **实机证据真实性底线**：`evidence/` **禁止** `source_cad == target_cad` 自环；`PASS_CORE_STRICT` **必须**使用 `verify_mode: "final_reload"`（严禁 `memory`）；`source_cad` 必须真实归属（勿把 `hand_authored` 误标为他端）。
9. **`handoff/` 只读隔离与哈希**：仅放纯 Layer 1 `crosscad-package/1` 数据包（不计入冻结的 38 件 L0 集），零件包含 `manifest.json`/`model.ir.json`/`baseline.json`，装配包含 `manifest.json`/`assemblies/*.ir.json`/`parts/*.ir.json`/`baseline.json`（推荐顶层 `"document_type": "assembly"` 并避免 `-0.0`）；登记 LF 归一化 SHA-256 到 `handoff/README.md` 与 `manifest.json`。

---

## 5. 物理与解析自检（离线校验器查不到的深水 Bug）

PR #9（F6 外偏移背面分叉）、PR #20（SW `var_fillet` 反向锥度 `COG_z` 偏差）与 PR #25（`rib` 水平隔板方向二义 + `combine` 漏 `merge_result: false`）均通过离线 Schema 校验但存在跨内核几何 Bug。提交 `handoff/` 或 `evidence/` 前务必复算：

- **体积与表面积**：对照解析解检查量级与差值，排除拉伸反方向、缺特征或布尔工具体被吞并；
- **质心与对称性**：几何对称的模型在对称轴方向上 `COG`、`Ixy`/`Ixz` 必须归零（严防偏心误生成）；
- **包围盒符号**：核验 `min` / `max` 正负区间是否与拉伸方向基准一致；
- **哈希绑定**：核验 `fixture_sha256`、`baseline_sha256` 与仓内文件 LF SHA-256 逐字节一致。

---

## 6. 合规认证与发版纪律

- **L1 / L2 状态置绿门槛**：修改 `spec/CONFORMANCE.md` 中任意 L1/L2 单元格为 `✅` 时，PR 正文必须附带 `crosscad-ir conformance run --level L1|L2` 报告摘要（`native_called=false`）；报告字段 `conformance_level` 仅允许 `L1` 或 `L2`。
- **发版纪律**：按 `spec/GOVERNANCE.md` 同步 `crosscad_ir/__init__.py`、`CHANGELOG.md`（非空 `## [X.Y.Z]` 段落）、`README.md` 徽章与 `@vX.Y.Z` 安装标签，并通过 `python tools/check_version_consistency.py --release-tag vX.Y.Z`。
- **PR 备注准确**：证据 `notes` 请按实际包含的节点编写，勿套用无关节点（如不含 `var_fillet` 时勿写 `var_fillet` 备注）。
