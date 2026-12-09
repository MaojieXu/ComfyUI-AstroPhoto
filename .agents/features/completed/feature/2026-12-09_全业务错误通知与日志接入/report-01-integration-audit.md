# 报告 01：业务运行、通知与 MCP 回查接入盘点

只读调查。未修改生产代码、测试、库数据或生成产物，未启动 ComfyUI，未运行任何 Python/前端测试。所有「验证状态」均为静态核对结论。

## 1. 调查快照与方法

| 项 | 值 |
| --- | --- |
| 调查时间 | 2026-12-09 02:05–02:20（UTC-06:00） |
| Git HEAD | `d34dfa12`（Add the import settings widget and align the frontend with the host） |
| 工作树 | 有他人未提交改动。基础 Feature 正在同一工作树实现：`astrophoto/system/{runlog,log_events,log_store,diagnostics,schemas,routes}.py`、`astrophoto/api/{dispatch,errors,routes,contract,security}.py`、`astrophoto/storage/{lifecycle,operations,reset,history}.py`、`astrophoto/workflow/node_definition.py`、`extension/core/nodes/*`、`mcp/src/astrophoto_mcp/{server,discovery,runtime/runlog,api/*,tools/diagnostics}.py`；新增 `astrophoto/host/node_diagnostics.py`、`mcp/src/astrophoto_mcp/api/diagnostics.py`。 |
| 快照性质 | 调查期间该工作树仍在变化（`workflow/node_definition.py` 的 `_take_event_attrs/_record_failure/_submission_receipt` 在 02:13 前尚不存在，02:14 已补齐）。本报告结论以 02:20 可读源码为准，涉及在建文件的断言均标注快照时间。 |

清点来源（生产注册表，非文档）：

- HTTP：`astrophoto/api/routes.py::route_specs` 派生的各域 `routes()`。
- MCP：`mcp/src/astrophoto_mcp/server.py::create_server` 与 `tools/**` 的 `@server.tool` 装饰器、`discovery.py::register_discovery`。
- 节点：`astrophoto/workflow/node_definition.py::NodeDefinition.load` + `extension/core/nodes/*`、`extension/siril/registry.py`。
- 任务：`astrophoto/storage/operations.py`（导入任务）、`astrophoto/assets/direct_imports/service.py`（直传任务）。
- 前端：`frontend/src/**` 的通知出口（`shared/IssueNotice.ts`、`shared/Feedback.tsx`、`features/*/…Error.vue`、`features/tasks/taskState.ts`、`features/nodes/errors/*`、`features/storage/useStorageLifecycle.ts`、`features/sidebar/McpIndicator.tsx`、`host/notify.ts`）。

覆盖分母：HTTP 约 144 条（另一运行实测 `route_specs(SimpleNamespace(mcp=None, processing_bundle=None))` 129 条 + Siril 15 条，见[附页](report-01b-audit-addenda.md) §1；本报告按模块静态计得 141 条，差异来自 helper 生成的路由与 Siril 预览的漏/重计，实施以实测为准）；MCP 73 个业务工具（含诊断 2 个）+ 4 个发现入口；节点 5 个 Core + Siril Bundle；任务 2 类（导入、直传）；前端通知出口 6 类。矩阵按域抽取代表性入口，不逐条展开同构 CRUD；同构路由共享同一包装，结论见 §2.1。

配套材料：并行运行独立核对的补充证据与复现记录见[报告 01 附页](report-01b-audit-addenda.md)。本文件是正式矩阵；附页只保留本矩阵未列的事实。

无法核实的入口：真实宿主下的 `comfy_execution.utils.get_executing_context()` 取值（`astrophoto/host/node_diagnostics.py:21` 的后备链）、宿主 `execution_error` 事件的实际字段、Siril 真实 CLI 与预览、以及任何需要运行才能确认的通知时序。均留待闭环阶段。

## 2. 共享层现状（可复用的部分）

### 2.1 已建成且可直接复用

| 能力 | 入口 | 现状 | 证据 |
| --- | --- | --- | --- |
| 统一事件写入 | `astrophoto/system/runlog.py::record` / `RunLog.record` | 单线程 SQLite、批写、队列上限、丢失统计、`logging.records_lost` | `runlog.py:141-181`、`runlog.py:437-470` |
| 事件登记（名字/来源/阶段/结果/原因/属性/附件） | `astrophoto/system/log_events.py` | 20 个事件名、12 个来源、6 类结果、57 个原因码、白名单属性 | `log_events.py:20-135`、`build_event` `:283-420` |
| 关联合约 | `Correlation` + `context/origin_context/origin_fields` | trace/prompt/node/operation/request/mcp_call/preview/siril* 九个编号，任务 `_origin` 持久化 | `log_events.py:145-170`、`runlog.py:77-132` |
| HTTP 关口 | `astrophoto/api/dispatch.py::observe` | 每请求 `http.request started`；终态按状态码；`quiet` + 1s 阈值；失败事件号写入响应 | `dispatch.py:63-112`、`:166-175` |
| 错误信封携带原因事件号 | `astrophoto/api/errors.py::storage_error_response` | `error.event_id` 可选字段，保留顶层 `request_id` | `errors.py:8-17` |
| 私有 MCP 别名拒绝 | `astrophoto/api/routes.py::_private_rejection` | 403 信封 + 60s 限频 `denied` 事件 | `routes.py:122-136` |
| 任务三段事件 | `astrophoto/storage/operations.py` | `operation.queued/transition/attempt`，终态 outcome 与阶段 | `operations.py:93`、`:209-220`、`:304-333` |
| 开库事件号回传业务回执 | `astrophoto/storage/lifecycle.py` | 失败时把 `event_id` 写入 `details`，`_failure_envelope` 提为 `error.event_id` | `lifecycle.py:190-195`、`:637-647`、`:111-113` |
| 诊断查询/详情/上报/导出 | `astrophoto/system/diagnostics.py`、`routes.py` | `POST /diagnostics/{search,get,frontend-errors,export}`，runtime 作用域、`diagnostics_read/write` 授权 | `system/routes.py:30-62`、`api/security.py:62-70` |
| 选择器与投影 | `astrophoto/system/log_store.py` | 9 类编号精确查询、`event_id` 连带 cause/propagation、证据提示、游标 | `log_store.py:537-620`、`:162-172` |
| MCP 诊断工具 | `mcp/src/astrophoto_mcp/tools/diagnostics.py`、`api/diagnostics.py` | `diagnostics_search`/`diagnostics_get`，`diagnostics` 分类，`readOnlyHint` | `tools/diagnostics.py:10,32`、`api/diagnostics.py:86-107`、`discovery.py:11,25-39` |
| MCP 事件回传宿主 | `astrophoto/host/mcp_runtime.py::make_event_sink`、`mcp/.../runtime/runlog.py` | `mcp.server/mcp.http/mcp.tool/operation.receipt` 四类事件，含工具名与耗时 | `mcp_runtime.py:20-36`、`runtime/runlog.py:104-210`、`server.py:69-118` |
| 前端通知去重与详情 | `frontend/src/shared/IssueNotice.ts` | 同一签名一条宿主 toast，跨组件共享、语言切换重建、详情含「导出诊断」 | `IssueNotice.ts:26-96` |
| 开库失败通知 | `frontend/src/features/storage/useStorageLifecycle.ts` | 标题/原因/编号分列，签名去重，详情含 `event_id` | `useStorageLifecycle.ts:129-158` |
| 任务通知去重 | `frontend/src/features/tasks/taskState.ts` | `id:state` 键去重、成功清除旧错误、语言切换重建 | `taskState.ts:31-56`、`:170-186` |

### 2.2 共享层的既有缺口

1. **诊断库依附业务开库。** `RunLog.attach` 只在 `storage_ready` 里调用（`host/bootstrap.py:66-68`）。开库失败时 `runtime/logs/diagnostics.sqlite3` 根本没打开，`storage.open` 的失败事件留在内存队列里，`capabilities.diagnostics` 报 `root_not_verified`（`system/status.py:58-60`），于是**用户最需要回查的开库失败恰好不可查**。运行契约要求「验证已登记根后由诊断线程打开」，与本实现不一致。同类问题：`runtime.runlog.attach` 未在 `initialize_storage_runtime`（隔离运行时）路径之外单独提供。
2. **诊断查询响应的 `request_id` 由分发层补，但序列化先发生。** `diagnostics.search/get/report` 返回体不含 `request_id`（`system/diagnostics.py:103-116`、`:118-135`、`:129-157`），而 `SearchResponse/GetResponse/FrontendReportResponse` 把它声明为必填（`system/schemas.py:121,163,169`）；`dispatch_json` 在 `success()` 之前调用 `spec.serialize`（`dispatch.py:214-224`）。按当前源码，这三个 POST 会在输出校验处抛错并落到 `INTERNAL_STORAGE_ERROR`（`dispatch.py:296-303`）。**静态推断，需实施阶段实测**；这是 MCP 回查链路当前唯一的硬阻塞点。
3. **前端与诊断回执只对齐了一半。** 错误信封已带 `event_id`（`api/errors.py:14-15`），`httpError` 只读 `request_id`（`features/... client.ts:14-18`），`X-Request-ID` 与 `error.event_id` 均未读取；`ApiError` 无 `eventId` 字段。
4. **兜底文案仍在。** `displayError` 返回 `ApiError('unknown')`（`client.ts:6-10`），`errorText` 以 `errors.unknown` 兜底（`i18n/errorText.ts:12-14`），任务分支写死 `'unknown'`（`taskState.ts:122`）。`errors.unknown` 在中英文均为「发生未知错误。/ An unexpected error occurred.」。
5. **新增诊断错误码未落地词条。** `error_catalog.py` 已登记 5 个新码，但 `frontend/src/i18n/locales/{en,zh}/sidebar.json` 缺 `DIAGNOSTICS_UNAVAILABLE`、`DIAGNOSTICS_REPORT_RATE_LIMITED`、`FRONTEND_COMPONENT_FAILED`、`FRONTEND_NETWORK_FAILED`、`FRONTEND_RESPONSE_DECODE_FAILED`（`tests/packaging/test_error_catalog_translations.py` 的 `set(ERRORS) <= set(errors)` 当前不成立）；`MCP_TOOL_NOT_REGISTERED`、`MCP_TOOL_EXECUTION_FAILED`、`OPERATION_UNCONFIRMED`、`IMPORT_PARTIALLY_FAILED`、`PREVIEW_CANCEL_UNAVAILABLE`、`DIAGNOSTICS_RESET_BLOCKED` 既未进目录也未进词条，但已被 `log_events.py`/`runtime/runlog.py` 当作码使用，`spec_for` 会回落为 `input/WARNING`。
6. **噪声与容量。** `quiet=True` 只覆盖 4 处（`storage/routes.py:122,135`、`system/routes.py:49`、`host/mcp_runtime.py:191`）。前端每秒级轮询的 `/storage/operations/{id}`（`features/storage/OperationProgress.vue:36`）、`/direct-imports/{id}`（`api/storage.ts` → `direct_imports/routes.py:61`）、`/assets/imports/{id}` 均非 quiet；`PUT /direct-imports/{id}/files/{entry_id}`（`direct_imports/routes.py:64`）每个文件两条事件。与 R3「正常高频轮询保持静默」不符，并影响 200 MB / 14 天预算。
7. **前端零上报。** `POST /diagnostics/frontend-errors` 无任何调用方（`grep frontend-errors frontend/src` 为空），`main.ts` 也没有组件错误边界或 `reportFrontendError`。
8. **通知本身没有持久结构。** `log_store.py` 只有 `log_events`、`log_attachments`、`log_meta` 三张表（`log_store.py:48,104,114`），没有任何通知实体。汇报计划要求「所有实际显示的业务通知均可通过 MCP 回查，可按运行查通知、按通知查原因」，当前只能回查「事件」，前端 toast 的标题、描述与呈现时间不入库；`frontend.error` 仅覆盖浏览器侧三类故障。这是一项需要用户确认存储模型的设计缺口，不能当作已实现。
9. **重置窗口丢事件且计数为 0。** `bootstrap` 把 `on_reset=runlog.detach` 交给生命周期（`host/bootstrap.py:69-71`），`detach()` 会 `bind(None)`（`runlog.py:216-231`）；在该窗口内 `record()` 直接返回 `None`，既不落库也不计入 `logging.records_lost`。重置也没有 `progress` 事件（`_report_reset` 只改内部状态，`lifecycle.py:308-318`），与「关键阶段可查」不符。

## 3. 接入矩阵

图例：编号写法 `种类:值`；「MCP 可查」指用 `diagnostics_search`/`diagnostics_get` 实际能命中的选择器；`—` 表示当前不可查。全部行的验证状态均为「静态核对，未运行」。

### 3.1 宿主、开库与重置

| 领域 / 入口 | 运行结果与场景 | 实际通知出口与文案 | 现有编号与写入 | MCP 可查 | 建议接入点 | 源码证据 / 验证状态 |
| --- | --- | --- | --- | --- | --- | --- |
| 宿主启动 | 成功 / 路由注册失败 | 无用户通知（控制台） | `host.startup` started/finished，`trace_id` | trace/event、时间搜索 | 保持；`ROUTE_REGISTRATION_FAILED` 已登记 | `host/extension.py:63,89-97`；静态 |
| 宿主关闭 | 成功 / 关库失败 | 无 | `host.shutdown` + `store_closing` | trace/event | 保持 | `extension.py:107-125` |
| 开库（自动/手动） | 成功 | 成功后 toast「就绪」流程，无错误 | `storage.open` finished/succeeded，`step` | event/request | 保持 | `storage/lifecycle.py:586,637-647` |
| 开库 | 失败（配置/DB/路径/忙碌/重置中断） | toast 标题 `storageLifecycle.failureTitle`，原因 `errors.<code>`，详情含 `event_id`、路径、备份 | `storage.open` failed + `error.event_id`，`request_id` 来自 `/storage/open` | **实际不可查**（诊断库未 attach） | `host/bootstrap.py`：验证根后独立 `attach`，生命周期 `on_ready` 只做业务绑定 | `bootstrap.py:63-72`、`lifecycle.py:190-195`、`status.py:58-60`；静态 |
| 重置 | 成功 / 失败 / 中断 | toast + 任务面板 `lifecycle-reset` 行 + 设置页；成功 toast 有备份路径 | `storage.reset` started/finished，`step`；**失败的 `event_id` 在 `_apply_reset_outcome` 快照之后才生成，当前不会出现在 `reset.error`** | event/request（重置窗口内事件会被 detach 丢弃） | 在 `_finish_reset` 先 `record` 再 `_apply_reset_outcome`；`_report_reset` 补 `progress` | `lifecycle.py:398-410` vs `:441-455`、`bootstrap.py:69-71` + `runlog.py:216-231` |
| `/status` | 诊断可用性 | 不应有通知 | `capabilities.diagnostics {available, reason}` | 无（自描述） | 前端未消费该能力值；应作为详情「暂不可查」依据 | `system/status.py:58-60` |

### 3.2 HTTP 共享分发（覆盖全部业务路由）

| 领域 / 入口 | 运行结果与场景 | 实际通知出口与文案 | 现有编号与写入 | MCP 可查 | 建议接入点 | 源码证据 / 验证状态 |
| --- | --- | --- | --- | --- | --- | --- |
| 全部 typed 路由 | 成功 | 页面内静默刷新 / 局部成功提示 | `http.request` started+finished/succeeded | event/trace/request | 保持；评估成功读请求的容量 | `dispatch.py:75,95` |
| 全部 typed 路由 | 业务失败 | `Feedback`/`IssueNotice`：toast 标题 `errors.<CODE>`，详情 `[code, requestId]` | `http.request` finished/{denied,rejected,failed}+stage+reason+`event_id` | event/request/trace | 前端读取 `error.event_id` 与 `X-Request-ID`，补阶段与「复制排查信息」 | `dispatch.py:106-112,166-175`、`IssueNotice.ts:63-78`、`client.ts:14-18`；静态 |
| 全部 typed 路由 | 取消（客户端断开） | 不应提示 | `outcome=cancelled` + `handler_exception`/`INVALID_REQUEST` | event/request | 取消语义与「失败」区分仍是同一码，建议专用 reason | `dispatch.py:100-105` |
| 轮询（任务/存储/MCP 状态） | 成功且无变化 | 静默 | 未记录（quiet） | — | 保持 | `storage/routes.py:122,135`、`mcp_runtime.py:191` |
| 轮询（任务详情/直传/导入状态） | 每次成功 | 静默（无变化） | **每条 2 事件**（非 quiet） | 噪声 | 三条路由设 `quiet=True` 或前端改用列表接口 | `OperationProgress.vue:36`、`direct_imports/routes.py:61,64` |
| 私有 MCP 别名 | 身份不符 | 前端不涉及 | `http.request denied` + `runtime_binding_rejected`（60s 限频） | event/request | 保持 | `api/routes.py:122-136` |
| native 路由（workflow 执行 3 条、MCP 状态） | 失败 | MCP 工具错误 `CODE: English`；前端画布静默 | `http.request` 有记录，但响应体**无 `request_id`/`event_id`** | 只能按 event/时间 | `workflow/execution/routes.py::_error` 补编号，或改 typed | `workflow/execution/routes.py:24-33`、`api/dispatch.py:117-127` |

### 3.3 素材、项目、校准、设备与拍摄预设

| 领域 / 入口 | 运行结果与场景 | 实际通知出口与文案 | 现有编号与写入 | MCP 可查 | 建议接入点 | 源码证据 / 验证状态 |
| --- | --- | --- | --- | --- | --- | --- |
| 素材库列表/详情 | 失败 | `LibraryError`/`ResourceContent` → `errors.<code>` | `http.request` 失败 | event/request | 补 event_id 透出（共享层） | `features/assets/LibraryError.vue:38-47` |
| 素材删除/改名/移动 | 成功 / 部分失败 / 未确认 | `LibraryError` 有 `catalog_state=unconfirmed`、`remaining_asset_ids` 文案；任务面板 | `http.request` + （碎片）任务事件；**领域阶段未记** | event/request | 领域层在 `assets/library/managed_delete.py`、`workspace_delete.py` 补 `partial` 事实 | `LibraryError.vue:16-37`；静态 |
| 素材批量/项目、项目树 | 失败 | 同上 | `http.request` | event/request | 保持（HTTP 覆盖足够） | `assets/projects/routes.py`（10 条） |
| 校准候选/绑定 | 成功 / 冲突 | `LibraryError`（`differences`/`known` 列表） | `http.request` | event/request | 差异数量可作为安全属性补记 | `catalog/routes.py:99-116` |
| 设备、器材组、拍摄预设 | 失败 | `equipmentFields`/页面 toast `errors.<CODE>` | `http.request` | event/request | 保持 | `equipment/devices/routes.py`（15）、`trains/routes.py`（11） |
| 存储设置/位置/缓存 | 失败 | `StorageError.vue`/toast | `http.request` | event/request | 保持 | `storage/routes.py:119-166` |

### 3.4 节点执行与导入任务

| 领域 / 入口 | 运行结果与场景 | 实际通知出口与文案 | 现有编号与写入 | MCP 可查 | 建议接入点 | 源码证据 / 验证状态 |
| --- | --- | --- | --- | --- | --- | --- |
| Core 五节点 | 同步失败 | 宿主错误面板短原因 `AstroPhoto/<CODE>: <英文摘要>`；节点底部 widget 显示码+本地化文本+节点+`prompt_id`；不发 toast | `node.execute` started/finished，`stage`+`reason`+`error_code`+`observed`+`node_type`，`prompt_id`+`node_id` | `prompt_id`(+`node_id`)、event、时间 | 前端接 `POST /diagnostics/get`，补执行节点 ID、「复制排查信息」 | `node_definition.py:212-330`、`host/node_diagnostics.py:21-45`、`register.tsx:137-143`、`NodeErrorDialog.tsx:22-28`；静态 |
| Core 五节点 | 成功 | 宿主输出 | `node.execute finished/succeeded` + `source_kind`/计数类属性 | event/prompt | 保持 | `extension/core/nodes/{file_source,folder_source,aggregate,extract_files}.py` |
| 结果入库 | 提交受理 | 节点 UI 回执 `astrophoto_import_task`；任务面板跟进 | `accepted` + `operation_id`，`submission_state=accepted` | `operation_id` | 保持 | `node_definition.py:252-267`、`collect_result.py:40` |
| 结果入库 | 回执缺失/非法 | 节点仍返回原结果 | `unconfirmed` + `INVALID_RESPONSE` + `operation_receipt_missing_or_invalid` | event/时间 | 保持 | `node_definition.py:253-260` |
| 导入任务 | 创建/进度/终态 | 任务面板 toast（`taskPanel.failedTitle`/`partial`/`completed`）+ 行内错误 + 业务页 | `operation.queued/transition/attempt`，`operation_id`，`operation_kind/phase`、计数、`error_counts` | `operation_id`（含回执投影） | 详情按钮改传 `selector`（见 §3.6） | `storage/operations.py:93,209,304-333`、`taskState.ts:120-135` |
| 导入任务 | 部分失败 | 警告 toast `taskPanel.partial` + 逐条目 `#entry · errors.<code>` | `partial` + `receipt_items_failed` | `operation_id` | 保持 | `taskState.ts:126-133`、`diagnostics.py:324-334` |
| 导入任务 | 取消 / 中断 / 后台进程终止 | 面板「正在取消」；重启后 `RECOVERY_REQUIRED` | `cancelled` / 恢复路径写 `operation.transition` | `operation_id` | 保持 | `operations.py:236-241,253-260` |
| 直接导入（直传） | 预览/开始/上传/完成/部分失败/取消 | `DirectImportProgress` + `reportTaskError`/`notifyTask`（job id 作键）+ `LibraryError` | **零事件**；只有业务库 `LibraryRecord` 回执 | 仅 `operation_id` 空洞：`get` 返回 0 事件 + receipt（`receipt_unavailable` 不缺，但无证据） | `direct_imports/service.py::start/_stage/_publish/_failure/_try_record_failure/cancel` 接 `operation.*`，`operation_kind=direct_import`，`origin_fields()` 落 `_origin` | `direct_imports/service.py:475-483,485-556`、`diagnostics.py:302-334`；静态 |

### 3.5 工作流、画布与预览

| 领域 / 入口 | 运行结果与场景 | 实际通知出口与文案 | 现有编号与写入 | MCP 可查 | 建议接入点 | 源码证据 / 验证状态 |
| --- | --- | --- | --- | --- | --- | --- |
| 画布 WebSocket | 断连 / 重连 | 静默重连（仅 `console`） | 无 | — | `host/canvasBridge.ts` 断连上报 + 会话事件 | `canvasBridge.ts:223-241`；静态 |
| 画布命令 receipt | `state: rejected` + 码 | MCP 工具返回码；前端无提示 | 无 | — | 视需要在 canvas 路由补 `observed/rejected` | `canvasBridge.ts:163,224-231` |
| 工作流文件/提交/状态/取消/产物 | 失败 | MCP `CODE: English`；前端宿主 toast | `http.request`（native，无信封编号） | event/时间 | 见 §3.2 native 行 | `workflow/execution/routes.py:24-33,72-79` |
| 核心节点预览（5 条 `/previews`） | 成功/失败/取消 | 节点组件内错误，`console` | **无 `preview.*` 事件**（仅 Siril 有） | — | 若纳入 R1，需在 `workflow/preview/routes.py` 补事件或明确排除 | `workflow/preview/routes.py`（5 条）；静态 |
| Siril 预览 | 作业运行/取消/读取 | 前端取消失败 toast `taskPanel.cancelFailed` | `preview.job` started/finished、`preview.cancel observed/{accepted,denied}` | `preview_id` | 前端未显示 `preview_id`，补到详情 | `extension/siril/previews.py:196-215,443-453` |

### 3.6 Siril 与诊断自身

| 领域 / 入口 | 运行结果与场景 | 实际通知出口与文案 | 现有编号与写入 | MCP 可查 | 建议接入点 | 源码证据 / 验证状态 |
| --- | --- | --- | --- | --- | --- | --- |
| Siril CLI 运行 | 非零退出 / 超时 / 取消 / 转换部分失败 | 节点错误面板 `SIRIL_RUN_FAILED` 等 + 节点 widget | `siril.run` started/finished，`siril_run_id`（32 位）、`command`、附件尾部 | `siril_run_id`、event | 前端未显示 `siril_run_id`；详情应提供 | `extension/siril/processing.py:32-80` |
| Siril 正式发布 | 发布/未确认 | 节点结果 + `SIRIL_RESULT_UNCONFIRMED` | **`siril.publish` 已登记但无生产者**；`siril_result_id` 无写入 | — | `extension/siril/publication.py` 接入登记事件 | `log_events.py:51,80` + 全仓无调用；静态 |
| Siril 软件/命令目录 | `SIRIL_GUI_ONLY` 等 | 设置页 toast `errors.SIRIL_GUI_ONLY`（Bundle 词条有） | `SIRIL_GUI_ONLY` **未登记**，`spec_for` → `input/WARNING` | 事件级别与类别失真 | `astrophoto/core/error_catalog.py::EXTERNAL` | `extension/siril/cli.py:41`、`error_catalog.py:63-68` |
| 诊断查询 | 不可用 / 限频 / 导出超限 | 前端未消费；仅 `errors.*` 存在部分词条 | `DIAGNOSTICS_UNAVAILABLE`、`DIAGNOSTICS_TOO_LARGE`、`DIAGNOSTICS_NOT_FOUND` 已登记 | — | 补 5 个缺词条 + 详情「暂不可查」文案 | `diagnostics.py:400-420`、locales |
| 前端上报 | 组件/网络/解码故障 | 无调用方 | 服务端映射已实现 | 若上报则 event | `frontend/src/main.ts` + `api/diagnostics.ts` 增 `reportFrontendError` | `system/diagnostics.py:129-157` |

### 3.7 浏览器本地与任务/诊断入口

| 领域 / 入口 | 运行结果与场景 | 实际通知出口与文案 | 现有编号与写入 | MCP 可查 | 建议接入点 | 源码证据 / 验证状态 |
| --- | --- | --- | --- | --- | --- | --- |
| 任意页面请求 | 网络中断 / 超时 | toast 标题 `errors.unknown`（无 `errors.network`/`errors.timeout`） | 无 | — | `client.ts` 分类码 + `errors.*` 词条 + 上报 | `client.ts:42,48`、`errorText.ts:12-14` |
| 任意页面请求 | 2xx 但 JSON/Schema 非法 | `errors.unknown` | 无 | — | `decode_response` 上报 + 具体缺项 | `client.ts:53-57` |
| 任务面板轮询 | 失败 | toast `taskPanel.updateFailed` + `[code]`；列表摘要 `taskPanel.stale/loadFailed` | `http.request` | 有 request_id 但前端不显示 | 补 `request_id`/`event_id` 到详情 | `TaskPanel.vue:31,126-137`、`useStorageLifecycle.ts:220-227` |
| 节点错误对话框 | 详情/复制 | 复制按钮**只复制 `prompt_id`** | 无查询、无 `node_id` | 需人工按 `prompt_id` 查 | 改「复制排查信息」+ 查 `diagnostics/get` | `NodeErrorDialog.tsx:20-28`、`features/nodes/errors/open.ts:19-24` |
| 任务详情导出 | 导出 ZIP | 详情/面板「导出诊断」→ `DiagnosticsDialog` | 请求体 `{operation_id}` / `{run_id}` | — | **与 `ExportRequest`（`selector`/`since`/`until`，`extra="forbid"`）不匹配，当前必 422**；需改 `DiagnosticsDialog`/`api/diagnostics.ts` 与 `Diagnostics.test.ts` | `DiagnosticsDialog.vue:68-75`、`api/diagnostics.ts:19`、`system/schemas.py:100-110`、`frontend/tests/components/Diagnostics.test.ts:24-27`；静态 |
| 设置/兼容性区 | 导出入口 | `CompatibilitySection` 仍有导出按钮 | — | — | 首版要求移除（设置页无查询/导出） | `features/sidebar/CompatibilitySection.tsx:33` |
| MCP 指示器 | 不可用/轮询失败 | toast `mcp.unavailable` + 修复命令 | 无诊断编号 | — | 保持；可选显示 `mcp_call_id` | `McpIndicator.tsx:68-80` |

### 3.8 同一故障的多出口与重复写入条件

- 节点失败：宿主错误面板 + 节点 widget 两处**被动**展示，无第二 toast（`node_definition.py` 抛 `StorageError`，`error.tsx` 只写 widget）。符合 R2。
- 任务失败：toast（`id:state` 去重）+ 任务面板行 + 业务页局部错误。冲突由 `notifications` 集合与 `clearTaskError` 处理（`taskState.ts:31-56`）。
- 开库失败：toast + 任务面板 `opening`/`reset` 行 + 设置页；toast 以标题/原因/路径/恢复项签名去重（`useStorageLifecycle.ts:150-158`）。
- 单请求失败：`respond()` 记 1 条 primary 事件并置 `receipt.recorded`，`observe` 的终态分支跳过，不会再写第二条（`dispatch.py:91,166-175`）；但 `started` 事件保留，因此一次失败请求固定 2 行。
- 直传上传：每个文件 `PUT` 2 行 + 失败时 `reportTaskError` 1 条 toast，量大时噪声明显。

## 4. 恢复 Feature 的遗留项核销（R5 逐项）

### 4.1 节点失败单次提示与节点内错误详情

| 事项 | 结论 | 证据 |
| --- | --- | --- |
| 单次提示 | 仍成立：节点只写 widget，不再发同文 toast | `features/nodes/errors/register.tsx:132-146` |
| 节点归属（`executionIdToCurrentId`） | 仍成立 | 同上 `:134-137` |
| 后台工作流/切换图归属 | 仍成立：`beforeConfigureGraph/afterConfigureGraph` 清空 | 同上 `:186-188` |
| R3「无法解析显示未知」 | **与新版冲突，需改写**：新版要求说明操作/阶段/缺失证据 | `NodeErrorDialog.tsx:26`（`nodeErrors.unknownCode`） |
| 按时间窗导出 | **已被新版替换为按编号查询**，且当前导出请求体与 `ExportRequest` 不匹配 | `features/nodes/errors/open.ts:22-24` + §3.7 导出行 |
| 窄布局/中英文/真实宿主 | 未验收 | 未运行 |

### 4.2 错误码与契约一致性

| 事项 | 结论 | 证据 |
| --- | --- | --- |
| R1 `SIRIL_GUI_ONLY` 登记 | **仍未实现**：`EXTERNAL` 无该码，`spec_for` 回落 `input/WARNING` | `error_catalog.py:63-68`、`extension/siril/cli.py:41` |
| R2 登记门禁覆盖条件表达式 | 未实现（本轮未读测试实现，结论沿用原记录，待闭环核对） | `tests/backend/test_error_catalog.py` |
| R3 `ErrorSpec.public` 无消费者 | **仍未实现**：全仓无 `.public` 读取 | `error_catalog.py:109-113` |
| R4 日志 `outcome=ready` | **已消失**：新写入器枚举不含 `ready`，全仓无该字面量 | `log_events.py:26-31`；`grep outcome="ready"` 为空 |
| R5 `StorageError.message` 只作 `str()` | 仍成立，新增 `diagnostic` 字段不影响 | `core/errors.py:18-27` |
| 新旧 JSONL 验收 | 需按 SQLite 投影重写 | `runlog.py` 已无 JSONL |

## 5. 缺口分层与建议顺序

**A. 共享层一次解决（影响所有入口，优先）**

1. 诊断库独立 attach（`host/bootstrap.py`）——解除「开库失败不可查」。
2. 诊断三路由 `request_id` 序列化次序（`dispatch.py::dispatch_json` 或三个 handler 返回 `request_id`）——解除 MCP 回查硬阻塞。附页已用项目内 pydantic 复现 `ValidationError: request_id Field required`。
3. 前端 `ApiError` 增 `eventId` + 读 `error.event_id`/`X-Request-ID`；`errorText` 去掉 `errors.unknown` 兜底，改为「操作 + 阶段 + 现象 + 缺失证据」。
4. 补 5 条诊断词条 + 登记 6 个已使用但未登记的码。
5. 轮询路由设 `quiet=True`。

**B. 需业务分支（按域各自实现，共享层只提供写入器）**

6. 直传任务接 `operation.*`（`operation_kind=direct_import`）。
7. 画布断连与会话失败、核心预览失败——先由用户决定是否纳入 R1。
8. `siril.publish` 生产者与 `siril_result_id` 关联；`SIRIL_GUI_ONLY` 登记。
9. 素材/删除/校准的 `partial` 事实（如 `remaining_asset_ids`、差异计数）进事件属性。

**C. 依赖基础 Feature 完成（不得在本 Feature 记为目标已实现）**

10. `DisplayFailure` 结构与「复制排查信息」按钮（运行契约已定义、代码未实现）。
11. 前端上报客户端、诊断对话框改成按编号查询与导出。
12. 移除设置页导出入口。

## 6. 待用户决定

1. 是否把「核心节点预览（5 条 `/previews`）」「画布断连」纳入本 Feature 的 R1 分母；两者当前完全无事件。
2. 成功读请求（列表/详情）是否保留 `http.request` 双事件；若保留，200 MB 预算下的清理水位需要用户确认可接受。
3. 直传任务是否复用导入任务的 `operation.*` 事件名（建议复用，`operation_kind=direct_import`），还是新增 `direct_import.*`。
4. 节点详情是否显示 `node_id`、`siril_run_id`、`preview_id`（用户可复制以定位）；当前只显示 `prompt_id`。
5. 开库失败时诊断库是否允许独立打开并写入（这会改变「诊断库位置由业务根决定」的既有实现）。
6. 通知是否需要独立的持久化结构（新增通知表，或在 `log_events` 上增加通知投影）。当前三张表无法满足「按通知回查运行」的要求；若采纳，需同时定义通知去重键、呈现字段与保留策略。

## 7. 建议测试入口（闭环阶段执行，本轮未运行）

| 范围 | 入口 |
| --- | --- |
| HTTP 事件与信封 | `tests/backend/test_runlog.py`、`tests/integration/test_diagnostics.py` |
| 诊断查询/序列化 | 新增 `tests/backend/test_diagnostics.py` 用例直接调用 `system.routes` 的 typed action + `RouteSpec.serialize` |
| 节点事件 | `tests/nodes/test_registration.py`、`tests/backend/test_node_import.py` |
| 任务与部分失败 | `tests/backend/test_operations.py`（若存在）、`tests/integration/test_node_components.py` |
| 直传 | `tests/backend/test_direct_imports.py`、`frontend/tests/components/DirectImportRecovery.test.ts` |
| 前端通知/去重 | `frontend/tests/components/{IssueNoticeSharing,ErrorBoundaries,NotificationDedup,Diagnostics,Notify,NodeErrorDetails}.test.ts` |
| 错误码与词条 | `tests/packaging/test_error_catalog_translations.py`、`tests/backend/test_error_catalog.py` |
| MCP | `mcp/tests/`（诊断工具、事件 sink、发现分类） |
| 文档导航 | `tests/packaging/test_document_navigation.py` |
