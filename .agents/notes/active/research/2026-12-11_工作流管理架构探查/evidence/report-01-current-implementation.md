# 「Agent 管理 Workflow」现状实现报告

只读审计。所有结论在以下行号处可复核；未执行 git 操作，未改动源码、测试与文档。

标记约定：【事实】= 源码/测试直接可证；【推断】= 由代码结构推导，未运行验证；【建议】= 设计判断。

## 1. 模块清单

### 1.1 MCP 工具层（`src/astrophoto/mcp/tools/`）

| 路径 | 行数 | 职责 | 被谁调用 |
| --- | --- | --- | --- |
| `workflow.py` | 82 | 13 个工具声明：`workflow_list/get/new/open/save/rename/delete/import/run/status/cancel`、`artifact_get`；只做参数标注与 `api.action` 转发（`workflow.py:14-82`） | `mcp/server.py:72` 注册；Agent 客户端经 MCP 调用 |
| `canvas.py` | 138 | 9 个工具：`canvas_list_sessions/get/find_nodes`、`node_search`、`node_describe`、`canvas_apply`、`canvas_command_status`、`canvas_list_subgraphs`、`canvas_open_subgraph`；`Add/Update/Remove/Connect/Disconnect` 命令模型在此定义（`canvas.py:21-64`） | `mcp/server.py:71`；`node_tuning.py:11` 复用 `NodeId` |
| `node_tuning.py` | 29 | `node_inspect`、`node_compare`，后者把 PNG 放进 `ToolResult` 内容（`node_tuning.py:20-29`） | `mcp/server.py:73` |

### 1.2 HTTP 客户端层（`src/astrophoto/mcp/api/`）

| 路径 | 行数 | 职责 | 被谁调用 |
| --- | --- | --- | --- |
| `canvas.py` | 145 | `dispatch` 生成/携带 `command_id` 并校验回执（`canvas.py:47-54,85-94`）；`select` 自动选页（`canvas.py:121-134`）；`online_targets` 并发 inspect（`canvas.py:96-119`） | `tools/canvas.py:71-137`、`tools/workflow.py:23-61`（经 `WorkflowClient`） |
| `workflow.py` | 116 | `run`→`canvas.dispatch` + `validate_run_receipt`（`workflow.py:12-22,70-74`）；`status/cancel/artifact` 走 `GET /workflow/status` 等（`workflow.py:76-116`） | `tools/workflow.py:65-81` |
| `http.py` | 203 | 唯一 HTTP 传输；实例头 `X-AstroPhoto-Instance-ID`/`X-AstroPhoto-Runtime-ID`（`http.py:20-21`）；非 GET 先探 `status` 1s（`http.py:157-161`）；剥 Cookie（`http.py:104-106`） | 全部 `api/*`（`server.py:46`） |
| `contracts.py` | 25 | `CanonicalID`、`HTTPModel(strict)`、`OpaquePage` 响应基元 | `api/workflow.py:8`、`api/http.py:190` |
| `status.py` | 119 | `target_binding` 把句柄绑到 `storage_instance_id`（`status.py:98-119`）；`inspect_host` 1s 探活（`status.py:83-97`） | `protocol/` 与 `tools/` 的目标绑定 |
| `comfy.py` | 31 | 仅读宿主 `system_stats`/`object_info` 做诊断，不参与工作流编辑链 | `api/status.py` 之外的诊断路径 |

### 1.3 aiohttp 路由层

| 路径 | 行数 | 职责 | 被谁调用 |
| --- | --- | --- | --- |
| `workflow/canvas/routes.py` | 268 | 路由表 `canvas_routes`（`routes.py:253-268`）：`/canvas/socket`、`/sessions`、`POST /commands`、`GET /commands/{id}`、`POST /node/{action}`、`POST /workflows`、`GET /outputs/{id}`，并挂载 `workflow_routes`（`routes.py:267`）。含 WS 中继 `socket`（`routes.py:72-147`）、Agent 入口 `agent`（`routes.py:175-251`）、缓存对账 `reconcile_cache`（`routes.py:149-173`） | `api/routes.py:70` 注册；对公开前缀与实例前缀各注册一份（`api/routes.py:97`），`/canvas/socket` 不镜像 |
| `workflow/canvas/schemas.py` | 64 | `CanvasEnvelope`（`session_id`+`command_id`+`payload`，strict、extra=forbid，`schemas.py:41-46`）；`CanvasCommand.action` 16 项白名单（`schemas.py:23-30`）；`CreateWorkflow.content`（`schemas.py:49-53`） | `routes.py:235`、`routes.py:51` |
| `workflow/canvas/workflows.py` | 43 | `validate_workflow_command` 在派发前把路径收敛到库根（`workflows.py:9-25`）；`validate_workflow_listing` 逐项复核列表（`workflows.py:28-43`） | `routes.py:242`、`routes.py:88` |
| `workflow/execution/routes.py` | 95 | `/workflow/status`、`POST /workflow/jobs/{id}/cancel`、`/workflow/artifacts/{id}`（`routes.py:87-95`）；实例头校验（`routes.py:59-63`） | `canvas_routes` 内 `routes.py:267` |
| `workflow/execution/schemas.py` | 36 | `StatusQuery`（二者互斥，`schemas.py:8-15`）、`NativeJob`（终态必须有 `outputs`，`schemas.py:18-27`）、`NativeCancellation` | `service.py:47,95` |

### 1.4 业务服务层

| 路径 | 行数 | 职责 | 被谁调用 |
| --- | --- | --- | --- |
| `workflow/canvas/service.py` | 86 | `CanvasBroker`：`command_id` 重放/冲突（`service.py:31-35`）、单页面限制（`service.py:36-37`）、`MAX_COMMANDS=256` 淘汰（`service.py:7,48-52`）、`expires_at`（`service.py:57-62`）、`WAIT_SECONDS=5` 等待与 10s 兜底 unconfirmed（`service.py:8,55-56,65-68`）、`receipt/finish/disconnect`（`service.py:71-86`） | `routes.py:248`、`routes.py:211`、`execution/service.py:57` |
| `workflow/execution/service.py` | 118 | `WorkflowExecution.status/cancel/artifact`；按 `request_id` 回查 broker 票或宿主 job（`service.py:53-74`）；256 条已确认取消缓存（`service.py:90-95`） | `execution/routes.py:47-56` |
| `workflow/execution/artifacts.py` | 56 | `task_artifacts` 从宿主 outputs 投影 artifact（`artifacts.py:13-56`）；`registered_output` 解析正式 FITS（`artifacts.py:6-11`） | `execution/service.py:70,108`、`canvas/routes.py:229` |
| `workflow/execution/inputs.py` | 275 | `resolve_file/folder`（`inputs.py:21-115`）、`result_scope`（含 `tab:` 前缀，`inputs.py:119-131`）、汇集/提取发布（`inputs.py:133-215`） | 节点执行，不入画布命令链 |
| `workflow/execution/extract_failures.py` | 105 | 阶段化失败证据 | `inputs.py:15` |
| `workflow/results.py` | 96 | 同一次 prompt 内的正式结果租约（`ContextVar`，`results.py:39-71`） | `host/extension.py:117` 注册 cache provider |
| `workflow/node_definition.py` | 343 | 节点端口/控件/预览声明，决定画布 widget 与 `bundle.onNodeParametersApplied` 可达能力；**不参与命令校验** | 节点注册与前端 `node_components` |

### 1.5 宿主桥接层（`src/astrophoto/host/`）

| 路径 | 行数 | 职责 | 被谁调用 |
| --- | --- | --- | --- |
| `canvas_bridge.py` | 51 | WS 会话注册、`pages`/`scoped_node_pages`（`canvas_bridge.py:12-13`）、15s 心跳（`:15`）、消息分发到 `on_reply`（`:33`）、断开清理（`:47-50`） | `canvas/routes.py:74,147` |
| `workflow_files.py` | 48 | `workflow_path` 库根包含性校验（`workflow_files.py:12-27`）；`create_workflow_file` 临时文件 + `os.link` 原子不覆盖发布（`:30-51`） | `canvas/routes.py:62`、`canvas/workflows.py:6` |
| `queue.py` | 52 | 回环 `HostQueue`：`GET /api/jobs/{id}`、`POST /api/jobs/{id}/cancel`、`HEAD /view`，5s 总超时（`queue.py:10-19,22-33`） | `execution/routes.py:71`、`execution/service.py:47,88,108` |
| `mcp_runtime.py` | 284 | 固定端口监听器、`/astrophoto-instance/{uuid}` 前缀、`ConnectionRegistry`（`mcp_runtime.py:34-43,135-160`） | `host/extension.py:105-114` |
| `bootstrap.py` | 104 | `Runtime` 数据类，含 `workflow_root`（`bootstrap.py:38`） | `host/extension.py:62` |
| `extension.py` | 150 | `on_load` 设置 `workflow_root=public_user_dir/workflows`（`extension.py:75-79`）、注册路由（`:118`）、启动 MCP（`:130`） | ComfyUI V3 入口 |
| `integration.py` | 77 | `ExtensionLifecycle` 开关与资源生命周期（Siril 等），工作流链仅间接使用 | Bundle 装配 |

### 1.6 前端桥接层（`src/frontend/src/host/`）

| 路径 | 行数 | 职责 | 被谁调用 |
| --- | --- | --- | --- |
| `canvasBridge.ts` | 289 | WS 连接/2s 重连（`canvasBridge.ts:227-288`）、`mutations` 单写锁（`:230-255`）、`expires_at` 校验（`:250`）、`current()` 目标身份（`:41-63`）、`revision()` 图指纹（`:65-79`）、`handle` 动作分发（`:81-226`）、apply 分支（`:175-224`）、回复大小限制 240KB/4MB（`:266-268`） | `src/frontend/src/main.ts:21` |
| `canvasActions.ts` | 260 | `parse` 命令解析（`:32-59`）、`editableWidgets` 可写性与取值范围（`:61-87`）、`editFingerprint`（`:102-107`）、`history` 撤销边界（`:109-123`）、`applyEdits` 预检+执行（`:126-256`）、`partial` 语义（`:251-252`） | `canvasBridge.ts:203` |
| `canvasRun.ts` | 113 | 提交拦截：`/jobs/{id}` 预查复用（`:8-14`）、劫持 `queueItems.pop`/`graphToPrompt`/`queuePrompt`、注入 `prompt_id=commandId`（`:60-90`） | `canvasBridge.ts:129` |
| `workflowActions.ts` | 146 | 文件语义：`safePath`（`:6-11`）、`document` 结构校验（`:13-19`）、`revision` = SHA-256（`:21-25`）、`list/get/new/open`（`:61-97`）、`save/import` 走 `/astrophoto/v1/canvas/workflows`（`:99-121`）、`rename/delete` 走宿主 `moveUserData`/`deleteUserData`（`:123-143`） | `canvasBridge.ts:134` |
| `workflowCache.ts` | 240 | 标签页缓存快照：`tabs` Map（`:23`）、300ms 轮询（`:200`）、`cache_snapshot` 发送与回执（`:167-186`）、重连清空 tab id（`:115-131`） | `main.ts:19`、`canvasBridge.ts:24,242-246` |

### 1.7 契约测试

| 路径 | 行数 | 覆盖 |
| --- | --- | --- |
| `tests/mcp/domains/workflow/test_workflow_tools.py` | 296 | run 回执校验、status/cancel/artifact 畸形响应、import 的 `partial`/`unconfirmed` |
| `tests/integration/test_canvas_api.py` | 458 | 回执绑定与会话隔离（`:107`）、传输失败不重发（`:147`）、`scoped_nodes` 能力门（`:171`）、`workflow_list` 分页复核（`:245,301`）、文件回执（`:322`）、调参+compare 全链（`:348`） |
| `src/frontend/tests/host/canvas.test.ts` | 45 | 节点创建的历史边界与只读拒绝 |

## 2. 六条调用链

### a) `workflow_list` / `workflow_get`（读文件）

1. Agent → `workflow_list`（`tools/workflow.py:16-21`）→ `WorkflowClient.action`（`api/workflow.py:63-68`）→ `CanvasClient.select`：未给 `session_id` 时先 `GET /canvas/sessions` 并对每页 `inspect`（`api/canvas.py:96-134`）。
2. `CanvasClient.dispatch` 生成 `command_id`（`api/canvas.py:49-50`），`POST astrophoto/v1/canvas/commands`，body `{session_id, command_id, payload}`。
3. **跨进程边界 1（Agent→宿主进程 MCP 监听器，127.0.0.1:8765）**；MCP 监听器再经 **跨进程边界 2（同进程，但走回环 HTTP 到实例前缀路由）** 进入 aiohttp。
4. 路由 `agent(action="command")`（`routes.py:175`）：校验 `X-AstroPhoto-Agent: 1`、无 Origin/Sec-Fetch-Site（`:203-210`）、实例头（`:180-182`）、`readexactly` 读体（`:202-208`）、`CanvasEnvelope` 校验（`:235`）、`validate_workflow_command`（`:242`；`workflow_list` 走 `flowcharts` 选项严格校验 + `folder` 路径校验，`workflows.py:16-25`；`workflow_get` 走 `workflow_path(path)`，`workflows.py:24-25`）。
5. `broker.dispatch`（`service.py:27`）：`command_id` 若已存在则要求 `session` 与 `payload` 完全一致，否则 `COMMAND_ID_CONFLICT 409`（`:31-35`）；页面必须在线（`:38-40`）；新建 `Ticket` 并登记（`:53-54`）；10s 后强制 unconfirmed（`:55-56`）；`send_json` 注入 `command_id` 与 `expires_at=now+5s`（`:57-62`）。
6. **跨进程边界 3（宿主→浏览器，WebSocket）**：`canvasBridge.ts:238-256` 校验 `expires_at`，非 mutation 直接 `handle`。
7. `handle` 命中 `workflow_` 前缀分支（`canvasBridge.ts:131-142`），先 `target.scope`/`ensureCurrent` 守卫，再 `workflowAction`（`workflowActions.ts:61-86`）：`workflow_list` 用 `host.api.listUserDataFullInfo('workflows')`（`:66`）在浏览器侧做过滤、排序、游标分页；`workflow_get` 用 `host.api.getUserData` 读原文并算 SHA-256（`:57-60,83-86`）。**文件读取发生在浏览器进程，经 ComfyUI 原生 userdata API，不经过扩展后端。**
8. 回复回 `socket` 的 `on_reply`（`routes.py:76-137`）：`CanvasReceipt` 校验、`ticket.session` 绑定、`workflow_list` 逐项复核（`routes.py:88-99` → `workflows.py:28-43`），`workflow_get` 放宽 4MB 上限（`routes.py:84-87`），`finish` 落票（`routes.py:135`）。
9. 回到 `broker.receipt`（`service.py:71-76`），HTTP 200 返回；`CanvasClient.validate_receipt` 复核 `command_id`/`session_id`/规范 UUID（`api/canvas.py:85-94`）。

### b) `workflow_new` / `workflow_open`（开标签/草稿）

1. `tools/workflow.py:28-30` / `:33-35`：`request_id` 必填，作为 MCP 侧重放键；实参为 `api.action("workflow_new"|"workflow_open", session_id, request_id, ...)`。
2. `api/workflow.py:63-68` → `canvas.dispatch(..., request_id)`，即 **`request_id` 直接充当 `command_id`**（`api/workflow.py:66-72`）。
3. 路由链同 (a)：`CanvasEnvelope` 校验 `action` 白名单（`schemas.py:23-30`），`validate_workflow_command` 对 `workflow_new` 直接返回（`workflows.py:11`），对 `workflow_open` 校验 `path`（`workflows.py:24`）。
4. `broker.dispatch` 建票、5s 上限、`expires_at` 同 (a)。
5. 浏览器 `handle`：`workflow_new` 先 `guard()` 再 `workflowAction`（`canvasBridge.ts:135-138`）。
   - `workflow_new`：`store.createNewTemporary` + `host.loadGraphData(graph)` 生成临时草稿标签，不落盘（`workflowActions.ts:75-82`）。
   - `workflow_open`：先在 `openWorkflows` 找 `isPersisted` 同路径标签，否则 `syncWorkflows()` 后取 `getWorkflowByPath`；已打开且非活动时用 `item.activeState` 或磁盘内容 `loadGraphData`（`workflowActions.ts:87-97`）。**复用已打开标签即"聚焦"，草稿不丢。**
6. 返回体合并 `target_id`/`revision`/`unsaved`（`canvasBridge.ts:139-142`）；服务器侧 `record` 仅对拒绝/未确认写诊断（`routes.py:112-135`）。
7. 副作用：标签数量、`activeWorkflow.instanceId` 变化 → `workflowCache.scan()` 增删 tab 并在 `revision++` 后推送 `cache_snapshot`（`workflowCache.ts:72-113,167-186`）→ 后端 `cache_sync.sync` 在 `asyncio.to_thread` 内对该 session 建立/回收 `tab-<id>/node-<n>` 目录（`routes.py:149-173`、`preview/cache_sync.py:18-23`、`storage/node_results.py:152`）。

### c) 修改一个节点参数（重点，`canvas_apply` + `set_parameters`）

| 步 | 位置 | 动作与边界 |
| --- | --- | --- |
| 1 | `tools/canvas.py:110-122` | 参数 `session_id,target_id,expected_revision,command_id,commands`；`commands` 最多 32 条（`canvas.py:113`）；`Update.values` 1–32 项标量（`canvas.py:45-48`）。`target_id`/`expected_revision` 以字符串下发（`:115-118`）。 |
| 2 | `api/canvas.py:47-54` | `POST canvas/commands`；回执校验 `session_id` 为规范 UUID（`api/canvas.py:85-94`）。 |
| 3 | 跨进程：Agent→MCP(8765)；MCP→宿主 aiohttp（回环 HTTP，实例前缀） | 非 GET 请求额外先发 `GET status` 探针 1s（`api/http.py:157-161`）。 |
| 4 | `routes.py:235-248` | `CanvasEnvelope` 严格校验；`len(raw) > 256KB` 且非 `workflow_import` → 413（`routes.py:237-240`）；`validate_workflow_command` 对 `apply` 直接返回（`workflows.py:11`）。 |
| 5 | `service.py:27-68` | 重放键比对、页面在线、`MAX_COMMANDS` 淘汰、`Ticket`、`expires_at`、5s `wait_for`、10s 兜底 unconfirmed。**锁点：broker 的 `command_id` 表是进程内字典，无锁；并发同 `command_id` 由 `_dispatch` 串行 await 保证。** |
| 6 | 跨进程：宿主→浏览器 WebSocket；`canvasBridge.ts:250-256` | `expires_at` 过期 → `CANVAS_COMMAND_EXPIRED`；`mutations` 集合内动作在 `writing` 期间 → `CANVAS_BUSY`（`:230-255`）。 |
| 7 | `canvasBridge.ts:175-202` | 顺序校验：`target.editable`（`CANVAS_READ_ONLY`）→ `target_id` 相等 → `revision(target) === expected_revision`，否则**不抛异常而返回 `state:'rejected', error:'GRAPH_CONFLICT'` 并附当前 revision**（`:176-178`）；`addedTypes` 为空故跳过节点能力探测；拖拽/输入框聚焦 → `CANVAS_EDIT_IN_PROGRESS`（`:199-202`）。 |
| 8 | `canvasActions.ts:126-189` | 全批预检：`parse` 逐条严格化（`:32-59`）；`set_parameters` 预检 `editableWidgets`（`:179-183`）：widget 必须存在、类型在 `number/slider/combo/toggle/string/text/customtext` 或 `source`、非 secret、未 disabled、`serialize !== false`、非已连接输入、combo 值必须在候选内、数值在 min/max、precision=0 时须整数（`:61-87`）。任一失败 → 整批不执行。 |
| 9 | `canvasActions.ts:207-221` | 实际写入：只对 `widget.value !== value` 的项执行；`history()` 包住 `beforeChange/emitBeforeChange` … `change/afterChange/emitAfterChange/setDirty`（`:109-123`）；逐项 `widget.value = value`、`widget.callback?.(...)`、`node.onWidgetChanged?.()`（`:213-217`）。**这是画布真源被修改的唯一时刻。** |
| 10 | `canvasBridge.ts:204-219` | 对每个被改参数的节点调用 `bundle.onNodeParametersApplied(node)`（预览重启），异常只 `console.error`。 |
| 11 | `canvasBridge.ts:220` / `:266-268` | 返回 `{state, results, target_id, revision}`；>240KB 时替换为 `CANVAS_RESULT_TOO_LARGE`。 |
| 12 | 跨进程回程：WS → `routes.py:76-137` | 回执绑定 `command_id`/`session`；`partial/rejected/unconfirmed` 统一落结构化诊断（`:117-134`）。 |
| 13 | `routes.py:248` → `api/canvas.py:85` | HTTP 200 回 Agent；`canvas_apply` 若 `revision != expected_revision` 则登记 `connections.record_canvas_change`（`tools/canvas.py:117-120`，实现 `mcp/runtime/connections.py:23-41`）。 |
| 14 | 异步旁路：`workflowCache.ts:200,167-186` → `routes.py:149-173` | 300ms 轮询比对 tab 节点集合；变化才推送 `cache_snapshot`；后端在 `to_thread` 内 `node_results.sync_page`（`preview/cache_sync.py:18-23`）并回 `cache_result`。 |

**关键事实：参数修改不写磁盘。** 该链路终点是浏览器内 litegraph 图 + 预览缓存目录；落盘必须另行 `workflow_save`（(e)）或 ComfyUI 自带保存（MCP 不暴露）。

### d) 添加节点并重连、删除节点

1. `canvas_apply` 同一入口（`tools/canvas.py:110`）；`Add`/`Connect`/`Remove` 模型在 `canvas.py:33-58`，`ref` 别名用于同批引用新节点（`canvas.py:24`）。
2. 路由同 (c) 步骤 3–5；差异：`add_node` 命中 `broker` 的 `scoped_node_pages` 检查，未以 `scoped_nodes=2` 连接的旧页面 → `CANVAS_REFRESH_REQUIRED 409`（`service.py:41-47`，`canvas_bridge.py:19`）。
3. 浏览器侧 `addedTypes` 非空（`canvasBridge.ts:181-198`）：校验连接仍是当前 socket 且 OPEN、`expires_at` 未过期、`ensureCurrent()`、`editable`；再 `getNodeDefs()` 并按 `python_module === 扩展源码名` 与 `checkNodeAvailability` 生成 `nodeAccess`——非本扩展节点 → `NODE_SOURCE_RESTRICTED`，软件未就绪 → `NODE_SOFTWARE_UNAVAILABLE`（`:183-198`）。
4. `applyEdits`：`add_node` 预检 `registered_node_types` + `nodeAccess`（`canvasActions.ts:157-165`），执行时 `createCanvasNode`，位置缺省取可视区域中心并逐节点 36px 偏移（`:197-206`）；`connect` 预检端口存在与类型兼容（`:166-178`），执行 `from.connect(slot,to,slot)`，已占用且 `replace=false` → `INPUT_OCCUPIED`（`:230-239`）；`remove_node` 预检已删除集合防重复，执行 `graph.remove(node)` 并要求 `node.graph !== graph` 否则 `NODE_REMOVE_FAILED`（`:222-229`）。
5. 部分失败语义：任一步抛错即返回 `state: results.length || 指纹变化 ? 'partial' : 'rejected'`，附 `results/failed_index/error`（`canvasActions.ts:251-252`）。**已执行步骤不回滚。**
6. 返回体附新 `revision`（`canvasBridge.ts:220`），Agent 需以下一次 `canvas_get` 或回执 revision 继续。
7. 删除节点的清理旁路：`workflowCache` 的 `node:removed` 监听（`workflowCache.ts:60-67`）触发 `changed()`→ 快照 → 后端回收该 tab 下该节点的结果目录（`storage/node_results.py:152-190`）。

### e) `workflow_save`（另存）与 `workflow_rename` / `workflow_delete`

1. `workflow_save`：`tools/workflow.py:38-42` 必填 `session_id,target_id,expected_revision,request_id,path`，`mode` 只接受 `save_as`。
2. `api/workflow.py:63-68` → `dispatch`，`request_id` 作为 `command_id`；路由 `validate_workflow_command` 校验目标路径（`workflows.py:24`）。
3. 浏览器：`workflow_save` 要求主图（`canvasBridge.ts:133`，否则 `ROOT_GRAPH_REQUIRED`）且 `ensureCurrent()` 校验图修订（`:135-138`）。
4. `workflowActions.ts:99-121`：`rootGraph.serialize()` → `JSON.stringify` → SHA-256 得 `file_revision`；`POST /astrophoto/v1/canvas/workflows`（带 `X-AstroPhoto-Local: 1`）。**这是唯一走扩展后端的工作流写路径。**
5. 该路由 `create_workflow`（`routes.py:44-70`）：`authorize_storage_operation`、≤4MB、`CreateWorkflow` 校验、`to_thread` 内 `create_workflow_file`（`routes.py:62`）→ 目标根校验 + 临时文件 `fsync` + `os.link` 原子且不覆盖（`workflow_files.py:30-51`）；已存在 → `WORKFLOW_EXISTS 409`。
6. 回程：`synchronize()` 调 `store.syncWorkflows()` 并确认列表已反映（`workflowActions.ts:36-47`）；失败降级 `partial + WORKFLOW_SYNC_FAILED`；连接中断或 ≥500 → `unconfirmed + intended_file_revision`（`:108-121`）。
7. `workflow_rename`：`tools/workflow.py:45-49`；`broker` 要求**恰好一个在线页面**（`service.py:36-37`），否则 `WORKFLOW_PAGE_AMBIGUOUS`；浏览器重新读文件算 SHA-256 与 `expected_file_revision` 比对，不符 → `FILE_CONFLICT`（`workflowActions.ts:124-125`）；若源或目标已在 `openWorkflows` 中 → `WORKFLOW_OPEN`（`:127-130`）；再调宿主 `moveUserData(overwrite:false)`（`:132-136`）。**此步不经扩展后端，直接打 ComfyUI userdata API。**
8. `workflow_delete`：同页限制与修订比对；若列表尚未含该文件先 `syncWorkflows()` 建立对照（`:138-139`），再 `deleteUserData`（`:140`）；回执 `sync_state` 判定（`:141-143`）。
9. 重名/重启幂等：`request_id` 复用同一票，重放返回原回执而非二次写（`service.py:31-35`；测试 `tests/mcp/domains/workflow/test_workflow_tools.py:88-115`）。

### f) `workflow_run` → `workflow_status` → `artifact_get`

1. `workflow_run`（`tools/workflow.py:65-67`）→ `api/workflow.py:70-74`：`action("workflow_run", request_id=...)`，`request_id` 同时是 `command_id`；`validate_run_receipt` 要求 `command_id==request_id`、`action=="workflow_run"`、`state ∈ {completed,rejected,unconfirmed}`、`completed` 时 `task_id==request_id`（`api/workflow.py:12-22`）。
2. 路由 → `broker.dispatch`（`service.py:27`）；`receipt()` 为该 action 附加 `action:"workflow_run"`（`service.py:73-75`），使 status 端能识别回执类型。
3. 浏览器 `runCanvas`（`canvasBridge.ts:129`，要求 `scope === 'root'`，`:127`）：
   - 先 `GET /jobs/{commandId}` 查重，命中即 `reused: true`（`canvasRun.ts:8-14`）；
   - `guard()` 校验修订；`processingQueue` 为真 → `CANVAS_BUSY`；缺 `queueItems/nextQueueRequestId` → `CANVAS_UNSUPPORTED`（`:15-22`）；
   - 劫持 `queueItems.pop`（取到本请求时再校验一次修订，冲突则把 `batchCount` 置 0 丢弃）、`graphToPrompt`（前后 serialize 比对防图变化）、`queuePrompt`（拦截 `fetchApi('/prompt')` 注入 `prompt_id=commandId`）（`:24-90`）；
   - 回执：`response.prompt_id === commandId → completed/task_id=commandId`；4xx → `rejected PROMPT_REJECTED`；已发送无回执 → `unconfirmed`（`:85-104`）。
4. **跨进程边界：宿主队列**。ComfyUI 以 `prompt_id=commandId` 入队 → `task_id` 与 `request_id` 恒等，这是后续 `workflow_status(request_id)` 能直接回查的前提。
5. `workflow_status`（`tools/workflow.py:70-72`）→ `GET astrophoto/v1/workflow/status?task_id|request_id`（`api/workflow.py:76-96`）→ `execution/routes.py:66-69` → `WorkflowExecution.status`（`service.py:53-74`）：先看 broker 是否仍持有该 `request_id` 的票（`service.py:56-62`，进程内内存，**重启即失**），再 `HostQueue.job()` 查宿主（`service.py:45-51`、`host/queue.py:22-24`）；无法确认时 `unknown`，已确认取消但宿主无历史时 `cancelled`（`service.py:52,90-95`）。
6. `artifact_get`（`tools/workflow.py:80-82`，`artifact_id` 形如 `uuid:序号`）→ `GET workflow/artifacts/{id}`（`api/workflow.py:108-116`）→ `_artifact_task` 解析（`service.py:26-32`）→ `task_artifacts` 从宿主 outputs 投影，AstroPhoto 输出要求 `output_id` 为规范 UUID，Siril 产物要求 `media_type` 字符串与布尔 `cleanup_pending`（`artifacts.py:28-50`）→ 正式 FITS 经 `registered_output` 取真实路径与大小（`artifacts.py:6-11`），宿主 View 产物用 `HEAD /view` 判可用性（`service.py:110-118`）。

## 3. 状态清单

| 状态 | 存在形式 | 存储位置 | 生命周期 | 谁校验 | 失败表现 |
| --- | --- | --- | --- | --- | --- |
| `session_id` | 规范 UUID 字符串 | 宿主内存 `CanvasBridge.pages`（`canvas_bridge.py:12`）；浏览器变量 `session`（`canvasBridge.ts:26`） | WS 连接建立→断开；重连换新值（`canvasBridge.ts:272-277`） | `CanvasEnvelope`（`schemas.py:45`）、`CanvasClient.validate_receipt`（`api/canvas.py:88-90`）、`broker` 票 session 比对（`service.py:32`） | `CANVAS_UNAVAILABLE 404`；页数>16 → `CANVAS_BUSY 503`（`routes.py:75`） |
| `target_id` | 每次 graph/workflow 对象变化时新生成的随机 UUID（`canvasBridge.ts:57`） | 仅浏览器内存 `previous.target` | 图对象或 activeWorkflow 更换即失效；不可持久化 | 每次命令与 `request.target_id` 比对（`canvasBridge.ts:89,107-112`）；路由层不校验 | `CANVAS_TARGET_CHANGED` |
| graph revision | 随机 UUID，由 `editFingerprint + groups + 子图递归` 的 JSON 字符串派生（`canvasBridge.ts:65-79`，指纹 `canvasActions.ts:102-107`） | 浏览器内存 `identity.revision` | 指纹变化才换值；进程内缓存避免重复序列化 | `apply` 显式比对（`canvasBridge.ts:176-178`）、`ensureCurrent`（`:107-113`）、运行前 `guard`（`canvasRun.ts:43,50,56,67`） | `GRAPH_CONFLICT`（apply 为 rejected 回执，run 为 rejected/unconfirmed） |
| file revision | `content` 的 SHA-256 十六进制（`workflowActions.ts:21-25`）；工具侧约束 `^[a-f0-9]{64}$`（`tools/workflow.py:12`） | 只在浏览器内存与回执中出现，不落库 | 每次 `workflow_get`/`rename`/`delete` 重新计算 | JS 比对（`workflowActions.ts:125`）；无后端校验（后端只写文件） | `FILE_CONFLICT` |
| `intended_file_revision` | 保存前对序列化内容算的 SHA-256 | 回执字段 | 单次回执 | 仅文档约定"不证明已写入"（`contracts.md`） | `unconfirmed` 后需回查 |
| `request_id` / `command_id` | 规范 UUID；两者在 workflow 工具中同值（`api/workflow.py:66-72`） | 宿主内存 `CanvasBroker.commands`（`service.py:21`），上限 256（`:48-52`）；外加 `ConnectionRegistry._recorded_commands`（`connections.py:23-41`） | 5s 等待 + 10s 兜底 unconfirmed（`service.py:8,55-56`）；256 条 LRU 淘汰 | `service.py:31-35`（payload 全等）、`api/canvas.py:85-94`、`api/workflow.py:12-22`、`api/workflow.py:79-90` | `COMMAND_ID_CONFLICT 409`；超时 `unconfirmed`；未知 id → `CANVAS_COMMAND_UNKNOWN 404`（`routes.py:188-191`） |
| tab cache（标签实例） | `Map<instanceId, {id, nodes, graphState}>`（`workflowCache.ts:23,96-99`）+ 服务端目录 `runtime/cache/tab-<id>/node-<n>/` | 前端内存 + 磁盘（`storage/node_results.py:28,50`） | 标签打开→关闭；WS 重连清空并重新发号（`workflowCache.ts:124-127`）；WS 断开由 `disconnected` 回收（`routes.py:139-147`） | `cache_sync.OpenTabs`（`preview/cache_sync.py:13-16`）；`revision` 单调比对（`workflowCache.ts:150-165`） | `STORAGE_NOT_OPEN`/`state_conflict` 回 `cache_result.error`（`routes.py:154-171`），前端 2.5s 重试（`workflowCache.ts:190-197`） |
| 节点结果作用域 | 字符串：`<workflowId>`、`tab-<id>`、`explicit/<token>`（`execution/inputs.py:119-131`） | 前端计算（`nodeResultScope`）→ 目录名 | 随执行/tab 生命周期；tab 关闭即撤销 | `result_scope`（`inputs.py:119-131`），非法 `INVALID_REQUEST` | `INVALID_REQUEST`，不落共享作用域 |
| WebSocket 连接 | `pages` + `scoped_node_pages`（`canvas_bridge.py:12-13`）；浏览器 `socket`/`reconnect` | 宿主内存 + 浏览器 | 心跳 15s（`canvas_bridge.py:15`）；断开 2s 重连（`canvasBridge.ts:272-277`）；`pagehide` 主动关（`:278-283`） | Origin/`direct_local_request`（`routes.py:73-75`）；页数上限 16 | 403；`CANVAS_UNAVAILABLE` |
| 超时与清理 | `WAIT_SECONDS=5`、`2*WAIT_SECONDS` 兜底、`expires_at=+5s`（`service.py:8,55-62`）；HTTP 10s（`mcp/config.py:7`）；`status` 探针 1s（`api/http.py:160`）；`HostQueue` 5s（`queue.py:15`）；preview 锁 30s | 进程内 | 单命令 | `call_later` 强制 unconfirmed | `unconfirmed`，命令不会重发（`service.py:31-35`；测试 `test_canvas_api.py:147-169`） |
| `cancelled_pending` | `OrderedDict[(instance_id, task_id)]` | `WorkflowExecution` 实例（`service.py:41`） | 最多 256 条，进程重启丢失 | 状态查询命中即 `cancelled`（`service.py:66,74`） | 重启后 `unknown` |
| `scoped_nodes` 能力标记 | WS query `?scoped_nodes=2` → `scoped_node_pages` 集合 | 宿主内存 | WS 生命周期 | `service.py:41-47` | 旧页面 `CANVAS_REFRESH_REQUIRED 409` |

## 4. 数据归属

| 介质 | 存什么 | 何时同步 | 真源 |
| --- | --- | --- | --- |
| 磁盘工作流库（`workflow_root = public_user_dir/workflows`，`extension.py:75-79`） | 原生 `.json` 工作流文件 | 仅 3 个写入点：扩展 `POST /canvas/workflows`（原子 `os.link`，`workflow_files.py:30-51`）、宿主 `moveUserData`、宿主 `deleteUserData`（`workflowActions.ts:132,140`）；ComfyUI 原生保存不经扩展 | **是文件层真源** |
| 浏览器画布（litegraph 图 + widget 值 + 撤销栈） | 当前编辑中的图，含未保存草稿 | 每条 `apply` 直接改内存并触发宿主历史边界（`canvasActions.ts:109-123`） | **是在线图唯一真源**；`workflow_get` 读到的磁盘内容可能落后 |
| 后端内存（`Runtime`、`CanvasBroker.commands`、`cancelled_pending`、`pages`、ConnectionRegistry） | 命令票、回执、取消标记、WS 会话 | 请求生命周期内 | 否，均为可丢状态（重启清空） |
| SQLite（`database/assets.db`） | 素材、设备、项目、校准；**不存工作流** | 与工作流编辑无交集 | 业务数据真源，但不覆盖工作流 |
| `runtime/cache/` | `tab-<id>/node-<n>/`、`<workflowId>/<nodeExec>/outputs/`、`previews/` | `cache_snapshot` 对账、节点执行发布 | 可重建缓存，非真源 |
| 前端内存（`workflowCache.tabs`、`previous`、`workflowStore`） | tab id、对象身份、指纹 | 300ms 轮询 + 图事件 | 否 |
| ComfyUI 队列/历史 | 已提交 prompt、`/api/jobs/{id}`、outputs | `workflow_run` 入队；`workflow_status` 每次现查（`host/queue.py:22-33`） | **是任务与产物的真源** |
| MCP 回执 | 一次工具结果 | 立即返回，不持久 | 否（`architecture.md`「状态与数据所有权」明确） |

## 5. 统计：一次简单节点参数修改

| 指标 | 数值 | 依据 |
| --- | --- | --- |
| 逻辑步骤 | 14（见 §2c 表） | 含异步缓存旁路 |
| 涉及源文件 | 12 | 工具层 1、客户端层 2、路由层 4、业务层 1、宿主 1、前端 3 |
| 涉及进程 | 3（Agent 进程、ComfyUI 宿主进程、浏览器渲染进程） | MCP 与扩展同宿主机进程（`docs/modules/mcp.md`「在宿主进程内启动」） |
| 跨进程往返 | ≥3：Agent→MCP 1 次；MCP→宿主 HTTP 1 次（同进程仍走回环）；宿主↔浏览器 WS 1 次；另加 1 次异步 `cache_snapshot` | `api/canvas.py:47`、`api/http.py:157-161`、`routes.py:57`、`workflowCache.ts:167-186` |
| 请求需携带标识/校验值 | 4 个业务标识（`session_id`/`target_id`/`expected_revision`/`command_id`）+ 2 个服务器注入（`expires_at`、新 `revision`）+ 3 个内部头（`X-AstroPhoto-Agent`、`X-AstroPhoto-Instance-ID`、`X-AstroPhoto-Runtime-ID`）= 9 | `tools/canvas.py:110-120`、`service.py:57-62`、`api/http.py:20-21,150-153` |
| Agent 前置工具调用 | 1（`canvas_get`，会话可唯一自动选择）或 2（`canvas_list_sessions` + `canvas_get`），调参可再加 1 次 `node_inspect` | `api/canvas.py:121-134`、`tools/canvas.py:76,110`、`tools/node_tuning.py:15` |

## 6. 判断

### 6.1 【已验证事实】有真实业务需求的复杂性

| 机制 | 触发场景 | 证据 |
| --- | --- | --- |
| `target_id` + graph revision 双守卫 | 用户在画布上同时拖动/改参数；Agent 写入基于旧快照 → 必须拒绝而非覆盖 | `canvasBridge.ts:65-79,107-113,176-178`；`test_canvas_api.py:107` 覆盖目标绑定 |
| `command_id` 幂等 + 回执保留 | HTTP 超时后 Agent 不重发命令、只回查；同 id 同 payload 返回原回执 | `service.py:31-35`、`test_canvas_api.py:147-169` |
| `partial` + `failed_index` | 一批 32 步在第 5 步失败，前 4 步已改画布，必须如实报告 | `canvasActions.ts:251-252` |
| `expires_at` | 命令在浏览器侧排队超过 5s 后执行会破坏"基于某快照编辑"的语义 | `service.py:60-61`、`canvasBridge.ts:194,250` |
| 单页面 + 文件修订限制 rename/delete | 文件被任一标签打开时改名/删除会让该标签指向不存在文件 | `service.py:36-37`、`workflowActions.ts:124-130` |
| 原子不覆盖发布 | 两个 Agent/用户在 200ms 内 `workflow_save` 同一路径，只能有一个成功 | `workflow_files.py:30-51`、`test_canvas_api.py:21-42` |
| 列表回执复核 | 浏览器返回 `../outside.json` 或满页游标不等于末项时必须拒绝整页 | `workflows.py:28-43`、`test_canvas_api.py:245-320` |
| `scoped_nodes=2` 能力门 | 扩展更新后旧页面没有新节点类型，`add_node` 会创建失败节点 → 先要求刷新 | `service.py:41-47`、`test_canvas_api.py:171-210` |
| 主机队列入队拦截 | 要把 `task_id` 与 `request_id` 绑定，除劫持原生 `queuePrompt` 无公开 API | `canvasRun.ts:7-113` |
| 产物白名单 | 宿主节点可返回任意 JSON，不安全引用不得当文件路径回传 | `artifacts.py:28-56` |

### 6.2 【分析推断】自造的架构复杂性

| 机制 | 为什么可去掉 | 删除后实际失去的能力 |
| --- | --- | --- |
| MCP→宿主走回环 HTTP（`api/http.py` + 实例前缀镜像 `api/routes.py:97`） | MCP 就在宿主进程内（`mcp_runtime.py`），`canvas_apply` 全链是纯 Python 调用；`equipment_get` 已有同实例直连先例 | 失去跨实例误连的额外保险与现有集成测试的 HTTP 缝；也失去"外部客户端可复用的同一契约"这一潜在价值 |
| 非 GET 前额外 `GET /astrophoto/v1/status` 1s 探针（`api/http.py:157-161`） | 真正写入请求本身已带实例头，回执也会校验 `Runtime` 头（`:120-125`） | 失去"写前确认实例未变"的一层时序保证；每个写命令多 1 次 HTTP 往返 |
| 回执校验三处重复（`api/workflow.py:12-22`、`execution/service.py:12-24`、`api/canvas.py:85-94`） | `_workflow_receipt` 与 `validate_run_receipt` 规则同构；同一份字段被两个语言层各校验一次 | 失去各层独立失败的定位粒度；不会降低正确性（内层已拒绝） |
| 两套 revision 语义（UUID 图修订 vs SHA-256 文件修订）同名出现在工具签名（`expected_revision: UUID` / `expected_file_revision: ^[a-f0-9]{64}$`） | 图修订的"值"不被任何人持久化，只做等值比较，可用单调计数替代 | 失去"内容级"冲突检测：计数相同而内容被外部改动时不会发现。当前 fingerprint 缓存（`canvasBridge.ts:71-76`）已避免每次全量序列化 |
| tab cache 三件套（前端 300ms 轮询 + 同 socket 的 `cache_snapshot` 子协议 + 后端 `to_thread` 落盘） | 用途仅是给未保存标签的预览找 `runtime/cache/tab-<id>/` 目录；节点结果目录在真正的执行路径上已由 `result_scope` 现算 | 失去"关闭标签时立即回收缓存目录"和"删除节点时回收其目录"。轮询本身可改为事件驱动 |
| `workflow_rename/delete` 绕过扩展后端直接打宿主 userdata API（`workflowActions.ts:132,140`） | 已有 `POST /canvas/workflows` 的后端写路径与 `workflow_path` 校验；同一类文件操作两条校验实现（JS `safePath` 多了保留名/尾随空格检查，`:6-11`；Python `workflow_path` 无） | 失去宿主原生 move/delete 的既有行为（如宿主侧列表缓存更新语义）；规则分歧本身是风险 |
| `workflow_list` 在浏览器侧过滤分页（`workflowActions.ts:61-73`） | 列表来自 `listUserDataFullInfo` 全量，再在浏览器过滤/排序/游标；后端只做复核 | 失去"库根不可读"时的后端早失败；整表传输成本随库增长线性上升 |
| `canvas_command_status` 独立工具 + `ConnectionRegistry.record_canvas_change` | 前者与 `workflow_status`/回执重放重叠；后者只写侧栏不展示的归属记录（`mcp_runtime.py:198`、`docs/modules/mcp.md`「侧栏不展示画布变更归属」） | 失去按 command 单独回查的心智入口；归属记录目前无消费方 |

### 6.3 【建议】削減优先级（按收益/风险比）

1. **去掉同进程回环 HTTP 与写前探针**：`canvas_apply`、`workflow_run` 全链少 2 次本地往返与 1 次 1s 探针；`equipment_get` 已有直连先例，风险集中在实例绑定语义，需要保留 `instance_id` 显式参数。
2. **合并回执校验为一份**：删除 `execution/service.py:_workflow_receipt` 中的重复规则，仅保留 MCP 侧对外契约校验；服务端只做"shape 是否可解析"。
3. **把 tab cache 从轮询改为事件驱动，或直接按需计算目录**：省掉 300ms 轮询与 `cache_snapshot` 子协议；当前快照协议只服务预览缓存回收。

### 6.4 逐层删除后失去的能力（快速对照）

| 删除对象 | 立即失去 |
| --- | --- |
| `workflow/canvas/service.py`（broker） | 命令幂等、`expires_at`、回执保留、单页面限制、`scoped_nodes` 门 |
| `workflow/execution/*` | `workflow_status`/`cancel`/`artifact_get` 全失；产物白名单消失 |
| `host/canvas_bridge.py` | 无 WS 会话；在线画布全部能力不可用（无法替代） |
| `frontend/src/host/canvasActions.ts` | 无 widget 级校验与撤销边界；可写性/范围校验全部消失 |
| `frontend/src/host/canvasRun.ts` | `workflow_run` 不可用（无 `task_id==request_id` 绑定） |
| `frontend/src/host/workflowCache.ts` | 预览缓存目录无人对账；未保存标签预览可能落在过期目录 |
| `workflow/execution/inputs.py` | 科学节点的路径解析与汇集/提取发布失效（与工作流编辑链解耦，可独立评估） |

## 7. 审计边界与未复核项

- 未运行任何测试或真实宿主；全部结论来自源码与既有测试文件的静态阅读。
- `src/astrophoto/host/canvas_run.py` 在任务清单中被列出，但仓库中不存在该文件（`src/astrophoto/host/` 实测仅 14 个 `.py`）；提交逻辑实际位于 `src/frontend/src/host/canvasRun.ts`，本报告按后者取证。
- 未核查 ComfyUI 侧 `/api/jobs/{id}` 与 `/api/prompt` 的字段契约，只按扩展侧的 `NativeJob`（`execution/schemas.py:18-27`）与 `HostQueue`（`host/queue.py:20-33`）投影作判断。
- `NodeTuning`（`workflow/preview/inspection.py:30-130`）、`workflow/preview/routes.py` 属调参预览链，本报告只在 (c) 步骤 10 与 `node_inspect` 交叉点引用，未展开。
- 【推断】报告 §6.2 的可削減判断基于代码结构，未做等价性重构验证；如要落地，需先在隔离数据根上跑 `tests/integration/test_canvas_api.py` 与 `tests/mcp/domains/workflow/`。

