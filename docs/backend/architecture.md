# 后端架构与资源所有权

[后端导航](README.md) · [开发路径](development.md) · [启动与关闭](runtime.md)

## 依赖方向

采用模块化单体。一个宿主、一个扩展版本，按业务组织协作。领域规则有多个调用者且可脱离 I/O 判断时才提取到 `domain/`。例如 [master 角色判定](../../src/astrophoto/domain/assets.py)只回答角色是否适用，Schema 和服务分别负责报告输入错误与业务拒绝。单个操作直接在原有服务里实现，不强制新增仓储接口、事件总线或目录层级。

图示为业务接入时的依赖方向。[设备与组合服务](services.md)随存储绑定装配，由[设备 HTTP 路由](http.md#设备与组合)和[MCP 领域操作](mcp.md#设备操作)共享。显式替换服务工厂时，公共运行时路由保留，默认设备路由、能力键和 MCP 分类均不装配。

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
| 定义业务数据 | [Schema](schemas.md) · [ORM 注册](database.md#建库和打开) | 区分公开字段和持久化约束。不能靠调用方偶然导入模型 |
| 装配设备、组合、素材与媒体服务 | [build_library_services](../../src/astrophoto/services/__init__.py) · [事务编排](services.md) | 同一绑定共享 DatabaseTransactionManager，各领域绑定签名上下文，每次操作独立取得 Session |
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
- 应用受控关闭先停止新操作，等待监听、请求与存储使用者排空，再按软件、缓存、数据库、日志、根锁顺序分阶段释放；失败保留未释放资源供重试。原生进程退出不保证执行受控清理，详见[运行时限制](runtime.md)。
- [配置](config.md)提供部署设置和运行策略。[路径校验](../../src/astrophoto/core/filesystem/paths.py)负责通用 Windows 安全检查，LibraryStorageLayout 负责库、锁和身份路径，日志会话与 MCP Skill 各自管理专属文件。不要通过配置绕过路径检查。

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
| [services/media/](../../src/astrophoto/services/media/) | 导入、导出、删除、修复、解码与恢复编排，见[操作入口](media.md#媒体操作归属) | 文件原语、浏览器事件和外部协议 |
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
| [资源声明](../../src/astrophoto_software/basic_nodes/nodes/resources/) | 资源端口、文案和动作标识 | 素材读写、软件开关、宿主注册 |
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

运行 `..\..\.venv\Scripts\python.exe scripts/check_architecture.py`。按输出文件、行号、规则和导入目标排查。先纠正职责归属，再处理导入。检查器规则变化时，核对[已有正反例](../../tests/unit/architecture/)能否分别识别误放与误拒，按[测试准入](../testing/design.md#测试准入)补独立缺口。

- ARCH001～004 分别限制 Core 反向导入、领域规则依赖协议、Repository 调用服务、服务依赖协议或宿主。
- ARCH005～007 限制软件直接访问数据库、具体节点调用宿主、公共节点框架反向依赖软件。依赖由 `host/` 装配，具体声明读取 `astrophoto.nodes` 公开接口。
- ARCH008 限制 Core 内 Windows 专属模块和属性的直接访问，统一放到 [文件系统适配器](../../src/astrophoto/core/filesystem/_windows.py)。规则只覆盖 Core，其他层的操作系统依赖按各自边界处理。
- ARCH009 限制配置包导入套接字、数据库驱动及 Zarr 编解码库。配置只给出策略值，探测和驱动参数由实际使用方负责。
- ARCH010～012 限制公开节点 SDK 依赖运行时、宿主、软件、图像库或操作系统模块；Software 生产代码只能依赖公开 SDK 与自身实现。
- TEST001～004 约束测试互导、公共测试耦合软件、单元测试依赖集成层及真实负载进入默认收集。详见[测试所有权](../testing.md#测试所有权)。

[翻译检查](../development.md#文案归属)与架构检查在 CI 中独立运行。I18N001 检查资源镜像缺失、格式、重复键和空值，I18N002 检查两种语言的键、值类型和占位符，I18N003 提示新增的源码文案。存量按[相对路径和内容指纹](../../scripts/i18n_baseline.json)逐次匹配，迁移后移除对应项。不得整文件放行或为新增文案扩充存量。前端通过行规则识别中文及常见英文属性和提示，不能覆盖所有表达式。

静态检查只覆盖源码能解析的引用和收集条件。插件加载、配置开关、错误时序与真实交付仍需装配测试、pytest 实际收集和[包验证](../testing/integration.md#发行验证)。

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
