# report-05 · `src/astrophoto/storage/` 域分析与精简建议

只读分析。未修改源码、测试、文档；未执行 git 写操作；未新增依赖。
标注约定：**【事实】**有源码依据；**【推断】**由证据推得；**【建议】**方向性意见。

---

## 0 结论摘要

1. 【事实】`src/astrophoto/storage/` 实际为 **24 个文件、6202 行**（`wc -l` 统计，含 `__init__.py` 5 行），不是任务描述的 22 文件 / 4100 行。行数分布：`reset.py` 778、`lifecycle.py` 670、`node_results.py` 509（与任务一致）。
2. 【事实】目录内同时存在**两代重置状态机**：`root_rebuild.py`（整根改名，日志 `<root>.reset.json`，由 `StorageLifecycle.reset` 使用）与 `reset.py`（逐文件搬移/复制，日志 `runtime/reset.json`，当前唯一生产调用点是开库续跑，`lifecycle.py:64`）。后者的 778 行不在现行重置链路上。
3. 【事实】`lifecycle.py` 不只是状态机：它还承载 HTTP 语义的错误映射（`lifecycle.py:34-51`、`89-125`、`128-133`）与通知投影（`lifecycle.py:198-225`）；`runtime.py` 同时是组合根、初始化器、布局自检、设置写入口、快照聚合和关闭器（`runtime.py:96-103`、`105-180`、`192-309`、`311-328`、`330-347`、`353-393`）。
4. 【事实】"根协调 → 目录/身份 → 运行时装配"三段的**锁与租约所有权分散但可追踪**：根租约 `root_rebuild.acquire_root_lock` 最终落在 `StorageRuntime.coordination_lock`；实例锁与宿主锁由 `data_root.py` 交给运行时；bootstrap 锁是短持有（`runtime/locks/bootstrap.lock`）。见 §2.5。
5. 【事实】重复实现集中在四类：**"单链接普通文件"校验（26 处 `st_nlink` 比较、14 个文件）**、**默认 settings 字面量（3 份）**、**数据库发布/校验（2 套）**、**空闲空间计算（3 处口径）**。见 §4.2。
6. 【建议】storage 应按"根/租约、目录与身份、数据库引导、生命周期相位、重置（单套）、位置与配额、缓存与节点结果、文件原语、作业"重新划 9 个边界，其中**锁、租约交接、失败清理、外部文件操作**四条必须保留为独立边界（§5.1）。

---

## 1 职责清单

入边 = `src/` 内（不含本文件自身）首个 import 该模块的文件数，`__init__`/测试不计。

| 文件 | 行数 | 真实职责（一句） | 状态机 / 生命周期阶段 | src 入边 |
| --- | --- | --- | --- | --- |
| `__init__.py` | 5 | 包级重导出 `StorageRuntime`（`__init__.py:3`） | 无 | — |
| `lifecycle.py` | 670 | 开/关/重试/重置的相位编排 + 错误→公开语义映射 + 通知投影 | 全相位机（`not_open…closed`，`lifecycle.py:30-31`） | 2（`host/bootstrap.py:15`、`storage/schemas.py:8`） |
| `data_root.py` | 292 | 固定用户根的协调记录与三把锁（catalog/instance/host），拒绝旧搬迁登记 | 开库前置（A） | 1（`lifecycle.py:58,230,237`） |
| `initializer.py` | 208 | 目录、manifest、工作区/缓存 marker、bootstrap 锁、库文件存在性 | 开库前置与首建（A/B） | 9 |
| `layout.py` | 141 | 固定目录的纯声明与"按阶段 prepare" | A（开库）/ D（`storage_recovery`） | 2（`initializer.py:13`、`reset.py:31`） |
| `runtime.py` | 393 | 运行时组合 + 初始化序列 + `ensure_layout` 自检 + 设置写入口 + 快照 + 关闭 | B/C（装配与关闭） | 2（`app.py:19`、`storage/__init__.py:3`） |
| `config.py` | 123 | `config/settings.json` 的唯一 schema 与读/写（revision 校验） | 横切（各写入口） | 38（含 `core/config` 混淆，实际 storage/config ≈12） |
| `locations.py` | 447 | 工作区登记、身份证据、状态判定、workspace 租约、空闲写入检查 | A（`ensure_default`）/ E（租约） | 6（storage 内 5 + `assets/library/workspace_delete.py:15`） |
| `capacity.py` | 215 | 卷与位置的配额、预留（`Reservation`）、导入目标准入 | B（装配）/ E（配额） | 1（`runtime.py:21`） |
| `cache.py` | 343 | 缓存身份、条目锁、预算、scratch 租约、清理 | B（`initialize_node_cache`）/ F / C（`clear_after_session`） | 1（`runtime.py:20`） |
| `node_results.py` | 509 | 节点结果命名空间、版本发布、退休、读者租约 | F | 3（`cache.py:20`、`runtime.py:31`、`workflow/execution/inputs.py:12` 等） |
| `operations.py` | 395 | 持久作业行与跨进程执行锁、调度、状态/回执查询 | E | 2（`runtime.py:33`、`assets/imports/service.py:21`） |
| `history.py` | 144 | 终态任务元数据精简（保留摘要，删明细） | B 末尾（`app.py:83`） | 1（`app.py:18`） |
| `import_planner.py` | 297 | 导入目标选择、物理盘 lane、文件名/路径长度校验 | E（非生命周期） | 7（全部 `assets/`） |
| `manager.py` | 117 | 受检路径上的复制、指纹、发布、清理等文件原语 | G（原语层） | 21 |
| `paths.py` | 151 | 路径校验、卷识别、重叠判定、目录列举（3 个符号从 `core.paths` 重导出） | G | 34 |
| `aggregation.py` | 82 | 把输入展开为不可变快照并复制到临时目录（返回租约） | 节点执行输入准备（非生命周期） | 1（`workflow/execution/inputs.py:10`） |
| `recovery.py` | 192 | 首建数据库引导、数据库恢复发布（guard）、待删标记计数 | A（首建）/ 恢复链 | 2（`runtime.py:34`、`lifecycle.py:575`） |
| `root_rebuild.py` | 122 | 整根改名备份 + 重建日志 + 根租约（`acquire_root_lock`） | D（现行重置） | 1（`lifecycle.py:23`） |
| `reset.py` | 778 | 旧版逐文件重置状态机（v1 搬移 / v2 复制+摘要）+ 整库重建实现 | D（仅续跑旧日志时可达） | 2（`lifecycle.py:59`、`schemas.py:10`） |
| `notices.py` | 118 | 持久、可单独确认的存储通知 | A（创建/恢复通知）/ 重置后发布 | 2（`lifecycle.py:199`、`runtime.py:32`） |
| `routes.py` | 166 | HTTP 路由表 + 单表达式转发 | H（传输层） | 1（`api/routes.py:11`） |
| `schemas.py` | 261 | HTTP 传输模型（Pydantic） | H | ≈4（`storage/routes.py:7`、`system/schemas.py:8`） |
| `workspace_state.py` | 33 | 错误码集合 + `coded()` 单行判定 | G（共享词汇） | 7 |

---

## 2 调用链

### 2.1 开库 `POST /astrophoto/v1/storage/open`

【事实】逐段证据：

1. 路由声明：`storage/routes.py:123-125`（`requires_storage=False`、`auth="storage_open"`、status 200/202）。
2. 分发：`api/dispatch.py:369-384` `storage_scope` —— `requires_storage=False` 分支只读 `runtime.storage`（**不加请求租约**）；`api/dispatch.py:418` `target = service if spec.requires_storage else runtime.lifecycle`。
3. handler：`storage/routes.py:37-38` → `StorageLifecycle.open`（`lifecycle.py:260-271`）：相位互斥 `closing/closed`、`resetting`，然后 `_start_locked`（`lifecycle.py:249-258`）起线程 `_finish_open`。
4. 根租约：`lifecycle.py:563` `acquire_root_lock(self._root)`（`root_rebuild.py:14-28`，锁文件 `<root>.lock`，`timeout=0` → `STORAGE_BUSY`）。
5. 续跑判定：`lifecycle.py:564-573` `rebuild_record_path(...).exists()` → `prepare_rebuild`（`root_rebuild.py:58-115`）。
6. 资源工厂：`lifecycle.py:584` `self._open_resources()` = `host/bootstrap.py:54-56` 的 lambda → `lifecycle.open_storage_resources`（`lifecycle.py:54-77`）。
7. 旧重置日志续跑：`lifecycle.py:62-64`（仅 `format_version == 2` 且 `committed_reset` 为 None 时调 `reset_storage`）。
8. 根协调：`lifecycle.py:71` `DataRoots(root, expected_root=root).open(root, initialize)` → `data_root.py:225-292`：
   - `236` catalog 锁（`config/root-catalog.lock`，`data_root.py:76-77`，`timeout=5`）；
   - `238-239` 首次 `_provision`（写 `config/roots.json`，`data_root.py:181-188`）；
   - `243-245` 播种 manifest；
   - `247` 实例锁（`config/<instance>.lock`，`timeout=0`，「already open」→ `STORAGE_BUSY`，`data_root.py:196-208`）；
   - `252` `ensure_top_level_directories`（`initializer.py:106-108`）；
   - `262` 宿主锁（`runtime/locks/host.lock`）；
   - `263` `_clear_active_transfer_marker`（`data_root.py:211-223`）；
   - `264` `factory(path)`。
9. 初始化：`runtime.py:105-117` → `120-180`：`124 acquire_bootstrap_lock`（`initializer.py:52-57`，`runtime/locks/bootstrap.lock`，`timeout=5`）；`127` manifest；`130` `ensure_data_root`；`133` settings；`136` `require_initialized_database`；`138` `_restore_settings`；`143-147` 数据库与 `bootstrap_database`（`recovery.py:32-65`）。
10. 装配：`runtime.py:150-157`（构造见 `runtime.py:96-103`：`WorkspaceRegistry`/`VolumeCapacity`/`CacheManager`/`NodeResultStore`/`Operations`；`ensure_default`；`capture_existing_identities`；`require_default_workspace`；cache 初始化）。
11. 组合根：`app.py:53-60` + `app.py:73-85`（业务恢复、`operations.recover`、`compact_tasks`）。
12. 收尾：`lifecycle.py:585` `_settle_pending_reset`；`586-587` `on_ready`（`host/bootstrap.py:69-81`，日志迁回）；`590-591` `publish_notices`；`597-598` `ready`；`600` `storage.coordination_lock = lease`（根租约移交运行时）。
13. 复核与失败清理：`lifecycle.py:73-77` 再读 settings；失败走 `_cleanup_failed_open`（`lifecycle.py:80-86`）。

### 2.2 关库

【事实】

1. 宿主入口 `host/extension.py:128-147` → `StorageLifecycle.close`（`lifecycle.py:651-670`）。
2. `lifecycle.py:652` 关库串行锁；`656` 置 `closing`；`661` `wait_for(_notice_writes == 0 and _requests == 0)`；`663` 等开库线程结束；`666` `storage.close()`。
3. `runtime.py:353-393`：`362-377` 按序停止 `business_stops` + `operations`（首个失败上抛、后续记日志）；`378-380` `node_results.close()`、`cache.clear_after_session()`；`381` 数据库 dispose；`382-388` 释放 `root_lock`/`instance_lock`/`coordination_lock`（`retain_coordination=True` 时不释放，供重置交接）。
4. 分支：`operations.py:301-325`（`startup_failure` 走 `cancel_futures`，否则先标 `cancel_requested` 再收敛）、`node_results.py:293-298`（读者/使用者未清零则 `STORAGE_BUSY`）、`cache.py:298-316`（按 `session_path`、`settings.path`、`former_paths` 清理，失败记录延后）。
5. 请求租约计数：`api/dispatch.py:379` → `lifecycle.storage_request`（`lifecycle.py:320-334`）递增/递减，关库与重置都在 `661`/`292` 等待归零。

### 2.3 数据根搬迁（现状）

【事实】现行代码**没有搬迁实现**，只剩三条拒绝/保护路径：

- `data_root.py:21` `ROOT_LINK = config/root-link.json`；`data_root.py:31-33` 存在即 `RECOVERY_REQUIRED`（"是 relocation link"）。
- `data_root.py:93-102` 活动登记与固定根不一致 → `RECOVERY_REQUIRED`（"differs from the fixed user directory"）。
- `runtime.py:111-112` 与 `runtime.py:196`：`runtime/root-transfer.json`（`initializer.py:18`）视为旧快照；`data_root.py:211-223` 在持锁下清理该标记。

历史依据：`.agents/features/completed/refactor/2026-12-05_离线数据根搬迁命令的去留/log.md:7`（`plan/move/rollback`、`StorageLifecycle.relocate` 与 `relocating` 阶段已移除）与同文件 `log.md:20`（保留 `root-link` 拒绝与 `root-transfer` 保护）。

【事实】唯一"整根搬移"行为发生在重置里：`root_rebuild.py:95` `rename_noreplace(root, backup)`（把整个数据根改名为 `<root>.backup-N`），`root_rebuild.py:53-55` 把日志放在根外（`<root>.reset.json`），`root_rebuild.py:118-122` 成功后删除日志。这是备份+重建，不是产品级搬迁能力。

### 2.4 重置 / 重建

【事实】现行链路（整根改名）：

1. `storage/routes.py:129-131` `POST /storage/reset` → `storage/routes.py:45-46` → `lifecycle.py:273-318`。
2. 前置：`277-278` 配置错误；`280-286` 相位与 `_attempt` 互斥；`290-292` 置 `resetting` 并等待请求/通知写归零（fence 新请求）；`295` `require_idle`（`reset.py:48-59`，读 `StorageOperation` + `check_idle_workspace_writes`）。
3. 线程 `_finish_reset`（`lifecycle.py:343-396`）：`355` `close(retain_coordination=True)`；`356` 取走根租约；`362` `prepare_rebuild(start=True)`；`364` `_open_resources()` 重新初始化；`366` `on_ready`；`368` `publish_notices`；`369` `complete_rebuild`；`370` 租约交回新运行时。
4. 失败：`372-379` `_cleanup_failed_open` + 把租约挂到未关闭运行时；`380-393` 无论成败释放剩余租约；`398-419` 结果落地（`waiting_user` / `waiting_retry`）。
5. 中断续跑：`lifecycle.py:564-573`（开库检测 `<root>.reset.json` 后 `prepare_rebuild` 续跑），`root_rebuild.py:88-115` 用 `original`/`replacement` 目录身份做不变式核对。

【事实】旧链路（逐文件）：

- 日志 `runtime/reset.json`（`reset.py:35`），写入点唯一为 `reset._save_marker`（`reset.py:548-549`）。
- 唯一生产调用 `lifecycle.py:64` `reset_storage(path)`（开库续跑）；其余调用在测试（`tests/backend/test_storage_reset.py:99,132,147,163,190,205`）。
- 该链路另有 `_settle_pending_reset`（`lifecycle.py:488-504`）与 `_interrupted_reset_failure`（`lifecycle.py:506-536`）在开库时读取同一日志。
- 【推断】由于现行 `lifecycle.reset` 从不写 `runtime/reset.json`，`reset.py` 只有在"上一版本写入过该日志"的现场才会被触发；它现在实质上是**旧版本的续跑兼容层**，而 `lifecycle.py` 仍为它保留了开库分支与三条诊断分支。

### 2.5 锁、租约、失败清理的实际所有者

【事实】

| 资源 | 创建者 | 持有者 | 释放点 |
| --- | --- | --- | --- |
| 根协调租约 `<root>.lock` | `root_rebuild.py:14-28` | `StorageRuntime.coordination_lock`（`lifecycle.py:600`；重置取走 `lifecycle.py:356`） | `runtime.py:386-388`；`lifecycle.py:392-393`/`379` |
| 实例锁 `config/<instance>.lock` | `data_root.py:196-208` | `StorageRuntime.instance_lock`（`data_root.py:265`） | `runtime.py:384-385`；`data_root.py:288-291` |
| 宿主锁 `runtime/locks/host.lock` | `data_root.py:262` | `StorageRuntime.root_lock`（`data_root.py:266`） | `runtime.py:382-383`；`data_root.py:288-289` |
| catalog 锁 `config/root-catalog.lock` | `data_root.py:76-77` | 上下文内（`data_root.py:236`、`132`） | 上下文退出 |
| bootstrap 锁 `runtime/locks/bootstrap.lock` | `initializer.py:52-57` | 短持有：`runtime.py:124`、`notices.py:92,108`、`locations.py:200-201`、`recovery.py:72` | 退出 `with` |
| workspace 租约 `runtime/locks/workspace-<id>.lock` | `locations.py:203-224` | `ensure_layout`（`runtime.py:295`）、`validate/update`（`locations.py:372,395`） | 上下文退出 |
| 缓存条目/scratch 锁 | `cache.py:288`、`cache.py:155-157` | 读/删/scratch 期间 | 上下文退出 |
| 作业执行锁 `runtime/locks/operation-<id>.lock` | `operations.py:329` | 单次 worker | `with lock` |
| 请求租约（进程内计数） | `lifecycle.py:320-334` | 分发器 `api/dispatch.py:379` | 请求结束 |
| 节点结果读者/使用者（进程内） | `node_results.py:239-292` | `store._users` / `_readers` | 上下文退出 |

【事实】失败清理所有者有三处，靠异常属性传递：

- `data_root.py:274-292`：`service.close(startup_failure=True)`，失败则 `retain_for_cleanup()` 并把运行时挂到 `exc._astrophoto_unclosed_runtime`。
- `runtime.py:169-180`、`app.py:61-70`：同类处理（`retain_for_cleanup` + atexit，`runtime.py:182-190`）。
- `lifecycle.py:80-86`、`601-606`：把失败打开的运行时和租约"过继"给下一个持有者（`_cleanup` 字段），避免孤儿锁。

---

## 3 状态机归属

### 3.1 文件边界与真实职责的一致程度

【事实】部分一致，部分按"动作"而非"状态"切割：

- 一致：`layout.py`（声明）与 `initializer.py`（动作）都必须存在，且 `initializer` 无自己的持久状态——它操作的是 manifest/marker，这些状态归 `data_root.py` 与 `runtime.py` 解释（`data_root.py:55-74`、`runtime.py:192-199`）。
- 不一致：`lifecycle.py` 的 `_public_failure`（`89-125`）、`_failure_envelope`（`128-133`）、`_PUBLIC_MESSAGES`（`34-51`）是**HTTP/公开错误语义**，与相位机无耦合，却和状态机同文件 670 行。
- 不一致：`lifecycle._with_notices`（`198-225`）把通知读取、`reset_backup_status` 合并、`record_background` 记录混在一个视图方法里，实际拥有者是 `notices.py` 与 `reset.py:427-430`。
- 不一致：`runtime.snapshot`（`330-347`）直接调用私有 `self.capacity._location_balance`（`runtime.py:338`），而 `import_planner.plan_import` 也外部调用 `runtime.capacity._balance` / `_location_balance`（`import_planner.py:261,266`）——容量口径的"私有实现"被三处外部依赖。

### 3.2 同一状态机被切成多段的文件

【事实】现行开库状态机被切成 5 段，段间靠隐式时序衔接：

1. `data_root.py`（根协调段，`open` 内 `236-273`）；
2. `initializer.py` + `layout.py`（目录与身份段，`runtime.py:127-147` 调用）；
3. `runtime.py`（装配段，`96-103`、`150-157`）；
4. `lifecycle.py`（相位段，`550-649`）；
5. `app.py`（业务恢复段，`73-85`）。

【推断】这不是"同一状态机的多个文件"，而是**同一条启动流水线的多个阶段**，分段本身合理；真正的"同状态机被切碎"是重置：

- 重置的相位状态在 `lifecycle.py`（`_phase="resetting"`、`_reset` 字典 `lifecycle.py:291`）；
- 重置的持久状态在 `root_rebuild.py`（`<root>.reset.json`）；
- 重置的备份/重建逻辑在 `root_rebuild.py`（122 行）；
- 重置的"可续跑"诊断在 `reset.py`（778 行，另一份日志）；
- 重置的对外字段在 `schemas.py:48-60`（`StorageReset`）。

【事实】两套日志互不读取：`root_rebuild.rebuild_record_path`（`root_rebuild.py:53-55`）与 `reset._marker_path` → `runtime/reset.json`（`reset.py:192-193`）。`lifecycle.py:564` 判断前者的存在，`lifecycle.py:492,512` 读取后者。

### 3.3 为独立性拆开但共享同一份状态

【事实】证据逐条：

1. **"库是否已打开"有三分表述**：`lifecycle._phase`（`lifecycle.py:153`）、`runtime.closing/_closed`（`runtime.py:86-89`）、`roots.json` 的 `opened`（`data_root.py:265-272`）。同一事实三处维护。
2. **`DataRoots` 被按调用点重复构造**：`lifecycle.py:71`、`232`、`239` 各新建一次，而没有在 lifecycle 上持有一个实例（`DataRoots.__init__` 还会做 `canonicalize_root` 与 `root-link` 检查，`data_root.py:26-33`）。
3. **`WorkspaceRegistry` 四处新建**：`runtime.py:56`（恢复 settings）、`runtime.py:96`（运行时）、`recovery.py:95`（备份校验）、`reset.py:734`（重建库写登记），共享的 `_known_evidence`/`host_temp` 状态在非运行时的三处为空（`locations.py:64-69`）。
4. **settings 在同一开库中校验 4 次**：`data_root.py:251`、`data_root.py:257`、`lifecycle.py:73`、`runtime.py:199`（另加 `runtime.py:132-133` 的创建分支）。
5. **工作区身份字面量两份**：`locations.py:71-72` 与 `reset.py:339-341`（`{"format_version", "instance_id", "workspace_id"}`）。
6. **工作区路径规则两处**：`locations.py:290`（`root/"storage"`）与 `reset.py:313-314`（`storage-recovery/Local-<id>`）、`reset.py:364-365`（名字回退为 `"Local"`）。

### 3.4 重复出现的前置检查

【事实】

- `check_data_root` 4 处调用：`initializer.py:113`、`data_root.py:166`、`data_root.py:261`、`runtime.py:110`。
- `require_no_database_recovery_guard` 5 处：`initializer.py:33,38`、`recovery.py:33,75`、`reset.py:146`。
- `require_empty_database_target` 6 处（storage 内）：`recovery.py:43,50,77,133`、`reset.py:727,743`。
- `manifest["initialized"]` 判定 6 处：`initializer.py:162`、`locations.py:285`、`recovery.py:122`、`reset.py:144`、`reset.py:228`、`runtime.py:128,194`。
- `storage_directory_exists`（`initializer.py:67-77`）与 `layout._directory_exists`（`layout.py:108-117`）语义相同、错误码相同、提示语不同。

---

## 4 冗余与重复清单

### 4.1 纯转发 / 重导出 / 单调用方 / 单行包装

【事实】

| 对象 | 证据 | 入边 |
| --- | --- | --- |
| `paths.py` 的 3 个重导出 | `paths.py:10`、`12-16`（`checked_path`、`rename_noreplace`、`retry_windows_file_operation` 全部来自 `core.paths`） | 34 个文件从 `storage.paths` 取用，但同时存在直连 `core.paths`：`root_rebuild.py:10`、`database/manager.py:21`、`system/startup_log.py:14` → **同一符号两个导入源** |
| `storage/__init__.py` | `__init__.py:3` 单行重导出 | 1（`app.py` 实际直接用 `storage.runtime`） |
| `workspace_state.py` | `workspace_state.py:9-33`：5 个 `frozenset` + `coded()` 单行 | 7，属共享词汇，可并入 `core/errors` |
| `aggregation.py` | 82 行，唯一入边 `workflow/execution/inputs.py:10`；职责是把执行输入复制成快照（`aggregation.py:56-82`） | 1 |
| `history.py` | 144 行，唯一入边 `app.py:18`；内容是任务表精简（`history.py:112-144`） | 1 |
| `root_rebuild.py` | 122 行，唯一入边 `lifecycle.py:23`；与 `reset.py` 同属重置域 | 1 |
| `recovery.pending_deletion_cleanup` | `recovery.py:170-192`，唯一入边 `runtime.py:346`（快照字段） | 1 调用点 |
| `manager.verify_staged` | `manager.py:76-80`，唯一调用者 `manager.py:70`（同文件内） | 1 |
| `routes.py` 单表达式转发 | `26-27`、`37-38`、`41-42`、`45-46`、`49-50`、`53-54`、`57-58`、`70-71`、`74-75`、`91-92`、`99-100`、`103-104`、`107-108` | 各 1（路由表内） |

【推断】`routes.py` 的转发函数是路由表要求可调用的形态，本身不是可删的中间层；但它把 `lifecycle`/`service` 的方法名机械搬了一遍，真正的转换逻辑只在 `18-23`（snapshot）与 `61-67`（settings 字段映射）两处。

### 4.2 重复实现对

【事实】

**A. 路径解析**

| 对 | 证据 | 说明 |
| --- | --- | --- |
| `core.paths.checked_path` / `storage.paths` 重导出 | `core/paths.py:48-72`；`storage/paths.py:10,12-16` | 定义只一处，但导入源两处（见 4.1） |
| `paths.canonicalize_root` / `reset._backup_parent` | `paths.py:47-54` vs `reset.py:387-394` | 后半重复了 home/系统目录/网络卷三项检查与 `ensure_local_volume` |
| `paths.overlaps` / `paths.validate_no_overlap` | `paths.py:57-58` vs `paths.py:81-84` | 同一判定两层包装，调用点仍混用（`data_root.py:217` 用 `overlaps`） |
| `locations.candidate` / `cache._open_path` | `locations.py:251-271` vs `cache.py:55-57` | 两处都做 `validate_no_overlap` + `allowed = root/DEFAULT_CACHE` |
| 文件名/路径长度校验 | `import_planner.py:21-31` vs `core/paths.py:56-59` | 非法字符与保留名判断重叠，但阈值口径不同（510/255 vs 无长度） |

**B. 容量计算**

| 对 | 证据 | 说明 |
| --- | --- | --- |
| 空闲空间三处口径 | `manager.py:35-40`（`disk_usage.free < size`）、`capacity.py:66`（`free`/`available`）、`locations.py:348-349`（`total`/`free`） | `INSUFFICIENT_DISK_SPACE` 在两个地方生成（`manager.py:38`、`capacity.py:127`） |
| 预算检查两层 | `cache.py:110-114`（settings 配额 + `choose_space`）vs `capacity.py:124-132`（卷配额 + 可用字节） | 缓存不经 `capacity`，两套配额并存 |
| 私有口径外泄 | `runtime.py:338`、`import_planner.py:261,266` 调 `capacity._balance`/`_location_balance` | 说明容量只有一个实现者，但接口是私有的 |

**C. 配置读写**

| 对 | 证据 | 说明 |
| --- | --- | --- |
| revision 校验两次 | 调用方 `runtime.py:314-316`、`locations.py:402-405`、`cache.py:263-265`；被调方 `config.py:117-119` 再读再比 | 每次写入多一次全量读+校验 |
| 默认 settings 字面量 3 份 | `initializer.py:164-171`、`runtime.py:63-68`、`reset.py:691-696` | 缺 `preview`/`software`/`volume_quotas` 的同一份骨架 |
| 设置写入入口 5 个 | `runtime.py:326`、`locations.py:412`、`capacity.py:202,214`、`cache.py:271,284`（+ `assets/library/workspace_delete.py:48`、`host/integration.py:71`、`astrophoto_software/siril/software.py:106`） | 每个入口自己 `load → mutate → write` |

**D. 缓存租约**

| 对 | 证据 | 说明 |
| --- | --- | --- |
| 4 类文件锁各自拼路径 | `locations.py:206`、`cache.py:156`、`cache.py:288`、`operations.py:329` | 都在 `runtime/locks/` 下，但命名与 `thread_local` 参数各不相同（`data_root.py` 用 `thread_local=False`，`cache.py:156` 用 `not shared`） |
| 锁文件安全检查 5 份 | `initializer.py:55-56`、`data_root.py:82-83`、`root_rebuild.py:19-21`、`runtime.py:292-294`（+ `data_root.py:79-84` 自身） | 同一"普通文件且单链接"规则，错误码不一致（`INVALID_STORAGE_PATH` vs `RECOVERY_REQUIRED`） |
| `ensure_layout` 与 `lease` 并行校验 | `runtime.py:291-294` 校验后在 `295` 再 `lease` | 同一文件被两次检查 |

**E. 通知**

| 对 | 证据 | 说明 |
| --- | --- | --- |
| `notices.py` 唯一 owner | `notices.py:65-117`；读取 `19-54`、写入 `57-62` | 无第二份实现 |
| "pending" 语义两份 | `notices.py:75`、`notices.py:80-86` vs `lifecycle.py:291,371,569,594` + `reset.py:427-430` | 通知的"未发布"与重置回执的"未完成"共用词不同源 |

**F. 其他高重复片段**

| 对 | 证据 |
| --- | --- |
| "读单链接普通 JSON"7 份 | `data_root.py:38-49`、`config.py:103-112`、`initializer.py:138-155`、`notices.py:19-28`、`locations.py:82-105`、`reset.py:377-384`、`root_rebuild.py:61-86` |
| 目录身份 `[dev, ino]` 两套 | `root_rebuild.py:31-39` vs `reset.py:412-416` |
| "目录存在且是目录"三套 | `layout.py:108-117`、`initializer.py:67-77`、`reset.py:377-384` |
| 数据库发布两套 | `recovery.py:32-65` + `recovery.py:127-147`（guard 机制）vs `reset.py:725-751`（`created_identities` 机制） |
| 数据库内容校验两套 | `recovery.py:105-117,150-167` vs `reset.py:761-773` |
| `st_nlink` 比较 26 处 | `cache.py:83,209,228,330`、`config.py:106`、`data_root.py:42,82`、`initializer.py:55,91,145,184`、`locations.py:88`、`manager.py:109`、`node_results.py:412`、`notices.py:25`、`recovery.py:55,78,153,186`、`reset.py:86,298,354,382`、`root_rebuild.py:19,74`、`runtime.py:292` |

【推断】`st_nlink` 与"单链接普通文件"检查是这个域里唯一真正横切的校验规则，却被复制了 26 次；这是当前最大的可收敛重复点。

---

## 5 目标划分建议

### 5.1 必须保留的独立边界（不可合并）

【建议】以下四条是正确性边界，重排文件时必须各自有明确所有者：

1. **锁（跨进程互斥）**：根租约（`root_rebuild.py:14-28`）、实例锁（`data_root.py:196-208`）、宿主锁（`data_root.py:262`）、bootstrap 锁（`initializer.py:52-57`）、workspace/缓存/作业锁（`locations.py:206`、`cache.py:156,288`、`operations.py:329`）。建议收敛为一个 `locks.py`，对外只暴露"申请/检查/命名"三个入口，锁文件安全检查只写一次。
2. **租约交接**：`coordination_lock` 的三次移交（`lifecycle.py:356`、`370`、`600`）与请求计数（`lifecycle.py:320-334`）是关库/重置不撕裂的唯一保证，必须与相位机同文件。
3. **失败清理链**：`_astrophoto_unclosed_runtime` 的传递（`data_root.py:281`、`runtime.py:179`、`lifecycle.py:377,604`）与 `retain_for_cleanup`（`runtime.py:182-190`）必须成套，跨三个文件分散是当前可读性最差的部分之一。
4. **外部文件操作**：`manager.py` 的 `stage_copy`（`43-73`）、`publish_object`（`92-102`）、`remove_stage`（`105-111`）是唯一的 fsync/rename-noreplace 契约点；`node_results._publish`（`459-489`）与 `reset._prepare_copy_backup`（`473-536`）各自重写了 ren/回滚，建议统一到 `manager`。

### 5.2 建议的目标文件划分

【建议】（仅方向，不含迁移步骤）

| 目标文件 | 来源 | 约计行 | 边界理由 |
| --- | --- | --- | --- |
| `root.py` | `data_root.py` + `root_rebuild.py` + 锁定/登记判定 | ~380 | 一个所有者管"根在哪、被谁锁、能否接管"；根租约与根改名天然同域 |
| `locks.py`（新增） | 抽出 5 处锁文件检查 + 4 类锁命名 | ~120 | 消除 §4.2 D 的重复，锁规则只写一次 |
| `bootstrap.py` | `layout.py` + `initializer.py` | ~330 | 固定目录声明与准备、manifest/marker 是同一"首建身份"职责 |
| `db_bootstrap.py` | `recovery.py` + `reset.py:687-773` | ~280 | 建库/发布/guard/校验只保留**一套**；当前两套（§4.2 F）必须二选一 |
| `lifecycle.py` | `lifecycle.py` 相位机 + `storage_request` | ~330 | 只保留相位、租约、重试、请求计数 |
| `lifecycle_errors.py`（或并入 `api/errors.py`） | `lifecycle.py:34-51,89-133` | ~110 | 公开错误映射属传输语义，不属相位机 |
| `reset.py` | `root_rebuild.py` 语义 + `reset.py` 中仍被使用的 `recovery_hints`/`require_idle` | ~250 | 只保留整根改名这一套状态机 |
| `locations.py` | `locations.py` + `capacity.py` | ~600 | 位置登记、身份、状态与配额都按"位置"归属；`capacity` 的私有口径（`_balance`）应升为公开接口，去掉 `runtime.py:338`、`import_planner.py:261,266` 的私有调用 |
| `cache.py` | `cache.py` + `node_results.py` | ~800 | 两者共享 `runtime/cache` 与预算（`cache.py:120-129` 的 `node_budget` 被 `node_results.py:337,376,387` 使用；`node_cache_bytes` 反向被 `cache.py:118` 使用），拆开只会造成双向依赖 |
| `fs.py` | `manager.py` + `paths.py` 非重导出部分 | ~300 | 文件原语与路径校验；删除 `storage.paths` 的 3 个重导出，统一从 `core.paths` 导入 |
| `jobs.py` | `operations.py` + `history.py` | ~520 | 持久作业与其保留策略同域 |
| `routes.py` / `schemas.py` | 保留 | 166 / 261 | 传输层，不动 |
| `workspace_state.py` | 并入 `core/errors.py` | — | 33 行纯常量 + 单行判定 |

【推断】按上表从 24 个文件收敛到 12~13 个，行数总量基本不变（约 6000），删除的是旧重置状态机（`reset.py` 约 490 行旧日志逻辑）、重复的库发布（约 60 行）与重导出/常量壳（约 40 行）。

### 5.3 风险与需要用户确认的点

【建议】

1. **删除旧重置状态机需要授权**：`reset.py` 的 v1/v2 日志续跑（`reset.py:172-177`、`519-627`、`643-663`）属于"看起来有意保留"的兼容逻辑，AGENTS 要求删除前核对授权。稳妥做法是保留"检测到旧日志即 `RECOVERY_REQUIRED` + 人工处置"的最小拒绝路径，删除逐文件搬移/重建实现。
2. **`lifecycle.reset` 与 `reset.reset_storage` 的失败语义不同**（前者整根改名，后者逐文件可回滚 `reset.py:643-663`）；合并前要确认是否需要"部分回滚"能力。
3. **锁文件检查统一后错误码会变化**：现状 `INVALID_STORAGE_PATH`（`initializer.py:56`）与 `RECOVERY_REQUIRED`（`runtime.py:293`）并存，统一会影响前端/错误目录（`core/error_catalog.py`）与既有测试断言，需单独核对。
4. **`cache` 与 `node_results` 合并**会改动大量测试导入（`node_results` 有 45 个测试文件导入 `NodeResultStore`），建议保留 `NodeResultStore` 导出名以降低迁移成本。

---

## 附：覆盖范围与未覆盖项

【事实】已完整阅读：`lifecycle.py`、`reset.py`、`runtime.py`、`data_root.py`、`initializer.py`、`root_rebuild.py`、`recovery.py`、`locations.py`、`cache.py`、`capacity.py`、`operations.py`、`node_results.py`、`notices.py`、`manager.py`、`paths.py`、`layout.py`、`config.py`、`aggregation.py`、`history.py`、`import_planner.py`、`workspace_state.py`、`routes.py`、`schemas.py`（类清单）、`__init__.py`；外围：`app.py`、`host/bootstrap.py`、`host/extension.py`（片段）、`api/dispatch.py:360-430`、`core/paths.py`、`core/config.py`。

【事实】未覆盖/未验证：

- 未逐行阅读 `schemas.py` 的 261 行字段定义，只核对类清单与 `StorageReset` 字段。
- 未运行任何测试，未验证运行时行为；所有锁/租约时序结论来自静态阅读。
- 未核对前端对 `StorageStatus`/`StorageReset` 字段的实际依赖。
- `astrophoto_software/siril/` 对 `manager`/`paths`/`config` 的 30+ 处重复调用只做计数，未逐个分析。
