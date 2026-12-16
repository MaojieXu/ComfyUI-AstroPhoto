# 存储界面状态与通知的用户预览验收

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：活动 / 需用户界面验收（feature，2026-12-06 建档）。
- 目标：真实宿主（8188）里，用户在侧栏与「设置 → 存储」看到的状态、步骤、错误、诊断对话框、通知与恢复入口符合需求；面板关闭不影响后台开库，断线后状态可恢复。
- 进度：开库步骤已接入侧栏底部任务进度区（`frontend/src/features/tasks/TaskPanel.vue` 的 `lifecycle-opening` 项），词条与任务区风格复用现有 `storageLifecycle.<step>`；组件测试与侧栏集成测试通过，交付报告见 [report-01.md](report-01.md)。此前静态核对：`frontend/src/features/storage/useStorageLifecycle.ts` 独占生命周期查询、重试节奏、恢复动作与通知；`StorageLifecyclePanel.vue` 渲染重建/恢复界面与完成态；`frontend/src/api/status.ts` 提供状态与通知接口。
- 剩余工作：由用户在真实宿主预览 R1–R6，重点是开库步骤（需宿主重启后首次打开面板）、创建/恢复通知、恢复入口、面板关闭与断线重连。整库搬迁已不属于目标能力。
- 待决定：无本次开库步骤展示位置的待决定事项；开库步骤预览前是否重启 8188 宿主待用户确认（当前宿主存储已就绪且被并行工作使用）。

## 当前需求
- R1：存储状态、当前步骤与错误在界面可见，等待用户处理与自动重试可区分（已确认，2026-12-05 数据目录需求 R2 与体验决定）。
- R2：创建、设置恢复等通知在界面可见，并可确认（已确认，同上）。
- R3：需要恢复时给出恢复入口，且只在适用场景显示（已确认，2026-12-05 体验决定 R8）。
- R4：面板关闭不影响后台开库与重试；重新打开或断线重连后状态可恢复（已确认，同上 R2）。
- R5：真实宿主界面由用户预览确认，测试与静态阅读不等价（已确认，2026-12-05 需求 R3 与测试约定）。
- R6：开库过程中在 AstroPhoto 扩展自带的侧栏底部任务进度区显示具体步骤，例如“正在准备数据库”（2026-12-07 用户确认）；复用现有步骤和任务区，不虚构百分比。

## 方案与决策
- 生命周期状态、调度、通知与恢复动作集中在 `useStorageLifecycle`，侧栏只消费阶段，设置页挂载生命周期面板（`frontend/src/features/storage/useStorageLifecycle.ts:45`、`154-163`）。
- 轮询节奏按阶段区分；当前实现仍有 `relocating` 分支，但用户已决定不支持整库搬迁，此分支不作为本次产品验收目标。
- 通知经宿主单一出口发布并支持撤销，已展示 ID 在本次会话内去重（`useStorageLifecycle.ts:154-163`）。
- 该条与既有「数据目录搬迁前端界面」「数据库恢复入口位置」「侧栏保留开库错误详情」按功能拆分，本条只保留跨这些功能的整体预览验收，不重复其内部取舍。

## 验收场景
### S1：存储状态与通知在真实宿主按需求显示（关联 R1–R3）
- 前置条件：真实宿主 8188 已加载扩展，数据根为空或处于等待用户处理状态。
- 操作与输入：打开面板触发开库，观察状态/步骤/错误；制造设置缺失触发 `settings_restored` 通知；在等待用户处理时查看恢复入口。
- 预期结果：状态与步骤与后端一致；错误详情与诊断可打开；通知列出被重置项并可确认；恢复入口只在适用场景出现。
- 当前验证：未执行。本条要求真实宿主界面预览，本轮只做静态阅读；后端侧由 `uv run pytest -q tests/backend/test_storage_notices_recovery.py` 等用例证明数据面，不等价于界面验收。
- 未覆盖项：全部界面表现；前端组件测试为模拟宿主。

### S2：面板关闭与断线后状态恢复（关联 R4）
- 前置条件：开库进行中或等待重试。
- 操作与输入：关闭面板再打开；断开宿主连接后恢复。
- 预期结果：后台尝试不受影响，重开后显示当前阶段，断线期间不误报成功或失败。
- 当前验证：未执行（同上）。
- 未覆盖项：轮询停止/恢复时序的真实浏览器行为。

### S3：开库步骤出现在任务进度区（关联 R6）
- 前置条件：打开 AstroPhoto 侧栏，生命周期进入 `opening` 并报告当前步骤。
- 操作与输入：查看侧栏底部任务进度区，后端依次报告检查目录、准备配置、数据库、存储及完成初始化等步骤。
- 预期结果：任务区展示当前实际步骤；开库完成后正确反映结束状态，不以虚构比例表示进度；保持既有任务、错误通知及恢复流程。
- 当前验证：已实现。`pnpm exec vitest run tests/components/TaskPanel.test.ts`（开库各步骤与变化、未报告步骤时的通用状态、ready/失败后结束、重建任务不回归、期间不请求业务接口）与 `tests/components/SidebarNavigation.test.ts`（侧栏在开库阶段显示步骤且无业务请求）通过；`pnpm -C frontend typecheck`、`pnpm -C frontend lint` 通过。真实宿主用户预览未执行：8188 宿主当前 `ready`，需重启宿主后在首次打开面板的约 1 秒内观察，未预览不得视为通过。
- 未覆盖项：真实宿主下的实际步骤切换节奏与视觉效果；开库失败时任务区项结束后的表现（错误由既有通知与设置页承载）。

## 影响文件
- 2026-12-06｜新增｜.agents/features/paused/research/2026-12-05_存储界面状态与通知的用户预览验收/log.md｜单一场景活动记录。
- 2026-12-07｜修改｜.agents/features/paused/research/2026-12-05_存储界面状态与通知的用户预览验收/log.md｜记录开库步骤和显示位置。
- 2026-12-07｜新增｜.agents/features/paused/research/2026-12-05_存储界面状态与通知的用户预览验收/guide_prompt.md｜交接实现、测试及用户预览。
- 2026-12-07｜修改｜frontend/src/features/tasks/TaskPanel.vue｜`lifecycleTasks` 新增 `opening` 项（步骤取自 `lifecycle.step`，无步骤时用通用开库文案），补 `hasMore` 避免无可用操作时渲染空的「更多」菜单。
- 2026-12-07｜修改｜frontend/src/i18n/locales/zh/sidebar.json｜新增 `taskPanel.opening`。
- 2026-12-07｜修改｜frontend/src/i18n/locales/en/sidebar.json｜新增 `taskPanel.opening`。
- 2026-12-07｜修改｜frontend/tests/components/TaskPanel.test.ts｜新增开库步骤、无业务请求、ready/失败结束与重建任务不回归用例。
- 2026-12-07｜修改｜frontend/tests/components/SidebarNavigation.test.ts｜新增侧栏在 `opening` 期间的步骤可见且无业务请求用例；同文件含并行工作的其他改动。
- 2026-12-07｜修改｜docs/modules/frontend.md｜任务入口约定补充开库步骤、通用状态与不显示虚构百分比。
- 2026-12-07｜修改｜docs/modules/storage.md｜侧栏任务区补充开库步骤与结束时消失。
- 2026-12-07｜修改｜js/main.js｜监听构建产物，含本次任务区与词条改动。
- 2026-12-07｜新增｜.agents/features/paused/research/2026-12-05_存储界面状态与通知的用户预览验收/report-01.md｜本轮实现、验证与未覆盖项报告。
- 2026-12-07｜修改｜.agents/features/paused/research/2026-12-05_存储界面状态与通知的用户预览验收/log.md｜记录 Pi 只读独立复核结果与开库阻塞项。
- 2026-12-07｜新增｜.agents/features/paused/research/2026-12-05_存储界面状态与通知的用户预览验收/report-02.md｜另一 Agent 的独立复核：当前工作树的类型检查、任务区与侧栏组件测试、lint、词条与文档导航检查通过，并记录 8188 宿主 `/astrophoto/v1/status` 返回 500 `INTERNAL_STORAGE_ERROR` 导致预览不可准备。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-12-07：用户要求配置页移除版本兼容、诊断导出和主动重建区域，以及数据根路径展示；本项真实宿主用户预览仍待完成。
- 2026-12-06：由归档 Feature `2026-12-05-01-data-directory-optimization`（TEST 段「待用户确认」项）迁出。判为活动：需求已确认但真实宿主界面从未由用户预览确认。
- 2026-12-07：用户确认开库时显示具体步骤；先前未知顶层内容错误对话框已预览通过，但不代表所有状态均已验收。
- 2026-12-07：用户进一步明确步骤应放在扩展自带的任务进度区，取代之前提出的素材等待区域位置。
- 2026-12-07：开库步骤接入任务区并补组件/侧栏测试；`opening` 期间不启动 `GET /storage/operations` 跟踪，只消费 `storageLifecycle` 已有轮询。开库结束或失败后该任务项消失，错误沿用既有持久通知与设置页恢复入口，未在任务区新增第二套失败或重试界面。真实宿主预览待用户确认（需重启宿主）。
- 2026-12-07：同一工作区另有并行前端工作（`Sidebar.tsx`、`useStorageLifecycle.ts`、`SidebarNavigation.test.ts` 等在本次验证期间被其他 Agent 持续修改）；本轮只改任务区与相关词条、文档，未覆盖或回退其改动。
- 2026-12-07：报告 02（独立复核）：当前工作树 R6 实现与测试复核通过（typecheck、`TaskPanel.test.ts` 16 项、`SidebarNavigation.test.ts` 18 项、lint、词条与文档导航 6 项），构建产物与宿主投放一致。预览未准备：8188 宿主（PID 59932，18:45:18 启动）`GET /astrophoto/v1/status` 持续 500 `INTERNAL_STORAGE_ERROR`，同期 `astrophoto/storage/` 多个文件被并行重写并重启宿主，需后端改动负责人先恢复接口再预览。
- 2026-12-07：Pi 只读独立复核（未改源码、测试与文档）：`pnpm exec vitest run` 47 文件 / 396 用例通过，`pnpm typecheck`、`pnpm lint`、`uv run pytest tests/packaging/test_document_navigation.py`（4 项）通过；`js/main.js`（18:39:24）与宿主投放的 `main.js` SHA-256 一致（`0fe3b1f3…`）；`storageLifecycle` 五个步骤词条及 `taskPanel.opening` 中英文均存在；`TaskPanel.vue` 的 `lifecycle-opening` 只在 `opening` 阶段渲染、无进度条，`opening` 期间 `enabled` 仍为 false。阻塞与报告 02 一致：`astrophoto/storage/data_root.py:109` 调用已删除的 `_verify_link`，`DataRoots(root).active_root()` 抛 `AttributeError`，`uv run pytest tests/backend` 为 32 failed / 757 passed / 57 skipped / 5 errors；8188 宿主已加载该代码，真实开库预览需等并行存储重构修复后重跑。
