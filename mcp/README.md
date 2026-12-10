# AstroPhoto 内置 MCP

MCP 随 AstroPhoto Extension 一起安装和更新，使用 ComfyUI 宿主 Python。Extension 加载时启动本机 HTTP 服务，Agent 连接 `http://127.0.0.1:8765/mcp`（端口可用 `ASTROPHOTO_MCP_PORT` 覆盖，供并行宿主使用）；用户打开 AstroPhoto 面板后才打开数据目录。MCP 固定操作启动它的宿主，不提供跨实例发现或切换。

Agent 开始任务前调用 `usage_guide` 获取模块清单、发现路径和操作规则；可通过 `list_tool_categories`、`list_category_tools` 和 `call_tool` 发现和调用业务能力。

安装、连接、配置和验证范围见 [MCP 集成](../docs/modules/mcp.md)，工具行为见 [MCP 契约](../docs/api/mcp/contracts.md)。MCP 测试与其他扩展测试共用根 pytest 配置和同一个开发环境，从仓库根目录执行 `uv run pytest mcp/tests` 运行回归；真实宿主与具体 Agent 客户端需要单独验证。
