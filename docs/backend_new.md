# AstroPhoto 新后端开发指南

适用于 Windows 下的 [src/astrophoto_new/](../src/astrophoto_new/) 和 [tests_new/](../tests_new/)。原 ComfyUI 加载新版工作台，已接入运行时、最小存储、SQLite、HTTP 状态与身份、MCP 监听与发现及提交后通知。当前正式业务分类和节点列表为空。Probe 属于隔离测试，不能证明正式设备或素材业务已交付。

**运行边界**　[扩展根入口](../__init__.py)直接调用 `astrophoto_new.host.extension.load_extension()`，由原 ComfyUI 宿主提供 HTTP 8188 和内置 MCP 8765。见[开发实例](development.md#开发实例)。薄测试入口只用于隔离验证。发行过滤与构件完整性须在发布前单独处理。

| 任务 | 按需阅读 |
|---|---|
| 新增业务或定位公共能力 | [架构与所有权](backend/architecture.md) · [功能接入](backend/development.md) |
| 追踪启动、服务注入、关闭排空、通知 | [应用与宿主](backend/runtime.md) |
| 启动配置、运行策略与注入 | [配置管理](backend/config.md) |
| 异常、文件与日志 | [Core](backend/core.md) |
| 判断可用数据根与使用权 | [存储运行时](backend/storage.md) |
| 修改表、事务或备份 | [数据库](backend/database.md) |
| 共享业务字段和输入输出 | [Schema 规范](backend/schemas.md) |
| HTTP 注册、权限和双身份 | [HTTP](backend/http.md) · [错误契约](api/README.md#新后端-http-错误契约) |
| 监听、重试、工具、指南与活动识别 | [MCP](backend/mcp.md) |
| 选择验证与交付方式 | [测试设计](#11-测试设计) · [标准开发流程](#12-标准开发流程) |

## 1. 开发原则

- 按模块化单体组织后端。沿一次业务操作追踪入口、业务决策、持久化和返回结果。每一层都应有明确职责。
- 先查标准库、现有依赖和 ComfyUI 公开能力。提取公共组件前，确认调用者需要共享相同的规则、失败语义和资源生命周期。
- 外部输入在入口校验。内部沿用已确认的类型和契约。文件、锁和会话状态可能随时间改变，在实际使用时按风险复查。
- 遵循[项目设计替换规则](../AGENTS.md#历史兼容与设计替换)。旧源码用于理解业务行为。数据库、配置、HTTP、MCP、错误码和工作流按已确认的新契约直接实现，不建立兼容分支。保留当前所需的一致性、权限、并发、资源释放和故障恢复保护。
- 让实现和测试围绕同一业务结果设计。不要为测试改变生产接口，也不要因假设的性能瓶颈增加缓存、队列或线程池。
- 源码、注释和测试遵循[代码语言规范](development.md#代码语言规范)。开发文档用中文，示例沿用真实 Python 接口。

## 2. 技术栈与选型

解释器范围、运行依赖与工具配置见 [pyproject.toml](../pyproject.toml)，默认开发版本见 [.python-version](../.python-version)，可复现的依赖解析结果见 [uv.lock](../uv.lock)。安装与依赖同步见[开发指南](development.md#环境初始化)。

| 技术 | 何时使用 |
| --- | --- |
| Python、uv | 独立开发环境，宿主只安装运行依赖 |
| Pydantic、Pydantic Settings | 校验项目元数据，读取并验证启动环境变量 |
| dataclass、StrEnum | 内部诊断事实、稳定的业务错误码和分类 |
| pathlib、tempfile、os | 路径检查、同目录暂存和文件发布 |
| structlog、logging | 生成结构化事件，隔离宿主日志配置，协调文件写入 |
| ContextVar | 绑定当前调用的关联编号，离开作用域后恢复 |
| SQLAlchemy 2.x、sqlite3 | 声明式 ORM、同步事务、数据库校验与一致性快照 |
| pytest、Ruff | 行为验证、导入排序、静态检查和格式化 |
| aiohttp | 复用宿主路由表、启动与清理钩子 |
| filelock | Windows 数据根独占保护 |
| FastMCP、MCP SDK、Uvicorn | 嵌入式 Streamable HTTP、协议发现和调用 |

## 3. 目录与职责

以下路径相对 `src/astrophoto_new/`。包内使用相对导入，外部调用示例使用完整包名。

| 源码 | 负责 | 交给调用方或其他模块 |
| --- | --- | --- |
| [core/config/](../src/astrophoto_new/core/config/) | 项目身份、应用与 MCP 启动设置、各领域运行策略 | 目录创建、持久化用户偏好、端口监听 |
| [core/errors.py](../src/astrophoto_new/core/errors.py) | 异常对象、失败事实和写入结果不确定的语义 | 底层异常转换、事务状态跟踪 |
| [core/error_catalog.py](../src/astrophoto_new/core/error_catalog.py) | 错误码及业务分类 | HTTP 状态、MCP 消息和界面翻译 |
| [core/paths.py](../src/astrophoto_new/core/paths.py) | 路径语法、链接检查、相对键拼接 | 工作区归属、卷准入、配额和删除权限 |
| [core/json_codec.py](../src/astrophoto_new/core/json_codec.py) | UTF-8 对象解码及非有限数值拒绝 | HTTP 状态与文件读取 |
| [core/files.py](../src/astrophoto_new/core/files.py) | JSON 对象读写、小文件原子发布、短暂占用重试 | 大型 FITS 流式处理、文件所有权和恢复 |
| [core/logging/setup.py](../src/astrophoto_new/core/logging/setup.py) | Logger 装配、会话选择与替换 | 宿主启动、卸载时机 |
| [core/logging/processors.py](../src/astrophoto_new/core/logging/processors.py) | 上下文、字段筛选、异常转换、UTC 时间和 JSON 序列化 | 选择本次业务确实需要的事实 |
| [core/logging/session.py](../src/astrophoto_new/core/logging/session.py) | 会话写入、历史清理、快照、关闭 | 下载鉴权、业务数据根重置 |
| [database/engine.py](../src/astrophoto_new/database/engine.py) | 物理连接、文件安全、WAL 与事务模式 | 卷准入、数据根锁、正式发布 |
| [database/models/](../src/astrophoto_new/database/models/) | Base、TimestampMixin、StorageIdentity | 业务实体与引用规则 |
| [database/schema.py](../src/astrophoto_new/database/schema.py) | 独占建库、结构与身份验证、健康检查 | 数据根实例 ID 的来源 |
| [database/errors.py](../src/astrophoto_new/database/errors.py) | SQLite 结果码和异常链 | 约束冲突的业务语义 |
| [database/session.py](../src/astrophoto_new/database/session.py) | 读写事务、提交结果、提交后通知 | 业务范围、可查询凭据、宿主消息投递 |
| [database/backup.py](../src/astrophoto_new/database/backup.py) | 只读来源、一致性复制、副本复验 | 暂存目录清理、恢复编排与素材文件备份 |
| [schemas/common.py](../src/astrophoto_new/schemas/common.py) | 公共输入、查询、输出和标识符模型 | 具体业务字段及约束 |
| [api/registry.py](../src/astrophoto_new/api/registry.py) | 组合正式与显式注入的路由 | 请求执行和宿主装配 |
| [api/router.py](../src/astrophoto_new/api/router.py) | 路由声明、注册与调度 | 宿主启动和卸载 |
| [api/request.py](../src/astrophoto_new/api/request.py) | 请求体预算、解析与输入校验 | 业务规则和原生文件流 |
| [api/response.py](../src/astrophoto_new/api/response.py) | 公开字段投影、回执和编码 | 事务提交结果判断 |
| [api/errors.py](../src/astrophoto_new/api/errors.py) | HTTP 状态、错误码和可公开的诊断 | 领域错误及 MCP 表达 |
| [api/dependencies.py](../src/astrophoto_new/api/dependencies.py) | HTTP 调用者与存储租约绑定 | 实例装配与资源关闭顺序 |
| [api/middleware/security.py](../src/astrophoto_new/api/middleware/security.py) | 部署、来源、访问策略及调用者限制 | 具体业务操作权限 |
| [api/middleware/logging.py](../src/astrophoto_new/api/middleware/logging.py) | 请求关联、耗时与结果 | 业务事实与日志文件管理 |
| [runtime.py](../src/astrophoto_new/runtime.py) | 应用依赖视图 | HTTP 请求解析 |
| [core/concurrency.py](../src/astrophoto_new/core/concurrency.py) | 工作线程取消与排空 | 协议错误转换 |
| [core/receipts.py](../src/astrophoto_new/core/receipts.py) · [error_details.py](../src/astrophoto_new/core/error_details.py) | 写入回执和公开引用 | 业务提交与协议封装 |
| [app.py](../src/astrophoto_new/app.py) | 装配、运行身份与关闭顺序 | 宿主 API 适配 |
| [host/](../src/astrophoto_new/host/) | V3 接入、事件投递 | 业务决策 |
| [storage/](../src/astrophoto_new/storage/) | 根锁、初始化、绑定与租约 | SQLite 事务 |
| [api/routes/status.py](../src/astrophoto_new/api/routes/status.py) | 概览、详情和重试 | 监听生命周期 |
| [MCP 协议入口](../src/astrophoto_new/mcp/entrypoints.py) | 四入口与协议错误投影 | 正式业务注册 |
| [领域装配](../src/astrophoto_new/mcp/registry.py) · [操作声明](../src/astrophoto_new/mcp/operations/) | [领域接入](backend/mcp.md#领域操作接入)、业务调用适配 | 业务规则与数据库查询 |
| [监听](../src/astrophoto_new/mcp/lifecycle.py) | 启停、目录工厂、状态与重试 | 领域权限 |

## 4. 架构分层与依赖方向

见[架构与资源所有权](backend/architecture.md)，按调用链确认公共运行时、协议适配、存储使用权与提交回执的负责人。

### 跨端契约变更

按[跨端契约设计指南](contracts.md)对齐消费者和联调证据。后端重点核对公开字段到业务操作、存储约束和错误投影的映射。输入缺省、显式清空和无变化提交分别覆盖。

### 领域建模与生命周期

从[资源所有权](product.md#5-所有权与生命周期)和实际查询路径决定表结构。先写出改名、解除关系、删除后应保留的事实，再定外键和事务范围。

| 判断 | 建模原则 |
|---|---|
| 同名或改名后怎样识别 | 稳定 ID 负责身份，名称负责检索与展示，唯一范围由业务定义 |
| 子项能否脱离父项存在 | 独立资源通过 ID 关联，删除关系保留目标。仅对确实随所有者消失的内容考虑级联 |
| 当时的事实是否必须可查 | 查当前资料用引用。需要保留当时事实时只保存必要快照，明确写入时点和更正范围，不随当前档案改写 |
| 谁控制状态 | 主动停用等用户意图持久化。由成员状态决定的可用性按当前事实计算，在实际写入时复核 |
| 变更是否产生新身份 | 解绑只移除关系，停用保留身份，另存生成新 ID 并明确复用与排除项，删除按实际依赖判断 |

例如成员恢复后，组合仍可能被主动停用。将两种原因合并到一个可写布尔值会丢失用户意图。没有独立查询、约束或生命周期需求时，不提前引入版本表、历史实体或状态同步任务。


## 11. 测试设计

公共 Python 测试按层级优先、模块次之组织。测试选择取决于要证明的行为。完整归属、命令与 CI 范围见[测试规范](testing.md#测试所有权)。

| 验证目标 | 实际测试入口 |
| --- | --- |
| 配置、异常、路径、JSON 预算与日志字段筛选 | [Core 单元测试](../tests_new/unit/core/) |
| 真实文件发布、链接、并发、日志会话与失败清理 | [Core 集成测试](../tests_new/integration/core/) |
| SQLite 错误分类、建库、事务、时间、通知和快照 | [数据库单元测试](../tests_new/unit/database/) · [数据库集成测试](../tests_new/integration/database/) |
| HTTP 输入、权限、资源释放、并发与跨端响应 | [单元测试](../tests_new/unit/api/) · [集成测试](../tests_new/integration/api/) · [契约测试](../tests_new/contract/http/) |
| MCP 发现、权限和写入结果 | [MCP 契约测试](../tests_new/contract/mcp/) |
| 应用装配、根保护、MCP 及跨端事务 | [Host](../tests_new/integration/host/) · [Storage](../tests_new/integration/storage/) · [MCP](../tests_new/integration/mcp/) · [Probe](../tests_new/integration/runtime/test_probe.py) |

协议字段与错误语义归契约测试，真实宿主完整流程归端到端测试。具体 Software 的全部场景由软件独立维护。避免逐个测试私有函数、重复验证框架行为或在不同层重复相同断言。

## 12. 标准开发流程

按[后端功能接入流程](backend/development.md)选择实现和验收步骤。
