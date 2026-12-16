# 诊断运行与接口契约

## 2026-12-09 导出契约变更

用户确认以节点或任务详情导出单个 ZIP，包含完整关联运行和任务回执，以及错误前 10 分钟到导出时、错误后最多 5 分钟的全部已记录时间上下文。事件标记明确关联或仅时间接近；缺失证据写入清单。默认包含外部工具原文并提示可能有文件名和路径；不设置人为 ZIP 大小或事件数量上限。导出以选中故障的时间为锚点，未知时清单标记并以当前时间为准。下文关于 ZIP 默认不含原文、二次确认、25 MiB 和单选择器时间交集的描述为历史设计，由本段替代。

本页对应 [Feature 需求与验收](log.md)。以下是技术设计，尚未修改生产代码。数据定义见 [SQLite 诊断数据结构](sqlite-schema.md)，容量和上线顺序见 [存储、切换与验证](release-verification.md)。

## Core 节点上下文与提交回执

1. 新增宿主适配器 `astrophoto/host/node_diagnostics.py::read_execution_identity(node) -> ExecutionIdentity`。仅在这里依赖目标 ComfyUI 的 `comfy_execution.utils.get_executing_context()`，在 `DeclaredNode.execute` 进入时取 `prompt_id, node_id, list_index`。声明的节点 ID 只作为 `node_type`。捕获后把已有标识作为不可变 `Correlation` 设置到单次执行的 ContextVar，退出时复位，后台线程靠持久化来源恢复。
2. 当前 ComfyUI 0.46.0 缺少执行上下文时，仅使用可用的 `node.hidden.unique_id` 补 `node_id`。公共提示词缓存回调和 `Hidden.PROMPT` / `DYNPROMPT` 可用于原有结果归属，但不提供可靠的当前执行 `prompt_id`。各字段独立验证并保留 `identity_source`、`missing_prompt_id` 和 `missing_node_id`；首轮实测普通节点、子图、列表映射、并发及宿主中断。
3. 提取 `io.NodeOutput` 的结果包装后，在调用方的 Core 执行包装读取 `io.NodeOutput.ui`。仅对该节点声明的提交回执键 `astrophoto_import_task` 识别单元素规范 UUID 列表。合法则记录 `node.execute / finished / accepted` 和 `operation_id`；其他节点正常返回仍为 `succeeded`。结果入库节点若已返回但回执键缺失或无效，日志记 `unconfirmed / validate_submission_receipt / INVALID_RESPONSE / operation_receipt_missing_or_invalid`，保留原 UI 结果，按已有的业务任务来源回查，避免重复提交。
4. `import_source` 进入任务创建时已经持有上述执行上下文。创建事务写 `plan._origin` 与 operation UUID 后才调度，后台任务和恢复从该行重建来源。NodeOutput 受理回执只用于确认节点所见结果，后台先运行仍可按持久化来源关联。
5. 前端 `frontend/src/features/nodes/errors/register.tsx` 把 `detail.node_id` 归一为执行 ID，存为 `NodeErrorRecord.executionNodeId`，保留 `promptId`。画布映射只定位 Widget。节点详情按 `prompt_id + node_id`，缺节点 ID 时查同一提示词并显示缺口。按编号找不到可信选择器时展示本地证据与缺项。任务以 `operation_id` 查询。节点和任务通知直接使用原失败回执。

## 统一事件登记与生产端切换

下表覆盖现行宿主与 MCP 的结构化记录，包括动态事件。每行同时确定首版新值和测试用映射。现有 JSONL 作为待处置的历史文件，此表用于改写**生产者**。一个生产端接入新写入器前，应先完成该行及其所有分支的契约测试。

| 位置及现有事件、来源 | 新事件及来源 | phase / outcome 和变换 |
| --- | --- | --- |
| `host/extension.py`，`host.startup`、`host.shutdown`，`host.lifecycle` | 原名，`host.lifecycle` | `started/null`；`finished/succeeded` 或 `finished/failed`。失败以生命周期事实和安全原因构造。 |
| `storage/lifecycle.py`，`storage.open`、`storage.reset`，当前省略 source | 原名，`host.lifecycle` | `started/null`；`finished/ready → finished/succeeded`，已知业务阶段可进安全属性。重置中 `progress/null`。业务已重建但日志清除失败按实际证据记录 `finished/partial / cleanup_diagnostics / DIAGNOSTICS_UNAVAILABLE / staged_log_removal_failed`，重置状态保留待处理项。 |
| `api/dispatch.py`，`http.request`，`host.api` | 原名，`host.api` | 普通 `started/null`，终态 `succeeded, denied, rejected, failed, cancelled`；`quiet` 和诊断自身的记录策略见下方。授权给 `authorize`，验证给 `validate_input`，错误编号在封装响应前确定。已收到上游失败却取不到编号时可写 `observed/reported`。 |
| `workflow/node_definition.py`，`node.execute`，`host.node` | 原名，`host.node` | `started/null`；`finished/succeeded, accepted, failed, cancelled, unconfirmed`。细分见上一节。 |
| `storage/operations.py::create`，`operation.queued`，当前省略 source | 原名，`host.storage` | 已确认任务创建用 `finished/accepted`，写原任务号。 |
| `storage/operations.py::advance`，`operation.transition`，当前省略 source | 原名，`host.storage` | 非终态（`preparing`、`importing`、`copying`、`publishing`、`committed` 等）用 `progress/null`。终态用 `finished/succeeded, partial, failed, cancelled`。取消请求只是状态变化。 |
| `storage/operations.py::_run_worker`，动态 `<kind>.attempt`，当前省略 source | 固定 `operation.attempt`，`host.storage` | `started/null`，终态遵循任务转换证据。仍可继续用 `finished/deferred`。副作用已开始且缺终态回执时用 `finished/unconfirmed / reconcile_receipt / OPERATION_UNCONFIRMED / committed_receipt_not_verified`，在确认责任处标 `primary`。属性包含 `operation_kind`、最后已确认的 `operation_phase` 和 `duration_ms`。 |
| `storage/history.py`，`history.compact`，`host.storage` | 原名，`host.storage` | `finished/succeeded`，持久化后的安全数量。 |
| `extension/siril/previews.py`，`preview.job`、`preview.cancel`，`host.siril` | 原名，`host.preview` | 开始 `started/null`，结束用作业实际结果。取消请求受理用 `observed/accepted`，仍有读取者用 `observed/denied / cancel_preview / PREVIEW_CANCEL_UNAVAILABLE / preview_has_active_readers`。保留现有取消接口回执，实际取消由 `preview.job/finished/cancelled` 表达。作业 `id` 写 `preview_id`，已知正式结果关联写 `siril_result_id`。 |
| `extension/siril/processing.py`，`siril.run`，`host.siril` | `siril.run` 和正式发布边界 `siril.publish`，`host.siril` | CLI 单次运行 `started/null`，终态 `succeeded, partial, failed, cancelled`，只用 32 位 `siril_run_id`。已知转换部分失败取 `SIRIL_RUN_FAILED / siril_conversion_items_failed` 并记录部分结果；已发布正式结果使用独立的 `siril_result_id`。具体接入按末节处理。 |
| `system/runlog.py`、MCP `runtime/runlog.py` 写入器内部汇总，`logging.records_lost`、`events.dropped` / `mcp.log` | 统一 `logging.records_lost`，`diagnostics` | `observed/partial`，无故障角色。只由统一写入器发出，属性为丢失分类增量。 |
| MCP `RunLog.lifespan`，`process` / `mcp.server` | `mcp.server`，`mcp.server` | `started/null`；`finished/succeeded` 或有启动/关闭证据的 `finished/failed`。 |
| MCP `record_request`，`request` / `mcp.http` | `mcp.http`，`mcp.http` | 快速成功静默，慢请求留一条 `finished/succeeded`。传输、运行时回执或解码出错时按责任记录具体异常；同一宿主错误有来源编号时写 `finished/failed, denied, rejected` 加 `propagated`，已知来源但无编号时写 `observed/reported`。 |
| MCP `record_operation`，`operation.receipt` / `mcp.http` | 原名，`mcp.http` | 原 `finished/null → observed/accepted`，仅在拿到业务受理回执时记录。 |
| MCP `ToolRunLog`，`call_tool`、各工具名、`unknown_tool` / `mcp.tool` | 固定 `mcp.tool`，`mcp.tool` | `tool_name` 仅取已登记工具。查无工具的日志用 `resolve_tool / MCP_TOOL_NOT_REGISTERED / tool_not_registered`，协议仍返回现有 `UNKNOWN_TOOL: {name}`。正式调用按真实结果记录，转发只计被调用工具，成功诊断读静默。 |
| 新接入 `astrophoto/assets/direct_imports/service.py`、`writes.py` 及前端 | `operation.queued/transition/attempt`，`host.storage`；`frontend.error`，`frontend` | 直传复用任务阶段和值，写 `operation_kind=direct_import`。前端上报的阶段、码和角色由服务端按固定映射生成。 |

**字段切换。** 事件、查询和导出固定使用 `event_name`、`mcp_call_id`、`preview_id`、`siril_run_id`、`siril_result_id`、`logging.records_lost`。范围覆盖宿主、MCP 中间件与 HTTP、Siril 诊断投影、前端诊断调用、文档和测试。旧导出平铺筛选在同一发布切换到类型化 `selector`。Siril 自有发布回执的字段由其领域持有，诊断适配按实际含义投影。首版使用新 Schema、接口与写入器。

**属性登记。** 生命周期保留真实步名 `step`，历史压缩保留 `compacted_count`。HTTP 保留 `method, route, http_status, threshold_ms`，MCP 另保留 `tool_name`；模板路径省去私有前缀。任务保留 `operation_kind, operation_phase, attempt, copied_count, failed_count, pending_count, error_counts`，分组错误码均已登记且限制数量。预览保留 `preview_state` 和受理状态，Siril 保留 `command, exit_code, timeout_ms`。前端只接受登记区域、故障种类和可核实的协议字段。状态、属性和编号一并在事件登记测试中核对。

**成功与限流。** `mcp.tool` 的有效业务调用默认留一条终态。普通写工具对应的宿主 HTTP 依现有策略留记录；在 MCP 增加的 HTTP 层成功小于 1 秒时静默。现有 `quiet` 的成功轮询保留慢于或等于 1 秒的单条终态。查诊断、状态探测和前端上报的成功请求静默，查询诊断自身导致的 503 通过原错误响应、可用性状态及限频控制台报告，避免查询循环制造新的主故障。真实传输或独立运行故障仍保留可解释证据。

## 错误证据、任务结果与前端

**故障所有者。** 最早掌握实际失败阶段及原因的责任边界记录 `primary`。领域分支可把 `FailureEvidence(stage, reason_code, observed)` 放入 `StorageError.diagnostic`，现有 `details` 继续承担业务参数。若下层未发事件，由入口记录；下层已发出的原因编号随同异常或任务内部回执传递。每个 `failed/denied/rejected/unconfirmed` 和业务 `partial` 在事件构造时必须具备故障角色、阶段、已登记错误码与稳定原因码。`logging.records_lost` 是单独的 `observed/partial` 证据。错误分类及词条见[首版诊断错误码](../../../../../docs/modules/diagnostics.md#首版诊断错误码)。

**跨层传递。** HTTP 的 `respond` 持有实际异常时生成或取回原因事件号，由同一个错误响应生成器把可用编号写入可选的 `error.event_id`，保留顶层 `request_id`，正常错误映射不变。`observe` 从本次请求回执取得结果，已经记录的主故障不再写一遍。MCP 在通过运行时回执校验和错误信封验证之后，将 `event_id?, request_id` 作为类型化 `HostResponseError` 证据传给 HTTP 和工具包装层。有编号时写 `propagated` 并引用同一个主因。已知上游失败但没有编号时写 `observed/reported`，包括实际错误码及 `failure_event_id_unavailable`，用于详情；它不进入近期主故障搜索。包装层自己发生的首次传输或解码失败由那一层记录主故障，工具再转述。开始时生成可复用编号，`record` 返回的编号只证明曾接收，事件被限额清理或写入失败时详情可报告缺口。

**开库失败。** `astrophoto/storage/lifecycle.py` 把失败日志接收后返回的真实 `event_id` 投影给既有生命周期错误回执，取代目前独立生成的 `diagnostic_id`。前端只在编号存在时按事件读取。诊断库暂不可用的响应保留请求号，开库错误通知仍以业务回执出现。

| 缺少业务分类时的观测 | 稳定阶段及原因 | 安全证据 |
| --- | --- | --- |
| 节点包装捕获内部异常 | 最后可知阶段，否则 `execute_backend / backend_exception`；登记 `INTERNAL_STORAGE_ERROR` 作协议分类。 | 实际节点类型、已知编号和安全异常类型。 |
| HTTP 收到非预期响应，或服务端在分发时异常 | `decode_response / response_contract_invalid / INVALID_RESPONSE`、`dispatch_handler / handler_exception / INTERNAL_STORAGE_ERROR`，或实际认证、校验阶段。 | 模板路由、HTTP 状态、登记的缺失字段、服务器回传的请求编号。 |
| MCP 发送失败、无法确认回执或工具抛出异常 | `send_request / host_transport_failed / MCP_HOST_TRANSPORT_FAILED`、`validate_receipt / operation_receipt_missing / OPERATION_UNCONFIRMED`、`execute_tool / tool_handler_exception / MCP_TOOL_EXECUTION_FAILED`。 | 已登记的工具名、安全异常类型、进入该阶段前已有的编号。 |
| 浏览器组件崩溃、网络中断或成功响应不能解析 | 使用下文的上报固定映射。 | 区域、请求编号与允许的状态字段；持久化可能丢失，202 只证明曾接收。 |

**任务与部分失败。** `StorageOperation.plan` 和直传 `LibraryRecord.data` 同事务保存 `_origin`，幂等复用保留原来源。直传上传和恢复用 job 行的 `LibraryRecord.id` 作为 `operation_id`；逐文件 entry ID 另属条目。任务回执准确报告实际阶段、成功与失败计数。成功且部分失败写 `partial / primary / finalize_receipt / IMPORT_PARTIALLY_FAILED / receipt_items_failed`，同次符合同一原因的 attempt 写传播结果或省略重复终态。已经开始副作用但终态不可核实的失败使用登记的 `OPERATION_UNCONFIRMED` 和实际阶段。全失败保留回执给出的具体码；同一任务的后续独立重试可以有新的主故障。错误码分组与计数由实际回执计算，逐项最多暴露白名单错误码、计数和有界的不透明 entry ID。诊断写入失败时任务回执仍是业务状态依据。

**前端结构。** 引入 `DisplayFailure`，字段为 `operation, stage, reasonCode, code?, observed, requestId?, promptId?, operationId?`。渲染使用错误码本地化模板和安全参数；词条或码缺失时依次排出「操作在某阶段停止」「已观测的现象」「系统错误码和可用编号」。无可查编号时说明实际缺项。取消请求和组件主动卸载不发通知。

| 当前调用点 | 替换规则 |
| --- | --- |
| `api/client.ts::displayError`、`send`、`getJson/requestBinary` | 解析失败保留已收到的 HTTP 状态、`X-Request-ID` 或回执编号。传输中断、超时、码缺失、响应 JSON 不能解析分别归类。每个调用方传业务操作，函数只补实际观察到的网络阶段。 |
| `i18n/errorText.ts`、`shared/Feedback.tsx`、`features/nodes/NodesPage.tsx` | 以有上下文的 `DisplayFailure` 统一格式化；有机器码但词条缺失仍展示码、阶段、证据与编号。码不可用时说明响应实际缺失的字段或协议现象。扫描并迁移其余旧 `errors.unknown` 和同义兜底。 |
| `features/nodes/errors/{state,register,open}`、`NodeErrorDetails`、`NodeErrorDialog` | 展示节点类型、安全摘要、`prompt_id`、执行节点 ID，查详情失败保留原始节点消息并单独说明「查询节点诊断在读取记录时失败」及返回的请求编号。无记录明确说明是未找到、超出保留窗口还是关联证据不可验证。 |
| `features/tasks/taskState.ts`、`TaskPanel.vue` | 保留业务失败回执的阶段、计数、错误码、任务编号。轮询或取消失败单独说明动作及网络事实；缺失任务失败码时展示「任务回执显示失败，但未提供失败原因」及当前阶段和编号。 |
| `frontend/src/main.ts`、诊断对话框、MCP 工具客户端 | 独立浏览器异常显示所属区域、操作和可观测现象。诊断请求失败时详情保留原业务消息，另显示查询阶段、安全原因和请求编号。MCP 错误用稳定码、操作、阶段、证据和可用编号。响应原文不进入工具消息。 |

## 前端上报

前端上报 schema 只接收 `event_id, kind, area, request_id?, occurred_at?, http_status?`。区域枚举为 `app, sidebar, nodes, tasks, assets, equipment, projects, storage, mcp, diagnostics`。请求限 4 KiB；时间需为带时区的 RFC 3339，超过允许的客户端偏差时取宿主接收时间。诊断端为每种故障构造 `frontend.error / observed / failed / primary`，分类由服务端确定。

| `kind` | `stage` | `reason_code` | `error_code` | 客户端观测 |
| --- | --- | --- | --- | --- |
| `component_error` | `render_component` | `component_exception` | `FRONTEND_COMPONENT_FAILED` | AstroPhoto 组件被错误边界捕获。 |
| `network_error` | `send_request` | `response_not_received` | `FRONTEND_NETWORK_FAILED` | 传输中断或超时且没有 HTTP 响应。真实取消、组件卸载及上报请求自身失败排除。 |
| `response_decode_error` | `decode_response` | `response_contract_invalid` | `FRONTEND_RESPONSE_DECODE_FAILED` | HTTP 2xx 之后必需 JSON 或字段不符合契约，必填实际 `http_status`（200–299）。 |

`http_status` 只允许在最后一类提供。已收到明确 HTTP 错误时，前端保留原错误通知与编号。非 2xx 错误响应缺码或正文损坏时，前端仍描述 HTTP 状态及协议证据，不重复生成主故障。调用前端上报、查询诊断或关闭页面引起的失败不触发递归上报。

按 TCP 对端的规范回环 IP 加区域做滑动窗口，并设宿主全局上限。仅在通过授权且 Schema 有效后计数，窗口用单调时钟。有效重试也消耗额度；任一窗口超过上限返回 429 和 `Retry-After`。使用[运行参数](release-verification.md#首版运行参数)中的初值，状态仅驻进程内。入口并发门先限制进入线程的请求。

通过限频后，在诊断线程内先核对待提交事件编号与已提交行。相同编号、来源为 `frontend` 且 `kind, area, request_id?, http_status?` 相同返回 `202 {status: "duplicate", event_id, request_id}`，时间初次接收时确定。已有的其他来源或内容冲突返回 `409 IDEMPOTENCY_CONFLICT`，源事件保持原样。新上报接收入队返回 `202 {status: "accepted", event_id, request_id}`，库不可读、容量/并发无法接收或工作线程未能接受时返回 `503 DIAGNOSTICS_UNAVAILABLE`。相同上报最多写一条，队列登记与写入由同一线程协调。客户端接收到 202 才把事件编号显示为已接收，显示可查结果仍以实际查询为准。

## HTTP、MCP 身份和诊断结果

| 路由 | RouteSpec 与分发 |
| --- | --- |
| `POST /diagnostics/search`、`POST /diagnostics/get` | `group="diagnostics", typed=True, native=False, requires_storage=False, instance_scope="runtime", auth="diagnostics_read"`。支持同源浏览器的公开地址及已校验的内置 MCP 私有别名。 |
| `POST /diagnostics/frontend-errors`、`POST /diagnostics/export` | 同组、同 typed 和 runtime scope，`auth="storage_open", caller="browser"`。只注册公开地址。把现有 ZIP native handler 改成 typed action，验证 JSON 后在工作线程构造 `web.Response`；读库仍交给诊断线程。 |

**分发。** 在 `astrophoto/api/contract.py` 为 `RouteSpec.instance_scope` 增加 `"business" | "runtime"`，默认 `business`；runtime scope 只允许 `requires_storage=False`。在 `dispatch.storage_scope` 中 runtime scope 不读取 `runtime.storage`、不执行 `check_instance` 或获取业务租约。现有 typed action 在无库路由接收 `runtime.lifecycle`，诊断声明用 `partial(action, runtime)` 绑定 Runtime，签名为 `action(runtime: Runtime, _lifecycle: StorageLifecycle, call: HttpCall)`。各 action 只负责转发已验证的 Schema 给 `runtime.runlog` 或导出服务，查询槽在读正文和提交线程之前预留。需要任务回执时，诊断服务在日志查询片外另用既有生命周期租约查允许的业务投影。业务库未开或正在重建时保留事件结果及相应缺口。

**授权顺序。** 私有别名的包装在 `observe` 和 `authorize` 之前，以内部 `aiohttp.web.RequestKey` 标记已校验的 Agent。条件为直连本机、私有别名、唯一 `X-AstroPhoto-Agent: 1`、单个匹配启动实例的 `X-AstroPhoto-Runtime-ID`，以及无 `Origin`、`Sec-Fetch-Site`、转发头。私有诊断请求缺条件时返回 403 及标准错误信封，不回运行时身份。拒绝在包装入口产生限频的 `http.request / finished / denied / primary / authorize_private_route / UNAUTHORIZED_STORAGE_OPERATION / runtime_binding_rejected`，只记服务器请求号和路径模板。校验成功才进入 typed 分发。公开地址的 `diagnostics_read` 允许通过 `authorize_storage_open` 的同源浏览器，额外拒绝出现 Agent 标记的请求。仅由私有包装设置的标记可走 Agent 分支；公开地址上单凭相同头部或已有 `_RUNTIME_VERIFIED` 无法获得该身份。所有诊断端点沿用标准错误信封、`X-Request-ID`、`Cache-Control: no-store`。浏览器导出和上报不依赖业务库开库。

**MCP HTTP 适配。** `DiagnosticsAPI` 使用 `PublicHTTP.request_runtime_object(...)` 的只读诊断分支，复用相对 URI、`HTTPSession`、发包及运行时回执校验。指定 URI 必须为这两条已登记的 POST，只使用内置 `host_instance_id`、私有前缀与直连宿主地址。跳过 `api/status.py::target_binding`、`HostStatus.has_library`、`X-AstroPhoto-Instance-ID`，也跳过常规业务 POST 的 `/status` 探测。宿主收到旧业务实例头时按 runtime scope 处理。确认身份后的 503 是 `DIAGNOSTICS_UNAVAILABLE`；无已绑定运行时、不可达或未返回匹配的运行时回执时映射 `INSTANCE_UNAVAILABLE`，附安全原因及可用的请求编号。已验证的 403、422 保留业务错误；FastMCP 工具错误沿用 `CODE: English` 与已取到的请求、事件号。

**链路与发现。** MCP 真正调用业务工具时创建 `mcp_call_id` 和工具根 Span，出站 HTTP 为每次请求生成子 Span 并发送 W3C `traceparent` 和 `X-AstroPhoto-MCP-Call-ID`。只有私有包装的已验证标记允许接收唯一规范 UUID、有效 Trace ID 和非零父 Span；宿主创建服务端 Span，其他请求独立生成。业务任务从 `_origin` 恢复关联。两诊断工具标 `readOnlyHint=true, openWorldHint=false`；在 `mcp/src/astrophoto_mcp/discovery.py` 的 `Category`、`DESCRIPTIONS` 和 `category_for()` 新增 `diagnostics` 分类和 `diagnostics_` 匹配。`ENTRY_POINTS` 保留现有四个发现入口，通过 `list_tool_categories → list_category_tools → call_tool` 使用，工具也依既有协议支持直接调用。`server.py` 只对有私有运行时绑定的内置实例装配这两个诊断工具，面向模型的分类提示同步该能力。单独装配 `create_server(..., event_sink=None)` 时仍可用于测试其他工具，诊断事件无注入写入端，MCP 包不另行写文件。

**可用性。** `GET /astrophoto/v1/status` 的 `capabilities.diagnostics` 复用 `{available, reason}`。该值从 RunLog 的线程安全快照获取；公共状态只发布原因枚举，包含 `root_not_verified, opening_store, legacy_files_present, unsupported_sqlite, unsupported_filesystem, store_path_unsafe, store_lock_held, store_schema_invalid, store_io_failed, resetting, store_closing, local_storage_disabled`，可查询时为 `available=true, reason=null`。这一能力不影响业务健康状态。实际诊断 503 附 `stage, reason_code`，可另有 `request_queue_full, request_deadline_exceeded, checkpoint_blocked, report_queue_full, store_changed` 等查询/上报阶段原因。详情用本次响应区分不可用和查无匹配，无需额外轮询或设置页入口。

## 选择器和分页

JSON 查询用 POST 容纳有界的结构化筛选及不透明游标，避免占用 URL。无业务写入，生成的诊断探测成功请求保持静默。搜索使用 UTC 半开区间 `[since, until)`，先定 `until=now`，再在缺省时取 `since=until−30min`。拒绝逆序、未经允许的未来时间或超过 14 天的查询区间；以发生时间和序号倒序读取主故障。详情按下表固定集合用正序，分页顺序同为 `(occurred_at_ms, seq)`。任何选择器都受当前保留截止时间及首屏序号上界约束。

| `kind` | 可返回的事件集合及回执 |
| --- | --- |
| `event_id` | 精确事件、直接传播该编号的事件，以及精确事件明确引用的原因。原因已清理时仍可显示传播记录。若精确事件有 `operation_id`，可附该任务的安全投影。 |
| `trace_id` | 同一 `trace_id` 的事件，包括有明确来源的后台阶段。 |
| `prompt_id` | 同一提示词的事件；提供 `node_id` 时同时要求执行节点 ID 精确相等，后台任务靠创建时保存的来源参与匹配。 |
| `operation_id` | 任务自身及拥有该 UUID 的受理、执行、恢复记录。业务库可访问时附该任务回执；直接导入与普通存储任务走各自的已有读取入口。 |
| `request_id`、`mcp_call_id`、`preview_id`、`siril_run_id`、`siril_result_id` | 各匹配同名列。调用方可用返回的明确关联编号继续查询其他链路。 |

每页字段按[查询投影](sqlite-schema.md#查询投影)。游标签名密钥在宿主启动时用 `secrets.token_bytes(32)` 生成并保存在进程内。使用 HMAC-SHA256，验证时用固定编码和 `hmac.compare_digest`。游标签名覆盖接口、规范化查询指纹、首屏固定的生效时间范围、`runtime_id`、`log_store_id`、诊断连接代次、必要时的业务回执代次、首屏序号上界、最后输出项的时间及序号、签发后的单调时钟截止时间。续页重新验证请求与游标作用域，省略的时间字段复用首屏生效值。续页不延期，宿主重启、诊断库更换、相关业务代次变化、篡改或过期用 422 `INVALID_REQUEST` 与对应原因，提示从首屏继续。在页字节预算内最后一项之后还能读取时返回 `next_cursor`。

### 证据提示

| `code` | 出现条件 |
| --- | --- |
| `retention_window` | 搜索区间与已知清理水位重叠。对具体编号，可信回执或已存记录证明相应证据落在被清理范围时才使用。 |
| `missing_link` | 当前记录明确显示关联字段缺失，或引用的原因事件读不到。 |
| `records_dropped` | 相关范围内有损失汇总或其他确切缺失证据。全库累计计数不证明某次操作缺记录。 |
| `receipt_unavailable` | 指定或已证实关联的业务回执无法读取，例如业务库未开、处于重建或回执读超时。 |

详情状态为 `found`（有可用证据）、`partial`（有证据，相关记录或回执有可说明的缺口）、`no_match`（可查范围内无匹配）或 `unverifiable`（无匹配且可信证据说明所需范围或关联无法核实）。搜索零条正常返回 200。调用方可提供 `occurred_at` 作为有时区的时间提示，限制在有效 Unix 时间和宿主允许的未来偏差内，仅用于描述原请求。查询结果、保留水位判断及是否实际存在均以已保存记录或可信回执为准，客户端时间不能单独改变结果状态。诊断库读取失败直接返回 503。

## ZIP 导出

用户从节点或任务详情发起，前端按已有事件或任务时间带上默认窗口，可按具体编号或时间导出。服务端无时间指定时取最近 30 分钟，显式窗口最长 1 天，每次返回最多 25 MiB。搜索可覆盖留存的 14 天并分页，ZIP 把选定窗口的记录和可能的附件一次打包，按时间或编号缩小体量和暴露范围。只有 `include_raw_output=true` 与 `raw_acknowledged=true` 同时出现才读附件，两个开关缺省或均为 false 时仅导出安全投影，不配对返回 422。

| ZIP 条目 | 内容 |
| --- | --- |
| `manifest.json` | `schema_version=1, created_at_ms, since_ms, until_ms, selector?, event_count, task_count, attachment_count, evidence_notes, attachments`。附件清单项包含实际导出的 `event_id, path` 及[附件投影](sqlite-schema.md#查询投影)。 |
| `events.json` | 使用 `DiagnosticEvent` 数组，按详情顺序。按类型化选择器筛选时沿用其集合，再与时间窗口取交集。 |
| `tasks.json` | 所选事件已关联或显式指定且核对成功的任务回执，按 `operation_id` 去重，使用相同 `operation` 投影。缺回执时在 manifest 反映证据；无任务则为空数组。 |
| `attachments/<event_id>.siril-output.txt` | 已确认原文选项且实际取得的 UTF-8 尾部，每份附件用事件 UUID 命名。文件名由服务端构成。 |

没有匹配事件和可信回执时返回 404。各条目及 ZIP 头、清单、目录在读取附件和构建响应前计算预算；超限返回 413，日志读取或代次变化返回 503，只有封装失败使用 `DIAGNOSTICS_EXPORT_FAILED`（500）。已确认保存的缺失证据随成功清单返回。存储线程只做短读取，打包在请求工作线程完成，响应前再次核验完整性、预算与所属代次。导出名称由服务端用 UTC 时间生成。原文可包含用户文件名或路径，确认界面应说明。

## Siril 扩展接入合同

当前适配实例和真实节点验收以 Core 为准。统一写入切换时用登记值改写 Siril 仍在使用的生产者。已有故障输出由单一责任事件携带，同事务写入并替换独立文件；`extension/siril/cli.py` 当前按 UTF-8 解码并替换无效字符，附件按[数据结构](sqlite-schema.md)保存解码后文本的 UTF-8 尾部。

Siril 专项接入时冻结 `run_script(..., *, command: SirilCommand, ...) -> SirilScriptResult`，其中 `SirilScriptResult(text: str, siril_run_id: str, event_id: str | None)`。调用 `stack_folder` 保留原工作流结果，`convert` 与 `stack` 使用各自登记命令、独立 32 位 CLI 编号和 Span，同一节点可共用 Trace。正式输出 UUID 使用 `siril_result_id`，仅在实际关联时与 CLI 编号一起保存。非零退出、超时、转换部分失败及输出校验分别上报实际阶段与证据。真实 CLI、发布/预览关联和原文导出在 Siril 适配阶段验收。
