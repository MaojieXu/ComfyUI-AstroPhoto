# 系统架构总览

本文负责系统组成、技术栈、生命周期和主要数据流；模块和数据所有权由[职责与所有权](ownership.md)定义，业务规则见[领域](../README.md#领域)，接口行为见[API](../api/README.md)。系统组成、依赖或核心数据流变化时更新本文和受影响的权威文档。产品目标与规划由[需求](../product/requirements.md)管理；已实现与规划不得混同。

## 组成与技术栈

AstroPhoto 是运行在 ComfyUI 内的本地优先扩展和独立打包的外部 MCP 服务。ComfyUI 持有工作流、画布、节点注册与执行、队列、用户设置和模型路径；扩展在宿主 PromptServer 上注册 aiohttp 路由，后端作为按领域组织的模块化单体运行，不需要独立 Web 服务。浏览器通过宿主 API 管理画布，通过扩展 HTTP API 使用业务服务；MCP 使用 HTTPX 调用公开的宿主和扩展 API。

| 组成 | 实际入口与作用 |
| --- | --- |
| Extension 与 Nodes | `__init__.py`、`nodes/`：ComfyExtension V3 入口、节点 Schema 与执行 |
| 宿主运行时 | `astrophoto/bootstrap.py`、`astrophoto/bundles.py`：装配存储、服务、可选 Bundle 与路由 |
| 业务后端 | `astrophoto/core/`、`api/`、`storage/`、`database/`、`assets/`、`equipment/` 共同提供宿主存储与业务服务。素材和设备的 HTTP 输入由 Pydantic v2 解析，业务数据由 SQLAlchemy 写入 SQLite。 |
| 处理 Bundle | `extension/siril/`：Siril 软件适配、受控命令、科学节点、预览和正式处理 |
| 浏览器 | `extension/frontend-entry.ts`、`frontend/src/`：Vue、Vue I18n、宿主侧栏、Widget 和业务界面；Vite 生成 `js/` 构件 |
| MCP | `mcp/src/astrophoto_mcp/`：独立 FastMCP stdio 服务、目标发现、工具和产品管理 Skill |

扩展与 MCP 分别发行并使用锁步版本，打包边界见[双包发布](../development/publishing.md)。

## 生命周期与数据流

1. ComfyUI 调用 `comfy_entrypoint()` 获得扩展，随后 `on_load()` 初始化或复用数据根、装配业务服务及注册路由；`get_node_list()` 返回 V3 节点，由宿主注册。入口和释放责任见[宿主集成](../integrations/comfyui.md)。
2. 默认数据根为 `~/.astrophoto/`，可由 `ASTROPHOTO_HOME` 指定。扩展维护配置、`database/assets.db`、工作区和运行时文件；受管大文件和 Cache 不放入数据库。初始化、迁移和恢复见[存储](../domains/storage.md)。
3. 前端调用扩展 API 导入素材、管理设备和项目；领域服务和持久模型维护业务状态。导入保留原件，受管副本、项目逻辑引用及校准关系各有独立生命周期，见[素材](../domains/assets.md)和[设备](../domains/equipment.md)。
4. 工作流来源节点解析文件或素材并以 `IMAGE_PATH` 传递绝对路径，处理节点读取文件并输出结果路径。候选使用 Cache，正式结果写入 Workspace；只有显式收录才登记素材。见[工作流](../domains/workflow.md)和[Siril](../domains/siril.md)。
5. MCP 独立启动，通过公开 HTTP 选择并固定宿主；浏览器在线桥接宿主画布，工作流运行由宿主队列执行。目标发现及独立任务来源见[MCP 集成](../integrations/mcp.md)，命令结果、冲突及未知状态见[MCP 契约](../api/mcp/contracts.md)。

## 扩展边界

Vite 将宿主 `app` 和 `api` 映射到相对资源路径，Vue 界面按宿主回调挂载、释放并使用宿主主题与设置。素材和设备的 HTTP 声明随业务模块组织，宿主统一注册。前端状态和交互见[前端架构](frontend.md)，业务事务、数据读写与文件恢复责任见[职责与所有权](ownership.md#素材与设备的调用边界)。

产品规划包含观测地、知识检索、用户记忆和实验等能力；这些目标不等同已实现模块。现有和规划功能的区分与目标行为见[产品需求](../product/requirements.md)。
