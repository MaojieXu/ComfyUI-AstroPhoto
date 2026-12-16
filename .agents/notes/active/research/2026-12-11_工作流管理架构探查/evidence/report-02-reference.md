# 报告 02：参考项目如何处理 ComfyUI Workflow

- 关联需求：R2（参考项目能力边界）、R4（机制必要性）、R5（工具数量）、R6（四类边界）。
- 方法：只读源码审计，所有结论附 `reference/...` 路径与行号。凡未在源码中找到实现的能力，一律记为「未提供」。
- 标注约定：**【事实】**＝源码可直接验证；**【推断】**＝由源码结构推出、未运行验证；**【建议】**＝面向 AstroPhoto 的设计建议。

---

## 0. 结论摘要

| 问题 | comfy-mcp | comfy-cli | ComfyUI 前端 |
|---|---|---|---|
| 工具/命令总数 | 42 个 MCP 工具（`reference/comfy-mcp/README.md:99`、`src/comfy_mcp/server.py` 中 42 处 `@mcp.tool(`） | `comfy workflow` 下 26 个子命令 + `fragment` 分组 5 个 | 无 MCP；浏览器内能力 |
| 其中 workflow 直接相关 | 7 个（读取/校验/槽位/改值/扇出/依赖/执行） | 26 个全部 | 画布打开、保存、执行、转换 |
| 是否直读 workflow 文件 | **否**。只把路径透传给 comfy-cli；自己解析 0 行 workflow JSON | **是**。结构化编辑命令直接读写文件 | **否**。只经浏览器 File API 与 `/userdata` HTTP |
| 是否依赖运行中的 ComfyUI | 依赖（几乎所有工具） | 部分依赖（`slots`/`validate`/`run` 需 `/object_info`；`notes`/`add-node` 的部分路径不需要） | 完全依赖（自身就是客户端） |
| 节点级细粒度编辑 | **无**。只做「槽位（slot）」级参数改写 | **有**。15 个结构化编辑子命令 | 画布交互 |
| JSON Patch / Schema 校验 | **无**，纯透传 | 有「领域操作（op）」模型，**不是** JSON Patch；`schemas/workflow.json` 校验的是 CLI **输出信封**，不是输入 workflow | zod 校验输入 workflow（`workflowSchema.ts`） |

一句话：【事实】参考项目的分工是**comfy-mcp 零业务、comfy-cli 全业务、前端只管画布**。comfy-mcp 的 `AGENTS.md:1-30` 把这条写成硬性规则（"thin wrapper only"、"No HTTP client"）。

---

## 1. Agent 如何发现与读取 Workflow

### 1.1 comfy-mcp：只传路径，不读内容

【事实】`run_workflow` 的签名就是 `workflow_path: str`，实现体只做三件事：入参卫生检查、`argv` 保护、shell 出 `comfy run --workflow <path> --wait`。

- `reference/comfy-mcp/src/comfy_mcp/server.py:4352-4362`（装饰器与签名）
- `reference/comfy-mcp/src/comfy_mcp/server.py:4373`（docstring：`accepts an API-format or UI-export file`）
- `reference/comfy-mcp/src/comfy_mcp/server.py:4413`（`argv._guard_workflow_path(workflow_path)`）
- `reference/comfy-mcp/src/comfy_mcp/server.py:4480-4492`（`_run_comfy_streaming("run", "--workflow", workflow_path, "--wait", ...)`）

【事实】comfy-mcp 全仓只有两处 `urllib` 引用，且都是 `urlparse`（用于凭据脱敏），**不存在 HTTP 客户端**：`src/comfy_mcp/server.py:87`、`src/comfy_mcp/target.py:28`。规则写在 `reference/comfy-mcp/AGENTS.md:30-35`："**No HTTP client.** This server never talks to ComfyUI ... over HTTP directly"。

【事实】路径规则由调用者提供，**comfy-mcp 不定义任何 workflow 目录**。唯一的路径约定是：`fetch_template` 会把模板写到调用者给的 `out_path`，把绝对路径回传（`README.md:1129`），`run_workflow` 再吃这个路径。参数命名规则在 `instructions.py:167-180` 有明确约定："input workflow files use `workflow_path` ... No tool takes a bare `path` or `workflow` argument."

### 1.2 comfy-cli：两条互不相同的读取通道

【事实】同一套 `comfy workflow` 子命令，读文件与读服务端是**两个不同的实现族**：

| 通道 | 子命令 | 实现证据 |
|---|---|---|
| 磁盘文件（裸路径） | `slots` `set-slot` `vary` `notes` `print` `add-node` `set-widget` `set-node-field` `connect` `disconnect` `delete-node` `delete-nodes` `clear` `reset-doc` `ls-nodes` `capture` `apply` `foreach` `define-subgraph` `insert-workflow` | `reference/comfy-cli/comfy_cli/command/workflow.py:58-90`（`_load_workflow_or_fail` 直接 `json.loads(p.read_text())`）；`workflow_edit.py:340-345` 同样先 `_load_workflow_or_fail` |
| 服务端 userdata（workflow id） | `list` `get` `save` `delete` | `workflow.py:1192-1230`（`GET /userdata?dir=workflows`）、`1257-1275`（`GET /userdata/workflows/<key>`）、`1327-1390`（`POST /userdata/workflows/<key>?overwrite=true`）、`1404-1420`（`DELETE`） |

【事实】userdata 通道的路径前缀是硬编码常量 `_WORKFLOWS_DIR = "workflows"`（`workflow.py:827`），端点组装见 `_userdata_file_url`（`workflow.py:1061-1072`，整段相对路径 percent-encode 成单段，与前端行为对齐）。路径安全靠 `_reject_unsafe_workflow_key`（`workflow.py:944-971`：拒绝绝对路径、`~`、`\`、`..`、空段）。

【事实】模板（gallery）是第三条来源：`comfy templates fetch <name> --out <path>` 把远端模板落成文件，再由 `run_workflow` 读；comfy-mcp 侧封装为 `fetch_template`（`server.py:11631`）。

### 1.3 ComfyUI 前端：只认 `/userdata` 与浏览器 File API

【事实】保存的 workflow 存在后端 userdata 的 `workflows/` 前缀下，`ComfyWorkflow.basePath = 'workflows/'`（`reference/ComfyUI_frontend/src/platform/workflow/management/stores/comfyWorkflow.ts:301`）；读写走 `UserFile.load/save`（`src/stores/userFileStore.ts:103-160`），底层是 `api.getUserData` / `api.storeUserData`（`src/scripts/api.ts:1716`、`1727`）。

【事实】浏览器**不能**按绝对路径读盘。打开本地文件只能靠拖放/文件输入：`src/scripts/app.ts:632-702`（`document` 上的 `drop` 监听，`handleFile(file, 'file_drop', ...)`）。打开后统一进 `app.loadGraphData`（`workflowService.ts:451-457、495、568、1088`）。

【事实】节点定义来源是服务端 `/object_info`：`src/scripts/api.ts:1291-1305`（`getNodeDefs` 预取 `/object_info`），`src/scripts/app.ts:2722`（失败上报）。

---

## 2. 创建与修改：细粒度编辑还是直接改 JSON

### 2.1 comfy-mcp：**没有**节点级编辑工具

【事实】与「建图/改图」相关的工具只有 4 个，且全部是**参数槽位级**或**校验**：

| 工具 | 行为 | 证据 |
|---|---|---|
| `list_workflow_slots` | 列可改参数（`addr` + 当前值） | `server.py:14166-14180`，包 `comfy workflow slots` |
| `list_workflow_notes` | 读 Note/MarkdownNote 文本 | `server.py:14230-14250`，包 `comfy workflow notes` |
| `set_workflow_slot` | 写一个或多个 `ADDR=VALUE`，默认 `--stdout` 不落盘 | `server.py:14316-14330`，包 `comfy workflow set-slot` |
| `vary_workflow` | 把槽位取值列表做笛卡尔扇出 | `server.py:14416-14430`，包 `comfy workflow vary` |
| `validate_workflow` | 预检 | `server.py:13976-14000`，包 `comfy validate` |

【事实】没有 `add_node` / `connect` / `set_widget` / `delete_node` 之类的 MCP 工具，尽管 comfy-cli **有**这些命令（见 2.2）。comfy-mcp 明确把「手写 workflow」交给 Agent 自己产出 JSON 文件：`instructions.py:59-66`（"Hand-writing a workflow (no template fits): write API format with a plain-language `_meta.title` on EVERY node"），随后要求 `validate_workflow`。

【事实】**没有 JSON Patch，也没有输入侧 schema 校验。** comfy-mcp 自身对 workflow 内容零解析（`tests/test_workflow.py:48-58` 的注释直接写明 "this repo parses no workflow JSON of its own"）。仅做 argv 层卫生：`argv._guard_workflow_path`（大小、NUL、前导 `-`）、`argv._reject_option_like`、`params._reject_non_json_array_slot`（`tests/test_workflow.py:36-60、615-660`）。

### 2.2 comfy-cli：**有**15 个结构化节点编辑子命令

【事实】编辑原语挂载在 `comfy workflow` 下（`workflow.py:3360-3398`），实现体在 `workflow_edit.py`：

| 子命令 | 作用 | 证据 |
|---|---|---|
| `define-subgraph` | 建子图定义 | `workflow.py:3364-3367` → `workflow_edit.py:279` |
| `insert-workflow` | 整图插入 | `workflow.py:3368-3370` → `workflow_edit.py:312` |
| `add-node` | 按 `class_type` 建节点（校验 class_type、拒绝 deprecated、支持 `Note`/`MarkdownNote` 的 `--text`） | `workflow_edit.py:340-452` |
| `connect` / `disconnect` | 连线/断线 | `workflow_edit.py:569-606`、`608-642` |
| `set-widget` | 按**名字**设 widget 值 | `workflow_edit.py:455-504` |
| `set-node-field` | 改 title/mode/flags | `workflow_edit.py:506-567` |
| `delete-node` / `delete-nodes` | 删节点（后者要求全有或全无） | `workflow_edit.py:644-758` |
| `clear` / `reset-doc` | 清空/重置（后者需 `--confirm`） | `workflow_edit.py:807-890` |
| `ls-nodes` | 列节点（含子图内部行） | `workflow_edit.py:1042-1152` |
| `capture` / `apply` / `foreach` | 抽成配方、批量套用、按参数集扇出 | `workflow_edit.py:1154-1618` |

【事实】编辑不是 JSON Patch，而是**领域操作（op）模型**：每个原语返回 `(workflow, op)`，`op` 是可重放的自我描述对象，写文件与发 op 同源。证据：`reference/comfy-cli/comfy_cli/workflow_ops.py:1-60`（模块级设计说明）、`workflow_edit.py:162-203`（`_finish` 同时原子写盘与 emit `op`）。

【事实】`apply` 确实接受 JSON 形式的 ops 文件（`workflow_edit.py:1238-1300`，读取 `--ops <file>`），这是最接近「patch」的能力，但格式是本项目自定义的 op 词汇表，不是 RFC 6902。

【事实】`schemas/workflow.json` **不是**输入 workflow 的 schema：标题为 `"comfy workflow *"`，描述为 `"Output shape for workflow editing commands"`（`reference/comfy-cli/comfy_cli/schemas/workflow.json:1-5`）。输入侧校验靠 CQL `Graph`（由 `/object_info` 构建）在编辑时逐字段检查，失败抛 `FatalFindingError` 并映射为 `unknown_enum_value`/`below_min`/`above_max` 等错误码（`workflow_edit.py:60-125`）。

【事实】格式前置校验只做「是不是前端格式」的启发式判断：`_is_frontend_format` 仅检查 `data["nodes"]` 是 list（`workflow.py:53-56`），失败报 `workflow_not_frontend_format`（`workflow.py:79-90`）。

---

## 3. 是否直接读写磁盘 / 是否依赖运行中的服务

| 主体 | 直读磁盘 | 直写磁盘 | 依赖运行中的 ComfyUI | 依赖浏览器/前端页面 |
|---|---|---|---|---|
| comfy-mcp | 否（只读输出文件与缩略图：`server.py:7800-7900`、`_preview_image_path`） | 否（`fetch_template` 写文件是 comfy-cli 写的，`server.py:11631`；`emit_partner_workflow` 也是） | **是**。`run_workflow`/`job`/`validate` 都要引擎连到服务 | 否 |
| comfy-cli | **是**（`workflow.py:58-90`） | **是**（`_atomic_write_text`：tmp + `os.replace`，`workflow.py:148-166`） | 视子命令：`slots`/`set-slot`/`vary`/`validate`/`run` 需 `/object_info`（`workflow.py:92-147`、`workflow.py:2890`）；`notes` 完全离线（`workflow.py:682-690` docstring "offline, read-only"） | 否 |
| 前端 | 否 | 否（写的是远端 userdata） | **是**（自身是客户端） | — |

【事实】comfy-cli 的离线降级有明确出口：`_get_graph` 支持 `--input <object_info.json>` 走离线目录（`workflow.py:104-108`），并在实时拉取失败时回退到上次缓存并打 `object_info_stale` 警告（`workflow.py:250-257`）。

【事实】`workflow list/get/save/delete` **必须**有服务在跑，否则统一映射为 `server_not_running` + 提示 `comfy launch`（`workflow.py:1004-1059`）。

【推断】这条差异值得注意：**「读文件」不需要服务，「管理已保存的 workflow」需要服务**。因为后者的存储介质就是 ComfyUI 的 userdata 目录，通过 HTTP 暴露。

---

## 4. 支持哪些 Workflow JSON 形式，转换发生在哪

### 4.1 两种格式的定义与判别

【事实】comfy-cli 对两种格式有显式判别函数：

- 前端格式（litegraph dump）：`nodes` 是 **list**、有 `links`。判别见 `workflow.py:53-56`；更严格版本 `is_ui_workflow` 要求 `nodes` 与 `links` 都是 list（`reference/comfy-cli/comfy_cli/command/run/loader.py:50-56`）。
- API prompt 格式：`{node_id: {class_type, inputs, _meta}}`。判别见 `_classify_api_workflow`（`loader.py:79-94`：至少一个 value 含 `class_type` 才算 ok；空 dict → `empty`；否则 `invalid`）。

【事实】前端侧 zod 判别同样两条：`zComfyWorkflow`（`reference/ComfyUI_frontend/src/platform/workflow/validation/schemas/workflowSchema.ts:422`）与 `zComfyApiWorkflow = z.record(zNodeId, zNodeData)`（同文件 `:764-771`），入口 `validateComfyWorkflow` 按 `version` 字段分派（`:726-757`）。

### 4.2 转换在哪里发生（三处，各自独立实现）

| 转换器 | 位置 | 何时调用 | 依赖 |
|---|---|---|---|
| **前端 TS `graphToPrompt`** | `reference/ComfyUI_frontend/src/utils/executionUtil.ts:59-...` | ① 排队执行：`app.ts:1697-1702`（`app.graphToPrompt`）→ `app.ts:1865`；② 导出：`workflowService.ts:309-325` | 画布内存图 |
| **comfy-cli Python 移植版** | `reference/comfy-cli/comfy_cli/workflow_to_api.py:1-20`（3322 行，自述是 `comfyui-workflow-to-api-converter-endpoint` 的 Python 端口） | `comfy run`：`command/run/__init__.py:277-300`；`comfy validate`：`workflow.py:1384` | **必须** `/object_info`（`preflight.py:69-100`） |
| **前端 `Export (API)`** | 同上 TS 实现，取 `p['output']`（`workflowService.ts:320-323`） | 用户手动导出 | — |

【事实】comfy-cli 完全不复用前端的 JS 转换器，而是自带一份 Python 实现，原因写在 `workflow_to_api.py:11-19`：需要脱离 ComfyUI 进程、只靠 `/object_info` 就能转换。它处理的关键语义包括：UI-only 节点集合（`_UI_ONLY_NODE_TYPES = {Note, MarkdownNote, PrimitiveNode, GetNode, SetNode, Reroute}`，`workflow_to_api.py:66`）、mute/bypass 模式（`_MODE_MUTED = 2`、`_MODE_BYPASS = 4`，`:58-60`）、子图展开（`_SUBGRAPH_INPUT_NODE_ID = -10`、`_SUBGRAPH_OUTPUT_NODE_ID = -20`，`:70-72`）、种子后置控制值剥离（`_CONTROL_AFTER_GENERATE_VALUES`，`:95`）。

【事实】UI 格式执行时**同时**把整张画布塞进 `extra_data.extra_pnginfo.workflow`，这是产物 PNG 能拖回画布的原因：`loader.py:57-77`（`ui_workflow_extra_data`）。

---

## 5. 提交执行与结果获取

### 5.1 提交

【事实】本地提交路径是**裸 `urllib` POST**（不是 comfy_client 抽象）：

- `reference/comfy-cli/comfy_cli/command/run/execution.py:263-289`：`data = {"prompt": self.workflow, "client_id": self.client_id}`，附 `extra_data.comfy_usage_source`，`req = Request(f"http://{host}:{port}/prompt", ...)`。
- 云端走抽象客户端：`reference/comfy-cli/comfy_cli/comfy_client.py:401-467`（`submit_prompt`），payload 结构见 `:430-451`，返回 `SubmitResult(prompt_id, number, node_errors)`（`:462-467`）。

【事实】前端提交结构与 comfy-cli 一致但不完全相同：`api.ts:1319-1368`（`queuePrompt`，`body = {client_id, prompt, partial_execution_targets?, extra_data:{..., extra_pnginfo:{workflow}}}`），`POST /prompt` 在 `:1350`。

### 5.2 结果与状态

| 通道 | 用途 | 证据 |
|---|---|---|
| `GET /history/<prompt_id>` | 单任务终态 + outputs | `comfy_client.py:472-490`（404 视为「尚未写入」，是瞬时态） |
| `GET /queue` + `GET /history` 合并 | 任务列表 | `command/jobs.py:585-655`（`_gather_jobs`，`/queue` 拆 `queue_running`/`queue_pending`） |
| `WS /ws?clientId=<id>` | 实时进度 | `command/run/execution.py:237-258`（URL 组装）、`:365-...`（`watch_execution` 逐帧解析） |
| 轮询 fallback | 不支持 ws 的环境 | 前端 `api.ts:907-920`（`_pollQueue` 每秒 `GET /prompt`） |

【事实】WebSocket **不是广播**，必须用提交时的同一个 `clientId` 才收得到事件——`command/jobs.py:1-29` 模块 docstring 明确写这一点，且 `jobs watch` 会重新附加提交者的 `client_id`。comfy-cli 因此禁止借用别人的 clientId 开 ws（`execution.py:239-246`、`command/run/__init__.py:832-849`）。

### 5.3 输出定位与错误回传

【事实】输出定位有两级：history 记录里的 `outputs` 映射（按 node_id 分组，`comfy_client.py:678-700` 有扁平化函数），以及 `comfy download <prompt_id> -o <dir>` 把文件拉到本地（comfy-mcp `fetch_outputs` 封装它，`server.py:7821-7870`）。comfy-mcp 还额外支持 `url_only=True` 与 `inline_images=True`（同处 docstring）。

【事实】错误回传是分层的、带结构化字段：

- HTTP 400 + `node_errors` → `prompt_rejected`，携带逐节点列表 `_node_errors_to_list`：`execution.py:303-330`、`loader.py:17-45`。
- 200 但带 `node_errors` → 作为 warning 存下，不判失败：`execution.py:352-360`。
- 运行中崩溃 → `job(action="error")` 归一化 `error_code`/`exception_type`/`node_id`/`traceback_tail`：`server.py:7214-7245`（docstring）。
- 落盘诊断日志（可选、仅本地、默认关）：`reference/comfy-mcp/src/comfy_mcp/failure_log.py:1-60`（`COMFY_MCP_DEBUG_LOG`，JSONL 轮转，目录 0700/文件 0600）。

---

## 6. 锁、会话、修订号、版本控制、幂等、状态同步

| 机制 | 是否存在 | 解决什么 | 证据 |
|---|---|---|---|
| workflow 文件级锁 | **无** | — | `workflow.py:148-166` 只有 tmp+rename；全仓 `workflow*.py` 无 `flock`/lockfile（grep 结果仅命中不相关的 `threading.Lock`） |
| 原子写 | **有** | SIGINT 半写文件 | `workflow.py:148-166` |
| 修订号（revision） | **半有**：`--base-version` 是**调用者传入**的整数，回执里报 `version = base_version + 1` | 给上层 merge 消费方一个因果戳 | `workflow_edit.py:180-200`（`version` 在 `:191`）；`workflow_ops.py:415-421`（`stamp = [base_version, actor]`） |
| 文件内版本字段 | **无**。workflow JSON 里不写 revision | — | `_finish` 只 `strip_internal` + `json.dumps`（`workflow_edit.py:172-174`） |
| op 幂等 | **有**。同 `op_id` 重放为 no-op；同 id 不同负载报 `op_id_reuse` | 网络/重试导致的重复应用 | `workflow_ops.py:29-30、4003-4030` |
| 因果序（LWW） | **有**。`_op_sort_key` 用 `[base_version, actor, op_id]` | 并发写同一 widget 的收敛 | `workflow_ops.py:900-904` |
| 冲突检测 | **有**，但只覆盖「顺序决策」类冲突（并发 autogrow 槽序、共享子图内部写序） | 无法收敛的残余 | `workflow_ops.py:5091` |
| 服务端 save 并发控制 | **无**。`POST /userdata/...?overwrite=true` 无条件覆盖 | — | `workflow.py:1375-1380` |
| MCP 会话状态 | **无**。stdio 单进程，无 session 存储 | — | `AGENTS.md:36-39`（"local-only, single-process"） |
| 幂等 request_id（提交侧） | **无**。`/prompt` 不接受 request_id；只有「幂等请求才重试」的通用策略 | 防重复排队 | `comfy_client.py:40`、`:364` |
| 前端未保存状态 | **有**：ChangeTracker + localStorage 草稿（V2，按 path 分键、LRU 淘汰） | 崩溃/切页丢改动 | `changeTracker.ts:335`、`persistence/stores/workflowDraftStoreV2.ts:1-8`、`management/stores/comfyWorkflow.ts` 的 `isModified`/`activeState` |
| 前端「编辑丢失」异常检测 | **有**：`lostUnsavedEdits` 判定 `isPersisted && isModified && content === originalContent`，报警并清标志 | 状态机自愈 | `core/services/workflowService.ts:335-356` |
| comfy-mcp 本地串行锁 | **有**，全为「本进程内多工具抢同一资源」：`_LIFECYCLE_LOCK`（launch/stop/restart）、`_UPDATE_LOCK`（update/install 共用 venv）、`_VERSION_CHECK_LOCK`、`_CONSUMED_CONSENT_LOCK`、登录锁 | 并发生命周期操作互斥 | `server.py:8343`、`9392`、`568`、`5334`、`4071` |

【推断】参考项目的共识是：**并发写不做强一致，做「可收敛 + 冲突上报」**。comfy-cli 的 op 模型是唯一一处严肃处理并发的地方，且它自己也承认「leaderless writer 无法收敛顺序决策」（`workflow_ops.py:44-58`）。

【推断】`--base-version` 在实践中是个**礼仪性参数**：没人从文件里读它，CLI 也不校验它，默认值为 `0`（`workflow_edit.py:44-46`）。若两个 Agent 都用默认值，LWW 退化为「按 `actor` 字符串序」。

---

## 7. 复杂度控制手段（工具数量与职责）

### 7.1 工具数量统计

| 项目 | 总数 | workflow 直接相关 | 统计口径与证据 |
|---|---|---|---|
| comfy-mcp | **42** | **7**：`run_workflow`、`validate_workflow`、`list_workflow_slots`、`list_workflow_notes`、`set_workflow_slot`、`vary_workflow`、`workflow_deps` | `README.md:99`（"42 tools"）；`server.py` 中 42 处 `^@mcp.tool(`；7 个的定义行：`4352`/`13976`/`14166`/`14230`/`14316`/`14416`/`12565` |
| comfy-cli | `comfy workflow` **26** + `fragment` **5** | 26 全部 | `command/workflow.py` 中 10 处 `@app.command`（`:195、376、471、680、717、2245、2414、2492、2763、3292`）+ `:3364-3398` 注册 15 个编辑命令 + 1 个 `check`（`:3400-3406`）；fragment 见 `command/workflow_fragments.py:362、419、472` 及另 2 处 `tracking.track_command("workflow")`（`:44、220`） |
| ComfyUI 前端 | 0（非 MCP） | — | — |

### 7.2 具体控制手段

【事实】**① 用架构规则替代功能。** comfy-mcp 不给 Agent 建图能力，而是把「建图」降级为「Agent 写 JSON 文件 + `validate_workflow` 预检」：`instructions.py:59-66`。同时把门槛迁到**校验**上而不是**编辑器**上，且明确列出校验的盲区：`server.py:13990-14005`（缺必填输入、`COMFY_DYNAMICCOMBO_V3` 子输入、过老 UI 导出的零节点校验、无显存估算）。

【事实】**② 用握手文档替代工具说明。** 267 行 `INSTRUCTIONS` 常量覆盖全部规范流程，客户端连接时一次性下发：`instructions.py:1-267`；装配点是 `MCPServer(..., instructions=...)`（`instructions.py:5-8` 说明）。文档还主动约束「不要猜参数名」（`:167-180`）。

【事实】**③ 多动作合一工具。** `job(action=...)` 吞掉原 6 个工具（`README.md:1088`），`nodes(action=...)` 吞掉原 8 个（`README.md:1130`），`download(action=...)` 吞掉 3 个（`README.md:1149`）。不用的参数**拒绝而非忽略**（`server.py:7262-7290`，错误文案见 `:7271`）。

【事实】**④ 单工具职责按「引擎子命令」切，而非按「用户意图」切。** 每个工具 = 一条 `comfy` 命令（或少量命令的组合），并在 docstring 里点名对应 argv：`README.md:1085-1149` 的表格第二列就是 argv 映射。

【事实】**⑤ 信封（envelope/1）统一返回。** 所有工具解析同一套结构化输出，错误码来自 comfy-cli 自有词表，不在 MCP 侧重造：`AGENTS.md:14-20`、`error_codes.py:912`。

【事实】**⑥ 前端把复杂度关在 UI 里。** 画布、撤销、未保存检测、草稿、缩略图、模式切换全在前端；对外只暴露 `/userdata` 文件语义与 `/prompt` 提交语义。

---

## 8. 可直接借鉴的设计与已知局限

### 8.1 可借鉴（5 条）

| # | 设计 | 出处 | 为什么值得借鉴 |
|---|---|---|---|
| 1 | **「Workflow 就是一个文件路径」的对外契约**：所有工具只吃 `workflow_path`，不引入 workflow id/实体/会话 | `server.py:4352`（`run_workflow(workflow_path=...)`）、`instructions.py:167-180` | 让存储层完全消失；Agent 用自己熟悉的文件工具做 CRUD，不需要额外节点 |
| 2 | **参数改动只暴露「槽位」抽象**：`addr = "<node_id>.<input_name>"`，列 + 写 + 扇出三步 | `server.py:14166/14316/14416`；`workflow.py:197/378/476` | 用 3 个 tool 覆盖 90% 的「改提示词/种子/步数」需求，避免 15 个建图工具全量上浮到 MCP |
| 3 | **把格式判别做成一个显式、单行的谓词** | `workflow.py:53-56`（`isinstance(data.get("nodes"), list)`）、`loader.py:50-56` | 两种格式的区分只需一个布尔，不需要引入类型系统或标签字段 |
| 4 | **校验前置且「无效是正常返回」** | `server.py:13976-14005`（"AN INVALID WORKFLOW IS A NORMAL RETURN, NOT AN ERROR"） | 让 Agent 能自修复；同时 docstring 逐条列盲区，避免 Agent 把 PASS 当保证 |
| 5 | **结构化编辑 = 可重放 op + 原子写**（若将来确实需要节点级编辑） | `workflow_ops.py:1-60`；`workflow_edit.py:162-203`；`workflow.py:148-166` | 单一写盘路径同时产出可审计、可重放的变更记录，避免「改文件」与「改画布」两套真相 |

补充可作为第 6 条的候选：**多动作合一的 `action` 参数 + 拒绝未使用参数**（`server.py:7262-7290`），这是把 42 个工具压住的直接原因。

### 8.2 已知局限（每条都有源码自证）

| 局限 | 说明 | 证据 |
|---|---|---|
| **并发写没有锁** | 两个进程同时 `add-node` 同一文件会丢更新（各自读到旧版、各自 tmp+rename） | `workflow.py:148-166`（无锁）、`workflow_ops.py:12-15`（"Structured-edit writers share one random range ... collisions remain possible"） |
| **ID 冲突是概率问题，不是不可能** | 位 40 标记 + 随机，作者自己写「collisions possible」 | `workflow_ops.py:12-18` |
| **`base_version` 无人校验** | 默认 0，回执 `version = base_version + 1` 是调用者自说自话 | `workflow_edit.py:44-46、191-196`；`workflow_ops.py:1399`（同批次同戳被拒） |
| **`/userdata` 保存是最后写赢** | `overwrite=true`，无 ETag/If-Match | `workflow.py:1375-1380` |
| **槽位名与值可能错配且静默** | comfy-cli 把 input 名按位置 zip 到 `widgets_values`；object_info 少报输入 → 后续全部错位。comfy-mcp 只能事后打 `pairing_suspect` 标记，改不了 | `server.py:14074-14150`（`_slot_pairing_is_broken` `:14074`、`_flag_mispaired_slots` `:14112`）；`tests/test_workflow.py:1292-1400` |
| **校验有明确盲区** | 缺必填输入、动态 combo 子输入、过老 UI 导出「校验零节点却报 valid: true」、无显存估算 | `server.py:13992-14000` |
| **没有输入侧 workflow schema** | `schemas/workflow.json` 是**输出信封** schema | `schemas/workflow.json:1-5` |
| **`run` 的 ws 流没有 per-step 事件** | comfy-mcp docstring 直说 "in practice a run is silent until it finishes" | `server.py:4381-4386` |
| **提交没有幂等键** | 重试 = 重新排队，靠 Agent 自己记 `prompt_id` | `instructions.py:20-27`（"A run that outlives a wait keeps going — poll its `prompt_id`, never re-run it"） |
| **错误定位依赖日志与状态文件** | 崩溃类错误（OOM）表现为连接中断，只能靠 `get_logs` 与 state file 事后判定 | `server.py:4400-4406`、`command/jobs.py:350-478`（`_sweep_state_tmp_files` `:350`、`_gather_local_state_files` `:372`） |

---

## 9. 面向 AstroPhoto 的判断（【建议】，非事实）

1. **不要把 comfy-mcp 当参照来实现「Workflow 管理」。** 它自己就没有管理功能：42 个工具里 workflow 相关的 7 个全是「读文件 → 校验 → 改槽位 → 跑」。它把「管理」整体让给了 Agent 的文件工具与 comfy-cli。若 AstroPhoto 追求同样的极简，需要先接受「workflow 存哪儿、叫什么名」由调用者（Agent）决定。
2. **若需要「已保存 workflow 列表」，参考实现是抄 ComfyUI 的 `/userdata`，而不是自建表。** comfy-cli（`workflow.py:1192-1420`）与前端（`userFileStore.ts:103-160`）走的是同一个端点、同一个 `workflows/` 前缀。自建业务库会造出第二份真相。
3. **节点级编辑的最小可用面是「槽位」，不是「建图」。** 若 AstroPhoto 需要 Agent 大改图，comfy-cli 的 15 个编辑命令是现成参照，但要连它的 op 模型一起抄（否则并发写会丢数据）；成本远高于槽位方案。
4. **`validate_workflow` 这类「前置校验 + 无效即正常返回 + 列出盲区」的接口契约值得直接照搬**，它把「Agent 猜错节点参数」的修复成本从「跑一次失败」降到「一次校验调用」。
5. **并发只需要处理到「不丢数据」级别。** 参考项目的共识是：不做强一致，做原子写 + 冲突上报；真正的锁在参考实现中一处都没有。

---

## 10. 其他参考项目

| 项目 | 是否有 ComfyUI workflow 管理逻辑 | 证据 |
|---|---|---|
| `reference/deepseek-harness` | **无**。"workflow" 命中项全部是通用软件工程语境（GitHub Actions workflow、agent turn workflow 设计文档），无 ComfyUI 相关代码 | `grep -ril comfyui reference/deepseek-harness` 无结果；命中文件均在 `.agents/notes/archived/architecture/` |
| `reference/pi` | **无**。同上，命中为 GitHub workflow 与发布流程文档 | `grep -ril comfyui reference/pi` 无结果；命中文件为 `.pi/skills/github-work.md`、`pi/.pi/skills/release.md` 等 |

---

## 附：本报告引用的关键行号索引

| 主题 | 路径:行 |
|---|---|
| comfy-mcp 架构铁律（thin wrapper / no HTTP） | `reference/comfy-mcp/AGENTS.md:1-39` |
| comfy-mcp 工具总数 42 | `reference/comfy-mcp/README.md:99` |
| `run_workflow` 定义 | `reference/comfy-mcp/src/comfy_mcp/server.py:4352-4362` |
| `run_workflow` 实际 argv | `reference/comfy-mcp/src/comfy_mcp/server.py:4480-4492` |
| `validate_workflow` + 盲区 | `reference/comfy-mcp/src/comfy_mcp/server.py:13976-14005` |
| `list_workflow_slots` / `set_workflow_slot` / `vary_workflow` | `server.py:14166` / `14316` / `14416` |
| 槽位错配检测 | `reference/comfy-mcp/src/comfy_mcp/server.py:14074-14150` |
| 握手 instructions | `reference/comfy-mcp/src/comfy_mcp/instructions.py:1-267` |
| 失败日志（可选） | `reference/comfy-mcp/src/comfy_mcp/failure_log.py:34-60` |
| comfy-cli workflow 模块 docstring | `reference/comfy-cli/comfy_cli/command/workflow.py:1-17` |
| comfy-cli 原子写 | `reference/comfy-cli/comfy_cli/command/workflow.py:148-166` |
| 前端格式判别 | `reference/comfy-cli/comfy_cli/command/workflow.py:53-56` |
| 原子写 | `reference/comfy-cli/comfy_cli/command/workflow.py:148-166` |
| object_info 获取 | `reference/comfy-cli/comfy_cli/command/workflow.py:92-147` |
| `/userdata` CRUD | `reference/comfy-cli/comfy_cli/command/workflow.py:1192-1420` |
| 编辑命令挂载表 | `reference/comfy-cli/comfy_cli/command/workflow.py:3360-3406` |
| op 模型与收敛保证 | `reference/comfy-cli/comfy_cli/workflow_ops.py:1-60` |
| `apply_op` 幂等 | `reference/comfy-cli/comfy_cli/workflow_ops.py:4003-4030` |
| `detect_conflict` | `reference/comfy-cli/comfy_cli/workflow_ops.py:5091` |
| 编辑命令实现 | `reference/comfy-cli/comfy_cli/command/workflow_edit.py:340-1618` |
| UI→API 转换器 | `reference/comfy-cli/comfy_cli/workflow_to_api.py:1-96` |
| 格式分类与 `extra_pnginfo` | `reference/comfy-cli/comfy_cli/command/run/loader.py:50-94` |
| 提交 `/prompt` | `reference/comfy-cli/comfy_cli/command/run/execution.py:263-360` |
| ws 连接 | `reference/comfy-cli/comfy_cli/command/run/execution.py:237-258` |
| 云端 `/prompt` 抽象 | `reference/comfy-cli/comfy_cli/comfy_client.py:401-467` |
| `/history` 读取 | `reference/comfy-cli/comfy_cli/comfy_client.py:472-490` |
| `/queue` + `/history` 合并 | `reference/comfy-cli/comfy_cli/command/jobs.py:585-655` |
| 前端 `/userdata` API | `reference/ComfyUI_frontend/src/scripts/api.ts:1716-1830` |
| 前端 `/prompt` 提交 | `reference/ComfyUI_frontend/src/scripts/api.ts:1319-1368` |
| 前端 ws | `reference/ComfyUI_frontend/src/scripts/api.ts:945-968` |
| `graphToPrompt`（TS） | `reference/ComfyUI_frontend/src/utils/executionUtil.ts:59` |
| 排队时调用转换 | `reference/ComfyUI_frontend/src/scripts/app.ts:1697、1865` |
| workflow zod schema | `reference/ComfyUI_frontend/src/platform/workflow/validation/schemas/workflowSchema.ts:422、726、764-771` |
| ChangeTracker | `reference/ComfyUI_frontend/src/scripts/changeTracker.ts:335、468` |
| 草稿存储（localStorage） | `reference/ComfyUI_frontend/src/platform/workflow/persistence/stores/workflowDraftStoreV2.ts:1-8` |
| 文件读写封装 | `reference/ComfyUI_frontend/src/stores/userFileStore.ts:103-160` |
| 拖放打开文件 | `reference/ComfyUI_frontend/src/scripts/app.ts:632-702` |
