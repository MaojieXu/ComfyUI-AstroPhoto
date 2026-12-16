# 交付报告 01：重置入口与界面可用性测试补齐

## 任务范围

按 `guide_prompt.md`（2026-12-07 交接）执行：核对现行实现与既有测试，补齐两个重建入口的组件测试和重置期间的用户可见行为测试，写报告并更新 `log.md`。不改动用户可见行为、源码实现和文档契约；真实宿主预览不做。

结论：现行实现已满足 R1–R4，本轮只新增测试，没有修改源码、文案或样式。

## 实际完成内容

### 入口显示条件与共用确认流程

- `frontend/tests/components/StorageLifecyclePanel.test.ts`
  - 新增「the rebuild entry follows the rebuildable phases and is disabled while resetting」：`ready`/`waiting_retry`/`waiting_user` 显示重建按钮且可点击；`not_open`/`opening`/`closing`/`closed` 不渲染按钮区域；`resetting` 仍渲染按钮但为禁用，点击不触发 `confirmReset`。
  - 既有「keeps the completed rebuild receipt visible after the toast」保留，继续覆盖成功后回执。
- `frontend/tests/components/StorageLifecycle.test.ts`
  - 新增「the settings entry shares the rebuild confirmation and reports a refused rebuild」：从设置页面板按钮进入，经备份目录选择器打开与诊断对话框相同的确认对话框（同一 `confirmReset`，`useStorageLifecycle.ts` 内只构造一次），确认后只提交一次 `POST /storage/reset`，请求体为 `{backup_directory, backup_id}`。
  - 新增「the completed rebuild receipt opens diagnostics without a rebuild entry」：成功回执通知的「Diagnostics」对话框没有重建按钮，重建入口只出现在失败/恢复通知的诊断对话框（对应 R1 的「符合条件的失败通知」）。

### 重置进行中的防重复与进度

- 新增「a running rebuild disables the entry and keeps one resident progress notification」：
  - 提交后对话框按 `reset.step`/`copied_bytes`/`total_bytes` 显示步骤与进度值（`value=10`、`max=40`）；
  - 关闭确认对话框后，`resetting` 期间面板按钮禁用，再点击不产生第二次 `POST /storage/reset`，也不重复打开对话框；
  - 驻留进度通知只创建一次（`duration: Infinity`），跨轮询仍是同一条。
- 既有覆盖未重复编写：`frontend/tests/components/TaskPanel.test.ts`「data reset still reports its own step and progress in the shared list」覆盖任务栏中的重置步骤与进度；`frontend/tests/components/StorageLifecycle.test.ts`「failure recovery opens diagnostics and requires confirmation before rebuilding」覆盖诊断对话框入口的确认与进度。

### 拒绝重建后的反馈

- 同一个新用例覆盖 `POST /storage/reset` 返回 423 后的界面反馈：宿主错误通知标题为「AstroPhoto data rebuild stopped.」，描述为该错误码文案（测试用 `STORAGE_BUSY` → "Another storage operation is active."），仍提供「View recovery options」动作，确认对话框内同时显示该失败原因。

## 关键发现与证据

- 两个入口共用同一确认流程是结构性的：设置页 `SettingsPage.tsx:119` 与本地面板渲染使用同一个 `StorageLifecycleController`，诊断对话框的动作直接调用 `currentRecovery`（即 `confirmReset`），确认对话框、备份目录选择、提交和进度渲染都在 `confirmReset` 内实现（`useStorageLifecycle.ts:250-318`）。
- 确认对话框打开期间（`confirmingReset` 为 true）不会创建驻留进度通知，关闭对话框后下一次轮询才显示（`useStorageLifecycle.ts:96-104`）。测试按此顺序断言，避免把设计行为误判为缺陷。
- 后端拒绝路径与「拒绝时不影响其他页面」的既有证据仍在：`astrophoto/storage/lifecycle.py:248-268` 先在锁内检查阶段/在途尝试，再由 `require_idle`（`astrophoto/storage/reset.py:46-57`）拒绝活动任务，失败时恢复原阶段，运行时保持 `ready`。

## 验证方式与结果

已执行（受控模拟，jsdom/chromium 组件环境与隔离数据根）：

```sh
pnpm -C frontend exec vitest run tests/components/StorageLifecyclePanel.test.ts   # 2 passed
pnpm -C frontend exec vitest run tests/components/StorageLifecycle.test.ts         # 15 passed
pnpm -C frontend exec vitest run tests/components                                   # 36 files / 333 passed
pnpm -C frontend typecheck                                                          # vue-tsc 无输出，通过
pnpm -C frontend lint                                                               # eslint 无输出，通过
uv run ruff check tests/integration/test_storage_reset.py                           # All checks passed
uv run pytest -q tests/backend/test_storage_reset.py tests/integration/test_storage_reset.py  # 25 passed, 2 skipped（跨卷备份用例按 ASTROPHOTO_TEST_BACKUP_VOLUME 跳过）
```

后端拒绝三例（`test_reset_refuses_active_storage_work`、`test_reset_refuses_a_pending_database_restore`、`test_http_reset_refuses_active_work_and_keeps_the_runtime_ready`）在本轮运行中仍通过；跳过的 2 例是 `test_reset_copies_bytes_to_a_second_volume` 等跨卷备份用例，需要 `ASTROPHOTO_TEST_BACKUP_VOLUME`，与本 Feature 无关。

## 未覆盖范围

- 「其他可用页面在重置期间保持可用，不被全局阻塞」（R3）没有自动化断言。静态阅读显示侧栏标签页始终可切换（`Sidebar.tsx` 的 `views.map` 面板不因 `resetting` 隐藏），素材页显示「数据目录就绪后可用」占位，任务栏在 `resetting` 时启用；但设置页和节点页在重置中的实际可操作性需要真实宿主预览。
- 真实宿主中两个入口、确认对话框、通知和进度外观没有执行，也没有用户确认；本轮不把 S1 标记为通过。
- 面板测试用构造的 controller 覆盖显示条件，没有渲染整个 `SettingsPage`；设置页接线只做了静态核对。

## 风险与后续建议

- 无源码变更，回归风险限于测试文件。
- 遗留风险：若以后把重建按钮的条件从 `canReset || phase === 'resetting'` 改成其他判定，面板测试会失败；若诊断对话框动作改为在 `showDetails` 之外另建入口，需同步更新「共用同一确认流程」的断言。
- 后续：请用户在真实宿主按 `log.md` 的 S1 步骤预览并确认，确认后再评估归档。
