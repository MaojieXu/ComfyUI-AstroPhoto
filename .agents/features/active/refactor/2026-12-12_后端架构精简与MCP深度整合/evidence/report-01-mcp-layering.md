# MCP 内部分层成本与冗余分析（只读）

范围：`src/astrophoto/mcp/` 全部源码。实测 69 个 `.py`（含 12 个 `__init__.py`）、4276 行；任务说明写 66 个文件，与实测差 3，本报告以实测为准。
只读分析，未修改任何源码、测试、文档，未运行 git 写操作。

## 结论

1. 【事实】`tools/` → `operations/` → `api/` 三层之间是单向、机械、几乎无分支的委托链：59 个业务工具中有 56 个函数体只有一个 `return await 下一层(...)`，`tools/` 只贡献函数签名与 docstring（`tools/*.py` 共 720 行，其中纯委托占绝大多数）。
2. 【推断】真正的成本不在层数，而在**同一份外部契约被抄了三遍**：后端 Pydantic 模型 → `api/*/models.py` → `tools/schemas/*` 加工具签名。以捕获参数为例，同一 7 字段组在仓库里出现 5 次；设备 17 个技术字段组出现 4 次。
3. 【事实】三个领域（library / equipment / projects）对同一件事各有实现：HTTP 调用 3 种形态、错误映射 4 份拼装代码、分页 2 套机制（签名游标 vs 后端裸游标）、投影校验 3 种风格。
4. 【事实】存在确认无用代码：`protocol/errors.py:6` `invalid_response` 无调用方、`api/status.py:82` `management_available` 无引用、`api/equipment/client.py:73,79-80` `exact_name` 无调用方传入、`api/comfy.py` 全文件在生产路径 0 入边（仅测试引用）。
5. 【推断】若只保留"一层协议驱动 + 少量支撑"，可以消失的是 56 个纯转发工具函数、12 个只有 docstring 的 `__init__.py`、`api/projects/client.py` 这类空壳、以及 `tools`/`operations` 的目录分工；**不能消失**的是 `protocol/` 的会话与句柄语义、`api/http.py` 的实例绑定、`runtime/` 的事件与连接、`discovery.py` 的渐进发现——这些在宿主与后端都没有等价实现。

## 分层现状

| 层 | 文件数 | 行数 | 实际职责 |
| --- | ---: | ---: | --- |
| 根（`__init__.py`/`config.py`/`discovery.py`/`server.py`） | 4 | 225 | FastMCP 唯一装配点、渐进发现转换、URL 校验、版本号 |
| `tools/` | 12 | 720 | 声明 59 个业务工具：签名 + pydantic 校验 + docstring，函数体委托给 `operations/` 或 `api/` |
| `tools/schemas/` | 5 | 86 | 工具入参类型别名与 4 个小模型 |
| `operations/` | 16 | 999 | 真正有分支的业务逻辑：确认状态机、分页身份绑定、回执交叉校验、不确定写结果的处理 |
| `api/` | 20 | 1502 | HTTP 适配（httpx）、宿主 DTO 二次校验、Agent 可见投影、错误的脱敏拼装 |
| `protocol/` | 8 | 218 | 服务端短期状态、确认句柄、游标签名、命名归一、错误码常量、tool annotations |
| `runtime/` | 4 | 526 | 宿主事件 sink 与工具中间件、连接登记、导入任务→存储实例索引 |

细分（实测）：

- `api/` = `library/` 418 行（client 140 + models 69 + views 151 + errors 58）+ `equipment/` 250 行（client 98 + models 128 + views 24）+ `projects/` 62 行（client 8 + views 54）+ 通用 `http.py` 203 + `errors.py` 129 + `status.py` 119 + `canvas.py` 145 + `workflow.py` 116 + `comfy.py` 31 + `contracts.py` 25 + 4 个 `__init__.py`。
- `operations/` = `library/` 515 行（calibration 213 + assets 93 + imports 77 + deletion 65 + subframes 56 + payloads 11）+ `projects/` 343 行（tree 228 + deletion 74 + references 41）+ `equipment/` 137 行（records 53 + deletion 49 + groups 35）+ 4 个 `__init__.py`。
- 【事实】`docs/modules/mcp.md:25` 把职责描述为四层(tools/operations/api/protocol)。实际还有第五类职责:`runtime/task_origins.py:5,12-13` 自建 SQLite 表 `runtime/mcp/tasks.sqlite3`,是 MCP 唯一写盘模块,文档未计入分层,`tests/packaging/test_library_architecture.py:36` 的 SQLite 门禁只扫描 assets/equipment 路由处理函数（`:39-57`），不覆盖 `mcp/`。

## 调用链

装配链（唯一入口）：

- `src/astrophoto/host/mcp_runtime.py:175` → `server.create_http_app`（`server.py:82`）→ `create_server`（`server.py:42`）
- `server.py:46` `CategoryDisclosure` → `:61` `server.local_provider.add_transform` → `:62` `register_discovery`（`discovery.py:67`）
- `server.py:47` `HTTPSession` → `:66-73` 六个 `register_*` → `:87` `SessionObserver`（`runtime/connections.py:120`）
- 注册时传入三种不同形态的客户端：`server.py:66` `EquipmentAPI` 直接传、`:68` `LibraryClient(LibraryAPI(...))` 双层包装、`:69` `ProjectAPI` 直接传、`:72` `WorkflowClient(canvas)` 依赖注入。

设备读链（最长一条）：

```
tools.equipment.equipment_list            tools/equipment.py:14
→ records.list_equipment                  operations/equipment/records.py:14
→ status.target_binding                    api/status.py:103 → inspect_host api/status.py:87
→ page_arguments                          protocol/pagination.py:18
→ load_page                               protocol/pagination.py:26 → session.get_state protocol/session.py:19
→ listing                                 api/equipment/client.py:73
→ EquipmentAPI.get                        api/equipment/client.py:32
→ EquipmentAPI.request                    api/equipment/client.py:36 → models 校验 api/equipment/models.py:56-69
→ PublicHTTP._response                    api/http.py:120 → send api/http.py:71
→ page_view                               api/equipment/views.py:22 → device_view api/equipment/views.py:6
→ save_page                               protocol/pagination.py:36 → session.set_state protocol/session.py:28
```

资产管理读链：

```
tools.library.library_list                tools/library/assets.py:17
→ assets.list_assets                      operations/library/assets.py:21
→ LibraryClient.page                      api/library/client.py:110
→ LibraryAPI.catalog_request              api/library/client.py:71
→ PublicAPI.call                          api/http.py:179 → _response api/http.py:120
→ validate_page                           api/http.py:199
→ page_with_cursor                        protocol/pagination.py:83 → cursor_token :62
→ public                                  api/library/views.py:123 → view :56
→ save_page                               protocol/pagination.py:36
```

项目读链（第三个 `client` 形态，无 wrapper）：

```
tools.projects.project_get                tools/projects.py:23
→ tree.get_project                        operations/projects/tree.py:129
→ prepare_project_read                    operations/projects/tree.py:46
→ ProjectAPI.call                          api/http.py:179（ProjectAPI 自身无请求方法）
→ project_read_result                     operations/projects/tree.py:59
   → project_view api/projects/views.py:20 / node_view api/projects/views.py:48
```

画布与工作流链（不走 AstroPhoto 业务路由，走宿主 canvas 路由）：

```
tools.workflow.workflow_list              tools/workflow.py:16
→ WorkflowClient.action                   api/workflow.py:63
→ CanvasClient.dispatch                   api/canvas.py:47
→ CanvasClient.request                    api/canvas.py:44
→ PublicHTTP.request_object               api/http.py:164
→ validate_receipt                        api/canvas.py:85
```

发现入口链：

```
discovery.call_tool                       discovery.py:90
→ CategoryDisclosure.get_tool_catalog     discovery.py:71（transform 在 :63 过滤出 4 个入口）
→ ctx.fastmcp.call_tool                   discovery.py:94 → 任一业务工具（同上链）
```

删除确认链（唯一真正跨三层往返的路径）：

```
tools.equipment.equipment_delete          tools/equipment.py:43
→ deletion.delete_confirmed               operations/equipment/deletion.py:27
→ protocol.confirmations.confirm          protocol/confirmations.py:22
→ EquipmentAPI.request(DELETE)            api/equipment/client.py:36
→ 失败时 write_result_unconfirmed         api/errors.py:66 → 二次 GET 复核 operations/equipment/deletion.py:42-48
```

【事实】除删除/校准/项目写路径外，其余工具调用在 `operations/` 中只做参数整理与投影，无分支、无重试、无状态，与 `tools/` 函数合并不会丢失行为。

## 冗余清单

| path:line | 现象 | 证据 | 建议 |
| --- | --- | --- | --- |
| `protocol/errors.py:6` | 定义未被使用的错误构造器 | 全仓 `invalid_response` 仅 1 处定义；`runtime/runlog.py:241` 只是同名局部变量 | 删除 |
| `api/status.py:82` | `management_available` 无引用 | 全仓仅此定义处 | 删除 |
| `api/equipment/client.py:73,79-80` | `listing(exact_name=...)` 参数无人传入 | 仅 2 个调用方 `operations/equipment/records.py:23`、`operations/equipment/groups.py:19`，均未传 | 删除参数与 79-80 分支 |
| `api/comfy.py:9-31` | 生产路径 0 入边（31 行） | 内部入边 0；仅 `tests/mcp/runtime/host_binding/test_client.py:6` 引用 `diagnose`；`server.py` 未导入 | 删除或明确为测试探针 |
| `api/projects/client.py:6-8` | 空壳子类：整个文件 8 行只有 `prefix` 与 `page_error` 两个赋值 | 相对 `api/http.py:170-196` `PublicAPI` 无任何新增行为 | 用实例参数替代，删除文件 |
| `api/library/client.py:102-104` | 纯转发：`LibraryClient.call` 只调 `self.api.catalog_request` 并原样返回 | 3 行，无逻辑 | 删除，调用处直接用 `client.api` |
| `api/library/client.py:117-118` | 纯转发：`LibraryClient.update` 只调 `self.api.update` | 2 行 | 删除 |
| `api/equipment/client.py:32-34` | 纯转发：`EquipmentAPI.get` 只调 `self.request("GET", ...)` | 3 行，唯一调用方 `:81` | 删除，`listing` 直接调 `request` |
| `api/library/client.py:110-115` | `LibraryClient.page` 与 `api/http.py:184-190` `PublicAPI.page` 逐行同构 | 两处都是 `scope=[route, params, body]` → `prepare_query` → 请求 → `page_with_cursor`；差别仅调用的方法名 | 合并为一个实现 |
| `api/http.py:164-167` | `request_object` 与 `:179-182` `call` 只差 `route_path` | 同一 `_response` + `json_object` | 合并 |
| `api/canvas.py:44-45` | `CanvasClient.request` 只调 `request_object` 并拼前缀 | 2 行 | 内联 |
| `tools/`（56 处） | 纯转发工具函数：函数体仅一条 `return await 下一层(...)` | 脚本统计 71 个单 return 函数，其中 56 个在 `tools/`：equipment 10/10、projects 10/10、workflow 13/13、library assets 3/3、calibration 5/5、deletion 3/3、imports 3/3、subframes 2/2、canvas 6/9、node_tuning 1/2 | 与 `operations/` 同名函数合并（签名保留作为协议层），或把签名声明与实现在同文件 |
| 12 个 `__init__.py` | 每个文件只有 1 行 docstring，共 12 行 | `api/__init__.py`、`api/equipment`、`api/library`、`api/projects`、`operations`、`operations/equipment`、`operations/library`、`operations/projects`、`protocol/__init__.py`、`runtime/__init__.py`、`tools/__init__.py`、`tools/schemas/__init__.py` 各 1 行 | 目录扁平化后可减到 0 |
| `tools/library/__init__.py:12-17` | 纯扇出：5 行调用 5 个 `register_*` | 17 行文件里只有这 5 行有效 | 保留（注册顺序有意义），或把 5 个域合并为 1 个模块 |
| `api/equipment/views.py:22-24` + `operations/equipment/records.py:22-25` | 与 library/projects 的第二套分页：直接把后端 `next` 当游标下发 | `views.py:24` `'next_cursor': page['next']`；`client.py:77-78` 回传 `params['after']=cursor`；无 scope 指纹，而 library/projects 走 `protocol/pagination.py:62-85` | 统一到 `cursor_token`/`cursor_position`，否则设备列表游标可跨 filters 复用 |
| `api/library/errors.py:52-58` | `_valid_id` 与 `api/errors.py:9-15` `canonical_id` 同逻辑两实现 | 都是 UUID 规范性判断，一处抛 `ToolError`、一处返回 bool | 复用 `canonical_id` + `try/except` |
| `operations/library/assets.py:14-18` | `deletion_binding` 放在 assets 模块，却被 calibration/deletion 借用 | 调用方 `operations/library/calibration.py:84,168`、`operations/library/deletion.py:17,31,43` | 移到 protocol 或 library 公共模块 |
| `operations/library/imports.py:45-65` | `api/library/models.py:52` 已用 `ImportStatus` 校验完整回执，这里又手挑字段重建输出 | 45-65 行逐键挑 `total/processed/copied/skipped/failed/errors/binding_error/project_error` | 让模型直接决定投影，避免模型新增字段时静默丢失 |
| `api/library/client.py:41-64` | `_send` 复制了 `api/http.py:120-149` 的响应组装与 `:154-162` 的 JSON 反序列化 | 同一段 `response.json()` + `isinstance(payload, dict)` + 错误文案，为 import 202 增加 4 个分支 | 把 202 语义下沉为 `_response` 的一个模式 |
| `protocol/payloads.py:6-15` | 3 个 1-3 行过滤器，被 10 个模块引用 | `compact`/`patch`/`capture_fields` | 保留（真被复用），但 `resource()`（`:18-19`）只有一个业务概念，可随捕获参数表一起搬到领域模块 |
| `api/library/views.py:36-53` vs `api/projects/views.py:9-17` | 同一组 (id/name/revision) 校验两套实现 | 前者断言 `asset_type` 与 count/frame_type，后者断言 `id` 为 canonical UUID | 抽一个共享的 `validate_record_header` |
| `tools/schemas/*`（86 行） | 与后端契约重复声明，见下一节 | — | 见"重复实现" |

## 重复实现

### 三个领域的横向对照

| 关注点 | library | equipment | projects |
| --- | --- | --- | --- |
| HTTP 客户端 | `LibraryAPI`（`client.py:36`）重写 `_send` 自己解析 JSON 与状态码 | `EquipmentAPI`（`client.py:31`）复用 `_response`，自行处理 `DELETE 204` 与 DTO 校验 | 无自有方法（`projects/client.py:6-8`），完全复用 `PublicAPI` |
| 额外包装 | `LibraryClient`（`client.py:98`）+ `LibraryAPI` 双层 | 单层 `EquipmentAPI`，且被 `records.py:51` 直接 `client.request(...)` 绕过封装 | 单层 `ProjectAPI`，被 `tree.py:17,139` 直接 `client.call(...)` |
| 错误映射 | `_http_error = catalog_error`（`client.py:39` → `errors.py:9`），额外白名单 `deleted_files`/`cleanup_pending`/`references` | 通用 `http_error` + `request` 内二次重映射（`client.py:41-50`）+ `equipment_error_code`（`:14-28`） | 无任何映射，直接继承 `PublicHTTP._http_error`（`http.py:63`） |
| 分页 | 签名游标（`protocol/pagination.py:62-85`） | 后端裸游标（`api/equipment/views.py:24`、`client.py:77-78`） | 签名游标 |
| 投影 | `views.py:56-127` 逐字段校验后再投影（约 70 行） | `views.py:6-24` 直接 `item.get()`，信任 `models.py` 已校验 | `views.py:9-54` 校验 3 字段后投影 4 字段 |

【推断】上述差异不是领域差异，而是三次独立实现留下的形态差异：唯一需要 DELETE 特例的是 equipment，唯一需要 202 回执特例的是 library，projects 只是"什么都没加"。

### 错误拼装：同一段字符串构造 4 份

| 位置 | 行数 | 内容 |
| --- | ---: | --- |
| `api/errors.py:117-129` | 13 | `f"{code}: AstroPhoto HTTP {status}"` + sorted fields + evidence + `request_id` |
| `api/library/errors.py:36-49` | 14 | 同样 4 步拼装，只是 fields 里多了白名单键 |
| `api/equipment/client.py:41-50` | 10 | 同样 4 步拼装，用 `exc.evidence`/`exc.request_id` 重来一遍 |
| `operations/equipment/records.py:35-41` | 7 | `StorageError` → `ToolError` 时再拼一次 fields + `stage=` + `reason_code=` |

【建议】`HostResponseError` 自身提供 `render()`,四处只增量补充 fields。

### 版本化游标 / 分页参数构造：3 份

- `api/equipment/client.py:73-83`：手工 `params['q'|'sort'|'limit'|'type'|'after'|'exact_name']`。
- `api/http.py:184-190`（供 library、projects）：`prepare_query(params, limit, cursor, scope)` + `page_with_cursor`。
- `operations/projects/tree.py:46-56`：在 `prepare_query` 之上再手工塞 `expected_project_id`/`expected_node_id`/`expected_node_revision`。

### models.py 与后端 Pydantic 的重复

| MCP 侧 | 后端对应 | 重复内容 |
| --- | --- | --- |
| `api/equipment/models.py:13-31` `TechnicalFields`（17 字段） | `src/astrophoto/equipment/devices/schemas.py:22-43` `CreateDevice` 的 17 个字段 + `:44-62` `PatchDevice` | 字段名、类型、`sensor_color` 的 `Literal['color','mono']` 全部同构 |
| `api/equipment/models.py:37-122` `EquipmentRecord/Detail/TrainRecord/TrainSummary/Impact/Records/Page` | `devices/schemas.py:70-108` `DeviceRecord/DeviceDetail/DevicePage` + `trains/schemas.py:57-91` `TrainSummary/TrainRecord/TrainPage` | 记录头、`summary` 五元组、分页壳（`items/total/next`） |
| `api/library/models.py:15-68` `ErrorCode/ImportReceipt/ImportStatus` | `src/astrophoto/assets/imports/schemas.py:182-217` | 同名字段集，MCP 侧丢弃 `retryable/required_bytes/verification/cleanup_pending/collection_id/kind/workspace_id/cancel_requested`，并新增 2 个 `model_validator`（`:39-49`、`:59-68`） |
| `tools/schemas/equipment.py:7` | `from ...api.equipment.models import TechnicalFields as TechnicalFields` | 显式重导出：同一类型经 `api` 层再导出给工具签名，形成"后端 → api → schemas → 工具"四跳 |
| `tools/schemas/library.py:28-45` `CaptureFilters/CaptureParameters/EquipmentBinding` | `assets/catalog/schemas.py:113-131` `CaptureFields/OpticalSelection`；`equipment/devices/schemas.py:109-116` `CaptureFields` | 捕获 7 字段组 + `binning/readout_mode` 的 256 字符限制完全相同；`EquipmentBinding` 是 `OpticalSelection` 的名字子集（无 `equipment_train_id`/`filter_id`） |

### tools/schemas 的字段数 vs 工具签名 vs 后端

| 类型 | MCP 定义处 | 字段数 | 与工具签名的关系 |
| --- | --- | ---: | --- |
| `Name`/`Notes`/`Limit`/`LogicalPath`/`DatedSort` | `tools/schemas/shared.py:7-11` | 5 | 被 10 个 tools 模块引用，值有重复：`Name` 同时定义在 `schemas/equipment.py:13`（不同 description），`Notes` 也在 `schemas/equipment.py:15`（nullable 版本） |
| `AssetType/FrameType/CalibrationState/FilterState/Path/Number/NonNegative/CaptureText/Sources/CalibrationType/UnknownField/FileName` | `tools/schemas/library.py:9-21` | 12 | 与后端 `assets/catalog/schemas.py:17-22` 的 `FrameType/CalibrationState/FilterState` 值域逐字重复；`NonNegative` 又对应 `api/contract.py`（后端）的 `NonNegative` |
| `CaptureFilters/CaptureParameters/EquipmentBinding` | `tools/schemas/library.py:28-45` | 6+1+4 | 与 `assets/catalog/schemas.py:113-131` 一一对应 |
| `Kind/Query/ProductName/Ordering/Sort/TechnicalFields` | `tools/schemas/equipment.py:10-16` | 7 | `Sort = DatedSort`（`:16`）是 `:17` `Ordering` 的别名套别名 |
| `ProjectAssetInput` | `tools/schemas/projects.py:8-11` | 2 | 与后端 `assets/projects/schemas.py:125` `AssetReference` 重复 |

【事实】入参类型并不都在 `tools/schemas/`：`tools/workflow.py:10-11` 自定义 `Path/Revision`，`tools/canvas.py:13-65` 自定义 `Model/NodeRef/Endpoint/Add/Update/Remove/Connect/Disconnect` 8 个模型，`node_tuning.py:10` 反向从 `tools/canvas.py` 借 `NodeId`。即：**同一层存在 3 个入参类型定义位置**（`tools/schemas/`、`tools/canvas.py`、`tools/workflow.py`），另有 8 处工具内联 `Annotated[...]`（`tools/library/assets.py:22`、`calibration.py:37,46,62`、`projects.py:51,61`、`node_tuning.py:21`）。

## 依赖入边统计

【事实】统计口径：相对/绝对 import 解析到 `astrophoto.mcp.*` 模块，`from pkg import submodule` 记为指向 submodule 的边；不含测试与 `src/` 外部引用。

| 模块 | 入边 | 来源 |
| --- | ---: | --- |
| `api/errors.py` | 16 | 3 api + 11 operations + library.errors + runtime.runlog |
| `protocol/annotations.py` | 15 | 10 tools + 3 operations + protocol.{pagination,payloads} |
| `api/status.py` | 11 | 10 operations + runtime.task_origins |
| `api/http.py` | 8 | api.{canvas,comfy,equipment.client,library.client,projects.client,status,workflow} + server |
| `protocol/payloads.py` | 10 | 2 api + 8 operations |
| `tools/schemas/shared.py` | 10 | 7 tools + 3 schemas |
| `protocol/naming.py` | 8 | 2 api + 6 operations |
| `protocol/pagination.py` | 8 | 2 api + 6 operations |
| `api/contracts.py` | 6 | 4 api + 2 operations |
| `tools/schemas/library.py` | 5 | 5 `tools/library/*` |
| `api/library/views.py` | 5 | library.client + 3 operations.library + operations.projects.tree |
| `operations/library/__init__.py` | 5 | 5 `tools/library/*` |
| `api/equipment/client.py` | 4 | 3 operations.equipment + server |
| `protocol/confirmations.py` | 4 | 4 operations（3 域删除 + 校准） |
| `api/equipment/models.py` | 3 | equipment.client + equipment.views + tools.schemas.equipment |
| `operations/library/assets.py` | 3 | library.{calibration,deletion}（跨模块借用）+ tools.library.assets |
| `operations/library/payloads.py` | 3 | library.{assets,calibration,imports} |
| `operations/projects/tree.py` | 3 | projects.{deletion,references} + tools.projects |
| `runtime/runlog.py` | 3 | api.http + api.library.client + server |
| `config.py` | 3 | api.{comfy,http} + server |
| `api/equipment/views.py` | 2 | operations.equipment.{groups,records} |
| `api/projects/views.py` | 2 | operations.projects.{references,tree} |
| `protocol/errors.py` | 2 | operations.equipment.deletion + protocol.confirmations |
| `protocol/session.py` | 2 | protocol.{confirmations,pagination} |
| `runtime/connections.py` | 2 | server + tools.canvas |
| `tools/canvas.py` | 2 | server + tools.node_tuning |
| `api/library/client.py` / `api/library/errors.py` / `api/library/models.py` | 1 / 1 / 1 | 仅 `server.py` / 仅 `api/library/client.py` / 仅 `api/library/client.py` |
| `api/projects/client.py`、`api/workflow.py`、`api/canvas.py`、`discovery.py`、`runtime/task_origins.py` | 各 1 | 仅 `server.py` |
| `tools/{equipment,projects,workflow,node_tuning}.py` | 各 1 | 仅 `server.py` |
| `tools/library/{assets,calibration,deletion,imports,subframes}.py` | 各 1 | 仅 `tools/library/__init__.py` |
| `operations/equipment/{records,deletion,groups}.py` | 各 1 | 仅 `tools/equipment.py` |
| `operations/library/{calibration,deletion,imports,subframes}.py` | 各 1 | 各自的 tool 模块 |
| `operations/projects/{deletion,references}.py` | 各 1 | 仅 `tools/projects.py` |
| `tools/schemas/{equipment,projects}.py` | 各 1 | 各自的 tool 模块 |
| `server.py` | 0 | 外部：`host/mcp_runtime.py:175`、`scripts/api_inventory.py:23`、6 个测试文件 |

叶子模块（内部入边 0）：

- `api/comfy.py`（仅测试引用 `diagnose`）
- 11 个无内容 `__init__.py`（`api/`、`api/equipment`、`api/library`、`api/projects`、`operations/`、`protocol/`、`runtime/`、`tools/`、`tools/schemas/`、`operations/{equipment,library,projects}` 的 4 个中除 `tools/library/__init__.py`、`operations/library/__init__.py` 外者）
- `server.py`（入口）

【推断】入边分布呈"两座枢纽 + 长尾"：`api/errors.py`(16)、`protocol/annotations.py`(15)、`api/status.py`(11)、`protocol/payloads.py`(10) 是真共享；而 `operations/*` 与 `tools/library/*` 的下游全部只有 1 个上游，说明 `operations` 的模块切分是"按函数切文件"而非按复用切分。

## 必须保留的职责

若 MCP 只保留"一层协议驱动 + 支撑"，以下职责**不能**靠合并或删除消除，因为宿主与后端没有等价实现：

| 职责 | 归属文件 | 为什么必须保留 |
| --- | --- | --- |
| FastMCP 装配、中间件顺序、lifespan、skills 提供者 | `server.py:42-79`、`:82-87` | 宿主只调用 `create_http_app`（`host/mcp_runtime.py:175`） |
| 渐进发现（4 个入口 + `CategoryDisclosure` 过滤） | `discovery.py:60-94` | `docs/modules/mcp.md:21` 明确初始工具列表只有 4 个；删除后模型直接面对 59 个工具 |
| 工具事件与失败分类 | `runtime/runlog.py:47-308` | 宿主只注入 sink，MCP 是唯一产出 `mcp.tool`/`mcp.http` 事件的地方 |
| 连接登记与画布变更归属 | `runtime/connections.py:14-141` | 侧栏连接列表与画布信号来自 `McpRuntime.snapshot()`（`host/mcp_runtime.py:153-156`） |
| 导入任务→存储实例索引 | `runtime/task_origins.py:45-76` | `library_import_status` 用短任务号反查原始实例（`operations/library/imports.py:40`），后端只持久化自己的任务 |
| 实例绑定（`X-AstroPhoto-Instance-ID` / `RUNTIME_HEADER` 校验、写前探活） | `api/http.py:104-152` | 防跨实例写入；后端无从知道"调用方绑定的是哪个实例" |
| 目标绑定与 `INSTANCE_UNAVAILABLE` 指引 | `api/status.py:87-119` | 确认句柄的 `target` 由它产生（各 operations 首行 `target_binding`） |
| 确认状态机与句柄有效期 | `protocol/confirmations.py:14-36` | 服务端 600 秒句柄，模型侧无法自证用户批准 |
| 分页句柄（签名游标 + 会话存储 + `continuation_unavailable` 降级） | `protocol/pagination.py:18-86`、`protocol/session.py:8-40` | 后端游标是 `after=<id>`，跨 filters 可复现；签名与 scope 绑定只在 MCP 侧 |
| 错误脱敏（`safe_fields`、evidence/reason 白名单、request_id） | `api/errors.py:18-129` | 后端返回 `details` 原样，脱敏边界在 MCP |
| 宿主 DTO 二次校验与回执交叉核对 | `api/equipment/client.py:36-70`、`api/library/views.py:36-127`、`operations/projects/tree.py:59-112`、`operations/library/calibration.py:92-135` | 后端 `OutputModel` 是 `extra=allow`（`src/astrophoto/api/contract.py:25-26`），MCP 是唯一核对"回执是否对应本次请求"的地方 |
| 不确定写结果的复核语义（`write_result_unconfirmed` 及 8 处 `*_UNCONFIRMED`） | `api/errors.py:66-70`；`operations/equipment/deletion.py:39-48`；`operations/projects/deletion.py:28-35`；`operations/projects/references.py:37-40`；`operations/projects/tree.py:153-156,170-173,188-191,224-227`（抛出点 156/173/191/227） | 防止重试造成重复删除/重复写入 |
| 画布/工作流回执校验（非 AstroPhoto 路由） | `api/canvas.py:85-134`、`api/workflow.py:12-116` | 这些走宿主 `canvas/*`、`workflow/*`，后端模块无对应物 |

## 可移除项

按"删除后能力不缺失"排序：

1. 12 个只有 docstring 的 `__init__.py`（12 行）。扁平化目录后不需要。
2. `api/projects/client.py`（8 行纯配置子类）。改为 `PublicAPI(prefix='catalog/', page_error=...)` 实例参数。
3. `protocol/errors.py:6-7`、`api/status.py:82-84`、`api/equipment/client.py:73,79-80`、`api/comfy.py:9-31`（确认无用/仅测试）。
4. 56 个纯转发工具函数与对应 `operations/` 函数合并（`tools/equipment.py` 10 处、`tools/projects.py` 10 处、`tools/workflow.py` 13 处、`tools/library/*` 16 处、`tools/canvas.py` 6 处、`tools/node_tuning.py` 1 处）。合并保留签名即可保留协议契约。
5. `api/library/client.py:102-104,117-118`、`api/equipment/client.py:32-34`、`api/canvas.py:44-45`（纯转发方法）。
6. `api/library/client.py:110-115` 与 `api/http.py:184-190` 的二选一；`api/http.py:164-167` 与 `:179-182` 的二选一。
7. `tools/schemas/equipment.py:7` 的重导出：工具签名可直接引用 `api.equipment.models.TechnicalFields`，或把 `TechnicalFields` 移到契约层只声明一次。
8. `tools/schemas/*` 与后端契约合并的候选：`FrameType/CalibrationState/FilterState/AssetType`（值域纯枚举）、`NonNegative/Number/Text`（与后端 `api/contract.py` 同定义）；保留 MCP 独有的 `Limit`（1..100）、`LogicalPath^(-/)`、`Notes` 的 null 语义。
9. `api/equipment/models.py` 与后端 `devices/schemas.py`+`trains/schemas.py` 的 8 个 DTO 类：若 MCP 接受"信任后端已校验 + 只做关联性交叉核对"，可只保留校验函数而不重复声明字段。
10. `api/library/models.py` 与 `imports/schemas.py:182-217` 的重复；建议保留 MCP 侧的两个 `model_validator` 语义，字段声明改为派生。

能力缺口（若按第 6/8/9 项激进合并需显式决定）：

- 合并 `tools`→`operations` 后，`tools/` 中散布的入参约束（如 `Field(max_length=13)`、`Field(min_length=1, max_length=100)`）必须与实现同文件，否则 `list_category_tools` 输出的 input schema 会与实现脱节（`discovery.py:87` 直接序列化工具 schema）。
- 合并分页实现后若采用设备侧"裸游标"，会失去 filters 绑定：`protocol/pagination.py:66-73` 的 scope 指纹是当前唯一防止游标被换 filters 复用的机制。
- 若删除 `api/equipment/models.py` 而只保留后端校验，MCP 将失去 `Impact` 目标一致性检查（`api/equipment/client.py:61-67` 比对 `target.id` 与请求路径）与 `TrainRecord.consistent_members`（`models.py:73-83`）。
- 若删除 `api/library/models.py`，`IMPORT_OUTCOME_UNKNOWN` 的分支（`client.py:19-33,77-91`）失去"回执是否可信"的判据，不确定写复核会退化为纯 HTTP 状态码判断。

## 未覆盖项

1. 【事实】任务说明的 66 个 `.py` 与实测 69 个不一致（多 3 个）。未确认是哪 3 个被排除（可能是 `skills/` 外的辅助文件或统计口径差异）。
2. 【事实】未做运行时验证：本报告全部结论来自静态阅读与 AST 统计，未启动宿主，未执行 `tests/mcp`，未测真实 MCP 客户端（`docs/modules/mcp.md:73` 与 `:3` 亦标注客户端兼容未验收）。
3. 【事实】未评价 `tests/` 对上述冗余的耦合：`tests/mcp/domains/library/test_catalog.py:9,10`、`tests/integration/test_library_mcp.py:21-22`、`tests/mcp/domains/equipment/test_equipment_public_api.py:10` 直接 import 内部模块与私有行为，删除任一项都会连带改测试，本报告未统计受影响的测试数量。
4. 【事实】未分析 `src/astrophoto/mcp/skills/astrophoto-management/SKILL.md` 与工具面的对应关系（Skill 内容也会随工具合并而失效）。
5. 【推断】`runtime/task_origins.py` 自建 SQLite 与 `docs/modules/mcp.md:25` 的四层描述及其“唯一自动门禁是 `tests/packaging/test_library_architecture.py` 对 MCP 直接使用 SQLite/SQLAlchemy 的限制”说法不一致；门禁 `tests/packaging/test_library_architecture.py:36-57` 实际只覆盖 assets/equipment 路由处理函数。该文档矛盾需要主 Agent 与用户确认后再定论，本报告只记录事实。
6. 【事实】未核查 `localhost` 之外的部署形态（反向代理前缀）在合并后是否仍成立；相关逻辑散在 `config.py:28-29`、`api/http.py:101-102`、`api/comfy.py:10`，合并时容易丢。
