# 数据根搬迁期间冻结新请求

## 当前状态
- 状态：归档 / 已完成（2026-12-06 归档）。
- 目标：`relocating` 期间不受理新的存储尝试；等待已受理请求结束并以该结果作为数据库快照；完成后把重开的运行时发布给就绪回调。
- 进度：搬迁启动时把阶段切到 `relocating` 并置空当前运行时，新请求被阶段判断挡住；已受理请求通过 `_requests` 计数被排空后才关闭运行时并取快照。
- 剩余工作：无（排空与发布均有当前版本用例）。
- 待决定：无。

## 当前需求
- R1：搬迁期间暂停影响搬迁的 AstroPhoto 数据操作（已确认，2026-12-05 数据目录需求 R3）。
- R2：已受理的请求必须先结束，其结果为搬迁的快照基线（已确认，同上与现行实现）。
- R3：搬迁成功后把重开的运行时重新发布给就绪回调，后续请求打到新根（已确认，同上）。

## 方案与决策
- 搬迁在锁内先把 `self._storage` 置空并进入 `relocating`，新请求因阶段不符被拒，形成冻结（`astrophoto/storage/lifecycle.py:266-282`）。
- `self._lock.wait_for(lambda: self._requests == 0)` 排空在途请求，之后才调用 `storage.close()` 取快照（`lifecycle.py:296-301`）。
- 排空后先报 `copying` 阶段，再调用 `DataRoots.move`，过程中按已处理字节在 `copying`/`verifying` 间推进（`lifecycle.py:302-315`）。
- 完成后在新根重建运行时并调用 `self._on_ready`，使素材变更事件与宿主日志绑定到新根（`lifecycle.py:318-330`）。
- 阶段是冻结的唯一判据，不引入额外开关；`closing`/`closed` 仍优先报 `STORAGE_UNAVAILABLE`。
- 以上为历史设计稿 R3 与现行实现的取舍，本轮未新增决定。

## 验收场景
### S1：搬迁前排空在途请求再取快照（关联 R1–R2）
- 前置条件：已就绪数据根，有一个在途存储请求被人为阻塞，随后发起搬迁。
- 操作与输入：并发发起搬迁与存储请求，等待后台尝试结束。
- 预期结果：搬迁进入 `relocating` 后新请求被拒；已受理请求先完成，其写入出现在搬迁后的新根快照中；快照不早于该请求结束。
- 当前验证：通过。本轮 `uv run pytest -q tests/integration/test_storage_data_root_relocation.py tests/backend/test_storage_lifecycle_async.py` → **12 passed**，其中 `test_relocation_drains_inflight_requests_before_the_snapshot` 断言快照发生在排空之后。
- 未覆盖项：多进程并发写入（由根锁而非状态机保证）。

### S2：完成后把重开的运行时发布给回调（关联 R3）
- 前置条件：搬迁成功。
- 操作与输入：同一次搬迁的后台尝试。
- 预期结果：`on_ready` 收到新根运行时，后续请求在新根执行。
- 当前验证：通过。同一 **12 passed** 组内 `test_relocation_publishes_the_reopened_runtime_to_ready_callbacks` 断言回调收到新运行时。
- 未覆盖项：真实宿主中素材变更事件在新根的端到端监听。

## 影响文件
- 2026-12-06｜新增｜.agents/features/archive/completed/feature/2026-12-05_数据根搬迁期间冻结新请求/log.md｜单一场景归档记录。

## 关键变化
- 2026-12-06：由归档 Feature `2026-12-05-01-data-directory-optimization`（R3 阶段与并发段）迁出。判为已完成：排空顺序与运行时发布由本轮用例实跑覆盖。
