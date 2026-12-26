# 扩展声明机制（`extensions` / `extensions_used` / `extensions_required`）

> 对应决策：ADR-004。

## 1. 设计目标

让三家 CAD 在日常开发中拥有「自由试错空间」（C 类私有扩展），同时**杜绝静默丢参**，并且**不误伤已有的说明性元数据**（如 Creo 导出的 `extensions.creo.omitted_features`）。

## 2. 语法（参考 glTF）

在图根与节点上沿用现有 `extensions` 字段，并在图根声明两个字符串数组：

```json
{
  "schema_version": "crosscad-ir/1.2",
  "units": "meters",
  "source_cad": "creo",
  "extrude_direction_basis": "sketch_frame",
  "extensions_used": ["creo", "catia"],
  "extensions_required": ["catia"],
  "extensions": {
    "creo": {"omitted_features": ["Draft.3"]},
    "catia": {"in_work_body": "MainBody"}
  },
  "nodes": [
    {
      "id": "sk1",
      "type": "sketch",
      "frame": {"origin": [0, 0, 0], "xdir": [1, 0, 0], "ydir": [0, 1, 0]},
      "profile": [{"kind": "rectangle", "cx": 0, "cy": 0, "width": 0.04, "height": 0.02}],
      "extensions": {"creo": {"note": "from_proe"}}
    }
  ]
}
```

## 3. 校验与执行规则

1. **命名空间格式**：`^[a-z][a-z0-9_]{1,31}$`（推荐 `solidworks`、`creo`、`catia`）。
2. **包含关系**：`extensions_required` 必须是 `extensions_used` 的子集（否则 L0 报 `EXTENSION_UNDECLARED`）。
3. **强制声明（Profile ≥ 1.2）**：图根或任意节点中出现 `extensions.<ns>` 时，`<ns>` 必须出现在 `extensions_used` 中，否则报 `EXTENSION_UNDECLARED`（Profile 1.0/1.1 仅告警以兼容历史导出）。
4. **执行器行为**：
   - `<ns>` 是本家命名空间 → 正常识别并映射；
   - `<ns>` 是别家命名空间且仅在 `extensions_used` → 忽略并在顶层 `warnings` 记录 `EXTENSION_IGNORED:<ns>`；
   - `<ns>` 是别家命名空间且在 `extensions_required` → **离线拒收**，报 `EXTENSION_REQUIRED_UNSUPPORTED`，列出具体路径。

## 4. 晋升通道

私有扩展字段在自家仓稳定运行 2~3 个版本，且其他方有通用需求时，按 A 类变更提 PR 晋升进核心 Profile，并在 `crosscad_ir.normalize()` 中保留对旧私有字段的透明映射。
