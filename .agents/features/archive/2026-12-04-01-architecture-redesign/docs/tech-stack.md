# AstroPhoto 重构技术栈与文件分层

本方案以[五个一级模块](module-architecture.md)和[首轮验收故事](../TEST.md#首轮验收故事)为边界。选择嵌入 ComfyUI 的模块化单体后端、独立 stdio MCP 和宿主内 Vue 前端。前端与 MCP 对相同业务使用同一 HTTP API，后端业务用例持有写入规则、默认值和真实结果。

## 现行实现与差距

在开发环境中以 Siril Bundle 注册完整路由表，仅提取声明，读到 **110 条 HTTP 路由**。其中 60 条走统一类型化契约，覆盖导入、直传、素材、项目和设备，50 条仍走 native 分支，分布为存储 23、Siril 15、画布 7、科学接口 4、状态 1。native 分支包括 WebSocket 和二进制输出，按各自协议声明契约。 [路由注册](../../../../../astrophoto/api/routes.py) · [现有清单提取器](../../../../../scripts/api_inventory.py)

素材、项目、设备等模块已有可复用的 Pydantic 路由、用例、数据库查询和写入分工。存储、画布与科学接口中仍可见手写字典校验或一个文件统管多项职责。MCP 的导入工具会设定默认采集参数、查询其他资源和推断部分成功，这些行为需要与后端用例对齐。 [路由契约实现](../../../../../astrophoto/api/contract.py) · [MCP 导入与回执](../../../../../mcp/src/astrophoto_mcp/tools/catalog.py#L264)

开发锁文件中的基线包括 aiohttp 3.14.5、Pydantic 2.14.3、SQLAlchemy 2.1.9、FastMCP 4.2.0 和 HTTPX 0.28.1。实查开发和 ComfyUI 宿主 Python 都是 3.12.15，SQLite 都是 3.53.1，宿主 Pydantic 为 2.14.4、前端包为 1.59.6。前端开发使用 Vue 3.5、TypeScript 6 系列、Vite 8 系列、Node.js 26 系列与 pnpm 11 锁文件。实际运行版本随环境和锁文件验证。 [Python 锁文件](../../../../../uv.lock) · [前端依赖](../../../../../frontend/package.json)

## 技术栈决定

| 层 | 选型 | 使用边界 |
| --- | --- | --- |
| 宿主与运行时 | Windows、Python 3.12、ComfyUI V3 | `comfy_entrypoint()` 及 V3 节点 Schema。ComfyUI 拥有画布、工作流和队列。扩展负责装配、注册和关停，首轮由前端调用 API 触发开库 |
| 共用 HTTP API | 宿主 aiohttp、现有 `RouteSpec` 与统一分派 | 挂载 `/astrophoto/v1`。统一调用方权限、请求大小、校验、响应和错误。状态查询在库未打开时仍可用 |
| 运行时契约 | Pydantic v2 `BaseModel`、`Annotated` 与 `TypeAdapter` | 用于结构化请求、响应、配置、跨进程信封和需要核对的持久化 JSON。ComfyUI 连线和节点端口使用原生 V3 Schema |
| 客户端契约 | 由路由和模型离线生成 OpenAPI 3.1。前端用 `openapi-typescript` 7 系列生成类型 | API 本身保持使用宿主的 `fetchApi`。MCP 用 Pydantic 校验消费的回执，并通过契约测试核对公共字段 |
| 数据库 | Python `sqlite3`、本地 SQLite WAL、SQLAlchemy 2.x 同步 ORM | 数据库持有 Schema、外键、事务和素材等登记。每个事务使用自己的 Session，文件释放、发布与容量协调归相应用例 |
| 文件存储与后台工作 | `pathlib`、标准库文件操作、现有 `filelock`、宿主事件循环与已有操作工作线程 | 存储管理数据目录、位置、缓存、文件校验及恢复。阻塞 I/O 和数据库操作在工作线程执行，Siril 在独立受控进程执行 |
| 前端 | Vue 3 Composition API、TypeScript strict、Vite、pnpm、Vue I18n、ComfyUI Design System | 业务界面使用共用 API。节点、画布和编辑器采用宿主公开入口。Vue 管交互状态与可重建视图，真实业务结果以服务端为准 |
| MCP | FastMCP 4.2.0、stdio、HTTPX `AsyncClient`、`psutil` 与现有目标发现 | MCP 持有协议、工具、会话和实例绑定。客户端生命周期持有 HTTP 连接，业务请求由已绑定宿主的公开 API 处理 |
| 科学处理 | Astropy FITS、NumPy、Pillow、现有 Siril CLI 适配 | 共用节点传文件路径，图像在适配器内部处理。Siril CLI 为基础处理入口，现有适用预览可使用隔离 Sirilpy 工作进程。正式结果按执行契约验证，收录经素材服务 |
| 产品 Skills | Markdown 与现有 FastMCP SkillsDirectoryProvider | 描述任务步骤与工具用法，实际操作仍由共用业务接口执行 |
| 日志 | 标准库 `logging`、进程内队列、JSON Lines | 宿主与 MCP 分别在本机记录，统一字段与关联编号。API 提供授权后的诊断查询或导出。 [公共日志设计](logging-design.md) |
| 工程与发布 | uv、Hatchling、pnpm、Ruff、pytest、Vitest、Playwright、`vue-tsc` | 保留扩展和 MCP 双构件，开发环境与宿主环境分别验证。Python 静态检查选用 mypy，先覆盖重构涉及的接口、用例和 MCP 客户端 |

**选择宿主 aiohttp 的依据**。ComfyUI 已提供扩展路由、WebSocket 和原生队列。Pydantic 的模型和校验可以直接在现有分派器运行。本地单宿主、外部 MCP 独立进程的目标由这组组件实现。 [ComfyUI V3 官方文档](https://docs.comfy.org/custom-nodes/v3_migration) · [ComfyUI 路由](https://docs.comfy.org/development/comfyui-server/comms_routes) · [aiohttp 路由](https://docs.aiohttp.org/en/stable/web_quickstart.html)

**选择 SQLite 的依据**。首轮是本机单用户，数据库保存在本地数据根，图像文件在文件系统上。沿用现有 WAL、外键与 `synchronous=FULL` 设置。在执行写操作的线程内创建并关闭 Session，后台 I/O 和 CLI 运行期间保持数据库事务短小。运行时 SQLite 由实际 Python 构建提供，验收记录实际版本和 WAL 支持。 [数据库会话实现](../../../../../astrophoto/database/manager.py) · [SQLite WAL](https://www.sqlite.org/wal.html) · [SQLAlchemy Session 并发约定](https://docs.sqlalchemy.org/en/21/orm/session_basics.html#is-the-session-thread-safe-is-asyncsession-safe-to-share-in-concurrent-tasks)

**共用契约的产生方式**。继续从已注册 `RouteSpec` 和 Pydantic 模型提取请求与响应，增加 OpenAPI 3.1 输出，关联方法、路径、权限、HTTP 状态码和通用错误，并反映分派器实际补充的响应字段。OpenAPI 3.1 对齐现有模型生成能力和所选 TypeScript 生成器。生成工具只用于开发构建，前端运行时的标签页、网络与响应错误处理沿用现有适配。MCP 端的少量回执模型从实际消费字段出发，使用契约样例对照后端。 [Pydantic JSON Schema](https://pydantic.dev/docs/validation/latest/concepts/json_schema/) · [OpenAPI 3.1](https://spec.openapis.org/oas/v3.1.2.html) · [openapi-typescript](https://openapi-ts.dev/introduction) · [前端请求客户端](../../../../../frontend/src/api/client.ts)

**版本与新工具**。Python、Vue 和数据库版本按现在可用的宿主和锁文件作为切换基准。计划新增的开发工具是 `openapi-typescript` 和 mypy，各自用于前端类型生成与 Python 静态检查。mypy 已有配置，本地开发环境尚未安装。将两项工具纳入构建前，先用状态查询与开库两个小契约验证生成物和类型检查。 [mypy 官方文档](https://mypy.readthedocs.io/en/stable/command_line.html) · [Vue TypeScript 指南](https://vuejs.org/guide/typescript/overview.html) · [uv 锁定与同步](https://docs.astral.sh/uv/concepts/projects/sync/)

## Typing、Pydantic 与业务规则

**已确认规则**。所有结构化外部数据进入项目时都要有运行时契约。HTTP、MCP、配置及恢复记录使用 Pydantic 模型或 TypeAdapter，简单 MCP 参数可由 FastMCP 根据类型注解执行校验。内部代码保留类型注解，按用途选择已校验的 Pydantic 模型、dataclass、TypedDict 或 Protocol。

模型构建后是否允许修改需要明确。需要防止字段赋值破坏已校验结构时，按模型用途选择不可变设计或赋值校验。文件、数据库、磁盘和进程的当前状态由资源所有者在实际操作时核对。 [Pydantic 赋值校验](https://pydantic.dev/docs/validation/latest/api/pydantic/config/#pydantic.config.ConfigDict.validate_assignment)

| 数据进入的位置 | 采用什么 | 规则位置 |
| --- | --- | --- |
| HTTP 的 JSON、查询、路径和响应 | Pydantic v2 模型或 `TypeAdapter` | 字段、空值、枚举、大小约束、类型及序列化由契约维护。JSON 写请求采用严格模型，查询参数按文本格式显式转换。响应不匹配属于生产端错误 |
| WebSocket 命令与文件上传 | Pydantic 验证消息信封、命令类型、文件元数据和回执。aiohttp 处理字节流及连接生命周期 | 请求限额、连接授权、分块、取消和背压各有责任人。PNG、FITS 和 WebSocket 帧保留各自传输方式 |
| MCP 工具参数及后端回执 | 简单工具沿用 FastMCP 对函数注解的校验。复杂工具输入和结构化输出用 Pydantic 模型，HTTP 接收方用模型或适配器核对回执 | 工具模型描述 Agent 输入，后端 HTTP 模型描述业务协议。允许用不同外部表达调用同一个后端用例 |
| 磁盘上的配置、身份和恢复记录 | Pydantic 解析结构与版本，再交给存储用例核对归属与可用性 | 库身份、文件指纹和恢复决定保留在拥有实际资源的模块 |
| 内部函数、适配器协议及已受控的临时记录 | Python 类型注解；按需使用已校验的 Pydantic 模型、`Protocol`、dataclass 或 `TypedDict` | 供静态检查和接口说明。保持内存、数值计算和宿主对象的原生类型 |
| 业务不变量与数据库持久化 | 领域用例、SQLAlchemy 映射、SQLite 约束 | 导入默认值、设备关系、可用状态、路径所有权和并发修订由业务用例或资源所有者判定。数据库约束承担持久一致性 |

Typing 为函数和对象赋予静态契约，Pydantic 把边界数据解析成可信形状。二者沿同一条调用链组合使用。跨越新信任边界时验证输入，调用内部函数时传已校验的对象，领域层对可能变化的资源在使用点执行实际检查。 [Python typing](https://docs.python.org/3.12/library/typing.html) · [Pydantic TypeAdapter](https://docs.pydantic.dev/latest/concepts/type_adapter/) · [Pydantic 严格模式](https://docs.pydantic.dev/latest/concepts/strict_mode/)

## MCP 客户端与工具约束

工具函数承担参数与结果契约、调用已有客户端、把结果和错误组织给 Agent。以 `library_import` 为例，MCP 接受命名及宿主路径，调用共享导入 API，并返回任务编号。素材类型的字段组合、`binning` 默认值、设备及滤镜匹配、路径校验、复制、登记和部分成功归后端导入用例。查询时直接呈现后端确认的任务状态。 [当前导入及状态工具](../../../../../mcp/src/astrophoto_mcp/tools/catalog.py#L264) · [FastMCP 工具及结构化输出](https://gofastmcp.com/docs/servers/tools#structured-output)

| MCP 位置 | 负责事项 |
| --- | --- |
| `server.py` | 创建 FastMCP，装配会话、HTTP 客户端、权限条件和工具注册 |
| `disclosure.py` | 分类展示、工具发现和代理调用，每个工具的 Schema 由实际声明生成 |
| `runtime/`（目标） | 查找和固定宿主、处理会话选择、保存原任务属于哪个实例。库尚未打开时提供状态诊断 |
| `clients/`（目标） | 管理 HTTPX 客户端、超时、授权头、实例绑定、回执校验及传输错误。按已确认目标访问公开接口 |
| `tools/` | 声明 Agent 可调用的操作，将名称、参数和回执映射成工具语义。业务状态读自宿主，提交结果不明时回查原任务 |

中间件集中处理每次调用需要的实例固定与日志上下文。HTTP 客户端随 MCP 服务生命周期复用和关闭连接，保持目标身份检查。保留 stdio 的协议通道，诊断通过公共日志或 stderr。 [FastMCP 中间件](https://gofastmcp.com/docs/servers/middleware) · [HTTPX 客户端生命周期](https://www.python-httpx.org/async/#opening-and-closing-clients) · [MCP stdio 规范](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports#stdio)

## 文件布局与验证

目标文件目录、旧文件去向和逐批迁移顺序统一见[全仓文件组织规划](repository-structure-plan.md)。知识检索和用户记忆的实现范围随[产品路线图](../../../../../docs/product/requirements.md#路线图)。

技术验证采用现有 pytest、Vitest、Playwright、Ruff 和 `vue-tsc`。核对生成契约与实际注册、MCP 工具枚举和调用、扩展与 MCP 的包边界。开发锁与宿主运行环境分别核查，端到端执行[首轮验收故事](first-acceptance-story.md)。MCP 冷启动、工具发现和首次调用按需要测量，再决定导入或连接池优化。 [项目 CI](../../../../../.github/workflows/ci.yml) · [测试责任](../../../../../docs/development/testing.md)
