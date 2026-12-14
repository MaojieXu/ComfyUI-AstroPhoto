# 报告 08：MCP 特殊能力归属判定

范围：实例管理、任务追踪、跨实例查询、画布/工作流操作、会话与确认、分页续页、日志。
方法：只读源码与文档。标注约定：**【F】事实**（带 `path:line`）、**【I】推断**、**【R】建议**。

---

## 结论摘要

**【F】** 六项能力里，只有三件是"只能由 MCP 拥有"的：会话/能力句柄状态（`src/astrophoto/mcp/protocol/session.py:8-39`）、工具发现入口（`src/astrophoto/mcp/discovery.py:67-94`）、以及 MCP 自己监听的 socket 上的回环/Host 校验（`src/astrophoto/host/mcp_runtime.py:68-90`）。其余能力的事实源全部已在后端或宿主：实例身份（`src/astrophoto/storage/locations.py:63-67`）、作业记录（`src/astrophoto/database/models.py:51-66`）、画布页面与命令票（`src/astrophoto/host/canvas_bridge.py:11-13`、`src/astrophoto/workflow/canvas/service.py:25-86`）、工作流文件（`src/astrophoto/host/workflow_files.py:13-28`）、ComfyUI 作业（`src/astrophoto/host/queue.py:26-33`）、确认令牌（`src/astrophoto/equipment/impact.py:19-22,59-62`）、日志文件（`src/astrophoto/mcp/runtime/runlog.py:1-6`）。

**【F】** 唯一"只因为 MCP 走 HTTP 才存在"的机制是随机实例前缀加镜像路由：前缀在 `src/astrophoto/host/bootstrap.py:33` 生成，镜像注册只在 `runtime.mcp` 存在时发生（`src/astrophoto/api/routes.py:92-97`），唯一消费者是 MCP 的 `HTTPSession.route_prefix`（`src/astrophoto/mcp/api/http.py:101-102`）。进程内整合后该机制整体失去存在理由。

**【F】** MCP 侧存在三类可删的重复：回执二次校验（`src/astrophoto/mcp/api/workflow.py:12-20` 对 `src/astrophoto/workflow/execution/service.py:15-26`；`src/astrophoto/mcp/api/canvas.py:85-93` 对 `src/astrophoto/workflow/canvas/routes.py:82-85`）、分页二次包装（`src/astrophoto/mcp/protocol/pagination.py:58-70` 对 `src/astrophoto/equipment/pagination.py:22-33`）、名称键第三份实现（`src/astrophoto/mcp/protocol/naming.py:6-7` 对 `src/astrophoto/equipment/rules.py:8-9`、`src/astrophoto/assets/catalog/rules.py:50`）。

**【R】** 判定方向：实例绑定、任务追踪、画布/工作流、确认令牌、日志落地全部归后端；MCP 只保留"协议驱动的薄壳"——工具名与入参 schema、会话级能力句柄生命周期、回执到工具错误的语义映射。

---

## 特殊能力现状

### 1 实例绑定与镜像路由

**随机实例前缀**

- **【F】** `Runtime` 在构造时生成两个随机量：`runtime_instance_id`（`src/astrophoto/host/bootstrap.py:32`）和 `mcp_route_prefix = /astrophoto-instance/{uuid4}`（`src/astrophoto/host/bootstrap.py:33`）。
- **【F】** 路由注册阶段把每个非 `mcp` 组、非 `/canvas/socket` 的 RouteSpec 额外挂在私有前缀下（`src/astrophoto/api/routes.py:92-97`），并给私有副本套一层更严的准入（`src/astrophoto/api/routes.py:107-115`）。
- **【F】** 私有准入要求四件事同时成立：`direct_local_request`、`X-AstroPhoto-Agent` 单值 `1`、`X-AstroPhoto-Runtime-ID` 单值等于本 runtime、无 `Origin` 与 `Sec-Fetch-Site`（`src/astrophoto/api/routes.py:127-131`）。
- **【F】** MCP 请求侧把前缀拼进路径（`src/astrophoto/mcp/api/http.py:101-102`），并把这串路径从 httpx 日志里脱敏（`src/astrophoto/mcp/api/http.py:25-33`）。
- **【I】** 前缀与镜像的唯一使用者是 MCP 客户端；浏览器入口（无前缀）不受影响，因此"镜像"没有第二消费者。

**实例身份头**

- **【F】** 头名常量集中在 `src/astrophoto/mcp/api/http.py:19-20`（`X-AstroPhoto-Instance-ID`、`X-AstroPhoto-Runtime-ID`）。
- **【F】** MCP 侧三种写法：GET 只带 runtime 头且要求路径在 `astrophoto/v1/` 下（`src/astrophoto/mcp/api/http.py:110-118`）；写操作前先做一次 `/status` 探针确认身份（`src/astrophoto/mcp/api/http.py:136-139`）；响应头与期望不符即报"写入可能未确认"（`src/astrophoto/mcp/api/http.py:104-108`）。
- **【F】** 业务实例身份（`X-AstroPhoto-Instance-ID`）的校验全部在拥有 storage 的一侧：
  - typed 分发 `check_instance`（`src/astrophoto/api/dispatch.py:363-367`）；
  - native 路由的 runtime 头校验与回显（`src/astrophoto/api/dispatch.py:222-229`、`256-258`）；
  - typed 路由的 runtime 头校验与回显（`src/astrophoto/api/dispatch.py:444-449`、`492-496`）；
  - 画布 agent 入口（`src/astrophoto/workflow/canvas/routes.py:180-182`）；
  - 工作流执行入口（`src/astrophoto/workflow/execution/routes.py:44-48`）；
  - 进程内设备查询（`src/astrophoto/host/mcp_runtime.py:95-100`）。
- **【F】** MCP 侧把"期望实例"当协议状态携带：`expected_instance` 与当前绑定不一致即拒绝（`src/astrophoto/mcp/api/http.py:124-133`），绑定值来自后端 `/status` 的 `storage_instance_id`（`src/astrophoto/mcp/api/status.py:87-119`；模型字段 `src/astrophoto/mcp/api/status.py:58-75`）。

**回环校验**

- **【F】** 后端三档：`loopback`（`src/astrophoto/api/security.py:11-19`）、`trusted_deployment`（`src/astrophoto/api/security.py:21-25`）、`direct_local_request`（`src/astrophoto/api/security.py:27-42`，检查对端、Host、`Forwarded`、`Sec-Fetch-Site`、`Origin`）。
- **【F】** MCP 监听器有自己的准入：`LocalOnly` 强制 `Host` 恰为 `127.0.0.1:{MCP_PORT}`、拒绝 `Origin`/`Forwarded`/`X-Forwarded-*`/`Sec-Fetch-Site`、对端必须是回环（`src/astrophoto/host/mcp_runtime.py:68-90`）。端口由 `ASTROPHOTO_MCP_PORT` 解析成模块级常量（`src/astrophoto/host/mcp_runtime.py:44-55`）。
- **【F】** MCP 用 `direct_url`（`src/astrophoto/mcp/config.py:28-38`）决定是否注册业务工具面（`src/astrophoto/mcp/server.py:65-76`）。
- **【F】** 宿主侧"是否允许启动 MCP"由 `trusted_deployment` 加 TLS 参数共同决定（`src/astrophoto/host/extension.py:86`）。

### 2 任务追踪

- **【F】** MCP 自有的任务归属索引位于数据根内：`runtime/mcp/tasks.sqlite3`（`src/astrophoto/mcp/runtime/task_origins.py:12,16-17`），表结构 `tasks(task, identity, operation)`（`src/astrophoto/mcp/runtime/task_origins.py:13`）。
- **【F】** 写入先于提交（`add_subframes` 先 `origins.record` 再 POST，`src/astrophoto/mcp/operations/library/imports.py:68-77`）；`record` 内部先取当前实例身份并比对（`src/astrophoto/mcp/runtime/task_origins.py:57-62`），身份不符抛 `TARGET_INSTANCE_MISMATCH`。
- **【F】** 查询时身份不符抛 `TASK_ORIGIN_UNAVAILABLE`（"原存储不可用"），无记录返回 `None` 交给调用方按宿主状态解析（`src/astrophoto/mcp/runtime/task_origins.py:64-76`）。
- **【F】** 该文件是 MCP 目录内唯一被允许导入 `sqlite3` 的文件，由 packaging 测试强制（`tests/packaging/test_library_architecture.py:93-108`）。
- **【F】** 后端已自带同样映射：短任务号是 `storage_operations` 的别名行 `LibraryRecord(id="IMP-…", kind="catalog_task")`（写入 `src/astrophoto/storage/operations.py:73-96`，模型 `src/astrophoto/database/models.py:51-66`），解析入口 `resolve_catalog_task`（`src/astrophoto/storage/operations.py:111-132`），状态入口 `catalog_status` 直接接受 `IMP-`（`src/astrophoto/assets/imports/service.py:95-97`），HTTP 契约 `GET /library/catalog-import/{id}`（`src/astrophoto/assets/imports/routes.py:63`）。
- **【F】** 任务号生成规则在后端与 MCP 各写一遍：后端 `src/astrophoto/assets/imports/service.py:89-93`，MCP `src/astrophoto/mcp/runtime/task_origins.py:61`、`src/astrophoto/mcp/api/library/client.py:19-22`。
- **【I】** `tasks.sqlite3` 的唯一增量信息是"这个任务由哪个 storage instance 接受"；`IMP- → operation` 这一半后端已经拥有，且以 `LibraryRecord` 与外键关系存在，严格强于 MCP 的平表。
- **【I】** 该表的可迁移性受限：它放在 `data_home/runtime/mcp/` 下（同一数据根），而数据根被清空/替换时"归属实例"这一事实本身也随之消失；因此它的价值只在"同一数据根位置先后被不同实例使用"的窗口内成立。

### 3 跨实例查询

- **【F】** 当前不存在跨实例能力：一个 `McpRuntime` 只持有一个 `host_url`（`src/astrophoto/host/mcp_runtime.py:112-121`），启动时构造客户端与服务器（`src/astrophoto/host/mcp_runtime.py:180-183`），socket 硬绑 `127.0.0.1:MCP_PORT`（`src/astrophoto/host/mcp_runtime.py:185-190`），端口占用即失败（`src/astrophoto/host/mcp_runtime.py:199-215`）。
- **【F】** 文档明确"服务绑定启动它的宿主，不提供跨实例发现或切换"（`docs/modules/mcp.md:9`）。
- **【F】** `equipment_get` 的实例绑定阻止跨实例的方式是：注入的 lookup 在同一进程内比较 `instance_id != storage.workspaces.instance_id`，不等就返回 `None`（`src/astrophoto/host/mcp_runtime.py:92-108`），调用方随即回退 HTTP 解析（`src/astrophoto/mcp/operations/equipment/records.py:29-47`）。回退目标仍是同一 `base_url`，因此不会跨实例，只是放弃进程内通道。
- **【F】** 后端没有任何实例注册表：身份只存在于工作区清单与数据库（`src/astrophoto/storage/locations.py:63-72`、`src/astrophoto/database/manager.py:144-188`），`/status` 单点暴露当前实例（`src/astrophoto/system/status.py:59-78`、路由 `src/astrophoto/system/routes.py:68-70`）。
- **【I】** 支持跨实例需要：例举多个宿主的目录、跨进程凭据、以及写入授权模型。当前安全模型是单用户回环（`src/astrophoto/api/security.py:21-25`），没有可比拟的凭据层。
- **【R】** 不建议支持跨实例查询。若未来要做，正确落点是后端的实例目录服务，而不是 MCP 内部的连接池；MCP 只应消费该目录。

### 4 画布与工作流操作

**事实源**

- **【F】** 画布页面集合与节点作用域集合在进程内的 `CanvasBridge`（`src/astrophoto/host/canvas_bridge.py:11-13`，注册 `:15-22`，断开清理 `:48-49`）。
- **【F】** 命令票与回执在 `CanvasBroker`（`src/astrophoto/workflow/canvas/service.py:25-86`），未知/超时一律降级为 `unconfirmed`（`src/astrophoto/workflow/canvas/service.py:58-72`，定时兜底 `:55-57`、断开降级 `:83-86`）。
- **【F】** 浏览器 socket 入口 `GET /canvas/socket`（`src/astrophoto/workflow/canvas/routes.py:72-147`），回执在 `on_reply` 中做工作流清单与节点检查（`:78-147`）。
- **【F】** Agent 命令入口在 `src/astrophoto/workflow/canvas/routes.py:175-250`，路由表 `src/astrophoto/workflow/canvas/routes.py:253-268`。
- **【F】** 工作流文件根来自宿主公共用户目录，仅在 `trusted_local` 时设置（`src/astrophoto/host/extension.py:79-82`），路径包含校验在 `workflow_path`（`src/astrophoto/host/workflow_files.py:13-28`），命令侧校验 `validate_workflow_command`（`src/astrophoto/workflow/canvas/workflows.py:10-25`）。
- **【F】** 作业事实在 ComfyUI 队列，经公开 API 读取：`GET /api/jobs/{id}`、`POST /api/jobs/{id}/cancel`、`HEAD /view`（`src/astrophoto/host/queue.py:26-33`），目标地址取接受连接的本地 socket 而不是 `Host` 头（`src/astrophoto/host/queue.py:10-15`）。
- **【F】** 作业状态的业务投影、取消与产物解析在后端（`src/astrophoto/workflow/execution/service.py:55-116`），路由 `src/astrophoto/workflow/execution/routes.py:88-95`。

**MCP 侧当前只做三件事**

- **【F】** 目标选择（多页面歧义/未确认时报 `CANVAS_TARGET_AMBIGUOUS`/`CANVAS_TARGET_UNCONFIRMED`）：`src/astrophoto/mcp/api/canvas.py:121-134`。
- **【F】** 画布回执结构校验：`src/astrophoto/mcp/api/canvas.py:22-26,85-93`。
- **【F】** 工作流提交回执校验：`src/astrophoto/mcp/api/workflow.py:12-20`，状态/取消/产物校验 `src/astrophoto/mcp/api/workflow.py:76-116`。

**重复点**

- **【F】** 提交回执规则两份：后端 `src/astrophoto/workflow/execution/service.py:15-26` 与 MCP `src/astrophoto/mcp/api/workflow.py:12-20`（字段与判定条件逐条一致）。
- **【F】** 命令入口把回执交给 `broker.dispatch` 前只做路径与体积校验（`src/astrophoto/workflow/canvas/routes.py:234-250`）。
- **【F】** 画布回执规则两份：后端 `CanvasReceipt` 校验（`src/astrophoto/workflow/canvas/routes.py:82-85`，模型 `src/astrophoto/workflow/canvas/schemas.py`）与 MCP `CommandReceipt`（`src/astrophoto/mcp/api/canvas.py:22-26,85-93`）。
- **【F】** 工作流清单清单校验在后端（`src/astrophoto/workflow/canvas/workflows.py:27-43`），MCP 侧另有节点搜索分页规则（`src/astrophoto/mcp/api/canvas.py:56-76`）。
- **【F】** 上下文依赖的反向引用已存在：画布断开时后端主动去取 `runtime.mcp.connections` 清理（`src/astrophoto/workflow/canvas/routes.py:135-141`），即后端已知 MCP 内部对象。

**边界判定依据（谁必须经宿主公开 API）**

- **【F】** 作业必须经 ComfyUI 公开 API：`HostQueue` 刻意用接受连接的 socket 构造 origin（`src/astrophoto/host/queue.py:10-15`），未触碰宿主内部对象。
- **【F】** 工作流文件与画布都必须经后端：文件有容器校验（`src/astrophoto/host/workflow_files.py:20-28`），画布命令必须经浏览器转发（`src/astrophoto/workflow/canvas/service.py:38-40` 要求在线的 page）。
- **【I】** MCP 与后端同进程，`/canvas/**`、`/workflow/**` 这些端点本身没有跨进程价值；整合只需把这些端点替换为等价的进程内调用，事实源不变。

### 5 确认句柄与分页

**确认句柄**

- **【F】** MCP 生命周期 600 秒（`src/astrophoto/mcp/protocol/confirmations.py:11`），`preview` 生成 32 位十六进制随机码（`src/astrophoto/mcp/protocol/confirmations.py:14-20`），`confirm` 要求同时给出 `confirmation` 与 `confirmed`，并逐项比对 `target`、`expires` 与 identity（`src/astrophoto/mcp/protocol/confirmations.py:22-35`）。
- **【F】** 后端已有自己的影响回执令牌：设备/组的影响回执是内容哈希（`src/astrophoto/equipment/impact.py:19-22`），删除时重算比对（`src/astrophoto/equipment/impact.py:59-62`，入口 `src/astrophoto/equipment/devices/routes.py:22`）；素材侧为 `confirmation_token` 加修订/绑定比对（`src/astrophoto/assets/catalog/service.py:179-212`）。
- **【F】** MCP 把后端令牌塞进自己的句柄再取出使用（`src/astrophoto/mcp/operations/equipment/deletion.py:14-24` 存 `token`，`:36-38` 取出随 DELETE 提交）。
- **【F】** 删除未确认时的"先查原目标"补偿写死在 MCP：`src/astrophoto/mcp/operations/equipment/deletion.py:39-48`；判定函数 `src/astrophoto/mcp/api/errors.py:66-71`。

**分页续页**

- **【F】** 后端游标自带指纹与不透明编码：`sha256([table, sort, filters])`（`src/astrophoto/equipment/pagination.py:22-23`），校验失败抛 `invalid_cursor`（`src/astrophoto/equipment/pagination.py:24-33`），编码 `base64.urlsafe` 去填充（`:42-43`）。
- **【F】** MCP 再包一层：`fingerprint(dumps(scope))` 生成 cursor token（`src/astrophoto/mcp/protocol/pagination.py:58-70`），`prepare_query` 把 token 解回后端 `after` 参数（`:76-81`），`page_with_cursor` 替换后端 `next`（`:83-86`）。
- **【F】** 续页句柄（`continue_with`）是会话状态里的随机码，记录 `tool`、`target`、`identity`、`arguments`、`cursor`，600 秒过期（`src/astrophoto/mcp/protocol/pagination.py:15,36-56`），加载时逐项比对（`:26-33`），且禁止与筛选条件同时提供（`:18-24`）。
- **【F】** 无协商协议时 `set_state` 抛 `SESSION_SCOPE_UNAVAILABLE`，分页降级为 `continuation_unavailable`（`src/astrophoto/mcp/protocol/pagination.py:49-54`），但确认句柄直接失败（`src/astrophoto/mcp/protocol/confirmations.py:18`）。
- **【F】** 会话状态两套实现：老协议用 `ctx.get_state/set_state`，新协议用 `ctx.fastmcp._astrophoto_short_state` 进程级字典，上限 1024 条（`src/astrophoto/mcp/protocol/session.py:8-39`）。
- **【F】** 名称键三份实现：`src/astrophoto/mcp/protocol/naming.py:6-7`、`src/astrophoto/equipment/rules.py:8-9`、`src/astrophoto/assets/catalog/rules.py:50`；MCP 还用它在客户端复核后端返回的名字（`src/astrophoto/mcp/operations/equipment/records.py:43-44`）。
- **【F】** 请求整形层 `compact`/`patch`/`capture_fields`/`resource`（`src/astrophoto/mcp/protocol/payloads.py:6-19`）与后端 schema 的字段名、默认值、可空语义重复。
- **【F】** 工具提示常量（`src/astrophoto/mcp/protocol/annotations.py:5-10`）是纯 MCP 协议内容，没有后端对应物。

### 6 日志

- **【F】** MCP 不持有日志文件，注释直接写明"owns no log file"，事件交给宿主 sink（`src/astrophoto/mcp/runtime/runlog.py:1-6`），sink 适配器在 `src/astrophoto/host/mcp_runtime.py:25-42`。
- **【F】** 工具级事件的 outcome 到诊断字段的映射在 MCP（`src/astrophoto/mcp/runtime/runlog.py:59-77,143-181`），HTTP 请求事件在 `:95-121`。
- **【F】** 宿主会话日志读取在后端（`src/astrophoto/system/routes.py:25-34`）。
- **【F】** 诊断类 MCP 工具已移除（`docs/modules/mcp.md:23`），但发现层仍声明 `diagnostics` 分类（`src/astrophoto/mcp/discovery.py:11,19,55-56`），实际没有对应工具模块（`src/astrophoto/mcp/tools/` 无该文件）。
- **【F】** 由此留下两处无消费者：授权策略 `diagnostics_read`（`src/astrophoto/api/security.py:77-79,93`）没有路由使用（后端诊断路由全部用 `diagnostics_write`，`src/astrophoto/system/routes.py:71-81`）；`RUNTIME_VERIFIED` 只被私有镜像路由设置（`src/astrophoto/api/routes.py:112`），只被上述死策略读取（`src/astrophoto/api/security.py:79`）。

---

## 逐项归属判定（表）

| 能力 | 当前事实源（证据） | 判定 | 依据 |
| --- | --- | --- | --- |
| 随机实例前缀 + 镜像路由 | 前缀 `host/bootstrap.py:33`；注册 `api/routes.py:92-97`；消费 `mcp/api/http.py:101-102` | **删除（移交后无归属，直接移除）** | 状态所有者是宿主且无实际状态；安全边界由路由准入本身提供（`api/routes.py:127-131`），进程序内调用后无跨进程入口需要隔离 |
| 私有准入（Agent/Runtime 头 + 无 Origin） | `api/routes.py:127-131` | **删除** | 与 typed dispatch 的 runtime 头检查重复（`api/dispatch.py:444-449`）；镜像删除后无消费者 |
| 实例身份头（Instance/Runtime） | 生成 `mcp/api/http.py:19-20`；校验 `api/dispatch.py:363-367`、`workflow/execution/routes.py:44-48`、`workflow/canvas/routes.py:180-182`、`host/mcp_runtime.py:95-100` | **拆分**：校验留后端（已是）；MCP 侧的 `expected_instance` 记忆退化为一次 `getattr` | 身份状态由后端拥有（`storage/locations.py:63-67`）；失败恢复（重置/关库）由后端生命周期拥有（`storage/lifecycle.py:321-334`）；MCP 侧记忆只是跨调用协议状态 |
| 回环校验（含 `LocalOnly`） | `api/security.py:11-42`；`host/mcp_runtime.py:68-90`；`mcp/config.py:28-38` | **拆分**：宿主部署判定留后端；MCP 监听 socket 的准入留 MCP | 谁监听谁负责入口校验；MCP 仍对外提供 `/mcp` 端点 |
| 任务追踪（`IMP-` → operation） | 后端 `storage/operations.py:73-132`、`assets/imports/service.py:95-97` | **移交后端（已完成）**，MCP 侧映射删除 | 状态由业务库拥有（`database/models.py:51-66`）；失败恢复由后端调度器拥有 |
| 任务归属实例（tasks.sqlite3） | `mcp/runtime/task_origins.py:12-77`；测试白名单 `tests/packaging/test_library_architecture.py:93-108` | **移交后端**（转移到 `data_home/runtime/` 下由后端写入）或**显式废弃** | 归属信息必须与数据根生命周期对齐；只有后端知道关库/重置/替换（`storage/lifecycle.py:321-334`） |
| 跨实例查询 | 不存在（`host/mcp_runtime.py:112-121,185-190`；`docs/modules/mcp.md:9`） | **保持不支持** | 无实例目录、无跨进程凭据；单用户回环是本项目的安全模型（`api/security.py:21-25`） |
| 画布命令（apply/inspect/find） | 页面 `host/canvas_bridge.py:11-22`；票据 `workflow/canvas/service.py:25-86`；入口 `workflow/canvas/routes.py:175-250` | **移交后端**，MCP 只保留工具签名 | 画布状态在浏览器页面，后端已拥有转发与票据；MCP 不持有任何图状态 |
| 工作流文件（list/get/save/rename/delete） | 根 `host/extension.py:79-82`；容器 `host/workflow_files.py:13-28`；校验 `workflow/canvas/workflows.py:10-43` | **移交后端** | 文件是后端/宿主产物；路径安全边界由后端拥有 |
| 作业状态/取消/产物 | `host/queue.py:26-33`；`workflow/execution/service.py:55-116`；`workflow/execution/routes.py:88-95` | **移交后端** | 事实源是 ComfyUI 队列；必须经宿主公开 API（`host/queue.py:10-15`） |
| 画布/提交回执结构校验 | MCP `mcp/api/canvas.py:85-93`、`mcp/api/workflow.py:12-20`；后端 `workflow/canvas/routes.py:82-85`、`workflow/execution/service.py:15-26` | **移交后端**，MCP 端删除 | 后端已做同规则校验且是回执生成者；MCP 端重复无法带来新保护 |
| 确认句柄（confirmation/confirmed + TTL + 用户同意标记） | `mcp/protocol/confirmations.py:11-35` | **留 MCP** | 这是"Agent 必须先看影响、再取得用户明确同意"的协议约束，后端没有等价概念 |
| 确认目标/修订一致性 | 后端 `equipment/impact.py:19-22,59-62`；素材 `assets/catalog/service.py:179-212`；MCP 侧重比 `mcp/protocol/confirmations.py:29-33`、`mcp/operations/library/deletion.py:31-32` | **拆分**：修订/引用一致性交后端令牌；MCP 只保留"同一句柄绑同一目标" | 数据一致性的判据在业务库；MCP 侧的 target 比对是防句柄串用，属协议层 |
| 分页游标（keyset + 指纹） | `equipment/pagination.py:17-44` | **留后端** | 数据一致性由后端拥有，`invalid_cursor` 已是公开错误 |
| 续页句柄（`continue_with` + 会话/工具/实例绑定 + 过期） | `mcp/protocol/pagination.py:15,18-56` | **留 MCP** | 会话状态只有 MCP 拥有（`mcp/protocol/session.py:8-39`）；取消筛选条件的复述属调用约定 |
| 游标二次指纹包装 | `mcp/protocol/pagination.py:58-70` | **删除** | 后端游标已不透明且自带指纹（`equipment/pagination.py:22-33`），二次包不增加保护 |
| 名称键（NFC + casefold） | `mcp/protocol/naming.py:6-7` | **删除 MCP 副本**，复用后端 | 三份实现同构；后端是名称唯一性判据的持有者 |
| 请求整形层（payloads） | `mcp/protocol/payloads.py:6-19` | **移交后端** | 字段名/默认值属接口契约，归属后端 schema |
| 工具提示常量 | `mcp/protocol/annotations.py:5-10` | **留 MCP** | 纯 MCP 协议字段，无后端对应物 |
| 会话注册与会话状态 | `mcp/runtime/connections.py:14-118`；`mcp/protocol/session.py:8-39` | **留 MCP** | MCP 协议会话只有 MCP 能识别（`connections.py:90-101` 说明只认已协商会话）；后端无此概念 |
| 画布变更归属记录 | `mcp/runtime/connections.py:23-45`；写入点 `mcp/tools/canvas.py:121`；清理 `workflow/canvas/routes.py:135-141` | **留 MCP，但只读暴露** | 记录的是"MCP 会话改了哪个页面"，是 MCP 侧的归属事实；后端只提供清理回调 |
| 日志落地 | 后端 `system/routes.py:25-34`；sink `host/mcp_runtime.py:25-42` | **移交后端（已完成）** | 文件与轮转由宿主会话日志拥有 |
| 日志事件的 outcome 判定规则 | `mcp/runtime/runlog.py:59-77,143-181` | **拆分**：事件名/字段留 MCP；outcome→诊断映射交后端诊断契约 | 诊断契约由 `docs/modules/diagnostics.md` 与后端 `system/runlog.py` 拥有 |
| `diagnostics` 分类与 `diagnostics_read` 策略 | `mcp/discovery.py:11,19,55-56`；`api/security.py:77-79,93`；`api/routes.py:112` | **删除** | 无工具、无路由使用者，属历史残留 |

---

## MCP 最小职责

整合后 MCP 只应保留下列六项。每项都是"MCP 协议有、后端没有"的概念。

**R1 监听与入口准入**
`/mcp` 端点只接受直接本机请求，`Host` 固定回环，拒绝浏览器来源头。这是 MCP 自己的 socket，无法外移。
证据：`src/astrophoto/host/mcp_runtime.py:68-90`、`:178-190`；`src/astrophoto/mcp/config.py:28-38`。

**R2 工具面与发现**
四个入口工具加分类披露，决定 Agent 看到什么。属于 MCP 服务契约。
证据：`src/astrophoto/mcp/discovery.py:67-94`；`src/astrophoto/mcp/server.py:61-62`。

**R3 会话级能力句柄**
确认句柄、续页句柄、以及"无协商会话就不发句柄"的降级规则。状态必须跟着 MCP 会话走。
证据：`src/astrophoto/mcp/protocol/session.py:8-39`；`src/astrophoto/mcp/protocol/confirmations.py:11-35`；`src/astrophoto/mcp/protocol/pagination.py:26-56`。

**R4 目标实例绑定（协议侧记忆）**
把后端报告的 `storage_instance_id` 记住，并在后续调用里要求同一实例；不符即"结果不可确认"。
证据：`src/astrophoto/mcp/api/status.py:103-119`；`src/astrophoto/mcp/api/http.py:104-108,124-133`。

**R5 回执到工具错误的语义映射**
把后端错误码、`stage`、`reason_code`、`request_id` 转成 Agent 可执行的工具错误（先查原任务、先查原目标）。
证据：`src/astrophoto/mcp/api/errors.py:66-71,104-118`；`src/astrophoto/mcp/api/library/client.py:19-33`。

**R6 画布变更与连接的只读归属**
"MCP 会话改了哪个页面目标"与"哪些会话在线"，供后端状态页展示。
证据：`src/astrophoto/mcp/runtime/connections.py:23-45,47-87`；`src/astrophoto/host/mcp_runtime.py:153-157`。

**R7（可选残留）任务归属索引**
若决定保留"任务由哪个实例接受"，该索引应由后端持有（见判定表），MCP 只消费。若决定丢弃，则 `library_import_status` 在实例变更后返回"无法判断"而非"原存储不可用"。

---

## 调用链

### L1 `equipment_get`（进程内，现存唯一例外，作为整合模板）

```
mcp/tools/equipment.py:22-25 equipment_get
  → mcp/operations/equipment/records.py:29-47 get_equipment
    → mcp/api/status.py:103-119 target_binding          （GET /astrophoto/v1/status 取 storage_instance_id）
    → host/mcp_runtime.py:92-108 equipment_lookup      （注入的窄查询）
        → storage/lifecycle.py:321-334 storage_request （租约，重置会等待）
        → app.py:36 equipment（EquipmentService）
        → equipment/devices/service.py:62-64 resolve_name
    → mcp/api/equipment/views.py:6-15 device_view  （与 HTTP 同一投影）
状态所有者：业务库（database/models.py 设备表）+ storage 租约（storage/lifecycle.py:321-334）
实例身份所有者：storage/locations.py:63-67
```

### L2 `equipment_get`（HTTP 回退，整合后应删除）

```
mcp/operations/equipment/records.py:46-47 resolve
  → mcp/api/equipment/client.py:86-89 resolve
    → mcp/api/http.py:120-149 _response
        → :122-123 X-AstroPhoto-Runtime-ID（进程身份）
        → :129 X-AstroPhoto-Instance-ID（业务实例，来自 L1 的 target）
        → :136-139 写前 /status 探针 + :104-108 verify_runtime
      → backend api/dispatch.py:444-449 runtime 头校验 → :363-367 实例校验
      → 业务处理器 equipment/devices/routes.py:25-26 resolve_name
状态所有者：同 L1
注：HTTP 回退的"未确认"语义（http.py:107-108）在进程内整合后必须由异常类型承载
```

### L3 `library_import` → `library_import_status`（任务追踪）

```
mcp/tools/library/imports.py:13-39 library_import
  → mcp/operations/library/imports.py:16-32 import_asset
    → mcp/api/status.py:103-119 target_binding
    → mcp/api/library/client.py:131-139 submit
        → runtime/task_origins.py:57-62 record（写 tasks.sqlite3，在提交之前）
        → mcp/api/library/client.py:41-79 _send + validate_import_receipt（:19-33）
backend: assets/imports/routes.py:61-62 POST /library/catalog-import
  → assets/imports/service.py:89-93 _submit_catalog（生成 IMP- 别名）
    → storage/operations.py:73-96 create + LibraryRecord(catalog_task)
状态所有者：业务库 storage_operations + LibraryRecord（database/models.py:51-66）
归属事实所有者：MCP tasks.sqlite3（runtime/task_origins.py:12）← 建议移交

mcp/tools/library/imports.py:45-51 library_import_status
  → mcp/operations/library/imports.py:34-66 import_status
    → runtime/task_origins.py:64-76 resolve（无记录 → 交给宿主）
    → mcp/api/library/client.py:77-79 import_request
backend: assets/imports/routes.py:63 GET /library/catalog-import/{id}
  → assets/imports/service.py:95-97 catalog_status（直接接受 IMP-）
    → storage/operations.py:111-132 resolve_catalog_task → :133+ status
状态所有者：同 L3
```

### L4 `canvas_apply` / `canvas_command_status`

```
mcp/tools/canvas.py:110-124 canvas_apply（:121 记录最近变更）
  → mcp/api/canvas.py:47-54 dispatch（command_id 幂等）
    → mcp/api/canvas.py:85-93 validate_receipt
    → mcp/api/http.py:120-149 _response（当前经私有镜像前缀 :101-102）
backend: workflow/canvas/routes.py:234-250 POST /canvas/commands
  → :241 validate_workflow_command（仅 workflow_* 动作）
  → workflow/canvas/service.py:30-69 CanvasBroker.dispatch
      → :55-57 定时降级
      → :58-64 发送失败降级 unconfirmed
      → workflow/canvas/routes.py:78-147 socket on_reply（浏览器回执、节点检查）
状态所有者：浏览器页面（host/canvas_bridge.py:11-22）+ CanvasBroker 票据（service.py:25-86）
MCP 只持有的旁路事实：connections.py:23-45 画布变更归属
```

### L5 `workflow_run` / `workflow_status` / `workflow_cancel` / `artifact_get`

```
mcp/tools/workflow.py:64-67 workflow_run
  → mcp/api/workflow.py:70-74 run → :63-68 action（经 canvas.select 选页面）
    → mcp/api/canvas.py:121-134 select
    → mcp/api/workflow.py:12-20 validate_run_receipt
backend: workflow/canvas/routes.py:253-268 → execution/routes.py:88-95
  → workflow/execution/service.py:55-77 status / :79-96 cancel / :98-116 artifact
    → host/queue.py:26-33 GET /api/jobs/{id}、POST /api/jobs/{id}/cancel、HEAD /view
状态所有者：ComfyUI 队列（host/queue.py:26-33）；取消挂起缓存 workflow/execution/service.py:40
```

### L6 删除确认（两层令牌）

```
mcp/tools/equipment.py:43-48 equipment_delete
  → mcp/operations/equipment/deletion.py:27-48 delete_confirmed
    → mcp/protocol/confirmations.py:22-35 confirm（会话句柄 + :29-33 target/identity 比对）
    → :36-38 DELETE body={'token': record['token']}
backend: equipment/devices/routes.py:22 → equipment/impact.py:59-62 verify（重算内容哈希）
状态所有者：业务库（引用关系）+ impact.py:19-22 内容哈希
MCP 侧所有者：会话句柄（confirmations.py:11-20，600s）
未确认补偿：deletion.py:39-48 + api/errors.py:66-71（先查原目标）
```

### L7 分页续页

```
mcp/operations/equipment/records.py:14-26 list_equipment
  → mcp/protocol/pagination.py:18-24 page_arguments（禁止带筛选条件）
  → mcp/protocol/pagination.py:26-33 load_page（tool/target/identity/过期）
  → mcp/api/equipment/client.py:73-83 listing
    → mcp/protocol/pagination.py:76-81 prepare_query（token → after）
      → mcp/api/http.py:184-190 page
backend: equipment/pagination.py:17-44 sorted_page（指纹校验 :24-33，游标编码 :42-43）
  → mcp/protocol/pagination.py:83-86 page_with_cursor → :36-56 save_page（新句柄）
状态所有者：业务库键集（equipment/pagination.py）＋ MCP 会话状态（session.py:8-39）
```

### L8 MCP 状态与日志

```
backend: host/mcp_runtime.py:264-283 GET /astrophoto/v1/mcp、POST /astrophoto/v1/mcp/retry
  → :153-157 snapshot（connections + canvas_changes）
  → :269 status / :276 retry（均先 direct_local_request）
frontend: src/frontend/src/api/mcp.ts:4（读取 connections/canvas_changes）
日志：mcp/runtime/runlog.py:96-121,143-181 → host/mcp_runtime.py:25-42 make_event_sink
  → system/runlog.py:117-137 record（宿主会话日志）→ system/routes.py:25-34 读取
状态所有者：MCP 会话注册表（connections.py:14-87）；日志文件在宿主
```

---

## 风险与遗留

### 移交后可能丢失的能力

1. **"写入可能未确认"的三重保险会退化。** 现状由三处共同成立：写前 `/status` 探针（`src/astrophoto/mcp/api/http.py:136-139`）、响应头身份核对（`:104-108`）、后端回显 runtime 头（`src/astrophoto/api/dispatch.py:492-496`）。进程内调用后前两项消失，只剩后端无法自证的本地判断。**【R】** 整合时必须用异常类型 + 后端 `receipt` 状态显式承载等价语义，尤其设备删除的 `DELETION_UNCONFIRMED` 分支（`src/astrophoto/mcp/operations/equipment/deletion.py:39-48`）与导入的 `IMPORT_OUTCOME_UNKNOWN`（`src/astrophoto/mcp/api/library/client.py:41-56`）。

2. **"回执不明时先查原任务"的入口会消失。** `ImportOutcomeUnknown` 携带 `operation_id` 直接告诉 Agent 用什么查（`src/astrophoto/mcp/api/errors.py:66-71`）。后端 `RECOVERY_REQUIRED` 路径不携带该指引（`src/astrophoto/storage/operations.py:122-131`）。**【R】** 移交时把"先查哪个 ID"写进后端错误 `details`，不要依赖 MCP 文案。

3. **确认句柄有效期语义会漂移。** MCP 是固定 600 秒（`src/astrophoto/mcp/protocol/confirmations.py:11`），后端影响令牌无过期、靠重算比对（`src/astrophoto/equipment/impact.py:59-62`）。**【R】** 明确"句柄过期"仍只是 MCP 会话概念；后端不得引入会话时间概念，否则两层各有一个时钟。

4. **续页的实例/工具绑定会丢失。** MCP 句柄绑定 `tool + target + identity`（`src/astrophoto/mcp/protocol/pagination.py:38-44`），后端游标只绑定 `table + sort + filters`（`src/astrophoto/equipment/pagination.py:22-23`）。删除 MCP 二次包装后，**换实例复用游标不会被拦**，只会在数据变化时撞上 `invalid_cursor`。**【I】** 影响有限（游标里含 id，跨库一般直接查不到行），但这是可见的语义弱化。

5. **诊断关联编号的呈现依赖 MCP 文案。** `request_id` 由后端生成并放进头（`src/astrophoto/api/dispatch.py:213-217`），MCP 读取并拼进错误文本（`src/astrophoto/mcp/api/errors.py:104-118`）。**【R】** 移交后必须保证同一 `request_id` 进入工具错误文本，否则用户失去"用日志查这一次失败"的唯一线索。

6. **任务归属索引位置敏感。** 若把 `tasks.sqlite3` 并进数据根后被"清空数据根重新初始化"的流程覆盖，`TASK_ORIGIN_UNAVAILABLE` 会退化为"无法判断"（`src/astrophoto/mcp/runtime/task_origins.py:70-72`）。**【R】** 要么放进不随重置清空的宿主目录并在文档写明，要么显式接受能力降级。

7. **诊断可见性边界会一起消失。** 镜像路由设置的 `RUNTIME_VERIFIED`（`src/astrophoto/api/routes.py:112`）是"内置 MCP 可读诊断"的唯一凭据（`src/astrophoto/api/security.py:77-79`）。诊断工具已移除，该路径实际是死代码；删除镜像路由时应一并删除策略，避免留下"看起来还有一道授权"的假象。

### 代码层面遗留（与本次判定相关）

- **【F】** `instance_key()` 的非字符串分支没有生产调用者：所有 `PublicHTTP` 子类的 `base_url` 都是字符串（`src/astrophoto/mcp/server.py:65` 经 `resolve_comfy_url`），`binding()` 只存在于 `TaskOrigins` 且是异步方法（`src/astrophoto/mcp/runtime/task_origins.py:51-55`），与 `src/astrophoto/mcp/api/http.py:151-152` 的同步调用形态不匹配。**【I】** 该分支不可达。
- **【F】** `src/astrophoto/mcp/api/http.py:121` 的头名写作 `X-Astrophoto-Agent`，与全局 `X-AstroPhoto-Agent`（`:115`、`src/astrophoto/api/security.py:60`）大小写不一致。**【I】** 目前靠 aiohttp/`CIMultiDict` 大小写不敏感才成立，属可读性风险。
- **【F】** 名称键三份（`src/astrophoto/mcp/protocol/naming.py:6-7`、`src/astrophoto/equipment/rules.py:8-9`、`src/astrophoto/assets/catalog/rules.py:50`）。**【R】** 合并到后端一处，MCP 不保留副本。
- **【F】** `diagnostics` 分类与 `diagnostics_read` 策略均为无消费者配置（见上）。**【R】** 与镜像路由一并删除。
- **【F】** 新协议句柄是进程级字典（`src/astrophoto/mcp/protocol/session.py:31-39`），宿主重启即全部失效；文档已声明"持有句柄即可使用"（`docs/modules/mcp.md:37`）。**【I】** 任何"把句柄持久化到后端"的尝试都会与这条语义冲突，不建议做。

### 未验证项

- **【I】** 真实宿主上的多宿主并行行为（两个 ComfyUI 同时启用 MCP，端口不同、数据根不同）只在自动化测试范围内验证过（`tests/integration/test_mcp_runtime.py`、`tests/mcp/runtime/host_binding/test_instance_guard.py`）。删除镜像路由后该场景的行为需要重新用真实宿主确认，本报告不下结论。
- **【I】** 各 MCP 客户端对无 `continue_with` 的降级路径（`src/astrophoto/mcp/protocol/pagination.py:49-54`）的实际处理未实测（`docs/modules/mcp.md:45,59` 已列为未验收项）。
