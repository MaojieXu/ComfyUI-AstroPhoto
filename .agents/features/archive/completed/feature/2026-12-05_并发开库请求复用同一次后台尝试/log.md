# 并发开库请求复用同一次后台尝试

## 当前状态
- 状态：归档 / 已完成（2026-12-06 归档）。
- 目标：多个开库请求同时到达时只启动一个后台尝试，其余请求复用并返回同一 `opening` 状态，不并发初始化。
- 进度：`open()` 在锁内判断 `_attempt is None` 才启动线程；已有尝试时直接返回当前状态。
- 剩余工作：无（后端与 HTTP 两层均有当前版本用例）。
- 待决定：无。

## 当前需求
- R1：同一时刻只允许一个初始化尝试（已确认，历史设计稿 4.1 原文要点）。
- R2：后续请求复用该尝试并返回同一状态，`POST /storage/open` 在 `opening` 时返回 202（已确认，同上与现行路由契约）。
- R3：并发不产生第二次运行时创建或第二份身份（已确认，同上）。

## 方案与决策
- `_start_locked` 创建 `Future` 并把 `_phase/_step` 置为 `opening`/`checking_directory`，仅在没有在途尝试时调用（`astrophoto/storage/lifecycle.py:230-250`）。
- 路由把非 `ready` 结果统一映射 202（`astrophoto/storage/routes.py:160-162`）。
- 以上为历史决定，本轮无新增取舍。

## 验收场景
### S1：并发开库复用同一尝试（关联 R1–R3）
- 前置条件：生命周期为 `not_open`，后台初始化被人为阻塞在 `on_ready` 前。
- 操作与输入：并发发两个 `POST /storage/open`（单元层直接调 `lifecycle.open()`）。
- 预期结果：两次都是 `opening`；资源工厂只被调用一次；`on_ready` 只触发一次。
- 当前验证：通过。本轮 `uv run pytest -q tests/backend/test_storage_lifecycle_async.py` → **9 passed**，其中 `test_concurrent_open_requests_reuse_one_background_attempt` 断言 `len(calls) == 1` 与两次 `opening`；`uv run pytest -q tests/integration/test_storage_init.py` 中 `test_http_open_waits_for_browser_and_shares_an_attempt` 断言两次 202 且 `len(ready_instances) == 1`。
- 未覆盖项：真实宿主下的并发点击；多进程竞争（由数据根锁而非本状态机保证）。

## 影响文件
- 2026-12-06｜新增｜.agents/features/archive/completed/feature/2026-12-05_并发开库请求复用同一次后台尝试/log.md｜单一场景归档记录。

## 关键变化
- 2026-12-06：由归档 Feature `2026-12-05-01-data-directory-optimization` 迁出。判为已完成：单元与 HTTP 两层用例本轮实跑通过，均断言「只启动一次」。
