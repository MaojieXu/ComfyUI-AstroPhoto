# AstroPhoto 文档导航

从任务进入业务规则和代码。环境、监听构建和宿主启动见[开发指南](development.md)，测试归属与命令见[测试规范](testing.md)，操作授权见 [AGENTS.md](../AGENTS.md)。

## 新实现开发入口

| 任务 | 开发指南 | 代码评审 |
| --- | --- | --- |
| 新后端 `src/astrophoto_new/` 与公共测试 `tests_new/` | [后端开发指南](backend_new.md) · [配置](backend_new.md#5-配置管理) · [异常](backend_new.md#6-异常与错误码) · [路径与文件](backend_new.md#7-路径与文件操作) · [日志](backend_new.md#8-结构化日志) | [backend_code_review](../.agents/skills/backend_code_review/SKILL.md) |
| 新前端 `src/frontend_new/` 与对应测试 | [前端开发指南](frontend_new.md) · [目录与职责](frontend_new.md#3-目录与职责) · [测试设计](frontend_new.md#9-测试设计) | [frontend_code_review](../.agents/skills/frontend_code_review/SKILL.md) |

## 按任务进入

下表用于核对当前宿主的业务行为和接口。宿主仍加载 `src/astrophoto/`，其中的实现方式不约束新后端。新包当前只实现了 Core 基础设施，MCP 配置可独立加载，实际 MCP 服务和工具仍由宿主现行包提供。

| 任务 | 首先阅读 | 主要落点 |
| --- | --- | --- |
| 修改素材、导入、项目或校准 | [素材模块](modules/assets.md) | `src/astrophoto/assets/`；[测试入口](modules/assets.md#代码与测试入口) |
| 修改设备、设备组合或拍摄预设 | [设备模块](modules/equipment.md) | `src/astrophoto/equipment/`；[测试入口](modules/equipment.md#代码与测试入口) |
| 修改数据根、工作区或任务 | [存储模块](modules/storage.md) | `src/astrophoto/storage/`；[测试入口](modules/storage.md#代码与测试入口) |
| 开发 Software、选择节点参数与控件、组织软件测试 | [Software 开发指南](modules/software.md) | [基础节点模块](../src/astrophoto_software/basic_nodes/) · [测试结构](modules/software.md#测试结构) |
| 核对 Core 节点、执行或节点预览 | [工作流模块](modules/workflow.md) | `src/astrophoto/nodes/`、`src/astrophoto/workflow/`、`src/frontend/src/node_components/` |
| 修改前端界面、宿主适配或交互 | [前端模块](modules/frontend.md)、[宿主视觉基线](modules/frontend-design.md)、[组件选型](modules/frontend-components.md) | `src/frontend/src/`；方案先确认，按 [comfy-frontend](../.agents/skills/comfy-frontend/SKILL.md) 复核 |
| 修改错误码、日志、诊断或宿主信息 | [诊断模块](modules/diagnostics.md) | `src/astrophoto/core/error_catalog.py`、`src/astrophoto/system/`；[测试入口](modules/diagnostics.md#代码与测试入口) |
| 修改 MCP 工具、部署或 Skills | [MCP 模块](modules/mcp.md)、[MCP 契约](api/mcp/contracts.md) | `src/astrophoto/mcp/`；[测试入口](modules/mcp.md#代码与测试入口) |
| 新增或修改 HTTP 业务接口 | [接口参考](api/README.md)、[HTTP 契约](api/http/contracts.md) | `src/astrophoto/api/`、各领域 `routes.py` |
| 新增或修改功能、评估规则与验收 | [开发指南](development.md#新增或修改功能) | 选择入口、跨边界检查与门禁 |
| 准备发行、安装或验证环境 | [开发指南](development.md#发行与安装) | `scripts/release.py`、[验证范围](testing.md#运行与验证) |
| 了解系统组成、依赖方向或数据流 | [架构总览](architecture.md) | `src/astrophoto/`、`src/astrophoto_software/`、`src/astrophoto/mcp/` |

## 文档维护

- 只描述当前项目。每项长期规则在所属模块维护，其他页面链接到该处。阶段计划和验收记录留在任务记录中。
- 节点与依赖分别以注册表和项目配置为准。接口按[查询说明](api/README.md#查询接口)核对实际声明，变更时同步契约、示例和调用方。
- 移动页面或更改标题时检查相关入口和锚点。同一职责的 Markdown 在 300 行以内保持单文件，超过后再评估分层。
