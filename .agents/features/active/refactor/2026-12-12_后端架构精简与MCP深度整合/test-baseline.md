# 测试与调用方基线 · 49e3b5ba

供 [测试矩阵](test-matrix.md) 判断漏收、调用方和回归范围。定义数来自仓库 `test_*.py` 的同步与异步测试定义。历史项数来自前一个 Feature 留存的 `.artifact/tests-layout/review/results.xml`，含参数展开和跳过。这是规划参照，执行 Step 00 时重新采集。全部 170 个文件均走每步全量回归，矩阵与逐步稿指定的脚本另做定向改写。其余默认保持原断言。

末列是工厂、旧 MCP API、任务索引、绑定或私有前缀的文本命中行。按使用的工具首次切换时间复核每个调用者，不能把文本命中当作执行证据。测试替身与公共入口还需检查 `tests/mcp/conftest.py`（15）、`tests/conftest.py`、`tests/support/host_doubles.py` 和 `scripts/api_inventory.py`。脚本路径相对仓库根。

## tests/nodes/（4 文件、12 定义、27 项）

| 脚本 | 定义 | 历史项 | 需复核的行 |
| --- | ---: | ---: | --- |
| `tests/nodes/test_extract_failures.py` | 4 | 19 | — |
| `tests/nodes/test_node_definition.py` | 3 | 3 | — |
| `tests/nodes/test_registration.py` | 3 | 3 | — |
| `tests/nodes/test_sources.py` | 2 | 2 | — |

## tests/backend/（42 文件、390 定义、559 项）

| 脚本 | 定义 | 历史项 | 需复核的行 |
| --- | ---: | ---: | --- |
| `tests/backend/test_agent_direct_rules.py` | 15 | 26 | — |
| `tests/backend/test_aggregation.py` | 8 | 8 | — |
| `tests/backend/test_asset_timestamps.py` | 7 | 9 | — |
| `tests/backend/test_bundle_contract.py` | 3 | 4 | — |
| `tests/backend/test_calibration_batch_names.py` | 3 | 3 | — |
| `tests/backend/test_calibration_candidates.py` | 1 | 1 | — |
| `tests/backend/test_calibration_rules.py` | 5 | 5 | — |
| `tests/backend/test_capability_errors.py` | 3 | 3 | — |
| `tests/backend/test_catalog_query_contract.py` | 10 | 23 | — |
| `tests/backend/test_compatibility.py` | 2 | 2 | — |
| `tests/backend/test_core.py` | 5 | 7 | — |
| `tests/backend/test_data_root_layout.py` | 18 | 23 | — |
| `tests/backend/test_equipment.py` | 4 | 4 | — |
| `tests/backend/test_equipment_simple.py` | 7 | 12 | — |
| `tests/backend/test_error_catalog.py` | 4 | 4 | — |
| `tests/backend/test_fits_png.py` | 2 | 8 | — |
| `tests/backend/test_import_planner.py` | 11 | 15 | — |
| `tests/backend/test_library_availability.py` | 4 | 4 | — |
| `tests/backend/test_library_capture_properties.py` | 2 | 5 | — |
| `tests/backend/test_library_notifications.py` | 2 | 2 | — |
| `tests/backend/test_managed_rename.py` | 2 | 7 | — |
| `tests/backend/test_node_cache_identity.py` | 12 | 62 | — |
| `tests/backend/test_node_import.py` | 5 | 6 | — |
| `tests/backend/test_node_result_intake.py` | 4 | 5 | — |
| `tests/backend/test_node_results.py` | 14 | 17 | — |
| `tests/backend/test_preview_display.py` | 18 | 18 | — |
| `tests/backend/test_preview_stretch.py` | 11 | 16 | — |
| `tests/backend/test_projects.py` | 12 | 12 | — |
| `tests/backend/test_runlog.py` | 9 | 10 | — |
| `tests/backend/test_source_scan.py` | 11 | 15 | — |
| `tests/backend/test_status.py` | 1 | 1 | — |
| `tests/backend/test_storage.py` | 41 | 46 | — |
| `tests/backend/test_storage_failure_evidence.py` | 8 | 8 | — |
| `tests/backend/test_storage_init.py` | 36 | 52 | — |
| `tests/backend/test_storage_lifecycle_async.py` | 5 | 7 | — |
| `tests/backend/test_storage_lifecycle_recovery.py` | 19 | 33 | — |
| `tests/backend/test_storage_notices_recovery.py` | 16 | 21 | — |
| `tests/backend/test_storage_reset.py` | 24 | 24 | — |
| `tests/backend/test_storage_review.py` | 18 | 23 | — |
| `tests/backend/test_subframe_groups.py` | 1 | 1 | — |
| `tests/backend/test_task_history.py` | 6 | 6 | — |
| `tests/backend/test_workflow_results.py` | 1 | 1 | — |

## tests/integration/（23 文件、241 定义、327 项）

| 脚本 | 定义 | 历史项 | 需复核的行 |
| --- | ---: | ---: | --- |
| `tests/integration/test_calibration_ownership.py` | 5 | 8 | — |
| `tests/integration/test_canvas_api.py` | 11 | 23 | — |
| `tests/integration/test_catalog_pagination.py` | 3 | 4 | 50、84 |
| `tests/integration/test_diagnostics.py` | 2 | 2 | 27 |
| `tests/integration/test_direct_import.py` | 37 | 57 | — |
| `tests/integration/test_equipment_api.py` | 12 | 12 | 302、396、397、416、424 |
| `tests/integration/test_host_runtime.py` | 1 | 1 | — |
| `tests/integration/test_http_dispatch.py` | 10 | 11 | — |
| `tests/integration/test_library_http_contracts.py` | 9 | 10 | — |
| `tests/integration/test_library_mcp.py` | 9 | 10 | 21、22、34、67、91、98、126、157、191、214、249、262、311、515 |
| `tests/integration/test_mcp_runtime.py` | 10 | 10 | 220、234、235、237、276、301、306、317、339、359 |
| `tests/integration/test_node_components.py` | 5 | 5 | — |
| `tests/integration/test_photography_library.py` | 59 | 64 | 403、457、471、481、593 |
| `tests/integration/test_preview_result_routes.py` | 2 | 2 | — |
| `tests/integration/test_runlog_quiet.py` | 1 | 1 | — |
| `tests/integration/test_status_api.py` | 3 | 3 | — |
| `tests/integration/test_storage_api.py` | 25 | 49 | — |
| `tests/integration/test_storage_data_root_relocation.py` | 1 | 1 | — |
| `tests/integration/test_storage_init.py` | 14 | 25 | — |
| `tests/integration/test_storage_reset.py` | 5 | 6 | — |
| `tests/integration/test_train_flat.py` | 1 | 1 | — |
| `tests/integration/test_unified_asset_removal.py` | 14 | 20 | 86、145、163、184、212、225、255 |
| `tests/integration/test_workflow_execution_api.py` | 2 | 2 | — |

## tests/mcp/（30 文件、159 定义、380 项）

| 脚本 | 定义 | 历史项 | 需复核的行 |
| --- | ---: | ---: | --- |
| `tests/mcp/domains/canvas/test_canvas_selection.py` | 6 | 6 | 7 |
| `tests/mcp/domains/equipment/test_equipment.py` | 16 | 44 | 9、125、152、168、193、212、235、265、295 |
| `tests/mcp/domains/equipment/test_equipment_names.py` | 6 | 7 | 10、18 |
| `tests/mcp/domains/equipment/test_equipment_public_api.py` | 1 | 1 | 10、29 |
| `tests/mcp/domains/library/test_calibration.py` | 5 | 10 | 17、24、168 |
| `tests/mcp/domains/library/test_catalog.py` | 16 | 51 | 10、98、126、196、207、244 |
| `tests/mcp/domains/library/test_contracts.py` | 5 | 6 | 37、73、82、100 |
| `tests/mcp/domains/library/test_deletion.py` | 2 | 2 | 13、26 |
| `tests/mcp/domains/library/test_import_recovery.py` | 3 | 3 | 33、70、101 |
| `tests/mcp/domains/library/test_imports.py` | 15 | 41 | 11、23、24、35、52、66、81、96、115、126、146、161、182、198、213、227 |
| `tests/mcp/domains/library/test_subframes.py` | 2 | 7 | 4 |
| `tests/mcp/domains/pagination/test_short_continuation.py` | 5 | 12 | 9、52、78、79、161、167、203、204 |
| `tests/mcp/domains/projects/test_deletion.py` | 7 | 13 | 57、80、111 |
| `tests/mcp/domains/projects/test_reads.py` | 9 | 40 | 6、80、122 |
| `tests/mcp/domains/projects/test_writes.py` | 12 | 40 | 6、21、57、60、85、111、114、149、178、181、209、212、252、287、315、349 |
| `tests/mcp/domains/workflow/test_workflow_tools.py` | 12 | 27 | 34、64、97、118、146、164、185、206、228、245、269、291 |
| `tests/mcp/protocol/connection/test_entry_handshake.py` | 1 | 1 | 18、19 |
| `tests/mcp/protocol/connection/test_http_sessions.py` | 2 | 2 | 13、21、59、95 |
| `tests/mcp/protocol/discovery/test_disclosure.py` | 1 | 4 | 16 |
| `tests/mcp/protocol/discovery/test_tool_registration.py` | 1 | 1 | — |
| `tests/mcp/protocol/skills/test_management_skill.py` | 2 | 2 | 15、39 |
| `tests/mcp/runtime/configuration/test_config.py` | 2 | 14 | — |
| `tests/mcp/runtime/host_binding/test_client.py` | 6 | 18 | 6 |
| `tests/mcp/runtime/host_binding/test_http_identity.py` | 3 | 3 | 8、27、28、47、61 |
| `tests/mcp/runtime/host_binding/test_instance_guard.py` | 2 | 2 | 7、8 |
| `tests/mcp/runtime/host_binding/test_library_unavailable.py` | 3 | 8 | 36、57、79 |
| `tests/mcp/runtime/host_binding/test_target_discovery.py` | 1 | 2 | 30 |
| `tests/mcp/runtime/logging/test_http_logging.py` | 3 | 3 | 15、16、29、36、47、50 |
| `tests/mcp/runtime/logging/test_log_handover.py` | 3 | 3 | 27、63、74 |
| `tests/mcp/runtime/logging/test_runlog.py` | 7 | 7 | — |

## tests/packaging/（8 文件、29 定义、36 项）

| 脚本 | 定义 | 历史项 | 需复核的行 |
| --- | ---: | ---: | --- |
| `tests/packaging/test_api_inventory.py` | 7 | 7 | 165 |
| `tests/packaging/test_contents.py` | 5 | 12 | 85 |
| `tests/packaging/test_document_navigation.py` | 4 | 4 | — |
| `tests/packaging/test_error_catalog_translations.py` | 3 | 3 | — |
| `tests/packaging/test_frontend_translation_keys.py` | 2 | 2 | — |
| `tests/packaging/test_library_architecture.py` | 5 | 5 | — |
| `tests/packaging/test_node_inspector_contract.py` | 1 | 1 | — |
| `tests/packaging/test_versions.py` | 2 | 2 | — |

## src/astrophoto_software/siril/tests/（63 文件、247 定义、314 项）

| 脚本 | 定义 | 历史项 | 需复核的行 |
| --- | ---: | ---: | --- |
| `src/astrophoto_software/siril/tests/integration/test_siril_api.py` | 6 | 6 | — |
| `src/astrophoto_software/siril/tests/nodes/test_background.py` | 2 | 2 | — |
| `src/astrophoto_software/siril/tests/nodes/test_cfa_extraction.py` | 1 | 3 | — |
| `src/astrophoto_software/siril/tests/nodes/test_resampling_registration.py` | 1 | 1 | — |
| `src/astrophoto_software/siril/tests/nodes/test_rgb_composition.py` | 2 | 2 | — |
| `src/astrophoto_software/siril/tests/nodes/test_siril_registration.py` | 4 | 5 | — |
| `src/astrophoto_software/siril/tests/units/test_siril.py` | 67 | 103 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_arithmetic.py` | 3 | 3 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_asinh.py` | 2 | 3 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_auto_ghs.py` | 2 | 2 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_background_statistics.py` | 2 | 2 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_bad_pixels_contract.py` | 3 | 3 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_banding.py` | 2 | 2 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_ccm.py` | 4 | 4 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_center_of_gravity.py` | 2 | 2 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_clahe.py` | 2 | 2 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_color_split.py` | 2 | 2 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_crop.py` | 3 | 4 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_denoise.py` | 2 | 2 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_edge_preserving.py` | 3 | 3 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_entropy.py` | 2 | 2 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_errors.py` | 1 | 1 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_fourier.py` | 2 | 3 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_frame_identity.py` | 10 | 10 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_gaussian_blur.py` | 3 | 3 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_ght.py` | 4 | 5 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_green_reduction.py` | 3 | 6 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_image_export.py` | 5 | 6 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_invert.py` | 1 | 1 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_light_curve.py` | 6 | 6 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_linear_match.py` | 3 | 3 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_linear_stretch.py` | 3 | 3 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_median_filter.py` | 2 | 2 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_memory_preview.py` | 3 | 6 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_midtones.py` | 2 | 2 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_mixed_batch.py` | 2 | 11 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_modasinh.py` | 3 | 3 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_pcc.py` | 2 | 2 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_pixel_failure.py` | 1 | 4 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_pixel_limits.py` | 2 | 2 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_pixel_thresholds.py` | 2 | 2 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_platesolving.py` | 6 | 6 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_preview_references.py` | 2 | 2 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_process_tree.py` | 5 | 6 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_psf_generation.py` | 2 | 2 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_purple_reduction.py` | 2 | 2 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_region_fill.py` | 2 | 2 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_replace_nonpositive.py` | 2 | 2 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_resampling.py` | 3 | 3 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_rgradient.py` | 3 | 4 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_richardson_lucy.py` | 6 | 6 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_session_cleanup.py` | 1 | 1 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_spcc.py` | 4 | 4 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_split_bregman.py` | 10 | 13 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_star_psf.py` | 2 | 2 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_star_separation.py` | 3 | 3 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_synthstar.py` | 1 | 1 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_unclip_stars.py` | 2 | 2 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_unsharp.py` | 2 | 2 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_wavelet_adjust.py` | 2 | 2 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_wavelet_extract.py` | 3 | 3 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_wcs_edit.py` | 3 | 3 | — |
| `src/astrophoto_software/siril/tests/units/test_siril_wiener.py` | 4 | 4 | — |
