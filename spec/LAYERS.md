# 两层 IR 模型（Layer 0 / Layer 1）

> 对应决策：ADR-002。

## 1. 为什么分成两层

不同 CAD 的原生能力天然不对称：SolidWorks 原生 Feature Graph IR 覆盖 49 种零件节点 + 3 种装配节点，支持 `face_index` / `edge_indices` 等本机拓扑索引，服务于千级节点逆向重建；而跨内核交换要求几何语义严格等价、零拓扑序号依赖。

把两者混为一谈，会把正常的能力超集/子集误判为「协议漂移」。因此 CrossCAD-IR 明确划分两层：

| 层级 | 治理归属 | 内容 | 约束强度 |
|---|---|---|---|
| **Layer 0（原生 IR / 原生 Plan）** | 各建模 MCP 仓库自管 | SW 49+3 节点、Creo `operations`、CATIA `catia_run_plan` 步骤 | 服务本家内核，允许拓扑索引、私有参数和本机容错降级 |
| **Layer 1（交换 Profile）** | `wudahua/CrossCAD-IR` 治理 | `crosscad-ir/1.x`（34 零件 + 2 装配节点） | 严格：SI 单位、显式右手系 `frame`、几何锚点、禁止拓扑索引、扩展声明、方向基准 |

## 2. 导出器与执行器的职责边界

- **导出器（Layer 0 → Layer 1）**：负责「收紧」：
  1. 筛选节点：超出 Profile 或不支持的子模式，明确写进 GAP 清单，**绝不把不合格节点塞进 Layer 1**；
  2. 补全 `sketch.frame`；
  3. 将 `face_index` / `edge_indices` / `edge_conditions` / `select_all_edges` 转换为空间几何锚点（`near`、`dir`、`radius`、`length`）；
  4. 显式声明 `source_cad`、`extrude_direction_basis`（1.2 起统一推荐 `"sketch_frame"`）、`extensions_used` / `extensions_required`；
  5. 写盘前必须通过 `crosscad_ir.validate()` 自检。
- **执行器（Layer 1 → 原生模型）**：只消费合法的 Layer 1 图；任一不满足本端前置条件的节点，在离线阶段返回确定性 GAP（`native_called=false`）。
- **`0.8.0-mechdog-draft` 的定位**：仅作为 SolidWorks Layer 0 原生标识。`crosscad_ir` 为兼容历史文件接受该字符串，但**严格按 Layer 1（Profile 1.0：禁止拓扑索引、要求显式 `frame`）校验**，不设宽松模式（与 Creo 校验器行为一致）；**所有新导出物一律写 `crosscad-ir/1.x`**。另外，SolidWorks 内部使用的 `"1.0.0"` 属于 Layer 0 私有别名，不被 `crosscad_ir` 接受。
