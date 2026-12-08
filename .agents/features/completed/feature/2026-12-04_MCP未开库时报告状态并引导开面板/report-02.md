# 交付报告：第二轮补测与状态提示修正

## 任务范围

按本目录 `guide_prompt.md` 第二轮要求，修正需要素材库绑定的工具在宿主不可达、状态未知或扩展未注册时回退为「打开面板」的问题，补测真实调用入口，并尽可能补齐第一轮缺失的客户端版本、会话与调用顺序证据。保留第一轮报告与证据，不改动其内容。

## 实际完成内容

- `mcp/src/astrophoto_mcp/api/status.py` 的 `target_binding` 保留 `inspect_host` 的可达性结果，并按以下顺序区分失败原因：
  - 宿主不可达：提示检查宿主运行并调用 `connection_status`。
  - 可达但无有效 AstroPhoto 状态：提示宿主未报告有效状态并调用 `connection_status`。
  - 扩展未注册：提示检查扩展安装与加载。
  - `library_status=unknown`：提示库状态未知并调用 `connection_status`。
  - 已知未就绪阶段：复用该阶段的分状态提示。
- 错误码仍为 `INSTANCE_UNAVAILABLE`；成功绑定时仍返回真实 `storage_instance_id`，身份头和实例校验未改动。
- 新增 `mcp/tests/runtime/host_binding/test_library_unavailable.py`，经真实 MCP 工具入口 `library_list` 断言：
  - 不可达、状态无效、扩展未注册均不出现面板提示；
  - `not_open`、`waiting_retry`、`waiting_user` 保持第一轮分状态文案；
  - `ready` 时继续请求 `GET /catalog/assets`，素材库调用携带 `X-AstroPhoto-Instance-ID`。
- `docs/api/mcp/contracts.md` 增加素材库绑定失败按实际状态说明的契约句子。
- 第二轮真实链路证据：[evidence/mcp-open-flow-round2.json](evidence/mcp-open-flow-round2.json)，复现脚本：[evidence/verify_mcp_open_flow_round2.py](evidence/verify_mcp_open_flow_round2.py)。

## 关键发现与证据

- 第一轮的问题确认存在：`target_binding` 丢弃了 `inspect_host` 的第一个返回值，任何非就绪结果都回退到打开面板，无法区分不可达、状态无效和扩展未注册。
- 真实宿主复验时发现开发宿主无法稳定保持 `not_open`：重启后 ComfyUI 面板会自动调用 `POST /storage/open`，第二次复验在首次查询前就已变为 `ready`。因此真实链路改在隔离实例上执行：
  - 临时 ComfyUI 0.46.0 实例，`--listen 127.0.0.1 --port 8190`，隔离 `USERPROFILE=.artifact/verify-home-round2`；
  - MCP 仍为宿主内置的 `http://127.0.0.1:8765/mcp`；
  - 主导开发宿主在此期间停止，验证后已恢复 `127.0.0.1:8188` 运行。
- 真实链路结果（时间戳为 UTC）：
  - `connection_status`：`not_open` + `Open the AstroPhoto panel in ComfyUI.`；
  - `library_list`：`INSTANCE_UNAVAILABLE: Open the AstroPhoto panel in ComfyUI.`，未被误报为不可达或未知；
  - 面板同款 `POST /storage/open`：202 `opening`，生命周期 `opening → ready`；
  - 同一 MCP 会话再查询：`ready` 且无 `next_action`；
  - 同一会话 `library_list`：`items=[]`，真实空库结果。
- 会话证据：客户端 `fastmcp 4.2.0`、`httpx 0.28.1`、`httpx2 2.16.2`，使用 `mode="legacy"` 协商 `2025-11-25`；传输层记录到初始化下发会话标识，其后所有 MCP 请求、SSE 流和 DELETE 均携带同一会话标识。证据中只保存会话标识的 SHA-256 前 12 位，不记录原始标识。
- 第一轮证据限制：`mcp-open-flow.json` 未记录客户端版本、协议、会话标识或逐步调用轨迹，无法独立证明同一会话；本轮已用上述记录补齐，第一轮 JSON 原样保留。

## 验证方式与结果

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| MCP 回归 | `uv run pytest -c mcp/pyproject.toml mcp/tests -q` | 417 passed |
| 新增入口测试 | `uv run pytest mcp/tests/runtime/host_binding/test_library_unavailable.py -q` | 7 passed |
| 真实宿主与真实 HTTP MCP 客户端 | `VERIFY_HOST=http://127.0.0.1:8190 uv run python evidence/verify_mcp_open_flow_round2.py evidence/mcp-open-flow-round2.json` | 通过 |
| 集成回归 | `uv run pytest -q tests/integration/test_mcp_runtime.py tests/integration/test_library_mcp.py` | 通过 |
| 文档导航与清单 | `uv run pytest tests/packaging/test_document_navigation.py tests/packaging/test_api_inventory.py -q` | 通过 |
| Ruff | `uv run ruff check mcp/src mcp/tests` | All checks passed |

## 未覆盖范围

- 未在真实宿主人为制造 `opening`、`waiting_retry`、`waiting_user`、`resetting`、`degraded`、`closing`、`closed` 故障；这些状态由 MockTransport 测试覆盖。
- 真实宿主只验证了 `not_open`、`ready` 和 `not_open` 阶段的素材工具失败提示；不可达、状态无效和扩展未注册为 MockTransport 覆盖。
- 未点击真实浏览器面板；隔离实例的开库请求使用面板相同 HTTP 路由和本机授权头。
- 未使用第三方 Agent 客户端（Codex、Pi 等）验证配置、连接与断开；真实客户端为 FastMCP HTTP 客户端。
- 未做用户界面预览；本轮无界面改动。

## 风险与后续建议

- 开发宿主的浏览器面板会在宿主重启后自动开库，后续若要观察 `not_open` 长时间状态，需要使用无前端连接的隔离实例或先关闭面板。
- `inspect_host` 的布尔值在非绑定回环探测中仍以 `system_stats` 是否 200 判定，宿主返回 5xx 时可能被当作无法确认；MCP 内置服务使用绑定会话路径，不受此影响。若将来有其他调用方依赖该布尔值，建议单独区分传输失败与错误响应。
- `closing`/`closed`/`degraded` 的真实故障语义仍只有静态与单元验证，宿主错误展示变化时需要复测。
