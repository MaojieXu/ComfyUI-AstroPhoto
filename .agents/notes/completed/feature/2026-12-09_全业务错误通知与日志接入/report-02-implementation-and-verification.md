# 实施与验证报告（共享边界与 P0 分支）

本报告记录按 [指南](guide_prompt.md#当前任务实施全业务错误通知与-sqlite-诊断接入) 实施的第一批业务代码。基线为 HEAD `021b175a` 加当前工作树（含统一诊断基础 Feature、Extract 试点和在途修改）。本轮按指南「先稳定共享契约，再优先处理账实不符、启动无证据和可能卡死的分支」落地，未完成 201 组详表的逐入口覆盖；剩余项在文末按业务线登记。

## 覆盖结论

| 业务入口 / 清单项 | 状态 | 事件与回执证据 | 检查 | 剩余 |
| --- | --- | --- | --- | --- |
| HTTP 请求体类型错误（contract.py 适配器）— H07、events-07 | 已适配 | 非字符串路径 / 非整数修订号在输入适配层成为 `422 INVALID_REQUEST`，不再冒泡成 `INVALID_STORAGE_PATH` / `409 REVISION_CONFLICT`；`error.stage`、`error.reason_code` 随信封返回 | `tests/integration/test_http_dispatch.py`、`tests/integration/test_storage_api.py`、`tests/backend/test_projects.py`、`tests/backend/test_catalog_query_contract.py` | 无 |
| HTTP 错误信封共享出口 — events-07、notification-plan「复制字段」 | 已适配 | 已记录失败的错误信封附 `error.event_id`、`error.stage`、`error.reason_code`，响应统一带 `X-Request-ID`；契约见 `docs/api/README.md` | 上述集成用例 + 真实宿主见下文 | 前端显示/复制 UI 未改（见剩余项） |
| 原生路由失败证据 — U06、MCP-02、events-06 | 已适配 | `/mcp`、`/mcp/retry` 的 403 由 `note_native_failure` 交给分发层记录真实码、阶段和原因，返回标准信封与请求号；不再记成 `INTERNAL_STORAGE_ERROR/handler_exception` | `tests/integration/test_http_dispatch.py::test_native_denial_records_the_real_code_and_request_id`、真实宿主 | 私有镜像拒绝的按目标准入归并仍待通用机制 |
| MCP 工具账本终态 — MCP-12、events-08 | 已适配 | 回执 `state`、`status`、`items[].status` 共同决定终态：`partial` / `failed` / `rejected` / `cancelled` / `unconfirmed` 不再记 `succeeded`；取消不带失败角色，部分完成原因记为 `receipt_items_failed` | `mcp/tests/runtime/logging/test_runlog.py` | 未逐一用真实 partial 导入回执验证（见剩余项） |
| MCP 状态读取被记成受理 — events-08 P3 | 已适配 | `import_status` 的 `operation.receipt` 记为 `succeeded`，受理仍记 `accepted` | 同上 | 无 |
| MCP 域客户端丢弃编号 — MCP-08、P1-8 | 已适配 | `library` / `equipment` 重映射错误时保留 `request_id`、`event_id`，并附加 `stage=`、`reason_code=`；真实工具错误已复现 | 真实 MCP 调用（下文） | 其余域客户端未逐一核对 |
| 导入收尾失败终态 — I06/I07、events-02/04 | 已适配 | 终态在暂存清理前持久化；清理失败保持 `completed`、`receipt.cleanup_pending=true`，并另记一条关联 `operation.transition` 失败（`temporary_cleanup_failed`，按 errno 分类）。集合缺失仍按 `RECOVERY_REQUIRED` 失败，保留原用例 | `tests/backend/test_source_scan.py`、`tests/integration/test_photography_library.py` | 真实导入的清理注入与启动恢复未运行 |
| 预览锁无限等待 — events-05、S7 | 已适配 | 等待正式结果发布锁最多 30 秒，超时返回 `STORAGE_BUSY`（原因 `result_cache_busy`），避免线程永久占用 | `tests/backend/test_preview_display.py` | 客户端断开感知、真实长任务争用未验证 |
| 前端共享客户端证据 — events-07 | 部分适配 | `ApiError` 保留 `eventId`、`stage`、`reasonCode`，并从 `X-Request-ID` 回填请求号；`httpError` 不再因缺少 `json()` 抛 `TypeError` | `frontend/tests/components/ErrorBoundaries.test.ts` | 详情/复制 UI 与 `errors.unknown` 兜底未改 |
| 通知持久化 — events-10、notification-plan | 未实施 | 未登记 `notification.presented` 或等价事件；前端呈现出口尚未上报 | 无 | 完整设计仍待用户确认后实施 |
| 其余 13 条业务线 | 未实施 | 详表条目未逐项改写；共享出口已能承接新增领域证据 | 无 | 按 `event-adaptation-inventory.md` 分包继续 |

## 变更说明

1. **输入适配与信封。** `astrophoto/api/contract.py` 的路径/修订号校验改为抛 `ValueError`，由 `RouteSpec._input` 转成 `INVALID_REQUEST`；领域模型直接构造仍得到原有具体码。`astrophoto/api/errors.py` 增加可选 `evidence`，信封增 `stage`、`reason_code`，并统一 `X-Request-ID`。
2. **原生路由。** `astrophoto/api/dispatch.py` 增加 `note_native_failure`；`native_handler` 在原生处理器声明失败时自行记录主事件并返回标准信封，`observe` 的兜底使用回执携带的阶段/原因。`astrophoto/host/mcp_runtime.py` 的两个拒绝分支声明 `UNAUTHORIZED_STORAGE_OPERATION / authorize`。
3. **MCP 账本。** `mcp/src/astrophoto_mcp/runtime/runlog.py` 用 `_receipt_outcome` 统一判定；`record_operation` 增加终态参数。`api/errors.py` 暴露 `error_evidence`，`library/errors.py` 与 `equipment/client.py` 保留并附加编号与阶段。
4. **导入终态。** `astrophoto/assets/imports/service.py` 将 `_clear_staging` 移到终态持久化之后；失败只补 `cleanup_pending` 并另写关联事件，不覆盖已提交的复制结果。
5. **预览锁。** `astrophoto/workflow/preview/file_chain.py` 增加 30 秒上限和 `FailureEvidence("preview_lock", "result_cache_busy")`。
6. **前端证据。** `frontend/src/api/client.ts` 在 `ApiError` 上保留 `event_id`、`stage`、`reason_code` 和 `X-Request-ID`；`js/main.js` 已重建。
7. **文档。** 更新 `docs/api/README.md`（错误信封）、`docs/modules/diagnostics.md`（HTTP/MCP 证据）、`docs/modules/workflow.md`（预览锁上限）、`docs/modules/storage.md`（导入收尾）、`docs/modules/mcp.md`（诊断已实施与回执终态）。

## 检查命令与结果

| 命令 | 结果 |
| --- | --- |
| `uv run pytest tests/backend tests/nodes -q` | 835 passed, 57 skipped |
| `uv run pytest tests/integration -m "not host" -q` | 330 passed, 1 skipped, 1 deselected |
| `uv run pytest -c mcp/pyproject.toml mcp/tests -q` | 385 passed |
| `pnpm -C frontend exec vitest run` | 50 files, 432 passed |
| `pnpm -C frontend typecheck` | 通过（无输出） |
| `pnpm -C frontend lint` | 通过（无输出） |
| `pnpm -C frontend build` | 通过，更新 `js/main.js` |
| `uv run ruff check astrophoto extension nodes mcp/src mcp/tests scripts tests __init__.py` | All checks passed（`nodes/` 不存在，与既有命令一致） |
| `uv run pytest tests/packaging/test_document_navigation.py -q` | 4 passed |

## 真实宿主验证（隔离开发宿主 8188 / MCP 8765）

- 基线：`GET /astrophoto/v1/status` 返回 `status=ok`；开库后 `storage=ready`、`capabilities.diagnostics={available:true,reason:null}`。
- 输入错误信封：`PATCH /astrophoto/v1/storage/settings` 传字符串修订号得到 `422 INVALID_REQUEST`，`error.event_id=66950ee4-b5eb-465e-b7fe-6a2d597c3cf2`、`stage=validate_input`、`reason_code=validate_input`，`request_id=6b8606a7-a7ab-45db-8f00-b970f20c8bc8`。按 `event_id` 与 `request_id` 调用 `POST /astrophoto/v1/diagnostics/get` 均返回 `status=found` 和同一条 `http.request rejected`。
- 原生拒绝：无同源头的 `POST /astrophoto/v1/mcp/retry` 返回 403 标准信封，`error.code=UNAUTHORIZED_STORAGE_OPERATION`、`event_id=482673d7-e21f-484f-a785-195e3c639c15`、`request_id=8b919a6c-8802-46c4-b137-d8d68b7984e7`；内置 MCP `diagnostics_get(kind="request_id")` 返回同一条主故障（`stage=authorize`），未见无效事件。
- MCP 工具错误：`library_import_status(task="IMP-00000000")` 返回 `OPERATION_NOT_FOUND`，错误文本包含 `stage=validate_input reason_code=validate_input request_id=f3147146-f096-479a-88ca-c9062fc9ac73 event_id=405199e9-cf07-4391-9e19-e5eb335bc545`；`diagnostics_search(source="mcp.tool")` 返回对应 `mcp.tool failed / execute_tool / MCP_TOOL_EXECUTION_FAILED`（事件 `1c3203cf-047d-492c-81f6-c032efd23a30`）。
- 未执行：真实导入收尾注入、预览锁争用、partial 导入的 MCP 终态、用户界面预览与复制。

## 开发数据根重建

- 核实目标：8188 实例，实际数据根 `C:\Users\Administrator\.astrophoto`。开库返回 `RECOVERY_REQUIRED`：`config/manifest.json` 与 `config/settings.json` 缺失；根内仅有 `runtime/logs/mcp/` 的 2707 个旧 JSONL（约 40 MB），按诊断契约会阻止建立 SQLite（`legacy_files_present`）。
- 按项目 v0.01 开发期重建规则清空该数据根并重新开库；重建后 `storage=ready`、诊断可用。未触碰数据根外的原始素材。
- 宿主以 `main.py --cpu --listen 127.0.0.1 --port 8188` 重启，日志写入系统临时目录。

## 剩余问题

1. **通知持久化。** `notification.presented`（或等价事件）、按通知查运行/原因、离线补报均未实现；需要先确认事件字段与呈现编号策略。
2. **前端显示与复制。** 节点详情已可复制；任务/存储/诊断对话框尚未把 `event_id`、`stage`、`reason_code` 纳入复制内容，`errorText` 仍以 `errors.unknown` 兜底。属用户可见改动，需确认文案与落点后实施。
3. **私有镜像拒绝。** `_private_rejection` 仍绕过 `observe` 的逐请求证据，60 秒全局限频未按入口/目标归并，响应无 `event_id`。
4. **逐业务线覆盖。** `event-adaptation-inventory.md` 的 201 组、两轮增补的 23/47 项尚未逐项标为已适配或合并；本轮只处理指南优先项。
5. **运行验证缺口。** 真实导入收尾注入、预览锁争用与断开、partial/取消的 MCP 回执终态、诊断不可用时前端复制、用户预览均未执行；`tests/integration -m host` 未运行。
6. **未改动范围。** Siril 专属链路未纳入；`docs/api/http/contracts.md` 的生成清单与 `inventory.json` 未因本轮字段扩展重新生成（信封字段不属于路由清单）。
