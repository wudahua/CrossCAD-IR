# 治理规范、命名约定与发版流程

> 对应决策：ADR-001、ADR-006、ADR-008。

## 1. 命名约定（硬约束，不可擅改）

| 用途 | 规范写法 | 说明 |
|---|---|---|
| 项目名、规范名、GitHub 仓库名 | **CrossCAD-IR**（`wudahua/CrossCAD-IR`） | 品牌统一 |
| IR 文件内 `schema_version` 值 | `crosscad-ir/1.0`、`crosscad-ir/1.1`、`crosscad-ir/1.2` | **保持小写**，已被 SW / Creo 线上代码使用 |
| 跨机交换包标识 | `crosscad-package/1` | **保持小写** |
| Python 包 | 发布名 `crosscad-ir`，导入名 `crosscad_ir` | 符合 Python 惯例 |

## 2. A / B / C 三级变更治理

| 级别 | 范围 | 流程 |
|---|---|---|
| **C 类（私有扩展）** | 单家 CAD 专有参数或排障开关 | 写进 `extensions.<cad>` 在自家仓发版，**不改动 CrossCAD-IR** |
| **A 类（非破坏性 Minor）** | 新增节点、可选字段、新错误码，或升为必填但 `normalize` 可透明推断 | 在 CrossCAD-IR 提 PR，附正反样例各 ≥1 个；要求某端直通的须附该端 L3 证据；`contract-gate` 通过后合并打 tag |
| **B 类（破坏性 Major）** | 改字段名、改单位、改已有语义、删节点 | PR 必须带 `change:B-major` 标签，附迁移指南与 `migrate` 自动迁移，执行端过渡期双版本并行 |

## 3. 版本号与依赖绑定

- `schema_version = crosscad-ir/<major>.<minor>` 与 Profile 版本一一对应。
- Python 包采用 semver；通过 `crosscad_ir.PROFILES_SUPPORTED` 声明支持的 Profile。
- 各 CAD 仓**严禁跟踪浮动 `main` 分支**，须通过 git tag 锁定版本（本期采用 `crosscad-ir @ git+https://github.com/wudahua/CrossCAD-IR@vX.Y.Z`）。

## 4. 发版流程

1. PR 中更新 `pyproject.toml`、`crosscad_ir/__init__.py`、`CHANGELOG.md`；
2. 合并到 `main` 后打 annotated tag：`git tag -a vX.Y.Z -m "CrossCAD-IR vX.Y.Z" && git push origin vX.Y.Z`；
3. `release.yml` 自动构建 wheel/sdist 并创建 GitHub Release；
4. 在 SW / Creo / CATIA 三仓分别提交依赖升级 PR。
