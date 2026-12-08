# 页面隐藏暂停轮询

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：活动 / 未验证。
- 目标：页面隐藏时暂停适合暂停的轮询（生命周期、MCP 状态），重新显示时立即同步；不暂停画布连接、任务回执与后台作业。
- 进度：生命周期用 `visibilitychange`/`pagehide`/`pageshow` 停启；`McpIndicator` 同样暂停轮询；任务跟踪与画布桥只处理 `pagehide`/`pageshow`。
- 剩余工作：确认真实宿主中隐藏→恢复后状态立即同步，且任务回执、画布连接语义未被暂停影响。
- 待决定：多标签页下「某一标签隐藏是否影响其他标签」的期望未在需求中写明，需用户确认后补。

## 当前需求
- R1：隐藏时暂停生命周期与 MCP 状态等适合暂停的轮询；恢复时立即同步（已确认，2026-12-05 体验决定 R4）。
- R2：不暂停画布连接、MCP 命令处理、后台作业或任务回执轮询（已确认，同上）。
- R3：处理 `pagehide`/`pageshow`、侧栏卸载与重挂、多标签页（已确认，同上；多标签页的具体预期未细化）。

## 方案与决策
- 暂停集中在各 owner 内部（生命周期 composable、MCP 指示器组件），不引入全局调度器，避免从 UI 层反向控制业务轮询（历史决策）。
- 任务跟踪只在 `pagehide`/`pageshow` 处挂接，不随可见性暂停，因为任务回执属于「不暂停」清单（历史决策）。
- 画布桥同样只处理 `pagehide`/`pageshow`，保持连接与命令语义（历史决策）。

## 验收场景

### S1：隐藏暂停、恢复立即同步（关联 R1）
- 前置条件：生命周期 `ready` 或 `waiting_user`，MCP 指示器已显示状态。
- 操作与输入：切到其他标签页使其隐藏后返回；卸载侧栏再挂载。
- 预期结果：隐藏期间无轮询请求；返回后立即发起一次查询并更新状态；重挂后恢复轮询。
- 当前验证：未执行。静态阅读确认生命周期与 `McpIndicator` 都注册 `visibilitychange`/`pagehide`/`pageshow` 并移除监听；`StorageLifecycle.test.ts`、`McpIndicator.test.ts` 存在，本轮未运行。
- 未覆盖项：真实浏览器隐藏节流对定时器的影响、多标签页并发。

### S2：任务与画布不暂停（关联 R2）
- 前置条件：有进行中的导入/迁移任务，画布已连接。
- 操作与输入：隐藏页面一段时间后返回；期间任务在后台完成。
- 预期结果：任务回执仍被记录，返回后任务面板显示最新状态；画布连接不断开，命令回执不丢。
- 当前验证：未执行。静态阅读确认 `taskState.ts` 仅 `pagehide`/`pageshow` 挂接、画布桥同类；`TaskPanel.test.ts` 存在未运行。
- 未覆盖项：后台任务跨页面完成的时序。

## 影响文件
- 2026-12-06｜新增｜.agents/features/paused/bugfix/2026-12-05_页面隐藏暂停轮询/log.md｜拆出的单一场景记录。
- 2026-12-06｜无代码变更｜frontend/src/features/storage/useStorageLifecycle.ts、frontend/src/features/sidebar/McpIndicator.tsx、frontend/src/features/tasks/taskState.ts、frontend/src/host/canvasBridge.ts｜仅记录现状。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-12-06：由归档 Feature `2026-12-05-06-frontend-architecture` 的 R4 拆出。判定未验证：实现存在，用例未运行，真实浏览器/宿主未验证。
