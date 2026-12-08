# 素材变更仅在提交后通知

## 当前状态

- 状态：已完成（2026-12-06 本阶段实测通过）。界面消费通知的部分另属未验证场景。
- 目标：素材新增、删除、修改与子帧组成员变化的通知只在数据库写事务提交后发出；回滚或只读不触发。
- 范围：astrophoto/database/manager.py 的通知钩子与 astrophoto/host/events.py 的宿主事件。
- 当前进度：实现存在且通过后端用例；本轮实际运行。
- 剩余工作：无（本场景范围内）。
- 待决定事项：无。

## 当前需求

- R1（已确认 2026-11-26）：素材经 MCP 或扩展修改后，侧栏与已打开的来源节点应自动更新，无需手动刷新。来源：历史记录 2026-11-25-07 的 PRD.md 第 58-62 行（FR-chat3-003）。
- R2（已确认）：只有已提交结果触发通知；批量事件合并处理。
- R3（已确认边界）：通知失败不影响已提交写入（异常场景另建）。
- R4（未验证沿用）：界面侧保留筛选、节点选择、连线与手动输入草稿，属前端场景。

## 方案与决策

- 实现：写事务在 session.info 标记 library_changed，提交后调用 on_library_changed；宿主侧发送 astrophoto.library_changed 事件。
- 取舍：以事务提交为唯一触发点，避免回滚后误报库已变化；批量导入靠前端 250ms 合并而不是后端节流。
- 历史验证：2026-11-26 曾在真实宿主观察到 WebSocket 收到该事件，属历史记录。

## 验收场景

### S1：提交后通知、回滚不通知（关联 R1、R2）
- 前置条件：注册通知回调；数据根可写。
- 操作与输入：先只读事务，再回滚写入，最后提交一次新增与一次删除。
- 预期结果：只读与回滚不产生通知；提交的新增与删除各产生一次通知。
- 当前验证：已执行。`pytest tests/backend/test_library_notifications.py -q -p no:cacheprovider` 通过（含于 11 passed 的一次运行），test_library_notification_only_after_committed_changes 断言通知序列为空、仅提交后触发、删除后再次触发。
- 未覆盖项：前端合并与断线恢复行为；真实宿主 WebSocket 端到端。

- 2026-12-07 复核（第七阶段 C3）：`uv run pytest -q tests/backend/test_library_notifications.py` → 2 passed，退出码 0；`test_library_notification_only_after_committed_changes` 断言只读与回滚无通知、提交新增与删除各通知一次。界面消费通知属活动 Feature `2026-11-26_素材变更后侧栏与来源节点自动刷新`，仍未验收。

## 影响文件

- 2026-12-06｜新增｜.agents/features/archive/completed/feature/2026-11-26_素材变更仅在提交后通知/log.md｜单一场景完成归档。
- 未改动：astrophoto/database/manager.py、astrophoto/host/events.py、tests/backend/test_library_notifications.py。

## 关键变化

- 2026-12-06：从旧 Feature 2026-11-25-07-agent-knowledge-software 的 FR-chat3-003 拆出后端触发条件场景。判为完成：需求已确认，当前版本有对应该场景的实测通过的用例；界面消费属另一未验证场景。
