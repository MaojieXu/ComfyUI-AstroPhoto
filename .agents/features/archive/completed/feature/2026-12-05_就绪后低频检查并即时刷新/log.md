# 就绪后低频检查并即时刷新

## 当前状态
- 状态：已完成，2026-12-07 归档到 `.agents/features/archive/completed/feature/`。
- 目标：数据目录就绪后把生命周期检查降到低频，页面重新显示或用户操作时立即刷新。
- 成果：`useStorageLifecycle.ts` 按 phase 选择间隔（`READY_MS = 10000`），`visibilitychange`/`pagehide`/`pageshow` 暂停并立即查询；侧栏刷新在 ready 时也立即查询生命周期，并保留素材、节点和通用状态刷新。
- 剩余工作：真实宿主请求计数与用户界面预览尚待完成；2026-12-07 收尾时宿主开库接口返回 HTTP 500，无法进入 ready，待相关并行存储问题处理后复验。多标签页并发未验证，见 S1/S2 与 [report-01.md](report-01.md)。
- 待决定：无。

## 当前需求
- R1：就绪后降低检查频率（已确认，2026-12-05 体验决定 R2）。
- R2：页面重新显示时立即刷新（已确认，同上）。
- R3：可见时的低频检查 + 显式刷新共同覆盖关闭、恢复与其他页面完成的通知，不能长期漏掉（已确认，同上）。
- R4：轮询节奏变化不得破坏侧栏请求序列断言（历史约束，2026-12-05 风险记录）。
- R5：点击侧栏刷新时，即使当前为 ready，也立即查询数据目录生命周期；保留既有素材、节点和通用状态刷新（2026-12-07 用户确认）。

## 方案与决策
- 间隔表：`opening`/`not_open`/`closing`/`relocating`/`resetting` 用 1 秒，`waiting_retry` 用 5 秒，`waiting_user` 与 `ready` 用 10 秒（历史决策，2026-12-05 实施结果）。
- 先重构后改节奏：结构重构期间保留 1 秒行为，调度改动单独进行，避免同时改结构与节奏（历史决策）。
- 立即刷新触发面：可见性变化、用户显式操作；不额外引入「依赖侧栏生命周期」的隐式动作。
- 2026-12-07 实施：侧栏刷新统一先调用现有控制器 `storageLifecycle.refresh(true)`，仅在刷新前 phase 为 `ready` 时追加节点、素材、设置 token 与 `/status` 刷新。复用同一控制器，没有新增轮询或第二套状态所有者；`refresh(true)` 的非 ready 分支仍可按需发起开库请求。
- 未新增文档契约：`docs/modules/storage.md` 与 `docs/modules/frontend.md` 已写明「重新显示或用户操作时立即刷新」。

## 验收场景

### S1：ready 下的低频与立即刷新（关联 R1、R2、R5）
- 前置条件：生命周期为 `ready`，宿主已打开侧栏。
- 操作与输入：保持页面可见观察一段时间；切换标签页离开后返回；点击面板上的刷新。
- 预期结果：可见时按 10 秒节奏查询；返回页面立即发起一次查询；ready 时侧栏显式刷新立即查询生命周期，并保留原有刷新行为。
- 当前验证：已通过组件测试（Chromium + Playwright browser mode，模拟宿主 API）。
  - `StorageLifecycle.test.ts`「ready uses low-frequency checks and refreshes immediately after page restore」：9999 ms 内不查询、10000 ms 查询一次；`pagehide` 后 30 秒不查询，`pageshow` 立即查询。
  - `SidebarNavigation.test.ts`「refresh checks the lifecycle immediately when ready and keeps the other refreshes」：先等待 ready 渲染，点击侧栏刷新后生命周期、`/astrophoto/v1/status`、`/object_info` 与素材库请求均增加，并显示其他页面带来的新通知。
- 未覆盖项：真实宿主的实际请求计数与时间轴；用户界面预览由用户执行。

### S2：不漏状态变化（关联 R3）
- 前置条件：`ready` 期间另有页面完成关闭或恢复。
- 操作与输入：完成变化后回到本页面并等待一个检查周期。
- 预期结果：下一次可见检查反映新状态；通知按各自规则出现，不被低频窗口长期掩盖。
- 当前验证：已通过组件测试。
  - `StorageLifecycle.test.ts`「a ready periodic check shows state and notice changes made by another page」：ready 下第 10 秒检查发现 `waiting_user` 与新通知，界面状态更新且只弹出一次通知。
  - `SidebarNavigation.test.ts`「settings storage reuses the sidebar lifecycle poll and shares its state」：ready 周期检查发现外部状态变化后资产面板与设置面板同步反映。
- 未覆盖项：多标签页真实并发；`pagehide` 后未 `pageshow` 的恢复路径。

## 影响文件
- 2026-12-06｜新增｜.agents/features/2026-12-05_就绪后低频检查并即时刷新/log.md｜拆出的单一场景记录。
- 2026-12-06｜无代码变更｜frontend/src/features/storage/useStorageLifecycle.ts｜仅记录现状。
- 2026-12-07｜修改｜.agents/features/2026-12-05_就绪后低频检查并即时刷新/log.md｜记录用户决定与验收要求。
- 2026-12-07｜新增｜.agents/features/2026-12-05_就绪后低频检查并即时刷新/guide_prompt.md｜交接实现、测试与归档。
- 2026-12-07｜修改｜frontend/src/features/sidebar/Sidebar.tsx｜ready 时侧栏刷新也立即查询生命周期，并保留节点、素材、设置与状态刷新。
- 2026-12-07｜修改｜frontend/tests/components/SidebarNavigation.test.ts｜新增 ready 侧栏刷新行为用例。
- 2026-12-07｜修改｜frontend/tests/components/StorageLifecycle.test.ts｜新增 ready 周期检查反映其他页面状态与通知的用例。
- 2026-12-07｜新增｜.agents/features/2026-12-05_就绪后低频检查并即时刷新/report-01.md｜本轮交付报告。
- 2026-12-07｜移动｜.agents/features/2026-12-05_就绪后低频检查并即时刷新/ → .agents/features/archive/completed/feature/2026-12-05_就绪后低频检查并即时刷新/｜验收完成后归档。

## 关键变化
- 2026-12-06：由归档 Feature `2026-12-05-06-frontend-architecture` 的 R2 拆出。判定未验证：实现存在，用例未运行，真实宿主未预览。
- 2026-12-07：用户确认侧栏刷新时立即检查数据目录状态；`Sidebar.tsx` ready 分支原本跳过生命周期查询，本轮修正并补测试。
- 2026-12-07：30 项相关组件测试通过（`SidebarNavigation.test.ts` 18、`StorageLifecycle.test.ts` 12），全量 36 个组件测试文件 330 项通过；typecheck、lint 通过，watch 构建产物 `js/main.js`/`js/assets/main.css` 于 18:38 成功更新。真实宿主请求计数与用户预览未执行。
- 2026-12-07：验收完成，按用户授权归档到 `archive/completed/feature/`。名称级历史引用保留在 `2026-12-06_历史归档与项目文档重建调研` 的盘点报告中（当时的 active 状态快照，未修改他人在办文件）。
- 2026-12-07：Codex 收尾时独立复跑 `pnpm -C frontend exec vitest run tests/components/SidebarNavigation.test.ts tests/components/StorageLifecycle.test.ts`，2 个文件、30 个测试通过。启动 8188 开发宿主后 `/storage/open` 返回 HTTP 500，未能进入 ready，因此真实宿主刷新及用户预览未通过、未执行；当前 `data_root.py` 存在对未见定义的 `_verify_link` 的调用，是否为本次 500 的直接原因尚未确认。未清空或重建数据根。
