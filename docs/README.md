# AstroPhoto 文档导航

开发和排查新版功能从对应指南、实际入口与接口契约开始。旧版资料只用于迁移对照。环境、验证、发行与授权见[公共工程管理](#公共工程管理)。

新版统一在 [8188](http://127.0.0.1:8188/) 开发与展示，MCP 使用 8765。见[开发实例与接入状态](development.md#开发实例)。

## 新实现开发入口

| 当前任务 | 阅读入口 |
|---|---|
| 产品设计与范围取舍 | [产品原则](product.md) · [决策分工](../AGENTS.md#产品与工程决策) |
| 设计前后端与 MCP 的共同操作 | [跨端契约](contracts.md) · [查询已注册接口](api/README.md#查询接口) |
| 开发环境、分工与交付 | [日常开发启动](development.md#日常开发启动) · [交付流程](development.md#交付流程) |
| 设计测试和补齐联调证据 | [测试分层](testing.md#测试分层) · [跨阶段验收](testing.md#跨阶段验收) |

前后端实现与评审入口如下。

| 任务 | 开发指南 | 代码评审 |
| --- | --- | --- |
| 新后端 `src/astrophoto_new/` 与公共测试 `tests_new/` | [后端入口与职责](backend_new.md) · [Core](backend/core.md) · [数据库](backend/database.md) · [HTTP](backend/http.md) · [应用与宿主](backend/runtime.md) · [存储](backend/storage.md) · [MCP 实现](backend/mcp.md) | [backend_code_review](../.agents/skills/backend_code_review/SKILL.md) |
| 新前端 `src/frontend_new/` 与对应测试 | [前端开发指南](frontend_new.md) · [架构](frontend/architecture.md) · [功能接入](frontend/development.md) · [运行时](frontend/runtime.md) · [HTTP](frontend/http.md) · [组件](frontend/components.md) · [设计](frontend/design.md) · [测试设计](frontend_new.md#5-测试设计) | [frontend_code_review](../.agents/skills/frontend_code_review/SKILL.md) |

## 当前运行宿主参考

[扩展入口](../__init__.py)加载 `astrophoto_new` 与 `js_new/`。前端操作见[工程手册](../src/frontend_new/README.md)，核对运行实例见[宿主验证](development.md#宿主验证)，公共接口见[接口参考](api/README.md)。

[MCP 服务与连接](modules/mcp.md) · [最近活动](api/README.md#新版-mcp-最近活动)。

开发 Software、选择节点参数或组织专属测试时，查阅 [Software 开发指南](modules/software.md)、[测试结构](modules/software.md#测试结构)和[基础节点实现](../src/astrophoto_software/basic_nodes/)。

## 旧版实现与迁移参考

以下表格用于还原旧工程的业务行为。新版的接口、组件和测试入口以本页上方的新工程指南为准。

| 任务 | 首先阅读 | 主要落点 |
| --- | --- | --- |
| 修改素材、导入、项目或校准 | [素材模块](modules/assets.md) | `src/astrophoto/assets/`；[测试入口](modules/assets.md#代码与测试入口) |
| 修改设备、设备组合或拍摄预设 | [设备模块](modules/equipment.md) | `src/astrophoto/equipment/`；[测试入口](modules/equipment.md#代码与测试入口) |
| 修改数据根、工作区或任务 | [存储模块](modules/storage.md) | `src/astrophoto/storage/`；[测试入口](modules/storage.md#代码与测试入口) |
| 核对 Core 节点、执行或节点预览 | [工作流模块](modules/workflow.md) | `src/astrophoto/nodes/`、`src/astrophoto/workflow/`、`src/frontend/src/node_components/` |
| 对照旧版界面与宿主适配 | [旧版前端源码](../src/frontend/src/) | `src/frontend/src/`，仅用于迁移对照 |
| 修改错误码、日志、诊断或宿主信息 | [诊断模块](modules/diagnostics.md) | `src/astrophoto/core/error_catalog.py`、`src/astrophoto/system/`；[测试入口](modules/diagnostics.md#代码与测试入口) |
| 核对旧版 MCP 业务 | [旧版 MCP 契约](api/mcp/contracts.md) | `src/astrophoto/mcp/` |
| 核对宿主 HTTP 业务接口 | [接口参考](api/README.md)、[HTTP 契约](api/http/contracts.md) | `src/astrophoto/api/`、各领域 `routes.py` |
| 了解系统组成、依赖方向或数据流 | [架构总览](architecture.md) | `src/astrophoto/`、`src/astrophoto_software/`、`src/astrophoto/mcp/` |

## 公共工程管理

- [环境初始化](development.md#环境初始化) · [日常开发启动](development.md#日常开发启动) · [常用命令](development.md#常用命令)
- [新增或修改功能](development.md#新增或修改功能) · [测试所有权](testing.md#测试所有权) · [运行与验证](testing.md#运行与验证)
- [开发产物管理](development.md#开发产物管理) · [发行与安装](development.md#发行与安装)
- [Agent 协作与授权](../AGENTS.md#沟通与协作) · [需求与事实判断](../AGENTS.md#需求与事实判断) · [任务收尾反馈](../AGENTS.md#任务收尾反馈)

## 文档维护

- 只描述当前项目。每项长期规则在所属模块维护，其他页面链接到该处。阶段计划和验收记录留在任务记录中。
- 节点与依赖分别以注册表和项目配置为准。接口按[查询说明](api/README.md#查询接口)核对实际声明，变更时同步契约、示例和调用方。
- 移动页面或更改标题时检查相关入口和锚点。同一职责的 Markdown 在 300 行以内保持单文件，超过后再评估分层。
