# Step 03 现状探查：存储生命周期、持久任务、诊断与错误归属

基线：`main` @ `ff95a297`，工作树除 `.agents/features` 外干净。本轮只读，未修改源码/测试/文档，未运行 pytest、uv、pnpm、node、浏览器或宿主。以下行号均取自该提交的工作树文件。

## 1 覆盖清单

| 项 | 证据 path:line | 事实/推断 |
| --- | --- | --- |
| 组合根：`AstroPhotoRuntime` 装配 6 个业务服务 | `src/astrophoto/app.py:38-46`（`assets:40`、`library:41`、`equipment:42`、`optical_trains:43`、`imports:44`、`direct_imports:45`、`business_stops:46`） | 【事实】业务服务全部挂在这一个对象上，Step 03 直连只能经由这些属性或域模块公开函数 |
| 业务服务由 `app.py` 而非 `storage/` 构造 | `src/astrophoto/storage/runtime.py:74-79`（docstring 声明业务服务由 `AstroPhotoRuntime` 组合） | 【事实】"存储不反向构造业务服务"当前已成立；`storage/runtime.py` 只 `self.operations = Operations(self)`（`runtime.py:103`） |
| 开库入口链 | `src/astrophoto/host/bootstrap.py:52-57` → `storage/lifecycle.py:54-77` → `storage/data_root.py:225` | 【事实】`StorageLifecycle._open_resources` 是 `open_storage_resources` 闭包，`DataRoots.open` 在目录锁内调用 `factory`（`data_root.py:237-262`） |
| 相位枚举 | `storage/lifecycle.py:30-31`（`StoragePhase`/`StorageStep`） | 【事实】8 个相位；`RECOVERY_REQUIRED` 不是相位，是错误码（`lifecycle.py:138`） |
| 相位并非持久化 | `lifecycle.py:143-163`（`_phase/_step/_error/_storage/_reset/_attempt` 均为实例字段） | 【事实】相位只存在进程内存；进程重启后回到 `not_open`（`lifecycle.py:157`） |
| 对外相位模型 | `storage/schemas.py:62-76`（`StorageStatus`）、`mcp/api/status.py:30-31`（MCP 侧 9 值，含 `degraded`） | 【事实】两份枚举不一致：MCP 含 `degraded`，HTTP 模型用 `StoragePhase \| Literal["degraded"]`；`degraded` 由快照健康值产生（`runtime.py:341-343`） |
| `storage_request` 租约 | `lifecycle.py:320-334` | 【事实】读计数 `_requests`，`finally` 递减并 `notify_all`；未就绪时 `yield None` 而不抛错 |
| 租约调用方全集 | `api/dispatch.py:379`、`workflow/preview/cache_sync.py:20,28`、`host/mcp_runtime.py:97`；测试替身 `tests/integration/test_http_dispatch.py:40`、`tests/integration/test_mcp_runtime.py:179`、`tests/integration/test_runlog_quiet.py:35` | 【事实】生产代码仅 4 处（dispatch 1 处 + preview 2 处 + MCP 1 处） |
| 持久任务表结构 | `database/models.py:51-67` | 【事实】`id/kind/key/phase/created_ns/request/plan/receipt/error/cancel_requested`，唯一键 `(kind,key)`，`CHECK kind IN ('import','migration')` |
| 任务调度器 | `system/operations.py:6-37`（`OperationScheduler`）、`storage/operations.py:52-58`（`ThreadPoolExecutor(max_workers=16)`） | 【事实】同一 operation 去重提交，`retry` 保留上下文；关库时 `closing` 阻断重投 |
| 任务历史压缩 | `storage/history.py:112-146` | 【事实】开库就绪后由组合根调用（`app.py:82-84`），失败只 `logger.warning` |
| 变更通知 | `database/manager.py:88-104`（脏表标记）、`manager.py:208-221`（提交后回调）、`host/events.py:4-8`（`send_sync`） | 【事实】每个触及 library 表的已提交事务恰好 1 次 `astrophoto.library_changed` |
| 业务日志（提交后） | `assets/change_log.py:27-37`、`equipment/change_log.py:40` | 【事实】另一种"通知"：写入诊断事件的 `asset_events`，与 UI 通知无关 |
| 诊断写入器 | `system/runlog.py:169-296`（`RunLog`）、`system/startup_log.py:16-110`（`StartupLog` 单文件 JSONL） | 【事实】唯一写入点；MCP 不拥有日志文件（`mcp/runtime/runlog.py:1-5` docstring） |
| 事件契约 | `system/log_events.py:38`（`EVENTS`）、`:152`（`REASONS`）、`:468`（`build_event`） | 【事实】事件名/原因码先行注册，未注册即拒写（`runlog.py:202-205`） |
| 重置两条实现并存 | 新：`storage/root_rebuild.py:58-122`；旧：`storage/reset.py:135-190` + `runtime/reset.json` | 【事实】`lifecycle.reset()` 走新路径，旧路径仅在开库时按 `format_version == 2` 续跑（`lifecycle.py:61-66`） |
| 数据根协调 | `storage/data_root.py:25-292`（`config/roots.json`、`config/root-catalog.lock`、实例锁） | 【事实】与 `root_rebuild.acquire_root_lock`（根目录同级 `.lock`）、`initializer.acquire_bootstrap_lock`（`lifecycle.py:198-225` 用于通知）是 3 套不同锁 |
| 模块命名冲突 | `storage/manager.py:1-117` 实为文件系统复制/发布助手，不是数据库管理器（数据库管理器是 `database/manager.py:78`） | 【事实】`storage.manager` 与 `database.manager` 同名不同责，易误读 |
| MCP 侧状态探测 | `mcp/api/status.py:87-101`（`inspect_host`）、`:103-119`（`target_binding`） | 【事实】25 处调用 `target_binding`（`mcp/operations/**` 见 §2.1 备注），每次都是 1 次 HTTP `GET status` |
| MCP 无诊断工具 | `mcp/discovery.py:11,55-56` 声明 `diagnostics` 分类，但 `mcp/tools/**` 无 `diagnostics_*` 注册（全仓仅 `discovery.py` 命中该前缀） | 【事实】`list_tool_categories` 永远不会返回 `diagnostics`（`discovery.py:68-73` 按现存工具过滤） |
| Step 01 直连样板已在 HEAD | `host/mcp_runtime.py:92-110`、`mcp/operations/equipment/records.py:31-46`、`mcp/tools/equipment.py:12-25`、`mcp/server.py:67` | 【事实】进程内校验/租约/错误映射模式已可复制，Step 03 只需把"存储访问"抽成同样形状 |
| 错误归属 | `lifecycle.py:89-135`（`_public_failure`/`_failure_envelope`）、`storage/workspace_state.py:8-30`（错误码集合）、`core/errors.py`（`StorageError`/`FailureEvidence`） | 【事实】生命周期自建错误信封；业务层错误靠 `dispatch.py`/`runlog` 映射 |

## 2 业务链对照

### 2.1 现有入口 → 路由 → 服务

| 工具或入口 | MCP 当前出站（MCP 模块:行 → 方法 路径） | 后端路由（router 文件:行） | dispatch 处理（dispatch.py:行） | 目标服务方法与签名（文件:行） | 请求/响应模型（文件:行） | 事务/租约/线程 | 备注 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `target_binding`（25 个 operation 调用点：`mcp/operations/equipment/{records,groups,deletion}.py`、`library/{assets,imports,subframes,calibration}.py`、`projects/{tree,references,deletion}.py`） | `mcp/api/status.py:106` → `GET astrophoto/v1/status`（`api/http.py:18` `PREFIX`） | `system/routes.py:69`（`GET /status`） | `dispatch.py:370-377`（`requires_storage=False` → `runtime.storage`，`instance_scope` 默认） | `system/status.py:59 status_payload(runtime)` → `lifecycle.view()`（`lifecycle.py:244-247`） | 响应 `system/schemas.py` `SystemStatus`；MCP 侧 `mcp/api/status.py:60-84` `HostStatus` | 无租约（`requires_storage=False` 走 `runtime.storage` 快照）；HTTP 客户端在事件循环线程 | 【事实】就绪检查+实例绑定靠这一次 HTTP；`target_binding` 只接受 `has_library` 为真（`mcp/api/status.py:107-119`） |
| `TaskOrigins.resolve`（短任务 → 原实例） | `mcp/runtime/task_origins.py:52-57` → `inspect_host` → `GET status` | 同上 | 同上 | 同上 | `mcp/api/status.py:30-31` | 无租约；`asyncio.to_thread` 只包 SQLite 查表（`task_origins.py:71`） | 【事实】MCP 自持 `runtime/mcp/tasks.sqlite3`（`task_origins.py:12`），Step 05 要删除 |
| `equipment_get`（Step 01 已完成） | 不再出站；`host/mcp_runtime.py:106-107` `asyncio.to_thread` | 无（原 `equipment` HTTP 客户端仍在，供未迁移工具） | 不经过 `dispatch.py` | `storage.equipment.resolve_name(name)`（`app.py:42` 装配，`equipment/devices/service.py`） | `mcp/schemas`/`equipment/schemas.NameLookup`（`mcp_runtime.py:22`） | 工作线程内 `with runtime.lifecycle.storage_request()`（`mcp_runtime.py:97`）+ 实例相等校验（`:98-99`） | 【事实】唯一现存的进程内直连存储样板；`target_binding` 仍在调用前做一次 HTTP 探测（`mcp/operations/equipment/records.py:31`） |
| 任务状态/取消/重试（MCP 未迁移） | 无 MCP 工具；仅 `mcp/operations/library/imports.py` 走 `library` 客户端 | `assets/imports/routes.py:15,19,23`（`GET /assets/imports/{id}`、`POST .../cancel`、`POST .../retry`） | `dispatch.py:378-386`（`requires_storage=True` → `storage_request`） | `storage/operations.py:133 status(id,kind)`、`:252 cancel(id,kind)`、`:263 retry(id,kind)` | `assets/imports/schemas.py:212`（`ImportStatus`） | 租约 `storage_request`；写操作 `db.session(transaction="write")`（`operations.py:220`） | 【事实】这是 Step 05 的落点，但状态机/租约归 Step 03 收拢 |
| 任务列表（面板） | 无 MCP 工具 | `storage/routes.py:53`（`GET /storage/operations`） | `requires_storage=True` | `operations.recent_receipts()`（`storage/operations.py:157-217`） | `storage/schemas.py:260`（`OperationList`） | 租约；只读 `db.session()`；单次最多 16 终态 + 全部活跃 | 【事实】`recent_receipts` 用 `union_all` 合并 `direct_import` 行，含损坏校验（`operations.py:196-207`） |
| 存储快照 | 无 MCP 工具 | `storage/routes.py:18`（`GET /storage`） | `requires_storage=False` | `lifecycle.view()` + `runtime.snapshot(source)`（`storage/runtime.py:330-348`） | `storage/schemas.py:62` | 无租约（`requires_storage=False`）→ 但 `snapshot` 会做 DB 健康检查与磁盘配额扫描 | 【事实】`/storage` 不持租约却读数据库；`/storage/lifecycle`（`routes.py:26`）也读通知文件（§2.6） |
| 开库/恢复/重置/通知确认 | 无 MCP 工具 | `storage/routes.py:37,41,45,49` | `auth="storage_open"`、`requires_storage=False` | `lifecycle.open/reset/recover_database/acknowledge_notices`（`lifecycle.py:260,273,421,444`） | `storage/schemas.py:DatabaseRecovery/NoticeAcknowledgement` | `open`/`reset` 起后台线程（`lifecycle.py:257-258`、`:315-316`）；`acknowledge_notices` 走 `_notice_writes` 计数 | 【事实】重置入口只在浏览器侧（`caller="browser"`） |
| 诊断上报/会话日志 | 无 MCP 工具 | `system/routes.py:67-82` | `instance_scope="runtime"` → `dispatch.py:371-373` 跳过存储 | `system/diagnostics.py:36 report`、`:58 report_notification`；`runtime.startup_log.snapshot()`（`system/routes.py:30-35`） | `system/schemas.py:FrontendErrorReport/NotificationReport` | 无租约；模块级限流窗口（`diagnostics.py:31-33,77-90`） | 【事实】`instance_scope="runtime"` 是唯一显式的"不需要存储"作用域标记 |

### 2.2 对外相位：判定点与存储位置

| 相位 | 判定点（path:line） | 存储位置 | 恢复语义 |
| --- | --- | --- | --- |
| `not_open` | 初值 `lifecycle.py:157` | 仅内存 | 【事实】宿主启动后未调用 `open()` 前的状态；`/status` 把它当"健康"（`system/status.py:65`） |
| `opening` | `_start_locked`（`lifecycle.py:249-258`） | 内存 + 线程名 `astrophoto-storage-open`（`:256-257`） | 【事实】`step` 由 `progress=lifecycle.set_step` 推进（`bootstrap.py:56`、`lifecycle.py:180-183`） |
| `waiting_retry` | 失败码不在 `USER_ERRORS`（`lifecycle.py:636-640`、`:410`） | 内存 + `next_retry_at`（`lifecycle.py:538-542`） | 【事实】`Timer` 30 秒后自动重试（`RETRY_SECONDS = 30`，`:137`），重试沿用 `_retry_source` |
| `waiting_user` | 失败码 ∈ `USER_ERRORS`（`lifecycle.py:138-139`） | 内存 + `next_retry_at` | 【事实】同样 30 秒自动重试，但不沿用恢复来源（`:638-640`）；与 `docs/modules/storage.md:29-30` 一致 |
| `ready` | `lifecycle.storage` 仅在 `ready` 时可见（`lifecycle.py:169-173`） | 内存（`_storage`）+ 磁盘 manifest/DB/`config/roots.json` | 【事实】所有对外读取都必须过 `storage_request` 或 `runtime.storage` |
| `resetting` | `lifecycle.reset()`（`lifecycle.py:273-319`） | 内存 `_reset` 收据 + `root.reset.json`（`root_rebuild.py:53-56`） | 【事实】进入前 `wait_for(_requests == 0 and _notice_writes == 0)`（`lifecycle.py:292`）＝租约栅栏 |
| `closing` / `closed` | `close()`（`lifecycle.py:651-670`） | 仅内存 | 【事实】`close` 也等租约排空（`:661`），之后 `storage.close()` 逐服务停机（`runtime.py:353-393`） |
| `degraded`（非相位） | `runtime.snapshot` 健康值（`storage/runtime.py:341-343`） | 计算值 | 【事实】只出现在 `/storage` 快照和 MCP `StorageStatus`，`lifecycle_status` 永不返回（`storage/schemas.py:63-64`） |
| `RECOVERY_REQUIRED`（非相位） | 错误码，广泛产生（`storage/runtime.py:192-199,201-224,226-274`；`reset.py:62-77`；`recovery.py:55-64`） | 错误对象 + `details`（含 `backup_path`/`moved`/`config_invalid`/`database_recovery_available`） | 【事实】落 `waiting_user`；`_interrupted_reset_failure` 会把开库失败改写成带 `reason=reset_interrupted` 的 `RECOVERY_REQUIRED`（`lifecycle.py:506-536`） |

【推断】相位无持久化是有意设计：`data_root`/manifest 才是"磁盘真相"，相位只是本次进程的重试状态。风险是宿主重启后前端只能看到 `not_open`，靠 `/storage/open` 重新推导（`tests/integration/test_status_api.py:33` 覆盖"浏览器开库"）。

### 2.3 `storage_request` 租约语义与调用方全集

| 项 | 证据 | 事实/推断 |
| --- | --- | --- |
| 语义 | `lifecycle.py:320-334` | 【事实】进入时若 `ready` 则 `_requests += 1` 并 `yield self._storage`；离开时递减并在归零时 `notify_all`。它是"读锁"，不阻塞并发，只阻塞 `reset()`/`close()` |
| 未就绪语义 | `lifecycle.py:323-325` + `dispatch.py:380-382` | 【事实】未就绪时 `yield None`，**由调用方**决定抛 `STORAGE_NOT_OPEN`/`STORAGE_UNAVAILABLE`；`equipment_lookup` 选择返回 `None`（`mcp_runtime.py:97-98`） |
| 不防重启 | `lifecycle.py:286-292` | 【事实】`reset()` 先置 `resetting` 再等计数归零＝"先栅栏再排空"；期间新请求拿到 `None` |
| 不覆盖 `runtime.storage` 直读 | `dispatch.py:374-377`、`system/routes.py:19` | 【事实】`requires_storage=False` 与 `instance_scope="runtime"` 绕过租约，直接读 `runtime.storage` 快照；`/status`、`/storage` 属于此类 |
| 调用方 1 | `api/dispatch.py:379` | 【事实】所有 `requires_storage=True` 路由，含全部 assets/imports/library/项目/校准/设备写读 |
| 调用方 2 | `workflow/preview/cache_sync.py:20,28` | 【事实】预览缓存同步：`storage_request` 后只取 `storage.cache`/`node_results`，不抛错 |
| 调用方 3 | `host/mcp_runtime.py:97`（`equipment_lookup.resolve`） | 【事实】在线程内持租约，泄漏 await 取消不提前释放（注释 `:96`） |
| 调用方 4（测试替身） | `tests/integration/test_http_dispatch.py:40`、`test_mcp_runtime.py:179`、`test_runlog_quiet.py:35` | 【事实】替身用 `SimpleNamespace(storage_request=lambda: nullcontext(...))`，**绕过了真实租约** |
| 缺口 | — | 【推断】当前没有"持租约跨 await"的能力（`storage_request` 是同步上下文管理器），MCP 若要直连必须在工作线程内同步持锁，这与 `equipment_lookup` 一致，是唯一可行形状 |

### 2.4 `operations` 持久任务：状态机与记录字段

| 维度 | 证据 | 内容 |
| --- | --- | --- |
| 导入相位 | `assets/imports/service.py:433,497,543,591,660`、`storage/locations.py:23` | 【事实】`queued → preparing → importing → publishing → completed/failed/cancelled`；`TERMINAL = (completed, failed, cancelled)`；`classify_status` 把 `completed` 但 receipt 有失败项判为 `partial`（`operations.py:27-36`） |
| `committed` / `paused` | `operations.py:138,254,367,369`、`history.py:25,120`、`direct_imports/service.py:249` | 【推断】`committed` 对 `kind='import'` 从未被写入（全仓无写入点），只在 `kind='migration'` 语境成立，而 `migration` 也无创建点（`rg '"migration"'` 仅命中 `models.py:65` 约束）→ 属历史/防御分支；`paused` 只属于直传 `LibraryRecord`，不是 `StorageOperation` 相位 |
| 记录字段 | `database/models.py:51-67` | 【事实】`key` = 幂等键（`operations.py:60-71` `find` 校验 1..128）；`request` 存 `origin`；`plan` 存 `workspace_id/files/_origin`；`receipt` 存计数与 `finished_ns`（`operations.py:38-49` 终态自动写 `finished_ns`） |
| 幂等 | `operations.py:73-101` | 【事实】`(kind,key)` 唯一；`request` 不一致抛 `IDEMPOTENCY_CONFLICT`；短任务同时占 `library_records` 的 `IMP-xxxxxxxx` 别名 |
| 短号解析 | `operations.py:111-131` | 【事实】`IMP-…` → `operation_id`，前缀不匹配即 `RECOVERY_REQUIRED` |
| 执行锁 | `operations.py:327-339` | 【事实】每任务一个 `runtime/locks/operation-{id}.lock`，`FileLock(timeout=0)`，抢不到直接返回 → 跨进程互斥 |
| 调度 | `system/operations.py:12-37`、`operations.py:281-283` | 【事实】`submit` 去重；`retry=True` 时保留上下文并在此后重投；`closing` 置位后不再重投 |
| 关库 | `operations.py:301-325` | 【事实】`startup_failure=True` 时 `shutdown(cancel_futures=True)` 不标记取消（保住待恢复任务）；正常关库先 UPDATE `cancel_requested` 再 `shutdown()`，再 `_recover_import` 收尾 |
| 恢复 | `operations.py:284-299` | 【事实】选 `phase NOT IN TERMINAL OR receipt.cleanup_pending` 的行，`runtime.imports.recover_interrupted`；失败则置 `cancelled` + `cleanup_pending=True`（**不再重试**） |
| 意外失败归类 | `operations.py:357-380` | 【事实】`OPERATION_CANCELLED` 且未 `committed` → `cancelled`；`committed/publishing` 或 `STORAGE_BUSY/INTERNAL_STORAGE_ERROR/WORKSPACE_OFFLINE/WORKSPACE_READ_ONLY` → **只写 error 不降相位**（保留 checkpoint）；其余 → `failed` |
| 日志耦合 | `operations.py:219-250`（`advance`）、`:97-101`（`create`） | 【事实】每次相位推进都写一条 `operation.transition`；`create` 写 `operation.queued`；`cancel/retry` 写 `operation.attempt` → 持久任务与诊断在同一事务之后耦合 |

### 2.5 任务历史压缩

| 项 | 证据 | 内容 |
| --- | --- | --- |
| 入口 | `app.py:82-84` | 【事实】`runtime.operations.recover()` 之后立即 `compact_tasks(self)`，异常仅 `logger.warning`（不阻断开库） |
| 触发频率 | `app.py:73-85` | 【事实】仅在开库成功时执行一次；无定时器、无按需端点 |
| 保留窗口 | `history.py:15-18` | 【事实】成功 30 天、失败/跳过 90 天，按 `receipt.finished_ns` 判定；缺失 `finished_ns` 一律 `protected`（`:53-56`） |
| 保护集 | `history.py:25-35` | 【事实】非终态、`committed`、`paused`、`error ∈ {EXPORT_COMMIT_UNCERTAIN, RECOVERY_REQUIRED, SIRIL_RESULT_UNCONFIRMED}`、`receipt` 含 `retryable/cleanup_pending/binding_error/project_error` 全部保护 |
| 可重试性检查 | `history.py:95-109` | 【事实】`runtime.imports.retryable(operation) > 0` 即保护；检查异常保守保护并写 `history.compact` 后台记录 |
| 压缩内容 | `history.py:43-59`、`:66-92` | 【事实】`request`/`plan`/`receipt` 白名单裁剪；直传删 `direct_import_entry` 明细行、保留 job 汇总 |
| 记录字段依赖 | `history.py:19-23` | 【事实】白名单硬编码 13 个 receipt 键与 3 个 request 键 → 业务侧新增 receipt 键会被压缩丢弃，是隐式契约 |

### 2.6 变更通知次数

| 通道 | 证据 | 次数语义 |
| --- | --- | --- |
| UI 库变更 | `database/manager.py:88-104`（`before_flush` + `do_orm_execute` 置 `session.info["library_changed"]`）、`:216-219` | 【事实】每个提交成功且触及 `LIBRARY_TABLES`（或 `library_records.kind=='import_group'`）的 session 恰好 1 次 `host.send_sync("astrophoto.library_changed", {})`（`host/events.py:5-8`）。无合并、无节流 |
| 失败不影响通知 | `manager.py:217-220` | 【事实】回调异常被吞并记 `logger.exception`，不阻断返回 |
| 通知在事务外 | `manager.py:208-219` | 【事实】先 `session.begin()` 退出提交，再 `change_log.publish`，最后通知 → 前端收到通知时可读到已提交数据 |
| 业务事件日志 | `assets/change_log.py:33-37`、`equipment/change_log.py:40` | 【事实】每个被 `stage()` 记录的业务变更 1 条 `runlog` 事件（提交后 flush）；与 UI 通知数量独立 |
| 存储通知（notices.json） | `storage/notices.py:65-78`（写）、`:89-96`（开库发布）、`:104-118`（确认） | 【事实】创建库时 1 条 `storage_created`、设置重建时 1 条 `settings_restored`（`runtime.py:140-142,160-162`）；`publish_notices` 只在开库成功后且存在 pending 时写 1 次 |
| 通知读取 | `lifecycle.py:198-225`、`:241-247` | 【事实】`/storage` 与 `/storage/lifecycle` 每次请求都读 `config/notices.json`（`:208`），并在 reset 失败时额外读 `runtime/reset.json`（`:216-222`）→ 轮询成本随前端频率线性增长 |
| 订阅通知写入计数 | `lifecycle.py:444-467` | 【事实】`acknowledge_notices` 用 `_notice_writes` 与 `close()/reset()` 互斥（`:457-466`、`:661`、`:292`） |

### 2.7 日志与诊断写入路径

| 环节 | 证据 | 说明 |
| --- | --- | --- |
| 唯一文件写入器 | `system/startup_log.py:76-110`（`append_event`）、`:33-66`（`move_to`） | 【事实】单文件 JSONL，`Lock` 串行；开库成功后从 `pending` 迁到 `<data_root>/runtime/logs`（`host/bootstrap.py:70-83`），重置前 `park()` 回 pending（`bootstrap.py:85-87`、`lifecycle.py:362`） |
| 事件门禁 | `system/log_events.py:38,152,468` | 【事实】`build_event` 校验事件名/相位/原因码；失败返回 `False` 并计 `invalid_event` 丢失（`runlog.py:202-205`） |
| 连续失败合并 | `system/runlog.py:240-281` | 【事实】`record_background` 同 (name,target) 同证据只写 1 条 `observed`，恢复时写 1 条 `background.recovered` |
| 写失败自愈报告 | `runlog.py:216-236`、`:246-256` | 【事实】写失败后下一条成功写入追加 `logging.records_lost` |
| 生命周期埋点 | `lifecycle.py:349,384-391`（`storage.reset`）、`:595`（续跑重置成功）、`:620-629`（`storage.failed`）、`:644-645`（`storage.ready`）、`:615,646`（自动重试与恢复的 `record_background("storage.open", "data_root", …)`） | 【事实】自动重试不重复写 `storage.failed`（注释 `:612-614`），避免日志放大 |
| 周期失败埋点 | `lifecycle.py:207-214`（通知读取失败的 `record_background("storage.open","notices",…)`） | 【事实】与 §2.6 的每请求读取配对 |
| 任务埋点 | `operations.py:97-101,219-250,258-261,271-274,350-353`、`history.py:106-108,140-143` | 【事实】见 §2.4/§2.5 |
| MCP 事件 | `host/mcp_runtime.py:25-42`（`make_event_sink`）→ `system/runlog.RunLog`；`mcp/runtime/runlog.py:48-58,129-146` | 【事实】MCP 不写文件，全部经 sink 进宿主 writer；sink 抛错只计数 |
| 前端上报 | `system/routes.py:38-55`、`system/diagnostics.py:36-90` | 【事实】限流 60 秒窗口（每区域 12 条/全局 60 条），拒写抛 `DIAGNOSTICS_UNAVAILABLE` |
| 节点执行关联 | `host/node_diagnostics.py:11-41` | 【事实】`read_execution_identity` 从宿主 `get_executing_context()` 读 prompt/node，缺失则退回 `hidden.unique_id` |
| 会话日志下载 | `system/routes.py:23-35` | 【事实】`GET /diagnostics/session-log` 返回当前文件快照，`instance_scope="runtime"` |

### 2.8 reset / root_rebuild / recovery 调用关系与可达性

调用图（【事实】，行号见括号）：

```
DataRoots.open (data_root.py:225)          ← 目录锁内
  └─ factory = open_storage_resources.initialize (lifecycle.py:61)
       ├─ load_reset(root) (reset.py:79)                     ← 读 runtime/reset.json
       ├─ if format_version==2 and committed_reset() is None
       │     └─ reset_storage(root) (reset.py:135)            ← 旧重置续跑
       └─ AstroPhotoRuntime.initialize (app.py:57)
            ├─ StorageRuntime.initialize (runtime.py:106) → _initialize (runtime.py:120)
            │     ├─ bootstrap_database (recovery.py:32) 或 database.initialize
            │     ├─ cache.initialize_node_cache (runtime.py:157)
            │     └─ node_results.recover (runtime.py:166-167)
            └─ _recover_business_storage (app.py:73)
                  ├─ bundle.storage_hooks.recover
                  ├─ workspaces.lock + recover_managed_renames
                  ├─ library.recover_node_results / direct_imports.recover
                  ├─ operations.recover (operations.py:284)
                  └─ compact_tasks (history.py:112)

StorageLifecycle.open (lifecycle.py:260) → _start_locked (:249) → _finish_open (:550)
  ├─ acquire_root_lock (root_rebuild.py:14)                    ← <root>.lock
  ├─ if rebuild_record_path(root).exists():  # root.reset.json
  │     prepare_rebuild(start=False) (root_rebuild.py:58) → 以 "resetting" 相位接管
  ├─ 若 source: recover_database (recovery.py:67)              ← 数据库恢复
  ├─ _open_resources()  → 上面的整条链
  ├─ _settle_pending_reset (lifecycle.py:488)                  ← 读 reset.json 判定 committed
  └─ publish_notices + complete_rebuild (root_rebuild.py:118)
失败时 _interrupted_reset_failure (lifecycle.py:506) 再读 reset.json 改写错误码

StorageLifecycle.reset (lifecycle.py:273) → _finish_reset (:343)
  ├─ storage.close(retain_coordination=True) (runtime.py:353)
  ├─ acquire_root_lock (root_rebuild.py:14)
  ├─ prepare_rebuild(start=True, park_log=on_reset) (root_rebuild.py:58)
  ├─ _open_resources() → 新库
  └─ publish_notices + complete_rebuild (root_rebuild.py:118)
```

| 段落 | 现行可达性 | 证据 |
| --- | --- | --- |
| `root_rebuild.prepare_rebuild`（新重置） | 【事实】现行唯一重置执行路径，HTTP `/storage/reset` → `lifecycle.reset` | `storage/routes.py:45`、`lifecycle.py:273-319,343-396` |
| 开库续跑新重置 | 【事实】现行：上次重置中断后 `root.reset.json` 仍在，任何 `open()` 会先接管为 `resetting` | `lifecycle.py:564-573` |
| `reset.reset_storage`（旧 v2 迁移） | 【事实】仅当 `runtime/reset.json` 存在、`format_version == 2` 且 `committed_reset()` 返回 `None` 时执行；否则不再进入 | `lifecycle.py:61-66` |
| `reset.load_reset / committed_reset / reset_backup_status / complete_pending_reset` | 【事实】每次开库都会读取（`_settle_pending_reset`、`_interrupted_reset_failure`、`_with_notices`），即**现行路径** | `lifecycle.py:198-225,488-536` |
| `reset.recovery_hints / require_idle` | 【事实】现行：`require_idle` 在重置前检查活跃任务；`recovery_hints` 附加到开库失败的 `details` | `lifecycle.py:295,475-486`；`reset.py:48-77` |
| `reset` 内部 `format_version == 1` 分支（移动式备份） | 【推断】只有历史 `v1` 日志才可达（v2 走复制式 `_prepare_copy_backup`）；Step 10 决策前不得删除 | `reset.py:170-179` |
| `_STAGES`/`ResetStep` 中的 `verifying`、`reopening` | 【推断】`ResetStep` 声明了 `verifying`/`reopening`（`reset.py:43`），`_report` 调用点仅见 `rebuilding`（`reset.py:184`）与 lifecycle 的 `backing_up/rebuilding/completed/failed`；HTTP 模型据此仍要求 7 值（`storage/schemas.py:49`） | `reset.py:43,776-778` |
| `storage/recovery.bootstrap_database` | 【事实】现行：首次建库发布 | `runtime.py:145`、`recovery.py:32-64` |
| `storage/recovery.pending_deletion_cleanup` | 【事实】现行：每次 `/storage` 快照统计 | `runtime.py:345`、`recovery.py:170-190` |

## 3 目标直连入口

设计原则：复制 `host/mcp_runtime.py:92-110` 的形状，只增加"存储访问"这一层，不新增业务逻辑；能力对象只接收 `runtime`，不接收 MCP 请求对象。

| 拟新增的宿主能力方法 | 参数校验 | 实例校验 | 异常映射 | 线程与租约 |
| --- | --- | --- | --- | --- |
| `host/storage_access.py: read(runtime)` → `async def call(instance_id: str, fn)`（**建议**新模块，避免 `mcp_runtime.py` 继续膨胀；也可先内联进 `mcp_runtime.py:92` 同级） | 【建议】只校验 `instance_id` 是 `str`（非空、长度 ≤ 40），不做 UUID 解析——现有 `equipment_lookup` 也只做相等比较（`mcp_runtime.py:98`）；不重复校验域参数 | 【建议】`instance_id != storage.workspaces.instance_id` → 返回 `None`（与 `mcp_runtime.py:98-99` 一致），调用方转 `TARGET_INSTANCE_MISMATCH` | 【建议】不吞 `StorageError`：保留 `code`/`details`/`diagnostic`，由 MCP 边界按现有 `HostResponseError` 风格转 `ToolError(f"{code}: …")`（参考 `mcp/operations/equipment/records.py:33-40`） | 【建议】`asyncio.to_thread` 内 `with runtime.lifecycle.storage_request()`；`storage is None` → 调用方按 `runtime.lifecycle.error.code` 或 `STORAGE_NOT_OPEN` 报错（对齐 `dispatch.py:380-382`） |
| `status_view(runtime)` → `async def status(instance_id) -> dict \| None` | 【建议】同上；只接受实例相等 | 同上 | 【建议】不抛业务错误，返回 `lifecycle.status()` 的裁剪结果（`status`/`step`/`capabilities`/`next_retry_at`/`error.code`） | 【建议】`to_thread` + `storage_request`（若未就绪则退化为无租约读 `lifecycle.status()`，因为它本身不碰 DB） |
| `lease_only(runtime)` 复用现有 `storage_request` | — | — | — | 【事实】现有语义已够用（§2.3），**不建议**为 MCP 另造租约原语 |
| `task_read(runtime)`（**Step 05 使用，Step 03 只预留**） | 【建议】`operation_id` 交给 `Operations.get`（`operations.py:103-109`）校验，不在能力层重复 | 实例校验同上 | 【建议】原样透出 `OPERATION_NOT_FOUND`/`RECOVERY_REQUIRED`/`IDEMPOTENCY_CONFLICT` | 【建议】`to_thread` + `storage_request` 调 `storage.operations.status/recent_receipts`（`operations.py:133,157`） |
| `diagnostics_view(runtime)`（**Step 09 使用，Step 03 只登记缺口**） | — | 【建议】`runlog.capabilities()` 报可用性（`runlog.py:282-287`） | 【建议】`DIAGNOSTICS_UNAVAILABLE` | 【建议】读 `runtime.startup_log.snapshot()`（`system/routes.py:29-35` 的同一调用），无需租约 |

【建议】Step 03 交付边界：只新增"实例 + 租约 + 错误透传"三元能力并在 `host/extension.py:87-93` 处随 `McpRuntime` 一起注入（与 `equipment_lookup=...` 同位置），把 `equipment_lookup` 改写成它的第一个消费者。**不要**在本步迁移 25 处 `target_binding`，也不要新增 MCP 工具。

【推断】若把 `equipment_lookup` 改为通用能力，`mcp/operations/equipment/records.py:31` 的 `target_binding` 前置 HTTP 探测会成为唯一剩余出站（Step 01 遗留），Step 03 可顺手消除，因为它与实例校验重复。

## 4 文件与符号清单

| 动作 | 文件 | 行范围 | 符号 | 说明 |
| --- | --- | --- | --- | --- |
| 新增 | `src/astrophoto/host/storage_access.py` | 全 | `storage_call(runtime)`、`status_view(runtime)` | Step 03 唯一新增文件；只包租约/实例/错误，无业务 |
| 修改 | `src/astrophoto/host/mcp_runtime.py` | 92-110 | `equipment_lookup` | 改为使用新能力；删除重复的 `to_thread` + 实例校验 |
| 修改 | `src/astrophoto/host/extension.py` | 87-93 | `McpRuntime(...)` 构造 | 注入新能力，与 `equipment_lookup=` 并列 |
| 修改 | `src/astrophoto/mcp/server.py` | 42-70、82-90 | `create_server`/`create_http_app` | 透传新能力到 `register_equipment` 之外的工具注册点 |
| 修改 | `src/astrophoto/mcp/operations/equipment/records.py` | 31-46 | `get_equipment` | 若采用新能力，去掉调用前的 `target_binding` 探测 |
| 修改 | `src/astrophoto/storage/lifecycle.py` | 320-334 | `storage_request` | 建议只补 docstring 说明"未就绪返回 None"契约；不改语义 |
| 修改 | `src/astrophoto/storage/lifecycle.py` | 198-225 | `_with_notices` | 建议把"每请求读 notices + reset.json"改为可缓存（§6-R3），或明确保留 |
| 修改 | `src/astrophoto/storage/history.py` | 19-23 | `_OPERATION_REQUEST/_OPERATION_PLAN/_RECEIPT` | 白名单改为与业务 receipt 键同源的常量，避免隐式契约 |
| 修改 | `src/astrophoto/storage/operations.py` | 138,254,367,369 | `cancellable`/`cancel`/`_record_worker_failure` | 清理 `committed` 分支（§6-R4）——**需 Step 10 决定**，Step 03 只记录 |
| 修改 | `src/astrophoto/storage/reset.py` | 43、170-179 | `ResetStep`、`reset_storage` 的 v1 分支 | Step 03 不动；标注"旧日志续跑专用"，Step 10 裁决 |
| 修改 | `src/astrophoto/host/bootstrap.py` | 60-93 | `bootstrap`/`storage_ready` | 若新增能力需在 `storage_ready` 后绑定实例，保持单一位置 |
| 修改 | `docs/modules/storage.md` | 23-32、94 | 相位表、任务压缩 | 若 §6-R1/R2 成立需同步 |
| 删除 | — | — | — | 【建议】Step 03 不删任何文件；`reset.py`、`root_rebuild.py` 共存到 Step 10 |

## 5 测试清单

| 测试文件 | 用例或参数组 | 覆盖点 | 缺口 |
| --- | --- | --- | --- |
| `tests/backend/test_storage_lifecycle_async.py` | 5 例（`14,41,70,116,154`） | 并发 open 复用一次尝试、close 等 inflight、close 排空 notice 写、重试期间保留错误、恢复重试落到正确 step（参数化 `mode`） | 【事实】无 `storage_request` 并发计数测试；无 `reset()` 与租约栅栏的竞态测试 |
| `tests/backend/test_storage_lifecycle_recovery.py` | 19 例（`44`–`484`） | 建库中断、侧车竞态、恢复拒绝覆盖、WAL 快照、默认工作区校验、创建通知跨重开 | 【事实】无"旧 `runtime/reset.json` v1/v2 续跑"用例（全部走新 `root.reset.json`）；无 `_interrupted_reset_failure` 的 `reason=reset_interrupted` 断言 |
| `tests/backend/test_storage_reset.py` | 约 30 例（含 `test_recovery_hints_follow_the_actual_cause:527`、`require_idle:562`） | 旧 `reset.py` 全套：journal 校验、复制/移动备份、崩溃恢复、`committed_reset` | 【事实】这些用例只证明旧实现自身；【推断】若 Step 10 删除 `reset.py`，本文件需整体重写而非微调 |
| `tests/backend/test_storage_notices_recovery.py` | 16 例（`20`–`375`） | 通知持久化/确认、大小上限、损坏通知不被覆盖、损坏与开库失败并存、权限失败 | 【事实】无"每请求读 notices"的性能/次数断言 |
| `tests/backend/test_task_history.py` | 6 例（`21`–`153`） | 保护集、直传明细删除、30/90 天边界、缺失 `finished_ns`、不确定结果、dry-run | 【事实】无"压缩后 `retryable` 再查询"回归；无直传 `paused` 保护用例 |
| `tests/backend/test_runlog.py` | 9 例（`30`–`155`） | 同文件行内并发、后台失败合并与恢复、轮询恢复关联、启动告警、事件契约拒绝、写失败与丢失补齐 | 【事实】无 `storage.failed` 与 `record_background("storage.open")` 去重次数的显式断言（§2.7） |
| `tests/backend/test_storage.py` | 约 45 例 | 关库清理缓存、会话缓存、WAL、schema、导入全链路 | 【事实】`874` 覆盖 close 清理；无 `business_stops` 顺序失败用例 |
| `tests/backend/test_data_root_layout.py` | 19 例 | 目录声明、open 只建声明目录、未知顶层内容、100 条上限 | — |
| `tests/backend/test_status.py`、`test_capability_errors.py`、`test_error_catalog.py` | — | 能力/错误码集合 | 【事实】`degraded` 与 `StoragePhase` 双枚举无一致性测试 |
| `tests/integration/test_storage_api.py` | 25 例（`25`–`740`） | 快照不隐藏配额失败、生命周期状态不做全量扫描（`:102`）、`/storage/init` 先校验、SQLite 忙映射、直传损坏条目 | 【事实】`102` 已断言 `/storage/lifecycle` 避免全量扫描，但**未**断言 notices 读取 |
| `tests/integration/test_storage_reset.py` | 5 例（`50,105,153,179,200`） | HTTP 重置备份重建与公开状态脱敏、非法设置重置、活跃任务拒绝、不可信调用者拒绝、重置期间 open 返回 busy | 【事实】无"重置进行中 `target_binding`/`storage_request` 返回 None"的断言 |
| `tests/integration/test_storage_init.py` | 11 例（`72`–`583`） | 首开建目录、缓存限额、最终设置失败关库、未调度导入回执、HTTP open 重试、缺库/缺设置、失败续跑 | — |
| `tests/integration/test_status_api.py` | 3 例（`17,33,106`） | 路由冲突不碰数据根、V3 `on_load` 只注册一次并由浏览器开库、路由归属与实例隔离 | 【事实】无 MCP `target_binding` 与 `/status` 一致性的端到端用例 |
| `tests/integration/test_mcp_runtime.py` | 10 例（`14`–`339`） | 监听器冲突/关闭、`equipment_lookup` 跟随单一实例（`:301`）、读取期间保持存储打开（`:339`） | 【事实】`301/339` 是唯一直接验证"直连 + 租约"的集成用例，Step 03 新能力应在此扩展 |
| `tests/integration/test_diagnostics.py` | 2 例（`40,72`） | 浏览器错误重复上报与退役字段拒绝、会话日志下载同源校验 | 【事实】无 MCP 侧诊断事件通路用例 |
| `tests/integration/test_http_dispatch.py` | — | 通知写排空、重置期间 dispatch 行为（`:74` 等 `phase == "resetting"`） | 【事实】用 `SimpleNamespace` 替身替代真实租约，无法证明真实计数 |
| `tests/integration/test_runlog_quiet.py` | — | 安静路由不刷 `http.request` | — |
| `tests/integration/test_storage_data_root_relocation.py` | — | 数据根搬迁拒绝 | — |

## 6 冲突与风险

| 问题 | 证据 | 影响 | 建议 |
| --- | --- | --- | --- |
| R1 两套重置实现并存，且生命周期同时引用两套 journal | `lifecycle.py:61-66,488-536`（`runtime/reset.json`）对 `lifecycle.py:343-396`（`root.reset.json`） | 【事实】读代码必须同时理解 `reset.py` 与 `root_rebuild.py`；【推断】文档 `docs/modules/storage.md:151` 描述的保护记录属 `recovery.py`，与两者都不同，读者极易混淆 | Step 03 只在 docstring 标注"旧 journal 续跑专用/现行重置路径"，不改行为；删除留 Step 10 |
| R2 `ResetStep` 有 7 值而写入点只覆盖 4 个 | `reset.py:43` 声明 7 值（含 `verifying/reopening`）；`lifecycle.py:349`（`preparing`）、`:361`（`backing_up`）、`:363,572`（`rebuilding`）、`:371`（`completed`）、`:384-391` 与 `:408-412`（`failed`/`completed`）；`storage/schemas.py:49`（HTTP 模型接受全部 7 值） | 【推断】`storage.reset` 收据永远不会是 `verifying`/`reopening`，前端分支可能死代码 | 记录到 Step 03 收拢清单，作为 Step 10 候选删除项；本步不改枚举（会破坏 `tests/backend/test_storage_reset.py`） |
| R3 `/storage` 与 `/storage/lifecycle` 每请求读 `notices.json` 与 `reset.json` | `lifecycle.py:208,216-222`；`tests/integration/test_storage_api.py:102` 只约束了"不做全量存储扫描" | 【推断】前端轮询时每秒多次文件 stat/read + JSON 解析；错误路径还会 `record_background` 写日志 | Step 03 建议：把 notices 读取移出 `view()`，只在 `/storage`（非 `lifecycle`）返回，或加 `mtime` 缓存；并补次数断言 |
| R4 `committed` 相位与 `migration` kind 无写入点 | `models.py:65`（CHECK 允许 `migration`）、`operations.py:138,254,367,369`、`history.py:25,120`；全仓无 `kind="migration"` 创建、无 `phase="committed"` 写入 | 【推断】4 处防御分支不可达；若外部/旧版本写入过 `committed`，删除会让该行被判为终态从而被压缩 | 保留到 Step 10；Step 03 仅在报告中登记，并补一条"旧数据仍有 `committed` 行"的迁移说明 |
| R5 生命周期与业务服务的关库顺序是隐式契约 | `runtime.py:362-363`（`business_stops` 先于 `operations.close`）、`app.py:46`（`direct imports` 插在索引 0）、`app.py:64-66`（processing bundle 再插到 0） | 【事实】新增业务停机会改变"何时停止接受写"；顺序错误会造成 `operations.close` 收尾时业务已关 | Step 03 收拢时把顺序写进 docstring 并加一条显式断言测试（`business_stops` 名称顺序） |
| R6 任务相位与业务代码耦合在 `StorageOperation.kind` 上 | `operations.py:103-109,133-146`（`get` 硬编码 `kind == "import"`）、`operations.py:157-217`（列表混合 `direct_import`） | 【事实】`Operations` 既是"任务仓库"又是"导入仓库"；Step 05 迁移导入后，`Operations` 需拆分或保留 `kind` 分支 | Step 03 只记录：`Operations` 的公共面（`get/status/cancel/retry/recent_receipts`）应作为稳定能力，`kind` 过滤逻辑留给 Step 05 |
| R7 MCP 侧每次业务调用都先打一次 `/status` | `mcp/api/status.py:103-119`；25 处调用（§2.1） | 【事实】单个 MCP 工具调用 = 2 次 HTTP（status + 业务）；Step 01 直连后仍是 2 次（`records.py:31`） | Step 03 提供 `status_view` 后，已迁移工具可去掉前置探测；未迁移工具保持步调一致到 Step 09 |
| R8 MCP `StorageStatus` 与 HTTP `StoragePhase` 双枚举，且 MCP 独有 `degraded` | `mcp/api/status.py:30-31` 对 `storage/schemas.py:63-64` | 【推断】若生命周期新增相位，MCP 校验会整体失败（`ValidationError` → `inspect_host` 返回 `status=None` → `target_binding` 报"host did not report a valid status"，见 `mcp/api/status.py:111-112`） | Step 03 建议：把相位字面量集中到一处（如 `storage/lifecycle.py` 导出的常量），MCP 侧用 `Literal` 从同一来源生成或改为 `str` + 白名单 |
| R9 诊断分类在 MCP 声明但无工具 | `mcp/discovery.py:11,55-56` 对 `mcp/tools/**`（无 `diagnostics_*`） | 【事实】`diagnostics` 分类永远不可见；`usage_guide` 文案提到"Skip the modules…"却少一个模块 | Step 03 不动（属 Step 09 清理范围）；仅在报告中登记，避免误判为"Step 03 需新增诊断工具" |
| R10 变更通知无合并，且回调在事务外 | `database/manager.py:216-220`、`host/events.py:5-8` | 【推断】批量导入 N 次提交 → N 次 `send_sync`；前端刷新频率随写入次数线性增长 | Step 03 只记录（属于"保持锁、缓存预算"之外的独立职责）；若要合并需在 `host/events` 侧做节流，不属本步 |
| R11 测试替身绕过真实租约 | `tests/integration/test_http_dispatch.py:40`、`test_mcp_runtime.py:179`、`test_runlog_quiet.py:35` | 【事实】这些用例无法证明 `_requests` 计数与 reset 栅栏语义 | Step 03 新增能力必须用真实 `StorageLifecycle`（参考 `test_mcp_runtime.py:301,339`），否则"并发租约"验收无法成立 |
| R12 `storage/manager.py` 与 `database/manager.py` 同名不同责 | `storage/manager.py:1`、`database/manager.py:78` | 【推断】Step 03 收拢存储公共职责时极易误改 | 建议在 Step 03 报告中列明；重命名属 Step 10 的文件合并范围 |
| R13 源码与文档核对结果 | `docs/modules/storage.md:23`（"同一个 8 状态值"）对 `lifecycle.py:30`（8 项：`not_open/opening/waiting_retry/waiting_user/ready/resetting/closing/closed`）；`docs/modules/storage.md:29-30` 对 `lifecycle.py:137-139`；`docs/modules/storage.md:94` 对 `history.py:25-35` | 【事实】相位、重试、压缩三段文档与源码一致；唯一未覆盖的差异是 R2（`ResetStep` 的 `verifying/reopening` 无写入点） | 若 R2 收拢需同步文档 §任务与重置；本步不改文档 |

【建议】Step 03 的可执行收拢清单（按依赖顺序）：

1. 新增 `host/storage_access.py`：`lease` + 实例相等 + `StorageError` 透传，签名与 `equipment_lookup` 同形。
2. 把 `equipment_lookup` 改为其消费者，删除 `records.py:31` 的前置 `target_binding` 探测（仅已迁移工具）。
3. 在 `host/extension.py` 单点注入该能力，禁止 MCP 侧直接 import 业务域模块。
4. 修 `_with_notices` 的每请求读取（R3），并补一条"一次 `/storage/lifecycle` 只读 1 次 notices"的断言。
5. 把 `history.py` 白名单（R or §2.5）与 `operations.py` 的 `kind` 过滤（R6）写成显式注释/常量，不改行为。
6. 只登记、不删除：`reset.py` 旧 journal 路径、`committed`/`migration` 分支、`ResetStep` 未用值、两套 journal（R1/R2/R4）。
7. 不改 `mcp/api/status.py`、`mcp/runtime/*` 的探测逻辑（R7/R8/R9 归 Step 09，或随各 Step 迁移）。
