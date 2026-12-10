# 侧栏保留开库错误详情

## 当前状态
- 状态：已归档 / 已完成（refactor，2026-12-07；静态核对与组件用例通过，真实宿主用户预览由跨功能 Feature 承接）。
- 目标：开库失败时通过宿主通知打开错误详情对话框；不在侧栏增加重新打开错误详情的入口。
- 进度：核对确认实现与修订后的 R2 一致，无需代码变更；修正 `docs/modules/storage.md` 与新决定冲突的表述；补充诊断编号断言并让未知名称用例可单独运行。详见 [report-01.md](report-01.md)。
- 剩余工作：本 Feature 无剩余工作。真实宿主界面验收由 [存储界面状态与通知的用户预览验收](../../research/2026-12-09_前后端总体验收/sources/2026-12-05_存储界面状态与通知的用户预览验收/log.md) 承接。
- 待决定：无本 Feature 入口位置的待决定事项。

## 当前需求
- R1：开库失败时弹出一次宿主通知，去重与常驻规则见 `.agents/features/completed/bugfix/2026-12-05_开库失败只通知一次`（已确认，2026-12-05 R1）。
- R2：错误详情通过失败通知的对话框查看；侧栏不新增重开错误详情的入口。用户关闭通知后不能从侧栏重新打开该详情（2026-12-07 用户确认，取代原侧栏保留详情要求）。既有设置页重建操作不因本决定被移除。
- R3：真实宿主界面由用户预览验收（已确认的验收边界）；本 Feature 不新增可见界面，范围转由跨功能预览 Feature 承担。

## 方案与决策
- 现状事实：`frontend/src/features/sidebar/Sidebar.tsx` 资产标签在未就绪时只渲染 `storageLifecycle.assetsUnavailable` 文案，顶部刷新按钮只重新查询并触发开库；`frontend/src/features/sidebar/SettingsPage.tsx` 的存储模块挂载兼容性段、生命周期面板与就绪后的存储页，没有错误详情段。
- 详情承载点：`useStorageLifecycle.ts` 的失败通知主操作经 `showDetails` 打开宿主对话框，展示原因、错误码、短消息、诊断编号、数据根与备份信息；重建/继续重建（必要时改选备份）在带恢复动作的通知中提供，「选择原数据库」仅在 `waiting_user` 且后端 `database_recovery_available` 为真时提供。
- 与相邻场景差异：恢复入口的**位置**另见 `../../../../2026-12-05_数据库恢复入口位置/log.md`；本场景关注侧栏是否还承载详情。
- 核对结论（2026-12-07）：实现与新决定一致，无代码变更；长期文档只需修正 `docs/modules/storage.md` 中「错误详情和恢复入口保留在侧栏」一句，`docs/modules/frontend.md` 的描述已一致。

## 验收场景

### S1：等待用户处理时通过通知查看详情（关联 R2）
- 前置条件：后端返回 `waiting_user` 且带错误码与诊断。
- 操作与输入：点击开库失败通知的详情入口并核对错误信息；关闭通知后检查侧栏。
- 预期结果：对话框显示可用的错误原因和诊断信息，符合条件时提供相应恢复操作；侧栏不提供重新打开该详情的入口。
- 当前验证：静态核对通过，组件用例通过。`Sidebar.tsx` 不引用生命周期错误字段或详情对话框；`SidebarNavigation.test.ts` 断言失败开库与 `waiting_user` 时页面不出现错误码、素材标签只显示不可用文案；`StorageLifecycle.test.ts` 覆盖对话框原因、诊断编号、恢复入口条件与未知名称逐行展示。未知顶层条目的对话框展示已由已归档 Feature 的用户真实宿主预览确认，只覆盖该场景。
- 未覆盖项：其他错误与恢复条件、关闭通知后的真实宿主观察、窄侧栏下对话框可读性；真实宿主界面验收见跨功能预览 Feature。

### S2：通知仍提供详情（关联 R1）
- 前置条件：开库失败通知已出现。
- 操作与输入：点击通知的主操作。
- 预期结果：打开宿主详情对话框，展示错误码、诊断与可执行恢复动作。
- 当前验证：通过（组件用例，模拟宿主 toast/dialog）。`StorageLifecycle.test.ts` 11 passed，覆盖「查看恢复选项」打开对话框、不可恢复时不出现「选择原数据库」、可恢复时提交 `source_path`、`TARGET_NOT_EMPTY` 名称取最新值、`Diagnostic ID` 展示。`docs/modules/storage.md` 已按新决定更新。
- 未覆盖项：窄侧栏下的可读性、真实后端的错误与恢复状态序列。

## 影响文件
- 2026-12-06｜新增｜.agents/features/2026-12-05_侧栏保留开库错误详情/log.md｜拆出的单一场景记录。
- 2026-12-06｜无代码变更｜frontend/src/features/sidebar/Sidebar.tsx、frontend/src/features/sidebar/SettingsPage.tsx｜仅登记缺口。
- 2026-12-07｜修改｜.agents/features/2026-12-05_侧栏保留开库错误详情/log.md｜记录用户选择与修订验收。
- 2026-12-07｜新增｜.agents/features/2026-12-05_侧栏保留开库错误详情/guide_prompt.md｜交接核对、补验和归档任务。
- 2026-12-07｜修改｜docs/modules/storage.md｜修正与新决定冲突的表述：详情、诊断编号与符合条件的恢复入口从失败通知对话框打开，侧栏不提供重开入口，设置页保留主动重建入口。
- 2026-12-07｜修改｜frontend/tests/components/StorageLifecycle.test.ts｜未知名称用例补充 `Diagnostic ID` 断言，并改用文件内 `flushRequest()` 使该用例可单独运行。
- 2026-12-07｜新增｜.agents/features/2026-12-05_侧栏保留开库错误详情/report-01.md｜交付报告：核对证据、命令结果、未覆盖项与风险。
- 2026-12-07｜移动｜.agents/features/2026-12-05_侧栏保留开库错误详情 → .agents/features/completed/refactor/2026-12-05_侧栏保留开库错误详情｜按 feature-lifespan 归档，工作性质记为 refactor；无附件搬迁。
- 2026-12-07｜修改｜.agents/features/completed/refactor/2026-12-05_侧栏保留开库错误详情/log.md、report-01.md｜归档后按新位置修正指向活动 Feature 的相对链接。

## 关键变化
- 2026-12-06：由归档 Feature `2026-12-05-06-frontend-architecture` 的 R1 第二条拆出。判定失败：需求明确要求侧栏保留详情，当前实现与两份长期文档都只在通知对话框提供，属实现未达标而非未验证。
- 2026-12-07：用户选择错误详情只通过通知对话框查看，关闭通知后不从侧栏重新打开；原侧栏保留详情的要求被替代。
- 2026-12-07：核对实现、测试与文档。实现与新决定一致，无代码变更；`docs/modules/storage.md` 的侧栏保留详情表述已修正；补充诊断编号断言并修正未知名称用例的假定时器前置。组件用例 61 passed / 6 files，typecheck 与 lint 通过，文档导航 4 passed。真实宿主用户预览未在本 Feature 执行，未标为已验收。
- 2026-12-07：归档至 `archive/completed/refactor/`。无路径型入链需要改写；其他活动 Feature 中以名称提及本场景的文本保留原样。
