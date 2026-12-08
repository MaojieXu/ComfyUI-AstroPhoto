# MCP 删除确认与回执查询

## 当前状态

- 状态：已完成（`completed` / `feature`，2026-12-06 单场景建档归档）。
- 目标：破坏性 MCP 操作必须先取影响预览再确认；结果不明时先按原目标查询状态，不重试。
- 当前进度：确认状态机集中在一处，所有删除类工具共用同一 TTL 与错误码；回执恢复用例覆盖改根后查询。
- 剩余工作与待决定：无。范围外：工具注解语义见 `2026-12-05_MCP工具注解语义核查`。

## 当前需求

- R1（已确认，历史 PRD R3 与 `docs/modules/mcp.md:23`）：协议层持有分页、会话、目标绑定与确认，工具层只声明。
- R2（已确认，`docs/architecture.md` `状态与数据所有权` 节 `:59`）：「在线命令结果不确定时先按命令及目标查询，不能假设未执行。」
- R3（已确认，历史 PRD 决策）：删除预览沿用 `status` 载荷语义，不把网络失败改写成身份错误。

## 方案与决策

- 单一状态机 `mcp/src/astrophoto_mcp/protocol/confirmations.py`：`preview`（`:14-19`）生成 32 位十六进制码并把目标与身份写进会话状态，TTL 600 秒（`:11`）。
- `confirm`（同文件 `:22-36`）分三种拒绝：未预览直接确认抛 `confirmation_required`，预览后未确认抛 `user_confirmation_required`，过期、目标或身份不匹配抛 `confirmation_expired`；三码来自 `protocol/errors.py:10,14,18`。
- 目标绑定为 `[base_url, storage_instance_id]` 两元素（`mcp/src/astrophoto_mcp/api/status.py:85-91`），预览记录绑定目标，避免确认被用到同一实例的另一目标上。
- 回执不明时的处理走导入恢复路径：按任务记录回到原存储查询，查到 `completed` 才复用结果（`mcp/tests/domains/library/test_import_recovery.py:7-45`）。

## 验收场景

### S1：先预览再确认才删除（关联 R1、R2）

- 前置条件：MCP 已连接，目标设备带已关联的素材与组合。
- 操作与输入：直接调用删除；再调用影响预览后不带确认调用删除；最后带确认与正确码调用删除；另用过期码调用一次。
- 预期结果：第一次与第二次均被拒并给出「先预览」「需用户确认」；第三次返回 `deleted`；过期码返回 `confirmation_expired`，不产生第二次删除。
- 当前验证：本轮运行 `uv run pytest -q -c mcp/pyproject.toml mcp/tests` → **384 passed**，其中 `mcp/tests/protocol/connection/test_http_sessions.py:61` 覆盖分页与确认、`mcp/tests/domains/library/test_import_recovery.py:7` 覆盖回执不明时只按原存储恢复。
- 2026-12-07 复核：同一命令重跑 → 384 passed，exit 0。三种拒绕均有直接断言：`mcp/tests/domains/equipment/test_equipment_names.py:218`（未预览 `CONFIRMATION_REQUIRED`）、`:256`（未确认 `USER_CONFIRMATION_REQUIRED`）、`:261`（改目标 `CONFIRMATION_EXPIRED`）；设备、项目、素材、校准删除共用该状态机。
- 未覆盖项：真实 MCP 客户端的确认交互与 600 秒真实过期未在本轮运行。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-12-05_MCP删除确认与回执查询/log.md`｜本场景建档。
- 2026-12-06｜无附件搬迁｜—｜无单属附件。

## 关键变化

- 2026-12-05（历史）：三套预览→确认→执行实现合并为 `protocol/confirmations.py` 一处。
- 2026-12-06（本轮）：拆出单一场景，复跑 MCP 全量用例通过后按已完成归档。
- 2026-12-07：第七阶段复核保留 completed，重跑 384 passed；更正 `confirmations.py` 当前行号（`preview :14-19`、`confirm :22-36`）与目标绑定出处 `api/status.py:85-91`，文档入口改为现行 `docs/modules/mcp.md` 与 `docs/architecture.md`。
