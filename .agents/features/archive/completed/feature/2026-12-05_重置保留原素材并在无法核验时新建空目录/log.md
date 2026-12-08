# 重置保留原素材并在无法核验时新建空目录

## 当前状态
- 状态：归档 / 已完成（2026-12-06 归档）。
- 目标：重建清除配置与数据库登记但保留素材文件；原素材目录能核验时继续使用，无法核验时在数据根 `storage/` 下新建独立空目录并在回执或通知说明新位置。
- 进度：`_resolve_workspace` 先按数据库登记与位置记录核验原目录，失败则生成新工作区 ID 与 `storage/Local-<id>/` 路径并标记 `new`；重建记录复用同一目录，避免中断后换路径。
- 剩余工作：无（继续使用、歧义新建与中断复用均有当前版本用例）。
- 待决定：无。新位置文案展示属界面记录。

## 当前需求
- R1：重建保留素材存储目录中的文件，不清空用户素材（已确认，2026-12-05 数据目录需求 R5）。
- R2：原目录能核验时继续使用该目录（已确认，同上）。
- R3：无法核验时创建独立空目录并在回执或通知中说明新位置（已确认，同上）。
- R4：中断后复用记录中的目录，不重复新建（已确认，同上）。

## 方案与决策
- 新工作区路径固定为数据根的 `storage/Local-<uuid4>`，只建空目录与必需子目录（`astrophoto/storage/reset.py:305-307`）。
- 核验顺序：数据库健康时按登记与默认工作区优先，其次按位置记录与目录标记比对；`INVALID_STORAGE_PATH` 与 `RECOVERY_REQUIRED` 之外的上抛，两类视为无法核验（`reset.py:309-330`）。
- 目录身份比对同时核对实例与工作区标记，避免把其他实例的目录当原目录（`reset.py:331-335`）。
- 重建记录保存已选定目录，续跑按记录复用（`reset.py:160-180`、`442-448`）。
- 以上取自历史需求 R5 与现行实现，本轮未新增决定。

## 验收场景
### S1：能核验时继续使用原素材目录（关联 R1–R2）
- 前置条件：已就绪数据根，默认工作区登记与目录标记一致，目录内有素材文件。
- 操作与输入：执行重置。
- 预期结果：重建后默认工作区仍指向原目录，素材文件保留，回执标为复用而非新建。
- 当前验证：通过。本轮 `uv run pytest -q tests/backend/test_storage_reset.py tests/integration/test_storage_reset.py` → **24 passed / 1 skipped**，其中 `test_reset_registers_a_second_default_workspace_in_the_rebuilt_database` 与 `test_layout_check_accepts_the_workspace_the_reset_created` 断言重建后布局与工作区登记可用。
- 未覆盖项：真实宿主上素材在新库中的可见性。

### S2：无法核验时新建空目录（关联 R3–R4）
- 前置条件：默认工作区证据歧义（多条登记或标记不符），或重置在新建工作区阶段中断。
- 操作与输入：执行重置；中断后再次发起。
- 预期结果：在 `storage/` 下创建独立空目录并在回执中给出 `workspace_created` 与新路径；中断续跑复用同一目录，不产生第二个空目录。
- 当前验证：通过。同一 **24 passed / 1 skipped** 组内 `test_ambiguous_original_workspace_creates_empty_location_after_backup`、`test_interrupted_new_workspace_reset_reuses_the_recorded_directory`；`uv run pytest -q tests/integration/test_storage_reset.py::test_http_reset_uses_new_workspace_when_original_is_ambiguous` 覆盖 HTTP 回执字段。
- 未覆盖项：通知中「新位置」文案在界面的呈现。

- 2026-12-07 复核（第七阶段 C3）：`tests/backend/test_storage_reset.py` 与 `tests/integration/test_storage_reset.py` 合并 → 24 passed、1 skipped，退出码 0；继续使用原目录、歧义新建（`new=True` 与备份）与中断续跑各有断言，HTTP 回执由 `test_http_reset_uses_new_workspace_when_original_is_ambiguous` 覆盖。

## 影响文件
- 2026-12-06｜新增｜.agents/features/archive/completed/feature/2026-12-05_重置保留原素材并在无法核验时新建空目录/log.md｜单一场景归档记录。

## 关键变化
- 2026-12-06：由归档 Feature `2026-12-05-01-data-directory-optimization`（R5 第二条）迁出。判为已完成：复用、新建与中断复用三条由本轮用例实跑覆盖。
