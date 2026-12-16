# Step 06 项目域探查报告 · 项目树与引用业务

基线 `main` @ `ff95a297`。本报告为规划期只读探查：未修改 `src/tests/docs/scripts`，未运行 pytest / uv / pnpm / node / 浏览器 / 宿主，仅使用 `rg`/`grep`/`sed`/`git log`/`git status`。

读取范围（如实记录）：`assets/projects/` 六个模块全部完整读；`mcp/tools/projects.py`、`mcp/operations/projects/*.py`、`mcp/api/projects/*.py`、`mcp/tools/schemas/{projects,shared}.py`、`mcp/protocol/{pagination,confirmations,payloads}.py`、`api/{contract,routes,errors,security}.py`、`app.py`、`host/mcp_runtime.py`(90–284)、`host/extension.py`(75–105)、`mcp/server.py`(40–90) 完整读；`api/dispatch.py` 读 1–120、300–498；`assets/catalog/queries.py` 读 340–370；`assets/library/{writes,managed_writes}.py`、`assets/imports/intake.py` 只读相关片段（下文逐条标注行号）。

## 1 覆盖清单

| 项 | 证据 path:line | 事实/推断 |
| --- | --- | --- |
| 宿主运行时装配的业务服务只有 6 个，没有 projects 服务 | `src/astrophoto/app.py:34-39`（assets / library / equipment / optical_trains / imports / direct_imports） | 【事实】项目域不是服务对象，而是模块级函数集合，直连必须走 `assets/projects` 的模块公开函数 |
| 项目域模块清单 | `src/astrophoto/assets/projects/__init__.py:1`、`routes.py`(76 行)、`schemas.py`(248)、`service.py`(275)、`queries.py`(41)、`writes.py`(43)、`tree.py`(110) | 【事实】五件套 + 一个纯规则模块 `tree.py` |
| MCP 工具注册 10 个 | `src/astrophoto/mcp/tools/projects.py:14`（`project_list:16`、`get:23`、`create:30`、`update:35`、`delete:43`、`create_folders:50`、`add_assets:60`、`update_node:71`、`remove_node:82`、`impact:89`） | 【事实】与计划「Step 06 负责 10 个」一致（`plan-01-delivery-steps.md:76`） |
| MCP 编排层 | `src/astrophoto/mcp/operations/projects/tree.py`(228)、`deletion.py`(74)、`references.py`(41) | 【事实】保留分页、确认句柄与投影，业务判定全部转发 |
| MCP HTTP 客户端 | `src/astrophoto/mcp/api/projects/client.py:6-8`（`ProjectAPI`, `prefix='catalog/'`, `page_error`） | 【事实】8 行薄壳，唯一职责是拼前缀 |
| MCP 投影/校验 | `src/astrophoto/mcp/api/projects/views.py:10-54`（`validate_project`、`project_view`、`valid_segment`、`valid_node`、`logical_path`、`node_view`） | 【事实】`valid_segment`/`valid_node` 与后端 `assets/projects/tree.py:8`、`schemas.py:18` 语义重复（两份规范） |
| MCP 入参类型 | `src/astrophoto/mcp/tools/schemas/projects.py:7-11`（`ProjectAssetInput`）、`tools/schemas/shared.py:6-11`（`DatedSort`/`Name`/`Notes`/`Limit`/`LogicalPath`） | 【事实】`Name` 等与后端 `assets/projects/schemas.py:16-19` 重复声明且约束略有差异（后端 strip_whitespace、MCP 不 strip） |
| 协议层 | `mcp/protocol/pagination.py:37-56`(游标)、`protocol/confirmations.py:14-36`(预览/确认)、`protocol/payloads.py:6-11`(`compact`/`patch`)、`protocol/naming.py` | 【事实】直连后可原样保留 |
| 后端路由 | `src/astrophoto/assets/projects/routes.py:49-76`（10 条 RouteSpec） | 【事实】见 §2 |
| 后端规则 | `assets/projects/tree.py:8-110`（9 个无 DB 纯函数） | 【事实】路径/环/可达性/影响计数唯一所有者 |
| 事务入口 | `assets/projects/service.py:23,34`（read）、`92,128,169,194,248`（write） | 【事实】所有写事务在 service 内 `runtime.db.session(transaction="write")` 开启 |
| 请求/响应模型 | `assets/projects/schemas.py:31-247` | 【事实】三轮（Query/Input/Output）各一套 |
| 持久层 | `src/astrophoto/database/catalog_models.py:101-122`（`Project`、`ProjectNode` + 两个唯一索引）、`:124-127`（`CATALOG_MODELS`）、`:95-98`（`AssetName`）、`database/manager.py:208-222`（session + `BEGIN IMMEDIATE` 于 212） | 【事实】项目树靠 `uq_project_node_name` / `uq_project_node_resource` 双唯一索引保护 |
| 分发层 | `api/dispatch.py:304`(handler)、`363-368`(check_instance)、`370-383`(storage_scope)、`385`(dispatch_json)、`418-419`(action 调用)、`461`(to_thread) | 【事实】typed 路由的动作在 worker 线程 + 存储租约内执行 |
| 路由表装配顺序 | `api/routes.py:49`、`:67-69`（project 路由先于 catalog 路由） | 【事实】`catalog` 有 `/catalog/{resource}`（`assets/catalog/routes.py:115`），项目字面路径必须排在前面 |
| 宿主注入样板 | `host/mcp_runtime.py:92-110`（`equipment_lookup`）、`host/extension.py:87-93`（装配进 `McpRuntime`）、`mcp/server.py:69`（`register_projects(server, ProjectAPI(...))`） | 【事实】现有唯一进程内直连能力只有设备按名查询，且注入链已经存在 |
| 前端消费者 | `src/frontend/src/features/assets/projects/api.ts:4-83`（list/read/create/folders/patch/patch-node/references/impact/delete） | 【事实】公开 HTTP 路由仍有浏览器消费者，Step 06 只能删 MCP 客户端，不能删路由 |
| 架构检查 | `tests/packaging/test_library_architecture.py:37-45`（routes 禁 DB/queries/writes 依赖）、`:79-99`（`src/astrophoto/mcp` 禁 sqlalchemy/sqlite3，仅 `runtime/task_origins.py` 例外） | 【事实】直连能力不能放进 `mcp/`；`assets/projects/routes.py` 现状满足该检查 |
| 跨域反向依赖（assets 内部） | `assets/catalog/queries.py:349-363`（函数内 import `projects.queries`）、`assets/library/writes.py:12,99`、`assets/library/managed_writes.py:7,14`、`assets/imports/intake.py:10-12,44-63`、`assets/imports/schemas.py:15,118` | 【事实】Step 06 只解除 MCP 侧依赖；assets 内部 `catalog↔projects` 双向引用仍在（属于 Step 03/04 范围） |

## 2 业务链对照

共同出站层：所有项目请求经 `mcp/api/projects/client.py:6` 的 `prefix='catalog/'` → `mcp/api/http.py:176` `route_path` → `mcp/api/http.py:120-158` `_response`（`X-AstroPhoto-Instance-ID` 头于 `127-131`，非 GET 前额外 GET `status` 探针于 `136-139`）→ 私有前缀 `/astrophoto-instance/{uuid}/astrophoto/v1/...`（`host/bootstrap.py:33`、`api/routes.py:110-116`）。

共同分发层：`api/dispatch.py:304` `handler` → `461` `asyncio.to_thread(dispatch_json…)` → `385` `dispatch_json` → `386` `with storage_scope(request)`（`370-383`，`runtime.lifecycle.storage_request()` 在 `379`，实例头校验在 `363-368`）→ `418-419` `result = spec.action(target, call)`，`target` 即 `AstroPhotoRuntime`。鉴权 `auth="library"`（`routes.py:50`）→ `api/security.py:69-74` `authorize_library`，失败码 `UNAUTHORIZED_LIBRARY_OPERATION`（`security.py:96`）。

| 工具或入口 | MCP 当前出站（MCP 模块:行 → HTTP 方法 路径） | 后端路由（router 文件:行） | dispatch 处理（dispatch.py:行） | 目标服务方法与签名（文件:行） | 请求/响应模型（文件:行） | 事务/租约/线程 | 备注 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `project_list` | `operations/projects/tree.py:123-124`（`client.page("projects", {q,sort}, cursor, limit)`）→ `GET catalog/projects?q&sort&limit&after` | `assets/projects/routes.py:56-57`（`GET /catalog/projects`, group=catalog, auth=library） | `dispatch.py:419`（`business_result_logged=False`） | `service.read_projects(runtime, query: ProjectQuery)` `service.py:23` | 请求 `schemas.py:31` `ProjectListQuery`；响应 `schemas.py:193` `ProjectPage` | read 事务 `service.py:24`；worker 线程 + 租约见共同分发层 | 出站前先 `status.target_binding`（`tree.py:118-119`）→ 每次调用含 1 次 `GET status` |
| `project_get` | `tree.py:138-139`（`prepare_project_read:46-56` 拼 query）→ `GET catalog/projects?name&path&view=children|descendants&sort=name_asc`（续页带 `expected_project_id`/`expected_node_id`/`expected_node_revision`） | `routes.py:56-57` | `dispatch.py:419` | `service.read_projects` → 命中 `NamedProjectQuery` → `_project_view(session, project, query)` `service.py:39` | 请求 `schemas.py:61` `NamedProjectQuery`；响应 `schemas.py:213` `Tree` / `:217` `NodePage` / `:223` `DescendantPage` / `:234` `ReferenceDetails` | read 事务 `service.py:24`；投影在 `service.py:39-81` | 单个引用节点返回 `{node, resource}`（`service.py:52-58`），MCP 再 `view(asset)` 投影（`tree.py:75-81`） |
| `project_create` | `tree.py:148` → `POST catalog/projects`，body `compact(name, notes)` | `routes.py:58-59`（201） | `dispatch.py:419` | `service.save_project(runtime, body: CreateProject, project_id=None)` `service.py:92` | 请求 `schemas.py:80`；响应 `schemas.py:150` `ProjectRecord` | write 事务 `service.py:93`；`writes.save_project` `writes.py:10-19` | 唯一**未**做实例绑定的写工具（无 `target_binding`、无 `expected_instance`，见 §6） |
| `project_update` | `tree.py:17`（GET 摘要）+ `tree.py:164`（`client.update` → `PATCH catalog/projects/{id}`, body 含 `revision`） | `routes.py:60-61`（GET）、`:62-63`（PATCH） | `dispatch.py:419` | `service.read_projects`（摘要）+ `service.save_project(runtime, body: UpdateProject, project_id)` `service.py:92` | `schemas.py:85` `UpdateProject`（`revision: ExpectedRevision`）；响应 `ProjectRecord` | 两次独立事务：读 `service.py:24`、写 `service.py:93`；乐观并发 `catalog/rules.py:44` | MCP 校验回执 revision+1（`tree.py:166-169`），并自行算 `changed`/`cleared`（`tree.py:175-176`） |
| `project_delete` | `tree.py:17`（摘要）+ `deletion.py:13-14`（impact 视图）+ `deletion.py:26-27`（`DELETE catalog/projects/{id}`, body `expected_impact`） | `routes.py:56-57`、`:60-61`、`:64-65` | `dispatch.py:419` | `service.read_project(runtime, project_id, query: ProjectViewQuery)` `service.py:34`；`service.remove(runtime, project_id, expected_impact=...)` `service.py:248` | 请求 `schemas.py:247` `DeleteRequest`；响应 `schemas.py:239` `Removal`（内含 `Impact:207`） | 三次独立事务（读/读/写）；确认句柄在 MCP 会话态（`operations/projects/deletion.py:49-50`、`protocol/confirmations.py:14-21`） | `remove()` 要求 `expected_impact` 且比对 token（`service.py:257-262`） |
| `project_create_folders` | `tree.py:181`（摘要）+ `tree.py:183-184` → `POST catalog/projects/{id}/folders` | `routes.py:66-67`（201） | `dispatch.py:419` | `service.add_folders(runtime, project_id, body: CreateFolders)` `service.py:169` | `schemas.py:91`；响应 `schemas.py:203` `Nodes` | write 事务 `service.py:170`；逐段创建于 `service.py:174-192` | 幂等：已存在文件夹保留，只在非 folder 冲突时整批回滚（`service.py:178-182`） |
| `project_add_assets` | `references.py:15`（摘要）+ `references.py:19-21` → `POST catalog/projects/{id}/references` | `routes.py:70-71`（201） | `dispatch.py:419` | `service.add_references(runtime, project_id, body: AddReferences)` `service.py:194`（事务内复用 `add_references_in_session:206`） | `schemas.py:140` `AddReferences` + `:125` `AssetReference`；响应 `Nodes` | write 事务 `service.py:195`；逐项失败记录 runlog 后重抛（`service.py:237-246`） | MCP 只发 `resource_name`/`name`（`references.py:17`），由后端 `AssetName` 解析（`service.py:216-225`） |
| `project_update_node` | `tree.py:197`（摘要）+ `tree.py:198`（GET node 视图）+ 可选 `tree.py:209`（GET 父节点）+ `tree.py:215`（`PATCH catalog/projects/{id}/nodes/{node_id}`） | `routes.py:60-61`、`:72-73` | `dispatch.py:419` | `service.read_projects`、`read_project`、`service.save_node(runtime, project_id, body: UpdateNode, node_id)` `service.py:128` | `schemas.py:121` `UpdateNode`（`NodeFields:95` 互斥 `parent_id`/`parent_path`，校验于 `schemas.py:100-104`）；响应 `ProjectNode`(179) | 2–3 次读事务 + 1 次写事务（`service.py:129`） | 父路径解析在 MCP 侧先读一次（`tree.py:205-213`），后端另有 `parent_path` 支持（`service.py:143-146`） |
| `project_remove_node` | `deletion.py:56`（摘要）+ `deletion.py:22`（GET node）+ `deletion.py:26-27`（`DELETE .../nodes/{node_id}`） | `routes.py:60-61`、`:74-75` | `dispatch.py:419` | `service.read_project`、`service.remove(runtime, project_id, node_id, expected_impact)` `service.py:248` | `NodePath`(76) + `DeleteRequest`(247)；响应 `Removal`(239) | 读/写各自事务 | `/` 被显式拒绝于 `deletion.py:70-71`（MCP）与 `tree.py:27-28`（`node_record`）；后端另查归属 `service.py:250-254` |
| `project_impact` | `tree.py:17`（摘要）+ `deletion.py:13-14` → `GET catalog/projects/{id}?path&view=impact` | `routes.py:60-61` | `dispatch.py:419` | `service.read_project(runtime, project_id, query: ProjectViewQuery(view='impact'))` `service.py:34` → `_impact` `service.py:84` | 响应 `schemas.py:207` `Impact`（`affected_folders`/`affected_references`/`impact_token`） | read 事务 | token 为 `sha256(project.id, target.id, target.revision, members)`（`service.py:85-90`），纯函数、无 DB |
| （无 MCP 消费者）`POST /catalog/projects/{id}/nodes` | — | `routes.py:37,68-69`（201, `CreateNode`） | `dispatch.py:419` | `service.save_node(runtime, project_id, body: CreateNode)` `service.py:128` | `schemas.py:118` `CreateNode`；响应 `ProjectNode` | write 事务 | 【事实】前端 `projects/api.ts` 与 MCP 均未使用；仅集成测试覆盖（`tests/integration/test_library_http_contracts.py:270,284`）。Step 09 清理候选 |

### 2.1 项目树 / 引用 / 乐观并发 / 删除确认 的实现位置

| 机制 | 实现位置 | 证据 | 定性 |
| --- | --- | --- | --- |
| 段名校验与规范化 | `assets/projects/tree.py:8-12`（`valid_segment`）、`:14-16`（`node_name`）、`:18-22`（`segments`） | 与 MCP 侧 `api/projects/views.py:29-31`（`valid_segment`）、`:45-48`（`logical_path`）重复 | 【事实】两份规范，语义不完全等价（MCP 额外限制长度 120、要求 `value == value.strip()`） |
| 路径解析 | `tree.py:24-33` `by_path`（缺节点抛 `LIBRARY_RECORD_NOT_FOUND`，stage `resolve_tree_node`） | `tree.py:29-32` | 【事实】唯一实现；测试断言 stage（`tests/integration/test_library_http_contracts.py:248-253`） |
| 父子关系/环检测 | `tree.py:35-47` `validate_parent`、`:67-92` `subtree`（父环/非 folder 父/断连 → `RECOVERY_REQUIRED`） | `service.py:130-132`、`:63` | 【事实】纯算法，无 DB、无 IO |
| 影响计数 | `tree.py:108-110` `impact`（folder 数 vs 引用数） | `service.py:256`、`:84-90` | 【事实】纯函数 |
| 影响 token（删除确认指纹） | `service.py:84-90` `_impact` | 排序 `members = sorted(...)` 保证确定性 | 【事实】后端唯一所有者；MCP 只透传（`deletion.py:44-51`） |
| 删除确认执行 | 后端 `service.py:257-262`（缺 token / token 不符 → `REVISION_CONFLICT`：`impact_confirmation_required` / `revision_mismatch`）；MCP `protocol/confirmations.py:22-36` | 两段式：MCP 会话态句柄 + 后端 token | 【事实】双保险，缺一不可 |
| 乐观并发（项目/节点） | `assets/catalog/rules.py:44-47` `revision(row, expected, stage)`；写入自增 `writes.py:15,26` | 调用点 `service.py:100-101`（更新项目）、`:137-138`（更新节点） | 【事实】期望修订号来自请求体 `revision`（`schemas.py:85-89`、`:121-123`） |
| 读取期并发保护 | `service.py:40-42`（`expected_project_id`）、`:56-61`（`expected_node_id`/`expected_node_revision`） | 查询字段 `schemas.py:56-58` | 【事实】续页期间目标变化返回 `REVISION_CONFLICT`（非 404） |
| 引用唯一性 | DB 唯一索引 `database/catalog_models.py:119-120`；应用层预检 `service.py:118-126`、`:144-148` | `details={"existing_path": ...}` | 【事实】应用层先给出可读路径，索引兜底 |
| 素材名解析 | `service.py:216-225`（`AssetName` → `CATALOG_MODELS`） | 未命中抛 `LIBRARY_RECORD_NOT_FOUND` | 【事实】MCP 依赖该行为（`references.py:28-31` 校验回执） |
| 级联删除顺序 | `writes.py:32-37`（反向删除，规避 SQLite cascade-depth） | 测试 `tests/backend/test_projects.py:57` | 【事实】与 `project_nodes` 自引用外键 `catalog_models.py:110` 配合 |

### 2.2 外部反向依赖（项目被谁引用）

| 引用方 | 证据 | 语义 |
| --- | --- | --- |
| 目录列表按项目筛选 | `assets/catalog/queries.py:349-363`（函数内延迟 import `projects.queries`） | 【事实】`project_name`/`project_id` 过滤素材列表；`by_name` 未命中即 `LIBRARY_RECORD_NOT_FOUND` |
| 素材/集合删除时清理项目引用 | `assets/library/writes.py:12,99`、`assets/library/managed_writes.py:7,14` → `projects.writes.unlink_resources:39-43` | 【事实】删除资产与删除项目引用必须在同一事务 |
| 导入时顺带建立项目引用 | `assets/imports/intake.py:44-63`（`add_references_in_session`）、`assets/imports/schemas.py:15,118`（复用 `LogicalPath`） | 【事实】导入失败不因项目关联失败回滚资源（`intake.py:60-63`） |

## 3 目标直连入口

装配建议：在 `host/mcp_runtime.py` 内与 `equipment_lookup:92-110` 并列新增工厂 `project_service(runtime)`，通过 `host/extension.py:87-93` 注入 `McpRuntime`，再沿 `host/mcp_runtime.py:182` → `mcp/server.py:83-86` → `mcp/server.py:69` → `register_projects(server, client, local)` 传递（与 `register_equipment(server, equipment, equipment_lookup)` 完全同构，`mcp/tools/equipment.py:14`）。不得放进 `src/astrophoto/mcp/`（`tests/packaging/test_library_architecture.py:79-99`），也不新增 `AstroPhotoRuntime.projects` 门面（`app.py:34-39` 现状是模块函数；包一层空壳违反「无必要包装」的仓库规则）。

| 拟新增的宿主能力方法 | 参数校验 | 实例校验 | 异常映射 | 线程与租约 |
| --- | --- | --- | --- | --- |
| `binding() -> str`（实例 id + 就绪判定） | 无入参 | 返回 `storage.workspaces.instance_id`（`storage/locations.py:66`），`storage is None` 时抛 `StorageError("STORAGE_NOT_OPEN")` | 就绪失败沿用 `dispatch.py:381` 的码；MCP 侧拼成 `INSTANCE_UNAVAILABLE: …`（保持 `mcp/api/status.py:103-119` 文案与 `NEXT_ACTION` 映射，`status.py:48-56`） | `with runtime.lifecycle.storage_request()`（`storage/lifecycle.py:321-333`）在 worker 内持有 |
| `read(instance_id, query: dict) -> dict`（覆盖 `project_list`/`project_get`/`project_impact`） | worker 内 `NamedProjectQuery`/`ProjectListQuery.model_validate(query)`；`ValidationError` → `StorageError("INVALID_REQUEST", details={"location":"query","validation_type":…})`，复用 `api/contract.py:117-151` 的转换形态 | `instance_id != storage.workspaces.instance_id` → `StorageError("TARGET_INSTANCE_MISMATCH")`（对齐 `dispatch.py:363-368` 与 `api/errors.py` 的 409 语义） | `service.read_projects` / `service.read_project` 的 `StorageError` 原样上抛（`REVISION_CONFLICT`、`LIBRARY_RECORD_NOT_FOUND`、`RECOVERY_REQUIRED`、`DATABASE_INVALID`） | `asyncio.to_thread(worker)`；租约在 worker 内进入（`host/mcp_runtime.py:96-98` 的注释即为此因：取消 await 不能提前释放） |
| `create(instance_id, body: dict) -> dict` | `CreateProject.model_validate`（`assets/projects/schemas.py:80`） | 同上 | 重名 → `REVISION_CONFLICT`（`service.py:103-107`，`details={"name":…}`） | 同上；写事务在 `service.py:93`，async 侧不得再开事务 |
| `update(instance_id, project_id, body: dict) -> dict` | `UpdateProject.model_validate`（`:85`），`revision` 必填由 `ExpectedRevision` 保证（`api/contract.py:77-82`） | 同上 | 修订冲突 → `REVISION_CONFLICT`（stage `update_project`） | 同上 |
| `create_folders(instance_id, project_id, body: dict) -> dict` | `CreateFolders.model_validate`（`:91`，1–1000 条） | 同上 | 非 folder 冲突 → `REVISION_CONFLICT`（`details={"path":…}`，`service.py:178-182`） | 同上 |
| `add_references(instance_id, project_id, body: dict) -> dict` | `AddReferences.model_validate`（`:140`；`AssetReference.resource_selector` `:128-137` 强约束二选一） | 同上 | 素材缺失 → `LIBRARY_RECORD_NOT_FOUND`（`details={"name":…}`）；逐项 runlog 由 `service.py:237-246` 负责 | 同上 |
| `update_node(instance_id, project_id, node_id, body: dict) -> dict` | `UpdateNode.model_validate`（`:121`） | 同上 | 节点缺失 → `LIBRARY_RECORD_NOT_FOUND`（`service.py:135-139`）；父非法 → `INVALID_LIBRARY_REFERENCE`（`tree.py:44-46`） | 同上 |
| `read_node(instance_id, project_id, path: str) -> dict` | `path` 走 `ProjectViewQuery.model_validate({"path":…,"view":"node"})` | 同上 | `/` 直接 `StorageError("INVALID_REQUEST")`（与 `tree.py:27-28` 语义一致，但由后端统一给出） | 同上 |
| `remove(instance_id, project_id, node_id: str | None, expected_impact: str | None) -> dict`（覆盖 `project_delete`/`project_remove_node`） | 无需 pydantic（参数已是标量）；`expected_impact` 透传 | 同上 | 缺 token → `REVISION_CONFLICT`（`reason=impact_confirmation_required`，`service.py:257-259`）；token 不符 → `REVISION_CONFLICT`（stage `delete_tree_node`）；节点不属于该项目 → `INVALID_LIBRARY_REFERENCE`（`service.py:250-254`） | 同上 |

补充约定（【建议】）：

- `binding()` 返回的仍是 `[str(client.base_url), instance_id]`，与现有 `status.target_binding` 返回形状一致（`mcp/api/status.py:108`）。这样分页句柄与确认句柄的 `target` 身份（`protocol/pagination.py:38-56`、`protocol/confirmations.py:22-36`）保持不变，已发出的 `continue_with`/`confirmation` 不会因本步失效。
- `StorageError` → `ToolError` 的文案映射按设备样板（`operations/equipment/records.py:35-41`：code + stage/reason_code 后缀）在 `operations/projects/*` 内做一次，不在宿主能力里做（宿主不拥有 Agent 侧措辞）。
- `service.read_projects`/`read_project` 需要 `runtime`（实际只用 `runtime.db`，`tests/backend/test_projects.py:14-21` 用 `SimpleNamespace(db=db)` 已证明），因此宿主能力可直接传 `storage`，不需要额外适配。
- 现状 MCP 一次 `project_update_node` 至少 3 次 HTTP；直连后建议把「解析目标节点 + 解析新父节点」合并为一次 `read_node` 或允许后端 `parent_path`（`service.py:143-146` 已支持），减少读事务。不要把这条写成新的共享接口。

## 4 文件与符号清单

| 动作 | 文件 | 行范围 | 符号 | 说明 |
| --- | --- | --- | --- | --- |
| 新增 | `src/astrophoto/host/mcp_runtime.py` | 92 附近（与 `equipment_lookup:92-110` 并列） | `project_service(runtime)` | 返回 9 个方法的窄能力对象；内部统一「worker + `storage_request` + 实例校验 + pydantic 解析 + 调 `assets/projects/service`」 |
| 修改 | `src/astrophoto/host/mcp_runtime.py` | 112-120（`McpRuntime.__init__`）、`182`（`create_http_app` 传参） | `McpRuntime.project_service` | 与 `equipment_lookup` 同列新增一个注入参数 |
| 修改 | `src/astrophoto/host/extension.py` | 87-93 | `McpRuntime(...)` 装配 | 传入 `project_service(runtime)` |
| 修改 | `src/astrophoto/mcp/server.py` | 44-47（`create_server` 签名）、`67-69`、`83-86` | `create_server`/`create_http_app`/`register_projects` | 增加 `project_service` 透传；`ProjectAPI` 装配点删除 |
| 修改 | `src/astrophoto/mcp/tools/projects.py` | 14（`register_projects` 签名）及 10 处转发（16/23/30/35/43/50/60/71/82/89） | `register_projects(server, client, local)` | 与 `register_equipment:14` 同构 |
| 修改 | `src/astrophoto/mcp/operations/projects/tree.py` | 16-42（`project_record`/`node_record`）、118-126、129-143、146-156、159-176、179-192、195-228 | 同名函数 | `client.call` → `local.*`；`project_read_result:59-112` 的 HTTP 回执校验降级为投影 |
| 修改 | `src/astrophoto/mcp/operations/projects/references.py` | 12-41（`add_assets`） | `add_assets` | 同上；`_UNCONFIRMED` 分支见 §6 |
| 修改 | `src/astrophoto/mcp/operations/projects/deletion.py` | 12-15（`impact`）、18-37（`remove`）、40-51、54-60、63-74 | `impact`/`remove`/`project_impact`/`_confirmed`/`delete_project`/`remove_node` | 同上；同时修 §6 的 `TypeError` |
| 修改 | `src/astrophoto/mcp/api/projects/views.py` | 10-26（`validate_project`）、`project_view:17-18` | `validate_project`/`project_view` | 【建议】只保留投影（`project_view`/`node_view`/`logical_path`），删除对外部回执的重复校验（`AGENTS.md`：不对已确认的内部契约重复检查）。`valid_node` 若仅服务回执校验则一并删除 |
| 删除 | `src/astrophoto/mcp/api/projects/client.py` | 1-8（整文件） | `ProjectAPI` | 直连后无消费者（`server.py:15,69` 是唯一生产消费者） |
| 保留 | `src/astrophoto/mcp/api/http.py` | `120-203` | `PublicHTTP`/`PublicAPI`/`HTTPSession` | `LibraryAPI`（`api/library/client.py:36`）、`EquipmentAPI`（`api/equipment/client.py:31`）、`CanvasClient`（`api/canvas.py:43`）、`WorkflowClient`（`api/workflow.py:58`）、`api/comfy.py:11` 仍依赖 |
| 保留 | `src/astrophoto/mcp/api/status.py` | 103-119 | `target_binding`/`inspect_host` | 设备库/画布/工作流工具仍用；项目域改走 `binding()` |
| 保留 | `src/astrophoto/assets/projects/*`、`assets/catalog/*`、`database/*` | 全部 | — | 本步不改后端契约（Step 06 只换 MCP 消费者） |
| 保留 | `src/frontend/src/features/assets/projects/api.ts` | 4-83 | 全部导出 | 浏览器仍走公开 HTTP（§1） |

### 4.1 Step 04 暂留依赖的解除点

| 暂留依赖 | 证据 | 本步解除方式 | 解除后可删 | 不能删的原因 |
| --- | --- | --- | --- | --- |
| 项目读取依赖素材投影 `view()` | `mcp/operations/projects/tree.py:9`（`from ...api.library.views import view`）、使用点 `:75` | 直连后 `service.read_project` 已返回后端 `catalog_view(..., detail=True)` 结构（`service.py:52-58`），MCP 只需按 MCP 字段裁剪 | `tree.py:9` 的 import（若 `view` 无其他 MCP 消费者） | `view` 仍被 `api/library/views.py:124`（`public()`）与 `tests/mcp/domains/library/test_catalog.py:10` 使用，函数本身不能删 |
| 项目域借道通用 HTTP 客户端 | `mcp/operations/projects/tree.py:17,29,139,148,164,183,215`、`deletion.py:13,26`、`references.py:19` | 换成注入能力的 `local.*` 调用 | `ProjectAPI` 与 `ProjectAPI.page/call/update` 的覆写（`api/projects/client.py:6-8`） | `PublicAPI.page/call/update`（`api/http.py:184-194`）仍被 `LibraryAPI` 使用 |
| 项目域借道 `PublicHTTP` 的实例头与探针 | `api/http.py:127-139`、`status.py:106-108` | 由 `binding()` 提供实例身份，去掉每个工具前的 `GET status` | 项目工具内的 `status.target_binding` 调用（`tree.py:118,133,160,180,196`、`deletion.py:41,55`） | `target_binding` 本身仍服务其他域（`mcp/operations/library/*`、`equipment/*`） |
| 素材侧的延迟 import（非 MCP 依赖，不在本步） | `assets/catalog/queries.py:351,358`（函数内 import `projects.queries`） | 本步不处理 | — | 属 Step 03/04 的 `catalog↔projects` 收敛范围（见 §6） |

## 5 测试清单

| 测试文件 | 用例或参数组 | 覆盖点 | 缺口 |
| --- | --- | --- | --- |
| `tests/backend/test_projects.py`（222 行，12 例） | `:41` 删除项目保留素材、`:57` 深树删除、`:73` 批量引用回滚、`:86` 引用唯一性与事务内解析、`:101` 影响与分页绑定身份、`:115` 视图序列化、`:124` 节点归属先于修订、`:136` 直接更新强制修订、`:151` 父环、`:178` 非 folder 父、`:195` 失败 stage、`:213` 后代顺序与父路径 | 服务层全部写路径与纯规则 | 无「宿主能力直连」入口用例；`service.remove` 缺 token 的 MCP 语义未在此覆盖（只有 `:73` 的批量引用回滚） |
| `tests/mcp/domains/projects/test_reads.py`（9 例） | `:21,31,37` 投影非法输入、`:46,67` 非法回执、`:77` 单请求读引用、`:101` 续页绑定项目与文件夹、`:136` 投影绑定文件夹、`:157` 引用身份校验 | MCP 投影与续页 | 直连后 `project_read_result` 的回执分支会消失，这 5 例需按新契约重写或删除 |
| `tests/mcp/domains/projects/test_writes.py`（12 例） | `:20,41` create 的未确认/拒绝、`:56,82` folders、`:110` add_assets、`:146,177` update 变更集、`:208,283` 节点更新回执、`:248,311` 移动、`:346` 带空格路径 | 回执校验与 `_UNCONFIRMED` 分支 | 全部围绕「外部 HTTP 回执」。直连后这些分支若无对应语义（§6）需整体重写 |
| `tests/mcp/domains/projects/test_deletion.py`（7 例） | `:19,30` 非法回执、`:45` 非法 JSON、`:56` 传输/服务器失败、`:69` 目标不匹配、`:79` 显式拒绝保留、`:90` 确认匹配状态机 | 删除确认与未确认语义 | **缺**：`project_delete` 不传 `confirmation` 的路径（§6 的 `TypeError`）；`:90` 只覆盖「有确认但过期/不匹配」 |
| `tests/mcp/domains/pagination/test_short_continuation.py` | `:70-74` 参数化（`project_list`/`project_get`）、`:152-163` monkeypatch `ProjectAPI.page/call` 与 `inspect_host`、`:164-166` 断言「隔离测试中出现意外 HTTP 即 fail」 | 续页短句柄 + 项目工具的出站形状 | 该「意外 HTTP 即失败」的写法是现有唯一的「无内部 HTTP」实测手段；Step 06 应把它扩展为对项目工具的全量断言 |
| `tests/integration/test_library_mcp.py` | `:170-203` 项目加引用钉住实例、`:204-222` 提交后响应失败 → `PROJECT_CREATE_UNCONFIRMED` | MCP→真实 aiohttp 宿主的实例钉住与未确认语义 | 直连后 `:181-190` 的 `ProjectAPI.call` 覆写失效，必须改为覆写宿主能力；`:204` 的「提交后响应失败」在进程内不可能自然发生（需人为注入序列化失败） |
| `tests/integration/test_library_http_contracts.py` | `:128-138` 请求体上限、`:244-253` 重名与 404 stage、`:256-292` 路径解析/排序/`POST nodes`/非法 limit | 公开 HTTP 契约（必须继续通过） | `POST /catalog/projects/{id}/nodes` 的唯一覆盖点；若 Step 09 删路由，此用例需同步删 |
| `tests/integration/test_photography_library.py` | `:55-70` 父环 → `RECOVERY_REQUIRED`、`:155-175` 未知 sort 与 children/descendants | 后端 read 视图边界 | 无 MCP 侧对应断言 |
| `tests/integration/test_unified_asset_removal.py` | `:55-90` 项目引用影响素材删除、`:224-244` 影响随项目变化、`:285-290` 多项目引用 | 资产删除 ↔ 项目引用的跨域一致性 | 与 Step 06 直连无直接关系，属回归基线 |
| `tests/integration/test_direct_import.py` | `:88-120` 导入项目关联失败不回滚、`:186-215` 目录按项目筛选 | `add_references_in_session` 复用 | 同上 |
| `tests/integration/test_mcp_runtime.py` | `:301-337` `equipment_lookup` 跟随单个活动实例、`:339-370` 读完成前保持占用 | **直连能力的既有样板用例** | 新增 `project_service` 的用例应放这里：实例不符、未开库、取消/关库竞争、参数校验 |
| `tests/packaging/test_library_architecture.py` | `:37-45`、`:79-99` | 分层检查（routes 不得碰 DB；mcp 不得 import sqlalchemy） | 无「MCP 工具不得发起内部 HTTP」的静态检查；Step 00 要求新增的架构检查尚未存在于本仓 |

## 6 冲突与风险

| 问题 | 证据 | 影响 | 建议 |
| --- | --- | --- | --- |
| `project_delete`/`project_remove_node` 缺 `confirmation` 时抛 `TypeError` 而非 `CONFIRMATION_REQUIRED` | `operations/projects/deletion.py:57-60`（`record = await confirm(...)` 后直接 `record['impact_token']`）+ `protocol/confirmations.py:23-28`（`not confirmation` 且 `not confirmed` 时 `return None`）；对比 `operations/equipment/deletion.py:25-31` 先显式抛两种错误 | Agent 未先 `project_impact` 就删项目 → 未捕获的 `TypeError`，FastMCP 包装成内部错误，丢失「先看影响再确认」的引导；`library/deletion.py:48` 还展示了 `record is not None` 的正确分支 | 【建议】本步顺手对齐设备样板：`_confirmed` 内先 `if not confirmation: raise confirmation_required(...)`、`if not confirmed: raise user_confirmation_required()`；测试补 `test_deletion.py` 一条用例 |
| 直连后 `write_result_unconfirmed` 语义整体失效 | `api/errors.py:66-70`（仅认 `HostResponseError.status>=500` 与 `NETWORK_ERROR:/TIMEOUT:/INVALID_RESPONSE:` 前缀）；直连调用抛的是 `StorageError`（`core/errors.py:23-29`），且写事务在 `service.py:93` 已提交或回滚完毕 | `PROJECT_CREATE_UNCONFIRMED` / `PROJECT_UPDATE_UNCONFIRMED` / `PROJECT_FOLDERS_UNCONFIRMED` / `PROJECT_REFERENCES_UNCONFIRMED` / `PROJECT_NODE_UPDATE_UNCONFIRMED` / `PROJECT_REMOVE_UNCONFIRMED` 六个分支（`tree.py:153-156,171-173,188-191,224-227`、`references.py:37-40`、`deletion.py:28-31,32-35`）在进程内变为不可达死代码；同时 `TARGET_INSTANCE_MISMATCH` 在设备域被当作「保留原错误」处理（`equipment/deletion.py:40`）的写法不能照搬 | 【建议】本步明确裁决其一：(A) 删除六个未确认分支与相关测试，改由「写事务已提交」这一事实保证幂等，并在工具说明中保留「写后回读」要求（`mcp/skills/astrophoto-management/SKILL.md:35` 已要求回读）；(B) 仅在回执投影失败（例如 MCP 侧 `project_view` 抛错）时保留一个统一的 `PROJECT_RESULT_UNCONFIRMED`。二者都需同步 `tests/mcp/domains/projects/test_writes.py`、`test_deletion.py`、`tests/integration/test_library_mcp.py:204-222`。该裁决应在实施前写入本 Feature 的决策记录 |
| `status.target_binding` 仍是每个项目工具的一次内部 HTTP 探针 | `operations/projects/tree.py:118-119,133,160,180,196`、`deletion.py:41,55` → `api/status.py:103-108`（`inspect_host` 打 `GET status`） | 计划要求 Step 06「检查所有管理工具及其探针无内部 HTTP」（`plan-01-delivery-steps.md:76` 验收段）；不解决则本步目标无法核销 | 【建议】用 §3 的 `binding()` 取代项目域的 `target_binding`；返回形状保持 `[base_url, instance_id]` 以免分页/确认句柄失效（`protocol/pagination.py:44-50`、`confirmations.py:32-34` 按 `target` 列表相等判定） |
| `project_create` 是唯一没有实例绑定的写工具 | `tree.py:146-156`：无 `target_binding`、`expected_instance=None`（其余 9 个工具都传 `target[1]`，见 `tree.py:124,139,164` 等） | 现状下 `POST catalog/projects` 只靠 `HTTPSession` 的 host 实例头（`api/http.py:76,129-131`）+ 目标 base_url；实例切换窗口内创建可能落到另一实例 | 【建议】直连后该不一致自动消失（`create(instance_id, body)` 强制实例校验）；同时在 §5 的直连用例中补「实例不符 → `TARGET_INSTANCE_MISMATCH`」 |
| `POST /catalog/projects/{id}/nodes` 无产品消费者 | `assets/projects/routes.py:37,68-69`；前端 `src/frontend/src/features/assets/projects/api.ts:4-83` 无该调用；MCP 10 工具无该调用；仅 `tests/integration/test_library_http_contracts.py:270,284` 使用 | 公开 API 面多一条无人使用的写路由（`CreateNode`，`schemas.py:118`） | 【建议】本步不动（保持公开契约）；在 Step 09 清理清单登记，删前需确认是否有外部脚本依赖 |
| 响应契约：直连绕过 `RouteSpec.serialize` 的严格输出校验 | `api/contract.py:154-159`（`OutputModel` `strict=True` + `exclude_unset=True` dump）；`schemas.py:145` `ProjectResult`(extra=forbid)；后端 `data()` 返回 `name_key` 被排除（`service.py:41`、`catalog/rules.py:33-35`）、时间戳本就是 `str`（`database/catalog_models.py:17-19`） | 直连后 MCP 拿到的是未序列化 dict：字段集合可能与现网 JSON 一致但不保证（新增列会直接外泄）；`project_view` 白名单（`api/projects/views.py:17-18`）成为唯一裁剪点 | 【建议】保留 MCP 侧白名单投影（`project_view`/`node_view`），不把 `ProjectRecord` 的字段集合当契约；若担心泄漏新增列，可保留一次 `ProjectView` 校验（成本极低），但不要保留两套校验 |
| 两套路径/节点规范并存 | 后端 `assets/projects/tree.py:8-22` 与 MCP `api/projects/views.py:29-31,45-48` 语义重叠但不等价（MCP 额外 120 长度与 `strip` 要求、`logical_path` 折叠空格） | 直连后 MCP 的 `logical_path` 会先改写用户路径再交给后端（`tree.py:205`、`references.py:16`），规范化责任分散在两处，容易出现「MCP 接受的路径后端拒绝」 | 【建议】`logical_path` 保留（MCP 需要 `'/Raw/Lights'` 归一化以匹配 `node_view` 拼接），但把 `valid_node`/`valid_segment` 降级为单一投影校验来源，不再解释为独立业务规范；后端 `tree.valid_segment` 仍是唯一拒绝者 |
| 每次 `project_update_node` 至少 3 次后端往返 | `tree.py:197,198,209`（摘要 + 目标节点 + 可选父节点）+ `:215` 写 | 直连后虽有改善（无 HTTP 序列化/探针），但仍是 4 次事务；Agent 侧一次「移动节点」成本偏高 | 【建议】按 §3 补充说明合并读取（后端已支持 `parent_path`，`service.py:143-146`），不改共享接口 |
| `assets` 内部 `catalog↔projects` 双向依赖未解 | `assets/projects/service.py:9`（依赖 `catalog.queries.view`）、`assets/catalog/queries.py:351,358`（依赖 `projects.queries`）、`assets/library/writes.py:12`（依赖 `projects.writes`） | Step 06 只解除 MCP 侧依赖；若误以为本步可消除该循环，Step 04/03 的收敛会被跳过 | 【建议】§4.1 已标注边界；本步不触碰 `assets/`，在 log.md 中记录该循环由 Step 03/04 承接 |
| 直连不得引入事件循环阻塞 | 现有同步服务在 `runtime.db.session` 内执行 SQLite 写（`database/manager.py:212` `BEGIN IMMEDIATE`） | 若在协程内直接调用 `local.*`（未 `to_thread`），会阻塞 MCP 事件循环并在 `BEGIN IMMEDIATE` 处长时间占用 | 【建议】所有 `project_service` 方法都按 `host/mcp_runtime.py:107-108` 采用「同步 worker + `asyncio.to_thread`」；租约在 worker 内进（`:96-98` 注释） |
| 项目工具与新能力的错误措辞归属 | 现网 MCP 文案在 `operations/projects/{tree,references,deletion}.py` 内拼装（如 `tree.py:156`、`references.py:40`、`deletion.py:31`） | 直连后 `StorageError.details`/`diagnostic` 可以直接透出 stage/reason（`core/errors.py:11-29`），与设备样板一致；若把措辞搬进宿主能力会让宿主承担 Agent 侧语义 | 【建议】宿主能力只做「校验 + 调用 + 原样上抛」；`ToolError` 组装留在 MCP 操作层 |

## 结论摘要

- 项目域后端已完整具备直连条件：10 条 RouteSpec 全部只是 `service.*` 的薄转发（`assets/projects/routes.py:9-46`），事务、规则、并发与删除指纹都在 `service.py` + `tree.py`；`AstroPhotoRuntime` 无 projects 属性（`app.py:34-39`），因此直连入口应调用域模块公开函数，而不是新增门面。
- Step 06 可删除的 MCP 管理类 HTTP 资产只有 `mcp/api/projects/client.py`（8 行）与 `tree.py:9` 的素材投影 import；`PublicHTTP`/`PublicAPI`、`target_binding`、`CanvasClient`、`WorkflowClient`、`LibraryAPI`、`comfy.py` 均仍有消费者（含 Step 07–09 未迁移工具），不能删。
- 三个必须在实施前裁决的点：未确认回执语义（§6 第 2 行）、`binding()` 是否本步提供（§6 第 3 行）、`project_delete` 的 `TypeError` 修复是否顺手完成（§6 第 1 行）。
