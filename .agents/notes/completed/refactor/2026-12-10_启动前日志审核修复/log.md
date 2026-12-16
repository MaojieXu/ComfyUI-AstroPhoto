# 启动前日志审核修复

## 当前状态

- 已按本轮收口归档为 completed，历史待办留在下方。范围是宿主启动到用户首次导入之前，审核 `astrophoto/`、`frontend/src/`、`mcp/src/` 的会话日志。
- 结构沿用六字段 JSONL 与 `astrophoto/system/log_events.py` 注册表，不新增日志格式、依赖和网络请求。
- 真实宿主验证（清空 `.artifact/dev-home`、重启 8188、逐行复核）尚未执行，见「未完成项」。

## 当前需求

- 让宿主启动到首次导入之前的日志可定位、可串联、可复核。

## 方案与决策

- 沿用六字段 JSONL，配置与业务数据保持现有边界。正常开库只记录结果，异常记录实际阶段与原因。

## 验收场景

### 日志合格判据

1. `event_name` + `source` + `attributes.stage` 唯一指向功能和生产代码位置。
2. `attributes.phase`/`outcome` 表达实际状态，不允许只有 started 没有终态。
3. 失败记录同时有 `error_code`、`reason_code`、`stage`、`failure_role`；根因未定时写明缺失证据。
4. 同一业务操作能用真实 `request_id`/`trace_id`/`operation_id` 串联。
5. `attributes` 写阶段、计数、耗时等可核对事实，不写路径、异常原文、堆栈，不超过 2048 字节。
6. `body` 一句话说明操作与结果，供无源码读者使用。

## 审核结论（会话 55 行）

会话文件 `astrophoto-20261210T065342Z-df6a5ab0-e4b2-47be-b629-c1603385b9af.jsonl`：

| 类别 | 问题 | 处理 |
| --- | --- | --- |
| 应写未写 | 日志从 `pending` 迁入数据根无记录 | 新增 `storage.log_migration`，写 `step`、`records`；失败写四要素 |
| 应写未写 | `host.startup` 只有 started；节点/路由注册无结果 | 补 finished（registered / reuse_existing_runtime / deferred / failed）与耗时 |
| 应写未写 | `backend.started` 无可核对版本事实 | 写入 `comfyui_version`、`frontend_version`，缺失时省略 |
| 应写未写 | `storage.ready` 无耗时 | 写入本次尝试的 `duration_ms` |
| 应写未写 | 日志写入失败/事件被注册表拒绝只在宿主 logger 留痕 | 会话内计数，恢复写入后补记 `logging.records_lost` |
| 应写未写 | 开库失败后自动重试无记录 | 自动重试失败归并为 `storage.open`，恢复写 `background.recovered` |
| 格式不合格 | progress 阶段 body 为裸 `progress` | 改为 `in progress` |
| 格式不合格 | 事件名派生 body 全小写 | 首字母大写 |
| 格式不合格 | 全部记录 `user_visible=false` | 前端呈现通知的上报路径已覆盖（`notification.presented` 使用 `user_visible=true`） |
| 格式不合格 | 开库前只读探测记孤立 ERROR，成功后静默 | 只读 GET 的 `STORAGE_NOT_OPEN` 用 `http.poll` 归并，恢复写 `background.recovered` 并带 `route` |
| 该报错未报 | 前端错误上报被 422 拒绝且静默，真实浏览器错误未进入日志 | 上报被拒时 `console.error` 带状态与入口；重建前端产物 |
| 该报错未报 | 未注册工具、参数校验失败、传输失败被记成处理器异常 | 分别表达为 rejected / failed，带 `resolve_tool`、`validate_request`、`send_request` |
| 该报错未报 | 通知呈现失败、列表失败、静默 catch | 9 处用户可见通知补上报；静默 catch 改为带错误码的 `warn` |

## 影响文件

### 基础设施改动

| 文件 | 改动 |
| --- | --- |
| `astrophoto/system/runlog.py` | progress 状态词；body 首字母大写；写失败/注册表拒绝计数并在恢复后补记 `logging.records_lost`；`record_background` 把失败属性透传到恢复记录，恢复 body 优先显示 `route` |
| `astrophoto/system/log_events.py` | 新增 `http.poll`；`background.recovered` 增加 `route`、`step`、`http_status`；`storage.log_migration` 增加 `step`、`records`；`backend.started` 增加版本；删除无生产者的 `tasks.poll` |
| `astrophoto/system/startup_log.py` | `move_to` 返回迁移记录数 |
| `astrophoto/host/bootstrap.py` | 迁移成功记录 `records`，失败记录 `step` 与失败四要素 |
| `docs/modules/diagnostics.md` | 补充事件示例、后台失败归并的实际语义、`logging.records_lost` 补记机制 |
| `astrophoto/api/dispatch.py` | 删除未使用的 `_DENIED_OUTCOMES`、`_REJECTED_OUTCOMES` |
| `tests/backend/test_storage_reset.py` | 删除已随 SQLite 诊断移除的 `diagnostics.lock` 用例 |

### 领域修复

### 宿主启动与 MCP 监听（`host/extension.py`、`host/mcp_runtime.py`）

- `host.startup` 在节点与路由注册、MCP 启动、runtime 绑定后写 finished/succeeded（`step=registered`，带耗时）。
- `register_routes` 失败时先写 primary `backend.failed`，再写 `host.startup failed`（`ROUTE_REGISTRATION_FAILED`、`stage=register_routes`、`reason_code=handler_exception`、`failure_role=propagated`）。
- 复用已有 runtime 的两个分支写 `host.startup` finished/deferred（`step=reuse_existing_runtime`）。
- `backend.started` 带 `comfyui_version`、`frontend_version`，取不到时省略。
- `mcp.server` 失败事件补齐阶段：策略拒绝、地址缺失、端口占用、依赖缺失、应用构建失败不再统一记成 `load_listener_dependencies`。

### 开库（`storage/lifecycle.py`、`storage/notices.py`）

- 自动重试失败不再每次新写一条 `storage.failed`，改为 `storage.open` 归并（`occurrences`、首次与末次时间），恢复写 `background.recovered`；用户或 API 触发的首次失败仍保留 `storage.failed` 的耗时、异常类型、OS 错误号。
- `notices.publish_notices` 的协调锁超时包装为 `STORAGE_BUSY`、`stage=publish_storage_notices`、`reason_code=store_lock_held`，不再落到泛化 `finalizing`。
- `storage.ready` 带本次尝试耗时；`storage.failed` 保留 `duration_ms`、`exception_type`、`os_error_number`。

### HTTP 边界（`api/dispatch.py`）

- 只读 GET（`method == "GET" and not spec.native`）的 `STORAGE_NOT_OPEN` 用 `http.poll` 归并，成功时写 `background.recovered`（带 `route`、`previous_error_code`、`occurrences`、首次与末次时间）。
- 真实故障不被轮询归并：只有 `STORAGE_NOT_OPEN` 走 `http.poll`，其余错误码仍写四要素的 `http.request`。
- `unauthorized_response`、`check_instance`、filelock `Timeout`、sqlite busy、其他 `OperationalError` 分别写具体 `stage`/`reason_code`，不再统一落 `dispatch_handler: handler_exception`。
- 带后台标记的非 GET 请求失败时不再只留下 `started`。

### 前端（`frontend/src`）

- `failureReporting.ts`、`notificationReporting.ts` 上报被拒绝时 `console.error` 说明真实浏览器事实未进入会话日志，并带状态、入口与请求号。
- 失败通知的 evidence 带 `code`、`stage`、`reasonCode`；签名去掉本地化文案，语言切换不再产生新 key。
- 补齐 9 处未上报的用户可见通知（reset 进度、成功、通知、reset 对话框、素材面板、目录详情、直传进度、设备页、通用对话框）。
- 通知确认改为单 toast 覆盖全部未确认通知、按 ids 固定 action、in-flight 防并发、成功后立即收起；宿主仍返回已确认 ids 时报告一次。
- 静默 catch（`getPreviewSettings`）改为带错误码的 `warn`。

### MCP（`mcp/src/astrophoto_mcp/runtime/runlog.py`）

- 未注册工具 → `rejected / resolve_tool / tool_not_registered`。
- 分派前参数校验失败 → `rejected / validate_request / validate_input`，其余分派前异常补 `exception_type`。
- `HostTransportError` 的 TIMEOUT/NETWORK_ERROR → `failed / send_request / host_transport_failed`（工具侧 propagated）；实例不匹配 → `verify_runtime / operation_receipt_missing`。
- 各 `*_UNCONFIRMED` 与 `ImportOutcomeUnknown` → `unconfirmed / validate_receipt / operation_receipt_missing`，错误码取实际工具码。
- partial、cancelled 按登记约束表达，`operation.receipt` 带同一 trace 与 `operation_id`。

## 验证结果

| 检查 | 结果 |
| --- | --- |
| `uv run ruff check`（全部改动文件） | All checks passed |
| `uv run pytest tests/backend tests/nodes -q` | 846 passed、3 failed；其中 1 条为已移除的 SQLite 诊断锁用例（已删除），2 条 `test_storage_failure_evidence` 断言旧接口（同步中） |
| `uv run pytest mcp/tests -q` | 383 passed |
| `uv run pytest mcp/tests/runtime/logging -q` | 13 passed |
| `pnpm -C frontend typecheck` | 通过，无输出 |
| `pnpm -C frontend lint` | 通过，无输出 |
| `pnpm -C frontend build` | 成功，`js/main.js` 1,402.72 kB、`js/assets/main.css` 54.92 kB（重建后浏览器不再发送已退役字段） |
| 真实宿主会话复核 | 未执行 |

## 未完成项

| 项 | 原因 | 承接 |
| --- | --- | --- |
| 清空 `.artifact/dev-home` 后重启 8188，逐行复核新会话 | 需要真实宿主与浏览器操作 | 用户确认后执行，按六条判据逐行核对 |
| `test_storage_failure_evidence.py` 两条旧断言 | 与测试 worker 的同步并行 | 同一 Feature 内完成 |
| 宿主无法区分「N 个通知」与「重复确认」 | `NotificationReport` 缺 `notification_key` 字段，前端传 key 会被 422 拒绝 | 需要时在宿主契约层补字段后再接入 |
| 领域层无 diagnostic 的 `STORAGE_UNAVAILABLE`、`WORKSPACE_ERROR` 等 | 抛出点在领域/服务层，未扩大范围 | 后续按领域补具体 `stage`/`reason_code` |
| `OSError` 的 `EACCES/EPERM/EROFS` reason 与生命周期层不一致 | 预存在问题，避免扩大改动 | 后续统一 |
| 浏览器端「重连后自动 reload 早于开库完成」 | 属自动刷新，首次失败与恢复已由 `http.poll`/`background.recovered` 表达 | 真实宿主验证时观察是否产生重复通知 |

## 关键变化

### 接手验证（2026-12-10）

已核对 8188 使用指定 dev-home，保留旧日志到 `.artifact/startup-log-audit/`，清空后启动 PID 42628。真实开库前会话为 `astrophoto-20261210T074208Z-91bcc950-4a56-4b01-b6e0-c92970cf8fe5.jsonl`，另存了 pending 快照。当前等待用户操作界面，保留现场。

| 行 | 事件 | 六项检查的证据与缺口 |
| --- | --- | --- |
| 1 | host.startup | 第 4 行提供终态；使用 step 表达定位，缺显式 stage。 |
| 2 | backend.started | 双版本和成功均存在；缺显式 stage。 |
| 3 | mcp.server | 第 5 行提供同一监听的启动结果；缺显式 stage。 |
| 4 | host.startup | 结果、注册步骤和 1359 ms 可见；缺显式 stage。 |
| 5 | mcp.started | 端口与成功可见；缺显式 stage。 |
| 6 | http.poll | 任务路由、失败四要素和请求号齐全；开库前拒绝标为 ERROR，恢复待验证。 |
| 7 | http.poll | 素材路由、失败四要素和请求号齐全；开库前拒绝标为 ERROR，恢复待验证。 |
| 8 | http.poll | 导入组路由、失败四要素和请求号齐全；开库前拒绝标为 ERROR，恢复待验证。 |
| 9 | http.request | 与第 10 行共享请求和追踪号，能核对握手结果；HTTP 启动记录缺显式 stage。 |
| 10 | canvas.connection | 握手成功，stage、会话号与请求号可回查。 |
| 11 | canvas.cache_sync | 失败四要素齐全；后续恢复待验证。 |
| 12 | http.request | 实际 8188 收到人为构造的非法 area，返回 422；请求号 5fb66b7b-a675-4262-98f0-ed7da8e977f9，校验字段和失败四要素齐全。 |

另在隔离临时根模拟 EACCES，`storage.failed` 记录 `checking_directory / STORAGE_PATH_UNWRITABLE / storage_path_permission_denied / primary`，与 `storage.started` 请求号相同。真实宿主上报拒绝与隔离模拟不可互换。

检查结果：直接使用工作区 .venv 复跑，诊断 18 通过，MCP 383 通过，前端 typecheck/lint 通过。常规 uv 命令因缓存写入权限失败。Ruff 对实际存在的目标通过，命令中的 nodes 目录不存在。后端/节点首轮 841 通过、57 跳过、7 失败，失败涉及 FITS 校验和、Siril 子进程、Windows 链接与 SQLite WAL 并发；复跑结果另记。


- 2026-12-10：复核 075107 会话确认刷新前后均有旧字段 422、开库前探测 503 与 1016 ms 启动 WARN。修改 frontend/src/features/{sidebar/Sidebar.tsx,storage/useStorageLifecycle.ts}、frontend/src/host/{libraryChanges,workflowCache}.ts、frontend/src/node_components/fileWidgets.tsx，使手动刷新、重连、延迟素材刷新和节点素材路径读取等待有效 ready。修改 astrophoto/api/dispatch.py、astrophoto/system/{runlog,log_events}.py，宿主启动慢阈值为 10 秒，普通 HTTP GET 慢阈值为 2 秒；预期未开库探测为 WARN，恢复记录带首次失败请求号及实际 HTTP 状态。同步 docs/modules/{frontend,diagnostics}.md、tests/backend/test_runlog.py、tests/integration/test_runlog_quiet.py 和前端构件。14 项相关测试、Ruff、前端类型检查、lint 和构建通过。实际 8188 重启后会话 075834 中宿主 1141 ms 为 INFO，主动模拟开库前 GET 503 记 WARN，开库后 GET 200 记恢复且关联首次失败请求号；素材库为 ready，发布构件哈希与本地一致。旧字段 422 的具体发送页面待定位。浏览器自动审查因当前含未保存工作流拒绝刷新，实际页面重连尚未验收。


## 当前版本首次初始化和重连验收（2026-12-10）

- 同一 Chromium 页面先建立画布连接，再打开 AstroPhoto 面板。浏览器记录生命周期响应、三个 HTTP 查询和画布帧，并将开库回执的请求号与宿主 `storage.ready` 对齐。开库请求延后 2.5 秒，让测试覆盖未就绪期间。通过 `127.0.0.2:8188` 隔离连接到日常地址的旧页面。
- 带临时页面标记的构建通过首次打开和宿主重连。移除标记后，从空的 `.artifact/dev-home` 使用最终构建重跑两轮。两轮均在页面收到 `ready` 前发送 0 次业务查询或缓存快照。就绪后三个 HTTP 查询均为 200，画布快照收到成功回执，两份宿主 JSONL 均无 WARN 或 ERROR。证据位于 `.artifact/startup-order-final/browser-and-host.json`，包含两个开库请求号和对应的宿主记录。
- 更新素材变化和画布缓存回归测试，覆盖失去就绪状态后取消已排队刷新，以及新画布连接等就绪后才发送快照。临时页面编号及日志字段已移除。


## 会话日志精简实施（2026-12-10）

- 已确认正常开库仅记录结果，界面保留阶段进度。首批同时审查会话 JSONL、Python logging 与浏览器 console。Siril 专有日志、原始输出与独立文件延期，承接项待确定。
- 宿主、开库、HTTP、画布与任务：修改 astrophoto/host/{extension,bootstrap,canvas_bridge,mcp_runtime}.py、astrophoto/api/dispatch.py、astrophoto/storage/{lifecycle,history,routes,operations}.py、astrophoto/workflow/canvas/routes.py、astrophoto/system/{startup_log,runlog,log_events}.py。默认启动保留四条，保留 10 秒宿主和 2 秒查询阈值、初次失败、任务实质状态与独立收尾失败。迁移失败通过开库结果记录 move_startup_log。
- 内置 MCP：修改 mcp/src/astrophoto_mcp/{runtime/runlog,api/http,api/library/client}.py。取消工具开始、普通成功运输和重复回执，保留自身传输、解码及结果未确认证据。
- 前端：修改 frontend/src/api/failureReporting.ts、frontend/src/host/{dialog,notify}.ts、frontend/src/features/{storage/useStorageLifecycle,sidebar/McpIndicator,tasks/taskState,nodes/NodesPage,nodes/errors/open,equipment/pages/EquipmentPage,assets/AssetsPanel,assets/CatalogDetails,assets/DirectImportProgress}、frontend/src/shared/IssueNotice.ts、frontend/src/node_components/fileWidgets.tsx、双语 sidebar.json 与构建产物；普通提示静默，剪贴板失败经 frontend.error 上报。更新 astrophoto/system/{diagnostics,schemas}.py 与 astrophoto/core/error_catalog.py。
- 权威契约更新 docs/modules/{diagnostics,storage}.md、docs/api/http/contracts.md 与生成的 docs/api/inventory.json。
- 源码检查：Ruff、前端 typecheck、lint、build 与 git diff --check 通过。真实 8188 已重启，保留现有 dev-home。通过真实 HTTP 接口打开素材库并核对下载与磁盘内容一致。会话 astrophoto-20261210T090057Z-5d342425-d692-4aaf-9860-21c46c0e01d9.jsonl 为四条 INFO，storage.ready 耗时 110 ms。浏览器启动记录随接口冒烟验证，未标记为用户界面验收。
- 待闭环：更新旧日志测试并运行项目检查，真实新版页面重连、开库失败、前端导入和 MCP 导入尚待按本轮规则复验。



## 整目录备份重建与日志连续性（2026-12-10）

- 已按用户确认采用同级 .astrophoto.backup-N 整目录重命名。原配置、数据库和素材随备份保留，新位置初始化空库。修改 astrophoto/storage/{root_rebuild,lifecycle,runtime,routes,schemas}.py，正常开库和重置使用同级协调锁，重建记录保存在数据根外。
- 修改 astrophoto/host/bootstrap.py、astrophoto/system/startup_log.py，目录切换前暂存当前宿主日志，初始化后迁回。修改 frontend/src/{api/status.ts,features/storage/useStorageLifecycle.ts,i18n/locales/en/sidebar.json,i18n/locales/zh/sidebar.json}、前端构建产物及 docs/modules/storage.md、docs/api/http/contracts.md 和生成清单。
- Windows 隔离验证通过：递增备份名、备份内原素材可读、新库为空、缺失 manifest 或 roots.json、共享锁竞争、Windows 文件占用和释放后重试、改名后中断、初始化开始后中断、两次重启续跑和日志内容保持。Ruff、前端类型检查、lint 和 build 通过。真实 8188 已重启，已有数据根正常 ready，日志下载 HTTP 200。浏览器重置确认交互和 Feature 闭环全量测试待验收。

## 归档记录（2026-12-10）

- 归档日期与去向：2026-12-10，`active/refactor/2026-12-10_启动前日志审核修复` → `completed/refactor/2026-12-10_启动前日志审核修复`。归档前状态：活动；审核宿主启动到用户首次导入前的会话日志，真实宿主验证未执行。。
- 目标与当前方向：补齐启动阶段会话日志，使首次导入前的宿主、前端与 MCP 记录可复核；沿用六字段 JSONL 结构，符合当前诊断方向。
- 已完成与证据：已按六字段 JSONL 与 `astrophoto/system/log_events.py` 注册表完成审核与修复，未新增日志格式、依赖或网络请求；范围与判据见本日志「当前状态」与「未完成项」表。
- 未完成与已知问题：清空 `.artifact/dev-home` 后重启 8188 逐行复核未执行；`test_storage_failure_evidence.py` 两条旧断言未更新；`NotificationReport` 缺 `notification_key`；领域层缺 `STORAGE_UNAVAILABLE`/`WORKSPACE_ERROR` 的 `stage`/`reason_code`；`OSError` 的 `EACCES/EPERM/EROFS` reason 与生命周期层不一致；重连后自动 reload 早于开库完成时的重复通知未观察。
- 未执行验证：真实宿主重启与逐行复核、以及上述缺口对应的测试均未执行。
- 承接：后续承接待定。
