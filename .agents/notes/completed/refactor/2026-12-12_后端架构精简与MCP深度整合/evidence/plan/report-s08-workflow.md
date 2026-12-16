# report-s08：Step 08（12 个工作流工具的迁移切分）现状与直连可行性

只读探查，基线 `main @ ff95a297`，未修改 `src/`、`tests/`、`docs/`、`scripts/`，未运行 pytest / uv / pnpm / node / 浏览器 / 宿主。
标注约定：【事实】源码或文档直接可见；【推断】由多处以证据推出的结论；【建议】给 Step 08 的可执行切分。

工具集口径以 `src/astrophoto/mcp/tools/workflow.py:16-82` 为准，共 12 个：`workflow_list`、`workflow_get`、`workflow_new`、`workflow_open`、`workflow_save`、`workflow_rename`、`workflow_delete`、`workflow_import`、`workflow_run`、`workflow_status`、`workflow_cancel`、`artifact_get`。与 `plan-01-delivery-steps.md` Step 08「12 个工具」一致。【事实】

---

## 1 覆盖清单

| 项 | 证据 path:line | 事实/推断 |
| --- | --- | --- |
| MCP 工具定义（12 个） | `src/astrophoto/mcp/tools/workflow.py:16-82` | 事实 |
| MCP 工具全部 `api.action(...)` / `api.run/status/cancel/artifact(...)` 转发 | `src/astrophoto/mcp/tools/workflow.py:19,24,29,34,39-41,46-48,53-55,60-61,66,71,76,81` | 事实 |
| `WorkflowClient` 无任何 `expected_instance`，构造时只拿 canvas | `src/astrophoto/mcp/api/workflow.py:58-68` | 事实 |
| 9 个画布类工具的实际出站是 `POST {PREFIX}canvas/commands` | `src/astrophoto/mcp/api/canvas.py:47-54`、`src/astrophoto/mcp/api/workflow.py:63-68` | 事实 |
| `session_id` 省略时的目标发现（GET canvas/sessions + 每会话 inspect） | `src/astrophoto/mcp/api/canvas.py:96-134` | 事实 |
| 出站带 `X-AstroPhoto-Runtime-ID` 与 `X-AstroPhoto-Agent`；GET 前有身份探测 | `src/astrophoto/mcp/api/http.py:19-21,121-151` | 事实 |
| 私有路由前缀 `mcp_route_prefix`（`/astrophoto-instance/<uuid>`） | `src/astrophoto/host/bootstrap.py:33`、`src/astrophoto/api/routes.py:92-110`、`src/astrophoto/host/extension.py:92` | 事实 |
| 私有路由准入：Agent 头 + Runtime-ID + 无 Origin/Sec-Fetch-Site | `src/astrophoto/api/routes.py:124-129` | 事实 |
| canvas 路由表（含 `workflow_routes` 挂载） | `src/astrophoto/workflow/canvas/routes.py:253-268` | 事实 |
| `CanvasBroker`/`NodeTuning`/`WorkflowExecution` 在路由工厂内构造，未挂到 runtime | `src/astrophoto/workflow/canvas/routes.py:254-257`、`src/astrophoto/workflow/execution/routes.py:88-89` | 事实 |
| 浏览器端执行 workflow 文件与运行命令 | `src/frontend/src/host/workflowActions.ts:39-146`、`src/frontend/src/host/canvasRun.ts:7-113` | 事实 |
| 状态/取消/产物三条路由不经浏览器，直连宿主队列 | `src/astrophoto/workflow/execution/routes.py:38-94`、`src/astrophoto/host/queue.py:18-52` | 事实 |
| 宿主队列接口是 ComfyUI 公开 REST `/api/jobs/{id}`、`/api/jobs/{id}/cancel`、`HEAD /view` | `src/astrophoto/host/queue.py:26-34`、`ComfyUI-0.46.0/server.py:1011,1063` | 事实 |
| `AstroPhotoRuntime` 已装配的业务服务（assets/library/equipment/optical_trains/imports/direct_imports） | `src/astrophoto/app.py:34-40` | 事实 |
| 进程内直连样板：工作线程 + `storage_request()` + 实例校验 + 参数校验 + 服务调用 | `src/astrophoto/host/mcp_runtime.py:92-109` | 事实 |
| 直连样板的注入路径（runtime → McpRuntime → create_http_app → create_server → 工具） | `src/astrophoto/host/extension.py:87-90`、`src/astrophoto/host/mcp_runtime.py:113-120,178-181`、`src/astrophoto/mcp/server.py:48-79`、`src/astrophoto/mcp/tools/equipment.py:13,25` | 事实 |
| `storage` 快照 vs 租约的语义差别 | `src/astrophoto/storage/lifecycle.py:171-174,320-334`、`src/astrophoto/host/bootstrap.py:44-46` | 事实 |
| 文档与源码不一致：`docs` 列出 `host/canvas_run.py` | `docs/modules/workflow.md:78`；`src/astrophoto/host/` 无该文件（`ls` 实测） | 事实（差异，见 §6 R8） |
| `preview/*` 不在这 12 条链上（预览字节流属 Step 07） | `src/astrophoto/workflow/preview/routes.py:153-170` | 事实 |
| `storage/{node_results,cache}.py` 不在这 12 条链上（只服务节点结果/缓存与 Extract 节点） | `src/astrophoto/storage/node_results.py:38-58,120,328`、`src/astrophoto/storage/cache.py:30`、`src/astrophoto/workflow/execution/inputs.py:9-11` | 事实 |

---

## 2 业务链对照

通用结论先说：【事实】12 个工具没有一条落在 `api/dispatch.py` 的 typed handler 上——canvas 与 workflow 两组 `RouteSpec` 都是 `native=True`（`workflow/canvas/routes.py:258`、`workflow/execution/routes.py:90`），所以「dispatch 处理」列统一是 `native_handler`（`src/astrophoto/api/dispatch.py:220`）+ `observe`（同文件 `127`），负责 Runtime-ID 校验、错误头、日志与 `X-Request-ID`。

| 工具或入口 | MCP 当前出站（MCP 模块:行 → HTTP 方法 路径） | 后端路由（router 文件:行） | dispatch 处理（dispatch.py:行） | 目标服务方法与签名（文件:行） | 请求/响应模型（文件:行） | 事务/租约/线程 | 备注 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `workflow_list` | `mcp/api/workflow.py:63-68` → `POST astrophoto/v1/canvas/commands`（`mcp/api/canvas.py:47-54`；`session_id` 省略时先 `GET canvas/sessions` + 每会话 `POST canvas/commands{inspect}`，`mcp/api/canvas.py:96-134`） | `POST /canvas/commands`（`workflow/canvas/routes.py:264` → `agent` `175`，dispatch `248`） | `native_handler`（`api/dispatch.py:220`） | 无业务服务。宿主侧仅 `validate_workflow_command`（`workflow/canvas/workflows.py:10-25`，只校验 `folder`）+ 回执 `validate_workflow_listing`（`workflows.py:27-43`）；实际列目录在浏览器 `src/frontend/src/host/workflowActions.ts:61-73`（`host.api.listUserDataFullInfo('workflows')`） | 请求 `CanvasEnvelope`+`CanvasCommand`（`workflow/canvas/schemas.py:29-44`）；响应无模型（原生 dict） | 无租约、无 DB 事务；事件循环内等待浏览器，`WAIT_SECONDS=5`（`workflow/canvas/service.py:8,66`） | **依赖浏览器回包**；`limit` 默认 50、`cursor` 为路径字典序（`mcp/tools/workflow.py:16-18`、`workflowActions.ts:66-70`） |
| `workflow_get` | 同上 `POST canvas/commands`（`mcp/api/workflow.py:63-68`） | `POST /canvas/commands`（`canvas/routes.py:264`） | `native_handler` | 宿主侧校验 `path`（`workflows.py:24`）；读文件 + SHA-256 在浏览器 `workflowActions.ts:83-87,22-25,55-58`（`host.api.getUserData('workflows/'+path)`） | 同左；回执 `{path, workflow, file_revision}` | 事件循环；`on_reply` 对 `workflow_get` 豁免 240KB 上限（`canvas/routes.py:119-121`），浏览器一侧上限 4MiB-1（`src/frontend/src/host/canvasBridge.ts:266`），WS 上限 4MiB（`canvas/routes.py:30`、`host/canvas_bridge.py:15`） | **依赖浏览器回包** |
| `workflow_new` | `POST canvas/commands`（`mcp/api/workflow.py:63-68`，`session_id` 必填 `mcp/tools/workflow.py:28`） | `POST /canvas/commands`（`canvas/routes.py:264`） | `native_handler` | 无宿主侧动作（`workflows.py:12-13` 早退，跳过路径校验）；浏览器 `workflowActions.ts:74-81`（`store.createNewTemporary` + `loadGraphData`） | 同左 | 事件循环 | **纯浏览器状态**，无文件 |
| `workflow_open` | 同上 | `POST /canvas/commands` | `native_handler` | 宿主侧校验 `path`（`workflows.py:24`）；浏览器 `workflowActions.ts:88-97`（复用已打开 tab 或读文件后 `loadGraphData`） | 同左；回执 `{path}` | 事件循环 | **依赖浏览器回包** |
| `workflow_save` | `POST canvas/commands`（`mcp/tools/workflow.py:38-42` 带 `target_id`/`expected_revision`/`mode`） | ①`POST /canvas/commands`（`canvas/routes.py:264`）②浏览器回调 `POST /canvas/workflows`（`workflowActions.ts:106-112`） | `native_handler`（两条都是） | ②落到 `create_workflow`（`canvas/routes.py:44-69`）→ `create_workflow_file`（`host/workflow_files.py:30-47`，`os.link` 原子不覆盖）；序列化主图与修订守卫在浏览器 `canvasBridge.ts:133-136` + `workflowActions.ts:99-121` | 请求 `CreateWorkflow{path,content}`（`workflow/canvas/schemas.py:53-60`）；响应 `{created:true}` / 409 | ②`asyncio.to_thread(create_workflow_file, ...)`（`canvas/routes.py:60`）；无租约、无 DB | **需浏览器提供主图**；`mode` 只允许 `save_as`（`mcp/tools/workflow.py:39`、`workflowActions.ts:100`） |
| `workflow_rename` | `POST canvas/commands`（`mcp/api/workflow.py:63-68`） | `POST /canvas/commands`（`canvas/routes.py:264`） | `native_handler` | 宿主侧校验 `path` 与 `new_path`（`workflows.py:24-26`）；移动在浏览器 `workflowActions.ts:123-141`（`host.api.moveUserData(overwrite:false)`），修订比较 `flowActions:124-125` | 同左；回执 `{path, file_revision, sync_state}` 或 `partial`/`unconfirmed` | 事件循环；broker 强制「只有 1 个在线页面」（`workflow/canvas/service.py:36-37`，`WORKFLOW_PAGE_AMBIGUOUS`） | **依赖浏览器**（open-tab 判定 + 文件操作） |
| `workflow_delete` | 同上 | `POST /canvas/commands` | `native_handler` | 宿主侧校验 `path`（`workflows.py:24`）；删除在浏览器 `workflowActions.ts:137-144`（`host.api.deleteUserData`） | 同左 | 同 rename | **依赖浏览器** |
| `workflow_import` | 同上，body 含完整 `workflow` 图（`mcp/tools/workflow.py:59-61`） | ①`POST /canvas/commands` ②`POST /canvas/workflows`（`workflowActions.ts:106-112`） | `native_handler` | ①浏览器 `document()` 结构校验（`workflowActions.ts:14-20`）②同 `create_workflow`/`create_workflow_file` | `CreateWorkflow`（`schemas.py:53-60`） | ②`to_thread` 写文件 | **payload 已由 Agent 提供**，宿主侧具备完全替代条件（见 §3） |
| `workflow_run` | `POST canvas/commands`（`mcp/api/workflow.py:70-74` → `action('workflow_run')`） | `POST /canvas/commands`（`canvas/routes.py:264`） | `native_handler` | 浏览器 `canvasBridge.ts:126-131` → `canvasRun.ts:7-113`：拦截 `/prompt` 注入 `prompt_id = command_id`（`canvasRun.ts:73`），宿主队列作为执行所有权方 | 回执 `{state, task_id, submitted_revision, action:"workflow_run"}`（`workflow/canvas/service.py:71-77`）；MCP 侧 `validate_run_receipt`（`mcp/api/workflow.py:12-21`） | 事件循环；`expires_at = now+5s`（`canvas/service.py:60-62`）；提交后 300s 由 `finish` 兜底为 `unconfirmed`（`canvas/service.py:55-57`） | **强依赖浏览器**（图在浏览器）；request_id == command_id == prompt_id == task_id |
| `workflow_status` | `GET astrophoto/v1/workflow/status?task_id\|request_id`（`mcp/api/workflow.py:76-96`） | `GET /workflow/status`（`workflow/execution/routes.py:92`） | `native_handler`（`execution/routes.py` 的 spec `native=True`, 行 `90`） | `WorkflowExecution.status(host, query, instance_id)`（`workflow/execution/service.py:55-77`）→ `HostQueue.job`（`host/queue.py:26-27`，`GET /api/jobs/{id}`）；`request_id` 先查 broker 票据（`service.py:59-64`）；`task_artifacts`（`execution/artifacts.py:16-56`） | 请求 `StatusQuery`（`execution/schemas.py:9-19`，严格 XOR + 重复 query 拒绝 `routes.py:50-56`）；宿主响应 `NativeJob`（`schemas.py:22-33`）；MCP 校验模型 `JobStatus`/`Artifact`（`mcp/api/workflow.py:28-44`） | 无租约、无 DB；`HostQueue` 每请求新建并 `close()`（`execution/routes.py:57-63`），`ClientTimeout(total=5)`（`host/queue.py:20-21`） | **不经浏览器**；但仍出站到 ComfyUI 自身 REST |
| `workflow_cancel` | `POST astrophoto/v1/workflow/jobs/{task_id}/cancel`（`mcp/api/workflow.py:98-106`） | `POST /workflow/jobs/{id}/cancel`（`execution/routes.py:93`） | `native_handler` | `WorkflowExecution.cancel(host, task_id, instance_id)`（`service.py:79-96`）→ `HostQueue.cancel`（`host/queue.py:29-30`，`POST /api/jobs/{id}/cancel`） | 请求：路径参数 + `valid_id` 校验（`execution/routes.py:56`）；响应 `NativeCancellation.cancelled`（`schemas.py:36-37`）；MCP `Cancellation`（`mcp/api/workflow.py:46-50`） | 无租约；进程内状态 `cancelled_pending`（`service.py:40,88-94`，上限 256） | **不经浏览器**；取消「已排队但被移除且无 history」靠该进程内表补偿 |
| `artifact_get` | `GET astrophoto/v1/workflow/artifacts/{artifact_id}`（`mcp/api/workflow.py:108-116`） | `GET /workflow/artifacts/{id}`（`execution/routes.py:94`） | `native_handler` | `WorkflowExecution.artifact(host, artifact_id, storage)`（`service.py:98-118`）；`_artifact_task`（`service.py:29-34`）→ `host.job` → `task_artifacts` → `registered_output(library, output_id)`（`execution/artifacts.py:7-16`）或 `host.artifact_available`（`HEAD /view`，`queue.py:32-34`） | 响应无后端模型（dict）；MCP `ArtifactStatus`（`mcp/api/workflow.py:52-56`） | `asyncio.to_thread(registered_output, ...)`（`service.py:109`），但 `storage` 是 `runtime.storage` **快照**（`execution/routes.py:41`），**未持租约** | **不经浏览器**；`content_ref` 只返回 `view?...` 相对引用，不含字节流 |

### 2.1 执行所有权、并发保护、请求关联、产物路径校验的落点

| 关注点 | 实现位置 | 事实/推断 |
| --- | --- | --- |
| 执行所有权（谁真正跑图） | 浏览器 `canvasRun.ts:7-113` 调宿主 `queuePrompt`；`prompt_id = command_id`（`canvasRun.ts:73`）；Rest 队列由 ComfyUI 拥有（`server.py:1011-1080`） | 事实 |
| 执行所有权（谁读状态） | `HostQueue` 只读宿主 `/api/jobs/{id}`（`host/queue.py:26-27`），不缓存 job | 事实 |
| 并发保护（命令级） | `CanvasBroker.dispatch`：同 `command_id` 且同 session/payload 复用票据，否则 `COMMAND_ID_CONFLICT`（`workflow/canvas/service.py:30-34`）；容量 256 且仅淘汰已完成票据，否则 `CANVAS_BUSY`（`service.py:48-52`） | 事实 |
| 并发保护（浏览器级） | 前端 `writing` 互斥，重入返回 `CANVAS_BUSY`（`src/frontend/src/host/canvasBridge.ts:245-251`）；命令过期 `expires_at`（`canvasBridge.ts:246`、`service.py:60-62`） | 事实 |
| 并发保护（文件级） | `os.link` 原子发布，已存在即 409（`host/workflow_files.py:40-43`）；`moveUserData(overwrite:false)`（`workflowActions.ts:127`） | 事实 |
| 乐观并发（图修订） | 浏览器 `revision()`（`canvasBridge.ts:63-74`）+ `ensureCurrent`（`canvasBridge.ts:104-110`）；`GRAPH_CONFLICT`（`canvasBridge.ts:184-185`） | 事实 |
| 乐观并发（文件修订） | SHA-256 于浏览器（`workflowActions.ts:22-25,55-58`），比较在 `workflowActions.ts:124-125`，`FILE_CONFLICT` | 事实 |
| 请求关联 | `request_id` → `command_id`（`mcp/tools/workflow.py:28` 起各工具）→ `prompt_id`（`canvasRun.ts:73`）→ `task_id`；一致性由 `validate_run_receipt`（`mcp/api/workflow.py:12-21`）与 `_workflow_receipt`（`execution/service.py:15-26`）双向校验 | 事实 |
| 请求关联（HITL 重放） | `service.status` 用 `request_id` 反查 `canvas.commands`（`service.py:59-64`），票据被淘汰后退化为只查宿主 job | 事实 |
| 产物路径校验（宿主 job 输出） | `task_artifacts` 白名单文件名/子目录/`type∈{output,temp}`（`execution/artifacts.py:44-53`），非法条目直接跳过而非报错 | 事实 |
| 产物路径校验（AstroPhoto 输出 id） | `valid_id` + `library.resolve_output`（`assets/library/service.py:186-194`，`safe_join_workspace` + `source_stat`） | 事实 |
| 产物路径校验（工作流文件） | `workflow_path`（`host/workflow_files.py:9-27`：`.json` 后缀、无 `%:\`、无点开头段、`checked_path` + `is_relative_to(root)`） | 事实 |
| 实例绑定（业务级） | `_handle` 比对 `X-AstroPhoto-Instance-ID` 与 `storage.workspaces.instance_id`（`execution/routes.py:41-48`）；canvas `agent` 同样比对（`canvas/routes.py:180-182`） | 事实 |
| 实例绑定（实际生效的那一层） | MCP 从不发 `X-AstroPhoto-Instance-ID`（`mcp/api/workflow.py` 无 `expected_instance`），真正生效的是 `X-AstroPhoto-Runtime-ID`（`api/http.py:121-151` + `api/routes.py:124-129` + `api/dispatch.py:221-227`） | 事实；【推断】业务级 409 分支对 MCP 不可达 |
| 租约 | 12 个工具全部未持有 `storage_request()`；只有 `canvas` 的其他分支（`registered_output`）用 `runtime.storage` 快照 | 事实（与直连样板 `host/mcp_runtime.py:97` 的差别） |

### 2.2 失败与超时语义

| 场景 | 现状语义 | 证据 |
| --- | --- | --- |
| 浏览器 5s 未回包 | broker 返回 `{"state":"unconfirmed"}`；MCP 原样返回，写类工具提示回查原宿主 | `workflow/canvas/service.py:55-57,66-74`、`docs/modules/workflow.md:59` |
| 文件写成但列表同步失败 | `state=partial` + `error=WORKFLOW_SYNC_FAILED` | `workflowActions.ts:45-51` |
| 发送后断联/5xx | `state=unconfirmed` + `WORKFLOW_RESULT_UNCONFIRMED`，带 `intended_file_revision` | `workflowActions.ts:113-118,131-140` |
| 文件冲突 | 409 → `WORKFLOW_EXISTS`；修订不符 → `FILE_CONFLICT` | `canvas/routes.py:62-63`、`workflowActions.ts:124-125` |
| 目标或修订变化 | 回执 `rejected: CANVAS_TARGET_CHANGED` / `GRAPH_CONFLICT` / `ROOT_GRAPH_REQUIRED` | `canvasBridge.ts:100-110,133` |
| 宿主队列不可达 | `HOST_JOB_UNAVAILABLE`(503)；取消失效 `JOB_CANCEL_UNAVAILABLE`(503) | `execution/routes.py:19-29,80-86`、`host/queue.py:44-51` |
| 宿主 job 结构非法 | `INVALID_RESPONSE`(502) | `execution/service.py:43-54`、`execution/routes.py:26` |
| 产物不在历史内 | `ARTIFACT_NOT_FOUND`(404) | `execution/service.py:104-106` |
| 产物登记存在但文件缺失 | `availability:"missing"`（`OUTPUT_NOT_FOUND`/`SOURCE_NOT_FOUND`/`OUTPUT_UNAVAILABLE` 降级为缺失） | `execution/service.py:107-113` |
| MCP 侧出站超时/网络错误 | `TIMEOUT` / `NETWORK_ERROR`（httpx 层） | `mcp/api/http.py:147-151` |
| MCP 侧回执不符合契约 | `INVALID_RESPONSE: ...` | `mcp/api/workflow.py:12-21,85-95,100-106,111-116` |

---

## 3 目标直连入口

设计沿用唯一既有样板 `equipment_lookup`（`host/mcp_runtime.py:92-109`）：宿主构造一个窄能力对象，经 `McpRuntime` → `create_http_app` → `create_server` → 工具函数注入，MCP 侧保留 Agent 语义与错误码。**这不改变 9 个画布类工具仍需浏览器往返的事实**，只消除 MCP → AstroPhoto 的那一跳 HTTP。

### 3.0 前置结构改动（无此改动直连不可能）

| 现状 | 需要 | 证据 |
| --- | --- | --- |
| `CanvasBroker(CanvasBridge())` 在 `canvas_routes` 内新建 | 提升为 runtime 持有（`bootstrap.Runtime.canvas`），`canvas_routes` 复用同一实例 | `workflow/canvas/routes.py:254-257`、`api/routes.py:74`、`host/bootstrap.py:28-50` |
| `WorkflowExecution(canvas)` 在 `workflow_routes` 内新建，`cancelled_pending` 随之被闭包私有化 | 提升为 runtime 持有（`bootstrap.Runtime.workflow_execution`） | `workflow/execution/routes.py:88-89`、`workflow/execution/service.py:37-41` |
| `native_origin(request)` 从 accept socket 推宿主地址，无 request 不可用 | runtime 持有 `host_origin`（沿用 `host/extension.py:82-85` 已算出的 `host_url`） | `host/queue.py:10-15` |
| `route_specs(runtime)` 在 `register_routes` 时读取 runtime | `runtime.canvas` / `runtime.workflow_execution` 必须在 `register_routes` 前赋值（`host/extension.py:95` 之前） | `api/routes.py:36-75,83-118` |

【推断】若只提升其中一部分（例如 broker 提升而 execution 不提升），`workflow_status` 的 request_id 回查与 `workflow_cancel` 的取消暂存会分裂成两份状态，出现「HTTP 看到 pending、直连看到 cancelled」的错乱。二者必须同时提升。

### 3.1 拟新增的宿主能力方法

新增 `src/astrophoto/host/workflow_capability.py`，`workflow_capability(runtime)` 返回一个对象，注入方式与 `equipment_lookup` 完全一致。

| 拟新增的宿主能力方法 | 参数校验 | 实例校验 | 异常映射 | 线程与租约 |
| --- | --- | --- | --- | --- |
| `list_workflows(instance_id, session_id, query, folder, limit, cursor)` | 复用 `WORKFLOW_LIST_OPTIONS`（`workflow/canvas/schemas.py:62-64`）+ 对 `folder` 调 `workflow_path(..., folder=True)`（`host/workflow_files.py:9-27`） | `storage.workspaces.instance_id` 必须等于 `instance_id`，否则返回 `None`（与 `mcp_runtime.py:98` 同构） | `StorageError` → `ToolError("<CODE>: <message>")`；`CanvasError(code,status)` → `ToolError(code)` | `storage_request()` 取 `workflow_root` 归属的 runtime；直接 `await runtime.canvas.dispatch(...)`（事件循环内，无 to_thread） |
| `get_workflow(instance_id, session_id, path)` | `workflow_path`（`workflow_files.py:9-27`） | 同上 | 同上 | 同上 |
| `new_workflow(instance_id, session_id, request_id)` | `valid_id(request_id/session_id)` | 同上 | 同上 | 同上 |
| `open_workflow(instance_id, session_id, path, request_id)` | `workflow_path` | 同上 | 同上 | 同上 |
| `save_workflow(instance_id, session_id, request_id, target_id, expected_revision, path, mode)` | `workflow_path`；`mode == "save_as"` | 同上 | 同上 | 同上 |
| `rename_workflow(instance_id, session_id, request_id, path, new_path, expected_file_revision)` | `workflow_path` ×2；`^[a-f0-9]{64}$` | 同上 | 同上 | 同上 |
| `delete_workflow(instance_id, session_id, request_id, path, expected_file_revision)` | `workflow_path`；revision 格式 | 同上 | 同上 | 同上 |
| `import_workflow(instance_id, session_id, request_id, path, workflow)` | `workflow_path` + 图结构校验（照搬 `workflowActions.ts:14-20` 的判据到宿主侧） | 同上 | 同上 | 同上 |
| `run_workflow(instance_id, session_id, target_id, expected_revision, request_id)` | 四个 UUID 规范校验 | 同上 | 同上 | 同上 |
| `workflow_status(instance_id, task_id, request_id)` | `StatusQuery`（`workflow/execution/schemas.py:9-19`） | 同上 | `StorageError` → `ToolError`；保留 `INVALID_RESPONSE` 502 语义 | `HostQueue(runtime.host_origin)`；`await`，无租约（不触 DB） |
| `cancel_workflow(instance_id, task_id)` | `valid_id` | 同上 | 同上 | `HostQueue(runtime.host_origin)`；无租约 |
| `workflow_artifact(instance_id, artifact_id)` | `_artifact_task` 的 id 解析（`execution/service.py:29-34`） | 同上 | 同上 | **必须**：`asyncio.to_thread(work)`，`work` 内 `with runtime.lifecycle.storage_request() as storage`，再调 `registered_output(storage.library, ...)`；这是对现状 `execution/routes.py:41 + service.py:109` 缺租约的修正 |

补充约束：

- 【事实】直连对象只能触达 `app.py:34-40` 已装配的服务与同域公开函数。这 12 个工具的目标服务是 `WorkflowExecution`（`workflow/execution/service.py:37`）、`CanvasBroker`（`workflow/canvas/service.py:25`）、`workflow_path`/`create_workflow_file`（`host/workflow_files.py`）；其中只有 `registered_output → library.resolve_output` 触及业务服务（`assets/library/service.py:186`），其余全部是宿主层。
- 【推断】因此本步不存在「必须调用尚未装配的业务服务」的阻塞项；阻塞项是宿主对象的**所有权**（§3.0），不是业务服务缺失。
- 【建议】`host/workflow_capability.py` 只做「参数校验 + 实例校验 + 租约 + 委派 + 错误映射」，不复制浏览器侧的图修订、文件修订、open-tab 判定；这些仍由 `CanvasBroker`/浏览器持有，避免出现两套并发判定。

### 3.2 进程内直连后仍需保留的检查

| 检查 | 位置 | 为什么直连后不能省 |
| --- | --- | --- |
| 实例校验 | `mcp_runtime.py:98` 同构 | MCP 目前靠 `X-AstroPhoto-Runtime-ID` 携带身份（`api/http.py:139-142`、`api/routes.py:124-129`）；直连没有 header，必须显式比对 `storage.workspaces.instance_id`，否则丢失去到「另一个实例」的拒绝能力 |
| 存储租约 | `lifecycle.py:320-334` | 重置流程会关闭 runtime（`lifecycle.py` `_finish_reset` 分支）；无租约的 `library.resolve_output` 可能读到已关闭连接 |
| 路径归属 | `host/workflow_files.py:9-27` | 直连绕过 `agent()` 的 `validate_workflow_command`（`canvas/routes.py:242`），路径白名单必须在能力方法内重做 |
| 宿主地址的可信性 | `host/queue.py:10-15` | 直连不能信任任何 Agent 传入的 origin；只能用 runtime 自己算出的 loopback 地址 |
| 命令去重与超时 | `workflow/canvas/service.py:30-68` | `request_id` 幂等与 `unconfirmed` 语义完全由 broker 实现，直连必须复用同一个 broker |
| 运行回执校验 | `mcp/api/workflow.py:12-21` | 这是 MCP 侧「回执是否属于本次请求」的唯一判据，属 Agent 语义，不能下移到宿主 |
| 产物有效性判据 | `execution/artifacts.py:44-53`、`assets/library/service.py:186-194` | 越权产物读取的唯一防线 |

可以省去的：`authorize_library`（`api/security.py:69-74`）与 `direct_local_request`（同文件 `24-47`）——直连不存在 HTTP 请求，等价保证由「能力对象只在本地监听器装配路径上注入」提供，与 `equipment_lookup` 相同（`host/extension.py:87-90`）。【推断】

### 3.3 无法脱离 HTTP 的工具

先说结论：【事实】这 12 个工具**没有一个**需要文件下载或预览字节流。预览 PNG 字节流在 `workflow/preview/routes.py:87-121`（`/node-components/fits-preview`、`node/compare`），属 Step 07 的 `canvas_node_compare`/`node_inspect`，不在本步；`artifact_get` 只返回 `content_ref = "view?..."`（`execution/service.py:117-118`），不含字节。

真正不能去掉的出站请求有两类：

| 类别 | 工具 | 理由 |
| --- | --- | --- |
| 必须保留对 ComfyUI 公开 REST 的出站（`/api/jobs/{id}`、`/api/jobs/{id}/cancel`、`HEAD /view`） | `workflow_status`、`workflow_cancel`、`artifact_get` | 队列状态与历史属宿主私有运行时；`AGENTS.md`「MCP 只使用宿主和扩展的公开接口，不访问宿主内部实现」禁止直读 `PromptServer.prompt_queue`。`HostQueue` 已有的 REST 封装是唯一合规通道（`host/queue.py:18-52`）。Step 08 的交付目标也明确「保留宿主队列及在线页面能力」（`plan-01-delivery-steps.md` Step 08） |
| 必须保留浏览器 WS 往返 | `workflow_list`、`workflow_get`、`workflow_new`、`workflow_open`、`workflow_save`、`workflow_rename`、`workflow_delete`、`workflow_import`、`workflow_run` | 8 个工具的权威状态在浏览器：打开的 tab/draft（`workflowActions.ts:88-97`）、主图序列化（`canvasBridge.ts:133-136`）、图修订（`canvasBridge.ts:63-74`）、open-tab 判定（`workflowActions.ts:128-131`）、`queuePrompt` 的 LIFO 队列观测（`canvasRun.ts:19-31`）。宿主侧没有等价数据源 |

【推断】`workflow_list`、`workflow_get`、`workflow_import` 三个存在**部分**可宿主化的空间（列目录、读文件 + SHA-256、写新文件），但需要额外决策：

- `workflow_list` 改为宿主直接列 `workflow_root` 才能去掉浏览器；代价是 `modified` 时间戳、`path > cursor` 字典序（`workflowActions.ts:66-70`）、`validate_workflow_listing` 的回执契约（`workflow/canvas/workflows.py:27-43`）必须重新用 Python 实现并保持完全一致，且 `workflow_root` 只在 `trusted_local` 且存在 `default` 用户目录时才非空（`host/extension.py:79-82`、`workflow_files.py:18-19`）。
- `workflow_get` 同理，且 `file_revision` 必须是对同一份字节算出的 sha256（`workflowActions.ts:55-58`）。
- `workflow_import` 的 payload 已由 Agent 提供，理论上可完全宿主化（复用 `create_workflow_file`）；但浏览器仍会做 `syncWorkflows`，去掉后前端的「工作流列表」不再刷新，属产品行为变化。

【建议】Step 08 首轮只做「去掉 MCP → AstroPhoto 那一跳」，三个可宿主化项分别单列，等 Step 08 闭环验收后按 `plan-01` R7/R8 流程单独确认；不在同一步同时改变数据源与传输层。

---

## 4 文件与符号清单

只列 Step 08 相关的最小集。

| 动作 | 文件 | 行范围 | 符号 | 说明 |
| --- | --- | --- | --- | --- |
| 新增 | `src/astrophoto/host/workflow_capability.py` | 全文 | `workflow_capability(runtime)`、内部 `resolve_*` 协程 | 校验 + 租约 + 委派 + 错误映射；等价于 `mcp_runtime.py:92-109` 的位置 |
| 修改 | `src/astrophoto/host/bootstrap.py` | `28-50` | `Runtime` 字段 | 新增 `canvas`/`workflow_execution`/`host_origin`（`default_factory`），保持 `storage` 属性不变 |
| 修改 | `src/astrophoto/host/extension.py` | `79-95` | `register` | 在 `register_routes` 前赋值 `runtime.canvas`、`runtime.workflow_execution`（用已算出的 `host_url` 作 `host_origin`），并把 `workflow_capability(runtime)` 传给 `McpRuntime` |
| 修改 | `src/astrophoto/host/mcp_runtime.py` | `113-120,178-181` | `McpRuntime.__init__` | 新增 `workflow_capability` 参数并透传（与 `equipment_lookup` 平行） |
| 修改 | `src/astrophoto/mcp/server.py` | `48-79,82-87` | `create_server`、`create_http_app` | 透传 `workflow_capability`；`register_workflow_tools(server, WorkflowClient(canvas), local=...)` |
| 修改 | `src/astrophoto/workflow/canvas/routes.py` | `253-268` | `canvas_routes` | 改用 `runtime.canvas`，不再自建 broker/bridge；`NodeTuning` 保持现状 |
| 修改 | `src/astrophoto/workflow/execution/routes.py` | `38-94` | `_handle`、`workflow_routes` | 改用 `runtime.workflow_execution`；`artifact` 分支补 `storage_request()` 租约 |
| 修改 | `src/astrophoto/mcp/tools/workflow.py` | `13-82` | `register_workflow_tools` | 12 个工具改调 `local` 钩子，`None` 时回退现有 `api.*`（同 `mcp/tools/equipment.py:13,25` 的模式） |
| 修改 | `src/astrophoto/mcp/api/workflow.py` | `58-116` | `WorkflowClient` | 保留为回退通道；`validate_run_receipt`（`12-21`）等模型不动 |
| 删除（Step 09，不在本步） | `src/astrophoto/mcp/api/workflow.py` 的 `status/cancel/artifact` | `76-116` | — | 仅当 12 个工具全部直连且旧通道无其他消费者时才可删；本步不得提前删 |
| 待确认 | `docs/modules/workflow.md` | `78` | 代码入口表 | 列出不存在的 `host/canvas_run.py`；Step 08 修改宿主装配时应一并更正（详见 R8） |

【推断】`workflow/canvas/routes.py:254-257` 的改动会破坏所有以 `SimpleNamespace` 直接构造 runtime 再调 `canvas_routes(runtime)` 的测试（`tests/integration/test_canvas_api.py:24,57,248,303,325`、`tests/integration/test_http_dispatch.py:345` 附近），这些测试需要同步补 `canvas=` 字段。

---

## 5 测试清单

| 测试文件 | 用例或参数组 | 覆盖点 | 缺口 |
| --- | --- | --- | --- |
| `tests/mcp/domains/workflow/test_workflow_tools.py` | 12 个用例：`test_workflow_recovers_task_receipt_and_cancels_only_selected_pending_job`(11)、`..._status_recovers_evicted_receipt_and_resolves_siril_output`(47)、`test_workflow_import_preserves_file_receipt`(87，参数组 state×details)、`..._status_reports_invalid_host_job_json...`(108)、`..._status_rejects_invalid_submission_receipt`(133)、`..._run_rejects_receipt_for_another_task`(155)、`..._status_preserves_confirmed_rejection`(174)、`..._status_preserves_siril_artifact_cleanup_state`(193)、`..._status_rejects_malformed_host_job`(218，参数组)、`..._cancel_rejects_malformed_receipt`(236)、`..._status_rejects_invalid_owned_outputs`(259，参数组)、`..._status_preserves_backend_file_artifact`(277) | MCP 客户端回执校验、request_id↔task_id、artifact 归属、失败码 | 全部通过 `httpx.MockTransport` 断言出站 HTTP（`test_workflow_tools.py:11-16`）；直连后需改为断言注入钩子被调用且**未**发出 HTTP |
| `tests/integration/test_workflow_execution_api.py` | `test_workflow_status_and_cancellation_use_the_same_native_host`(13)、`test_workflow_status_recovers_the_original_canvas_receipt_and_then_native_job`(106) | 宿主队列 origin、409 实例不符、403、`INVALID_RESPONSE` 502、`HEAD /view` 探测、`cancelled_pending` | 未覆盖租约；`runtime.storage` 是 `SimpleNamespace` 替身（`test:27-31`），直连后需新增「重置进行中」用例 |
| `tests/integration/test_canvas_api.py` | 11 个用例（`21,50,78,107,147,171,212,245,301,322,348`） | `/canvas/workflows` 并发 409、错误分层、broker 回执绑定、断联 `unconfirmed`、`workflow_list` 分页契约、`node_inspect` 失败 | 未覆盖 `workflow_save`/`rename`/`delete` 的宿主侧链路（这些在浏览器，只有前端测试覆盖） |
| `tests/integration/test_http_dispatch.py` | `345` 附近（`/canvas/workflows` spec） | 路由 spec 与 dispatch 装配 | 需随 `canvas_routes` 签名变化更新 |
| `tests/mcp/domains/canvas/test_canvas_selection.py` | 6 个用例（`26,41,53,66,97,110`） | `CanvasClient.select`/`online_targets` 语义；12 个工具里 5 个会隐式走这条路径 | 直连后 `session_id` 省略时的目标发现语义需要有等价用例 |
| `tests/mcp/runtime/host_binding/*` | `test_http_identity.py`(6,24,44)、`test_instance_guard.py`(11)、`test_target_discovery.py`(11)、`test_library_unavailable.py`(24,51,67) | 实例绑定、私有路由准入、未开库提示 | 无「进程内直连」类用例；`equipment_lookup` 目前也缺独立单测，建议 Step 08 一并补 |
| `tests/backend/test_workflow_results.py`、`test_task_history.py`、`test_node_cache_identity.py` | `test_workflow_results.py:31`；`test_task_history.py:21,47,70,98,122,153` | 正式结果发布、任务历史压缩 | 与 12 个工具链无直接关系（`workflow/results.py` 不在链上） |
| `src/frontend/tests/host/workflowActions.test.ts` | 3 个用例（`12,46,76`） | 列表 limit/cursor、同步、5xx↔409 区分 | 若 §3.3 决定把 list/get/import 移到宿主，需要新增「宿主结果与浏览器结果等价」的对照用例 |
| `src/frontend/tests/host/canvas.test.ts`、`canvas-bridge.mjs` | — | 画布命令与回执 | 同上 |

新增测试落点【建议】：
1. `tests/backend/test_workflow_capability.py`（新）：参数校验、实例不符返回 `None`、路径越界、错误码映射、租约在取消 `await` 时不提前释放。
2. `tests/integration/test_workflow_direct.py`（新）：直连与 HTTP 双通道共用同一 broker，`command_id` 去重跨通道一致；`request_id` 回查在票据存在/被淘汰两种情况下一致。
3. `tests/mcp/domains/workflow/test_workflow_tools.py` 增参：直连命中时断言零出站；直连不可用（实例不符/未开库）时断言回退到 HTTP 且错误码不变。

---

## 6 冲突与风险

| 编号 | 问题 | 证据 | 影响 | 建议 |
| --- | --- | --- | --- | --- |
| R1 | `CanvasBroker`、`WorkflowExecution` 只存在于路由工厂闭包，runtime 上没有任何句柄 | `workflow/canvas/routes.py:253-257`、`workflow/execution/routes.py:88-89`；`host/bootstrap.py:28-50` 无对应字段 | 进程内引用不到命令票据表与 `cancelled_pending`；直连要么重造一套状态（分裂），要么做结构改动 | 同时提升两个对象到 `Runtime`；不允许只提升其一 |
| R2 | 同一进程若存在两份 broker，`command_id` 去重与 receipt 会分裂 | `workflow/canvas/service.py:30-34,71-77` | HTTP 与直连看到不同回执，`unconfirmed` 判据失真 | 单一实例，由 `runtime` 持有；双通道期间共用 |
| R3 | `artifact_get` 的 `registered_output` 未持租约 | `workflow/execution/routes.py:41`（用 `runtime.storage` 快照）、`execution/service.py:109` | 重置关闭 runtime 时可能读到已失效的 SQLite 会话 | 直连通道按 `mcp_runtime.py:96-99` 在工作线程内加 `storage_request()`；建议 HTTP 通道同步修正 |
| R4 | MCP 从不发送 `X-AstroPhoto-Instance-ID`，业务级实例校验分支对 MCP 不可达 | `mcp/api/workflow.py:58-116` 无 `expected_instance`；对比 `mcp/runtime/task_origins.py:52-56` 的显式比对 | MCP 侧「换实例后误读」只靠 Runtime-ID 拦；直连若不再带任何身份，语义会再退一层 | 直连能力方法首参固定 `instance_id`，与 `equipment_lookup` 一致 |
| R5 | `HostQueue` 的宿主地址由 accept socket 推导，直连无 request | `host/queue.py:10-15` | 直连要么拿不到 origin，要么被诱导使用 Agent 传入的地址 | 由 `host/extension.py:82-85` 已算好的 `host_url` 注入 `runtime.host_origin`；仍限定 loopback（`api/security.py:24-27` 已保证 `trusted_local` 前提） |
| R6 | `workflow_root` 依赖 `trusted_local` + `default` 用户目录，否则为空 | `host/extension.py:79-82`、`workflow/canvas/workflows.py:37-38`、`host/workflow_files.py:18-19` | 任何「宿主直接列目录/读文件」的替代方案在多用户或非受信部署下会返回 `WORKFLOW_LIBRARY_UNAVAILABLE` | 若 Step 08 推进 §3.3 的 list/get 宿主化，必须保留同一可用性判定，不得用 MCP 侧自行推断的路径替代 |
| R7 | `astrophoto_output` / `astrophoto_artifacts` 两类媒体没有生产者，`artifact_get` 的登记输出分支当前不可达 | `workflow/execution/artifacts.py:24-43`；节点实际输出名为 `output_path` / `formal_result`（`src/astrophoto_software/siril/nodes/autostretch.py:181-199`）；`src/` 内无写入者（`rg astrophoto_output`） | 现有 `test_workflow_status_recovers_evicted_receipt_and_resolves_siril_output`（`tests/mcp/domains/workflow/test_workflow_tools.py:47`）覆盖的是不可达路径；迁移时容易把「测试通过」当成「链路可用」 | 直连迁移**不要**扩大该分支；在验收里明确标注该路径仍为预留契约，或按 Feature 决策单独清理 |
| R8 | 文档与源码不一致：列出不存在的 `host/canvas_run.py` | `docs/modules/workflow.md:78`；`src/astrophoto/host/` 实际内容无该文件；运行拦截在 `src/frontend/src/host/canvasRun.ts:7-113` | 读者会按文档去找宿主侧运行实现，误判执行所有权 | Step 08 修改装配时同步更正为前端 `canvasRun.ts` 与 `host/queue.py` |
| R9 | 三个超时阈值不一致：MCP HTTP 10s、broker 5s、HostQueue 5s | `mcp/config.py:9`、`workflow/canvas/service.py:8,66`、`host/queue.py:20` | 直连后 httpx 的 `TIMEOUT`/`NETWORK_ERROR`（`mcp/api/http.py:147-151`）不再产生，若能力方法不显式映射，会退化成裸 `TimeoutError` | 能力方法显式捕获 `TimeoutError`/`OSError` 并映射为 `HOST_JOB_UNAVAILABLE` 或 `unconfirmed`（与现有码一致） |
| R10 | `workflow_run` 的幂等完全靠在 broker 里保留票据 | `workflow/canvas/service.py:48-57`（256 上限、仅淘汰已完成） | 票据被淘汰后 `request_id` 回查退化为「只查宿主 job」，`workflow_status` 的空 job 分支（`execution/service.py:70-71`）决定最终答复 | 直连必须写入同一 broker；测试需要覆盖「票据淘汰后仍可回查」 |
| R11 | `workflow_list` 的 `cursor` 是「路径字符串」而非不透明游标，且与 `mcp/protocol/pagination.py` 的句柄机制不同 | `mcp/tools/workflow.py:16-18`（`cursor: Path`）、`workflowActions.ts:63-70`（`path > cursor`） | 迁移时若顺手换成 `pagination.save_page` 风格句柄，会改变工具契约并触发 `WORKFLOW_LIST_INVALID`（`workflow/canvas/workflows.py:27-43`） | Step 08 保持原契约；分页风格统一留给后续 Feature |
| R12 | `workflow_save` 需要浏览器的主图序列化，宿主无法独立产生 | `canvasBridge.ts:133-136`、`workflowActions.ts:99-121` | 任何「把 save 变成宿主直写文件」的方案都会绕开 `target_id`/图修订守卫 | 保持 save 走浏览器；宿主侧只负责文件发布（`host/workflow_files.py:30-47`） |

---

## 附：本次只读核对命令（均未写仓库、未运行测试）

`git log --oneline -3`、`git status --short`、`find src/astrophoto -maxdepth 2 -type d`、`wc -l <文件集>`、`rg -n <符号>`、`sed -n`、`cat -n`、`grep -n`、`ls`。未执行 pytest / uv / pnpm / node / 浏览器 / 宿主。
