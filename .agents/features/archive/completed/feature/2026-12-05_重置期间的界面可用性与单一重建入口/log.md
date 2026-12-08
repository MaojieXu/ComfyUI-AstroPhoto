# 重置期间的界面可用性与单一重建入口

## 当前状态
- 状态：已完成并归档（2026-12-08）。8118 的用户操作已完成重建，用户明确要求闭环。
- 目标：配置无效时从失败通知直接进入一次清理确认，自动填好完整备份路径，可按需更改，其他可用页面保持可用。
- 进度：配置无效通知显示「清理并重建」，确认窗预填用户目录下的 `AstroPhoto Backups`，更改位置和诊断详情按需展开。中断重建仍用记录中的备份路径。旧流程见 [report-01.md](report-01.md) 与下方历史。
- 剩余工作：无阻塞归档项。真实宿主中未逐项演练的分支按下文记录。
- 待决定：无。

## 当前需求
- R1：配置无效时，失败通知直接进入「清理并重建」确认。预填完整备份路径，用户可更改位置或查看诊断；只有确认「备份并重建」后才执行备份、校验及原址重建。默认目录不可用时，未记录重建的失败可在原确认窗口改选。配置页隐藏重建入口。
- R2：进度与诊断用宿主通知与对话框呈现，不占用页面其他区域（已确认，同上与体验决定 R5）。
- R3：其他可用页面在重置期间保持可用，不被全局阻塞（已确认，同上）。
- R4：有活动存储任务或待恢复数据库时拒绝重建，不把运行时留在半关闭状态（已确认，同上与现行实现）。

## 方案与决策
- 后端 `reset` 先检查配置错误、阶段与在途尝试，`resetting` 或已有尝试时报 `STORAGE_BUSY`；不满足空闲条件时由 `require_idle` 拒绝（`astrophoto/storage/lifecycle.py:248-268`、`astrophoto/storage/reset.py:46-57`）。
- 拒绝时保持原运行时可用，不进入 `resetting`，其他页面因此不受影响（`tests/integration/test_storage_reset.py:142-167` 的断言口径）。
- 配置页不展示重建按钮；失败通知诊断对话框保留恢复流程，重置中防重复由生命周期控制器处理。
- 进度与成功提示走宿主通知出口，成功后显示备份路径与新/复用工作区（`StorageLifecyclePanel.vue:12-17`、`frontend/src/features/storage/useStorageLifecycle.ts:96-104`）。
- 一次 `POST /storage/reset` 同时提交确认的备份 ID 和可选的自定义位置。新重建缺省时，由服务端创建和校验固定的同级 `AstroPhoto Backups`，再创建唯一子目录。已有重建记录优先，按原路径续办；原生选框不可用时可输入现有宿主目录。
- 确认对话框打开期间不创建驻留进度通知，关闭后下一次轮询才显示（`useStorageLifecycle.ts:96-104`），本轮测试按此顺序断言，不改实现。
- 旧双入口需求已由用户移除配置页选中区域的最新决定取代。

## 验收场景
### S1：重置期间界面可用性与单一入口（关联 R1–R3）
- 前置条件：真实宿主处于存储不可用、等待用户处理或 `resetting` 阶段。
- 操作与输入：配置无效时打开错误通知的「清理并重建」，核对默认和改选路径、诊断详情、确认结果，并检查其他可用页面。
- 预期结果：配置无效通知直接打开清理确认，默认路径可用时无需选目录；确认后备份校验成功才原址重建。配置页隐藏重建按钮，重建进度可见且其他可用页面可继续操作。
- 当前验证：3 个浏览器组件测试文件 37 项通过；后端、HTTP、API 清单、文档导航和翻译检查共 40 项通过，2 项真实跨卷测试跳过。typecheck、lint、Ruff 通过。真实 8118 通过 HTTP 未指定备份父目录执行重建，回到 ready，确认备份位于 `user/AstroPhoto Backups`，测试素材字节保持一致。8118 重新保留配置报错现场并返回新前端产物，真实宿主点击由用户预览。
- 闭环核对：8118 再次布置配置错误后，用户完成界面操作并要求闭环。真实接口返回 `ready`、重建 `completed`、备份可用、素材工作区复用。真实宿主未逐项核对重建中对所有其他页面的操作，也未复现所有中断和跨卷组合。

### S2：拒绝重建时不影响其他页面（关联 R4）
- 前置条件：存在活动存储任务或待恢复数据库记录。
- 操作与输入：调用 `POST /storage/reset`，并在界面确认重建。
- 预期结果：返回冲突错误，阶段不变，运行时保持 `ready`，其他存储操作继续可用；界面收到该错误后有明确反馈且可重试。
- 当前验证：通过（后端 + 组件）。后端三例为 **25 passed / 2 skipped** 组中的 `test_reset_refuses_active_storage_work`、`test_reset_refuses_a_pending_database_restore`、`test_http_reset_refuses_active_work_and_keeps_the_runtime_ready`；界面反馈由新增用例「the settings entry shares the rebuild confirmation and reports a refused rebuild」覆盖（423 → 失败通知与「View recovery options」动作，确认对话框显示原因）。
- 未覆盖项：真实宿主中该错误提示的外观未经用户预览。

## 影响文件
- 2026-12-06｜新增｜.agents/features/2026-12-05_重置期间的界面可用性与单一重建入口/log.md｜单一场景活动记录。
- 2026-12-07｜新增｜.agents/features/2026-12-05_重置期间的界面可用性与单一重建入口/report-01.md｜本轮交付报告。
- 2026-12-07｜修改｜frontend/tests/components/StorageLifecyclePanel.test.ts｜补齐入口显示条件与重置中禁用断言，抽出 controller/挂载辅助函数。
- 2026-12-07｜修改｜frontend/tests/components/StorageLifecycle.test.ts｜新增设置页入口共用确认流程、拒绝重建反馈、重置中防重复与驻留进度、成功回执无重建入口四类断言。
- 2026-12-08｜修改｜frontend/src/features/storage/useStorageLifecycle.ts｜拆分备份位置选择与重建确认，复用路径并提供手动输入。
- 2026-12-08｜修改｜frontend/src/i18n/locales/en/sidebar.json、frontend/src/i18n/locales/zh/sidebar.json｜说明备份、重建及选框失败后的处理。
- 2026-12-08｜修改｜frontend/tests/components/StorageLifecycle.test.ts｜覆盖两种入口顺序及选框失败回退。
- 2026-12-08｜修改｜docs/modules/storage.md｜更新报错诊断与重建的用户流程。
- 2026-12-08｜更新｜js/main.js｜由既有前端监听构建生成，8118 返回更新后资源。
- 2026-12-08｜修改｜astrophoto/storage/reset.py｜新重建缺省时使用用户目录下的 `AstroPhoto Backups`。
- 2026-12-08｜修改｜frontend/src/api/status.ts、frontend/src/features/storage/useStorageLifecycle.ts｜一次确认、默认路径、折叠诊断和失败后改选。
- 2026-12-08｜修改｜frontend/src/i18n/locales/en/sidebar.json、frontend/src/i18n/locales/zh/sidebar.json｜同步清理和备份文案。
- 2026-12-08｜修改｜frontend/tests/components/StorageLifecycle.test.ts、frontend/tests/components/SidebarNavigation.test.ts｜验证默认目录和直接确认。
- 2026-12-08｜修改｜tests/backend/test_storage_reset.py、tests/integration/test_storage_reset.py｜验证缺省、位置被占用时保留原文件。
- 2026-12-08｜修改｜docs/modules/storage.md、docs/api/http/contracts.md｜更新界面说明和缺省请求契约。
- 2026-12-08｜更新｜js/main.js｜现有监听进程构建，8118 返回新版本。
- 2026-12-08｜修改｜frontend/src/host/dialog.ts、frontend/tests/components/StorageLifecycle.test.ts｜修复重建结果对话框的关闭键并补回归断言。
- 2026-12-08｜修改｜astrophoto/storage/reset.py、tests/backend/test_storage_reset.py、docs/api/http/contracts.md｜防止仅携带新备份 ID 的确认错误续办另一条重建记录。
- 2026-12-08｜移动｜.agents/features/2026-12-05_重置期间的界面可用性与单一重建入口/ → .agents/features/archive/completed/feature/2026-12-05_重置期间的界面可用性与单一重建入口/｜按用户要求闭环；上方旧目录为历史路径。

## 关键变化
- 2026-12-08：独立审查发现默认路径确认只提交备份 ID 时可能串用旧重建记录；补齐后端校验和回归，先复现失败再修复，独立复审通过。当前组件回归 67 项通过；后端、HTTP、文档及契约检查 41 项通过、2 项跳过；typecheck、lint、Ruff 通过。8118 用户操作实测完成后，已重启隔离宿主并验证原实例及备份仍可用。
- 界面范围：宿主通知和确认对话框提供重建动作；全局任务面板继续展示进度，配置页继续展示完成回执。
- 2026-12-08：用户在 8118 真实界面发现重建完成后底部「关闭」无效。宿主 1.59.6 保存对话框时补 `extension-` 前缀，关闭回调仍按传入的键查找。扩展现显式使用相同前缀。回归先重现失败，修复后 37 项组件测试、typecheck、lint 通过；8118 已返回新前端资源，未重新触发重建。
- 2026-12-08：用户确认自动填好备份位置，授权将清理流程缩短为一次确认。8118 实测默认备份和重建完成，保留新的配置报错现场供用户预览。
- 2026-12-08：用户确认备份位置与重建为同一错误窗口中的两个可独立进入的动作，授权实施。组件和导航检查通过，8118 保留报错现场供用户预览。
- 2026-12-07：用户要求移除配置页选中区域，包括设置页重建入口；失败通知诊断中的恢复入口保留，旧双入口需求与测试不再作为当前验收依据。
- 2026-12-07：补齐两个入口的组件测试与拒绝反馈测试，未改源码；S1 由「未执行」变为「组件测试覆盖，真实宿主待用户预览」，S2 增加界面反馈证据。
- 2026-12-07：用户确认保留设置页和失败通知诊断对话框两个入口，使用同一确认流程；替换旧的单入口表述。
- 2026-12-06：由归档 Feature `2026-12-05-01-data-directory-optimization`（R5 第三、四条）迁出。判为活动：后端拒绝路径已实测，界面可用性与单一入口从未由用户预览确认。
