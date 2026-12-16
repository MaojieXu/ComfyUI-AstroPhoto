# 通知统一出口与业务去重

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：活动 / 未验证。
- 目标：所有宿主通知经单一出口 `notifyHost(kind, title, options)`，返回可撤销的 toast ID；业务去重（任务 `seen`/`notifications`）保留，不因宿主自带 ID 而删除。
- 进度：`frontend/src/host/notify.ts` 提供 `notifyHost` 与 `dismissNotification`；任务状态保留 `seen`/`notifications` 去重；页面级共享去重在 `shared/IssueNotice.ts`。
- 剩余工作：确认没有绕过出口直接调用宿主 toast 的调用点；确认任务去重路径仍生效。
- 待决定：无。

## 当前需求
- R1：全部通知经同一出口，返回 `ToastId` 以便撤销（已确认，2026-12-05 结构重构决策）。
- R2：保留按业务操作与状态去重的任务通知；宿主 toast ID 不替代业务去重（已确认，体验决定 R5）。
- R3：多个控件报告同一宿主级问题时共用一个通知，最后一个报告者清除后才移除（已确认，属共享通知规则）。

## 方案与决策
- 出口返回 ID 而非 boolean：调用方需要撤销（如成功/恢复后关闭失败通知），boolean 无法表达（历史决策，2026-12-05 修改记录）。
- 两层去重：宿主级共享去重放在 `IssueNotice`（按签名与 owner 集合），任务级去重留在 `taskState`（按任务与状态）；两层解决不同问题，不合并（历史决策）。
- 时长与文案规范另见 `2026-12-05_通知标题描述与时长`；开库失败去重另见 `.agents/features/completed/bugfix/2026-12-05_开库失败只通知一次`。

## 验收场景

### S1：单一出口（关联 R1）
- 前置条件：工作树当前状态。
- 操作与输入：搜索通知调用点，确认均经出口。
- 预期结果：无直接调用宿主 `extensionManager.toast` 的业务代码；撤销都通过 `dismissNotification`。
- 当前验证：部分静态执行。本次读到 `frontend/src/host/notify.ts` 是唯一构造 toast 的模块；未做全仓调用点清点。
- 未覆盖项：`extension/` 与节点侧的通知调用面。

### S2：业务去重仍生效（关联 R2、R3）
- 前置条件：同一任务/状态反复刷新；多个节点报告同一失败。
- 操作与输入：重复触发上述两类条件。
- 预期结果：同一任务/状态只留一条通知，成功会清除该任务旧错误；多个节点共用一条通知，全部清除后才移除。
- 当前验证：未执行。`Notify.test.ts`、`TaskPanel.test.ts`、`IssueNoticeSharing.test.ts` 存在，本轮未运行。
- 未覆盖项：真实宿主中多窗口/多标签的共享行为。

## 影响文件
- 2026-12-06｜新增｜.agents/features/paused/refactor/2026-12-05_通知统一出口与业务去重/log.md｜拆出的单一场景记录。
- 2026-12-06｜无代码变更｜frontend/src/host/notify.ts、frontend/src/shared/IssueNotice.ts、frontend/src/features/tasks/taskState.ts｜仅记录现状。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-12-06：由归档 Feature `2026-12-05-06-frontend-architecture` 的通知出口与业务去重要求拆出。判定未验证：实现存在，用例未运行，调用面未全量清点。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/refactor/2026-12-05_通知统一出口与业务去重` → `completed/refactor/2026-12-05_通知统一出口与业务去重`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：通知统一出口 `notifyHost` 仍是现行契约（`docs/modules/diagnostics.md`）。
- 已完成与证据：本文件记录出口与任务去重路径。
- 未完成与遗留：绕过出口直接调用宿主 toast 的调用点与任务去重路径未复核
- 未执行验证：组件用例与真实宿主未执行
- 承接：后续承接待定
