# CrossCAD-IR 实机互通能力矩阵（L3）

| 链路（源 → 目标） | 夹具数 | 严格通过 | 近似通过 | GAP | 失败 | 未知 | 目标版本 |
|---|---:|---:|---:|---:|---:|---:|---|
| `catia -> creo` | 11 | 11 | 0 | 0 | 0 | 0 | MCP_CREO_MechDog 0.127.0, MCP_CREO_MechDog 0.128.1, MCP_CREO_MechDog 0.128.2, MCP_CREO_MechDog 0.128.3, MCP_CREO_MechDog 0.128.8, MCP_CREO_MechDog 0.135.1 |
| `catia -> solidworks` | 11 | 11 | 0 | 0 | 0 | 0 | MCP_Solidworks_Mechdog 0.30.1, MCP_Solidworks_Mechdog 0.33.0+dev, MCP_Solidworks_Mechdog 0.33.3, MCP_Solidworks_Mechdog 0.34.3 |
| `creo -> catia` | 3 | 3 | 0 | 0 | 0 | 0 | MCP_CATIA_MechDog 1.8.1, MCP_CATIA_MechDog 1.9.3 |
| `creo -> solidworks` | 7 | 7 | 0 | 0 | 0 | 0 | MCP_Solidworks_Mechdog 0.30.0, MCP_Solidworks_Mechdog 0.33.1, MCP_Solidworks_Mechdog 0.33.3 |
| `hand_authored -> catia` | 18 | 18 | 0 | 0 | 0 | 0 | MCP_CATIA_MechDog 1.1.0, MCP_CATIA_MechDog 1.10.0, MCP_CATIA_MechDog 1.18.0, MCP_CATIA_MechDog 1.3.0 |
| `hand_authored -> creo` | 21 | 21 | 0 | 0 | 0 | 0 | MCP_CREO_MechDog 0.125.0, MCP_CREO_MechDog 0.127.0, MCP_CREO_MechDog 0.128.2, MCP_CREO_MechDog 0.128.9+dev (999394ba), MCP_CREO_MechDog 0.135.1 |
| `hand_authored -> solidworks` | 14 | 14 | 0 | 0 | 0 | 0 | MCP_Solidworks_Mechdog 0.30.0, MCP_Solidworks_Mechdog 0.31.0, MCP_Solidworks_Mechdog 0.34.0+dev (60173fd) |
| `solidworks -> catia` | 8 | 8 | 0 | 0 | 0 | 0 | MCP_CATIA_MechDog 1.1.0, MCP_CATIA_MechDog 1.4.1, MCP_CATIA_MechDog 1.4.2, MCP_CATIA_MechDog 1.8.1, MCP_CATIA_MechDog 1.9.1 |
| `solidworks -> creo` | 8 | 8 | 0 | 0 | 0 | 0 | MCP_CREO_MechDog 0.125.0, MCP_CREO_MechDog 0.128.1, MCP_CREO_MechDog 0.128.2, MCP_CREO_MechDog 0.128.4 |
