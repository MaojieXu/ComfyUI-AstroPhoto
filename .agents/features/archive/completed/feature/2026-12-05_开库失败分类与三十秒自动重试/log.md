# 开库失败分类与三十秒自动重试

## 当前状态
- 状态：归档 / 已完成（2026-12-06 归档）。
- 目标：开库失败按错误码分成「需用户处理」与「暂时性」两类，两类都写 `next_retry_at` 并每 30 秒重试；重试期间保留上一错误，成功后清除。
- 进度：错误分类集合、重试定时器与状态保留均已实现。
- 剩余工作：无（分类、重试与恢复沿用来源均有当前版本用例）。
- 待决定：无。

## 当前需求
- R1：错误码属需用户处理集合（`DATABASE_INVALID`、`DEV_SCHEMA_RESET_REQUIRED`、`RECOVERY_REQUIRED`、`TARGET_NOT_EMPTY`、`INVALID_STORAGE_PATH`）时状态为 `waiting_user`，其余为 `waiting_retry`（已确认，历史设计稿 2/4.1）。
- R2：两类都写 `next_retry_at` 并每 30 秒自动重试（已确认，历史设计稿「按 30 秒重试」）。
- R3：重试期间保留上一次错误，成功后错误与 `next_retry_at` 清空（已确认，同上）。
- R4：数据恢复发起的尝试沿用原来源重试（已确认，同上）。

## 方案与决策
- 分类集中为 `USER_ERRORS` 集合与 `RETRY_SECONDS = 30` 两个类属性（`astrophoto/storage/lifecycle.py:118-120`）。
- 状态判定在两处失败收口使用同一表达式：`"waiting_user" if error.code in USER_ERRORS else "waiting_retry"`（`lifecycle.py:348-350,547-549,731-733`）。
- 重试期间不清空 `_error`，仅在成功路径清空（`lifecycle.py:674-675,733-735`）。
- 以上为历史决定，本轮无新增取舍。

## 验收场景
### S1：暂时性失败自动重试并保留错误（关联 R1–R3）
- 前置条件：首次打开抛 `PermissionError(EACCES)`，第二次成功；`RETRY_SECONDS` 被压到 0.1 秒。
- 操作与输入：发起一次开库后不再请求。
- 预期结果：首次 `waiting_retry` + `STORAGE_PATH_UNWRITABLE` + `next_retry_at`；重试中仍是同一条错误；成功后 `ready` 且错误清空。
- 当前验证：通过。本轮 `uv run pytest -q tests/backend/test_storage_lifecycle_async.py` → **9 passed**，含 `test_retry_keeps_error_during_attempt_and_recovers_without_another_request`；同文件 `test_recovery_retries_the_right_stage`（3 参数）覆盖恢复来源沿用。
- 未覆盖项：需用户处理类（`waiting_user`）在 HTTP 层的 30 秒重试时序；真实 30 秒间隔（用例均压缩间隔）。

### S2：需用户处理类进入 waiting_user（关联 R1）
- 前置条件：配置缺失/损坏等 `RECOVERY_REQUIRED` 场景。
- 操作与输入：`POST /storage/open`，随后修正配置再等重试。
- 预期结果：状态 `waiting_user`，仍写 `next_retry_at` 并重试；修正后无需新请求即就绪。
- 当前验证：通过。本轮 `uv run pytest -q tests/integration/test_storage_init.py` 中 `test_http_open_preserves_missing_or_invalid_settings_then_retries` 断言 `waiting_user` 后重试就绪。
- 未覆盖项：前端对 `waiting_user` 的低频轮询（属前端 Feature）。

## 影响文件
- 2026-12-06｜新增｜.agents/features/archive/completed/feature/2026-12-05_开库失败分类与三十秒自动重试/log.md｜单一场景归档记录。

## 关键变化
- 2026-12-06：由归档 Feature `2026-12-05-01-data-directory-optimization` 迁出。判为已完成：分类、保留错误、恢复来源三组用例本轮实跑通过。
