# 报告 01：docs/api 契约调查（只读）

**模型披露**：PI_PROVIDER=opencode-go，PI_MODEL=deepseek-v4.1-flash，PI_REASONING_LEVEL=high。
**基线**：HEAD `d9807baf1a09e4c316ec3960fd224b04959b9551`，分支 `main`，仓库日期 2026-12-06，无 `.codegraph`（全部用 rg / read / 只读 Python 解析）。
**写入说明**：任务正文指定的文件名位于 `.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/`，已 `ls` 确认该目录下不存在 `report-01-docs-api.md`（仅 `guide_prompt.md`、`log.md`）；但运行器强制本次产物输出到 `subagent-artifacts/.../task-4.md`，故未向仓库写入任何文件。若需仓库内副本，请由具备写授权的主 Agent 直接落盘到 `report-01-docs-api.md`。
**方法标注**：全文用【主张】=文档声明，【事实】=代码实际行为，【测试】=测试覆盖，【推断】=推断/待核实。矛盾一律标「待核实」，不裁决产品行为。

---

## 1. 执行摘要

1. 生成链路是健康的：`docs/api/http/routes.md`（149 行路由表）与 8 个 `docs/api/mcp/<category>.md` 由 `scripts/api_inventory.py` + `scripts/render_api_reference.py` 从实时代码生成，并由 `tests/packaging/test_api_inventory.py` 做「注册表 ↔ inventory ↔ 渲染页 ↔ 示例」四段漂移对比。本次独立复核结果与之吻合：**149 条路由集合 0 差异**、**73 个工具名 0 差异**、**396 个 JSON Pointer 0 断链**、**235 个模型字段 0 实质差异**、**659 条站内链接 0 断链/断锚点**。生成页不是本次问题源。
2. 问题集中在**手写页**：`docs/api/README.md`、`docs/api/http/{README,contracts,examples}.md`、`docs/api/mcp/{README,contracts,examples}.md`（`examples.md`、`contracts.md`、两个 `README.md` 均不被生成器写入，见 `scripts/render_api_reference.py:58`、`:103-122`）。
3. 确认 3 个硬矛盾 / 事实不符：`version` 工具语义（API-01）、幽灵错误码 `FRAME_TYPE_REQUIRED`（API-02）、`mcp/examples.md` 16 个重复小节 + canvas/node 示例挂在「项目」组下（API-03）。
4. 确认 2 个**结构性文档缺口**：宿主私有实例路由镜像 `/astrophoto-instance/{uuid}/astrophoto/v1/**` 全仓无文档（API-04，且宿主内嵌 MCP 正是走这条路）；`inventory.json` 的 MCP 快照不含 4 个入口工具且 README 未声明（API-06）。
5. 2 项待核实：`contracts.md` 的「最多 256 条已确认取消记录」（API-05）未在 `mcp/src` 找到实现；`$defs` 冲突前缀命名未说明（API-07，属说明不足而非错误）。
6. 测试侧有一处真实空缺：`node_compare` 在 `tests/` 与 `mcp/tests/` 中**没有任何名称级引用**（API-11）；`workflow_{get,new,open,save,rename,delete}`、`equipment_set_archived`、`optical_train_set_archived` 同样无名称级引用（可能经间接路径覆盖）。

---

## 2. 覆盖统计

| 项 | 数值 | 说明 |
| --- | --- | --- |
| 文件数 | 17（16 md + `inventory.json`） | 任务描述为「16 个文件」，实际为 17（`docs/api/README.md`+`inventory.json`+`http/`4+`mcp/`11） |
| 总行数 | 33 074（md 8 027 + inventory.json 25 047） | `wc -l` |
| 逐字通读 | 6 个文件、约 1 480 行 | `api/README.md`(24)、`http/README.md`(27)、`http/contracts.md`(233)、`http/examples.md`(38)、`mcp/README.md`(26)、`mcp/contracts.md`(224)、`mcp/connection.md`(64)、`mcp/examples.md` 约 300/619、`mcp/projects.md` 75/607 |
| 机器全量核对 | 17/17 文件 | 路由集/工具集/JSON Pointer/链接锚点/示例入参/字段名/行号引用全部脚本化比对 |
| 未逐字通读 | `mcp/library.md`(2 286)、`equipment.md`(1 067)、`canvas.md`(744)、`workflow.md`(659)、`equipment_groups.md`(456)、`node.md`(105)、`projects.md` 余下、`http/routes.md` 余下 | 均为生成页，仅做结构与机器核对 |
| inventory.json | 100% 机器解析，未人工通读 | 见 §5 |

---

## 3. HTTP 契约核对表

核对方法：从 `astrophoto/**/routes.py`、`extension/siril/**` 抽取 `RouteSpec` / 原生路由（`astrophoto/api/routes.py:29-64` 汇总顺序）；与 `inventory.json` 集合比对；再用 ast 解析 Pydantic 类并按 MRO 展开字段比对 `$defs`。

| 分组（inventory 键） | 路由数 | docs 表行 | handler 存在 | 状态码 | 结论 |
| --- | --- | --- | --- | --- | --- |
| assets（宿主路径导入） | 6 | 6 | ✅ | ✅ | 一致 |
| library（素材记录/导入/受管文件） | 21 | 21 | ✅ | ✅ | 一致 |
| direct-import（浏览器直传） | 5 | 5 | ✅ | ✅ | 一致 |
| catalog（目录/校准/项目） | 28 | 28 | ✅ | ✅ | 一致 |
| equipment（设备+组合） | 26 | 26 | ✅ | ✅ | 一致 |
| storage | 29 | 29 | ✅ | ✅ | 一致 |
| status（含 `/diagnostics/export`） | 2 | 2 | ✅ | ✅ | 一致 |
| mcp（`/mcp`、`/mcp/retry`） | 2 | 2 | ✅ | ✅ | 一致 |
| canvas | 7 | 7 | ✅ | ✅ | 一致 |
| workflow（`/workflow/{status,jobs/{id}/cancel,artifacts/{id}}`） | 3 | 3 | ✅ | ✅ | 一致，但见 API-09 分组 |
| workflow_preview | 5 | 5 | ✅ | ✅ | 一致 |
| siril（`extension/siril/routes.py` + `preview_routes.py`） | 15 | 15 | ✅ | ✅ | 一致（条件注册，测试 `test_api_inventory.py:19-36` 覆盖基础/挂载两种注册表） |
| **合计** | **149** | **149** | **149/149** | — | 集合差集为空 |

关键实现对照：

- 前缀常量【事实】`astrophoto/api/routes.py:16` `BASE = "/astrophoto/v1"` 与 `docs/api/http/README.md:7`、`http/contracts.md:5` 一致。
- 通用错误封装【事实】`astrophoto/api/dispatch.py:154-208`（`StorageError`→`TARGET_INSTANCE_MISMATCH`；`Timeout`/SQLite busy→`STORAGE_BUSY`；其他 `OperationalError`→`DATABASE_INVALID`；`ENOSPC`→`INSUFFICIENT_DISK_SPACE`；`EACCES`→`STORAGE_PATH_UNWRITABLE`；兜底 `INTERNAL_STORAGE_ERROR`）与 `docs/api/http/README.md:16-20` 的描述逐条吻合。
- 状态码映射【事实】`astrophoto/core/error_catalog.py:86-93`（denied 403、not_found 404、conflict/uncertain 409、busy 423、limit 507、too_large 413、unavailable 503、internal 500、external/input 422）与 `docs/api/http/README.md:27`「403/404/409/422/423/503/507」一致；`INVALID_REQUEST` 默认 422 由 `astrophoto/api/errors.py:6-10` + `contract.py:139`（`invalid_request_status: int = 422`）保证，与 `http/contracts.md:142`「先返回 422 `INVALID_REQUEST`」一致。
- 正文上限【事实】`contract.py:137` `json_limit: int = 65536`；`inventory` 中 `/assets/import`、`/assets/import/preview` = 524 288（512 KiB）、`/library/direct-imports/preview` = 16 777 216（16 MiB），与 `docs/api/http/README.md:13` 一致；`PUT /library/direct-imports/{id}/files/{entry_id}` 的 `request_body="stream"` 与「上传流发送原始字节」一致。
- `request_id` 语义【事实】`dispatch.py:41-47`、`:126-127`（204 走 `X-Request-ID`，JSON 结果内联 `request_id`），与 `http/README.md:13`、`http/routes.md:3` 一致。
- 直传作业 ID = `preview_id`【事实】`astrophoto/assets/direct_imports/service.py:200-224`，与 `http/contracts.md:152` 一致。
- 对比视图几何【事实】`astrophoto/assets/fits.py:173-195`（`min(512,…)` 裁切，`full` 渲染 1 024），与 `mcp/contracts.md:218`「最长边最多 1 024、中心/四角 512×512」一致（此前怀疑缺失，已定位）。
- `{resource}` 允许值【事实】`astrophoto/assets/catalog/schemas.py:18`（`Resource` 四种）+ `:29-30`（`ListingPath` 额外允许 `"assets"`），与 `http/contracts.md:172`「`assets` 仅用于跨类型列表」一致。

示例页可执行性（`docs/api/http/examples.md`，38 行）：

- 【主张】`:9-21` 依赖 `X-AstroPhoto-Local: 1`、`Sec-Fetch-Site: same-origin`、`Content-Type: application/json`。【事实】`astrophoto/api/security.py` 中 `direct_local_request` 判定回环与 Fetch Metadata，字段名需核对 `security.py:1-56`（本次未逐行读完 `security.py`，见 §8）。
- 【主张】`:11` 项目查询 `?path=/&view=impact`。【事实】`projects/routes.py:57-75` 有 `query_model=schemas.ProjectViewQuery`，`mcp/src/astrophoto_mcp/operations/projects/deletion.py:14` 用 `params={"path": path, "view": "impact"}`，一致。
- 【主张】`:26` 导入示例含 `settings_revision` 与 `catalog`。【事实】`astrophoto/assets/imports/schemas.py` 的 `ImportPreview` / `ImportSubmission`（`$defs` 字段核对通过），一致。
- 未发现不可执行/过期示例。

---

## 4. MCP 工具核对表

工具全集的三个来源对齐结果：

- 【事实】源码注册：`mcp/src/astrophoto_mcp/tools/**` 中 `@server.tool` 业务函数 71 个 + `discovery.py:44-72` 入口 3 个（`list_tool_categories`/`list_category_tools`/`call_tool`）+ `server.py:90-101` 的 `connect` + `tools/status.py:15-27` 的 `version`/`connection_status` = **77 个已注册工具**。
- 【事实】`inventory.json` `mcp.local`：8 类 **73 个**（71 业务 + `version`/`connection_status`）；入口 4 个（含 `connect`）不在快照内（`scripts/api_inventory.py:96-111` 只按分类列举；分类函数 `discovery.py:19-31` 对入口名返回 `None`）。
- 【主张】`docs/api/mcp/README.md:13-22` 列 8 类，与 `discovery.py:8-16` 的 `DESCRIPTIONS` / `category_for` 分类规则一致（`optical_train_*`→`equipment_groups`、`node_search`/`node_describe`→`canvas`、`node_*`→`node`、`artifact_get`→`workflow`）。
- 【测试】`tests/packaging/test_api_inventory.py:88-118` 断言 inventory 的工具名/输入 Schema/输出 Schema/描述/注解与运行时一致；`:143-160` 断言每个工具都有示例且示例通过 `Draft202012Validator`；`:120-127` 断言每个工具在分类页有 `## \`name\``、有 Schema JSON、在 `contracts.md` 有表格行、且分类页链接到 `examples.md#<name>`。

逐工具（代码行 = `inventory.source_line`，已脚本核验 73/73 命中 `def <name>`；测试列 = 静态文本引用命中的测试文件）：

| 分类 | 工具 | 分类页/契约/示例 | 代码 | 测试 |
| --- | --- | --- | --- | --- |
| connection | `version` | connection.md:5 / contracts.md:15 / examples.md:99 | status.py:18 | test_version, test_versions |
| connection | `connection_status` | connection.md:37 / contracts.md:16 / examples.md:107 | status.py:23 | test_connection_status, test_disclosure, test_target_discovery |
| equipment | `equipment_list` | equipment.md:5 / :22 / :125 | equipment.py:16 | test_equipment, test_equipment_names, test_http_sessions, test_short_continuation |
| equipment | `equipment_get` | equipment.md:94 / :23 / :133 | equipment.py:25 | test_equipment, test_equipment_api, test_equipment_names, test_equipment_public_api, test_photography_library |
| equipment | `equipment_preset_list` | equipment.md:137 / :26 / :7 | equipment.py:30 | test_equipment_names, test_equipment_public_api |
| equipment | `equipment_deletion_impact` | equipment.md:176 / :27 / :12 | equipment.py:35 | test_equipment, test_equipment_api, test_equipment_public_api |
| equipment | `equipment_preset_deletion_impact` | equipment.md:215 / :28 / :17 | equipment.py:40 | test_equipment_names, test_equipment_public_api |
| equipment | `equipment_preset_create` | equipment.md:260 / :29 / :22 | equipment.py:45 | test_equipment_names, test_equipment_public_api |
| equipment | `equipment_preset_delete` | equipment.md:390 / :30 / :27 | equipment.py:50 | test_equipment_names, test_equipment_public_api |
| equipment | `equipment_create` | equipment.md:450 / :31 / :141 | equipment.py:57 | test_equipment, test_equipment_api, test_management_skill |
| equipment | `equipment_update` | equipment.md:718 / :32 / :149 | equipment.py:68 | test_equipment_api, test_equipment_public_api, test_agent_direct_rules |
| equipment | `equipment_set_archived` | equipment.md:972 / :33 / :157 | equipment.py:80 | **无名称级引用** |
| equipment | `equipment_delete` | equipment.md:1015 / :34 / :165 | equipment.py:85 | test_equipment, test_equipment_api, test_equipment_public_api |
| equipment_groups | `optical_train_list` | equipment_groups.md:5 / :37 / :173 | equipment_groups.py:14 | test_equipment, test_equipment_api, test_short_continuation |
| equipment_groups | `optical_train_get` | :76 / :38 / :181 | :21 | test_equipment, test_equipment_api |
| equipment_groups | `optical_train_create` | :158 / :41 / :189 | :31 | test_equipment_api, test_equipment_names, test_equipment_public_api |
| equipment_groups | `optical_train_update` | :260 / :42 / :197 | :44 | test_equipment_api, test_equipment_names, test_equipment_public_api |
| equipment_groups | `optical_train_set_archived` | :361 / :43 / :205 | :57 | **无名称级引用** |
| equipment_groups | `optical_train_deletion_impact` | :119 / :39 / :32 | :26 | test_equipment_api, test_equipment_public_api |
| equipment_groups | `optical_train_delete` | :404 / :44 / :213 | :62 | test_equipment_api, test_equipment_public_api |
| library | `library_list` | library.md:5 / :64 / :223 | library/assets.py:17 | test_catalog, test_catalog_pagination, test_contracts, test_library_mcp |
| library | `library_get` | :315 / :65 / :231 | :49 | test_contracts, test_library_mcp, test_photography_library |
| library | `library_update` | :354 / :66 / :279 | :58 | test_contracts, test_library_mcp |
| library | `library_batch_update` | :620 / :67 / :37 | :86 | test_contracts |
| library | `library_apply_preset` | :861 / :68 / :42 | :101 | test_catalog, test_contracts |
| library | `library_list_subframes` | :909 / :69 / :239 | library/subframes.py:14 | test_contracts, test_library_mcp, test_short_continuation |
| library | `library_inspect_folder` | :966 / :70 / :247 | :26 | test_contracts, test_short_continuation |
| library | `library_import` | :1022 / :71 / :255 | library/imports.py:13 | test_contracts, test_imports, test_import_recovery, test_library_mcp |
| library | `library_import_status` | :1363 / :72 / :263 | :49 | test_contracts, test_imports, test_import_recovery |
| library | `library_add_subframes` | :1400 / :73 / :271 | :58 | test_contracts, test_library_mcp |
| library | `library_batch_remove_subframes` | :1451 / :74 / :47 | library/deletion.py:16 | test_contracts, test_deletion |
| library | `library_batch_remove` | :1524 / :75 / :52 | :25 | test_contracts, test_deletion |
| library | `library_deletion_impact` | :1583 / :76 / :287 | :31 | test_contracts, test_photography_library, test_unified_asset_removal |
| library | `library_remove` | :1651 / :77 / :287 | :40 | test_contracts, test_library_mcp, test_photography_library |
| library | `library_remove_subframe` | :1705 / :78 / :295 | :45 | test_contracts, test_library_mcp, test_unified_asset_removal |
| library | `library_find_calibration` | :1785 / :79 / :303 | library/calibration.py:16 | test_contracts, test_library_mcp |
| library | `library_find_import_calibration` | :1873 / :80 / :57 | :34 | test_calibration, test_contracts |
| library | `library_bind_calibration` | :2087 / :81 / :311 | :46 | test_calibration, test_contracts, test_library_mcp |
| library | `library_unbind_calibration` | :2153 / :82 / :319 | :54 | test_contracts, test_library_mcp |
| library | `library_batch_calibration` | :2214 / :83 / :62 | :62 | test_calibration, test_contracts |
| projects | `project_list` | projects.md:5 / :131 / :329 | projects.py:16 | test_contracts, test_library_mcp, test_short_continuation |
| projects | `project_get` | :64 / :132 / :337 | :23 | test_contracts, test_library_mcp, test_reads |
| projects | `project_create` | :128 / :133 / :345 | :30 | test_contracts, test_library_mcp, test_runlog, test_writes |
| projects | `project_update` | :180 / :134 / :353 | :35 | test_contracts, test_library_mcp, test_writes |
| projects | `project_delete` | :239 / :135 / :361 | :43 | test_contracts, test_deletion, test_library_mcp |
| projects | `project_create_folders` | :293 / :136 / :369 | :50 | test_contracts, test_library_mcp, test_writes |
| projects | `project_add_assets` | :346 / :137 / :377 | :60 | test_contracts, test_library_mcp, test_writes |
| projects | `project_update_node` | :429 / :138 / :385 | :71 | test_contracts, test_library_mcp, test_writes |
| projects | `project_remove_node` | :504 / :139 / :393 | :82 | test_contracts, test_deletion, test_library_mcp |
| projects | `project_impact` | :564 / :140 / :401 | :89 | test_contracts, test_deletion, test_library_mcp |
| canvas | `canvas_list_sessions` | canvas.md:5 / :163 / :409 | canvas.py:71 | test_disclosure |
| canvas | `canvas_get` | :34 / :164 / :415 | :76 | test_disclosure, test_entry_handshake |
| canvas | `canvas_find_nodes` | :88 / :165 / :421 | :83 | test_disclosure |
| canvas | `node_search` | :159 / :166 / :427 | :95 | test_disclosure |
| canvas | `node_describe` | :220 / :167 / :433 | :101 | test_disclosure |
| canvas | `canvas_apply` | :269 / :168 / :439 | :106 | test_canvas_selection, test_disclosure, test_http_sessions |
| canvas | `canvas_command_status` | :615 / :169 / :445 | :121 | test_disclosure |
| canvas | `canvas_list_subgraphs` | :652 / :170 / **:451 无 JSON** + :525 | :126 | test_disclosure |
| canvas | `canvas_open_subgraph` | :694 / :171 / **:455 无 JSON** + :531 | :131 | test_disclosure |
| workflow | `workflow_list` | workflow.md:5 / :181 / **:459 无 JSON** + :537 | workflow.py:16 | test_canvas_api |
| workflow | `workflow_get` | :92 / :182 / **:463** + :543 | :23 | **无名称级引用** |
| workflow | `workflow_new` | :142 / :183 / **:467** + :549 | :28 | **无名称级引用** |
| workflow | `workflow_open` | :184 / :184 / **:471** + :555 | :33 | **无名称级引用** |
| workflow | `workflow_save` | :232 / :185 / **:475** + :561 | :38 | **无名称级引用** |
| workflow | `workflow_rename` | :295 / :186 / **:479** + :567 | :45 | **无名称级引用** |
| workflow | `workflow_delete` | :361 / :187 / **:483** + :573 | :52 | **无名称级引用** |
| workflow | `workflow_import` | :421 / :188 / **:487** + :579 | :59 | test_canvas_api, test_workflow_tools |
| workflow | `workflow_run` | :481 / :189 / **:491** + :585 | :65 | test_workflow_tools, test_workflow_execution_api |
| workflow | `workflow_status` | :533 / :190 / **:495** + :591 | :70 | test_workflow_tools, test_workflow_execution_api |
| workflow | `workflow_cancel` | :587 / :191 / **:499** + :597 | :75 | test_workflow_tools |
| workflow | `artifact_get` | :624 / :192 / **:503** + :603 | :80 | test_workflow_tools |
| node | `node_inspect` | node.md:5 / :216 / **:507** + :609 | node_tuning.py:15 | test_canvas_api |
| node | `node_compare` | node.md:52 / :217 / **:511** + :615 | :20 | **无名称级引用** |

> 加粗行号表示 `examples.md` 中该工具的第一处出现**没有 JSON 代码块**（见 API-03）；`canvas_open_subgraph` 的契约行号按 `mcp/contracts.md:171`。

参数级核对（示例 JSON × 运行时 Schema）：77 个示例块全部通过「必填齐全 / 无多余字段 / 枚举合法」检查，0 违例；`mcp/README.md:7-9` 的 `{"name":"library_list","arguments":{"limit":10}}` 合法（`limit` 1–100）。

【测试】MCP 侧覆盖分布（静态命名引用）：`mcp/tests/domains/{equipment,library,projects,workflow,canvas,pagination}` 覆盖对应域；`mcp/tests/protocol/{discovery,connection}` 覆盖分类披露与连接；`mcp/tests/runtime/**` 覆盖身份/发现/日志。缺口见 API-11。

---

## 5. inventory.json 一致性

| 检查项 | 结果 |
| --- | --- |
| 结构 | `{http: 12 组 149 条, http_schemas: {$defs: 238, models: 158}, mcp: {local: 8 类 73 条}}` |
| 路由 ↔ `docs/api/http/routes.md` | 集合完全相等（149 对 149，双向差集为空）；成功码列逐条一致 |
| 路由 handler ↔ 源码 | 149/149 在标注源文件中存在同名 `def`/`class` |
| `models` ↔ `$defs` 引用 | 396 个 `#/http_schemas/...` 引用全部可解析（含 `%20`/`~1` 转义解码），0 断链 |
| `$defs` 使用率 | 238/238 被引用，无死条目 |
| `$defs` 字段 ↔ 源码类字段 | 以 ast+MRO 解析 235 个模型：0 实质差异；差异仅为 `model_config`/校验器名（不入 Schema）与 2 处**故意别名**：`DeviceQuery.kind`→`type`（`equipment/devices/schemas.py:12`）、`StorageCapabilities.import_`→`import`（`storage/schemas.py:20`） |
| MCP 工具名 | 73/73 与源码函数名一致（无缺漏、无多余、无重命名） |
| MCP `source`/`source_line` | 73/73 指向真实 `def <name>`（容差 ±2 行内命中） |
| 可解析性 | 文件为合法 JSON（`json.load` 成功） |

结论：`inventory.json` 与 HEAD 代码一致，可作为现状基线。

---

## 6. 重复与断链

断链/断锚点：`docs/api/**/*.md` 共 659 条站内链接（含指向源码与测试的相对路径），**0 条缺失文件、0 条失效锚点**（脚本按「去标点归一化」比对目标文件全部标题；交叉验证 `tests/packaging/test_document_navigation.py:19-52` 使用严格 slug 规则）。命中一条跨目录链接 `http/contracts.md:170` → `../../README.md#领域`，目标 `docs/README.md:30` `## 领域` 存在。

重复内容清单（均为「同一契约在两处维护」，非硬冲突）：

| 重复项 | 位置 A | 位置 B | 风险 |
| --- | --- | --- | --- |
| 149 条路由清单 | `http/routes.md`（生成，含 handler/字段模型） | `http/contracts.md` 三张表（手写，含语义） | 加一条路由需两处补齐（`test_api_inventory.py:120-127` 强制） |
| 73 个工具行 | `mcp/<category>.md`（生成，含 Schema） | `mcp/contracts.md` 表格（手写） | 同上（`:120-127` 强制） |
| 8 类分类名 | `mcp/README.md:15-22` | `discovery.py:8-16` `DESCRIPTIONS` | 文案独立维护，可能语义漂移（当前一致） |
| `version` 语义 | `mcp/contracts.md:15` | `mcp/connection.md:7` + `tools/status.py:19` | **已漂移，见 API-01** |
| 16 个 B 端工具小节 | `mcp/examples.md:451-514`（无 JSON） | `mcp/examples.md:525-618`（有 JSON） | **重复标题+锚点歧义，见 API-03** |
| 存储状态字段 | `http/contracts.md:31` | `src/astrophoto/system/schemas.py`（生成页 `routes.md` 字段模型） | 手写枚举需跟代码（当前一致） |
| 状态码总表 | `http/README.md:27` | `core/error_catalog.py:86-93` | 当前一致 |

路径字符串重复度：10 条路径在 docs/api 中出现 ≥3 次（如 `/catalog/{resource}/{id}` 4 次、`/equipment/{id}` 3 次），属「路由表 + 契约表 + 示例」的正常冗余。

---

## 7. 冲突清单

> 每条给出双方路径行号、影响、证据与不确定性、可选方案与代价。除特别说明，均未裁决产品行为。

### API-01 `version` 工具语义自相矛盾（已确认）— 高优先级（低成本）

- 【主张 A】`docs/api/mcp/contracts.md:15`：「`version` ｜ 返回 Extension 单一版本。」
- 【主张 B】`docs/api/mcp/connection.md:7`（生成，取自 docstring）：「Return the installed MCP package version (not the remote extension version).」
- 【事实】`mcp/src/astrophoto_mcp/tools/status.py:15-20`：返回 `{"name": "astrophoto-mcp", "version": __version__}`，`__version__` 来自 `mcp/src/astrophoto_mcp/__init__.py`（MCP 包本体）。宿主扩展版本从 `GET /status` 的 `extension` 字段读取（`astrophoto/system/status.py:72`、`schemas.py:53`）。
- 影响：Agent 可能把 MCP 包版本当作扩展版本汇报给用户；两页互相打脸，读者无从判断。
- 证据强度：强（代码 + 生成页 + docstring 三方一致，只有 contracts.md 偏离）。
- 可选方案：(a) 改 `contracts.md:15` 为「返回 MCP 包名与版本；扩展版本见 `GET /status`」；(b) 反向改代码（不建议，会与生成页/测试描述冲突）。代价：(a) 1 行改动 + 无测试联动。

### API-02 幽灵错误码 `FRAME_TYPE_REQUIRED`（已确认）— 中优先级

- 【主张】`docs/api/mcp/contracts.md:111`：「`library_find_calibration` … 未知组帧类型返回 `FRAME_TYPE_REQUIRED`。」
- 【事实】全仓（`astrophoto/`、`extension/`、`mcp/src/`、`frontend/src/`、`tests/`、`mcp/tests/`）仅此一处出现该字符串（`rg -F`）。实现上 `library_find_calibration` 走 `GET /catalog/calibration_master?collection_name=…&master_type=…`（`mcp/src/astrophoto_mcp/operations/library/calibration.py:21-50`），帧类型由后端过滤，未见需要前端抛错的分支；宿主 `error_catalog.py` 亦无此码。
- 影响：文档承诺了一个调用方永远收不到的错误码；若真实场景需要「必须传 master_type」，则是**实现缺失**而非文档错误 —— 二者需产品判断。
- 证据强度：中（「文档独有」确定；「应删除」还是「应实现」待核实）。
- 可选方案：(a) 删除该句；(b) 若确认行为需要，改为实际错误码（如 `INVALID_REQUEST`）并补实现/测试。代价：(a) 1 行；(b) 需改动 `operations/library/calibration.py` + `mcp/tests/domains/library/test_calibration.py`。

### API-03 `mcp/examples.md` 16 个标题重复且首份无 JSON（已确认）— 中优先级

- 【主张】`docs/api/mcp/examples.md:68`：「每个小节只演示一个工具 … 自动检查入参符合运行时 Schema。」`docs/api/mcp/README.md`/生成页统一链接 `examples.md#<tool-with-dashes>`。
- 【事实】`examples.md` 共 93 个 `###` 标题、16 个重复标题：
  - 无 JSON 的首份：`canvas-list-subgraphs`:451、`canvas-open-subgraph`:455、`workflow-list`:459、`workflow-get`:463、`workflow-new`:467、`workflow-open`:471、`workflow-save`:475、`workflow-rename`:479、`workflow-delete`:483、`workflow-import`:487、`workflow-run`:491、`workflow-status`:495、`workflow-cancel`:499、`artifact-get`:503、`node-inspect`:507、`node-compare`:511。
  - 有 JSON 的第二份（位于 `## 工作流、子图与节点示例`:515 之下）：525–618。
  - 附带结构问题：`canvas-*` / `node-*` 首份落在 `## 项目`:327 标题之下（`## 项目` 直到 `:515` 才结束），分类分组与 README/契约页不一致。
- 影响：Markdown 锚点解析到**第一处**，即 16 个「隔离调用与结果核对」链接全部落到无 JSON 的散文段；`test_api_inventory.py:143-160` 因 `{name: json}` 字典后值覆盖而未报错（测试盲区）。
- 证据强度：强。
- 可选方案：(a) 删除 `:451-514` 的散文重复段，把散文并入 `:525-618` 的 JSON 小节，并把 canvas/node 段落归入新的 `## 在线画布` / `## 单节点调参` 分组；(b) 反向：保留散文、把 JSON 移到各自小节——但生成页假设「示例紧跟标题」。代价：(a) 约 64 行删除 + 少量搬迁，`test_rendered_reference_is_up_to_date` 不涉及（非生成页）。

### API-04 私有实例路由镜像 `/astrophoto-instance/{uuid}/astrophoto/v1/**` 无任何文档（已确认，待核实设计意图）— 中高优先级

- 【主张】`docs/api/README.md:5`：「MCP 通过公开 HTTP 接口操作业务数据」；`docs/api/http/routes.md:3`：「本页从实际宿主路由表生成」。
- 【事实】`astrophoto/api/routes.py:84-90`：当 `runtime.mcp` 存在时，除 `group=="mcp"` 与 `/canvas/socket` 外，**每条路由都在 `runtime.mcp_route_prefix + path` 上再注册一份**，并要求 `X-AstroPhoto-Agent: 1` + `X-AstroPhoto-Runtime-ID` 单值匹配（`:96-104`）。前缀由 `astrophoto/host/bootstrap.py:29` 生成：`f"/astrophoto-instance/{uuid4()}"`。宿主内嵌 MCP 正是通过该前缀访问：`astrophoto/host/extension.py:78` 传 `route_prefix`，`mcp/src/astrophoto_mcp/api/http.py:99-101` 在 `route_prefix` 存在时把它拼到 `astrophoto/v1/...` 之前；日志层专门做了脱敏（`api/http.py:23-34`）。
- 为何文档缺：`scripts/api_inventory.py:29-31` 用 `SimpleNamespace(processing_bundle=bundle)` 注册路由，没有 `mcp` 属性 ⇒ `getattr(runtime,"mcp",None)` 为 `None` ⇒ 私有前缀分支不产生，`inventory.json` 天然看不到这些路由。
- 影响：外部读者从 docs/api 无法得知「宿主内嵌 MCP 与浏览器前端走的不是同一组 URL」，也无法解释 403 `UNAUTHORIZED`（`routes.py:102`）与 `X-AstroPhoto-Agent` 头；`docs/api/http/contracts.md:192` 仅暗示「自动发现模式携带已绑定的宿主实例标识」。
- 证据强度：强（代码确定）；**待核实**：是否有意不公开（安全边界）。
- 可选方案：(a) 在 `http/README.md` 加 3–5 行「实例前缀镜像」说明（不列具体 UUID，仅描述规则与所需头）；(b) 让提取器带一个 dummy `mcp` 以在 inventory 中列出镜像路由 —— 代价高（路径含随机 UUID，需占位化，可能泄露内部约定）；(c) 维持现状并在文档显式声明「镜像路由不公开」。代价：(a) 最小。

### API-05 「最多 256 条已确认取消记录」未找到实现（待核实）— 中优先级

- 【主张】`docs/api/mcp/contracts.md:200`：「宿主成功取消排队任务后可能直接移除任务而不留下历史；MCP 在当前进程中保留最多 256 条此类已确认取消记录。」
- 【事实】`mcp/src/astrophoto_mcp/api/workflow.py`（116 行）无任何上限容器：`cancel()` 仅转发 `POST workflow/jobs/{id}/cancel` 并校验回执（`:98-106`），`status()` 直接查宿主（`:76`）；全 `mcp/src` 内 `OrderedDict/maxlen/256` 仅出现于 `runtime/connections.py:23`（画布命令顺序 deque，与取消记录无关）与 `protocol/pagination.py:59`（sha256）。`mcp/tests/domains/workflow/test_workflow_tools.py:11-42` 只验证「宿主返回 cancelled 时透传」，未涉及本地保留。
- 影响：若该能力已被删除，文档保留了不存在的兜底承诺；若代码在别处（如浏览器端）实现，则文档指错了层。
- 证据强度：中（静态搜索覆盖 `mcp/src`、`frontend/src/host`、`tests`；未做运行时验证）。
- 可选方案：(a) 删除该句并改为「宿主无历史时状态为 `unknown`」；(b) 若需该能力，在 `api/workflow.py` 增加有界记录 + 测试。代价：(a) 1 句；(b) 代码 + 测试。

### API-06 `inventory.json` 排除 4 个入口工具，README 未声明（已确认）— 中优先级

- 【主张】`docs/api/README.md:12`：「`inventory.json` … 从 … 隔离进程内的 MCP 服务提取」；`mcp/README.md:24`：「实际工具以服务返回为准」。
- 【事实】快照仅含 8 类 73 个工具；`connect`/`list_tool_categories`/`list_category_tools`/`call_tool` 被排除（`discovery.py:19-31` 对入口名返回 `None`；`scripts/api_inventory.py:96-104` 按分类遍历）。实际注册总数 77（`server.py:90-101`、`discovery.py:44-72`、`tools/status.py:15-27`）。
- 影响：以 inventory 为「工具全集」的读者会漏掉发现协议本身；数量口径（73 vs 77）在不同文档间不一致却无解释。
- 可选方案：在 `docs/api/README.md:12` 或 `mcp/README.md` 加一句「快照仅含分类业务工具与 connection 两工具，入口工具（`connect`、`list_tool_categories`、`list_category_tools`、`call_tool`）由 `mcp/contracts.md:7-17` 描述」。代价：1 句。

### API-07 `$defs` 冲突前缀与 `models`→`$defs` 间接层未说明（已确认，说明不足）— 低优先级

- 【主张】`docs/api/README.md:12`：「模型以验证或序列化用途及模块限定名索引，嵌套定义共用 `$defs`。」
- 【事实】`http_schemas.models` 的 158 个值**全部**是 `{"$ref": "#/http_schemas/$defs/<Class>"}` 的“一跳指针”；真实结构在 `$defs`（238 项）。同名类用模块前缀消歧：`astrophoto__assets__catalog__schemas__DirectoryQuery`、`astrophoto__assets__library__managed_schemas__DeleteRequest`、`astrophoto__equipment__schemas__DeletionImpact` 等 8 项（来自 `scripts/api_inventory.py:77-81` 的 `TypeAdapter.json_schemas(ref_template='#/http_schemas/$defs/{model}')` 自动行为）。
- 影响：消费 inventory 时必须先解 `models`→`$defs` 再解类内 `$ref`；同名类存在**两个** `DeleteRequest`（library.managed 与 projects），若不看前缀会解析错模型。
- 可选方案：在 `README.md:12` 补一句解析顺序与冲突前缀规则。代价：1 句。

### API-08 `{task}` 与注册路径参数 `{id}` 命名不一致（已确认，轻微）— 低优先级

- 【主张】`docs/api/mcp/contracts.md:106`：`GET /library/catalog-import/{task}`。
- 【事实】`astrophoto/assets/imports/routes.py:63`：`RouteSpec("GET", "/library/catalog-import/{id}", catalog_status, path_model=schemas.TaskPath, …)`。
- 影响：读者可能以为路径参数名可任意；实际上 `/catalog-import/IMP-XXXX` 才是取值形式（同一 `id` 位置既可传 UUID 也可传 `IMP-…` 短号）。
- 可选方案：改写为 `GET /library/catalog-import/{id}`（并在句中说明 `id` 接受 UUID 或 `IMP-…`）。代价：1 行。

### API-09 3 条 `/workflow/*` 路由在 contracts.md 归入「在线画布」（已确认，分组不一致）— 低优先级

- 【事实】`docs/api/http/contracts.md:192-201` 把 `GET /workflow/status`、`POST /workflow/jobs/{id}/cancel`、`GET /workflow/artifacts/{id}` 放在「## 在线画布」表内；`docs/api/http/routes.md:196-202` 与 `inventory.json` 将它们归为 `workflow`（`astrophoto/workflow/execution/routes.py:76-78`，由 `canvas/routes.py:18` 的 `workflow_routes` 附带注册）。
- 影响：检索「工作流执行」契约的读者在 contracts.md 找不到独立章节；两页分组名不对齐（routes.md 有「工作流执行」，contracts.md 无）。
- 可选方案：在 contracts.md 增设 `## 工作流执行` 小节并把 3 行迁入；或在「在线画布」小节标题注明「含画布附带的工作流执行路由」。代价：≈6 行搬移。

### API-10 `README` 中「隔离进程」措辞与实现不符（已确认，轻微）— 低优先级

- 【主张】`docs/api/README.md:12`：「…和隔离进程内的 MCP 服务提取。」
- 【事实】同一文件 `:24` 自述「提取器在**进程内**注册 … 并读取本机 MCP 服务的工具目录」；实现确为同进程：`scripts/api_inventory.py:89-111` 用 `create_server('http://127.0.0.1:8188')` + `fastmcp.Client` 在内存中列举（无子进程、无真实网络）。
- 影响：读者会误以为需要可用的 8188 服务；实际只需项目环境。
- 可选方案：把 `:12` 的「隔离进程内」改为「进程内」。代价：1 词。

### API-11 若干工具无名称级测试引用（静态观察）— 中优先级

- 【事实】`tests/**` 与 `mcp/tests/**` 全量文本搜索：`node_compare`、`workflow_get`、`workflow_new`、`workflow_open`、`workflow_save`、`workflow_rename`、`workflow_delete`、`equipment_set_archived`、`optical_train_set_archived` 无任何出现。
- 【测试】`mcp/tests/domains/canvas/test_canvas_selection.py`、`mcp/tests/domains/workflow/test_workflow_tools.py` 覆盖了同域其它工具与 `workflow_{list,import,run,status,cancel}`/`artifact_get`；`node_compare` 的响应校验（`mcp/src/astrophoto_mcp/api/canvas.py:100-108` + `CompareResponse`）没有任何单测。
- 影响：`docs/api/mcp/node.md:52` 与 `contracts.md:214-222` 描述的 `node_compare`（PNG/几何/`view` 枚举）无回归保护；6 个工作流文件工具同理。
- 不确定性：可能存在间接覆盖（浏览器端契约测试、集成用例里的字符串拼接），静态命名搜索无法排除。
- 可选方案：补 `mcp/tests/domains/canvas/test_node_compare.py`（用 `httpx.MockTransport` 校验 `CompareResponse` 与图片内容）与 `test_workflow_files.py`。代价：新测试文件 ~80–120 行。

### API-12 `connect` 未进入推荐调用序列（已确认，轻微）— 低优先级

- 【主张】`docs/api/mcp/README.md:5`：推荐序列「`list_tool_categories` → `list_category_tools` → `call_tool`」，未提 `connect`。
- 【事实】`mcp/src/astrophoto_mcp/server.py:52-58`（`INSTRUCTIONS`）明确要求「Before your first AstroPhoto tool call, call connect once … If the result has `associated=false`, do not report that your identity was registered」；`mcp/contracts.md:13` 则说 `connect` 可选（「未调用不阻止普通操作」）。
- 影响：三处口径（强建议 / 可选 / 不提）不一致，Agent 行为不确定；`mcp/tests/protocol/connection/test_entry_handshake.py` 覆盖了握手但无法约束文档措辞。
- 可选方案：在 `mcp/README.md:5` 补一句「首次调用前建议 `connect(role)`；未关联时不要声称已登记」。代价：1 句。

---

## 8. 未覆盖范围

1. 生成页正文语义未逐字读：`library.md`(2 286)、`equipment.md`(1 067)、`canvas.md`(744)、`workflow.md`(659)、`equipment_groups.md`(456)、`node.md`(105)、`projects.md` 余下 532 行、`http/routes.md` 余下约 620 行。已机器核对名称/Schema/链接，但「某字段含义解释错误」这类问题不会被本次发现。
2. `inventory.json` 25 047 行未人工通读；字段级只做「类字段集合 ↔ Schema 属性集合」比对，未校验约束值（`min/max/pattern/enum` 的具体取值）是否与代码一致——虽然 Schema 由运行时模型直接生成（`scripts/api_inventory.py:70-86`），这一层理论上不可能漂移。
3. `astrophoto/api/security.py`（82 行）仅按需检索，未逐行核对信任策略（回环、Origin、`Sec-Fetch-Site`、`X-AstroPhoto-Local`）与 `http/README.md:9-11` 的每一条断言。
4. Siril Bundle 的 15 条路由：仅核对了存在性、分组、状态码与 contracts.md 的表格覆盖，未核对 `crop-preview`/`single-image-preview`/`previews/jobs` 的参数与副作用描述。
5. MCP 协议协商语义（续页能力句柄、删除确认句柄的过期与绑定规则，`protocol/{pagination,confirmations,session}.py`）仅确认文件存在，未验证文档描述。
6. Canvas WebSocket 消息协议、`X-AstroPhoto-Agent` 语义、前端 `canvasBridge.ts` 侧的请求构造未与文档逐条对齐。
7. 未运行任何测试/脚本（遵守只读约束），因此「文档与实现一致性」结论基于静态解析；`test_api_inventory.py` 的通过情况是读源码推断，不是实测。
8. 未审计 `docs/api` 之外（`docs/domains/*`、`docs/integrations/*`）对同一契约的重复表述，仅在被链接处交叉引用。

---

## 9. 下一轮建议

1. 先修三个硬问题（约 70 行改动、零代码风险）：API-01（`mcp/contracts.md:15` 一行）、API-02（删除 `:111` 幽灵码或改实际码）、API-03（`mcp/examples.md` 去重并重新分组）。
2. 再补两处结构性说明（各 1–5 行）：API-04（实例前缀镜像，需先确认是否有意保密）、API-06（inventory 不含入口工具）。这两个是「读者按文档实现会踩坑」级别。
3. 待核实清单交产品/实现侧裁决：API-02 的「应删除 vs 应实现」、API-05 的 256 条记录、API-04 的公开与否。
4. 测试侧补口：API-11（`node_compare` + 6 个工作流文件工具）；顺带把 `test_api_inventory.py:143-160` 的 `dict` 后值覆盖改为「重复标题即失败」，可自动拦截 API-03 类问题（建议断言 `len(rows) == len(examples)`，这正是当前测试 `assert len(examples) == len(rows)` 想做但因构造方式失效的地方）。
5. 若要彻底消除 API-09/API-08 类手工漂移，可考虑把 `contracts.md` 的路由/工具行也纳入生成（从 inventory 只生成「骨架表」，人工只写语义列），代价是生成器复杂度上升；当前阶段不建议。
6. 下一轮调查建议转向 `docs/domains/*` 与 `docs/integrations/mcp.md`：本次发现的 API-04（私有前缀）与 API-05（取消记录）都需要在集成文档中找对应表述，才能判断是「一处漏写」还是「全链路过时」。

---

### 附：本次使用的关键命令（只读）

```text
git rev-parse HEAD / git branch --show-current
find docs/api -type f ; wc -l
rg -n 'RouteSpec\(|"(GET|POST|PUT|PATCH|DELETE)"' astrophoto/**/routes.py extension/siril/**
python - <<EOF  # json 解析 inventory：路由集比对 / $ref 校验 / ast+MRO 字段比对 / 断链检查 / 示例 Schema 校验 / source_line 校验
EOF
rg -F -e ... docs/api/
```

未执行：任何 pytest、任何生成脚本、任何 git 写操作、任何服务启动。
