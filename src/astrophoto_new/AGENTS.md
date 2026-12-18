# 新后端开发入口

本目录继承[仓库规则](../../AGENTS.md)。测试、脚本、重启和提交遵循根目录授权。按[后端导航](../../docs/backend/README.md)选择本次需要的专题。

## 从用户操作定位代码

新增或修改 MCP 操作前，先读 [MCP Tool 设计规范](../../docs/backend/mcp.md#mcp-tool-设计规范)，用一条真实用户请求走查参数、消歧、结果与失败恢复，再按[领域操作接入](../../docs/backend/mcp.md#领域操作接入)实施。

1. 首次接手先看[架构与所有权](../../docs/backend/architecture.md)和[业务接入流程](../../docs/backend/development.md)。从 HTTP 路由、MCP 操作或节点入口追到实际读写和返回结果。连续实施按[增量探查](../../AGENTS.md#代码质量)补查差异。
2. 协议差异留在 `api/`、`mcp/` 或宿主适配层。先查 `domain/` 和 `schemas/` 已有类型，再按[模型选择](../../docs/backend/schemas.md#何时新增模型)决定是否拆分。
3. 业务判断和事务编排归 `services/`，查询与关系写入归 `database/repositories/`，表和约束归 `database/models/`。按[职责边界](../../docs/backend/services.md#3-分层边界)复用现有会话、回执和通知机制。配置先查 `core/config/`。
4. 替换设计时沿调用链同步处理受影响的入口、测试和文档，遵守[历史兼容与设计替换](../../AGENTS.md#历史兼容与设计替换)。保留其他 Agent 的改动。

## 公共能力与职责归属

- HTTP、MCP 和节点适配各自协议，共享业务服务。公共执行机制不依赖具体协议。复用已有的取消排空、事务回执、提交后通知和资源释放机制。
- 正式 HTTP 路由在 [api/registry.py](api/registry.py) 组合，ORM 映射在 [database/models/__init__.py](database/models/__init__.py) 显式导入。新增持久化领域要验证干净根上的正式装配、读写与重开，避免测试导入或手动建表掩盖遗漏。
- 按[模型规范](../../docs/backend/schemas.md)复用同语义的 HTTP/MCP 模型，分开协议差异与持久化约束。复用 Core 的严格 JSON 解码，文件与请求各自管理预算。路径、文件和清理逻辑按实际所有权放置。
- 按[异常与错误码](../../docs/backend/core.md#6-异常与错误码)和[结构化日志](../../docs/backend/core.md#8-结构化日志)处理失败。主动区分业务拒绝、提交未知和提交后通知失败。

### MCP 渐进式工具发现

- FastMCP 只公开 `usage_guide`、`list_tool_categories`、`list_category_tools` 和 `call_tool`。分类列表只返回分类信息，选定领域后才返回该域可见操作的 Schema。
- 业务操作在 `mcp/operations/` 按领域声明，由 `registry.py` 显式装配。禁止将内部操作直接注册为公开 Tool，或将全量清单写进公共指南。
- 执行时重新核对可见性、权限与资源使用权，复用公共模型、Service、线程排空和提交回执。参见[领域接入与测试](../../docs/backend/mcp.md#领域操作接入)。

### 后端配置管理

- 新后端运行参数与固定运行策略统一在 [core/config/](core/config/) 按领域维护。新增前检查现有定义与消费者，禁止在业务模块重复默认值或自行读取环境变量。
- 区分外部设置、内部策略、协议及安全约束。集中管理不等于对外开放。只向消费者传递必要设置，不建立全局可变配置。修改时核对启动脚本、实际调用链、测试和[配置指南](../../docs/backend/config.md)。

## 验证与交付

- 公共机制在所属模块验证，调用方覆盖接入风险。测试 Probe 和隔离装配不能作为正式业务建表或注册的模板。

- 按[测试所有权](../../docs/testing.md#测试所有权)选择落点。公共 Python 测试在 `tests_new/` 先按层级、再按模块组织。具体 Software 的测试、夹具和样本留在该软件的独立测试目录。
- 按[统一验证分级](../../docs/testing.md#选择验证范围)合并本批 pytest 与 Ruff 检查，优先补能复现本次风险的用例。命令见[验证命令](../../docs/testing.md#验证命令)。
- 按[宿主重启条件](../../AGENTS.md#开发环境与操作授权)交付。分别报告本次执行、复用证据、实际接入和未验证项。
