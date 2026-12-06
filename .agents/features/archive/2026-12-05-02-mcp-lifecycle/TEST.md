# MCP 生命周期 — TEST

## 验证清单
| 需求 | 场景及预期 | 状态 | 验证入口 / 结果与限制 |
| --- | --- | --- | --- |
| R1 | 服务启动、端口冲突、重试、关闭及本机边界。 | 通过 | `tests/integration/test_mcp_runtime.py`；真实回环及模拟宿主，包含并发关闭。 |
| R1 | 发行包内置 MCP、依赖和版本，测试宿主加载服务。 | 通过 | `tests/packaging` 26 passed；真实 ComfyUI 0.46.0 在 8188 加载，8765 状态 running；Manager 安装未验证。 |
| R1 | 状态点颜色、悬停、键盘、连接列表、修复与重试。 | 通过 | `McpIndicator.test.ts` 与 `SidebarNavigation.test.ts` 16 passed；Chromium 模拟，非用户宿主验收。 |
| R1 | 用户在真实宿主预览状态点和交互。 | 待用户确认 | 需要用户刷新 AstroPhoto 面板并操作；不将浏览器模拟视作验收。 |
| R2 | 五种客户端配置、连接、重连和版本兼容。 | 未执行 | Pi 1.7 与 OpenCode 2.2.5 已实际连接并发现 4 个入口；Codex、DeepSeek Harness、WorkBuddy 未实测；各客户端 role 与断线尚未完整验证。 |
| R3 | 协议、会话隔离、未知 Agent、任务来源、日志及业务工具。 | 通过 | `uv run pytest -c mcp/pyproject.toml mcp/tests -q` 363 passed；真实回环 HTTP，业务宿主部分使用替身。 |
| R3 | 实际 ComfyUI MCP 握手与只读业务调用。 | 通过 | 隔离测试数据根、127.0.0.1:8188/8765；版本、所属宿主状态、分类及设备列表成功；两个 legacy HTTP 会话分别设置 role，状态列表可见，断开后移除；MCP 日志写入已就绪数据根。 |
| R3 | Pi 经自然语言导入并由公开接口核对和清理。 | 未执行 | 脚本已实现，`benchmark/checks/test_pi_astrophoto.py` 5 passed（替身）；未调用外部模型或执行真实导入。 |
| R4 | 关闭服务与释放端口。 | 通过 | 生命周期回环测试覆盖关闭；真实宿主运行中未触发关闭。 |
| R4 | 真实 Manager 卸载及 Agent 客户端配置清理指引。 | 未执行 | 未对真实宿主执行卸载。 |

## 本轮验证记录

- Pi 导入脚本隔离、来源核对与清理替身测试 5 passed；未调用模型，异常或强杀可能无法完成清理，记录 unconfirmed。
- MCP 套件 363 passed；真实 HTTP 的旧协议双连接与新协议分页、删除确认均有覆盖，新协议业务宿主使用替身。
- MCP 宿主、状态、删除确认及发行构件相关组合回归 42 passed；打包目录全套 26 passed。API 清单与文档导航 11 passed。
- 前端 typecheck、lint 和仓库 Ruff 通过；实际 Chromium 交互测试 16 passed。用户已确认设计方案，尚未预览真实宿主界面。
- 目标宿主已由并行数据目录工作重启。已核对 PID、端口和隔离数据根，并通过真实 MCP 只读查询；Pi 和 OpenCode 的连接发现为独立客户端检查，不代表完成其所有业务、role 或断线测试。

## 未验证事项

- Codex、DeepSeek Harness、WorkBuddy 的真实 HTTP 连接，以及五种客户端自身的角色、断线和重连行为。
- 真实 Manager 安装、升级和卸载；Pi 自然语言导入联调及其清理；用户界面预览。
- 随机内部路径用于避免普通实例误接，不作为抵御恶意本机进程的认证；定制代理或日志中间件可能记录路径。

- 本轮 Chromium 组件回归 `McpIndicator.test.ts` 和 `SidebarNavigation.test.ts` 共 18 passed，覆盖两个入口的悬停展开、进入详情、离开关闭、点击保持、外部点击关闭和 Esc；typecheck 与 lint 通过。真实宿主交互待用户重新预览。
