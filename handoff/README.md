# CrossCAD-IR 外部交接包归档（`handoff/`）

本目录按来源 CAD 归档来自各上游建模 MCP 仓库的跨仓只读外部测试交接包（`crosscad-package/1`），用于支撑跨软件 L3 实机互转证据（`crosscad-evidence/1`）的仓内哈希核验与长期复现。

## 目录结构

```text
handoff/
  <source_cad>/
    <part_package>/
      manifest.json          # crosscad-package/1 清单
      model.ir.json          # Layer 1 声明式零件特征图（crosscad-ir/1.x）
      baseline.json          # SI 几何基准（体积 / 表面积 / 紧包围盒 / 质心 / 惯性张量）
    <assembly_package>/
      manifest.json          # crosscad-package/1 清单（kind="assembly"）
      assemblies/<key>.ir.json  # Layer 1 装配图（component row_major + mate.sides[]）
      parts/<part>.ir.json      # 去重子件 Layer 1 特征图
      baseline.json          # 装配 SI 几何基准
```

## 当前归档清单

### `handoff/catia/`

- **原件来源**：`wudahua/MCP_CATIA_MechDog@v1.1.0`（前 2 件）、`v1.3.0`（第 3–4 件）、`v1.6.2`（第 5–6 件零件包 + `catia_block_pin_assembly`）、`v1.9.3`（`catia_tangent_angle_assembly` + `catia_nested_subasm_datum_assembly` 两套纯 Layer 1 进阶装配样板，`distance`/`angle` 统一规范为 `"value"`，`final_reload` 自回放全 4 指标 `0.0` `PASS_CORE_STRICT`）及 `v1.18.0`（`catia_drafted_rib_housing_v13` + `catia_curved_visor_shell_v13` 首批 Profile `1.3` 原生零件包，`final_reload` 自回放均为 `PASS_CORE_STRICT`）及 `v1.19.0`（`catia_threaded_flanged_hub_v14` + `catia_assoc_curved_visor_v14` 首批 Profile `1.4` 原生零件包，`final_reload` 自回放均为 `PASS_CORE_STRICT`）

| 交接包 | `schema_version` | `model.ir.json` LF SHA-256 | `baseline.json` LF SHA-256 |
| --- | --- | --- | --- |
| [`catia_plate_with_hole_fillet`](catia/catia_plate_with_hole_fillet/) | `crosscad-ir/1.1` | `bcd37c3708e1e713f7c5bfa98f8a493dbad5b82e4485386656f6fc24121cd548` | `cd4334f46161562d46aa383c37bdbbb777bb99e03fea1c335f38e91cb1a273fc` |
| [`catia_stepped_flange_block`](catia/catia_stepped_flange_block/) | `crosscad-ir/1.1` | `239f5cf3a01ef1ac87ab4a56a7b45d7a513edc8046d55e733a49b367cb104e54` | `916e64b9974dcd10b39dfb5f89363b4f2bc199bcfbb8fdb53e4d02f18ac61a46` |
| [`catia_block_with_var_fillet`](catia/catia_block_with_var_fillet/) | `crosscad-ir/1.2` | `633f569407f2751965591877ff2806790733dba04423bb72d3ee6aec1394ada1` | `91bc9ef3cafd8ff9a7d6edaf43d2ab337b1da868691511735849af8bd43837ce` |
| [`catia_bolt_circle_flange`](catia/catia_bolt_circle_flange/) | `crosscad-ir/1.1` | `3f84273eb33fc262ab4dfb0ff2b12ca0ecac56bde863cc9884e8de0ea6cca243` | `af7d2289a7037f347f0a77d400c6064905a2319c4af5297d49bb400765f6c51a` |
| [`catia_shelled_rib_bracket`](catia/catia_shelled_rib_bracket/) | `crosscad-ir/1.2` | `51c15c5c5ac25fbda422300d91cfb7169674c40c8986ba70767763f52f1e8c96` | `7b756937ba49d3dc54bead5956d43cbc22fb623fb3b76a5833efccb9a5d3790a` |
| [`catia_loft_combine_adapter`](catia/catia_loft_combine_adapter/) | `crosscad-ir/1.2` | `81245862ea1b359e0e632c01f5751e32ad320535ce805b879ce7c9240f726392` | `d819dd0ce7fc466542ec19e6cd7da4b7e800d3bb130c77ed510cff0bf0defbaf` |
| [`catia_drafted_rib_housing_v13`](catia/catia_drafted_rib_housing_v13/) | `crosscad-ir/1.3` | `d76c0a7e998411f86edc65160fe3a297e2d13dbbe9a263198e5de853787c8e23` | `afc027ade6f77b49749aacc70a6aceeb56cc3a5ad9a90f83485c5d2d24c0b17d` |
| [`catia_curved_visor_shell_v13`](catia/catia_curved_visor_shell_v13/) | `crosscad-ir/1.3` | `342f0b07f88712aa793ded01090ef25fe5106eb66dc38d13c544d47d3554c215` | `be4c2ab6e436b93885cfc827879658012fb5adcb54aea3b8a3a20916b3dc2ad7` |
| [`catia_threaded_flanged_hub_v14`](catia/catia_threaded_flanged_hub_v14/) | `crosscad-ir/1.4` | `eb6ee8bcb3b0a9fc5d0072a542e46b61f5febd5d8fa7608fcab50ef2d9972864` | `78763835e2017273272de0b99d37c61f3ed36dcd580d4df1086fe764f1d58923` |
| [`catia_assoc_curved_visor_v14`](catia/catia_assoc_curved_visor_v14/) | `crosscad-ir/1.4` | `27c58ee6eac61f4ed4e01e136550eb3f6a5f5830e4698e5a745ca0e31363bebf` | `0f14e0217158c3ad22af2cfcae058121d0aa716ca8ffd2977944ae33ea47ffdd` |

#### 装配交接包（`crosscad-package/1`，纯 Layer 1）

| 交接包 | 入口文件 | 入口 LF SHA-256 | `parts/` 子件 LF SHA-256 | `baseline.json` LF SHA-256 |
| --- | --- | --- | --- | --- |
| [`catia_block_pin_assembly`](catia/catia_block_pin_assembly/) | `assemblies/block_pin.ir.json` | `db1d1fbf217d3df840d764f8554486a65930d2697f0541405a3396b5fd31a3a7` | `block`: `c0c206d838d145884912ea11362d3731885dfcc26cafce61a669c1f56be12f93`<br>`pin`: `7dbb8db784706abd899ac27b0e0d44eb7ce02c8114cb85890c1ec82f672cfeab` | `d08db835d471bfad2220ea118b97ec927fa6bf89b6bee2cd6fc085fcfcdb20af` |
| [`catia_tangent_angle_assembly`](catia/catia_tangent_angle_assembly/) | `assemblies/tangent_angle.ir.json` | `0e766a3c2f306ba4faffe95e281d9428cfb3feea6b40fae6672f89bafb71f79f` | `angled_arm`: `658edb4bf8d1d7cdab8f6d6c6f6bf59a87e4f701a94b735c0b25bd73ab4999f8`<br>`base_block`: `36b9744868dbbb3be9a1adee62ac61266c50eff14bcf70da32563443e1810fce`<br>`roller_pin`: `a1b9815718927dcc1983a3b4ae42bc864d4d94e93b939077f63b9aa884eb32f4` | `e3f7ba5c0b12d4ee206279eba8249b36b31cab1a7d41dae90daa5d3157864cc4` |
| [`catia_nested_subasm_datum_assembly`](catia/catia_nested_subasm_datum_assembly/) | `assemblies/nested_top.ir.json`<br>`assemblies/sub_module.ir.json`: `7f5d682a52baf78618c4319394600a524c4fda5922affa297f5a0ae5c38f0b17` | `a987a583ed387d7a3e99dc8d47680f1b95306334f761d5adf87ddc6299ef5b4f` | `base_plate`: `b20941607f0ebb0609ffd5b3b3bafcded28c3147744570aa22d0a3c94d8b1c28`<br>`sub_block`: `92644f88f9c0c26bbf801a7f2d486a66be8169a003d1b6451d0b8b167b63068f` | `a9e6a0d4c33b1a54889794286777706512206dc418bb13509e84f500bf5acce5` |

### `handoff/solidworks/`

- **原件来源**：`wudahua/MCP_Solidworks_Mechdog@v0.30.1`（前 2 件）、`v0.31.0`（中间 2 件）及 `v0.35.0`（后 2 件 Profile `1.4.0` 原生零件包，SolidWorks 2024 SP4 `32.4.0` 原生构建并通过 `final_reload` 6 项全量基准采集与回环核验；经 `crosscad_export.tighten_ir_to_profile()` 导出并通过 `crosscad-ir@1.4.0 validate` 0 错误 0 缺口）

| 交接包 | `schema_version` | `model.ir.json` LF SHA-256 | `baseline.json` LF SHA-256 |
| --- | --- | --- | --- |
| [`sw_plate_with_hole_fillet`](solidworks/sw_plate_with_hole_fillet/) | `crosscad-ir/1.1` | `52b9caacbe6a3456029ccf4ad7eb85614ad098605e600e2dd2fefe52a70fbe25` | `8e27bc1f0038cfc69aab5d90afc9db3e9ce61e6edb3aa1780609099bc68e4026` |
| [`sw_stepped_block_with_var_fillet`](solidworks/sw_stepped_block_with_var_fillet/) | `crosscad-ir/1.2` | `7567588ed83eada2c2b6cf643bd77d9f061de9216b21935b88a7cdaafb33b933` | `48b773a7182b40a2e94cb38516baaea1682e73cefb8fdb2e89eeea1dc4ce15d3` |
| [`sw_revolved_flanged_shaft`](solidworks/sw_revolved_flanged_shaft/) | `crosscad-ir/1.1` | `fcd3719a00a27d25b13e97257e4737fb75bed5286a2c5b8fa073691b2cf82178` | `7518afc03fc7cf1d4452ac9dcafcbbc78db1840e1c40d2574bda3d8e36335688` |
| [`sw_bolt_circle_surface_cut_flange`](solidworks/sw_bolt_circle_surface_cut_flange/) | `crosscad-ir/1.2` | `54ebbb979039da92d3a38687c07746568290dbb13a3922e2f4db4fbdfa610bd1` | `b819a9282d5e5ab07a1753f00f7a3ae54dda997f590fc87f41ad364087d01cf1` |
| [`sw_threaded_manifold_plate_v14`](solidworks/sw_threaded_manifold_plate_v14/) | `crosscad-ir/1.4` | `21c87da71e4886c769b9563f2eaa8c914f189a2658426356fe9de8e431bf458d` | `caae887d3f1fcb191a4567ab2185bbb70b5db692a0ce592babd58026ca10ad5b` |
| [`sw_assoc_curved_bracket_v14`](solidworks/sw_assoc_curved_bracket_v14/) | `crosscad-ir/1.4` | `239c80b43971790a2317e58993cceab967d302dd2f0a0e6a79b8d730c07f1e6c` | `b5d21bf99a0e2c7fc327e50b3f1465dd33a0c9e1feff56f4c104307599a25f2e` |

#### 装配交接包（`crosscad-package/1`，纯 Layer 1）

- **原件来源**：`wudahua/MCP_Solidworks_Mechdog@v0.33.1`（SolidWorks 2024 SP4 `32.4.0` 双轮 `final_reload` 闭环验证：`v_rel=0.0`, `a_rel=0.0`, `cg_d=0.0`, `bb_d=0.0`；解析体积误差 `2.652e-12`；3 份 IR 均通过 `crosscad-ir@1.2.1 validate` 0 错误 0 缺口）

| 交接包 | 入口文件 | 入口 LF SHA-256 | `parts/` 子件 LF SHA-256 | `baseline.json` LF SHA-256 |
| --- | --- | --- | --- | --- |
| [`sw_flanged_bushing_assembly`](solidworks/sw_flanged_bushing_assembly/) | `assemblies/flanged_bushing.ir.json` | `839b94a7eab68d64ba7f29c7b9f635f6e00f369d5ec04639786077ded9467f52` | `housing_block`: `dc65a7a836adbb351d787379f6e84ade2f9433f58cf1323fc7fc1f1ac6b7dc54`<br>`stepped_pin`: `6e0553a58f332402ef12a6ee961d84ff7e0236d347eceabfa6f65cacdd103770` | `a82137f8ffb0e9fd97d9478e37ba83138f608f2cdc4b92b776045c49e0fd4c75` |
| [`sw_multi_mate_bracket_assembly`](solidworks/sw_multi_mate_bracket_assembly/) | `assemblies/multi_mate_bracket.ir.json` | `9f095accf48d293e00eedca8ab315c550c3dc3be87f48e5682c9c1d2a0977902` | `base_plate`: `200b0d99961bd2ed7d236201d99db89bab0f31d0ab8eaba48b402fd8e56152b1`<br>`spacer_block`: `00cd0402eadc487c01e973ff6660a839e8091c697157c990f172fd79fc2ddfb2`<br>`stop_block`: `714663e3f3cae24e3a625fda85b6954b719fb7c83fb0b1d7da6b8db9edb37c0c` | `eff464f78774913274914c36efb249dd8e6fd122b15b2ad0d7f082215261c032` |

### `handoff/creo/`

- **原件来源**：`wudahua/MCP_CREO_MechDog@v0.128.2`（前 2 件）及 `0.135.1`（commit `50dfd3b9`，后 2 件 Profile `1.4.0` 原生零件包）（Creo Parametric 10.0.0.0 原生构建并通过 `final_reload` 按密度 `1000 kg/m³` 采集 6/6 全指标、`inertia_product_sign="physics"`，独立 `final_reload` 自回放 6 项指标全 `0.0` `PASS_CORE_STRICT`；通过 `crosscad-ir@1.4.0 validate` 0 错误 0 缺口、`extensions_required` 为空，确保 CATIA / SolidWorks 直接回放）

| 交接包 | `schema_version` | `model.ir.json` LF SHA-256 | `baseline.json` LF SHA-256 |
| --- | --- | --- | --- |
| [`creo_plate_with_hole_fillet`](creo/creo_plate_with_hole_fillet/) | `crosscad-ir/1.1` | `d418ae88fb0598db2613579688c190c157e2aab65d72dc612dab30ae0ba9b09c` | `4d1a48ba96932e42c4675bf132c1402ab6f0dad4fd788b8e30c56daf968bfd78` |
| [`creo_revolved_flanged_shaft`](creo/creo_revolved_flanged_shaft/) | `crosscad-ir/1.2` | `5e7dd59ab4f8281bb429b296d76aff3ddb668e982e2bebccddbb5a2847203ed2` | `0ad96ffa0bfe71a1d8e2259550bc15149ffe6a61dd4c8524b3eb932146942860` |
| [`creo_threaded_manifold_block_v14`](creo/creo_threaded_manifold_block_v14/) | `crosscad-ir/1.4` | `e449c1195aa7284add1d5b628d87b82ae9a02699486b232c9acc771849b8d3f6` | `18d0070d5a43c1477f03a8cdf4a1484ac69f5bc0fd90ba7b0b7fa36497c35dbc` |
| [`creo_assoc_curved_mount_v14`](creo/creo_assoc_curved_mount_v14/) | `crosscad-ir/1.4` | `7dc2deaca6b1a7a6f4f658df41c1d30c9d2f283427a6045c1db9037e13600b3d` | `7f7acdd369c1b95cedcb1d3360e8e01f2b28af5cd857767060fe42d93d736e4f` |

#### 装配交接包（纯 Layer 1）

[`creo_stepped_bushing_assembly`](creo/creo_stepped_bushing_assembly/) 来自 [MCP_CREO_MechDog@v0.128.6](https://github.com/wudahua/MCP_CREO_MechDog/releases/tag/v0.128.6)。Creo 10 保存重载后导出 `crosscad-ir/1.2`，底座固定，台阶销与孔同轴，法兰底面贴合底座顶面。按 1000 kg/m³ 采集 SI 基准，表面积为两件之和，接触面分别计入。

| 文件 | LF SHA-256 |
| --- | --- |
| [assemblies/stepped_bushing.ir.json](creo/creo_stepped_bushing_assembly/assemblies/stepped_bushing.ir.json) | `d712e13504403c6cfa655e29c5f9b7fe113af1210ae7805a5fb984142e9f7f6a` |
| [parts/mount_block.ir.json](creo/creo_stepped_bushing_assembly/parts/mount_block.ir.json) | `e626b8cf7315d5f1ed74a3ce8346c45cf1c72a592baf9536a778cb2fbe7abf4e` |
| [parts/collared_pin.ir.json](creo/creo_stepped_bushing_assembly/parts/collared_pin.ir.json) | `94f13eb91f19445feacc2d4deafcb9c63e6e2bf9fd85d8cc40b6dd277f9d0eee` |
| [baseline.json](creo/creo_stepped_bushing_assembly/baseline.json) | `8c3ad517e1d9de2362dbe359cd986d7352fdf8c24fd664b6019cbbb8f6d55e4d` |

### `handoff/freecad/`

- **原件来源**：`wudahua/MCP_FreeCAD_MechDog` `0.1.35`（FreeCAD `26.3.0` / OCCT `8.0.2` 原生构建并通过双轮 `final_reload` 按密度 `1000 kg/m³` 采集 6/6 全指标、`inertia_product_sign="physics"`，独立 `final_reload` 自回放 6 项指标全 `PASS_CORE_STRICT`；通过 `crosscad-ir@1.4.1 validate` 0 错误 0 缺口、`extensions_required` 为空）

| 交接包 | `schema_version` | `model.ir.json` LF SHA-256 | `baseline.json` LF SHA-256 |
| --- | --- | --- | --- |
| [`freecad_threaded_flange_block_v14`](freecad/freecad_threaded_flange_block_v14/) | `crosscad-ir/1.4` | `6218a7966254934816e5f880c8150bd01652b55dee34a017decfc961d9c0c4df` | `b903fbeaf80b75324daea82e3633d92d6025b1e9cdc82825460afe6e3af22cb8` |
| [`freecad_assoc_curved_bracket_v14`](freecad/freecad_assoc_curved_bracket_v14/) | `crosscad-ir/1.4` | `18c5e4394899524077b58c647d244ebde7e78968bcd4053a8ecde84ef0a63800` | `4e0ea4448ce7cd362801cde48ff45c6ab051f6a8089520b11c79ab2662855e1b` |

## MIT Clean-Room 边界与冻结约束

1. **纯数据声明隔离**：本目录仅存放只读声明式 `crosscad-package/1` 测试数据包（JSON 特征图、清单与 SI 几何基准），**严禁**包含任何 CAD 执行编译器、COM/Toolkit 胶水代码或 AGPL-3.0 实现源码。
2. **不影响已冻结的 L0 夹具集**：本目录归档的外部交接包**不计入**已冻结的 `conformance/manifest.json` L0 夹具集（38 个），也不改动 `profiles/*.json` 与 `schema/*.json`。
3. **只读核验**：每份 `handoff/**/model.ir.json` 必须通过 `crosscad-ir validate` 离线强校验；若 `evidence/` 中的 `crosscad-evidence/1` 记录引用了本目录文件，其 `fixture_sha256` 与 `baseline_sha256` 必须与对应文件的 LF 归一化 SHA-256 严格一致。
