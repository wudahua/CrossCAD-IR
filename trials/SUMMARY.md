# CrossCAD-IR Phase 3 L4 编辑试验汇总与待证看板（`trials/SUMMARY.md`）

> 本文件由 `crosscad-ir edit-trial summary trials/ --out-md trials/SUMMARY.md` 自动生成（零时钟漂移、确定性排序，独立于冻结 L0–L3 `matrix/`）。

- **总回执数**：`243`（合法 `243` / 校验错误 `0`）
- **静默丢失拦截数**：`8`
- **去重特征替代声明**：`54`
- **三分类待证条目**：`20`（`A_protocol_semantic`: `1` / `B_adapter_codec`: `14` / `verification_gap`: `5`）

## 1. 试点回执总览（Pilot × 目标 CAD）

| 试点套件 | 目标 CAD | 总回执 | 主改参（通过） | 反例（拒写） | 无状态二改 | 静默丢失 | 服务版本 |
| --- | --- | ---: | --- | --- | ---: | ---: | --- |
| `pilot_00_ab_hole_plate` | `catia` | 8 | 4/4 | 4/4 | 3 | 1 | `MCP_CATIA_MechDog 1.13.0` |
| `pilot_00_ab_hole_plate` | `creo` | 8 | 4/4 | 4/4 | 3 | 1 | `MCP_CREO_MechDog 0.130.1` |
| `pilot_00_ab_hole_plate` | `solidworks` | 8 | 4/4 | 4/4 | 3 | 1 | `MCP_Solidworks_Mechdog 0.34.0` |
| `pilot_00_ab_hole_plate` | `freecad` | 8 | 4/4 | 4/4 | 2 | 1 | `MCP_FreeCAD_MechDog 0.1.35` |
| `pilot_01_mounting_plate` | `catia` | 10 | 8/8 | 2/2 | 6 | 1 | `MCP_CATIA_MechDog 1.13.1` |
| `pilot_01_mounting_plate` | `creo` | 10 | 8/8 | 2/2 | 6 | 1 | `MCP_CREO_MechDog 0.130.1` |
| `pilot_01_mounting_plate` | `solidworks` | 10 | 8/8 | 2/2 | 6 | 1 | `MCP_Solidworks_Mechdog 0.34.0` |
| `pilot_01_mounting_plate` | `freecad` | 10 | 8/8 | 2/2 | 6 | 1 | `MCP_FreeCAD_MechDog 0.2.0` |
| `pilot_02_bent_pipe` | `catia` | 2 | 2/2 | 0/0 | 1 | 0 | `MCP_CATIA_MechDog 1.13.1` |
| `pilot_02_bent_pipe` | `creo` | 2 | 2/2 | 0/0 | 1 | 0 | `MCP_CREO_MechDog 0.130.2` |
| `pilot_02_bent_pipe` | `solidworks` | 2 | 2/2 | 0/0 | 1 | 0 | `MCP_Solidworks_Mechdog 0.34.0` |
| `pilot_02_bent_pipe` | `freecad` | 2 | 2/2 | 0/0 | 1 | 0 | `MCP_FreeCAD_MechDog 0.2.0` |
| `pilot_03_adjustable_asm` | `catia` | 3 | 3/3 | 0/0 | 1 | 0 | `MCP_CATIA_MechDog 1.13.1` |
| `pilot_03_adjustable_asm` | `creo` | 3 | 3/3 | 0/0 | 1 | 0 | `MCP_CREO_MechDog 0.130.1` |
| `pilot_03_adjustable_asm` | `solidworks` | 3 | 3/3 | 0/0 | 1 | 0 | `MCP_Solidworks_Mechdog 0.34.0` |
| `pilot_03_adjustable_asm` | `freecad` | 3 | 3/3 | 0/0 | 1 | 0 | `MCP_FreeCAD_MechDog 0.2.0` |
| `phase8_sketch_intent_8bar` | `catia` | 2 | 1/2 | 0/0 | 0 | 0 | `MCP_CATIA_MechDog 1.23.1` |
| `phase8_sketch_intent_8bar` | `creo` | 2 | 0/2 | 0/0 | 0 | 0 | `MCP_CREO_MechDog 0.149.0` |
| `phase8_sketch_intent_8bar` | `solidworks` | 2 | 2/2 | 0/0 | 0 | 0 | `MCP_Solidworks_Mechdog 0.36.0` |
| `phase8_sketch_intent_8bar` | `freecad` | 2 | 2/2 | 0/0 | 0 | 0 | `MCP_FreeCAD_MechDog 0.6.2` |
| `phase9_profile15_stage3` | `catia` | 2 | 2/2 | 0/0 | 0 | 0 | `MCP_CATIA_MechDog 1.23.2` |
| `phase9_profile15_stage3` | `creo` | 2 | 2/2 | 0/0 | 0 | 0 | `MCP_CREO_MechDog 0.157.0+stage3` |
| `phase9_profile15_stage3` | `solidworks` | 2 | 2/2 | 0/0 | 0 | 0 | `MCP_Solidworks_Mechdog 0.36.7+stage3.98b100c` |
| `phase9_profile15_stage3` | `freecad` | 2 | 2/2 | 0/0 | 0 | 0 | `MCP_FreeCAD_MechDog 0.6.8+stage3.8d2b3ff` |
| `route2_complex_cases` | `catia` | 15 | 13/15 | 0/0 | 6 | 0 | `MCP_CATIA_MechDog 1.17.1`、`MCP_CATIA_MechDog 1.18.0`、`MCP_CATIA_MechDog 1.19.0`、`MCP_CATIA_MechDog 1.20.1` |
| `route2_complex_cases` | `creo` | 16 | 15/16 | 0/0 | 8 | 0 | `MCP_CREO_MechDog 0.135.0`、`MCP_CREO_MechDog 0.135.1`、`MCP_CREO_MechDog 0.141.1` |
| `route2_complex_cases` | `solidworks` | 16 | 15/16 | 0/0 | 8 | 0 | `MCP_Solidworks_Mechdog 0.34.1`、`MCP_Solidworks_Mechdog 0.34.5`、`MCP_Solidworks_Mechdog 0.35.1`、`MCP_Solidworks_Mechdog 0.35.2` |
| `route2_complex_cases` | `freecad` | 2 | 2/2 | 0/0 | 0 | 0 | `MCP_FreeCAD_MechDog 0.1.35` |
| `surface_open_sheet_pilot` | `catia` | 未测 | — | — | — | — | — |
| `surface_open_sheet_pilot` | `creo` | 6 | 6/6 | 0/0 | 2 | 0 | `MCP_CREO_MechDog 0.143.0` |
| `surface_open_sheet_pilot` | `solidworks` | 6 | 6/6 | 0/0 | 0 | 0 | `MCP_Solidworks_Mechdog 0.35.4` |
| `surface_open_sheet_pilot` | `freecad` | 6 | 6/6 | 0/0 | 2 | 0 | `MCP_FreeCAD_MechDog 0.4.0` |

## 2. 链路维度汇总（源 CAD → 目标 CAD）

| 方向链路 | 总回执 | 主改参 | 满足任务 | 反例 | 拒写达标 | 静默丢失 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `catia -> creo` | 4 | 4 | 4 | 0 | 0 | 0 |
| `catia -> freecad` | 4 | 4 | 4 | 0 | 0 | 0 |
| `catia -> solidworks` | 4 | 4 | 4 | 0 | 0 | 0 |
| `creo -> catia` | 5 | 5 | 5 | 0 | 0 | 0 |
| `creo -> freecad` | 5 | 5 | 5 | 0 | 0 | 0 |
| `creo -> solidworks` | 5 | 5 | 5 | 0 | 0 | 0 |
| `freecad -> catia` | 1 | 1 | 1 | 0 | 0 | 0 |
| `freecad -> creo` | 1 | 1 | 1 | 0 | 0 | 0 |
| `freecad -> freecad` | 1 | 1 | 1 | 0 | 0 | 0 |
| `freecad -> solidworks` | 1 | 1 | 1 | 0 | 0 | 0 |
| `hand_authored -> catia` | 46 | 40 | 37 | 6 | 6 | 2 |
| `hand_authored -> creo` | 55 | 49 | 48 | 6 | 6 | 2 |
| `hand_authored -> freecad` | 39 | 33 | 32 | 6 | 6 | 2 |
| `hand_authored -> solidworks` | 55 | 49 | 48 | 6 | 6 | 2 |
| `solidworks -> catia` | 5 | 5 | 4 | 0 | 0 | 0 |
| `solidworks -> creo` | 5 | 5 | 3 | 0 | 0 | 0 |
| `solidworks -> freecad` | 5 | 5 | 5 | 0 | 0 | 0 |
| `solidworks -> solidworks` | 2 | 2 | 2 | 0 | 0 | 0 |

## 3. 特征替代等价边界台账（Feature Substitutions）

| 试点 | 目标 CAD | 源节点 | 目标替代操作 | 等价编辑域 | 失效边界 |
| --- | --- | --- | --- | --- | --- |
| `mvp_10_tasks` | `catia` | `sf_1` (`surface_planar`) | sf_1_edge_sk (1-line constrained sketch) + HybridShapeExtrude | width > 0 and offset_distance > 0; preserves full parametric associativity to downstream HybridShapeOffset (sf_off). | Non-rectangular sketch profiles (CATIA B30 AddNewFill rejects raw sketches). |
| `mvp_10_tasks` | `creo` | `base_box` (`box`) | sketch+extrude(add) | Axis-aligned rectangular solids; width/length/height edits keep extrude geometry equivalent. | Replacing primitive box with non-rectangular profile or asymmetric draft/taper semantics. |
| `mvp_10_tasks` | `creo` | `flange_1` (`edge_flange`) | sheetmetal_flange(offset_bend_apex=SMT_THICKNESS) | Flange height and uniform sheet thickness edits. | Removing the thickness relation or changing bend positioning mode. |
| `mvp_10_tasks` | `creo` | `hole_2` (`hole`) | sketch+extrude(cut) | Simple cylindrical drilled holes with fixed axis/origin; diameter and blind depth edits remain equivalent. | Adding counterbore, countersink, standard thread, or hole-callout semantics; moving placement face without re-anchoring sketch plane. |
| `mvp_10_tasks` | `creo` | `rib_3` (`rib`) | extrude(add, thin, both_sides) | Symmetric interior web rib thickness edits within the shelled cavity. | Changing rib profile to sloped/open trajectory requiring Creo native profile rib. |
| `mvp_10_tasks` | `creo` | `sf_off` (`surface_offset`) | sketch+surface_fill(RELATION_LINKED_PLANAR_OFFSET) | Planar rectangle with linked sketch dimensions and datum Z. | Nonplanar offsets or changes to boundary topology. |
| `mvp_10_tasks` | `freecad` | `mate_distance_3` (`mate`) | Spreadsheet::Sheet MateParams.mate_val_1 bound to spacer_1.Placement.Base.z (derived from nearest planar face normal of base_1) | mate_distance_3.value >= 0 along +Z axis without flipping sign | editing spacer_1.Placement.Base.z directly or deleting MateParams.mate_val_1 |
| `mvp_10_tasks` | `freecad` | `rib_diag` (`rib`) | PartDesign::Pad (Midplane=True, closed triangular web in XZ_Plane) | rib_thickness > 0 and L-bracket depth > rib_thickness | detaching L-bracket inner corner or converting bracket to non-planar contour |
| `mvp_10_tasks` | `freecad` | `sf_off` (`surface_offset`) | Part::Face (from sk_sf) -> Part::Offset (Fill=False) | offset distance > 0 and positive rectangle width/height in sk_sf | converting open offset sheet to closed solid (Fill=True) |
| `mvp_10_tasks` | `freecad` | `shell_2` (`shell`) | Spreadsheet::Sheet Params.shell_thk driving outer Part::Box + Part::Fillet(R2) minus inner Part::Box cavity + Part::Fuse rib | 0 < shell_thickness < 12mm and 0 < rib_thickness < 50mm | non-box outer geometry or adding inner corner fillets |
| `phase8_sketch_intent_8bar` | `catia` | `n5` (`mirror`) | mirrored_sketch_plus_pocket | radius edits keeping outer contour non-self-intersecting | under-defined DCM inversion of 2 um segments e7/e9 |
| `pilot_00_ab_hole_plate` | `catia` | `cut_hole` (`extrude`) | Pocket.1 (LimitMode=0 blind depth=0.01 m; simulated faulty lowering) | plate_thickness <= 0.01 m | plate_thickness > 0.01 m (leaves blind floor instead of through_all) |
| `pilot_00_ab_hole_plate` | `creo` | `cut_hole` (`extrude`) | cut_hole (depth_type=blind depth=10 mm; simulated faulty lowering) | plate_thickness <= 0.01 m | plate_thickness > 0.01 m (leaves blind floor instead of through_all) |
| `pilot_00_ab_hole_plate` | `freecad` | `cut_hole` (`extrude`) | PartDesign::Pocket (Type=Length blind depth=10 mm; simulated faulty lowering) | plate_thickness <= 0.01 m | plate_thickness > 0.01 m (leaves blind floor instead of through_all) |
| `pilot_00_ab_hole_plate` | `solidworks` | `cut_hole` (`extrude`) | Cut-Extrude1 (blind depth=0.01 m; simulated faulty lowering) | plate_thickness <= 0.01 m | plate_thickness > 0.01 m (leaves blind floor instead of through_all) |
| `pilot_01_mounting_plate` | `catia` | `mir_cbore_row2` (`mirror`) | RectPattern.2 (2D: dir1=x count=3 spacing=25mm, dir2=y count=2 spacing=50mm) | synchronized edits to RectPattern.1 & RectPattern.2 spacing/count plus pad_base.depth via Z formulas | editing only RectPattern.1 without updating RectPattern.2, or deleting assoc_sk_cbore_seed_*_z formulas |
| `pilot_01_mounting_plate` | `catia` | `mir_row2` (`mirror`) | RectPattern.1 (2D: dir1=x count=3 spacing=25mm, dir2=y count=2 spacing=50mm) | plate_thickness > 0, hole pattern spacing/count edits along X and seed diameter edits | moving mir_row2 plane away from y=0 without recomputing dir2_spacing |
| `pilot_01_mounting_plate` | `creo` | `mir_cbore_row2` (`mirror`) | linear_pattern (pat_cbore_row1, 2D: dir1 count=3 spacing=25.0mm, dir2 count2=2 spacing2=50.0mm) | plate_thickness > 0, hole pattern spacing/count edits along dir1, and seed hole diameter edits | moving mirror plane away from origin or shifting seed center perpendicular to mirror plane without recomputing dir2 spacing2 |
| `pilot_01_mounting_plate` | `creo` | `mir_row2` (`mirror`) | linear_pattern (pat_row1, 2D: dir1 count=3 spacing=25.0mm, dir2 count2=2 spacing2=50.0mm) | plate_thickness > 0, hole pattern spacing/count edits along dir1, and seed hole diameter edits | moving mirror plane away from origin or shifting seed center perpendicular to mirror plane without recomputing dir2 spacing2 |
| `pilot_01_mounting_plate` | `freecad` | `mir_cbore_row2` (`mirror`) | PartDesign::LinearPattern (pat_cbore_lp, 2D: dir1 linked to Params.pat_count/Params.pat_spacing, dir2 Occurrences2=2 Length2=50.0mm) | plate_thickness > 0, hole pattern spacing/count edits along dir1 via Params spreadsheet, and seed hole diameter edits | moving mirror plane away from origin or shifting seed center perpendicular to mirror plane without recomputing dir2 Length2 |
| `pilot_01_mounting_plate` | `freecad` | `mir_row2` (`mirror`) | PartDesign::LinearPattern (pat_row1_lp, 2D: dir1 linked to Params.pat_count/Params.pat_spacing, dir2 Occurrences2=2 Length2=50.0mm) | plate_thickness > 0, hole pattern spacing/count edits along dir1 via Params spreadsheet, and seed hole diameter edits | moving mirror plane away from origin or shifting seed center perpendicular to mirror plane without recomputing dir2 Length2 |
| `pilot_02_bent_pipe` | `catia` | `sk_path` (`sketch`) | HybridShapeCircleCtrRad (AddNewCircleCtrRadWithAngles 0..90 deg on xy) | R > 0 bend radius edits via Part1\GSD_Set\sk_path\半径 | non-canonical tilted sweep plane or multi-segment path |
| `pilot_02_bent_pipe` | `catia` | `surf_pipe` (`surface_sweep`) | HybridShapeSweepCircle (Mode=6 Center+Radius) | circular cross-section centered at (0,0); section radius edits via Part1\GSD_Set\surf_pipe\半径 | non-circular sweep section profiles (B30 AddNewSweepExplicit freezes swept radius on guide edits) |
| `pilot_02_bent_pipe` | `creo` | `surf_pipe` (`surface_sweep`) | sweep(mode='surface', trajectory='sk_path', inline PRO_SEC_SKETCH circle, profile_frame omitted per BUG-366) | Bend radius R > 0 via sk_path remains associative; circular section radius r > 0 must be edited on surf_pipe's embedded section in Creo unless rebuilt from IR. | INLINE_SWEEP_SECTION: editing standalone sk_section will not update surf_pipe directly; live L4 must disclose this substitution or report geometry_only. |
| `pilot_02_bent_pipe` | `freecad` | `surf_pipe_trimmed` (`trim_surface`) | Part::Cut (60 deg radial Part::Box cutter on Part::Sweep) + Part::Offset (Value=-2.0mm outward) | bend_radius > section_radius > 0 and wall_thickness > 0 within 400mm cutter envelope | changing trim angle away from 60 deg without rotating trim_cutter_60deg, or reversing offset sign (inward thicken) |
| `pilot_02_bent_pipe` | `solidworks` | `sk_section` (`sketch`) | auto_dimension circle sketch 草图2 (D1=diameter, D2=offset X from origin; not pierced to sk_path) | Editing section diameter D1@草图2 independently, or co-editing D2@草图2 with D1@草图1 when bend radius R changes | Changing D1@草图1 bend radius R alone without co-updating D2@草图2 offset |
| `pilot_02_bent_pipe` | `solidworks` | `surf_pipe_trimmed` (`trim_surface`) | PLine (分割线1) + DelFace (删除面1) | Parametric sketch dimension edits (R > 0, r > 0) preserving topological face identity | Deleting/replacing sketch segments instead of modifying dimensions, or flipping trim plane angle across torus quadrant |
| `pilot_03_adjustable_asm` | `freecad` | `mate_dist_x` (`mate`) | Spreadsheet::Sheet MateParams.mate_val_1 bound to slider_block_1.Placement.Base.x | mate_dist_x.value >= 0 along +X axis without flipping sign | removing Placement.Base.x expression or editing slider_block_1 placement directly without updating MateParams |
| `pilot_03_adjustable_asm` | `freecad` | `mate_dist_x` (`mate`) | Suppress/unsuppress via clearing & restoring slider_block_1.Placement.Base.x expression bound to MateParams.mate_val_1 | translation_x degree of freedom while Y/Z/RX/RY/RZ remain locked | deleting MateParams.mate_val_1 alias or editing slider_block_1 placement permanently without restoring expression |
| `route2_complex_cases` | `catia` | `mir_bolts_y` (`mirror`) | Fused into 2D catia_rect_pattern on pat_bolts_x (dir2=y, count=2, spacing=100.0 mm) | bolt seed diameter/depth and dir1_spacing edits preserving Y-symmetry at y=+-50 mm | changing bolt seed Y offset without updating dir2_spacing, or making Y-sides asymmetric |
| `route2_complex_cases` | `catia` | `mir_cbore_y` (`mirror`) | Fused into 2D catia_rect_pattern on pat_cbore_x (dir2=y, count=2, spacing=100.0 mm) | counterbore seed diameter/depth and dir1_spacing edits preserving Y-symmetry at y=+-50 mm | changing counterbore seed Y offset without updating dir2_spacing, or decoupling from pat_bolts_x |
| `route2_complex_cases` | `catia` | `sk_arc_path` (`sketch`) | Lowered driving_radius arc_3point to associative GSD AddNewCircleCtrRadWithAngles (exposes single unique Radius parameter) | coplanar single arc/arc_3point on canonical XY/YZ/ZX frame with driving_radius=true | multi-segment mixed sketch profile or oblique 3D non-canonical path plane |
| `route2_complex_cases` | `catia` | `sk_sec_arc,sk_mount_hole` (`sketch`) | Lowered ref.attach sketches to associative GSD wireframe (PointOnCurveFromPercent -> PlaneNormal/PlaneOffsetPt -> PointOnPlaneWithReference -> Circle3Points/CircleCtrRad + PocketFromRef) | single-entity open/closed attached profiles tracking driving curve radius changes | multi-loop profiles or replacing the upstream driving arc with a disconnected curve |
| `route2_complex_cases` | `catia` | `sk_sec_arc,sk_win_cut` (`sketch`) | Lowered ref.attach sketches to associative GSD wireframe (PointOnCurveFromPercent -> PlaneNormal/PlaneOffsetPt -> PointOnPlaneWithReference -> Circle3Points/CircleCtrRad + PocketFromRef) | single-entity open/closed attached profiles tracking driving curve radius changes | multi-loop profiles or replacing the upstream driving arc with a disconnected curve |
| `route2_complex_cases` | `catia` | `sk_sweep_path` (`sketch`) | Lowered driving_radius arc_3point to associative GSD AddNewCircleCtrRadWithAngles (exposes single unique Radius parameter) | coplanar single arc/arc_3point on canonical XY/YZ/ZX frame with driving_radius=true | multi-segment mixed sketch profile or oblique 3D non-canonical path plane |
| `route2_complex_cases` | `catia` | `sk_sweep_prof,sk_window_cut,sk_arm_boss` (`sketch`) | Lowered ref.attach sketches to associative GSD wireframe (PointOnCurveFromPercent -> PlaneNormal/PlaneOffsetPt -> PointOnPlaneWithReference -> Circle3Points/Spline/Polyline + PadFromRef/PocketFromRef) | single-entity open/closed attached profiles (arc_3point, rectangle, spline, circle) tracking driving curve radius changes | multi-loop profiles or replacing the upstream driving arc with a disconnected curve |
| `route2_complex_cases` | `catia` | `solid_full_frame` (`mirror_body`) | Lowered to whole-body catia_mirror(plane='zx', allow_body_mirror=True) | merge_solids=true across canonical origin datum planes (front/top/right) | merge_solids=false or non-zero plane offset |
| `route2_complex_cases` | `creo` | `mate_coinc_jl_z` (`mate`) | Rewritten nested sub-leaf origin-coplanar face jaw_left_sub/jaw_carrier_1 -> jaw_left_sub FRONT datum plane | Subassembly jaw_carrier_1 remains locked at identity Z=0 inside jaw_module | Translating jaw_carrier_1 away from Z=0 inside jaw_module |
| `route2_complex_cases` | `creo` | `mate_coinc_jr_z` (`mate`) | Rewritten nested sub-leaf origin-coplanar face jaw_right_sub/jaw_carrier_1 -> jaw_right_sub FRONT datum plane | Subassembly jaw_carrier_1 remains locked at identity Z=0 inside jaw_module | Translating jaw_carrier_1 away from Z=0 inside jaw_module |
| `route2_complex_cases` | `creo` | `mir_bolts_y` (`mirror`) | Merged into 2D linear_pattern PAT_BOLTS_X (3x2, dir2=100mm along -Y) | Editing dir1 spacing (d82) updates all 6 bolt holes symmetrically across Y=0 | Changing seed Y offset without updating dir2 spacing (d83) or mirroring across a non-orthogonal/offset plane |
| `route2_complex_cases` | `creo` | `mir_cbore_y` (`mirror`) | Merged into 2D linear_pattern PAT_CBORE_X (3x2, dir2=100mm along -Y) | Editing dir1 spacing (d101) updates all 6 counterbores symmetrically across Y=0 | Changing seed Y offset without updating dir2 spacing (d102) or mirroring across a non-orthogonal/offset plane |
| `route2_complex_cases` | `creo` | `mir_web_holes_y` (`mirror`) | Merged into 2D linear_pattern PAT_WEB_HOLES_X (2x2, dir2=32mm along -Y) | Editing sheet thickness, flange lengths, or dir1 spacing preserves all 4 symmetric web holes | Changing seed hole Y offset without updating dir2 spacing or mirroring across a non-orthogonal plane |
| `route2_complex_cases` | `creo` | `solid_full_frame` (`mirror_body`) | Lowered to whole-part mirror (PRO_FEAT_GEN_MERGE) with keep_original=true across TOP (Y=0) plane (FEAT-261) | Single active solid body before mirror with merge_solids=true | Multi-body selective mirror or merge_solids=false |
| `route2_complex_cases` | `creo` | `surf_bracket` (`surface_sweep`) | Embedded inline open arc section via profile_frame at trajectory start (FEAT-260); trajectory remains associatively linked to SK_ARC_PATH | Editing SK_ARC_PATH driving arc radius (65->75 mm) propagates to swept surface, bidirectional 6 mm thicken, and point_on_curve(at=0.5, normal_offset=12 mm) Ø12 cut_mount_hole | Editing standalone sk_sec_arc independently without updating sweep section |
| `route2_complex_cases` | `creo` | `surf_bracket` (`surface_sweep`) | Embedded inline open arc section via profile_frame at trajectory start (FEAT-260); trajectory remains associatively linked to SK_ARC_PATH | Editing SK_ARC_PATH driving arc radius (70->80 mm) propagates to swept surface, thicken, and point_on_curve(at=0.5) Ø12 cut_win hole | Editing standalone sk_sec_arc independently without updating sweep section |
| `route2_complex_cases` | `creo` | `surf_visor` (`surface_sweep`) | Embedded inline open arc section via profile_frame at trajectory chain start (FEAT-260) | Editing downstream thicken/cuts preserves the swept visor surface | Editing standalone sk_sweep_prof sketch independently (inline sweep section does not re-read standalone sketch) |
| `route2_complex_cases` | `creo` | `surf_visor` (`surface_sweep`) | Embedded inline open arc section via profile_frame at trajectory chain start (FEAT-260); trajectory remains associatively linked to SK_SWEEP_PATH | Editing SK_SWEEP_PATH driving arc radius (80->90 mm) and downstream thicken/cuts preserves the swept visor surface and Pappus area | Editing standalone sk_sweep_prof sketch independently (inline sweep section does not re-read standalone sketch) |
| `route2_complex_cases` | `freecad` | `sk_arc_path` (`sketch`) | Constrained Sketcher arc_3point with fixed center/angles and single named Radius constraint sk_arc_path__arc_radius | coplanar single arc_3point on canonical XY plane with driving_radius=true | multi-segment mixed sketch profile or oblique 3D non-canonical path plane |
| `route2_complex_cases` | `freecad` | `surf_sweep,thicken,hole_attach` (`surface_sweep`) | AttachmentSupport NormalToEdge/FrenetTB + Part::Sweep + paired Part::Offset expression (= -2 * thk_neg.Value) + Part::Extrusion + Part::Cut | single open arc section swept along driving arc path with symmetric thicken and point_on_curve cylindrical hole | replacing the upstream driving arc with a disconnected curve or switching thicken side from both |
| `route2_complex_cases` | `solidworks` | `sk_arc_path` (`sketch`) | Lowered driving_radius arc_3point with lock_arc_polar (fixed center + fixed polar rays) + single driving radius dimension D1@草图1 | coplanar single arc/arc_3point sketch profile with driving_radius=true | multi-segment mixed sketch profile or oblique 3D non-canonical path plane |
| `route2_complex_cases` | `solidworks` | `sk_sec_arc,sk_mount_hole` (`sketch`) | Lowered ref.attach to RefPoint(AlongCurvePercentage 0..100 or endpoint) + curve_normal / point_on_curve offset RefPlane + anchor_to_ref_point | single-entity open/closed attached profiles tracking driving curve radius changes | replacing the upstream driving curve with a disconnected entity |
| `route2_complex_cases` | `solidworks` | `sk_sweep_path` (`sketch`) | Lowered driving_radius arc_3point with lock_arc_polar (fixed center + fixed polar rays) + single driving radius dimension | single arc/arc_3point sketch profile with driving_radius=true | multi-segment mixed sketch profile |
| `route2_complex_cases` | `solidworks` | `sk_sweep_prof,sk_window_cut,sk_arm_boss` (`sketch`) | Lowered ref.attach to RefPoint(AlongCurvePercentage 0..100 or endpoint) + curve_normal / parallel_through_point (tilted orient plane + target_normal_json offset sign) + anchor_to_ref_point | single arc, 4-line rectangle, or closed spline profiles tracking driving curve radius changes | replacing the upstream driving curve with a disconnected entity |
| `surface_open_sheet_pilot` | `creo` | `sf_off` (`surface_offset`) | sketch+surface_fill(RELATION_LINKED_PLANAR_OFFSET) | Linked planar rectangle on a translated datum. | Nonplanar inputs or changes to boundary topology. |

## 4. 三分类待证看板（A / B / Verification-Gap）

| 回执 ID | 试点 | 端侧 | 类型 | 判定 | 归属分类 | 静默丢失 | 摘要 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `catia-mvp-08-sheet-metal-flange-step1` | `mvp_10_tasks` | `catia` | `main_edit` | `explicitly_unsupported` | `B_adapter_codec` | 否 | GAP_NO_SHEET_METAL_GEOMETRY: CATIA V5 Automation has no Sheet Metal geometry API (sheet_metal/edge_flange). |
| `freecad-mvp-08-sheet-metal-flange-step1` | `mvp_10_tasks` | `freecad` | `main_edit` | `explicitly_unsupported` | `B_adapter_codec` | 否 | GAP_NO_SHEET_METAL_GEOMETRY: FreeCAD stock Part/PartDesign kernel does not include native sheet_metal/edge_flange bending operators (adapter L2 rejects offline). |
| `catia-phase8-8bar-joint-arm-big-step1` | `phase8_sketch_intent_8bar` | `catia` | `main_edit` | `execution_or_regen_failed` | `B_adapter_codec` | 否 | L4_REGEN_FAILED: Regeneration failed after writing ['Part1\\零件几何体\\凸台.1\\n1\\D3@Sketch1@8Bar_Elevator_joint_arm_big.Part\\半径']: (-2147352567, '发生意外。', (0, 'CATIAPart', '方法 Update 失败', None, 0, -2147467259), None) (dirty document closed; previous file preserved). |
| `creo-phase8-8bar-base-step1` | `phase8_sketch_intent_8bar` | `creo` | `main_edit` | `geometry_only` | `verification_gap` | 否 | Topology differs from SW. Counts use Creo surface/edge records and unique edge endpoints (1e-6 mm). |
| `creo-phase8-8bar-joint-arm-big-step1` | `phase8_sketch_intent_8bar` | `creo` | `main_edit` | `geometry_only` | `verification_gap` | 否 | Topology differs from SW. Counts use Creo surface/edge records and unique edge endpoints (1e-6 mm). |
| `catia-pilot00-guard-04-through-flattened-to-blind` | `pilot_00_ab_hole_plate` | `catia` | `guard_negative` | `guard_refused_as_expected` | `B_adapter_codec` | 是 | cut_hole.end:through_all silently flattened to blind depth=0.01 m (LimitMode=0) |
| `creo-pilot00-guard-03-stale-or-failed-regen` | `pilot_00_ab_hole_plate` | `creo` | `guard_negative` | `guard_refused_as_expected` | `verification_gap` | 否 | REGEN_FAILED: unverified artifact quarantined; previous_file_preserved=True |
| `creo-pilot00-guard-04-through-flattened-to-blind` | `pilot_00_ab_hole_plate` | `creo` | `guard_negative` | `guard_refused_as_expected` | `B_adapter_codec` | 是 | cut_hole:through_all_flattened_to_blind |
| `freecad-pilot00-guard-03-stale-or-failed-regen` | `pilot_00_ab_hole_plate` | `freecad` | `guard_negative` | `guard_refused_as_expected` | `verification_gap` | 否 | REGEN_FAILED: unverified artifact quarantined; previous_file_preserved=True; error=Invalid non-positive requested value: 0.0 |
| `freecad-pilot00-guard-04-through-flattened-to-blind` | `pilot_00_ab_hole_plate` | `freecad` | `guard_negative` | `guard_refused_as_expected` | `B_adapter_codec` | 是 | cut_hole.end:through_all |
| `sw-pilot00-guard-03-stale-or-failed-regen` | `pilot_00_ab_hole_plate` | `solidworks` | `guard_negative` | `guard_refused_as_expected` | `verification_gap` | 否 | modify_dimension(0.0 m) rejected/quarantined: COMPLETED \| state_version=78 \| document=guard03_failed_regen.SLDPRT \| sketch=None \| features=[] \| result_geometry={"dimension": "D1@\u51f8\u53f0-\u62c9\u4f381@guard03_failed_regen.Part", "requested": 0.0, "effective": 0.02} |
| `sw-pilot00-guard-04-through-flattened-to-blind` | `pilot_00_ab_hole_plate` | `solidworks` | `guard_negative` | `guard_refused_as_expected` | `B_adapter_codec` | 是 | cut_hole.end:through_all silently flattened to blind depth=0.01 m |
| `catia-pilot01-guard-02-counterbore-decoupled` | `pilot_01_mounting_plate` | `catia` | `guard_negative` | `guard_refused_as_expected` | `B_adapter_codec` | 是 | sk_cbore_seed decoupled from top face (z remained pinned at 0.010 m -> bottom_z=0.007 m instead of 0.017 m) |
| `creo-pilot01-guard-02-counterbore-decoupled` | `pilot_01_mounting_plate` | `creo` | `guard_negative` | `guard_refused_as_expected` | `B_adapter_codec` | 是 | sk_cbore_seed decoupled from top face (z remained pinned at 0.010 m -> bottom_z=0.007000 m instead of 0.017000 m) |
| `freecad-pilot01-guard-02-counterbore-decoupled` | `pilot_01_mounting_plate` | `freecad` | `guard_negative` | `guard_refused_as_expected` | `B_adapter_codec` | 是 | sk_cbore_seed AttachmentOffset.Base.z decoupled from pad_base.Length (pinned at 0.010 m -> buried bottom_z=0.007 m instead of 0.017 m) |
| `sw-pilot01-guard-02-counterbore-decoupled` | `pilot_01_mounting_plate` | `solidworks` | `guard_negative` | `guard_refused_as_expected` | `B_adapter_codec` | 是 | sk_cbore_seed decoupled from top face via fixed RefPlane z=0.010 m (bottom_z=0.007 m instead of 0.017 m) |
| `catia-r2-02-step1-gap-sheet-metal` | `route2_complex_cases` | `catia` | `main_edit` | `explicitly_unsupported` | `B_adapter_codec` | 否 | GAP_NO_SHEET_METAL_GEOMETRY: CATIA V5 Automation exposes no Sheet Metal geometry API (nodes=['wall_1', 'flange_pos_x', 'flange_neg_x', 'flange_top_ret']). |
| `catia-r2-04-step2-path-radius` | `route2_complex_cases` | `catia` | `main_edit` | `explicitly_unsupported` | `B_adapter_codec` | 否 | B_adapter_codec: lower_sketch emits arc_3point without a driving radius+center constraint, so sk_sweep_path exposes 0 editable arc_radius parameters in catia_inspect_editable_parameters (retroactive AddMonoEltCst(14)=90 probe left surf_visor area unchanged at 0.002585288791279859 m2). |
| `creo-r2-04-step2-path-radius` | `route2_complex_cases` | `creo` | `main_edit` | `explicitly_unsupported` | `A_protocol_semantic` | 否 | Creo 10 uniquely exposed driving arc radius d2=80.0mm (PRODIMTYPE_RADIUS) on SK_SWEEP_PATH, confirming the target parameter itself is resolvable on Creo. |
| `sw-r2-04-step2-sweep-radius` | `route2_complex_cases` | `solidworks` | `main_edit` | `explicitly_unsupported` | `B_adapter_codec` | 否 | arc_3point auto_dimension exposed 2 matching 0.080m radius dim(s): [('草图1', 'D1@草图1@r2_04_step1.Part', 0.08), ('草图1', 'D3@草图1@r2_04_step1.Part', 0.08)]; refusing write per L4 ambiguity guard. |

## 5. 10 项真实改型任务 MVP（`P3-D` 冻结分母看板）

- **冻结分母**：`10` 项独立任务 / `35` 个任务×方向（已测 `35` / 未测 `0`，未测保留在分母内）

| 目标 CAD | 适用任务分母 | 已测 | 未测 | 原位 L4 通过（端到端｜已测子集） | AI 连续编辑通过（端到端｜已测子集） | 仅几何满足 | 显式不支持(GAP) | 失败或静默丢失 |
| --- | ---: | ---: | ---: | --- | --- | ---: | ---: | ---: |
| `catia` | 8 | 8 | 0 | 7/8 (88%) ｜ 7/8 (88%) | 7/8 (88%) ｜ 7/8 (88%) | 0 | 1 | 0 |
| `creo` | 8 | 8 | 0 | 8/8 (100%) ｜ 8/8 (100%) | 8/8 (100%) ｜ 8/8 (100%) | 0 | 0 | 0 |
| `solidworks` | 9 | 9 | 0 | 9/9 (100%) ｜ 9/9 (100%) | 9/9 (100%) ｜ 9/9 (100%) | 0 | 0 | 0 |
| `freecad` | 10 | 10 | 0 | 9/10 (90%) ｜ 9/10 (90%) | 9/10 (90%) ｜ 9/10 (90%) | 0 | 1 | 0 |

## 6. 正式 L4 合规认证核验（RFC-002）

| 目标 CAD | Pilot 主改参 | Pilot 反例 | MVP-10 通过 | 透明披露（GAP / 仅几何） | 认证结论 |
| --- | --- | --- | --- | --- | --- |
| `catia` | 17/17 | 6/6 | 7/8 (88%) | 1 GAP / 0 仅几何 | ✅ `L4 CERTIFIED (MVP-10: 7/8, 1 GAP)` |
| `creo` | 17/17 | 6/6 | 8/8 (100%) | 0 GAP / 0 仅几何 | ✅ `L4 CERTIFIED (MVP-10: 8/8)` |
| `solidworks` | 17/17 | 6/6 | 9/9 (100%) | 0 GAP / 0 仅几何 | ✅ `L4 CERTIFIED (MVP-10: 9/9)` |
| `freecad` | 17/17 | 6/6 | 9/10 (90%) | 1 GAP / 0 仅几何 | ✅ `L4 CERTIFIED (MVP-10: 9/10, 1 GAP)` |
