# 旧测试逐文件分类表

[审计结论、证据与处置条件](audit-01-test-classification.md) · [验收矩阵](test-matrix.md)

基线 9320b5ca 加本地 Phase 1。按每份文件的优先动作只列一次。当前重写优先于补强或后续重写。保留表示没有找到必须改变的断言，实际适配时仍需回归。行内 A–H 对应报告小节。数值是 Python 测试函数定义数，未展开参数化。脚本和 TypeScript 不按 pytest 计数。

| 主动作 | 仓库相对路径 | Python 定义数 | 复核重点 |
| --- | --- | ---: | --- |
| 当前重写 | [src/astrophoto_software/siril/tests/integration/test_siril_api.py](../../../../../../src/astrophoto_software/siril/tests/integration/test_siril_api.py) | 6 | A · FileSource，另保留同文件其余业务 |
| 当前重写 | [tests/integration/test_node_components.py](../../../../../../tests/integration/test_node_components.py) | 5 | A · FileSource，另保留同文件其余业务 |
| 当前重写 | [tests/nodes/test_sources.py](../../../../../../tests/nodes/test_sources.py) | 2 | A · FileSource，另保留同文件其余业务 |
| 补强 | [src/frontend/tests/components/BundleBoundary.test.ts](../../../../../../src/frontend/tests/components/BundleBoundary.test.ts) | — | F · 保留原行为并核对新载荷 |
| 补强 | [src/frontend/tests/components/InspectorLayout.test.ts](../../../../../../src/frontend/tests/components/InspectorLayout.test.ts) | — | F · 保留原行为并核对新载荷 |
| 补强 | [src/frontend/tests/components/Localization.test.ts](../../../../../../src/frontend/tests/components/Localization.test.ts) | — | F · 保留原行为并核对新载荷 |
| 补强 | [src/frontend/tests/components/NodeCatalogVisibility.test.ts](../../../../../../src/frontend/tests/components/NodeCatalogVisibility.test.ts) | — | F · 保留原行为并核对新载荷 |
| 补强 | [src/frontend/tests/components/NodePreviewCancel.test.ts](../../../../../../src/frontend/tests/components/NodePreviewCancel.test.ts) | — | F · 保留原行为并核对新载荷 |
| 补强 | [src/frontend/tests/components/NodeSearch.test.ts](../../../../../../src/frontend/tests/components/NodeSearch.test.ts) | — | F · 保留原行为并核对新载荷 |
| 补强 | [src/frontend/tests/components/PreviewRequest.test.ts](../../../../../../src/frontend/tests/components/PreviewRequest.test.ts) | — | F · 保留原行为并核对新载荷 |
| 补强 | [src/frontend/tests/components/StorageSettings.test.ts](../../../../../../src/frontend/tests/components/StorageSettings.test.ts) | — | F · 保留原行为并核对新载荷 |
| 补强 | [src/frontend/tests/host/api.test.ts](../../../../../../src/frontend/tests/host/api.test.ts) | — | F · 保留原行为并核对新载荷 |
| 补强 | [src/frontend/tests/host/domWidgetMounts.test.ts](../../../../../../src/frontend/tests/host/domWidgetMounts.test.ts) | — | F · 保留原行为并核对新载荷 |
| 补强 | [src/frontend/tests/host/host-runtime.mjs](../../../../../../src/frontend/tests/host/host-runtime.mjs) | — | F · 保留宿主回归与文件边界 |
| 补强 | [src/frontend/tests/host/storage-host.mjs](../../../../../../src/frontend/tests/host/storage-host.mjs) | — | F · 保留宿主回归与文件边界 |
| 补强 | [src/frontend/tests/host/WorkflowCacheRecovery.test.ts](../../../../../../src/frontend/tests/host/WorkflowCacheRecovery.test.ts) | — | F · 保留原行为并核对新载荷 |
| 补强 | [tests/backend/test_bundle_contract.py](../../../../../../tests/backend/test_bundle_contract.py) | 3 | B · 真实登记、类型与宿主 |
| 补强 | [tests/backend/test_node_cache_identity.py](../../../../../../tests/backend/test_node_cache_identity.py) | 12 | C · 正式文件与读者保护 |
| 补强 | [tests/backend/test_node_results.py](../../../../../../tests/backend/test_node_results.py) | 14 | C · 正式文件与读者保护 |
| 补强 | [tests/backend/test_preview_display.py](../../../../../../tests/backend/test_preview_display.py) | 18 | D · 新旧来源投影分开 |
| 补强 | [tests/backend/test_workflow_results.py](../../../../../../tests/backend/test_workflow_results.py) | 1 | C · 正式文件与读者保护 |
| 补强 | [tests/integration/test_host_runtime.py](../../../../../../tests/integration/test_host_runtime.py) | 1 | B · 真实登记、类型与宿主 |
| 补强 | [tests/integration/test_status_api.py](../../../../../../tests/integration/test_status_api.py) | 3 | B · 真实登记、类型与宿主 |
| 补强 | [tests/integration/test_storage_api.py](../../../../../../tests/integration/test_storage_api.py) | 25 | B · 真实登记、类型与宿主 |
| 补强 | [tests/integration/test_workflow_execution_api.py](../../../../../../tests/integration/test_workflow_execution_api.py) | 2 | E · 队列与产物 |
| 补强 | [tests/mcp/protocol/skills/test_management_skill.py](../../../../../../tests/mcp/protocol/skills/test_management_skill.py) | 2 | E · 包内工具指引 |
| 补强 | [tests/nodes/test_registration.py](../../../../../../tests/nodes/test_registration.py) | 3 | B · 真实登记、类型与宿主 |
| 补强 | [tests/packaging/test_api_inventory.py](../../../../../../tests/packaging/test_api_inventory.py) | 7 | H · 发行与契约门禁 |
| 补强 | [tests/packaging/test_contents.py](../../../../../../tests/packaging/test_contents.py) | 5 | H · 发行与契约门禁 |
| 补强 | [tests/packaging/test_mcp_service_boundary.py](../../../../../../tests/packaging/test_mcp_service_boundary.py) | 12 | H · 发行与契约门禁 |
| 后续重写 | [src/astrophoto_software/siril/tests/nodes/test_background.py](../../../../../../src/astrophoto_software/siril/tests/nodes/test_background.py) | 2 | G · 登记、端口与实际算法 |
| 后续重写 | [src/astrophoto_software/siril/tests/nodes/test_cfa_extraction.py](../../../../../../src/astrophoto_software/siril/tests/nodes/test_cfa_extraction.py) | 1 | G · 登记、端口与实际算法 |
| 后续重写 | [src/astrophoto_software/siril/tests/nodes/test_resampling_registration.py](../../../../../../src/astrophoto_software/siril/tests/nodes/test_resampling_registration.py) | 1 | G · 登记、端口与实际算法 |
| 后续重写 | [src/astrophoto_software/siril/tests/nodes/test_rgb_composition.py](../../../../../../src/astrophoto_software/siril/tests/nodes/test_rgb_composition.py) | 2 | G · 登记、端口与实际算法 |
| 后续重写 | [src/astrophoto_software/siril/tests/nodes/test_siril_registration.py](../../../../../../src/astrophoto_software/siril/tests/nodes/test_siril_registration.py) | 4 | G · 登记、端口与实际算法 |
| 后续重写 | [src/astrophoto_software/siril/tests/units/test_current_view.py](../../../../../../src/astrophoto_software/siril/tests/units/test_current_view.py) | 1 | G · 专用预览、发布与真实结果 |
| 后续重写 | [src/astrophoto_software/siril/tests/units/test_siril_bad_pixels_contract.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_bad_pixels_contract.py) | 3 | G · 批量、帧身份及部分成功 |
| 后续重写 | [src/astrophoto_software/siril/tests/units/test_siril_banding.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_banding.py) | 2 | G · 批量、帧身份及部分成功 |
| 后续重写 | [src/astrophoto_software/siril/tests/units/test_siril_ccm.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_ccm.py) | 4 | G · 批量、帧身份及部分成功 |
| 后续重写 | [src/astrophoto_software/siril/tests/units/test_siril_crop.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_crop.py) | 3 | G · 专用预览、发布与真实结果 |
| 后续重写 | [src/astrophoto_software/siril/tests/units/test_siril_frame_identity.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_frame_identity.py) | 10 | G · 批量、帧身份及部分成功 |
| 后续重写 | [src/astrophoto_software/siril/tests/units/test_siril_ght.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_ght.py) | 4 | G · 批量、帧身份及部分成功 |
| 后续重写 | [src/astrophoto_software/siril/tests/units/test_siril_linear_stretch.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_linear_stretch.py) | 3 | G · 批量、帧身份及部分成功 |
| 后续重写 | [src/astrophoto_software/siril/tests/units/test_siril_memory_preview.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_memory_preview.py) | 3 | G · 专用预览、发布与真实结果 |
| 后续重写 | [src/astrophoto_software/siril/tests/units/test_siril_mixed_batch.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_mixed_batch.py) | 2 | G · 批量、帧身份及部分成功 |
| 后续重写 | [src/astrophoto_software/siril/tests/units/test_siril_modasinh.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_modasinh.py) | 3 | G · 批量、帧身份及部分成功 |
| 后续重写 | [src/astrophoto_software/siril/tests/units/test_siril_platesolving.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_platesolving.py) | 6 | G · 批量、帧身份及部分成功 |
| 后续重写 | [src/astrophoto_software/siril/tests/units/test_siril_preview_references.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_preview_references.py) | 2 | G · 专用预览、发布与真实结果 |
| 后续重写 | [src/astrophoto_software/siril/tests/units/test_siril_resampling.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_resampling.py) | 3 | G · 批量、帧身份及部分成功 |
| 后续重写 | [src/astrophoto_software/siril/tests/units/test_siril_rgradient.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_rgradient.py) | 3 | G · 专用预览、发布与真实结果 |
| 后续重写 | [src/astrophoto_software/siril/tests/units/test_siril_richardson_lucy.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_richardson_lucy.py) | 6 | G · 批量、帧身份及部分成功 |
| 后续重写 | [src/astrophoto_software/siril/tests/units/test_siril_split_bregman.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_split_bregman.py) | 10 | G · 批量、帧身份及部分成功 |
| 后续重写 | [src/astrophoto_software/siril/tests/units/test_siril_star_separation.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_star_separation.py) | 3 | G · 批量、帧身份及部分成功 |
| 后续重写 | [src/astrophoto_software/siril/tests/units/test_siril_wiener.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_wiener.py) | 4 | G · 批量、帧身份及部分成功 |
| 后续重写 | [src/astrophoto_software/siril/tests/units/test_siril.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril.py) | 67 | G · 专用预览、发布与真实结果 |
| 后续重写 | [src/frontend/tests/components/CanvasReview.test.ts](../../../../../../src/frontend/tests/components/CanvasReview.test.ts) | — | F · 草稿、补丁和保存 |
| 后续重写 | [src/frontend/tests/components/CommonNodePreview.test.ts](../../../../../../src/frontend/tests/components/CommonNodePreview.test.ts) | — | F · 组件、来源与采样契约 |
| 后续重写 | [src/frontend/tests/components/CoreFilePreview.test.ts](../../../../../../src/frontend/tests/components/CoreFilePreview.test.ts) | — | F · 组件、来源与采样契约 |
| 后续重写 | [src/frontend/tests/components/NodeComponents.test.ts](../../../../../../src/frontend/tests/components/NodeComponents.test.ts) | — | F · 组件、来源与采样契约 |
| 后续重写 | [src/frontend/tests/components/ScientificNodes.test.ts](../../../../../../src/frontend/tests/components/ScientificNodes.test.ts) | — | F · 组件、来源与采样契约 |
| 后续重写 | [src/frontend/tests/components/SirilChainedPreview.test.ts](../../../../../../src/frontend/tests/components/SirilChainedPreview.test.ts) | — | F · 组件、来源与采样契约 |
| 后续重写 | [src/frontend/tests/host/canvas-bridge.mjs](../../../../../../src/frontend/tests/host/canvas-bridge.mjs) | — | F · 真实宿主脚本 |
| 后续重写 | [src/frontend/tests/host/review-fixes.mjs](../../../../../../src/frontend/tests/host/review-fixes.mjs) | — | F · 真实宿主脚本 |
| 后续重写 | [src/frontend/tests/host/siril-host.mjs](../../../../../../src/frontend/tests/host/siril-host.mjs) | — | F · 真实宿主脚本 |
| 后续重写 | [src/frontend/tests/host/siril-presentation.mjs](../../../../../../src/frontend/tests/host/siril-presentation.mjs) | — | F · 真实宿主脚本 |
| 后续重写 | [src/frontend/tests/host/sirilPreviewApi.test.ts](../../../../../../src/frontend/tests/host/sirilPreviewApi.test.ts) | — | F · 组件、来源与采样契约 |
| 后续重写 | [src/frontend/tests/host/workflowActions.test.ts](../../../../../../src/frontend/tests/host/workflowActions.test.ts) | — | F · 草稿、补丁和保存 |
| 后续重写 | [src/frontend/tests/widgets/cropRegion.test.ts](../../../../../../src/frontend/tests/widgets/cropRegion.test.ts) | — | F · 组件、来源与采样契约 |
| 后续重写 | [tests/host/node_components_smoke.py](../../../../../../tests/host/node_components_smoke.py) | — | B · 用真实数学图承接 |
| 后续重写 | [tests/integration/test_canvas_api.py](../../../../../../tests/integration/test_canvas_api.py) | 11 | E · Phase 3 逐个入口切换 |
| 后续重写 | [tests/integration/test_canvas_binding.py](../../../../../../tests/integration/test_canvas_binding.py) | 5 | E · Phase 3 逐个入口切换 |
| 后续重写 | [tests/integration/test_canvas_broker_edges.py](../../../../../../tests/integration/test_canvas_broker_edges.py) | 7 | E · Phase 3 逐个入口切换 |
| 后续重写 | [tests/integration/test_canvas_comparison.py](../../../../../../tests/integration/test_canvas_comparison.py) | 4 | E · Phase 3 逐个入口切换 |
| 后续重写 | [tests/integration/test_canvas_direct.py](../../../../../../tests/integration/test_canvas_direct.py) | 5 | E · Phase 3 逐个入口切换 |
| 后续重写 | [tests/integration/test_canvas_receipts.py](../../../../../../tests/integration/test_canvas_receipts.py) | 4 | E · Phase 3 逐个入口切换 |
| 后续重写 | [tests/integration/test_preview_result_routes.py](../../../../../../tests/integration/test_preview_result_routes.py) | 2 | D · 组件与预览迁移后 |
| 后续重写 | [tests/integration/test_workflow_direct.py](../../../../../../tests/integration/test_workflow_direct.py) | 5 | E · Phase 3 逐个入口切换 |
| 后续重写 | [tests/mcp/domains/canvas/test_canvas_selection.py](../../../../../../tests/mcp/domains/canvas/test_canvas_selection.py) | 6 | E · Phase 3 逐个入口切换 |
| 后续重写 | [tests/mcp/domains/workflow/test_workflow_tools.py](../../../../../../tests/mcp/domains/workflow/test_workflow_tools.py) | 12 | E · Phase 3 逐个入口切换 |
| 后续重写 | [tests/mcp/protocol/connection/test_entry_handshake.py](../../../../../../tests/mcp/protocol/connection/test_entry_handshake.py) | 1 | E · Phase 3 逐个入口切换 |
| 后续重写 | [tests/mcp/protocol/connection/test_http_sessions.py](../../../../../../tests/mcp/protocol/connection/test_http_sessions.py) | 2 | E · Phase 3 逐个入口切换 |
| 后续重写 | [tests/mcp/protocol/discovery/test_disclosure.py](../../../../../../tests/mcp/protocol/discovery/test_disclosure.py) | 1 | E · Phase 3 逐个入口切换 |
| 后续重写 | [tests/nodes/test_node_definition.py](../../../../../../tests/nodes/test_node_definition.py) | 3 | B · 旧声明消费者退出时 |
| 后续重写 | [tests/packaging/test_node_inspector_contract.py](../../../../../../tests/packaging/test_node_inspector_contract.py) | 1 | D · 组件与预览迁移后 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_arithmetic.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_arithmetic.py) | 3 | 原业务回归 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_asinh.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_asinh.py) | 2 | 原业务回归 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_auto_ghs.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_auto_ghs.py) | 2 | 原业务回归 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_background_statistics.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_background_statistics.py) | 2 | 原业务回归 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_center_of_gravity.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_center_of_gravity.py) | 2 | 原业务回归 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_clahe.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_clahe.py) | 2 | 原业务回归 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_color_split.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_color_split.py) | 2 | 原业务回归 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_denoise.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_denoise.py) | 2 | 原业务回归 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_edge_preserving.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_edge_preserving.py) | 3 | 原业务回归 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_entropy.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_entropy.py) | 2 | 原业务回归 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_errors.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_errors.py) | 1 | 原业务回归 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_fourier.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_fourier.py) | 2 | 原业务回归 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_gaussian_blur.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_gaussian_blur.py) | 3 | 原业务回归 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_green_reduction.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_green_reduction.py) | 3 | 原业务回归 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_image_export.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_image_export.py) | 5 | 原业务回归 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_invert.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_invert.py) | 1 | 原业务回归 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_light_curve.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_light_curve.py) | 6 | 原业务回归 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_linear_match.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_linear_match.py) | 3 | 原业务回归 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_median_filter.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_median_filter.py) | 2 | 原业务回归 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_midtones.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_midtones.py) | 2 | 原业务回归 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_pcc.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_pcc.py) | 2 | 原业务回归 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_pixel_failure.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_pixel_failure.py) | 1 | 原业务回归 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_pixel_limits.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_pixel_limits.py) | 2 | 原业务回归 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_pixel_thresholds.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_pixel_thresholds.py) | 2 | 原业务回归 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_process_tree.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_process_tree.py) | 5 | 原业务回归 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_psf_generation.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_psf_generation.py) | 2 | 原业务回归 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_purple_reduction.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_purple_reduction.py) | 2 | 原业务回归 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_region_fill.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_region_fill.py) | 2 | 原业务回归 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_replace_nonpositive.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_replace_nonpositive.py) | 2 | 原业务回归 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_session_cleanup.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_session_cleanup.py) | 1 | 原业务回归 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_spcc.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_spcc.py) | 4 | 原业务回归 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_star_psf.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_star_psf.py) | 2 | 原业务回归 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_synthstar.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_synthstar.py) | 1 | 原业务回归 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_unclip_stars.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_unclip_stars.py) | 2 | 原业务回归 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_unsharp.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_unsharp.py) | 2 | 原业务回归 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_wavelet_adjust.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_wavelet_adjust.py) | 2 | 原业务回归 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_wavelet_extract.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_wavelet_extract.py) | 3 | 原业务回归 |
| 保留 | [src/astrophoto_software/siril/tests/units/test_siril_wcs_edit.py](../../../../../../src/astrophoto_software/siril/tests/units/test_siril_wcs_edit.py) | 3 | 原业务回归 |
| 保留 | [src/frontend/tests/components/AssetsLibrary.test.ts](../../../../../../src/frontend/tests/components/AssetsLibrary.test.ts) | — | 原业务回归 |
| 保留 | [src/frontend/tests/components/Compatibility.test.ts](../../../../../../src/frontend/tests/components/Compatibility.test.ts) | — | 原业务回归 |
| 保留 | [src/frontend/tests/components/Diagnostics.test.ts](../../../../../../src/frontend/tests/components/Diagnostics.test.ts) | — | 原业务回归 |
| 保留 | [src/frontend/tests/components/DirectImportRecovery.test.ts](../../../../../../src/frontend/tests/components/DirectImportRecovery.test.ts) | — | 原业务回归 |
| 保留 | [src/frontend/tests/components/DirectTransfer.test.ts](../../../../../../src/frontend/tests/components/DirectTransfer.test.ts) | — | 原业务回归 |
| 保留 | [src/frontend/tests/components/ErrorBoundaries.test.ts](../../../../../../src/frontend/tests/components/ErrorBoundaries.test.ts) | — | 原业务回归 |
| 保留 | [src/frontend/tests/components/FormatBytes.test.ts](../../../../../../src/frontend/tests/components/FormatBytes.test.ts) | — | 原业务回归 |
| 保留 | [src/frontend/tests/components/ImportSettings.test.ts](../../../../../../src/frontend/tests/components/ImportSettings.test.ts) | — | 原业务回归 |
| 保留 | [src/frontend/tests/components/IssueNoticeSharing.test.ts](../../../../../../src/frontend/tests/components/IssueNoticeSharing.test.ts) | — | 原业务回归 |
| 保留 | [src/frontend/tests/components/Library.test.ts](../../../../../../src/frontend/tests/components/Library.test.ts) | — | 原业务回归 |
| 保留 | [src/frontend/tests/components/LibraryChanges.test.ts](../../../../../../src/frontend/tests/components/LibraryChanges.test.ts) | — | 原业务回归 |
| 保留 | [src/frontend/tests/components/McpIndicator.test.ts](../../../../../../src/frontend/tests/components/McpIndicator.test.ts) | — | 原业务回归 |
| 保留 | [src/frontend/tests/components/NodeCatalog.test.ts](../../../../../../src/frontend/tests/components/NodeCatalog.test.ts) | — | 原业务回归 |
| 保留 | [src/frontend/tests/components/NodeErrorDetails.test.ts](../../../../../../src/frontend/tests/components/NodeErrorDetails.test.ts) | — | 原业务回归 |
| 保留 | [src/frontend/tests/components/Notify.test.ts](../../../../../../src/frontend/tests/components/Notify.test.ts) | — | 原业务回归 |
| 保留 | [src/frontend/tests/components/ProjectAssetSelection.test.ts](../../../../../../src/frontend/tests/components/ProjectAssetSelection.test.ts) | — | 原业务回归 |
| 保留 | [src/frontend/tests/components/ProjectEditing.test.ts](../../../../../../src/frontend/tests/components/ProjectEditing.test.ts) | — | 原业务回归 |
| 保留 | [src/frontend/tests/components/ProjectSubframes.test.ts](../../../../../../src/frontend/tests/components/ProjectSubframes.test.ts) | — | 原业务回归 |
| 保留 | [src/frontend/tests/components/SidebarNavigation.test.ts](../../../../../../src/frontend/tests/components/SidebarNavigation.test.ts) | — | 原业务回归 |
| 保留 | [src/frontend/tests/components/SirilSettings.test.ts](../../../../../../src/frontend/tests/components/SirilSettings.test.ts) | — | 原业务回归 |
| 保留 | [src/frontend/tests/components/SourceLabels.test.ts](../../../../../../src/frontend/tests/components/SourceLabels.test.ts) | — | 原业务回归 |
| 保留 | [src/frontend/tests/components/SourceSync.test.ts](../../../../../../src/frontend/tests/components/SourceSync.test.ts) | — | 原业务回归 |
| 保留 | [src/frontend/tests/components/StorageLifecycle.test.ts](../../../../../../src/frontend/tests/components/StorageLifecycle.test.ts) | — | 原业务回归 |
| 保留 | [src/frontend/tests/components/StorageLifecyclePanel.test.ts](../../../../../../src/frontend/tests/components/StorageLifecyclePanel.test.ts) | — | 原业务回归 |
| 保留 | [src/frontend/tests/components/TaskPanel.test.ts](../../../../../../src/frontend/tests/components/TaskPanel.test.ts) | — | 原业务回归 |
| 保留 | [src/frontend/tests/host/assets-host.mjs](../../../../../../src/frontend/tests/host/assets-host.mjs) | — | 原业务回归 |
| 保留 | [src/frontend/tests/host/canvas.test.ts](../../../../../../src/frontend/tests/host/canvas.test.ts) | — | 原业务回归 |
| 保留 | [src/frontend/tests/host/catalogPagination.test.ts](../../../../../../src/frontend/tests/host/catalogPagination.test.ts) | — | 原业务回归 |
| 保留 | [src/frontend/tests/host/directImportContract.test.ts](../../../../../../src/frontend/tests/host/directImportContract.test.ts) | — | 原业务回归 |
| 保留 | [src/frontend/tests/host/directoryContract.test.ts](../../../../../../src/frontend/tests/host/directoryContract.test.ts) | — | 原业务回归 |
| 保留 | [src/frontend/tests/host/equipment-host.mjs](../../../../../../src/frontend/tests/host/equipment-host.mjs) | — | 原业务回归 |
| 保留 | [src/frontend/tests/host/facetContract.test.ts](../../../../../../src/frontend/tests/host/facetContract.test.ts) | — | 原业务回归 |
| 保留 | [src/frontend/tests/host/taskReceiptContract.test.ts](../../../../../../src/frontend/tests/host/taskReceiptContract.test.ts) | — | 原业务回归 |
| 保留 | [tests/backend/test_agent_direct_rules.py](../../../../../../tests/backend/test_agent_direct_rules.py) | 16 | 原业务回归 |
| 保留 | [tests/backend/test_aggregation.py](../../../../../../tests/backend/test_aggregation.py) | 8 | 原业务回归 |
| 保留 | [tests/backend/test_asset_timestamps.py](../../../../../../tests/backend/test_asset_timestamps.py) | 7 | 原业务回归 |
| 保留 | [tests/backend/test_calibration_batch_names.py](../../../../../../tests/backend/test_calibration_batch_names.py) | 3 | 原业务回归 |
| 保留 | [tests/backend/test_calibration_candidates.py](../../../../../../tests/backend/test_calibration_candidates.py) | 1 | 原业务回归 |
| 保留 | [tests/backend/test_calibration_rules.py](../../../../../../tests/backend/test_calibration_rules.py) | 5 | 原业务回归 |
| 保留 | [tests/backend/test_capability_errors.py](../../../../../../tests/backend/test_capability_errors.py) | 3 | 原业务回归 |
| 保留 | [tests/backend/test_catalog_query_contract.py](../../../../../../tests/backend/test_catalog_query_contract.py) | 10 | 原业务回归 |
| 保留 | [tests/backend/test_change_log.py](../../../../../../tests/backend/test_change_log.py) | 3 | 原业务回归 |
| 保留 | [tests/backend/test_compatibility.py](../../../../../../tests/backend/test_compatibility.py) | 2 | 原业务回归 |
| 保留 | [tests/backend/test_core.py](../../../../../../tests/backend/test_core.py) | 5 | 原业务回归 |
| 保留 | [tests/backend/test_data_root_layout.py](../../../../../../tests/backend/test_data_root_layout.py) | 18 | 原业务回归 |
| 保留 | [tests/backend/test_equipment_simple.py](../../../../../../tests/backend/test_equipment_simple.py) | 7 | 原业务回归 |
| 保留 | [tests/backend/test_equipment.py](../../../../../../tests/backend/test_equipment.py) | 4 | 原业务回归 |
| 保留 | [tests/backend/test_error_catalog.py](../../../../../../tests/backend/test_error_catalog.py) | 4 | 原业务回归 |
| 保留 | [tests/backend/test_fits_png.py](../../../../../../tests/backend/test_fits_png.py) | 2 | 原业务回归 |
| 保留 | [tests/backend/test_import_planner.py](../../../../../../tests/backend/test_import_planner.py) | 11 | 原业务回归 |
| 保留 | [tests/backend/test_library_availability.py](../../../../../../tests/backend/test_library_availability.py) | 4 | 原业务回归 |
| 保留 | [tests/backend/test_library_capture_properties.py](../../../../../../tests/backend/test_library_capture_properties.py) | 2 | 原业务回归 |
| 保留 | [tests/backend/test_library_notifications.py](../../../../../../tests/backend/test_library_notifications.py) | 2 | 原业务回归 |
| 保留 | [tests/backend/test_managed_rename.py](../../../../../../tests/backend/test_managed_rename.py) | 2 | 原业务回归 |
| 保留 | [tests/backend/test_node_import.py](../../../../../../tests/backend/test_node_import.py) | 5 | 原业务回归 |
| 保留 | [tests/backend/test_node_result_intake.py](../../../../../../tests/backend/test_node_result_intake.py) | 4 | 原业务回归 |
| 保留 | [tests/backend/test_operation_scheduler.py](../../../../../../tests/backend/test_operation_scheduler.py) | 3 | 原业务回归 |
| 保留 | [tests/backend/test_preview_stretch.py](../../../../../../tests/backend/test_preview_stretch.py) | 11 | 原业务回归 |
| 保留 | [tests/backend/test_projects.py](../../../../../../tests/backend/test_projects.py) | 12 | 原业务回归 |
| 保留 | [tests/backend/test_runlog.py](../../../../../../tests/backend/test_runlog.py) | 9 | 原业务回归 |
| 保留 | [tests/backend/test_source_scan.py](../../../../../../tests/backend/test_source_scan.py) | 11 | 原业务回归 |
| 保留 | [tests/backend/test_status.py](../../../../../../tests/backend/test_status.py) | 1 | 原业务回归 |
| 保留 | [tests/backend/test_storage_failure_evidence.py](../../../../../../tests/backend/test_storage_failure_evidence.py) | 8 | 原业务回归 |
| 保留 | [tests/backend/test_storage_init.py](../../../../../../tests/backend/test_storage_init.py) | 36 | 原业务回归 |
| 保留 | [tests/backend/test_storage_lifecycle_async.py](../../../../../../tests/backend/test_storage_lifecycle_async.py) | 5 | 原业务回归 |
| 保留 | [tests/backend/test_storage_lifecycle_recovery.py](../../../../../../tests/backend/test_storage_lifecycle_recovery.py) | 19 | 原业务回归 |
| 保留 | [tests/backend/test_storage_notices_recovery.py](../../../../../../tests/backend/test_storage_notices_recovery.py) | 16 | 原业务回归 |
| 保留 | [tests/backend/test_storage_reset.py](../../../../../../tests/backend/test_storage_reset.py) | 24 | 原业务回归 |
| 保留 | [tests/backend/test_storage_review.py](../../../../../../tests/backend/test_storage_review.py) | 18 | 原业务回归 |
| 保留 | [tests/backend/test_storage.py](../../../../../../tests/backend/test_storage.py) | 41 | 原业务回归 |
| 保留 | [tests/backend/test_subframe_groups.py](../../../../../../tests/backend/test_subframe_groups.py) | 1 | 原业务回归 |
| 保留 | [tests/backend/test_task_history.py](../../../../../../tests/backend/test_task_history.py) | 6 | 原业务回归 |
| 保留 | [tests/integration/test_calibration_ownership.py](../../../../../../tests/integration/test_calibration_ownership.py) | 5 | 原业务回归 |
| 保留 | [tests/integration/test_catalog_pagination.py](../../../../../../tests/integration/test_catalog_pagination.py) | 3 | 原业务回归 |
| 保留 | [tests/integration/test_diagnostics.py](../../../../../../tests/integration/test_diagnostics.py) | 2 | 原业务回归 |
| 保留 | [tests/integration/test_direct_import.py](../../../../../../tests/integration/test_direct_import.py) | 37 | 原业务回归 |
| 保留 | [tests/integration/test_direct_services.py](../../../../../../tests/integration/test_direct_services.py) | 13 | 原业务回归 |
| 保留 | [tests/integration/test_equipment_api.py](../../../../../../tests/integration/test_equipment_api.py) | 12 | 原业务回归 |
| 保留 | [tests/integration/test_equipment_direct.py](../../../../../../tests/integration/test_equipment_direct.py) | 8 | 原业务回归 |
| 保留 | [tests/integration/test_http_dispatch.py](../../../../../../tests/integration/test_http_dispatch.py) | 10 | 原业务回归 |
| 保留 | [tests/integration/test_import_direct.py](../../../../../../tests/integration/test_import_direct.py) | 21 | 原业务回归 |
| 保留 | [tests/integration/test_library_direct.py](../../../../../../tests/integration/test_library_direct.py) | 16 | 原业务回归 |
| 保留 | [tests/integration/test_library_http_contracts.py](../../../../../../tests/integration/test_library_http_contracts.py) | 10 | 原业务回归 |
| 保留 | [tests/integration/test_library_mcp.py](../../../../../../tests/integration/test_library_mcp.py) | 12 | 原业务回归 |
| 保留 | [tests/integration/test_mcp_runtime.py](../../../../../../tests/integration/test_mcp_runtime.py) | 10 | 原业务回归 |
| 保留 | [tests/integration/test_photography_library.py](../../../../../../tests/integration/test_photography_library.py) | 59 | 原业务回归 |
| 保留 | [tests/integration/test_runlog_quiet.py](../../../../../../tests/integration/test_runlog_quiet.py) | 1 | 原业务回归 |
| 保留 | [tests/integration/test_storage_data_root_relocation.py](../../../../../../tests/integration/test_storage_data_root_relocation.py) | 1 | 原业务回归 |
| 保留 | [tests/integration/test_storage_init.py](../../../../../../tests/integration/test_storage_init.py) | 14 | 原业务回归 |
| 保留 | [tests/integration/test_storage_reset.py](../../../../../../tests/integration/test_storage_reset.py) | 5 | 原业务回归 |
| 保留 | [tests/integration/test_train_flat.py](../../../../../../tests/integration/test_train_flat.py) | 1 | 原业务回归 |
| 保留 | [tests/integration/test_unified_asset_removal.py](../../../../../../tests/integration/test_unified_asset_removal.py) | 14 | 原业务回归 |
| 保留 | [tests/mcp/domains/equipment/test_equipment_names.py](../../../../../../tests/mcp/domains/equipment/test_equipment_names.py) | 2 | 原业务回归 |
| 保留 | [tests/mcp/domains/equipment/test_equipment_public_api.py](../../../../../../tests/mcp/domains/equipment/test_equipment_public_api.py) | 1 | 原业务回归 |
| 保留 | [tests/mcp/domains/equipment/test_equipment.py](../../../../../../tests/mcp/domains/equipment/test_equipment.py) | 16 | 原业务回归 |
| 保留 | [tests/mcp/domains/library/test_calibration.py](../../../../../../tests/mcp/domains/library/test_calibration.py) | 6 | 原业务回归 |
| 保留 | [tests/mcp/domains/library/test_catalog.py](../../../../../../tests/mcp/domains/library/test_catalog.py) | 15 | 原业务回归 |
| 保留 | [tests/mcp/domains/library/test_contracts.py](../../../../../../tests/mcp/domains/library/test_contracts.py) | 6 | 原业务回归 |
| 保留 | [tests/mcp/domains/library/test_deletion.py](../../../../../../tests/mcp/domains/library/test_deletion.py) | 2 | 原业务回归 |
| 保留 | [tests/mcp/domains/library/test_import_recovery.py](../../../../../../tests/mcp/domains/library/test_import_recovery.py) | 3 | 原业务回归 |
| 保留 | [tests/mcp/domains/library/test_imports.py](../../../../../../tests/mcp/domains/library/test_imports.py) | 22 | 原业务回归 |
| 保留 | [tests/mcp/domains/library/test_subframes.py](../../../../../../tests/mcp/domains/library/test_subframes.py) | 2 | 原业务回归 |
| 保留 | [tests/mcp/domains/pagination/test_short_continuation.py](../../../../../../tests/mcp/domains/pagination/test_short_continuation.py) | 6 | 原业务回归 |
| 保留 | [tests/mcp/domains/projects/test_deletion.py](../../../../../../tests/mcp/domains/projects/test_deletion.py) | 12 | 原业务回归 |
| 保留 | [tests/mcp/domains/projects/test_reads.py](../../../../../../tests/mcp/domains/projects/test_reads.py) | 10 | 原业务回归 |
| 保留 | [tests/mcp/domains/projects/test_writes.py](../../../../../../tests/mcp/domains/projects/test_writes.py) | 18 | 原业务回归 |
| 保留 | [tests/mcp/protocol/discovery/test_tool_registration.py](../../../../../../tests/mcp/protocol/discovery/test_tool_registration.py) | 1 | 原业务回归 |
| 保留 | [tests/mcp/runtime/configuration/test_config.py](../../../../../../tests/mcp/runtime/configuration/test_config.py) | 2 | 原业务回归 |
| 保留 | [tests/mcp/runtime/host_binding/test_client.py](../../../../../../tests/mcp/runtime/host_binding/test_client.py) | 6 | 原业务回归 |
| 保留 | [tests/mcp/runtime/host_binding/test_instance_guard.py](../../../../../../tests/mcp/runtime/host_binding/test_instance_guard.py) | 2 | 原业务回归 |
| 保留 | [tests/mcp/runtime/host_binding/test_library_unavailable.py](../../../../../../tests/mcp/runtime/host_binding/test_library_unavailable.py) | 4 | 原业务回归 |
| 保留 | [tests/mcp/runtime/logging/test_http_logging.py](../../../../../../tests/mcp/runtime/logging/test_http_logging.py) | 2 | 原业务回归 |
| 保留 | [tests/mcp/runtime/logging/test_log_handover.py](../../../../../../tests/mcp/runtime/logging/test_log_handover.py) | 4 | 原业务回归 |
| 保留 | [tests/mcp/runtime/logging/test_runlog.py](../../../../../../tests/mcp/runtime/logging/test_runlog.py) | 6 | 原业务回归 |
| 保留 | [tests/nodes/test_extract_failures.py](../../../../../../tests/nodes/test_extract_failures.py) | 4 | 原业务回归 |
| 保留 | [tests/packaging/test_document_navigation.py](../../../../../../tests/packaging/test_document_navigation.py) | 4 | 原业务回归 |
| 保留 | [tests/packaging/test_error_catalog_translations.py](../../../../../../tests/packaging/test_error_catalog_translations.py) | 3 | 原业务回归 |
| 保留 | [tests/packaging/test_frontend_translation_keys.py](../../../../../../tests/packaging/test_frontend_translation_keys.py) | 2 | 原业务回归 |
| 保留 | [tests/packaging/test_library_architecture.py](../../../../../../tests/packaging/test_library_architecture.py) | 5 | 原业务回归 |
| 保留 | [tests/packaging/test_versions.py](../../../../../../tests/packaging/test_versions.py) | 2 | 原业务回归 |
