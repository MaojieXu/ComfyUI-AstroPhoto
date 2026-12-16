# Step 08 · 迁移现有 Workflow 操作与执行

> 综合审查后按[审查整改开发计划](plan-03-review-remediation.md)执行。Step 08 承接项目节点实际路径、单宿主直连简化与 Workflow 测试，Step 09 复核并清理旧传输。与早期计划冲突时以最新用户决策为准。

> [最新 D3](log.md) 已改选 C。单用户、单 Agent、单宿主。Step 01–07 的实例比对和跨实例拒绝用例仅作历史记录，后续交付取消 MCP 运行实例及存储实例身份验证。

> 自 Step 07 起，Pi 只实现指定步骤的业务代码，完成后在聊天中交接。Codex 负责测试编写与适配、全量回归、修复复测、独立审查、文档和验收。提交须经用户授权。详见[单步实施指南](guide_prompt-implementation.md)。 §5 中的额外验证、审查、回退和提交说明供 Codex 验收时使用。

- 依赖：[Step 07](step-07.md)（画布所有者已提升到 runtime、`HostServices.canvas` 已可用）。工具：`workflow_list`、`workflow_get`、`workflow_new`、`workflow_open`、`workflow_save`、`workflow_rename`、`workflow_delete`、`workflow_import`、`workflow_run`、`workflow_status`、`workflow_cancel`、`artifact_get`（12 个）。
- 本步完成后 59 个业务工具逐一核销。
- 初稿 `ff95a297`，复核 `49e3b5ba`。证据见 [report-s08](evidence/plan/report-s08-workflow.md)。

## 1. 业务行为

### 1.1 两类链路

这 12 个工具不是一类：

| 类 | 工具 | 真正的执行者 | 目标调用 |
| --- | --- | --- | --- |
| A 画布命令 | `workflow_list`、`workflow_get`、`workflow_new`、`workflow_open`、`workflow_save`、`workflow_rename`、`workflow_delete`、`workflow_import`、`workflow_run`（9 个） | 浏览器页面（`src/frontend/src/host/workflowActions.ts`、`canvasRun.ts`） | 经 Step 07 的 `services.canvas.dispatch` 校验再交 broker，与 `POST /canvas/commands` 共用 |
| B 宿主队列 | `workflow_status`、`workflow_cancel`、`artifact_get`（3 个） | 宿主队列（ComfyUI `/api/jobs/*`、`/view`） | `WorkflowExecution.status/cancel/artifact`，与 `GET /workflow/status` 等三条路由同一实现 |

A 类通过 Step 07 的校验入口使用同一 broker，仍需页面。保留会话选择、命令回执、超时与未确认语义。

B 类迁移后不再经内部 HTTP，但**仍会访问 ComfyUI 自身的公开 REST**（`host/queue.py`），这是宿主交互，不是 AstroPhoto 内部传输。

`workflow_run` 要求调用方提供 `session_id`、`target_id`、`expected_revision` 和 `request_id`（`mcp/tools/workflow.py:65`）。以原请求号作为命令号，经校验后交 broker。页面核对主图与修订，查找既有任务，必要时才 `queuePrompt`。验证请求、回执和任务归属，不生成替代号。统计自调用时区分浏览器、HostQueue 和 AstroPhoto 内部请求。

### 1.2 失败与恢复（与迁移前一致）

| 场景 | 语义 | 证据 |
| --- | --- | --- |
| 浏览器 5 秒未回包 | `{state: "unconfirmed"}`；写类工具提示回查原宿主 | `workflow/canvas/service.py:55-74` |
| 同 `command_id` 不同载荷 | `COMMAND_ID_CONFLICT` | 同上 |
| 票据容量满（256） | `CANVAS_BUSY` | 同上 |
| 目标/修订变化 | `CANVAS_TARGET_CHANGED`/`GRAPH_CONFLICT`/`ROOT_GRAPH_REQUIRED` | 前端 `canvasBridge.ts` |
| 文件冲突 | `WORKFLOW_EXISTS`(409) / `FILE_CONFLICT` | `canvas/routes.py`、`workflowActions.ts` |
| 文件写成但列表同步失败 | `state=partial` + `WORKFLOW_SYNC_FAILED` | `workflowActions.ts` |
| 宿主队列不可达 | `HOST_JOB_UNAVAILABLE`(503) | `execution/routes.py:19-29` |
| 取消失效 | `JOB_CANCEL_UNAVAILABLE`(503) | 同上 |
| 宿主 job 结构非法 | `INVALID_RESPONSE`(502) | `execution/service.py:43-54` |
| 产物不在历史内 | `ARTIFACT_NOT_FOUND`(404) | 同上 |
| 前序已迁移的 47 个工具 | 行为不变，11 个画布工具仍使用同一服务 | Step 07 |

`artifact_get` 沿用原生路由的存储可选语义。校验产物归属和实际可用性，覆盖无存储的原生图片与需要库的登记输出，保留 `registered_output` 工作线程和存储不可用错误。

### 1.3 不做什么

不重写画布编辑、JSON/Patch、目标前台策略（Workflow Feature（[合并后设计](../../../completed/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md#从提交到前端显示)））；不改预览算法与调参策略（Core 与 Preview（[合并后设计](../../../completed/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md#节点声明与-scope-接口示例)））；不改前端 `workflowActions.ts`/`canvasRun.ts`；不改宿主队列客户端语义；不合并 `workflow_*` 与 `canvas_*` 两个域的工具名。

## 2. 文件变化

### 2.1 新增

| 文件 | 内容 |
| --- | --- |
| `src/astrophoto/host/services/workflow.py` | `WorkflowCalls`：`execution_status`、`execution_cancel`、`artifact`；以及 `queue_for(runtime)` 构造 `HostQueue`（不依赖 `web.Request`） |
| `tests/integration/test_workflow_direct.py` | 12 个工具的通道等价、命令回执、队列不可达、产物越权 |

### 2.2 修改

| 文件 | From → To |
| --- | --- |
| `src/astrophoto/host/services/__init__.py` | 挂 `self.workflow = WorkflowCalls(self)` |
| `src/astrophoto/host/services/canvas.py` | 复用 Step 07 的会话、命令与回执。沿用画布目标校验 |
| `src/astrophoto/mcp/tools/workflow.py` | 12 个工具的 `api.*` 调用改为 `services.*`；`session_id` 省略时仍用 `services.canvas.sessions()` 发现目标 |
| `src/astrophoto/mcp/api/workflow.py` | 移除 `WorkflowClient` 及 HTTP 调用。将 `validate_run_receipt`、状态、取消和产物关联校验保存在原模块，已有模型在找到等效契约前保留 |
| `src/astrophoto/mcp/api/canvas.py` | 最后一个旧消费者迁移后移除 `CanvasClient`，保留 Step 07 的协议函数。省略 session_id 时仍执行 `online_targets` 与摘要校验 |
| `src/astrophoto/mcp/api/http.py` | 不再给业务工具构造客户端。`HTTPSession` 生命周期与镜像前缀仍需一起在 Step 09 收口 |
| `src/astrophoto/workflow/execution/routes.py`、`src/astrophoto/host/queue.py` | 公开请求仍用 `native_origin(request)`。共用运行时的 `WorkflowExecution`；直连只使用受信地址，保持无业务库也能查询的原生任务边界 |
| `src/astrophoto/mcp/server.py` | 删除 `CanvasClient`/`WorkflowClient` 装配；`register_workflow_tools`/`register_canvas_tools` 改传 `services` |
| `tests/mcp/domains/workflow/test_workflow_tools.py` | 12 用例改注入替身 |
| `tests/integration/test_workflow_execution_api.py` | 保留（公开 HTTP 路由不变）；补一条直连对照 |
| `docs/modules/mcp.md`、`docs/modules/workflow.md`、`docs/api/mcp/contracts.md`、`docs/api/inventory.json` | 已迁移清单、通道说明、生成的参考页 |
| `tests/packaging/test_mcp_service_boundary.py` | 登记表补齐 59 |

### 2.3 删除

| 文件或符号 | 原因 |
| --- | --- |
| `mcp/api/workflow.py` 和 `mcp/api/canvas.py` 的 HTTP 客户端类 | 删除客户端前，将命令选择、身份及回执校验变为可复用的协议函数。不可整文件删除仍在使用的契约 |

### 2.4 仍存在的旧入口

`api/routes.py` 的镜像注册与 `_private_allowed` 在 Step 09 删除；公开 HTTP 路由（含 `/canvas/*`、`/workflow/*`）永久保留给浏览器。

## 3. 函数设计

### 3.1 `host/services/workflow.py`

| 方法 | 签名 | 内部 | 事务/租约/线程 |
| --- | --- | --- | --- |
| `execution_status` | `(self, query)` | `StatusQuery.model_validate(query)` 得到模型。调用 `workflow_execution.status(queue, model)` | 原生异步，在 finally 关闭队列客户端 |
| `execution_cancel` | `(self, task_id)` | 校验有效 ID，调用 `workflow_execution.cancel(queue, task_id)`，保留取消状态 | 同上 |
| `artifact` | `(self, artifact_id)` | `workflow_execution.artifact(queue, artifact_id, storage)`，校验任务与索引、历史及可用性 | 同上，登记输出保留原线程边界 |
| `queue_for` | `(runtime) -> HostQueue` | 解析装配时绑定的 `runtime.mcp.host_url` 为 URL，校验本地回环、协议、端口和 origin。无可信来源时 `HOST_JOB_UNAVAILABLE` | 不采纳工具参数或 Host 头，不跟随重定向 |

约束：

- 12 个工具不回退 HTTP（P-3）。
- `queue_for` 是唯一新增的宿主构造点；不复制 `native_origin` 的 socket 推导（进程内没有请求）。
- 命令关联仍是 `request_id == command_id == prompt_id == task_id`，不改。

### 3.2 MCP 侧

| 符号 | 变化 |
| --- | --- |
| `tools/workflow.py` 12 个工具 | `api.action(...)`/`api.run(...)` → `services.canvas.dispatch(...)`/`services.workflow.*` |
| `validate_run_receipt` | 保留（校验 `command_id`/`state`/`task_id` 关系） |
| `status` / `cancel` / `artifact` | 保留 `mcp/api/workflow.py:76–116` 对 task_id、request_id、取消回显、产物 task_id:index 的拒绝分支，覆盖伪造、缺失及不一致结果 |

## 4. 测试脚本与业务目标

| 脚本 | 用例 | 业务目标 | 断言 | 替身/真实 | 命令 |
| --- | --- | --- | --- | --- | --- |
| `tests/mcp/domains/workflow/test_workflow_tools.py` | 12 个工具 | 入口适配 | 核对选页、派发、只读查询顺序，最多一次实际提交。无绑定拒绝。保留所有错配回执用例 | 替身 | `uv run pytest tests/mcp/domains/workflow -q` |
| `tests/integration/test_workflow_direct.py`（新增） | 9 | A 类通道等价 | 直连 `dispatch` 与 `POST /canvas/commands` 给浏览器同一条命令；回执一致 | 真实（含页面替身） | `uv run pytest tests/integration/test_workflow_direct.py -q` |
| 同上 | 3 | B 类直连 | `status`/`cancel`/`artifact` 与三条路由结果一致；队列不可达 → `HOST_JOB_UNAVAILABLE` | 真实（宿主队列替身） | 同上 |
| 同上 | 4 | 失败与越权 | 命令冲突、容量满、票据过期、越权产物读取 | 替身 + 真实 | 同上 |
| `tests/integration/test_workflow_execution_api.py` | 2 | 公开 HTTP 不变 | 保留 | 真实 | `uv run pytest tests/integration/test_workflow_execution_api.py -q` |
| `tests/backend/test_workflow_results.py`、`test_aggregation.py`、`test_node_cache_identity.py`、`test_node_results.py` | 1+8+12+14 | 结果发布、聚合、缓存 | 保留 | 真实 | `uv run pytest tests/backend -k "workflow or aggregation or node" -q` |
| `tests/integration/test_preview_result_routes.py` | 2 | 预览作用域 | 保留 | 真实 | `uv run pytest tests/integration/test_preview_result_routes.py -q` |
| `tests/packaging/test_mcp_service_boundary.py` | 59 项 | 无内部 HTTP | 登记表 = 59；反例生效 | 静态 | `uv run pytest tests/packaging -q` |

新增断言（本步验收核心）：

- 59 个工具分别有自动化验证。隐式选页、分页和回查允许多次读取，任何一次有效写至多提交一次。阻止回调本扩展 API，允许现有 `HostQueue` 访问带原任务号的 `/api/jobs` 路径和 `HEAD /view`。
- `workflow_run` 的 `request_id == command_id == prompt_id == task_id` 关联不变。
- 队列不可达、取消失效、产物越权三类失败的码与迁移前一致。
- 宿主队列客户端在每次调用后 `close()`（无会话泄漏）。

## 5. 独立交付

### 5.1 实施顺序

1. `host/services/workflow.py` 三个方法 + `queue_for`；先写 B 类等价用例（不依赖浏览器）。
2. A 类 9 个工具改 `services.canvas.dispatch`（Step 07 已提供）。
3. 删除两个客户端类及装配，保留仍使用的验证和投影，未移除的内部传输基础设施留到 Step 09。
4. 改写 `tests/mcp/domains/workflow/*`；补 `test_workflow_direct.py`。
5. 扩门禁登记表到 59；文档同步；按 5.2 验证。

### 5.2 验证命令

以下为定向检查，另须完成[全量检查](test-matrix.md#1-全量收集范围)与[统一闭环](plan-01-delivery-steps.md#每个-step-的交付条件)。

```sh
uv run pytest tests/mcp/domains/workflow tests/integration/test_workflow_direct.py -q
uv run pytest tests/integration/test_workflow_execution_api.py tests/integration/test_preview_result_routes.py -q
uv run pytest tests/backend -k "workflow or aggregation or node" -q
uv run pytest tests/packaging -q
uv run ruff check src tests scripts __init__.py
uv run pytest -q
```

真实宿主：重启 8188，在线页面验证文件读写与冲突、列表同步失败后的 partial。分两次执行。任务 A 成功后按原请求回查、读产物并验证已完成不可取消。任务 B 验证排队或运行中取消与后续状态，不要求取消后仍有成功产物。离线页面验证 A 类拒绝及 B 类现有查询边界。

### 5.3 独立审查重点

- 12 个工具是否真的没有内部 HTTP（含 `session_id` 省略时的目标发现）。
- A 类是否仍走同一条 broker 通道（不能出现第二套命令通道）。
- B 类是否保留执行所有权与请求关联，`queue_for` 是否不经 `Host` 头推导。
- 是否仍有对已删除客户端类的调用或补丁，是否保留错配回执拒绝。
- 镜像路由是否**未**在本步删除（属 Step 09）。

### 5.4 停止条件与回退

- 停止：出现第二套命令通道；任一类回执语义变化；59 项核销有缺口。
- 回退：将原 Workflow 客户端和配套装配、测试作为整体恢复，保留 Step 07 的业务能力。

### 5.5 提交

- 消息：`Move workflow execution tools to host services`
- 暂存：`src/astrophoto/host/services/workflow.py`、`src/astrophoto/mcp/tools/workflow.py`、`src/astrophoto/mcp/api/`（含删除）、`src/astrophoto/mcp/server.py`、相关 tests（含门禁）、docs、本 Feature 目录。
