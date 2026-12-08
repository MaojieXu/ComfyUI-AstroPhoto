# 开库失败通知核对与补验：交付报告 01

## 任务范围

按 [guide_prompt.md](guide_prompt.md) 核对开库失败通知的去重签名与后端错误契约，扩展现有组件测试并运行，更新 [log.md](log.md)，在条件允许时归档。用户已确认 R4（2026-12-07）：错误原因发生影响处理动作的实质变化时更新当前通知；仅诊断编号变化不重复通知。

## 实际完成内容

- 核对 `frontend/src/features/storage/useStorageLifecycle.ts` 失败通知签名、`frontend/src/host/notify.ts` 出口、`frontend/src/api/status.ts` 契约类型，以及后端 `astrophoto/storage/lifecycle.py`、`astrophoto/storage/reset.py` 的错误与分析字段。
- 修正失败通知签名：在原有 `resetFailed`、错误码、路径、备份路径、备份可用/重选、`database_recovery_available` 之外加入通知实际展示的 `reason`。原因是 `config_invalid` 与 `details.reason`（`reset_interrupted`）会改变展示原因和可执行恢复动作，却不一定改变其他签名字段，导致旧通知保留过期原因。
- 保留既有 `duration: Infinity`、进入 `ready` 清空签名、诊断 ID 与失败 `message` 不参与去重；通知更新沿用「撤销旧通知再显示新通知」，不堆积。
- `frontend/tests/components/StorageLifecycle.test.ts`：
  - 既有「等待重试只通知一次」用例补充诊断 ID 与失败消息变化，改为显式冲刷假定时器下的请求链，不再依赖同文件其他用例遗留的定时器。
  - 新增「原因变化更新常驻通知且不堆积」用例，覆盖同一错误码下 `config_invalid` 由 true 变为 false（`database_recovery_available` 两次均为 false）：旧通知被撤销、新通知显示「The asset database could not be opened.」，随后仅诊断 ID 与消息变化不再通知。
  - 新增用例在移除签名中的 `reason` 时失败（`expected 1 to be 2`），加入后通过，证明用例覆盖 R4。
- 同步 [存储模块文档](../../../../../../docs/modules/storage.md)：开库失败通知在错误码不变但原因或可执行恢复动作变化时更新内容，不另增通知。
- 未修改并行工作已改动的内容（`TARGET_NOT_EMPTY` 详情对话框按名称列出最新 `entries`）。
- 归档至 `.agents/features/archive/completed/bugfix/2026-12-05_开库失败只通知一次/`；同步修正本目录内的相对链接，并更新 4 个活动 Feature 日志中的引用路径（`2026-12-05_侧栏保留开库错误详情`、`2026-12-05_恢复后失败通知撤销`、`2026-12-05_等待用户处理低频检查`、`2026-12-05_通知统一出口与业务去重`）。`2026-12-06_历史归档与项目文档重建调研` 中的报告是迁移前调研快照，保留原引用未改。

## 关键发现：开库失败契约与可执行动作

`astrophoto/storage/lifecycle.py` 中 `USER_ERRORS` 决定进入 `waiting_user`，其余开库失败进入 `waiting_retry`；`_public_failure` 只把 `path`、`missing_config`、`workspace_id`、`schema`、`expected_schema`、`reason`、`config_invalid`、`database_recovery_available`、`entries` 透出到 `details`。

| 字段或状态 | 何时变化 | 对用户处理动作或展示的影响 | 处理 |
| --- | --- | --- | --- |
| `code` | 每次开库尝试的失败原因 | 决定等待用户处理或自动重试，以及可用的恢复入口 | 在签名中 |
| `details.config_invalid` | 数据根 `settings.json` 从无效变为有效或相反 | 展示「设置读取失败」而非错误码文案；有效时后端才可能允许选择原数据库 | 通过 `reason` 与 `database_recovery_available` 覆盖 |
| `details.reason = reset_interrupted` | 存在未完成的重置日志 | 展示「上次重置中断，先检查备份位置」并提示继续重置或重选备份 | 通过 `reason`、`reset.backup_path`、`reset.backup_available`、`reset.backup_reselect` 覆盖 |
| `details.database_recovery_available` | 数据库缺失且无恢复守卫、无重置日志、设置有效 | 通知详情出现「选择原数据库」入口 | 在签名中 |
| `details.entries`（`TARGET_NOT_EMPTY`） | 数据根顶层出现或移除未识别项 | 详情对话框按名称列出最新条目 | 不参与签名；点击主操作时读取当前状态，避免仅为列表变化重复通知 |
| `details.path`、`reset.backup_path` | 数据根或备份位置不同 | 区分问题对象与恢复目标 | 在签名中 |
| `message`、`diagnostic_id` | 每次失败尝试 | 仅诊断信息，不改变用户动作 | 不参与签名 |
| `reset.step = failed` 与 `reset.error` | 最近一次重置失败 | 标题改为重置失败，恢复入口改为继续或重选备份 | `resetFailed` 与 `reset.error` 字段在签名中 |

相邻路径（生命周期查询失败、重置请求失败、数据库恢复失败、通知确认失败）的通知描述都只由错误码决定，签名已包含错误码，未改动。生命周期查询失败后轮询停止，`'poll'` 固定签名只在用户手动刷新再次失败且错误码变化时可能保留旧描述，属既有边界，未纳入本次范围。

## 验证方式与结果

以下命令在 `frontend/` 下执行（除注明外）：

- `pnpm exec vitest run tests/components/StorageLifecycle.test.ts` → **11 passed**（组件用例，模拟宿主 `fetchApi` 与通知，非真实后端重试）。
- `pnpm exec vitest run tests/components/StorageLifecycle.test.ts -t "changed open failure reason"` → 通过；移除签名中的 `reason` 后同一命令失败（`expected 1 to be 2`），恢复后通过。
- `pnpm exec vitest run tests/components/StorageLifecycle.test.ts -t "waiting-retry failure notifies once"` → 通过（假定时器下显式冲刷请求链后不再依赖其他用例）。
- `pnpm exec vitest run tests/components/StorageLifecycle.test.ts tests/components/StorageLifecyclePanel.test.ts tests/components/StorageSettings.test.ts tests/components/SidebarNavigation.test.ts tests/components/Notify.test.ts tests/components/IssueNoticeSharing.test.ts` → **61 passed / 6 files**。
- `pnpm run typecheck` → 通过，无输出。
- `pnpm run lint` → 通过，无输出。
- `pnpm run watch` → 首次构建成功（`js/main.js`、`js/assets/main.css` 已更新），监听进程保留。
- `uv run pytest tests/packaging/test_document_navigation.py -q`（仓库根目录）→ **4 passed**（归档前后各执行一次）。

## 未覆盖范围

- 真实隔离宿主中的开库失败、自动重试时序、通知与侧栏刷新顺序、多标签页并发：未执行。S1 只由组件用例（模拟轮询）证明。
- 真实后端在 `config_invalid` 翻转与 `reset_interrupted` 场景下的状态序列：未执行；表格依据静态阅读 `astrophoto/storage/lifecycle.py`、`astrophoto/storage/reset.py` 与既有集成测试命名，未在真实宿主重放。
- 用户预览：未执行。通知内容与替换时机属可见行为，仍需用户在真实宿主确认。

## 风险与后续建议

- 假定时器下 `advanceTimersByTimeAsync(0)` 不会冲刷开库请求链；本文件其他既有用例仍依赖同文件前后用例的定时器状态，单独用 `-t` 运行会失败。本次只修正受影响的两个用例，其余保持现状。
- `docs/modules/storage.md` 的 `waiting_user` 错误码列表缺少后端 `USER_ERRORS` 中的 `WORKSPACE_IDENTITY_MISMATCH`；属既有文档偏差，未在本次修改。
- 若后续把开库失败通知改为原地更新宿主 toast（而非撤销后重建），需重新核对签名与更新方式；当前宿主接口只提供 dismiss 与新通知。
