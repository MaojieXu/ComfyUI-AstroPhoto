# 存储生命周期单一所有者

## 当前状态
- 状态：completed（2026-12-07 归档到 `archive/completed/refactor/`）。
- 目标：存储生命周期状态、调度、通知与恢复动作由 `features/storage/useStorageLifecycle` 独占；`Sidebar` 只消费 `phase`；设置页挂载生命周期面板。
- 进度：composable、`StorageLifecyclePanel.vue` 与 `Sidebar` 消费 `phase` 为既有实现；2026-12-07 补齐共享状态与单次轮询的组件测试并通过组件级验收。
- 剩余工作：无阻塞项。交付报告记录一项待产品决定的后续清理（数据根整体搬迁状态仍存在于前后端但没有可达入口）。
- 待决定：是否移除不可达的数据根搬迁状态处理，证据与影响见 [report-01.md](report-01.md)。
- 交付报告：[report-01.md](report-01.md)；交接指南：[guide_prompt.md](guide_prompt.md)。

## 当前需求
- R1：生命周期状态与调度只有一个所有者，侧栏只消费（已确认，2026-12-05 结构重构职责决定）。
- R2：开库、恢复、重建动作与通知由该所有者协调，业务页面不自行轮询生命周期。数据根固定于用户目录，原整库搬迁入口已移除。
- R3：侧栏请求顺序与既有行为（先查生命周期、需要时开库、`ready` 后加载业务）不变（已确认，属行为保护项）。该分支已拆至 `2026-12-05_开库顺序与业务加载`。

## 方案与决策
- 抽出 composable 而非全局 store：不需要跨模块订阅，组件组合式函数足够（历史决策，与「不引入 Pinia」一致）。
- UI 分离：`StorageLifecyclePanel.vue` 从 `Sidebar` 移出开库/通知/恢复界面，`Sidebar` 只渲染容器（历史决策）。
- 设置页自持 status/storage 资源，通过 refreshToken 与侧栏同步，不再由侧栏统一持有（历史决策）。
- 组件测试载体：在 `SidebarNavigation.test.ts` 挂真实侧栏并用假定时器统计 `storage/lifecycle` 请求，而不是用假控制器单独挂设置页（2026-12-07 决定）。只有真实侧栏能证明控制器被创建一次并传入设置页，请求计数可直接排除第二套轮询。
- 结构事实（2026-12-07 核对）：`useStorageLifecycle` 只在 `Sidebar.tsx` 调用，`SettingsPage` 通过 prop 接收控制器，`StorageLifecyclePanel` 与 `Sidebar` 同处一个 Vue 根。真实宿主不存在两处独立挂载，原「真实宿主两处同时挂载的请求计数」缺口不再适用。
- 生命周期模块级去重状态（失败通知、重建成功通知、通知确认、恢复回调）仍在 `useStorageLifecycle.ts` 模块作用域，单所有者下行为正确；若将来新增挂载点需改为控制器内状态。

## 验收场景

### S1：状态单一所有者（关联 R1、R2）
- 前置条件：打开侧栏并进入设置→存储。
- 操作与输入：观察生命周期请求与状态变化；在设置页触发重建或恢复。
- 预期结果：侧栏与设置页面板共享生命周期控制器及 `phase`，进入设置页不新增第二个生命周期轮询；按现有节奏正常轮询，重建或恢复动作由同一控制器协调。
- 当前验证：通过（组件级，2026-12-07）。新增用例 `settings storage reuses the sidebar lifecycle poll and shares its state`：`ready` 挂载后只有 1 次生命周期请求；进入设置→存储后仍为 1 次；推进 9999ms 不变、10000ms 变为 2 次（单套 10s 节奏）；相位切到 `waiting_user` 后同一控制器同时驱动设置页面板与侧栏资产文案，请求数 3；卸载后推进 30s 请求数仍为 3。恢复与重建的控制器协调由既有用例覆盖：失败恢复对话框、数据库恢复、重建确认与进度、通知去重。
- 验证方式与环境：`pnpm -C frontend exec vitest run tests/components`（Vitest 5.1.1 浏览器模式、Chromium/Playwright、仅 mock 宿主边界），36 个文件 321 个用例全部通过；`pnpm -C frontend typecheck`、`pnpm -C frontend lint` 通过。
- 未覆盖项：真实宿主请求计数未单独采集（结构证据表明不存在第二处挂载）；未做用户界面预览，本次无可见界面变更。

## 影响文件
- 2026-12-06｜新增｜.agents/features/2026-12-05_存储生命周期单一所有者/log.md｜拆出的单一场景记录。
- 2026-12-06｜无代码变更｜frontend/src/features/storage/useStorageLifecycle.ts、frontend/src/features/storage/StorageLifecyclePanel.vue、frontend/src/features/sidebar/Sidebar.tsx、frontend/src/features/sidebar/SettingsPage.tsx｜仅记录现状。
- 2026-12-07｜拆分｜.agents/features/2026-12-05_开库顺序与业务加载/log.md｜原 S2（开库顺序与业务加载）迁出为独立场景。
- 2026-12-07｜修改｜.agents/features/2026-12-05_存储生命周期单一所有者/log.md｜记录组件测试决定并更新旧搬迁描述。
- 2026-12-07｜新增｜.agents/features/2026-12-05_存储生命周期单一所有者/guide_prompt.md｜交接组件测试、报告与归档。
- 2026-12-07｜修改｜frontend/tests/components/SidebarNavigation.test.ts｜新增共享生命周期与单次轮询用例；测试内 `lifecycle` 相位类型放宽以覆盖 `waiting_user`。
- 2026-12-07｜新增｜.agents/features/2026-12-05_存储生命周期单一所有者/report-01.md｜组件测试交付报告与待决定证据。
- 2026-12-07｜修改｜.agents/features/2026-12-05_存储生命周期单一所有者/guide_prompt.md｜归档后修正跨 Feature 链接。
- 2026-12-07｜移动｜.agents/features/2026-12-05_存储生命周期单一所有者/ → .agents/features/archive/completed/refactor/2026-12-05_存储生命周期单一所有者/｜完成归档。

## 关键变化
- 2026-12-06：由归档 Feature `2026-12-05-06-frontend-architecture` 的结构重构目标拆出。判定未验证：实现存在，用例未运行。
- 2026-12-07：第七阶段场景粒度复查，S2（开库顺序与业务加载）迁出为 `2026-12-05_开库顺序与业务加载`；本条保留状态与调度的单一所有者，验证状态保持未执行。
- 2026-12-07：用户确认核对并补齐侧栏与设置页共享状态、不重复轮询的组件测试；旧整库搬迁动作按数据目录主线移除。
- 2026-12-07：S1 组件级验收通过；新增用例证明侧栏只创建一套控制器、进入存储设置不新增轮询、按单套 10s 节奏推进、卸载后停止。
- 2026-12-07：记录结构事实（`SettingsPage` 是 `Sidebar` 子组件，`useStorageLifecycle` 仅由 `Sidebar.tsx` 调用），原「真实宿主两处同时挂载」缺口不再适用；真实宿主请求计数未单独采集。
- 2026-12-07：发现数据根整体搬迁状态在前后端仍存在但没有可达 HTTP 入口（后端 `StorageLifecycle.relocate` 仅由后端测试直接调用），按用户确认的只核对范围记为待产品决定事项，未修改行为。
- 2026-12-07：用户确认的组件测试任务完成，Feature 归档为 completed/refactor。
