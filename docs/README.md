# AstroPhoto 文档导航

从任务进入业务规则和代码。环境、监听构建和宿主启动见[开发指南](development.md)，测试归属与命令见[测试规范](testing.md)，操作授权见 [AGENTS.md](../AGENTS.md)。

## 按任务进入

| 任务 | 首先阅读 | 主要落点 |
| --- | --- | --- |
| 修改素材、导入、项目或校准 | [素材模块](modules/assets.md) | `src/astrophoto/assets/`；[测试入口](modules/assets.md#代码与测试入口) |
| 修改设备、设备组合或拍摄预设 | [设备模块](modules/equipment.md) | `src/astrophoto/equipment/`；[测试入口](modules/equipment.md#代码与测试入口) |
| 修改数据根、工作区或任务 | [存储模块](modules/storage.md) | `src/astrophoto/storage/`；[测试入口](modules/storage.md#代码与测试入口) |
| 开发 Software、选择节点参数与控件、组织软件测试 | [Software 开发指南](modules/software.md) | [基础节点模块](../src/astrophoto_software/basic_nodes/) · [测试结构](modules/software.md#测试结构) |
| 修改 Core、执行或节点预览 | [工作流模块](modules/workflow.md) | `src/astrophoto/nodes/`、`src/astrophoto/workflow/`、`src/frontend/src/node_components/` |
| 修改前端界面、宿主适配或交互 | [前端模块](modules/frontend.md)、[宿主视觉基线](modules/frontend-design.md)、[组件选型](modules/frontend-components.md) | `src/frontend/src/`；方案先确认，按 [comfy-frontend](../.agents/skills/comfy-frontend/SKILL.md) 复核 |
| 修改错误码、日志、诊断或宿主信息 | [诊断模块](modules/diagnostics.md) | `src/astrophoto/core/error_catalog.py`、`src/astrophoto/system/`；[测试入口](modules/diagnostics.md#代码与测试入口) |
| 修改 MCP 工具、部署或 Skills | [MCP 模块](modules/mcp.md)、[MCP 契约](api/mcp/contracts.md) | `src/astrophoto/mcp/`；[测试入口](modules/mcp.md#代码与测试入口) |
| 新增或修改 HTTP 业务接口 | [接口参考](api/README.md)、[HTTP 契约](api/http/contracts.md) | `src/astrophoto/api/`、各领域 `routes.py` |
| 新增或修改功能、评估规则与验收 | [开发指南](development.md#新增或修改功能) | 选择入口、跨边界检查与门禁 |
| 准备发行、安装或验证环境 | [开发指南](development.md) | `scripts/release.py`、`tests/packaging/` |
| 了解系统组成、依赖方向或数据流 | [架构总览](architecture.md) | `src/astrophoto/`、`src/astrophoto_software/`、`src/astrophoto/mcp/` |

## 文档维护

- 只描述当前项目。每项长期规则在所属模块维护，其他页面链接到该处。阶段计划和验收记录留在任务记录中。
- 节点、接口和依赖清单以注册表、[API 清单](api/inventory.json)和项目配置为准。接口变更后按[生成说明](api/README.md#按需生成)更新清单。
- 移动页面或更改标题时检查相关入口和锚点。同一职责的 Markdown 在 300 行以内保持单文件，超过后再评估分层。
