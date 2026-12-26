# ADR-003: 拉伸方向基准 `extrude_direction_basis`

- **状态**：已定（2026-12-26 SW-08 实测修正）
- **日期**：2026-12-26

## 决策

不破坏历史 `reversed` 语义，沿用枚举 `{canonical_datum, sketch_frame}` 并自 Profile 1.2 起定为必填。经 SW-08 双端实测（F1/F2 静默拉反、F6 证实 `canonical_datum` 在偏移背面存在语义分叉），三家新导出器统一推荐导出 `sketch_frame`，`canonical_datum` 仅保留为旧 SW 1.0/1.1 历史兼容模式。
