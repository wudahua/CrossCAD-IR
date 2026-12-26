# ADR-002: 两层 IR 模型

- **状态**：已定
- **日期**：2026-12-26

## 决策

明确区分 Layer 0（各家原生 IR/plan，如 SW 49+3 节点，允许拓扑索引）与 Layer 1（CrossCAD-IR 交换 Profile，34+2 节点，禁止拓扑索引）。导出器负责将 Layer 0 收紧到 Layer 1，CrossCAD-IR 只治理 Layer 1。
