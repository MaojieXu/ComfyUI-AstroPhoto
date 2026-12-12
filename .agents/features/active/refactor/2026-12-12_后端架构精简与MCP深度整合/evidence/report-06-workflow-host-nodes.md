# report-06：workflow / nodes / host / api 结构与职责边界

只读分析，未修改任何源码、测试、文档。行数为 `wc -l` 实际值。

## 结论摘要

1. `workflow/` 不是单一能力包，而是三个互不相同的层混在一起：`canvas`+`execution` 是宿主内 HTTP/WS 能力（面向浏览器与 MCP），`preview` 是图像渲染与缓存库，`results.py`/`node_definition.py` 是被 `nodes/` 与 Siril 包共同引用的**节点基础设施**。后两者与前三者无任何导入关系，只是共享了 `workflow` 这个包名。
2. `api/` 的三块（`contract`、`security`、`errors`）基本干净；`dispatch.py` 与 `routes.py` 承载了宿主耦合：硬编码域路由语义、直接读 `runtime.lifecycle` / `runtime.runtime_instance_id`。
3. `host/` 里有明确的业务逻辑与持久化逻辑：`node_import.py`（86 行，整条入库校验）、`mcp_runtime.equipment_lookup`（业务名字解析）、`integration.ExtensionLifecycle`（读写 storage settings 的启用开关）、`compatibility.payload`（解释 Siril 业务状态码）。
4. 存在双向层间依赖：`nodes ← host`（`nodes/_dependencies.py:3` 导入 `host.node_import`）同时 `host ← nodes`（`host/extension.py:13` 导入 `nodes.bundle`）；`workflow → host`（`workflow/canvas/routes.py:17-18`、`workflow/execution/routes.py:13`、`workflow/preview/cache_sync.py:20`）同时 `host → workflow`（`host/bootstrap.py:22`、`host/node_import.py:7`）。
5. `workflow/preview/` 11 个文件中有 4 个只有一个入边且是薄适配（`cache_sync` 30、`file_cache` 111、`file_chain` 71、`frames` 68、`settings` 17 中的 3 个属于纯适配），拆分粒度偏细；`display.py` 124 行中 60 行是 `render_view` 实逻辑，其余是 3 个转发函数。
6. `workflow/execution/artifacts.py:24-43` 处理的 `astrophoto_output` / `astrophoto_artifacts` 媒体类型**没有任何生产者**（`src/` 内 0 处产出，仅测试构造），属未完成契约或死代码。`workflow/results.py` 的 `_Publication` 四个字段与 `publications` 字典**没有任何读者**。
7. `workflow/node_definition.py` 与 `src/astrophoto_software/siril/node_definition.py` 的双轨仍然存在，且是**两套同名不同类型**：前者是 V3 端口声明适配器（343 行），后者是目录元数据行（19 行）。

---

## 一、职责清单

### 1.1 `src/astrophoto/app.py`（85 行）

- `app.py`：把 `StorageRuntime` 组合成 `AstroPhotoRuntime`，绑定 6 个业务服务，并在 `initialize` 中串接 processing bundle 的 storage hooks 与业务恢复（`app.py:24-85`）。无 HTTP/节点概念，是 bin 级装配点。
  - 事实：`AstroPhotoRuntime(StorageRuntime)` `app.py:24`；业务服务绑定 `app.py:34-40`；bundle hooks 注入 `app.py:56-60`；业务恢复 `_recover_business_storage` `app.py:73-85`。

### 1.2 `src/astrophoto/workflow/`（27 文件，实际比任务描述的 25 多 2 个 `__init__.py` 计数差异）

| 行数 | 文件 | 真实职责 |
|---|---|---|
| 1 | `workflow/__init__.py` | 仅 docstring，无导出 |
| 1 | `workflow/canvas/__init__.py` | 仅 docstring |
| 268 | `workflow/canvas/routes.py` | Canvas 能力的全部 HTTP/WS 端点：WS socket、Agent `sessions/receipt/output/node/command`、workflow 文件创建，并在此挂载 `execution` 的三条路由（`routes.py:253-268`） |
| 86 | `workflow/canvas/service.py` | `CanvasBroker`：命令票据表、去重与幂等冲突、页面可用性/`CANVAS_REFRESH_REQUIRED` 守卫、超时回执（`service.py:25-86`） |
| 64 | `workflow/canvas/schemas.py` | Canvas 信封/回执/命令动作白名单与 `CreateWorkflow`、列表选项校验器（`schemas.py:26-64`） |
| 43 | `workflow/canvas/workflows.py` | 宿主侧 workflow 文件路径白名单与 list 回执分页契约校验（`workflows.py:10-43`） |
| 1 | `workflow/execution/__init__.py` | 仅 docstring |
| 95 | `workflow/execution/routes.py` | `/workflow/status`、`/jobs/{id}/cancel`、`/artifacts/{id}` 三条路由、错误码→HTTP 映射、`HostQueue` 生命周期（`routes.py:19-95`） |
| 118 | `workflow/execution/service.py` | 宿主 job 回执校验、request_id↔task_id 关联、取消暂存表、工件可用性解析（`service.py:15-118`） |
| 36 | `workflow/execution/schemas.py` | `StatusQuery`、`NativeJob`、`NativeCancellation`（宿主 job 契约） |
| 275 | `workflow/execution/inputs.py` | 节点输入解析与发布：`resolve_file`/`resolve_folder`/`resolve_import_source`、`result_scope`、`collect_files`/`extract_files` 与目录聚合发布（`inputs.py:24-275`） |
| 56 | `workflow/execution/artifacts.py` | 把宿主 job 的 `outputs` 投影成 artifact 列表，并解析已登记输出元数据（`artifacts.py:7-56`） |
| 105 | `workflow/execution/extract_failures.py` | Extract Files 节点的阶段/原因证据表与异常精炼（`extract_failures.py:43-105`） |
| 1 | `workflow/preview/__init__.py` | 仅 docstring |
| 30 | `workflow/preview/cache_sync.py` | `OpenTabs` 模型 + 两个薄函数：把页面 tab 快照转发给 `storage.node_results.sync_page/close_page`（`cache_sync.py:18-30`） |
| 60 | `workflow/preview/definition.py` | `Preview`/`Inspector` 声明式数据类与其 `input/output/both/files` 构造器 + 检查项白名单（`definition.py:6-60`） |
| 124 | `workflow/preview/display.py` | `DisplayRequest` 显示参数校验 + 三个渲染入口（`render_source` / `render_cached` / `render_view`），后者的 region/朝向/统计逻辑是真实实现（`display.py:40-124`） |
| 111 | `workflow/preview/file_cache.py` | 节点预览目录里的“缩减线性 FITS”缓存：entry 命名、按 revision 失效、预算、原子发布、每口 8 个条目 LRU 淘汰（`file_cache.py:26-111`） |
| 71 | `workflow/preview/file_chain.py` | 文件源预览编排：formal_processing 锁 + 超时、scope 越权检查、FITS 损坏重试（`file_chain.py:26-71`） |
| 68 | `workflow/preview/frames.py` | 写出缩减线性 FITS（只被 `file_cache` 调用），含 CFA 马赛克重采样与 WCS 裁剪（`frames.py:11-68`） |
| 155 | `workflow/preview/inspection.py` | `NodeTuning`：画布节点输入校验、provenance 校验、input_ref 内存表（TTL 900、上限 256）、before/after 对比（`inspection.py:30-155`） |
| 171 | `workflow/preview/routes.py` | 预览能力 HTTP 契约：widgets 投影、`/node-components/fits-preview`、预览设置读写、`DELETE /node-results/{owner}`（`routes.py:153-171`） |
| 42 | `workflow/preview/schemas.py` | 对比/尺寸/设置/owner 的请求响应模型 |
| 17 | `workflow/preview/settings.py` | 两行式读写 storage settings 的预览画布配置（`settings.py:12-17`） |
| 202 | `workflow/preview/stretch.py` | 真正的显示管线：物理值换算、分位数拉伸曲线、分块渲染、线性重采样、PNG 输出（`stretch.py:26-202`） |
| 96 | `workflow/results.py` | ComfyUI prompt 生命周期钩子与“正式结果”租约：`begin_prompt`/`end_prompt`、`publish_formal_result`（`results.py:41-94`） |
| 343 | `workflow/node_definition.py` | V3 节点声明适配器：`Port`/`Input`/`Output`、`NodeDefinition.load` 动态生成 `io.Schema` 类、`node_output` 规范化、执行日志与失败包装、locale 生成（`node_definition.py:22-343`） |

#### `workflow/{canvas,execution,preview}` 与顶层 `results.py`、`node_definition.py` 的关系（事实）

- **三者之间**：`canvas → execution`（`canvas/routes.py:20-21` 导入 `execution.artifacts.registered_output` 与 `execution.routes.workflow_routes`）；`canvas → preview`（`canvas/routes.py:22-24` 导入 `cache_sync`、`NodeTuning`、`CompareInput`）；`preview → execution`（`preview/routes.py:12`、`preview/file_chain.py:12` 导入 `execution.inputs.resolve_file`）；`execution → canvas.schemas`（`execution/routes.py:14`、`execution/schemas.py:8`、`execution/service.py:10`、`execution/artifacts.py:4` 反向取 `valid_id`/`CanvasID`）。即 canvas 与 execution 是互相依赖的强耦合对，`preview` 只单向依赖 execution 的 `inputs`。
- **与 `results.py`**：`canvas`/`execution`/`preview` 全都不导入 `results.py`。它只有两个消费者：`host/extension.py:16,95`（注册 ComfyUI cache provider）与 `astrophoto_software/siril/nodes/autostretch.py:81`（发布正式结果）。它是“节点执行基础设施”，不是 workflow 能力。
- **与 `node_definition.py`**：`canvas`/`execution`/`results.py` 都不导入它；它被 `nodes/_dependencies.py:6` 与 `src/astrophoto_software/siril/_dependencies.py:13` 引用，并且自身反向依赖 `preview.definition.Preview`（`node_definition.py:8`）与 `host.node_diagnostics`（`node_definition.py:218` 内联导入）。
- **结论（推断）**：`workflow/` 实际是 4 个包的并列容器：`canvas`（浏览器命令通道）、`execution`（job/工件/输入发布）、`preview`（FITS 渲染与缓存）、`results`+`node_definition`（节点运行时基础设施）。仅后者被 Siril 业务包复用，前者只服务本扩展的 HTTP/WS 面。

### 1.3 `src/astrophoto/nodes/`（9 文件）

| 行数 | 文件 | 真实职责 |
|---|---|---|
| 1 | `nodes/__init__.py` | 仅 docstring |
| 13 | `nodes/_dependencies.py` | 纯重导出桶：从 6 个模块汇总 15 个名字（`_dependencies.py:3-13`） |
| 68 | `nodes/aggregate.py` | `AstroPhotoAggregate` 五节点之一：把 Autogrow 文件/文件夹列表交给 `collect_files`（`aggregate.py:32-68`） |
| 15 | `nodes/bundle.py` | 组合 `ScientificNode + io.ComfyNode` 基类并对 `NODE_DEFINITIONS` 逐个 `load(base=...)`（`bundle.py:9-15`） |
| 41 | `nodes/collect_result.py` | `AstroPhotoCollectResult`：把连接的文件交给 `host.node_import.import_source` 入库 |
| 73 | `nodes/extract_files.py` | `AstroPhotoExtractFiles`：scope 解析 + `extract_files` 发布，输出 ExecutionBlocker |
| 35 | `nodes/file_source.py` | `AstroPhotoFileSource`：`resolve_file` 后输出路径 |
| 35 | `nodes/folder_source.py` | `AstroPhotoFolderSource`：`resolve_folder` 后输出路径 |
| 9 | `nodes/registry.py` | 五节点展示顺序元组（`registry.py:9`） |

### 1.4 `src/astrophoto/host/`（15 文件）

| 行数 | 文件 | 真实职责 |
|---|---|---|
| 1 | `host/__init__.py` | 仅 docstring |
| 104 | `host/bootstrap.py` | `Runtime` 数据类（宿主侧运行时聚合：config/lifecycle/mcp/previews/workflow_root/runlog，`bootstrap.py:27-50`）与 `bootstrap`/`initialize_storage_runtime` |
| 44 | `host/bundles.py` | `StorageHooks`、`PreviewCapability`、`ProcessingBundle` 协议（`bundles.py:17-44`） |
| 51 | `host/canvas_bridge.py` | 浏览器 WebSocket 传输：会话分配、消息循环、错误/断开日志（`canvas_bridge.py:15-51`），不持有命令票据 |
| 87 | `host/compatibility.py` | 宿主/前端/Siril 版本区间判定与整体兼容状态（`compatibility.py:57-87`） |
| 8 | `host/events.py` | 一行适配：`database.on_library_changed = notify` → `host.send_sync`（`events.py:4-8`） |
| 150 | `host/extension.py` | ComfyUI V3 入口装配：bootstrap、StartupLog、previews 汇总、trusted_local 判定、MCP 启动、路由注册、cache provider、清理钩子（`extension.py:26-150`） |
| 77 | `host/integration.py` | `ExtensionLifecycle`：单扩展的启用开关持久化、目录初始化、start/stop、设置原子写（`integration.py:13-77`） |
| 284 | `host/mcp_runtime.py` | MCP 子进程内监听器生命周期：uvicorn 启动、端口占用/依赖缺失诊断、`LocalOnly` 中间件、`equipment_lookup`、`/mcp` 两条路由（`mcp_runtime.py:68-284`） |
| 86 | `host/native_dialog.py` | Windows PowerShell 原生文件/文件夹选择器（`native_dialog.py:15-86`） |
| 41 | `host/node_diagnostics.py` | 从 ComfyUI executing context 读 prompt_id/node_id（`node_diagnostics.py:19-41`） |
| 86 | `host/node_import.py` | 节点触发的入库业务：catalog 设置解析、集合/单帧分支、错误文案与 details、调用 `storage.imports.import_catalog`（`node_import.py:64-86`） |
| 52 | `host/queue.py` | 通过同实例 loopback HTTP 读写 ComfyUI job（`queue.py:18-52`） |
| 28 | `host/scientific_node.py` | 节点存储访问守卫（trusted_local/storage 就绪）与 `fingerprint_inputs`（`scientific_node.py:11-28`） |
| 48 | `host/workflow_files.py` | workflow 文件路径白名单与原子创建（`workflow_files.py:13-48`） |

### 1.5 `src/astrophoto/api/`（6 文件）

| 行数 | 文件 | 真实职责 |
|---|---|---|
| 1 | `api/__init__.py` | 仅 docstring |
| 163 | `api/contract.py` | 纯 Pydantic 契约：`InputModel`/`OutputModel`/`CanonicalId`、`HttpCall`、`RouteSpec`（含 parse/serialize）（`contract.py:16-163`）。无宿主导入 |
| 498 | `api/dispatch.py` | aiohttp 边界：鉴权→实例绑定→storage 租约→模型解析→handler 调用→错误映射→请求日志/耗时/失败证据（`dispatch.py:127-498`） |
| 18 | `api/errors.py` | 错误信封 + HTTP 状态映射（`errors.py:8-18`） |
| 151 | `api/routes.py` | 汇总各域 `routes()` 为 `RouteSpec` 列表，并在宿主 `RouteTableDef` 上注册（含私有 `/astrophoto-instance/<uuid>` 镜像与拒绝日志）（`routes.py:30-151`） |
| 98 | `api/security.py` | 本地/同源/Agent 判定与 `REQUEST_POLICIES` 表（`security.py:11-98`） |

---

## 二、调用链（带 path:line）

### (a) 画布命令：MCP/前端 → 浏览器 → 回执

**发起侧（MCP）**
1. `src/astrophoto/mcp/api/canvas.py:47-54` `CanvasClient.dispatch` 组信封 `{session_id, command_id, payload}`，走 `PublicHTTP.request_object`。
2. 会话选择：`mcp/api/canvas.py:121-134` `select` → `online_targets` `:96-119`（先 GET `canvas/sessions` 再逐个 `inspect`）。

**宿主入口（HTTP）**
3. 路由表：`workflow/canvas/routes.py:262` `POST /canvas/commands` → `agent(action="command")`（`routes.py:175`）。
4. 鉴权与实例绑定：`routes.py:176-182`（要求 `X-AstroPhoto-Agent: 1`、无 Origin、无 Sec-Fetch-Site、可选 `X-AstroPhoto-Instance-ID` 比对）。
5. 体积限制：`routes.py:29-30`、`239-240`；信封校验 `CanvasEnvelope.model_validate`（`routes.py:235`，模型 `canvas/schemas.py:36-42`）。
6. 路径白名单：`routes.py:241-244` → `canvas/workflows.py:10-25` → `host/workflow_files.py:13-27`。

**宿主 → 浏览器**
7. `CanvasBroker.dispatch`（`canvas/service.py:30-69`）：幂等冲突 `:31-34`；单页限制 `:36-37`（`WORKFLOW_PAGE_AMBIGUOUS`）；页面存活 `:38-40`；`scoped_nodes` 版本守卫 `:43-47`；票据上限 256 `:48-52`；`page.send_json` 带 `expires_at` `:59-62`；`wait_for` 5 秒 `:65-68`。
8. 传输：`host/canvas_bridge.py:15-51`（`WebSocketResponse(heartbeat=15)` `:16`，会话 id `:17-23`，消息循环 `:24-33`）。
9. 浏览器执行：`src/frontend/src/host/canvasBridge.ts:233` `onmessage`；会话/缓存分流 `:237-244`；`handle()` 分派各 action（`node_search/node_describe` `:95-110`、`node_inspect` `:114-124`、`workflow_run` `:126-133`、`workflow_*` `:134-145`、subgraph `:146-167`、`apply` `:168-204`、`inspect/find` `:205-219`）；回包 `:265-268`（超限改回 `CANVAS_RESULT_TOO_LARGE`）。

**回执回收**
10. `workflow/canvas/routes.py:78-133` `on_reply`：`CanvasReceipt` 校验 `:83`；`workflow_list` 回执二次校验 `:96-105`（`canvas/workflows.py:27-43`）；`node_inspect` 交 `NodeTuning.inspect` `:106-115`（`preview/inspection.py:74-120`）；失败记录 `:116-132`；`broker.finish` `:133`。
11. HTTP 返回 `broker.dispatch` 结果 `routes.py:248`；MCP 侧再校验一次 `mcp/api/canvas.py:85-94`。
12. 轮询回执：`GET /canvas/commands/{id}`（`canvas/routes.py:263`、`185-189`）→ `CanvasBroker.receipt`（`canvas/service.py:71-76`）。

**旁路：缓存快照**
13. 浏览器 `src/frontend/src/host/workflowCache.ts:177` 发 `{cache_snapshot:{revision,tabs}}` → `canvas/routes.py:79-81` → `reconcile_cache` `:149-172` → `preview/cache_sync.py:18-23` → `storage.node_results.sync_page`。

### (b) 科学节点：输入解析 → 结果收录

1. 声明：`src/astrophoto_software/siril/nodes/autostretch.py:117` `DECLARATION = NodeDefinition(...)`（类型来自 `workflow/node_definition.py:81`）；双轨版本 `:175` `NodeDefinition("autoghs", ...)`（类型来自 `siril/node_definition.py:7`）。
2. 类生成：`workflow/node_definition.py:188-279` `load()` → `define_schema` `:199-212`；`execute` `:214-276` 注入 runlog/Correlation 并调用 `declaration.backend` `:239`。
3. 输入解析：`siril/nodes/autostretch.py:96` `locations.resolve_input(storage, image_path)`（`assets/library/locations.py:56-66`）；core 节点走 `workflow/execution/inputs.py:24-59` `resolve_file`。
4. 执行与发布：`siril/nodes/autostretch.py:128` → `siril/previews.py:308-343` `execute_current` → `scope.mark_formal_version` `:333` → `publish_formal`（即 `workflow/results.py:84-94`）。
5. 结果租约：`results.py:87-93` 用 `storage.node_results.lease_version`（`storage/node_results.py:257-291`）在 prompt 期间保活，`end_prompt`（`results.py:47-53`）释放。
6. 登记入库（正式输出落库）：`siril/processing.py:474` `runtime.library.record_output(run_id, ...)` → `assets/library/service.py:166-176` → `assets/library/writes.py:116-121`（`FormalOutput` 行）。
7. 输出规范化：`workflow/node_definition.py:139-174` `node_output` 注入 `astrophoto_paths` `:159-165`、`astrophoto_preview_images` `:166-171`。
8. 下游收录：`nodes/collect_result.py:17-24` → `host/node_import.py:64-86`（catalog 解析 `:70-84`、`storage.imports.import_catalog` `:85`）→ `workflow/execution/inputs.py:62-85` `resolve_import_source`。
9. 宿主 job 侧收录：`workflow/execution/routes.py:88-95` → `service.status/artifact`（`execution/service.py:55-118`）→ `execution/artifacts.py:16-55` `task_artifacts`、`registered_output` `:7-13`。
10. 画布回执内的结果查询：`canvas/routes.py:190-200`（`registered_output`）。

### (c) 节点注册：`__init__.py` → ComfyUI

1. `__init__.py:6-10` 把 `src` 注入 `sys.path` 并导入 `AstroPhotoExtension`。
2. `__init__.py:15-18` `comfy_entrypoint()` 返回 `AstroPhotoExtension(extensions=(SirilBundle(),))`。
3. `host/extension.py:44` `on_load` → `:49` `PromptServer.instance` → `:59` `bootstrap(...)`。
4. `host/extension.py:123-124` `get_node_list()` = `core_node_types()` + 各 bundle `node_types()`。
5. `nodes/bundle.py:13-15` → `nodes/registry.py:9` → 每个 `NodeDefinition.load(base=_CoreNode)`（`workflow/node_definition.py:188`）。
6. Siril 侧：`siril/bundle.py:126-129` → `siril/registry.py:90-93` `node_types()`（`@cache`）→ `definition.load()`（`siril/registry.py:74-77`）→ `siril/node.py:14` `SirilNode(ScientificNode, io.ComfyNode)`。
7. 绑定运行时：`host/extension.py:34-42` `_bind_runtime` 给每个节点类设 `node.runtime`（节点侧读取见 `host/scientific_node.py:16-23`）。
8. 预览声明收集：`host/extension.py:67-71`（`runtime.previews[node_id] = declaration` 仅收 `preview is not None`）。
9. 注册是否成功由宿主 `nodes.NODE_CLASS_MAPPINGS` 反查：`host/extension.py:55-57`。

### (d) HTTP 路由注册：各域 `routes.py` → PromptServer

1. 入口：`host/extension.py:98` `register_routes(host.routes, runtime)`（`host.routes` 来自 `:49` 的 `PromptServer.instance`）。
2. 汇总：`api/routes.py:43-71` `route_specs` 依次取 `system.routes` `:55`、`host.mcp_runtime.routes` `:56`、`storage.routes` `:57`、`assets.imports.routes` `:58`、`assets.library.fits_routes` `:59`、`workflow.preview.routes` `:60`、`bundle.routes()` `:61-62`、equipment/trains/direct/library/project/catalog `:63-69`、`workflow.canvas.routes` `:70`。
3. 统一形状：`api/routes.py:30-40` `contributed_routes` 把 `RouteSpec` 与旧 4 元组统一；`api/contract.py:89-122` 定义 `RouteSpec` 字段与不变量。
4. 注册：`api/routes.py:104-119` 先算 `owned` 冲突集合 `:99-103`，再 `native_handler`/`handler` 包装 `:105`、私有镜像包装 `:109-115`、`routes.route(method, path)(action)` `:119`。
5. 状态路由反查（避免重复注册）：`api/routes.py:74-82` `existing_runtime`；`host/extension.py:50-53` 在重复加载时直接复用。
6. 双层错误处理：typed 路由走 `api/dispatch.py:369-426`；native 路由走 `api/dispatch.py:220-264`（`note_native_response_failure` `:208-211`，被 `workflow/canvas/routes.py:14,37`、`workflow/execution/routes.py:10,33` 使用）。

---

## 三、边界问题

### 3.1 `host/` 里的业务逻辑（具体函数与行号）

| 位置 | 行号 | 业务性质 |
|---|---|---|
| `host/node_import.py` `import_source` | `64-86` | 完整业务规则：catalog 变体选择、`subframe_collection` 必须是文件夹 / 其他必须是文件（`:75-83`）、项目目标展开（`:84`）、入库调用（`:85`）。另有 4 个错误文案辅助 `_chosen_branch` `:21-31`、`_missing_fields` `:34-41`、`_settings_message` `:44-52`、`_settings_details` `:55-61` 直接内嵌业务字段标签 `_FIELD_LABELS` `:18` |
| `host/mcp_runtime.py` `equipment_lookup` | `92-109` | 设备名解析业务（`NameLookup` 校验 `:101`、`storage.equipment.resolve_name` `:104`）。规则文档已把该入口列为唯一例外，故此处属**已知授权例外** |
| `host/integration.py` `ExtensionLifecycle` | `13-77`（`enabled` `:30-32`、`set_enabled` `:53-77`） | 持久化 `software.<id>_enabled` 开关（`:69-71`）、`clear` 回调、busy 拦截、失败回滚（`:72-75`）。属“启停策略 + settings 持久化”，不是宿主 I/O |
| `host/compatibility.py` `payload` | `57-87` | 解释 Siril 业务状态码集合 `SIRIL_NOT_CONFIGURED/SIRIL_NOT_FOUND/SIRIL_DISABLED/SIRIL_EXECUTABLE_INVALID` `:71-77`，与 Siril 语义强绑定 |
| `host/workflow_files.py` `workflow_path` | `13-27` | workflow 文件命名/路径业务规则（后缀、点前缀、非法字符、根包含） |
| `host/events.py` | `4-8` | 领域事件（`database.on_library_changed`）→ 宿主通道，一行直通 |
| `host/queue.py` `HostQueue` | `18-52` | 宿主 HTTP 客户端；把 `/api/jobs/*`、`/view` 的响应语义（404→None/False）编码进宿主层（`:38-43`） |

**判断**：`node_import.py`、`integration.py`、`compatibility.py` 三处是 host 层承担了本应属于 `assets/imports`、`storage/config`+bundle、`astrophoto_software/siril` 的业务规则；`node_import.py` 尤其明显——86 行中约 60 行是入库业务与其错误文案，`host/` 内唯一生产调用方是 `nodes/_dependencies.py:3`。

### 3.2 `api/` 里的宿主耦合

| 位置 | 行号 | 耦合内容 |
|---|---|---|
| `api/dispatch.py` `_configuration_fields` | `45-77` | 硬编码域路由语义：`/storage/locations`、`/storage/location-policy`、`/storage/settings`、`/previews/settings`，并直接读 `call.body.intent.kind`、`call.body.cache.max_size_gb`、`call.body.default_factor` 等业务字段 |
| `api/dispatch.py` `dispatch_json` | `391-413` | 再按 `spec.group` 硬编码 `calibration_compare`/`calibration_bind`、equipment preset 逻辑 |
| `api/dispatch.py` | `176`、`223`、`379-383`、`416-419`、`444-449` | 直接使用 `runtime.runtime_instance_id`、`runtime.lifecycle.storage_request()`、`runtime.storage_error`，即 dispatch 知道 Runtime 内部形状 |
| `api/dispatch.py` | `425` | typed native 路由同时传 `service` 与 `runtime`：`spec.action(service, runtime, request, payload)`，handler 签名不稳定 |
| `api/routes.py` | `53`、`61-62`、`92` | 直接导入 `host.mcp_runtime.routes`、读 `runtime.processing_bundle`、`runtime.mcp_route_prefix` |
| `api/routes.py` | `109-115`、`124-130` | 私有镜像路由的鉴权把 `X-AstroPhoto-Agent`/`X-AstroPhoto-Runtime-ID` 协议写死在 api 层，与 `api/security.py` 的策略表并行存在两套鉴权表达 |
| `api/routes.py` | `21` | `TYPE_CHECKING` 依赖 `host.bootstrap.Runtime`（仅类型，可接受） |

**相对干净的部分**：`api/contract.py` 零宿主导入；`api/security.py` 只依赖 `request`/`runtime` 的少量公开属性；`api/errors.py` 只依赖 `core.error_catalog`。

### 3.3 层间反向依赖（事实）

- `nodes → host`：`nodes/_dependencies.py:3`（`host.node_import`）、`nodes/bundle.py:5`（`host.scientific_node`）。同时 `nodes → workflow`（`_dependencies.py:4-7`）。
- `host → nodes`：`host/extension.py:13`。因此 `nodes` 与 `host` 互为依赖（运行时靠内联导入规避循环）。
- `host → workflow`：`host/bootstrap.py:22`（TYPE_CHECKING）、`host/node_import.py:7`、`host/extension.py:16`。
- `workflow → host`：`canvas/routes.py:17-18`、`execution/routes.py:13`、`preview/cache_sync.py`（仅 `runtime.lifecycle`，非导入）、`node_definition.py:218`。双向。
- `system（域） → host`：`src/astrophoto/system/status.py:6` 导入 `host.compatibility.payload`。域层依赖宿主层，方向与 `AGENTS.md` 的分层期望相反。
- `workflow → api`：`canvas/routes.py:13-15`、`execution/routes.py:9-11`、`preview/routes.py:9`、`execution/schemas.py:7`，即能力层既产出 `RouteSpec` 又回调 `api.dispatch` 的日志钩子（`note_native_response_failure`）。

### 3.4 其他边界观察

- **`/workflow/*` 挂在 canvas 能力下**：`canvas/routes.py:267` `*workflow_routes(runtime, broker)`，`api/routes.py:70` 只引用 `canvas_routes`。`execution/routes.py` 生产上只有一个入边（`canvas/routes.py:21`），意味着 execution 不能脱离 canvas 注册。
- **`preview/routes.py` 绑定注册期 runtime**：`routes.py:156-158` 用 `getattr(runtime, "previews", {})` 与 `runtime.processing_bundle`，注释说明 inventory 脚本用 metadata-only runtime（`scripts/api_inventory.py:31-34` 的 `SimpleNamespace(processing_bundle=bundle)`）。所以该模块对 Runtime 有两种形状的隐式容忍，属未声明契约。
- **`canvas/routes.py` 穿透 broker 访问 bridge**：`routes.py:75`、`80`、`140`、`184`、`254`、`146` 直接读写 `broker.bridge.pages/scoped_node_pages/connect`。`CanvasBroker` 没有为这些查询提供方法，封装被外部拆开。

---

## 四、冗余清单

### 4.1 `workflow/preview/` 11 个小文件的入边数与判断

入边只统计生产代码（不含 `tests/`）。

| 文件 | 行数 | 生产入边 | 入边位置 | 判断 |
|---|---|---|---|---|
| `cache_sync.py` | 30 | **1** | `canvas/routes.py:22` | 两个 5 行内薄转发（`:18-23`、`:26-30`），只加一层 `storage_request` 租约 → 可内联 |
| `definition.py` | 60 | 2 | `nodes/_dependencies.py:7`、`node_definition.py:8` | `Preview`/`Inspector` 的合法归属地，**保留** |
| `display.py` | 124 | 3 | `file_chain.py:13`、`inspection.py:17`、`routes.py:14` | `render_source`/`render_cached` 是纯参数转调（`:40-62`，23 行）；`render_view`（`:65-124`）是实逻辑 → 拆分理由弱 |
| `file_cache.py` | 111 | **1** | `file_chain.py:14` | 缓存策略（失效、预算、LRU `:104-111`）属实逻辑，但只有一个调用方 |
| `file_chain.py` | 71 | **1** | `routes.py:13` | 锁/超时/越权/重试编排（`:26-71`）属实逻辑，只有一个入口 |
| `frames.py` | 68 | **1** | `file_cache.py:15` | 与 `file_cache` 同一职责（产出缩减线性文件），被它独占调用 → 合并候选 |
| `inspection.py` | 155 | 2 | `canvas/routes.py:23`（+测试） | `NodeTuning` 是画布节点检查的唯一实现，**保留** |
| `routes.py` | 171 | **1** | `api/routes.py:15` | 5 条路由 + 4 个投影函数，属能力入口，**保留** |
| `schemas.py` | 42 | 2 | `canvas/routes.py:24`、`routes.py:15` | 41 行 5 个模型，与 `canvas/schemas.py` 已有交叉引用 → 可并入 routes |
| `settings.py` | 17 | **1** | `routes.py:13` | `get_settings`/`update_canvas_settings`（`:12-17`）各 2 行，共用 `_payload`（`:7-9`）→ 唯一的单行辅助内联规则命中的模块 |
| `stretch.py` | 202 | 4 | `display.py:9,79`、`frames.py:8`、`siril/_dependencies.py:14` | 真正的渲染内核，跨包复用，**保留** |

结论：`preview/` 的 11 个文件中，`cache_sync`、`settings` 是纯适配（可内联），`frames` 与 `file_cache` 是同一职责被切开，`display` 的 3 个函数里 2 个是转调。`definition`/`inspection`/`routes`/`stretch` 的拆分有实质理由。**过度拆分集中在“适配 + 渲染分工”一侧，不在领域侧。**

### 4.2 纯转发 / 重导出 / 单调用方模块

| 模块 | 行数 | 生产入边 | 性质 |
|---|---|---|---|
| `nodes/_dependencies.py` | 13 | 5（`aggregate.py:3`、`collect_result.py:3`、`extract_files.py:3`、`file_source.py:3`、`folder_source.py:3`） | 纯重导出桶，15 个名字全部原样转出（`:3-13`），自身零逻辑 |
| `nodes/bundle.py` | 15 | **1**（`host/extension.py:13`） | 三行组合基类 + 一行生成（`:9-15`），真正的“基类选择”信息仅 `:9` |
| `nodes/registry.py` | 9 | 2 生产（`nodes/bundle.py:6`、`scripts/node_locales.py:12`） | 仅顺序元组 |
| `host/events.py` | 8 | **1**（`host/extension.py:20`） | 单函数，`:6` 一行赋值 |
| `workflow/execution/routes.py` | 95 | **1**（`workflow/canvas/routes.py:21`） | 有实质映射表（`:19-29`）与错误回退表（`:68-76`），不是转发；但注册路径单一 |
| `workflow/execution/service.py` | 118 | **1**（`execution/routes.py:16`） | 实逻辑，仅一个调用方 |
| `workflow/execution/schemas.py` | 36 | 2（`execution/routes.py:15`、`execution/service.py:12`） | 宿主 job 契约，合理 |
| `workflow/canvas/service.py` | 86 | **1**（`canvas/routes.py:26`） | 实逻辑（票据/超时/幂等） |
| `workflow/canvas/workflows.py` | 43 | **1**（`canvas/routes.py:27`） | 两个校验函数（`:10-43`），可并入 routes 或 schemas |
| `workflow/preview/settings.py` | 17 | **1** | 见 4.1 |
| `workflow/preview/cache_sync.py` | 30 | **1** | 见 4.1 |
| `api/errors.py` | 18 | **1**（`api/routes.py:9`） | 错误信封唯一归属地，虽单入边但语义独立，**建议保留** |
| `host/node_diagnostics.py` | 41 | **1**（`node_definition.py:218` 内联导入） | 宿主上下文读取，保留（被内联导入使用） |
| `host/canvas_bridge.py` | 51 | **1**（`canvas/routes.py:17`） | 传输层，保留 |
| `host/queue.py` | 52 | **1**（`execution/routes.py:13`） | 宿主 HTTP 客户端，保留 |

另外 7 个仅含 docstring 的 `__init__.py`（`workflow`、`workflow/canvas`、`workflow/execution`、`workflow/preview`、`nodes`、`host`、`api`）无任何导出，属结构性空壳。

### 4.3 `nodes/_dependencies.py`、`nodes/bundle.py` 是否包装层

- `_dependencies.py`：**是**。13 行、0 逻辑、15 个符号全部重导出，且跨越三个包（`host`、`workflow.execution`、`workflow`）。它让 5 个节点文件只需一条 import，但也把 `nodes → host` 的反向依赖固定在包级（`_dependencies.py:3`）。
- `bundle.py`：**是，但极轻**。唯一实质信息是 `_CoreNode(ScientificNode, io.ComfyNode)`（`bundle.py:9`）与 `load(base=_CoreNode)`（`:15`）。与 `registry.py`（9 行）合并后仍只有 ~20 行，没有独立存在理由。

### 4.4 双轨 `node_definition.py` 是否仍存在

**存在，且是两套同名不同类型：**

- `workflow/node_definition.py:81` `NodeDefinition`：声明式 V3 适配器，字段 `inputs/parameters/extra_inputs/outputs/preview/backend/receipt_key/format_failure`（`:90-106`），由 `load(base)` 统一生成 `io.Schema`（`:199-212`）并统一 `execute` 包装（`:214-276`）。
- `src/astrophoto_software/siril/node_definition.py:7` `NodeDefinition`：目录元数据行 `command/node_id/locale/load/catalogue_overrides`，`describe()`（`:15-19`）供 `commands.py:163` 的目录接口使用。
- 两者并用于同一批 Siril 节点文件：`siril/nodes/autostretch.py:117`（workflow 版，用于 2 个节点）与 `siril/nodes/auto_ghs.py:88`（siril 版，用于其余 62 个）。siril 版节点的 `load_node()` 各自手写 `io.Schema`（如 `auto_ghs.py:86-108`），既不经过 `Port`/`Input`/`Output`，也不得到执行日志、`format_failure`、`receipt_key` 的统包装。
- 差异后果（事实）：workflow 版节点的执行会记录 `node.execute` 事件并做 `AstroPhoto/<code>` 消息前缀（`workflow/node_definition.py:235-276`）；siril 版节点的 `execute` 由各文件自行实现，无该统一日志层（例：`auto_ghs.py:110-120`）。

**判断（推断）**：双轨不是简单的重复声明，而是“新声明式适配器只迁移了 2 个节点，其余 62 个仍是手写 Schema + 手写 execute”，是迁移未完成的中间状态。

### 4.5 `workflow/execution/artifacts.py` 的未使用契约

- 事实：`artifacts.py:24-43` 专门处理 `astrophoto_output`（uuid 列表）与 `astrophoto_artifacts`（含 `cleanup_pending` 的对象列表）两种媒体类型；`src/` 内**没有任何生产者**（grep 全仓仅命中 `artifacts.py` 自身与测试 `tests/integration/test_workflow_execution_api.py`、`tests/mcp/domains/workflow/test_workflow_tools.py`）。
- 实际产出：`siril/nodes/autostretch.py:139-141` 的 `astrophoto_node_result`、core 节点的 `astrophoto_paths`（`nodes/aggregate.py:45`、`nodes/extract_files.py:47`、`siril/node.py:28`）、`nodes/collect_result.py:22` 的 `astrophoto_import_task`。
- 后果：`/workflow/status` 的 `outputs` 只会包含普通 `images` 类媒体（`artifacts.py:45-55`），`astrophoto_node_result` 不被投影成 artifact；`execution/service.py:105-114` 的 `output_id` 分支（已登记输出）在真实 run 中不可达。

### 4.6 `workflow/results.py` 的死书签

- 事实：`_Publication`（`results.py:21-28`，4 个字段 storage/path/revision/provenance）在 `:91-92` 写入 `prompt.publications`，全仓仅 `:52` 的 `clear()` 读取该字典，**没有任何按 id 反查 path 的实现**；`FormalResult.id` 只被当作节点第 2 个输出（`autostretch.py:136` `result`）传下游。
- 事实：下游唯一消费者 `nodes/collect_result.py:20` 把该值当 `source` 交给 `host/node_import.import_source` → `resolve_import_source`（`execution/inputs.py:62-85`）按“asset id 或路径”解析，而 `FormalResult.id` 既不是 `FormalOutput` 主键（真实登记主键是 `run_id`，见 `siril/processing.py:474`），也不是路径。
- 推断：`publish_formal_result` 的返回值目前不可解析；`_Publication` 是给“按 id 取路径”准备的未完成设计，当前唯一有效副作用是 `leases` 保活。

### 4.7 MCP 客户端与 workflow/canvas、workflow/execution 的重复程度

| 契约点 | 宿主实现 | MCP 客户端实现 | 重复性质 |
|---|---|---|---|
| Canvas 信封 | `canvas/schemas.py:36-42` `CanvasEnvelope` | `mcp/api/canvas.py:47-53` 组同样的 `{session_id, command_id, payload}` | 协议两端各自编码，属必要边界 |
| Canvas 回执 | `canvas/schemas.py:44-48` `CanvasReceipt` + `canvas/routes.py:83` | `mcp/api/canvas.py:22-26` `CommandReceipt` + `:85-94` `validate_receipt` | 同一份规则两处实现（状态枚举、rejected 必须有 error、session UUID 规范化） |
| workflow_run 回执 | `execution/service.py:15-26` `_workflow_receipt` | `mcp/api/workflow.py:12-22` `validate_run_receipt` | **近乎逐条重复**（`:16-24` 与 `:16-22` 的 5 条断言一致） |
| job 状态 | `execution/schemas.py:22-32` `NativeJob` | `mcp/api/workflow.py:39-43` `JobStatus` | 字段子集重复 |
| artifact | `execution/artifacts.py:16-55` `task_artifacts`（并校验 `artifact_id = task:index`） | `mcp/api/workflow.py:28-36` `Artifact`、`:89-93` 再校验 `artifact_id == f"{task}:{index}"` | 同一索引规则两处实现 |
| 取消回执 | `execution/schemas.py:35-36` | `mcp/api/workflow.py:46-49` | 重复 |
| 命令票据 | `canvas/service.py:25-86` `CanvasBroker`（ticket/幂等/超时） | `mcp/api/canvas.py:43-145` `CanvasClient`（会话选择/轮询） | **不重复**：职责不同（服务端票据 vs 客户端选会话） |

**判断**：`workflow/canvas` 与 MCP `canvas.py`、`workflow/execution` 与 MCP `workflow.py` **不存在行为实现重复**，但存在 3 份并行的线上契约编码（宿主 schema / 宿主 service 校验 / MCP 响应模型）。`_workflow_receipt` 与 `validate_run_receipt` 是唯一可以确认为“同一规则写了两遍”的一对。

---

## 五、建议（合并 / 保留）

以下按“风险低→高”排序，未执行任何改动。

### 建议 1：删除未使用契约与死书签（低风险，纯删）

- `workflow/execution/artifacts.py:24-43` 的 `astrophoto_output` / `astrophoto_artifacts` 分支：若无下线产出节点计划，删除并同步 `tests/integration/test_workflow_execution_api.py` 的合成输入；若属待实现契约，则在 Feature 记录写明承接项。
- `workflow/results.py:21-28` `_Publication` 与 `:34` `publications`、`:52`、`:91-92`：只保留 `leases`，`FormalResult` 改由调用方传入可解析 id（或直接返回 `version`）。并行处理 `autostretch.py:136` 的第 2 输出语义。

### 建议 2：合并 `preview/` 的纯适配与同职责拆分（低风险）

- `preview/settings.py`（17）→ 并入 `preview/routes.py`（`get_preview_settings`/`set_preview_settings` 各 2 行，`:123-129` 是唯一调用点）。
- `preview/cache_sync.py`（30）→ 并入 `preview/routes.py`，保留 `OpenTabs` 模型（可迁 `preview/schemas.py`）。`canvas/routes.py:22,142,160` 改直调用。
- `preview/frames.py`（68）→ 并入 `preview/file_cache.py`（唯一调用方，同一“产出缩减线性文件”职责）。
- `preview/display.py`（124）→ 与 `preview/stretch.py` 合并或至少把 `render_source`/`render_cached`（`:40-62`）内联到调用点；`render_view` 保留。
- `preview/schemas.py`（42）→ 可并入 `preview/routes.py`；但注意 `canvas/routes.py:24` 与 `preview/routes.py:15` 两处引用需同步。
- 合并后 `preview/` 从 11 个实现文件降到 6（`definition`/`file_cache`/`inspection`/`routes`/`stretch`/`file_chain` 合并入 routes 或保留），总行数不变，跳转减少。

### 建议 3：去掉 `nodes/` 的转发壳（低风险）

- 删 `nodes/_dependencies.py`，5 个节点文件直接 `from ..workflow.node_definition import ...`。副作用是 `nodes → host` 的依赖从 1 处分散到 `collect_result.py`（1 处），反而更清晰。
- `nodes/registry.py`（9）与 `nodes/bundle.py`（15）合并为单个 `nodes/bundle.py`（顺序元组 + `_CoreNode` + `node_types()`）。
- `nodes/aggregate.py:26` `_hidden`、`nodes/extract_files.py:23-26` `_hidden` 是同样的两行函数，可合并到一处（若保留 `_dependencies` 则放到那里，否则放到 `bundle`/`scientific_node`）。

### 建议 4：把 host 的业务逻辑归位（中风险，需确认契约）

- `host/node_import.py` 整体迁到 `assets/imports/`（新 `node_sources.py` 或 service 方法），`nodes/collect_result.py` 改调 `storage.imports.*`；`_Settings` 校验与错误文案随业务走。这样 `nodes → host` 反向依赖消失。
- `host/integration.py` `ExtensionLifecycle` 的 settings 读写（`:60-71`）属 `storage/config` 职责，宿主只保留目录与 start/stop 调度。
- `host/compatibility.py:71-84` 的 Siril 状态解释改为由 bundle 暴露 `compatibility()`（`ProcessingBundle` 协议 `host/bundles.py:33-44` 已有扩展点），host 只汇总。
- `host/queue.py` 保留（宿主 I/O），但把 `/api/jobs/*`、`/view` 的 404 语义（`:38-43`）写成契约注释，避免被误读为业务判断。

### 建议 5：收紧 `api/dispatch.py` 的域知识（中风险）

- `_configuration_fields`（`:45-77`）与 `dispatch_json` 的 group 分支（`:391-413`）建议移到各域 `RouteSpec` 的声明里（如新增 `spec.log_fields(call)` 回调），让 api 只做调用与信封。
- 私有镜像鉴权（`api/routes.py:124-130`）与 `api/security.py` 的策略表合并为一条策略（如 `"private"`），消除两套鉴权表达。
- `spec.action(service, runtime, request, payload)`（`:425`）建议统一为 `native` 专用签名表（例如单独 `NativeRouteSpec`），避免 4 变参 handler。

### 建议 6：修正注册方向与双向依赖（中风险）

- `execution/routes.py` 改由 `api/routes.py` 直接注册（`api/routes.py:70` 之后追加），而不是 `canvas/routes.py:267`；否则 execution 能力依附 canvas 生命周期。
- `host → workflow` 的 3 处导入（`host/bootstrap.py:22`、`host/node_import.py:7`、`host/extension.py:16`）与 `workflow → host` 的 4 处（`canvas/routes.py:17-18`、`execution/routes.py:13`、`node_definition.py:218`）应单向化：建议把 `CanvasBridge`/`HostQueue`/`workflow_files`/`node_diagnostics` 视为“宿主能力接口”，在 `host/` 内定义 Protocol，`workflow/` 只依赖 Protocol（`host/bundles.py:26-44` 已有类似先例）。
- `system/status.py:6` 对 `host.compatibility` 的依赖应反转：`compatibility` 的输入（版本号、software 状态）作为参数/协议传入。

### 建议 7：收敛双轨节点声明（中高风险，需分批）

- 短期：在 `siril/node_definition.py` 增加 `declaration` 引用，让 `describe()` 直接从 `workflow` 版 `NodeDefinition` 派生（`registry.py:73-84` 的 `_registered_declaration` 已是这种模式的雏形），消除“同节点两份元数据”的漂移风险。
- 中期：把 62 个手写 `load_node` 迁到 `workflow/node_definition.NodeDefinition`，从 `autostretch`（`:117`）模式复制；迁移期间两套入口并存，但不应新增第三套。
- 注意：`siril/registry.py:87` 的元组同时混有 `_registered_declaration(...)` 与直接 `DEFINITION` 两种条目，说明迁移已半自动化，可作为分批迁移的起点。

### 建议 8：保留（不建议合并）

- `workflow/canvas/service.py` 与 `host/canvas_bridge.py`：票据与传输分离清晰，合并会把超时/幂等与 WS 生命周期耦合。
- `workflow/preview/inspection.py`、`preview/routes.py`、`workflow/node_definition.py`、`workflow/execution/inputs.py`、`api/contract.py`、`api/security.py`、`host/scientific_node.py`、`host/bundles.py`：均为职责明确的实逻辑模块。
- `api/errors.py` 虽然只有一个入边，但它是错误信封的唯一归属地，合并进 `dispatch.py` 会让 dispatch 更大（498 行已偏大）。
- MCP 客户端（`mcp/api/canvas.py`、`mcp/api/workflow.py`）与宿主实现：跨进程边界各自校验是必要重复；唯一建议是把 workflow run 回执规则收敛为一份可共享的“线协议常量/模型”并在两端引用，而不是两份 if 链（`execution/service.py:16-24` 与 `mcp/api/workflow.py:16-22`）。

---

## 附：统计汇总

- `workflow/`：27 文件 / 2640 行；其中 `__init__` 1、canvas 462、execution 686、preview 1052（11 个实现文件 + `__init__`）、顶层 439（`node_definition.py` 343 + `results.py` 96）。
- `nodes/`：9 文件 / 290 行。
- `host/`：15 文件 / 1147 行。
- `api/`：6 文件 / 929 行；`app.py` 85 行。
- 生产入边 ≤1 的文件（本报告范围内）：`canvas/service`、`canvas/workflows`、`execution/routes`、`execution/service`、`preview/cache_sync`、`preview/file_cache`、`preview/file_chain`、`preview/frames`、`preview/routes`、`preview/settings`、`nodes/bundle`、`host/events`、`host/node_diagnostics`、`host/queue`、`host/canvas_bridge`、`host/integration`、`host/native_dialog`、`host/workflow_files`、`api/errors`。
