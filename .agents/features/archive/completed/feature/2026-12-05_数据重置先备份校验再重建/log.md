# 数据重置先备份校验再重建

## 当前状态
- 状态：归档 / 已完成（2026-12-06 归档）。
- 目标：重置先复制并逐字节校验备份，全部通过后才处理原配置与数据库；备份失败即停止并保留原文件与恢复记录，回执报告实际备份路径。
- 进度：`reset_storage` 建重建记录后进入 `copying` 阶段复制 `config/` 与数据库相关文件，逐项核对摘要；通过后进入切换与重建阶段。
- 剩余工作：无（备份优先、失败停止与回执字段均有当前版本用例）。
- 待决定：无。

## 当前需求
- R1：用户选定备份目录并确认完整备份路径后才开始重建（已确认，2026-12-05 数据目录需求 R5）。
- R2：系统在所选位置创建独立子文件夹，复制并校验旧配置、数据库和 SQLite 相关文件（已确认，同上）。
- R3：备份失败时停止并保留原文件与恢复记录（已确认，同上）。

## 方案与决策
- 备份父目录校验后新建独立子目录，回执带实际 `backup_path`（`astrophoto/storage/reset.py:131-181`、`379-388`）。
- 复制按记录中的文件清单与摘要逐项写入并核对，任一摘要不符即 `COPY_VERIFY_FAILED`（`reset.py:450-520`）。
- 原文件在备份校验通过前保持权威，失败时只留下重建记录，不改动活动配置与数据库（`reset.py:516-524`）。
- 重建清除配置与数据库登记，但保留素材目录中的文件；清理在产物全部核验通过后才进行回执（`reset.py:538-620`）。
- 未完成的重建会让开库直接报 `RECOVERY_REQUIRED` 要求先续跑，避免在中间态开库（`astrophoto/storage/lifecycle.py:55-58`）。
- 以上取自历史需求 R5 与现行实现，本轮未新增决定。

## 验收场景
### S1：重置先备份再重建（关联 R1–R3）
- 前置条件：已就绪数据根，用户选定一个可写备份目录。
- 操作与输入：调用 `POST /storage/reset`（单元层 `reset_storage`）。
- 预期结果：在所选位置创建唯一子文件夹并复制配置与数据库文件；逐字节校验通过后才处理原文件；回执报告实际备份路径；公开状态脱敏。
- 当前验证：通过。本轮 `uv run pytest -q tests/backend/test_storage_reset.py tests/integration/test_storage_reset.py` → **24 passed / 1 skipped**（跳过项为跨卷备份），其中 `test_reset_moves_settings_and_database_into_a_unique_backup` 断言唯一备份目录与内容，`test_http_reset_backs_up_rebuilds_and_redacts_public_status` 断言 HTTP 回执与脱敏。
- 未覆盖项：跨卷备份（见跨卷记录）；真实宿主界面上的备份目录选择。

### S2：备份失败即停止并保现场（关联 R3）
- 前置条件：复制阶段注入失败。
- 操作与输入：同上。
- 预期结果：不进入切换阶段；活动配置与数据库未被移走或删除；重建记录保留以便续跑；回执给出失败原因。
- 当前验证：通过。同一 **24 passed / 1 skipped** 组内 `test_failed_copy_preserves_live_files_and_keeps_the_journal` 断言原文件与记录均保留。
- 未覆盖项：磁盘写满导致的失败（`INSUFFICIENT_DISK_SPACE` 在重置路径有用例，本轮未单独跑）。

## 影响文件
- 2026-12-06｜新增｜.agents/features/archive/completed/feature/2026-12-05_数据重置先备份校验再重建/log.md｜单一场景归档记录。

## 关键变化
- 2026-12-06：由归档 Feature `2026-12-05-01-data-directory-optimization`（R5 第一条）迁出。判为已完成：备份优先、失败停止与回执字段由本轮用例实跑覆盖；跨卷分支另立记录。
