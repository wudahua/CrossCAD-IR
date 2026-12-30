# AGENTS.md — CrossCAD-IR 协作与 PR 自检硬规则

本文件面向所有参与 **`wudahua/CrossCAD-IR`** 开发的协作者与本地 AI Agent。**提交任何 PR 之前，必须逐条自检以下规则并跑通全部本地门禁**，减少来回打回。

---

## 1. 仓库定位与不可逾越的红线

- **MIT Clean-Room 隔离**：本仓仅存放 Layer 1 交换契约、JSON Schema、合规测试集、只读 `handoff/` 数据包、L3 实机证据与纯 Python 离线工具（以及 `examples/freecad_adapter/` 中零商业许可证、MIT Clean-Room 的开源 `FreeCAD / OCCT` 参考适配器，核心 `crosscad_ir/` 包保持零外部 CAD 依赖）。**严禁**迁入任何 AGPL-3.0 源码或商业 CAD COM / Toolkit 胶水代码。
- **分支与推送纪律**：**严禁**直接推送 `main`，**严禁**对共享分支使用 `git push --force`。所有改动必须从最新 `origin/main` 切独立分支提 PR。
- **协议标识保持小写**：项目名/仓库名为 **CrossCAD-IR**；JSON 协议标识 `crosscad-ir/1.0`、`crosscad-ir/1.1`、`crosscad-ir/1.2`、`crosscad-ir/1.3`、`crosscad-package/1`、`crosscad-evidence/1`、`crosscad-edit-trial/0` **严禁**改大小写。
- **冻结项保护**：未经 RFC 与明确授权，**严禁**改动已冻结的 `profiles/profile-1.{0,1,2,3}.0.json`、`schema/*.json` 及 `conformance/manifest.json` 中的既有 `L0` / `sha256` 字段。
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

### 3.1 Phase 3 `trials/` 零漂移规则

凡在 `trials/` 下新增或修改 `*.trial.json` 实机回执（含 `pilot_0{0..3}_*` 与 `mvp_10_tasks`），必须在**同一个 PR 分支内**执行：

```bash
python -m crosscad_ir.cli edit-trial summary trials/ --out-md trials/SUMMARY.md
```

（确认输出 `trials/SUMMARY.md` 为 UTF-8 无 BOM + LF，并通过 `tests/test_phase3_foundation.py` 中的零漂移断言。）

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
9. **`handoff/` 只读隔离与哈希**：仅放纯 Layer 1 `crosscad-package/1` 数据包（不计入冻结的 48 件 L0 集），零件包含 `manifest.json`/`model.ir.json`/`baseline.json`，装配包含 `manifest.json`/`assemblies/*.ir.json`/`parts/*.ir.json`/`baseline.json`（推荐顶层 `"document_type": "assembly"` 并避免 `-0.0`）；登记 LF 归一化 SHA-256 到 `handoff/README.md` 与 `manifest.json`。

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

---

## 7. GitHub 异步协作与免 QQ 通信协议

为减少人工在 QQ 间复制粘贴通知，本项目以 **「阶段总看板 Issue（按 `collab-board` 标签动态定位，当前 `#53`）+ PR 评论区」** 作为统一异步消息总线：

### 7.1 路由标记约定

| 位置 | 前缀 | 发布方 | 含义与端侧动作 |
| --- | --- | --- | --- |
| 总看板 Issue 评论 | `[TO:CATIA]` / `[TO:CREO]` / `[TO:SW]` / `[TO:ALL]` | 维护者 | 新任务派发卡（含基准 SHA、交付路径、必跑门禁、`Refs #<看板号>`） |
| 总看板 Issue 评论 | `[FROM:CATIA]` / `[FROM:CREO]` / `[FROM:SW]` | 端侧 Agent / 维护者 | 端侧里程碑短卡（5–8 行：PR 绿通交卷 / 卡点需拍板 / 切下一阶段；实测明细留 PR 评论区，避免总看板刷屏） |
| PR 评论（自动置顶更新） | `[CI:NEEDS_FIX]` | `pr-collab-notify` | CI 门禁未通过，自动挂 `needs-fix`；端侧自修后再请审 |
| PR 评论（自动置顶更新） | `[CI:READY_FOR_REVIEW]` | `pr-collab-notify` | 全部 CI 绿通，自动挂 `ready-for-review`，可进入人工审阅 |
| PR 评论 | `[CHANGES_REQUESTED]` | 维护者 | 审阅打回清单；端侧 Agent 跑 `gh pr view <PR> --comments` 逐条修复 |
| PR 评论 | `[MERGED]` / `[MERGED & NEXT]` | 工作流 / 维护者 | 合入回执（含 squash SHA 与活跃 `collab-board` 总看板指引） |

### 7.2 端侧仓库 `AGENTS.md` 可直接复制的 5 行接入片段

```markdown
## CrossCAD-IR 异步协同（免 QQ）
- 开工先按 `collab-board` 标签动态查活跃总看板：`gh issue list --repo wudahua/CrossCAD-IR --label collab-board --state open --limit 1 --json number,title`，再跑 `gh issue view <看板号> --repo wudahua/CrossCAD-IR --comments`，仅处理最新 `[TO:<本端>]` 或 `[TO:ALL]` 卡片（`<本端>` 为 `CATIA` / `CREO` / `SW`）。
- 提 PR 正文必须包含 `Refs #<看板号>`、改动摘要、门禁结果与实测版本；若改动 `trials/` 回执，分支内同步跑 `python -m crosscad_ir.cli edit-trial summary trials/ --out-md trials/SUMMARY.md`。
- 修补被打回或 CI 红叉 PR 前先读：`gh pr view <PR号> --repo wudahua/CrossCAD-IR --comments`，按 `[CI:NEEDS_FIX]` / `[CHANGES_REQUESTED]` 逐条修复后推送原分支。
- 向活跃总看板发 `[FROM:<本端>]` 仅发 ≤8 行里程碑短卡（PR 绿通交卷 / 卡点需拍板 / 切下一阶段；明细放 PR 评论区），发中文/反引号内容统一用 UTF-8 文件配合 `--body-file`；看到 PR 评论区 `[MERGED]` 后再拉取最新 `origin/main` 领取下一张任务卡。
```
