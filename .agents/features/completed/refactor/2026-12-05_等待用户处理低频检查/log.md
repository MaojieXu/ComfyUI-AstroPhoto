# 等待用户处理低频检查

## 当前状态
- 状态：已完成并归档（2026-12-07）。用户知悉真实宿主预览未执行后明确要求直接归档。
- 目标：生命周期处于 `waiting_user` 时用低频检查；用户操作或页面重新显示时立即刷新，并能反映其他页面或外部完成的恢复。
- 进度：`useStorageLifecycle.ts` 中 `WAITING_USER_MS = 10000`，与 `READY_MS` 同为 10 秒；可见性与显式操作路径复用同一刷新入口。组件测试已补齐并通过，见下方 S1/S2 与 [report-01.md](report-01.md)。
- 剩余验收：真实宿主预览未执行，仍保留在[存储界面状态与通知的用户预览验收](../../research/2026-12-09_前后端总体验收/sources/2026-12-05_存储界面状态与通知的用户预览验收/log.md)的整体验收范围；归档以组件验证为依据。
- 待决定：无。

## 当前需求
- R1：`waiting_user` 采用低频检查（已确认，2026-12-05 体验决定 R3）。
- R2：用户操作或页面重新显示时立即刷新（已确认，同上）。
- R3：其他页面或外部操作完成恢复后，下一次可见检查要能反映（已确认，同上）。

## 方案与决策
- 与 `ready` 共用 10 秒常数语义但保留独立常量，便于后续单独调整等待态节奏（历史决策）。
- 等待态仍有低频轮询而非完全停止：等待 user 处理期间状态可能被外部恢复改变，完全停止会让侧栏停留在旧态（历史决策）。
- 与通知去重的边界：等待态反复查询不得重复弹出失败通知，去重规则见 `.agents/features/completed/bugfix/2026-12-05_开库失败只通知一次`。

## 验收场景

### S1：等待态低频与立即刷新（关联 R1、R2）
- 前置条件：后端返回 `waiting_user`。
- 操作与输入：保持可见观察；切换离开再返回；在面板上执行一次刷新动作。
- 预期结果：可见时 10 秒节奏；返回或显式操作立即查询；侧栏与设置页状态同步更新。
- 当前验证：组件层通过（模拟宿主，非真实宿主）。`pnpm exec vitest run tests/components/StorageLifecycle.test.ts` → 18 passed：`waiting_user uses low-frequency checks`（10 秒前无周期请求，到点检查）、`waiting_user stops checking while hidden and checks at once when visible`（隐藏 40 秒无请求，重新可见立即检查并按 10 秒重新排期）、`an explicit refresh mid-cycle checks at once and restarts the waiting period`（在原周期 4000ms 处刷新立即查询；旧周期原时点不触发；新周期从刷新后重新计时）。侧栏与设置页同步见 S2。
- 未覆盖项：真实宿主时间轴、真实浏览器标签页切换与用户操作路径；组件测试为模拟宿主。

### S2：外部完成恢复后被反映（关联 R3）
- 前置条件：等待态；另一标签页或外部工具完成恢复。
- 操作与输入：回到本页面并等待一个周期。
- 预期结果：状态从 `waiting_user` 转出，资产页恢复可用；不残留旧错误通知。
- 当前验证：组件层通过（模拟宿主）。`StorageLifecycle.test.ts` 的 `waiting_user keeps one failure notification and withdraws it after recovery` 断言等待态周期检查在诊断编号与消息变化时失败通知仍为 1 条、转入 `ready` 后旧通知被撤销且不新增；`SidebarNavigation.test.ts` 的 `a periodic check after waiting for the user updates settings and reopens assets` 在等待态打开设置页后不点击刷新，仅靠 10 秒周期检查转入 `ready`，断言设置页读取并渲染存储快照、素材页解除等待并恢复业务请求，生命周期请求数 2 → 3。`pnpm exec vitest run tests/components/SidebarNavigation.test.ts` → 19 passed。
- 未覆盖项：真实宿主中的外部恢复（另一标签页或外部工具）、跨进程并发写入时的回执一致性（属存储服务层）、用户预览。

## 影响文件
- 2026-12-07｜修改｜frontend/tests/components/StorageLifecycle.test.ts｜追加等待态可见性恢复、显式刷新、周期检查通知去重与恢复撤销 3 个用例；同文件含并行工作的其他改动，本轮只追加。
- 2026-12-07｜修改｜frontend/tests/components/SidebarNavigation.test.ts｜追加等待态经自动周期检查恢复后设置页与素材面板同步的用例；同文件含并行工作的其他改动。
- 2026-12-07｜新增｜.agents/features/2026-12-05_等待用户处理低频检查/report-01.md｜交付报告：核对、补测、命令结果与未覆盖项。
- 2026-12-07｜修改｜.agents/features/2026-12-05_等待用户处理低频检查/log.md｜记录 S1/S2 组件验证结果、影响文件与剩余预览。
- 2026-12-07｜新增｜.agents/features/2026-12-05_等待用户处理低频检查/guide_prompt.md｜组件测试与后续真实宿主预览的交接指南。
- 2026-12-07｜修改｜.agents/features/2026-12-05_等待用户处理低频检查/log.md｜记录已确认的验收安排。
- 2026-12-06｜新增｜.agents/features/2026-12-05_等待用户处理低频检查/log.md｜拆出的单一场景记录。
- 2026-12-06｜无代码变更｜frontend/src/features/storage/useStorageLifecycle.ts｜仅记录现状。
- 2026-12-07｜修改｜.agents/features/completed/refactor/2026-12-05_等待用户处理低频检查/log.md、guide_prompt.md、report-01.md｜记录归档决定与复核结果，更新跨 Feature 链接。
- 2026-12-07｜移动｜.agents/features/2026-12-05_等待用户处理低频检查/ → .agents/features/completed/refactor/2026-12-05_等待用户处理低频检查/｜按用户要求归档；前述活动路径为历史记录。

## 关键变化
- 2026-12-07：按复核要求重写显式刷新计时用例：在等待态原周期 4000ms 处刷新，断言立即查询、旧周期 10 秒时点不触发（推进到刷新后 9000ms 仍为 3 次请求）、新周期在刷新后 10 秒触发（再推进 1010ms 增至 4 次）。用例改名并重新运行 `StorageLifecycle.test.ts` → 18 passed；未改业务源码。
- 2026-12-07：按交接指南核对实现并补齐组件测试；`StorageLifecycle.test.ts` 18 passed、`SidebarNavigation.test.ts` 19 passed、相关存储面板用例 33 passed，`pnpm -C frontend typecheck`、`pnpm -C frontend lint` 与 `uv run pytest tests/packaging/test_document_navigation.py -q`（4 passed）通过。未发现实现缺陷，未改业务源码与构建产物。真实宿主与用户预览未执行，按计划与「存储界面状态与通知的用户预览验收」合并。
- 2026-12-07：用户确认先核对并补齐等待态组件测试，真实宿主界面预览与关联 Feature 合并安排；测试及预览尚未执行。
- 2026-12-06：由归档 Feature `2026-12-05-06-frontend-architecture` 的 R3 拆出。判定未验证：实现存在，用例未运行，真实宿主未预览。
- 2026-12-07：按用户要求直接归档，真实宿主预览保留为未执行。当前工作树重跑 `pnpm -C frontend exec vitest run tests/components/StorageLifecycle.test.ts tests/components/SidebarNavigation.test.ts` → 2 个文件、34 项通过。独立只读审查对照 55608b0 与 2ca36b6 的相关变更及当前 HEAD 09a3d59，核实 S1/S2 及其覆盖，未发现本范围内的待修缺陷。10 秒节奏适用于成功返回等待态的状态查询，网络失败沿用通用重连节奏。
