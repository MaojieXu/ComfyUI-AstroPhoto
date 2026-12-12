# 报告 02：MCP 工具 → 后端 HTTP 路由 → 领域服务 全量映射与进程内直连可行性

- 范围：只读分析 `src/astrophoto/mcp/`、`src/astrophoto/api/`、`src/astrophoto/assets/`、`src/astrophoto/equipment/`、`src/astrophoto/workflow/`、`src/astrophoto/host/`。
- 标注约定：【事实】= 可由 `path:line` 直接核对；【推断】= 由事实推导但未运行验证；【建议】= 供决策。
- 路径均为仓库相对路径。

---

## 0. 结论摘要

【事实】

1. MCP 共注册 **59 个业务工具 + 4 个发现工具**。发现工具（`list_tool_categories`/`usage_guide`/`list_category_tools`/`call_tool`）完全进程内，无后端调用：`src/astrophoto/mcp/discovery.py:67-94`。
2. 59 个业务工具中 **36 个**走 AstroPhoto 自有业务路由（equipment 10、library 16、projects 10），**23 个**走 canvas/workflow 原生路由（canvas 9、node tuning 2、workflow 12）。
3. 36 个业务工具全部是 **HTTP self-call**：MCP 进程内的 FastMCP 监听器 → loopback httpx → 同一个 aiohttp 应用 → `api/dispatch.py` → 领域服务。业务工具只在 loopback 部署下注册（`src/astrophoto/mcp/server.py:65` + `src/astrophoto/mcp/config.py:28-29`）。
4. 23 个 canvas/workflow 工具**不能**改成进程内直连：它们需要浏览器 WebSocket 页面回包（`src/astrophoto/workflow/canvas/service.py:30` → `CanvasBridge`）或宿主队列（`src/astrophoto/workflow/execution/service.py:55-98` → `HostQueue`）。
5. 业务工具每次调用至少付出 **2 次 HTTP 往返**：1 次实例绑定探测（`src/astrophoto/mcp/api/status.py:103-106` → `GET /status`），写操作前再加 1 次探针（`src/astrophoto/mcp/api/http.py:136-139`）。
6. MCP 侧与后端侧存在 **模型级重复**：`TechnicalFields` 16/16 字段同名重复、`CaptureParameters` 7/7、`EquipmentBinding` 4/5；错误码从领域异常到 ToolError 经过 **7 层**转换。

【推断】

- 36 个业务工具的直连改造是**单一形态问题**（同一 lease + 同一 ready 检查 + 同一错误归一），可用一个共享调用器统一解决，而不是逐工具改造。
- 真正的障碍不是"能否调用服务函数"，而是 `api/dispatch.py` 里被隐藏的 **运行时职责**：存储租约、库就绪、实例绑定、sqlite/filelock/OSError 错误归一、线程边界。这些必须跟随调用迁走或被显式复用。

【建议】

- 36 个业务工具的 self-call 应替换为进程内调用；23 个 canvas/workflow 工具必须保留 HTTP；`/status`、`/storage/*`、`/diagnostics/*` 必须保留 HTTP 边界（浏览器与跨实例场景）。
- 实施方式建议"复用 `RouteSpec` + `api/dispatch.py` 的 handler 内核"，而不是绕过它直接调服务函数，否则会丢掉租约与错误归一。

---

## 1. 工具映射总表

### 1.1 equipment 域（10 个工具）

路由前缀 `astrophoto/v1/`（`src/astrophoto/mcp/api/http.py:17`），下文 HTTP 列省略该前缀。

| 工具名 | MCP 实现函数 | MCP api 客户端 | HTTP | 后端 routes 处理函数 | 领域服务函数 |
|---|---|---|---|---|---|
| `equipment_list` | `src/astrophoto/mcp/operations/equipment/records.py:14` | `listing()` `src/astrophoto/mcp/api/equipment/client.py:73` → `EquipmentAPI.get` `:32` | `GET /equipment` | `src/astrophoto/equipment/devices/routes.py:9`（注册于 `:39`） | `EquipmentService.list_equipment` `src/astrophoto/equipment/devices/service.py:22` |
| `equipment_get` | `src/astrophoto/mcp/operations/equipment/records.py:29`（含 `local` 分支 `:32-44`） | `resolve()` `src/astrophoto/mcp/api/equipment/client.py:86` → `EquipmentAPI.request` `:36`；本机分支 `src/astrophoto/host/mcp_runtime.py:92-110` | `POST /equipment/resolve` | `src/astrophoto/equipment/devices/routes.py:25`（`:36`） | `EquipmentService.resolve_name` `src/astrophoto/equipment/devices/service.py:62` |
| `equipment_deletion_impact` | `src/astrophoto/mcp/operations/equipment/deletion.py:14` | `resolve()` `client.py:86` + `EquipmentAPI.request` `client.py:36` | `POST /equipment/resolve` → `GET /equipment/{id}/deletion-impact` | `devices/routes.py:25` + `devices/routes.py:29`（`:37`） | `service.py:62` + `EquipmentService.deletion_impact` `service.py:49` |
| `equipment_create` | `src/astrophoto/mcp/operations/equipment/records.py:50` | `EquipmentAPI.request` `client.py:36` | `POST /equipment` | `devices/routes.py:17`（`:41`） | `EquipmentService.create_equipment` `service.py:31` |
| `equipment_delete` | `src/astrophoto/mcp/operations/equipment/deletion.py:27` | `EquipmentAPI.request` `client.py:36` | `DELETE /equipment/{id}` | `devices/routes.py:21`（`:42`） | `EquipmentService.delete_equipment` `service.py:37` |
| `equipment_group_list` | `src/astrophoto/mcp/operations/equipment/groups.py:10` | `listing(kind='train')` `client.py:73` → `:32` | `GET /optical-trains` | `src/astrophoto/equipment/trains/routes.py:9`（`:39`） | `OpticalTrainService.list_trains` `src/astrophoto/equipment/trains/service.py:14` |
| `equipment_group_get` | `src/astrophoto/mcp/operations/equipment/groups.py:24` | `resolve(kind='train')` `client.py:86` | `POST /optical-trains/resolve` | `trains/routes.py:25`（`:36`） | `OpticalTrainService.resolve_name` `trains/service.py:53` |
| `equipment_group_deletion_impact` | `src/astrophoto/mcp/operations/equipment/deletion.py:14`（`kind='train'`） | `resolve` `client.py:86` + `request` `client.py:36` | `POST /optical-trains/resolve` → `GET /optical-trains/{id}/deletion-impact` | `trains/routes.py:25` + `:29`（`:37`） | `trains/service.py:53` + `:40` |
| `equipment_group_create` | `src/astrophoto/mcp/operations/equipment/groups.py:29` | `EquipmentAPI.request` `client.py:36` + `member_fields` `client.py:95` | `POST /optical-trains` | `trains/routes.py:17`（`:40`） | `OpticalTrainService.create_train` `trains/service.py:23` |
| `equipment_group_delete` | `src/astrophoto/mcp/operations/equipment/deletion.py:27`（`kind='train'`） | `client.py:36` | `DELETE /optical-trains/{id}` | `trains/routes.py:21`（`:42`） | `OpticalTrainService.delete_train` `trains/service.py:33` |

补充事实：
- `equipment_get` 已有唯一进程内例外：`local_lookup` 由宿主注入（`src/astrophoto/mcp/server.py:67`、`src/astrophoto/host/extension.py:87-93`），实现处 `src/astrophoto/host/mcp_runtime.py:92-110`：在 worker 线程内持租约 `runtime.lifecycle.storage_request()` 并比对 `storage.workspaces.instance_id`。

### 1.2 library 域（16 个工具）

| 工具名 | MCP 实现函数 | MCP api 客户端 | HTTP | 后端 routes 处理函数 | 领域服务函数 |
|---|---|---|---|---|---|
| `library_list` | `src/astrophoto/mcp/operations/library/assets.py:21` | `LibraryClient.page` `src/astrophoto/mcp/api/library/client.py:110` → `PublicAPI.call` `src/astrophoto/mcp/api/http.py:179` | `GET /catalog/assets` | `src/astrophoto/assets/catalog/routes.py:12`（`:115`） | `catalog/service.list_resources` `src/astrophoto/assets/catalog/service.py:20` |
| `library_get` | `src/astrophoto/mcp/operations/library/assets.py:56` | `LibraryClient.resolve` `client.py:120` → `BaseHTTP._response` `http.py:120` | `POST /library/resolve` | `src/astrophoto/assets/library/routes.py:39`（`:78`） | `resolution.resolve` `src/astrophoto/assets/library/resolution.py:13` → `:18` |
| `library_update` | `src/astrophoto/mcp/operations/library/assets.py:78` | `LibraryClient.named_request` `client.py:106` | `POST /library/named/update` | `library/routes.py:51`（`:72`） | `named.update` `src/astrophoto/assets/library/named.py:75` → `catalog/service.update_resource` `catalog/service.py:103` |
| `library_list_subframes` | `src/astrophoto/mcp/operations/library/subframes.py:15` | `named_request` `client.py:106` | `POST /library/named/subframes` | `library/routes.py:43`（`:68`） | `named.subframes` `named.py:62` |
| `library_inspect_folder` | `src/astrophoto/mcp/operations/library/subframes.py:45` | `LibraryClient.page` `client.py:110`（body 触发 POST） | `POST /catalog/source-folder` | `catalog/routes.py:30`（`:99`） | `catalog/service.inspect_folder` `catalog/service.py:308` → `imports/service.inspect_folder` `src/astrophoto/assets/imports/service.py:242` |
| `library_import` | `src/astrophoto/mcp/operations/library/imports.py:16` | `LibraryClient.submit` `client.py:131` → `import_request` `client.py:77` | `POST /library/catalog-import` | `src/astrophoto/assets/imports/routes.py:31`（`:61`） | `AssetImportService.import_catalog` `src/astrophoto/assets/imports/service.py:73` |
| `library_import_status` | `src/astrophoto/mcp/operations/library/imports.py:34` | `import_request` `client.py:77`（GET） | `GET /library/catalog-import/{id}` | `imports/routes.py:38`（`:63`） | `AssetImportService.catalog_status` `imports/service.py:95` |
| `library_add_subframes` | `src/astrophoto/mcp/operations/library/imports.py:68` | `import_request` `client.py:77`（POST） | `POST /library/named/append` | `library/routes.py:47`（`:70`） | `named.append` `named.py:70` → `append_named_subframes` `imports/service.py:85` |
| `library_deletion_impact` | `src/astrophoto/mcp/operations/library/deletion.py:13` | `named_request` `client.py:106` | `POST /library/named/deletion-impact` | `library/routes.py:55`（`:74`） | `named.impact` `named.py:90` → `managed_delete.deletion_impact` `src/astrophoto/assets/library/managed_delete.py:42` |
| `library_remove` | `src/astrophoto/mcp/operations/library/deletion.py:54` → `named_delete` `:39` | `named_request` `client.py:106` | `POST /library/named/delete` | `library/routes.py:59`（`:76`） | `named.delete` `named.py:94` → `remove_collection` `managed_delete.py:56` / `remove_file` `:106` |
| `library_remove_subframe` | `src/astrophoto/mcp/operations/library/deletion.py:60` → `:39` | `named_request` `client.py:106` | `POST /library/named/delete` | `library/routes.py:59`（`:76`） | `managed_delete.remove_file` `:106` |
| `library_find_calibration` | `src/astrophoto/mcp/operations/library/calibration.py:21` | `LibraryClient.call` `client.py:102` | `GET /catalog/calibration_master` | `catalog/routes.py:12`（`:115`） | `catalog/service.list_resources` `catalog/service.py:20` |
| `library_find_import_calibration` | `src/astrophoto/mcp/operations/library/calibration.py:53` | `LibraryClient.page` `client.py:110` | `POST /catalog/calibration-candidates` | `catalog/routes.py:16`（`:106`） | `catalog/service.import_calibration_candidates` `catalog/service.py:25` |
| `library_bind_calibration` | `src/astrophoto/mcp/operations/library/calibration.py:166` | `LibraryClient.call` `client.py:102` | `POST /catalog/calibration-bindings/named` | `catalog/routes.py:53`（`:108`） | `catalog/service.named_binding` `catalog/service.py:220` |
| `library_unbind_calibration` | `src/astrophoto/mcp/operations/library/calibration.py:82` | `LibraryClient.call` `client.py:102` | `POST /catalog/calibration-bindings/batch` | `catalog/routes.py:58`（`:109`） | `catalog/service.batch_bindings` `catalog/service.py:228` |
| `library_batch_calibration` | `src/astrophoto/mcp/operations/library/calibration.py:82` | `LibraryClient.call` `client.py:102` | `POST /catalog/calibration-bindings/batch` | `catalog/routes.py:58`（`:109`） | `catalog/service.batch_bindings` `catalog/service.py:228` |

### 1.3 projects 域（10 个工具）

| 工具名 | MCP 实现函数 | MCP api 客户端 | HTTP | 后端 routes 处理函数 | 领域服务函数 |
|---|---|---|---|---|---|
| `project_list` | `src/astrophoto/mcp/operations/projects/tree.py:115` | `LibraryClient.page` `client.py:110` | `GET /catalog/projects` | `src/astrophoto/assets/projects/routes.py:9`（`:56`） | `service.read_projects` `src/astrophoto/assets/projects/service.py:23` |
| `project_get` | `src/astrophoto/mcp/operations/projects/tree.py:129` | `LibraryClient.call` `client.py:102` | `GET /catalog/projects`（含 `view=children/descendants`） | `projects/routes.py:9`（`:56`） | `read_projects` `service.py:23` |
| `project_create` | `src/astrophoto/mcp/operations/projects/tree.py:146` | `client.py:102` | `POST /catalog/projects` | `projects/routes.py:17`（`:58`） | `service.save_project` `service.py:92` |
| `project_update` | `src/astrophoto/mcp/operations/projects/tree.py:159` | `LibraryClient.update` `client.py:117` | `PATCH /catalog/projects/{id}` | `projects/routes.py:21`（`:62`） | `save_project`（带 `project_id`）`service.py:92` |
| `project_delete` | `src/astrophoto/mcp/operations/projects/deletion.py:63` | `client.py:102`（DELETE） | `DELETE /catalog/projects/{id}` | `projects/routes.py:25`（`:64`） | `service.remove` `service.py:248` |
| `project_create_folders` | `src/astrophoto/mcp/operations/projects/tree.py:179` | `client.py:102` | `POST /catalog/projects/{id}/folders` | `projects/routes.py:29`（`:66`） | `service.add_folders` `service.py:169` |
| `project_add_assets` | `src/astrophoto/mcp/operations/projects/references.py:13` | `client.py:102` | `POST /catalog/projects/{id}/references` | `projects/routes.py:33`（`:70`） | `service.add_references` `service.py:194` |
| `project_update_node` | `src/astrophoto/mcp/operations/projects/tree.py:195` | `LibraryClient.update` `client.py:117` | `PATCH /catalog/projects/{id}/nodes/{node_id}` | `projects/routes.py:41`（`:72`） | `service.save_node` `service.py:128` |
| `project_remove_node` | `src/astrophoto/mcp/operations/projects/deletion.py:69` | `client.py:102`（DELETE） | `DELETE /catalog/projects/{id}/nodes/{node_id}` | `projects/routes.py:45`（`:74`） | `service.remove` `service.py:248` |
| `project_impact` | `src/astrophoto/mcp/operations/projects/deletion.py:40` + `impact` `:12` | `client.py:102` | `GET /catalog/projects/{id}`（`view=impact`） | `projects/routes.py:13`（`:60`） | `service.read_project` `service.py:34` |

补充事实：`project_*` 工具先按名字解析 ID（`tree.project_record` `tree.py:16`、`node_record` `tree.py:26`），所以多数工具实际是 **2 次 HTTP**（先 `GET /catalog/projects?name=...`），例如 `project_update` `tree.py:159-161`、`project_add_assets` `references.py:15-17`。

### 1.4 canvas / node / workflow 域（23 个工具，全部依赖浏览器或宿主队列）

| 工具名 | MCP 实现函数 | MCP api 客户端 | HTTP | 后端 routes 处理函数 | 下游 |
|---|---|---|---|---|---|
| `canvas_list_sessions` | `src/astrophoto/mcp/tools/canvas.py:71` | `CanvasClient.online_targets` `src/astrophoto/mcp/api/canvas.py:96` | `GET /canvas/sessions` | `src/astrophoto/workflow/canvas/routes.py:175` `agent()`（注册 `:261`） | `CanvasBroker.bridge.pages`（`src/astrophoto/host/canvas_bridge.py`） |
| `canvas_get` | `tools/canvas.py:76` | `CanvasClient.dispatch` `api/canvas.py:47` | `POST /canvas/commands` | `canvas/routes.py:175`（`:262`） | `CanvasBroker.dispatch` `src/astrophoto/workflow/canvas/service.py:30` |
| `canvas_find_nodes` | `tools/canvas.py:83` | `api/canvas.py:47` | `POST /canvas/commands` | 同上 | `service.py:30` |
| `node_search` | `tools/canvas.py:95` | `CanvasClient.search_nodes` `api/canvas.py:56` | `POST /canvas/commands` | 同上 | `service.py:30` + `NodeTuning` `src/astrophoto/workflow/preview/inspection.py:30` |
| `node_describe` | `tools/canvas.py:105` | `api/canvas.py:47` | `POST /canvas/commands` | 同上 | `service.py:30` |
| `canvas_apply` | `tools/canvas.py:110` | `api/canvas.py:47` | `POST /canvas/commands` | 同上 | `service.py:30` |
| `canvas_command_status` | `tools/canvas.py:125` | `CanvasClient.command_status` `api/canvas.py:78` | `GET /canvas/commands/{id}` | `canvas/routes.py:175`（`:263`） | `CanvasBroker.receipt` `service.py:71` |
| `canvas_list_subgraphs` | `tools/canvas.py:130` | `api/canvas.py:47` | `POST /canvas/commands` | `canvas/routes.py:175`（`:262`） | `service.py:30` |
| `canvas_open_subgraph` | `tools/canvas.py:135` | `api/canvas.py:47` | `POST /canvas/commands` | 同上 | `service.py:30` |
| `node_inspect` | `src/astrophoto/mcp/tools/node_tuning.py:15` | `api/canvas.py:47` | `POST /canvas/commands` | 同上 | `service.py:30` |
| `node_compare` | `src/astrophoto/mcp/tools/node_tuning.py:20` | `CanvasClient.compare` `api/canvas.py:136` | `POST /canvas/node/compare` | `canvas/routes.py:221-229`（注册 `:264`） | `NodeTuning.compare` `inspection.py:130` |
| `workflow_list` | `src/astrophoto/mcp/tools/workflow.py:16` | `WorkflowClient.action` `src/astrophoto/mcp/api/workflow.py:63` | `POST /canvas/commands` | `canvas/routes.py:175`（`:262`） | `service.py:30`（页面执行 `workflow_list`） |
| `workflow_get` | `tools/workflow.py:23` | `api/workflow.py:63` | `POST /canvas/commands` | 同上 | `service.py:30` |
| `workflow_new` | `tools/workflow.py:28` | `api/workflow.py:63` | `POST /canvas/commands` | 同上 | `service.py:30` |
| `workflow_open` | `tools/workflow.py:33` | `api/workflow.py:63` | `POST /canvas/commands` | 同上 | `service.py:30` |
| `workflow_save` | `tools/workflow.py:38` | `api/workflow.py:63` | `POST /canvas/commands` | 同上 | `service.py:30` |
| `workflow_rename` | `tools/workflow.py:45` | `api/workflow.py:63` | `POST /canvas/commands` | 同上 | `service.py:30` |
| `workflow_delete` | `tools/workflow.py:52` | `api/workflow.py:63` | `POST /canvas/commands` | 同上 | `service.py:30` |
| `workflow_import` | `tools/workflow.py:59` | `api/workflow.py:63` | `POST /canvas/commands` | 同上 | `service.py:30` |
| `workflow_run` | `tools/workflow.py:65` | `WorkflowClient.run` `api/workflow.py:70` | `POST /canvas/commands` | 同上 | `service.py:30`（页面提交 prompt） |
| `workflow_status` | `tools/workflow.py:70` | `WorkflowClient.status` `api/workflow.py:76` | `GET /workflow/status` | `src/astrophoto/workflow/execution/routes.py:38` `_handle`（注册 `:92`） | `WorkflowExecution.status` `src/astrophoto/workflow/execution/service.py:55`（`HostQueue`） |
| `workflow_cancel` | `tools/workflow.py:75` | `api/workflow.py:98` | `POST /workflow/jobs/{id}/cancel` | `execution/routes.py:38`（`:93`） | `WorkflowExecution.cancel` `service.py:79` |
| `artifact_get` | `tools/workflow.py:80` | `api/workflow.py:108` | `GET /workflow/artifacts/{id}` | `execution/routes.py:38`（`:94`） | `WorkflowExecution.artifact` `service.py:98` |

### 1.5 发现工具（4 个，进程内）

| 工具名 | 实现函数 | 后端调用 |
|---|---|---|
| `list_tool_categories` | `src/astrophoto/mcp/discovery.py:69` | 无 |
| `usage_guide` | `src/astrophoto/mcp/discovery.py:77` | 无 |
| `list_category_tools` | `src/astrophoto/mcp/discovery.py:83` | 无 |
| `call_tool` | `src/astrophoto/mcp/discovery.py:90` | 转调本地工具，仍是上述 59 个之一 |

---

## 2. 重复实现清单

### 2.1 参数模型重复（MCP 独立重声明后端的输入契约）

| 模型 | MCP 定义 | 后端定义 | 字段数 | 重复度 | 差异（真实风险） |
|---|---|---|---|---|---|
| `TechnicalFields` | `src/astrophoto/mcp/api/equipment/models.py:13-31` | `CreateDevice` 技术字段段 `src/astrophoto/equipment/devices/schemas.py:25-40` | MCP 16 / 后端 16 | **16/16 同名 = 100%** | 【事实】MCP 用裸 `float/int/str`（`:16-31`），后端用 `Positive=FiniteFloat(gt=0)`、`PositiveInt`、`DeviceText(max_length=120)`（`devices/schemas.py:15-17`）。MCP 侧 `pixel_size_um=-1` 能通过工具签名，必然在后端 422 失败 |
| `CaptureFilters`+`CaptureParameters` | `src/astrophoto/mcp/tools/schemas/library.py:28-38` | `CaptureFields` `src/astrophoto/assets/catalog/schemas.py:116-123` | 7 / 7 | **7/7 = 100%** | 【事实】MCP 把 `temperature_c` 拆到子类（`library.py:37-38`），后端平铺；`binning` MCP 为 `min_length=1,max_length=256`（`library.py:16,33`），后端为 `Text`（`src/astrophoto/api/contract.py:69`） |
| `EquipmentBinding` | `src/astrophoto/mcp/tools/schemas/library.py:41-45` | `OpticalSelection` `catalog/schemas.py:126-131` | 4 / 5 | **4/5 = 80%**（后端多 `equipment_train_id`、`filter_id`） | 【事实】MCP 只发名字字段（`src/astrophoto/mcp/operations/library/payloads.py:6-12`），后端接受名字或 ID 双通道 |
| 资产列表过滤 | `library_list` 参数表 `src/astrophoto/mcp/tools/library/assets.py:17-24`（14 项） | `CatalogQuery` `catalog/schemas.py:49-77`（27 项） | 14 / 27 | **语义覆盖 14/27，且需要改名映射** | 【事实】映射发生在 `src/astrophoto/mcp/operations/library/assets.py:44-51`：`query→q`、`equipment_group→equipment`、`filter_name→filter`、`sort_by→sort`。后端还有 13 个 MCP 不可达字段（`collection`、`expected_collection_id`、`camera_id`、`exact_name`…），说明两侧契约已不对称 |
| 导入配置 | 手工拼 dict `src/astrophoto/mcp/operations/library/imports.py:20-30` | 判别联合 `SubframeSource`/`ImageImport`/`OrdinaryMasterImport`/`CalibrationImport` `src/astrophoto/assets/imports/schemas.py:24-76` | - | 规则重复 | 【事实】“`master_frame` 映射成 `kind=image_result` + `asset_type=master_frame`” 这条规则在 MCP 侧写了一次（`operations/library/imports.py:24-25`、`src/astrophoto/mcp/protocol/payloads.py:18-19`），在后端联合里又写了一次（`imports/schemas.py:53-72`） |
| 项目输入 | `CreateProject(name,notes)`/`UpdateProject(name,notes)` `src/astrophoto/mcp/tools/projects.py:30,35` | `CreateProject`/`UpdateProject` `src/astrophoto/assets/projects/schemas.py:80-88` | 2 / 2（创建）、2 / 3（更新） | 创建 100%；更新缺 `revision` | 【事实】MCP 不传 `revision`，改用 `LibraryClient.update` 补 `revision`（`src/astrophoto/mcp/api/http.py:192-196`），即先 GET 再 PATCH —— 这是重复的乐观并发实现 |
| 项目引用输入 | `ProjectAssetInput(name, alias)` `src/astrophoto/mcp/tools/schemas/projects.py:6-11` | `AssetReference(kind, resource_id, resource_name, name)` `projects/schemas.py:125-129` | 2 / 4 | **2/4 = 50%** | 【事实】MCP 只发名字，后端支持 ID 与名字（`projects/schemas.py:125-129`） |
| 分页 | `Limit`、`continue_with` `src/astrophoto/mcp/tools/schemas/shared.py:10` | `PageLimit` `src/astrophoto/assets/pagination.py:15` + `after` | 2 / 2 | 100%（语义） | 【事实】MCP 把后端 `after` 游标换成自己的短期句柄（`src/astrophoto/mcp/protocol/pagination.py:21-56`），于是同一页码语义存在两套实现 |
| 出参 DTO | `EquipmentRecord`/`EquipmentDetail`/`TrainRecord`/`Impact`/`Page` `src/astrophoto/mcp/api/equipment/models.py:37-124`；`ImportStatus` `src/astrophoto/mcp/api/library/models.py:52-69` | `DeviceRecord`/`DeviceDetail`/`TrainDetail` `src/astrophoto/equipment/devices/schemas.py`、`src/astrophoto/equipment/trains/schemas.py`；`ImportStatus` `src/astrophoto/assets/imports/schemas.py:212-219` | — | 结构重复 | 【事实】后端已有 `response_model` 校验（如 `devices/routes.py:36-42`），MCP 再 `model_validate` 一次（`src/astrophoto/mcp/api/equipment/client.py:61-69`、`src/astrophoto/mcp/api/library/client.py:82-90`） |

### 2.2 校验重复（同一约束在两侧各写一次）

| 约束 | MCP 侧 | 后端侧 |
|---|---|---|
| 名称长度 | `Name = min_length=1,max_length=120` `src/astrophoto/mcp/tools/schemas/shared.py:8` | `src/astrophoto/assets/catalog/schemas.py:22`、`src/astrophoto/assets/projects/schemas.py:16`、`src/astrophoto/equipment/schemas.py:30` |
| 备注 | `Notes = 1..4000` `shared.py:9` | `src/astrophoto/assets/projects/schemas.py:17`、`src/astrophoto/assets/library/schemas.py:26` |
| 逻辑路径 | `LogicalPath = pattern ^/` `shared.py:11` | `src/astrophoto/assets/projects/schemas.py:19` |
| 排序枚举 | `DatedSort` `shared.py:7` | `SortOrder` `src/astrophoto/equipment/schemas.py:12` |
| 未知字段白名单 | `UnknownField` 枚举 13 项 `src/astrophoto/mcp/tools/schemas/library.py:19-20` | `allowed` 集合 13 项 `src/astrophoto/assets/catalog/schemas.py:79-84` |
| 分页上限 | `Limit = 1..100` `shared.py:10` | `PageLimit = 1..100` `src/astrophoto/assets/pagination.py:15` |
| UUID 规范形 | `canonical_id()` `src/astrophoto/mcp/api/errors.py:9-16` | 正则 `CanonicalId` `src/astrophoto/api/contract.py:33-36` |
| 名字身份归一 | `key()`（NFC + casefold）`src/astrophoto/mcp/protocol/naming.py:6-7` | `name_key()` `src/astrophoto/assets/catalog/rules.py:49`、`src/astrophoto/equipment/rules.py:8` |
| 逻辑路径归一 | `logical_path()` `src/astrophoto/mcp/api/projects/views.py:43-46` | `segments()` `src/astrophoto/assets/projects/tree.py:18` |
| 重复项/空名拒绝 | `calibration.py:85-89`、`assets.py:38-39` | 后端无等价前置检查，靠 `INVALID_REQUEST`（`src/astrophoto/api/contract.py:124-148`） |

### 2.3 数据转换 / 投影重复

【事实】后端已有出参模型与 `RouteSpec.serialize`（`src/astrophoto/api/contract.py:161-163`，`by_alias=True, exclude_unset=True`），MCP 又整体重建了一份面向模型的投影：

| 后端出参 | MCP 投影 | 重复内容 |
|---|---|---|
| `DeviceDetail`/`TrainDetail`（`devices/schemas.py`、`trains/schemas.py`） | `device_view`/`train_view`/`page_view` `src/astrophoto/mcp/api/equipment/views.py:6-24` | 字段挑选、`usage_summary→equipment_groups` 改名、`summary.accessories→accessory` 折叠（`:11-20`） |
| `CatalogResource`（`catalog/schemas.py`） | `view()`/`public()` `src/astrophoto/mcp/api/library/views.py:56-127` | 60+ 行逐字段校验 + 重命名（`reference→id`、`count→subframe_count`、`workspace_id→workspace`、`equipment_snapshot` 裁剪掉 filter 组件 `:124-133`） |
| `Comparisons` | `comparison_view()` `library/views.py:130-151` | 把 `{status,actual,expected}` 重排为 `{status,collection,master}` |
| `ProjectView`/`ProjectNode` | `project_view`/`node_view` `src/astrophoto/mcp/api/projects/views.py:18-54` | 字段挑选 + `path` 拼接 + `valid_segment` 路径校验（`:22-24`） |

【事实】反向也有重复：MCP 生成 `has_more`/`returned` 并丢弃后端游标（`src/astrophoto/mcp/protocol/pagination.py:41-47`），后端 `page()` 自己的游标语义（`src/astrophoto/assets/pagination.py`）仍在生效。

### 2.4 错误码映射链（7 层）

【事实】一次领域失败到 MCP 工具错误要穿过：

1. 领域层抛 `StorageError(code)`：`src/astrophoto/assets/library/resolution.py:21`（`LIBRARY_RECORD_NOT_FOUND`）。
2. code → HTTP status：`src/astrophoto/api/errors.py:10` + `src/astrophoto/core/error_catalog.py:133`（54 个具名码 + 缺省 422）。
3. 响应封装：body `{"error":{code,message,details,stage,reason_code},"request_id"}` + 头 `X-Request-ID`（`src/astrophoto/api/errors.py:11-17`）；native 路由额外发 `X-AstroPhoto-Error-Code/Failure-Stage/Failure-Reason`（`src/astrophoto/api/dispatch.py:213-217`）。
4. MCP 重新拼装：`error_details` `src/astrophoto/mcp/api/errors.py:73-88`、`error_evidence` `:90-102`、`error_request_id` `:104-115`（同时读 body 与 header，两套来源）。
5. 转成 `HostResponseError` 并**把 code 拼进 message 字符串**：`http_error` `src/astrophoto/mcp/api/errors.py:117-129`。
6. 域特定重映射：`equipment_error_code`（`VALIDATION_FAILED→NAME_ALREADY_EXISTS/INVALID_ARGUMENT…`）`src/astrophoto/mcp/api/equipment/client.py:14-28`；`catalog_error`（含 `IMPORT_SCHEDULING_FAILED`、`LIBRARY_RECORD_REFERENCED` 等）`src/astrophoto/mcp/api/library/errors.py:9-50`。
7. 丢弃类型、按字符串前缀判定重试安全性：`write_result_unconfirmed` `src/astrophoto/mcp/api/errors.py:66-70` 用 `str.startswith("NETWORK_ERROR:","TIMEOUT:","INVALID_RESPONSE:")`。

【推断】第 5、7 层是关键脆弱点：错误码不再是结构化字段而是 message 前缀，任何文案调整都会静默改变"写操作是否可重试"的判定，直接影响删除/导入的幂等语义。

【事实】此外还有两套确认令牌：
- 后端影响令牌：`DeletionImpact.token`（`src/astrophoto/equipment/schemas.py:71-74`）、`binding_token`（`src/astrophoto/assets/catalog/service.py:179-201`）。
- MCP 自己再发一套短期确认码：`preview`/`confirm` `src/astrophoto/mcp/protocol/confirmations.py:11-36`，存在 FastMCP 会话状态里（`src/astrophoto/mcp/protocol/session.py`）。
同一个"先看影响再确认"的业务规则因此实现了两遍（例如 `src/astrophoto/mcp/operations/equipment/deletion.py:14-47` vs `devices/service.py:37-53`）。

---

## 3. 直连可行性分级表

### 3.1 直连必须解决的六个问题（共性）

| 问题 | 现状实现（HTTP 路径内） | 直连时需要的动作 |
|---|---|---|
| 存储租约 | `storage_scope()` `src/astrophoto/api/dispatch.py:369-383` → `StorageLifecycle.storage_request()` `src/astrophoto/storage/lifecycle.py:320-334`（重置会等 `_requests` 归零） | 必须在 worker 线程内 `with storage_request()`，且覆盖整个同步调用 |
| 库就绪 | `service is None → StorageError(runtime.storage_error)` `dispatch.py:379-381` | 复用同一判定；等价实现已存在 `src/astrophoto/host/mcp_runtime.py:95-98` |
| 实例绑定 | `check_instance()` 比对 `service.workspaces.instance_id` `dispatch.py:363-367`；MCP 侧 `target_binding` 靠 HTTP 探测 `src/astrophoto/mcp/api/status.py:103-106` | 直接读 `runtime.storage.workspaces.instance_id`；不再需要 `GET /status` 往返 |
| 请求校验 | `RouteSpec.parse` `src/astrophoto/api/contract.py:150-157`（`extra="forbid"`、`strict=True`） | `RouteSpec` 是纯 dataclass，可直接在进程内复用同一套模型 |
| 错误归一 | `respond()` + `except OperationalError/OSError` `dispatch.py:307-345, 462-490`（ENOSPC→`INSUFFICIENT_DISK_SPACE`、EACCES→`STORAGE_PATH_UNWRITABLE`、sqlite busy→`STORAGE_BUSY`、filelock `Timeout`→`STORAGE_BUSY`） | **必须复用**，否则直连会丢掉这层归一并让 OSError 直接冒泡成 ToolError |
| 异步/线程 | `asyncio.to_thread(dispatch_json, ...)` `dispatch.py:461` | 服务函数全同步（例如 `catalog/service.py:20-22`），仍需 `to_thread`；DB 侧安全：`NullPool` + `check_same_thread=False` + 每调用一个 session（`src/astrophoto/database/manager.py:82-85,114,208-214`） |

【事实】业务服务本身**不持有跨调用事务**：每个函数自己开 `runtime.db.session(transaction=...)`（`src/astrophoto/assets/catalog/service.py:20`、`src/astrophoto/assets/library/service.py:64`、`src/astrophoto/assets/projects/service.py:24`、`src/astrophoto/equipment/devices/service.py:22`）。因此直连不需要"跨层事务移交"。

### 3.2 逐工具分级

| 工具（或工具组） | 涉及服务 | 难度 | 理由（含证据） |
|---|---|---|---|
| `equipment_list`/`equipment_get`/`equipment_group_list`/`equipment_group_get` | `EquipmentService.list_equipment` `devices/service.py:22`、`resolve_name` `:62`、`OpticalTrainService.list_trains` `trains/service.py:14`、`resolve_name` `:53` | **低** | 纯 DB 读，无文件 I/O、无后台任务；`equipment_get` 已有可复制的直连样板（`src/astrophoto/host/mcp_runtime.py:92-110`） |
| `equipment_create`/`equipment_group_create` | `create_equipment` `devices/service.py:31`、`create_train` `trains/service.py:23` | **低** | 单事务写；需保留 `check_instance` 语义以免写错实例 |
| `equipment_delete`/`equipment_group_delete`/`*_deletion_impact` | `delete_equipment` `devices/service.py:37`、`deletion_impact` `:49`、`trains/service.py:33,40` | **中** | 令牌 + 双确认 + "删除未确认"判定(`src/astrophoto/mcp/operations/equipment/deletion.py:27-49`)。直连后 `write_result_unconfirmed` 失去 HTTP 5xx 信号（`src/astrophoto/mcp/api/errors.py:66-70`），需要显式异常分类 |
| `library_list`/`library_get`/`library_find_calibration` | `PhotographyLibrary.list_assets` `library/service.py:63`、`resolution.resolve` `resolution.py:13`、`catalog/service.list_resources` `catalog/service.py:20` | **中** | 服务内部有真实文件系统检查（`_check_availability` `library/service.py:37-61` 做 `source_stat`、workspace 解析）。仍是同步纯调用，只是耗时需留在 worker 线程 |
| `library_update`/`project_*`（10 个） | `named.update` `named.py:75`、`projects/service.py:23-260` | **中** | 纯 DB 事务，但 `project_update`/`project_update_node` 的乐观并发靠 HTTP 侧 `LibraryClient.update` 补 `revision`（`http.py:192-196`）；直连需保留"先读 revision 再写"的等价序列 |
| `library_list_subframes`/`library_inspect_folder` | `named.subframes` `named.py:62`、`imports/service.inspect_folder` `imports/service.py:242` | **中** | `inspect_folder` 走宿主文件系统遍历（`:207-241`），IO 密集但同步 |
| `library_find_import_calibration`/`library_bind_calibration`/`library_unbind_calibration`/`library_batch_calibration` | `catalog/service.py:25,220,228` | **中** | 逐项错误数组 + 预览/提交两阶段 + 每次绑定的确认令牌（`calibration.py:82-118`）。逻辑本身进程内可做，但"部分失败"语义必须逐项保留 |
| `library_import`/`library_add_subframes`/`library_import_status` | `imports/service.py:73,85,95` | **高** | 1 202 受理语义与 `operation_id`(`imports/routes.py:61-64`);2 MCP 侧短任务号→实例的独立 sqlite 索引(`src/astrophoto/mcp/runtime/task_origins.py:15-40`),当前是为了"跨实例定位任务"才存在;3 状态回执由 `catalog_status` 组合 `operations.status`(`imports/routes.py:38-40`);④ 直连后 `ImportOutcomeUnknown`（`src/astrophoto/mcp/api/errors.py:60-64`）的判定依据消失 |
| `library_remove`/`library_remove_subframe` | `managed_delete.remove_collection/remove_file` `managed_delete.py:56,106` | **高** | 删除会脱离 DB 事务做文件删除并记录"未确认"状态(`managed_delete.py:141-184`),HTTP 侧靠 5xx 表达“可能已生效”（`errors.py:66-70`）。直连必须重建这套不确定性契约 |
| 23 个 canvas/node/workflow 工具 | `CanvasBroker.dispatch` `workflow/canvas/service.py:30`、`WorkflowExecution` `workflow/execution/service.py:55-98` | **不可行（必须保留 HTTP）** | 需要浏览器 WebSocket 页面回包（`src/astrophoto/workflow/canvas/routes.py:72-110` 的 socket 通道）与宿主 `/prompt`、`/history` 队列；MCP 侧不存在这些连接的所有权 |

---

## 4. HTTP 层增值分析

| 模块 | 提供的能力 | 直连能否复用 | 是否必须保留为独立边界 |
|---|---|---|---|
| `src/astrophoto/api/security.py` | `direct_local_request`（loopback + Host/Origin/Sec-Fetch-Site 校验，`:27-41`）、`authorize_storage_operation` `:44-49`、`authorize_equipment_request` `:52-58`、`authorize_storage_open` `:63-67`、`authorize_library`（区分 agent/浏览器）`:69-84`、`REQUEST_POLICIES` `:89-97` | 进程内调用**不需要**这些；它们保护的是外部发起者 | 【事实】必须保留：MCP 私有镜像路由靠 `_private_allowed` 复用同一套判定（`src/astrophoto/api/routes.py:124-131`），浏览器 UI 也靠它。删掉等于放开本地无鉴权写操作 |
| `src/astrophoto/api/contract.py` | 输入模型基类（`extra="forbid", strict=True` `:16-27`）、`CanonicalId` `:33-36`、`RouteSpec` 声明 `:90-121`、`parse()` `:150-157`、`serialize()` `:159-163` | **可完全复用**：`RouteSpec` 是普通 dataclass，验证/序列化不依赖 aiohttp | 【建议】保留并作为直连调用的唯一入口定义，避免再造一套入参模型 |
| `src/astrophoto/api/dispatch.py` | 租约 `:369-383`、实例绑定 `:363-367`、体积限制 `_read_json_bytes` `:267-283`、JSON 解析 `:285-302`、响应封装 `:349-361`、错误归一 `:307-345, 462-490`、访问日志与相关性 `observe` `:127-201`、错误证据头 `:213-217`、原生路由包装 `native_handler` `:220-264` | **部分可复用**：租约/识错/序列化可复用；HTTP 相关（body 读取、状态码、header、耗时日志）不适用 | 【事实】必须保留：体积限制（`json_limit` 默认 64KiB `contract.py:105`、导入 512KiB `imports/routes.py:50`）、请求日志（`http.request` 事件）、aiohttp 状态码都在这里 |
| `src/astrophoto/api/errors.py` | `storage_error_response`：code→status + 统一错误信封 + `X-Request-ID`（`:8-18`） | 信封本身是 HTTP 专属；code→status 表（`src/astrophoto/core/error_catalog.py`）与阶段/原因归一可复用 | 【事实】必须保留：MCP 全部错误解析依赖该信封（`src/astrophoto/mcp/api/errors.py:73-115`） |
| `src/astrophoto/api/routes.py` | 路由登记 `route_specs` `:43-82`、重复注册保护 `:85-121`、**实例镜像路由**（同一业务路由再挂到 `/astrophoto-instance/{uuid}/...`）`:92-98`、私有校验 `:124-131`、拒绝限流 `:133-151` | 不适用（纯注册） | 【事实】镜像路由是 MCP 与业务 HTTP 之间的"隧道";若业务工具改为直连,镜像路由仍需保留给 MCP 的其余 HTTP 需求(canvas、workflow、status),但业务 36 条镜像路由可删 |

【事实】HTTP 层对 MCP **没有提供授权价值**：MCP 持有的 `X-AstroPhoto-Agent: 1` 与 `X-AstroPhoto-Runtime-ID`（`src/astrophoto/mcp/api/http.py:121-124`）正是私有路由放行的凭据（`src/astrophoto/api/routes.py:124-131`），即 MCP 自己给自己发通行证。它提供的是:随机路由前缀带来的不可猜测性 + 与浏览器共用的一套部署边界校验 + 请求日志。

【推断】把 36 条业务 self-call 改为进程内调用后，`api/routes.py` 的镜像路由数量可从 ~90 条降到 ~25 条（canvas/workflow/status/mcp 相关），私有前缀机制本身保留。

---

## 5. 结论与推荐

### 5.1 应改为进程内调用（36 个业务工具）

【建议】按难度分批：

1. **第一批（低）**：equipment 的 4 个读取 + 2 个创建（6 个）。已有 `equipment_lookup` 样板（`src/astrophoto/host/mcp_runtime.py:92-110`）可直接推广。
2. **第二批（中）**：library 读取 3 个、subframes 2 个、projects 10 个、calibration 4 个、equipment 删除 4 个。
3. **第三批（高，谨慎）**：imports 3 个、library 删除 2 个。这两组依赖 HTTP 状态码表达"受理/未确认"，直连前必须先有结构化的写入结果类型。

【建议】统一由一个新调用器承担 3.1 的六件事，形态是"用 `RouteSpec` 描述 + 在 worker 线程持租约执行 + 抛 `StorageError`"，而不是直接 import 服务函数：

- 起点：`spec.action(service, call)`（`src/astrophoto/api/dispatch.py:419`）这一行就是全部业务语义；
- 复用 `RouteSpec.parse`/`serialize`（`contract.py:150-157`、`:159-163`）保证参数与出参契约不变；
- 复用 `_evidence_for`（`dispatch.py:80-96`）与 `exception→StorageError` 归一（`:462-490`）。

【推断】按此路径改造后，每次业务工具调用的 HTTP 往返从 2 次降为 0 次，`target_binding`（`src/astrophoto/mcp/api/status.py:103`）在进程内退化为一次属性读取。

### 5.2 必须保留 HTTP

| 场景 | 证据 | 根因 |
|---|---|---|
| canvas / node / workflow（23 个工具） | `src/astrophoto/workflow/canvas/routes.py:72-110`（WebSocket 页面桥）、`:175-178`（agent 通道）、`src/astrophoto/workflow/execution/service.py:55-98` | 需要浏览器页面与宿主队列，MCP 侧没有这些连接的所有权 |
| `/status` | `src/astrophoto/system/routes.py:69`、`src/astrophoto/mcp/api/status.py:87-105` | 探测的是宿主进程状态（`src/astrophoto/system/status.py:11-21` 的能力矩阵），不是业务数据 |
| `/storage/*`、`/diagnostics/*` | `src/astrophoto/storage/routes.py:120-151`(多为 `requires_storage=False` + 浏览器专用) | 由浏览器 UI 发起；`authorize_storage_open` 显式排除 agent（`security.py:63-67`） |
| `/mcp`、`/mcp/retry` | `src/astrophoto/host/mcp_runtime.py:264-283` | 是 MCP 监听器自身的生命周期控制面 |
| 跨实例访问 | 私有镜像路由 `src/astrophoto/api/routes.py:92-98`；`INSTANCE_HEADER`/`expected_instance` `src/astrophoto/mcp/api/http.py:126-134` | MCP 可被同一台机器上的其他实例/其他客户端请求;跨实例只能走 HTTP |

### 5.3 建议删除或合并的重复（供后续决策）

【建议】

1. `TechnicalFields` 已在 MCP 侧独立声明（`src/astrophoto/mcp/api/equipment/models.py:13-31`），而后端 `CreateDevice`/`PatchDevice` 是权威（`devices/schemas.py:20-56`）。二者同名不同约束，应删 MCP 版本或改为从后端导入。
2. `capture`/`equipment` 输入模型（`mcp/tools/schemas/library.py:28-45`）与 `CaptureFields`/`OpticalSelection`（`catalog/schemas.py:116-131`）应合流。
3. 出参投影 `mcp/api/library/views.py`（151 行）、`mcp/api/projects/views.py`（54 行）、`mcp/api/equipment/views.py`（24 行）重复了后端 `OutputModel` 的职责；直连后可只保留"面向模型的字段裁剪"一次。
4. 双确认令牌（`src/astrophoto/mcp/protocol/confirmations.py:11-36` vs `src/astrophoto/assets/catalog/service.py:179-201`、`equipment/schemas.py:71-74`）语义重叠，两者差异需先明确归属再合并。
5. 错误码应回到结构化对象：`write_result_unconfirmed`（`errors.py:66-70`）依赖 message 前缀判定重试安全，是实现层最容易被“文案修改”破坏的契约。

### 5.4 未验证范围（诚实标注）

【事实】本报告未运行任何测试或真实宿主调用；"难度"分级基于代码静态阅读（调用链、同步性、外部依赖），未做性能或并发实测。canvas/workflow 的"必须保留 HTTP"结论基于 `CanvasBroker`/`HostQueue` 通过页面回包这一读码事实，未在真实浏览器会话中复现。
