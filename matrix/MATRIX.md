# CrossCAD-IR 实机互通能力矩阵（L3）

| 链路（源 → 目标） | 夹具数 | 严格通过 | 近似通过 | GAP | 失败 | 未知 | 目标版本 |
|---|---:|---:|---:|---:|---:|---:|---|
| `catia -> creo` | 1 | 1 | 0 | 0 | 0 | 0 | MCP_CREO_MechDog 0.125.0 |
| `creo -> creo` | 4 | 4 | 0 | 0 | 0 | 0 | MCP_CREO_MechDog 0.125.0 |
| `creo -> solidworks` | 4 | 0 | 0 | 0 | 2 | 2 | MCP_Solidworks_Mechdog 0.26.13 |
| `solidworks -> creo` | 2 | 2 | 0 | 0 | 0 | 0 | MCP_CREO_MechDog 0.125.0 |
