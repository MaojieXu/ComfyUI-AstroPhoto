# 日志按关联编号可查且故障有计数

## 当前状态

- 状态：已完成并归档（2026-12-06 判定）。
- 目标：宿主按统一字段写 UTF-8 JSON Lines；请求、任务与工具调用通过关联编号串起；目录未就绪、写入失败或字段越界时保留业务结果并留可查诊断。
- 判定依据：本轮实跑日志与诊断用例 11 项通过，覆盖保留上限、数据根搬迁后重新绑定、无请求上下文写入、字段白名单与导出脱敏。
- 剩余工作：无（本场景范围内）。
- 未覆盖：真实宿主与 MCP 双进程同时写入同一数据根的行为未在本轮复现。

## 当前需求

- R1（已确认方向，2026-12-04 架构重设计 R1 公共日志）：宿主与 MCP 共用字段与关联规则，各自在本地数据根写 `runtime/logs/`。
- R2（已确认，2026-12-04 日志设计）：队列满、磁盘满、无权限等故障保留业务结果，并记录丢弃计数与限频诊断。
- R3（已确认，日志设计筛选规则）：采用允许清单字段，凭据、正文与素材内容不写入。

## 方案与决策

- 进程内写入：各进程自己的 writer 追加 JSON Lines，避免并发追加同一文件；写入在入队前固定事件内容。
- 保留上限为单文件 5 MiB、同数据根合计 100 MiB、最多 7 天（`astrophoto/system/runlog.py:33-35`）。
- 清理只处理已确认写入结束的文件，活动文件与正在写入的记录受保护（`tests/backend/test_runlog.py:12`）。
- 诊断导出按操作过滤并脱敏，原始外部程序输出需显式确认（`tests/integration/test_diagnostics.py:45,60`）。
- 上述为 2026-12-04 历史设计，本轮按现行用例复核。

## 验收场景

### S1：关联编号、字段白名单与故障可见（关联 R1、R2、R3）

- 前置条件：隔离数据根；宿主 writer 已绑定并可搬迁。
- 操作与输入：在请求上下文内外各写一条事件；写入未知或敏感字段；搬迁数据根后继续写；导出诊断并要求原始输出。
- 预期结果：事件带关联编号与允许字段，未知和敏感字段被丢弃；搬迁后 writer 跟随新数据根；过期文件被清理而活动文件保留；导出按范围脱敏，原始输出需确认。
- 当前验证：通过。本轮 `uv run pytest -q tests/backend/test_runlog.py tests/integration/test_diagnostics.py` → **11 passed**，覆盖 `test_host_retention_preserves_active_mcp_files_and_discards_expired_closed_ones`、`test_attach_follows_the_data_root_when_it_moves`、`test_attached_writer_records_without_a_request_context`、`test_unknown_and_sensitive_fields_are_not_written`、`test_default_export_redacts_paths_and_omits_raw_output`。
- 未覆盖项：MCP 与宿主同时写入同一数据根的竞争；队列满时的丢弃计数只由代码路径与用例布尔断言体现，未做容量压测。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/refactor/2026-12-04_日志按关联编号可查且故障有计数/log.md`｜单场景归档记录。
- 2026-12-04（历史）｜新增｜`astrophoto/system/runlog.py`｜宿主日志写入、关联与释放。

## 关键变化

- 2026-12-04：确认执行点写入、统一字段与关联编号、保留上限（历史决定）。
- 2026-12-06：拆出本单场景，本轮实跑 11 项日志与诊断用例通过，判为已完成。
