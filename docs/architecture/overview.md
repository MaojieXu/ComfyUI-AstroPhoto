# 系统架构总览

本文负责系统组成、技术栈、生命周期和主要数据流；模块和数据所有权由[职责与所有权](ownership.md)定义，业务规则见[领域](../README.md#领域)，接口行为见[API](../api/README.md)。系统组成、依赖或核心数据流变化时更新本文和受影响的权威文档。产品目标与规划由[需求](../product/requirements.md)管理；已实现与规划不得混同。

## 组成与技术栈

主要组件及调用关系见[系统架构图](diagram.md)。

AstroPhoto 由运行在 ComfyUI 内的扩展及其内置 MCP 服务组成。ComfyUI 持有工作流、画布、节点注册与执行、队列、用户设置和模型路径。扩展在宿主 PromptServer 上注册 aiohttp 路由，业务后端按领域组织。AstroPhoto 前端和 MCP 调用同一套扩展业务 HTTP API，也分别通过公开宿主能力操作画布和队列。

| 组成 | 实际入口与作用 |
| --- | --- |
| Extension 与 Nodes | `__init__.py`、`nodes/`：ComfyExtension V3 入口、节点 Schema 与执行 |
| 宿主运行时 | `astrophoto/host/`：V3 扩展装配、可选 Bundle 声明、宿主事件和画布/工作流文件适配。 |
| 业务后端 | `astrophoto/api/` 提供统一注册、授权和分发。业务声明随 `system/`、`storage/`、`assets/`、`equipment/` 和 `workflow/` 的相应能力组织，采用 Pydantic v2 实现结构化 HTTP 契约。业务数据由 SQLAlchemy 写入 SQLite。 |
| 处理 Bundle | `extension/siril/`：Siril 软件适配、受控命令、预览和正式处理，公开科学节点位于 `extension/siril/nodes/`。 |
| 浏览器 | `extension/frontend-entry.ts`、`frontend/src/`：Vue、Vue I18n、宿主侧栏、Widget 和业务界面。请求基础层与功能客户端分开，Vite 生成 `js/` 构件。 |
| MCP | `mcp/src/astrophoto_mcp/`：内置 FastMCP HTTP 服务，按公开 HTTP 客户端、运行时、工具和 Skill 分工。 |

MCP 源码与依赖随 Extension 交付，共用宿主 Python 和 Extension 版本；打包边界见[Extension 发行](../development/publishing.md)。

## 生命周期与数据流

1. ComfyUI 调用 `comfy_entrypoint()` 获得扩展。宿主调用 `on_load()` 装配运行时并注册路由，通过 `get_node_list()` 取得待注册的 V3 节点。此时状态 API 已可查询，数据目录仍未打开。宿主同时尝试启动固定本机端口的 MCP 服务，失败不阻止其他功能加载。入口和释放责任见[宿主集成](../integrations/comfyui.md)。
2. 用户打开 AstroPhoto 面板时，前端查询状态，需要时调用 `POST /astrophoto/v1/storage/open`。存储生命周期负责首次创建或打开已有数据目录。目录默认位于 `~/.astrophoto/`，当前实现允许使用 `ASTROPHOTO_HOME` 指定位置。扩展维护配置、`database/assets.db`、工作区和运行时文件。受管大文件和缓存存放在文件系统中。初始化、迁移和恢复见[存储](../domains/storage.md)。
3. 数据目录就绪后，前端和 MCP 通过共用业务 API 导入素材、管理设备和项目。浏览器上传文件，MCP 提供宿主已可访问的文件路径。业务服务维护受管副本、项目引用和校准关系，保留导入原件。参见[素材](../domains/assets.md)和[设备](../domains/equipment.md)。
4. 工作流来源节点解析文件或素材并以 `IMAGE_PATH` 传递绝对路径，处理节点读取文件并输出结果路径。候选使用 Cache，正式结果写入 Workspace；只有显式收录才登记素材。见[工作流](../domains/workflow.md)和[Siril](../domains/siril.md)。
5. Agent 通过本机 HTTP 连接 MCP；MCP 绑定启动它的 ComfyUI 宿主，经公开 HTTP API 查询状态和发起业务操作。在线画布命令通过后端转发给浏览器，工作流由 ComfyUI 队列执行。连接和验证边界见[MCP 集成](../integrations/mcp.md)，命令结果及冲突见[MCP 契约](../api/mcp/contracts.md)。

## 扩展边界

Vite 将宿主 `app` 和 `api` 映射到相对资源路径，Vue 界面按宿主回调挂载、释放并使用宿主主题与设置。素材和设备的 HTTP 声明随业务模块组织，宿主统一注册。前端状态和交互见[前端架构](frontend.md)，业务事务、数据读写与文件恢复责任见[职责与所有权](ownership.md#素材与设备的调用边界)。

产品规划包含知识检索、用户记忆和实验等能力；这些目标不等同已实现模块。现有和规划功能的区分与目标行为见[产品需求](../product/requirements.md)。
