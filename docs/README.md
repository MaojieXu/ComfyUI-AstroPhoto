# AstroPhoto 文档导航

从用户要完成的操作选一行。按需要追踪实际调用和受影响的消费者，复用已经核对的内容。阶段计划和未实施的设计由活动 Feature 管理。

## 开发入口

| 我要做什么 | 从这里开始 | 需要时再看 |
|---|---|---|
| 判断产品范围与职责 | [产品原则](product.md) | [系统架构与运行边界](architecture.md) |
| 安装环境、启动工作台、监听前端 | [开发实例](development.md#开发实例) | [启动与 watch](development.md#日常开发启动) · [工程命令](../src/frontend_new/README.md#4-命令速查) |
| 维护设备及组合 | [当前业务规则](modules/equipment.md) | [事务与回执](backend/services.md) · [页面保存](frontend/development.md) |
| 定义一次跨端操作 | [跨端契约](contracts.md) | [字段与校验](backend/schemas.md) · [请求与解析](frontend/http.md) |
| 查当前可调用的接口 | [接口查询](api/README.md#查询接口) | [HTTP 路由和身份](backend/http.md) · [错误语义](api/README.md#新后端-http-错误契约) |
| 连接 AI、排查监听与活动 | [连接步骤](modules/mcp.md) | [MCP 运行时](backend/mcp.md) · [最近活动](api/README.md#新版-mcp-最近活动) |
| 设计 MCP 工具 | [工具与调用成本](backend/mcp.md#mcp-tool-设计规范) | [领域接入](backend/mcp.md#领域操作接入) |
| 定位后端实现 | [后端导航](backend/README.md) | [装配](backend/runtime.md) · [存储](backend/storage.md) · [数据库](backend/database.md) · [日志与排障](backend/core.md) |
| 定位前端实现 | [前端导航](frontend/README.md) | [视觉与交互](frontend/design.md) · [公共组件](frontend/components.md) · [状态与重连](frontend/runtime.md) |
| 了解 Software 开发边界 | [节点与软件指南](modules/software.md) | [软件专属测试](modules/software.md#测试结构) · [实际宿主入口](../__init__.py) |
| 选择检查与验收 | [验证分级](testing.md#选择验证范围) | [验证命令](testing.md#验证命令) · [真实宿主](testing.md#真实宿主验证) · [CI](testing.md#ci-与验证结果) |
| 管理脚本、实验与发行 | [工程脚本](development.md#工程脚本) | [开发产物](development.md#开发产物管理) · [性能实验](../benchmark/README.md) · [发行边界](development.md#发行与安装) |

## 文档维护

- 当前可用行为写入业务或技术专题。字段与默认值查实际声明，HTTP 和 MCP 通过注册与发现核实。在说明中保留必要的差异、失败语义和用法，不维护第二份接口清单。
- 使用[交付流程](development.md#交付流程)区分设计、接入、验证和用户验收。只有生效的规则变化才同步相关专题。阶段进度和验收证据留在对应任务记录。
- 工程授权见[仓库规则](../AGENTS.md#沟通与协作)。复核使用[统一评审入口](../.agents/skills/code_review/SKILL.md)。文档和 Skill 不额外授权执行。
- 调整路径和标题后核对入口与锚点。同一职责不超过 300 行保持单文件，超过时按独立阅读任务评估，避免为字数拆分。
