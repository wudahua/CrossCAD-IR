# ADR-004: 扩展声明机制

- **状态**：已定
- **日期**：2026-12-26

## 决策

沿用 SW/Creo 已存在的 `extensions.<namespace>` 字段，参考 glTF 在图根新增 `extensions_used` 与 `extensions_required`。别家扩展仅在 `used` 中时忽略并告警，在 `required` 中时离线拒收（`EXTENSION_REQUIRED_UNSUPPORTED`）。
