# 首建中断后重启复用身份继续

## 当前状态
- 状态：归档 / 已完成（2026-12-06 归档）。
- 目标：首建在建库或身份捕获阶段被中断后，重启复用同一 `instance_id` 与 `initial_workspace_id` 继续；无法确认归属的空库或孤儿 sidecar 保留现场并报错。
- 进度：身份写入在建库前完成，重启读到未完成标记时复用身份；孤儿文件分支各自报错。
- 剩余工作：无（当前版本用例覆盖建库中断、三类 sidecar 与空库两种变体）。
- 待决定：无。

## 当前需求
- R1：中断重启不得生成新身份，必须复用 manifest 中已有身份并完成首建（已确认，历史 PRD D-10/D-11 与 TECH 的失败与重试段）。
- R2：未归属的空库、孤儿 `-wal`/`-shm`/`-journal` 触发 `TARGET_NOT_EMPTY`，字节原样保留，不删不覆盖（已确认，同上）。
- R3：首次开库前不得因「根看起来空」而接管既有文件（已确认，历史 REVIEW 的竞态与逃逸结论）。

## 方案与决策
- 首建先写 `manifest.json`（`initialized=false`），建库完成后再置 `true`；`bootstrap_database` 临时键标记未完成建库，完成时删除（`astrophoto/storage/recovery.py:32-65`、`astrophoto/storage/runtime.py:143-146,159-163`）。
- 重启时只有根内完全无证据才允许重新首建；有任何残留即进入核对分支并报错（`astrophoto/storage/initializer.py:136-148`）。
- 以上为历史决定，本轮无新增取舍。

## 验收场景
### S1：建库阶段中断后重启复用身份（关联 R1、R3）
- 前置条件：注入 `DatabaseManager.initialize` 在 `creating=True` 时抛 `OSError`，使 `database/assets.db` 与 `initialized` 都未落盘；同时令引导锁获取超时。
- 操作与输入：再次开库。
- 预期结果：复用同一身份并完成首建，不出现第二份 manifest 身份；首次开库前不接管空根。
- 当前验证：通过。本轮 `uv run pytest -q tests/backend/test_storage_init.py::test_bootstrap_lock_timeout_and_restart_reuse_identity` 与 `tests/backend/test_storage_lifecycle_recovery.py::test_initial_creation_preserves_orphan_sqlite_files`、`::test_initial_creation_preserves_unowned_empty_database`、`::test_restore_before_first_open_does_not_claim_empty_root` 合计 **7 passed**（含 `-wal/-shm/-journal` 三参数与 `create_sqlite_file` 两参数）。
- 未覆盖项：进程被强杀（断电/SIGKILL）后的真实残留；真实宿主重启路径。

## 影响文件
- 2026-12-06｜新增｜.agents/features/archive/completed/bugfix/2026-11-22_首建中断后重启复用身份继续/log.md｜单一场景归档记录。

## 关键变化
- 2026-12-06：由归档 Feature `2026-11-22-01-mcp-storage-init` 迁出。判为已完成：当前版本 7 例本轮实跑通过，覆盖中断复用、三类孤儿文件、空库两变体与首开不接管。
