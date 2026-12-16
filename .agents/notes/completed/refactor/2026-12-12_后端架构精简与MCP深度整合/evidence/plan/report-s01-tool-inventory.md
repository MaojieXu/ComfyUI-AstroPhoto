# S01 工具清单：59 个业务工具与元能力的权威基线

基线 `main @ ff95a297`，工作树除 `.agents/features` 外干净（`git status --porcelain` 仅显示 `.agents/features/**` 的删除/新增）。本轮为规划期只读探查：未修改 `src/tests/docs/scripts`，未运行 pytest/uv/pnpm/node/浏览器/宿主。所有计数由静态读取 `@server.tool` 与 `docs/api/inventory.json` 交叉核对，未执行注册代码。

**路径前缀约定**：文中 `…/v1/` 即 `astrophoto/v1/`（【事实】`src/astrophoto/mcp/api/http.py:18` `PREFIX = "astrophoto/v1/"`）。宿主内嵌 MCP 的实际请求还会被套上随机私有前缀（【事实】`src/astrophoto/mcp/api/http.py:101-102` `route()`、`:140`；`src/astrophoto/api/routes.py:92-98` 镜像注册；`src/astrophoto/host/bootstrap.py:33`）。为可读性下表只写公开路径。

---

## 1 覆盖清单

### 1.1 已读文件与用途

| 项 | 证据 path:line | 事实/推断 |
|---|---|---|
| 唯一 server 工厂、中间件与域注册顺序 | `src/astrophoto/mcp/server.py:42-87` | 【事实】`create_server` 装配 `HTTPSession`/`RunLog`/`CategoryDisclosure`/`register_discovery`，再按 `direct_url(url)` 分支注册 6 个域 |
| 业务工具仅在回环且路径为 `/` 时注册 | `src/astrophoto/mcp/server.py:65-73`、`src/astrophoto/mcp/config.py:28-29` | 【事实】`direct_url` 要求 `path == "/"` 且回环；否则 59 个业务工具全部不注册，只剩 4 个入口工具 |
| 入口工具与分类常量 | `src/astrophoto/mcp/discovery.py:10-21`、`:44-57`、`:60-64`、`:66-94` | 【事实】4 个入口工具；`CategoryDisclosure` 只放行 `ENTRY_POINTS` |
| 工具注册函数 | `src/astrophoto/mcp/tools/equipment.py:11`、`projects.py:13`、`library/__init__.py:12-17`、`canvas.py:68`、`workflow.py:14`、`node_tuning.py:13` | 【事实】`tools/__init__.py:1` 只有一行 docstring，无聚合注册 |
| 注解常量 | `src/astrophoto/mcp/protocol/annotations.py:6-11` | 【事实】`READ`/`WRITE`/`DELETE`/`DELETE_NON_IDEMPOTENT`/`WRITE_IDEMPOTENT`/`UNSET` |
| 实现层（operations） | `src/astrophoto/mcp/operations/{equipment,library,projects}/*.py` | 【事实】16 个文件 999 行，全部 async，出站走 `mcp/api/*` |
| 出站客户端 | `src/astrophoto/mcp/api/{http,equipment/client,library/client,projects/client,canvas,workflow,status}.py` | 【事实】`PublicHTTP`/`PublicAPI` 为 HTTP；`CanvasClient`/`WorkflowClient` 走 `/canvas/*` |
| 后端业务服务装配 | `src/astrophoto/app.py:32-40` | 【事实】`assets/library/equipment/optical_trains/imports/direct_imports` 六个服务对象挂在 `AstroPhotoRuntime` 上；`storage/runtime.py:96,103` 另有 `workspaces`、`operations` |
| 业务服务签名 | `src/astrophoto/equipment/devices/service.py:22,27,31,37,49,62`、`src/astrophoto/equipment/trains/service.py:14,19,23,33,40,53`、`src/astrophoto/assets/catalog/service.py:20,25,36,42,160,165,174,215,220,228,262,308`、`src/astrophoto/assets/projects/service.py:23,34,92,128,169,194,248`、`src/astrophoto/assets/library/named.py:62,70,75,90,94`、`src/astrophoto/assets/imports/service.py:73,81,95,242` | 【事实】全部为同步方法，自行 `with self.db.session(transaction=...)` 开事务 |
| 后端路由注册 | `src/astrophoto/equipment/devices/routes.py:33-43`、`trains/routes.py:33-43`、`assets/library/routes.py:63-91`、`assets/catalog/routes.py:93-119`、`assets/projects/routes.py:49-76`、`assets/imports/routes.py:44-66`、`workflow/canvas/routes.py:253-268`、`workflow/execution/routes.py:88-95` | 【事实】typed 路由走 `handler()`，canvas/workflow 为 `native=True` 走 `native_handler()` |
| 请求分派与租约 | `src/astrophoto/api/dispatch.py:304`（handler）、`:363-383`（`check_instance`/`storage_scope`）、`:434-490`（dispatch）、`:461`（`asyncio.to_thread`）、`:220-264`（native_handler） | 【事实】typed 请求在工作线程内持 `runtime.lifecycle.storage_request()` 租约执行，服务对象自行开事务 |
| 租约语义 | `src/astrophoto/storage/lifecycle.py:321-334` | 【事实】`storage_request()` 在 `phase == "ready"` 时 yield `AstroPhotoRuntime`，并计数以阻塞重置 |
| 现有进程内直连样板 | `src/astrophoto/host/mcp_runtime.py:92-110`、装配 `src/astrophoto/host/extension.py:87-93` | 【事实】`equipment_lookup(runtime)`：`asyncio.to_thread` + 线程内 `with runtime.lifecycle.storage_request()` + 实例比对 + `NameLookup` 校验 + `storage.equipment.resolve_name` |
| 会话/连接中间件 | `src/astrophoto/mcp/runtime/connections.py:14-88,90-100,103-117,120-141` | 【事实】`ConnectionRegistry`/`session_id(ctx)`/`ConnectionMiddleware`/`SessionObserver` |
| 状态探针 | `src/astrophoto/mcp/api/status.py:87-100`（`inspect_host`）、`:103-119`（`target_binding`）、`src/astrophoto/system/routes.py:67-72`（`GET /status`） | 【事实】无独立状态工具；`target_binding` 被 21 处 operations 调用 |
| 技能提供者 | `src/astrophoto/mcp/server.py:29,79-82`、`src/astrophoto/mcp/skills/astrophoto-management/SKILL.md` | 【事实】`SkillsDirectoryProvider` 只服务包内 skills 目录 |
| 工具级日志中间件 | `src/astrophoto/mcp/runtime/runlog.py:186-215` | 【事实】入口工具单独分支，其余工具记录 `outcome`/`ids` |
| 任务归属索引 | `src/astrophoto/mcp/runtime/task_origins.py:52-77` | 【事实】`TaskOrigins` 以 `inspect_host` 取 `data_home`+`storage_instance_id`，写 MCP 自有 `runtime/mcp/tasks.sqlite3` |
| 文档口径 | `docs/api/README.md:20-24`、`docs/api/inventory.json:17642-3857+` | 【事实】文档声明 63 = 59 分类工具 + 4 入口工具；inventory `mcp.local` 恰好 59 条 |

### 1.2 工具总数核对

| 口径 | 数量 | 证据 | 与「36 管理 + 9 画布 + 12 工作流 + 2 节点 = 59」 |
|---|---|---|---|
| `@server.tool` 出现在 `tools/**` | 59 | 【事实】逐文件计数：`equipment.py` 10、`projects.py` 10、`library/assets.py` 3、`library/subframes.py` 2、`library/imports.py` 3、`library/deletion.py` 3、`library/calibration.py` 5、`canvas.py` 9、`workflow.py` 12、`node_tuning.py` 2 | 完全对齐：管理 36 = equipment 10 + projects 10 + library 16 |
| 入口工具 | 4 | 【事实】`discovery.py:68,76,82,89` | 另列，不计入 59 |
| 注册总数 | 63 | 【事实】`docs/api/README.md:22` | 对齐 |
| `inventory.json` `mcp.local` | 59（canvas 9 / equipment 10 / library 16 / node 2 / projects 10 / workflow 12） | 【事实】`docs/api/inventory.json` `mcp.local` 各分类数组计数 | 完全对齐，无基线漂移 |
| 注解分布 | READ 30、WRITE 12、`WRITE_IDEMPOTENT` 5、`DELETE` 5、`WRITE_IDEMPOTENT+destructiveHint` 3、`DELETE_NON_IDEMPOTENT` 2、canvas_apply 显式三 hint 1、无注解 1（`canvas_open_subgraph`） | 【事实】`rg -n "annotations=" src/astrophoto/mcp/tools/` 汇总；`canvas.py:134` 为裸 `@server.tool` | 【推断】按 MCP 语义归类应为「只读 30 / 写 20 / 删 7 / 其它 2」，与管理 36+宿主 23 的划分不冲突，只是切分维度不同 |
| 强制 `ctx: Context` 的工具 | 23 | 【事实】equipment 6、projects 5、library 11、canvas 1（`canvas_apply`） | 【推断】这 23 个工具依赖 MCP 会话状态（分页句柄/确认句柄），直连后 MCP 侧状态必须保留，不得下移到宿主能力 |

【事实】基线无漂移，Step 00 无需修订 36/9/12/2 归属。`plan-01-delivery-steps.md:15` 的「管理类 36，宿主交互类 23，共 59」与实际注册一致。

### 1.3 分类常量与映射（`mcp/discovery.py`）

| 项 | 证据 path:line | 事实/推断 |
|---|---|---|
| `Category` 字面量 7 值 | `src/astrophoto/mcp/discovery.py:11` | 【事实】`equipment, library, projects, canvas, workflow, node, diagnostics` |
| `DESCRIPTIONS` 7 项 | `:12-20` | 【事实】含 `diagnostics` 描述 |
| `ENTRY_POINTS` | `:21` | 【事实】`usage_guide`/`list_tool_categories`/`list_category_tools`/`call_tool` |
| 前缀映射规则 | `:44-58` | 【事实】`equipment_`→equipment；`library_`→library；`project_`→projects；`canvas_*` 与 `node_search`/`node_describe`→canvas；`workflow_*` 与 `artifact_get`→workflow；其余 `node_*`→node；`diagnostics_*`→diagnostics；否则 `None` |
| **残留分类** | `:19`（描述）、`:55-56`（映射）、`:11`（`Category` 枚举） | 【事实】**`diagnostics` 没有任何工具**：`rg "@server.tool" src/astrophoto/mcp/tools/` 中无 `diagnostics_` 前缀工具。测试显式排除它：`tests/mcp/protocol/discovery/test_disclosure.py:28-29` `categories == set(DESCRIPTIONS) - {'diagnostics'}` |
| 分类实际可见 6 个 | 同上 | 【事实】equipment 10 / library 16 / projects 10 / canvas 9 / workflow 12 / node 2 |
| `category_for` 对入口工具返回 `None` | `:57` | 【事实】`call_tool` 校验 `category_for(name)` 为真，故入口工具不能经 `call_tool` 调用（`:91-93`） |
| `node_search`/`node_describe` 归 canvas 而非 node | `:49-50`、`:53-54` | 【事实】仅 `node_inspect`/`node_compare` 落 `node` 分类 |

---

## 2 业务链对照

图例：`UNSET` = 签名缺省哨兵（`protocol/annotations.py:11`），有效默认值在实现层 `page_arguments(...)` 中补齐，备注列给出；「ctx」= 必填 `Context`。所有路径省略 `astrophoto/v1/`。`target_binding` 指额外一次 `GET status`（`api/status.py:103-119`）用于就绪与实例绑定，凡标注即表示该工具首跳多一次请求。

### 2.1 equipment（10）

| 工具 | 注册 | 签名（有效默认） | annotations | 实现 | 出站 | 备注 |
|---|---|---|---|---|---|---|
| `equipment_list` | `tools/equipment.py:13` | `query=Query\|MISSING=UNSET`、`equipment_type: Kind\|None=UNSET`、`sort_by=Ordering\|UNSET`、`continue_with=None`、`limit: Limit=UNSET`、`*, ctx`（有效：`q=''`、`None`、`name_asc`、50，`operations/equipment/records.py:16-19`） | READ | `records.list_equipment` `records.py:14` | `target_binding` → `GET equipment?q&sort&limit[&type][&after]`（`api/equipment/client.py:73-83`；路由 `equipment/devices/routes.py:39`，dispatch `dispatch.py:461`） | 分页句柄 `save_page`（`records.py:26`） |
| `equipment_get` | `:22` | `name: Name` | READ | `records.get_equipment` `records.py:29` | **本地分支**：`local(target[1], name)`（`records.py:32-45`）→ `host/mcp_runtime.py:95-109`；未命中回落 `POST equipment/resolve`（`client.py:86-92`；路由 `devices/routes.py:36`） | 唯一已直连工具；无 `ctx`；仍先 `target_binding`（`records.py:31`） |
| `equipment_deletion_impact` | `:27` | `name`、`*, ctx` | READ | `deletion.deletion_impact` `operations/equipment/deletion.py:14` | `POST equipment/resolve` + `GET equipment/{id}/deletion-impact`（`:17-20`；路由 `devices/routes.py:36,37`） | 拿回 `token` 存入 `preview(ctx,'equipment-deletion',…)`（`:21-24`） |
| `equipment_create` | `:32` | `equipment_type: Kind`、`name`、`product_name: ProductName`、`notes: Notes=None`、`technical_fields: TechnicalFields\|None=None` | WRITE | `records.create_equipment` `records.py:50` | `POST equipment`（`records.py:51-53`；路由 `devices/routes.py:41`，201） | `technical_fields` 类型来自 `api/equipment/models.py`（`tools/schemas/equipment.py:7`） |
| `equipment_delete` | `:43` | `name`、`confirmation=None`、`confirmed=False`、`*, ctx` | DELETE_NON_IDEMPOTENT | `deletion.delete_confirmed` `deletion.py:27` | `DELETE equipment/{id}` body `{token}`（`:37`；路由 `devices/routes.py:42`，204） | 失败回读 `GET .../deletion-impact` 判「原件是否还在」（`:39-48` → `DELETION_UNCONFIRMED`） |
| `equipment_group_list` | `:50` | `query`、`sort_by`、`continue_with`、`limit`、`*, ctx` | READ | `groups.list_groups` `operations/equipment/groups.py:10` | `target_binding` → `GET optical-trains?q&sort&limit[&after]`（`:19-20`；路由 `equipment/trains/routes.py:39`） | |
| `equipment_group_get` | `:57` | `name` | READ | `groups.get_group` `groups.py:24` | `target_binding` → `POST optical-trains/resolve`（`client.py:86-92`；`trains/routes.py:36`） | 无本地分支 |
| `equipment_group_deletion_impact` | `:62` | `name`、`*, ctx` | READ | `deletion.deletion_impact(kind='train')` `deletion.py:14` | `POST optical-trains/resolve` + `GET optical-trains/{id}/deletion-impact`（`trains/routes.py:36,37`） | 与设备共用同一函数，`kind` 决定 base 路径（`deletion.py:16-19`） |
| `equipment_group_create` | `:67` | `name`、`notes=None`、`camera=None`、`primary_optics=None`、`accessory=None`、`filters=[]`、`other=[]` | WRITE | `groups.create_group` `groups.py:29` | `target_binding` → `POST optical-trains`（`:33-35`；`trains/routes.py:40`，201） | 字段改名 `camera→camera_name` 等在 `client.py:95-98` |
| `equipment_group_delete` | `:80` | `name`、`confirmation=None`、`confirmed=False`、`*, ctx` | DELETE_NON_IDEMPOTENT | `deletion.delete_confirmed(kind='train')` `deletion.py:27` | `DELETE optical-trains/{id}`（`trains/routes.py:42`，204） | 同上，含失败回读 |

【事实】equipment 域后端服务：`EquipmentService.list_equipment(*, kind=None,q='',after=None,limit=50,sort=None,exact_name=None)`（`equipment/devices/service.py:22`）、`get_equipment(id)` `:27`、`create_equipment(body: CreateDevice)` `:31`、`delete_equipment(id, token)` `:37`、`deletion_impact(id)` `:49`、`resolve_name(name)` `:62`；train 侧同名 `trains/service.py:14,19,23,33,40,53`。请求/响应模型：`NameLookup`/`DeleteConfirmation`/`DeletionImpact`（`equipment/schemas.py`，注册于 `devices/routes.py:36-42`）、`CreateDevice`/`DeviceQuery`/`DevicePage`/`DeviceDetail`（`equipment/devices/schemas.py`）。

### 2.2 library（16）

| 工具 | 注册 | 签名（有效默认） | annotations | 实现 | 出站 | 备注 |
|---|---|---|---|---|---|---|
| `library_list` | `tools/library/assets.py:16` | `query=''`、`asset_type`、`frame_type`、`master_type`、`calibration_state`、`equipment_group`、`filter_name`、`camera`、`capture`、`project_name`、`unknown: list[UnknownField] (≤13)`、`sort_by='name_asc'`、`limit=50`、`continue_with=None`、`*, ctx` | READ | `operations/library/assets.py:21` | `target_binding` → `GET catalog/assets?q&frame_type&master_type&calibration_state&equipment&filter&camera&sort&asset_type&project_name&unknown&…capture`（`assets.py:44-51`；路由 `assets/catalog/routes.py:115`） | 参数改名 `query→q`、`equipment_group→equipment`、`filter_name→filter` |
| `library_get` | `:48` | `name` | READ | `assets.get_asset` `:56` | `target_binding` → `POST library/resolve`（`assets.py:58`；路由 `assets/library/routes.py:78`→`resolution.resolve` `assets/library/resolution.py:13`） | 子帧集合额外校验 `calibration_masters`（`assets.py:61-74`） |
| `library_update` | `:57` | `name`、`new_name=UNSET`、`notes=UNSET`、`equipment=UNSET`、`frame_type=UNSET`、`calibration_state=UNSET`、`master_type=UNSET`、`capture=None` | WRITE | `assets.update_asset` `:78` | `POST library/named/update`（`:86`；路由 `library/routes.py:72`→`named.update` `named.py:75`） | 空 patch 直接 `INVALID_ARGUMENT`（`:84-85`） |
| `library_list_subframes` | `tools/library/subframes.py:13` | `collection_name`、`limit=50`、`continue_with=None`、`*, ctx` | READ | `operations/library/subframes.py:15` | `target_binding` → `POST library/named/subframes`（`:27`；路由 `library/routes.py:68`→`named.subframes` `named.py:62`） | 续页带 `expected_collection_id`（`subframes.py:25-26,33-35`） |
| `library_inspect_folder` | `:25` | `folder_path: Path`、`limit=100`、`continue_with=None`、`*, ctx` | READ | `subframes.inspect_folder` `:45` | `target_binding` → `POST catalog/source-folder`（`:52-53`；路由 `catalog/routes.py:99`→`catalog/service.inspect_folder` `catalog/service.py:308`） | |
| `library_import` | `tools/library/imports.py:12` | `asset_type: AssetType`、`name`、`source_paths: Sources (1..1000)`、`notes=None`、`equipment=None`、`frame_type=None`、`calibration_state=None`、`master_type=None`、`capture=None`、`project_name=None`、`project_folder: LogicalPath='/'` | WRITE | `imports.import_asset` `operations/library/imports.py:16` | `target_binding` → `POST library/catalog-import`（`api/library/client.py:131-140`；路由 `assets/imports/routes.py:61`→`imports/service.import_catalog` `service.py:73`，202） | 先 `origins.record`（`client.py:133-134`）；`project_folder` 需配 `project_name`（`imports.py:28-30`） |
| `library_import_status` | `:44` | `task: str` | READ | `imports.import_status` `:34` | `GET library/catalog-import/{task\|operation}`（`:41-42`；路由 `imports/routes.py:63`，`caller="agent"`） | `origins.resolve` 决定实例（`imports.py:40`） |
| `library_add_subframes` | `:53` | `collection_name`、`source_paths: Sources` | WRITE | `imports.add_subframes` `:68` | `target_binding` → `POST library/named/append`（`:73-76`；路由 `library/routes.py:70`→`named.append` `named.py:70`→`imports.append_named_subframes`，202） | 自生成 `operation_id` 并记录（`:70-72`） |
| `library_deletion_impact` | `tools/library/deletion.py:11` | `ctx`（位置参数）、`name`、`file_path=None`、`file_name=None` | READ | `operations/library/deletion.py:13` | `POST library/named/deletion-impact`（`:19`；路由 `library/routes.py:74`→`named.impact` `named.py:90`→`managed_delete.deletion_impact` `managed_delete.py:42`） | 用 `deletion_binding`（`assets.py:14-18`，读 `library/status`）而非 `target_binding` |
| `library_remove` | `:20` | `ctx`、`name`、`confirmation=None`、`confirmed=False` | DELETE | `deletion.remove` `:54` | `POST library/named/delete`（`:51`；路由 `library/routes.py:76`→`named.delete` `named.py:94`） | 与下一个工具共用 `named_delete`（`:39`） |
| `library_remove_subframe` | `:25` | `ctx`、`collection_name`、`file_path=None`、`file_name=None`、`confirmation=None`、`confirmed=False` | DELETE | `deletion.remove_subframe` `:60` | `POST library/named/delete`（同上） | 必须二者择一（`:61-62`） |
| `library_find_calibration` | `tools/library/calibration.py:15` | `collection_name`、`master_type=UNSET`、`query=UNSET('')`、`sort_by=UNSET('name_asc')`、`limit=UNSET(50)`、`continue_with=None`、`*, ctx` | READ | `operations/library/calibration.py:21` | `target_binding` → `GET catalog/calibration_master?collection_name&master_type&q&sort&limit&after`（`:31-37`；路由 `catalog/routes.py:115`） | |
| `library_find_import_calibration` | `:33` | `frame_type=UNSET`、`equipment=UNSET`、`capture=UNSET`、`selected_master_names=UNSET([])`、`limit=UNSET(50)`、`continue_with=None`、`*, ctx` | READ | `calibration.find_import_calibration` `:53` | `target_binding` → `POST catalog/calibration-candidates`（`:75-76`；路由 `catalog/routes.py:106`→`catalog/service.import_calibration_candidates` `service.py:25`） | `frame_type` 缺省发 `unknown`（`:67`） |
| `library_bind_calibration` | `:45` | `collection_name`、`master_names (1..100)`、`confirmation=None`、`confirmed=False`、`*, ctx` | WRITE | `calibration.bind_calibration` `:166` | `POST catalog/calibration-bindings/named`（`:174-177`；路由 `catalog/routes.py:108`→`catalog/service.named_binding` `service.py:220`） | 先 preview 再带 token 提交（`:198-208`） |
| `library_unbind_calibration` | `:53` | `collection_name`、`master_name`、`confirmation=None`、`confirmed=False`、`*, ctx` | DELETE | `calibration.calibration_action(action='unbind')` `:82` | `POST catalog/calibration-bindings/batch`（`:93-96`；路由 `catalog/routes.py:109`→`catalog/service.batch_bindings` `service.py:228`） | 单集合被折成批量的 1 项 |
| `library_batch_calibration` | `:61` | `collection_names (1..100)`、`master_name`、`action: Literal['bind','unbind']`、`confirmation=None`、`confirmed=False`、`*, ctx` | WRITE | `calibration.calibration_action` `:82` | 同 `POST catalog/calibration-bindings/batch` | action 由 Agent 传入，非固定 |

### 2.3 projects（10）

| 工具 | 注册 | 签名（有效默认） | annotations | 实现 | 出站 | 备注 |
|---|---|---|---|---|---|---|
| `project_list` | `tools/projects.py:15` | `query=''`、`sort_by='name_asc'`、`continue_with=None`、`limit=50`、`*, ctx` | READ | `operations/projects/tree.py:115` | `target_binding` → `GET catalog/projects?q&sort&limit[&after]`（`:123-124`；路由 `assets/projects/routes.py:56`） | |
| `project_get` | `:22` | `project_name`、`path=UNSET('/')`、`continue_with=None`、`limit=UNSET(100)`、`recursive=UNSET(False)`、`*, ctx` | READ | `tree.get_project` `:129` | `target_binding` → `GET catalog/projects?name&path&view&sort&limit[&after][&expected_project_id…]`（`prepare_project_read` `:46-56`；路由 `projects/routes.py:56`） | 资产节点不分页（`:68-70`） |
| `project_create` | `:29` | `name`、`notes=None` | WRITE | `tree.create_project` `:146` | `POST catalog/projects`（`:148`；路由 `projects/routes.py:58`，201） | 无 `target_binding`；失败映射 `PROJECT_CREATE_UNCONFIRMED`（`:153-156`） |
| `project_update` | `:34` | `project_name`、`new_name=UNSET`、`notes=UNSET` | WRITE | `tree.update_project` `:159` | `target_binding` → `GET catalog/projects?name&view=summary`（`project_record` `:16-23`）→ `PATCH catalog/projects/{id}`（`PublicAPI.update` `api/http.py:192-196`；路由 `projects/routes.py:62`） | 2 次请求；`revision` 由 MCP 先读再送 |
| `project_delete` | `:42` | `project_name`、`confirmation=None`、`confirmed=False`、`*, ctx` | DELETE | `operations/projects/deletion.py:63` | `target_binding` → `GET projects?name` → `GET catalog/projects/{id}?path=/&view=impact`（`deletion.py:12-15`）→ `DELETE catalog/projects/{id}` body `{expected_impact}`（`:26-27`；路由 `projects/routes.py:64`） | 3 次请求 |
| `project_create_folders` | `:49` | `project_name`、`paths: list[LogicalPath] (1..1000)` | WRITE | `tree.create_folders` `:179` | `target_binding` → `GET projects?name` → `POST catalog/projects/{id}/folders`（`:183-184`；路由 `projects/routes.py:66`，201） | 2 次请求 |
| `project_add_assets` | `:59` | `project_name`、`folder_path: LogicalPath`、`assets: list[ProjectAssetInput] (1..100)` | WRITE | `operations/projects/references.py:13` | `target_binding` → `GET projects?name` → `POST catalog/projects/{id}/references`（`:19-21`；路由 `projects/routes.py:70`，201） | `ProjectAssetInput{name, alias}`（`tools/schemas/projects.py:8-11`） |
| `project_update_node` | `:70` | `project_name`、`path`、`new_name=None`、`new_parent_path=None` | WRITE | `tree.update_node` `:195` | `target_binding` → `GET projects?name` → `GET catalog/projects/{id}?path&view=node`（`node_record` `:26-43`）→ 移动时再 `node_record(new_parent_path)`（`:209`）→ `PATCH catalog/projects/{id}/nodes/{node_id}`（`:215`；路由 `projects/routes.py:72`） | 2–4 次请求 |
| `project_remove_node` | `:81` | `project_name`、`path`、`confirmation=None`、`confirmed=False`、`*, ctx` | DELETE | `deletion.remove_node` `:69` | `GET projects?name` → `GET …?view=impact` → `GET …?view=node`（`deletion.py:22`）→ `DELETE catalog/projects/{id}/nodes/{node_id}`（路由 `projects/routes.py:74`） | `/` 被拒（`:70-71`）→ 指向 `project_delete` |
| `project_impact` | `:88` | `project_name`、`path: LogicalPath='/'`、`*, ctx` | READ | `deletion.project_impact` `:40` | `target_binding` → `GET projects?name` → `GET catalog/projects/{id}?path&view=impact`（`deletion.py:12-15`；路由 `projects/routes.py:60`） | 返回 `impact_token` 的 `confirmation` |

### 2.4 canvas（9，全部经 `/canvas/*` 原生路由）

| 工具 | 注册 | 签名 | annotations | 实现 | 出站 | 备注 |
|---|---|---|---|---|---|---|
| `canvas_list_sessions` | `tools/canvas.py:70` | 无参 | READ | `api.online_targets` `api/canvas.py:96` | `GET canvas/sessions`（`:97`）+ 每个会话一次 `POST canvas/commands`（`inspect summary`，`:110`） | 路由 `workflow/canvas/routes.py:261`；dispatch `dispatch.py:220`（native） |
| `canvas_get` | `:75` | `session_id=None`、`target_id=None` | READ | `api.dispatch` `api/canvas.py:47` | `POST canvas/commands`（action `inspect`） | `select()` 在 `session_id` 为空时先 `GET canvas/sessions`（`api/canvas.py:121-134`） |
| `canvas_find_nodes` | `:82` | `query=''`、`node_id=None`、`session_id=None`、`target_id=None` | READ | 同上 | `POST canvas/commands`（action `find`） | |
| `node_search` | `:94` | `query: Query(≤200)`、`session_id=None`、`limit=10 (1..10)`、`cursor=None (1..8192)` | READ | `api.search_nodes` `api/canvas.py:56` | `POST canvas/commands`（action `node_search`） | 分页游标由宿主页面返回，非 MCP 状态 |
| `node_describe` | `:104` | `node_type: Query`、`session_id=None` | READ | `api.dispatch` | `POST canvas/commands`（action `node_describe`） | |
| `canvas_apply` | `:109` | `session_id`、`target_id`、`expected_revision`、`command_id`、`commands: list[Command] (1..32)`、`ctx` | `{"destructiveHint": true, "openWorldHint": false, "idempotentHint": true}`（显式） | `api.dispatch`（含 `command_id`） | `POST canvas/commands`（action `apply`） | 成功后 `connections.record_canvas_change`（`tools/canvas.py:119-121` → `connections.py:23-41`） |
| `canvas_command_status` | `:124` | `command_id` | READ | `api.command_status` `api/canvas.py:78` | `GET canvas/commands/{id}` | 路由 `canvas/routes.py:263` |
| `canvas_list_subgraphs` | `:129` | `session_id`、`target_id` | READ | `api.dispatch` | `POST canvas/commands`（action `canvas_list_subgraphs`） | |
| `canvas_open_subgraph` | `:134` | `session_id`、`target_id`、`graph_id: Query`、`request_id` | **无注解**（裸 `@server.tool`） | `api.dispatch`（含 `request_id`） | `POST canvas/commands`（action `canvas_open_subgraph`） | 【事实】全仓唯一无 annotations 的业务工具；与「画布不改队列」声明不冲突，但缺少 `readOnlyHint` 之外的任何提示 |

### 2.5 workflow（12）

| 工具 | 注册 | 签名 | annotations | 实现 | 出站 | 备注 |
|---|---|---|---|---|---|---|
| `workflow_list` | `tools/workflow.py:15` | `query: Path(1..240)\|None`、`folder=None`、`limit=50 (1..100)`、`cursor=None`、`session_id=None` | READ | `WorkflowClient.action` `api/workflow.py:63` | `POST canvas/commands`（action `workflow_list`） | 路由 `canvas/routes.py:262` |
| `workflow_get` | `:22` | `path: Path`、`session_id=None` | READ | 同上 | `POST canvas/commands`（`workflow_get`） | |
| `workflow_new` | `:27` | `session_id`、`request_id` | WRITE_IDEMPOTENT | 同上 | `POST canvas/commands`（`workflow_new`） | |
| `workflow_open` | `:32` | `session_id`、`path`、`request_id` | WRITE_IDEMPOTENT | 同上 | `POST canvas/commands`（`workflow_open`） | |
| `workflow_save` | `:37` | `session_id`、`target_id`、`expected_revision`、`path`、`request_id`、`mode: Literal['save_as']='save_as'` | WRITE_IDEMPOTENT | 同上 | `POST canvas/commands`（`workflow_save`） | |
| `workflow_rename` | `:44` | `path`、`new_path`、`expected_file_revision: Revision(64hex)`、`request_id`、`session_id=None` | WRITE_IDEMPOTENT + destructive | 同上 | `POST canvas/commands`（`workflow_rename`） | |
| `workflow_delete` | `:51` | `path`、`expected_file_revision`、`request_id`、`session_id=None` | WRITE_IDEMPOTENT + destructive | 同上 | `POST canvas/commands`（`workflow_delete`） | |
| `workflow_import` | `:58` | `path`、`workflow: dict`、`request_id`、`session_id=None` | WRITE_IDEMPOTENT | 同上 | `POST canvas/commands`（`workflow_import`） | 体积上限被放宽（`canvas/routes.py:239-240`） |
| `workflow_run` | `:64` | `session_id`、`target_id`、`expected_revision`、`request_id` | WRITE_IDEMPOTENT | `WorkflowClient.run` `api/workflow.py:70` | `POST canvas/commands`（`workflow_run`） | 回执校验 `validate_run_receipt` `:12-22` |
| `workflow_status` | `:69` | `task_id=None`、`request_id=None`（二者择一） | READ | `WorkflowClient.status` `:76` | `GET workflow/status?task_id\|request_id`（`:81`；路由 `workflow/execution/routes.py:92`→`WorkflowExecution.status` `execution/service.py:55`） | 语义互斥校验在 MCP（`:77-78`） |
| `workflow_cancel` | `:74` | `task_id` | WRITE_IDEMPOTENT + destructive | `WorkflowClient.cancel` `:98` | `POST workflow/jobs/{id}/cancel`（`:99`；路由 `execution/routes.py:93`） | |
| `artifact_get` | `:79` | `artifact_id: str` 正则 `^[0-9a-f-]{36}:[0-9]{1,8}$` | READ | `WorkflowClient.artifact` `:108` | `GET workflow/artifacts/{artifact_id}`（`:109`；路由 `execution/routes.py:94`） | 分类归 `workflow`（`discovery.py:51-52`） |

### 2.6 node（2）

| 工具 | 注册 | 签名 | annotations | 实现 | 出站 | 备注 |
|---|---|---|---|---|---|---|
| `node_inspect` | `tools/node_tuning.py:14` | `session_id`、`target_id`、`node_id: NodeId(≥0)` | READ | `api.dispatch` `api/canvas.py:47` | `POST canvas/commands`（action `node_inspect`） | 路由 `canvas/routes.py:262` |
| `node_compare` | `:19` | `session_id`、`target_id`、`node_id`、`input_ref: UUID`、`view: Literal['full','center','tl','tr','bl','br']='full'` | READ | `api.compare` `api/canvas.py:136` | `POST canvas/node/compare`（`:137-140`；路由 `canvas/routes.py:264`，处理器 `agent()` 的 `node` 分支 `:221-233`） | 返回 `ToolResult`（Text+Image 内容块，`node_tuning.py:23-29`） |

### 2.7 发现工具（4，进程内，无出站）

| 工具 | 注册 | 签名 | annotations | 实现 | 出站 | 备注 |
|---|---|---|---|---|---|---|
| `list_tool_categories` | `discovery.py:68` | `ctx` | `{'readOnlyHint': True, 'openWorldHint': False}`（内联字典，未用常量） | `:69-73` | 无 | 用 `transform.get_tool_catalog` 反算可见分类 |
| `usage_guide` | `:76` | `ctx` | 同上 | `:77-79` | 无 | 文本由 `usage_text`（`:38-41`）+ `GUIDE_RULES`（`:22-35`）拼装 |
| `list_category_tools` | `:82` | `category: Category`、`ctx` | 同上 | `:83-86` | 无 | `category` 接受 7 值，含无工具的 `diagnostics`（会返回空 `tools`，【推断】`serialize_tools_for_output_json([])` 不报错） |
| `call_tool` | `:89` | `name: str`、`ctx`、`arguments: dict\|None=None` | **无注解**（裸 `@server.tool`） | `:90-94` | 转调目标工具 | 先按 `category_for(name)` 校验，非分类工具一律 `UNKNOWN_TOOL`（`:91-93`） |

【事实】入口工具不经过 `CategoryDisclosure` 过滤以外的任何裁剪；业务工具本身仍在 registry 中可直接按名调用（`discovery.py:63-64` 只做「转型后的可见性」，`tests/mcp/protocol/discovery/test_disclosure.py:17-24` 用 `_bypass` 断言底层完整）。

### 2.8 会话、连接、状态与技能等元能力

| 能力 | 实现 path:line | 注册/接入点 | 事实/推断 |
|---|---|---|---|
| 会话注册表 | `runtime/connections.py:14-88` | `server.py:58-59`（`if connections is not None`）、`host/mcp_runtime.py:179-182` | 【事实】只在 `create_http_app`（HTTP 监听）路径注入；`create_server` 单独调用时 `connections=None`，`canvas_apply` 的 `record_canvas_change` 分支不执行（`tools/canvas.py:119-121`） |
| 协商会话 id 判定 | `connections.py:90-100` | `tools/canvas.py:10,121` | 【事实】仅 `streamable-http` 且 `protocol_version < 2026-07-28` 才返回 id，否则 `None` |
| 会话工具（题库意义上的「连接工具」） | 无独立工具 | — | 【事实】`ConnectionMiddleware.on_call_tool`（`:107-117`）只观测，**不注册任何工具**；`connection_select`/`connection_status`/`version` 只在测试里作为「不应存在」的断言（`tests/mcp/protocol/discovery/test_disclosure.py:39-41`） |
| 会话打开/关闭观测 | `connections.py:120-141` | `server.py:87`（`SessionObserver` 包裹 `http_app`） | 【事实】按 `mcp-session-id` 头判定 open/close |
| 画布变更记录 | `connections.py:23-45` | `tools/canvas.py:119-121` | 【事实】`snapshot()`（`host/mcp_runtime.py:153-156`）与 `GET /mcp`（`mcp_runtime.py:279-280`）对外暴露 |
| 宿主状态快照路由 | `host/mcp_runtime.py:264-283` | `api/routes.py:56`（`contributed_routes(mcp_routes(runtime), "mcp", auth="public", native=True)`） | 【事实】`GET /mcp`（`quiet`）、`POST /mcp/retry`（要求同源 + 非 Agent 头），均非 MCP 工具 |
| 扩展状态探针 | `api/status.py:87-100`、`:103-119`；契约模型 `:13-84` | 被 21 处 operations 与 `runtime/task_origins.py:52` 调用 | 【事实】`target_binding` → `GET status`；失败统一 `INSTANCE_UNAVAILABLE: <reason>`（`:110-119`）；`HostStatus` 校验含 `storage.status` 9 态（`api/status.py:31`） |
| ComfyUI 原生诊断 | `api/comfy.py:9-31`（`fetch_status`/`diagnose`） | **无生产调用者** | 【事实】`rg "api.comfy"` 只命中 `tests/mcp/runtime/host_binding/test_client.py:6`；【推断】这是 `diagnostics` 分类唯一的残留实现，工具本身已被移除 |
| Skills provider | `server.py:29,77-78`；内容 `src/astrophoto/mcp/skills/astrophoto-management/SKILL.md` | `server.add_provider(SkillsDirectoryProvider(...))` | 【事实】仅当目录内存在 `SKILL.md` 才注册；skill 名与工具集一致性由 `tests/mcp/protocol/skills/test_management_skill.py:11` 校验 |
| 工具执行日志 | `runtime/runlog.py:186-215`、`:64-95` | `server.py:57`（`ToolRunLog`） | 【事实】入口工具走 `_record_entry_call`；其余按 `structured_content` 推 `outcome`，`OPERATION_UNCONFIRMED` 由 `_receipt_outcome` 合成（`:150-176`） |
| 分页/确认句柄 | `protocol/pagination.py:14-56`、`protocol/confirmations.py:54-76`、`protocol/session.py:19-40` | 21 处 operations 调用 | 【事实】句柄活在 MCP 会话状态里；`SESSION_SCOPE_UNAVAILABLE` 时降级为 `continuation_unavailable`（`pagination.py:50-53`） |
| 任务归属索引 | `runtime/task_origins.py:12-77` | `server.py:64`（`TaskOrigins(...) if host_instance_id is not None`） | 【事实】MCP 自有 SQLite；`record`/`resolve` 都先 `inspect_host` |
| 认证/准入（非工具） | `api/http.py:104-108,120-149`（`verify_runtime`/实例头）；`json` 反序列化 | — | 【事实】实例头 `X-AstroPhoto-Instance-ID` 由 `expected_instance` 注入（`:124-133`） |

---

## 3 目标直连入口

### 3.1 现状样板（唯一已迁移工具）

| 环节 | 证据 | 结论 |
|---|---|---|
| 注入 | `host/extension.py:93`（`equipment_lookup=equipment_lookup(runtime)`）→ `host/mcp_runtime.py:114,117,180-182` → `mcp/server.py:45,67` | 【事实】宿主能力以「可调用对象」形式注入，MCP 只读调用 |
| 线程 | `mcp_runtime.py:106-107`（`asyncio.to_thread(resolve, ...)`） | 【事实】同步服务在工作线程执行 |
| 租约 | `mcp_runtime.py:96-99`（`with runtime.lifecycle.storage_request() as storage` + `instance_id != storage.workspaces.instance_id → None`） | 【事实】租约与实例校验都在工作线程内，取消 await 不会提前释放 |
| 参数校验 | `mcp_runtime.py:101-104`（`NameLookup(name=name)` → `equipment_validation_error(exc, "body")`） | 【事实】复用后端 `pydantic` 模型，错误转 `StorageError`-兼容的校验错误 |
| 服务调用 | `mcp_runtime.py:105`（`storage.equipment.resolve_name(validated_name)`） | 【事实】只调 `AstroPhotoRuntime` 上已装配的服务（`app.py:34-39`） |
| 消费端 | `operations/equipment/records.py:29-47` | 【事实】命中返回 `device_view`，未命中回落 HTTP；`StorageError` → `equipment_error_code` → `ToolError` |

### 3.2 拟新增的宿主能力方法（按 Step 归属）

统一约束（依据现样板与 HTTP 侧语义）：

- **线程与租约**：每次能力调用 = 一个工作线程 + 一个 `storage_request()` 租约；等价于 HTTP 侧「一请求一租约」（`dispatch.py:379-383`）。服务方法自行开事务（`equipment/devices/service.py:22-27`），能力方法**不得**自行开事务或跨调用复用 session。
- **实例校验**：入口收 `instance_id`，`storage is None or instance_id != storage.workspaces.instance_id` 时返回 `None`（沿用 `mcp_runtime.py:98-99`），由 MCP 侧抛 `TARGET_INSTANCE_MISMATCH`/`INSTANCE_UNAVAILABLE`。
- **原子性**：「按名解析 + 变更」必须在同一能力调用内完成（HTTP 的 `resolve→mutation` 在同一请求内），否则会引入 TOCTOU。
- **异常映射**：能力方法抛后端 `StorageError`（或其等价物），由 MCP `bridge` 单点转成 `ToolError` 文本，依据 Q3 建议保留 `code`/`details`/`request_id` 字段（`api/errors.py:35-70` 现有文本拼接是待替换对象）。
- **不变量**：确认句柄（`protocol/confirmations.py:54-76`）与分页句柄（`protocol/pagination.py:14-56`）留在 MCP，能力方法只接受已解析的业务参数（如 `token`、`patch`、`sources`）。

| 拟新增宿主能力方法 | 参数校验 | 实例校验 | 异常映射 | 线程与租约 | Step |
|---|---|---|---|---|---|
| `equipment_lookup(instance_id, name)`（已存在） | `NameLookup`（`mcp_runtime.py:101-104`） | `:98-99` | `equipment_validation_error` | `to_thread` + 线程内租约 `:96-107` | 01（已在） |
| `device_query(instance_id, op, **kw)`，`op ∈ {list, resolve, create, delete}` | `CreateDevice`/`DeviceQuery`（`equipment/devices/schemas.py`） | 同上 | `StorageError` 直传 | 同上；`create` 需在租约内 `name_taken`+`create`（`devices/service.py:31-35`） | 02 |
| `train_query(instance_id, op, **kw)` | `CreateTrain`/`TrainQuery`（`equipment/trains/schemas.py`） | 同上 | 同上 | 同上 | 02 |
| `impact_preview(instance_id, kind, name)` / `impact_delete(instance_id, kind, name, token)` | `NameLookup` + `DeleteConfirmation`（`equipment/schemas.py`） | 同上 | `write_result_unconfirmed` 语义保留在 MCP（`api/errors.py:66-70`）；能力层只在同租约内完成 `resolve→impact/delete` | 同上 | 02 |
| `catalog_page(instance_id, kind, filters, page)` | `CatalogQuery`（`assets/catalog/schemas.py:49`、`DetailQuery` `:91`）/`PageLimit`（`assets/pagination.py:15`） | 同上 | `StorageError` | 同上，`catalog/service.list_resources`（`service.py:20`） | 04 |
| `catalog_resource(instance_id, kind, id_or_name, view)` | `DetailQuery` | 同上 | 同上 | 同上 | 04 |
| `catalog_edit(instance_id, name, patch)` | `PATCH_MODELS` 校验在 `assets/library/named.py:79-84` | 同上 | 同上 | 同上，须与 `named.update` 一致（含改名后目录重命名 `catalog/service.py:103`） | 04 |
| `subframe_page(instance_id, collection_name, limit, after, expected_collection_id)` | `named.SubframesInput`（`assets/library/named.py:62`） | 同上 | 同上 | 同上 | 04 |
| `calibration_candidates(instance_id, request, query)` / `calibration_bind(instance_id, body, preview, tokens)` | `CalibrationCandidates`/`NamedBinding`/`BatchBinding`（`assets/catalog/schemas.py`） | 同上 | 同上 | 同上；preview 与 confirm 必须是两次独立能力调用（对应两次 HTTP） | 04 |
| `source_folder(instance_id, path, limit, after)` | `DirectoryRequest`/`DirectoryQuery` | 同上 | 同上 | 同上（`imports/service.inspect_folder` `service.py:242`，涉及文件 I/O） | 04 |
| `deletion_preview(instance_id, selector)` / `deletion_execute(instance_id, selector, expected_id, expected_member_id, revision)` | `named.Selection`/`DeleteInput`（`assets/library/named.py:45,58`） | 同上 | 同上 | 同上；`deletion_binding` 的实例来源改为 `workspaces.instance_id`（现由 `library/status` 读取，`operations/library/assets.py:14-18`） | 04 |
| `catalog_import(instance_id, sources, catalog, project, operation_id)` / `catalog_status(instance_id, task)` / `append_subframes(instance_id, name, sources, operation_id)` | `AgentImportCatalog`（`assets/imports/schemas.py`） | 同上 | 同上 + 未确认语义 | 同上；`operation_id` 仍由 MCP 生成（`api/library/client.py:132`） | 05 |
| `task_origin_record(instance_id, operation_id, task)` / `task_origin_resolve(task)` | 现有 `TaskOrigins`（`runtime/task_origins.py:52-77`） | 由 `inspect_host` 改读 `storage.workspaces.instance_id` | `TASK_ORIGIN_*` | 线程内租约；按 Q5 建议把索引移交后端 | 05 |
| `project_page(instance_id, name, path, view, page)` / `project_save(instance_id, body, project_id)` / `project_node_save(...)` / `project_references(...)` / `project_remove(...)` | `ProjectQuery`/`ProjectViewQuery`/`CreateProject`/`UpdateProject`/`CreateFolders`/`AddReferences`/`CreateNode`/`UpdateNode`/`DeleteRequest`（`assets/projects/schemas.py`） | 同上 | 同上 | 同上；`service.read_project`/`save_project`/`save_node`/`add_folders`/`add_references`/`remove`（`service.py:34,92,128,169,194,248`）已自带事务 | 06 |
| `canvas_dispatch(instance_id?, session_id, payload, command_id)` | `CanvasEnvelope`（`workflow/canvas/schemas.py`） | 画布处理器只校验实例头（`canvas/routes.py:180-182`）；能力化时需保持同一检查 | `CanvasError` 带 code/status（`canvas/routes.py:249-250`） | 无存储租约（`requires_storage=False`，`canvas/routes.py:257`），仍应保留体积上限判定（`:239-240`） | 07 |
| `node_search(...)` / `node_compare(...)` | `CanvasEnvelope`（`workflow/canvas/schemas.py:36`）；`CompareInput`（`workflow/preview/schemas.py:12`） | 同上 | 同上 | 同上；`node_search` 仍是画布命令（`canvas/routes.py:248`），`node_compare` 走 `NodeTuning.compare`（`workflow/preview/inspection.py:130`，含文件 I/O） | 07 |
| `workflow_exec(instance_id, action, ...)` | `StatusQuery`（`workflow/execution/schemas.py:11`） | `_handle` 的身份检查（`execution/routes.py:43-45`） | `StorageError` + `ERROR_STATUSES` 映射（`:19-29`、`:79-83`） | 无存储租约；`HostQueue` 每请求新建/关闭（`:57`、`:66`） | 08 |

【推断】canvas/workflow 的能力化前置条件是 Q6：处理器当前首参是 `web.Request`（`canvas/routes.py:175`、`execution/routes.py:38`），无法进程内调用；直接构造 request 会绕过授权/体积限制。

---

## 4 文件与符号清单

### 4.1 本轮动作（只读规划，仅落一份证据）

| 动作 | 文件 | 行范围 | 符号 | 说明 |
|---|---|---|---|---|
| 新增 | `.agents/features/completed/refactor/2026-12-12_后端架构精简与MCP深度整合/evidence/plan/report-s01-tool-inventory.md` | 全文 | — | 本报告 |
| 修改 | 无 | — | — | 本轮禁止修改 `src/tests/docs/scripts` |

### 4.2 后续核销锚点（【建议】，本步不改动）

| 动作 | 文件 | 行范围 | 符号 | 说明 |
|---|---|---|---|---|
| 修改 | `src/astrophoto/mcp/discovery.py` | 11,19,55-56 | `Category`、`DESCRIPTIONS['diagnostics']`、`category_for` 的 `diagnostics_` 分支 | 删除无工具的残留分类 |
| 修改 | `src/astrophoto/mcp/tools/canvas.py` | 134 | `canvas_open_subgraph` 装饰器 | 补 annotations |
| 修改 | `src/astrophoto/mcp/tools/workflow.py` | 74-77 | `workflow_cancel` | 【推断】`WRITE_IDEMPOTENT + destructiveHint` 与「请求取消」语义需复核是否应改为 `DELETE` 系 |
| 删除 | `src/astrophoto/mcp/api/comfy.py` | 1-31 | `fetch_status`、`diagnose` | 无生产调用者，只被测试引用 |
| 修改 | `docs/api/mcp/contracts.md`、`docs/api/mcp/examples.md`、`docs/api/inventory.json` | 全文/`mcp.local` | — | 由 `tests/packaging/test_api_inventory.py:84,127-133,163` 强制同步 |
| 修改 | `src/astrophoto/host/mcp_runtime.py` | 92-110 | `equipment_lookup` | Step 01 起的通用化起点 |
| 修改 | `src/astrophoto/mcp/operations/{equipment,library,projects}/**` | 全集 | 21 处 `target_binding` 调用点 | 迁移到能力层后这些 HTTP 客户端整体删除（Step 02/04/05/06 收尾） |

---

## 5 测试清单

| 测试文件 | 用例或参数组 | 覆盖点 | 缺口 |
|---|---|---|---|
| `tests/mcp/protocol/discovery/test_tool_registration.py:6` | `test_duplicate_registration_fails` | `on_duplicate="error"`（`server.py:56`） | 不校验工具数量 |
| `tests/mcp/protocol/discovery/test_disclosure.py:12` | `mode ∈ {auto, legacy} × address ∈ {127.0.0.1:8188, example.test}` | 入口工具可见性、分类集合、`equipment` 10 名与 `canvas` 9 名逐一比对、`diagnostics` 排除 | **未校验 library 16 / projects 10 / workflow 12 / node 2 的完整名单**；未断言总数 59 |
| `tests/mcp/domains/library/test_contracts.py:15-26,32-39` | `TOOLS` 集合 + `mode` 参数组 | library 16 + projects 10 名全量比对、若干 input schema 细节、`read_only_hint`/`destructive_hint` | 不含 equipment/canvas/workflow/node；注解只抽查 2 个 |
| `tests/mcp/protocol/skills/test_management_skill.py:11,31` | 2 个用例 | 包内 skill 可发现且与工具集匹配；非法 skill 使启动失败 | 未覆盖 skill 内容与工具清单的逐条对应 |
| `tests/mcp/protocol/connection/test_entry_handshake.py:13` | 1 个用例 | 首次握手先给 instructions + `usage_guide` | 未覆盖 `call_tool` 的 `UNKNOWN_TOOL` 分支（由 disclosure 测试覆盖） |
| `tests/mcp/protocol/connection/test_http_sessions.py` | 会话观测 | `ConnectionRegistry`/`SessionObserver` | 无工具级 `record_canvas_change` 断言（`canvas.py:119-121` 只在 `tests/mcp/domains/canvas/test_canvas_selection.py` 间接涉及） |
| `tests/mcp/runtime/host_binding/test_target_discovery.py:11` | `phase` 参数组 | 未开库时的状态探针语义 | 只覆盖 `library_*` 侧 |
| `tests/mcp/runtime/host_binding/test_library_unavailable.py:24,51,67` | 3 组 | `INSTANCE_UNAVAILABLE` 文案、storage 相位、ready 后确实调 catalog | 仅 library 代表性工具 |
| `tests/mcp/runtime/host_binding/test_http_identity.py`、`test_instance_guard.py` | — | 实例头/运行时节头 | 与 Step 01 直连后的「不再发状态探针」冲突，需改写（【推断】） |
| `tests/mcp/runtime/host_binding/test_client.py:9-60` | 6 组 | `api/comfy.py` 的 `diagnose` | 【事实】该模块无生产调用者，测试是唯一消费者 |
| `tests/packaging/test_api_inventory.py:15,84,113,137,163` | 5 个用例 | 路由表、MCP 工具名+inputSchema 与 `inventory.json` 一致、生成页含每条、产物稳定、每工具示例可校验 | 均以 `inventory.json` 为真值；工具增删须同批重生成 |
| `tests/mcp/domains/{equipment,library,projects,workflow,canvas,pagination}/*` | 域内用例 | 行为级覆盖 | 无「工具→Step 归属」或「一分钟内工具清单漂移」的结构性检查 |

【建议】新增一条基线测试：从进程内 registry 取全部工具名，断言 `set == 59`（6 分类）且与 `inventory.json`、`docs/api/mcp/contracts.md` 三处一致，并把 36/9/12/2 的归属写成常量表，供 Step 01-08 逐项核销。

---

## 6 冲突与风险

| 问题 | 证据 | 影响 | 建议 |
|---|---|---|---|
| 文档口径「6 个分类」与 `Category` 的 7 值不一致 | `docs/api/README.md:24`（6 分类）vs `discovery.py:11,19,55-56`（7 值含 `diagnostics`） | Agent 传入 `diagnostics` 得到空列表，无错误提示；【推断】`list_tool_categories` 不列出它，但 `list_category_tools` 接受它 | 删除 `diagnostics` 值或在文档中显式说明为占位 |
| `canvas_open_subgraph` 无 annotations | `tools/canvas.py:134` | MCP 客户端无法判断只读/破坏性；与其它 8 个 canvas 工具不一致 | 补 `READ` 或显式三 hint |
| 同一 operator 语义散落两套注解常量与内联字典 | `protocol/annotations.py:6-9` vs `tools/canvas.py:109`、`discovery.py:68,76,82` | 【推断】`canvas_apply` 的 hint 与 `DELETE` 不同（`idempotentHint: true`），重命名/合并时容易漏改 | 统一走常量表 |
| `mcp/api/comfy.py` 是死代码但被测试保住 | `api/comfy.py:9-31`；唯一引用 `tests/mcp/runtime/host_binding/test_client.py:6` | 误导「diagnostics 能力存在」；清理时测试会红 | 与 `diagnostics` 分类一并删除，或补一个真实工具 |
| 业务工具注册受 `direct_url` 限制 | `mcp/server.py:70`、`config.py:28-29` | 反代前缀或非回环地址时 59 个工具静默消失（`tests/.../test_disclosure.py:28-29` 已把该行为固化） | 【推断】直连改造后该门槛可放宽；改动会触及既有断言，需在本 Feature 内明确 |
| `equipment_get` 是唯一已直连工具，其余 58 个仍走 HTTP | `host/mcp_runtime.py:92-110`、`operations/equipment/records.py:32-45` | 迁移基线不均衡：Step 01 的「参考实现」只有 1 个，其余域没有可对照的进程内样本 | 把 §3.2 的统一约束先落成一个小型基类/工厂，再按域接入 |
| `target_binding` 在 21 处重复，且每次多一次 `GET status` | `rg "target_binding" src/astrophoto/mcp/operations` 21 处；`api/status.py:103-119` | 单工具请求次数被系统性放大；直连后这些调用应全部消失 | 迁移时以「一次能力调用内完成实例校验」替代 |
| 多数项目工具是 2–4 次 HTTP | `tree.py:159-165`、`references.py:14-21`、`projects/deletion.py:40-51,63-74` | 报告的失败语义依赖多次往返的中间状态（如 `expected_impact`），直连后必须保证同等原子性 | 能力方法按 HTTP 请求粒度成对提供（`project_record`+`update`、`impact`+`remove`） |
| `deletion_binding` 与 `target_binding` 两套实例来源 | `operations/library/assets.py:14-18`（读 `library/status`）vs `api/status.py:103`（读 `astrophoto/v1/status`） | 同一个「实例身份」有两个读取路径，直连后两者都应归一到 `workspaces.instance_id`（`storage/runtime.py:96`） | 统一为 `storage.workspaces.instance_id` |
| `TaskOrigins` 写 MCP 私有 SQLite | `runtime/task_origins.py:12-16`、`decision-list.md` Q5 | 数据根清空/替换后归属信息丢失；`test_library_architecture.py` 需豁免 | 按 Q5-B 移交后端（Step 05） |
| `PROJECT_*_UNCONFIRMED`、`DELETION_UNCONFIRMED`、`OPERATION_UNCONFIRMED` 以文本/message 判定 | `projects/tree.py:156,173,191,227`、`references.py:40`、`equipment/deletion.py:48`、`api/errors.py:66-70`、`runlog.py:169-175` | 直连后无 HTTP 状态码，`write_result_unconfirmed` 的判据失效 | 按 Q3-A 改为结构化 code；Step 02/04/05/06 任一迁移工具落地前必须解决，否则未确认语义退化为「未知」 |
| 分页/确认句柄与 23 个工具的 `ctx` 强绑定 | `protocol/pagination.py:21-56`、`protocol/confirmations.py:54-76`；23 个工具带 `ctx` | 宿主能力不能携带 `ctx`；迁移时须保持句柄在 MCP 侧、参数已解码 | 能力方法签名只收业务值（`after`/`cursor`、`token`、`patch`），不接受 MCP 句柄 |
| `equipment_deletion_impact` 的 token 来自 HTTP 响应 | `operations/equipment/deletion.py:20-24`、`equipment/impact.py`（token 校验在 `devices/service.py:37-41`） | 直连后 `impact` 与 `delete` 必须共享同一冒烟路径，否则 token 语义断裂 | 能力层成对暴露 `impact(name)`/`delete(name, token)`，且 `delete` 内部重新 `resolve` |
| `library_unbind_calibration` 用批量端点实现单条 | `operations/library/calibration.py:57-59` | 单条失败信息以「批量 items」形式返回，Agent 侧看到的是 1 项数组 | 保留现状（产品行为），迁移时不要顺手改成单条端点 |
| 工具级日志靠 `structured_content` 猜 outcome | `runlog.py:197-207` | 直连后若能力层直接抛内部异常，`_receipt_outcome` 无法识别 `unconfirmed` | 保留 `ToolResult`/结构化回执形状，或在 bridge 中显式设置 |
| 无工具断言总数 59 | 见 §5 | Step 00 的「核销基线」目前只由 `inventory.json` 间接保证（`tests/packaging/test_api_inventory.py:84`） | 增加显式 59 断言 + 归属常量表 |
