# MCP 分层依赖方向

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：活动，未验证（2026-12-06 建档）。
- 目标：`tools → operations → api → protocol` 单向依赖，`runtime` 只被 `server` 与 `protocol` 引用。
- 当前进度：目录与职责边界已落地，`ruff` 与全量用例通过；但「依赖方向」本身没有用例或门禁，且 `runtime/task_origins.py` 反向依赖 `api.status`。
- 剩余工作与待决定：①决定 `runtime → api` 这一条是修代码还是改口径（把 `inspect_host` 下移或允许 runtime 依赖 api 的只读探测）；②补一条能失败的方向门禁（检测 `tools` 被上游引用、`api` 被 `protocol` 引用等）。

## 当前需求

- R1（已确认，历史 DEV「目标依赖方向」）：「`tools → operations → api → protocol`；`runtime`（runlog、connections、task_origins）为叶子，只被 server 与 protocol 引用。`tools` 内不允许分支、循环、`isinstance` 校验或状态读写。」
- R2（已确认，历史 DEV「分层判据」）：协议原语归 `protocol/`，与公开 API 形状绑定的适配归 `api/<域>/`，跨 API 编排归 `operations/<域>/`，业务不变量归 astrophoto 域。
- R3（已确认，`docs/architecture/ownership.md:22`）：`protocol/` 持分页、会话、目标绑定与确认；`api/` 适配公开 API 并校验回执；`operations/` 只组合调用；`tools/` 只声明。

## 方案与决策

- 目录现状：`mcp/src/astrophoto_mcp/{protocol,api,operations,tools,runtime}` 齐备，`tools/` 已按域拆分，`api/` 不再是空目录，`clients/` 已删除。
- 已核对的依赖：`api/`、`operations/`、`protocol/` 都不引用 `tools`；`api/` 不引用 `operations`；`protocol/` 不引用 `api`。
- 已发现的偏差：`mcp/src/astrophoto_mcp/runtime/task_origins.py:10` 引入 `from ..api.status import inspect_host`，即 `runtime → api`，与 R1 的「叶子」表述冲突。
- 静态检查通过不等于方向被守住：本轮 `ruff` 只查风格与未用导入，没有 import 方向规则；`mcp/tests` 全绿也不覆盖分层。

## 验收场景

### S1：四层单向依赖且运行时为叶子（关联 R1、R2、R3）

- 前置条件：仓库根与独立 uv 环境。
- 操作与输入：扫描各层模块的导入图，并运行静态检查与 MCP 全量用例。
- 预期结果：不存在 `tools` 被上游引用、`api → operations`、`protocol → api` 的导入；`runtime` 不被 `api`/`operations`/`tools` 依赖；静态检查与用例通过。
- 当前验证：本轮实跑 `uv run ruff check mcp/src/astrophoto_mcp` → **All checks passed**；定向 `grep -rn "from astrophoto_mcp.tools\|from ..operations\|from ..api"` 于 `api`、`operations`、`protocol` → **0 命中**；对 `runtime` 的同一检索 → **1 命中**（`task_origins.py:10 → ..api.status`）；`mcp/tests` → **384 passed**。
- 未覆盖项：没有可失败的方向门禁用例，本轮结论来自一次性扫描；`tools/` 内「不允许分支与校验」的约束同样只能人工核对。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/paused/refactor/2026-12-05_MCP分层依赖方向/log.md`｜按 feature-lifespan 六章节建档。
- 2026-12-06｜无附件搬迁｜—｜无单属附件。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-12-05（历史）：MCP 目录重构完成，四层职责与 `runtime` 叶子定位写入 DEV。
- 2026-12-06（本轮）：拆出单一场景；实跑发现 `runtime → api.status` 一处反向依赖，且方向本身无门禁，改判为未验证而非已完成。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/refactor/2026-12-05_MCP分层依赖方向` → `completed/refactor/2026-12-05_MCP分层依赖方向`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：`tools → operations → api → protocol` 仍是 MCP 依赖方向。
- 已完成与证据：本文件记录核对结论。
- 未完成与遗留：`runtime → api` 是修代码还是改口径未决定；能失败的边界用例未补
- 未执行验证：无当前用例
- 承接：后续承接待定
