# AstroPhoto 后端开发指南

适用于 Windows 下的 [src/astrophoto_new/](../../src/astrophoto_new/) 和 [tests_new/](../../tests_new/)。宿主装配见[应用与宿主](runtime.md)，启动与隔离环境见[开发实例](../development.md#开发实例)。

| 任务 | 按需阅读 |
|---|---|
| 新增业务或定位公共能力 | [架构与所有权](architecture.md) · [功能接入](development.md) |
| 设备与组合的业务、事务及回执 | [业务服务与事务编排](services.md) |
| 素材文件、媒体转换与任务 | [格式与样本](media.md) · [发布与补偿](storage.md#文件发布与恢复) · [后台操作](services.md#后台操作与恢复) |
| 追踪启动、服务注入、关闭排空、通知 | [应用与宿主](runtime.md) |
| 启动配置、运行策略与注入 | [配置管理](config.md) |
| 异常、文件与日志 | [Core](core.md) |
| 判断可用数据根与使用权 | [存储运行时](storage.md) |
| 修改表、事务或备份 | [数据库](database.md) |
| 共享业务字段和输入输出 | [Schema 规范](schemas.md) |
| HTTP 注册、权限和双身份 | [HTTP](http.md) · [错误契约](../api/README.md#新后端-http-错误契约) |
| 设计或修改 MCP 业务操作 | [MCP Tool 设计规范](mcp.md#mcp-tool-设计规范) · [开发前自检](mcp.md#开发前自检) · [领域操作接入](mcp.md#领域操作接入) |
| MCP 监听、重试、指南与活动识别 | [连接与状态](mcp.md#连接与状态) · [指南与活动](mcp.md#指南与活动) |
| 选择验证与交付方式 | [测试设计](development.md#测试设计) · [选择验证范围](../testing.md#选择验证范围) |

补充索引：[目录与职责](architecture.md#目录与职责) · [领域建模](architecture.md#领域建模与生命周期) · [跨端契约](../contracts.md) · [统一评审](../../.agents/skills/code_review/SKILL.md)

## 开发原则

外部输入在入口校验，内部沿用确认的类型。文件、锁和会话状态在使用时按风险复查。共享组件须具备相同的规则、失败语义和资源生命周期。避免为测试改变生产接口，或为假设的性能瓶颈增加缓存、队列或线程池。

按[契约与分工](../development.md#契约与分工)先定位已有的 [Schema](schemas.md)、[业务事务与回执](services.md)、[存储使用权](storage.md)、[HTTP](http.md) 和 [MCP 入口](mcp.md)。核对正式注册与真实消费者，再补本批缺失的能力。业务实现与对应测试一起交付，共享装配和跨协议断言集中复核。

## 技术栈与选型

解释器范围、运行依赖与工具配置见 [pyproject.toml](../../pyproject.toml)，默认开发版本见 [.python-version](../../.python-version)，可复现的依赖解析结果见 [uv.lock](../../uv.lock)。安装与依赖同步见[开发指南](../development.md#环境初始化)。

| 技术 | 何时使用 |
| --- | --- |
| Python、uv | 独立开发环境，宿主只安装运行依赖 |
| Pydantic、Pydantic Settings | 校验业务输入输出和启动环境变量 |
| dataclass、StrEnum | 内部诊断事实、稳定的业务错误码和分类 |
| pathlib、tempfile、os | 路径检查、同目录暂存和文件发布 |
| structlog、logging | 生成结构化事件，隔离宿主日志配置，协调文件写入 |
| ContextVar | 绑定当前调用的关联编号，离开作用域后恢复 |
| SQLAlchemy 2.x、sqlite3 | 声明式 ORM、同步事务、数据库校验与一致性快照 |
| pytest、Ruff | 行为验证、导入排序、静态检查和格式化 |
| aiohttp | 复用宿主路由表、启动与清理钩子 |
| filelock | Windows 数据根独占保护 |
| FastMCP、MCP SDK、Uvicorn | 嵌入式 Streamable HTTP、协议发现和调用 |
