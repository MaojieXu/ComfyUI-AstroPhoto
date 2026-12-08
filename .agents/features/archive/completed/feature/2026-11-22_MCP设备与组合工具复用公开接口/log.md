# MCP 设备与组合工具复用公开接口

## 当前状态

- 状态与进度：已完成（`completed` / `feature`，2026-12-06 建档归档）；工具面、授权策略与两组用例本轮复跑通过，独立 stdio 客户端与真实宿主的联合联调仍未做。
- 剩余工作与待决定：若需完整验收应补真实宿主加独立 stdio 客户端的联合用例（历史 TC-117-R7 为 Blocked）；无待决定项，独立授权域已由 2026-11-25 决定取消，见 `2026-11-22_MCP设备写入独立授权域`。

## 当前需求

- R1（已确认，历史 PRD FR-04 / Q-01 / AC-06）：「设备及设备组合均提供 MCP 新建、查询、修改和受保护删除，与 Settings 使用同一套版本、重名和引用规则。」
- R2（已确认，PRD AC-06）：「独立 MCP 进程连接真实 ComfyUI，发现并调用设备与设备组合 CRUD。核对 Settings 与 MCP 的 ID、数据及版本一致。」
- R3（已确认，2026-11-25 决定）：MCP 写入沿用本机可信直连，不设独立业务凭据；删除必须有用户确认句柄。

## 方案与决策

- 工具注册在 `mcp/src/astrophoto_mcp/tools/equipment.py`（设备 11 个）与 `equipment_groups.py`（组合 7 个）；写入经 `operations/equipment/{records,deletion}.py` 走公开 HTTP，不直连数据库。
- 删除两段式：先取 `deletion-impact` 回执，再由 `delete_confirmed` 携带确认句柄提交（`tools/equipment.py:35-54,84-88`）。
- 授权只有回环加请求头：`authorize_equipment_request` 要求直连本机且带 `X-AstroPhoto-Local`（`astrophoto/api/security.py:47-52`，策略表 `:73-81`），全仓无业务 token 校验。
- 错误面只透传受长度与字符限制且不含凭据的 `details.fields`（例如 `name=duplicate`），其余明细与路径隐藏；历史记录（非现行决定）：归档 RUN 按域令牌加审批凭据取证，该设计已被 2026-11-25 决定取代。

## 验收场景

### S1：MCP 创建、查询、改名、删除与 HTTP 同规则（关联 R1）

- 前置条件：本机回环可达宿主，可信直连已启用。
- 操作与输入：用 MCP 客户端执行设备/组合创建、按名称查询、改名、取影响回执后删除；同时用无业务凭据的 HTTP 调用同一组路由。
- 预期结果：MCP 与 HTTP 得到同一 ID、版本与校验错误；删除需先取影响回执；无业务凭据仍按回环策略授权。
- 当前验证：本轮运行 `uv run pytest -q tests/integration/test_equipment_api.py::test_equipment_mcp_crud_and_chat_deletion_against_public_http` → passed；`uv run pytest -q -c mcp/pyproject.toml mcp/tests/domains/equipment/test_equipment_names.py` → 10 passed（确认句柄须用户确认、改对象即 `CONFIRMATION_EXPIRED`、按名称解析与影响令牌传递）。未覆盖：真实宿主加独立 stdio 客户端的联合联调。
- 2026-12-07 复核：`uv run pytest -q tests/integration/test_equipment_api.py::test_equipment_mcp_crud_and_chat_deletion_against_public_http -p no:cacheprovider` → 1 passed，exit 0；`uv run pytest -q -c mcp/pyproject.toml mcp/tests/domains/equipment/test_equipment_names.py` → 10 passed，exit 0。实现仍在 `astrophoto/api/security.py:47-52,75-81`（回环加 `X-AstroPhoto-Local`，无业务 token）与 `mcp/src/astrophoto_mcp/tools/equipment.py:35-37,50-54,86-89`。未覆盖不变：真实宿主加独立 stdio 客户端联调。

### S2：错误字段透传（关联 R1）

- 前置条件：同名已存在。
- 操作与输入：用 MCP 创建同名设备。
- 预期结果：返回 `EQUIPMENT_VALIDATION_FAILED` 且 `details.fields` 只含 `name=duplicate`，不含路径或凭据。
- 当前验证：`mcp/tests/domains/equipment/test_equipment_names.py` 的 10 个用例本轮 passed，含错误字段形状断言。未覆盖：其他域的错误面一致性。
- 2026-12-07 复核：错误字段透传的直接用例是 `mcp/tests/domains/equipment/test_equipment.py::test_validation_reasons_filter_untrusted_fields`（文件内 42 passed），`-k validation_reasons_filter_untrusted_fields` → 1 passed，exit 0。该用例用替身响应断言 `EQUIPMENT_VALIDATION_FAILED` 的 `name=duplicate` 被保留、含空格的未受信明细被丢弃；原记录把它归到 `test_equipment_names.py`，实际不在该文件，现更正。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-11-22_MCP设备与组合工具复用公开接口/log.md`｜本场景建档；无附件搬迁（MCP 相关 JUnit 与已放弃的审批场景共享，未搬）。

## 关键变化

- 2026-11-22（历史）：FR-04/Q-01/AC-06 确立 MCP CRUD 与 HTTP 同规则；当时授权设计含域令牌与审批凭据。
- 2026-11-25（历史）：用户改为本机可信直连，独立凭据作废。
- 2026-12-06（本轮）：拆出单一场景，复跑进程内 MCP 与 HTTP 交叉用例与 10 条名称/确认句柄用例，按已完成归档；真实 stdio 联合验收仍缺。
- 2026-12-07：第七阶段复核保留 completed；S2 的用例归属由 `test_equipment_names.py` 更正为 `test_equipment.py::test_validation_reasons_filter_untrusted_fields`，两场景重跑通过。
