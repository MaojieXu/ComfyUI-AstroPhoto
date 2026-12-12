# Step 06 实施报告 · 完成项目树与引用业务

## 1. 范围与工作树

| 项 | 内容 |
| --- | --- |
| Step | 06（`project_list`、`project_get`、`project_create`、`project_update`、`project_delete`、`project_create_folders`、`project_add_assets`、`project_update_node`、`project_remove_node`、`project_impact`；累计 36 / 59） |
| 分支 | `main` |
| BEFORE | `c0dccf522d685e1542eee3cbff39a399068bb4a6`（`git rev-parse HEAD`，即 Step 05 提交「Bind import credentials to the source instance」） |
| 计划 | [step-06](../../step-06.md) §1–§3；链路核对参考 [report-s06](../plan/report-s06-projects.md)（其 §3/§4 的 `host/mcp_runtime.py::project_service` 方案已被 Step 02–05 确立的 `host/services/` 服务对象模式取代，见 §4） |
| 交付状态 | 实现与测试代码完成，全量 `pytest` 通过一次；**待 Codex 审查** |

开工时工作树已有他人改动，本步未触碰：`.agents/features/paused/refactor/2026-12-11_节点接口与扩展注册层重设设计/log.md` 的删除、未跟踪的 `.agents/features/active/refactor/2026-12-11_节点接口与扩展注册层重设设计/`、`2026-12-12_Core声明式节点与Preview重构/`、`2026-12-12_Workflow管理架构重构/`、`.agents/features/active/research/`。本步没有暂存、提交、推送或归档，`git diff --cached` 为空。

## 2. 文件清单

### 2.1 新增

| 文件 | 内容 |
| --- | --- |
| `src/astrophoto/host/services/projects.py` | `ProjectCalls`：`project_read`、`project_create`、`project_update`、`project_add_folders`、`project_add_references`、`project_update_node`、`project_remove`；统一 `services._invoke`（工作线程 + 存储租约 + 实例复核 + 声明输出归一），输入按 HTTP 同一套模型校验 |

### 2.2 修改（生产代码）

| 文件 | From → To |
| --- | --- |
| `host/services/__init__.py` | 挂 `self.projects = ProjectCalls(self)` |
| `mcp/server.py` | 删除 `ProjectAPI` 导入与 `ProjectAPI(url, transport, session=http)` 装配；`register_projects(server, services)` |
| `mcp/tools/projects.py` | `register_projects(server, client)` → `(server, services)`，10 处转发改传 `services`；`project_delete`／`project_remove_node` 说明补齐「必须先 `project_impact`，缺确认句柄会被拒绝」 |
| `mcp/operations/projects/__init__.py` | 新增本域错误格式化：`failure(exc)`（`safe_fields` + `path`/`existing_path` 有界引用 + stage/reason_code）、`unexpected_output(what)`、`unconfirmed(code, what, target)` |
| `mcp/operations/projects/tree.py` | `project_record`／`node_record` 改 `services.projects.project_read`；`list_projects` 用 `prepare_query`/`page_with_cursor` 保留短续页；`get_project` 保留 `project_read_result` 投影与目标身份核对；`create_project`／`update_project`／`create_folders`／`update_node` 改直连并保留六类未确认语义 |
| `mcp/operations/projects/references.py` | `services.projects.project_add_references`，保留回执数量、别名与资源身份核对 |
| `mcp/operations/projects/deletion.py` | `impact`、`remove`、`project_impact`、`_confirmed`、`delete_project`、`remove_node` 改直连；`_confirmed` 先拒绝缺句柄（`CONFIRMATION_REQUIRED`）与无同意（`USER_CONFIRMATION_REQUIRED`），消除原 `record['impact_token']` 的 `TypeError` |
| `mcp/api/projects/__init__.py` | 模块 docstring 去掉 client 描述 |

### 2.3 修改（测试、文档、清单）

`tests/integration/test_direct_services.py`、`test_library_http_contracts.py`、`test_library_mcp.py`；`tests/mcp/support.py`、`tests/mcp/domains/projects/{test_reads,test_writes,test_deletion}.py`、`tests/mcp/domains/pagination/test_short_continuation.py`、`tests/mcp/runtime/host_binding/{test_instance_guard,test_target_discovery}.py`、`tests/mcp/runtime/logging/test_log_handover.py`、`tests/packaging/test_mcp_service_boundary.py`；`docs/api/mcp/contracts.md`、`docs/api/mcp/examples.md`、`docs/api/inventory.json`（脚本重生成）、`docs/architecture.md`、`docs/development.md`、`docs/modules/mcp.md`、`.agents/skills/mcp-develop/SKILL.md`、`src/astrophoto/mcp/skills/astrophoto-management/SKILL.md`。

### 2.4 删除

| 文件或符号 | 依据 |
| --- | --- |
| `src/astrophoto/mcp/api/projects/client.py`（整文件） | `ProjectAPI` 的唯一生产消费者是 `mcp/server.py` 的装配；全仓 `rg ProjectAPI` 在本步后仅剩文档历史记录，测试与工具均已改直连 |

## 3. 10 个工具的实际调用链

共同点：`target_binding(services)` 取当前绑定（未注册返回 `HOST_NOT_BOUND`，未就绪返回 `INSTANCE_UNAVAILABLE` + 既有文案），随后 `services.projects.*` 经 `_invoke` 在 `asyncio.to_thread` 工作线程内进入 `lifecycle.storage_request()` 租约、比对 `storage.workspaces.instance_id`、调用 `assets.projects.service`、用 HTTP 同一套响应模型 `dump_output(declared_only=True)` 归一。零内部 HTTP。

| 工具 | 迁移前 | 迁移后 |
| --- | --- | --- |
| `project_list` | `status.target_binding` + `ProjectAPI.page("projects")`（含 `GET status` 探针）→ `GET catalog/projects` | `services.projects.project_read(instance, {'q','sort','limit','after'})` → `service.read_projects`；保留 `prepare_query`/`page_with_cursor` 短续页与 `project_view` |
| `project_get` | 每次 `GET catalog/projects?name&path&view&sort` + 回执校验 | `project_read(instance, query)`（`prepare_query` 保留游标校验与 `expected_project_id`／`expected_node_id`／`expected_node_revision`）→ `service.read_projects`；`project_read_result` 保留分页、项目/文件夹身份、素材引用身份与 `library.views.view` 投影 |
| `project_create` | **无实例绑定**，`POST catalog/projects` 仅靠 host 实例头 | `target_binding` → `project_read`… 不需要；`project_create(instance, {'name','notes'})` → `service.save_project`；实例不符在写前 `TARGET_INSTANCE_MISMATCH` |
| `project_update` | `GET` 摘要 + `PATCH catalog/projects/{id}` | `project_record`（`project_read` summary）+ `project_update(instance, id, {'revision', **changes})` → `service.save_project`；`changed`/`cleared` 仍按前后投影计算 |
| `project_delete` | 摘要 + 影响视图 + `DELETE` | `project_record` + `confirm`（会话态句柄、目标、期限、项目与路径）→ `remove(services, project, '/', instance, token)` → `project_remove(instance, id, None, token)` → `service.remove` |
| `project_create_folders` | 摘要 + `POST …/folders` | `project_record` + `project_add_folders(instance, id, {'paths'})` → `service.add_folders`；`created` 仍为后端返回的条目数（含中间目录） |
| `project_add_assets` | 摘要 + `POST …/references` | `project_record` + `project_add_references(instance, id, {'parent_path','assets'})` → `service.add_references`；逐项别名/资源身份与 `canonical_id` 核对保留 |
| `project_update_node` | 摘要 + 目标节点 + 可选父节点 + `PATCH …/nodes/{id}` | `project_record` + `node_record`（`project_read` view=node，按 id）+ 可选父节点读取（`logical_path` 归一后核对 folder）+ `project_update_node(instance, id, node_id, {'revision', **changes})` → `service.save_node`；回执核对 id/revision/parent/kind/resource/name |
| `project_remove_node` | 摘要 + 节点 + `DELETE …/nodes/{id}` | `project_record` + `confirm` + `remove(..., path, instance, token)` → `project_remove(instance, id, node_id, token)` → `service.remove`；`/` 仍被 MCP 与后端双重拒绝 |
| `project_impact` | 摘要 + `GET …?view=impact` | `project_record` + `project_read(instance, {'path','view':'impact'}, project_id)` → `service.read_project`；`impact_token` 留在确认句柄内，返回数量与 `confirmation` |

写入结果裁决（P-9）：`_invoke` 在 `commit_started` 之后把任何异常折成 `WriteUnconfirmed`，因此「已提交但回执不可信」统一进入 `PROJECT_*_UNCONFIRMED`；提交前的 `StorageError`（`REVISION_CONFLICT`、`LIBRARY_RECORD_NOT_FOUND`、`INVALID_LIBRARY_REFERENCE`、`RECOVERY_REQUIRED`、`INVALID_REQUEST`、`TARGET_INSTANCE_MISMATCH`、`STORAGE_NOT_OPEN`）原样按码返回；投影失败同样按未确认处理；任何路径都不重发，写工具每个调用最多一次实际提交（测试逐工具断言）。

## 4. 计划偏差与实现理由

1. **注入形态采用 `host/services/projects.py::ProjectCalls`（step-06 §3.1）**，而不是 [report-s06](../plan/report-s06-projects.md) §3/§4 写的 `host/mcp_runtime.py::project_service`。后者是 Step 04 之前的设计；Step 02–05 已确立「`HostServices` 下单域 `*Calls` + `_invoke`」模式，本步沿用，避免出现第二条注入链。报告 §3 的校验模型、实例复核、异常上抛与线程/租约结论仍然适用，已在实现中逐项核对。
2. **`ProjectQuery` 是 `Annotated[ProjectListQuery | NamedProjectQuery, Discriminator(...)]`**，不是 `BaseModel`，因此按名称读取的查询用 `TypeAdapter` 解析（`_PROJECT_QUERY`），字段名归属用 `NamedProjectQuery.model_fields`（它声明了两个变体的全部字段）。按 ID 读取用 `ProjectViewQuery` + `IdPath`/`NodePath` 校验路径参数，与 `assets/projects/routes.py` 一致。
3. **六类未确认码保留，触发条件改为直连语义。** 原 `write_result_unconfirmed` 依据 HTTP 5xx/`NETWORK_ERROR:`/`TIMEOUT:`/`INVALID_RESPONSE:` 前缀判定；直连后不存在这些传输分类，统一由 `WriteUnconfirmed`（提交已开始）或投影失败触发，文案与「先核对原项目、不要自动重发」不变。因此 `test_writes.py`/`test_deletion.py` 中 `NETWORK_ERROR`、`TIMEOUT`、`HTTP_500` 三个传输参数组收敛为一个「提交后未确认」参数组（详见 §5）。
4. **`project_impact` 不再返回后端的 `request_id`。** 该字段来自 HTTP 响应的信封，直连没有 HTTP 请求；Step 04/05 的素材工具直连后同样不再带出。e2e 断言由 `preview.pop('request_id')` 改为直接比对完整投影。
5. **`update_node` 删除 `if "parent_id" not in row` 检查。** `ProjectNode`（`FolderRecord`/`ReferenceRecord`）把 `parent_id` 声明为必填，`dump_output` 已在读回时验证；保留该分支即为对已确认内部契约的重复检查。回执侧的 `"parent_id" not in updated` 检查仍保留（覆盖 `missing_parent` 反例）。
6. **`update_project` 保留 `INVALID_ARGUMENT: provide at least one field to update`。** 该保护原在 `PublicAPI.update`，直连后由操作层承担；缺失时不会发起任何写入（新增用例断言写入次数为 0）。发现 HTTP `PATCH /catalog/projects/{id}` 的 `revision` 本就是可省略（`UpdateProject.revision: ExpectedRevision | MISSING`），MCP 侧始终提交读到的修订号，属两入口既有差异，本步未改变。
7. **`host/services/projects.py` 自带 `_body`/`_query` 校验辅助。** 与 `equipment.py::_parse`、`library.py::_body`、`imports.py::_body` 的既有分模块形态一致（各服务模块自持输入校验与 `INVALID_REQUEST` 详情），未跨模块引用私有辅助。
8. **`mcp/api/status.py` 保留不删。** 项目工具是 HTTP 发现入口（`status.target_binding`/`inspect_host`）的最后一批消费者；本步后该模块在生产代码中已无调用方，但 step-06 §2.4 明确把它（`inspect_host`）留给 Step 09 核对后清理，`mcp/api/http.py` 同样保留给画布/工作流工具。这里如实登记为「零生产消费者的待清理入口」，不在本步扩大删除范围。
9. **三个宿主发现/日志测试改换载体**（业务断言不变）：`test_target_discovery.py` 改为直接驱动 `api.status.target_binding`（不再有任何业务工具经 HTTP 发现）；`test_log_handover.py` 的 HTTP 工具样本由 `project_create` 改为仍走 HTTP 的 `canvas_command_status`；`test_instance_guard.py` 的实例头转发改挂 `PublicHTTP.request_object`，空游标反例改挂 `project_list` 直连。
10. **补一条公开 HTTP 路由用例。** 核对 10 条项目路由的独立覆盖时发现 `PATCH /catalog/projects/{id}` 已有 `test_photography_library.py:893–896` 的独立并发更新覆盖；在 `test_library_http_contracts.py` 新增 `test_project_update_route_keeps_revisions_and_error_stages`（改名、清空备注、修订冲突 stage/reason、无 revision 的既有行为）。其余 9 条路由已由 `test_library_http_contracts.py`、`test_photography_library.py`、`test_unified_asset_removal.py` 独立覆盖。
11. **清单与文档同步**：两个工具说明变化使 `docs/api/inventory.json` 需重生成（`uv run --frozen python scripts/api_inventory.py --output docs/api/inventory.json`，7 行差异）；`docs/modules/mcp.md` 迁移段落改为 36 个大工具并补充项目域说明与「管理类 HTTP 客户端已全部退出」。

## 5. 测试目标与旧断言承接

| 文件 | 收集数 | 变化与承接 |
| --- | ---: | --- |
| `tests/mcp/domains/projects/test_reads.py` | 41（前 40） | 纯投影反例全部保留（`project_view`/`node_view`/`node_record`/`project_record`/`project_read_result`）。HTTP 替身换成 `ProjectCalls`：引用读取改为一次服务调用 + 失败型 `MockTransport` 断言零 HTTP；续页用例改为断言 `project_read` 收到的 `expected_project_id`/`expected_node_id`/`expected_node_revision` 与实例；新增 `test_project_tools_refuse_a_host_without_the_shared_service`（`HOST_NOT_BOUND`，承接 `test_library_unavailable.py` 的同名断言风格） |
| `tests/mcp/domains/projects/test_writes.py` | 39（前 40） | 每个写工具：单次实际提交（`project_add_folders`、`add_references`、`project_update_node`、`project_create`、`project_update` 逐项断言）、实例固定、写前读取、未确认与明确拒绝分流。原 `NETWORK_ERROR`/`TIMEOUT`/`HTTP_500` 三个传输参数组由「`WriteUnconfirmed` → `*_UNCONFIRMED`」一组承接（直连不存在传输分类）。新增：`project_update` 无字段时拒绝且零写入、`test_every_project_write_reaches_the_service_once`（5 个写工具参数化）、`test_every_project_tool_answers_without_internal_http`（10 个工具在失败型 `MockTransport` 下全部完成，删除类返回 `CONFIRMATION_REQUIRED`） |
| `tests/mcp/domains/projects/test_deletion.py` | 17（前 13） | 保留：无效删除回执 5 组、节点身份不符、`TARGET_INSTANCE_MISMATCH`、确认句柄状态机（含过期/路径不符 → `CONFIRMATION_EXPIRED`）。承接与新增：`WriteUnconfirmed` → `PROJECT_REMOVE_UNCONFIRMED`、明确拒绝保留原码与 stage、**缺确认句柄**（`project_delete`/`project_remove_node` × `confirmed` 真假 4 组 → `CONFIRMATION_REQUIRED`，原先是 `TypeError`）、有句柄未同意 → `USER_CONFIRMATION_REQUIRED`、**原影响令牌失效** → `REVISION_CONFLICT`（且仅一次提交）、`/` 仍拒绝 |
| `tests/mcp/domains/pagination/test_short_continuation.py` | 12 | 项目两条列表参数化改注入 `ProjectCalls` 替身；保留「隔离测试中出现意外 HTTP 即 fail」并把实例断言扩展到项目调用；`ProjectAPI.page/call` 与 `project_record`/`inspect_host` 的 monkeypatch 删除 |
| `tests/mcp/support.py` | — | 新增 `ProjectCalls` 替身（含 `writes()` 与调用记录）并挂到 `HostServicesDouble.projects` |
| `tests/mcp/runtime/host_binding/test_instance_guard.py` | 3 | 实例头转发改挂 `PublicHTTP.request_object`；`import_status` 异 operation 用例保留；空游标反例改由 `project_list` 直连触发（断言 `page_with_cursor` 的 `INVALID_RESPONSE`） |
| `tests/mcp/runtime/host_binding/test_target_discovery.py` | 5 | 三个「未知宿主」文案与两个存储阶段文案改由 `api.status.target_binding` 直接驱动（不再有业务工具经 HTTP 发现），保留「不发 `/storage/open`」断言 |
| `tests/mcp/runtime/logging/test_log_handover.py` | 3 | 成功/失败 HTTP 工具样本改为 `canvas_command_status`，仍核对工具运行日志与传输日志共享 trace、参数不泄漏 |
| `tests/integration/test_direct_services.py` | 11（前 6） | 新增：项目调用拒绝异实例（stage `check_instance`）、关库 `STORAGE_NOT_OPEN`、body/query/path 三类 `INVALID_REQUEST` 详情、项目树完整往返（创建→读取→建目录→改名→影响→缺令牌拒绝→带令牌删除→`LIBRARY_RECORD_NOT_FOUND`）、**取消等待时租约保持**（暂停 `read_projects`，取消 await 后关库仍阻塞到释放） |
| `tests/integration/test_library_mcp.py` | 12（前 10） | `project_add_assets` 的实例钉住改为覆写 `services.projects` 并断言读一次、写一次且全部为原实例；`project_create` 回执损坏用例补 `services=` 并保留「HTTP 回读仅一条」；新增**创建绑定后切库**（伪造 `binding()` 返回另一实例 → `TARGET_INSTANCE_MISMATCH` 且无项目落库）与**删除项目后原素材仍可读取**（含缺确认句柄端到端拒绝、影响计数、`library_get` 与 HTTP 回读、源文件未变）；`test_mcp_logs_before_host…` 的离线期望改为 `HOST_NOT_BOUND`；大链路用例的 `project_impact` 断言去掉 `request_id` |
| `tests/integration/test_library_http_contracts.py` | 11（前 10） | 新增 `test_project_update_route_keeps_revisions_and_error_stages`，补充独立覆盖 `PATCH /catalog/projects/{id}`；原 10 项契约不变 |
| `tests/backend/test_projects.py` | 12 | 未改，全部通过（后端规则与事务不变） |
| `tests/packaging/test_mcp_service_boundary.py` | 22 | `MIGRATED_THROUGH = "06"`，`MIGRATION_PROGRESS["06"] = 36` 生效；工具体扫描覆盖 10 个项目工具 |

未删除任何有效业务断言；投影、分页、确认与错误码断言均在表内注明新载体。

## 6. 全量测试

```sh
uv run --frozen pytest -q -rs --junitxml=.artifact/mcp-integration/06/pi/results.xml
```

| 项 | 结果 |
| --- | --- |
| 退出码 | 0 |
| 收集 | 1738（BEFORE 基线 1726，来自 Step 05 的 `.artifact/mcp-integration/05/codex/final/results.xml`） |
| 通过 | 1679（BEFORE 1667，净 +12） |
| 失败 / 错误 | 0 / 0 |
| 跳过 | 59（与 BEFORE 相同：未设 `ASTROPHOTO_SIRIL_TEST_CLI`、`COMFYUI_TEST_URL`、备份卷） |
| 警告 | 1 条既有 Astropy `FITSFixedWarning`（`astropy/wcs/wcs.py:973`），与本步无关 |
| 结果文件 | `.artifact/mcp-integration/06/pi/results.xml`；stdout `.artifact/mcp-integration/06/pi/stdout.txt` |

本步净增 +12（`test_direct_services` +5、`test_library_mcp` +2、`test_library_http_contracts` +1、`test_deletion` +4、`test_reads` +1、`test_writes` −1）；Step 05 复核新增的 17 项已计入基线。

同一轮内的定向检查（非重复全量，用于编写测试）：`uv run --frozen ruff check src tests scripts __init__.py` 通过；`tests/mcp`（377）、`tests/packaging`（58）、`tests/integration`（393 通过 / 1 跳过）在本轮实现过程中分别通过。未执行前端命令（无前端改动）。

## 7. 未验证事项与待审查点

未完成或未验证：

- 真实宿主（8188）重启后的手工核对：创建项目 → 建文件夹 → 加引用 → 移动节点 → 查看影响 → 删除项目 → 确认素材仍在，以及用真实 MCP 客户端 `list_category_tools` 核对 10 个工具 Schema 未变。属本步交接范围之外（Codex 验收）。
- `mcp/api/status.py` 现为零生产消费者入口，按 step-06 §2.4 留给 Step 09；未在本步删除，也未新增覆盖生产调用方的用例。
- `issues.md`／`log.md` 的进度与问题登记由 Codex 维护；本报告不代写结论。

需要重点审查：

1. 六个未确认分支的收敛：`except WriteUnconfirmed` / `except StorageError` / `except ToolError` 的顺序与覆盖面，确认提交前拒绝不会被误报为未确认，且投影失败一定落在未确认。
2. `project_read` 的联合响应模型（`ProjectPage | ProjectView`，按 ID 时 `ProjectView`）在 `dump_output(declared_only=True)` 下选中的成员与 HTTP 序列化一致；`project_get` 的 `ReferenceDetails`→`view()` 投影字段未减少。
3. `project_remove` 的路径与令牌校验（项目删除传 `node_id=None`，令牌经 `DeleteRequest` 校验；节点删除走 `NodePath`）。
4. `_confirmed` 的两段前置检查与 `confirm()` 的重复校验是否会导致新的错误码分支（当前：缺句柄 → `CONFIRMATION_REQUIRED`，有句柄未同意 → `USER_CONFIRMATION_REQUIRED`，过期/不匹配 → `CONFIRMATION_EXPIRED`）。
5. `project_update` 与 `project_update_node` 仍各含两次（节点移动为三次）读取事务，是否接受为保持既有行为（未按 report-s06 建议合并为 `parent_path`）。
6. 台账与文档：`docs/api/inventory.json` 的两条说明变化、`docs/modules/mcp.md` 的 36 项描述、管理 Skill 的确认句柄说明是否与实际一致。
