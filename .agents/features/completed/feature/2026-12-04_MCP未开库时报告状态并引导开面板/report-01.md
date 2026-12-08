# 交付报告：MCP 未开库状态提示与开库后恢复

## 任务范围

按本目录 `guide_prompt.md` 实施 2026-12-07 确认的分状态提示，并验证同一 MCP 会话从「未开库 → 面板开库 → 就绪 → 调用素材工具」的完整链路。实现只改 MCP 状态适配与文档，不改宿主生命周期、HTTP 契约或数据库。

## 实际完成内容

- 在 `mcp/src/astrophoto_mcp/api/status.py` 增加生命周期状态到下一步动作的映射与 `next_action(status)`；覆盖宿主公开的 8 个生命周期状态和 `degraded` 健康值。`ready` 无提示，`not_open` 保持打开面板的原文案。
- `connection_status` 的两条路径（已绑定会话与回环探测）改为共用 `_add_storage`，同时输出 `storage_status`、`storage_error` 和分状态 `next_action`，不再对所有非 ready 状态统一提示打开面板。
- 依赖素材库的工具在实例未就绪时，`INSTANCE_UNAVAILABLE` 错误复用同一提示：自动重试与开库中不再被描述为需要手动开库。
- 更新产品 Skill `astrophoto-management`、MCP 契约和存储文档，说明按 `next_action` 行动。
- 补齐参数化测试：9 个可解析状态在两条路径上的一致字段、`storage_error`、ready 无提示、扩展未注册、无存储快照、宿主不可达，以及 `target_binding` 的 `waiting_retry`/`waiting_user` 文案差异。
- 真实宿主验证：重启隔离开发宿主得到 `not_open`，用真实 Streamable HTTP MCP 客户端完成开库前后调用。证据见 [evidence/mcp-open-flow.json](evidence/mcp-open-flow.json)。

## 关键发现与证据

- 当前代码可解析的存储状态为 8 个生命周期状态（`astrophoto/storage/lifecycle.py` 的 `StoragePhase`）加 `/status` 可解析的 `degraded` 健康值；无存储快照时 `library_status` 报 `unknown`。原日志「十档」不准确，已修正。
- 两条 `connection_status` 路径原先重复同一段提示逻辑，是提示无法分状态的主要位置；合并后由测试逐状态比较两路径输出。
- 真实链路结果（`127.0.0.1:8188` 开发宿主，数据根 `.artifact/dev-home/.astrophoto`）：
  - 未开库：`storage_status=not_open`，`next_action="Open the AstroPhoto panel in ComfyUI."`。
  - 面板同款请求 `POST /astrophoto/v1/storage/open` → 202 `opening`；轮询 `/storage/lifecycle` 到 `ready`。
  - 同一 MCP 会话再次查询：`storage_status=ready`，无 `next_action`。
  - 同一会话调用 `library_list` 返回真实空素材库结果 `{items: [], total: 0}`。
- `connect(role)` 返回 `associated=false`：当前协议版本不关联会话，与 `docs/modules/mcp.md` 记录一致，不影响普通业务调用。

## 验证方式与结果

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| MCP 回归 | `uv run pytest -c mcp/pyproject.toml mcp/tests -q` | 410 passed |
| 后端与节点 | `uv run pytest tests/nodes tests/backend -q` | 813 passed, 57 skipped |
| 宿主 + FastMCP 开库链路 | `uv run pytest -q tests/integration/test_library_mcp.py -k "not_open or first_library"` | 1 passed |
| 真实宿主与真实 HTTP MCP 客户端 | `uv run python .artifact/tmp/verify_mcp_open_flow.py` | 通过，证据已归档 |
| Ruff | `uv run ruff check astrophoto extension nodes mcp/src mcp/tests scripts tests __init__.py` | All checks passed |
| 文档导航 | `uv run pytest tests/packaging/test_document_navigation.py -q` | 4 passed（归档后复跑） |
| API 清单 | `uv run pytest tests/packaging/test_api_inventory.py -q` | 7 passed |

真实宿主为工作树中的 ComfyUI 0.46.0 开发实例，重启后由 `scripts/start_astrophoto_dev_host.ps1` 启动；MCP 客户端为 `fastmcp 4.2.0` 的 Streamable HTTP 客户端，经 `http://127.0.0.1:8765/mcp` 连接，不是内存 Transport。开库请求使用面板相同的回环本机头，未直接调用 Python 内部函数。

## 未覆盖范围

- 未在真实宿主上人为制造 `opening`、`waiting_retry`、`waiting_user`、`resetting`、`degraded`、`closing`、`closed`；这些状态的分状态文案由 MockTransport 参数化测试覆盖，未做真实故障注入。
- 未点击真实浏览器面板；开库动作通过面板调用的同一 HTTP 路由触发。
- 未用 Codex、Pi 等第三方 Agent 客户端验证配置、连接、断开和角色兼容；本次只验证 FastMCP HTTP 客户端到内置服务的链路。
- 用户未预览界面；本次没有界面改动。

## 风险与后续建议

- 外部引用检查：`.agents/features/2026-12-06_历史归档与项目文档重建调研/report-05-build-architecture.md` 的 SC-B18-09 行按归档前的活动目录和「active-未验证」状态记录，是调研快照，保留为历史记录，未改为归档路径。归档目录内 `log.md` 的旧条目同样按归档前路径记录，移动条目已说明去向。
- `closing`/`closed` 提示重启宿主，`degraded` 提示查看面板存储错误；这些状态没有真实故障注入证据，若宿主实际错误展示与面板入口变化，需要复测文案。
- 宿主状态语义未来若新增生命周期状态，`NEXT_ACTION` 与测试用例需同步；未映射状态不会返回 `next_action`，不会伪装成未开库。
