# S02 设备与设备组合业务链探查

- 基线：`main @ ff95a297`，工作树除 `.agents/features` 外干净（本轮只读，未执行 pytest/uv/pnpm/node/浏览器/宿主）。
- 范围：10 个设备/设备组合管理工具（`equipment` 分类全部业务工具），含 HTTP 路由、dispatch 通用处理、目标服务方法、出参契约与测试。
- 标注：【事实】源码/注释可直接核对；【推断】由代码结构推导，未运行验证；【建议】交付计划可选方案。
- 源码与实际记载不一致时以源码为准，差异记入 §6 第 1 行。

## 1 覆盖清单

| # | 项 | 证据 path:line | 事实/推断 |
| --- | --- | --- | --- |
| 1 | `AstroPhotoRuntime` 已装配的业务服务：`assets`、`library`、`equipment`、`optical_trains`、`imports`、`direct_imports` | `src/astrophoto/app.py:34-39` | 【事实】`EquipmentService(database)`、`OpticalTrainService(database)` 只接受 db；其余服务接 `self` |
| 2 | 宿主装配 MCP 并注入本机能力 | `src/astrophoto/host/extension.py:87-93`（`equipment_lookup=equipment_lookup(runtime)`） | 【事实】唯一注入点 |
| 3 | 既有进程内直连样板 | `src/astrophoto/host/mcp_runtime.py:92-109` | 【事实】`asyncio.to_thread`（:107）→ 工作线程内 `with runtime.lifecycle.storage_request()`（:97）→ `instance_id != storage.workspaces.instance_id` 返回 None（:98-99）→ `NameLookup` 校验（:101-103）→ `storage.equipment.resolve_name`（:104） |
| 4 | 能力注入穿透 `McpRuntime` → `create_http_app` → `create_server` → 工具注册 | `host/mcp_runtime.py:113-118,179-183`；`mcp/server.py:44-46,63-67,82-87`；`mcp/tools/equipment.py:12` | 【事实】参数名为 `equipment_lookup`，只有 `register_equipment` 收到它 |
| 5 | 10 个工具定义 | `src/astrophoto/mcp/tools/equipment.py:13-85` | 【事实】list/get/deletion_impact/create/delete + group_list/get/group_deletion_impact/group_create/group_delete |
| 6 | 操作层 | `mcp/operations/equipment/records.py:14,29,50`；`groups.py:10,24,29`；`deletion.py:14,27` | 【事实】唯一调用点；`kind='equipment'|'train'` 字符串区分 |
| 7 | 传输层 | `mcp/api/equipment/client.py:14-98`、`models.py:1-129`、`views.py:6-24` | 【事实】`equipment_error_code`（:14-28）、`EquipmentAPI.get/request`（:32-70）、`listing`（:73-84）、`resolve`（:86-93）、`member_fields`（:95-98） |
| 8 | 协议层 | `protocol/confirmations.py:14,22`、`pagination.py:18,26,36`、`naming.py:6-7`、`errors.py:5-19`、`session.py:19,28` | 【事实】确认句柄 600s（`confirmations.py:9`）、分页句柄 600s（`pagination.py:15`） |
| 9 | HTTP 路由声明 | `equipment/devices/routes.py:34-43`、`equipment/trains/routes.py:34-43` | 【事实】各 6 条，`policy` 见 `:34` / `:34` |
| 10 | dispatch 通用处理 | `api/dispatch.py:99-116,127-217,304-498` | 【事实】typed 路线统一走 `handler()` |
| 11 | 服务层 | `equipment/devices/service.py:18-64`、`equipment/trains/service.py:10-55` | 【事实】每个方法自开事务 |
| 12 | 持久层 | `devices/queries.py:46-59`、`trains/queries.py:36-72`、`equipment/queries.py:53-66`、`pagination.py:14-44`、`impact.py:17-62`、`snapshots.py:16-47`、`trains/selections.py:16-38`、`writes.py:15-31`、`change_log.py:7-44` | 【事实】 |
| 13 | 错误目录 | `core/error_catalog.py:11-106,119-134` | 【事实】未注册码默认 422 `input` |
| 14 | 数据库线程/事务事实 | `database/manager.py:83-85,109-114,207-220` | 【事实】`NullPool` + `check_same_thread=False`，每 session 新连接；`BEGIN IMMEDIATE` 由 `transaction="write"` 触发；`change_log.publish` 在提交之后执行 |
| 15 | 文档现状 | `docs/modules/mcp.md:29`；`docs/api/mcp/contracts.md:43-56`；`docs/api/http/contracts.md:68-71,119-122` | 【事实】mcp.md:29 明确写"实例不匹配即回退 HTTP" |
| 16 | 既有报告差异 | `evidence/report-02-mcp-backend-mapping.md:41,52` 记 `mcp_runtime.py:92-110` | 【事实】实际函数体为 `:92-109`（`return lookup` 在 :109），行号偏差 1 行，其余结论一致 |

## 2 业务链对照

### 2.1 十个工具

| 工具 | MCP 当前出站（MCP 模块:行 → HTTP） | 后端路由（router:行 / RouteSpec:行） | dispatch 处理（dispatch.py:行） | 目标服务方法与签名（文件:行） | 请求/响应模型（文件:行） | 事务/租约/线程 | 备注 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `equipment_list` | `records.py:14-26` → `client.py:73-84` → `EquipmentAPI.get` `client.py:32-33` → `GET astrophoto/v1/equipment` | `devices/routes.py:39`（action `listing` `:9-10`） | `handler()` `:304` → `dispatch()` `:434` → `:461 asyncio.to_thread(dispatch_json)` → `storage_scope` `:370-383,386` → `parse` `:389` → `spec.action` `:417-418`（`service.equipment.list_equipment(**query.model_dump())`）→ `serialize` `:419-420` | `EquipmentService.list_equipment(*, kind=None, q='', after=None, limit=50, sort=None, exact_name=None)` `devices/service.py:22-25` | 请求 `DeviceQuery` `devices/schemas.py:11-12`（继承 `ListQuery` `equipment/schemas.py:36-60`）；响应 `DevicePage` `devices/schemas.py:107-110` | read 事务 `service.py:23`；租约 `dispatch.py:379`；工作线程 `:461` | MCP 侧 limit 为 int（`tools/schemas/shared.py:8`），HTTP 侧 `ListQuery.limit` 要求十进制字符串 `equipment/schemas.py:47-51` |
| `equipment_get` | `records.py:29-47`；本机分支 `:32-45`（`host/mcp_runtime.py:92-109`）；HTTP 回退 `client.py:86-93` → `POST /equipment/resolve` | `devices/routes.py:36`（action `resolve_name` `:25-26`） | 同上；action 直接 `service.equipment.resolve_name(call.body.name)` | `EquipmentService.resolve_name(name)` `devices/service.py:62-64`（内部 `_by_name` `:55-60`） | 请求 `NameLookup` `equipment/schemas.py:63-64`；响应 `DeviceDetail` `devices/schemas.py:103-104` | read `service.py:63`；本机路径租约在工作线程内 `mcp_runtime.py:97` | 唯一已迁移工具；`records.py:36-42` 复用 `equipment_error_code` 与 `safe_fields` |
| `equipment_deletion_impact` | `deletion.py:14-24`：`resolve`（POST `/equipment/resolve`）→ `GET /equipment/{id}/deletion-impact` | `devices/routes.py:36` + `:37-38`（action `deletion_impact` `:29-30`） | 同上 | `EquipmentService.deletion_impact(equipment_id)` `devices/service.py:49-52` → `impact.device` `equipment/impact.py:36-48` | 路径 `IdPath` `api/contract.py:39-40`；响应 `DeletionImpact` `equipment/schemas.py:71-74` | read `service.py:50` | 响应含 `token`（sha256 64 hex，`impact.py:19-23`），MCP `deletion.py:20` `pop('token')` 后转确认句柄 |
| `equipment_create` | `records.py:50-53` → `POST astrophoto/v1/equipment` | `devices/routes.py:41`（action `create` `:17-18`，status 201） | 同上 | `EquipmentService.create_equipment(body: CreateDevice)` `devices/service.py:31-35` | 请求 `CreateDevice` `devices/schemas.py:20-41`；响应 `DeviceDetail` | write 事务 `service.py:32`（`BEGIN IMMEDIATE` `manager.py:213`） | 技术字段由 `technical_fields.model_dump(exclude_unset=True)` 展开（`records.py:53`） |
| `equipment_delete` | `deletion.py:27-48` → `DELETE astrophoto/v1/equipment/{id}` body `{token}` | `devices/routes.py:42`（action `remove` `:21-22`，status 204） | `handler()` → `success()` `:349-354`（204 直接返回无 body） | `EquipmentService.delete_equipment(equipment_id, token)` `devices/service.py:37-47` | 请求 `IdPath` + `DeleteConfirmation` `equipment/schemas.py:67-68`；响应 204 无模型 | write `service.py:38`；删除内重算影响并 `impact.verify` `:42-43`；再解绑 train/catalog/library 后软删 `:44-47` | MCP 失败分类 `write_result_unconfirmed` `mcp/api/errors.py:66-70`，复查 `deletion.py:40-47` |
| `equipment_group_list` | `groups.py:10-20` → `listing(kind='train')` → `GET /optical-trains` | `trains/routes.py:39`（action `listing` `:9-10`） | 同上 | `OpticalTrainService.list_trains(*, q='', after=None, limit=50, sort=None, exact_name=None)` `trains/service.py:14-17` | 请求 `TrainQuery` `trains/schemas.py:25-26`；响应 `TrainPage` `:84-86` | read `service.py:15` | `describe()` 为每行附加 `summary`（`trains/queries.py:36-50`） |
| `equipment_group_get` | `groups.py:24-26` → `resolve('train')` → `POST /optical-trains/resolve` | `trains/routes.py:36`（action `resolve_name` `:25-26`） | 同上 | `OpticalTrainService.resolve_name(name)` `trains/service.py:53-55` | 请求 `NameLookup`；响应 `TrainDetail` `:80-81` | read `service.py:54` | `train_view` 把 `summary.accessories[0]` 折叠为 `accessory`（`mcp/api/equipment/views.py:13-20`） |
| `equipment_group_deletion_impact` | `deletion.py:14`（`kind='train'`）→ `POST /optical-trains/resolve` → `GET /optical-trains/{id}/deletion-impact` | `trains/routes.py:36` + `:37-38` | 同上 | `OpticalTrainService.deletion_impact(train_id)` `trains/service.py:40-43` → `impact.train` `equipment/impact.py:51-55` | 响应 `DeletionImpact` | read `service.py:41` | 组合影响只列 `assets`（`impact.py:54`），`trains`/`attributes` 为空列表 |
| `equipment_group_create` | `groups.py:29-35`（`member_fields` 映射 `client.py:95-98`）→ `POST /optical-trains` | `trains/routes.py:40`（action `create` `:17-18`，201） | 同上 | `OpticalTrainService.create_train(body: CreateTrain)` `trains/service.py:23-31` | 请求 `CreateTrain` `trains/schemas.py:37-45`；响应 `TrainDetail` | write `service.py:24` | 名称→ID `trains/selections.py:16-38`；角色校验 `snapshots.validate_train_components` `equipment/snapshots.py:40-47`（`EQUIPMENT_TYPE_MISMATCH` 在 `:46-47`） |
| `equipment_group_delete` | `deletion.py:27`（`kind='train'`）→ `DELETE /optical-trains/{id}` | `trains/routes.py:42`（action `remove` `:21-22`） | 同上 | `OpticalTrainService.delete_train(train_id, token)` `trains/service.py:33-38` | `IdPath` + `DeleteConfirmation` | write `service.py:34`；先 `impact.verify` 再软删 `:35-37` | 名称删除后仍占用（`queries.name_in_use` 不过滤 `deleted_at_utc`，`equipment/queries.py:22-27`） |

### 2.2 RouteSpec 逐条声明（12 条）

`policy = {"group": "equipment", "auth": "equipment", **INPUT_POLICY}`：
`equipment/devices/routes.py:34`、`equipment/trains/routes.py:34`；
`INPUT_POLICY` = `validation_error` + `single_query_values=True` + `invalid_request_status=400`（`equipment/http_errors.py:19-23`）。
`RouteSpec` 默认值：`typed=True`、`requires_storage=True`、`instance_scope="business"`、`json_limit=65536`、`status=200`（`api/contract.py:90-118`）。

| 路由 | action | method | path | 请求模型 | 响应模型 | status | typed | 其他 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 设备按名解析 | `devices/routes.py:25 resolve_name` | POST | `/equipment/resolve` | `body_model=NameLookup` | `DeviceDetail` | 200 | 默认 True | 无 path_model |
| 设备删除影响 | `:29 deletion_impact` | GET | `/equipment/{id}/deletion-impact` | `path_model=IdPath` | `DeletionImpact` | 200 | True | — |
| 设备列表 | `:9 listing` | GET | `/equipment` | `query_model=DeviceQuery` | `DevicePage` | 200 | True | `single_query_values` 拒绝重复参数 |
| 设备详情 | `:13 detail` | GET | `/equipment/{id}` | `path_model=IdPath` | `DeviceDetail` | 200 | True | — |
| 设备创建 | `:17 create` | POST | `/equipment` | `body_model=CreateDevice` | `DeviceDetail` | 201 | True | 无 path/query |
| 设备删除 | `:21 remove` | DELETE | `/equipment/{id}` | `IdPath` + `DeleteConfirmation` | 无（204） | 204 | True | `body_required` 默认 False |
| 组合按名解析 | `trains/routes.py:25 resolve_name` | POST | `/optical-trains/resolve` | `NameLookup` | `TrainDetail` | 200 | True | — |
| 组合删除影响 | `:29 deletion_impact` | GET | `/optical-trains/{id}/deletion-impact` | `IdPath` | `DeletionImpact` | 200 | True | — |
| 组合列表 | `:9 listing` | GET | `/optical-trains` | `TrainQuery` | `TrainPage` | 200 | True | — |
| 组合创建 | `:17 create` | POST | `/optical-trains` | `CreateTrain` | `TrainDetail` | 201 | True | 名字段与 ID 字段互斥检查在 `selections.resolve:24-27` |
| 组合详情 | `:13 detail` | GET | `/optical-trains/{id}` | `IdPath` | `TrainDetail` | 200 | True | MCP 不使用 |
| 组合删除 | `:21 remove` | DELETE | `/optical-trains/{id}` | `IdPath` + `DeleteConfirmation` | 无（204） | 204 | True | — |

【事实】全部为 `typed=True`、`native=False`；未见 `raw`/`status_from_result`/`business_result_logged` 使用。
【事实】注册顺序 `api/routes.py:50-51`；除 `group == "mcp"` 与 `/canvas/socket` 外，每条再以私有前缀镜像注册（`api/routes.py:103-105,122`）。

### 2.3 dispatch 对该域路由的通用处理

| 阶段 | 代码位置 | 行为 | 事实/推断 |
| --- | --- | --- | --- |
| 观测包装 | `dispatch.py:127-217` | `equipment` 组写入 `receipt.configuration["action"]`（`:136-137`，命名规则 `_equipment_action:99-116`）；设备域**成功**请求不落 `http.request`（`:173-175`）；未设置 `_HTTP_POLL`（`:133`：`not equipment and ...`） | 【事实】 |
| 准入 | `:307` `respond` 前置、`:434-441` | `REQUEST_POLICIES["equipment"]` = `authorize_equipment_request`（`api/security.py:52-58`），失败码 `UNAUTHORIZED_EQUIPMENT_OPERATION`（`security.py:89-97`）；`caller` 限制（`dispatch.py:342-347`，本域未用） | 【事实】 |
| 运行时头 | `:436-441` | `X-AstroPhoto-Runtime-ID` 必须唯一且等于 `runtime.runtime_instance_id`，否则 `TARGET_INSTANCE_MISMATCH`；本机直连成功时回写该头（`:492-497`） | 【事实】 |
| 就绪 + 租约 | `:370-383` | `with runtime.lifecycle.storage_request() as service`（`:379`）；`service is None` → `StorageError(runtime.storage_error or "STORAGE_NOT_OPEN")`（`:380-381`）；租约实现在 `storage/lifecycle.py:321-334`（phase=="ready" 才给 storage，计数归零时 `notify_all`） | 【事实】 |
| 实例绑定 | `:363-369` | `X-AstroPhoto-Instance-ID` 与 `service.workspaces.instance_id` 不等 → `TARGET_INSTANCE_MISMATCH`（`FailureEvidence("check_instance","workspace_identity_mismatch")`） | 【事实】 |
| 线程边界 | `:461` | `asyncio.to_thread(dispatch_json, ...)`：解析、服务调用、序列化全在工作线程 | 【事实】 |
| 输入校验 | `contract.py:150-157`（`parse`）、`:124-148`（`_input` 转 `INVALID_REQUEST`）、`equipment/http_errors.py:6-17` | pydantic 校验失败 → `EQUIPMENT_VALIDATION_FAILED` + `details.fields.{field: reason}`；`reason` 取值 `required/invalid_value/unknown_field/duplicate` | 【事实】 |
| 单值查询 | `contract.py:151-152` | 重复 query 键 → `INVALID_REQUEST`（400） | 【事实】 |
| 出参序列化 | `contract.py:159-163` | `response_model` 校验 + `mode="json", by_alias=True, exclude_unset=True`；序列化失败属生产者错误，不进输入错误转换 | 【事实】 |
| 204 成功 | `:349-354` | `status == 204` → 无 body，`Cache-Control: no-store` | 【事实】 |
| 异常归一 | `:462-490` | `StorageError` → 按 `spec_for(code).http_status`；`INVALID_REQUEST` 用 `invalid_request_status`（本域 400）；`filelock.Timeout` → `STORAGE_BUSY`；`sqlite3` busy/locked → `STORAGE_BUSY`，其他 `OperationalError` → `DATABASE_INVALID`；`OSError` ENOSPC/112 → `INSUFFICIENT_DISK_SPACE`，EACCES/EPERM/EROFS → `STORAGE_PATH_UNWRITABLE`，其他 → `INTERNAL_STORAGE_ERROR`；其他异常 → `INTERNAL_STORAGE_ERROR` | 【事实】 |
| 错误码/证据回传 | `:320-325`、`api/errors.py:6-18` | 错误体 `{error:{code,message,details?,stage?,reason_code?}, request_id}`，同时回 `X-Request-ID`/`X-AstroPhoto-Error-Code`（native 路径 `:229-232`） | 【事实】 |
| 客户端解析 | `mcp/api/equipment/client.py:36-50`、`mcp/api/errors.py:18`（`safe_fields`）、`:73-140`（`error_details`/`error_evidence`/`error_request_id`/`http_error`） | 读 `X-AstroPhoto-Error-Code` 或 body 的 `code`；`safe_fields` 只留 ≤12 项、键值 ≤40 字符、字符集 `alnum+"_.-"`；附 `stage`/`reason_code`/`request_id` | 【事实】 |

### 2.4 服务方法完整签名与返回

| 服务方法 | 完整签名 | 返回 | 事务 | 备注 |
| --- | --- | --- | --- | --- |
| `EquipmentService.list_equipment` | `(self, *, kind=None, q="", after=None, limit=50, sort=None, exact_name=None)` `devices/service.py:22` | `{"items":[public_record...],"total":int,"next":str 或 None}`（`equipment/queries.py:53-66`） | read | `sort` 走 keyset（`pagination.py:14-44`），`sort=None` 时 `after` 按 `id >` 游标 |
| `EquipmentService.get_equipment` | `(self, equipment_id)` `:27` | `DeviceDetail` dict（`detail()` `:12-16`，含 `usage_summary`） | read | MCP 不使用 |
| `EquipmentService.create_equipment` | `(self, body: CreateDevice)` `:31` | `DeviceDetail` dict | write | 重名 → `EQUIPMENT_VALIDATION_FAILED` fields `{name:duplicate}`（`rules.py:12-13`） |
| `EquipmentService.delete_equipment` | `(self, equipment_id, token)` `:37` | `None` | write | token 不符 → `REVISION_CONFLICT`（`impact.py:59-62`） |
| `EquipmentService.deletion_impact` | `(self, equipment_id)` `:49` | `{"target":…,"references":{trains,assets,attributes},"token":64hex}` | read | — |
| `EquipmentService.resolve_name` | `(self, name)` `:62` | `DeviceDetail` dict；缺失 → `EQUIPMENT_NOT_FOUND`（`FailureEvidence("resolve_device_name","lookup_missing")` `:57-59`） | read | 与 HTTP `/equipment/resolve` 同一函数 |
| `OpticalTrainService.list_trains` | `(self, *, q="", after=None, limit=50, sort=None, exact_name=None)` `trains/service.py:14` | `{"items":[describe…],"total","next"}` | read | `describe` 附加 `summary`（`trains/queries.py:36-50`） |
| `OpticalTrainService.get_train` | `(self, train_id)` `:19` | `TrainDetail` dict（含 `components`） | read | — |
| `OpticalTrainService.create_train` | `(self, body: CreateTrain)` `:23` | `TrainDetail` dict | write | 重名 `{name:duplicate}`；成员缺失 `{camera_name:missing_equipment}`（`selections.py:33-34`）；类型不符 `EQUIPMENT_TYPE_MISMATCH`（`snapshots.py:46-47`） |
| `OpticalTrainService.delete_train` | `(self, train_id, token)` `:33` | `None` | write | 先 `impact.verify` 再软删 |
| `OpticalTrainService.deletion_impact` | `(self, train_id)` `:40` | 同上（`references.assets` 用 `equipment_train_id`） | read | — |
| `OpticalTrainService.resolve_name` | `(self, name)` `:53` | `TrainDetail`；缺失 → `TRAIN_NOT_FOUND`（`FailureEvidence("resolve_train_name","lookup_missing")`） | read | — |

### 2.5 MCP 视图所需字段 vs 服务输出

| 视图 | 需要字段 | 服务输出是否满足 | 证据 | 结论 |
| --- | --- | --- | --- | --- |
| `device_view` | `equipment_type,name,product_name,notes,created_at_utc,updated_at_utc` + 16 个技术字段 + `usage_summary` | 满足 | `views.py:6-11`；`devices/queries.py:40-43`（`columns()` 减 `deleted_at_utc`）；`devices/service.py:12-16`；模型列 `database/equipment_models.py:9-41` | 【事实】无需补字段 |
| `train_view` | `name,notes,summary{camera,primary_optics,accessories,filters,others},created_at_utc,updated_at_utc` | 满足 | `views.py:13-20`；`trains/queries.py:36-50`；`database/equipment_models.py:44-60` | 【事实】无需补字段 |
| `page_view` | `items,total,next` | 满足 | `views.py:22-24`；`equipment/queries.py:53-66` | 【事实】 |
| `Impact[EquipmentDetail]` / `Impact[TrainRecord]` 校验 | `target` 为完整 detail、`references` 三键、`token` 64 hex | 满足 | `mcp/api/equipment/models.py:104-114`；`impact.py:36-55` | 【事实】 |
| `TrainRecord` 一致性校验 | `summary` 与各 `*_id` 数量一致、`filter_ids` 唯一 | 满足 | `models.py:62-84`；`trains/queries.py:37-44` | 【事实】需在服务输出侧破坏数据才触发（`snapshots.train_members` 会先抛 `RECOVERY_REQUIRED`） |

## 3 目标直连入口

### 3.1 提案对象与方法

【建议】新增 `src/astrophoto/host/equipment_service.py`，工厂 `equipment_service(runtime) -> LocalEquipment`，与 `equipment_lookup` 同构（`mcp_runtime.py:92-109`），把 6 个方法作为宿主注入能力交给 `register_equipment`。方法名不使用 HTTP 路径/动作键，避免"路由键二调度"。

| 拟新增方法 | 签名 | Step | 参数校验 | 服务调用 | 返回 |
| --- | --- | --- | --- | --- | --- |
| `binding` | `async binding(self, base_url: str) -> list[str]` | 01 | 无外部输入 | 无（只取 `storage.workspaces.instance_id`） | `[base_url, instance_id]`，与 `status.target_binding`（`mcp/api/status.py:103-119`）同形，供 `protocol.pagination`/`confirmations` 的 `target` 比对 |
| `resolve` | `async resolve(self, instance, kind, name) -> dict \| None` | 01 | `NameLookup(name=name).name`（`equipment/schemas.py:63-64`），失败转 `equipment_validation_error`（`equipment/http_errors.py:6-17`） | `storage.equipment.resolve_name` / `storage.optical_trains.resolve_name` | detail dict；实例不符返回 `None`（保留现有回退语义，见 §6-8） |
| `page` | `async page(self, instance, kind, *, query, sort, limit, cursor, equipment_type=None) -> dict` | 02 | `DeviceQuery` / `TrainQuery` 以 HTTP 同形 dict 校验：`{"q":query,"sort":sort,"limit":str(limit),"after":cursor,"type":equipment_type}`；`limit` 必须为字符串（`equipment/schemas.py:47-51`） | `list_equipment(**query.model_dump())` / `list_trains(**query.model_dump())` | page dict |
| `create` | `async create(self, instance, kind, body: dict) -> dict` | 02 | `CreateDevice` / `CreateTrain` 校验，`extra="forbid"`（`api/contract.py:16-17`），失败转 `EQUIPMENT_VALIDATION_FAILED` | `create_equipment` / `create_train` | detail dict |
| `impact` | `async impact(self, instance, kind, name) -> dict` | 02 | `NameLookup` | `resolve_name` → `deletion_impact(id)`（同一租约内） | `{target, references, token, target_id}` |
| `delete` | `async delete(self, instance, kind, target_id, token) -> None` | 02 | `IdPath(id=target_id)` + `DeleteConfirmation(token=token)`（`equipment/schemas.py:67-68`） | `delete_equipment(id, token)` / `delete_train(id, token)` | `None`；失败由服务抛 `StorageError` |

【建议】私有辅助 `_run(self, instance, work)`：`await asyncio.to_thread(self._sync)`，`_sync` 内 `with runtime.lifecycle.storage_request() as storage:` → `storage is None` 抛 `StorageError(runtime.storage_error or "STORAGE_NOT_OPEN")` → `instance != storage.workspaces.instance_id` 抛 `TARGET_INSTANCE_MISMATCH` → `work(storage)` → 统一 `except` 归一（§3.4）。租约必须在工作线程内获取，理由见现有注释 `mcp_runtime.py:96`。

【建议】`binding` 单独实现：租约内读 `instance_id`，storage 为 None 抛 `STORAGE_NOT_OPEN`（不再回退 HTTP，满足 Step 01"关闭存储和切换实例时不查其他宿主"）。`binding` 只持租约极短时间，不跑查询。

### 3.2 参数校验

| 输入 | 现状（HTTP） | 直连要求 | 证据 |
| --- | --- | --- | --- |
| 设备名 | `NameLookup.name` + `Name` 校验（NFC/trim/非空/≤120/无 NUL） | 复用 `NameLookup`，否则 `"   "`、`"a\0"` 会漏到服务层 | `equipment/schemas.py:16-30,63-64`；`NameLookup` 亦已用于 `mcp_runtime.py:101` |
| 技术参数 | `CreateDevice` 的 `Positive`/`PositiveInt`/`DeviceText`（`gt=0`、≤120） | **必须**复用 `CreateDevice`。MCP 侧 `TechnicalFields` 是裸 `float/int/str`（`mcp/api/equipment/models.py:13-31`），数据库也无对应 CHECK（`database/equipment_models.py:33-38` 只约束 name/product_name/row_version/equipment_type） | `devices/schemas.py:15-41` |
| 组合成员 | `CreateTrain` 的 `MemberNames`（≤50）+ `MemberIds`（唯一、≤50）+ `_distinct_members` | 复用 `CreateTrain`；成员名→ID 解析仍在 `trains/selections.py:16-38` | `trains/schemas.py:12-45` |
| 分页 | `ListQuery`：`q≤120`、`sort` 枚举、`limit` 十进制字符串 1-100、`after` 依 `sort` 校验 | 复用 `DeviceQuery`/`TrainQuery`，`limit` 传 `str(limit)`；`after` 校验依赖字段顺序（`sort` 在 `after` 之前） | `equipment/schemas.py:36-61` |
| 删除令牌 | `DeleteConfirmation` 正则 `^[0-9a-f]{64}$` | 复用；服务 `impact.verify` 只做相等比较 | `equipment/schemas.py:67-68`；`impact.py:59-62` |

### 3.3 实例校验

| 层 | 现有实现 | 直连实现 | 证据 |
| --- | --- | --- | --- |
| HTTP | `X-AstroPhoto-Instance-ID` vs `service.workspaces.instance_id`；不匹配 `TARGET_INSTANCE_MISMATCH` | 不需要 | `api/dispatch.py:363-369` |
| HTTP 客户端 | `expected_instance` → `INSTANCE_HEADER`；并对写入前先探 `/status` | 直连不做 HTTP 探测 | `mcp/api/http.py:120-136` |
| 直连 | 样板：`instance_id != storage.workspaces.instance_id` → None | `binding()` 取本进程实例号作为期望值，逐次比对；不一致抛 `TARGET_INSTANCE_MISMATCH`（读取方法也可保留 None → HTTP 回退，二选一，见 §6-8） | `host/mcp_runtime.py:97-99`；`storage/lifecycle.py:321-334` |

【事实】`workspaces` 属 `StorageRuntime`，`AstroPhotoRuntime` 继承后可直取（`app.py:24-39`），实例号来源与 HTTP 头校验一致。

### 3.4 异常映射

直连边界必须补回 `dispatch.py:462-490` 的归一，否则 `sqlalchemy.exc.OperationalError`、`filelock.Timeout`、`OSError` 会以原类型逃逸成 MCP 未知错误。

| 源 | 直连边界处理 | 目标码 | 证据 |
| --- | --- | --- | --- |
| `storage is None` | 抛 | `runtime.storage_error or "STORAGE_NOT_OPEN"` | `dispatch.py:380-381` |
| 实例不符 | 抛 | `TARGET_INSTANCE_MISMATCH` + `FailureEvidence("check_instance","workspace_identity_mismatch")` | `dispatch.py:365-367` |
| `StorageError` | 原样抛（保留 code/details/diagnostic） | 由 `equipment_error_code` 重映射 | `mcp/api/equipment/client.py:14-28` |
| `pydantic.ValidationError`（入参） | `equipment_validation_error(exc, "body")` | `EQUIPMENT_VALIDATION_FAILED` + `details.fields` | `equipment/http_errors.py:6-17` |
| `filelock.Timeout` | 抛 | `STORAGE_BUSY` + `FailureEvidence("lock_active_root","store_lock_held")` | `dispatch.py:464-466` |
| `OperationalError`（sqlite busy/locked） | 抛 | `STORAGE_BUSY` + `FailureEvidence("execute_database_query","state_conflict")` | `dispatch.py:467-472` |
| `OperationalError`（其他） | 抛 | `DATABASE_INVALID` + `FailureEvidence("execute_database_query","read_failed")` | `dispatch.py:473-475` |
| `OSError` ENOSPC/WinError112 | 抛 | `INSUFFICIENT_DISK_SPACE` | `dispatch.py:475-478` |
| `OSError` EACCES/EPERM/EROFS | 抛 | `STORAGE_PATH_UNWRITABLE` | `dispatch.py:479-482` |
| 其他 `Exception` | 抛 | `INTERNAL_STORAGE_ERROR` + `FailureEvidence("dispatch_handler","handler_exception")` | `dispatch.py:487-489` |

【事实】`tests/backend/test_error_catalog.py:27` 通过 AST 扫描 `StorageError("CODE")` 字面量并与 `ERRORS` 比对，因此直连边界**只能复用已注册码**，否则该测试失败；同时 `tests/packaging/test_error_catalog_translations.py:14` 要求每个目录码有中英文。
【建议】MCP 侧错误文本统一由 `mcp/api/equipment/client.py` 的单一格式化函数产生（现 `client.py:43-50` 与 `records.py:33-39` 两处措辞不同），保留 `CODE: <detail> <field=reason> stage=… reason_code=… [request_id=…]` 形式；直连时省略 HTTP 状态字段。
【建议】`write_result_unconfirmed`（`mcp/api/errors.py:66-70`）增加直连分支：域校验/未找到/冲突类码视为"确定未执行"，`INTERNAL_STORAGE_ERROR` 等视为"可能已执行"，仍走 `deletion.py:40-47` 的复查。理由见 §6-2。

### 3.5 线程与租约

| 项 | 结论 | 证据 |
| --- | --- | --- |
| 线程 | 所有直连方法 `await asyncio.to_thread(...)`；同步体在工作线程执行 | `mcp_runtime.py:106-107` |
| 租约 | 在**工作线程内**进入 `storage_request()`，取消 await 不会提前释放 | `mcp_runtime.py:96-97` |
| 租约语义 | 只有 `phase=="ready"` 才返回 storage；归零时 `notify_all` 让关库/重置继续 | `storage/lifecycle.py:321-334` |
| 数据库线程安全 | 每次 session 新建连接，`check_same_thread=False`，`NullPool` | `database/manager.py:83-85,109-114` |
| 事务 | 服务方法自开 `transaction="read"/"write"`，写事务 `BEGIN IMMEDIATE` | `devices/service.py:23,32,38`；`manager.py:208-213` |
| 一次调用几个租约 | HTTP 现行：`deletion_impact` 工具 = 2 次请求 = 2 个租约（`deletion.py:14-24`）；直连 `impact()` = 1 个租约（resolve+impact 同租约） | 【推断】租约计数非零期间关库被阻塞，减少一次无副作用 |
| 提交后失败 | `change_log.publish`/`asset_change_log.publish`/`on_library_changed` 在 `session.begin()` 之后执行（`manager.py:214-222`），失败时写已提交 | 【事实】 |

### 3.6 服务能力缺口结论

| 问题 | 结论 | 证据 |
| --- | --- | --- |
| 是否缺公开服务方法 | 不缺。6 个方法（每域 list/resolve/create/impact/delete，加 get）覆盖 10 个工具；MCP 从未使用 `get_equipment`/`get_train` | `mcp/operations/equipment/*.py` 全文；`devices/service.py:18-64`；`trains/service.py:10-55` |
| 是否缺字段 | 不缺（§2.5）。唯一不一致：`TrainDetail`/`TrainPage` 输出含 `deleted_at_utc`（`trains/queries.py:47` 用 `columns()` 全列），设备侧 `public_record` 显式删除（`devices/queries.py:40-43`） | 【事实】`columns()` 返回 `row.__table__.columns` 全部（`equipment/queries.py:9-10`） |
| 直连是否需要新增服务方法 | 【建议】不需要。`impact` 与 `delete` 的组合在边界完成；`delete` 内部已重算影响并校验令牌（`devices/service.py:42-43`、`trains/service.py:36`），跨方法不再需要新事务边界 | — |
| 是否需要输出再校验 | 【建议】直连应在边界用后端 `response_model` 同名校验一次（`DeviceDetail`/`DevicePage`/`TrainDetail`/`TrainPage`/`DeletionImpact`），原因是 HTTP 的 `RouteSpec.serialize`（`api/contract.py:159-163`）是当前唯一出参校验点，直连后若跳过，MCP 侧 `models.py` 的 `INVALID_RESPONSE` 断言（`tests/mcp/domains/equipment/test_equipment.py:34-105`）将只覆盖回退路径 | — |

## 4 文件与符号清单

### 4.1 Step 01（`equipment_get` 打通共享服务与宿主装配）

| 动作 | 文件 | 行范围 | 符号 | 说明 |
| --- | --- | --- | --- | --- |
| 新增 | `src/astrophoto/host/equipment_service.py` | 新文件（约 80 行） | `equipment_service(runtime)`、`class LocalEquipment`（`binding`、`resolve`、`_run`） | 【建议】工厂 + 能力对象，替代单函数 `equipment_lookup` |
| 修改 | `src/astrophoto/host/mcp_runtime.py` | 92-109 | `equipment_lookup` | 删除（迁入新文件），或在 Step 01 保留薄包装 |
| 修改 | `src/astrophoto/host/mcp_runtime.py` | 113-118、179-183 | `McpRuntime.__init__`、`McpRuntime.start` | 参数 `equipment_lookup` → `equipment_service`，透传 |
| 修改 | `src/astrophoto/host/extension.py` | 21、87-93 | `install` 内 `McpRuntime(...)` | 改为 `equipment_service=equipment_service(runtime)` |
| 修改 | `src/astrophoto/mcp/server.py` | 44-46、63-67、82-87 | `create_server`、`create_http_app` | 参数改名并传给 `register_equipment` |
| 修改 | `src/astrophoto/mcp/tools/equipment.py` | 12、22-25 | `register_equipment`、`equipment_get` | 形参改名；`equipment_get` 传 `local` |
| 修改 | `src/astrophoto/mcp/operations/equipment/records.py` | 29-47 | `get_equipment` | 直连分支改用 `local.binding(client.base_url)` + `local.resolve(...)`；不再调用 `status.target_binding`；错误格式化改调统一函数 |
| 修改 | `src/astrophoto/mcp/api/equipment/client.py` | 14-28（新增约 10 行） | `equipment_error_code` + 新 `equipment_failure(exc, kind)` | 直连/HTTP 共用文本格式化 |
| 修改 | `docs/modules/mcp.md` | 29 | — | 更新"实例不匹配即回退 HTTP"和注入点描述 |
| 修改 | `tests/integration/test_equipment_api.py` | 391-434 | `test_equipment_get_matches_the_http_resolve_projection_on_the_bound_host` | 改用新工厂；补充"无 `/status` 请求"断言 |
| 修改 | `tests/integration/test_mcp_runtime.py` | 301-337、339-379 | `test_equipment_lookup_follows_one_live_storage_instance`、`test_equipment_lookup_keeps_storage_open_until_the_read_finishes` | 改用 `equipment_service`；补 `resolve` 实例不符分支 |
| 修改 | `tests/mcp/domains/equipment/test_equipment.py` | 224-284 | `test_equipment_get_reads_through_the_injected_host_service` 等 3 例 | 注入对象改名，`local` 改 async 方法集 |

### 4.2 Step 02（其余 9 个工具）

| 动作 | 文件 | 行范围 | 符号 | 说明 |
| --- | --- | --- | --- | --- |
| 修改 | `src/astrophoto/host/equipment_service.py` | 追加约 120 行 | `page`、`create`、`impact`、`delete`、`_models` 映射表 | 6 方法补齐 |
| 修改 | `src/astrophoto/mcp/tools/equipment.py` | 14-85 | 9 个工具函数 | 全部传本机能力 |
| 修改 | `src/astrophoto/mcp/operations/equipment/records.py` | 14-27、50-53 | `list_equipment`、`create_equipment` | 本机分支 + HTTP 回退；`page_view` 保持不变 |
| 修改 | `src/astrophoto/mcp/operations/equipment/groups.py` | 10-35 | `list_groups`、`get_group`、`create_group` | 同上；`member_fields` 仍用于构造后端同形 body |
| 修改 | `src/astrophoto/mcp/operations/equipment/deletion.py` | 14-48 | `deletion_impact`、`delete_confirmed` | 本机分支：`impact()` 返回 `target_id`；确认句柄 identity 增加 `target_id`（保留 `path` 供回退） |
| 修改 | `src/astrophoto/mcp/api/errors.py` | 66-70 | `write_result_unconfirmed` | 增加直连错误分类 |
| 修改 | `src/astrophoto/mcp/api/equipment/client.py` | 14-28 | `equipment_error_code` | 删除无生产点的 `DRAFT_VERSION_CONFLICT` 分支（见 §6-10） |
| 修改 | `docs/api/mcp/contracts.md` | 43-56 | 设备/组合表 | 请求链改为"共享服务或公开 HTTP" |
| 修改 | `docs/modules/mcp.md` | 29 | — | 直连范围从 `equipment_get` 扩到 10 个工具 |
| 修改 | `docs/modules/equipment.md` | 52 | — | 说明 HTTP 与 MCP 共用服务与事务 |
| 删除 | `src/astrophoto/host/mcp_runtime.py` | 92-109（若 Step 01 保留） | `equipment_lookup` | 迁移完成后再删 |
| 保持不变 | `src/astrophoto/mcp/api/equipment/models.py`、`views.py` | — | `device_view`/`train_view`/`page_view`、`Impact`/`Page` | 回退路径与 Agent 投影仍需 |

## 5 测试清单

### 5.1 既有用例（与设备/组合直接相关）

| 测试文件 | 用例（行） | 覆盖点 | 缺口 |
| --- | --- | --- | --- |
| `tests/backend/test_equipment.py` | `test_concurrent_duplicate_device_writes_keep_one_record`(23)；`test_named_member_resolution_and_validation_share_the_train_write`(44)；`test_equipment_changes_record_the_stage_that_observed_the_failure`(86)；`test_deleted_train_changes_report_the_observed_state`(95) | 并发重名、名/ID 共用写事务、`FailureEvidence` 阶段、软删后查找 | 无 MCP 层 |
| `tests/backend/test_equipment_simple.py` | (12) `code`×2；`test_single_record_configuration_and_references`(37)；`test_invalid_persisted_train_references_require_recovery`(79) 4 参数；`test_persisted_train_member_roles_and_uniqueness_require_recovery`(92) 2 参数；`test_deleted_equipment_and_train_names_remain_reserved`(120)；`test_sorted_equipment_and_train_cursor`(135)；`test_unicode_name_identity_and_pagination_share_normalization`(150) | 损坏数据 `RECOVERY_REQUIRED`、名称保留、keyset 游标、Unicode 归一 | 直连后仍需全部保留（服务层不变） |
| `tests/integration/test_equipment_api.py` | `test_train_dangling_member_is_recovery_error_not_empty_summary`(71)；`test_equipment_sort_cursor_rejects_deep_json`(95)；`test_named_train_members_use_the_same_role_and_name_checks_as_ids`(111)；`test_equipment_and_train_api_permissions_receipts_and_errors`(161)；`test_equipment_validation_preserves_field_reasons_and_query_errors`(183)；`test_equipment_create_read_delete_without_edit`(214)；`test_equipment_errors_state_the_stage_and_reason_that_observed_them`(255)；`test_equipment_mcp_crud_and_chat_deletion_against_public_http`(285)；`test_equipment_catalog_create_and_combination`(327)；`test_equipment_api_cleanup_runs_after_case_error`(358)；`test_equipment_route_conflict_has_no_partial_registration`(382)；`test_equipment_get_matches_the_http_resolve_projection_on_the_bound_host`(391) | HTTP 权限/租约/错误证据/清理/路由冲突；唯一"本机投影等价性"用例 | 仅 `equipment_get` 有直连等价性；无 `/status` 零调用断言的替代方案待定 |
| `tests/integration/test_train_flat.py` | `test_train_flat_http`(13) | PATCH 405、排序分页 | 无 |
| `tests/mcp/domains/equipment/test_equipment.py` | `test_invalid_json_request_is_rejected_before_transport`(23)；`test_equipment_detail_requires_valid_usage`(34) 4 参数；`test_internal_transport_errors_are_not_reported_as_invalid_input`(42) 2 参数；`test_malformed_train_summary_is_not_treated_as_empty`(57) 5 参数；`test_train_summary_accepts_real_empty_and_populated_values`(65)；`test_invalid_train_member_references_do_not_reach_tools`(77) 7 参数；`test_missing_train_member_field_is_not_interpreted_as_empty`(87)；`test_invalid_equipment_pagination_is_not_treated_as_complete`(101) 5 参数；`test_equipment_deletion_rechecks_original_target_after_server_error`(107)；`test_read_tools_schema_permissions_and_adapter`(138)；`test_nondirect_host_keeps_base_tools`(165) 4 参数；`test_invalid_or_denied_backend_is_mcp_error`(179) 8 参数；`test_validation_reasons_filter_untrusted_fields`(200)；`test_equipment_get_reads_through_the_injected_host_service`(224)；`test_equipment_get_falls_back_to_http_when_the_bound_service_declines`(253)；`test_equipment_get_does_not_retry_locally_after_a_domain_failure`(284) | 出参 DTO 严格性、工具 schema/hint、非本机宿主不注册工具、错误文本、本机读取与回退 | 直连后 34-105 只覆盖回退路径；缺 9 个工具的本机用例 |
| `tests/mcp/domains/equipment/test_equipment_names.py` | `test_equipment_resolution_uses_one_pinned_backend_request`(69)；`test_train_creation_submits_member_names_to_the_pinned_host`(78)；`test_equipment_resolution_rejects_wrong_name`(100)；`test_schema_offers_creation_without_edit_or_presets`(108)；`test_deletion_requires_impact_and_explicit_confirmation`(141) 2 参数；`test_unconfirmed_delete_checks_original_identity_before_reporting`(175) | 实例固定、成员名上送、无 update/preset 工具、双确认状态机、未确认复查 | 全部走 `FakeAPI`（无本机能力），改造后仍应保留 |
| `tests/mcp/domains/equipment/test_equipment_public_api.py` | `test_equipment_tools_against_public_api`(14) | 真实 aiohttp + 真实服务：创建/读取/影响/过期令牌 `VERSION_CONFLICT`/删除 | 只覆盖 HTTP；直连版需要等价用例 |
| `tests/mcp/protocol/connection/test_http_sessions.py` | `test_modern_http_pagination_and_confirmation`(55)，patch `equipment_records.listing`(88) | 分页句柄绑定实例、过期、静默失败 | 依赖 `records.list_equipment` 仍调用模块级 `listing` |
| `tests/mcp/protocol/discovery/test_disclosure.py` | (50-54) 分类工具名集合 | 10 个工具名清单 | 增删工具需同步 |
| `tests/mcp/domains/pagination/test_short_continuation.py` | `test_instance_identity_is_forwarded_to_paged_requests`(203) | `listing(...)` 传 `expected_instance` | 同 patch 依赖 |
| `tests/mcp/runtime/host_binding/test_instance_guard.py` | `test_explicit_instance_header_prevents_read_or_delete_on_replacement`(11) | 替换实例后读/删被拒 | 仅 HTTP |
| `tests/integration/test_mcp_runtime.py` | `test_equipment_lookup_follows_one_live_storage_instance`(301)；`test_equipment_lookup_keeps_storage_open_until_the_read_finishes`(339) | 实例隔离、关库等待租约 | 只测函数级样板，无工具级 |
| `tests/packaging/test_api_inventory.py` | `test_registered_http_definitions_match_inventory`(15)；`test_http_schema_coverage_and_references`(41，含 `/equipment` 校验器)；`test_mcp_tool_names_and_input_schemas_match_inventory`(84) | 清单一致性 | 改工具输入 schema 会影响清单 |
| `tests/packaging/test_error_catalog_translations.py` | `test_every_backend_error_code_has_english_and_chinese_text`(14) | 错误码中英文 | 新增码必须补文案 |
| `tests/backend/test_error_catalog.py` | `test_every_production_storage_error_code_is_registered`(27) | AST 扫描 `StorageError("...")` | 直连新字面量码必须注册 |
| `tests/integration/test_photography_library.py` / `test_library_mcp.py` / `test_unified_asset_removal.py` | `capture_equipment`(1025-1033) 等 | 素材域通过 HTTP 建相机/组合并依赖设备解绑 | 设备契约变更的跨域回归 |

### 5.2 需要补充的用例（缺口）

| 测试文件（拟） | 用例或参数组 | 覆盖点 |
| --- | --- | --- |
| `tests/integration/test_equipment_api.py` | 扩展现有 391 例 | 10 个工具 HTTP 与本机投影逐字段相等；成功路径零 `/status`、零 `/equipment*` 请求（用 MockTransport 断言） |
| `tests/integration/test_equipment_api.py` | 新增 `storage_not_open` / `instance_mismatch` / `reset_in_progress` | 直连边界 `STORAGE_NOT_OPEN`、`TARGET_INSTANCE_MISMATCH`，且不回退 HTTP |
| `tests/integration/test_equipment_api.py` | 新增参数组：`pixel_size_um=-1`、`sensor_model=""`、`limit=101`、`after=bad`、`token` 非 64 hex | 直连入参与 HTTP 同码同 `details.fields` |
| `tests/mcp/domains/equipment/test_equipment.py` | 新增本机 9 工具用例（create/list/group_*/impact/delete） | 投影、分页句柄、确认句柄 |
| `tests/mcp/domains/equipment/test_equipment.py` | 新增 `delete` 提交后失败分类（`INTERNAL_STORAGE_ERROR`） | 未确认 `DELETION_UNCONFIRMED` 复查仍生效 |
| `tests/integration/test_mcp_runtime.py` | 扩展 339 例到写操作 | 写租约在关库竞争下不提前释放 |
| `tests/backend/test_equipment.py` | 保留全部 | 服务层不变 |

## 6 冲突与风险

| 问题 | 证据 | 影响 | 建议 |
| --- | --- | --- | --- |
| 1 既有报告行号偏差 | `report-02-mcp-backend-mapping.md:41,52` 记 `mcp_runtime.py:92-110`；实际 92-109 | 回溯/审查时定位偏移 1 行 | 本报告为准；Step 01 引用 92-109 |
| 2 提交后失败无法区分 | `database/manager.py:208-220`：`session.begin()` 提交后才依次调 `change_log.publish`（`:214`）、`asset_change_log.publish`（`:215`），两者**未捕获**；`on_library_changed` 捕获后仅记日志（`:217-222`） | 直连删除可能"已删但报错"。若按普通失败处理，Agent 重试会二次失败或误判 | 【建议】直连删除保留 `deletion.py:40-47` 复查；`write_result_unconfirmed` 增加直连分支（`INTERNAL_STORAGE_ERROR`/`DATABASE_INVALID` 视为未确认，`EQUIPMENT_VALIDATION_FAILED`/`*_NOT_FOUND`/`REVISION_CONFLICT` 视为确定失败） |
| 3 dispatch 是唯一异常归一点 | `api/dispatch.py:462-490`；`tests/backend/test_error_catalog.py:27` | 直连若不复制映射，`OperationalError`/`OSError`/`Timeout` 以原类型逃逸成 MCP 未知错误；新增字面量码直接导致目录测试失败 | 【建议】§3.4 表固化在 `host/equipment_service.py` 的 `_run`，只复用已注册码 |
| 4 直连丢失出参校验 | `api/contract.py:159-163` 是唯一 `response_model` 校验点；`mcp/api/equipment/client.py:61-72` 是 MCP 侧唯一 DTO 校验 | 直连成功路径不再有任何出参结构校验；`tests/mcp/domains/equipment/test_equipment.py:34-105` 退化为只覆盖回退 | 【建议】直连边界用后端同名校验（`DeviceDetail`/`DevicePage`/`TrainDetail`/`TrainPage`/`DeletionImpact`）；若不采纳，须在 Step 02 记录并显式声明该保障仅剩 HTTP |
| 5 技术参数约束只在 HTTP 层 | `devices/schemas.py:15-41`（`gt=0`）；`database/equipment_models.py:33-38`（无对应 CHECK）；MCP `TechnicalFields` 为裸类型 `mcp/api/equipment/models.py:13-31` | 直连若跳过 `CreateDevice` 校验，可写入负像素尺寸/尺寸 0 等非法值（DB 不会拒绝） | 【建议】`create`/`page` 必须用后端模型校验（§3.2），不得依赖 MCP 签名 |
| 6 `limit` 类型不对称 | MCP `Limit` 为 `int`（`mcp/tools/schemas/shared.py:8`）；`ListQuery.limit` 前的校验器要求字符串（`equipment/schemas.py:46-51`） | 传 `limit=50` 会得到 `EQUIPMENT_VALIDATION_FAILED limit=invalid_value`，成为最常见回归 | 【建议】边界统一 `str(limit)`；并在测试矩阵加该参数组 |
| 7 `after` 校验依赖 `sort` | `equipment/schemas.py:54-61`（`sort` 为空时按 CanonicalId 校验 `after`） | 直连构造 query 时若省略 `sort` 或顺序不当，合法 keyset 游标会被拒 | 【建议】`page` 始终传 `sort`（MCP `page_arguments` 默认 `name_asc`，`protocol/pagination.py:18-24`） |
| 8 实例不符语义二选一 | 现状：`equipment_lookup` 返回 None → `records.py:43-45` 回退 HTTP；文档 `docs/modules/mcp.md:29` 也写明"实例不匹配即回退 HTTP"；而 `log.md` R7/决策要求不降级到其他实例 | 若保持 None 回退，MCP 与绑定实例不一致时仍会发一次 HTTP；若改为抛错，需改 `tests/mcp/domains/equipment/test_equipment.py:253` | 【建议】Step 01 保持 None 回退（最小改动、测试稳定），Step 02 统一改为 `TARGET_INSTANCE_MISMATCH` 并同步 253 例与 `mcp.md:29`。这是本步唯一需要用户裁定的行为变化 |
| 9 设备/组合输出不一致 | 设备 `public_record` 删 `deleted_at_utc`（`devices/queries.py:40-43`）；组合 `describe` 全列输出（`trains/queries.py:47`） | 直连透传 dict 时组合多一个字段（MCP `HTTPModel` 默认忽略，`mcp/api/contracts.py:15-16`）；若改 `model_dump` 则消失 | 【建议】若 Step 02 决定统一，需确认改 HTTP 输出是否在范围内；否则记录为已知不一致，不在本步修复 |
| 10 死映射与不可达码 | `DRAFT_VERSION_CONFLICT` 在 `src` 仅出现于 `mcp/api/equipment/client.py:20`；`EQUIPMENT_VERSION_CONFLICT` 生产点仅 `devices/writes.py:18` | 分支永不命中，误导阅读 | 【建议】Step 02 删除 `DRAFT_VERSION_CONFLICT` 分支；`EQUIPMENT_VERSION_CONFLICT` 保留（删除路径可触发） |
| 11 只有 HTTP 产生的错误码 | `INVALID_REQUEST`（`contract.py:124-157`、`api/dispatch.py:267-300`）、`UNAUTHORIZED_EQUIPMENT_OPERATION`（`api/security.py:52-58,89-97`）、`EQUIPMENT_VALIDATION_FAILED` 的解析来源（`equipment/http_errors.py:6-17`）、`TARGET_INSTANCE_MISMATCH`（`dispatch.py:363-369`）、`STORAGE_NOT_OPEN`（`dispatch.py:380-381`）、`DATABASE_INVALID`/`STORAGE_BUSY`/`INSUFFICIENT_DISK_SPACE`/`STORAGE_PATH_UNWRITABLE`/`INTERNAL_STORAGE_ERROR`（`dispatch.py:462-490`） | 直连后这些码不会自动出现；Agent 侧的码集合若变化，前端文案与 `docs/api` 参考需同步 | 【建议】直连只补齐业务可达的子集（`TARGET_INSTANCE_MISMATCH`、`STORAGE_NOT_OPEN`、SQLite/OS 归一、`EQUIPMENT_VALIDATION_FAILED`），`INVALID_REQUEST`/`UNAUTHORIZED_*` 保持 HTTP 专有并在文档标注 |
| 12 测试 patch 点耦合传输实现 | `tests/mcp/protocol/connection/test_http_sessions.py:88` patch `equipment_records.listing`；`tests/mcp/domains/pagination/test_short_continuation.py:203` 导入 `listing` | 若把 `list_equipment` 改成不再调用模块级 `listing`（例如先本机），这两例会失效 | 【建议】保持 `listing`（`client.py:73-84`）为回退路径唯一入口；本机分支在其之前判断，测试仍能命中 |
| 13 `equipment_get` 错误文本双重实现 | `records.py:33-39` 与 `client.py:43-50` 两处格式化，措辞不同（"Resolve equipment by name on the bound host" vs "AstroPhoto HTTP {status}"） | 直连占比上升后 Agent 看到两套文本；`tests/integration/test_equipment_api.py:425-436` 只断言前缀一致 | 【建议】合并为单一格式化函数（§3.4），并保留"前缀码相同"的断言 |

## 附：与 Step 01 / Step 02 的对应关系（供计划编写）

| Step | 本报告对应结论 |
| --- | --- |
| 01 | §2.1 `equipment_get` 行；§2.4 `resolve_name`；§3.1 `binding`/`resolve`；§3.3 实例校验；§3.4 映射表；§3.5 租约；§4.1 文件清单；§5.2 前三行测试；§6-8 待裁定项 |
| 02 | §2.1 其余 9 行；§2.2 12 条 RouteSpec；§2.3 通用处理；§2.5 视图字段；§3.1 `page`/`create`/`impact`/`delete`；§3.2 参数校验；§3.6 缺口结论；§4.2 文件清单；§5.2 全部；§6-2/4/5/6/9/10/12 |

## 探查环境备注

- 本轮全程只读：仅 `rg`/`find`/`sed`/`git status`/`git diff`，未运行 pytest、uv、pnpm、node、浏览器或宿主，未修改 `src`/`tests`/`docs`/`scripts`。
- 【事实】探查开始时 `git status` 仅有 `.agents/features` 下的条目；探查结束时出现 `tests/integration/test_calibration_ownership.py`（+33 行）与 `tests/support/host_doubles.py`（`source_path` fixture 去重）两处未暂存修改，属并行会话的进行中变更，非本报告所为，也未参与本报告结论。若后续 Step 计划依赖“干净工作树”前提，需先与并行工作隔离。
- 【事实】本报告所有行号基于 `ff95a297` 的工作树副本；上述并行修改不涉及 equipment 业务文件。
