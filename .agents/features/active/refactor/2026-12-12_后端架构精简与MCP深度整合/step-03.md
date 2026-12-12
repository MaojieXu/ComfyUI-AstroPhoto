# Step 03 · 整合存储、数据库与公共运行职责

- 依赖：[Step 02](step-02.md)。工具：0（公共能力步）。
- 目标：明确存储相位、租约、任务和通知所有者，删除数据库对两个业务日志模块的依赖，并把任务调度归还存储域。
- 初稿 `ff95a297`，复核 `49e3b5ba`。证据见 [report-s03](evidence/plan/report-s03-storage-tasks-diagnostics.md)。

## 1. 业务行为

### 1.1 谁做什么

本步不改变任何用户可见行为；调整依赖方向和文件归属，保持业务事件、通知顺序及任务调度语义。

| 角色 | 操作 | 当前结果 | 目标结果 |
| --- | --- | --- | --- |
| 维护者 | 开库 → 写设备 → 查会话日志 | 1 条 `equipment.change`，由 `equipment/change_log.py` 经 `database/manager.py` 调用 | 同一事件、同一字段，由根模块 `change_log.py` 发出 |
| 维护者 | 导入任务提交 → 关库 | `storage/operations.py` 通过 `system/operations.py` 的 `OperationScheduler` 调度 | 同一调度行为，调度器与任务同文件 |
| 维护者 | 读 `import` 图 | `database → assets`、`database → equipment`、`storage → system.operations` | 三条边消失 |

### 1.2 成功链对照

**变更通知（提交后）**

当前：`assets/library/service.py` `change_log.stage(...)`（`assets/change_log.py:7`）→ 写入 `session.info["asset_events"]` → 提交后 `database/manager.py:214-215` 调 `change_log.publish` 与 `asset_change_log.publish` → `system.runlog.record`。两套并行实现，键名不同（`asset_events` / `equipment_changes`），`database/manager.py:23-24` 因此依赖两个业务域。

目标：`src/astrophoto/change_log.py` 提供一次 `publish(session)`。保持先设备、后素材、最后由数据库管理器通知订阅者的顺序。

**任务调度**

当前：`storage/operations.py:17` 从 `storage` 反向导入 `system.operations.OperationScheduler`（37 行，唯一消费者）。
目标：`OperationScheduler` 并入唯一调用方 `storage/operations.py`，不再增加调度文件。

### 1.3 归属核查（本步的证据产出）

| 关注点 | 唯一所有者 | 证据 | 结论 |
| --- | --- | --- | --- |
| 组合根 | `app.py` `AstroPhotoRuntime` | `app.py:24-40` 装配 6 个业务服务与 `business_stops` | 保持；`storage/runtime.py` 不构造业务服务 |
| 开库相位 | `storage/lifecycle.py` | 8 个相位；相位只在内存，磁盘真相是 manifest/DB | 保持 |
| 租约 | `lifecycle.storage_request()` | Step 01 用 `_invoke` 取代旧 `equipment_lookup` 租约 | 不重复持有，按调用者核对 |
| 持久任务状态机 | `storage/operations.py` | `queued→preparing→importing→publishing→completed/failed/cancelled`；`(kind,key)` 幂等；`IMP-` 别名 | 保持；Step 05 复用 |
| 任务调度 | `storage/operations.py` | 在途去重，完成回调按请求重投，关闭期间禁止回调重投 | 保留原行为 |
| 任务历史压缩 | `storage/history.py` | 开库就绪后一次；成功 30 天/失败 90 天 | 保持 |
| 变更通知（UI） | `database/manager.py` | 每个触及 library 表的提交恰好 1 次 `astrophoto.library_changed` | 保持 |
| 变更日志（诊断） | 本步合并后的 `change_log.py` | 提交后 flush | 本步调整归属 |
| 诊断写入器 | `system/runlog.py` + `system/startup_log.py` | 唯一写入点；未注册事件名即拒写 | 保持 |
| 错误信封 | `core/errors.py` + `api/errors.py` | `StorageError`/`FailureEvidence`；HTTP 信封在 `api/errors.py` | 保持；`lifecycle` 的 `_public_failure`/`_failure_envelope` 只构造状态载荷，不生成 HTTP 响应 |

### 1.4 明确不做（连同理由）

| 项 | 理由 | 承接 |
| --- | --- | --- |
| 旧重置状态机（`storage/reset.py` 逐文件搬移 + `runtime/reset.json`） | 只有开库时按 `format_version == 2` 续跑可达，但 `require_idle`/`recovery_hints`/`reset_backup_status`/`committed_reset`/`complete_pending_reset` 仍被 `lifecycle.py` 复用 7 处；未经用户决定不删除 | [decision-list](decision-list.md) Q10 |
| `system/log_events.py` 的设备/业务字段白名单 | 它是诊断契约的一部分（`build_event` 按事件名校验 attrs）；下沉会给注册表加扩展点，属架构决策 | 本阶段按 Q-P6 保留 |
| `storage → system.runlog` 与 `system.schemas → storage.schemas` 的双向边 | 前者是存储写诊断事件，后者是状态载荷复用；消除它需要注入 seam 或拆 `system` 包 | 本阶段按 Q-P6 保留 |
| `catalog ↔ projects` 循环依赖 | 属素材与项目域的边界，由 Step 04/06 记录，不在公共层处理 | Step 04、06 |
| `/status`、`/storage` 每次读 `notices.json` 的轮询成本 | 属前端轮询策略，非本步范围 | 记录 |

## 2. 文件变化

### 2.1 新增

| 文件 | 内容 |
| --- | --- |
| `src/astrophoto/change_log.py` | `stage`/`queue`/`publish`（素材与项目）+ `stage_equipment`（设备与组合）+ 单一 `publish(session)` |

### 2.2 修改

| 文件 | From → To |
| --- | --- |
| `src/astrophoto/database/manager.py` | `:23-24` 两行导入 → 一行 `from .. import change_log`；`:214-215` 两次 `publish` → 一次 |
| `src/astrophoto/assets/catalog/service.py`、`src/astrophoto/assets/library/service.py`、`src/astrophoto/assets/projects/service.py`、`src/astrophoto/assets/direct_imports/writes.py` | 四处 `from .. import change_log` 改为 `from ... import change_log`，保留调用签名 |
| `src/astrophoto/equipment/{devices,trains}/writes.py` | `from .. import change_log` → `from ... import change_log`；`change_log.stage(session, "device"…)` → `stage_equipment(session, "device"…)` |
| `src/astrophoto/storage/operations.py` | 并入 `OperationScheduler` 类；删除 `from ..system.operations import OperationScheduler` |
| `docs/architecture.md` | 补充「变更日志归组合根同层、任务调度与任务状态机同文件」的职责说明（若该文档已有对应段落则只改事实性描述） |
| `tests/backend/test_library_notifications.py`、`test_runlog.py` | 若断言从哪个模块导入则同步；事件内容断言不变 |
| `tests/packaging/test_mcp_service_boundary.py` | 若把「`database` 不得导入业务域」纳入门禁，加一条检查 |

### 2.3 删除

| 文件 | 原因 |
| --- | --- |
| `src/astrophoto/assets/change_log.py`（36 行） | 并入根模块 |
| `src/astrophoto/equipment/change_log.py`（44 行） | 并入根模块 |
| `src/astrophoto/system/operations.py`（37 行） | 并入 `storage/operations.py` |

### 2.4 不修改

`storage/lifecycle.py`、`storage/reset.py`、`storage/root_rebuild.py`、`storage/recovery.py`、`storage/history.py`、`system/runlog.py`、`system/log_events.py`、`database/*_models.py`、任何 `SCHEMA_REVISION`。

## 3. 函数设计

### 3.1 `src/astrophoto/change_log.py`

| 符号 | 签名 | 行为 |
| --- | --- | --- |
| `stage` | `(session, event, stage_name, *, before=None, after=None, **attrs) -> None` | 原 `assets/change_log.py:7-25` 逐行迁移：`BUSINESS_LOG_FIELDS` 求差、`safe_equipment_value` 判可公开、写 `session.info["asset_events"]` |
| `queue` | `(session, event, stage_name, **facts) -> None` | 原 `:28-30`；`setdefault("asset_events", []).append(...)` |
| `stage_equipment` | `(session, entity_type, action, *, before=None, after=None) -> None` | 原 `equipment/change_log.py:8-43`，函数名加 `_equipment` 以免与 `stage` 混淆 |
| `publish` | `(session) -> None` | 按原顺序消费 `equipment_changes`、`asset_events`，保持事件名、来源、过滤和出错处理 |
| 模块常量 | — | 不新增；`BUSINESS_LOG_FIELDS`/`EQUIPMENT_LOG_FIELDS`/`safe_equipment_value` 仍从 `system.log_events` 导入 |

`database/manager.py:23–24,214–216` 中 `change_log` 来自设备域。用同笔事务同时暂存两类事件，提交后断言设备 → 素材 → 通知，回滚时三者均不出现。

### 3.2 `storage/operations.py`

| 符号 | 变化 |
| --- | --- |
| `OperationScheduler` | 从 `system/operations.py` 原样迁入（`submit`/`_done`，`copy_context`、`Lock`、`closing` 语义不变）；类的位置放在 `Operations` 定义之前 |
| 模块导入 | 删除 `from ..system.operations import OperationScheduler`；`from ..system import runlog` 保留 |

### 3.3 门禁

`tests/packaging/test_mcp_service_boundary.py` 增加：`src/astrophoto/database/` 不得导入 `astrophoto.assets`、`astrophoto.equipment`、`astrophoto.workflow`、`astrophoto.nodes`；`src/astrophoto/storage/` 不得导入 `astrophoto.system.operations`。反例各一条。

## 4. 测试脚本与业务目标

| 脚本 | 用例 | 业务目标 | 断言 | 替身/真实 | 命令 |
| --- | --- | --- | --- | --- | --- |
| `tests/backend/test_library_notifications.py` | 2 | 变更通知次数与时机 | 每个符合条件的写事务提交后 1 次通知，回滚 0 次；通知失败不误报写入 | 真实 | `uv run pytest tests/backend/test_library_notifications.py -q` |
| `tests/backend/test_runlog.py` | 9 | 日志回归 | 结构化事件、字段与脱敏保持一致，以实际事件名取证 | 真实 | `uv run pytest tests/backend/test_runlog.py -q` |
| `tests/backend/test_storage.py`、`test_storage_init.py`、`test_storage_reset.py`、`test_storage_lifecycle_*`、`test_storage_notices_recovery.py`、`test_storage_review.py`、`test_storage_failure_evidence.py` | 41+36+24+24+16+18+8 | 存储相位、租约、重置、通知 | 全部保留 | 真实 | `uv run pytest tests/backend -k storage -q` |
| `tests/backend/test_task_history.py` | 6 | 历史压缩 | 保留 | 真实 | `uv run pytest tests/backend/test_task_history.py -q` |
| `tests/integration/test_storage_api.py`、`test_storage_init.py`、`test_storage_reset.py`、`test_status_api.py`、`test_diagnostics.py` | 25+14+5+3+2 | HTTP 与状态 | 保留 | 真实 | `uv run pytest tests/integration -k "storage or status or diagnostics" -q` |
| `tests/packaging/test_error_catalog_translations.py` | 3 | 错误码词条 | 保留 | 静态 | `uv run pytest tests/packaging -q` |
| `tests/packaging/test_mcp_service_boundary.py` | +2 反例 | 新依赖方向 | 违规时报错 | 静态 | 同上 |

新增断言（本步验收核心）：

- 从项目环境以独立进程把 `src` 加入导入路径，导入 `astrophoto.database.manager`，用导入边与模块集合核对业务域依赖已移除。
- 一次设备写与一次素材写各产生 1 条 `*.change` 事件，字段与迁移前逐字段相同（可用会话日志快照比较）。
- 用事件屏障固定同一 ID 在途，重复 `submit` 不并发执行。验证 `retry=True` 合并重投、关闭期间 `_done` 不重投。已完成任务再次提交与数据库幂等另验。

## 5. 独立交付

### 5.1 实施顺序

1. 记录基线：现有事件的字段快照（设备、素材、项目各一条）。
2. `OperationScheduler` 迁入 `storage/operations.py`；跑存储与任务测试。
3. 新建根 `change_log.py`；先把 `database/manager.py` 改为单次 `publish`，再逐域改导入（每改一处跑一次定向测试）。
4. 删除两个旧模块与 `system/operations.py`。
5. 归属表与不做清单写入本文件（若实施中发现偏差，回写）。
6. 门禁与文档；按 5.2 验证。

### 5.2 验证命令

以下为定向检查，另须完成[全量检查](test-matrix.md#1-全量收集范围)与[统一闭环](plan-01-delivery-steps.md#每个-step-的交付条件)。

```sh
uv run pytest tests/backend -k "storage or runlog or task_history or notification" -q
uv run pytest tests/integration -k "storage or status or diagnostics" -q
uv run pytest tests/backend/test_library_notifications.py tests/backend/test_runlog.py -q
uv run pytest tests/packaging -q
uv run ruff check src tests scripts __init__.py
uv run pytest -q
```

真实宿主：重启 8188，分别记录创建、改名各自的事件，按操作编号对照基线。导入一个小目录，检查任务排队与状态变化。

### 5.3 独立审查重点

- `publish` 的两个键是否可能互相影响（一个 raise 是否会阻断另一个）；现有代码是否本来就有此风险。
- 是否有第三条 `session.info` 键被遗漏（`rg 'session.info\['`）。
- `OperationScheduler` 迁入后是否引入 `Operations.__init__` 顺序问题。
- 事件顺序与字段是否逐字段一致（对比基线快照）。
- 是否有测试依赖旧模块路径。

### 5.4 停止条件与回退

- 停止：诊断事件数量或字段变化；任务重复执行或漏执行；`database`/`storage` 出现新的反向依赖。
- 回退：本步删除 3 个文件，未提交时可整体还原；已提交后发现事件语义变化，暂停 Step 04 并按失败处理。

### 5.5 提交

- 消息：`Consolidate storage, task and diagnostic ownership`
- 暂存按 §2 逐文件核对，含四处素材、两处设备导入和三项删除。
