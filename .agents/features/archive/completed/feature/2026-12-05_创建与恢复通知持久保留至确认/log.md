# 创建与恢复通知持久保留至确认

## 当前状态
- 状态：归档 / 已完成（2026-12-06 归档）。
- 目标：首建、设置恢复与数据库恢复产生的通知持久保存，只被显式确认清除；只确认已发布的指定通知，未知或未发布 ID 不被误确认。
- 进度：通知文件按事件 ID 记录，`pending` 状态在成功后统一发布；确认接口按 ID 列表删除，并对设置类事件做数量收敛。
- 剩余工作：无（持久、确认范围、发布时机与重试均有当前版本用例）。
- 待决定：无。展示文案属界面记录。

## 当前需求
- R1：`storage_created` 与 `settings_restored` 类通知持久保留至用户确认，重启后仍在（已确认，2026-12-05 数据目录需求 R2）。
- R2：确认只作用于已发布的指定通知，未知或未发布 ID 不得被误确认（已确认，同上与现行接口契约）。
- R3：通知发布失败时不虚报已发布，开库成功后才把待发布通知转为可见（已确认，同上）。

## 方案与决策
- 通知文件缺失或损坏时按空/报错处理而不覆盖原文，损坏内容向调用方报告（`astrophoto/storage/notices.py:28-58`）。
- 写入用事件 ID 去重并支持 `pending` 标记，发布时统一把待发布项转为可见（`notices.py:60-89`）。
- 确认接口只删除传入且已存在的 ID，设置类事件保留当前事件并做数量收敛，避免无界增长（`notices.py:95-110`）。
- 生命周期在 `relocating`、`resetting` 期间拒绝确认并返回 `STORAGE_BUSY`，关闭阶段返回 `STORAGE_UNAVAILABLE`；未就绪时按活动根直接读写通知文件（`astrophoto/storage/lifecycle.py:581-600`）。
- 以上为历史设计稿 4.3 与现行实现的取舍，本轮未新增决定。

## 验收场景
### S1：通知持久保留且只确认指定项（关联 R1–R2）
- 前置条件：已初始化数据根，首建或恢复产生了通知事件。
- 操作与输入：调用 `POST /storage/notices/acknowledge` 并传入部分 ID，然后重新开库复查。
- 预期结果：只有被确认的 ID 消失，其余通知在重启后仍在；未知 ID 与未发布 ID 不被记录为已确认；设置类历史事件数量有上限且当前事件保持确认态。
- 当前验证：通过。本轮 `uv run pytest -q tests/backend/test_storage_lifecycle_recovery.py tests/backend/test_storage_notices_recovery.py` → **55 passed**，其中 `test_notices_persist_and_acknowledge_only_selected_ids`、`test_acknowledgement_ignores_unknown_and_unpublished_ids`、`test_acknowledged_settings_events_are_bounded_and_current_event_stays_acknowledged`、`test_acknowledging_old_settings_restore_during_new_restore_keeps_new_notice`、`test_creation_notice_survives_reopen_and_acknowledges_only_selected_ids` 覆盖持久与确认范围。
- 未覆盖项：真实宿主刷新页面后的通知呈现。

### S2：发布失败不虚报，成功后仍可确认（关联 R3）
- 前置条件：首建或恢复过程中注入各阶段失败（`failure_point` 参数化），或通知写入失败。
- 操作与输入：首次开库失败后重试，再确认通知。
- 预期结果：失败期间不出现可见的成功通知；重试成功后 `storage_created` 可见并可确认；通知损坏/权限失败单独报告且不掩盖开库错误。
- 当前验证：通过。同一 **55 passed** 组内 `test_success_notice_waits_for_complete_open_and_survives_retry`、`test_interrupted_initialization_publishes_notice_only_after_retry`、`test_corrupt_notices_are_reported_and_never_overwritten`、`test_lifecycle_reports_notice_permission_failure` 分别断言四条。
- 未覆盖项：宿主通知组件在打磨层（前端）的去重与撤销，属前端记录。

## 影响文件
- 2026-12-06｜新增｜.agents/features/archive/completed/feature/2026-12-05_创建与恢复通知持久保留至确认/log.md｜单一场景归档记录。

## 关键变化
- 2026-12-06：由归档 Feature `2026-12-05-01-data-directory-optimization`（R2 通知段与设计稿 4.3）迁出。判为已完成：持久、确认范围与发布时机由本轮用例实跑覆盖，界面展示不在本条。
