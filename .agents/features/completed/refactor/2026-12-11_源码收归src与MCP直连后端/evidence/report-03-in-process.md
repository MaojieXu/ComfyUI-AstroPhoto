# 进程内直连业务模块：宿主与 comfy-cli 的既有做法

只读探查。仓库根 = `ComfyUI-0.46.0/`；`REF/` = `custom_nodes/ComfyUI_AstroPhoto/reference/comfy-cli/`；`AP/` = `custom_nodes/ComfyUI_AstroPhoto/`。
未修改、未移动任何文件，仅执行 ls/find/wc/rg/sed/cat。

## 1. 事实与证据

### 1.1 宿主内部的分层与调用方式

| 结论 | 证据（仓库相对路径:行） |
|---|---|
| HTTP 路由层不做业务，直接 import 并调用同进程的 `execution`、`nodes`、`folder_paths`、`comfy.*`、`app.*` | `server.py:8-10`、`server.py:38-70` |
| 提交工作流 = 路由内组装队列项 → `execution.validate_prompt()` → `prompt_queue.put(tuple)`，没有把队列项封装成可复用的业务函数 | `server.py:1163-1235` |
| 队列项是 6 元组 `(number, prompt_id, prompt, extra_data, outputs_to_execute, sensitive)`；sensitive 字段在路由内先从 `extra_data` 拆出再随元组保存，worker 再合并回 | `server.py:1226-1231`、`main.py:376-381` |
| 队列的线程语义集中在 `PromptQueue`：`mutex = threading.RLock()`，`put/get/task_done/wipe/history/flags` 全部在锁内 | `execution.py:1334-1494` |
| 执行者 `PromptExecutor` 由 worker 线程单实例长期持有，`e.execute(...)` 串行消费队列 | `main.py:354`、`main.py:384` |
| 传输无关的纯函数已存在：`comfy_execution/jobs.py` 的 `get_job/get_all_jobs/classify_job_for_cancel/cancel_job` 接收 `(running, queued, history)` 参数，不碰 Request | `comfy_execution/jobs.py:395`、`:454`、`:518`、`:538` |
| worker 与其宿主之间只依赖一个 4 成员的 `Protocol`（`send_sync`/`queue_updated` 等），执行层不知道 HTTP | `comfy_execution/server_protocol.py:1-15` |
| 跨线程回到事件循环统一用 `loop.call_soon_threadsafe` + 消息队列 | `server.py:1502-1524` |
| 取消是进程级全局标志 + `threading.RLock`，非按请求隔离 | `comfy/model_management.py:2228-2250` |
| 模型驻留是模块级全局列表 `current_loaded_models`，全体调用者共享一份显存状态 | `comfy/model_management.py:631` |
| 路由层被允许直接写/读文件与注册资产，边界保护靠自己调用 `folder_paths` 与 `commonpath`，不靠下层复核 | `server.py:464-536`、`server.py:599-640` |
| 内部路由表 `InternalRoutes` 只是挂在 `prompt_server` 上的薄适配器，构造时注入活的 server 实例 | `api_server/routes/internal/internal_routes.py:1-30` |
| 服务对象可以反向往 server 推送（日志 flush 回调 → `server.send_sync`），且必须自行处理订阅集合并发修改 | `api_server/services/terminal_service.py:1-51` |
| 自定义节点已按“直接 import comfy”方式工作 | `AP/astrophoto/host/extension.py`、`AP/astrophoto/host/scientific_node.py`、`AP/extension/core/bundle.py` |
| 节点表在启动期一次性填充（`NODE_CLASS_MAPPINGS`），任何直连者必须在 `init_extra_nodes` 之后才可见 | `nodes.py:2077`、`nodes.py:2598`、`main.py:610-614` |
| 启动函数把 `(asyncio_loop, prompt_server, start_all)` 返回给外部以支持嵌入，说明“进程内集成”是被官方承认的用法 | `main.py:655-660`、`main.py:693-694` |

### 1.2 宿主是否自带 MCP 服务

| 结论 | 证据 |
|---|---|
| 根目录没有任何 MCP 服务实现：`api_server/` 仅 7 个 py（routes/services/utils），无 mcp 模块 | `find api_server -name "*.py"` = 7 个文件；`api_server/` 目录清单 |
| 全仓根目录 py 文件对 `mcp` / `modelcontextprotocol` 零命中 | `rg -l -i 'modelcontextprotocol\|mcp_server' --iglob '*.py' --max-depth 3 .` 无输出 |
| 命中的 mcp 只有两处：`.venv/Scripts/{mcp,fastmcp,astrophoto-mcp}.exe` 与 `AP/mcp/` 本体 | `find . -maxdepth 3 -iname "*mcp*"` |
| 宿主对“外部 agent”的官方接口是 **entry point 契约**，不是 MCP：`comfyui.agent` 组的 `v1` 协议，宿主只负责发现/注册/启停/发布 flag | `app/agent_host.py:1-32`、`:43-78`、`:98-136` |
| 契约刻意极薄：4 个方法 `register/start/stop/status`，鸭子类型校验，宿主不 import 对方内部模块 | `app/agent_host.py:29-32`、`:69-72` |
| 失败隔离到“禁用该功能”而非影响宿主启动：`except (Exception, SystemExit)` 分别包住 load/register/start/stop/status | `app/agent_host.py:74`、`:91`、`:105`、`:136`、`:151` |
| 依赖版本一致性靠“协议名 + 组名”而不是版本号比较；不匹配时只给出一条 `pip install -U -r agent_requirements.txt` 提示 | `app/agent_host.py:31-32`、`:55-63`、`agent_requirements.txt`（仅一行 `comfy-agent`） |
| 状态通过 feature flag 单点发布（`SERVER_FEATURE_FLAGS`），并由 WS `agent_status` 广播，无共享内部对象 | `app/agent_host.py:146-178`、`comfy_api/feature_flags.py:139`、`:185-197` |
| 入口由 `--enable-agent` 控制，`start_all` 前注册路由、监听后启动，主线程 shutdown 时 `stop()` | `main.py:634-646`、`:684`、`:694` |

### 1.3 comfy-cli 的 agent / skills 子命令

| 结论 | 证据（`REF/` 前缀） |
|---|---|
| `skills` 命令的定位是“**替代** MCP server”：把 SKILL.md 写进 Claude/Cursor/AGENTS.md，让 agent 直接调用 CLI | `REF/comfy_cli/skills/__init__.py:1-20`、`REF/comfy_cli/skills/command.py:1-24` |
| 该命令内部是**同进程直接调函数**（`from comfy_cli.skills import plan_install, load_skill_source, ...`），不 fork 自己、不走 HTTP | `REF/comfy_cli/skills/command.py:37-60`、`:417`、`:536`、`:661` |
| `agent` 命令相反：**有活着的 agent 进程时拒绝直写状态文件**，改为 HTTP 请求那个端口；理由是“运行的 agent 是权限文件的唯一写入者”，直写会被其后一次整体保存覆盖 | `REF/comfy_cli/agent/command.py:1-13`、`:59-78`、`:183-210` |
| 同一理由也解释了为什么探测必须绕开代理：`urlopen` 会吃 `HTTP_PROXY` | `REF/comfy_cli/agent/command.py:203-215` |
| 跨进程状态写有独立锁模块（Unix flock / Windows msvcrt，并在单线程内做可重入） | `REF/comfy_cli/locking.py:1-35` |
| 需要操作远端/独立服务器的命令走 HTTP+WS 客户端，而不是 import 对端 | `REF/comfy_cli/comfy_client.py:13-37`、`REF/comfy_cli/command/run/execution.py:1-20` |

### 1.4 AstroPhoto 现状（仅作对照，不计入宿主证据）

| 结论 | 证据（`AP/` 前缀） |
|---|---|
| MCP 是独立进程：FastMCP + httpx 客户端集合，按域拆 `api/*/client.py`，连 `http://127.0.0.1:<port>/mcp` | `AP/mcp/src/astrophoto_mcp/server.py:1-30`、`AP/astrophoto/host/mcp_runtime.py:41-51` |
| 宿主已把“路由声明”和“aiohttp 边界”分开：`RouteSpec` + `dispatch.handler(runtime, spec)`，typed 声明走 `spec.parse(...)` → `spec.action(request)` | `AP/astrophoto/api/contract.py:1-20`、`AP/astrophoto/api/dispatch.py:304-400` |
| 但业务动作签名仍是 `spec.action(request)`，直接吃 `web.Request`；直连需要伪造 Request 或改签名 | `AP/astrophoto/api/dispatch.py:221-250`、`:385-395` |
| 鉴权策略表按 `spec.auth` 在 dispatch 里求值（`storage/library/diagnostics_*`），并区分 `is_agent(request)` 与 `direct_local_request(request, runtime)` | `AP/astrophoto/api/security.py:27-110` |
| 已有 native 失败通道：`_NATIVE_FAILURE` / `_set_native_failure_headers` / `note_native_failure`，说明“不经过 HTTP 也记录失败”的先例已存在 | `AP/astrophoto/api/dispatch.py:221-250`、`AP/astrophoto/host/mcp_runtime.py:17-18` |

## 2. 对本需求的直接含义

### 2.1 关于“MCP 可直连后端业务模块”

宿主事实给出的判断标准很明确：**ComfyUI 自己从不让外部包直接调内部对象，只给 entry point + 极薄 Protocol**（`app/agent_host.py:29-32`）。它自己的“直连”只发生在**同一个进程、同一份版本、同一个所有者**的前提下：`server.py` 调 `execution.*` 是因为两者同仓同版本、同进程、共享唯一的 `PromptQueue`/`PromptExecutor`（`server.py:273`、`main.py:354`）。

因此对 AstroPhoto，直连在结构上是可行的，但**只有满足下列全部条件才安全**（详见 §3.2）；其中最关键的一条宿主已示范：**不要跨包 import，改为“契约 + 注入活对象”**。

comfy-cli 提供了一个反向教训：`skills` 直调同包函数（安全，同进程同版本），`agent` 却对同仓的 agent 改走 HTTP（因为**状态的所有者是另一个活着的进程**）。判据不是“是否同仓”，而是“**状态是否被另一个活着的进程独占写入**”。

### 2.2 关于“MCP 只是一层薄包装”

宿主已有的 `comfy_execution/jobs.py` 就是薄包装的正样板：路由只做 `web.json_response(jobs.get_all_jobs(running, queued, history, ...))`，业务函数不认 Request（`comfy_execution/jobs.py:454`、`server.py:913-1035`）。`server_protocol.py` 的 `Protocol` 则说明“执行层只依赖 4 个方法”就能被任意宿主驱动（`comfy_execution/server_protocol.py:1-15`）。

对 AstroPhoto 的对应含义：薄包装**不要求**改业务逻辑，只要求把 `spec.action(request)` 的入参从 `web.Request` 降为“已校验的参数对象 + 已打开的 service”。`dispatch.py:385-395` 已经把 `_json_payload` → `spec.parse` → `spec.action` 三段排好，把最后一段的 `request` 换成 `(params, service)` 即可同时服务两条路径，无需重写路由。

### 2.3 关于 `src/` 收归（与本报告的事实交集）

`src/` 只是路径搬家，不改变上述任何运行时事实；唯一会受影响的是**同进程导入的模块身份**。宿主侧的观察点：
- 节点/扩展在 `init_extra_nodes` 阶段被 import（`nodes.py:2598`、`main.py:610-614`），此时模块路径必须唯一稳定，否则 `NODE_CLASS_MAPPINGS` 会出现同物两名；
- 宿主用 entry point 组名而非路径定位外部包（`app/agent_host.py:43-56`），所以搬家对宿主透明——但要求 `pyproject.toml` 的包名/entry point 同步，属于配置项而非代码项。

## 3. 代价、风险与前置条件

### 3.1 直连可用的**前置条件**（缺一即不安全）

| 维度 | 安全条件 | 宿主证据 |
|---|---|---|
| 对象生命周期 | 直连者必须拿到**已经初始化完成**的活对象（service/runtime），不得自行 `import` 后延迟构造；节点表、数据库、资产管理器都在启动序列中间才就绪 | `main.py:606-632`、`nodes.py:2598` |
| 对象生命周期 | 直连方不得拥有/关闭共享对象的所有权：`agent_host.stop()`、`asset_manager.shutdown()` 只在主线程 finally 里做一次 | `main.py:693-695` |
| 事务边界 | 一个业务动作必须有一个明确的“入队/落库点”。宿主的边界是 `prompt_queue.put(...)` 单点（一次 put = 一个可观测事务），中间不得有半提交状态 | `server.py:1226-1232` |
| 事务边界 | 状态变更必须在持锁区内完成，且读操作要么 deepcopy 要么明确标注 volatile（宿主自己区分了 `get_current_queue` 与 `get_current_queue_volatile`） | `execution.py:1392-1404` |
| 错误传播 | 必须区分“可结构化返回的业务失败”和“必须杀死的进程级失败”。宿主的做法：校验失败返回 `(False, error, [], node_errors)` 四元组，由调用方决定 HTTP 400；执行失败走 `ExecutionStatus(status_str/messages)` 落 history | `execution.py:1176-1330`、`execution.py:1361-1378`、`main.py:389-395` |
| 错误传播 | 可选组件加载失败必须降级为“功能禁用 + 原因”，不能中断宿主启动 | `app/agent_host.py:74-96`、`:146-178` |
| 并发与锁 | 队列/历史/flag 只经 `PromptQueue.mutex`（RLock）访问；不走锁 = 数据竞争 | `execution.py:1334-1345`、`:1425-1494` |
| 并发与锁 | 跨线程回事件循环只能 `call_soon_threadsafe`；不要从业务线程直接碰 `web.WebSocketResponse` | `server.py:1502-1519` |
| 并发与锁 | 全局单例（中断标志、显存驻留表）意味着**直连方之间不隔离**：两个并发直连调用会互相打断/互抢显存 | `comfy/model_management.py:2228-2250`、`:631` |
| 版本一致性 | 直连方与宿主必须同进程同版本；跨版本只能用“协议名 + 能力探测”，不能比版本号或猜属性 | `app/agent_host.py:31-32`、`:55-72` |
| 版本一致性 | 依赖声明必须落入正常 requirements 流程（单行需求 + `-U` 提示），不得静默 import 缺失包 | `agent_requirements.txt`、`app/agent_host.py:57-63` |
| 侧信道 | 进度/状态事件必须走 `send_sync`/flag 广播，直连方不应另建推送通道 | `server.py:1522-1524`、`comfy_api/feature_flags.py:185-197` |

### 3.2 典型失败模式（按宿主现状推得，非推测性通用条目）

1. **半提交的队列项**：直连方只 `validate_prompt` 后自行构造 6 元组，漏掉 `apply_replacements` / `create_time` / sensitive 拆分 / usage_source，会产生“能跑但历史里字段缺失、敏感字段泄漏到 history”的项。宿主这些步骤全部在路由内（`server.py:1207-1232`），且顺序有依赖。
2. **跨线程直写 WS**：从 worker/服务线程调用 `web.WebSocketResponse` 会触发 aiohttp 并发写断言；宿主靠消息队列串行化（`server.py:1524-1528`）。
3. **单例被打断**：直连的两次调用共享 `interrupt_processing` 与 `current_loaded_models`，一次 `interrupt` 会打到别人的任务（`comfy/model_management.py:2228-2250`、`server.py:1273-1301`）。
4. **生命周期倒挂**：在 `init_extra_nodes` 之前或 `setup_database` 之前直连，拿到空 `NODE_CLASS_MAPPINGS` 或未打开的 storage，错误形态是 KeyError/`STORAGE_NOT_OPEN` 而不是清晰提示（`main.py:610-626`、`AP/astrophoto/api/dispatch.py:379-383`）。
5. **绕过鉴权**：HTTP 路径上 `spec.auth` 在 dispatch 里强制求值（`AP/astrophoto/api/security.py:89-98`）；直连若跳过这一层，`storage`/`diagnostics_write` 这类“仅同源 UI 可写”的策略会静默失效。
6. **双写竞争**（comfy-cli 实证）：若状态文件/数据库的所有者是另一个进程，直连写入会被对方下一次整体保存覆盖，且**不报错**（`REF/comfy_cli/agent/command.py:9-13`）。
7. **静默版本漂移**：跨包直连 import 在升级后表现为 `ImportError` 或签名变更后的 `TypeError`，宿主对此的既定答案是 entry point + 鸭子类型校验，而不是 try/except 兜底（`app/agent_host.py:43-72`）。

### 3.3 代价

- 直连会把两套失败通道合并为一套：HTTP 有 status + `node_errors` + headers（`dispatch.py:221-250`），直连必须自带等价的错误对象，否则 MCP 侧要重建错误语义（`AP/mcp/src/astrophoto_mcp/server.py` 依赖 `ToolError`）。
- 直连要求 MCP 与宿主同进程，这会与现有“独立 MCP 进程 + 每数据根一个端口”（`AP/astrophoto/host/mcp_runtime.py:41-51`）的部署模型冲突：其一，同进程后 MCP 的启停受宿主生命周期支配；其二，loopback 域名/端口作为身份凭证（`app/agent_host.py:104-108`）在进程内不存在，需要另立身份判据。
- 薄包装的成本较低：只需把 `spec.action(request)` 的入参改成与传输无关的参数 + service（见 §2.2），不需要动业务实现。

## 4. 未核实事项

1. 宿主是否有**未在根目录出现**的 MCP 集成（如以 wheel/entry point 形式安装的包）。本次只查根目录 py 与目录名，未扫描已安装 site-packages 的 entry points。
2. `execution.validate_prompt` 的返回契约是否有其他内部调用者依赖四元组形状（仅确认 `server.py` 一处调用）。
3. `PromptExecutor` 是否支持非 worker 线程调用（`main.py:354` 显示单实例长期持有；未验证 `execute()` 是否可在其他线程调用）。
4. `prompt_queue.put` 的 6 元组是否在别处（含 tests、自定义节点）被第二处构造，从而可作直连范本：本次未做全仓穷尽搜索。
5. AstroPhoto 的 `spec.action(request)` 是否能零成本改为参数化签名——需逐路由确认是否读取 `request.headers`/`request.match_info`/`request.app`（本报告仅取样 `dispatch.py:383-395`）。
6. `comfy_cli/agent/command.py` 中“运行中的 agent 是唯一写入者”的强制手段是否还有文件锁兜底，未读全该文件。
7. 宿主 `--enable-agent` 与 AstroPhoto 自带 MCP 是否在同一台机器上共存/冲突（端口、flag 名 `agent`），未验证运行时行为。
