# MCP 任务来源索引行为不变

## 当前状态

- 状态：已完成（`completed` / `feature`，2026-12-06 单场景建档归档）。
- 目标：重构后 MCP 自有的「短任务 → 接受该任务的存储实例」索引保持路径、表结构与错误码不变，改为显式注入。
- 当前进度：索引由 `TaskOrigins` 显式依赖注入，删除中间件与 `ContextVar`；写入与查询语义未变。
- 剩余工作与待决定：无。范围外：目标绑定与确认见 `2026-12-05_MCP删除确认与回执查询`。

## 当前需求

- R1（已确认，用户决定，历史 PRD 决策）：「MCP 自有任务来源持久化代码放 `runtime/`，不新建顶层 `storage/`；不得改变 `tasks.sqlite3` 位置、生命周期和已有记录的使用方式，也不访问扩展业务库。」
- R2（已确认，`docs/architecture.md:47,62`）：`runtime/` 记录独立任务来源，`operations/` 只组合协议与 API 调用。
- R3（已确认，`docs/architecture.md` `状态与数据所有权` 节 `:59`）：结果不确定时先按原目标查询。

## 方案与决策

- 路径为数据根下 `runtime/mcp/tasks.sqlite3`（`mcp/src/astrophoto_mcp/runtime/task_origins.py:12`），表结构 `tasks (task TEXT PRIMARY KEY, identity TEXT NOT NULL, operation TEXT NOT NULL)`（`:13`）。
- 写入一次落两行：`operation_id` 与短任务号都指到同一 `operation`（`:20-28`）；存储不可用抛 `TASK_ORIGIN_STORAGE_ERROR` 并说明「import was not submitted」。
- 查询在无记录时返回 `None`（`:31-41`），由调用方回落到宿主状态；记录存在但实例不匹配抛 `TASK_ORIGIN_UNAVAILABLE`（`:74`）。
- 绑定实例来自 `status` 载荷：无 `has_library` 抛 `STORAGE_UNAVAILABLE`，提交前实例已被替换抛 `TARGET_INSTANCE_MISMATCH`（`:58-67`）。自动发现模式仍只在已知 `host_instance_id` 时启用；显式 URL 不写索引。

## 验收场景

### S1：索引路径、表结构与错误码不变（关联 R1、R2）

- 前置条件：一块可写数据根，MCP 通过 HTTP 连接已开库的实例。
- 操作与输入：提交一次导入，制造一次同任务号冲突，关闭库后再查询该任务，并在数据根搬迁后查询同一任务。
- 预期结果：记录落在 `runtime/mcp/tasks.sqlite3` 的 `tasks` 表；冲突按既有错误码失败而不覆盖；库不可用时返回 `TASK_ORIGIN_STORAGE_ERROR`；搬迁后无记录时由宿主状态解析，不报身份错误。
- 当前验证：本轮运行 `uv run pytest -q -c mcp/pyproject.toml mcp/tests/runtime/host_binding/test_target_discovery.py mcp/tests/domains/library/test_import_recovery.py` → **6 passed**；同批全量 `mcp/tests` → **384 passed**。覆盖任务来源记录、冲突失败、改根后按宿主状态解析。
- 2026-12-07 复核：`uv run pytest -q -c mcp/pyproject.toml mcp/tests/runtime/host_binding/test_target_discovery.py mcp/tests/domains/library/test_import_recovery.py -p no:cacheprovider` → 6 passed，exit 0；三个 `test_import_recovery.py` 用例分别覆盖只从原存储恢复（`:7`）、改根后按宿主状态解析（`:46`）、提交前落盘与冲突失败（`:79`）。表结构原文补上 `TEXT` 列类型与当前行号。
- 未覆盖项：真实数据根搬迁后的索引复查未在本轮运行；显式 URL 跳过自动发现的路径只有单测覆盖。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-12-05_MCP任务来源索引行为不变/log.md`｜本场景建档。
- 2026-12-06｜无附件搬迁｜—｜无单属附件。

## 关键变化

- 2026-12-05（历史）：删除 `ImportOrigins` 中间件与两个 `ContextVar`，改为 `TaskOrigins` 显式注入，路径与记录语义保持不变。
- 2026-12-06（本轮）：拆出单一场景，定向复跑 6 条与全量 384 条用例通过后按已完成归档。
- 2026-12-07：第七阶段复核保留 completed，重跑 6 + 384 passed；更正表结构列类型与当前行号（`task_origins.py:12-13`），文档入口改为现行 `docs/architecture.md` 的模块表与 `状态与数据所有权` 节。
