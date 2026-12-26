# 后端开发入口

继承[根规则](../../AGENTS.md)。按当前业务查[后端导航](../../docs/backend/README.md)，只补本次证据缺口。

## 从用户操作定位代码

从 HTTP、MCP 或节点追到实际读写和回读。首次接入看[所有权](../../docs/backend/architecture.md)和[装配](../../docs/backend/development.md)。变更依赖方向或测试归属时运行[架构检查](../../docs/backend/architecture.md#架构检查)。
- 节点实现按[节点结构](../../docs/modules/software.md#节点结构)区分软件算法与内置资源动作。先查所属清单，涉及共享机制时再按[后端归属](../../docs/backend/architecture.md)定位 SDK、宿主适配或执行服务。
- 协议差异留在 `api/`、`mcp/` 或宿主适配层。先查 `domain/` 和 `schemas/` 已有类型，再按[模型选择](../../docs/backend/schemas.md#何时新增模型)决定是否拆分。
- 业务判断和事务编排归 `services/`，查询与关系写入归 `database/repositories/`，表和约束归 `database/models/`。按[职责边界](../../docs/backend/services.md#3-分层边界)复用现有会话、回执和通知机制。配置先查 `core/config/`。

优先对照[正式素材模型](database/models/assets.py)、[共享 Schema](schemas/assets.py)、[查询与统计](database/repositories/assets/queries.py)和[资料服务](services/assets/service.py)。复用注册、过滤和事务方式，帧位置、校正默认值和设备快照只适用于对应领域。Repository 可在调用者会话内返回 ORM 行；跨会话或线程前先投影，见[数据库示例](../../docs/backend/database.md#会话内投影)。

## 公共能力与职责归属

- 已标准化的时间、数值和模型直接复用。跨端按[边界反例](../../docs/contracts.md#边界反例)确认职责。
- 遵守[事务归属](../../AGENTS.md#事务归属)。同一个结果的明细和进度一起提交。批量操作先找逐项开库、重复 COUNT 和明细二次加载。文件读写、跨线程和提交后的核账按实际时序保留独立保护。
- 素材按[文件身份](../../AGENTS.md#媒体文件身份)核实归属，跨库、等待或提交后只复核失效事实。
- SQLAlchemy 映射和数据库约束保护落库结果。预检后可能变化的记录版本、当前引用和文件身份仍须在事务或实际操作前核对。区分可重试失败与提交结果未知，后者先核账，禁止各层自行重放。
- 写入有多个入口或允许重试时，先按[长任务核账](../../docs/contracts.md#长任务核账)划清原动作、目标、版本、重新授权范围和已提交单元。沿公开入口核对省略、显式空值、实际存储和回读。短事务只检查适用分支。
- 正式 HTTP 路由在 [api/registry.py](api/registry.py) 组合，ORM 映射在 [database/models/__init__.py](database/models/__init__.py) 显式导入。新增持久化领域要验证干净根上的正式装配、读写与重开，避免测试导入或手动建表掩盖遗漏。
- 按[模型规范](../../docs/backend/schemas.md)复用同语义的 HTTP/MCP 模型，分开协议差异与持久化约束。复用 Core 的严格 JSON 解码，文件与请求各自管理预算。路径、文件和清理逻辑按实际所有权放置。 涉及转换时先核对[媒体保真](../../docs/backend/media.md)，涉及删除和补偿时先核对[所有权](../../docs/backend/storage.md#文件所有权)。
- 按[异常与错误码](../../docs/backend/core.md#6-异常与错误码)和[结构化日志](../../docs/backend/core.md#8-结构化日志)处理失败。主动区分业务拒绝、提交未知和提交后通知失败。

### MCP 渐进式工具发现

新增或修改 MCP 操作前，先读 [MCP Tool 设计规范](../../docs/backend/mcp.md#mcp-tool-设计规范)，用一条真实用户请求走查参数、消歧、结果与失败恢复，再按[领域操作接入](../../docs/backend/mcp.md#领域操作接入)实施。
- FastMCP 只公开 `usage_guide`、`list_tool_categories`、`list_category_tools` 和 `call_tool`。遵循[分级发现契约](../../docs/backend/mcp.md#公开入口)，仅按选定操作生成 Schema。
- 业务操作在 `mcp/operations/` 按领域声明，由 `registry.py` 显式装配。禁止将内部操作直接注册为公开 Tool，或将全量清单写进公共指南。
- 需要模型连续回传的标识先查原始对象已有的身份与生命周期，再按[短编号契约](../../docs/backend/mcp.md#短编号与核账)判断是否需要协议适配。
- 执行时重新核对可见性、权限与资源使用权，复用公共模型、Service、线程排空和提交回执。参见[领域接入与测试](../../docs/backend/mcp.md#领域操作接入)。

### 后端配置管理

- 新后端运行参数与固定运行策略统一在 [core/config/](core/config/) 按领域维护。新增前检查现有定义与消费者，禁止在业务模块重复默认值或自行读取环境变量。
- 区分外部设置、内部策略、协议及安全约束。集中管理不等于对外开放。只向消费者传递必要设置，不建立全局可变配置。修改时核对启动脚本、实际调用链、测试和[配置指南](../../docs/backend/config.md)。

## 验证与交付

- 按[测试准入](../../docs/testing/design.md#测试准入)核对已有证据。公共机制由所属模块验证，调用方只补接入独有风险。测试 Probe 和隔离装配不能作为正式业务建表或注册的模板。
- 公共签名变化先同步导出、装配和实际消费者。按[验证范围](../../docs/testing.md#选择验证范围)选择受影响的注册、写入、失败或回读路径。公共 tests/ 与 Software 测试分开运行。
- 遵守[宿主重启条件](../../AGENTS.md#开发环境与操作授权)，交付区分自动化和实机。
