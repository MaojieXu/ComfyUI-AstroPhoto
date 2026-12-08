# 删除素材存储位置时迁移全部受管内容

## 当前状态
- 状态：归档 / 已完成（2026-12-06 归档）。
- 目标：删除一个已登记的素材存储位置时，把它的全部受管素材与正式输出迁移到另一个已登记可写位置并校验，素材 ID 与项目关联不变；容量不足或冲突时报错并保留源。
- 进度：`remove_location` 先做登记与修订号检查，无受管文件时直接注销空位置，有文件时生成迁移作业并异步执行；失败或取消保留错误码与源登记。
- 剩余工作：无（迁移、回滚、校验失败与容量拒绝均有当前版本用例）。
- 待决定：无。若需要「选择部分素材转移」的独立入口，另见待决定记录。

## 当前需求
- R1：删除存储位置时从其余已登记可写位置中选择目标并确认（已确认，素材存储需求，现行文档「存储位置」段）。
- R2：系统迁移源位置的受管素材与正式输出，更新文件位置后移除源登记，素材 ID 与项目关联保持有效（已确认，同上）。
- R3：未登记文件保留在原地，不随迁移删除（已确认，同上）。
- R4：目标容量不足、文件冲突或存在活动任务时拒绝并保留源，处理后可重试（已确认，同上）。

## 方案与决策
- 删除位置走 `remove_location`：先在同一事务里检查登记、修订号与既有作业，命中已完成的相同请求直接返回幂等结果（`astrophoto/storage/migration.py:139-153`）。
- 无受管文件时只注销空位置，不创建作业；有文件时对源与目标加租约、复核目标登记与文件一致性后再建作业（`migration.py:154-172`）。
- 迁移按受管对象组推进，进度以对象计数而非字节百分比报告（`docs/domains/storage.md:77`）。
- 未结束的任务可能报 `STORAGE_BUSY`；失败或取消的任务保留错误码，缺失时报告 `RECOVERY_REQUIRED` 并附操作 ID（`docs/domains/storage.md:115`）。
- 迁移中断后按数据库切换点恢复，校验失败保留源与作业记录，供重试或取消（`migration.py:240-268`）。
- 以上取自历史需求与现行实现，本轮未新增决定。

## 验收场景
### S1：删除位置迁移全部受管内容（关联 R1–R3）
- 前置条件：两个已登记素材存储位置，源位置含受管素材与正式输出，另有未登记文件。
- 操作与输入：删除源位置并指定目标位置（HTTP 删除位置入口，等价 `remove_location`）。
- 预期结果：受管内容整体迁移并校验，素材 ID 与项目关联不变，源登记被移除；未登记文件留在原地；重复同一请求幂等返回已删除。
- 当前验证：通过。本轮 `uv run pytest -q tests/backend/test_storage.py -k "migration or volume or relocation"` → **12 passed / 2 skipped**（跳过项为跨卷），其中 `test_migration_recovers_around_database_switch`（两参数）、`test_partial_migration_moves_formal_result_and_required_receipt_together`、`test_migration_keeps_a_collection_file_named_manifest_json`、`test_direct_write_intent_protects_migration_and_removal` 断言迁移范围与登记更新。
- 未覆盖项：真实宿主界面上的删除确认与影响说明；首页位置之外的跨卷目标。

### S2：容量不足、校验失败与中断的保源行为（关联 R4）
- 前置条件：目标位置容量不足，或迁移在校验阶段失败，或源内容在迁移中变化。
- 操作与输入：同一删除位置入口。
- 预期结果：容量不足时拒绝并保留源登记；校验失败时保留源文件与作业；部分迁移在源变化时回滚已拥有的副本；中断后围绕数据库切换点恢复。
- 当前验证：通过。同一 **12 passed / 2 skipped** 组内 `test_remove_location_rejects_insufficient_target_quota_on_same_volume`、`test_migration_verification_error_keeps_source`、`test_partial_migration_rolls_back_owned_copy_when_source_changes`、`test_partial_migration_same_disk_honors_target_workspace_quota` 逐条断言。
- 未覆盖项：跨卷交接（见跨卷记录）。

- 2026-12-07 复核（第七阶段 C3）：`uv run pytest -q tests/backend/test_storage.py -k "migration or volume or relocation"` → 12 passed、2 skipped，退出码 0；补充运行 `tests/integration/test_storage_api.py::test_delete_migrates_local_library_and_preserves_references` → passed，“素材 ID 与项目关联不变”“未登记文件留在原地”由该用例断言（原日志未引用），项目树引用未直接断言。

## 影响文件
- 2026-12-06｜新增｜.agents/features/archive/completed/feature/2026-12-05_删除素材存储位置时迁移全部受管内容/log.md｜单一场景归档记录。

## 关键变化
- 2026-12-06：由归档 Feature `2026-12-05-01-data-directory-optimization`（R4 第一条）迁出。判为已完成：迁移范围、幂等、保源与容量拒绝由本轮用例实跑覆盖。
