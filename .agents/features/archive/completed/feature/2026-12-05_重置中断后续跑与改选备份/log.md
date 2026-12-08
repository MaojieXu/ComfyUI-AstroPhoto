# 重置中断后续跑与改选备份

## 当前状态
- 状态：归档 / 已完成（2026-12-06 归档）。
- 目标：重置在复制或切换阶段中断后，再次发起同一操作沿用原重建记录继续；备份不可访问但原文件完整且一致时允许改选备份位置；备份文件缺失或变化时停止续跑。
- 进度：重建记录保存阶段、文件清单、摘要与备份目录身份；`reset_storage` 按记录决定续跑、改选或拒绝；开库不会自动续跑未完成的重建。
- 剩余工作：无（续跑、改选、拒绝与已提交重开均有当前版本用例）。
- 待决定：无。

## 当前需求
- R1：中断后继续原操作，不重新开始（已确认，2026-12-05 数据目录需求 R5）。
- R2：原备份不可访问时，只有原配置与数据库文件仍完整且与记录一致，才允许改选备份位置（已确认，同上）。
- R3：备份文件缺失或内容变化时停止续跑并保留记录（已确认，同上）。
- R4：只有重建产物全部核验通过才算完成并清除恢复记录（已确认，同上）。

## 方案与决策
- 重建记录记录阶段（`copying`/`cutover`/`rebuild`）、逐文件摘要与备份目录身份，读取时校验格式与路径归属（`astrophoto/storage/reset.py:75-130`、`184-270`）。
- 改选备份只在记录阶段为 `copying` 且原文件完整可校验时被接受，其他阶段必须沿用原备份（`reset.py:450-459`、`396-421`）。
- 续跑前重新核对原文件与备份摘要，缺失或变化即报错停止，不猜测（`reset.py:516-524`、`580-620`）。
- 未完成的重建让开库报 `RECOVERY_REQUIRED`，续跑只由显式请求触发（`astrophoto/storage/lifecycle.py:55-58`；`reset.py:93-130` 的已提交判定）。
- 以上取自历史需求 R5 与现行实现，本轮未新增决定。

## 验收场景
### S1：中断后沿用原记录续跑（关联 R1、R4）
- 前置条件：重置在复制或切换阶段中断，重建记录仍在。
- 操作与输入：再次调用 `POST /storage/reset`（不带改选参数）。
- 预期结果：从记录的阶段继续，不重复已完成的复制；切换已提交时重开不再改动文件；产物核验通过后清除记录。
- 当前验证：通过。本轮 `uv run pytest -q tests/backend/test_storage_reset.py tests/integration/test_storage_reset.py` → **24 passed / 1 skipped**，其中 `test_interrupted_cutover_requires_the_original_verified_backup`、`test_interrupted_rebuild_is_not_resumed_by_open_but_resumes_on_request`、`test_committed_rebuild_reopens_without_touching_its_files` 覆盖续跑与已提交重开。
- 未覆盖项：真实宿主上中断后用户重新发起操作的界面路径。

### S2：改选备份与拒绝续跑（关联 R2–R3）
- 前置条件：备份目录不可访问（脱机）或备份文件被删除、被修改。
- 操作与输入：续跑时指定新的备份目录；或在文件变化后直接续跑。
- 预期结果：原文件完整且一致时接受改选并更新记录；备份文件缺失或变化时停止并保留记录与现场。
- 当前验证：通过。同一 **24 passed / 1 skipped** 组内 `test_interrupted_copy_can_change_unavailable_backup_destination`、`test_missing_backup_file_stops_the_resume`、`test_changed_backup_file_stops_the_resume`、`test_journal_must_point_at_a_direct_child_of_the_backup_directory` 逐条断言。
- 未覆盖项：改选目标容量不足的分支（由备份阶段错误码覆盖，未单独用例）。

## 影响文件
- 2026-12-06｜新增｜.agents/features/archive/completed/feature/2026-12-05_重置中断后续跑与改选备份/log.md｜单一场景归档记录。

## 关键变化
- 2026-12-06：由归档 Feature `2026-12-05-01-data-directory-optimization`（R5 续跑与改选段）迁出。判为已完成：续跑、改选与两类拒绝由本轮用例实跑覆盖。
