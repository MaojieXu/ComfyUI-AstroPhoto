# 文档导航与权责

本文负责长期知识的入口、文件职责和加载路径；不定义领域行为。文档结构或责任变化时更新本页。工程规则及冲突处理以 [AGENTS.md](../AGENTS.md) 为准；一次性需求、决策和证据放在 `.agents/features/`，归档材料不自动成为当前设计。

## 知识所有者

| 类型 | 唯一责任 | 入口与更新条件 |
| --- | --- | --- |
| 产品 | L0 管理产品定位、范围与路线图，L1 按产品能力管理行为、状态和验收 | [产品总览与模块索引](product/requirements.md)：目标行为或范围变化 |
| 架构 | 组成、数据流、模块、数据及校验/恢复所有权 | [总览](architecture/overview.md)、[职责与所有权](architecture/ownership.md)：模块或生命周期变化 |
| 诊断 | 错误码分类、结构化日志、诊断导出、版本提示 | [错误、日志、诊断与版本提示](architecture/diagnostics.md)：错误契约、日志事件、导出或兼容边界变化 |
| 前端 | 宿主边界、状态归属、组件、主题及交互规范 | [前端架构](architecture/frontend.md)：宿主能力或长期交互规范变化 |
| 领域 | 业务规则、状态及不变量 | 下方各领域：领域行为变化 |
| API | 跨边界输入、结果、错误及副作用 | [接口参考](api/README.md)：接口或 Schema 变化 |
| 集成 | 外部系统的能力和责任边界 | 下方集成：进程、注册或外部软件边界变化 |
| 开发 | 环境、测试和发行操作 | [开发与验证](development/setup-and-testing.md)、[测试责任](development/testing.md)、[双包发布](development/publishing.md)：工程入口或发布边界变化 |

声明式节点的接入方式见[节点接口](development/node-interface.md)。新增功能先按[开发入口与标准化检查](development/standardization.md)选择入口、跨边界规则和验收门禁；MCP 工具另读 [mcp-develop](../.agents/skills/mcp-develop/SKILL.md)。

机器可读 Schema、模型和类型定义结构；源码描述实际实现，测试验证选定契约；这些证据不自动覆盖已确认设计。长文可以给出摘要和链接，不重复定义其他所有者的规则。对照源码和现行设计识别差异，未确定的契约记录于相关 Feature。

产品需求按业务模块组织。同一模块的需求合计不超过 300 行时，写在一份 Markdown 中并用标题分节。超过 300 行时，再按可独立查阅和维护的专题考虑拆页。

## 按任务加载

1. 从 [AGENTS.md](../AGENTS.md) 和相关 Feature 记录开始，确认当前约束与需求；Feature 生命周期使用全局 `feature-lifespan` skill。
2. 从[产品总览](product/requirements.md)进入当前任务的 L1 模块，查阅需求表中的状态、来源和证据。修改实现时，结合[架构总览](architecture/overview.md)和[职责](architecture/ownership.md)定位模块，再按链接查领域、API、集成与测试文档。涉及跨模块差异时，查看[待核对事项](product/requirements.md#待核对事项)。
3. 追踪实际生产者、消费者、模型与测试；前端可见改动另读[前端架构](architecture/frontend.md)和 [comfy-frontend](../.agents/skills/comfy-frontend/SKILL.md)。

## 领域

- [存储](domains/storage.md)：数据根、工作区、缓存、文件和恢复。
- [素材](domains/assets.md)：导入、项目、校准与文件所有权。
- [设备](domains/equipment.md)：设备、光路和快照。
- [Siril](domains/siril.md)：处理、预览和结果。
- [工作流](domains/workflow.md)：科学节点、路径、聚合和执行。
- [节点清单](domains/node-list.md)：AstroPhoto 已注册节点的用途、端口和源码。

## 集成

- [ComfyUI](integrations/comfyui.md)：宿主能力、注册与生命周期。
- [MCP](integrations/mcp.md)：进程、连接、发现和部署。
- [Siril](integrations/siril.md)：软件适配及 CLI 边界。
