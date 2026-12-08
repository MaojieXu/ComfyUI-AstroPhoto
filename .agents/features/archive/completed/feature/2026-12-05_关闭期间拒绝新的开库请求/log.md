# 关闭期间拒绝新的开库请求

## 当前状态
- 状态：归档 / 已完成（2026-12-06 归档）。
- 目标：生命周期进入 `closing`/`closed` 后，在途开库尝试被等待并关闭其结果，新发起的开库与通知写入被拒绝。
- 进度：`open()` 在锁内先拒绝 `closing`/`closed`；`close()` 等待在途尝试并发布其最终状态。
- 剩余工作：无（单元层两条用例覆盖）。
- 待决定：无。

## 当前需求
- R1：`closing`/`closed` 时拒绝新的开库请求，对外为 503 `STORAGE_UNAVAILABLE`（已确认，历史设计稿 4.1）。
- R2：关闭过程中必须先等待在途开库尝试并关闭其运行时结果，不泄漏资源（已确认，同上）。
- R3：关闭期间通知写入被拒绝，已受理的写入先排空（已确认，同上）。

## 方案与决策
- `open()` 与通知确认等入口在最前面判断 `_phase in {"closing", "closed"}` 并抛 `STORAGE_UNAVAILABLE`（`astrophoto/storage/lifecycle.py:243-244,564-567,585-588`）。
- `close()` 先置 `closing`，等待在途尝试结束后再关闭运行时（`lifecycle.py:540-558`）；`STORAGE_UNAVAILABLE` 在错误目录中映射 503（`astrophoto/core/error_catalog.py:47-52,88`）。
- 以上为历史决定，本轮无新增取舍。

## 验收场景
### S1：关闭等待在途开库并关闭结果（关联 R1、R2）
- 前置条件：开库尝试阻塞在资源工厂中，随后调用 `close()`。
- 操作与输入：`lifecycle.close()`；期间再发 `open()`。
- 预期结果：`close()` 等待在途尝试；新 `open()` 抛 `STORAGE_UNAVAILABLE`；运行时被关闭一次。
- 当前验证：通过。本轮 `uv run pytest -q tests/backend/test_storage_lifecycle_async.py` → **9 passed**，其中 `test_close_waits_for_inflight_open_and_closes_result` 覆盖等待与资源关闭。
- 未覆盖项：HTTP 层 503 分支未单测（`routes.py` 的异常映射由其他用例间接覆盖）。

### S2：关闭期间通知写入被拒并排空已受理写入（关联 R3）
- 前置条件：已有一次被受理的通知确认写入，随后进入 `closing`。
- 操作与输入：关闭期间再发通知确认请求。
- 预期结果：已受理写入完成；新写入抛 `STORAGE_UNAVAILABLE`。
- 当前验证：通过。本轮同上文件 `test_close_drains_accepted_notice_write_and_rejects_new_writes` 断言受理写入落盘与新写入被拒。
- 未覆盖项：真实宿主关闭（ComfyUI 退出）时的同一序列。

## 影响文件
- 2026-12-06｜新增｜.agents/features/archive/completed/feature/2026-12-05_关闭期间拒绝新的开库请求/log.md｜单一场景归档记录。

## 关键变化
- 2026-12-06：由归档 Feature `2026-12-05-01-data-directory-optimization` 迁出。判为已完成：关闭等待与通知拒绝两条用例本轮实跑通过；HTTP 503 层留作未覆盖项记录。
