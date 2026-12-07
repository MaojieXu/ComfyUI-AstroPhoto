# MCP

本文负责 MCP 服务、连接及宿主部署边界；业务工具及结果见[MCP 契约](../api/mcp/contracts.md)，领域规则见[领域文档](../README.md#领域)。生命周期正在实施，客户端兼容和真实宿主验收见下方验证边界。

## 部署与生命周期

MCP 源码随 Extension 交付，共用 ComfyUI 宿主 Python 和 Extension 版本。FastMCP、HTTPX、Uvicorn 等运行依赖由 Extension 安装流程提供；不单独安装或发布 MCP 包。打包与版本见[Extension 发行](../development/publishing.md)。

当前宿主实现于 Extension `on_load` 注册服务并尝试启动监听器，使用 `http://127.0.0.1:8765/mcp`，不自动切换端口。监听仅允许直接本机请求，并检查 Host、来源和转发标头。服务绑定启动它的 ComfyUI 宿主，不以跨实例发现或切换选择目标。宿主正常关闭时关闭监听器；缺失依赖、端口冲突或启动失败会记录失败状态，不阻止其他 Extension 功能加载。宿主提供状态和重试接口；面板已实现状态点、连接详情、配置复制及重试。真实宿主界面仍待用户验收，客户端配置兼容性仍待实测。

数据目录由用户打开 AstroPhoto 面板时初始化，MCP 不负责启动数据目录。服务可连接与数据目录就绪是两个状态。服务内部通过公开 HTTP API 调用所属宿主；素材、设备和项目的持久化由 Extension 管理。

## 连接与会话

支持 Streamable HTTP 的客户端连接上述地址；各客户端的具体配置语法需按实际版本验证。服务说明要求 Agent 首次使用时调用 `connect(role)`，角色名由 Agent 自报、仅供辨认，不作为认证；不调用该工具不妨碍普通业务调用。成功关联后，侧栏显示 Agent 已登记，记录保留到 MCP 服务重启，不代表持续在线。服务只关联可可靠识别的协议会话，不按地址猜测身份；登记尝试无法关联时显示未知。

成功改变画布的 `canvas_apply` 会记录当前页面和目标的最近操作者；无法关联时显示未知 Agent。记录只供当前页面和画布目标使用，页面刷新或切换目标后不复用；同一页面会话只保留最近目标，画布页面 WebSocket 断开时清除该页面记录。MCP 未运行或画布入口不可用时，Agent 详情显示未知，不把“无法确认”写成“暂无记录”。MCP 面板按界面语言生成包含所选客户端参考配置和重启指引的提示词；登记指引由 MCP 服务说明提供。

当前实现对 2026-07-28 及更新的协议请求不关联会话，`connect` 返回 `associated=false`；续页和删除确认使用随机能力句柄，并绑定目标、操作对象及有效期；持有句柄即可使用，不能据此识别或归属连接。实际客户端的会话协议和断开行为须分别验证。

服务通过 `list_tool_categories`、`list_category_tools` 和 `call_tool` 提供渐进式发现；分类是发现方式，不是权限边界。产品 Skill 由 `SkillsDirectoryProvider` 从随包的 `astrophoto-management` 目录提供。设备、素材、项目、画布及工作流工具通过公开接口访问宿主；具体输入输出以当前工具 Schema 和[MCP 接口参考](../api/mcp/README.md)为准。

## 诊断与验证边界

嵌入服务在数据根就绪后将 MCP 日志写入其 `runtime/logs/mcp/`；数据根未就绪时输出至宿主标准错误，不因启动而创建数据目录。若 MCP 不可用，先检查 Extension 是否成功加载、宿主是否为受支持的本机配置、依赖是否安装完整以及固定端口是否被占用；处理后可使用已实现的重试接口。面板中面向用户的故障指引尚未验收。

构件清单、从解压构件导入及部分回环 HTTP 会话行为已通过自动化测试；它们不能替代真实 ComfyUI 宿主、Manager 安装或用户预览。Codex、Pi、DeepSeek Harness、OpenCode 和腾讯 WorkBuddy 的各自 HTTP 配置、连接、断开和角色兼容尚需逐项实测。

独立 stdio 启动入口和跨实例目标发现实现已移除，发行流程不再发布独立 MCP 包。服务端实现以 `astrophoto/host/mcp_runtime.py`、`mcp/src/astrophoto_mcp/server.py` 和 `runtime/connections.py` 为准。
