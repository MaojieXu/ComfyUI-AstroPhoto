# 设置缺失时按证据补建并通知默认项

## 当前状态
- 状态：归档 / 已完成（2026-12-06 归档）。
- 目标：`config/settings.json` 缺失但实例身份与默认工作区证据充分时补建并按默认值恢复，同时记录持久通知列出被重置项；证据冲突时保留现场并报错。
- 进度：`_restore_settings` 校验数据库身份、默认工作区登记、目录标记与位置记录后原子写入新设置，并把事件 ID 提交在文件内；启动流程读到事件 ID 即写 `settings_restored` 待发布通知。
- 剩余工作：无（补建、冲突拒绝与通知内容均有当前版本用例）。
- 待决定：无。

## 当前需求
- R1：`settings.json` 缺失时，只有在实例身份与默认工作区可确认的情况下才补建（已确认，2026-12-05 数据目录需求 R2）。
- R2：补建按默认值恢复工作区、缓存路径与容量等项，并在通知中列出被重置项（已确认，同上）。
- R3：证据冲突（默认工作区不匹配、身份不可核验）时不重建，保留现有文件并报 `RECOVERY_REQUIRED`（已确认，同上）。

## 方案与决策
- 已初始化实例缺设置时不走首建分支：`load_or_create_settings` 在 `initialized` 或存在数据库时直接报 `RECOVERY_REQUIRED`（`astrophoto/storage/initializer.py:174-180`），首建补建只用于未初始化根。
- 恢复路径在 `runtime` 启动序列中触发：数据库可用但设置文件不存在时调用 `_restore_settings`（`astrophoto/storage/runtime.py:136-141`、`50-68`）。
- 事件 ID 与设置内容同一次原子写入提交，避免中断后丢失通知依据；启动后按事件 ID 写 `settings_restored` 待发布通知（`runtime.py:138-141`）。
- 被重置项固定列出 workspace、cache、preview、volume_quotas、location_quotas、workspace_order，与通知呈现口径一致（`runtime.py:139`）。
- 以上取自历史设计稿与现行实现，本轮无新增取舍。

## 验收场景
### S1：设置缺失按证据补建并产生持久通知（关联 R1–R2）
- 前置条件：已初始化数据根，`config/settings.json` 被删除，数据库与默认工作区目录标记、位置记录完好。
- 操作与输入：开库（`POST /storage/open` 或单元层 `StorageRuntime` 启动）。
- 预期结果：设置按默认值补建；生成持久 `settings_restored` 通知，列出六类被重置项；恢复默认工作区取自 manifest 的初始工作区。
- 当前验证：通过。本轮 `uv run pytest -q tests/integration/test_storage_init.py::test_missing_settings_are_rebuilt_with_persistent_notice` → **1 passed**；`uv run pytest -q tests/backend/test_storage_lifecycle_recovery.py tests/backend/test_storage_notices_recovery.py` → **55 passed**，含 `test_restore_can_use_initial_workspace_when_settings_are_missing`、`test_settings_recovery_reports_reset_quotas_and_workspace_order` 与 `test_settings_restore_notice_requires_committed_settings`。
- 未覆盖项：真实宿主上通知文案的展示效果。

### S2：证据冲突不补建设置（关联 R3）
- 前置条件：设置缺失，且默认工作区标记或位置记录与数据库登记冲突。
- 操作与输入：同一开库入口。
- 预期结果：不写新设置，报 `RECOVERY_REQUIRED` 并保留现有文件与目录。
- 当前验证：通过。同一 **55 passed** 组内 `test_missing_settings_with_conflicting_workspace_is_not_recreated` 断言设置文件未被创建。
- 未覆盖项：无。

## 影响文件
- 2026-12-06｜新增｜.agents/features/archive/completed/feature/2026-12-05_设置缺失时按证据补建并通知默认项/log.md｜单一场景归档记录。

## 关键变化
- 2026-12-06：由归档 Feature `2026-12-05-01-data-directory-optimization`（R2 设置恢复段）迁出。判为已完成：补建、冲突拒绝与通知内容三项均有本轮实跑用例断言。
