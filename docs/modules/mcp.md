# MCP

本文负责 MCP 服务、连接及宿主部署边界；业务工具及结果见[MCP 契约](../api/mcp/contracts.md)，领域规则见[领域文档](../README.md)。客户端兼容、Manager 安装与真实宿主界面验收仍开放，见下方验证边界。

## 部署与生命周期

MCP 是 Extension 的内置组件：源码随单包交付，共用宿主 Python 和 Extension 版本，FastMCP、HTTPX、Uvicorn 等运行依赖与其他 Extension 依赖一起声明安装。没有独立 MCP 包、独立 CLI 或由客户端启动的 MCP 进程，Agent 客户端只配置本机 HTTP 地址。打包与版本见[Extension 发行](../development.md)。

Extension `on_load` 在宿主进程内启动 HTTP 监听，地址固定为 `http://127.0.0.1:8765/mcp`，不自动切换端口。监听器独占固定端口，重复启动复用现有监听，因此一次只有一个宿主实例提供 MCP。服务绑定启动它的宿主，不提供跨实例发现或切换。宿主应用清理时关闭监听器，之后不再接受请求。

启动失败只记录状态，不阻止其他 Extension 功能加载；错误码区分 `HOST_NOT_LOCAL`（宿主不是受支持的本机直连配置）、`DEPENDENCY_MISSING`、`CODE_MISSING`、`PORT_IN_USE`、`START_FAILED` 和 `SERVER_STOPPED`。`GET /astrophoto/v1/mcp` 报告状态，`POST /astrophoto/v1/mcp/retry` 重试。面板已实现状态点、连接详情、配置复制及重试；真实宿主界面仍待用户验收，客户端配置兼容性仍待实测。

监听只接受直接本机请求：对端地址与 `Host` 主机名必须是回环地址，`Host` 带用户信息或路径即拒绝；跨源 `Origin`、`Forwarded`、`X-Forwarded-*` 以及非 `same-origin` 的 `Sec-Fetch-Site` 被拒绝（同源 `Origin` 接受）。实现见 [security.py](../../astrophoto/api/security.py)。

Extension 更新或卸载不要求运行时立即停止和清理 MCP：更新或卸载后重启宿主生效。MCP 服务状态与素材库就绪状态分别展示，不互相代替。

数据目录由用户打开 AstroPhoto 面板时初始化，MCP 不负责启动数据目录。服务可连接与数据目录就绪是两个状态。

## 工具面

本机直连部署注册 77 个工具：73 个业务工具，加上 `connect`、`list_tool_categories`、`list_category_tools` 和 `call_tool` 四个入口。[MCP 工具参考](../api/README.md) 的分类页由 `docs/api/inventory.json` 生成，只列 73 个业务工具；两个数字按此口径区分，工具名、输入 Schema 和可用性以运行时 `list_category_tools` 与[工具契约](../api/mcp/contracts.md)为准。渐进式发现只是调用方式，分类不是权限边界；产品 Skill 由 `SkillsDirectoryProvider` 从随包的 `astrophoto-management` 目录提供。

服务分四层：`tools/` 只声明工具，`operations/` 组合协议与 API 调用，`api/` 适配宿主和扩展的公开 HTTP 接口并校验回执，`protocol/` 持有分页、会话、目标绑定、确认、命名和错误码，唯一装配点是 `server.py`。MCP 不导入 `astrophoto` 或 `extension`，素材、设备、项目、画布和工作流能力都经公开 HTTP API 取得，不读业务数据库或宿主内部实现；依赖方向见[职责](../architecture.md)，该边界由 `tests/packaging/test_mcp_boundary.py` 检查。

## 连接与会话

支持 Streamable HTTP 的客户端连接上述地址；各客户端的具体配置语法需按实际版本验证。服务说明要求 Agent 首次使用时调用 `connect(role)`，角色名由 Agent 自报、仅供辨认，不作为认证；不调用该工具不妨碍普通业务调用。成功关联后，侧栏显示 Agent 已登记，记录保留到 MCP 服务重启，不代表持续在线。服务只关联可可靠识别的协议会话，不按地址猜测身份；登记尝试无法关联时显示未知。

成功改变画布的 `canvas_apply` 会记录当前页面和目标的最近操作者；无法关联时显示未知 Agent。记录只供当前页面和画布目标使用，页面刷新或切换目标后不复用；同一页面会话只保留最近目标，画布页面 WebSocket 断开时清除该页面记录。MCP 未运行或画布入口不可用时，Agent 详情显示未知，不把“无法确认”写成“暂无记录”。MCP 面板按界面语言生成包含所选客户端参考配置和重启指引的提示词；登记指引由 MCP 服务说明提供。

当前实现对 2026-07-28 及更新的协议请求不关联会话，`connect` 返回 `associated=false`；续页和删除确认使用随机能力句柄，并绑定目标、操作对象及有效期；持有句柄即可使用，不能据此识别或归属连接。实际客户端的会话协议和断开行为须分别验证。

## 诊断与验证边界

嵌入服务在数据根就绪后将 MCP 日志写入其 `runtime/logs/mcp/`。数据根未就绪前，事件保存在进程内有界缓冲（1024 条 / 1 MiB，超限丢最旧，单条超过字节上限整条丢弃），不创建数据目录；就绪后按入队顺序交接并沿用既有轮转与保留规则。交接失败保留缓冲并重试，至少一次写入，可能重复；进程异常退出时未交接事件丢失，正常退出但始终未开库时丢弃并写一条标准错误诊断。若 MCP 不可用，先检查 Extension 是否成功加载、宿主是否为受支持的本机配置、依赖是否安装完整以及固定端口是否被占用；处理后可使用已实现的重试接口。面板中面向用户的故障指引尚未验收。

构件清单、从解压构件导入及部分回环 HTTP 会话行为已通过自动化测试；它们不能替代真实 ComfyUI 宿主、Manager 安装或用户预览。Codex、Pi、DeepSeek Harness、OpenCode 和腾讯 WorkBuddy 的各自 HTTP 配置、连接、断开和角色兼容尚需逐项实测。

服务端实现以 `astrophoto/host/mcp_runtime.py`、`mcp/src/astrophoto_mcp/server.py` 和 `runtime/connections.py` 为准。

## 产品 Skills

管理 Skill `astrophoto-management` 随包交付，描述查询、导入与回查、校准绑定、设备与组合管理、项目组织；FastMCP 从包内 `skills/` 目录加载并提供 `skill://astrophoto-management/SKILL.md`，支持 Skills 扩展的客户端可通过 `skills/list` 发现。仓库 `.agents/skills/` 与用户目录不参加扫描；包内 Skill 内容无效时启动失败。

候选目录（均加 `astrophoto-` 前缀，共 32 项）：系统与设备 3、资产管理 6、工作流管理 5、天文图像处理 12、知识与记忆 3、自动调参 3。优先 `import-session`、`match-calibration`、`plan-workflow`、`compose-workflow`，随后 `register-stack`、`optimize-node`、`knowledge-guide`、`personalize-processing`。只在相应工具与能力就绪后才发布可执行 Skill；仅能从磁盘读取 Skill 的客户端安装方式尚未交付。

## 状态与未完成项

| 项 | 状态 | 承接 |
| --- | --- | --- |
| Codex、Pi、DeepSeek Harness、OpenCode、腾讯 WorkBuddy 的配置与连接兼容 | 未验收 | 自动化只覆盖构件清单、解压导入与部分回环 HTTP 会话 |
| Manager 安装、升级、卸载与真实宿主界面 | 未验收 | 面板状态点、连接详情、配置复制与重试已实现 |
| 面板故障指引、无身份/多 Agent/断线后的状态展示细节 | 部分实现，细节待确认 | 场景要求见[文档导航](../README.md#跨模块待核对项) |
| 各类 Skill 客户端激活与安装方式 | 管理 Skill 已随包交付；仅磁盘读取的客户端方式未实现 | [产品 Skills 候选与分发](../README.md) |

## 代码与测试入口

| 范围 | 入口 |
| --- | --- |
| 业务模块 | `mcp/src/astrophoto_mcp/{server.py,protocol/,api/,operations/,tools/,runtime/}` |
| 运行时装配 | `astrophoto/host/mcp_runtime.py`、`astrophoto/api/security.py` |
| 测试 | `mcp/tests/`、`tests/packaging/test_mcp_boundary.py`、`tests/packaging/test_contents.py` |
| 相关 Skill | [mcp-develop](../../.agents/skills/mcp-develop/SKILL.md) |
