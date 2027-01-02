# CrossCAD-IR 实机互通能力矩阵（L3）

| 链路（源 → 目标） | 夹具数 | 严格通过 | 近似通过 | GAP | 失败 | 未知 | 目标版本 |
|---|---:|---:|---:|---:|---:|---:|---|
| `catia -> creo` | 13 | 12 | 1 | 0 | 0 | 0 | MCP_CREO_MechDog 0.127.0, MCP_CREO_MechDog 0.128.1, MCP_CREO_MechDog 0.128.2, MCP_CREO_MechDog 0.128.3, MCP_CREO_MechDog 0.128.8, MCP_CREO_MechDog 0.135.1 |
| `catia -> freecad` | 13 | 12 | 1 | 0 | 0 | 0 | MCP_FreeCAD_MechDog 0.1.35 |
| `catia -> solidworks` | 13 | 12 | 1 | 0 | 0 | 0 | MCP_Solidworks_Mechdog 0.30.1, MCP_Solidworks_Mechdog 0.33.0+dev, MCP_Solidworks_Mechdog 0.33.3, MCP_Solidworks_Mechdog 0.34.3, MCP_Solidworks_Mechdog 0.35.0 |
| `creo -> catia` | 5 | 5 | 0 | 0 | 0 | 0 | MCP_CATIA_MechDog 1.20.1, MCP_CATIA_MechDog 1.8.1, MCP_CATIA_MechDog 1.9.3 |
| `creo -> freecad` | 5 | 5 | 0 | 0 | 0 | 0 | MCP_FreeCAD_MechDog 0.1.35 |
| `creo -> solidworks` | 9 | 9 | 0 | 0 | 0 | 0 | MCP_Solidworks_Mechdog 0.30.0, MCP_Solidworks_Mechdog 0.33.1, MCP_Solidworks_Mechdog 0.33.3, MCP_Solidworks_Mechdog 0.35.1 |
| `freecad -> catia` | 2 | 2 | 0 | 0 | 0 | 0 | MCP_CATIA_MechDog 1.20.1 |
| `freecad -> creo` | 2 | 2 | 0 | 0 | 0 | 0 | MCP_CREO_MechDog 0.141.0, MCP_CREO_MechDog 0.141.1 |
| `freecad -> solidworks` | 2 | 2 | 0 | 0 | 0 | 0 | MCP_Solidworks_Mechdog 0.35.2 |
| `hand_authored -> catia` | 29 | 29 | 0 | 0 | 0 | 0 | MCP_CATIA_MechDog 1.1.0, MCP_CATIA_MechDog 1.10.0, MCP_CATIA_MechDog 1.18.0, MCP_CATIA_MechDog 1.21.0, MCP_CATIA_MechDog 1.23.2, MCP_CATIA_MechDog 1.3.0 |
| `hand_authored -> creo` | 32 | 32 | 0 | 0 | 0 | 0 | MCP_CREO_MechDog 0.125.0, MCP_CREO_MechDog 0.127.0, MCP_CREO_MechDog 0.128.2, MCP_CREO_MechDog 0.128.9+dev (999394ba), MCP_CREO_MechDog 0.135.1, MCP_CREO_MechDog 0.143.0, MCP_CREO_MechDog 0.157.0+stage3 |
| `hand_authored -> freecad` | 11 | 11 | 0 | 0 | 0 | 0 | MCP_FreeCAD_MechDog 0.4.0, MCP_FreeCAD_MechDog 0.6.8+stage3.8d2b3ff, MCP_FreeCAD_MechDog 0.6.8+stage3.d6662c9 |
| `hand_authored -> solidworks` | 30 | 30 | 0 | 0 | 0 | 0 | MCP_Solidworks_Mechdog 0.30.0, MCP_Solidworks_Mechdog 0.31.0, MCP_Solidworks_Mechdog 0.34.0+dev (60173fd), MCP_Solidworks_Mechdog 0.35.0, MCP_Solidworks_Mechdog 0.35.4, MCP_Solidworks_Mechdog 0.36.7+stage3.98b100c |
| `solidworks -> catia` | 11 | 11 | 0 | 0 | 0 | 0 | MCP_CATIA_MechDog 1.1.0, MCP_CATIA_MechDog 1.19.0, MCP_CATIA_MechDog 1.23.1, MCP_CATIA_MechDog 1.4.1, MCP_CATIA_MechDog 1.4.2, MCP_CATIA_MechDog 1.8.1, MCP_CATIA_MechDog 1.9.1 |
| `solidworks -> creo` | 11 | 11 | 0 | 0 | 0 | 0 | MCP_CREO_MechDog 0.125.0, MCP_CREO_MechDog 0.128.1, MCP_CREO_MechDog 0.128.2, MCP_CREO_MechDog 0.128.4, MCP_CREO_MechDog 0.135.1, MCP_CREO_MechDog 0.149.0 |
| `solidworks -> freecad` | 9 | 9 | 0 | 0 | 0 | 0 | MCP_FreeCAD_MechDog 0.1.35, MCP_FreeCAD_MechDog 0.6.2 |
| `solidworks -> solidworks` | 1 | 1 | 0 | 0 | 0 | 0 | MCP_Solidworks_Mechdog 0.36.0 |

### 半参数化混合基座独立矩阵（`transfer_tier: hybrid_brep`，与纯参数化 L3 统计严格隔离）

| 链路（源 → 目标） | 样件数 | 严格通过 | 近似通过 | GAP | 失败 | 未知 | 目标版本 |
|---|---:|---:|---:|---:|---:|---:|---|
| `freecad -> freecad` | 1 | 1 | 0 | 0 | 0 | 0 | MCP_FreeCAD_MechDog 0.6.8+stage3.d6662c9 |
| `hand_authored -> catia` | 1 | 1 | 0 | 0 | 0 | 0 | MCP_CATIA_MechDog 1.23.2 |
| `hand_authored -> creo` | 1 | 1 | 0 | 0 | 0 | 0 | MCP_CREO_MechDog 0.157.0+stage3 |
| `hand_authored -> solidworks` | 1 | 1 | 0 | 0 | 0 | 0 | MCP_Solidworks_Mechdog 0.36.7+stage3.98b100c |
