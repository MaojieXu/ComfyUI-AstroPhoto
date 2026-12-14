# Step 02 实施记录 · 完成设备与设备组合

## 1. 范围

| 项 | 内容 |
| --- | --- |
| Step | 02 |
| BEFORE | `f932989faf5a736eccf45400bded18af252c1b3c`（Step 01） |
| 计划条目 | `step-02.md` §1–§5；索引 P-1、P-3、P-4、P-9 |
| 迁移工具 | 9 个（累计 10 / 59） |

### 实际偏差

- 服务方法按 kind 收敛为 5 个（`page`/`resolve`/`create`/`impact`/`delete`），内部按 `equipment`/`train` 两个显式分支调用各自领域服务，没有恢复“按路由分发”。
- `equipment_error_code` 与 `member_fields` 移到 `mcp/operations/equipment/__init__.py` 与 `groups.py`（计划写 records.py，但 groups 也要用，放在域内共享模块避免循环导入）。
- `TechnicalFields` 移到 `tools/schemas/equipment.py` 并保持字段类型与描述逐字不变（`test_api_inventory` 逐项核对）；`api/equipment/models.py` 与 `client.py` 删除。
- `mcp/api/errors.py` 新增 `direct_write_unconfirmed`：按错误目录类别判断“可能已写”，旧 `write_result_unconfirmed` 保留给未迁移的 HTTP 调用。
- 删除旧客户端后，`mcp/api/contracts.py` 仍被 library/workflow 使用，保留。

## 2. 验收对照

| 要求 | 实际路径与符号 | 测试 | 结果 |
| --- | --- | --- | --- |
| 10 个工具共享设备业务能力 | `host/services/equipment.py` + `operations/equipment/*` | `tests/mcp/domains/equipment`（15）、`tests/integration/test_equipment_direct.py`（6） | 通过 |
| 列表分页与 HTTP 投影一致 | `EquipmentCalls.page` + `page_view` | `test_equipment_direct.py::test_equipment_page_matches_the_http_projection`、`::test_group_page_and_detail_match_the_http_projection` | 通过 |
| 创建与删除的写后回读一致 | `create` / `impact` / `delete` + `DeviceDetail`/`DeletionImpact` 归一 | `::test_direct_create_and_delete_match_the_http_round_trip` | 通过 |
| 技术参数非法在服务层被拒，不产生写入 | `_parse(CreateDevice, …)` → `EQUIPMENT_VALIDATION_FAILED` | `::test_invalid_technical_fields_are_rejected_before_any_write` | 通过 |
| `limit` 以 int 传入仍可用 | `_page` 统一 `str(limit)` 并走 `ListQuery` 校验 | 同上分页用例、`test_equipment.py::test_equipment_list_projects_the_bound_page` | 通过 |
| 组合成员名转 wire 字段 | `groups.member_fields` | `test_equipment.py::test_group_tools_project_members_and_names` | 通过 |
| 删除确认与影响令牌 | `deletion.deletion_impact` / `delete_confirmed` + `preview`/`confirm` | `test_equipment.py` 三个删除用例 | 通过 |
| 未确认删除只回查原目标 | `direct_write_unconfirmed` + `impact(record['id'])` | `test_equipment_deletion_rechecks_the_original_target_after_an_unconfirmed_write` | 通过 |
| 畸形业务输出被拒 | `dump_output` 抛 `ValidationError` → `unexpected_output` | `test_equipment_direct.py::test_malformed_business_output_is_refused` | 通过 |
| 实例不符不回退 | `HostServices._invoke` | `test_direct_services`、`test_mcp_runtime` | 通过 |
| 门禁登记表 | `MIGRATED_THROUGH = "02"` | `tests/packaging/test_mcp_service_boundary.py` 13 项 | 通过 |

## 3. 结构变化

| From | To |
| --- | --- |
| `mcp/api/equipment/client.py`（`EquipmentAPI`、`listing`、`resolve`、`member_fields`、`equipment_error_code`） | 删除；能力移入 `host/services/equipment.py` 与 `mcp/operations/equipment/` |
| `mcp/api/equipment/models.py`（`TechnicalFields`、DTO） | 删除；工具签名用的 `TechnicalFields` 移到 `tools/schemas/equipment.py`，投影白名单 `TECHNICAL_FIELDS` 留在 `views.py` |
| `records.list_equipment/create_equipment/get_equipment(client, …)` | 同签名改 `(services, …)`；错误统一 `failure(exc, kind, action)` |
| `groups.*(client, …)` | 同签名改 `(services, …)`；`member_fields` 留在 groups |
| `deletion.*(ctx, client, …)` | 改 `(ctx, services, …)`；确认记录保存 `id` 而不是 HTTP 路径 |
| `create_server` 的 `register_equipment(server, equipment, services)` | `register_equipment(server, services)`；`mcp/server.py` 不再构造 `EquipmentAPI` |

累计迁移工具 10 个；未迁移 49 个仍走 `mcp/api/**`。

## 4. 测试

| 命令 | 结果 |
| --- | --- |
| `uv run pytest tests/mcp -q` | 356 passed |
| `uv run pytest tests/integration -q -m "not host"` | 332 passed（含新增 `test_equipment_direct.py` 6 项） |
| `uv run pytest tests/packaging -q` | 49 passed |
| `uv run pytest -q -rs` | 1585 passed, 59 skipped |
| `uv run ruff check src tests scripts __init__.py` | All checks passed |

收集数变化：1663 → 1644（-19；删除 33 项旧客户端用例，新增 14 项直连、绑定与未确认用例）。减少的是旧 HTTP 客户端的专属用例，逐项承载点：

| 删除的用例 | 原因 | 新承载 |
| --- | --- | --- |
| `test_invalid_json_request_is_rejected_before_transport` | `EquipmentAPI.request` 已删除 | 工具层参数由 FastMCP schema 校验；HTTP 边界见 `tests/integration/test_http_dispatch.py` |
| `test_equipment_detail_requires_valid_usage` / `test_invalid_equipment_pagination_is_not_treated_as_complete` / `test_malformed_train_summary_is_not_treated_as_empty` / `test_train_summary_accepts_real_empty_and_populated_values` / `test_invalid_train_member_references_do_not_reach_tools` / `test_missing_train_member_field_is_not_interpreted_as_empty` | 旧 DTO 校验随 `models.py` 删除 | `dump_output` 按 `DeviceDetail`/`TrainDetail`/`DevicePage` 校验；`test_equipment_direct.py::test_malformed_business_output_is_refused` |
| `test_internal_transport_errors_are_not_reported_as_invalid_input` / `test_invalid_or_denied_backend_is_mcp_error` | 旧 HTTP 传输与信封 | `core/errors.py:classify_failure` + `tests/integration/test_direct_services.py::test_invoke_normalizes_shared_failures`；`test_equipment.py` 的 `StorageError` 用例 |
| `test_equipment_resolution_uses_one_pinned_backend_request` | 旧 `resolve` 客户端 | `test_equipment.py::test_equipment_get_reads_through_the_injected_host_service` |
| `test_train_creation_submits_member_names_to_the_pinned_host` | 同上 | `test_group_tools_project_members_and_names` |
| `test_deletion_requires_impact_and_explicit_confirmation` / `test_unconfirmed_delete_checks_original_identity_before_reporting`（names 文件） | 与 test_equipment 重复且走 HTTP | 同名新用例在 `test_equipment.py` |
| `test_each_listing_uses_short_continuation[equipment_list/equipment_group_list]` | 参数化 patch 旧客户端 | `test_equipment_list_keeps_short_continuation` |
| `test_instance_identity_is_forwarded_to_paged_requests`、`test_explicit_instance_header_prevents_read_or_delete_on_replacement` 中的设备部分 | 直连不转发实例头 | `test_direct_services.py` 的实例用例与 `test_equipment.py` 的 `TARGET_INSTANCE_MISMATCH` |

## 5. 评审

### 第 1 轮（`88e8715d`，结论 OK with notes）

| 发现 | 处置 |
| --- | --- |
| P1 `docs/api/mcp/contracts.md:33,37` 的分页/摘要不变量随旧 DTO 删除后不再被强制，文档仍承诺 `INVALID_RESPONSE` | 已改文档：分页与组合字段改述为“由后端 `DevicePage`/`TrainPage`/`TrainRecord` 校验，MCP 只做投影”；不再声称独立的跨字段校验 |
| P1 创建路径“提交后回执失败”未按 P-9 处理 | 已修：新增 `unconfirmed_create` → `CREATE_UNCONFIRMED: … 可调用 equipment_get(name=…) 回查`；补 `test_a_committed_create_with_a_bad_receipt_is_reported_as_unconfirmed` |
| P2 未确认回查把“目标已不存在”与“无法核对”混为一谈 | 已修：回查按 `*_NOT_FOUND` 区分，输出“the original target no longer exists” |
| P2 删除用例未钉住 id/token | 已修：断言完整调用元组 `("delete", instance, kind, id, token)` 与回查同 id |
| P2 `equipment_group_list` 续页失去覆盖 | 已修：`test_equipment_list_keeps_short_continuation` 参数化覆盖列表与组合列表 |
| P2 死代码与失效 patch | 已修：删除未使用的 `DeviceText`、不可达的 `ValidationError` 分支、`test_equipment_public_api.py` 中失效的 `target_binding` patch |
| P2 `docs/modules/mcp.md` 仍写“只读” | 已修：改为“读路径不写修订；创建与删除只经领域服务自己的事务提交”，保留小节锚点 |
| P2 `direct_write_unconfirmed` 对未登记码默认判“未写” | 已修：补 `EQUIPMENT_VERSION_CONFLICT` 例外并注释默认分类的保守方向 |
| P2 9 个新工具缺 `HOST_NOT_BOUND` 用例；删除工具先答确认再判绑定 | 已修：`delete_confirmed` 先 `target_binding`；新增 9 个工具的 `HOST_NOT_BOUND` 参数化用例 |

### 第 2 轮（`3fbeb191`，结论 BLOCK → 已修）

| 发现 | 处置 |
| --- | --- |
| P1 `get_group` 把畸形读回执误报为 `CREATE_UNCONFIRMED` | 已修：读路径恢复 `unexpected_output("equipment group")`，并补名称回显校验；新增 `test_equipment_direct.py::test_malformed_group_detail_is_refused` 断言 `INVALID_RESPONSE` 且不含 `CREATE_UNCONFIRMED` |
| P2 `contracts.md:33` 宣称模型校验 `total`/`next` | 已改述为“后端作为产出方保证”，不再宣称模型校验 |
| P2 `DeviceText` 死代码 | 已删除 |
| P2 `mcp.md` 工具清单把 5 个组合工具写成 4 个 | 已改为逐项列出 |
| P2 `CREATE_UNCONFIRMED` 未进契约文档 | 已在设备小节登记 |
| P2 `direct_write_unconfirmed` 把 `STORAGE_NOT_OPEN` 判为可能已写 | 已修：排除 `STORAGE_NOT_OPEN` 与 `EQUIPMENT_VERSION_CONFLICT`；新增 `test_a_closed_library_is_not_reported_as_an_unconfirmed_delete` |
| P2 组合创建未确认路径无测试 | 已补 `test_a_committed_group_create_with_a_bad_receipt_is_reported_as_unconfirmed` |
| P2 `test_equipment_names.py` 函数内导入 | 已改为模块级 |

## 6. 交付

待提交文件：`src/astrophoto/host/services/equipment.py`、`src/astrophoto/mcp/operations/equipment/{__init__,records,groups,deletion}.py`、`src/astrophoto/mcp/tools/equipment.py`、`src/astrophoto/mcp/tools/schemas/equipment.py`、`src/astrophoto/mcp/api/equipment/views.py`、`src/astrophoto/mcp/api/equipment/{client,models}.py`（删除）、`src/astrophoto/mcp/api/errors.py`、`src/astrophoto/mcp/server.py`、`tests/mcp/support.py`、`tests/mcp/domains/equipment/*`、`tests/mcp/domains/pagination/test_short_continuation.py`、`tests/mcp/protocol/connection/test_http_sessions.py`、`tests/mcp/runtime/host_binding/test_instance_guard.py`、`tests/integration/test_equipment_direct.py`、`tests/integration/test_equipment_api.py`、`tests/integration/test_direct_services.py`、`tests/integration/test_mcp_runtime.py`、`tests/packaging/test_mcp_service_boundary.py`、`docs/modules/mcp.md`、`docs/development.md`、`docs/architecture.md`、`.agents/skills/mcp-develop/SKILL.md`、本 Feature 的 `log.md`、`issues.md`、本文件。

提交信息：`Move equipment and group tools to the business service`

回退影响：回退本提交恢复 `EquipmentAPI` 与 9 个工具的 HTTP 路径；无数据库或 HTTP 公开契约变化。
