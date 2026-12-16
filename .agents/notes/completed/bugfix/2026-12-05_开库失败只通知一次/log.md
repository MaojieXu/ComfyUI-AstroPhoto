# 开库失败只通知一次

## 当前状态
- 状态：归档 / 已完成（2026-12-07 归档；自动化验证通过，真实宿主与用户预览未执行）。
- 目标：AstroPhoto 开库失败时只弹一次宿主通知；同一问题自动重试时不重复弹出；状态恢复后撤销；原因发生影响处理动作的实质变化时更新当前通知。
- 进度：`frontend/src/features/storage/useStorageLifecycle.ts` 用稳定签名去重（`notifiedFailure`），签名已含展示原因；失败通知 `duration: Infinity`；`ready` 后清空签名。组件用例覆盖重试去重、诊断 ID 变化、原因变化更新与恢复清理。
- 剩余工作：真实宿主开库失败与自动重试验证、用户预览（未执行，见 S1）；恢复后撤销由 `2026-12-05_恢复后失败通知撤销` 承接。
- 待决定：无。

## 当前需求
- R1：开库失败弹一次宿主通知；同一错误签名只弹一次（已确认，2026-12-05 用户确认的前端体验决定 R1）。
- R2：去重依据错误码与稳定原因的签名，不依赖每次失败都会变化的诊断 ID（已确认，同上）。
- R3：通知常驻到用户关闭或状态恢复；不增加依赖侧栏生命周期的快捷动作（已确认，同上）。恢复后通知结束的断言已拆至 `2026-12-05_恢复后失败通知撤销`。
- R4：同一开库过程中的错误原因发生影响用户处理方式的实质变化时，更新当前通知内容，显示最新原因，避免堆积多条通知（2026-12-07 用户确认）；仅诊断编号变化不重复通知。

## 方案与决策
- 通知签名：`[resetFailed, code, reason, details.path, reset.backup_path, reset.backup_available, reset.backup_reselect, details.database_recovery_available]`。`reason` 是通知实际展示的原因，覆盖 `config_invalid` 与 `details.reason=reset_interrupted` 等导致原因文案和恢复动作变化的字段；`message`、`diagnostic_id` 每次尝试都会变化，不参与签名。历史记录曾描述签名为错误码 + 消息 + 路径，与现行实现和目标均不符。
- 更新方式：签名变化时撤销旧通知并显示新通知（宿主 toast 无原地更新接口），同一时刻只有一条开库失败通知。
- 常驻时长：`duration: Infinity`，由状态恢复或用户关闭结束，不设自动超时（历史决策）。
- 恢复清理：进入 `ready` 时重置 `notifiedFailure`，使下一次新失败可再次通知（历史决策）。
- `TARGET_NOT_EMPTY` 的 `entries` 不参与签名：详情对话框在点击主操作时读取当前状态，列表变化不需要新通知（并行工作已实现）。
- 错误契约：进入 `waiting_user` 的错误码由后端 `USER_ERRORS` 决定（`DATABASE_INVALID`、`DEV_SCHEMA_RESET_REQUIRED`、`RECOVERY_REQUIRED`、`TARGET_NOT_EMPTY`、`INVALID_STORAGE_PATH`、`WORKSPACE_IDENTITY_MISMATCH`），其余进入 `waiting_retry`；详细字段与动作对应见 [report-01.md](report-01.md)。
- 与通知格式的关系：标题/描述与时长规范见 `2026-12-05_通知标题描述与时长`；统一出口见 `2026-12-05_通知统一出口与业务去重`。

## 验收场景

### S1：同一失败只弹一次（关联 R1、R2）
- 前置条件：后端开库失败且自动重试仍失败。
- 操作与输入：打开 AstroPhoto 侧栏，等待重试再次失败，并让诊断 ID 与失败消息变化。
- 预期结果：只出现一条失败通知；重试期间不新增同类通知；诊断 ID 变化不影响去重。
- 当前验证：组件层通过（模拟轮询，非真实后端重试）。`pnpm exec vitest run tests/components/StorageLifecycle.test.ts` → 11 passed；其中 `a waiting-retry failure notifies once across automatic checks and clears when ready` 在重试周期内改变 `diagnostic_id` 与 `message`，错误通知仍为 1 次，进入 `ready` 后撤销。
- 未覆盖项：真实隔离宿主中的通知与侧栏刷新时序、真实后端 30 秒重试、多标签页并发、用户预览。

### S2：错误原因发生实质变化（关联 R4）
- 前置条件：开库失败通知仍存在，自动重试返回需要不同用户处理动作的新原因。
- 操作与输入：在同一开库过程中接收新错误状态（同错误码 `DATABASE_INVALID`，`config_invalid` 由 true 变为 false，`database_recovery_available` 保持 false）。
- 预期结果：当前通知展示最新原因，旧通知不堆积；仅诊断编号变化时不重新通知。
- 当前验证：组件层通过。新增用例 `a changed open failure reason updates the resident notification without stacking` 断言旧通知被撤销、新通知描述为「The asset database could not be opened.」且之后仅诊断 ID 与消息变化不再通知；移除签名中的 `reason` 后该用例失败（`expected 1 to be 2`），恢复后通过。同批次相关组件用例 61 passed / 6 files。
- 未覆盖项：真实后端产生该状态序列（设置文件修复后仍数据库无效）、`reset_interrupted` 原因切换、真实宿主与用户预览。

## 影响文件
- 2026-12-06｜新增｜.agents/features/2026-12-05_开库失败只通知一次/log.md｜拆出的单一场景记录。
- 2026-12-06｜无代码变更｜frontend/src/features/storage/useStorageLifecycle.ts｜仅记录现状与验证缺口。
- 2026-12-07｜拆分｜.agents/features/paused/bugfix/2026-12-05_恢复后失败通知撤销/log.md｜原 S2（恢复后通知结束）迁出为独立场景。
- 2026-12-07｜修改｜.agents/features/2026-12-05_开库失败只通知一次/log.md｜记录通知更新决定及新增验收场景。
- 2026-12-07｜新增｜.agents/features/2026-12-05_开库失败只通知一次/guide_prompt.md｜记录核查、补测和交接要求。
- 2026-12-07｜修改｜frontend/src/features/storage/useStorageLifecycle.ts｜失败通知签名加入展示原因 `reason`，原因变化时替换通知且不增加条数。
- 2026-12-07｜修改｜frontend/tests/components/StorageLifecycle.test.ts｜重试用例补充诊断 ID/消息变化并显式冲刷请求链；新增原因变化更新通知的用例。
- 2026-12-07｜修改｜docs/modules/storage.md｜开库失败通知在原因或恢复动作变化时更新内容，不另增通知。
- 2026-12-07｜新增｜.agents/features/2026-12-05_开库失败只通知一次/report-01.md｜交付报告：契约核对、实现、命令结果与未覆盖项。
- 2026-12-07｜生成｜js/main.js、js/assets/main.css｜`pnpm -C frontend watch` 首次构建产物随本次前端修改更新。
- 2026-12-07｜移动｜.agents/features/2026-12-05_开库失败只通知一次 → .agents/features/completed/bugfix/2026-12-05_开库失败只通知一次｜按 feature-lifespan 归档，工作性质为缺陷修复；无附件搬迁。
- 2026-12-07｜修改｜.agents/features/2026-12-05_侧栏保留开库错误详情/log.md、.agents/features/paused/bugfix/2026-12-05_恢复后失败通知撤销/log.md、.agents/features/2026-12-05_等待用户处理低频检查/log.md、.agents/features/paused/refactor/2026-12-05_通知统一出口与业务去重/log.md｜归档后引用改为新路径。

## 关键变化
- 2026-12-06：由归档 Feature `2026-12-05-06-frontend-architecture` 的 R1 拆分。判定未验证：实现存在，`StorageLifecycle.test.ts` 未运行，真实宿主未预览。
- 2026-12-07：第七阶段场景粒度复查，S2（恢复后通知结束）迁出为 `2026-12-05_恢复后失败通知撤销`；本条只保留首次通知与重试去重，验证状态保持未执行。
- 2026-12-07：用户确认实质错误原因变化时更新当前通知；诊断编号变化不应造成重复通知。静态核对发现历史签名描述与实现不同，尚未执行验证。
- 2026-12-07：核对后端错误契约，发现 `config_invalid` 与 `details.reason` 变化会改变展示原因和恢复动作，但旧签名不变；签名加入 `reason` 并补组件用例，移除该字段时用例失败、加入后通过。真实宿主与用户预览仍未执行。
- 2026-12-07：按用户要求归档至 `archive/completed/bugfix/`。证据为组件用例（模拟轮询）与相关组件用例回归；真实宿主与用户预览未执行，未标为已验收。归档后修正目录内相对链接与 4 个活动日志的引用，`uv run pytest tests/packaging/test_document_navigation.py -q` → 4 passed。
