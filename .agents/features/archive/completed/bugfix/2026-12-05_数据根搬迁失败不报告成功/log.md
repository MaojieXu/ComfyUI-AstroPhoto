# 数据根搬迁失败不报告成功

## 当前状态
- 状态：归档 / 已完成（2026-12-06 归档）。
- 目标：搬迁在复制、校验或激活阶段失败时，不发布成功回执，不自动重试搬迁，保留源根与错误，并回执当前有效位置。
- 进度：失败分支把 `relocation.step` 置 `failed`，按错误是否属用户可处理集合进入 `waiting_user` 或 `waiting_retry`，并读回当前有效根写入回执的 `source`。
- 剩余工作：无（失败回执与有效位置均有当前版本用例）。
- 待决定：无。

## 当前需求
- R1：搬迁失败或中断时显示原因、当前生效位置和下一步（已确认，2026-12-05 数据目录需求 R3）。
- R2：生效位置无法确认时不报告成功（已确认，同上）。
- R3：搬迁失败不自动重复执行，避免在不确定状态下反复移动数据（已确认，同上）。

## 方案与决策
- 失败统一走 `_public_failure` 生成公开错误信封，再读 `DataRoots.active_root()` 把当前有效根补进 `details`（`astrophoto/storage/lifecycle.py:332-347`）。
- 状态落点按错误分类：属 `USER_ERRORS` 进 `waiting_user`，否则 `waiting_retry`；两种情况都把 `relocation.step` 置 `failed`（`lifecycle.py:348-356`）。
- 已打开的替换运行时会带 `startup_failure=True` 关闭，避免把半完成运行时留给后续请求（`lifecycle.py:332-337`）。
- 数据根侧在复制或激活失败时清理自己创建的暂存目录并保留源根；清理失败与原错误分别记录（`astrophoto/storage/data_root.py:424-492`）。
- 搬迁不进自动重试队列：`_schedule_locked` 只负责开库重试，搬迁需用户重新发起。
- 以上取自历史设计稿 R3 与现行实现，本轮未新增决定。

## 验收场景
### S1：搬迁中途失败不报告成功（关联 R1–R3）
- 前置条件：已就绪数据根，搬迁在复制或切换阶段被注入失败。
- 操作与输入：调用 `POST /storage/data-root/move` 并等待后台尝试结束。
- 预期结果：回执标 `relocation.step` 为 `failed` 并带当前有效位置；状态进入等待用户处理或等待重试并携带错误；源根仍可开库；目标未被发布；没有成功回执，也不自动重试搬迁。
- 当前验证：通过。本轮 `uv run pytest -q tests/integration/test_storage_data_root_relocation.py tests/backend/test_storage_lifecycle_async.py` → **12 passed**，其中 `test_failed_data_root_move_reports_failure_without_claiming_success` 断言 `relocation.step == "failed"` 且未返回新根。
- 未覆盖项：真实宿主上失败提示与诊断的界面表现；激活已提交但回执未确认的断电场景。

## 影响文件
- 2026-12-06｜新增｜.agents/features/archive/completed/bugfix/2026-12-05_数据根搬迁失败不报告成功/log.md｜单一场景归档记录。

## 关键变化
- 2026-12-06：由归档 Feature `2026-12-05-01-data-directory-optimization`（R3 失败分支与 REVIEW 项）迁出。判为已完成且性质为缺陷修复：原实现会在失败时保留旧回执，本轮用例确认失败态与有效位置都已正确回报。
