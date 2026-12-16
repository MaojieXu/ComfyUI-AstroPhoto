# 就绪后低频检查与即时刷新：交付报告 01

## 任务范围

按 [guide_prompt.md](guide_prompt.md) 落实 R5：数据目录 ready 时点击侧栏刷新应立即可靠地查询生命周期，同时保留既有素材、节点、设置与通用状态刷新。核对 R1/R2/R3 的现有实现与测试，补齐有意义的组件测试，运行相关前端检查，并记录验证范围。

不包含：后端改动、文档契约改动、真实宿主请求计数、用户界面预览。

## 实际完成内容

- `frontend/src/features/sidebar/Sidebar.tsx`：侧栏刷新按钮改为先调用现有控制器 `storageLifecycle.refresh(true)`；仅当刷新前 phase 为 `ready` 时继续执行 `refreshNodes`、`assetsPanel.refresh`、`settingsRefresh += 1`、`refreshStatus`。非 ready 分支行为不变，仍由 `refresh(true)` 在 `not_open`/`waiting_retry`/`waiting_user` 时按既有规则发起开库。
- `frontend/tests/components/SidebarNavigation.test.ts`：新增「refresh checks the lifecycle immediately when ready and keeps the other refreshes」。
- `frontend/tests/components/StorageLifecycle.test.ts`：新增「a ready periodic check shows state and notice changes made by another page」。
- 更新 `log.md`；未修改 `docs/`，因为 `docs/modules/storage.md` 与 `docs/modules/frontend.md` 已写明就绪/等待用户低频、隐藏暂停、重新显示或用户操作立即刷新。

## 关键发现与证据

- 修正前的 ready 分支只有 `refreshNodes`/`assetsPanel.refresh`/`settingsRefresh`/`refreshStatus`，不查询生命周期；静态阅读 `Sidebar.tsx` 刷新按钮确认了 R5 缺口。修正后该分支统一先查询生命周期。
- 复用唯一控制器 `useStorageLifecycle`，没有新增轮询、重复刷新入口或跨组件状态所有者。
- 已有时序实现满足 R1/R2：`READY_MS = 10000`、`visibilitychange`/`pagehide` 暂停、`pageshow`/重新可见立即 `poll()`。
- 测试编写期间发现的行为：ready 尚未首次解析完成时点击刷新，会走非 ready 分支（不刷新素材/节点/状态），只发起生命周期查询。该路径符合「未就绪时仅处理生命周期」的既有设计，未改动；用例先等待 ready 渲染再断言刷新，避免把时序差异当成缺陷。

## 验证方式与结果

执行环境：本地仓库 `frontend` 的 Vitest browser mode（Chromium + Playwright headless），宿主边界为 `frontend/tests/host.ts` 模拟。

- `pnpm -C frontend exec vitest run tests/components/StorageLifecycle.test.ts`：12 passed。
- `pnpm -C frontend exec vitest run tests/components/SidebarNavigation.test.ts`：18 passed。
- `pnpm -C frontend exec vitest run tests/components`：36 个文件、330 项全部通过。
- `pnpm -C frontend typecheck`：通过。
- `pnpm -C frontend lint`：通过（无警告）。
- watch 构建：复用工作区已有 `pnpm -C frontend watch` 进程；源码保存后 `js/main.js`、`js/assets/main.css` 于 2026-12-07 18:38 更新，构建成功。

验收场景映射：

- S1：ready 下 10 秒间隔与 `pageshow` 立即查询由既有用例覆盖；ready 侧栏刷新立即查询生命周期且保留状态/节点/素材刷新由新增 `SidebarNavigation` 用例覆盖，并同时验证其他页面带来的新通知被即时反映。
- S2：ready 周期检查发现 `waiting_user` 与新通知由新增 `StorageLifecycle` 用例覆盖；设置页与资产页共享同一控制器反映外部状态变化由既有用例覆盖。

## 未覆盖范围

- 真实宿主请求计数与时间轴未执行；上述结论均为模拟宿主证据，不等同真实宿主验证。
- 多标签页真实并发、`pagehide` 后未 `pageshow` 的恢复路径未覆盖。
- 用户界面预览未执行，按项目规则由用户自行预览；本次无界面方案变化。
- 工作区存在其他 Agent 的并行修改（Siril、存储、文档等大量未暂存文件），本任务未触碰、未回退；本报告仅对上述文件负责。
- `.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/` 下的 `report-05-frontend.md`、`report-05-build-frontend-b.md` 以名称记录了本 Feature 当时的 `active-未验证` 状态。它们是历史盘点快照、非链接，且该 Feature 仍为他人活动工作区，未修改；归档后如需按最新状态刷新盘点，应由该 Feature 的负责人处理。

## 风险与后续建议

- 风险低：改动仅影响侧栏刷新分支，复用现有控制器；非 ready 刷新路径未变，组件测试全量通过。
- 建议用户在真实宿主中观察一次：ready 下点刷新后侧栏状态即时更新；另一标签页完成关闭/恢复后，回到本页 10 秒内看到通知。
- 若后续需要真实证据，可在开发宿主执行请求计数并记录到新的 Feature 或本轮补充任务。
