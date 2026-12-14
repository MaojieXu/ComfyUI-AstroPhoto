# 报告 S05：导入三工具（import/add_subframes/import_status）、未确认回执与任务凭据迁移

基线：`main` @ `ff95a297`。本报告为规划期只读探查，未修改源码、测试、文档，未运行测试或宿主。
标注约定：【事实】= 直接读到的代码；【推断】= 由事实推导但未验证；【建议】= 处置方向。
所有路径相对仓库根 `custom_nodes/ComfyUI_AstroPhoto/`。

## 1 覆盖清单

| 项 | 证据 path:line | 事实/推断 |
| --- | --- | --- |
| runtime 已装配业务服务：`assets`、`library`、`equipment`、`optical_trains`、`imports`、`direct_imports` | `src/astrophoto/app.py:33-39` | 事实 |
| 直连样板：`equipment_lookup` 的 to_thread + `storage_request()` + 实例比对 + 后端校验 + 服务调用 | `src/astrophoto/host/mcp_runtime.py:92-108` | 事实 |
| 样板注入点：`McpRuntime(..., equipment_lookup=equipment_lookup(runtime))` | `src/astrophoto/host/extension.py:79-93` | 事实 |
| 样板透传：`McpRuntime.__init__` 存字段，`start()` 传入 `create_http_app` | `src/astrophoto/host/mcp_runtime.py:113-117,182` | 事实 |
| 样板消费端：`create_server(..., equipment_lookup)` → `register_equipment(server, equipment, equipment_lookup)` | `src/astrophoto/mcp/server.py:43-45,63-68` | 事实 |
| 工具侧只在 `equipment_get` 拿到该能力 | `src/astrophoto/mcp/tools/equipment.py:12,25` | 事实 |
| 工具侧使用时保留同一 MCP 错误语义（`StorageError`→域码→`ToolError`），不一致名拒绝 | `src/astrophoto/mcp/operations/equipment/records.py:34-49` | 事实 |
| `library_import` 出站：`LibraryClient.submit` | `src/astrophoto/mcp/api/library/client.py:131-140` | 事实 |
| 入口前缀拼接：`PREFIX='astrophoto/v1/'`、`LibraryAPI.prefix='catalog/'`、`library_request` 再拼 `library/` | `src/astrophoto/mcp/api/http.py:18`、`client.py:37,73-78` | 事实 |
| 导入回执校验：202 + task 前缀必须与 operation UUID 前 8 位一致 | `src/astrophoto/mcp/api/library/client.py:19-33` | 事实 |
| 传输中断/不可解析仍 202 → `ImportOutcomeUnknown` | `src/astrophoto/mcp/api/library/client.py:22-23,44-62` | 事实 |
| 导入状态请求：先 `origins.resolve(task)` 再 GET | `src/astrophoto/mcp/operations/library/imports.py:34-41` | 事实 |
| 追加子帧：MCP 自造 `operation_id`、先登记再 POST `named/append` | `src/astrophoto/mcp/operations/library/imports.py:68-77` | 事实 |
| 任务来源索引：`runtime/mcp/tasks.sqlite3`，表 `tasks(task PK, identity, operation)` | `src/astrophoto/mcp/runtime/task_origins.py:12-13` | 事实 |
| 写入点：提交前写入两条（operation 与 IMP- 别名） | `src/astrophoto/mcp/runtime/task_origins.py:20-30` | 事实 |
| 读取点：无记录返回 None，实例不符抛 `TASK_ORIGIN_UNAVAILABLE` | `src/astrophoto/mcp/runtime/task_origins.py:32-46,64-76` | 事实 |
| 登记前先取绑定并比对实例，不符 `TARGET_INSTANCE_MISMATCH` | `src/astrophoto/mcp/runtime/task_origins.py:51-62` | 事实 |
| 未确认写入判据：`HostResponseError.status>=500`，否则 `str(error)` 前缀 `NETWORK_ERROR:`/`TIMEOUT:`/`INVALID_RESPONSE:` | `src/astrophoto/mcp/api/errors.py:66-70` | 事实 |
| `write_result_unconfirmed` 的调用方只有设备/项目删除与项目引用，导入工具不调用它 | `src/astrophoto/mcp/operations/equipment/deletion.py:40`、`operations/projects/deletion.py:29`、`references.py:38`、`tree.py:154,171,189,225` | 事实 |
| 导入的“未确认”另由 `ImportOutcomeUnknown` 表达，runlog 单独判定 | `src/astrophoto/mcp/api/errors.py:60-64`、`src/astrophoto/mcp/runtime/runlog.py:234-240` | 事实 |
| 后端目录导入路由 | `src/astrophoto/assets/imports/routes.py:31-40,61-64` | 事实 |
| 后端服务入口：`import_catalog`/`append_subframes`/`append_named_subframes`/`catalog_status` | `src/astrophoto/assets/imports/service.py:73-93,95-113` | 事实 |
| 提交主流程：`_submit_manifest` 在 `registry.lock()` 内查重、预检、`ops.create`、`ops.submit` | `src/astrophoto/assets/imports/service.py:298-387` | 事实 |
| IMP- 别名解析 | `src/astrophoto/storage/operations.py:111-131` | 事实 |
| 别名与操作同事务写入：`session.add(StorageOperation)` + `session.add(LibraryRecord(id=task, kind="catalog_task"))` | `src/astrophoto/storage/operations.py:73-101` | 事实 |
| 状态投影：`status()` 输出 `operation_id/kind/phase/uncertain/workspace_id/receipt/created_ns/origin/cancel_requested/cancellable/error`，`classify_status` 得 `status` | `src/astrophoto/storage/operations.py:25-33,133-155` | 事实 |
| 调度失败仍返回已登记的 `operation_id`/`task` | `src/astrophoto/assets/imports/service.py:365-380` | 事实 |
| 两种导入共用登记：`register_file`/`associate_project` | `src/astrophoto/assets/imports/intake.py:25-63` | 事实 |
| 直传服务：`preview/start/status/cancel/put` | `src/astrophoto/assets/direct_imports/service.py:164-258,520-619,621-...` | 事实 |
| 直传路由（含 PUT raw） | `src/astrophoto/assets/direct_imports/routes.py:14-27,30-54,57-68` | 事实 |
| 直传配额/写入器：`PhysicalWriters.claim` + `registry.lease` | `src/astrophoto/storage/import_planner.py:169-217`、`direct_imports/service.py:596-604` | 事实 |
| 导入（主机路径）也借用直传写入器 | `src/astrophoto/assets/imports/service.py:414-422`（`direct_imports.writers.claim`） | 事实 |
| dispatch 实例头校验 `X-AstroPhoto-Instance-ID` | `src/astrophoto/api/dispatch.py:363-368` | 事实 |
| dispatch 存储租约与线程：`storage_request()`，同步 handler `asyncio.to_thread` | `src/astrophoto/api/dispatch.py:370-383,461` | 事实 |
| 生命周期租约语义（reset 等待请求结束） | `src/astrophoto/storage/lifecycle.py:321-334` | 事实 |
| MCP 侧实例固定：binding 后比对，不符直接 `TARGET_INSTANCE_MISMATCH` | `src/astrophoto/mcp/api/http.py:120-133` | 事实 |
| MCP 目标绑定来自 `/status`（`data_home` + `storage_instance_id`） | `src/astrophoto/mcp/api/status.py:66-77,103-119`、`src/astrophoto/system/status.py:77` | 事实 |
| 数据根布局把 `runtime/` 声明为 `open`，未声明 `runtime/mcp/` | `src/astrophoto/storage/layout.py:132-141` | 事实 |
| 重置只处理 `config/settings.json` 与业务库文件，不触碰 `runtime/` | `src/astrophoto/storage/reset.py:368-372` | 事实 |
| 数据根重建整体重命名旧根为备份（旧任务索引随旧根移走） | `src/astrophoto/storage/root_rebuild.py:96-112` | 事实 |
| `catalog_task` 别名行不被精简（`compact_tasks` 只处理 `storage_operations` 与 `direct_import`） | `src/astrophoto/storage/history.py:62-63,66-99,112-144` | 事实（别名行无清理路径） |
| 现有门禁：MCP 内仅允许 `runtime/task_origins.py` 使用 sqlite/sqlalchemy，且断言该文件存在 | `tests/packaging/test_library_architecture.py:93-108`（`allowed` 在 96，`assert allowed.is_file()` 在 97） | 事实 |
| 门禁另一条：域写入必须在 `*writes.py`，不得自带事务 | `tests/packaging/test_library_architecture.py:69-91` | 事实 |
| 文档现状：MCP 四层描述 + “唯一自动门禁是 SQLite 限制” | `docs/modules/mcp.md:25` | 事实 |
| 文档现状：`tasks.sqlite3` 定位描述 | `docs/architecture.md:48,63`、`docs/development.md:19` | 事实 |
| 文档现状：MCP 本地任务来源失败语义 | `docs/api/mcp/contracts.md:82-85,101-102` | 事实 |
| 文档现状：后端 `IMPORT_SCHEDULING_FAILED` 与 “MCP 本地登记失败” | `docs/api/http/contracts.md:82` | 事实 |
| Skill 文本要求用任务号回查 | `src/astrophoto/mcp/skills/astrophoto-management/SKILL.md:16` | 事实 |

## 2 业务链对照

`library_import` / `library_add_subframes` / `library_import_status` 三条链路完整，另附直传五条作为对照。dispatch 的 typed JSON 统一在 `src/astrophoto/api/dispatch.py:385-425`（`spec.action(target, call)` 在 419），raw 路由在 `428-432`，实例头校验在 `363-368`。

| 工具或入口 | MCP 当前出站(MCP 模块:行 → HTTP 方法 路径) | 后端路由(router 文件:行) | dispatch 处理(dispatch.py:行) | 目标服务方法与签名(文件:行) | 请求/响应模型(文件:行) | 事务/租约/线程 | 备注 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `library_import` | `mcp/api/library/client.py:131-139`（`submit`，先 `origins.record` 132-134）→ `import_request` 79-92 → `library_request` 73-78 → **POST** `astrophoto/v1/library/catalog-import` | `assets/imports/routes.py:61-62`（202，`caller="agent"`，`auth="library"`） | 385-425（typed JSON；419 调用处理器） | `AssetImportService.import_catalog(self, sources, catalog: AgentImportCatalog, *, project=None, operation_id=None, origin="browser")` `assets/imports/service.py:73-79` → `_submit_catalog` 89-93 → `_submit_manifest` 298-387 | 请求 `AgentCatalogImport` `assets/imports/schemas.py:146-149`（复用 `CatalogImportSources` 142-144、`SourcePaths` 77、`AgentImportCatalog` 76、`ProjectTarget` 115-124）；响应 `CatalogTask` 174-180 | 服务内 `registry.lock()`（299）→ read 分支持久化预览 → `ops.create`（`storage/operations.py:74-101`，write 事务）→ `ops.submit`（`operations.py:281-282`，线程池）；dispatch 侧 `storage_request()` 租约 + `asyncio.to_thread`（`dispatch.py:370-383,461`） | 提交前先做一次 `GET /status` 取实例并写 sqlite（`task_origins.py:57-62`）；`origin="agent"` 由路由固定（`routes.py:31-36`） |
| `library_import_status` | `mcp/operations/library/imports.py:34-41`（`TASK_PATTERN` 校验 35-39 + `origins.resolve` 40）→ `import_request(..., result="operation_status")` `client.py:79-92` → **GET** `astrophoto/v1/library/catalog-import/{reference 或 task}` | `assets/imports/routes.py:63-64`（`path_model=TaskPath`，`caller="agent"`） | 385-425（419） | `AssetImportService.catalog_status(self, task)` `assets/imports/service.py:95-113` → `Operations.resolve_catalog_task` `storage/operations.py:111-131` → `Operations.status` 133-155 | 路径 `TaskPath` `assets/imports/schemas.py:151-153`（`CanonicalId` 或 `^IMP-` 前缀）；响应 `ImportStatus` 212-220 / `ImportReceipt` 192-210；MCP 侧 `ImportStatus` `mcp/api/library/models.py:52-70`、`ImportReceipt` 25-50 | 读会话（`operations.py:134`）；MCP 侧再用 `expected_instance` 固定（`http.py:127-133`） | `task` 为 UUID 时跳过别名校验（`imports/service.py:96`）；`TaskPath` 正则只校验前缀，不校验 8 位十六进制（151-153） |
| `library_add_subframes` | `mcp/operations/library/imports.py:68-77`（自造 UUID 69，`origins.record` 71-72）→ **POST** `astrophoto/v1/library/named/append` | `assets/library/routes.py:70-71`（202，`caller` 未限，`auth="library"`；`response_model=CatalogTask`） | 385-425（419） | 处理器 `assets/library/named.py:71-73` `append(runtime, request)` → `AssetImportService.append_named_subframes(self, collection_name, sources, *, operation_id=None)` `imports/service.py:85-87` → `_submit_catalog` 89-93 | 请求 `AppendInput`（= `CatalogImportSources`+`NameInput`）`assets/library/named.py:30-31`；响应 `CatalogTask` `imports/schemas.py:178-180` | 同 `library_import`；`_selection` 内按名字查集合与其唯一受管目录（`imports/service.py:132-143`） | 名字不存在由 `catalog_queries.collection_by_name` 抛错（`imports/service.py:134-135`） |
| （浏览器）主机路径导入 | 无 MCP 出站 | `assets/imports/routes.py:50-51`（`POST /assets/import`，202，`caller` 未限） | 385-425（419） | `import_assets(self, request: ImportSubmission, *, short_task=False)` `imports/service.py:271-273` → `_submit_manifest`（无短任务别名） | `ImportSubmission` `imports/schemas.py:137-140`；响应 `OperationId` 174-176 | 同上 | 与 MCP 链路共用 `_submit_manifest`，但不写 `catalog_task` 别名（`operations.py:96` 仅 `short_task`） |
| （浏览器）直传预览 | 无 | `assets/direct_imports/routes.py:60`（`POST /library/direct-imports/preview`，quiet） | 385-425（419） | `DirectImportService.preview(manifest: PreviewRequest)` `direct_imports/service.py:164-211` | `PreviewRequest` `direct_imports/schemas.py:30-63`；`PreviewResponse` 85-92 | write 会话写预览行（`direct_imports/writes.py:14-18`）；`plan_import` 分配工作区（`import_planner.py:241-...`） | 预览 UUID + 30 分钟过期（`service.py:207`） |
| （浏览器）直传建作业 | 无 | `routes.py:62`（`POST /library/direct-imports`，201） | 419 | `start(preview_id, key)` `direct_imports/service.py:213-240` | `StartRequest` `schemas.py:65-68`；`JobResponse` 114-126 | `registry.lock()` + `capacity.lock` + write 事务（`service.py:213`） | 幂等键复用同一 job（`queries.job_for_key`，`queries.py:35-38`） |
| （浏览器）直传上传 | 无 | `routes.py:66`（`PUT /library/direct-imports/{id}/files/{entry_id}`，raw） | 428-432（`dispatch_raw`，432 调用 `spec.action(service, call, request)`） | `routes.put_file` `direct_imports/routes.py:30-54` → `service.put(job_id, entry_id, length, read, preferred)` `service.py:520-551` → `_put` 553-619 | `UploadPath` `schemas.py:70-71`、`UploadQuery` 74-75；`FileReceipt` 128-131 | `asyncio.to_thread`（`routes.py:53`）；worker 内 `writers.claim(root)` + `registry.lease(target)`（`service.py:583-584`）；文件行发布在 DB 写事务内（`service.py:456,484`） | 背压读由 `run_coroutine_threadsafe` 回主循环（`routes.py:33-49`） |
| （浏览器）直传状态/取消 | 无 | `routes.py:63,64` | 419 | `status(job_id)` `service.py:242-258`；`cancel(job_id)` 621-... | `JobResponse` 114-126 | 读会话；取消再逐条占租约清理（`service.py:625-655`） | `paused` 由 `active_job_ids` 派生（`service.py:249-250`） |

## 3 目标直连入口

【建议】新增一个宿主能力工厂，与 `equipment_lookup` 同形（`host/mcp_runtime.py:92-108`）：`library_imports(runtime)` 返回带三个异步方法的小对象，只在 `mcp/server.py` 装配处传给 `register_library`，不进入其他工具。三个方法分别对应三条链路，全部只调用 `storage.imports`（`app.py:37`）与 `storage.operations`（`runtime.operations`，`storage/runtime.py:103` 装配）。

| 拟新增的宿主能力方法 | 参数校验 | 实例校验 | 异常映射 | 线程与租约 |
| --- | --- | --- | --- | --- |
| `submit(instance_id, operation_id, sources, catalog, project=None)` → `{"operation_id","task","instance_id"}` | 在 worker 内用后端模型重建请求：`AgentImportCatalog`（`assets/imports/schemas.py:76,146-149`）、`SourcePaths`（77，1..10000）、`ProjectTarget`（115-124）、`CanonicalId`（`api/contract.py`）；`catalog` 为 dict 时用 `TypeAdapter(AgentImportCatalog).validate_python`，`ValidationError` 转 `StorageError("INVALID_REQUEST", details=..., diagnostic=FailureEvidence("validate_import_request","validate_input"))`，与 `direct_imports/service.py:49-58` 的 `_CATALOG_INPUT`/`_recheck_saved_catalog` 做法一致 | `instance_id != storage.workspaces.instance_id` → 返回 `None`（过渡态回退 HTTP，语义同 `mcp_runtime.py:98-100`）；目标态直接 `StorageError("TARGET_INSTANCE_MISMATCH")`（码已在 `core/error_catalog.py:27`，409） | `StorageError` 原样抛出（MCP 侧沿用 `equipment/records.py:34-44` 的“域码→ToolError 文本”模式）；非 `StorageError` 异常在 MCP 侧转 `ImportOutcomeUnknown(operation_id)`，因为 `operation_id` 由调用方生成，可安全回查 | `asyncio.to_thread`；worker 内 `with runtime.lifecycle.storage_request() as storage:`（`lifecycle.py:321-334`），`storage is None` → `StorageError("STORAGE_NOT_OPEN")`；调用 `storage.imports.import_catalog(sources, model, project=..., operation_id=operation_id, origin="agent")`（`imports/service.py:73-79`） |
| `status(instance_id, task)` → `ops.status` 原样 dict | `TaskPath` 等价校验（`schemas.py:151-153`）；`TASK_PATTERN`/`canonical_id` 留在 MCP（`operations/library/imports.py:35-39`），保持现有 `INVALID_TASK` 语义 | 同上（不符即拒绝，不回退——D3「错误实例拒绝查询」） | `StorageError` 直传；`OPERATION_NOT_FOUND`、`RECOVERY_REQUIRED`、`TARGET_INSTANCE_MISMATCH` 均为已登记码 | `asyncio.to_thread` + `storage_request()`；`storage.imports.catalog_status(task)`（`imports/service.py:95-113`） |
| `append(instance_id, operation_id, collection_name, sources)` → 同上 | `AppendInput` 等价（`assets/library/named.py:30-31`）+ `SourcePaths` | 同上 | 同上 | `asyncio.to_thread` + `storage_request()`；`storage.imports.append_named_subframes(name, sources, operation_id=...)`（`imports/service.py:85-87`） |

【事实】`_submit_manifest` 全程同步且会做 DB 写、容量检查与线程池调度（`imports/service.py:298-387`），因此不适合在事件循环线程直接调用；`asyncio.to_thread` 是必要的，与 dispatch 的做法一致（`dispatch.py:461`）。

【事实】`insert ... catalog_task` 与 `StorageOperation` 在同一事务（`storage/operations.py:88-101`），因此“已登记但有别名/无别名”两种残局已在后端有明确错误码（`operations.py:111-131`）。

## 4 文件与符号清单

| 动作 | 文件 | 行范围 | 符号 | 说明 |
| --- | --- | --- | --- | --- |
| 修改 | `src/astrophoto/storage/operations.py` | 96 | `Operations.create` | `LibraryRecord(id=task, kind="catalog_task", data={"operation_id": ...})` 增加 `"instance_id": self.runtime.workspaces.instance_id`（无 DDL，`library_records.data` 为 JSON，`database/library_models.py:21-26`） |
| 修改 | `src/astrophoto/storage/operations.py` | 111-131 | `Operations.resolve_catalog_task` | 读取 `alias.data["instance_id"]` 并与当前实例比对；缺失或格式非法 → `RECOVERY_REQUIRED`（沿用 118-131 的 `read_failed`/`state_conflict` 证据），实例不符 → `TARGET_INSTANCE_MISMATCH`（证据 `("resolve_task_reference","workspace_identity_mismatch")`，与 `dispatch.py:363-368` 对齐） |
| 修改 | `src/astrophoto/assets/imports/schemas.py` | 178-180 | `CatalogTask` | 增加 `instance_id: CanonicalId`（`instance_id` 为 `str(uuid4())`，`storage/initializer.py:119-121`） |
| 修改 | `src/astrophoto/assets/imports/service.py` | 89-93 | `_submit_catalog` | 返回 `{"operation_id","task","instance_id": self.registry.instance_id}` |
| 新增 | `src/astrophoto/host/mcp_runtime.py` | 109 之后 | `library_imports(runtime)` | 直连能力工厂（三个异步方法），实现 §3 |
| 修改 | `src/astrophoto/host/mcp_runtime.py` | 113-117,182 | `McpRuntime.__init__`、`start` | 新增 `library_imports=None` 参数并透传 `create_http_app` |
| 修改 | `src/astrophoto/host/extension.py` | 79-93 | `on_load` | `McpRuntime(..., library_imports=library_imports(runtime))` |
| 修改 | `src/astrophoto/mcp/server.py` | 43-45,63-68,82-86 | `create_server`、`create_http_app` | 新增 `library_imports` 透传；删除 `TaskOrigins(url, transport, http)`（64） |
| 修改 | `src/astrophoto/mcp/tools/library/imports.py` | 11,38-40,51,61-62 | `register_library_import_tools` | 第三参由 `origins` 换成 `library_imports`；`library_import_status` 增加可选 `instance` 入参（来源为回执里的 `instance_id`） |
| 修改 | `src/astrophoto/mcp/operations/library/imports.py` | 16-31,34-66,68-77 | `import_asset`/`import_status`/`add_subframes` | 优先走 `library_imports`；过渡态 `None` 时回退现有 HTTP；`import_status` 用 `instance` 或当前 binding 作凭据 |
| 修改 | `src/astrophoto/mcp/api/library/client.py` | 131-140 | `LibraryClient.submit` | 删除 `origins` 参数与 `origins.record`（132-134），保留 `operation_id` 生成，作为回查凭据 |
| 修改 | `src/astrophoto/mcp/api/errors.py` | 60-70 | `ImportOutcomeUnknown`、`write_result_unconfirmed` | 判定改由 code 驱动（`IMPORT_OUTCOME_UNKNOWN`、`*_UNCONFIRMED`），删除 `str(error).startswith(("NETWORK_ERROR:", ...))`；`core/error_catalog.py:33-35` 的 `UNCERTAIN` 需补登 `OPERATION_UNCONFIRMED`/`IMPORT_OUTCOME_UNKNOWN`（现状：`storage/operations.py:229` 使用 `OPERATION_UNCONFIRMED` 但 `core/error_catalog.py` 未登记） |
| 删除 | `src/astrophoto/mcp/runtime/task_origins.py` | 1-76 | 整文件 | `TASKS`/`SCHEMA`/`record_operation`/`query_origin`/`TaskOrigins` 全部移除 |
| 修改 | `tests/packaging/test_library_architecture.py` | 93-108 | `test_only_the_mcp_owned_task_index_uses_sqlite` | 删除 `allowed`/`assert allowed.is_file()`（96-97），改为断言 `src/astrophoto/mcp/**` 中不存在 `sqlite3`/`sqlalchemy` 导入（无豁免） |
| 修改 | `docs/modules/mcp.md` | 25 | 分层与门禁描述 | 门禁改为“零 sqlite”，并删“任务来源”表述 |
| 修改 | `docs/architecture.md` | 48,63 | 模块职责表 / 数据库边界 | 删除 `tasks.sqlite3` 条目，改为“任务来源随业务库” |
| 修改 | `docs/development.md` | 19 | MCP 目录说明 | 删除 `runtime/` 中的“任务来源” |
| 修改 | `docs/api/mcp/contracts.md` | 82-85,101-102 | 导入契约 | 删除 `TASK_ORIGIN_STORAGE_ERROR`/“回到该实例查询”，写入“回执携带 `instance_id`、按该实例校验” |
| 修改 | `docs/api/http/contracts.md` | 82 | 导入契约 | 删除“MCP 本地的任务来源登记失败时”，补充 `instance_id` 与错误实例拒绝 |
| 修改 | `docs/api/inventory.json` + `docs/api/reference/*` | — | 生成物 | 工具入参/出参变化需用 `scripts/api_inventory.py` 与 `scripts/render_api_reference.py` 重生成 |
| 修改 | `src/astrophoto/mcp/skills/astrophoto-management/SKILL.md` | 16 | 导入说明 | 增加“回执里的 `instance_id` 与任务号一起保留” |
| 修改 | `.agents/skills/mcp-develop/SKILL.md` | — | 开发约定 | 删除任务来源 sqlite 约定（decision-list Q5 影响面已列） |

【建议】不需要新表、不需要新列、不需要迁移脚本：`library_records` 已是业务库的通用 JSON 记录表（`database/library_models.py:21-26`），`catalog_task` 行已由后端在 `short_task=True` 时写入（`storage/operations.py:96`）。这是“来源实例落到业务数据库”的最小改动面。

## 5 测试清单

| 测试文件 | 用例或参数组 | 覆盖点 | 缺口 |
| --- | --- | --- | --- |
| `tests/backend/test_agent_direct_rules.py` | `test_import_alias_write_failure_rolls_back_operation`（12-30）、`test_catalog_import_client_id_recovers_original_operation`（33-54）、`test_agent_import_status_distinguishes_missing_plan_data`（55-71）、`test_import_alias_corruption_is_not_a_different_task`（179-195）、`test_import_alias_with_missing_operation_requires_recovery`（197-210）、`test_idempotent_import_with_missing_alias_requires_recovery`（212-230） | 别名与操作同事务、客户端 UUID 复用、别名损坏、别名缺操作 | 无“别名实例与当前实例不符”用例：需为 `resolve_catalog_task` 新增 `instance_id` 缺失/不符两组参数（预期 `RECOVERY_REQUIRED` / `TARGET_INSTANCE_MISMATCH`） |
| `tests/backend/test_task_history.py` | `test_compaction_keeps_summary_and_protects_unfinished_or_retryable_tasks`（21）、`test_direct_import_entry_details_are_removed_but_job_summary_remains`（47）、`test_uncertain_and_failed_entries_are_never_compacted`（122）、`test_dry_run_does_not_mutate_operation_details`（153） | 精简不触碰未结束/未确认任务 | `catalog_task` 别名永不被精简，无用例与文档说明（见 §6-7） |
| `tests/backend/test_storage_init.py` | 122（拒绝 `catalog_task` 事务内写入的断言）、142（直接构造别名行） | 建库与别名行契约 | 142 构造的 `data` 只有 `operation_id`，加入 `instance_id` 后该用例不改会隐藏“缺失字段”路径，需显式覆盖两种 data 形态 |
| `tests/backend/test_import_planner.py` | 全部 | `plan_import`/`check_destination`/路径长度 | 与 MCP 迁移无关，作为共享函数回归 |
| `tests/mcp/domains/library/test_imports.py` | `test_scheduling_failure_preserves_safe_task_and_operation_references`（10）、`..._does_not_trust_mismatched_identifiers`（22）、`test_accepted_import_with_invalid_task_is_not_reported_as_unsubmitted`（33，参数 4 组）、`test_accepted_import_with_unreadable_receipt_requires_checking_host`（50，参数 2 组）、`test_import_status_*`（64-225）、`test_import_forwards_project_and_validates_project_receipt`（226） | 回执校验、`IMPORT_RECEIPT_INVALID`、状态字段校验、项目回执 | 迁移后“回包中断”不再存在，`IMPORT_RECEIPT_INVALID` 用例需改为“直连返回结构非法”或移到 HTTP 回退测试；缺“非 StorageError 异常 → `IMPORT_OUTCOME_UNKNOWN` 携带 operation_id”用例 |
| `tests/mcp/domains/library/test_import_recovery.py` | `test_import_unknown_receipt_recovers_only_from_original_storage`（8-57）、`test_import_status_resolves_task_from_host_when_origin_record_is_missing`（59-77）、`test_import_origin_is_recorded_before_submission_and_collision_fails`（80-107） | `IMPORT_OUTCOME_UNKNOWN` 回查、`TASK_ORIGIN_UNAVAILABLE`、提交前登记失败 | 三个用例的语义按 D3 全部改变：需改写为“回执 `instance_id` 与当前实例不符 → `TARGET_INSTANCE_MISMATCH`/拒绝”和“直连能力返回 None 时回退 HTTP” |
| `tests/integration/test_library_mcp.py` | `test_append_subframes_pins_target_before_lookup_and_submission`（79-106）、`test_asset_import_submits_names_to_original_instance`（137-169）、`test_import_failure_limit_matches_mcp_completed_receipt`（260-280）、`test_name_tools_import_append_and_calibration`（283-...）、`test_mcp_logs_before_host_then_browser_opens_first_library`（25-78） | 提交前实例固定、config 形态、回执投影 | 两个 monkeypatch（`LibraryAPI.import_request`、`LibraryClient.submit`）签名将变化；需补“直连命中时不产生 HTTP 请求”的计数器断言（可仿 `tests/integration/test_equipment_api.py:396-416`） |
| `tests/integration/test_mcp_runtime.py` | `test_equipment_lookup_follows_one_live_storage_instance`（301-337）、`test_equipment_lookup_keeps_storage_open_until_the_read_finishes`（339-370+） | 双实例隔离、关库返回 None、租约保持到读结束 | 需按同一形状新增 `library_imports` 的：双实例互不可见、关库返回 None、提交期间租约阻止关闭、`operation_id` 透传 |
| `tests/integration/test_library_http_contracts.py` | 151-152（直传预览体积）、159-160（caller 区分）、184-191（agent 受理与 `IMP-` 查状态） | 路由契约、caller/权限 | `CatalogTask` 增加 `instance_id` 后 184-191 的响应断言需补字段 |
| `tests/integration/test_photography_library.py` | 319-328、351-359、380、1068、1119、1243-1250、1293-1302（`/library/catalog-import`）；1157-1165、1203-1216、1257、1818、1914、2092（直传）；2168（`retry-remaining`） | 端到端导入、直传、追加、重试 | 需补“`IMP-` 别名在不同实例库中不可解析”的端到端拒绝用例 |
| `tests/integration/test_direct_import.py` | 57、75、89、121、151、661、726、768、812、845、869、887、912、944、964、982、1006、1038、1078、1108、1137、1171、1198、1229 等 39 例 | 直传全部补偿/恢复/并发路径 | 不属于本次迁移；若统一两套流水线需同步回看其中 280-660 的“阶段失败保留字节”用例 |
| `tests/packaging/test_library_architecture.py` | 36-58（路由处理器无库依赖）、60-67（无 aiohttp）、69-82（SQL 变更在 writes）、84-91（写入不自治事务）、93-108（唯一 SQLite 豁免） | 架构门禁 | 96-97 在删除 `task_origins.py` 后必然失败，必须同批改；建议改为“零 sqlite/sqlalchemy” |
| `tests/packaging/test_api_inventory.py` | 84-112（工具名与 inputSchema 与 `docs/api/inventory.json` 一致）、15-19（HTTP 定义一致） | 契约快照 | `library_import_status` 增参后若不重生成 inventory 必失败 |
| `tests/mcp/runtime/host_binding/*` | `test_instance_guard.py`、`test_http_identity.py`、`test_library_unavailable.py` | 实例头、目标绑定、库不可用语义 | 迁移后实例校验从 header 迁到能力层，这些用例断言的是 HTTP 头，需要区分“HTTP 回退仍守头”与“直连守实例” |
| `tests/mcp/protocol/skills/test_management_skill.py` | 全部 | Skill 文本与工具清单一致 | Skill:16 改动后需核对文本断言 |

## 6 冲突与风险

| 问题 | 证据 | 影响 | 建议 |
| --- | --- | --- | --- |
| 1. 未确认写入的判据是 message 前缀，不是 code | `mcp/api/errors.py:66-70`（`str(error).startswith(("NETWORK_ERROR:", ...))`），`HostResponseError` 分支才看 `status` | 文案一改幂等判定即变；导入路径根本不用它，另用 `ImportOutcomeUnknown`（`client.py:23,48,55,61`）+ runlog 特殊名判断（`runlog.py:234-240`），两套判据并存 | 按 Q3-A 改为 `code` 驱动：`ImportOutcomeUnknown` 带 `IMPORT_OUTCOME_UNKNOWN`，`UNCERTAIN = {"EXPORT_COMMIT_UNCERTAIN","SIRIL_RESULT_UNCONFIRMED","OPERATION_UNCONFIRMED","IMPORT_OUTCOME_UNKNOWN"}`（`core/error_catalog.py:33-35` 现状只有前两项） |
| 2. `tasks.sqlite3` 落在数据根内且不在布局声明里 | `task_origins.py:12`（`runtime/mcp/tasks.sqlite3`）；`storage/layout.py:132-141` 只声明 `runtime`、`runtime/locks`、`runtime/logs`、`runtime/cache`；`docs/architecture.md:63` 称其“不能当作扩展业务库” | 依赖 `runtime` 是 `open` 目录（`layout.py:134`）才不被开库拒绝；与文档定位冲突；数据根重置不清理它（`reset.py:368-372` 只删 settings/业务库），重置后索引指向消失的操作 | 删除该库（本报告 §4）；若过渡期必须保留，至少在布局中声明并纳入重置清理 |
| 3. 索引根的来源是 `/status` 的 `data_home`，不是运行中的 runtime 目录 | `task_origins.py:51-55` + `mcp/api/status.py:75-77` + `system/status.py:77` | 【推断】主机切换活动数据根后，旧索引留在旧根，`query_origin` 返回 None，退化为“按任务号向当前宿主查询”，与“原宿主不可用”语义不一致 | 迁移后不再需要该根；若保留过渡，需明确“索引按 data_home 分区”的限制 |
| 4. 两条导入流水线的目录发布与作业模型不对称 | 文件行两侧都在 DB 写事务内发布：`imports/service.py:662,694-695`、`direct_imports/service.py:456,484`；差异在父目录——直传先建暂存目录、写 `directory_intent` 再在事务外 `publish_object(staged, dest.parent)`（`direct_imports/service.py:390-443`，发布在 439），主机路径导入只在事务内 `mkdir(parents=True)`（`imports/service.py:694`），追加场景靠 `CollectionDirectory` 所有权（`imports/writes.py:12-20`、`imports/queries.py:13-22`）；作业模型也不同（`StorageOperation` 回执 vs `direct_import`/`direct_import_entry` 行，`storage/operations.py:88-101`、`direct_imports/writes.py:21-36`） | 统一入口时不能把一方的目录发布/回执模型套给另一方，否则破坏“已发布字节保留可回查”的既有补偿契约（`tests/integration/test_direct_import.py:495-577`） | 只共享“纯函数”步骤（本节末表），保留两条作业模型与事务 owner |
| 5. 提交路径在 `registry.lock()` 内做 DB 写与调度，直连必须在线程内持租约 | `imports/service.py:298-387`；租约语义 `lifecycle.py:321-334`、`dispatch.py:370-383` | 若在事件循环线程直接调用，重置/关库可与提交交错，或阻塞事件循环（`ops.create` 为同步 DB 写） | 能力方法一律 `asyncio.to_thread` + `storage_request()`，与 `mcp_runtime.py:92-108` 一致；补 `test_mcp_runtime.py` 同形用例 |
| 6. 两处独立的实例校验会在迁移中丢失 | 提交前固定：`mcp/operations/library/imports.py:31`（`expected_instance=target[1]`）；登记前比对：`task_origins.py:57-62`；HTTP 头比对：`http.py:127-133`、`dispatch.py:363-368` | 迁移后若只比一次，会失去“绑定后、提交前换实例即拒绝”的行为 | 合并到能力方法的 `instance_id` 入参与 MCP 侧 `target_binding` 两段：先 binding 再调能力，能力内再比一次（同 `equipment_lookup` 的双重校验） |
| 7. 别名行永不过期 | `storage/history.py:62-63,66-99,112-144` 只处理 `StorageOperation` 与 `direct_import`；`catalog_task` 行无删除路径（全仓仅 `operations.py:96` 写入、`111-131` 读取） | 长期运行的库会累积别名行；加入 `instance_id` 不改变这一点，但会扩大每行体积 | 【建议】本次只加字段；另记一条待办：别名行随 `storage_operations` 精简同批清理（需先确认 Agent 回查窗口） |
| 8. 门禁与文档互相矛盾，改一处即破 | `tests/packaging/test_library_architecture.py:96-97`（`allowed = ...task_origins.py` + `assert allowed.is_file()`）；`docs/modules/mcp.md:25`（称门禁是“对 MCP 直接使用 SQLite 的限制”） | 删除 `task_origins.py` 后该测试必然失败；文档描述与实际门禁不一致 | 同批改：门禁改为“`mcp/` 零 sqlite/sqlalchemy”，文档同步 |
| 9. `library_import_status` 的 UUID 分支绕过别名校验 | `imports/service.py:96`（`task.startswith("IMP-")` 才 resolve） | 迁移后两条分支的实例证据不同：别名有 `instance_id`，裸 UUID 只能靠“本库存在”间接证明 | 在能力层统一：先按实例校验入参，再按 task 形态解析；文档写明 UUID 回查只在本实例有效 |
| 10. `TaskPath` 只校验前缀 | `assets/imports/schemas.py:151-153`（`Field(pattern="^IMP-")`）；MCP 侧强校验 `TASK_PATTERN`（`operations/library/imports.py:13,35-39`） | 删除 MCP 本地索引后，若 MCP 侧模式校验被削弱，非法任务号会落到后端得到 `OPERATION_NOT_FOUND` 而非 `INVALID_TASK` | 保留 MCP 侧 `TASK_PATTERN`/`canonical_id` 前置校验，不下移 |
| 11. 直连后 HTTP 审计行消失 | 请求日志在 dispatch 生成（`api/dispatch.py:170-200`）；`operation.queued` 依赖 `runlog.origin_fields()`（`storage/operations.py:97-100`、`system/runlog.py:95-106`） | 【推断】`http.request` 不再记录，MCP 侧 `mcp.tool` 仍有记录（`runlog.py:180-250`）；两处 `initiator` 可能从 `agent` 变 `system` | 目标态接受（先例：`equipment_lookup` 也无 `http.request`）；过渡态保留 HTTP 回退时逐工具对比一次日志 |
| 12. 迁移会改三个回执/状态契约 | `CatalogTask`（`imports/schemas.py:178-180`）、`ImportStatus`（212-220）、MCP `ImportStatus`（`models.py:52-70`）、inventory 快照（`docs/api/inventory.json:20076,20109`） | 前端任务面板读 `GET /library/catalog-import/{id}` 与 `/storage/operations`（`docs/api/http/contracts.md:24`），新增字段向后兼容，但生成物必须重生成 | 字段只增不改；`instance_id` 设为可选输出（`MISSING` 语义同其他可选字段），避免旧库行缺字段时 500 |
| 13. `import_catalog` 与预览路径的 `settings_revision` 语义不同 | `import_catalog` 内部补 `settings_revision` 并走预览（`imports/service.py:304-308`）；浏览器路径显式带 revision 并复用预览 id（`imports/service.py:319-345`） | 直连若错误地复用浏览器信封（`ImportSubmission`，`schemas.py:137-140`）会强制要求 `preview_id`/`idempotency_key` | 直连必须走 `import_catalog`（Agent 信封），不要复用 `/assets/import` 的服务方法 |

### 导入与直传：共用与分叉

| 阶段 | 主机路径导入（`assets/imports/service.py`） | 直传（`assets/direct_imports/service.py`） | 可共享的公开函数 |
| --- | --- | --- | --- |
| 目录/清单预检 | 扫描磁盘目录：`_selection` 115-173、`_files` 175-205、`_walk` 207-240、`inspect_folder` 242-263 | 客户端清单：`preview` 164-211 + `plan_import`（`storage/import_planner.py:241+`） | `catalog.planning.preflight`/`prepare`（`assets/catalog/planning.py:17-76`）、`rules.import_attributes`、`require_classified_capture`（`planning.py:9-15`）、`library.validate_import`；`check_destination`/`disk_name_key`/`managed_destination`/`managed_relative_key`（`import_planner.py:34-58`、`library/managed_paths.py`） |
| 目标分配 | `capacity.select_workspace`（`imports/service.py:271,357`）、`capacity.check` | `plan_import` 返回 lanes（`direct_imports/service.py:181,195-200`） | `storage/capacity.py:105-183` |
| 命名与冲突决策 | `_assign_destinations` 448-491（冻结 `relative_key` 与顺序） | 预览期固定 `relative_key`（`direct_imports/service.py:195-200`） | `managed_relative_key`、`check_destination`、`queries.group_owns_directory`（`assets/imports/queries.py:13-22`） |
| 复制 | `stage_copy`（`storage/manager.py:43-75`）到 `.staging/{operation_id}/{file}.part`（`imports/service.py:498-509`） | 流式写 `.staging/direct-{entry}.part`（`direct_imports/service.py:294-366`） | `fingerprint`/`source_stat`（`manager.py:17-33`）、`identity`（`direct_imports/service.py:94-101`）、`remove_stage`（`manager.py:105-112`） |
| 发布 | 事务内 `mkdir` 父目录并 `publish_object`（`imports/service.py:694-695`） | 目录：暂存目录 + `directory_intent` + 事务外 `publish_object(staged, dest.parent)`（`direct_imports/service.py:390-443`，发布在 439）；文件行：事务内 `publish_object(stage, dest)`（`direct_imports/service.py:484`） | `publish_object`（`manager.py:92-103`）；`check_destination`（`import_planner.py:44-58`） |
| 登记 | `_asset` 610-623 → `register_file`（`intake.py:25-45`）；`associate_project`（`intake.py:48-63`） | `register_file`（`direct_imports/service.py:497`）；`associate_project`（506）；`writes.record_copy`（507） | **`register_file`、`associate_project`、`PublishedFile` 已是共享公开函数**（`assets/imports/intake.py:14-63`，两侧都 import：`imports/service.py:29`、`direct_imports/service.py:31`） |
| 校准/项目绑定 | `catalog_service.finish_bindings`（`imports/service.py:533-538`）、`catalog_writes.reserve_name`（686） | 同（`direct_imports/service.py:470,503`） | `assets/catalog/service.py`、`assets/catalog/writes.py` 的既有函数 |
| 补偿 | 逐条 `_record` 写回执并 `ops.advance`（`imports/service.py:593-608`）；`recover_interrupted` 562-591 | 逐条 `writes.fail_entry`/`record_copy`（`direct_imports/writes.py:70-99`）；`recover` 126-162 | 无（作业模型不同：`StorageOperation` vs `LibraryRecord`）；可共享的只有 `StorageError` 证据与 `runlog.record_item_failure` |
| 并发/租约 | `direct_imports.writers.claim` + `registry.lease`（`imports/service.py:414-422`） | `writers.claim` + `registry.lease`（`direct_imports/service.py:583-584`） | `PhysicalWriters`（`import_planner.py:169-217`）、`WorkspaceRegistry.lease` |
| 清理 | `.staging/{operation_id}` + `.operation.json`（`imports/service.py:498-509,563-590`） | `.staging/direct-dir-*` 目录意图（`direct_imports/service.py:390-443`）、`_clear_write` 260-280 | 无（两套所有权标记不兼容） |

【事实】两者已经共享 `register_file`/`associate_project`/`PhysicalWriters`/`capacity`/`import_planner`；【推断】再往下合并会使直传的“暂存目录 + directory intent（事务外改名）”与导入的“事务内 `mkdir(parents=True)`”相互冲突（见 §6-4），且两者作业模型不同（§6-4），因此本节不建议合并流水线，只建议在直连改造中**继续复用这些函数**，不新增并行实现。
