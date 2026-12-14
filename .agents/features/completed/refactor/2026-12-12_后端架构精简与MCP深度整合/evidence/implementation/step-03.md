# Step 03 实施报告 · 整合存储、数据库与公共运行职责

## 1. 范围

| 项 | 内容 |
| --- | --- |
| Step | 03（公共能力步，累计直连工具保持 10 / 59） |
| BEFORE | `76060a71d6db2b07ada406b81c7c9d89dd92e386` |
| 计划 | [step-03](../../step-03.md) §2 文件变化、§3 函数设计、§5.3 审查重点 |
| 候选 | 16 个路径：3 新增、3 删除、10 修改（提交前以 `git diff --cached --name-status -M` 核对） |
| 用户决定 | 沿用 R7–R10、D1–D3、D14；本步不改产品行为，无新增契约 |

## 2. 验收对照

| 计划要求 | 实际路径与符号 | 证据 | 结果 |
| --- | --- | --- | --- |
| 变更日志归组合根同层，`database` 不再导入业务域 | `src/astrophoto/change_log.py`；`database/manager.py:23,215` | `test_lower_layers_do_not_import_their_callers[database-…]`；`test_the_database_layer_loads_no_business_module_in_a_clean_process` | 通过 |
| 事件名、阶段、来源、结果与字段逐字段不变 | `change_log.publish` 先设备后素材 | `tests/backend/test_change_log.py`；`.artifact/mcp-integration/03/events-{before,after}.json` 归一化后 diff 为空 | 通过 |
| 提交后发布，回滚不发布 | `database/manager.py:215` 在 `session.begin()` 退出后 | `test_a_rolled_back_transaction_publishes_nothing` | 通过 |
| 一次写事务恰好一条事件 | 同上 | `test_one_asset_write_publishes_exactly_one_event`、`test_equipment_changes_are_published_before_asset_events` | 通过 |
| 任务调度归还存储域 | `storage/operations.py:53-84` 的 `OperationScheduler` | `tests/backend/test_operation_scheduler.py`（3 项）；`test_lower_layers_do_not_import_their_callers[storage-…]` | 通过 |
| 在途去重、`retry=True` 合并重投、关闭期间不重投 | 与迁移前逐行相同 | 同上三项 | 通过 |
| 删除 `system/operations.py` 后无残留引用 | 全仓 `rg` 0 命中（门禁反例字符串除外） | `uv run ruff check`；`tests/packaging` | 通过 |
| 不改变存储相位、租约、重置与通知 | 未触及 `storage/lifecycle.py`、`reset.py`、`history.py`、`system/runlog.py` | `tests/backend -k "storage or runlog or task_history or notification"` 244 passed / 3 skipped | 通过 |
| 真实宿主事件对照 | 8188 重启后经 MCP 创建/解绑/删除 | `.artifact/mcp-integration/03/live-detach.json`、`live-events.json` | 通过（导入排队见 §5） |

## 3. 结构变化

| From | To | 调用者 |
| --- | --- | --- |
| `assets/change_log.py`（`stage`/`queue`/`publish`，36 行） | `change_log.py:8-32,66-72` | `assets/{catalog,library,projects}/service.py`、`assets/direct_imports/writes.py` |
| `equipment/change_log.py`（`stage`/`publish`，44 行） | `change_log.py:35-63` 的 `stage_equipment` + 合并后 `publish` | `equipment/devices/writes.py`（2 处）、`equipment/trains/writes.py`（3 处） |
| `system/operations.py`（`OperationScheduler`，37 行） | `storage/operations.py:53-84` | `Operations.__init__` `:93` |
| `database/manager.py` 两行导入、两次 `publish` | 一行 `from .. import change_log`、一次 `publish` | 自身 |

删除依据：三个文件各只有一个域内消费者，合并后消费者全部改到新位置；`rg` 无其他生产、测试、脚本、打包引用。旧入口无剩余消费者。业务链前后对照：设备写 → `stage_equipment` → `session.info["equipment_changes"]` → 提交后 `publish` 先发 `equipment.change`；素材/项目/操作事件仍走 `asset_events`，按暂存顺序随后发布；`library_changed` 通知仍在两者之后。

累计工具名不变（10）：`equipment_get`、`equipment_list`、`equipment_create`、`equipment_deletion_impact`、`equipment_delete`、`equipment_group_list`、`equipment_group_get`、`equipment_group_deletion_impact`、`equipment_group_create`、`equipment_group_delete`。门禁 `MIGRATED_THROUGH` 由 `"02"` 改为 `"03"`（`TOOL_STEP` 无 `"03"` 项，`migrated_tools()` 仍为 10，与 `MIGRATION_PROGRESS["03"] == 10` 一致）。

## 4. 测试

命令均在仓库根执行，`STEP=03`。

| 检查 | 结果 |
| --- | --- |
| `uv run pytest --collect-only -q` | 1660 收集（BEFORE 实测 1647，+13） |
| `uv run pytest -q -rs --junitxml=.artifact/mcp-integration/03/results.xml` | 1601 passed, 59 skipped, 1 warning（既有 Astropy） |
| `uv run pytest tests/nodes tests/backend src/astrophoto_software/siril/tests/{units,nodes} -q` | 843 passed, 57 skipped |
| `uv run python -m pytest tests/integration src/astrophoto_software/siril/tests/integration -m "not host" -p tests.library_http_report --library-http-report .artifact/mcp-integration/03/http.json -q` | 345 passed, 1 skipped, HTTP 68/68 |
| `uv run pytest tests/packaging tests/mcp -q` | 413 passed |
| `uv run ruff check src tests scripts __init__.py` | 通过 |
| `pnpm -C src/frontend typecheck / lint / test / check:build / check:proxy / check:design` | 全部通过，Vitest 424 项 |

收集数对账：`1644`（Step 02 报告）→ `1647`（本步 BEFORE，`76060a71` 复核对齐新增 3 项，用 `git worktree` 检出该提交实测）→ `1660`（本步 +13：`test_change_log.py` 3、`test_operation_scheduler.py` 3、层门禁 2、干净子进程 1、门禁反例 3、相对导入反例 1；其中无删改既有用例）。

跳过项与 BEFORE 相同：Siril CLI 未设置 55 项、跨卷/备份卷 3 项、`host` marker 1 项。

新增断言的有效性用两次突变验证：交换 `publish` 的两个循环 → `test_equipment_changes_are_published_before_asset_events` 失败；让 `module_imports` 跳过相对导入 → `test_the_gates_reject_a_violation[layer_relative]` 失败。还原后均通过。

真实宿主：停止旧进程（PID 46132/32612），按 `scripts/start_astrophoto_dev_host.ps1` 重启（PID 50756），`/status` 显示 `storage.status=ready`、数据根 `.artifact/dev-home/.astrophoto`。经 8765 依次调用 `equipment_create`、`equipment_group_create`、`equipment_deletion_impact`、`equipment_delete`，会话日志出现 4 条 `equipment.change`：设备创建、组合创建、组合更新（`camera_id` 由 ID 变为 null，只含变化字段）、设备删除，全部 `stage=commit_equipment_change`、`outcome=succeeded`，顺序与提交顺序一致。

未执行：真实宿主导入一个小目录的任务排队观察。调度语义已由 `test_operation_scheduler.py` 三项直接覆盖，导入链路的实机验证留给 Step 05（见 `issues.md` I-015）。

## 5. 评审

| 轮次 | 审查者 | 候选 | 结论 |
| --- | --- | --- | --- |
| 1 | `211e22aa`（Subagent，只读） | 暂存区 16 路径 | OK with notes，无 P0/P1；6 条 P2 |

处置：

| 发现 | 处置 |
| --- | --- |
| P2-1 `docs/architecture.md` 写“设备、素材、项目的固定顺序”，实际是“设备优先，其余按暂存顺序” | 已改为“先发布设备变更事件，再按暂存顺序发布素材、项目与操作事件” |
| P2-2 “先设备后素材”用例跨两笔事务，交换发布顺序仍通过 | 已改为同一事务内暂存两类事件；突变验证确认交换循环后会失败 |
| P2-3 `change_log.py` 的 `preset` 分支随原样迁移带入且无生产者 | 记录为 I-014，本步保持“原样迁移”，Step 09 收口时按死代码规则处理 |
| P2-4 收集数增量缺少对账 | 已用 `git worktree` 检出 `76060a71` 实测 1647，逐段对账见 §4 |
| P2-5 工作树另有无关删除 | 已核对 `git diff --cached --name-status -M` 为 16 路径，不含该 `log.md` |
| P2-6 层门禁的相对导入解析无覆盖 | 已新增 `layer_relative` 反例，并给 `layer_violations` 传入临时根；突变验证确认有效 |

审查同时确认：`publish` 与两个旧模块逐行等价、`stage`/`queue`/`stage_equipment` 为原文搬运、`session.info` 只有 3 个键、无遗留引用、调度器原样迁入且无导入副作用、`MIGRATED_THROUGH="03"` 安全、新测试使用真实运行时而非替身、未删弱任何断言。

## 6. 交付

待提交文件：

- 新增：`src/astrophoto/change_log.py`、`tests/backend/test_change_log.py`、`tests/backend/test_operation_scheduler.py`
- 删除：`src/astrophoto/assets/change_log.py`、`src/astrophoto/equipment/change_log.py`、`src/astrophoto/system/operations.py`
- 修改：`src/astrophoto/database/manager.py`、`src/astrophoto/storage/operations.py`、`src/astrophoto/assets/{catalog,library,projects}/service.py`、`src/astrophoto/assets/direct_imports/writes.py`、`src/astrophoto/equipment/{devices,trains}/writes.py`、`tests/packaging/test_mcp_service_boundary.py`、`docs/architecture.md`

提交信息：`Consolidate storage, task and diagnostic ownership`

未解决事项：I-014（`preset` 分支死代码，Step 09 处理）、I-015（真实导入排队待 Step 05 验证）。

下一步依赖：Step 04 的素材、子帧与校准工具沿用本步的 `change_log.stage`/`queue` 与 `stage_equipment` 入口；`OperationScheduler` 的 `storage/operations.py` 位置是 Step 05 导入切换的起点。

回退影响：回退需同时恢复三个旧模块、数据库与六处业务调用方导入和设备暂存函数名，并同步测试和门禁。

## 补充复核

2026-12-12，基于 `111d8de7`。初轮交付数据保留，I-015 已补验。

- 混合事务先暂存项目、素材和设备事件，真实写库并 flush。提交后顺序为设备、项目、素材、通知。强制回滚后无记录、无事件、无通知。
- 同一任务在途重试 100 次，只重投一次，继承末次上下文。关库时同样的请求不重投。定向 pytest 54 通过，Ruff 通过。独立审查者 step03_closure 复核原提交和两份测试增量，无阻塞项。未重跑全量。
- 8188 隔离开发库，8765 MCP。首次 light 缺组合，在归属校验阶段被拒。改用临时相机与合成 dark 子帧。操作 e60cd4ac-17ac-4356-b6a9-7836ba5c2652 从 operation.queued 到 operation.transition completed，2 张全部成功。素材 ececd75b-8974-4f38-b5fb-7cd631cb93c3 的 asset.change 更新只含名称变化。设备创建与素材改名分别核对，未声称有设备改名接口。
- 经用户授权删除 Step03 probe group、临时子帧组和相机。删除日志 remaining_count=0、cleanup_pending=false，合成源文件已清理。
