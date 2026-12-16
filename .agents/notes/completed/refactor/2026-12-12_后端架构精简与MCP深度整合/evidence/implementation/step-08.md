# Step 08 工作流直连与综合审查整改

2026-12-12。main，BEFORE `cbabb1d1231e23f89afe14a98b514e07408a1cc0`。工作树包括本步首轮实现和[整改计划](../../plan-03-review-remediation.md)对应变更。自动化及主要实机链路通过，待用户决定提交。参见[综合审查](step-00-08-review.md)和[首审](step-08-review.md)。

## 实现

- P1-01 按 A 执行。预检将项目节点 ID、计数、影响令牌和原选择保存在确认记录。更新在保存后计算路径，删除在移除前计算路径，均复用事务内真实父链。公开 HTTP 在路由边界移除内部字段。真实 SQLite 用例覆盖祖先改名、移动、旧路径被另一节点占用、对象消失、影响变化。损坏路径分别报 PROJECT_NODE_UPDATE_UNCONFIRMED 和 PROJECT_REMOVE_UNCONFIRMED。
- P1-03 按 C 执行。管理域使用当前服务的注册和就绪信息，租约留在执行工作的线程。续页和确认仍校验各自的业务对象、查询与期限。导入和追加每次仅提交一次，task 等于完整 operation_id，拒绝复合凭据和 IMP 短号。宿主和协议两层的状态模型损坏均按 INVALID_RESPONSE 处理。取消缓存只以任务号索引，容量 256，原生任务状态优先。旧传输构造参数、专属探针和镜像按计划留 Step 09 收口。
- P1-04 移除 CanvasClient 和 WorkflowClient 的生产装配及类定义。9 个页面命令走协议选页、CanvasCalls、共享 broker 与页面 WebSocket。3 个队列工具走 WorkflowCalls、WorkflowExecution、HostQueue。原生队列只接受本机地址，每次调用后关闭客户端。公开 HTTP 路由继续独立提供服务。

## 旧断言与覆盖

| 原用例或组 | 数量 | 当前承接与验证 |
| --- | ---: | --- |
| tests/mcp/domains/workflow/test_workflow_tools.py 中的 12 个测试函数及参数化分支 | 27 | 原名保留。用注入替身验证提交、未确认与部分回执、状态和取消回显、错误任务、产物 ID、清理状态、文件可用性。损坏的宿主 JSON 在 test_workflow_direct 的真实 aiohttp 客户端边界另测 |
| test_workflow_selection_and_dispatch_still_use_http | 1 | test_workflow_selection_and_dispatch_share_the_live_page 验证默认选页按 inspect、workflow_list 顺序执行 |
| test_tool_and_transport_events_reach_the_host_sink | 1 | test_direct_workflow_events_reach_the_host_sink 验证直连事件，test_http_transport_retains_trace_and_sanitizes_failure 保留传输追踪和异常脱敏 |
| 合计 | 29 | 原失败场景均有承接，全部通过 |

新增 tests/integration/test_workflow_direct.py，覆盖九种页面命令、同号重放与冲突、共享 HTTP 票据、无页面任务回查、真实本地队列替身、产物归属、原生图片和登记文件、关闭与等待取消、缓存淘汰和开库后回查。实际运行中的取消请求先返回 in_progress，后续回查单独断言。

| 域 | 数量 | 主要证据，路径相对 tests/ |
| --- | ---: | --- |
| 设备与组合 | 10 | integration/test_equipment_direct.py、mcp/domains/equipment |
| 素材及导入 | 16 | integration/test_library_direct.py、integration/test_import_direct.py |
| 项目 | 10 | mcp/domains/projects/test_writes.py、integration/test_direct_services.py |
| 画布及节点 | 11 | integration/test_canvas_direct.py、integration/test_canvas_receipts.py |
| 工作流 | 12 | integration/test_workflow_direct.py、mcp/domains/workflow |
| 合计 | 59 | 门禁按 08 检查工具集合及旧客户端别名，另保留四个发现入口。原生 ComfyUI 队列 HTTP 和页面通信仍在使用 |

## 自动化

- 初次全量 1812 通过、2 失败、59 跳过。项目公开路由序列化测试改为先执行真实路由投影，并明确检查内部目标 ID 未暴露。管理 Skill 测试改为核对完整 UUID、手工核查和禁止重发。
- 最终执行 `uv run --frozen pytest -q --tb=short -rs -p tests.library_http_report --library-http-report .artifact/mcp-integration/08/codex/final/http.json --junitxml=.artifact/mcp-integration/08/codex/final/results.xml`，退出码 0，1873 项，1814 通过、59 跳过，耗时 257.17 秒。五个管理分组 HTTP 68/68。55 项 Siril CLI、3 项跨盘仍跳过，1 项真实宿主测试另跑通过。全量运行期间进一步加强的取消状态与存储错误断言已另跑相关 73 项，均通过。
- Ruff、前端 typecheck、lint、构建检查、代理、设计检查通过。Vitest 51 文件 424 项通过。清单重生后 127 条 HTTP 定义、59 个业务工具。
- 原独立审查者复核提出损坏路径、导入状态异常、取消及日志测试缺口。已按意见修正并复测。二次复核确认异常分类及日志承接，最后提出的运行中取消测试已补齐。

## 真实宿主

- 重启隔离 CPU 宿主 8188，8765 完成发现；未开库且无页面时查未知任务返回 unknown。用户准备侧栏后，在空白测试页面经真实 MCP 调用了全部 12 个工作流工具。导入合成工作流，回读修订，错误修订改名返回 FILE_CONFLICT，使用正确修订改名成功，再打开、执行、按请求号回查、读取产物。新建空白工作流并另存成功。
- 任务 A `2b14d5a5-1725-4e1d-883c-441db5d2ea04` 完成，PNG 产物可用，完成后取消返回 false。任务 `1cfa2107-7138-4528-96d3-a466c3aa5cfb` 已发出取消且最终仍完成，产出 8 个临时预览。多步任务 `903a0905-f5f7-4222-b81c-d06db58a4163` 取消被接受，按请求号回查为 cancelled，产物 0。
- 对打开的文件删除返回 WORKFLOW_OPEN。用户授权后关闭 A、B 两个测试标签，逐个核对修订并清理 step08-cbabb1-A.json、step08-cbabb1-B.json、step08-cbabb1-save.json。再次列举前缀匹配 0 条。保留当前空白页面、宿主任务历史与临时预览。
- 列表同步故障 partial 使用测试替身验证。用户界面观感、Step 06 完整真实项目链和 Step 07 真实节点 PNG 比较仍未确认。其余综合审查事项按既有记录跟踪，Step 09 待实施。

## 影响文件

相对仓库根目录。已合并更新的 AGENTS.md 仅本 Feature 条款属于本步。其他并行修改保留。另更新 Feature 的 log.md、issues.md 和本报告。

- `.agents/skills/mcp-develop/SKILL.md`
- `AGENTS.md`
- `docs/api/inventory.json`
- `docs/api/mcp/contracts.md`
- `docs/api/mcp/examples.md`
- `docs/architecture.md`
- `docs/development.md`
- `docs/modules/mcp.md`
- `docs/modules/workflow.md`
- `src/astrophoto/assets/projects/routes.py`
- `src/astrophoto/assets/projects/schemas.py`
- `src/astrophoto/assets/projects/service.py`
- `src/astrophoto/host/services/__init__.py`
- `src/astrophoto/host/services/canvas.py`
- `src/astrophoto/host/services/equipment.py`
- `src/astrophoto/host/services/imports.py`
- `src/astrophoto/host/services/library.py`
- `src/astrophoto/host/services/projects.py`
- `src/astrophoto/mcp/api/canvas.py`
- `src/astrophoto/mcp/api/errors.py`
- `src/astrophoto/mcp/api/projects/views.py`
- `src/astrophoto/mcp/api/workflow.py`
- `src/astrophoto/mcp/operations/equipment/deletion.py`
- `src/astrophoto/mcp/operations/equipment/groups.py`
- `src/astrophoto/mcp/operations/equipment/records.py`
- `src/astrophoto/mcp/operations/library/assets.py`
- `src/astrophoto/mcp/operations/library/calibration.py`
- `src/astrophoto/mcp/operations/library/deletion.py`
- `src/astrophoto/mcp/operations/library/imports.py`
- `src/astrophoto/mcp/operations/library/subframes.py`
- `src/astrophoto/mcp/operations/projects/deletion.py`
- `src/astrophoto/mcp/operations/projects/references.py`
- `src/astrophoto/mcp/operations/projects/tree.py`
- `src/astrophoto/mcp/protocol/binding.py`
- `src/astrophoto/mcp/protocol/confirmations.py`
- `src/astrophoto/mcp/protocol/pagination.py`
- `src/astrophoto/mcp/server.py`
- `src/astrophoto/mcp/skills/astrophoto-management/SKILL.md`
- `src/astrophoto/mcp/tools/library/imports.py`
- `src/astrophoto/mcp/tools/workflow.py`
- `src/astrophoto/workflow/execution/routes.py`
- `src/astrophoto/workflow/execution/service.py`
- `tests/backend/test_projects.py`
- `tests/integration/test_canvas_binding.py`
- `tests/integration/test_canvas_direct.py`
- `tests/integration/test_direct_services.py`
- `tests/integration/test_equipment_direct.py`
- `tests/integration/test_import_direct.py`
- `tests/integration/test_library_direct.py`
- `tests/integration/test_library_mcp.py`
- `tests/integration/test_mcp_runtime.py`
- `tests/integration/test_unified_asset_removal.py`
- `tests/mcp/domains/equipment/test_equipment.py`
- `tests/mcp/domains/equipment/test_equipment_names.py`
- `tests/mcp/domains/library/test_calibration.py`
- `tests/mcp/domains/library/test_catalog.py`
- `tests/mcp/domains/library/test_contracts.py`
- `tests/mcp/domains/library/test_import_recovery.py`
- `tests/mcp/domains/library/test_imports.py`
- `tests/mcp/domains/pagination/test_short_continuation.py`
- `tests/mcp/domains/projects/test_deletion.py`
- `tests/mcp/domains/projects/test_reads.py`
- `tests/mcp/domains/projects/test_writes.py`
- `tests/mcp/domains/workflow/test_workflow_tools.py`
- `tests/mcp/protocol/connection/test_http_sessions.py`
- `tests/mcp/protocol/skills/test_management_skill.py`
- `tests/mcp/runtime/host_binding/test_instance_guard.py`
- `tests/mcp/runtime/logging/test_log_handover.py`
- `tests/mcp/support.py`
- `tests/packaging/test_mcp_service_boundary.py`
- `src/astrophoto/host/services/workflow.py`
- `tests/integration/test_workflow_direct.py`
