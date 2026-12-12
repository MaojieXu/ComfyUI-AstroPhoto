# Step 04 规划证据 · library 13 个工具的调用链与直连入口

基线 `main @ ff95a297`，只读探查，未运行 pytest / uv / pnpm / 宿主。所有行号对应当前工作树。src 未修改。
Step 05 负责的 3 个导入工具（`library_import`、`library_import_status`、`library_add_subframes`）只做边界核对，不展开。

---

## 1 覆盖清单

| 项 | 证据 path:line | 事实/推断 |
|---|---|---|
| 运行时装配的 6 个业务服务 | `src/astrophoto/app.py:34-39`（`assets`、`library`、`equipment`、`optical_trains`、`imports`、`direct_imports`） | 【事实】`AstroPhotoRuntime` 上可直接取用这 6 个对象；13 个工具的服务入口全部落在这 6 个对象或其域模块函数上 |
| 进程内直连样板 | `src/astrophoto/host/mcp_runtime.py:92-109` | 【事实】`asyncio.to_thread` + 工作线程内 `with runtime.lifecycle.storage_request()`（`:95`）+ 实例比 `storage.workspaces.instance_id`（`:96`）+ 后端 `NameLookup` 校验（`:100-103`）+ `storage.equipment.<method>`（`:104`）；实例不符返回 `None` 由 MCP 回退 HTTP（`mcp/operations/equipment/records.py:32-47`） |
| 能力注入链路 | `src/astrophoto/host/extension.py:87-93` → `src/astrophoto/host/mcp_runtime.py:114,117,180-184` → `src/astrophoto/mcp/server.py:42-45,64-69,82-87` | 【事实】`equipment_lookup` 是唯一已注入的宿主能力；`library` 无对应注入点 |
| 工具注册与数量 | `src/astrophoto/mcp/tools/library/__init__.py:12-17`；`assets.py:17,49,58`、`calibration.py:16,34,46,54,62`、`deletion.py:12,21,26`、`subframes.py:14,26`、`imports.py:13,45,54` | 【事实】library 共 16 个工具，除 imports 的 3 个外为 13 个，与本任务口径一致 |
| MCP 出站客户端 | `src/astrophoto/mcp/api/library/client.py:36-140` | 【事实】`LibraryAPI.prefix='catalog/'`（`:37`）；`_send` 只加 `PREFIX`（`:44`），因此 `catalog_request` → `astrophoto/v1/catalog/...`，`library_request` → `astrophoto/v1/library/...`，`status_payload` → `astrophoto/v1/status`（`:93-95`） |
| MCP 操作实现 | `src/astrophoto/mcp/operations/library/{assets,calibration,deletion,subframes,payloads}.py` | 【事实】5 个模块（不含 `imports.py`）共 438 行 |
| MCP 响应投影 | `src/astrophoto/mcp/api/library/views.py:13-151` | 【事实】`path_of`（`:13-20`）、`subframe_path`（`:23-33`）、`validate_summary`（`:36-53`）、`view`（`:56-120`）、`public`（`:123-127`）、`comparison_view`（`:130-151`） |
| MCP 错误映射 | `src/astrophoto/mcp/api/library/errors.py:9-49`；`src/astrophoto/mcp/api/errors.py:66-129` | 【事实】`catalog_error` 从 HTTP 响应读取 code/details/evidence/request_id，无法脱离 `response` 对象使用 |
| 协议原件 | `src/astrophoto/mcp/protocol/{confirmations,pagination,session,payloads,naming,annotations,errors}.py` | 【事实】确认码（`confirmations.py:14-36`）、分页句柄（`pagination.py:18-86`）、会话作用域（`session.py:8-40`）均在进程内，与 HTTP 无关 |
| HTTP 路由声明 | `src/astrophoto/assets/catalog/routes.py:93-119`；`src/astrophoto/assets/library/routes.py:63-91` | 【事实】13 个工具触达 10 条业务路由（`/catalog/{resource}` 一条被 `assets` 与 `calibration_master` 复用），另有 `GET /status` 探测；明细见 §2 |
| 调度层 | `src/astrophoto/api/dispatch.py:304-498` | 【事实】`storage_scope`（`:369-383`）、`check_instance`（`:363-367`）、`parse`（`:389`）、`spec.action`（`:419`）、`serialize`（`:421`）、`to_thread`（`:461`）、异常归一（`:462-490`） |
| 契约与安全 | `src/astrophoto/api/contract.py:90-163`；`src/astrophoto/api/security.py:69-97` | 【事实】`RouteSpec.serialize` 用 `mode="json", by_alias=True, exclude_unset=True`（`:159-163`）；`authorize_library` 区分 agent/浏览器（`:69-74`） |
| 错误码表 | `src/astrophoto/core/error_catalog.py:91-135` | 【事实】`INVALID_REQUEST`→422（`:118` 走 `INPUT`），`TARGET_INSTANCE_MISMATCH`→409（`CONFLICT`，`:27`），未登记码缺省 422（`:134`） |
| 服务实现（catalog） | `src/astrophoto/assets/catalog/service.py`；`queries.py`；`rules.py`；`selections.py`；`planning.py` | 【事实】每个用例自行 `runtime.db.session(...)`，不持有跨调用事务（`service.py:21,26,42,216,221,237,263`） |
| 服务实现（library 记录/删除） | `src/astrophoto/assets/library/{named,resolution,managed_delete,managed_queries,deletion_impact,service,locations}.py` | 【事实】`named.*` 与 `resolution.*` 是模块级函数且首参为 runtime，不是服务对象方法；`PhotographyLibrary`（`service.py:28`）与 `AssetService`（`locations.py:13`）都不承载 13 个工具的入口 |
| 会话与通知 | `src/astrophoto/database/manager.py:207-215`；`src/astrophoto/assets/change_log.py:28-36` | 【事实】`session()` 在提交后 `change_log.publish` + `asset_change_log.publish`，直连同样走该上下文管理器 |
| 日志写入点 | `src/astrophoto/system/runlog.py:108-115,186-200`；`src/astrophoto/api/dispatch.py:143-150` | 【事实】`runlog.record` 的 writer 来自 `RunLog.start` 的全局 `bind`（`runlog.py:181-184`）或 `dispatch.observe` 的 `context()`；直连仍有 writer，但丢失 `Correlation`（request_id / initiator / mcp_call_id） |
| 数据库 schema | `src/astrophoto/database/manager.py:29,182-205`；`src/astrophoto/database/{models,catalog_models,library_models}.py` | 【事实】无 migration 目录，`SCHEMA_REVISION=3` + `_check_schema` 逐条比对 `sqlite_master`；改表结构只能清库重建（`DEV_SCHEMA_RESET_REQUIRED`） |
| 缩略图/下载/FITS 检查（任务假设核对） | `src/astrophoto/workflow/preview/routes.py:163-165`；`src/astrophoto/assets/fits.py:52-89`；`src/astrophoto/assets/library/fits_routes.py:27-29` | 【事实】**library 域没有下载或缩略图路由**，全仓无 `download`。唯一的二进制业务响应是 `POST /node-components/fits-preview`（返回 PNG `web.Response`），FITS 读取在 `assets/fits.py`；library 侧只有 `GET /fits/assets` 的 JSON 列表（`fits_routes.py:28`），MCP 无对应工具。**差异**：任务描述的"缩略图/下载"在本仓库不存在 |
| 13 个工具是否依赖 HTTP 请求上下文 | `src/astrophoto/assets/catalog/schemas.py:135-148`（`_select_patch` 只用 `path`）、`src/astrophoto/assets/imports/routes.py:62-66`（`caller=`） | 【事实】13 条路由都不设 `caller`，也不需要 `agent`/`peer`；`caller="agent"` 仅出现在 catalog-import 两条（Step 05） |

---

## 2 业务链对照

列说明：`dispatch 处理` 指 `src/astrophoto/api/dispatch.py` 中的公共路径 `dispatch()`（`:434`）→ `dispatch_json()`（`:385`）→ 租约（`:379`）→ `spec.parse`（`:389`）→ `spec.action(target, call)`（`:419`）→ `spec.serialize`（`:421`），DB/文件工作在 `asyncio.to_thread`（`:461`）。下表只标注各条的差异点。

| 工具或入口 | MCP 当前出站(MCP 模块:行 → HTTP 方法 路径) | 后端路由(router 文件:行) | dispatch 处理(dispatch.py:行) | 目标服务方法与签名(文件:行) | 请求/响应模型(文件:行) | 事务/租约/线程 | 备注 |
|---|---|---|---|---|---|---|---|
| `library_list` | `operations/library/assets.py:51` → `client.py:110-115` → `http.py:179-182`；`GET astrophoto/v1/catalog/assets` | `catalog/routes.py:115` → handler `:12-13` | typed；`serialize` 出 `CatalogPage`；无 `quiet` | `catalog/service.py:20 list_resources(runtime, kind, filters)` → `catalog/queries.py:337 list_resources(session, kind, query)` | 请求 `catalog/schemas.py:49-88 CatalogQuery` + `:29-30 ListingPath`；响应 `:414-418 CatalogPage`（`CatalogResource` `:411`） | 服务自开 `db.session(transaction="read")`（`service.py:21`）；HTTP 租约 `dispatch.py:379`；worker 线程 `:461` | 走 **catalog** 视图，不是 `PhotographyLibrary.list_assets`（`library/service.py:63`）；两者是不同契约 |
| `library_get` | `assets.py:56-75` → `client.py:120-129` → `client.py:106-108`；`POST astrophoto/v1/library/resolve` | `library/routes.py:78-79` → `:39-40` | typed；`quiet=True`（`:78`） | `library/resolution.py:13 resolve(runtime, name, asset_type=None, *, file_path=None, file_name=None)` → `:18 resolve_in_session` | `resolution.py:47-51 ResolveRequest`；`:54-58 ResolveResult`（含 `calibration_masters`） | `db.session(transaction="read")`（`resolution.py:14`） | 集合资源在 `resolution.py:25` 取 `detail=True, bindings=True`，故响应含 `subframes`/`master_ids`/`calibration_masters`；MCP 再校验一次（`assets.py:61-74`） |
| `library_update` | `assets.py:78-93` → `client.py:106-108`；`POST astrophoto/v1/library/named/update` | `library/routes.py:72-73` → `:51-52` | typed；`business_result_logged=True`（`:72`） | `library/named.py:75 update(runtime, request)` → `catalog/service.py:103 update_resource(session, kind, resource_id, patch, rename_directories)` | 请求 `named.py:34-37 UpdateInput`（`patch: dict[str, JsonValue]`）；响应 `:39-42 UpdateResult` | `catalog_edit`（`managed_rename.py:74-80`）在改名时持 `workspaces.lock()`，并对每个 workspace `lease`（`:85`）；`db.session(transaction="write")` | `named.py:82` 用 `PATCH_MODELS[kind]` 二次校验，失败统一 `INVALID_REQUEST`（`named.py:83-84`） |
| `library_list_subframes` | `operations/library/subframes.py:27` → `client.py:106-108`；`POST astrophoto/v1/library/named/subframes` | `library/routes.py:68-69` → `:43-44` | typed；`quiet=True` | `library/named.py:62 subframes(runtime, request)` → `catalog/queries.py:396 list_members(session, group_id, limit, after)` | 请求 `named.py:20-23 SubframesInput`；响应 `:26-27 SubframesResult`（items = `SubframeFile | AssetRecord`，`catalog/schemas.py:299-303`） | `db.session(transaction="read")`（`named.py:63`） | `expected_collection_id` 变化即 `REVISION_CONFLICT`（`named.py:65-66`） |
| `library_inspect_folder` | `subframes.py:52-53` → `client.py:110-115`（有 body → POST）；`POST astrophoto/v1/catalog/source-folder` | `catalog/routes.py:99-100` → `:30-31` | typed；`quiet=True` | `catalog/service.py:308 inspect_folder(runtime, path, *, limit, after)` → `runtime.imports.inspect_folder(path)`（`app.py:38`；实现 `assets/imports/service.py:242-260`） | 请求 `catalog/schemas.py:96-98 DirectoryQuery`、`:101-103 DirectoryRequest`；响应 `:276-283 NamedFiles \| FileNamePage` | 无数据库访问；宿主文件系统遍历（`imports/service.py:243-260`），必须在 worker 线程 | `after` 是**文件名**不是 UUID（`catalog/schemas.py:98`、`service.py:312-315`）；路径授权在 `imports/service.py:107-113`（非请求上下文） |
| `library_find_calibration` | `operations/library/calibration.py:37` → `client.py:102-104`；`GET astrophoto/v1/catalog/calibration_master` | `catalog/routes.py:115`（`resource=calibration_master`） | typed；无 `quiet` | `catalog/service.py:20` → `queries.py:363-393`（`collection_name`→`calibration_candidate` 分支，`:369,373-384`） | 同上 `CatalogQuery`/`CatalogPage`；每项追加 `comparison`/`status`/`warnings`（`queries.py:382-392`） | `db.session(transaction="read")` | MCP 用 `collection_id` 做续页锚点（`calibration.py:36-45`） |
| `library_find_import_calibration` | `calibration.py:75-76` → `client.py:110-115`（POST body）；`POST astrophoto/v1/catalog/calibration-candidates` | `catalog/routes.py:106-107` → `:16-18` | typed；`quiet=True` | `catalog/service.py:25 import_calibration_candidates(runtime, request, query)` → `planning.py:17 prepare(session, body, candidate_query=True)` | 请求 `catalog/schemas.py:194-205 CalibrationCandidates`、`:105-107 CandidateQuery`；响应 `CatalogPage` | `db.session(transaction="read")`（`service.py:26`） | `service.py:27-28` **原地 pop** 入参 dict（`selected_master_names`/`selected_master_ids`），直连必须每次传新 dict |
| `library_bind_calibration` | `calibration.py:174-177` → `client.py:102-104`；`POST astrophoto/v1/catalog/calibration-bindings/named` | `catalog/routes.py:108` → `:53-55` | typed（`action` 记为 `calibration_compare`/`calibration_bind`，`dispatch.py:399-406`） | `catalog/service.py:220 named_binding(runtime, collection_name, master_names, *, preview, confirmation_token=None)` | 请求 `catalog/schemas.py:214-218 NamedBinding`；响应 `:270-273 Comparisons` | `read`（preview）/`write`（提交）二选一（`service.py:221`） | 后端令牌 `binding_token`（`service.py:179-190`）+ 校验（`:193-199`）；MCP 再套自己的确认码（`protocol/confirmations.py:14-36`） |
| `library_unbind_calibration` | `calibration.py:93-96` → `client.py:102-104`；`POST astrophoto/v1/catalog/calibration-bindings/batch`（`action='unbind'`，`tools/library/calibration.py:57-59`） | `catalog/routes.py:109` → `:58-61` | 同上 typed | `catalog/service.py:228 batch_bindings(runtime, collection_ids, master_id, action, *, preview, confirmation_tokens=None, collection_names=None, master_name=None)` | 请求 `catalog/schemas.py:221-236 BatchBinding`；响应 `:239-251 BatchBindingResult` | 每个集合一个独立 `session`（`service.py:237`），逐项 `except StorageError`（`:255-258`） | 用 `collection_names` + `master_name` 通道（`catalog/routes.py:61`） |
| `library_batch_calibration` | 同上 `calibration.py:93-96` | `catalog/routes.py:109` | 同上 | 同上 | 同上 | 同上 | 部分失败仍返回 200 + 逐项 `error`/`stage`/`reason_code`（`service.py:255-258`） |
| `library_deletion_impact` | `operations/library/deletion.py:19` → `client.py:106-108`；`POST astrophoto/v1/library/named/deletion-impact` | `library/routes.py:74-75` → `:55-56` | typed；`quiet=True` | `library/named.py:90 impact(runtime, request)` → `managed_delete.py:42 deletion_impact(runtime, kind, ident, member_id=None, *, selector=None)` | 请求 `named.py:45-55 Selection`；响应 `managed_schemas.py:56-68 DeletionImpact`（`AffectedFile` `:47-54` 含 `blocked`/`present`） | `db.session(transaction="read")`（`managed_delete.py:43`）；`ManagedDeletion.inspect`（`:243-256`）读文件元数据 | `impact_revision` 由 `deletion_impact.py:42` 生成；MCP 绑定到 `[base_url, instance_id]`（`deletion.py:17,33-34`） |
| `library_remove` | `deletion.py:54-57` → `named_delete` `:39-51`；`POST astrophoto/v1/library/named/delete` | `library/routes.py:76-77` → `:59-60` | typed；`business_result_logged=True` | `library/named.py:94 delete(runtime, request)` → `managed_delete.py:56 remove_collection(...)` 或 `:106 remove_file(runtime, kind, ident, member_id, body, *, selector=None)` | 请求 `named.py:58-59 DeleteInput`；响应 `managed_schemas.py:77-84 DeletionReceipt` | `deletion_session`（`managed_delete.py:141-173`）：DB 写事务内先 unlink 文件、失败改写 `catalog_state="unconfirmed"`；`workspaces.lease`（`:230-232`） | 请求体由 MCP 补 `expected_id`/`expected_member_id`/`impact_revision`（`deletion.py:47-50`）；集合直删走 `remove_collection`（`named.py:98-99`） |
| `library_remove_subframe` | `deletion.py:60-65` → `:39-51`；同一 `POST library/named/delete` | `library/routes.py:76-77` | 同上 | `managed_delete.py:106 remove_file(...)`，`member_id` 由 `named_target` 解析（`managed_delete.py:27-39`） | `named.py:45-55 Selection`（`file_name` 与 `file_path` 互斥，`:51-55`） | 同上 | 空集合不走 `remove_file`（`managed_delete.py:112-113`） |
| （公共）实例探测 | `status.target_binding(api)`（`operations/library/assets.py:40`、`calibration.py:26`、`subframes.py:17`、`imports.py:19`）→ `mcp/api/status.py:103-119`；`deletion_binding`（`operations/library/assets.py:14-18`）另发 `status_payload`（`client.py:93-95`） | `system/routes.py:69` `GET /status` | `auth="public"`，`requires_storage` 默认 | `system/status` 快照 | `mcp/api/status.py:30-64` | 无租约（`instance_scope` 默认 business 仍走 `storage_scope`） | 每次 MCP 写调用前还会额外探测（`http.py:136-139`） |
| （Step 05）`library_import` | `operations/library/imports.py:31` → `client.py:131-140`；`POST astrophoto/v1/library/catalog-import` | `assets/imports/routes.py:61-62` | typed；`caller="agent"` | `imports/service.py:73 import_catalog(...)` | `imports/schemas.py` 判别联合 | 202 + 后台任务 | 越界：Step 05 |
| （Step 05）`library_add_subframes` | `imports.py:73-76`；`POST astrophoto/v1/library/named/append` | `library/routes.py:70-71` | 202 | `library/named.py:70 append` → `imports/service.py:85 append_named_subframes` | `named.py:30-31 AppendInput` | 同上 | 越界：Step 05 |
| （Step 05）`library_import_status` | `imports.py:41-42`；`GET astrophoto/v1/library/catalog-import/{id}` | `assets/imports/routes.py:63-64` | typed；`caller="agent"` | `imports/service.py:95 catalog_status(task)` | `mcp/api/library/models.py:52-69 ImportStatus` | 无写事务 | 越界：Step 05 |

---

## 3 目标直连入口

拟新增文件 `src/astrophoto/host/library_capability.py`（新宿主能力模块，与 `mcp_runtime.py` 的监听职责分离）。形态与 `equipment_lookup` 一致：`library_capability(runtime)` 返回一个对象，对象方法均 `async`，统一经同一内部执行器。

**统一约定（10 个方法共用）**

| 约定 | 内容 | 依据 |
|---|---|---|
| 线程 | `await asyncio.to_thread(self._call, instance_id, work)`；`work` 为同步闭包 | `host/mcp_runtime.py:107-108` |
| 租约 | 在**工作线程内** `with self.lifecycle.storage_request() as storage`，覆盖整个同步调用 | `storage/lifecycle.py:321-334`；`host/mcp_runtime.py:94-95` |
| 就绪 | `storage is None` → 返回 `None`（交回 HTTP，由 HTTP 给出 `STORAGE_NOT_OPEN` 等权威错误） | `api/dispatch.py:379-381` |
| 实例 | `instance_id != storage.workspaces.instance_id` → 返回 `None`（交回 HTTP，不查其他实例） | `api/dispatch.py:363-367`；`mcp/operations/equipment/records.py:42-47` |
| 参数校验 | 每个方法用后端 `InputModel`/`QueryModel` 重新 `model_validate`，再 `model_dump(exclude_unset=True)` 交服务 | `api/contract.py:124-157` |
| 出参 | `Model.model_validate(result).model_dump(mode="json", by_alias=True, exclude_unset=True)`，与 `RouteSpec.serialize` 等价 | `api/contract.py:159-163` |
| 异常 | `StorageError` 原样抛出（不转换、不吞）；`OSError/OperationalError` 归一必须与 dispatch 一致 | `api/dispatch.py:462-490` |
| 领域失败不换通道 | 已确认是本实例的失败 → MCP 直接报错，不回退 HTTP | 任务/AGENTS 的 `equipment_get` 例外同样语义 |

| 拟新增的宿主能力方法 | 参数校验 | 实例校验 | 异常映射 | 线程与租约 |
|---|---|---|---|---|
| `list_assets(instance_id, filters: dict) -> dict` | `catalog/schemas.py:49-88 CatalogQuery`；kind 固定 `"assets"` | 同统一约定 | `StorageError` 原样；MCP 侧转 `HostResponseError(status=spec_for(code))` | to_thread + `storage_request()`；服务内 `read` 事务 |
| `list_calibration_masters(instance_id, filters: dict) -> dict` | 同上（kind 固定 `"calibration_master"`） | 同上 | 同上 | 同上 |
| `resolve(instance_id, request: dict) -> dict` | `library/resolution.py:47-51 ResolveRequest` | 同上 | 同上（典型 `LIBRARY_RECORD_NOT_FOUND`/`INVALID_ASSET_TYPE`/`AMBIGUOUS_PATH`） | to_thread；服务内 `read` 事务 |
| `update_asset(instance_id, request: dict) -> dict` | `library/named.py:34-37 UpdateInput` | 同上 | 同上（`REVISION_CONFLICT`/`INVALID_REQUEST`/`ASSET_NAME_CONFLICT`） | to_thread；`catalog_edit` 内可能取 `workspaces.lock()`/`lease` |
| `list_subframes(instance_id, request: dict) -> dict` | `library/named.py:20-23 SubframesInput` | 同上 | 同上 | to_thread；`read` 事务 |
| `inspect_folder(instance_id, request: dict, query: dict) -> dict` | `catalog/schemas.py:101-103 DirectoryRequest` + `:96-98 DirectoryQuery` | 同上 | 同上（`SOURCE_NOT_AUTHORIZED`/`INVALID_SOURCES`/`TOO_MANY_FILES`） | to_thread（FS 遍历不得占用事件循环）；无 DB |
| `calibration_candidates(instance_id, body: dict, query: dict) -> dict` | `catalog/schemas.py:194-205 CalibrationCandidates` + `:105-107 CandidateQuery`；每次传新 dict（服务会 pop） | 同上 | 同上 | to_thread；`read` 事务 |
| `bind_calibration_by_name(instance_id, body: dict) -> dict` | `catalog/schemas.py:214-218 NamedBinding` | 同上 | 同上（`REVISION_CONFLICT` 表令牌不符） | to_thread；preview→`read`、提交→`write` |
| `batch_calibration(instance_id, body: dict) -> dict` | `catalog/schemas.py:221-236 BatchBinding` | 同上 | 逐项错误在结果里，不抛 | to_thread；每项独立 `session` |
| `deletion_impact(instance_id, request: dict) -> dict` | `library/named.py:45-55 Selection` | 同上 | 同上（`FILE_NOT_FOUND`/`AMBIGUOUS_PATH`） | to_thread；`read` 事务 + 文件元数据读取 |
| `delete_named(instance_id, request: dict) -> dict` | `library/named.py:58-59 DeleteInput` | 同上 | 同上；**必须保留 `>=500` 的 status 语义**（`SIRIL_RESULT_UNCONFIRMED` 无关，但 `INTERNAL_STORAGE_ERROR`/`RECOVERY_REQUIRED` 决定"可能已生效"） | to_thread；`deletion_session` 内 unlink + 未确认状态 |

**MCP 侧接线（10 个操作函数改为 local 优先）**

| 工具 | 改造点 | 直连命中后的返回 | HTTP 回退条件 |
|---|---|---|---|
| `library_list` | `operations/library/assets.py:40-53` 在 `page()` 前尝试 `local.list_assets` | 仍走 `save_page`（`:53`），投影响应保留 | 本地返回 `None` |
| `library_get` | `assets.py:56-75` | 仍走 `public()` + `comparison_view`（`:60-74`） | 同上 |
| `library_update` | `assets.py:78-93` | 仍校验 `updated_fields`/`cleared_fields`（`:88-89`） | 同上 |
| `library_list_subframes` | `subframes.py:15-42` | 仍走 `OpaquePage`/`canonical_id` 校验（`:29-34`）与 `subframe_path`（`:39`） | 同上 |
| `library_inspect_folder` | `subframes.py:45-56` | 仍做 `items→relative_path` 投影（`:55`） | 同上 |
| `library_find_calibration` | `calibration.py:21-50` | 同上 `comparison_view`（`:48`） | 同上 |
| `library_find_import_calibration` | `calibration.py:53-79` | 同上 | 同上 |
| `library_bind_calibration` | `calibration.py:166-213` | 保留双阶段与令牌（`:198-208`） | 同上 |
| `library_unbind_calibration`/`library_batch_calibration` | `calibration.py:82-163` | 保留逐项校验（`:97-135`） | 同上 |
| `library_deletion_impact`/`library_remove`/`library_remove_subframe` | `deletion.py:13-36`、`:39-65` | 保留 MCP 确认码与 `impact_revision` 透传 | 同上 |

【建议】`status.target_binding`（`mcp/api/status.py:103`）**暂不替换**：确认句柄的 `target` 是 `[base_url, instance_id]`（`protocol/confirmations.py:17-19`、`deletion.py:33-34`、`calibration.py:141`），本地/HTTP 两条路径必须算出同一 target。保留一次 `GET /status` 换来确认语义零变化，比"本地读 instance_id"更安全。后续若要省掉这次探测，需同时改确认句柄的 target 定义并按会话验证。

**错误映射（直连与 HTTP 必须共用同一构造函数）**

【建议】在 `src/astrophoto/mcp/api/library/errors.py` 抽出 `catalog_failure(code, status, details, evidence, request_id=None)`，令 `catalog_error(response)`（`:9-49`）与直连路径都调用它：
- `status = spec_for(code).http_status`，`INVALID_REQUEST` 用 422（13 条路由的 `invalid_request_status` 默认即 422，`api/contract.py:114`）；
- `fields` 用 `safe_fields(exc.details)`（`mcp/api/errors.py:18-32`）；
- `evidence = (exc.diagnostic.stage, exc.diagnostic.reason_code)`（`core/errors.py` 的 `FailureEvidence`）；
- 构造 `HostResponseError(message, status, code=..., fields=..., request_id=None, evidence=...)`，使 `write_result_unconfirmed`（`mcp/api/errors.py:66-70`，判 `status >= 500`）在两条路径给出相同结论；
- 非 catalog 语义的通用码用同一思路复用 `http_error` 的消息格式（`mcp/api/errors.py:117-129`）。

---

## 4 文件与符号清单

| 动作 | 文件 | 行范围 | 符号 | 说明 |
|---|---|---|---|---|
| 新增 | `src/astrophoto/host/library_capability.py` | 全文件（预计 160–200 行） | `library_capability(runtime)`、`LibraryCapability._call`、`LibraryCapability._dump` + §3 的 10 个 async 方法 | 进程内业务入口；只调用 `catalog/service.py`、`library/{named,resolution}.py` 与 `src/astrophoto/app.py:38` 的 `imports` 服务 |
| 修改 | `src/astrophoto/host/mcp_runtime.py` | `113-118`、`180-184` | `McpRuntime.__init__(..., library_lookup=None)`、`create_http_app(..., library_lookup=...)` | 与 `equipment_lookup` 同形第二通道 |
| 修改 | `src/astrophoto/host/extension.py` | `87-93` | `McpRuntime(...)` 调用 | 增加 `library_lookup=library_capability(runtime)` |
| 修改 | `src/astrophoto/mcp/server.py` | `42-48`、`64-69`、`82-87` | `create_server(..., library_lookup=None)`、`register_library(..., library_lookup)`、`create_http_app(..., library_lookup)` | 能力透传 |
| 修改 | `src/astrophoto/mcp/tools/library/__init__.py` | `12-17` | `register_library(server, client, origins=None, library_lookup=None)` | 分发给 4 个子注册函数；`register_library_import_tools` 签名不变 |
| 修改 | `src/astrophoto/mcp/tools/library/assets.py` | `15,48,57` | 三个注册函数各增 `local` 形参并下传 | 工具入参/文档字符串不变 |
| 修改 | `src/astrophoto/mcp/tools/library/calibration.py` | `14`（内部 5 处调用） | 增 `local` 并下传 | 同上 |
| 修改 | `src/astrophoto/mcp/tools/library/deletion.py` | `10`（内部 3 处调用） | 增 `local` 并下传 | 同上 |
| 修改 | `src/astrophoto/mcp/tools/library/subframes.py` | `12`（内部 2 处调用） | 增 `local` 并下传 | 同上 |
| 修改 | `src/astrophoto/mcp/operations/library/assets.py` | `21-93` | `list_assets`、`get_asset`、`update_asset` 增 `local=None` | local 命中则跳过 `client.*`，投影逻辑不动 |
| 修改 | `src/astrophoto/mcp/operations/library/subframes.py` | `15-56` | `list_subframes`、`inspect_folder` | 同上；`inspect_folder` 需同时传 `query`（`limit`） |
| 修改 | `src/astrophoto/mcp/operations/library/calibration.py` | `21-213` | `find_calibration`、`find_import_calibration`、`calibration_action`、`bind_calibration` | 同上；`calibration_action` 的逐项校验（`:97-135`）保留 |
| 修改 | `src/astrophoto/mcp/operations/library/deletion.py` | `13-65` | `deletion_impact`、`named_delete` | local 命中时仍用 `compact(...)` 组 `selection`（`:18,44`） |
| 修改 | `src/astrophoto/mcp/api/library/errors.py` | `9-49` | 新增 `catalog_failure(...)`；`catalog_error` 改为调用它 | 直连/HTTP 共用错误构造 |
| 保留 | `src/astrophoto/mcp/api/library/views.py` | `13-151` | `path_of`、`subframe_path`、`validate_summary`、`view`、`public`、`comparison_view` | Step 04 **不得删**：`operations/projects/tree.py:9,75` 仍引用 `view` |
| 保留 | `src/astrophoto/mcp/api/library/client.py` | `36-140` | `LibraryAPI`、`LibraryClient` | HTTP 回退通道与 Step 05 仍需 |
| 不动 | `src/astrophoto/mcp/tools/library/imports.py`、`operations/library/imports.py` | 全文件 | — | Step 05 范围 |
| 不动 | `src/astrophoto/assets/**` 全部 | — | — | 后端零改动即可满足 13 个工具；若需改，只允许在 `catalog/schemas.py` 增加等价别名（见 §6 风险 6） |
| 删除 | 无 | — | — | Step 04 不删除任何现有符号 |

【建议】不要为 13 个工具各建一个宿主方法以外的抽象层；10 个方法已覆盖 13 个工具（`remove`/`remove_subframe` 共用 `delete_named`，`unbind`/`batch` 共用 `batch_calibration`）。

---

## 5 测试清单

| 测试文件 | 用例或参数组 | 覆盖点 | 缺口 |
|---|---|---|---|
| `tests/mcp/domains/library/test_calibration.py` | `test_calibration_comparison_rejects_incomplete_response`（`:15`，6 组参数）、`test_calibration_comparison_preserves_explicit_unknown_values`（`:23`）、`test_batch_calibration_previews_confirms_and_reports_partial_failure`（`:31`）、`test_single_collection_multi_master_confirmation_uses_backend_token`（`:92`）、`test_import_calibration_candidates_forward_draft_without_writes`（`:145`） | MCP 侧投影、双阶段确认、部分失败 | 全部以 monkeypatch 走 HTTP 客户端（`monkeypatch` 替身），无直连分支 |
| `tests/mcp/domains/library/test_catalog.py` | `test_catalog_summary_rejects_*`（`:30,45,56,78,144`）、`test_name_lookup_rejects_invalid_summary_before_classification`（`:96`）、`test_catalog_resolution_rejects_wrong_or_invalid_resource`（`:124`）、`test_catalog_path_uses_backend_resolved_path_only`（`:167`）、`test_library_list_forwards_combined_project_and_unknown_filters`（`:221`） | `views.py` 逐字段校验与筛选映射 | 直连返回同样 JSON 时的等价性未覆盖 |
| `tests/mcp/domains/library/test_subframes.py` | `test_subframe_response_rejects_invalid_identity_and_fields`（`:17`，参数组）、`test_subframe_response_preserves_explicit_unavailable_path`（`:26`） | 子帧记录校验 | 无 `library_inspect_folder` 用例 |
| `tests/mcp/domains/library/test_deletion.py` | `test_deletion_error_preserves_unconfirmed_state_and_safe_identifiers`（`:12`）、`test_partial_deletion_error_preserves_cleanup_state`（`:25`） | 未确认/部分删除的错误字段 | 仅 33 行，无直连/确认过期组合 |
| `tests/mcp/domains/library/test_contracts.py` | `test_catalog_tool_discovery`（`:32`，`auto`/`legacy`）、`test_tools_require_direct_loopback`（`:70`）、`test_update_schemas_preserve_optional_and_nullable_fields`（`:79`）、`test_catalog_schema_rejects_invalid_requests_before_http`（`:94`） | 工具清单、离线发现、schema 契约 | 无"命中本地能力时不发 HTTP"断言 |
| `tests/mcp/domains/library/test_imports.py`、`test_import_recovery.py` | 共 20+ 用例 | Step 05 | 越界 |
| `tests/integration/test_library_mcp.py` | `test_mcp_logs_before_host_then_browser_opens_first_library`（`:25`）、`test_append_subframes_pins_target_before_lookup_and_submission`（`:79`）、`test_asset_update_pins_lookup_and_write_to_original_instance`（`:108`）、`test_asset_import_submits_names_to_original_instance`（`:137`）、`test_calibration_changes_pin_all_lookups_and_write`（`:223`，2 工具参数化）、`test_name_tools_import_append_and_calibration`（`:283`，端到端） | 实例固定、端到端流程 | 全部经 HTTP 客户端；无 local 通道 |
| `tests/integration/test_photography_library.py` | 60+ 用例，直接相关的 `test_unified_calibration_master_import_binding_and_edit`（`:1407`）、`test_catalog_domain_update_converts_master_without_http_request`（`:1612`）、`test_typed_catalog_import_calibration_and_project_tree`（`:1348`）、`test_remove_subframes_preserves_files_and_empty_collection`（`:1727`）、`test_mcp_library_remove_deletes_managed_copy_and_preserves_source`（`:434`，2 参数） | 后端业务规则与文件协调 | 提供 `library_client`/`request`/`import_items` 夹具（`:987-1043`），可复用于直连对照 |
| `tests/integration/test_unified_asset_removal.py` | `test_domain_deletion_enforces_impact_confirmation_without_http`（`:42`）、`test_subframe_removal_pins_lookups_and_write_to_original_instance`（`:161`）、`test_internal_failure_after_file_removal_reports_unconfirmed_catalog_state`（`:336`）、`test_managed_file_removal_retries_after_catalog_rollback`（`:302`）、`test_removing_one_managed_subframe_does_not_report_nonempty_directory_as_cleanup_failure`（`:439`） | 删除未确认语义、文件/回执一致 | 未确认判定走 HTTP 5xx（`:336` 起）；直连需要等价用例 |
| `tests/integration/test_catalog_pagination.py` | `test_catalog_pagination_with_unique_names`（`:28`，参数化）、`test_catalog_cursor_recovers_after_writes_and_anchor_removal`（`:77`）、`test_large_calibration_candidate_listing`（`:120`） | 后端游标与续页 | 无 MCP 句柄（`protocol/pagination.py`）在直连下的续页用例 |
| `tests/integration/test_library_http_contracts.py` | `test_agent_folder_import_append_and_calibration_bindings`（`:166`）、`test_library_errors_state_the_stage_and_reason_that_observed_them`（`:231`） | 错误 stage/reason 契约 | 以 HTTP 为载体 |
| `tests/integration/test_calibration_ownership.py` | `test_candidates_follow_historical_identity_and_allow_rebinding`（`:37`）、`test_incomplete_group_and_unclassified_capture_cannot_bypass_ownership`（`:93`） | 校准归属规则 | 域层测试，可直接复用 |
| `tests/backend/test_calibration_rules.py`、`test_calibration_batch_names.py`、`test_calibration_candidates.py`、`test_catalog_query_contract.py`、`test_library_availability.py`、`test_managed_rename.py`、`test_subframe_groups.py`、`test_asset_timestamps.py`、`test_library_capture_properties.py`、`test_library_notifications.py` | 各文件 2–7 用例（如 `test_catalog_query_contract.py:13-73`、`test_calibration_batch_names.py:14,61,83`） | 后端规则/查询契约/可用性/改名/通知 | 与入口无关，Step 04 不需改动，但提交前必须全绿 |
| `tests/integration/test_equipment_api.py:391-446`、`tests/integration/test_mcp_runtime.py:301-336,339-380` | 现有直连样板测试 | `equipment_lookup` 的 HTTP 投影一致性与租约不提前释放 | **可直接复制为 library 版本** |

【建议】新增用例（Step 04 验收所需）：

1. `tests/integration/test_library_mcp.py::test_library_direct_matches_http_projection`：对 13 个工具各跑一次 HTTP 与直连，断言结果 dict 相等；模板见 `test_equipment_api.py:391-446`（`local == device_view(over_http)`）。
2. `tests/integration/test_mcp_runtime.py::test_library_capability_follows_one_live_storage_instance` + `..._keeps_storage_open_until_the_read_finishes`：模板见同文件 `:301-336`、`:339-380`（双实例同名 + `lifecycle.close()` 竞争）。
3. 错误码对齐参数化：`LIBRARY_RECORD_NOT_FOUND`、`REVISION_CONFLICT`、`DELETION_CONFIRMATION_REQUIRED`、`TARGET_INSTANCE_MISMATCH` 各取一个工具，断言 HTTP 与直连的 `ToolError` 前导码相同（对齐 `test_equipment_api.py:422-432`）。
4. `tests/mcp/domains/library/test_contracts.py` 增"命中本地能力后无 HTTP 调用"：monkeypatch `LibraryClient` 方法抛 `AssertionError`，断言工具仍成功。
5. 未确认写语义：`library_remove` 在文件已删、catalog 事务失败时（构造 `INTERNAL_STORAGE_ERROR`），直连必须与 HTTP 一样让 `write_result_unconfirmed` 判为 True；模板见 `tests/integration/test_unified_asset_removal.py:336`。
6. 直连续页：`library_list`/`library_list_subframes`/`library_find_calibration` 各一组"直连首页 + 直连续页"，并覆盖 `CONTINUATION_MISMATCH`/`CONTINUATION_EXPIRED`（`protocol/pagination.py:21-33`）。
7. `library_inspect_folder` 的 `after` 非 UUID 语义（文件名）与 `REVISION_CONFLICT`（`catalog/service.py:312-315`）。

---

## 6 冲突与风险

| 问题 | 证据 | 影响 | 建议 |
|---|---|---|---|
| 1. `library_list` 有两个后端实现，直连选错即破坏契约 | `catalog/routes.py:115` → `catalog/service.list_resources` vs `library/routes.py:80` → `library/service.py:63 list_assets`；查询函数分别是 `catalog/queries.py:337` 与 `library/queries.py:164` | 【事实】`PhotographyLibrary.list_assets` 返回 `AssetRecord`（文件记录 + `available`），`CatalogPage` 返回分类资源；MCP 消费的是后者。直连若误用 `PhotographyLibrary` 会丢 `frame_type`/`calibration_state`/`equipment_snapshot` 等字段 | 直连固定调 `catalog/service.py:20`；在测试里锁死字段集合（`library_get` 的键集合断言） |
| 2. 直连丢失请求关联（request_id / initiator / mcp_call_id） | writer 来源 `system/runlog.py:108-115,181-184`；相关性只在 `api/dispatch.py:143-150` 进入；`RunLog.record` 缺省 `initiator="system"`、`user_visible=False`（`runlog.py:392-393`） | 【推断】`asset.change`（`change_log.py:33-36`）、`operation.item`（`catalog/service.py:256`）、删除结果事件（`managed_delete.py:83-102,177-182`）仍会写入，但无法与技术日志里的 MCP 调用关联；UI 可能把 agent 操作当作系统操作 | 【建议】在 `LibraryCapability._call` 外层进入 `system.runlog.context(log, Correlation(..., initiator="agent", mcp_call_id=...))`，或接受关联缺失并在 Step 09 统一处理。跨层传 `Correlation` 需要一次明确决策，不在 Step 04 自行发明 |
| 3. "写可能已生效"判定依赖 HTTP status | `mcp/api/errors.py:66-70`（`HostResponseError.status >= 500`）；HTTP 侧由 `api/errors.py:10` + `error_catalog.py:133` 决定 | 【推断】直连若只抛裸 `ToolError`，删除/改名的未确认语义会静默降级为"确定失败"，可能诱发重复删除 | 强制 §3 的共用 `catalog_failure`；补 §5 用例 5 |
| 4. 出参模型在宿主能力里被二次声明 | `RouteSpec` 的 `response_model` 只写在 `catalog/routes.py:99-118`、`library/routes.py:68-90` | 【推断】直连 dumper 与路由声明可能漂移，MCP 的逐字段校验（`views.py:36-120`）会在字段新增/改名后随机报 `INVALID_RESPONSE` | 只 import 后端模型符号（`catalog/schemas.py`、`named.py`、`managed_schemas.py`），不复制字段；用 §5 用例 1 做投影一致性闸门 |
| 5. `import_calibration_candidates` 会改写入参 | `catalog/service.py:27-28`（`request.pop(...)`） | 【推断】若直连把缓存的 dict 反复传入，第二次调用会缺 `selected_master_names` | 每次调用先 `model_validate` 生成新 dict；不要缓存 dump 结果 |
| 6. 表结构不能改 | `database/manager.py:29,199-205`（`SCHEMA_REVISION=3` + 精确 SQL 比对） | 【事实】任何 catalog/library 表字段变更都会让现有 `.astrophoto` 数据根报 `DEV_SCHEMA_RESET_REQUIRED` | Step 04 只改调用路径，不改 `database/*_models.py`；若确需把 `subframe_count`/`equipment_group` 落到后端模型，只能用 Pydantic 计算属性，不加列 |
| 7. MCP 投影是 13 个工具的对外契约 | `mcp/api/library/views.py:98-120`（改名 + 裁剪）、`:130-151`（comparison 重排） | 【事实】`subframe_count`←`count`、`equipment_group`←`equipment_snapshot.name`、`camera`、`capture` 嵌套、过滤组件剔除 filter、丢弃 `id`/`workspace_id`。这些字段后端 Pydantic 模型**已具备原料**（`catalog/schemas.py:349-411` 的 `CatalogEntry`/`CollectionRecord`/`FileRecord`），但命名不同 | 【建议】Step 04 保留投影（风险 3 的改动面），只记录"可下沉"清单；把重命名下沉到后端输出模型属于 agent 可见契约变化，需单独决策 |
| 8. `mcp/operations/projects/tree.py` 仍跨域依赖素材投影 | `tree.py:9`（`from ...api.library.views import view`）、`:75`（`view(asset)`）、`:78-79`（`pop('reference')`/`pop('workspace')`） | 【事实】Step 04 若删除或改写 `view()`/`public()`，`project_get` 立刻失效；`json 中的 'reference'/'workspace'` 也来自 `views.py:98-105` | Step 04 冻结 `views.py` 的导出符号与这两处字段；Step 06 项目迁移时同步改为新投影并删依赖 |
| 9. library 域没有下载/缩略图路由，任务的"必须保留 HTTP"清单需修正 | 全仓无 `download`；`workflow/preview/routes.py:163-165` 是唯一二进制业务响应；`assets/fits.py:52-89` 只被 preview/Siril 使用 | 【事实】13 个工具中没有一个需要文件流；它们只需要路径字符串（`catalog/queries.py:173-175` 已给绝对 `file_path`） | 保留 HTTP 的真实理由只有 4 条：`POST /node-components/fits-preview`（二进制）、`GET /assets/{id}/path`（`imports/routes.py:60`，为 Siril/预览提供绝对路径）、`GET /fits/assets`（前端控件）、以及跨实例访问；不含"下载" |
| 10. `library_inspect_folder` 直连后权限边界变化需核对 | MCP 监听只绑 `127.0.0.1` 且校验 Host/Origin/peer（`host/mcp_runtime.py:68-88`）；仅在 `direct_url(url)` 时注册业务工具（`mcp/server.py:65`）；`allowed` 取决于 `runtime.trusted_local`（`host/extension.py:77,86`） | 【推断】直连不新增对外暴露面，但 `validate_selected_source_path`（`imports/service.py:107-113`）成为唯一路径闸门 | 直连必须调用 `runtime.imports.inspect_folder`（服务内已含校验），不得绕过 `catalog/service.py:308` 直接 `os.walk` |
| 11. 每次 MCP 写调用仍有 2–3 次 HTTP 状态探测 | `operations/library/assets.py:40`（`target_binding`）+ `:14-18`（`deletion_binding` 的 `status_payload`）+ `http.py:136-139`（写前探测） | 【推断】直连后探测成为剩余主要开销，但不是正确性风险 | Step 04 保留（见 §3 说明）；若 Step 09 优化，先统一"确认句柄 target"定义再减少探测 |
| 12. 双确认体系并存 | MCP `protocol/confirmations.py:14-36`（600s 进程内令牌，`session.py:8-40` 区分 legacy/capability 作用域）vs 后端 `binding_token`（`catalog/service.py:179-199`）/`impact_revision`（`deletion_impact.py:42`） | 【事实】同一"先看影响再确认"规则两处实现；直连不会自动合并 | Step 04 保留双层（MCP 面向模型、后端面向数据一致性）；合并需单独决策 |

**未验证范围**（诚实标注）：本报告未运行任何测试或真实宿主；"直连后结果与 HTTP 一致"是静态推断，依据是两条路径共用同一 `RouteSpec.serialize` 语义（`api/contract.py:159-163`）和同一批后端模型，需由 §5 用例 1 实测确认。
