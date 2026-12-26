# ADR-005: L0~L3 合规分级与实机证据

- **状态**：已定
- **日期**：2026-12-26

## 决策

合规分为 L0（schema/Profile）、L1（目标端离线校验）、L2（目标端离线编译，SW 不适用）、L3（真机执行+保存重载+基线比对）。本期 L3 采用实机代理提交 `crosscad-evidence/1` JSON 由 CI 校验并汇总能力矩阵；自托管 Windows CAD Runner 留待下一期。
