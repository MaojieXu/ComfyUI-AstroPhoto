# 开库失败详情入口：核对与验收交付报告 01

## 任务范围

按 [guide_prompt.md](guide_prompt.md) 核对开库失败详情入口的现行实现、测试与长期文档，确认用户 2026-12-07 的决定：详情与恢复入口只从失败通知的对话框查看，侧栏不新增重开入口，关闭通知后不能从侧栏重开；设置页保留主动重建入口。任务限定在 `2026-12-05_侧栏保留开库错误详情`，不修改并行 Feature 的代码。

## 实际完成内容

- 核对 `frontend/src/features/sidebar/Sidebar.tsx`：素材标签在生命周期未 `ready` 时只渲染 `storageLifecycle.assetsUnavailable` 文案；顶部刷新按钮在非 `ready` 时仅调用 `storageLifecycle.refresh(true)` 重新查询并触发开库，不打开详情或恢复动作。侧栏没有任何读取 `lifecycle.error` 或重新打开详情对话框的入口。
- 核对 `frontend/src/features/sidebar/SettingsPage.tsx`：存储模块只挂载兼容性段、`StorageLifecyclePanel` 和就绪后的 `StoragePage`，没有错误详情段；设置页不含重开通知对话框的路径。
- 核对 `frontend/src/features/storage/StorageLifecyclePanel.vue`：仅在 `canReset || phase === 'resetting'` 时渲染主动重建按钮，调用共享 `confirmReset`；面板不展示错误码、诊断编号或详情入口。
- 核对 `frontend/src/features/storage/useStorageLifecycle.ts` 与 `frontend/src/host/dialog.ts`：失败通知（`duration: Infinity`）的主操作按是否带恢复动作取「查看恢复选项」或「诊断详情」，点击后经 `showDetails` 打开宿主对话框；对话框行包含展示原因、错误码、短消息、`诊断编号`、数据根路径、`details.path`、备份位置与备份文件。重建/继续重建、改选备份只在通知带恢复动作时出现；「选择原数据库」只在 `waiting_user` 且后端 `details.database_recovery_available === true` 时出现，并由 `selectDatabase` 再次校验。`TARGET_NOT_EMPTY` 的未知名称在点击时读取当前生命周期错误，逐行追加，不受通知去重签名影响。
- 复用既有组件用例确认上述行为，并补两处小缺口：在 `frontend/tests/components/StorageLifecycle.test.ts` 的未知名称用例中断言对话框包含 `Diagnostic ID: entries-test`（诊断编号此前无用例覆盖）；该用例改为使用文件内已有的 `flushRequest()` 冲刷首次请求链，使其单独运行也能通过（此前依赖同文件前后用例的定时器状态）。
- 修正 `docs/modules/storage.md` 与新决定冲突的表述：原文「错误详情和恢复入口保留在侧栏」改为详情、诊断编号与符合条件的恢复入口从失败通知的对话框打开，关闭通知后侧栏不提供重新打开详情的入口，设置页保留主动重建入口。`docs/modules/frontend.md` 已描述「宿主通知提供诊断详情与恢复入口，设置页提供重建入口」，无冲突，未改。

## 关键发现

- 实现与修订后的 R2 一致，无需代码变更；原判定「实现未达标」是在旧需求下成立，用户改需求后不成立。
- 恢复入口按后端能力收窄，不是把所有错误都当作可恢复：无 `database_recovery_available` 时对话框不出现「选择原数据库」。既有用例 `failure recovery opens diagnostics and requires confirmation before rebuilding` 断言不可恢复时该按钮不存在；`waiting_user can select an original database when recovery is available` 断言存在并提交 `source_path`。
- 重建动作在 `waiting_retry`、`waiting_user` 失败通知中都会出现，与 `docs/modules/storage.md`「打开或重建失败时，宿主通知提供恢复选项」和设置页同一重建流程一致；后端 `astrophoto/storage/reset.py` 以空闲任务而非生命周期阶段拒绝重建，失败会继续以通知报告，不存在按阶段伪造的入口。
- 侧栏无重开入口是结构性事实：`Sidebar.tsx` 未引用生命周期错误字段或详情对话框。既有 `SidebarNavigation.test.ts` 的失败开库用例断言页面中不出现错误码 `RECOVERY_REQUIRED`；`settings storage reuses the sidebar lifecycle poll and shares its state` 断言 `waiting_user` 时设置页出现「Rebuild AstroPhoto data…」，同时素材标签仍只显示不可用文案。

## 验证方式与结果

前端命令在 `frontend/` 下执行，仓库命令在 AstroPhoto 根目录执行：

- `pnpm exec vitest run tests/components/StorageLifecycle.test.ts` → **11 passed**（模拟宿主 `fetchApi`、toast 与 dialog，非真实后端）。
- `pnpm exec vitest run tests/components/StorageLifecycle.test.ts -t "unrecognized names"` → **1 passed / 10 skipped**（修改前单独运行因首次请求链未冲刷而失败，失败位置在该用例的首次通知断言，与本 Feature 的详情内容无关；改为 `flushRequest()` 后通过）。
- `pnpm exec vitest run tests/components/StorageLifecycle.test.ts tests/components/StorageLifecyclePanel.test.ts tests/components/SidebarNavigation.test.ts tests/components/StorageSettings.test.ts` → **59 passed / 4 files**。
- `pnpm exec vitest run tests/components/StorageLifecycle.test.ts tests/components/StorageLifecyclePanel.test.ts tests/components/StorageSettings.test.ts tests/components/SidebarNavigation.test.ts tests/components/Notify.test.ts tests/components/IssueNoticeSharing.test.ts` → **61 passed / 6 files**。
- `pnpm -C frontend typecheck` → 通过，无输出。
- `pnpm -C frontend lint` → 通过，无输出。
- `uv run pytest tests/packaging/test_document_navigation.py -q` → **4 passed**（文档修正后、归档前后各执行）。

未运行构建：本次只改测试与文档，`frontend/src/` 与 `extension/` 无变更，构建产物无需更新。

## 未覆盖范围

- 真实宿主：本 Feature 未新增可见界面，未执行用户预览。已归档的 `2026-11-22_未知顶层内容的数据根被拒绝开库` 记录过用户在 8188 打开 `TARGET_NOT_EMPTY` 失败通知并逐行看到未知名称，只证明该场景；其他错误码、可恢复与不可恢复分支、关闭通知后侧栏的实际观察未在真实宿主复核。
- 真实后端状态序列：`waiting_user`/`waiting_retry` 的产生、`config_invalid`、`reset_interrupted`、`database_recovery_available` 由静态阅读 `astrophoto/storage/lifecycle.py`、`reset.py` 与既有契约确认，未在真实宿主重放。
- 窄侧栏下对话框可读性、键盘与焦点行为未验证。
- 跨功能的真实宿主界面验收由活动 Feature [存储界面状态与通知的用户预览验收](../../research/2026-12-09_前后端总体验收/sources/2026-12-05_存储界面状态与通知的用户预览验收/log.md) 的 S1 承接，本条不重复承担。

## 风险与后续建议

- `2026-12-05_数据库恢复入口位置/log.md` 记载恢复入口「仅 `RECOVERY_REQUIRED`/`DATABASE_INVALID`」收窄，现行实现实际按后端 `details.database_recovery_available` 判定；两者在该 Feature 范围内，未在本次改动。
- `docs/modules/storage.md` 的 `waiting_user` 错误码列表仍缺后端 `USER_ERRORS` 的 `WORKSPACE_IDENTITY_MISMATCH`，属既有文档偏差，未在本次修改。
- `StorageLifecycle.test.ts` 其余用例仍可能依赖同文件前后用例的定时器状态；本次只修了未知名称用例。后续单独调试该文件时先整文件运行。
- 归档：工作性质记为 `refactor`（无功能或缺陷代码变更，交付为验收核对、文档一致性与测试断言），移至 `.agents/features/archive/completed/refactor/2026-12-05_侧栏保留开库错误详情/`。
