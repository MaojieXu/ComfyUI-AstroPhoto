# MCP

本文负责独立 MCP 进程、目标发现、连接和部署；工具操作与结果由[MCP 契约](../api/mcp/contracts.md)定义，领域规则由[领域文档](../README.md#领域)定义。进程、发现或部署边界变化时同步更新。

**设备 MCP** 按名称操作设备及设备组合，通过公开 HTTP API 解析 ID 和版本。素材保存绑定时的设备和滤镜快照。

独立 PyPI 包名 `astrophoto-mcp`，模块 `astrophoto_mcp`，CLI `astrophoto-mcp`。
采用独立的 `fastmcp==4.2.0`，不再使用 `mcp.server.fastmcp.FastMCP`。
Python 版本为 3.12，HTTP 调用使用 HTTPX >=0.28,<1；依赖通过根 uv workspace 锁定。

```sh
uv run astrophoto-mcp --version
uv run astrophoto-mcp --comfy-url http://127.0.0.1:8188
# 已安装到 ComfyUI Python 环境时：
python -m astrophoto_mcp
```

默认 stdio，由 MCP 客户端启动并管理进程。stdout 为协议通道。
由用户启动 ComfyUI。业务数据库由扩展管理。MCP 本地 SQLite 仅记录自动模式下的导入任务来源。
开发与发行使用 Python 3.12，根 `.python-version` 固定该版本。
`--comfy-url` 优先于 `COMFYUI_URL`；均未设置时自动发现本机实例。
可包含反向代理路径前缀，例如 `/proxy/comfy/`。`resolve_comfy_url()` 统一验证
HTTP(S) 协议、主机和端口，保留路径并补齐尾部斜杠。显式空值、凭证、query、fragment、
内部空白及反斜杠被拒绝；不会把无效配置悄悄替换为默认地址。

## 诊断与渐进式发现

外部客户端连接一个 stdio FastMCP 服务。`tools/list` 显示 `list_tool_categories`、`list_category_tools` 和 `call_tool`。先列出类别，再按类别获取工具的名称、说明、输入 Schema 和注解，通过 `call_tool` 传入工具名及 `arguments` 调用。本机业务类别包括设备、素材、项目、`canvas`、`workflow` 和 `node`。`connection_select` 在自动发现模式可用。工具更新后让 Agent 客户端重新启动或重连其 stdio MCP 进程，再确认分类发现。

分类只改变发现列表，不是权限边界；已知名称仍可直接调用业务工具。原业务工具保持参数和返回契约。发现入口不选择目标，代理的内部业务调用仍走正常中间件，按真实工具名固定目标并记录导入任务来源。本机设备、素材和项目工具不要求业务 token；后端仍限定单用户回环直连。Skill 继续通过资源及 Skills 扩展提供。

未指定地址时，MCP 先核对 Desktop 端口锁中的 PID 与对应监听端口，通过 `/astrophoto/v1/status` 判断宿主注册、库是否打开及设备和素材能力。没有可用的 Desktop 候选时才探测 8000 和 8188。宿主已上线但库未打开时，可诊断为 `STORAGE_NOT_OPEN`。多个候选时，`connection_status` 返回候选，用户可用 `connection_select` 选择。显式选择按存储实例 ID 保留，地址变化时重新匹配，所选实例不可用时可等待恢复或重新选择。自动模式每次工具调用固定目标 URL 和存储实例 ID，并随业务 HTTP 请求发送该 ID。扩展在处理操作前校验，身份不匹配时返回 `TARGET_INSTANCE_MISMATCH`。导入任务的地址和存储实例 ID 写入本地 SQLite。MCP 重启后可继续查询已保存的任务。原地址失效时，只有唯一发现的实例拥有同一个存储实例 ID 才会继续查询。任务来源文件为 `tasks.sqlite3`。可用 `ASTROPHOTO_MCP_STATE_DIR` 指定目录。默认使用 Windows 上 `LOCALAPPDATA` 下的 `astrophoto-mcp` 目录，其他平台使用 `XDG_STATE_HOME/astrophoto-mcp`，未设置时回退到 `~/.local/state/astrophoto-mcp`。端口锁和各平台 Desktop 的真实行为尚未实测。

连接工具的输入、状态及失败语义见[连接工具契约](../api/mcp/contracts.md#发现与连接)。

## 用 Pi 联调 AstroPhoto

联调时使用隔离 Data Root 与合成素材。先通过 `astrophoto-mcp --install-skill <skills父目录>` 导出管理 Skill。在联调目录的 `.pi/mcp.json` 注册 AstroPhoto stdio 服务并设为 direct 披露，使用显式的测试地址。启动 Pi 时用 `--skill <astrophoto-management/SKILL.md>` 指定 Skill 文件，使用 `--tools "read,mcp__astrophoto__*"` 允许读取 Skill 和调用该 MCP。模型和客户端版本按目标环境选择。

保存 `--mode json` 输出与独立的 `--session-dir`。确认 Skill 读取事件，再检查工具调用、结果、后台任务号和公开 HTTP 回读。以 Pi 的工具调用 ID 在会话中追查缺失的完成事件。HTTP 请求 ID、状态与导入任务号有助于核对结果。记录关联方法和缺口，使用合成路径和数据减少记录中的隐私信息。

MCP 在现有数据目录的 `runtime/logs/mcp/` 写入 JSONL 日志。目标目录按 `ASTROPHOTO_MCP_LOG_DATA_ROOT`、`ASTROPHOTO_HOME`、用户目录下的 `.astrophoto` 依次选择。联调时将日志指向宿主使用的测试根，通过 `trace_id` 对照工具、HTTP 请求与 `runtime/logs/host/` 的服务端事件。连接失败也可记录到该目录。目录缺失或写入失败时使用 stderr 诊断，stdout 保留给 MCP 协议。

## 安装后初始化

ComfyUI 加载 AstroPhoto 后即可查询宿主状态。打开 AstroPhoto 面板时，前端通过共用业务 API 发起开库。MCP 读取开库状态，使用就绪的库执行素材、设备和项目操作。目录结构与维护方式见[本地存储](../domains/storage.md#当前使用方式)。

宿主状态、权限和结果格式见[状态 HTTP 契约](../api/http/contracts.md#状态与存储)。工具的调用与诊断返回见[连接工具契约](../api/mcp/contracts.md#发现与连接)。

## 模块入口

`server.py` 装配 FastMCP、工具和 Skill Provider，`disclosure.py` 提供分类发现。`clients/` 按能力访问公开 HTTP 接口，`runtime/` 处理目标发现、会话、导入任务来源和日志，`tools/` 负责 Agent 输入及工具结果。具体注册和可用工具以当前服务与测试为准。

## Skills 与业务能力

Tool 执行受控操作，用户侧 Skill 描述操作顺序、前置能力和结果验证。Knowledge 提供专业资料，Memory 提供授权的用户上下文。ComfyUI 执行工作流图，外部 Agent Harness 负责规划与子 Agent 编排。

`astrophoto-management` 随 MCP 包交付，覆盖素材、设备、设备组合和项目管理。FastMCP 4.2 的 `SkillsDirectoryProvider` 提供 `skill://astrophoto-management/SKILL.md`，支持 Skills 扩展的客户端也可以通过 `skills/list` 查找。仅从磁盘加载 Skill 的客户端可使用 `astrophoto-mcp --install-skill <skills父目录>` 安装。已有同名目录时报错。仓库的 `.agents/skills/` 位于产品 Provider 扫描范围之外。见[打包边界](../development/publishing.md)。

渐进式发现以基础诊断、查询、操作作为建议使用顺序；实际可见的工具由服务按领域和配置注册。在线画布与工作流工具已经实现，调用、回执和未知结果处理见 [MCP 契约](../api/mcp/contracts.md)；产品长期目标见[产品需求](../product/requirements.md)。

## 官方依据与验证边界

- [FastMCP 4.2.0 Release](https://github.com/PrefectHQ/fastmcp/releases/tag/v4.2.0) 与 [PyPI metadata](https://pypi.org/project/fastmcp/4.2.0/)：固定版本及 Python 要求。
- [Tools](https://gofastmcp.com/docs/servers/tools)、[Client](https://gofastmcp.com/docs/clients/client)、[Testing](https://gofastmcp.com/docs/servers/testing)：装饰器、协议 Client 和内存测试。测试沿用 asyncio.run，不额外引入异步测试框架。
- [Skills over MCP](https://gofastmcp.com/docs/servers/skills)：新 Provider 路径和静态 Skills 校验。
- [ComfyUI Routes](https://docs.comfy.org/development/comfyui-server/comms_routes)：诊断端点；同时核对了本机 ComfyUI server.py 的实际路由。
- [uv workspaces](https://docs.astral.sh/uv/concepts/projects/workspaces/)：共享锁文件及 Python 要求交集。

客户端配置示意（将路径替换为实际安装了 MCP 的 Python）：

```json
{
  "mcpServers": {
    "astrophoto": {
      "command": "C:/path/to/ComfyUI/python.exe",
      "args": ["-m", "astrophoto_mcp", "--comfy-url", "http://127.0.0.1:8188"]
    }
  }
}
```

运行时跨包版本握手尚未实现；`version` 返回 MCP 自身版本。工作流执行工具的语义见[MCP 契约](../api/mcp/contracts.md#工作流与执行)。

## 本机业务调用

使用单用户、未启用 CORS 的 ComfyUI 直接回环监听。业务工具由现行部署和连接方式决定，具体头部和权限见[HTTP 约定](../api/http/README.md)。工具请求及返回见[MCP 参考](../api/mcp/README.md)。手动和自动连接诊断均返回结构化结果。
