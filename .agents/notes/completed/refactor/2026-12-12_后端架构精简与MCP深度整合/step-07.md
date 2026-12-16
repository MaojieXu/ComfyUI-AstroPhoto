# Step 07 · 接入现有画布与节点观测能力

> 自 Step 07 起，Pi 只实现指定步骤的业务代码，完成后在聊天中交接。Codex 负责测试编写与适配、全量回归、修复复测、独立审查、文档和验收。提交须经用户授权。详见[单步实施指南](guide_prompt-implementation.md)。 §5 中的额外验证、审查、回退和提交说明供 Codex 验收时使用。

- 依赖：[Step 06](step-06.md)。工具：`canvas_list_sessions`、`canvas_get`、`canvas_find_nodes`、`node_search`、`node_describe`、`canvas_apply`、`canvas_command_status`、`canvas_list_subgraphs`、`canvas_open_subgraph`（9 个）+ `node_inspect`、`node_compare`（2 个）。
- 本步引入画布所有者的归属调整，Step 08 直接复用。
- 初稿 `ff95a297`，复核 `49e3b5ba`。证据见 [report-s08](evidence/plan/report-s08-workflow.md) 与 `evidence/plan/report-s07-canvas-nodes.md`。

## 1. 业务行为

### 1.1 谁从哪里操作

| 入口 | 调用方 | 输入 | 当前结果 |
| --- | --- | --- | --- |
| 浏览器 | 画布页面（WebSocket `/canvas/socket`）与宿主前端 | 画布事件、缓存同步 | 页面收到命令并回执 |
| HTTP | 前端与 MCP | `GET /canvas/sessions`、`POST /canvas/commands`、`GET /canvas/commands/{id}`、`POST /canvas/node/{action}`、`GET /canvas/outputs/{id}`、`POST /canvas/workflows` | 命令回执、节点检查/比较、PNG |
| MCP | Agent | 11 个工具 | 经 `mcp/api/canvas.py` 发内部 HTTP |

### 1.2 关键事实：谁拥有画布对象

`workflow/canvas/routes.py` 的 `canvas_routes(runtime)` 现在就地构造 `CanvasBroker(CanvasBridge())` 和 `NodeTuning(runtime)`。`workflow/execution/routes.py` 的 `workflow_routes` 再建 `WorkflowExecution(broker)`。它们包含票据、输入引用和取消状态，必须被同一运行时的入口共享。

Step 07 一次完成三者的归属变更。按 `host/bootstrap.py` 的 `Runtime` 保存对象，HTTP、WebSocket 和直连复用相同实例。重复注册不重建，重启后不跨 runtime 复用。清单生成用的轻量对象不得触发开库或真实宿主导入。

### 1.3 成功链对照

| 工具 | 当前出站 | 目标调用 |
| --- | --- | --- |
| `canvas_list_sessions` | `GET canvas/sessions` + 每页摘要检查 | `online_targets` 验证唯一会话 ID，逐页 `inspect(summary=True)`，保留未确认与断开状态 |
| `canvas_get` | `POST canvas/commands`（`action: inspect`） | `services.canvas.dispatch(session_id, {"action": "inspect", …}, command_id)` |
| `canvas_find_nodes` | `POST canvas/commands`，动作 `find` | `services.canvas.dispatch` |
| `node_search` | `POST canvas/commands`（`node_search` + 分页校验） | 同上；分页校验保留在 MCP |
| `node_describe` | `POST canvas/commands` | `services.canvas.dispatch` |
| `canvas_apply` | `POST canvas/commands`（编辑命令） | 同上；**不提交工作流** |
| `canvas_command_status` | `GET canvas/commands/{id}` | `services.canvas.receipt(command_id)` |
| `canvas_list_subgraphs` / `canvas_open_subgraph` | `POST canvas/commands` | `services.canvas.dispatch(...)` |
| `node_inspect` | `POST canvas/commands`（`node_inspect`） | `services.canvas.dispatch(...)` |
| `node_compare` | `POST canvas/node/compare` | `services.canvas.compare(body)` → `runtime.node_tuning.compare(body, live)` |

`session_id` 省略时的目标选择（`mcp/api/canvas.py` 的 `online_targets`/`select`：多页面歧义 `CANVAS_TARGET_AMBIGUOUS`、不确定 `CANVAS_TARGET_UNCONFIRMED`、无页面 `CANVAS_UNAVAILABLE`）**留在 MCP**：它是 Agent 面向协议的选择语义，不是画布业务规则。它改为调用 `services.canvas.sessions()` + `services.canvas.dispatch(...)`。

### 1.4 失败与恢复（与迁移前一致）

| 场景 | 语义 |
| --- | --- |
| 无页面 | `CANVAS_UNAVAILABLE`（`select` 抛出） |
| 断连 / 页面忙 | `CANVAS_BUSY`、`CANVAS_UNAVAILABLE` |
| 错误目标 | `CANVAS_TARGET_CHANGED`、`CANVAS_TARGET_AMBIGUOUS` |
| 过期命令 | `CANVAS_COMMAND_UNKNOWN`(404)、`expires_at` 判定 |
| 命令超时 | `{state: "unconfirmed"}`（5 秒） |
| 比较输入过期或目标错误 | `INPUT_REFERENCE_EXPIRED`，来源变化 `SOURCE_CHANGED`，未对齐局部 `PREVIEW_UNALIGNED_USE_FULL`，I/O 失败才用 `SOURCE_UNAVAILABLE` |
| 请求过大 | `CANVAS_REQUEST_TOO_LARGE`(413) |
| 存储未开（`canvas output`） | `STORAGE_UNAVAILABLE`(503) |
| 实例不符 | `TARGET_INSTANCE_MISMATCH`(409) |

### 1.5 不做什么

不引入新的画布编辑方案、JSON/Patch 语法、目标前台策略（Workflow Feature（[合并后设计](../../../completed/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md#从提交到前端显示)））；不改预览算法（Core 与 Preview（[合并后设计](../../../completed/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md#节点声明与-scope-接口示例)））；不改浏览器侧 `canvasBridge.ts`/`canvasRun.ts`；不改 WebSocket 协议与 `MAX_MESSAGE` 限制；`canvas_apply` 仍然不提交队列。

## 2. 文件变化

### 2.1 新增

| 文件 | 内容 |
| --- | --- |
| `src/astrophoto/host/services/canvas.py` | `CanvasCalls`：`sessions`、`dispatch`、`receipt`、`output`、`compare` |
| `tests/integration/test_canvas_direct.py` | 会话、命令、回执、比较、无页面、实例不符 |

### 2.2 修改

| 文件 | From → To |
| --- | --- |
| `src/astrophoto/workflow/canvas/routes.py`、`src/astrophoto/workflow/canvas/service.py` | 从 `agent()` 抽出共用命令校验和调度、回执与比较逻辑，复用同一 broker。保留 HTTP 准入、消息长度、响应和 WebSocket 生命周期 |
| `src/astrophoto/workflow/execution/routes.py` | `workflow_routes` 现在就复用 `runtime.workflow_execution`，保护 `cancelled_pending`，不等 Step 08 再装配 |
| `src/astrophoto/host/bootstrap.py` | 给 `Runtime` 增加 `canvas`、`node_tuning`、`workflow_execution`，延迟至注册时创建。同步检查 `scripts/api_inventory.py` 和 `tests/packaging/test_library_architecture.py` 的轻量对象 |
| `src/astrophoto/host/services/__init__.py` | 挂 `self.canvas`。检查当前运行实例和可信策略，未就绪拒绝。保持原生操作无需业务库的范围 |
| `src/astrophoto/mcp/tools/canvas.py` | 9 个工具改调 `services.canvas.*`；`NodeId`/`SessionId` 别名不变 |
| `src/astrophoto/mcp/tools/node_tuning.py` | `node_inspect` → `services.canvas.dispatch`；`node_compare` → `services.canvas.compare`；PNG 组装逻辑不变 |
| `src/astrophoto/mcp/api/canvas.py` | 保留 `WorkflowClient` 依赖的 `CanvasClient` HTTP 路径至 Step 08。提取协议侧选择、分页和回执检查，让两条链共用。已迁移的 11 个工具只获得注入能力 |
| `src/astrophoto/mcp/server.py` | 画布与检查工具改注入，保留连接统计。旧 `WorkflowClient(canvas)` 的构造一直保留到 Step 08 |
| `tests/mcp/domains/canvas/test_canvas_selection.py`、`tests/integration/test_canvas_api.py`、`tests/mcp/protocol/connection/test_http_sessions.py` | 选择和双会话测试改为注入服务，替代 `CanvasClient.dispatch` 补丁。保留断连、修改统计和公开 HTTP 用例 |
| `tests/packaging/test_mcp_service_boundary.py` | 登记表加入 11 个工具 |
| `docs/modules/mcp.md`、`docs/modules/workflow.md`、`docs/api/mcp/contracts.md`、`docs/api/inventory.json` | 通道说明与生成物 |

### 2.3 删除

| 符号 | 原因 |
| --- | --- |
| 仅迁移 11 个工具专用的旧 HTTP 调用 | 仅删除已证实不再被 Workflow 使用的分支。保留 `select`、`dispatch`、`base_url`、`transport`、`session` 及其必要依赖 |

### 2.4 仍存在的旧入口

`workflow/canvas/routes.py` 的 7 条公开路由（含 WebSocket）永久保留；`api/routes.py` 的镜像注册与 `_private_allowed` 保留到 Step 09；`mcp/api/http.py` 若仍有 Step 08 的消费者则保留到 Step 09。

## 3. 函数设计

### 3.1 `host/services/canvas.py`

| 方法 | 签名 | 内部 | 租约/线程 |
| --- | --- | --- | --- |
| `sessions` | `(self) -> dict` | `{"sessions": list(runtime.canvas.bridge.pages)}`，与 `agent(action="sessions")` 一致 | 无 |
| `dispatch` | `(self, session_id, payload, command_id=None)` | 将 UUID 规范为字符串，调用共用校验及调度函数。保留调用者请求号，仅为允许省略的命令生成新号。`CanvasError` 保留 code 和阶段 | 同一事件循环等待页面 |
| `receipt` | `(self, command_id: str) -> dict` | `ticket = runtime.canvas.commands.get(command_id)`；无票据 → `StorageError("CANVAS_COMMAND_UNKNOWN")`；否则 `runtime.canvas.receipt(command_id, ticket)` | 无 |
| `output` | `(self, output_id: str) -> dict` | `valid_id` → `runtime.storage` 为空则 `STORAGE_UNAVAILABLE` → `await asyncio.to_thread(registered_output, runtime.storage.library, output_id)` | 与 `agent(action="output")` 一致：不持租约 |
| `compare` | `(self, body)` | 共用 `CompareInput.model_validate` → `model_dump` → `NodeTuning.compare`。内层 `live` 对同一目标派发 `node_inspect`，保留失败、非完成状态和输入过期区分 | 同一事件循环 |

约束：

- 三个画布对象从 `runtime` 取，不在 `HostServices` 里保存副本，避免与路由工厂各持一份。
- `workflow/canvas/routes.py:197–246` 的 `CanvasEnvelope`、`validate_workflow_command` 和大小限制必须同样约束直连。HTTP 按实际正文计量，直连按同一 JSON 编码的字节数校验完整信封。常规上限 256 KiB，`workflow_import` 上限 4 MiB。保留 WebSocket 回复上限及 `workflow_get` 例外。校验失败不得产生票据或触达页面。
- `compare` 的 `live` 闭包与 `agent(action="node")` 的行为必须一致（同一动作、同一超时）。

### 3.2 MCP 侧

| 符号 | 变化 |
| --- | --- |
| `select(session_id)` | 改为 `sessions = await services.canvas.sessions()`；`inspect` 用 `services.canvas.dispatch`；歧义规则不变 |
| `search_nodes` | 分页校验（`count`/`next_cursor`/`items` 长度关系）保留；出站改 `dispatch` |
| `validate_receipt` | 保留 `CommandReceipt`、命令与会话回显、状态和错误字段校验；`canvas_apply` 仅在成功且版本变化时记录画布修改 |
| `node_compare` | PNG 组装（`TextContent`/`ImageContent`）不变 |

## 4. 测试脚本与业务目标

| 脚本 | 用例 | 业务目标 | 断言 | 替身/真实 | 命令 |
| --- | --- | --- | --- | --- | --- |
| `tests/mcp/domains/canvas/test_canvas_selection.py` | 6 | 会话选择语义 | 多页面歧义、不确定、无页面三种码不变 | 替身 | `uv run pytest tests/mcp/domains/canvas -q` |
| `tests/integration/test_canvas_direct.py`（新增） | 6 | 通道等价 | 直连 `dispatch` 与 `POST /canvas/commands` 产生同一回执；`receipt` 与路由一致 | 真实（页面替身） | `uv run pytest tests/integration/test_canvas_direct.py -q` |
| 同上 | 4 | 失败语义 | 无页面、命令未知、请求过大、实例不符 | 替身 + 真实 | 同上 |
| 同上 | 节点与边界 | PNG、文本、过期与超限 | 输入过期、来源变化、局部未对齐、I/O 失败分别断言。普通和大消息测边界值及多一字节，非法路径零派发 | 真实服务与页面替身 | 同上 |
| `tests/integration/test_canvas_api.py` | 11 | 公开路由不变 | 全部保留 | 真实 | `uv run pytest tests/integration/test_canvas_api.py -q` |
| `tests/integration/test_node_components.py` | 5 | 节点组件 | 保留 | 替身 | 同上 |
| `tests/backend/test_preview_*`、`test_fits_png.py`、`test_node_result_intake.py` | 18+11+2+4 | 预览与结果 | 保留 | 真实 | `uv run pytest tests/backend -k "preview or fits or node_result" -q` |
| `tests/nodes/test_sources.py`、`test_extract_failures.py` | 2+4 | 节点来源 | 保留 | 替身 | `uv run pytest tests/nodes -q` |
| `tests/packaging/test_node_inspector_contract.py` | 1 | 检查窗契约 | 保留 | 静态 | `uv run pytest tests/packaging -q` |

新增断言（本步验收核心）：

- 11 个工具零内部 HTTP。
- 画布对象在 `runtime` 上只有一份（注册两次不产生第二个 broker）。
- `canvas_apply` 成功后不提交队列。未迁移的 12 个 workflow 工具仍可调用，特别是省略会话时的选择、派发和状态回查。

## 5. 独立交付

### 5.1 实施顺序

1. 同步修改两套路由工厂与 `Runtime`。验证重复注册、共用票据、取消状态以及离线枚举。
2. `host/services/canvas.py` 五个方法；写 `test_canvas_direct.py`。
3. MCP 工具与 `api/canvas.py` 改注入；`select`/`search_nodes` 迁到新入口。
4. 扩门禁登记表；文档同步；按 5.2 验证。

### 5.2 验证命令

以下为定向检查，另须完成[全量检查](test-matrix.md#1-全量收集范围)与[统一闭环](plan-01-delivery-steps.md#每个-step-的交付条件)。

```sh
uv run pytest tests/integration/test_canvas_direct.py tests/integration/test_canvas_api.py -q
uv run pytest tests/mcp/domains/canvas tests/mcp/domains/workflow tests/mcp/protocol/connection/test_http_sessions.py tests/integration/test_node_components.py -q
uv run pytest tests/backend -k "preview or fits or node" -q
uv run pytest tests/packaging -q
uv run ruff check src tests scripts __init__.py
uv run pytest -q
```

真实宿主：重启 8188，打开画布并保持页面在线 → 用真实 MCP 客户端列出会话 → 查询画布 → 搜索节点 → 描述节点 → 修改一个参数（`canvas_apply`，确认未提交队列）→ 查询命令状态 → 节点检查与比较（PNG 回传）→ 关闭页面后重试应得 `CANVAS_UNAVAILABLE`。

### 5.3 独立审查重点

- 画布对象是否真的单实例（注册路径、`existing_runtime` 早退、重启后重建）。
- `select`/`search_nodes` 的歧义与分页规则是否原样保留。
- `dispatch` 的 `CanvasError` 是否映射为同一码与 evidence。
- `output` 是否仍在存储未开时返回 `STORAGE_UNAVAILABLE`。
- 是否误删 WebSocket 相关代码。

### 5.4 停止条件与回退

- 停止：出现第二个 broker；回执语义变化；页面不再收到命令；`test_canvas_api.py` 回归失败。
- 回退：本步改动集中在路由工厂与 MCP 侧；`runtime` 字段可保留为 `None` 回退到原构造。

### 5.5 提交

- 消息：`Route canvas and node tools through host services`
- 按 §2 实际路径逐项提交，含两处路由工厂、连接测试及宿主字段。
