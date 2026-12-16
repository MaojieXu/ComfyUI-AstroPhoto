# 报告 01 附页：独立核对的补充证据

本文件补充[接入矩阵](report-01-integration-audit.md)，不替代它。并行运行时两个 Agent 写入了同一报告路径，正式矩阵以 `report-01-integration-audit.md` 为准；本页只保留该矩阵未列、且由本轮独立验证的结论。全部为只读静态核对，未启动 ComfyUI、未运行测试。

## 1. 快照

- HEAD `d34dfa12`；核对窗口 2026-12-09T08:05Z–08:17Z。
- 工作树在窗口内持续变化：`mcp/src/astrophoto_mcp/{api,tools}/diagnostics.py` 于 08:08Z 出现；`workflow/node_definition.py` 08:11Z 的中间态缺少 `_take_event_attrs/_record_failure/_submission_receipt`，08:13Z 补齐；`mcp/src/astrophoto_mcp/runtime/runlog.py` 08:07Z 改为 `McpEventSink`，`host/extension.py:80` 已注入 `make_event_sink(runtime.runlog)`。涉及在建文件的结论均以该快照为准。
- 实测分母：`route_specs(SimpleNamespace(mcp=None, processing_bundle=None))` 返回 129 条，Siril 另 15 条，合计 144（含 `/status`）；`@server.tool` 注册 77 个；`node_id=` 声明 71 个。

## 2. 矩阵未列的已验证缺陷

### 2.1 前端上报端点必 500（已实测）

`astrophoto/system/diagnostics.py::report` 成功路径返回 `{status, event_id}`，`astrophoto/system/schemas.py::FrontendReportResponse` 把 `request_id` 声明为必填。用项目内 pydantic 直接校验该返回值：

```
ValidationError: request_id Field required
input_value={'status': 'accepted', 'event_id': '1111...'}
```

`api/dispatch.py::dispatch_json` 先 `spec.serialize` 后 `success`，异常落入 `except Exception` 分支 → 500 `INTERNAL_STORAGE_ERROR`。矩阵把它记为“静态推断”，此处升级为已复现的模型级事实。

### 2.2 重置失败的事件号不会到前端

`storage/lifecycle.py::_finish_reset` 的 `finally` 中，`_apply_reset_outcome(...)` 先把 `_failure_envelope(failure)` 快照写入 `self._reset["error"]`（`lifecycle.py:441-455`），随后才 `record(...)` 并把 `event_id` 写回 `failure.details`（`lifecycle.py:398-410`）。因此 `storage.reset` 失败的用户回执 `reset.error` 永不含 `event_id`，与 `storage.open` 的行为不一致（后者由 `_status_locked` 延迟构造 envelope，能带上编号）。

### 2.3 重置没有阶段事件，且重置窗口内的事件会被丢弃

- `_report_reset`（`lifecycle.py:308-318`）只更新内部步骤与 journal，不写 `progress` 事件；`storage.reset` 只有 `started` 与 `finished`。
- `bootstrap` 把 `on_reset=runlog.detach`（`host/bootstrap.py:69-71`）交给生命周期；`detach()` 会 `bind(None)`（`system/runlog.py:216-231`）。在 detach 到 `_open_reset_result` 触发 `on_ready → attach` 之间，`record()` 因 `_writer_for()` 为空直接返回 `None`。该窗口内任何并发 HTTP 失败或任务事件都不会落库，也不计数为丢弃。

### 2.4 现有测试锁定的是旧契约，不能当作覆盖证据

- `tests/integration/test_diagnostics.py:17` `from astrophoto.system.routes import export_diagnostics` —— 该函数在新 `routes.py` 中已不存在；文件内断言 `errors.json`、`manifest["counts"]`、`raw_siril_included` 等旧 ZIP/manifest 结构。
- `tests/backend/test_runlog.py` 仍断言 JSONL 目录、`.active` 锁与 `event/phase` 行字段；新写入器是 SQLite（`system/log_store.py`），且 `runlog.attach` 已不写文件。
- 结论：闭环阶段必须整体改写这两处，不能按“已有测试”计入 S1–S4。

### 2.5 客户端丢弃全部可回查编号

`frontend/src/api/client.ts::httpError` 只读响应体 `request_id`；`error.event_id` 与响应头 `X-Request-ID` 都不读，`ApiError` 也没有对应字段。`api/dispatch.py:190-205` 对所有非 native 响应写 `X-Request-ID`，对错误信封写 `error.event_id`。因此除 `useStorageLifecycle`（直接读 `error.event_id`）外，其余页面拿不到任何可回查编号，即使后端已经提供。

### 2.6 词条缺失集合（实测）

把 `error_catalog.ERRORS` 与 `frontend/src/i18n/locales/{en,zh}/sidebar.json` + `extension/siril/frontend/locales/{en,zh}/siril.json` 取差集，两侧均缺 5 个码：

`DIAGNOSTICS_UNAVAILABLE`、`DIAGNOSTICS_REPORT_RATE_LIMITED`、`FRONTEND_COMPONENT_FAILED`、`FRONTEND_NETWORK_FAILED`、`FRONTEND_RESPONSE_DECODE_FAILED`

`SIRIL_GUI_ONLY` 有词条但未登记目录，实测 `spec_for("SIRIL_GUI_ONLY") == ErrorSpec(422, "input", "WARNING", public=False)`。

## 3. 与正式矩阵的口径差异

| 项 | 本页 | 矩阵 | 说明 |
| --- | --- | --- | --- |
| HTTP 分母 | 144（含 `/status`） | 141 | 差异来自是否计入 MCP 代理与 status 路由；矩阵按“业务路由”口径 |
| MCP 工具 | 77（含 2 个诊断） | 73 + 2 | 77 是 `@server.tool` 全量（含 discovery 3 与 `connect` 1） |
| 前端通知区域 | 9 | 6 类出口 | 本页按侧栏页面 + 节点/任务/存储/诊断/画布计 |

口径不同不影响逐行结论；实施时以正式矩阵的行项目为准，编号与证据以本页为准。
