# 报告 S07：画布 9 工具 + node_inspect/node_compare 现状与直连入口

范围：`canvas_list_sessions`、`canvas_get`、`canvas_find_nodes`、`node_search`、`node_describe`、`canvas_apply`、`canvas_command_status`、`canvas_list_subgraphs`、`canvas_open_subgraph`、`node_inspect`、`node_compare` 共 11 个工具。
方法：只读源码。基线 `main @ ff95a297`，工作树除 `.agents/features` 外干净。标注：**【事实】**（带 `path:line`）、**【推断】**、**【建议】**。未运行任何测试、宿主或浏览器。

行号基准：`ff95a297`。指向 `analysis-01` 的行号若与源码不一致，以源码为准并在此记录。

---

## 0 结论摘要

- **【事实】** 11 个工具全部依赖浏览器页面：命令经 `host/canvas_bridge.py` 的 WebSocket 下发，回执从同一连接读回。**没有任何一项可以脱离浏览器完成**，但**没有一项需要经过 HTTP**：页面桥、票据、回执、输入引用四件事都已在宿主进程内（`host/canvas_bridge.py:10-51`、`workflow/canvas/service.py:25-86`、`workflow/preview/inspection.py:30-156`）。
- **【事实】** 当前 MCP → 宿主这一段是内部 HTTP：`CanvasClient` 走镜像前缀路由，命中原生处理器 `workflow/canvas/routes.py:175-251`。原生（`typed=False`）意味着不经过 `RouteSpec.parse/serialize`、不经过 `storage_scope`、不经过实例头校验（`api/dispatch.py:220-262`），请求体与错误信封都由路由自己拼。
- **【事实】** `X3` 裁决（`analysis-01-current-architecture.md:294`）「可进程内，需 async 通道」成立，理由是同一条链的后端所有权已完整；本报告补充落地时必须先做的解耦点：`broker` 与 `NodeTuning` 现在是 `canvas_routes()` 内的闭包（`workflow/canvas/routes.py:253-268`），外部拿不到。
- **【建议】** Step 07 交付一个**窄能力对象**（范式同 `host/mcp_runtime.py:92-109` 的 `equipment_lookup`），把 broker + tuning 提为 `workflow/canvas/service.py` 的 `CanvasCommands`；MCP 侧用一个 `CanvasClient` 子类（只覆盖 `request` 三个 HTTP 原语）接入，从而 `WorkflowClient` 对 `canvas.select/dispatch` 的依赖（`mcp/api/workflow.py:61-71`）**一行不改**即继续工作，Step 08 再接管执行查询。

---

## 1 覆盖清单

| 项 | 证据 path:line | 事实/推断 |
| --- | --- | --- |
| 9 个画布工具定义 | `src/astrophoto/mcp/tools/canvas.py:68-138` | 【事实】`register_canvas_tools(server, api, connections=None)`；工具体全是「选会话 + dispatch」或单次 `api.*` |
| 2 个节点工具定义 | `src/astrophoto/mcp/tools/node_tuning.py:13-29` | 【事实】`node_inspect` 走 `api.dispatch`；`node_compare` 走 `api.compare` 并自行组装 PNG 的 `ToolResult` |
| 命令与选择客户端 | `src/astrophoto/mcp/api/canvas.py:14-145` | 【事实】7 个方法：`request`/`dispatch`/`search_nodes`/`command_status`/`online_targets`/`select`/`compare`；`validate_receipt` 是 staticmethod |
| 请求模型（MCP 侧） | `src/astrophoto/mcp/tools/canvas.py:19-64` | 【事实】`NodeRef/Endpoint/Add/Update/Remove/Connect/Disconnect` 判别联合，`Command` 上限 32；`Scalar` 无长度上限 |
| 宿主能力注入先例 | `src/astrophoto/host/mcp_runtime.py:92-109` | 【事实】`equipment_lookup(runtime)` 返回 `async lookup(instance_id, name)`，内部 `asyncio.to_thread` + 工作线程内 `with runtime.lifecycle.storage_request()` + 实例比对 + `NameLookup` 校验 + `storage.equipment.resolve_name` |
| 注入点装配 | `src/astrophoto/host/extension.py:87-93`、`:98`、`:114` | 【事实】`McpRuntime(..., equipment_lookup=equipment_lookup(runtime))`；`register_routes` 在 `mcp.start()` 之前 |
| 能力透传链 | `src/astrophoto/host/mcp_runtime.py:114-117`、`:180-182`；`src/astrophoto/mcp/server.py:41-45`、`:83-87` | 【事实】`equipment_lookup` 从 `McpRuntime` → `create_http_app` → `create_server` → `register_equipment` |
| 工具注册装配 | `src/astrophoto/mcp/server.py:65-73` | 【事实】`canvas = CanvasClient(url, transport, session=http)`（`:70`）；`register_canvas_tools(server, canvas, connections)`（`:71`）；`WorkflowClient(canvas)`（`:72`）；`register_node_tools(server, canvas)`（`:73`） |
| WorkflowClient 对画布的复用 | `src/astrophoto/mcp/api/workflow.py:59-77` | 【事实】`__init__` 复制 `canvas.base_url/transport/session`；`action()` = `canvas.dispatch(canvas.select(session_id), {...})`；`run()` 在此基础上加回执校验 |
| 出站 HTTP 面 | `src/astrophoto/mcp/api/http.py:19-20`、`:95-141` | 【事实】业务请求加 `X-AstroPhoto-Agent`/`X-AstroPhoto-Runtime-ID`，非 GET 先探一次 `/status`（`:136-139`）；`X-AstroPhoto-Instance-ID` 仅在 `instance_key()` 为 tuple 时加 |
| 镜像前缀与私有准入 | `src/astrophoto/api/routes.py:76-95`、`:124-131` | 【事实】非 `mcp` 组且非 `/canvas/socket` 的 RouteSpec 额外挂到 `/astrophoto-instance/{uuid}/`；私有副本要求「agent 头 + runtime 头单值等于本 runtime + 无 Origin/Sec-Fetch-Site」 |
| 原生分发 | `src/astrophoto/api/dispatch.py:220-262` | 【事实】`native_handler` 只做 runtime 头校验/回显、错误头补全、日志；**不解析请求、不做 storage 租约、不查实例头** |
| `auth="canvas"` 是否生效 | `src/astrophoto/workflow/canvas/routes.py:257`；`src/astrophoto/api/security.py:89-99` | 【事实】`REQUEST_POLICIES` 无 `canvas` 键；该键只在 typed `handler()` 里查表（`api/dispatch.py:305`），原生路由不读 → 画布准入实际写在处理器里（`routes.py:176-182`、`:73-76`） |
| 路由表 | `src/astrophoto/workflow/canvas/routes.py:259-267` | 【事实】`GET /canvas/socket`、`GET /canvas/sessions`、`POST /canvas/commands`、`GET /canvas/commands/{id}`、`POST /canvas/node/{action}`、`POST /canvas/workflows`、`GET /canvas/outputs/{id}`，再加 `workflow_routes` 三条 |
| 前端消费者 | `src/frontend/src/host/canvasBridge.ts:23`、`src/frontend/src/host/workflowActions.ts:106` | 【事实】浏览器只用 `/canvas/socket` 与 `POST /canvas/workflows`；`/canvas/{commands,sessions,node/*,outputs}` 在仓库内只有 MCP 与测试调用 |
| 文档口径 | `docs/api/http/contracts.md:182-188`、`docs/api/mcp/contracts.md:157-173`、`:212-220` | 【事实】`/canvas/commands` 等被登记为公开 HTTP 契约 → Step 07 不得删路由，删除属 Step 09 决策 |

---

## 2 业务链对照

所有画布工具有同一条骨架，先给骨架，再给逐个工具差异。

| 工具或入口 | MCP 当前出站（MCP 模块:行 → HTTP 方法 路径） | 后端路由（router 文件:行） | dispatch 处理（dispatch.py:行） | 目标服务方法与签名（文件:行） | 请求/响应模型（文件:行） | 事务/租约/线程 | 备注 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `canvas_list_sessions` | `tools/canvas.py:71-73` → `api/canvas.py:96-118`：`GET canvas/sessions`，然后对每个 session `POST canvas/commands`（`action=inspect, summary=true`） | `workflow/canvas/routes.py:261`（sessions）、`:262`（commands） | `api/dispatch.py:220` `native_handler` | `CanvasBroker.bridge.pages`（`host/canvas_bridge.py:12`）与 `CanvasBroker.dispatch(session, payload, command_id)`（`workflow/canvas/service.py:30`） | 响应裸 dict：`{"sessions": [uuid...]}`（`routes.py:184`）；回执 `CanvasReceipt`（`workflow/canvas/schemas.py:49-54`） | 无 storage 租约；命令等待在事件循环，页面回复 ≤5s（`service.py:8-9`） | 【事实】一次调用产生 1+N 个浏览器往返；【推断】N 通常为 1 |
| `canvas_get` | `tools/canvas.py:76-80` → `api/canvas.py:47-54`：`POST canvas/commands`，payload `{action:"inspect"}`（可选 `target_id`） | `workflow/canvas/routes.py:262` | 同上 | `CanvasBroker.dispatch` → 浏览器侧生成子图/节点/连线 | 请求 `CanvasEnvelope`+`CanvasCommand`（`workflow/canvas/schemas.py:41-47`、`:26-31`，`strict=True, extra="allow"`） | 无租约 | 回执内容完全由前端定义，后端不解释 |
| `canvas_find_nodes` | `tools/canvas.py:83-92` → `api/canvas.py:47-54`：`{action:"find", query, [node_id], [target_id]}` | `routes.py:262` | 同上 | 同上 | 同上 | 无租约 | — |
| `node_search` | `tools/canvas.py:95-102` → `api/canvas.py:56-76`：`select` + `{action:"node_search", query, limit, [cursor]}` | `routes.py:262`；额外要求浏览器具备 scoped 能力（`service.py:46-47`） | 同上 | 同上 | 分页由 MCP 校验：`NodeSearchPage`（`api/canvas.py:36-39`、`:62-72`） | 无租约 | 错误码 `CANVAS_REFRESH_REQUIRED`（`service.py:47`），提示文案在 `routes.py:39-40` |
| `node_describe` | `tools/canvas.py:105-107` → `api/canvas.py:47-54`：`{action:"node_describe", node_type}` | `routes.py:262`；同样要求 scoped 页面（`service.py:46-47`） | 同上 | 同上 | 同上 | 无租约 | — |
| `canvas_apply` | `tools/canvas.py:110-122` → `api/canvas.py:47-54`：`{action:"apply", target_id, expected_revision, commands[]}`；成功后本地记 `record_canvas_change`（`tools/canvas.py:118-121`） | `routes.py:262` | 同上 | `CanvasBroker.dispatch`；`add_node` 需 scoped 页面（`service.py:46-47`）；同 `command_id` 同内容可重放，不同内容 `COMMAND_ID_CONFLICT`（`service.py:32-35`） | `Command` 判别联合 `tools/canvas.py:44-64`；回执 `CanvasReceipt` | 无租约；`MAX_COMMANDS=256`（`service.py:7`、判定 `:48`），超限 `CANVAS_BUSY` | 【事实】唯一带 `destructiveHint` 的画布工具 |
| `canvas_command_status` | `tools/canvas.py:125-127` → `api/canvas.py:78-83`：`GET canvas/commands/{id}` | `routes.py:263` | 同上 | `CanvasBroker.receipt(command_id, ticket)`（`service.py:63-70`） | `CanvasReceipt`；未知命令 404 `CANVAS_COMMAND_UNKNOWN`（`routes.py:186-189`） | 无租约 | 票据表在进程内存，重启即失效 |
| `canvas_list_subgraphs` | `tools/canvas.py:130-132`：`{action:"canvas_list_subgraphs", target_id}` | `routes.py:262` | 同上 | `CanvasBroker.dispatch` | 同上 | 无租约 | — |
| `canvas_open_subgraph` | `tools/canvas.py:135-138`：`{action:"canvas_open_subgraph", target_id, graph_id}`，`request_id` 作为 `command_id` | `routes.py:262` | 同上 | 同上 | 同上 | 无租约 | 幂等键复用同一票据机制 |
| `node_inspect` | `tools/node_tuning.py:15-17` → `api/canvas.py:47-54`：`{action:"node_inspect", target_id, node_id}` | `routes.py:262` 入站，**回执在 WebSocket 读循环里被改写**：`routes.py:98-107` | 同上 | `NodeTuning.inspect(session, reply)`（`workflow/preview/inspection.py:96-137`）：`_validate_provenance`/`_read_source` 在 `to_thread`，`service.current_job` 在 `to_thread`（`:118`） | 回执含前端私有字段 `private_source/private_result_scope/private_provenance`，被服务端弹出并替换成 `input_state/input_ref/current_result*`（`inspection.py:97-99`、`:135-137`） | 【事实】`NodeTuning` 直接读 `self.runtime.storage`（`inspection.py:57-59`），**未持租约**；单次 `inspect` 上限 5s 等待 + 后续 to_thread 工作 | 输入引用表在 `NodeTuning.inputs`（`:34`），TTL 900s、上限 256（`:117-133`） |
| `node_compare` | `tools/node_tuning.py:20-29` → `api/canvas.py:136-145`：`POST canvas/node/compare`，body `{session_id,target_id,node_id,input_ref,view}` | `routes.py:264`（`POST /canvas/node/{action}`，仅允许 `compare`，`routes.py:222-223`） | 同上 | `NodeTuning.compare(request, live)`（`inspection.py:130-156`）：先重新 `node_inspect`（`routes.py:209-219` 的 `live`），再 `validate_input`（`inspection.py:122-128`）、`render_view`/`current_view` 各在 `to_thread` | 请求 `CompareInput`（`workflow/preview/schemas.py:12-19`，`strict, extra=forbid`）；响应 `{"images":[{side,geometry,data(base64)}], view, input_ref, result_id, effective_parameters, aligned}`（`inspection.py:148-156`） | 无租约；单次比较含 1 次浏览器往返 + 2 次渲染 | 失败一律 409 + `{"error":{"code":...}}`（`routes.py:230-231`） |
| `WorkflowClient.action`（Step 08 依赖） | `mcp/api/workflow.py:65-71`：`canvas.dispatch(canvas.select(session_id), {action, ...}, request_id)` | `routes.py:262` | 同上 | `CanvasBroker.dispatch` | 同 `CanvasEnvelope` | 无租约 | 【事实】两个画布方法被非画布工具复用，是 Step 07 唯一的兼容约束 |

骨架事实（三处职责归属）：

| 关注点 | 归属 | 证据 |
| --- | --- | --- |
| 会话选择（无 session 时） | **MCP**：`mcp/api/canvas.py:121-134`（歧义/未确认/不可用三种 ToolError） | 【事实】后端只提供页面 ID 列表（`routes.py:184`），不做选择 |
| 命令分发与去重/超时 | **后端** `CanvasBroker.dispatch` | 【事实】`workflow/canvas/service.py:30-60`：同 ID 冲突、页面存在性、scoped 能力、票据上限、`expires_at`、5s 等待、10s 兜底 unconfirmed |
| 回执结构校验 | **后端在先、MCP 重复一次** | 【事实】`routes.py:82-85` `CanvasReceipt.model_validate`；`mcp/api/canvas.py:85-93` 再按 `CommandReceipt` 校验 command/session/error 一致性 |
| 回执内容增强（体积上限、node_inspect 调参、workflow_list 校验、失败日志） | **后端**，且**只在 WebSocket 读循环里发生** | 【事实】`routes.py:78-133`：`size > MAX_MESSAGE` → `CANVAS_RESULT_TOO_LARGE`；`tuning.inspect`；`validate_workflow_listing`；`record("canvas.command", ...)`；最后 `broker.finish` |
| 输入引用校验 | **后端** `NodeTuning.validate_input` | 【事实】`inspection.py:122-128`：引用存在 + 未过期 + target 绑定 + 源文件指纹未变，否则 `INPUT_REFERENCE_EXPIRED`/`SOURCE_CHANGED` |
| 页面连接管理 | **后端** `CanvasBridge` | 【事实】`host/canvas_bridge.py:10-51` 只做 socket 生命周期、`session_id` 分配、`scoped_nodes` 标记、错误日志；模块 docstring 明确「不拥有回执」 |

---

## 3 目标直连入口

### 3.1 交付形态（【建议】）

```
host/extension.py:87-93  ── canvas_commands=canvas_commands(runtime) ──┐
                                                                        ▼
host/mcp_runtime.py  def canvas_commands(runtime)  → 窄能力对象（4 个 async 方法）
                                                                        ▼
mcp/server.py:65-73  LocalCanvas(host_url, host_instance_id, commands) ─┬─ register_canvas_tools
                                                                        ├─ register_node_tools
                                                                        └─ (Step 08) WorkflowClient
```

`LocalCanvas` 继承 `CanvasClient` **只覆盖 `request`**（3 个 HTTP 原语 → 4 条 route 映射），因此 `dispatch`/`select`/`online_targets`/`search_nodes`/`command_status`/`validate_receipt`/`compare` 全部沿用现有实现，`WorkflowClient(CanvasClient)` 的写法与 `tests/mcp/protocol/connection/test_http_sessions.py:11-15` 的 `monkeypatch(CanvasClient, 'dispatch')` 都继续有效。

### 3.2 拟新增的宿主能力方法

宿主侧 `workflow/canvas/service.py` 新增 `CanvasCommands`（持有唯一的 `CanvasBroker` 与 `NodeTuning`）：

| 能力方法（宿主侧，async 除注明） | 参数校验 | 实例校验 | 异常映射 | 线程与租约 |
| --- | --- | --- | --- | --- |
| `sessions(instance_id) -> list[str]`（可同步） | 无其他入参 | `instance_id` 比对成功后返回；不匹配 → `TARGET_INSTANCE_MISMATCH` | 无 | 主线程；只读 `bridge.pages` |
| `dispatch(instance_id, session, payload, command_id) -> dict` | `CanvasEnvelope.model_validate({"session_id","command_id","payload"})` 复用 `workflow/canvas/schemas.py:41-47`；非 `workflow_import` 用 `len(json.dumps(payload)) <= MAX_MESSAGE` 复刻 `routes.py:239` | `instance_id != runtime.runtime_instance_id` → `TARGET_INSTANCE_MISMATCH`（对应 `dispatch.py:222-229` 的 runtime 头语义） | `CanvasError(code, status)` 原样上抛（`service.py:13-17`，status 404/409/503）；不发 `web.Response` | 事件循环内 await `broker.dispatch`；**禁止包 `to_thread`**（WS 写入与 `asyncio.Future` 绑定同一 loop，`service.py:30-68`） |
| `receipt(instance_id, command_id) -> dict \| None` | command_id 规范 UUID 由调用方（MCP）保证；未知票据返回 `None` → MCP 映射 `CANVAS_COMMAND_UNKNOWN` | 同上 | 同上 | 主线程 |
| `compare(instance_id, request: dict) -> dict` | `CompareInput.model_validate(request)`（`workflow/preview/schemas.py:12-19`） | 同上；存储侧不加新前置校验，保持与今天一致 | `StorageError`（`INPUT_REFERENCE_EXPIRED`、`SOURCE_CHANGED`、`PREVIEW_UNALIGNED_USE_FULL`、`PREVIEW_UNAVAILABLE`、`STORAGE_UNAVAILABLE`、`INVALID_REQUEST`）原样上抛；`OSError` 由上抛给调用方映射 `SOURCE_UNAVAILABLE` | 内部沿用 `tuning.compare` 的 `to_thread`（`inspection.py:141`、`:145`）；**不新增长期租约**，与现有 HTTP 路径等价 |

实质改动：`routes.py:186-190`（sessions/receipt）、`routes.py:209-233`（`live` + compare）三段**逻辑整体下沉**到 `CanvasCommands`，路由只保留 `web.json_response`/`fail()` 的 HTTP 适配。

### 3.3 返回到 MCP 的异常语义

| 宿主抛出 | 现状（HTTP 路径） | 直连后的 MCP 表现（【建议】） |
| --- | --- | --- |
| `CanvasError("CANVAS_UNAVAILABLE", 404)` 等 6 种 | `fail()` → 404/409/503 + `{"error":{"code"}}`；`native_handler` 补 `X-Request-ID`/失败头 | `LocalCanvas.request` 抛 `HostResponseError(f"{code}: {message}", status=exc.status, code=code)`；`select()` 依赖的前缀 `CANVAS_UNAVAILABLE:` 不变（`mcp/api/canvas.py:111-113`） |
| `StorageError`（compare/inspect 阶段） | `fail(exc, 409, "compare_canvas_inputs", ...)`（`routes.py:230-231`） | 同样转 `HostResponseError`，status 取 `spec_for(code).http_status`（`core/error_catalog.py:133-134`）——**不能统一用默认 422**：`CANVAS_*`/`WORKFLOW_*`/`COMMAND_ID_CONFLICT` 不在 `ERRORS` 表（`core/error_catalog.py:11-100` 无这些键） |
| 回执 `state != completed` | `live()` 里 `raise StorageError(error.get("code", "CANVAS_UNAVAILABLE"))`（`routes.py:215-219`） | 保持同一条转换，仍属宿主侧 |
| `OSError` | 409 `SOURCE_UNAVAILABLE`（`routes.py:232-233`） | 宿主侧映射同上，MCP 收到同一 code |

`ToolRunLog` 只要求异常带 `status/code/evidence/request_id`（`mcp/runtime/runlog.py:212-216`、`runtime/runlog.py:134-142`），复用 `HostResponseError` 即可，不需要新异常类型。**日志差异**：直连后没有宿主 `X-Request-ID`，`failure_role` 由 `propagated` 变 `primary`、`mcp.http` 事件消失（`mcp/runtime/runlog.py:118-131`、`:134-142`）；这是预期的去噪结果，但要在验收记录里写明。

### 3.4 线程与租约（明确结论）

- **【事实】** 画布命令不能像 `equipment_lookup` 一样包 `asyncio.to_thread`：`CanvasBroker.dispatch` 会 `await page.send_json(...)` 与 `asyncio.wait_for(shield(ticket.result))`（`service.py:59-66`），`Ticket.result` 由 `asyncio.get_running_loop().create_future()` 创建（`service.py:53`），必须留在宿主事件循环的任务里。
- **【事实】** MCP 与宿主共用同一事件循环：`mcp_runtime.start()` 用 `asyncio.create_task(self._serve(server, sock))` 起 uvicorn（`host/mcp_runtime.py:195`），因此工具协程里 `await` 宿主能力是合法的。
- **【事实】** 存储租约在这里只有读侧需要：`NodeTuning` 直接访问 `runtime.storage`（`inspection.py:57-59`、`:63`），**今天就没有租约**；它的阻塞工作已经在线程池里（`inspection.py:96`、`:99`、`:118`）。
- **【建议】** Step 07 不新增租约（保持行为等价）；若要补，最小改动是 `NodeTuning._read_source`/`_path` 在 `to_thread` 内部 `with self.runtime.lifecycle.storage_request()`，与 `equipment_lookup` 的写法对齐（`host/mcp_runtime.py:95-96`）。`preview` 属 Core/Preview Feature（`plan-01-delivery-steps.md:24`），本步不越界。

### 3.5 为什么 Step 07 必须先给出公共调用方式（Step 08 约束）

- **【事实】** `WorkflowClient.__init__` 复制 `canvas.base_url/transport/session`（`mcp/api/workflow.py:61-63`），`action()` 完全依赖 `canvas.select/dispatch`（`:65-71`）。8 个 `workflow_*` 工具（`mcp/tools/workflow.py:17-60`）经它下发画布命令。
- **【事实】** `WorkflowExecution`（`workflow/execution/service.py:38`）以 broker 为构造参数并直接读 `self.canvas.commands` / `self.canvas.receipt(...)`（`:60`、`:64`），由 `workflow_routes(runtime, broker)`（`workflow/execution/routes.py:88-89`）注入。
- **【建议】** 只要 `CanvasCommands` 暴露 `commands` 字典与 `receipt()`（或直接用它替换 broker 参数），Step 08 可以不改 `WorkflowExecution` 的调用形状；Step 07 保持 `WorkflowClient` 走现有 `CanvasClient` HTTP 实例（`mcp/server.py:70`），Step 08 把它换成 `LocalCanvas` + 本地执行能力后删除 HTTP 客户端。

---

## 4 文件与符号清单

| 动作 | 文件 | 行范围 | 符号 | 说明 |
| --- | --- | --- | --- | --- |
| 修改 | `src/astrophoto/workflow/canvas/service.py` | 追加约 45 行（现有 `:1-86` 不动） | 新增 `class CanvasCommands`（`__init__(runtime)` 内建 `CanvasBroker(CanvasBridge())` + `NodeTuning(runtime)`；方法 `sessions`/`receipt`/`dispatch`/`compare`） | broker 与 tuning 的唯一所有者；`WorkflowExecution` 需要的 `commands`/`receipt` 通过它转发 |
| 修改 | `src/astrophoto/workflow/canvas/routes.py` | `:175-251`（`agent`）、`:253-268`（`canvas_routes`） | `agent` 改为委托 `commands.*`；`socket`(`:72-146`) 改从 `commands` 取 `bridge`/`commands`/`tuning`；`canvas_routes` 构造并挂 `runtime.canvas = commands` | 路由只保留 HTTP 适配（`fail`/`json_response`/`CompareInput` 校验/`workflow_path` 校验）；`workflow_routes(runtime, commands)` |
| 修改 | `src/astrophoto/host/bootstrap.py` | `:18-22`（TYPE_CHECKING 导入）、`:28-46`（`Runtime` 字段） | `Runtime.canvas: CanvasCommands \| None = None` | 与既有 `mcp`（`host/bootstrap.py:34`）、`previews`（`:38`）同层次；不新增 host→workflow 的运行时导入 |
| 修改 | `src/astrophoto/host/mcp_runtime.py` | 追加于 `:109` 之后；`__init__` `:114-117`；`create_http_app` 调用 `:180-182` | 新增 `def canvas_commands(runtime)`；`McpRuntime.__init__(..., canvas_commands=None)` 并透传 | 与 `equipment_lookup` 并列的第二个窄能力；只在调用时读 `runtime.canvas`（时序见 `extension.py:98` → `:114`） |
| 修改 | `src/astrophoto/host/extension.py` | `:87-93` | `McpRuntime(..., canvas_commands=canvas_commands(runtime))` | 单点装配；`register_routes`（`:98`）先于 `mcp.start()`（`:114`），保证 `runtime.canvas` 已就位 |
| 修改 | `src/astrophoto/mcp/server.py` | `:41-45`（签名）、`:65-73`（装配）、`:83-87`（`create_http_app` 透传） | `create_server(..., canvas_commands=None)`；`canvas = LocalCanvas(url, host_instance_id, canvas_commands) if canvas_commands else CanvasClient(...)` | 装配期二选一；无能力（测试、独立进程）时保持今天行为 |
| 修改 | `src/astrophoto/mcp/api/canvas.py` | 追加类（约 35 行），`request` 重写 | 新增 `class LocalCanvas(CanvasClient)`：`__init__(base_url, instance_id, commands)`、`async request(method, path, *, body=None)` 映射 `("GET","sessions")`/`("POST","commands")`/`("GET",f"commands/{id}")`/`("POST","node/compare")` | 4 个分支 → 4 个能力方法；`StorageError`/`CanvasError` → `HostResponseError` |
| 修改 | `docs/modules/mcp.md` | `:29` 之后新增段落 | 直连能力说明 | 参照既有「`equipment_get` 经宿主注入的窄查询能力」写法，写清绑定、租约、线程与等价性测试 |
| 建议修改 | `docs/modules/workflow.md` | `:78` | — | 【事实】该行引用 `src/astrophoto/host/canvas_run.py`，仓库不存在此文件（实际为 `canvas_bridge.py`/`queue.py`/`workflow_files.py`）；来源不一致，以源码为准 |
| 不修改 | `src/astrophoto/workflow/preview/inspection.py` | — | — | 预览算法与调参策略归 Core/Preview Feature（`plan-01-delivery-steps.md:24`）；本步只调用不改写 |
| 不修改 | `src/astrophoto/api/dispatch.py`、`api/routes.py` | — | — | 原生分发与镜像路由 Step 07 不动，Step 09 统一裁决 |
| 删除 | — | — | — | 本步无删除；`GET /canvas/outputs/{id}`（`routes.py:266`）无 MCP 消费者，留待 Step 09 |

---

## 5 测试清单

| 测试文件 | 用例或参数组 | 覆盖点 | 缺口 |
| --- | --- | --- | --- |
| `tests/integration/test_canvas_api.py:21` | `test_workflow_concurrent_create_publishes_only_one_complete_file` | `POST /canvas/workflows` 原子发布、409、非法路径 | 不涉及命令通道 |
| 同上 `:49` | `test_workflow_create_separates_bad_input_from_internal_errors`（3 参数） | 输入错误 vs 内部错误、错误不外泄 | — |
| 同上 `:78` | `test_formal_output_metadata_requires_local_agent_and_resolves_registered_file` | `GET /canvas/outputs/{id}` 准入与解析 | 无 MCP 消费者，属 Step 09 删除候选 |
| 同上 `:107` | `test_canvas_reply_is_bound_to_the_target_and_edit_id_is_replayable` | 回执绑定会话、同 ID 重放、`COMMAND_ID_CONFLICT` | 直连路径无对应用例 |
| 同上 `:147` | `test_canvas_transport_oserror_keeps_unconfirmed_receipt_without_resending` | WS 写失败 → `unconfirmed` 不重发 | — |
| 同上 `:171` | `test_scoped_node_commands_require_current_browser_capability` | `scoped_nodes` 能力对 `node_search`/`node_describe`/`add_node` 的门禁 | 能力判定在 `CanvasBroker`（`service.py:46-47`），直连后仍覆盖 |
| 同上 `:212` | `test_node_inspect_internal_failure_returns_rejected_receipt_without_disconnect` | `tuning.inspect` 抛错 → `rejected` + `INTERNAL_STORAGE_ERROR` + 不断连 | — |
| 同上 `:245`/`:301` | `test_workflow_list_rejects_invalid_page_*`（2 组） | 回执侧分页校验 | `workflow_*` 属 Step 08 |
| 同上 `:318` | `test_workflow_file_receipt_survives_broker`（2 参数） | `partial`/`unconfirmed` 回执透传 | Step 08 |
| 同上 `:348` | `test_agent_tunes_and_reads_current_canvas_result` | 端到端 `node_inspect` → `apply` → `compare`（含 PNG 像素、`SOURCE_CHANGED`、`PREVIEW_UNALIGNED_USE_FULL` 之外的主要分支） | 直连路径需要同构用例 |
| `tests/mcp/domains/canvas/test_canvas_selection.py:26`/`:41` | 会话选择 2 例 | 歧义/未确认/不可用、非法会话与回执 | 只测 `CanvasClient` 选择逻辑（不涉 HTTP 或直连） |
| 同上 `:53` | `test_node_search_rejects_unpaginated_or_inconsistent_browser_receipts` | `NodeSearchPage` 分页一致性 | — |
| 同上 `:66` | `test_recent_canvas_changes_record_only_confirmed_commands` | `connections.record_canvas_change` 触发条件 | 直连后 `connections` 传参不变（`mcp/server.py:71`） |
| 同上 `:97`/`:110` | 变更归属与断连清理 2 例 | 最近目标、`forget_canvas` | — |
| `tests/mcp/protocol/connection/test_http_sessions.py:11-15` | monkeypatch `CanvasClient.dispatch` 后断言 `canvas_changes` | 连接登记 + 画布变更归属 | 【事实】patch 针对类属性 → `LocalCanvas` 必须继承 `CanvasClient` 才能继续被覆盖 |
| `tests/mcp/domains/workflow/test_workflow_tools.py:91`/`:159` | mock transport 断言命中 `/astrophoto/v1/canvas/commands` | `WorkflowClient` 复用画布分发 | Step 07 不改这些工具 → 用例保持通过；Step 08 需改写断言 |
| `tests/integration/test_http_dispatch.py:332` | `test_canvas_native_failure_adds_evidence_without_changing_body_or_http_status` | 原生路由失败头的补全与日志字段 | Step 07 不改原生分发 → 不变 |
| `tests/integration/test_workflow_execution_api.py:106` | `test_workflow_status_recovers_the_original_canvas_receipt_and_then_native_job` | `WorkflowExecution` 读 broker 票据 | 依赖 `workflow_routes(runtime, broker)` 的入参形状 |
| `tests/backend/test_bundle_contract.py:12`/`:46` | `NodeTuning(...).service` | `preview` 能力缺失/存在 | 只覆盖 service 属性 |

**Step 07 需新增（【建议】）**

| 测试文件 | 用例或参数组 | 覆盖点 |
| --- | --- | --- |
| `tests/mcp/domains/canvas/test_local_canvas.py`（新） | 4 条 route 映射各 1 例；`CanvasError`→`HostResponseError` 状态表；`StorageError`→状态由 `spec_for` 决定 | `LocalCanvas.request` 的路由与异常映射；伪造 capabilities，断言零 HTTP |
| 同上 | 回执校验复用：`command_id` 不符 / `session_id` 不符 / `rejected` 无 error → `INVALID_RESPONSE` | 直连路径保留 MCP 侧回执校验 |
| `tests/integration/test_canvas_direct.py`（新） | 假 WS 页面 + 真 `CanvasBroker`/`NodeTuning`，经 `create_server(..., canvas_commands=...)` 调 `canvas_get`/`canvas_apply`/`canvas_command_status`/`node_inspect`/`node_compare` | 直连全链路、`input_ref` 在同一 `NodeTuning` 上流转、断连→`unconfirmed`、超时、`CANVAS_UNAVAILABLE` |
| 同上 | 断言 `httpx.MockTransport` 记录到的请求为 0（`transport` 传一个会失败的 handler） | 「工具零 HTTP」的正向证据（对齐 `tests/integration/test_equipment_api.py:396-424` 的做法） |
| 同上 | 实例不匹配：能力注入 `instance_id` 与 runtime 不符 → `TARGET_INSTANCE_MISMATCH` | 实例校验 |
| `tests/integration/test_canvas_api.py`（补充） | 现有用例不动；新增对 `CanvasCommands.compare` 的直接调用 1 例 | 路由与能力共用同一实现 |

**缺口（明确记录）**：本报告为只读规划期，未运行任何测试；真实宿主（浏览器页面 + 真 `comfyui` 前端）下的命令往返、`node_compare` PNG 回传未验证，需在 Feature 闭环阶段的真实宿主验证里补（`plan-01-delivery-steps.md:92`「真实验证现有画布及工作流命令」）。

---

## 6 冲突与风险

| 问题 | 证据 | 影响 | 建议 |
| --- | --- | --- | --- |
| broker 与 tuning 是 `canvas_routes()` 的局部变量，外部无法共享 | `workflow/canvas/routes.py:253-268`；`workflow/execution/routes.py:88-89`；`workflow/preview/inspection.py:34` | 直连若另建实例：命令票据查不到（`CANVAS_COMMAND_UNKNOWN`）、`input_ref` 全部失效（`INPUT_REFERENCE_EXPIRED`），且两个 broker 各自计 `MAX_COMMANDS` | 提升为 `CanvasCommands` 单例，路由与能力共用（§3、§4） |
| 回执校验与内容增强只在 WS 读循环发生 | `routes.py:78-133` | 直连路径若绕过 `on_reply` 就丢掉体积上限、`node_inspect` 调参、`workflow_list` 校验与失败日志 | 直连只调用 `broker.dispatch`，**不绕过**读循环；能力层不重复实现这些规则（失败日志在 `routes.py:116-132`） |
| `CanvasClient.compare` 的响应模型只校验 `side/data`，多余字段被丢弃 | `mcp/api/canvas.py:18-19`、`:139-145` | `node_compare` 的 `geometry/view/effective_parameters/aligned` 只经 `node_tuning.py:26-29` 原样透传，无 MCP 侧校验 | 保持现状（属 Step 09 契约收敛），本次不改，勿在直连时顺手加校验 |
| 画布错误码不在 `ERRORS` 表 | `core/error_catalog.py:11-100`、`:133-134`；`workflow/canvas/service.py:13-17` | 直连时若用 `spec_for(code).http_status` 统一映射，`CANVAS_UNAVAILABLE` 会变成 422 并落入 `input` 类别，MCP 日志与错误语义都错 | 优先用 `CanvasError.status`；`StorageError` 才用 `spec_for` |
| `NodeTuning` 在无租约下读 `runtime.storage` | `workflow/preview/inspection.py:57-59`、`:63`；`storage/lifecycle.py:321-331` | 与 reset 竞争时可能读到已关闭的库（今天 HTTP 路径同样如此，不是新引入） | Step 07 保持等价；补租约的改动放 Core/Preview Feature，或在本步只做 `to_thread` 内的 `storage_request()`（最小） |
| 直连绕过 `X-AstroPhoto-Runtime-ID` 与 `direct_local_request` 两道门 | `api/routes.py:124-131`；`workflow/canvas/routes.py:176-182` | 画布写入的准入只剩「同进程持有能力对象」这一事实 | 能力对象按 runtime 构造并校验传入的 runtime 实例 id；不把能力导出到 MCP 之外 |
| MCP 工具层没有 `X-AstroPhoto-Instance-ID`，画布无业务实例绑定 | `mcp/api/canvas.py:44-54`（不传 `expected_instance`）；`api/http.py:120-141` | 画布命令今天只靠 runtime 身份；会话 ID 是浏览器侧随机 UUID | 直连照抄 runtime 身份语义，不新增业务实例约束（会与 `requires_storage=False` 冲突，`routes.py:257`） |
| 请求体积门禁差异 | `routes.py:239`（`raw` 字节）vs 直连只能拿到已解析 dict | 极长 `set_parameters` 字符串（`tools/canvas.py:16` 的 `Scalar` 无长度上限）在 HTTP 路径被 413 拒绝，直连可能放行 | 能力层按 `len(json.dumps(payload))` 复刻 256 KiB 门禁并保留 `workflow_import` 豁免 |
| `mcp.http` 事件与 `X-Request-ID` 关联消失 | `mcp/api/http.py:100-108`；`api/dispatch.py:260-262`；`mcp/runtime/runlog.py:118-142` | MCP 日志里画布失败由 `propagated` 变 `primary`，链路少一跳；排障时要靠 `canvas.command`（`routes.py:116-132`）对齐 | 在验收记录里写明日志口径变化；`canvas.command` 事件沿用页面握手上下文（与今天一致，见 `host/canvas_bridge.py:28-38`），不改 |
| `existing_runtime` 早退时不注册画布路由 | `api/routes.py:85-89`；`host/extension.py:50-53` | 若出现「同一 host 已有 runtime」的分支，`runtime.canvas` 为空而 MCP 仍会启动 | 【事实】该分支直接 `return`，不创建新 `McpRuntime` 也不启动 MCP（`extension.py:50-53`），故不会用到能力；不要为它加兜底 |
| 客户端与宿主可能不同 loop | `host/mcp_runtime.py:195`（同一 loop 起 uvicorn） | 若未来把 MCP 迁到独立线程/进程，`await broker.dispatch` 会跨 loop 失败 | 能力对象须在使用时断言所属 loop（或直接依赖同 loop 事实并在测试中覆盖） |
| 文档与源码不一致 | `docs/modules/workflow.md:78`（`host/canvas_run.py` 不存在） | 读者按文档找不到文件 | 随本步一并修正为 `host/{canvas_bridge,queue,workflow_files}.py` |
| `analysis-01` 行号漂移 | `analysis-01-current-architecture.md:164`（`routes.py:234`）、`:168`（`routes.py:82-85`） | 复核时对不上 | 实际为 `routes.py:248`（`broker.dispatch`）与 `:83-85`（`CanvasReceipt` 校验）；以源码为准 |

---

### 6.1 待主 Agent 裁决

1. **能力粒度**：窄能力对象（本报告推荐，与 `equipment_lookup` 同构、改动最小）vs `proposal-01` 的通用 `bridge.call_native(method, path, body)`（`proposal-01-target-architecture.md:149`）。后者要先把 7 个画布处理器的 request/response 全部剥离，收益是 Step 08/09 一次到位。
2. **`WorkflowClient` 在 Step 07 是否一并切到 `LocalCanvas`**：切换到同一对象可让 8 个 `workflow_*` 工具的画布命令也变直连（超出本步职责，但零额外成本，因为 `LocalCanvas` 已含 `dispatch/select`），代价是 Step 08 的验收边界变模糊。
3. **画布请求体积门禁**是否在直连路径复刻（§6 第 8 行），或明确接受差异并在 Step 09 删除该门禁。
