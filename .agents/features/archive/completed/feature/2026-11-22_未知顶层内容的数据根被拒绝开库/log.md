# 未知顶层内容的数据根被拒绝开库

## 当前状态
- 状态：已完成，用户预览确认，归档至 `archive/completed/feature/`。
- 目标：数据根顶层存在声明之外的项时不接管：报 `TARGET_NOT_EMPTY` 并列出未知项，不删、不改、不迁移；用户能看到具体名称。
- 进度：2026-12-07 公开生命周期错误详情已包含排序后的未知名称，HTTP 与轻量生命周期接口用例通过，见 [report-01.md](report-01.md)、[report-02.md](report-02.md)。
- 剩余工作：无。
- 待决定：无。

## 当前需求
- R1：顶层有未知项时在接管数据根之前报 `TARGET_NOT_EMPTY`；存储层 `StorageError.details.entries` 列出未知名称，按名称排序，最多 100 条（2026-12-07 确认）。
- R2：不删除、不改写、不迁移任何既有内容（历史 PRD D-12/FR-04，与 D-07「只建顶层、不覆盖」一致）。
- R3：错误详情给出数据根绝对路径（历史 REVIEW 对错误可定位性的要求）。
- R4：公开生命周期错误详情提供未知顶层名称，沿用排序与最多 100 条的行为（2026-12-07 确认，已实现）。
- R5：用户在开库失败通知的详情对话框中逐行查看具体名称（2026-12-07 确认并预览通过）。

## 方案与决策
- 顶层白名单由 `DEFAULT_LAYOUT` 派生：`config`、`database`、`storage`、`storage-recovery`、`runtime`；只比较顶层名字，不递归（`astrophoto/storage/initializer.py:58-62`）。
- `DataRoots._check_initial_contents` 先调 `check_data_root`，再核对已知目录的协调记录；两处都在 `open` 取得锁和创建运行时之前执行（`astrophoto/storage/data_root.py:200`、`astrophoto/storage/data_root.py:264`）。
- 公开错误由 `_public_failure` 白名单投影；白名单已加入 `entries`（`astrophoto/storage/lifecycle.py:96-97`），排序与 100 条上限仍由产生错误的存储层保证。其他键和错误的行为保持不变；当前只有数据根未知内容错误带 `entries`，整库搬迁入口已移除。
- 测试分层：`tests/backend/test_data_root_layout.py` 验证 `DataRoots.open` 入口；`tests/integration/test_storage_api.py` 验证 HTTP 开库入口、`/storage` 与 `/storage/lifecycle` 的错误详情。
- 界面承接：失败通知的详情对话框逐行展示未知名称；打开详情时读取最新生命周期错误，避免重试后打开旧列表。侧栏错误详情由 `2026-12-05_侧栏保留开库错误详情` 承接。

## 验收场景
### S1：开库入口拒绝未知文件与目录并保留现场（关联 R1–R3）
- 前置条件：数据根内含未知文件 `keep.txt`、未知目录 `legacy/frame.fit` 和空目录 `empty`。
- 操作与输入：`DataRoots.open(root, factory)`。
- 预期结果：抛 `TARGET_NOT_EMPTY`；`details == {"path": 数据根绝对路径, "entries": ["empty", "keep.txt", "legacy"]}`；运行时工厂未被调用；所有文件字节和目录结构保持不变。
- 当前验证：通过。`test_open_rejects_unknown_top_level_content_without_taking_over`，2026-12-07 执行。

### S2：未知项超过 100 条时详情截断（关联 R1）
- 前置条件：数据根内含 150 个未知文件和目录。
- 操作与输入：`DataRoots.open(root, factory)`。
- 预期结果：抛 `TARGET_NOT_EMPTY`；`details.path` 为数据根绝对路径；`details.entries` 为排序后前 100 个名称。
- 当前验证：通过。`test_open_limits_unknown_entry_details_to_100`，2026-12-07 执行。

### S3：HTTP 开库入口拒绝并返回未知名称（关联 R1–R4）
- 前置条件：隔离用户目录下的 `.astrophoto` 预置未知文件 `keep` 和目录 `legacy/frame.fit`。
- 操作与输入：`POST /storage/open`，等待生命周期结束并读取 `GET /storage` 与 `GET /status`。
- 预期结果：状态 `waiting_user`，错误码 `TARGET_NOT_EMPTY`；`details.path` 是数据根绝对路径，`details.entries == ["keep", "legacy"]`；`/status` 为 `degraded` 且存储不可用；文件字节与目录结构不变。
- 当前验证：通过。`test_unexpected_data_root_content_preserves_status_route`，2026-12-07 执行。

### S4：公开接口最多返回 100 个名称（关联 R4）
- 前置条件：隔离数据根内含 150 个未知文件和目录。
- 操作与输入：`POST /storage/open` 后读取 `GET /storage` 与 `GET /storage/lifecycle`。
- 预期结果：两处错误 `details.entries` 都是排序后前 100 个名称，`details.path` 为数据根绝对路径；未知内容全部保留，未创建 `config/`。
- 当前验证：通过。`test_open_reports_at_most_100_unknown_entries_over_http`，2026-12-07 执行。

### S5：开库失败界面显示未知名称（关联 R5）
- 前置条件：隔离数据根存在未知顶层文件和目录，开库失败。
- 操作与输入：在真实宿主打开 AstroPhoto，查看开库失败提示及其详情。
- 预期结果：用户打开失败通知的详情对话框后，能逐行看到接口返回的未知文件和目录名称，原内容保持不变。
- 当前验证：组件测试通过。2026-12-07 `pnpm -C frontend exec vitest run tests/components/StorageLifecycle.test.ts` → 10 passed；测试覆盖名称逐行展示及后台状态变更后读取最新列表。
- 真实宿主与用户预览：2026-12-07 在 8188 隔离开发数据根创建一个空文件和一个空目录，打开侧栏触发 `TARGET_NOT_EMPTY`，详情对话框逐行显示两项；用户确认预览通过。预览项清理后重新开库，生命周期为 `ready`，错误为空且写入、导入能力可用。

## 影响文件
- 2026-12-06｜新增｜.agents/features/2026-11-22_未知顶层内容的数据根被拒绝开库/log.md｜单一场景记录。
- 2026-12-07｜修改｜tests/backend/test_data_root_layout.py｜新增开库入口拒绝未知文件/目录、字节级保留与 100 条上限用例。
- 2026-12-07｜修改｜tests/integration/test_storage_api.py｜未知根内容 HTTP 用例补充未知目录、错误路径和字节级保留断言。
- 2026-12-07｜新增｜.agents/features/2026-11-22_未知顶层内容的数据根被拒绝开库/report-01.md｜第一轮测试交付报告。
- 2026-12-07｜修改｜.agents/features/2026-11-22_未知顶层内容的数据根被拒绝开库/log.md｜记录需求、验收结果、接口差异和待决定项。
- 2026-12-07｜移动｜.agents/features/2026-11-22_未知顶层内容的数据根被拒绝开库/ → .agents/features/archive/completed/feature/2026-11-22_未知顶层内容的数据根被拒绝开库/｜第一轮工作完成，按 feature-lifespan 归档。
- 2026-12-07｜修改｜.agents/features/2026-11-22_旧布局数据根升级的处置方案/guide_prompt.md｜更新指向已归档 Feature 的链接。
- 2026-12-07｜修改｜.agents/features/archive/completed/feature/2026-11-22_未知顶层内容的数据根被拒绝开库/log.md｜记录新增展示决定与待验收场景。
- 2026-12-07｜新增｜.agents/features/archive/completed/feature/2026-11-22_未知顶层内容的数据根被拒绝开库/guide_prompt-display.md｜交接接口实现与界面方案。
- 2026-12-07｜修改｜astrophoto/storage/lifecycle.py｜公开生命周期错误详情白名单加入 `entries`。
- 2026-12-07｜修改｜tests/integration/test_storage_api.py｜断言 HTTP 与轻量生命周期错误含排序名称，新增 100 条上限的 HTTP 用例。
- 2026-12-07｜修改｜docs/api/http/contracts.md｜记录开库错误的 `details.path` 与 `details.entries`。
- 2026-12-07｜修改｜docs/modules/storage.md｜记录拒绝接管时公开未知名称并保留现场。
- 2026-12-07｜新增｜.agents/features/2026-11-22_未知顶层内容的数据根被拒绝开库/report-02.md｜本轮公开接口与界面承接核查报告。
- 2026-12-07｜移动｜.agents/features/archive/completed/feature/2026-11-22_未知顶层内容的数据根被拒绝开库/ → .agents/features/2026-11-22_未知顶层内容的数据根被拒绝开库/｜公开接口完成但界面展示仍待确认，恢复为活动 Feature。
- 2026-12-07｜修改｜.agents/features/2026-11-22_旧布局数据根升级的处置方案/guide_prompt.md｜链接跟随 Feature 恢复更新。
- 2026-12-07｜修改｜.agents/features/2026-11-22_未知顶层内容的数据根被拒绝开库/guide_prompt.md｜恢复活动后修正数据目录主线链接。
- 2026-12-07｜修改｜frontend/src/features/storage/useStorageLifecycle.ts｜在失败通知详情逐行展示最新未知名称。
- 2026-12-07｜修改｜frontend/src/i18n/locales/en/sidebar.json、frontend/src/i18n/locales/zh/sidebar.json｜增加未知名称列表标题。
- 2026-12-07｜修改｜frontend/tests/components/StorageLifecycle.test.ts｜验证逐行展示和名称更新。
- 2026-12-07｜修改｜js/main.js｜前端 watch 更新构建产物。
- 2026-12-07｜修改｜.agents/features/2026-11-22_未知顶层内容的数据根被拒绝开库/log.md｜记录前端实现与验证。
- 2026-12-07｜移动｜.agents/features/2026-11-22_未知顶层内容的数据根被拒绝开库/ → .agents/features/archive/completed/feature/2026-11-22_未知顶层内容的数据根被拒绝开库/｜用户确认预览后归档。
- 2026-12-07｜修改｜.agents/features/2026-11-22_旧布局数据根升级的处置方案/guide_prompt.md｜更新指向归档 Feature 的链接。

## 关键变化
- 2026-12-07：用户确认真实宿主错误详情预览通过；清理两个隔离预览项后开库恢复 ready，Feature 归档。
- 2026-12-07：用户确认界面方案后完成前端实现；组件测试 10 passed、typecheck 和 lint 通过，watch 构建成功。真实宿主预览待用户确认。
- 2026-12-07：用户确认未知名称放在现有失败通知的详情对话框，每个名称显示一行。
- 2026-12-07：公开生命周期错误详情已提供未知名称并通过 HTTP 用例；界面展示未实施，需用户确认方案，Feature 恢复为活动状态。
- 2026-12-07：用户确认需要显示未知名称；原有后端验收结果保留，公开接口和界面展示另行实施与验收。
- 2026-12-07：补充 `DataRoots.open` 与 HTTP 开库入口用例并全部通过；当时 HTTP 公开错误详情不暴露未知名称，记录为待决定项。
- 2026-12-07：对照数据目录主线确认保留未知内容及拒绝开库的要求，用户确认补充自动化测试；顶层允许名称以当前目录声明为准。
- 2026-12-06：由归档 Feature `2026-11-22-01-mcp-storage-init` 迁出。此前只有一次性探针覆盖 `check_data_root`，开库入口和现场保留没有自动化证据。
