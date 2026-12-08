# 画布错误体与通用错误封装差异写入文档

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：活动，未实现（2026-12-06 建档）。偏差仍在：`docs/api/http/contracts.md` 的「在线画布」节未说明画布路由的错误体是 `{"error":{"code":...}}`、不含 `request_id`。
- 目标：让调用方按端点识别两套错误形态，不假设所有失败响应都带 `request_id`。范围只含文档补齐，不改实现。
- 当前进度：静态核对两条错误路径与 `docs` 检索完成；来源为归档 `2026-11-27-01-contract-governance` 的治理编号 C-12 及第四阶段 `report-04-closeout-contract.md` §3.1。
- 剩余工作：在「在线画布」节补一行说明（需 docs 写入授权），可选补一条断言画布错误体不含 `request_id` 的用例。
- 待决定事项：无。处理层已在 C-12 判定中定为 docs，不改实现。

## 当前需求
- R1（已确认）：C-12 主张「Canvas 错误封装与通用 envelope 的差异需按边界列出」，按边界说明状态、错误与关联 ID；两套协议不强行统一。
- R2（已确认）：统一协议会牵动前端画布桥接与 MCP 画布工具，不在本偏差范围内。
- R3（已确认）：`docs/api/http/README.md` 的通用 envelope 描述保持现状，仅新增画布节差异说明。

## 方案与决策
- 实现证据【码】：`astrophoto/workflow/canvas/routes.py:29-30` 的 `fail()` 返回 `{"error": {"code": code}}`；`astrophoto/api/errors.py:8-14` 的 `storage_error_response` 返回含 `request_id` 的通用 envelope。
- 文档证据【码】：`docs/api/http/README.md:11` 只描述通用 envelope；`docs/api/http/contracts.md:190` 起的「在线画布」节逐路由写行为，未提错误体差异；全仓 `docs` 检索「不含 request_id」命中 0。
- 决策：只在文档补差异，不改状态码、不改 `fail()`，也不要求画布路由生成 `request_id`。

## 验收场景
### S1：文档列出画布错误体差异（关联 R1、R3）
- 前置条件：`docs/api/http/contracts.md` 的「在线画布」节与两条实现路径均存在。
- 操作与输入：在「在线画布」节补一行：该组路由错误体为 `{"error":{"code":...}}`，不含 `request_id`，通用 envelope 见 HTTP README。
- 预期结果：文档与两处实现一致；`pytest tests/packaging/test_document_navigation.py` 仍通过。
- 当前验证：未实现（本轮禁止改 docs）。静态依据为上述三处代码与文档；本轮运行 `uv run pytest -q tests/integration/test_canvas_api.py -k workflow` → 17 passed，用例只断言 `error.code`，未断言 `request_id`。
- 未覆盖项：画布其他失败分支（未授权、会话缺失、命令回执淘汰）不逐一在文档举例；未执行 doc 断言。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/paused/refactor/2026-11-27_画布错误体与通用错误封装差异写入文档/log.md`｜本场景建档；无附件迁移。
- 未改动：`docs/**`、`astrophoto/**`、`mcp/**`、`tests/**`；未删除、未移动归档文件。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-11-27（历史）：C-12 在架构调查中提出，建议按边界列出状态、错误与关联 ID。
- 2026-12-06（第四阶段）：核对实现后判为仍偏差，处理层定为 docs。
- 2026-12-06（本轮）：拆为单一场景活动 Feature，未改文档、代码与测试。
