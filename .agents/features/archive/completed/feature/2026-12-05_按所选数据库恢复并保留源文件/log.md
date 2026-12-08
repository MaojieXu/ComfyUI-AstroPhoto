# 按所选数据库恢复并保留源文件

## 当前状态
- 状态：归档 / 已完成（2026-12-06 归档）。
- 目标：开库需要恢复时，按用户选定的可读来源数据库做一致性快照、核对身份后发布为活动数据库；来源文件保留，已存在的目标不被覆盖。
- 进度：`lifecycle.recover_database(source)` 校验来源与当前状态后启动一次后台尝试；`recovery.recover_database` 在首建锁内检查保护记录与目标空位，用 SQLite 在线备份写入同卷暂存，校验后发布并复核辅助文件。
- 剩余工作：无（后端恢复链有当前版本用例）。
- 待决定：无。界面恢复入口的位置不属本条。

## 当前需求
- R1：已有库数据库缺失或损坏时，允许按用户选择的来源数据库恢复（已确认，2026-12-05 数据目录需求 R2）。
- R2：恢复期间保留来源文件，不删除、不移动源库（已确认，同上）。
- R3：目标已存在数据库或 SQLite 辅助文件时不覆盖，报冲突并保留现场（已确认，同上）。
- R4：恢复进行中的另一来源请求被拒绝，同一来源的重复请求复用同一次尝试（已确认，现行实现的并发约束）。

## 方案与决策
- 恢复在首建锁内执行，先读 manifest 确认实例已完成初始化，未完成首建直接拒绝（`astrophoto/storage/recovery.py:67-80`）。
- 快照使用 SQLite 在线备份把只读源连接写入同卷暂存，只有副本启用 WAL，源库保持只读（`astrophoto/database/manager.py:233-262`）。
- 发布前写 `database/.assets-recovery.json` 保护记录，发布后重新核对主库与辅助文件；冲突时保留记录与现场文件并拒绝自动继续（`recovery.py:100-104`、`170-192`）。
- 生命周期侧分发：`closing/closed` 报 `STORAGE_UNAVAILABLE`，`relocating` 报 `STORAGE_BUSY`，已有尝试且来源不同报 `STORAGE_BUSY`，已 `ready` 报 `TARGET_NOT_EMPTY`（`astrophoto/storage/lifecycle.py:560-579`）。
- 以上为历史设计稿与现行实现的取舍，本轮未新增决定。

## 验收场景
### S1：按所选数据库恢复并保留源（关联 R1–R4）
- 前置条件：已初始化数据根，`database/assets.db` 缺失或损坏，另有可读来源数据库（含已提交 WAL 的库）。
- 操作与输入：调用 `POST /storage/recovery/database`（单元层等价 `lifecycle.recover_database(source)`）。
- 预期结果：生成一致性快照并核对身份后发布为新活动库；来源文件原样保留；目标已存在数据库时报冲突不覆盖；含已提交 WAL 的内容被带入；sidecar 竞争时报 `RECOVERY_REQUIRED` 并保现场；无效或外来库被拒绝；恢复中另一来源返回 423。
- 当前验证：通过。本轮 `uv run pytest -q tests/backend/test_storage_lifecycle_recovery.py tests/backend/test_storage_notices_recovery.py` → **55 passed**。其中 `test_restore_original_database_preserves_source_and_reopens`、`test_restore_refuses_existing_target_without_overwriting`、`test_restore_rejects_invalid_or_foreign_database_without_publishing`（参数化）、`test_restore_includes_committed_wal_contents`、`test_restore_detects_sidecar_race_and_preserves_external_files`（两个时机）、`test_restore_detects_sidecar_added_during_final_directory_scan`、`test_recovery_keeps_locked_sqlite_source_for_automatic_retry` 分别断言源保留、不覆盖与错误码。
- 未覆盖项：真实宿主界面上的「选择原数据库」操作；跨卷来源库的恢复。

## 影响文件
- 2026-12-06｜新增｜.agents/features/archive/completed/feature/2026-12-05_按所选数据库恢复并保留源文件/log.md｜单一场景归档记录。

## 关键变化
- 2026-12-06：由归档 Feature `2026-12-05-01-data-directory-optimization`（R2 与首建/恢复设计稿）迁出。判为已完成：后端恢复链的来源保留、不覆盖、WAL、sidecar 竞争、外来库拒绝与锁定源重试均由本轮用例实跑覆盖；界面入口与展示另立记录。
