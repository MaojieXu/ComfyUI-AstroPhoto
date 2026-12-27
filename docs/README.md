# AstroPhoto 文档导航

从用户要完成的操作选一行。按需要追踪实际调用和受影响的消费者，复用已经核对的内容。从[需求总览](../.agents/notes/README.md)查看各 Feature 的范围、进度、依赖和开发顺序。

## 最短阅读路径

按当前问题选入口，不顺序通读。根规则管授权，目录规则管归属，Skill 管步骤，专题保存范例与反例。已确认方案和未变化证据直接复用。

先看根规则和目标目录规则。解释行为只查入口与真实调用；局部视觉调整查[同类范例](frontend/components.md#标准实现索引)和[视觉规范](frontend/design.md)；跨端改动查[契约](contracts.md)及相关消费者。接续开发先读活动日志与当前批次，历史实测按需查。只在现有证据不足时展开下一层。

## 开发入口

| 我要做什么 | 从这里开始 | 需要时再看 |
|---|---|---|
| 命名、职责说明及历史基线 | [分层命名与自动准入](standards/naming.md) | 规则编号、检查命令和协议例外 |
| 手动复盘开发过程 | [project-retrospective](../.agents/skills/project-retrospective/SKILL.md) | 仅用户明确调用 `$project-retrospective` 才执行。默认 Standard 只读，按问题查证。完整历史或量化审计才用 Deep，不自动触发或提醒 |
| 判断产品范围与职责 | [产品原则](product.md) | [系统架构与运行边界](architecture.md) |
| 写开发文档、设计功能或判断开工条件 | [统一编写标准](feature-design.md) · [就绪判定](feature-design.md#设计就绪判定) | [设计工作流](../.agents/skills/feature-design/SKILL.md) · [贯穿示例](feature-design.md#贯穿示例排除序列帧) |
| 获准实施复杂业务、跨端变更或大型重构 | [implementation](../.agents/skills/implementation/SKILL.md) | [跨端示例](../.agents/skills/implementation/references/integration.md) · [重构示例](../.agents/skills/implementation/references/refactor.md)。小改动直接按目录规范处理 |
| 安装环境、启动工作台、监听前端 | [开发实例](development.md#开发实例) | [启动与 watch](development.md#日常开发启动) · [工程命令](../src/frontend/README.md#4-命令速查) |
| 维护设备及组合 | [当前业务规则](modules/equipment.md) | [事务与回执](backend/services.md) · [页面保存](frontend/development.md) |
| 制定业务批次、分配实现和交接 | [实施模板](development.md#实施派工模板) | [独立评审](../.agents/skills/code_review/SKILL.md#3-评审深度与委派授权) · [证据归属](../.agents/skills/feature-lifespan/SKILL.md) |
| 导入、追加或导出素材 | [媒体格式与保真](backend/media.md) | [发布与恢复](backend/storage.md#文件发布与恢复) · [工作台任务](frontend/runtime.md#任务栏接入要求) |
| 核对失联、重试及跨端结果 | [长任务核账](contracts.md#长任务核账) | [后台操作](backend/services.md#后台操作与恢复) · [素材 MCP](backend/mcp.md#素材操作) |
| 定义一次跨端操作 | [跨端契约](contracts.md) · [分层校验职责](contracts.md#分层校验职责) | [字段与校验](backend/schemas.md) · [请求与解析](frontend/http.md) |
| 查当前可调用的接口 | [接口查询](api/README.md#查询接口) | [HTTP 路由和身份](backend/http.md) · [错误语义](api/README.md#新后端-http-错误契约) |
| 连接 AI、排查监听与活动 | [连接步骤](modules/mcp.md) | [MCP 运行时](backend/mcp.md) · [最近活动](api/README.md#新版-mcp-最近活动) |
| 设计 MCP 工具 | [工具与调用成本](backend/mcp.md#mcp-tool-设计规范) | [领域接入](backend/mcp.md#领域操作接入) |
| 定位后端实现 | [后端导航](backend/README.md) | [装配](backend/runtime.md) · [存储](backend/storage.md) · [数据库](backend/database.md) · [日志与排障](backend/core.md) |
| 定位前端实现 | [前端导航](frontend/README.md) | [视觉与交互](frontend/design.md) · [公共组件](frontend/components.md) · [状态与重连](frontend/runtime.md) |
| 了解 Software 开发边界 | [节点与软件指南](modules/software.md) | [软件专属测试](modules/software.md#测试结构) · [实际宿主入口](../__init__.py) |
| 判断是否需要测试、编写或精简用例 | [测试准入](testing/design.md#测试准入) · [test-design](../.agents/skills/test-design/SKILL.md) | [集成与契约](testing/integration.md) |
| 选择检查与验收 | [本地测试分级](testing.md#本地测试分级) · [验证范围](testing.md#选择验证范围) | [本地入口](testing/execution.md#本地分级入口) · [验证命令](testing/execution.md#验证命令) · [真实宿主](testing/host.md#真实宿主验证) · [CI](testing/execution.md#ci-与验证结果) |
| 分析慢操作、性能回归或模块基准 | [performance-analysis](../.agents/skills/performance-analysis/SKILL.md) · [探查与恢复](../.agents/skills/performance-analysis/references/workflow.md) · [三个案例](../.agents/skills/performance-analysis/references/evidence.md#三个可复用案例) | [基准入口](../tests/performance/README.md#按模块运行) · [测量与正确性](testing.md#测试与性能评估) |
| 设计用户可见操作 | [默认展示与确认](product.md#默认展示与确认) · [页面复用](frontend/components.md#组件复用顺序) | [交互设计](feature-design.md#03-工作台交互) · [视觉验收](frontend/design.md#视觉验收) |
| 管理脚本、实验与发行 | [脚本入口](../scripts/README.md) | [开发产物](development.md#开发产物管理) · [性能实验](../tests/performance/README.md) · [发行边界](development.md#发行与安装) |

## 文档维护

- 当前可用行为写入业务或技术专题。字段与默认值查实际声明，HTTP 和 MCP 通过注册与发现核实。在说明中保留必要的差异、失败语义和用法，不维护第二份接口清单。
- 按[设计标准](feature-design.md)逐批判定就绪，使用[交付流程](development.md#交付流程)区分设计、接入、验证和用户验收。只有生效的规则变化才同步相关专题。阶段进度和验收证据留在对应任务记录。
- 工程授权见[仓库规则](../AGENTS.md#沟通与协作)。复核使用[统一评审入口](../.agents/skills/code_review/SKILL.md)。文档和 Skill 不额外授权执行。
- 调整路径和标题后核对入口与锚点。同一职责不超过 300 行保持单文件，超过时按独立阅读任务评估，避免为字数拆分。
