# report-04 MCP 边界现状（只读探查）

范围：`mcp/src/astrophoto_mcp`、`mcp/tests`、`tests/packaging/test_mcp_boundary.py`、`.agents/skills/mcp-develop/SKILL.md`、`docs/modules/mcp.md`。全部为只读命令（`find`/`wc`/`rg`/读文件），未修改任何文件。

## 1) 事实与证据

### 1.1 包规模（`wc -l` 实测）

`mcp/src/astrophoto_mcp` 共 4244 行 Python，63 个 `@server.tool` 装饰点（`rg -o "@server.tool" | wc -l` = 63）。

| 单元 | 行数 | 文件数 | 实测职责 |
|---|---|---|---|
| 根（`__init__.py`/`config.py`/`discovery.py`/`server.py`） | 225 | 4 | 唯一装配点与渐进式发现 |
| `api/` 合计 | 1497 | 24 | 公开 HTTP 适配 + wire 格式校验 |
| `operations/` 合计 | 980 | 22 | 协议与 API 调用的业务组合 |
| `tools/` 合计 | 806 | 15 | 工具声明（Schema + docstring） |
| `runtime/` 合计 | 518 | 4 | 会话观测、运行日志、任务归属索引 |
| `protocol/` 合计 | 218 | 8 | MCP 侧协议原语，无 HTTP |
| `skills/` | 35（`SKILL.md`） | 1 | 产品 Skill 目录，无 Python |

`api/` 细分：`http.py` 203、`canvas.py` 145、`errors.py` 129、`status.py` 119、`workflow.py` 116、`library/` 419（`views` 151 / `client` 140 / `models` 69 / `errors` 58 / `__init__` 1）、`equipment/` 246（`client` 93 / `models` 128 / `views` 24 / `__init__` 1）、`projects/views.py` 54、`comfy.py` 31、`contracts.py` 25、`__init__.py` 1。

`operations/` 细分：`library/` 516（7 文件）、`projects/` 344（4 文件）、`equipment/` 119（4 文件）。

`tools/` 细分：`tools/library/` 294（6 文件）、`tools/schemas/` 86（5 文件）、其余根文件 426（`canvas` 138 / `projects` 91 / `equipment` 85 / `workflow` 82 / `node_tuning` 29 / `__init__` 1）。

`runtime/` 细分：`runlog.py` 300、`connections.py` 141、`task_origins.py` 76、`__init__.py` 1。

`protocol/` 细分：`pagination.py` 86、`session.py` 40、`confirmations.py` 36、`errors.py` 19、`payloads.py` 19、`annotations.py` 10、`naming.py` 7、`__init__.py` 1。

### 1.2 分层职责（证据点为函数/常量）

| 层 | 只做协议？（是/否） | 证据 |
|---|---|---|
| `protocol/` | 是 | 全是无传输依赖的原语：`annotations.py:1-10` 提示集常量；`naming.py:1-7` 名称归一；`payloads.py:1-19` 字段裁剪；`pagination.py:1-86` 游标与 `page_arguments`；`session.py:1-40` 按 `protocol_version` 选 `session`/`capability` 作用域；`confirmations.py:1-36` 预览句柄状态机；`errors.py:1-19` `CODE: English` 构造函数。唯一外部依赖是 `fastmcp`（`Context`、`ToolError`）。 |
| `operations/` | 否，做业务组合 | 签名统一为 `(client, ctx, ...)`，内部按 HTTP 名词拼参数：`operations/library/assets.py:19-47`（`client.page('assets', params, cursor, limit)`）、`operations/projects/tree.py:16-19`（`client.call('GET','projects', params={'view':'summary'})`）。同时承担分页句柄保存/恢复（`assets.py:44-47`）、目标实例绑定（`operations/library/assets.py:15-18`、`api/status.py:103-119`）。 |
| `api/` | 否，HTTP 适配 + 回执校验 | 见 1.3。 |
| `tools/` | 否，纯声明 | `tools/library/assets.py:14-24`：只声明类型化参数与 docstring，函数体一行转调 `operations.library.assets.list_assets`。`tools/library/__init__.py:9-14` 只做注册聚合。 |
| `runtime/` | 混合 | `connections.py:14-141` MCP 会话登记（无 HTTP 语义，只看 `ctx.transport`/`session_id`）；`runlog.py` 以传输错误为语义（`runlog.py:37` `_TRANSPORT_FAILURES = ("NETWORK_ERROR", "TIMEOUT")`）；`task_origins.py:1-40` 自建 sqlite 索引 `runtime/mcp/tasks.sqlite3`。 |

### 1.3 `api/` 如何调 HTTP

| 关注点 | 事实 | 证据 |
|---|---|---|
| 客户端 | `httpx.AsyncClient`，`trust_env=False`、`follow_redirects=False`，可选注入 `transport`；`HTTPSession` 在 lifespan 内复用单 client | `api/http.py:37-58` |
| URL 拼装 | `httpx.URL(base_url.rstrip('/')+'/')` 与相对路径 `join`；相对路径校验拒绝绝对路径 → `INVALID_REQUEST`；业务前缀 `PREFIX = "astrophoto/v1/"`；`route_prefix`（宿主私有实例前缀）由 `route()` 前置拼接 | `api/http.py:17-19`、`api/http.py:71-78`、`api/http.py:101-103` |
| 身份与绑定 | 请求头 `X-AstroPhoto-Instance-ID`（业务绑定）与 `X-AstroPhoto-Runtime-ID`（宿主运行身份）+ `X-AstroPhoto-Agent: 1`；响应头回验不一致抛 `TARGET_INSTANCE_MISMATCH`；非 GET 写操作前先探一次 `astrophoto/v1/status`（timeout 1.0s） | `api/http.py:19-20`、`api/http.py:105-141` |
| Cookie | 主动删除 `Cookie` 头，避免跨端口复用会话 | `api/http.py:86-88` |
| 响应解析 | 统一 `json_object()`：非 JSON 或非 dict → `INVALID_RESPONSE`；分页另用 `OpaquePage.model_validate` | `api/http.py:155-162`、`api/http.py:198-203` |
| 错误映射 | HTTP 状态码/响应头 → MCP 错误码：`X-AstroPhoto-Error-Code` / body `error.code`，白名单正则 `[A-Z][A-Z0-9_]{0,79}`，附 `stage`/`reason_code`/`request_id` | `api/errors.py:75-129` |
| 业务码重写 | `EquipmentAPI.request` 把宿主码改写为 MCP 词汇（`EQUIPMENT_VALIDATION_FAILED`→`NAME_ALREADY_EXISTS`、`EQUIPMENT_VERSION_CONFLICT`→`VERSION_CONFLICT` 等） | `api/equipment/client.py:21-46` |
| 回执校验 | 导入回执要求 `202` + `task == IMP-<op8>`，否则 `ImportOutcomeUnknown` / `IMPORT_RECEIPT_INVALID` | `api/library/client.py:20-36` |
| 宿主探测 | `inspect_host` 探 `astrophoto/v1/status`，退化为 `system_stats`；`target_binding` 返回 `[base_url, storage_instance_id]` | `api/status.py:87-119` |
| 传输日志 | 每次 `send` 记 `record_request`，重定向 httpx 日志里的私有路由 | `api/http.py:92-99`、`api/http.py:22-33` |

### 1.4 MCP 与宿主的进程关系（对"直连"决策是关键事实）

| 事实 | 证据 |
|---|---|
| MCP **已经运行在 ComfyUI 宿主进程内**：Extension `on_load` 启动 uvicorn 监听 `127.0.0.1:8765/mcp`（`ASTROPHOTO_MCP_PORT` 可改），在 `sys.path` 插入 `mcp/src` 后 `from astrophoto_mcp.server import create_http_app` | `astrophoto/host/mcp_runtime.py:151-169`、`astrophoto/host/mcp_runtime.py:41-52` |
| 依赖方向实际是 `astrophoto → astrophoto_mcp`（宿主 import MCP），MCP 侧无反向 import | `astrophoto/host/mcp_runtime.py:154`、`tests/packaging/test_mcp_boundary.py:22-30` 的反向断言 |
| `create_http_app` 需要宿主注入 `host_instance_id`、`ConnectionRegistry`、`route_prefix`、`event_sink`（宿主日志） | `mcp/src/astrophoto_mcp/server.py:81-85`、`astrophoto/host/extension.py:92` |
| 宿主把每个业务路由再注册一份私有前缀副本（`/astrophoto-instance/{uuid}/astrophoto/v1/...`），MCP 走私有前缀 | `astrophoto/api/routes.py:88-103`、`astrophoto/host/bootstrap.py:33` |
| 业务 handler 是 aiohttp 形状（`async def handler(request)` → `web.Response`），接收 `runtime` 与若干 `web.RequestKey` 上下文 | `astrophoto/api/dispatch.py:1-40`、`astrophoto/api/dispatch.py:192-217` |
| 领域服务本身是普通函数，接收 `service` 与已校验的 `call`：`list_assets(service, call) -> service.library.list_assets(...)` | `astrophoto/assets/library/routes.py:11-31` |

### 1.5 当前边界禁令（原文）

| 约束 | 位置 | 具体内容 |
|---|---|---|
| 静态导入禁令 | `tests/packaging/test_mcp_boundary.py:22-30` | 遍历 `mcp/src/**/*.py` 的 AST import，断言不得出现 `astrophoto`、`astrophoto.*`、`extension`、`extension.*` |
| 数据库禁令 | `tests/packaging/test_mcp_boundary.py:31-40` | 除 `runtime/task_origins.py` 外禁止 `sqlite3` 与 `sqlalchemy*` |
| Skill 禁令 | `.agents/skills/mcp-develop/SKILL.md:9`、`:39-43` | "MCP 不直接导入 `astrophoto`/`extension`，不访问业务数据库或文件系统内部状态"；"不得导入 `astrophoto` 或 `extension`，不得直接读写业务 SQLite/SQLAlchemy（`tests/packaging/test_mcp_boundary.py` 会阻断）"；"不在 MCP 中实现一套独立的业务规则；校验在 HTTP 边界和领域层，MCP 只做协议适配和编排" |
| 文档禁令 | `docs/modules/mcp.md:7`、`:25` | 无独立 MCP 包/CLI；"MCP 不导入 `astrophoto` 或 `extension`，素材、设备、项目、画布和工作流能力都经公开 HTTP API 取得，不读业务数据库或宿主内部实现" |
| 文档禁令 | `docs/development.md:191`、`:226` | MCP 工具"只经宿主和扩展公开 HTTP"；`test_mcp_boundary.py` 的自动门禁边界说明 |
| 字段级禁令 | `api/status.py:87-119` 的语义前提 | 库就绪、实例身份都是"探测 HTTP"得到的，而非持有对象 |

### 1.6 `mcp/tests` 对 HTTP 传输的假设（`rg` 统计）

`find mcp/tests -name "*.py" | wc -l` = 31 个文件（含 `conftest.py`）。`rg -o "httpx|aiohttp|MockTransport|ASGITransport|respx"` 命中 **250** 次；`rg -l` 命中 **16** 个文件；其中构造 `httpx.MockTransport` 路由桩的有 **15** 个文件。

| 测试文件 | httpx/传输 命中数 | 断言数（`def test_`） | 是否 MockTransport |
|---|---|---|---|
| `mcp/tests/domains/workflow/test_workflow_tools.py` | 37 | 12 | 是 |
| `mcp/tests/domains/equipment/test_equipment.py` | 25 | 13 | 是 |
| `mcp/tests/domains/library/test_imports.py` | 19 | 15 | 是 |
| `mcp/tests/runtime/host_binding/test_client.py` | 14 | 6 | 是 |
| `mcp/tests/domains/library/test_import_recovery.py` | 13 | 3 | 是 |
| `mcp/tests/runtime/host_binding/test_library_unavailable.py` | 11 | 3 | 是 |
| `mcp/tests/runtime/host_binding/test_http_identity.py` | 10 | 3 | 是 |
| `mcp/tests/domains/library/test_catalog.py` | 5 | 16 | 是 |
| `mcp/tests/runtime/logging/test_http_logging.py` | 5 | 3 | 是 |
| `mcp/tests/runtime/host_binding/test_target_discovery.py` | 5 | 1 | 是 |
| `mcp/tests/runtime/host_binding/test_instance_guard.py` | 5 | 2 | 是 |
| `mcp/tests/runtime/logging/test_log_handover.py` | 4 | 3 | 是 |
| `mcp/tests/domains/pagination/test_short_continuation.py` | 4 | 5 | 是 |
| `mcp/tests/protocol/connection/test_http_sessions.py` | 3 | 2 | 是 |
| `mcp/tests/domains/library/test_deletion.py` | 3 | 2 | 是 |
| `mcp/tests/domains/library/test_contracts.py` | 2 | 5 | 是 |
| `mcp/tests/domains/equipment/test_equipment_public_api.py` | 2 | 1 | 否（仅 import/类型） |

完全不含 HTTP 字样的测试：`test_writes` 12、`test_reads` 9、`test_runlog` 7、`test_canvas_selection` 6、`test_equipment_names` 6、`test_calibration` 5、`test_projects/test_deletion` 7、`test_subframes` 2、`test_management_skill` 2、`test_config` 2、`test_tool_registration` 1、`test_disclosure` 1、`test_entry_handshake` 1（共 14 个文件，61 个断言）。

`mcp/tests/conftest.py:12-16`：`server` fixture 直接 `create_server("http://127.0.0.1:1")`，注释明确"构造或检视该服务器时不发起 HTTP 连接"，说明工具注册层本身已与传输解耦。

### 1.7 与 `src/` 收归相关的硬编码路径

| 位置 | 内容 |
|---|---|
| `pyproject.toml`（`[tool.pytest.ini_options]`） | `pythonpath = [".", "mcp/src"]`；`norecursedirs = ["reference", "frontend", "mcp", ".venv", "dist"]` |
| `pyproject.toml`（`[tool.ruff]`） | `src = ["nodes", "mcp/src", "tests"]` |
| `astrophoto/host/mcp_runtime.py:151-153` | 运行时 `sys.path.insert(0, Path(__file__).parents[2] / "mcp" / "src")` |
| `scripts/release.py:110-111`、`:130-131` | Registry 必需文件清单与前缀白名单写死 `mcp/src/astrophoto_mcp/...`；前缀不匹配即 `ValueError: Unexpected Registry content` |
| `tests/packaging/test_contents.py:30`、`:37-38`、`:68-81` | 泄漏样例路径、必需文件断言、安装后 `sys.path.insert(installed/"mcp"/"src")` 与 `create_http_app(...)` 冒烟 |
| `scripts/api_inventory.py:19` | 直接 `from astrophoto_mcp.server import create_server` 生成 `docs/api/inventory.json` |
| `docs/development.md:19`、`:70`、`:214` | 目录说明与 ruff 命令字面量 `mcp/src mcp/tests` |

## 2) 对本需求的直接含义

### 2.1 改成直接 import `astrophoto` 会触动哪几层

| 层 | 行数 | 直连后 | 原因 |
|---|---|---|---|
| `api/http.py` | 203 | **删除或整体重写** | 唯一传输实现（client、URL join、header 绑定、`raise_for_status`、`json_object`）在进程内无对应物 |
| `api/errors.py` | 129 | **重写** | `http_error`/`error_details`/`error_request_id`/`error_evidence` 全部读 `httpx.Response`；`write_result_unconfirmed` 用 `status >= 500` 判定写结果不明，直连后需改用领域异常的 `FailureEvidence`（`astrophoto/core/errors.py` 的 `FailureEvidence` 已存在，见 `astrophoto/api/dispatch.py:80-98`） |
| `api/status.py` | 119 | **重写** | `inspect_host` 是 HTTP 探测；直连后"库就绪"应直接读 `StorageRuntime` 状态机（`docs/modules/mcp.md:17` 已声明两者是不同状态） |
| `api/library/` + `api/equipment/` + `api/projects/` client | 约 400 | **重写为服务调用适配** | 现状是"路由字符串 + query 参数 + wire 模型校验"。`views.py`/`models.py`（约 402 行）的大部分是宿主 JSON 形状的 pydantic 校验，直连后由领域层已保证类型，属可删的重复校验 |
| `api/canvas.py`、`api/workflow.py` | 261 | **保留但改基类** | 目标是宿主原生端点与工作流路由，走的是 ComfyUI 自己的 HTTP（`canvas/`、`workflow/status`），不是 `astrophoto` 业务模块；直连 `astrophoto` 不覆盖这部分 |
| `operations/` | 980 | **逐函数改写签名** | 全部以 `client.call(method, route, params/body)` 表达意图，直连后要改为领域服务函数；分页、目标绑定、回执校验三处逻辑需重新落位 |
| `protocol/` | 218 | **基本保留** | 不依赖 HTTP；`confirmations`/`pagination`/`session` 依赖 MCP `Context`，与传输无关 |
| `runtime/connections.py` | 141 | **保留** | 只看 `ctx.transport`/`session_id` 与 uvicorn ASGI scope，与业务传输无关 |
| `runtime/runlog.py` | 300 | **小改** | `_TRANSPORT_FAILURES`（`:37`）与 `HostTransportError`（`api/errors.py:50-51`）的分类语义要换成领域错误；事件 sink 已是进程内回调（`astrophoto/host/mcp_runtime.py:17-38`） |
| `runtime/task_origins.py` | 76 | **可删** | 它存在的唯一理由是把 `operation_id` 绑到"可能不是本实例"的远端宿主（`docs/modules/mcp.md:12`）；直连后归属即当前进程，`query_origin` 的跨实例回查不再需要 |
| `tools/` | 806 | **基本不变** | 仅声明；`tools/library/assets.py:44-45` 只转调 operations 签名 |
| `server.py:42-85` | 44 | **重写装配** | `direct_url(url)` 分支、`httpx.AsyncBaseTransport` 参数、`HTTPSession` lifespan 都要替换为宿主对象注入 |

### 2.2 哪些测试要重写

| 判定 | 文件数 | 断言数 | 说明 |
|---|---|---|---|
| 必须重写成"直连 + 领域替身" | 15（1.6 表中 MockTransport 文件） | 96 | 现有桩全部按 HTTP 路径/状态码/头构造响应（如 `test_catalog.py` 的目录页、`test_imports.py` 的 `202 + IMP-` 回执），直连后这些输入形态不存在 |
| 断言会失去意义、需改写或删除 | 至少 6（`test_http_identity` 3、`test_instance_guard` 2、`test_target_discovery` 1、`test_http_sessions` 2、`test_client` 6、`test_library_unavailable` 3） | 17 | 这些测的正是"跨实例身份校验/目标发现"，直连后语义变为对象身份比较 |
| 可保留 | 14（1.6 末段列出）+ `test_equipment_public_api` | 61 | 只测 Schema、命名、分页原语、发现、Skill、配置 |
| 需新增 | — | — | 边界测试必须反转：从"禁止 import"改为"禁止绕过领域层直接写库/直接拼 SQL" |

### 2.3 必须先解决的约束

| 约束 | 现状证据 | 直连后的具体问题 |
|---|---|---|
| **进程与宿主生命周期** | MCP 已在宿主进程内（1.4），监听由 `McpRuntime` 独占端口，启动失败只记状态不阻断 Extension（`docs/modules/mcp.md:11`） | 直连不减少进程，但要求 `create_server` 拿到活的 `Runtime`。库未打开时（`not_open`/`opening`）当前靠 HTTP 状态文案给出下一步（`api/status.py:35-46` 的 `NEXT_ACTION`），直连需换成读存储状态机的等价映射，否则用户失去"打开面板"指引 |
| **事务边界** | 每个 HTTP 请求由 `dispatch.observe` 生成独立 `request_id`、`Correlation` 与事务生命周期（`astrophoto/api/dispatch.py:152-217`）；写操作的结果不明判定依赖 5xx（`api/errors.py:70-73`） | 直连后一次 tool 调用是"一个事务还是多个"必须显式规定；跨多次服务调用的组合操作（如 `operations/projects/tree.py` 先读 project 再读写 node）目前是多个 HTTP 事务，直连若无显式事务会产生中间态可见性差异 |
| **会话/并发** | MCP 侧有 128 会话上限与命令去重（`runtime/connections.py:7-8`、`:19-32`）；`protocol/session.py:8-16` 按 `protocol_version` 切 `session`/`capability` 作用域 | 领域层是同步 sqlite/sqlalchemy（`astrophoto/api/dispatch.py:12-17` 见 `sqlite3`、`sqlalchemy.exc`、`filelock`），MCP 层是 asyncio。直连必须明确是否 `asyncio.to_thread`，否则阻塞事件循环 |
| **环境/只本机策略** | `LocalOnly` 中间件校验 Host 头、拒绝 Origin/Forwarded、要求回环对端（`astrophoto/host/mcp_runtime.py:65-87`） | 直连不会删除该策略（HTTP 端点仍需保留给客户端），但"MCP 内部走 HTTP"这一层若取消，私有路由前缀 `/astrophoto-instance/{uuid}/`（`astrophoto/api/routes.py:88-103`）的唯一消费者就只剩 MCP 自己 —— 需确认是否保留 |
| **错误码** | MCP 把宿主码改写为自己的词汇（`api/equipment/client.py:21-46`），并用 `CODE: English` 直出（`.agents/skills/mcp-develop/SKILL.md:31`） | 直连后来源变成 `StorageError.code` + `FailureEvidence(stage, reason_code)`。需要一张 `StorageError → MCP code` 的映射表并补测试，否则 Agent 侧错误码会变 |
| **删除确认与实例绑定** | `deletion_binding` 用 `(base_url, storage_instance_id)` 绑定预览句柄（`operations/library/assets.py:15-18`） | 直连后 `base_url` 无意义，句柄仍需绑定"哪个存储实例"以防宿主重启/换数据根 |
| **任务归属索引** | `runtime/task_origins.py:11-13` 建 `runtime/mcp/tasks.sqlite3` 存 `task → identity, operation` | 直连后如果仍要支持"提交后进程重启再查"，要么保留该索引，要么改用领域层已有的任务表 —— 两条路都改变 `test_mcp_boundary.py` 的第二条断言 |
| **文档/门禁一致性** | 5 处明文禁令（1.5 表） | 任选直连路线，这 5 处必须先改，否则 `pytest tests/packaging` 与文档巡检必然失败 |

### 2.4 两个决策的可行解（仅陈述现状允许的形态，不含选型建议）

1. `src/` 收归：`mcp/src/astrophoto_mcp` 与 `astrophoto` 变成 `src/astrophoto_mcp` + `src/astrophoto` 只需改路径字面量（1.7 表中 6 处 + 3 个配置文件），与直连决策互不阻塞。
2. MCP 薄包装：`tools/`（806 行）+ `protocol/`（218 行）已是薄包装形态（`tools/library/assets.py:44-45` 单行转调、`conftest.py:12-16` 无连接即可装配），可整体保留；`api/` 1497 行与 `operations/` 980 行中约 1300 行是为 HTTP 形状存在的适配与校验。

## 3) 代价、风险与前置条件

| 项 | 量级 | 依据 |
|---|---|---|
| 直接删除的适配代码 | 约 1400–1900 行（`api/` 1497 + `operations/` 980 中依赖 HTTP 名词的部分 + `runtime/task_origins.py` 76） | 2.1 表 |
| 需重写的测试断言 | 96（15 文件）+ 17（6 文件）= 113 条 | 1.6 表逐文件计数 |
| 需同步的文档/Skill | 5 处（`docs/modules/mcp.md:7,25`、`.agents/skills/mcp-develop/SKILL.md:9,39-43`、`docs/development.md:191,226`）+ `docs/api/mcp/contracts.md` 生成链（`tests/packaging/test_api_inventory.py:85-134`） | 1.5 表 |
| 风险：绕过领域层 | 高 | 现有 `astrophoto` 的写路径绑定 `change_log`、`REVISION_CONFLICT`、`filelock`（`astrophoto/api/dispatch.py:12-17`、`astrophoto/equipment/writes.py`），直连若调更内层的函数会丢这些保证；`test_mcp_boundary.py` 反转后需要一条新断言来替代 |
| 风险：身份校验退化 | 中 | `X-AstroPhoto-Instance-ID` / `X-AstroPhoto-Runtime-ID` 双校验（`api/http.py:105-141`）是"写可能未生效"判定的基础；进程内用对象身份可等价，但 `write_result_unconfirmed` 的语义要重新推导 |
| 风险：画布/工作流仍必须走 HTTP | 中 | `api/canvas.py`、`api/workflow.py`（261 行）打的是宿主原生端点（`canvas/`、`workflow/status`），不是 `astrophoto` 业务模块；直连只覆盖 business 部分，MCP 会同时存在两种调用方式 |
| 前置条件：界定"业务模块"边界 | 必须 | 需要一份明确清单：哪些能力调 `astrophoto` 领域函数，哪些仍走宿主 HTTP。现状可依据 `astrophoto/api/routes.py:53-77` 的 group 划分（`storage`/`import`/`fits`/`preview`/`device`/`train`/`direct-import`/`library`/`project`/`catalog`/`canvas`） |
| 前置条件：事务与线程模型 | 必须 | 见 2.3 第三行 |
| 前置条件：错误码映射表 | 必须 | 见 2.3 第五行；同时要覆盖 `docs/modules/diagnostics.md#错误契约` 与 `tests/packaging/test_error_catalog_translations.py:32-40` 的双语要求 |
| 前置条件：`src/` 路径迁移先行 | 建议 | 1.7 表中 `scripts/release.py:130-131` 的白名单与 `tests/packaging/test_contents.py:68-81` 的安装后冒烟会同时被两个决策改动；先做路径迁移可避免两次改同一批断言 |
| 可延后 | — | `protocol/`、`tools/`、`runtime/connections.py` 与本次两个决策无关，不建议顺带重构 |

## 4) 未核实事项

1. **领域层是否可直接同步调用**：`astrophoto/assets/library/service.py`、`astrophoto/equipment/writes.py` 等是否要求 `web.Request` 或 `Runtime` 之外的上下文（当前只读到 `routes.py` 的 `service.library.*` 调用形态），未完整阅读。
2. **`asyncio.to_thread` 是否需要**：`astrophoto/api/dispatch.py` 内是否已把同步 DB 调用下沉到线程池，未核实（只读前 260 行）。
3. **`docs/api/inventory.json` 的 `mcp` 段是否落盘**：`tests/packaging/test_api_inventory.py:85-134` 引用 `snapshot['mcp']`，快照文件的生成与提交方式未核实。
4. **真实客户端兼容验证状态**：`docs/modules/mcp.md:1`、`:11` 标注客户端兼容与真实宿主界面"待验收"，`mcp/tests` 是否可以视为传输无关的等价证明未核实。
5. **`route_prefix` 私有路由的其他消费者**：除 MCP 外是否有前端或其他客户端使用 `/astrophoto-instance/{uuid}/` 前缀，未核实（`astrophoto/api/routes.py:88-103` 只证明注册逻辑）。
6. **`skills/` 的加载在 `src/` 迁移后是否仍有效**：`server.py:29` 用 `Path(__file__).with_name("skills")`，路径相对模块，迁移后应仍成立，但 `scripts/release.py:111` 的白名单需同步，未验证实际打包结果。
7. **`mcp/tests` 当前全量是否通过**：本次为只读探查，未运行 pytest，测试计数来自源文件静态统计而非运行结果。
