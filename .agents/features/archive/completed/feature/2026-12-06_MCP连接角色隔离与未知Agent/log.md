# MCP 连接角色隔离与未知 Agent

## 当前状态

- 状态：**归档 / 已完成**（2026-12-06 归档）。会话隔离与未知 Agent 降级由本轮实测用例证明。
- 目标与范围：多个 Agent 连接各自保存 role、逐个显示、可靠断开后移除；未登记或不可关联会话不误归属。范围限 MCP 会话与 `connect(role)` 契约。
- 当前进度：实现位于 `mcp/src/astrophoto_mcp/` 的会话与连接注册表；本轮运行连接与运行时用例 62 项通过。

## 当前需求

- R1（已确认）：协议连接后调用一次 `connect(role)` 可选提供角色名，后续操作沿用该连接的角色，无需重复提供；名称不用于身份认证。
- R2（已确认）：未提供角色或尚未调用 `connect()` 时业务调用不受限制并显示未知 Agent，之后可再设置。
- R3（已确认）：允许多连接并发；仅在可靠确认断开时从连接列表移除，未知状态不作推断；面板不提供主动断开入口。

## 方案与决策

- 会话绑定在连接注册表（`mcp/src/astrophoto_mcp/runtime/connections.py`），`connect` 工具在 `mcp/src/astrophoto_mcp/server.py:82-94` 登记角色。
- 无法可靠关联 HTTP 会话的客户端（较新协议不保证会话句柄）按未知 Agent 处理，不归到其他连接。
- 旧协议双连接与新协议分页、删除确认均按各自语义实现，不把新协议的每次请求假定为同一会话。

## 验收场景

### S1：并发连接角色隔离与断开移除（关联 R1、R3）
- 前置条件：两个 legacy HTTP 连接分别设置不同 role。
- 操作与输入：分别调用 `connect(role)`、查询连接状态、断开其中一个。
- 预期结果：两条连接各自显示自己的 role；可靠断开的那条被移除，另一条保留；业务调用不受角色缺失影响。
- 当前验证：**本次实际运行** `.venv/Scripts/python.exe -m pytest -q -c mcp/pyproject.toml mcp/tests/protocol/connection mcp/tests/runtime` → **62 passed**（含 `test_http_connections_isolate_roles_and_remove_confirmed_disconnect`）。
- 2026-12-07 复核：`uv run pytest -q -c mcp/pyproject.toml mcp/tests/protocol/connection mcp/tests/runtime -p no:cacheprovider` → 62 passed，exit 0；`test_http_connections_isolate_roles_and_remove_confirmed_disconnect` 位于 `test_http_sessions.py:11`。`connect` 当前行号为 `server.py:82-94`（原记 `:41-50`，已漂移）。

### S2：未知 Agent 不误归属（关联 R2）
- 前置条件：一个未调用 `connect` 的现代协议连接。
- 操作与输入：执行只读业务调用并读取连接列表与分页、确认结果。
- 预期结果：调用成功并显示未知 Agent；不写到其他连接名下；分页与删除确认仍可用。
- 当前验证：**本次实际运行**（同上 62 passed，含 `test_modern_http_unknown_agent_pagination_and_confirmation`）。
- 2026-12-07 复核：同一命令重跑 62 passed，`test_modern_http_unknown_agent_pagination_and_confirmation` 位于 `test_http_sessions.py:61`，断言未调用 `connect` 的连接仍可调用、不归到其他连接、分页与删除确认可用。S1/S2 共用同一源需求句（`2026-12-05-02-mcp-lifecycle/PRD.md:32`）与同一连接注册表，按同一操作上下文不拆分为独立 Feature。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-12-06_MCP连接角色隔离与未知Agent/log.md`｜按单场景归档。
- 2026-12-06｜核对未改｜`mcp/src/astrophoto_mcp/server.py:24,41-50`、`mcp/src/astrophoto_mcp/runtime/connections.py`、`mcp/tests/protocol/connection/test_http_sessions.py`｜核对角色登记、会话隔离与未知 Agent 契约。

## 关键变化

- 2026-12-06：从 `archive/2026-12-05-02-mcp-lifecycle/`（原 TEST R3）与混合 completed 日志拆出本场景；本轮复跑 62 项用例通过后归档为 completed。
- 2026-12-07：第七阶段复核保留 completed，重跑 62 passed；`connect` 行号更正为 `server.py:82-94`；确认两个场景共用一组用例，不拆分。
- 2026-12-05：用户确认 `connect(role)` 一次登记、多连接各自角色、未知 Agent 可操作与仅可靠断开时移除。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
