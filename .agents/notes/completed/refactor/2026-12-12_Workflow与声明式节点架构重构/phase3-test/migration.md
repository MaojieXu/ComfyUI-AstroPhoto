# Phase 3 Test · 迁移与断言去向

[总计划](plan.md) · [矩阵](test-matrix.md) · [实际结果](report.md)

## Step 3.3 历史迁移

基线 6d936aaa052442d24af0da059ea239d2f4cdc8c8。范围为本步，未将原有合并计划差异计入业务清单。

| 旧入口 | 接替行为和保留断言 |
| --- | --- |
| canvas_apply 五命令 | 草稿 Patch、整图和具名更新。test_canvas_api 逐个拒绝旧动作。CanvasReview 验证断线与修改的整批语义。test_canvas_receipts 将旧步骤损坏移到目标、参数、渲染、修订、错误字段，保留原号重放、迟到通知和取消 |
| node_input_inspect、旧 node_compare | 独立 HTTP node_inspect 与 compare 在 test_canvas_direct、test_canvas_api 继续测。新单图、双图和判断由 test_canvas_preview_direct、test_node_tuning 承接。输入输出对照与最佳版本对照不再断言同图 |
| 会话式 MCP workflow_run | 原 HTTP 提交仍在 test_workflow_direct，MCP 走 draft_run，单次提交、旧签名拒绝、换修订冲突、按原号回查分别验证 |
| 正式结果 | 旧原生、登记产物继续测试。test_workflow_declared_artifacts 与 declarative_execution 增加生成节点原版 FITS 读取与失效。TestResult 不重复生成 |
| 工具发现 | 五类、69 个业务工具，workflow 26、canvas 5。服务边界门禁登记到 12。4 个首层入口和 131 条 HTTP 定义保持。独立检查设备、素材、项目分类未改动 |

以相同方式将接口清单各分类紧凑输出为 UTF-8，canvas 6322 → 3026 字节，workflow 14849 → 18443 字节，旧 node 1319 字节移除。业务合计不变。比对三项无关分类的完整对象，内容与基线相同。

## 代码、测试、交付文件

- 修改 `docs/api/README.md`
- 修改 `docs/api/http/contracts.md`
- 修改 `docs/api/inventory.json`
- 修改 `docs/api/mcp/contracts.md`
- 修改 `docs/api/mcp/examples.md`
- 修改 `docs/architecture.md`
- 修改 `docs/modules/mcp.md`
- 修改 `docs/modules/workflow.md`
- 修改 `js/main.js`
- 修改 `src/astrophoto/host/canvas_bridge.py`
- 修改 `src/astrophoto/host/services/canvas.py`
- 修改 `src/astrophoto/host/services/workflow.py`
- 修改 `src/astrophoto/mcp/api/canvas.py`
- 修改 `src/astrophoto/mcp/api/workflow.py`
- 修改 `src/astrophoto/mcp/discovery.py`
- 修改 `src/astrophoto/mcp/skills/astrophoto-management/SKILL.md`
- 修改 `src/astrophoto/mcp/tools/canvas.py`
- 修改 `src/astrophoto/mcp/tools/node_tuning.py`
- 修改 `src/astrophoto/mcp/tools/workflow.py`
- 修改 `src/astrophoto/workflow/canvas/routes.py`
- 修改 `src/astrophoto/workflow/canvas/schemas.py`
- 修改 `src/astrophoto/workflow/canvas/service.py`
- 修改 `src/astrophoto/workflow/execution/artifacts.py`
- 修改 `src/astrophoto/workflow/execution/executor.py`
- 修改 `src/astrophoto/workflow/execution/routes.py`
- 修改 `src/astrophoto/workflow/execution/service.py`
- 修改 `src/astrophoto/workflow/preview/cache.py`
- 修改 `src/astrophoto/workflow/preview/routes.py`
- 修改 `src/astrophoto/workflow/preview/schemas.py`
- 修改 `src/astrophoto/workflow/preview/service.py`
- 修改 `src/frontend/src/host/canvasActions.ts`
- 修改 `src/frontend/src/host/canvasBridge.ts`
- 修改 `src/frontend/src/host/onlineCanvas.ts`
- 修改 `src/frontend/src/node_components/preview/DeclaredPreview.tsx`
- 修改 `src/frontend/src/node_components/preview/graph.ts`
- 修改 `src/frontend/tests/components/CanvasReview.test.ts`
- 修改 `src/frontend/tests/host/canvas-bridge.mjs`
- 修改 `src/frontend/tests/host/onlineCanvas.test.ts`
- 修改 `tests/backend/test_declarative_preview.py`
- 修改 `tests/host/declarative_execution.py`
- 修改 `tests/integration/test_canvas_api.py`
- 修改 `tests/integration/test_canvas_binding.py`
- 修改 `tests/integration/test_canvas_broker_edges.py`
- 修改 `tests/integration/test_canvas_direct.py`
- 修改 `tests/integration/test_canvas_receipts.py`
- 修改 `tests/integration/test_node_components.py`
- 修改 `tests/integration/test_workflow_direct.py`
- 修改 `tests/integration/test_workflow_execution_api.py`
- 修改 `tests/mcp/domains/canvas/test_canvas_selection.py`
- 修改 `tests/mcp/domains/workflow/test_workflow_tools.py`
- 修改 `tests/mcp/protocol/connection/test_entry_handshake.py`
- 修改 `tests/mcp/protocol/connection/test_http_sessions.py`
- 修改 `tests/mcp/protocol/discovery/test_disclosure.py`
- 修改 `tests/mcp/support.py`
- 修改 `tests/packaging/test_contents.py`
- 修改 `tests/packaging/test_mcp_service_boundary.py`
- 新增 `src/frontend/tests/host/canvas-tuning.mjs`
- 新增 `src/frontend/tests/host/canvasPreviewBridge.test.ts`
- 新增 `tests/integration/test_canvas_preview_direct.py`
- 新增 `tests/integration/test_workflow_declared_artifacts.py`
- 新增 `tests/mcp/domains/canvas/test_node_tuning.py`

## Feature 记录

相对当前 Feature 修改 log.md、plan.md、phase3/plan.md、phase3/step-3.3.md、phase3/step-3.3-implementation.md、phase3/step-3.3-tests.md。新增 phase3/step-3.3-progress.md、phase3-test/migration.md、phase3-test/report.md 和 phase3-test/review.md。未恢复原 3.4、3.5。

## Phase 3 Test 实施时追加

**尚未开始测试迁移。** 保留上面的 Step 3.3 基线和历史改动。后续写入本轮实际 BEFORE、工作树差异、新增文件及收集证据。当前计划在 2a62dbff 上核对。阶段审查另从 b49af411 起追溯，排除素材与设备提交 6d936aaa。

| 步骤 | 原有证据或缺口 | 计划补齐与保留理由 |
| --- | --- | --- |
| PT3.1 | 3.0 临时算法探针，已有 V3 和公共接口测试 | 新增软件 tests，保留根测试树的公共断言。比较独立、全量与 CI 的实际收集集合，检查发行包排除 |
| PT3.2 | 3.1 临时页面替身和 3.2 的 24 组设计 | 增加原生图往返、Patch、渲染计数、参数、故障隔离及回执。按 W01–W24 追踪 |
| PT3.3 | 现有单图、配对、缓存、恢复和端口前缀 | 保留单元反例，追加移植到真实多端口与序列计算的 P/I/D 组合 |
| PT3.4 | HTTP、原生队列、受管 FITS 和撤下的旧编辑测试 | 保留独立职责。按 R/C 记录替身、真实 executor 和实机证据，不恢复旧 MCP 调用 |
| PT3.5 | canvas-bridge 会开侧栏，canvas-tuning 依赖现成画布 | 增加独立空白构图与不开侧栏的完整流程。旧脚本保留混合图与原生专项 |

### 本轮测试去向

| T 项及子项 | 原文件和函数 | 原行为断言 | 保留、迁移或删除理由 | 新文件和函数 | 实际收集与执行结果 |
| --- | --- | --- | --- | --- | --- |
| T00 | Step 3.0 临时计算探针 | 配准、叠加等算法 | 新增可持久运行的数值与失败断言 | src/astrophoto_software/test/tests/ 的 test_registration.py、test_alignment_stack.py、test_background.py、test_stretch_color.py、test_denoise.py、test_batch.py | 142 项独立收集，pt31 通过 |
| T01–05 | src/frontend/tests/host/onlineCanvas.test.ts、WorkflowCacheRecovery.test.ts | 已有命名、隐藏、重连 | 原样保留并扩展 | 同目录 workflowDocument.test.ts、workflowRendering.test.ts，tests/integration/test_canvas_drafts.py 走真实代理 | pt32 两组通过 |
| T05–06 | src/frontend/tests/components/DeclaredPreview.test.ts、DeclaredSelectors.test.ts、NodeSearch.test.ts | 原有空态、选区、检索保留 | 增加双节点、首次点选、两软件和超时 | 三个原文件新增断言，tests/nodes/test_declarative_registration.py 增加历史输出资格检查 | test-final、cached 通过 |
| T07–09 | tests/integration/test_canvas_preview_direct.py、test_node_components.py | 乘法、失败恢复、HTTP 互访 | 全部保留 | 同目录 test_canvas_tuning_workflows.py、test_canvas_preview_sequences.py 增加多帧、错端口和不同算法 | pt33 通过 |
| T10–11 | src/frontend/tests/host/workflowActions.test.ts、tests/integration/test_workflow_direct.py、test_workflow_declared_artifacts.py | 保存、旧修订、单图 | 增加同名保存、重放后查询、两张正式输出 | 各原文件及 tests/host/declarative_execution.py | pt34、cpu3 通过 |
| T12–14 | src/frontend/tests/host/canvas-tuning.mjs | 原乘法、任务与头部检查 | 保留并增加解码和断线查询，公共调用抽到 canvas-client.mjs | 同目录 canvas-drafts.mjs、canvas-e2e.mjs 和 tests/host/canvas_samples.py | 样本已生成，脚本未实跑 |

逐项记录完整路径。有意删除的旧断言也要列出替代行为和拒绝旧入口的负例。新增测试没有旧函数时标明全新覆盖。发现原断言仍有独立消费者时保留并独立执行。

### 本轮起点 2026-12-15

main 2a62dbff3a3bd1105b27f249c853da52916b0e11，暂存区空。仅有本 Feature 的 11 份计划与记录变更。证据根 .artifact/phase3-test/20261215-033527/，before-python.log 收集 2025 项。原有测试全部保留。

### 文件及收集差异

- 生产代码仅改 src/astrophoto/workflow/comfy.py。配置和说明为 AGENTS.md、docs/development.md、pyproject.toml、.github/workflows/ci.yml、src/frontend/tests/README.md。新增软件测试目录的辅助文件为 __init__.py、cases.py、conftest.py、README.md。无删除。
- 根 pytest 2025 → 2175。独立 142 个测试 ID 全在根收集中。其余 8 个来自注册 1、草稿 1、视觉序列 3、判断 2、任务双输出 1。原有设备用例 camera_id 由 uuid4 生成，收集名称变化但用例仍在，未修改该模块。前端收集 63 → 65 个文件，仅新增 workflowDocument、workflowRendering。
- PT3.1 登记与预览用例 ID 由 cases.ALL 展开。下列名称均加 Test 前缀，除两项 Stack 外均另跑 Batch，逐个对应 test_schema、test_native_and_preview 以及 1、17、100 帧 test_batch_parity。完整 ID 在 nodes-collect.log。

| 类型 | 输入 → 输出 | 独立校验 |
| --- | --- | --- |
| StarAlignment | image、reference → result、mask | test_fixed_reference、test_unmatchable、test_selection_reference_alignment_stack |
| MedianStack、SigmaClippingStack | frames → result，Sigma 另有 rejection_map | test_median、test_rejection_denominator |
| BackgroundExtraction | image → result、background | test_sky_model、test_manual_points_override_grid、test_partial_failure_and_interrupted_publication |
| LinearStretch、AsinhStretch、LogStretch、GammaStretch | image → result | test_curve 与非法白场 |
| ColorBalance、Saturation、Contrast | image → result | test_rgb |
| GaussianDenoise、MedianDenoise、BilateralDenoise、UnsharpMask | image → result | test_noise_edges_and_missing_pixels、test_spatial_scale_only |
