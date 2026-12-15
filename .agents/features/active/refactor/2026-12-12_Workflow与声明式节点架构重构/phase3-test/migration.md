# Step 3.3 迁移与断言去向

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
