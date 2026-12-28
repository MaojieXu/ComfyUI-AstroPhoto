# 后端架构与资源所有权

## AstroPhoto 后端开发指南

适用于 Windows 下的 [src/astrophoto/](../../src/astrophoto/) 和 [tests/](../../tests/)。宿主装配见[应用与宿主](#应用宿主与并发)，启动与隔离环境见[开发实例](../development.md#开发实例)。

| 任务 | 按需阅读 |
|---|---|
| 新增业务或定位公共能力 | [架构与所有权](#目录与职责) · [功能接入](#后端功能接入流程) |
| 设备与组合的业务、事务及回执 | [业务服务与事务编排](database.md#业务服务与事务编排) |
| 素材文件、媒体转换与任务 | [格式与样本](storage.md#媒体格式保真与验证) · [发布与补偿](storage.md#文件发布与恢复) · [后台操作](database.md#后台操作与恢复) |
| 追踪启动、服务注入、关闭排空、通知 | [应用与宿主](#应用宿主与并发) |
| 启动配置、运行策略与注入 | [配置管理](core.md#后端配置管理) |
| 异常、文件与日志 | [Core](core.md) |
| 判断可用数据根与使用权 | [存储运行时](storage.md) |
| 修改表、事务或备份 | [数据库](database.md) |
| 共享业务字段和输入输出 | [Schema 规范](http.md#后端数据模型与输入输出) |
| HTTP 注册、权限和双身份 | [HTTP](http.md) · [错误契约](http.md#新后端-http-错误契约) |
| 设计或修改 MCP 业务操作 | [MCP Tool 设计规范](mcp.md#mcp-tool-设计规范) · [开发前自检](mcp.md#开发前自检) · [领域操作接入](mcp.md#领域操作接入) |
| MCP 监听、重试、指南与活动识别 | [连接与状态](mcp.md#连接与状态) · [指南与活动](mcp.md#指南与活动) |
| 选择验证与交付方式 | [测试设计](#测试设计) · [选择验证范围](../testing.md#选择验证范围) |

### 开发原则

外部输入在入口校验，内部沿用确认的类型。文件、锁和会话状态在使用时按风险复查。共享组件须具备相同的规则、失败语义和资源生命周期。避免为测试改变生产接口，或为假设的性能瓶颈增加缓存、队列或线程池。

正式接入点包括 [Schema](http.md#后端数据模型与输入输出)、[业务事务与回执](database.md#业务服务与事务编排)、[存储使用权](storage.md)、[HTTP](http.md) 和 [MCP 入口](mcp.md)。接入是否生效取决于正式注册和真实消费者。跨端边界见[契约](../contracts.md)。

### 技术栈与选型

解释器范围、运行依赖与工具配置见 [pyproject.toml](../../pyproject.toml)，默认开发版本见 [.python-version](../../.python-version)，可复现的依赖解析结果见 [uv.lock](../../uv.lock)。安装与依赖同步见[开发指南](../dev-host.md#环境初始化)。

| 技术 | 何时使用 |
| --- | --- |
| Python、uv | 本地开发和测试共用宿主 .venv，CI 独立安装 |
| Pydantic、Pydantic Settings | 校验业务输入输出和启动环境变量 |
| dataclass、StrEnum | 内部诊断事实、稳定的业务错误码和分类 |
| pathlib、tempfile、os | 路径检查、同目录暂存和文件发布 |
| structlog、logging | 生成结构化事件，隔离宿主日志配置，协调文件写入 |
| ContextVar | 绑定当前调用的关联编号，离开作用域后恢复 |
| SQLAlchemy 2.x、psycopg | 声明式 ORM、同步事务、数据库校验与一致性快照 |
| pytest、Ruff | 行为验证、导入排序、静态检查和格式化 |
| aiohttp | 复用宿主路由表、启动与清理钩子 |
| filelock | Windows 数据根独占保护 |
| FastMCP、MCP SDK、Uvicorn | 嵌入式 Streamable HTTP、协议发现和调用 |

## 依赖方向

采用模块化单体。一个宿主、一个扩展版本，按业务组织协作。领域规则有多个调用者且可脱离 I/O 判断时才提取到 `domain/`。例如 [master 角色判定](../../src/astrophoto/domain/assets.py)只回答角色是否适用，Schema 和服务分别负责报告输入错误与业务拒绝。单个操作直接在原有服务里实现，不强制新增仓储接口、事件总线或目录层级。

图示为业务接入时的依赖方向。[设备与组合服务](database.md#业务服务与事务编排)随存储绑定装配，由[设备 HTTP 路由](http.md#设备与组合)和[MCP 领域操作](mcp.md#设备操作)共享。显式替换服务工厂时，公共运行时路由保留，默认设备路由、能力键和 MCP 分类均不装配。

```text
前端 → HTTP 路由 ──────────────┐
Agent → MCP → 宿主公开服务 ───┼→ 业务服务 ┬→ Repository → ORM → PostgreSQL
ComfyUI → 节点入口 ────────────┘           └→ Storage → 工作区与文件
```

- HTTP、MCP 和节点入口分别处理自身的参数、权限、结果与错误表达。相同业务操作共享服务逻辑，MCP 通过公开服务接口调用。
- 业务服务决定事务范围和执行顺序。Repository 在传入的会话中读写。文件发布与数据库提交的失败处理由拥有两者上下文的业务操作协调。
- Core 提供下层公共能力，不导入具体业务或宿主私有实现。

## 从实际入口查找负责人

| 需要修改的行为 | 先读哪里 | 边界 |
| --- | --- | --- |
| 新增 HTTP 功能 | [api/registry.py](../../src/astrophoto/api/registry.py) | 领域路由显式组合，router 负责批次预检，Host 负责安装 |
| 定义业务数据 | [Schema](http.md#后端数据模型与输入输出) · [ORM 注册](database.md#建库和打开) | 区分公开字段和持久化约束。不能靠调用方偶然导入模型 |
| 装配设备、组合、素材与媒体服务 | [build_library_services](../../src/astrophoto/services/__init__.py) · [事务编排](database.md#业务服务与事务编排) | 同一绑定共享 DatabaseTransactionManager，各领域绑定签名上下文，每次操作独立取得 Session |
| 将能力接入原宿主 | [host/extension.py](../../src/astrophoto/host/extension.py) | 取得 PromptServer，装配应用、路由和 MCP 目录。不要让业务代码读取宿主单例 |
| 启动和关闭 | [app.py](../../src/astrophoto/app.py) | AstroPhotoApplication 管理准入、排空、日志、存储和可选 McpListenerController。运行身份与数据库身份有不同生命周期 |
| 取得运行上下文 | [runtime.py](../../src/astrophoto/runtime.py) | ApplicationRuntimeContext 是不可变依赖视图，提供运行身份、部署可信性、操作和存储作用域入口及日志策略，不负责开库或关闭 |
| 校验请求目标 | [api/dependencies.py](../../src/astrophoto/api/dependencies.py) | HTTP 绑定调用者和实际存储租约。MCP 直接使用应用提供的服务入口，不伪造浏览器请求 |
| 持有数据库和服务 | [storage/library/runtime.py](../../src/astrophoto/storage/library/runtime.py) | LibraryStorageLifecycleManager 在同一临界区取得绑定和使用权。LibraryServiceBinding 关联库身份与业务服务，禁止跨租约缓存 |
| 执行阻塞操作 | [core/concurrency.py](../../src/astrophoto/core/concurrency.py) | 已启动的线程持有资源时，应等它真正结束。仅等待协程取消不能证明线程已停止 |
| 区分写入与响应失败 | [core/receipts.py](../../src/astrophoto/core/receipts.py) · [公开引用](../../src/astrophoto/core/errors/details.py) | HTTP 和 MCP 共享提交事实、字段白名单及回读标识，分别负责封装和调用权限 |
| 发布宿主事件 | [host/events.py](../../src/astrophoto/host/events.py) | 数据变更携带运行身份、库身份和范围。MCP 活动只标识运行实例。事件提示重读，不能代替真实回执 |

## 故障边界

- 启动时先确认数据根所有权和库身份，再初始化文件日志。文件日志不可用时可降级，日志失败不能重放业务操作。公共日志 API 从 `core.logging` 导入。
- MCP 由 McpListenerController 管理监听、重试和关闭。EmbeddedMcpServer 管理嵌入式 HTTP 服务，ClientActivityRegistry 跟随监听会话。停止监听不关闭数据库。
- 应用受控关闭先停止新操作，等待监听、请求与存储使用者排空，再按软件、缓存、数据库、日志、根锁顺序分阶段释放；失败保留未释放资源供重试。原生进程退出不保证执行受控清理，详见[运行时限制](#应用宿主与并发)。
- [配置](core.md#后端配置管理)提供部署设置和运行策略。[路径校验](../../src/astrophoto/core/filesystem/paths.py)负责通用 Windows 安全检查，LibraryStorageLayout 负责库、锁和身份路径，日志会话与 MCP Skill 各自管理专属文件。不要通过配置绕过路径检查。

## 目录与职责

修改前查看[后端目录规则](../../src/astrophoto/AGENTS.md)。公共测试的归属见[测试所有权](../testing.md#测试所有权)。

以下路径相对 `src/astrophoto/`。包内使用相对导入，外部调用示例使用完整包名。

| 源码 | 负责 | 交给调用方或其他模块 |
| --- | --- | --- |
| [core/config/](../../src/astrophoto/core/config/) | 运行设置、双 TOML 与设置快照 | 本地卷准入、环境诊断、端口监听 |
| [core/constants.py](../../src/astrophoto/core/constants.py) | 模块共用固定值 | 可变偏好、运行状态 |
| [core/errors/exceptions.py](../../src/astrophoto/core/errors/exceptions.py) | 异常对象、失败事实和写入结果不确定的语义 | 底层异常转换、事务状态跟踪 |
| [core/errors/catalog.py](../../src/astrophoto/core/errors/catalog.py) | 错误码及业务分类 | HTTP 状态、MCP 消息和界面翻译 |
| [core/filesystem/paths.py](../../src/astrophoto/core/filesystem/paths.py) | 路径语法、链接检查、相对键拼接 | 工作区归属、卷准入、配额和删除权限 |
| [core/json_codec.py](../../src/astrophoto/core/json_codec.py) | UTF-8 对象解码及非有限数值拒绝 | HTTP 状态与文件读取 |
| [core/filesystem/operations.py](../../src/astrophoto/core/filesystem/operations.py) | JSON 对象读写、小文件原子发布、短暂占用重试 | 大型 FITS 流式处理、文件所有权和恢复 |
| [core/logging/setup.py](../../src/astrophoto/core/logging/setup.py) | Logger 装配、会话选择与替换 | 宿主启动、卸载时机 |
| [core/logging/processors.py](../../src/astrophoto/core/logging/processors.py) | 上下文、字段筛选、异常转换、UTC 时间和 JSON 序列化 | 选择本次业务确实需要的事实 |
| [core/logging/session.py](../../src/astrophoto/core/logging/session.py) | 会话写入、故障回退、历史清理与关闭 | 测试读取日志快照、业务数据根重置 |
| [database/connection/engine.py](../../src/astrophoto/database/connection/engine.py) | 连接池、认证和事务隔离 | 卷准入、数据根锁、正式发布 |
| [database/models/](../../src/astrophoto/database/models/) | 存储身份、设备、组合和成员、素材、文件、来源及操作记录的映射与约束 | 当前引用和历史保护规则 |
| [services/assets/](../../src/astrophoto/services/assets/) | 资料、投影、设备依据、改名与占用 | 媒体任务执行 |
| [services/media/](../../src/astrophoto/services/media/) | 导入、导出、删除、修复、解码与恢复编排，见[操作入口](storage.md#媒体操作归属) | 文件原语、浏览器事件和外部协议 |
| [storage/media/](../../src/astrophoto/storage/media/) | 文件身份、暂存、受控发布、清理 | 业务提交和任务裁决 |
| [database/repositories/equipment/](../../src/astrophoto/database/repositories/equipment/) | 组合与单件分页、引用查询及关系替换 | 事务提交和对外回执 |
| [services/equipment/](../../src/astrophoto/services/equipment/) | 单件与组合各七项操作、变更登记和结果投影 | 协议适配、权限和界面恢复 |
| [database/connection/schema.py](../../src/astrophoto/database/connection/schema.py) | 独占建库、结构与身份验证、健康检查 | 数据根实例 ID 的来源 |
| [database/connection/errors.py](../../src/astrophoto/database/connection/errors.py) | PostgreSQL 结果码和异常链 | 约束冲突的业务语义 |
| [database/connection/transactions.py](../../src/astrophoto/database/connection/transactions.py) | 读写事务、提交结果、提交后通知 | 业务范围、可查询凭据、宿主消息投递 |
| [database/postgres/backup.py](../../src/astrophoto/database/postgres/backup.py) | 只读来源、一致性复制、副本复验 | 暂存目录清理、恢复编排与素材文件备份 |
| [schemas/schema_models.py](../../src/astrophoto/schemas/schema_models.py) | 公共输入、查询、输出和标识符模型 | 具体业务字段及约束 |
| [api/registry.py](../../src/astrophoto/api/registry.py) | 组合正式与显式注入的路由 | 请求执行和宿主装配 |
| [api/router.py](../../src/astrophoto/api/router.py) | 路由声明、注册与调度 | 宿主启动和卸载 |
| [api/request.py](../../src/astrophoto/api/request.py) | 请求体预算、解析与输入校验 | 业务规则和原生文件流 |
| [api/response.py](../../src/astrophoto/api/response.py) | 公开字段投影、回执和编码 | 事务提交结果判断 |
| [api/errors.py](../../src/astrophoto/api/errors.py) | HTTP 状态、响应头和公开错误封装 | 领域错误及 MCP 表达 |
| [api/dependencies.py](../../src/astrophoto/api/dependencies.py) | HTTP 调用者与存储租约绑定 | 实例装配与资源关闭顺序 |
| [api/middleware/security.py](../../src/astrophoto/api/middleware/security.py) | 部署、来源、访问策略及调用者限制 | 具体业务操作权限 |
| [api/middleware/logging.py](../../src/astrophoto/api/middleware/logging.py) | 请求关联、耗时与结果 | 业务事实与日志文件管理 |
| [runtime.py](../../src/astrophoto/runtime.py) | 应用依赖视图 | HTTP 请求解析 |
| [core/concurrency.py](../../src/astrophoto/core/concurrency.py) | 工作线程取消与排空 | 协议错误转换 |
| [core/receipts.py](../../src/astrophoto/core/receipts.py) · [error_details.py](../../src/astrophoto/core/errors/details.py) | 写入回执、校验事实和公共错误投影 | 业务提交与协议封装 |
| [app.py](../../src/astrophoto/app.py) | 装配、运行身份与关闭顺序 | 宿主 API 适配 |
| [host/](../../src/astrophoto/host/) | V3 接入、事件投递 | 业务决策 |
| [host/nodes/](../../src/astrophoto/host/nodes/) | 按环境注册节点、投影 V3 控件、帮助与回执、内部试算目标及 ComfyUI 翻译资源；区分宿主执行节点 ID（UI 回执保留）与缓存 ID，目录或序列的首成员为 `.ser` 时不可预览 | 图像算法、FITS 编解码与素材写入 |
| [nodes/](../../src/astrophoto/nodes/) | 公开声明契约、参数工厂、组件绑定、批量派生、执行上下文与只读双语资源加载 | 具体算法、宿主加载、业务运行时、FITS 编解码与磁盘写出 |
| [资源声明](../../src/astrophoto_software/core_nodes/) | 资源端口、文案和动作标识 | 素材读写、宿主注册 |
| [软件适配](../../src/astrophoto_software/siril/adapter/) | 程序、命令、会话、工作目录与像素交换 | 框架端口、数据库与用户素材所有权 |
| [services/nodes/](../../src/astrophoto/services/nodes/) | 执行编排、资源操作、缓存发布和预览 | [软件节点](../modules/software.md)的算法实现 |
| [services/nodes/working_fits.py](../../src/astrophoto/services/nodes/working_fits.py) | 执行与预览共用的 FITS HDU 选择、工作样本换算与显示方向到存储行的转换 | 节点声明、宿主 Schema 与具体算法 |
| [database/postgres/](../../src/astrophoto/database/postgres/) | PostgreSQL 进程、凭据和备份工具 | 根目录归属、运行绑定 |
| [storage/library/](../../src/astrophoto/storage/library/) | 库目录、根锁、集群绑定、租约和关闭 | PostgreSQL 事务 |
| [storage/nodes/](../../src/astrophoto/storage/nodes/) | 工作目录、试算结果与按归属清理 | 算法执行、正式素材 |
| [services/environment/](../../src/astrophoto/services/environment/) | 环境操作、容量与依赖诊断 | 配置持久化、协议序列化 |
| [api/routes/status.py](../../src/astrophoto/api/routes/status.py) | 概览、详情和重试 | 监听生命周期 |
| [MCP 协议入口](../../src/astrophoto/mcp/entrypoints.py) | 四入口、请求编号和[工具恢复指导](../../src/astrophoto/mcp/recovery.py) | 正式业务注册 |
| [领域装配](../../src/astrophoto/mcp/registry.py) · [操作声明](../../src/astrophoto/mcp/operations/) | [领域接入](mcp.md#领域操作接入)、业务调用适配 | 业务规则与数据库查询 |
| [监听](../../src/astrophoto/mcp/lifecycle.py) | 启停、目录工厂、状态与重试 | 领域权限 |

## 架构检查

本批依赖方向或测试归属变化时，在整批收尾时集中运行 `..\..\.venv\Scripts\python.exe scripts/check_architecture.py`。按输出文件、行号、规则和导入目标排查。先纠正职责归属，再处理导入。检查器规则变化时，核对[已有正反例](../../tests/unit/architecture/)能否分别识别误放与误拒，没有证据时记录缺口。

- ARCH001～004 分别限制 Core 反向导入、领域规则依赖协议、Repository 调用服务、服务依赖协议或宿主。
- ARCH005～007 限制软件直接访问数据库、具体节点调用宿主、公共节点框架反向依赖软件。依赖由 `host/` 装配，具体声明读取 `astrophoto.nodes` 公开接口。
- ARCH008 限制 Core 内 Windows 专属模块和属性的直接访问，统一放到 [文件系统适配器](../../src/astrophoto/core/filesystem/_windows.py)。规则只覆盖 Core，其他层的操作系统依赖按各自边界处理。
- ARCH009 限制配置包导入套接字、数据库驱动及 Zarr 编解码库。配置只给出策略值，探测和驱动参数由实际使用方负责。
- ARCH010～012 限制公开节点 SDK 依赖运行时、宿主、软件、图像库或操作系统模块；Software 生产代码只能依赖公开 SDK 与自身实现。
- TEST001～004 约束测试互导、公共测试耦合软件、单元测试依赖集成层及真实负载进入默认收集。详见[测试所有权](../testing.md#测试所有权)。

[翻译检查](../development.md#文案归属)与架构检查在 CI 中独立运行。I18N001 检查资源镜像缺失、格式、重复键和空值，I18N002 检查两种语言的键、值类型和占位符。节点文件中的双语声明检查非空及占位符，I18N003 提示其他新增源码文案或不完整的双语声明。存量按[相对路径和内容指纹](../../scripts/i18n_baseline.json)逐次匹配，不为新增文案扩充存量。前端通过行规则识别中文及常见英文属性和提示，不能覆盖所有表达式。

静态检查只覆盖源码能解析的引用和收集条件。插件加载、配置开关、实际收集、运行时序与[包验证](../testing-special.md#发行验证)需要其他证据。按[授权范围](../testing.md#本地测试分级)分别处理，不附带运行。

## 跨端契约变更

按[跨端契约设计指南](../contracts.md)对齐消费者和联调证据。后端重点核对公开字段到业务操作、存储约束和错误投影的映射。输入缺省、显式清空和无变化提交分别覆盖。

## 领域建模与生命周期

从[资源所有权](../product.md#5-所有权与生命周期)和实际查询路径决定表结构。先写出改名、解除关系、删除后应保留的事实，再定外键和事务范围。

| 判断 | 建模原则 |
|---|---|
| 同名或改名后怎样识别 | 稳定 ID 负责身份，名称负责检索与展示，唯一范围由业务定义 |
| 子项能否脱离父项存在 | 独立资源通过 ID 关联，删除关系保留目标。仅对确实随所有者消失的内容考虑级联 |
| 当时的事实是否必须可查 | 查当前资料用引用。需要保留当时事实时只保存必要快照，明确写入时点和更正范围，不随当前档案改写 |
| 谁控制状态 | 主动停用等用户意图持久化。由成员状态决定的可用性按当前事实计算，在实际写入时复核 |
| 变更是否产生新身份 | 解绑只移除关系，停用保留身份，另存生成新 ID 并明确复用与排除项，删除按实际依赖判断 |

例如成员恢复后，组合仍可能被主动停用。将两种原因合并到一个可写布尔值会丢失用户意图。没有独立查询、约束或生命周期需求时，不提前引入版本表、历史实体或状态同步任务。

## 应用、宿主与并发

### 入口与所有权

[根入口](../../__init__.py)导出 ComfyUI V3 扩展及 `./js`。节点注册范围见[开发宿主边界](../README.md#开发宿主边界)。加载过程如下。

1. 宿主调用 `on_load()`。[host/extension.py](../../src/astrophoto/host/extension.py) 读取 PromptServer 实例及部署参数，先组装应用和节点，再装配监听器，最后在路由表冻结前安装[正式路由](../../src/astrophoto/api/registry.py)及生命周期回调。节点冲突时不占用宿主注册位置，修正后可重试。同一宿主重复加载复用应用、节点类和监听器，不重复探测外部程序。
2. aiohttp cleanup_ctx 启动 [AstroPhotoApplication](../../src/astrophoto/app.py)。每次装配创建独立 runtime_id。工作线程持锁打开[存储](storage.md)，确认根归属后补齐配置并初始化日志。会话日志就绪或已降级后，使用尚未公开的服务按页恢复媒体操作，再初始化画布缓存。过期上传清理失败可继续。无法核实重命名记录或数据库结果时，释放未发布的资源，状态接口报告存储不可用，等下次开库重新核实。宿主事件循环确认没有停止请求后才发布绑定，节点和协议请求从此时起可取得使用权。
3. 应用启动后请求启动 [MCP](mcp.md)。存储未就绪时运行时查询仍可用。MCP 失败不关闭 HTTP 或数据库。初始配置或路由无法装配时不保证状态接口可达。开库后若配置补齐失败或版本冲突，释放资源成功后宿主继续启动，已安装的扩展接口返回 503。清理失败仍上报给宿主。

### 服务与操作作用域

- AstroPhotoApplication 持有运行配置、会话日志、LibraryStorageLifecycleManager 和可选 McpListenerController。[ApplicationRuntimeContext](../../src/astrophoto/runtime.py) 是不可变依赖视图，HTTP 请求上下文仅在绑定期间存在。应用准入由启动、停止状态控制，与日志文件是否可写无关。已确认根归属后，若会话文件无法创建，应用保留可向 stderr 输出脱敏事件的日志会话直至关闭。
- 存储打开后以 DatabaseTransactionManager 显式构造服务。LibraryServiceBinding 将该库的 library_instance_identifier 和服务一起发布。HTTP 在 bind 内获取，MCP 操作从同一存储取得使用权。服务决定[事务范围](database.md#事务和通知)，返回脱离会话的结果。
- [状态与连接详情](http.md)属于运行时操作，不占数据库租约。长连接只在实际业务操作期间取得所需资源。每个同步操作在使用数据库的线程内打开并关闭 Session。

### 取消与关闭

[run_blocking_work](../../src/astrophoto/core/concurrency.py) 逐次复制 ContextVar 上下文，使用事件循环默认执行器和 shield。未开始的请求可跳过，已进入线程的操作要等实际结束并观察迟发错误。只等待可被同时取消的包装 Task 会提前释放资源。客户端断线也不能推断事务已回滚。

收到关闭请求即停止接单。若仍在启动，等待开库线程结束，不再发布绑定或启动 MCP。启动失败由应用收回资源，清理也失败时保留原异常链。并发关闭共享一次清理，取消等待者要等实际清理结束再传播取消。依次等待 MCP、在途请求、媒体线程及库租约，避免等待租约时占用默认执行器的最后一个线程。

释放顺序为软件会话、缓存、数据库连接池、会话日志、PostgreSQL、根锁。某一步失败时保留未释放资源，记录失败阶段和运行编号，重试只处理未完成的资源。日志句柄仍打开或停服未确认时保留根锁。部分释放不能报告为关闭。

**宿主限制**　本地 ComfyExtension 没有统一卸载方法。受控退出应在事件循环停止前等待 `close_application_lifecycle()`。已验证的原生 KeyboardInterrupt 路径未调用 runner.cleanup，进程结束后可重新获取锁和端口，只证明系统回收和已提交数据可重开。不得据此承诺在途写入排空。

### 提交后变更通知

[host/events.py](../../src/astrophoto/host/events.py) 统一声明宿主事件及构造载荷。业务变更由事务登记，MCP 最近活动由监听器通知，二者不共用数据库提交机制。

业务标记 DatabaseChangeScope.EQUIPMENT 或 LIBRARY。DatabaseTransactionManager 确认提交并结束会话后调用绑定原实例的回调，关闭中的失效绑定不继续发布。[host/events.py](../../src/astrophoto/host/events.py) 通过 publish_change 发送 `astrophoto.resources.changed`，载荷为 runtime_id、instance_id 和 scope。PromptServer.send_sync 已通过 call_soon_threadsafe 入队，无需再切换线程。

通知提示前端重新查询。匹配两个身份后按范围刷新，断线后重新取得目标。宿主入队成功不代表客户端已收到。投递失败不重放写入、不改变提交结果。

## 后端功能接入流程

### 开发顺序

[实施流程](../../.agents/skills/implementation/SKILL.md#契约和职责确认)涵盖变更与验证。后端必须能沿正式注册找到真实消费者。新增 ORM 映射要在 [models 入口](../../src/astrophoto/database/models/__init__.py)显式导入。Repository 的数据读写由 [Service](database.md#业务服务与事务编排) 编排事务、资源释放和提交后通知。

#### 按任务找到第一处改动

按用户动作查起点及预期结果。表中第三列用于判断实现是否完整，不逐行启动对应环境。路径相对 `src/astrophoto/`，软件目录相对 `src/astrophoto_software/`。

| 任务 | 首先查看 | 要保证的结果 |
| --- | --- | --- |
| 修改节点默认值与帮助 | 对应软件的 `nodes/` 和其 `i18n/` | 双语键完整，声明、帮助和实际默认值一致 |
| 新增纯图像算法 | `basic_nodes/nodes/` | 小矩阵有独立预期，输入不被意外修改 |
| 映射 Siril 参数 | `siril/nodes/`、`siril/adapter/` | 代表值到达指定命令，公共框架无软件分支 |
| 修改 FITS 工作文件换算 | `services/nodes/` 与所属 Software 适配器 | 保持精度、特殊数值、行序与边界语义 |
| 修改共用节点声明或翻译投影 | `nodes/`、`host/nodes/` | 公共 SDK 不依赖宿主或 FITS，宿主生成资源一致 |
| 增加用户偏好 | `core/config/`、`services/environment/` | 重开后保留值，拒绝写入系统参数 |
| 修改素材共用规则 | `domain/assets.py` 和服务调用方 | 直接调用和协议入口都能拒绝同一非法值 |
| 让两种协议查询同一素材 | `services/assets/`、HTTP 和 MCP 路由 | 一端写入后另一端读到同一 ID 和版本 |
| 修复成员写入失败 | 组合服务和 `database/` | 约束拒绝时不发生部分提交或错误通知 |
| 恢复中断的导入 | `services/media/`、`storage/media/` | 重开核对已提交成果，归属不明的文件仍在 |
| 调整原生 IMAGE 入口 | `host/nodes/registry.py`、软件的 `image_demo.py` | 隔离环境可见，正式宿主不注册样板 |
| 防止发行漏装 | 根目录 `.comfyignore` 和 `scripts/release.py` | 故意漏掉一个必需文件，归档检查应失败 |

仅用户要求比较模型或目录方案时，使用同口径的定位与交付记录。普通开发不增加定位练习或测量。

#### 一次业务操作如何组批

以 MCP 按名称创建组合为例，沿工具声明、输入模型、组合服务和设备查询核对实际调用链，关注角色互斥、名称批查和事务内成员校验。HTTP 仍只接收成员 ID，先查现有契约是否已证明它拒绝名称字段。删除凭据和备份逻辑未变化时复用原有证据。

沿[增量探查](../development.md#增量探查)核对声明、调用点和已有结果。整批收尾时可只检查一次名称到成员请求的映射。真实 PostgreSQL、HTTP 与 MCP 联调按用户明确要求单独执行。仅当变更确需重载时按[重启条件](../../AGENTS.md#开发环境与操作授权)集中处理。

### 后端职责划分

按[命名规范](../standards/naming.md)和职责边界横向比较业务相近的模块。Service 关注业务操作、事务和任务生命周期，Repository 按查询与写入所需的数据分组，Schema 按契约语义和变化原因组织。同一操作的提交、补偿与释放要能从一个入口追踪。避免用多个 Mixin 共享隐式状态，也无需给每个方法配一层转发类。

以素材导入为例，按实际依赖区分三个落点。

| 位置 | 职责 | 边界 |
|---|---|---|
| [services/media/](../../src/astrophoto/services/media/) | 媒体操作、任务和失败恢复编排 | 决定何时调用文件操作、提交或补偿 |
| [services/media/decoding/](../../src/astrophoto/services/media/decoding/) | 格式探测与解码 | 按格式处理输入，遵循[媒体保真](storage.md#媒体格式保真与验证)要求，不决定入库 |
| [storage/media/](../../src/astrophoto/storage/media/) | 受管路径、文件身份、暂存、发布与清理 | 按[文件所有权](storage.md#文件所有权)操作，不裁决业务状态 |

[存储运行时](../../src/astrophoto/storage/library/runtime.py)验证存储后，将同一根的 `DatabaseTransactionManager` 和 `LibraryStorageLayout` 传给服务工厂。正式装配由 [AstroPhotoApplication](../../src/astrophoto/app.py) 为 [build_library_services](../../src/astrophoto/services/__init__.py) 预绑定运行时身份和任务执行器。测试替换工厂时保留这两个位置参数 `(database, layout)`，不要另推数据根。

### 接入一个同时支持 HTTP 和 MCP 的写操作

1. 从[实际装配](../../src/astrophoto/host/extension.py)核对 `services`、`routes`、`catalog` 三个入口。正式业务按需接入，测试 Probe 的建表 SQL、权限开关和测试路由只允许在隔离环境中使用。
2. 共享业务输入和输出用 [schemas/schema_models.py](../../src/astrophoto/schemas/schema_models.py) 提供的基类。查询字符串由 ProtocolQueryModel 转换。MCP 外层调用参数、HTTP 请求头、ORM 实体各归所属层。只有共享语义才复用同一模型。
3. HTTP 设备处理器用 [resolve_library_services(http_request_context)](../../src/astrophoto/api/dependencies.py) 取得已绑定的服务，不重复借库。MCP 操作在 `with app.storage.acquire_library_service_binding() as binding` 内访问 `binding.active_library_services`。不要在构造 PublicOperationCatalog 时持有存储。
4. 服务用 `with database.open_write_transaction() as tx` 划定事务，Repository 使用 `tx.database_write_session`。按[差量更新](database.md#5-创建与差量更新)在可能提前返回的分支之前登记回读依据。真实变更调用 `tx.register_change_scope(scope)`，无变化不通知。
5. 需要回读的写操作显式返回 `CommittedWriteReceipt(result, reference)`。声明的 HTTP 响应模型及 MCP Operation.output 都指向公开结果，不能暴露包装对象。普通读取直接返回结果。只有已确认提交后的投影失败才转换为 `serialize_response / receipt_invalid`，未知提交由事务层报告。两者都禁止自动重放。
6. MCP 业务按[领域操作接入](mcp.md#领域操作接入)经 `build_domain_catalog` 装配到 PublicOperationCatalog，分别设置 `operation_visibility_predicate`、`operation_allowed_predicate` 和 `is_read_only`。公开四入口由 PublicToolKind 与 PublicToolEntry 定义。`is_read_only` 用于提示，不能代替实际权限检查。HTTP 用 JsonHttpRouteDefinition 或 NativeHttpRouteDefinition 声明权限、目标和作用域，在 [build_http_routes](../../src/astrophoto/api/registry.py) 组合正式领域。

### 验证重点

- 新增持久化领域先核对映射注册、事务责任和响应投影。日常可用受控输入检查一处差量映射。建库、写入、重开及真实路由联调是专项。获准验证时走正式装配，禁止手动补建表掩盖遗漏。
- 取消必须等待工作线程结束并归还租约。源码核查所有权与关闭顺序，实际排空可在获准的 [Core 集成](../../tests/integration/core/test_concurrency.py)中确认。
- 生产代码必须处理提交后输出失败与重复提交。跨端共享状态、数据库最终值及页面效果分别按[实际证据](../testing-special.md#跨阶段验收)记录，测试 Probe 只用于隔离环境。

### 测试设计

以下是现有测试归属，供查找证据和执行获准专项时使用。默认仅按[本地分级](../testing.md#本地测试分级)选择一个轻量目标，不按表逐组运行。

| 验证目标 | 实际测试入口 |
| --- | --- |
| 配置、异常、路径、JSON 预算与日志字段筛选 | [Core 单元测试](../../tests/unit/core/) |
| 真实文件发布、链接、并发、日志会话与失败清理 | [Core 集成测试](../../tests/integration/core/) |
| PostgreSQL 错误分类、建库、事务、时间、通知和快照 | [数据库单元测试](../../tests/unit/database/) · [数据库集成测试](../../tests/integration/database/) |
| 单件与组合规则、并发裁决、删除保护和提交故障 | [业务规则](../../tests/unit/services/equipment/) · [服务集成](../../tests/integration/services/equipment/) |
| HTTP 输入、权限、资源释放、并发与跨端响应 | [单元测试](../../tests/unit/api/) · [集成测试](../../tests/integration/api/) · [契约测试](../../tests/contract/http/) |
| MCP 发现、权限和写入结果 | [MCP 契约测试](../../tests/contract/mcp/) |
| 应用装配、根保护、MCP 及跨端事务 | [Host](../../tests/integration/host/) · [Storage](../../tests/integration/storage/) · [MCP](../../tests/integration/mcp/) · [Probe](../../tests/integration/runtime/test_probe.py) |

协议字段与错误语义归契约测试，真实宿主完整流程归端到端测试。具体 Software 的全部场景由软件独立维护。避免逐个测试私有函数、重复验证框架行为或在不同层重复相同断言。
