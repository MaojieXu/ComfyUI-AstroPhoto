# 历史操作与验证证据

## 3.2 后端集中验收

2026-12-26，基于 `backend-frontend-backup` 的 `0f2971cc` 及当时未提交工作树。20 组已停写。原核销 1–373、376，加上 407 及下方 20 组其余 306 个文件，与最终 Inventory 逐路径一致，681 项无重复、无遗漏。此次实施涉及 162 个 Python 文件，其中 160 个为测试或测试工具。下方初查建议为历史证据。

- 核对 `ux_asset_operations_preview` 的 ORM、唯一冲突及结构快照，HTTP `public_result_name` 的输出别名，导入、缓存、协议与节点测试。保留外部字段和报告标签。同步 Probe 开关、RSS 采样局部名、导入预览模型属性与 Siril 追踪符号。预览强拉伸仍使用 0.45。
- 在扩展根用 `.\scripts\check_semantic_rename.ps1 -Check Standards -Path __init__.py,src/astrophoto,src/astrophoto_software,tests`，同组选区另跑 Inventory、Ruff。首次 15 项含监听器测试缩进，已修复。最终命名及 Docstring 零违规，Ruff、`git diff --check -- __init__.py src/astrophoto src/astrophoto_software tests` 通过。
- 宿主 `..\..\.venv\Scripts\python.exe -m pytest -q --tb=short -ra` 按下列选区分别执行。Core 1218 通过，Business 修复收集错误后 564 通过、9 跳过，Siril 61 通过、1 跳过。Core 返修涉及的 5 个文件另复测 33 通过，Siril 复测通过，均不重复计数。总计 1843 通过、10 跳过、0 失败。
- 9 个相机样本和 1 份历史导入追踪依赖可选环境变量 `ASTROPHOTO_RAW_SAMPLES`、`ASTROPHOTO_IMPORT_REPLAY`，本次未启用。未执行全量回归、性能负载或实机验证。后续符号、调用方、清单或测试变化时复核相应证据。

<details>
<summary>专项 pytest 路径，按组追加到上述命令</summary>

**business**

```text
tests/integration/host/test_asset_media_replacement.py tests/integration/host/test_core_resource_nodes.py tests/integration/host/test_node_geometry.py tests/integration/host/test_node_identifiers.py tests/integration/host/test_node_optional.py tests/integration/host/test_node_preview_display.py tests/integration/host/test_node_preview_observation.py tests/integration/host/test_node_registry.py tests/integration/host/test_node_results.py tests/integration/host/test_node_views.py tests/integration/host/test_resource_imports.py tests/integration/host/test_resource_sources.py tests/integration/host/test_sdk_geometry_nodes.py tests/integration/host/test_services.py tests/integration/host/test_shutdown.py tests/integration/host/test_source_dialog.py tests/integration/mcp/test_activity.py tests/integration/mcp/test_listener.py tests/integration/mcp/test_logging.py tests/integration/mcp/test_parameter_grid.py tests/integration/mcp/test_server.py tests/integration/mcp/test_shutdown.py tests/integration/runtime/test_equipment.py tests/integration/runtime/test_probe.py tests/integration/services/test_software.py tests/integration/services/assets/test_asset_queries_and_updates.py tests/integration/services/assets/test_equipment_selection.py tests/integration/services/assets/test_image_matrix.py tests/integration/services/assets/test_node_inputs.py tests/integration/services/assets/test_preview.py tests/integration/services/assets/test_service.py tests/integration/services/environment/test_environment.py tests/integration/services/equipment/test_concurrency.py tests/integration/services/equipment/test_deletion.py tests/integration/services/equipment/test_devices.py tests/integration/services/equipment/test_setup_selectors.py tests/integration/services/equipment/test_setups.py tests/integration/services/equipment/test_transactions.py tests/integration/services/media/test_export.py tests/integration/services/media/test_fits_conversion.py tests/integration/services/media/test_image_batch_boundaries.py tests/integration/services/media/test_import_fast_path.py tests/integration/services/media/test_import_identity.py tests/integration/services/media/test_import_receipts.py tests/integration/services/media/test_import_retry_eligibility.py tests/integration/services/media/test_imports.py tests/integration/services/media/test_queue.py tests/integration/services/media/test_repair.py tests/integration/services/media/test_upload_lifecycle.py tests/integration/services/nodes/test_node_execution.py tests/integration/services/nodes/test_node_parameter_comparison.py
```

**core**

```text
tests/contract/http/test_assets.py tests/contract/http/test_canvas_cache.py tests/contract/http/test_environment.py tests/contract/http/test_identity.py tests/contract/http/test_organization.py tests/contract/http/test_software.py tests/contract/http/test_status.py tests/contract/mcp/test_assets.py tests/contract/mcp/test_discovery.py tests/contract/mcp/test_entrypoints.py tests/contract/mcp/test_equipment_schemas.py tests/contract/mcp/test_equipment.py tests/contract/mcp/test_media.py tests/contract/mcp/test_reference_recovery.py tests/contract/mcp/test_setup_selectors.py tests/integration/api/test_dependencies.py tests/integration/api/test_dispatch.py tests/integration/api/test_logging.py tests/integration/api/test_pixels.py tests/integration/core/test_concurrency.py tests/integration/core/config/test_settings_documents.py tests/integration/core/logging/test_context.py tests/integration/core/logging/test_session.py tests/integration/database/test_changes.py tests/integration/database/test_engine.py tests/integration/database/test_equipment.py tests/integration/database/test_media_operations.py tests/integration/database/test_postgres_lifecycle.py tests/integration/database/test_schema.py tests/integration/database/test_transactions.py tests/integration/database/repositories/assets/test_equipment.py tests/integration/database/repositories/assets/test_queries.py tests/integration/database/repositories/equipment/test_devices.py tests/integration/database/repositories/equipment/test_setups.py tests/integration/protocols/test_asset_exchange.py tests/integration/protocols/test_sequence_exchange.py tests/integration/storage/library/test_environment_backends.py tests/integration/storage/media/test_media_staging.py tests/packaging/test_distribution.py tests/unit/api/test_request.py tests/unit/architecture/test_check_architecture.py tests/unit/core/test_json_codec.py tests/unit/core/config/test_settings_manager.py tests/unit/core/errors/test_error_details.py tests/unit/core/filesystem/test_files.py tests/unit/core/filesystem/test_windows.py tests/unit/core/i18n/test_dialog_titles.py tests/unit/core/logging/test_processors.py tests/unit/host/test_image_demo.py tests/unit/mcp/test_activity.py tests/unit/mcp/test_media_inputs.py tests/unit/schemas/test_equipment_common.py tests/unit/schemas/test_equipment_setup.py tests/unit/schemas/test_equipment.py tests/unit/services/test_workflow.py tests/unit/services/assets/test_tokens.py tests/unit/services/equipment/test_rules.py tests/unit/services/equipment/test_tokens.py tests/unit/services/media/test_decoding.py tests/unit/services/nodes/test_preview_stretch.py tests/unit/services/nodes/test_working_fits.py tests/unit/storage/test_import_transaction_audit.py tests/contract/http/test_responses.py tests/unit/api/test_media_queries.py tests/integration/core/test_filesystem.py tests/unit/standards tests/performance/support/check_measurement.py tests/performance/check_entrypoints.py
```

**siril**

```text
src/astrophoto_software/siril/tests/unit/test_session.py src/astrophoto_software/siril/tests/performance/test_probes.py src/astrophoto_software/siril/tests/performance/test_architecture_probe.py src/astrophoto_software/siril/tests/performance/test_import_probes.py
```

</details>

## 3.2 限时复核

以下为 20 组只读初查原始建议，按当次 Inventory，排除已核销的 376 和主 Agent 负责的 407。以 log.md 为准，建议不等于确认违规。第 14、15 组中 profiler 和 verify_equipment 的旧方法、导入引用已同步。

### 第 1 组 · 374–394

**DONE｜20/20 文件已全文核对，未完文件无。** 环境检查成功，仅执行只读核对，未写入、未操作 Git、未运行测试。

以下路径相对于 `src/astrophoto_software/siril/tests/`。

| 文件 | 实质命名问题 |
|---|---|
| `performance/import_flow.py:408–456` | `browser_time_seconds`、`event_start_seconds`、`event_end_seconds`、三个 `*_click_seconds` 实际为毫秒，应改为 `_ms`，同步说明。 |
| `performance/import_flow.py:842` | `dispatch_start_seconds`、`dispatch_end_seconds` 来自宿主纳秒事件，应改为 `_ns`。 |
| `performance/test_probes.py:345` | `is_cache_hit` 为真时执行 FITS 转换，断言为 miss，建议改为 `is_cache_miss`。 |
| `performance/image_atom_report.py:1498` | `task_start_time_ms` 取入队完成时间，建议 `task_enqueued_time_ms`。 |
| `performance/image_atom_report.py:1790` | `measured_duration_ms`、`median_duration_ms` 同时处理 PNG 字节数，建议改用无固定单位的测量值名称。 |
| `performance/image_report.py:67` | `output_node_value` 实际为 `execution_node_identifier`，建议沿用生产端名称。 |
| `performance/image_suite.py:140` | `recorded_host_child_processes` 包含宿主自身，建议 `recorded_host_processes`。 |
| `unit/test_session.py:472` | `worker_process_double` 实际为 Siril CLI 进程替身，与独立 Python worker 身份不同，建议 `siril_process_double`。 |

**分组保留依据**

- 图像测量与报告 6 文件：保留 `TRACE_LABELS_BY_QUALIFIED_NAME` 的历史报告标签，已有消费者及布局断言。
- 导入、延迟与调参 7 文件：保留 `IMPORT_TIME_ORIGIN_NS`、`edit_start_ms`、`VALIDATION_BLOCK_ROWS` 等，实际转换及分块用途一致。
- 性能测试 3 文件：保留 `trial_start_ns`、`preview_generation_id` 等，断言分别验证时间窗口及预览代次。
- 单元测试 4 文件：保留 `source_bhwc_pixels`、`staged_result_stem`、`operation_timeout_seconds` 等，分别对应张量布局、无扩展名暂存路径和秒级超时。

另请主 Agent 核对 `performance/trace_host.py` 的 `MONITORED_CALLABLE_NAMES`、`f_locals["command"]` 与 `report_latency.py` 的旧追踪标签。范围内测试通过替换 `co_name` 模拟旧名，无法据此证明当前生产符号仍匹配。

### 第 2 组 · 395–412

**DONE｜17/17 全文核对，未完文件无。** 环境检查通过。只读，未修改、未操作 Git、未运行测试。

**建议主 Agent 修正以下语义偏差。** 路径均相对 `tests/contract/`。

| 文件及行号 | 原符号 → 建议名称 | 依据 |
|---|---|---|
| `http/test_assets.py:548` | `report_publication_failure` → `raise_publication_failure` | 直接抛出 OSError |
| `http/test_environment.py:461` | `check_preview_refresh_failure` → `raise_preview_refresh_failure` | 直接抛出 RuntimeError |
| `http/test_identity.py:30–38` | `active_storage_leases` → `storage_lease_acquisitions`，`recorded_action_values` → `recorded_agent_flags`，`save_checked_value` → `record_agent_caller_flag` | 累计获取记录及调用者布尔标志 |
| `http/test_identity.py:182` | `report_library_authorization_error` → `raise_library_authorization_error` | 直接抛出授权异常 |
| `http/test_organization.py:119` | `sequence_frame_index` → `asset_fixture_index` | 独立素材样例下标 |
| `http/test_software.py:467–543` | `retry_software_catalog/item` → `second_software_catalog/item`，同步测试名及闭包 | 使用新路径和新修订号进行第二次保存 |
| `http/test_status.py:618` | `retry_read_only_listener` → `reject_listener_retry` | 始终抛出 AssertionError |
| `mcp/test_discovery.py:345` | `selected_input_schemas` → `selected_tool_descriptions` | 保存包含名称和输入模式的完整工具描述 |

另有两处测试名超出实际断言范围，`http/test_assets.py:226` 未验证 ID，`http/test_canvas_cache.py:94` 未执行重启，建议分别移除名称中的 `ids`、`restart`。

**保留依据**

- 夹具、HTTP 身份与设备组保留 pytest 注入名、运行时与素材库实例标识、记录版本及删除确认字段。
- 预览、节点渲染、上传与 SER 组区分原始像素、显示字节、通道数、上传字节预算和输出字节估计，单位一致。
- 环境、软件与 MCP 组保留秒、摄氏度、像素、修订号及协议字段的固定拼写。

上述候选均已核对清单内引用，未发现需要变更公开协议的情况。

### 第 3 组 · 413–428

DONE｜完整核对 **16/16**，未完文件无。环境检查通过。只读，未修改、未操作 Git、未运行测试。

**建议主 Agent 修订的命名**

| 文件 | 原符号 → 建议名称 | 依据 |
|---|---|---|
| `tests/contract/mcp/test_entrypoints.py:14` | `negotiated_protocol_mode` → `requested_protocol_mode` | 客户端传入模式，尚未协商 |
| `tests/contract/mcp/test_equipment.py:305` | `confirmed_delete_arguments` → `base_delete_arguments` | 仅含 ID 和版本，确认值另传 |
| 同文件 `:551` | `public_operation_name` → `equipment_operation_suffix` | 传入调用助手的是后缀 |
| `tests/contract/mcp/test_reference_recovery.py:36` | `import_plan_payload` → `import_preview_payload` | 来自 `asset_import_preview` |
| `tests/contract/mcp/test_setup_selectors.py:38` | `invalid_camera_payload` → `invalid_setup_selectors` | 包含过滤器及其他设备错误 |
| `tests/integration/api/test_dependencies.py:178` | `worker_exited_event` → `storage_lease_released_event` | 在租约退出时设置 |
| `tests/integration/api/test_logging.py:253` | `report_logging_failure` → `raise_logging_error` | 替身直接抛出异常 |
| `tests/integration/api/test_pixels.py:101` | `written_chunk_sizes` → `requested_chunk_byte_counts` | 在实际写入前记录字节数 |
| `tests/integration/conftest.py:184` | `granted_privilege_list` → `grant_privileges_sql` | 已拼接成 SQL 文本 |
| `tests/integration/core/config/test_invalid_documents.py:43` | `settings_file_name[:-5]` → `settings_file_path.stem` | 隐含 `.toml` 后缀长度 |

**保留依据**

- MCP 契约 9 文件中，设备与组合 ID、错误公开字段、素材回执字节数、工作流画布和文件标识均有对应断言。保留公开协议拼写。
- API 集成 5 文件中，请求体字节预算、日志关联 ID、路由模板及运行时与存储生命周期区分明确。
- 数据库夹具和配置 2 文件中，管理端与应用端连接、锁超时秒数、配置原文与路径对应实际消费者。

参数化名称改动须同步装饰器字符串及函数形参。其余未发现需要报告的实质命名问题。

### 第 4 组 · 429–444

DONE｜Inventory 429–444，已全文核对 **16/16**，未完文件无。环境检查成功。

**发现 4 处实质命名问题，建议主 Agent 处理。** 路径相对 `tests/integration/`。

| 文件 | 符号与建议 |
|---|---|
| `core/test_filesystem.py` | `file_link_path` → `directory_symlink_path`，实际链接目标为目录。 |
| `core/test_concurrency.py` | `second_submission_queued_event` → `second_submission_started_event`，信号在调用 `super().submit()` 前发出。同步核对 `queue_observed_event`。 |
| `database/repositories/assets/test_equipment.py` | `camera_record_ids`、`filter_record_ids`、`setup_record_ids` → 对应的 `camera_asset_ids`、`filter_asset_ids`、`setup_asset_ids`，实际提取均为 `media_asset_id`。 |
| `database/repositories/assets/test_queries.py` | `test_id_direction_breaks_name_timestamp_ties_consistently` → `test_descending_asset_ids_break_creation_timestamp_ties`，只验证创建时间同值时的 ID 降序。 |

**其余保留依据**

- 配置及日志：区分持久化配置与启动覆盖值、日志处理器与会话快照、原始字节与写入字节数。
- 并发及文件系统：区分取消信号、工作线程释放事件、发布目标和竞争成功序号。
- 数据库及素材：区分读会话与写事务、文件稀疏位置与记录 ID、来源与结果素材，曝光秒数和容量字节单位一致。
- 设备仓储：设备名称索引、角色位置计数、分页游标及引用总数与实际消费一致。

仅只读核对，未改文件、操作 Git、运行测试或业务脚本。

### 第 5 组 · 445–459

DONE｜15/15 全文核对完成，未完文件无。环境检查通过，只读，未操作 Git、未运行测试。

**建议主 Agent 调整以下命名**（路径均相对 `tests/integration/`）

| 文件 | 原符号 → 建议名称 | 依据 |
|---|---|---|
| `database/test_changes.py:151` | `report_logging_failure` → `raise_logging_failure` | 替身直接抛出 OSError |
| `database/test_engine.py:38` | `business_table_permissions` → `application_role_privileges` | 同时包含数据库、模式和表权限 |
| `database/test_postgres_lifecycle.py:203` | `available_listener_ports` → `occupied_listener_ports` | 实际注入已占用端口制造冲突 |
| `database/test_schema.py:52` | `operation_retry_key` → `operation_idempotency_key` | 创建两个独立操作，未发生重试 |
| `database/test_transactions.py:192` | `test_driver_rejects_commit_while_transaction_is_still_open` → `test_driver_rollback_before_commit_failure_reports_database_busy` | 替身先回滚再抛错 |
| `host/test_core_resource_nodes.py:52` | `hidden_subfolder_path` → `nested_subfolder_path` | 普通嵌套目录，无隐藏属性 |
| `host/test_core_resource_nodes.py:138` | `listed_member_names` → `member_listing_response` | 保存完整响应，名称列表由 `["names"]` 取得 |

**其余保留依据**

- 设备、素材及媒体操作组区分成员位置、记录 ID、来源与结果、分页游标和操作状态。
- 备份、事务及时间组区分连接角色、归档路径和提交结果，`0.125` 秒对应 `125ms`，UTC 微秒精度一致。
- 宿主组区分应用工厂、修复确认、声明端口和注册端口、试算与正式结果，像素尺寸、通道及字节数吻合。

未发现其他实质单位或符号引用问题。

### 第 6 组 · 460–475

**DONE｜16/16 全文核对，未完文件无。** 环境检查通过，只读，未操作 Git、未运行测试。

发现以下实质命名问题，路径均相对 `tests/integration/host/`。

| 文件及行号 | 原符号 → 建议名称 | 依据 |
|---|---|---|
| `test_node_preview_display.py:120` | `decoded_pixel_frame` → `packed_pixel_frame` | 输入仍是待解包字节 |
| `test_node_preview_display.py:360` | `bit_depth_value` → `fits_bitpix_value` | 包含浮点编码 `-32`，不能解释为负位深 |
| `test_node_preview_observation.py:95,229,309` | `frame_ordinal_index` → `source_node_id` | 三处均用于构造节点身份 |
| `test_node_results.py:858` | `write_over_budget_file` → `reject_over_budget_conversion` | 直接抛错，未写文件 |
| `test_resource_imports.py:66` | `report_queue_full_error` → `raise_queue_full_error` | 直接抛出队列异常 |
| `test_resource_imports.py:239` | `canvas_node_positions` → `canvas_node_ids_by_type` | 按节点类型查询缓存节点 ID |
| `test_node_identifiers.py:681` | `return_import_task` → `return_import_task_id` | 返回整数 77 |
| `test_resource_sources.py:118` | `changed_source_error` → `cross_library_source_error` | 同 ID 跨库定位被拒绝 |

**其余保留依据**

- 入口、设备、事件、扩展及启动配置 5 文件，实例、绑定、写入事件、端口与环境覆盖值可区分。
- 几何、可选输入、注册、视图和 SDK 几何 5 文件，像素维度、采样、试算与正式发布、端口方向及宿主动态名称与断言相符。
- 其余 6 文件除上表外，执行与缓存身份、显示范围、发布代次、字节预算、导入操作与素材身份均有对应消费证据。

改名及统一检查由主 Agent 执行。

### 第 7 组 · 476–490

DONE｜小组 7 全文核对 **15/15**，未完文件无。环境检查通过，仅只读，未修改、未运行测试或 Git。

**建议主 Agent 统一改名**，以下路径均相对 `tests/integration/`。

- `host/test_services.py` — `report_service_construction_failure`、`report_stream_close_error` 实际抛异常，建议改用 `raise_`。
- `mcp/test_activity.py`、`test_listener.py`、`test_logging.py`、`test_shutdown.py` — `isolated_application_context` 实为 `AstroPhotoApplication` 实例，建议 `isolated_application_instance`，重开实例同理。
- `mcp/test_parameter_grid.py` — `report_parameter_comparison_error` 实际抛异常，建议 `raise_parameter_comparison_error`。
- `protocols/test_sequence_exchange.py` — `image_import_plan` 实际创建序列，建议 `sequence_import_plan`。`mcp_tool_name` 实为 `call_tool` 内层业务操作名，建议 `mcp_operation_name`。
- `runtime/test_equipment.py` — `competing_resource_name` 包含删除操作，建议 `competition_scenario_name`，同步 pytest 参数字符串。
- `services/assets/conftest.py` — `equipment_cursor_tokens` 实为 `EquipmentTokenCodec` 实例，建议 `equipment_token_codec`。

**保留依据**　宿主事件区分进入、释放与退出。MCP 区分监听端口、关闭秒数、图像像素和图块字节。跨协议测试区分来源索引、成员位置、素材 ID 与记录版本。运行时区分活动通知和提交事件。素材测试的曝光秒数、文件大小字节、修改时间纳秒与实际字段一致。未发现明确单位换算冲突。

### 第 8 组 · 491–505

**DONE｜15/15 全文核对，未完文件无。** 环境检查通过，全程只读，未操作 Git、未运行测试。

以下路径均相对 `tests/integration/services/`，建议主 Agent 修订：

| 文件 | 符号及依据 |
|---|---|
| `assets/test_preview.py:276` | `decoded_edge_limit_values` → `decoded_edge_limits_pixels`，实际记录像素边长限制。 |
| `assets/test_service.py:660` | `write_commit_failure` → `raise_commit_confirmation_error`，替身抛出提交未确认异常。 |
| `assets/test_service.py:1099` | `test_file_and_frame_writes_reject_stale_versions`，实际包含文件分页读取和帧写入，应区分读写。 |
| `environment/test_environment.py:114` | `settings_home_root` → `busy_library_root`，此处是被锁定的候选素材库。 |
| 同文件 196、220 | `restored_preference_state` → `restarted_environment_service`，实际为服务实例。 |
| 同文件 283、323、339、457 | `previous_preference_file` → `previous_saved_environment`，实际为内存快照。 |
| `equipment/test_concurrency.py:137` | `continuation_cursor_token` → `database_driver_cursor`，SQLAlchemy 事件参数是数据库游标。 |
| 同文件 307、503 | 参数化的 `first_operation_callable` 实为字符串场景，建议 `operation_order_case`，同步装饰器及引用。保留并发辅助函数中的真实 callable。 |
| `equipment/test_deletion.py:129,178,579` | `original_profile_detail` → `original_delete_input`，实际为 `EquipmentDeletionInput`。其他真正的详情对象保留。 |
| `equipment/test_deletion.py:100` | `replacement_equipment_profile` → `replacement_profile_receipt`，实际为提交回执。 |
| `equipment/test_concurrency.py`、`equipment/test_devices.py` | `saved_operation_state` 混用回执和详情，按赋值分别改为 `committed_write_receipt`、`saved_profile_detail`。 |

**保留依据**：素材组的矩阵 dtype、字节预算、文件身份、资产版本及设备快照各有对应断言。环境组的秒、毫秒、字节和配置来源与实际读取一致。设备组的成员顺序、历史使用标记、删除确认及分页游标均有明确消费者。共享夹具的队列按操作 ID 索引，SQL 监听器注册和移除对应一致。

### 第 9 组 · 506–519

**DONE｜小组 9｜14/14 文件全文核对完成，未完文件无。** 环境检查通过，全程只读，未操作 Git、未运行测试或业务脚本。

发现以下实质命名问题，路径相对于 `tests/integration/services/`。

| 文件及行号 | 符号 | 建议及依据 |
|---|---|---|
| `equipment/test_setups.py:480` | `removed_setup_profile` | `setup_after_filter_removal`，删除的是滤镜成员，组合仍存在 |
| `equipment/test_transactions.py:288` | `record_delivery_failure` | `record_notification_then_fail`，记录通知和可见状态后抛错 |
| `media/test_fits_conversion.py:413` | `mapped_apng_bytes` | `apng_mapping_handle`，实际为可检查关闭状态的 mmap 句柄 |
| `media/test_image_batch_boundaries.py:83` | `asset_storage_directory` | `operation_stage_directory`，实际位于操作暂存区 |
| 同文件 `:145` | `source_file_name`、`patched_service_instance` | `patched_function_name`、`patched_target_module`，实际用于模块属性查找和替换 |
| 同文件 `:184` | `publish_second_then_cancel` | `fail_first_then_cancel_second_conversion`，第二次转换前取消，无发布动作 |
| 同文件 `:290` | `managed_file_records` | `managed_media_paths`，对应 `publish_asset_stage` 首参，同组 `test_import_fast_path.py` 有直接佐证 |
| 同文件 `:367` | `record_failed_cleanup_update` | `raise_cleanup_update_error`，直接抛错，无记录动作 |
| `media/test_import_fast_path.py:71` | `test_import_without_content_digest_and_durable_manifest` | `test_import_persists_manifest_without_content_digest`，实际要求清单持久化 |
| `media/test_imports.py:275` | `test_preflight_rejects_source_changed_before_publication` | `test_queued_import_rejects_source_changed_after_commit`，源文件在提交受理后被替换 |

**其余保留依据**

- 设备组合与事务两份文件区分成员顺序、版本、提交回执和变更通知。
- 访问、追加检查点、素材删除、帧删除、导出五份文件区分文件物理身份、记录版本、存储键、确认令牌及释放和验证字节数。
- FITS 转换、批量边界、快速导入、导入身份四份文件区分样本位深、通道数、像素数组、内存预算及源文件替换。
- 导入回执、重试资格和导入流程三份文件区分操作 ID、单元索引、预览绑定与分页总数，保留 `exposure_s`、`temperature_c`、`focal_length_mm` 等协议键。

未发现明确单位换算命名错误。以上候选交主 Agent 统一改名及检查。

### 第 10 组 · 520–534

**DONE｜小组 10，全文核对 15/15，未完文件无。** 环境检查通过。发现以下命名语义偏差，路径均相对 `tests/integration/`。

| 文件及行号 | 建议改名及依据 |
|---|---|
| `services/media/test_queue.py:138` | `wait_for_shutdown` → `wait_for_worker_release`，实际等待释放事件 |
| `services/media/test_upload_lifecycle.py:126,128` | `recorded_read_sessions` → `read_transaction_connections`，`record_read_session_start` → `record_read_transaction_start`，监听引擎 begin，收集连接 |
| `services/nodes/test_node_execution.py:86` | `created_driver_paths` → `received_executable_paths`，记录工厂收到的可执行文件路径 |
| 同上 `:344,484` | `report_second_frame_error` → `raise_second_frame_error`，直接抛错。`source_operation_inputs` → `multiply_operation_inputs`，实际传给乘法节点 |
| `services/test_software.py:69` | `reloaded_preference_file` → `reloaded_environment_settings`，实际为已加载配置对象 |
| `storage/library/test_environment_backends.py:31,48` | 两个测试名中的 `degraded_dependency` 建议改为 `broken_dependency`，与断言状态一致 |

其余保留依据按组归纳：

- **媒体 7 文件**：原始选择索引、计划快照、操作回执、暂存键、物理身份及记录版本区分明确。SER 帧数、字节预算和 TTL 秒数与消费处一致。
- **节点及软件 4 文件**：画布缓存引用、试算与正式发布结果、参数增益和显示像素坐标均对应实际断言。
- **存储 4 文件**：库实例标识与运行实例标识、租约释放、发布中断及独立媒体路径夹具职责明确。

未发现单位换算错误。未写入、未操作 Git、未运行测试或业务脚本。

### 第 11 组 · 535–549

DONE｜小组 11，全文核对 **15/15**，未完文件无。环境检查通过。

**发现实质命名问题**

- `tests/packaging/test_distribution.py`：夹具中的 `payload_content_bytes` 实为字符串，建议 `fixture_file_text`。`descriptive_name_values` → `registry_entry_names`，`symlink_entries_symlink` → `symlink_archive_path`，`drifted_source_drifted` → `modified_registry_metadata`。`suites_separate_suite`、`suites_separate_selected` 建议分别改为 `software_suite_name`、`selected_pytest_arguments`。
- `tests/performance/__main__.py`：`imported_module_name` 实为模块对象，建议 `benchmark_scenario_module`。`diagnostic_code_value` 实为 Git 身份映射，建议 `git_identity_mapping`。`command_run_started_run` → `benchmark_start_seconds`。`recorded_measurement_value` 实为命令参数，建议 `command_argument_text`。`sanitized_command_sanitized_values`、`command_compare_comparison`、`parser_list_parser` 等存在重复填词。`prepare_fresh_output_path` 的 `artifact_file_path` 实为目录。
- `tests/integration/storage/media/test_media_staging.py`：`test_stage_copy_preserves_replacement_after_failed_write` 实际调用 `write_staged_file`，建议将 `stage_copy` 改为 `stage_writer`。

**其余保留依据**

- 媒体存储 6 文件：暂存键、正式路径、物理身份及字节预算区分明确，多字节样本断言按字节计量。
- 节点存储 3 文件：缓存标签、节点归属、暂存与发布路径对应实际操作。
- 矩阵 2 文件：BHWC、像素尺寸、通道数、dtype 与 chunk 形状对应实际断言。
- `test_local_tests.py` 的毫秒到秒转换正确，`tests/performance/__init__.py` 的 `PROJECT_ROOT_PATH` 与入口引用一致。

仅只读核对，未改文件、操作 Git、运行测试或业务脚本。

### 第 12 组 · 550–561

**DONE｜小组 12，全文核对 12/12，未完文件无。** 环境检查通过。只读，未修改、未操作 Git、未运行测试。

**建议主 Agent 处理的实质命名问题**，路径均相对 `tests/performance/`。

| 文件 | 原符号 → 建议名称 | 依据 |
|---|---|---|
| `journeys/media_host.py:56` | `project_root_path` → `fixture_source_directory` | 实际接收 FITS 生成目录 |
| `journeys/media_host.py:77` | `expected_outcome_measurement_measurements` → `allowed_http_status_codes` | HTTP 状态码集合 |
| `journeys/media_host.py:159` | `worker_process_record_process` → `isolated_host_process` | 宿主进程句柄 |
| `journeys/media_host.py:343` | `is_readiness_success_state` → `ready_marker_file_path` | 实际为 Path，与设备旅程一致 |
| `database/business.py:78` | `transaction_timeout_seconds` → `lock_timeout_seconds` | 传入数据库锁等待配置 |
| `mcp/business.py:68` | `should_use_public_entry` → `should_wrap_business_operation` | False 分支同样调用公开入口 |
| `mcp/node_preview.py:174` | `render_elapsed_times` → `render_elapsed_samples_ms` | 采样值已乘 1000 |
| `mcp/token_cost.py:227` | `operation_definitions_by_category` → `operation_names_by_category` | 映射值仅含操作名称 |

**报告键另核对**：`journeys/media_host.py:306` 的 `import_wait_ms` 包含提交耗时。`http/business.py:948` 的 `receipt_bytes` 统计重新序列化后的 JSON 长度。保留现有报告契约，交主 Agent 裁决。

**保留依据**：入口检查区分场景 ID 与文件路径。前端正确区分 MiB 和字节。设备旅程及宿主包装区分预热、正式轮次和毫秒指标。HTTP/MCP 管理流程区分原始行版本、文件标识、操作回执和清理结果。预览区分像素尺寸、通道与编码字节，令牌统计区分请求与响应。

### 第 13 组 · 562–573

DONE。Inventory 562–573 共 **12/12 文件全文核对完成**，未完文件无。环境检查通过，全程只读。

**建议主 Agent 处理以下命名问题**，路径均相对 `tests/performance/storage/`。

- `fits_import.py`、`image_import_matrix.py` 的 `checkpoint_window_count` 实际表示每窗口文件数，建议 `checkpoint_file_count`。
- `image_import_matrix.py` 的 `is_aggregate_media_asset` 实际判断素材数量是否符合对应导入模式，建议 `is_asset_count_expected`。
- `import_transaction_audit.py` 的 `DEFAULT_TRACE_DOCUMENT_PATH` 实际指向报告目录，建议 `DEFAULT_TRACE_REPORT_DIRECTORY`。`TransactionCoverageResult.transaction_window_ns` 返回时长，建议 `transaction_duration_ns`，与同文件起止区间参数区分。
- `media_formats.py` 的 `frame_timestamp_ns_values` 直接写入 SER 时间戳字段，建议 `ser_frame_timestamp_ticks`，避免误标纳秒。
- `ser_report.py` 的 `calculate_output_throughput_mebibytes` 实际单位为 MiB/s，建议补全 `_per_second`。

**其余保留依据**

- FITS、媒体格式与导入分析组的像素宽高、输入输出字节数、相对键与文件路径均可由生成和断言位置区分。`import_profile.py` 的探针目标与报告指标键分别保留。
- `io_operations.py` 的分块字节数与秒转毫秒计时一致。
- SER 导入、采样与报告组的帧数、CPU 秒、RSS 字节和 MiB 换算对应，保留现有报告键。
- `support/__init__.py` 仅包说明，`async_bridge.py` 明确专用事件循环生命周期，`benchmark_metrics.py` 的采样秒数及百分位小数比例与计算一致。

未修改文件，未操作 Git，未运行测试或业务脚本。

### 第 14 组 · 574–587

DONE，14/14 文件全文核对完成，未完文件无。环境检查通过，全程只读，未操作 Git、未运行测试。

**实质命名及引用问题**（路径均相对 `tests/performance/support/`）

| 文件 | 符号与建议 |
|---|---|
| `profiler.py:619,624` | `attach_engine`、`detach_engines` 引用失配，应同步 `profiling_sql.py` 的 `attach_database_engine`、`detach_database_engines` |
| `profiler.py:696`、`profiling_sql.py:705` | `elapsed_duration_seconds` 实际均为毫秒，改 `elapsed_duration_ms` |
| `profiler.py:44,330` | `format_sql_statement_name` 实际格式化通用异常，改 `format_span_failure_message`。`source_line_text` 实际为整数行号 |
| `profiling_futures.py:156,226` | `is_readiness_success_state` 实际为 `ready_ns` 时间戳。`phase_start_timestamp` 在启动回调中实际为布尔值，改 `is_future_running` |
| `profiling_sql.py:702,808` | `database_table_names_mapping` 此处实际为表名元组，且后续复用为字典。`measurement_row_records` 实际为消费行数 |
| `profiling_astrophoto.py:363`、`profiler.py` | `destination_target_path` 实际为被补丁替换的类或模块，建议 `patch_target_owner` |
| `profiling_files.py:132` | `primitive_operation_name` 同时覆盖业务边界和底层操作，建议 `file_operation_name` |
| `reporting.py:552` | `format_display_path` 实际格式化报告指标，改 `format_report_metric` |
| `check_measurement.py:43,215,334,346` | `set_clock_milliseconds` 实际累加时钟。`verify_zero_trace_sample_limit` 实际上限为 2，另验空样本。`workflow_stage_name` 实际为统计字典。`check_host_failures` 实际模拟宿主写入测量结果 |

**保留依据**

- `equipment.py`、`media.py`、`postgres.py`、`runtime.py` 的预期设备 ID、导入分阶段毫秒、独立数据库生命周期及排队任务名称与消费方式相符。
- `profiling_trace.py`、`profiling_views.py` 的纳秒区间、微秒事件和毫秒汇总换算一致，保留 Trace 固定键。
- `protocol.py` 的动态字段、协议引用遮蔽及公开投影指纹职责明确，保留外部字段拼写。

其余改名及检查交主 Agent 统一处理。

### 第 15 组 · 588–601

DONE｜小组 15，全文核对 **14/14**，未完文件无。环境检查成功，只读，未操作 Git、未运行测试。

**优先同步两处失效引用**

- `tests/support/host/verify_equipment.py:16` 及调用处仍使用旧名。按 `verify_isolation.py` 现有声明同步 `database → read_database_identity`、`endpoint → build_http_endpoint_url`、`host → open_isolated_host`、`owner → resolve_port_owner_process`、`production → run_production_isolation_check`、`target → build_target_headers`、`url → build_mcp_endpoint_url`。
- `tests/performance/support/scenario.py:262` 的 `"sampled" in locals()` 与第 242 行 `sampled_memory_snapshot` 不一致。

**实质命名问题**

- `scenario.py` 的 `is_activation_state` 实为上下文管理器，`benchmark_trial_record` 形参实为索引，`wall_elapsed_seconds_record_seconds`、`cpu_elapsed_seconds_record_seconds` 单位重复，RSS 起始量和峰值应明确 bytes。
- `trace_compare.py` 的分类映射推导式 `span_name_key` 实为类别名。
- `media_lifecycle.py` 的 `postgres_connection_object` 实为事务管理器，`managed_file_records` 实为 `ManagedMediaPaths`，`record_registration_failure`、`record_publication_interruption` 实际主动抛错。
- `media_repair.py` 的 `artifact_file_path` 查询结果实为 `ManagedFileRecord`，`recorded_measurement_value` 实为像素填充值。
- `preview_service.py` 的 `artifact_output_path(s)` 实为像素帧缓冲区或取消结果。
- `service_actions.py` 的 `measurement_row_records` 实为文件 ORM 记录，`variant_first_recorded_record` 等实为文件 ID，`operation_restored_record`、`restored_frame_result` 实为第二次排除的结果。
- `verify_isolation.py` 的 `is_readiness_success_state` 实为就绪文件路径，`is_operation_allowed_state` 实为 HTTP 方法列表，`production_timestamp_value_record` 实为工具定义，`worker_process_record_process` 重复。

**保留依据**：`sources.py` 宽高与数组维度及像素单位一致。`application.py`、`equipment.py` 对应应用生命周期和 MCP 操作。`environment.py`、`extension/__init__.py`、`joint.py` 的隔离端口、宿主发现入口、资源摘要和实例标识均有明确消费者，保留固定协议拼写。四个 workflow 的 `artifact_root_record` 可统一改为 `benchmark_artifact_root`。

### 第 16 组 · 602–620

DONE｜小组 16，全文核对 **19/19**，未完文件无。发现 4 个文件有实质命名问题。

| 路径（相对 `tests/support/`） | 符号及建议 |
|---|---|
| `host/verify_lifecycle.py` | `postgres_connection_object` 实为 HTTP 连接，4 处改 `host_http_connection`。`is_operation_failure_state` 实为状态响应字典，改 `listener_conflict_status`。`artifact_file_path` 在 `send_listener_request` 中实为 API 路径，改 `listener_request_path`。 |
| `host/verify_media_imports.py` | `expected_outcome_measurement_measurements` 改 `accepted_http_status_codes`，`base_reference_record` 改 `host_api_base_url`，`declared_channels_record` 改 `expected_channel_count`。 |
| `nodes/geometry.py` | `_read_fixture_fits_reader`、`_write_fixture_fits_writer` 动作重复，建议改 `_fixture_fits_reader`、`_fixture_fits_writer`。 |
| `runtime_http.py` | `is_isolated_runtime` 两个分支均隔离，实际控制 Probe 扩展，建议改 `should_enable_probe_extension`，同步关键字调用方。 |

其余 15 个文件保留依据：

- HTTP、MCP、监听和日志夹具区分身份头、协议字段、端口占用与日志快照。
- 图像和媒体夹具区分像素尺寸、字节偏移、文件物理身份、素材 ID 与行版本。
- 节点夹具区分输入输出端口、画布位置、发布代次及试算来源。
- PostgreSQL、Probe 和临时根夹具区分连接权限、期望版本、当前版本与目录身份。

环境检查成功。全程只读，未操作 Git、未运行测试或业务脚本。

### 第 17 组 · 621–636

DONE｜小组 17，已全文核对 **16/16**，未完文件无。环境检查通过，未写入、未操作 Git、未运行测试。

**建议主 Agent 修正以下命名**

- `tests/unit/api/test_media_queries.py`：`expected_page_count` → `expected_maximum_item_count`，实际断言每页条目上限。`encoded_page_text`、`invalid_page_text` 相应改为 `encoded_limit_text`、`invalid_limit_input`，后者包含整数和布尔值。
- `tests/unit/api/test_request.py`：`test_empty_body_is_distinct_from_an_explicit_object` 与断言结果不符，两者均解码为 `{}`。建议 `test_optional_empty_body_and_explicit_object_decode_to_empty_mapping`。
- `tests/unit/architecture/test_check_architecture.py`：首组 `expected_target_module` 同时包含 `winerror`、`st_file_attributes` 属性，建议 `expected_forbidden_reference`。
- `tests/unit/core/filesystem/test_windows.py`：`loaded_adapter_module` 实为 `runpy.run_path` 返回的命名空间字典，建议 `loaded_adapter_namespace`。
- `tests/unit/core/i18n/test_dialog_titles.py`：`picked_source_kind` 是预期传给选择器的类型，测试实际取消选择，建议 `expected_picker_kind`。

**其余保留依据**

API 错误与安全测试区分公开响应、请求来源及部署信任。架构翻译测试区分资源路径与诊断码。配置测试区分已保存配置、启动覆盖及生效设置。错误测试区分公开详情、诊断证据与核账标识。文件系统测试区分请求字节数、累计读取量、重试秒数和相对存储键。翻译测试区分语言选择、消息键与回退文本。

参数改名需同步 pytest 参数字符串、函数签名及断言引用。

### 第 18 组 · 637–651

DONE｜小组 18，已全文核对 15/15，未完文件无。环境检查通过。

发现 2 处实质命名偏差，建议主 Agent 统一处理。

- `tests/unit/mcp/test_activity.py` — `notify_activity_failure` → `raise_activity_notification_error`。替身记录尝试后主动抛错，原名容易理解为发送失败通知。
- `tests/unit/mcp/test_media_inputs.py` — `test_media_page_input_rejects_non_integer_limits` → `test_media_page_input_rejects_non_integer_and_out_of_range_limits`。参数含整数 `0`、`201`，原名遗漏范围校验。

其余保留依据：

- Core、Database、Domain（5 个）区分编码字节、解码记录、SQLSTATE 与应用错误码，曝光计算及角色断言语义一致。
- Host（5 个）区分释放阶段、资源引用、源目录与暂存目录、宿主环境及翻译投影。
- MCP（5 个）防抖秒数、监听端口、权限谓词、协议字段与引用编码方向明确，保留动态绑定名称。

全程只读，未操作 Git，未运行测试或业务脚本。

### 第 19 组 · 652–667

DONE｜小组 19，全文核对 **16/16**，未完文件无。环境检查通过。

**发现 3 处实质命名问题**，供主 Agent 统一处理。

- `tests/unit/schemas/test_equipment.py`：`validated_equipment_fields` 实为验证前的输入字典，建议 `equipment_create_payload`。
- `tests/unit/schemas/test_equipment_setup.py`：`SECOND_ACCESSORY_IDENTIFIER` 被用于 `filter_inactive` 警告，建议该处使用独立的 `FILTER_PROFILE_IDENTIFIER`。
- `tests/unit/services/equipment/test_rules.py`：`ACCESSORY_PROFILE_ID`、`ALTERNATE_ACCESSORY_ID` 在停用成员测试中实际指滤镜，在跨角色测试中还指其他设备。建议按实际角色拆分或使用中性成员标识。

**其余保留依据**

- MCP、节点（3）：注册归属、运行时可用性、声明端口及双语资源路径与实际引用一致。
- Schema（5）：区分传输别名、内部属性、版本、分页游标与工作流节点 ID。
- 素材及环境服务（3）：确认期限秒转纳秒正确，配置来源、生效值和像素单位明确。
- 设备服务（3）：投影、成员顺序、确认范围及字符长度单位明确。
- 媒体服务（2）：采样位深、通道数、帧字节数、时间戳 ticks 与读写断言一致。

全程只读，未操作 Git、未运行测试或业务脚本。

### 第 20 组 · 668–681

DONE｜小组 20，已全文核对 **14/14**，未完文件无。环境检查通过。

发现两处实质命名问题，建议主 Agent 统一处理。

- `tests/unit/services/nodes/test_preview_stretch.py` — `test_extreme_stretch_increases_background_contrast_and_clips_highlights`、`extreme_display_contrast` 实际对应 `strong` 模式，建议将 `extreme` 改为 `strong`。
- `tests/unit/storage/test_import_transaction_audit.py` — `ImportTransactionAuditRunner` 实际继承 `unittest.TestCase`，建议改为 `ImportTransactionAuditTestCase`。

其余保留依据按组如下。

- 节点及工作流 5 文件：候选轮次、像素坐标、采样码、缓存字节和原生/公开画布 ID 可由赋值与断言区分。
- 标准检查 6 文件：违规名称属于刻意构造的源码样例，诊断编号、证据等级和符号引用须保留。
- 存储 3 文件：身份回执字段、纳秒时间、操作 ID 与存储键均对应实际契约。

全程只读，未操作 Git、未运行测试或业务脚本。

[返回任务计划](plan.md) · [最新交接](log.md)

以下为原计划分层前的完整快照，仅供按需核查。原分工、授权、去重要求、操作建议和接续点均按当时口径保留，不作为当前执行指令。

- [原会话收尾与未验证事项](#归档交接)
- [3.1 检查器证据](#31-接续点)
- [3.2 后端操作与验证](#32-接续点)，按 Inventory 编号或文件名检索。
- [原分工](#当前任务分配)及[原验收要求](#todo)

---

# 第三阶段 · 前后端命名整改与重复逻辑清理

## 当前状态

3.1 首轮规则复核完成，3.2 后端整改进行中。用户已将本次 Goal 从方案 A 切换为[方案 B 并行整改](#并行执行管理)，取代此前的单 Agent 限制。设计采用 Standard，实施默认 targeted。恢复执行时从第 374 个文件的未验事项接续，复用仍有效的证据。

首轮 HEAD 为 `0f2971cc`，工作树已有规则、测试和文档变更。Miniconda 已卸载。清除当前检查子进程继承的失效 Miniconda 路径、环境变量与证书指向后，`.\scripts\check_semantic_rename.ps1 -Check Environment` 通过，宿主 uv Python 3.12.16，188 个包兼容。新会话先查环境，不能清除其他有效环境的变量。

### 归档交接

- 本次 Goal 已清除，未启动子 Agent。并行分工仅为预案，恢复前核实新会话的目标与授权。原 Goal 限定的脚本授权不自动延续。
- 工作保留在本机 `backend-frontend-backup` 工作树，HEAD 为 `0f2971cc`。未暂存、未提交、未推送。工作树包含此前改动和未跟踪文件，包含本计划和新增模块。接续时先核对 `git status --short --branch`，保留现有差异。
- 3.2 已核销 374 / 681，剩余 307 个。第 374 个 `image_atom_report.py` 与第 379 个 `image_report.py` 优先核对逐行计时定位、缓存命中时的报告、单位与资源汇总。第 376 个已核销。其余范围见[当前任务分配](#当前任务分配)。前端尚未进入 3.3。
- 收尾时宿主环境预检、`git diff --check`、第 374、375、378、379、385、387 个文件的 Ruff 通过。宿主 pytest 的 `test_architecture_probe.py::test_offline_report_tracks_each_completed_preview_once` 两项通过，仅覆盖合成 UI 和 MCP 时间线。全范围 Standards 扫描 681 个文件，仍有 `tests/contract/http/test_responses.py:35` 的 `displayName` 一项 API001，处理时保留序列化别名映射断言。
- 旧开发库未移除，日常宿主未重启。数据库索引及结构版本改动已有隔离测试证据，日常库处理仍待后端批次收尾时重新核对归属、版本、锁和素材保护。未执行全量回归、性能负载、实机或页面操作。

### 3.1 接续点

- Inventory 含根入口 677 个 Python 文件，前端报告与文件枚举逐路径相符，共 316 个。首次 Standards 与前端无抵扣报告复现第二阶段计数。尚未核销逐文件业务整改。
- 后端 `scripts/standards/contracts.py` 及 `tests/unit/standards/test_declaration_rules.py` 先复现 5 项失败。补齐位置参数、外层 Annotated 别名、非字面量默认字段冲突检查，排除 ClassVar 误报，保持输入输出独立。宿主 `-m pytest tests/unit/standards -q --tb=short` 270 通过，专项 Ruff、格式和 6 个规则测试文件命名通过。业务范围仍有 10 项。`test_responses.py` 的 `displayName` 与别名断言成对，3.2 保留映射测试能力。
- 前端 `eslint/naming-rule.mjs`、`eslint/naming-semantics.mjs` 和 `tests/integration/namingRules.test.ts` 修正协议类型内方法与本地成员漏检、同目录组件测试和基准文件名误报。复核动作词、观察器替身绑定、条件分支资源角色和字符串切片。保留数组切片的集合要求及同名本地方法检查。Vitest node 命名专项 63 通过，专项 ESLint、typecheck:test、差异空白检查通过。`pnpm -C src/frontend exec node eslint/generate-naming-baseline.mjs --report` 最新原始 3,455、匹配 2,958、剩余 497、失效 159、解析失败 0。减少的 75 项包括 46 个同名 Vue 组件测试文件。历史基线未改。
- `naming-contracts.mjs` 修正 HTTP 异常类来源、导入别名、属性覆盖与注册键数值相加。模板挂载键检查识别字面属性并区分动态选择器，测试标题区分 Vitest 别名、局部同名函数和正则测试。最终 `pnpm -C src/frontend exec vitest run --project node tests/integration/namingRules.test.ts` 67 通过，专项 ESLint 和两套 typecheck 通过，重扫计数不变。3 个 HTTP 小写错误码均出自测试替身，待 3.8 核对实际断言。3.1 核销范围为初次清单和已复现规则缺陷。后续逐文件发现误判时独立回到 3.1，不将所有诊断预判为真实违规。

- 3.2 中独立回查 NAM009。补 11 个比较表达式正反样本，改前 6 个失败。按 SQLAlchemy 列工厂、参数注解和同文件 Mapped 字段、NumPy 与 Torch 操作数区分查询表达式和掩码。保留标量、遮蔽、身份和成员判断检查。跨模块映射需使用明确类型证据，未按名称猜测。规则专项 281 通过，规则文件 Ruff、格式与空白检查通过，677 文件全量诊断与改前逐项相同。

### 3.2 接续点

- 首批核对前 17 个文件，根入口至 `src/astrophoto/api/routes/assets.py`。根入口的宿主导出与列表复制符合 ComfyUI 发现契约，包入口仅有职责说明。HTTP 绑定负责租约和实例，取服务仍需区分可空绑定与服务类型。连带全文核对了 `equipment_queries.py`、`media_queries.py`、`schemas/schema_models.py`、`tests/unit/api/test_security.py` 和 `tests/integration/api/test_pixels.py`，后续复用未变证据。
- HTTP 错误投影区分字段名和响应头，日志时间标明秒。浏览器与 Agent 混合标记已在策略入口拒绝，删除四处重复判断，保留浏览器目标对任意 Agent 头的限制。安全、错误、日志、身份矩阵与原生流专项 40 通过。像素流复用同一内存视图，验证分块 3+1、断连与租约释放。合并测试客户端、日志快照与清理断言，像素及路由组、环境配置专项 7 通过，测试重构后像素 2 项复测通过。
- 请求体区分路由预算与实际生效预算，相等时仍由宿主报错。保留动态 204 和固定 204 的不同时机，以及路由预检和正式注册两步。请求、路由、调度、响应及 MCP 设备模型专项 37 通过。三类 HTTP 分页复用 `HttpPageQueryModel`，URL 正整数使用 `parse_positive_decimal`，保留帧位置零值和 MCP 严格类型。查询、预览、设备与 MCP 分页专项改前改后各 45 通过。各批有重叠，不累计。
- 首批 16 个变更文件的 Standards、Ruff、格式与差异空白检查通过。未执行全量回归、日常宿主重启或日常库变更。
- 第 18–33 个文件从 `api/routes/cache.py` 至 `core/config/__init__.py`。连带全文核对 `services/nodes/cache.py`、HTTP 的 `test_canvas_cache.py` 和 `test_media_management.py`。缓存名称改用 Annotated 类型别名，验证 minLength 和别名往返。三组媒体路由共享准入策略，保留上传字节预算、空文件拒绝与清理。aiohttp 迭代器已在空块停止，移除循环内不可达分支。预览共用发布引用，保留租约。软件配置共用写入策略，目录读取、状态关闭判断、工作流预算、线程取消与释放各自保留。
- 宿主 `-m pytest` 缓存、媒体路由及上传、预览、软件及状态专项改前改后分别 7、13、3、5 通过。11 个涉及文件的 Standards、Ruff、格式与差异空白检查通过。Environment 通过，Inventory 未变。`scripts/check_standards.py --format json` 677 文件余 8 项，NAM027 × 6、API001、DBN004。
- 第 34–42 个文件从 `core/config/manager.py` 至 `core/errors/exceptions.py`。连带全文核对 `services/environment/service.py`、`schemas/environment.py` 和 `tests/unit/core/errors/` 下的 test_errors、test_error_details。配置别名按所属模型解析，保留 TOML 的 port 与 HTTP 的 mcp_port。复用进程覆盖映射，一次计算重启差异，保留磁盘复核与写入锁。关联字段对共用形状和成员判断，模型、接口各自传入许可范围。新增畸形输入与接口字段范围收窄测试。
- 宿主 `-m pytest` 改前改后均通过。unit/core/config、integration/core/config 和 unit/services/environment/test_service 共 68 项，integration/services/environment/test_environment 与 HTTP test_environment 共 33 项，unit/core/errors 与 HTTP、MCP 设备输入错误边界共 60 项。7 个修改文件的 Standards、Ruff、格式及差异空白检查通过。
- 第 43–49 个文件从 `core/filesystem/__init__.py` 至 `core/logging/__init__.py`。连带全文核对 `storage/nodes/cache.py`、unit/core/filesystem 的 test_files、test_paths 和 integration/storage/nodes 的 test_cache_storage。共用 lstat 结果上的链接判断。缓存枚举只由 map_node_directories 在读取前检查画布目录，删除仍逐项检查。保留文件短读累计、无覆盖发布、JSON 溢出检查、翻译键与公开日志导出。宿主 `-m pytest` 对 unit/core/filesystem、integration/core/test_filesystem、integration/storage/nodes/test_cache_storage、HTTP test_canvas_cache 改前改后各 81 通过。3 个修改文件 Standards、Ruff、格式及差异空白检查通过，`scripts/check_architecture.py` 退出 0。下一文件为 `src/astrophoto/core/logging/processors.py`。
- 第 50–65 个文件从 `core/logging/processors.py` 至 `database/models/media_operations.py`。连带全文核对 unit/core/logging/test_processors、integration/database 的 test_schema、test_engine、conftest 及 domain/operations。日志数值限界已排除非有限值，去掉后置重复判断，保留会话关闭与独占探测。宿主 `-m pytest` 日志单元和集成专项改前改后各 48 通过。保留读写隔离、锁后身份核实、提交未知核账和提交后通知，实体映射不批量调整。
- DBN004 按授权仅把独立部分唯一索引改为 `ux_asset_operations_preview`，目录快照版本 2 → 3，同步数据库命名文档。原 test_schema 的 admin_database_engine 夹具变更保留。隔离库 test_schema、test_assets 的 fresh_database、test_postgres_lifecycle 的 auth_and_reopen 改前 3 项预期失败，改后 13 通过。验证目录列顺序、非空条件、跨调用方复用、同范围冲突、空值、索引漂移、旧版本拒绝与正常重开。test_backup、test_engine、test_transactions 和 unit/database/test_errors 共 51 通过。5 个修改的 Python 文件 Standards、Ruff、格式、差异空白检查通过。全量命名 677 文件余 NAM027 × 6、API001 × 1。
- 用户允许移除旧开发库，允许在后端批次结束时使用一次性 PowerShell 脚本，随后删除脚本。用户进一步授权本次 Goal 剩余必要脚本，其他限制保持。首次只读核实 8188 与 8765 同属 PID 13088，uv Python 3.12 main.py --cpu，状态 ready，MCP running，实例匹配 `.artifact/dev-home/.astrophoto/database/identity.json`。尚未停机或删除。执行前重新核实旧版本、身份、锁、链接与保留设置和素材的可行性，无法证明安全时停止清理。正式入口重启验证。
- 第 66–71 个文件覆盖 database/postgres。连带全文核对 test_postgres_lifecycle、test_backup 和 tests/support/temp_roots。共用平台层命令入口，去除参数转发，保留凭据隔离、目录绑定与进程复查。明确时间单位、允许启动偏差、退出宽限及凭据文件上限。隔离 lifecycle 和 backup 分批改前共 17，改后合跑 17 通过。
- 第 72–78 个文件覆盖 repositories 包入口和 assets。连带全文核对 pagination、equipment/queries 和资产仓储 test_equipment、test_sources。复用按 ID 升序分页、匹配计数、可空排序字段和页大小，保留派生结果独立去重计数。补齐跨页去重测试。宿主 `-m pytest` 对 integration/database/repositories/assets 与 services/equipment/test_pagination 的跨组合和素材翻页两项改前改后各 31 通过。两批共 11 个变更文件 Standards、Ruff、格式及差异空白通过，架构检查均通过。未注解的 SQL 比较表达式会被 NAM009 当作 Python 布尔值，已标注实际 ColumnElement[bool]，未改检查器。后续独立复核 3.1 中比较表达式的证据范围。下一文件为 `database/repositories/diagnostics.py`。

- 第 79–90 个文件从 repositories/diagnostics 到 domain/operations。复用 SQL 查询记录器、任务筛选条件和计数语句，保留活动视图一次统计、其余视图两次统计、明细分页独立上限与提交顺序。更正 master 角色说明。连带全文核对 services/equipment/devices、database/test_media_operations 及两组仓储 conftest、equipment/test_devices 与 test_setups。隔离数据库专项改前 54 通过，夹具合并后 4 项复验，改后加 unit/domain 和 exact_name 共 65 通过。10 个修改文件 Standards、Ruff、格式、差异空白检查通过。下一批 host 入口与节点适配。

- 第 91–102 个文件覆盖 host 至 source_dialog，连带全文核对 nodes/declarations/locales、test_node_views 和 test_node_registry。节点验证与执行共用禁用原因，但执行前重查启用状态。原生图像与回执复用按标识填充默认值的逻辑，保留描述符键、指纹顺序、显示投影和文件对话框清理。补测验证后停用软件及默认值回执。宿主 pytest 的节点注册、标识、视图、可选输入、几何与本地化专项改前改后各 44 通过，5 文件 Standards、Ruff、格式、差异空白及架构检查通过。下一文件为 `mcp/__init__.py`。

- 第 103–107 个文件从 mcp 包入口到 lifecycle。连带阅读全文 tests/support/mcp、单元 activity、discovery、lifecycle、集成 activity 和契约 entrypoints、discovery。对照宿主 FastMCP 中间件签名补类型，合并活动上下文与空回调，复用状态快照内的运行判断和错误投影的操作名判断。保留调用时权限复查、按需生成 Schema、会话恢复与关闭时取消。上述 6 个 pytest 文件改前改后各 23 通过，补充非字符串操作名后 test_visibility_and_input_safety 通过。7 文件 Standards、Ruff、格式和空白检查通过，架构检查通过。下一文件为 `mcp/operations/__init__.py`。

- 第 108–110 个文件覆盖 mcp/operations 包入口、assets 和 assets_inputs。保留租约、角色与名称错误映射、读取与删除的目标差异。精简和摘要视图共用分页组装，测试直接写入首条夹具的筛选字段，移除额外查库。契约 tests/contract/mcp/test_assets.py 全文核对，增加精简字段集与跨视图总数断言，改前改后各 4 通过。3 文件 Standards、Ruff、格式及空白通过。性能基准的独立精简投影待核对比较目的，未跑性能测试。下一文件为 `mcp/operations/equipment.py`。

- 第 111–112 个文件覆盖 equipment 和 equipment_inputs。素材与设备读取共用 ID 和名称二选一判断，保留 asset_id、id 错误字段差异、写入版本和权限。契约 test_assets 的分类及 test_equipment 的错误恢复和按名读取改前改后各 3 通过。4 文件 Standards、Ruff、格式和空白通过，架构检查通过。
- 第 113 个文件 mcp/operations/media.py，连带全文核对 unit/mcp/test_media_inputs 和 contract/mcp/test_media。8 种查询条件组合验证预检与幂等条件互斥，直接绑定回执读取并保留 Agent 范围与分页。导入共享模型另有限量与索引不重复约束，保留二次边界。契约 SQL 监听跨请求、限操作表，不与仓储的单会话记录器合并。两文件 pytest 改前改后各 24 通过。3 文件 Standards、Ruff、格式和空白通过。第 110 个文件后全范围仍有 NAM027 × 6、API001 × 1。下一文件为 `mcp/operations/node_preview.py`。

- 第 114–119 个文件从 mcp/operations/node_preview 到 mcp/server。预览和工作流共用动态授权，区分公开操作名与实际查图动作，保留跨次画布复查。单位测试 test_registry、契约 test_workflow、集成 test_parameter_grid 和 test_node_preview_observation 改前改后各 33 通过。短编号按会话、库、用途和原值命名，碰撞时重取，保留锁、淘汰顺序与失效核账。合并错误提示的设备类别判断。单元 test_references、契约 test_reference_recovery、test_errors 及设备 CRUD 错误专项各 14 通过。三份指南按原顺序读取、解析和验证，修正文档与监听关闭状态名，集成 test_server 与契约 test_entrypoints 各 8 通过。检查了关闭期间 403 优先于 503。10 个修改文件 Standards、Ruff、格式和差异空白通过，工作流架构检查通过。连带全文核对 schemas/node_preview、上述单元测试、契约 test_reference_recovery 和 test_errors、集成 test_server。下一文件为 `nodes/__init__.py`。

- 第 120–131 个文件从 nodes 包到 schemas 包入口，连带全文核对 unit/nodes 下 test_declarations 和 test_i18n。七种工厂共用具名帮助字段，保留浮点转换前错误顺序、公开签名、批处理端口身份、动态显示范围与几何绑定。双语目录根复用递归构建，JSON 对象键已为字符串，保留重复键、两种语言结构和字段限制。宿主 pytest 对 unit/nodes、unit/host/test_node_localization、integration/host 下 test_component_schema、test_node_geometry、test_node_views 和 test_node_registry 改前、工厂改后、目录改后各 56 通过。3 文件 Standards、Ruff、格式与空白通过。架构、i18n 检查通过，677 文件全量诊断仍为 NAM027 × 6、API001 × 1。下一文件为 `schemas/assets.py`。

- 第 132–136 个文件从 schemas/assets 至 equipment_setup。名称与搜索共用单行文本校验，保留非空、搜索、历史设备依据、版本和更新字段边界。未引用的 RecordVersionValue 已移除。单元 schemas 的素材、设备、组合及 services/assets/test_tokens 改前改后各 124 通过。五种组合成员的公开字段、模型属性、互斥声明和服务错误字段复用同一角色表。单元 setup 模型与规则、集成组合和选择器、HTTP 组合与 MCP 模型恢复改前改后各 60 通过。7 个文件 Standards、Ruff、格式与空白通过，架构通过。连带全文核对 services/equipment 的 rules、setups 及单元 schemas 下 test_assets、test_equipment_common、test_equipment_setup，集成 test_setup_selectors。
- 第 137 个文件 schemas/media 已全文读，导出授权令牌改名未完成。三态导入能力改为 import_support_status，保留 import 别名。复用幂等键和分页常量，上传 UUID 只转换一次。连带全文核对 services/media/access 及 exports/verification。4 文件 Standards、Ruff、格式与空白通过。MCP 能力、媒体分页与查询、HTTP 上传 UUID 和重试核账专项改前 22 通过。改后 21 通过，上传成功用例的隔离 PostgreSQL 关闭未确认，清理 data.lock 报 WinError 32。事后未见对应 postgres 进程或锁，单独复测该用例 1 通过，未放宽关闭策略。LOCALAPPDATA 下 astrophoto-test-96b82e41a8fd49639c0b75cffe5c103a 剩两个空子目录，缺少创建时文件身份，不手动删除。
- 第 137 个文件核对完毕。导出令牌改用 export_authorization_token，保留 destination 别名、请求摘要和本地真实路径。连带全文核对 exports/export、verification、集成 test_export、test_queue、test_ser_import、test_source_contract 及性能 workflow/media_lifecycle。性能文件仅同步属性，独立语义待其清单位置。四个集成文件 pytest 改前、改名后、去重后各 24 通过。补测令牌消费后幂等重放、读前和读后取消并重新授权，清理前 test_export 10 通过。复用目录身份校验、进度快照和验证失败写入，保留错误翻译、队列失败、发布后未知结果和文件复查时点。幂等判断合并后仍在读会话和写锁内各查一次，test_export、test_queue 15 通过。8 文件 Standards、Ruff、差异空白和架构检查通过。格式只读对照改前 7 文件有差异，改后 6 文件仍有差异，未自动修复。未运行性能测试。
- 第 138–144 个文件从 schemas/node_preview 至 services/assets 包入口。浏览器协议共用安全整数上限，保留资源正数与节点、像素零值的区别。节点尺寸改用 node_canvas_dimensions，保留 size 和坐标校验。PortSlotIndex 也用于帧号和分页偏移，现有命名引用出现在模型 Schema，保留协议。更正库状态和 MCP 展示名分组说明。软件序列化复用已有双语投影，保留各字段的序列化绑定。服务装配保留运行时订阅和动态预览偏好。连带全文核对 unit/schemas/test_workflow，配合 contract/mcp/test_workflow、integration/mcp/test_parameter_grid 和 integration/host/test_node_preview_observation 改前 32、改后 33 通过。8 文件 Standards、Ruff 和差异空白通过，4 文件既有格式差异未自动修复。
- 第 145–146 个文件 services/assets/equipment、occupancy，连带全文核对集成 test_equipment_selection、database/test_timestamps。设备首次使用复用 ORM 的 UTC 微秒生成函数，保留未填与显式解绑、历史设备、版本核对和未修改快照。占用查询合并非导出条件，保留运行中的导出、来源引用、忽略当前操作和非导出清理。pytest 上述文件、test_service 同设备和占用改名、test_export 外部清理及 test_deletion 改前 25+2、改后 27 通过。4 文件 Standards、Ruff、格式、差异空白及架构通过。
- 独立回查 3.1 的 NAM009。SQLAlchemy select().where().exists() 为 SQL 表达式，不能按文件存在性布尔值处理。新增 8 个样本，改前 5 失败，首修后 3 个别名另触发 NAM007，修正测试别名。保留路径、同名方法及导入遮蔽检查。声明专项 90、全部规则专项 289 通过。规则文件 Ruff 与格式通过。677 文件扫描与之前逐项相同，余 NAM027 × 6、API001 × 1。
- 第 147 个文件 services/assets/preview。恢复时 PowerShell 已无旧 Conda 变量，Environment 直接通过，Inventory 仍为 677。用 PreviewCacheKey 标出文件 ID、物理身份和格式，以 request_connection_predicate 区分实时连接检查与布尔值。复用四字段身份和帧字节计数，保留命中前开文件、解码后路径与库复查。集成 test_preview 与 HTTP test_asset_preview 改前和服务改后各 12 通过，加入同大小同时间不同文件号的缓存替换后 13 通过。合并测试序列、RGB 断言和真实 FITS 初始登记，移除三次占位写入及后补事务，连同 HTTP 环境实时预览用例共 14 通过。7 文件 Standards、Ruff、空白及架构检查通过。3 文件有原有格式差异。连带全文核对上述两份预览测试、support/media、performance/workflow/preview_service，后两者本批只同步夹具与调用，待各自位置独立复核。未运行性能测试。
- 第 148–150 个文件 services/assets 下 projections、rename、service。连带全文核对集成 assets/test_service 和 conftest。服务区分上一页末项与起始位置、观测到的文件与登记记录。保留改名标记 device 别名、文件归属、移动和恢复前复查，统一限量解析。列表复用曝光统计，详情独立计算。共用十组拍摄字段映射，保留省略、清空、零值和 UTC 语义。文件页、预览、编辑和排除帧共用版本准入。设备服务在核实依据后返回关联变化，避免重复比较或无变化通知。导入端同一映射及其他版本入口待各自清单位置核对。
- 宿主 pytest 对资产服务、并发、设备选择、模型、MCP 及序列与复制导入改前 101 通过，改名后服务与 MCP 49 通过，去重后加预览和 MCP 搜索共 115 通过。合并读写引擎 SQL 记录，新增来源顺序、反向引用分页和错用游标拒绝，配合令牌、删除、修复及搜索 25 通过。设备反查、时间回读、HTTP/MCP 序列交换复测 3 通过。6 个变更文件 Standards、Ruff、格式和空白通过，架构通过。
- 第 151 个文件 services/assets/tokens 及 unit/services/assets/test_tokens。标明上一页末项和单调时钟纳秒，修正 MISSING 类型。共享素材令牌的签名计算、确认范围和 JSON 错误映射，保留比较、到期边界、跨库和用途隔离。设备令牌的序列化结构不同，不合并。补测零位置、空排序值、不同动作与调用方。单测改名前后各 14 通过，去重后配合分页、MCP、删除、帧删除、修复共 27 通过。Standards、Ruff、格式和空白通过。
- 第 152–154 个文件 services/environment。入口仅说明职责，服务复用当前库布局，诊断区分已安装版本、预期版本、PostgreSQL 实际连接和 Zarr 依赖状态。保留无库和磁盘不可用返回、同会话读取与诊断脱敏。连带全文核对 unit/services/environment 及 integration/storage/library/test_environment_backends。配合库忙、容量与 HTTP 诊断持久化专项，pytest 改前改后各 10 通过，5 文件 Standards、Ruff、格式、空白通过。
- 第 155–160 个文件 services/equipment 包入口至 setups。入口仅有说明。区分设备和组合的 ID 或名称选择、保留与请求成员、读取快照与写锁会话。仅翻译名称键的唯一冲突。共用引用投影、成员数量规则及设备删除确认范围，保留输入错误与存量错误差异、写锁内重新取数。补测两台相机和两套主镜。组合占满页时，新增 SQL 断言改前 1 失败 6 通过，改后 7 通过，只查素材总数，保留下一页游标。服务测试共用带清理的 SQL 记录夹具。连带全文核对 unit/services/equipment/test_projections、integration/services 下 conftest 与 equipment/test_pagination。
- 宿主 pytest 设备投影、规则和 6 个设备服务集成文件改前 98 通过，命名专项 36 通过，去重后加 HTTP、MCP 设备读写和报错共 103 通过。组合删除、分页和两组令牌复测 29 通过。11 文件 Standards、Ruff、格式与空白通过，架构通过。
- 第 161 个文件 services/equipment/tokens 与 unit/services/equipment/test_tokens。设备引用游标区分普通 ID 和混合页的素材 ID，时钟回调明确纳秒。共用签名密钥字节数、确认有效期换算，保持独立随机密钥、作用域、填充与序列化。补测同号游标、成员换序和错误不回显。命名后 pytest 11 通过，去重后两组令牌、设备分页、组合删除共 41 通过。4 文件 Standards、Ruff、格式和空白通过。677 文件全量命名仍余 NAM027 × 6、API001 × 1。
- 第 162–164 个文件 services/media 包入口、access 和 decoding 包入口。保留运行时及解码器公开导出和动态探测入口。注册位置、文件指纹、现场身份及核实后返回值分开命名。首次查无素材复用 load_required_asset，导出首次版本判断复用 load_versioned_asset，文件检查后或写锁内目标消失仍为冲突。解析与导出共用按归属和位置取四列的 SQL，保留各自的磁盘核实。连带全文核对 integration/services/media/test_access，替身拦截打开目录。宿主 pytest 改前 8 通过，新增查询反例改后端前 1 失败 3 通过，改后加导出与预览共 24 通过，含 HTTP 与 MCP 的单图和序列交换。7 文件 Standards、Ruff、空白和架构通过，export 存在既有格式差异。
- 第 165 个文件开始后独立回查 3.1 的 NAM040。路径与流的联合类型只检查首项，10 个正反样例中 6 个失败。补齐顺序、可选、注解字符串、导入别名和遮蔽，扩展用例中修正了两个触发 NAM007 的测试别名。联合资源须同时标明两种角色，普通路径、流与容器的检查保持。宿主 pytest 规则专项 306 通过，规则文件 Ruff、格式、空白及 test_naming 的 Standards 通过。全量重扫新增 matrix、raster 各 1 项 NAM040，原有 7 项不变。当前 decoding/fits 已完成首轮命名，已连读至 probing 及 test_fits_conversion、test_image_matrix、test_decoding。改前解码与矩阵专项 108 通过，9 个可选相机样本缺失跳过。待去重及改后验证。

- 第 165 个文件 decoding/fits 及 integration/services/media/test_fits_conversion。明确路径或流、原生 dtype、数据偏移与含补齐的字节数，保留独占缓冲区判断、Siril 探针依赖语句、外部流所有权和 RAW 可选夹具。修正测试中的幂等键、导入 ID、预检计划与通道样值。复用 BITPIX 映射、缩放结论、已知字节数和单图入库断言。新增 2879、2880、2881 字节样本，核对实际文件、预估、直接复制和转换后像素。命名后 FITS 集成 49 通过，去重后加解码单测和矩阵集成 111 通过，均有 9 个外部 RAW 样本跳过，合成 DNG 已通过。4 文件 Standards、Ruff、格式、空白及架构检查通过。后续 nodes/preview/frames 复核 FITS 块常量，保留节点工作图的估算语义。下一文件为 decoding/formats。

- 第 166–169 个文件 decoding/formats、matrix、models、probing。区分容器品牌、上传原名、矩阵样本类型和像素字节视图，修正 SER 帧数与图像平面数。复用已测解码字节数、格式映射、通道范围、页面能力顺序及测试探测结果。保留 RAW 优先于 TIFF 的识别顺序，保持预检和实际解码的分别验证。Pillow 未识别图像已由 OSError 处理，tifffile 版本下限未固定，保留专门异常。连带全文核对 integration/storage/test_npy_matrix_properties。新增签名与后缀冲突、矩阵多图、多余字节、空维度反例。解码和矩阵专项命名后 72 通过，去重后加 MCP 能力、合成 DNG 和复制前替换共 75 通过。6 文件 Standards、Ruff、格式、空白通过。下一入口为第 170 个文件 decoding/raster，已全文读，尚待处理另一处 NAM040、TIFF 布局与 PNG 映射。

- 第 170 个文件 decoding/raster。区分 PNG 头与 APNG 控制块、路径或借用流、样本类型、帧区域与像素偏移。统一映射入口，解码失败时释放映射并保留外部流。TIFF 调色板保持通道在前，拼接透明度时免两次移轴。保留探测和解码各自的布局核实。补测非方形调色板、错误轴及 PNG 失败后的资源归属。宿主 pytest 的 test_decoding 命名后 59 通过，去重后配合 test_fits_conversion 中 PNG 与 TIFF 专项共 66 通过。4 文件 Standards、Ruff、格式、空白与架构检查通过。677 文件重扫余 NAM027 × 6、API001 × 1。下一入口为第 171 个文件 decoding/ser。

- 第 171–172 个文件 decoding/ser、video。连带全文核对 unit/services/media/test_ser、integration/services/media/test_ser_import 和 test_repair，后者仅同步 SER 案例。区分帧缓冲区视图、容器、轨道、帧数和 100 ns 时间戳。预检、落盘与回执共用字节公式，保留未知帧数、逐帧取消、跨块时间戳验证后再复制和实际输出长度核实。测试直接复用宿主 PyAV 接受包列表的 mux，预算替身保留目录身份。宿主 pytest 改前 29、命名后 21、去重后加未知颜色、不完整时间戳、容器签名、导入导出与修复共 39 通过。6 文件 Standards、Ruff、空白及架构通过。test_repair 其余案例有既有格式差异，待修复服务专项。下一文件为 services/media/deletion。

- 第 173 个文件 services/media/deletion 与 integration/services/media/test_deletion。连带全文核对 manifest、operations，前者未改，后者增加同事务幂等摘要判断。共用版本准入、阻断判断、库内相对键和失败恢复，保持移动前后及提交时的重新核实。写锁内复用移动后的有序清单，登记文件身份和任务项仍逐一比对。补测登记身份变化、一般写失败、提交结果未知、队列重放键冲突及缺失文件意图。宿主 pytest 改前 12 通过，命名后 8 通过、SQL 断言如预期发现 2 次读取。去重后加 HTTP、MCP 共 22 通过，写锁内仅查 1 次。意图字段合并后复测 14 通过。3 文件 Standards、Ruff、空白及架构通过，operations 有一处既有格式差异。下一入口为 exports 包。

- 第 174–176 个文件 exports 包入口、export、verification 及 test_export。包入口仅说明职责。区分授权目录、临时目录身份、已发布目录、操作项快照和已复制文件身份。共用调用方归属、幂等冲突、库外目录限制及有序四列查询，保留排队、复制和复核各次动态判断。发布和清理通过存储层清单同时验证目录身份。合并取消夹具，补测替换授权目录、保留文件只换临时目录、禁止向库内导出、验证中与完成后幂等重放。宿主 pytest 改前 16、命名后 13、去重后配合队列、过期、视频、MCP 和目录只读核验共 23 通过。4 文件 Standards、Ruff、格式、空白及架构通过。下一入口为第 177 个文件 frame_deletion。

- 第 177–178 个文件 frame_deletion 与 imports 包入口，后者仅有说明。复用目标帧定位、删除请求摘要、事务准入和失败恢复。继续区分整目录与单文件的恢复身份，保留单帧最终写锁内的冲突语义、最后一帧保护和序列原位置。复用锁内清单计算剩余与排除数量，删除后不再重复查操作和 COUNT。宿主 pytest 帧删除及恢复改前 5 通过，命名后 5 通过，新增 2 个计数断言均捕获预期的重复 SQL。去重后加整项删除、恢复、HTTP、MCP 共 28 通过。test_frame_deletion 与 test_export 共用 tests/support/media 中派生引用夹具，复测 5 通过。6 文件 Standards、Ruff、空白及架构通过，support/media 其余夹具有既有格式差异。677 文件诊断仍为原有 NAM027 × 6、API001 × 1。下一入口为第 179 个文件 imports/append。

- 第 179 个文件 imports/append 与 test_append_checkpoints。分清暂存与已发布帧、批次大小、原序列位置和追加次序。复用目标版本判断及目录清单比较，保留发布前后两次扫描、登记锁内重新读取和逆序回滚。锁内 COUNT 和 MAX 合为一条查询，预先读取仍只计数。宿主 pytest 追加、恢复、来源、转换及导出专项改前 13 通过，命名后稀疏位置 4 续写 5 通过，新增两个查询数断言如预期发现各 2 条 SQL，去重后 14 通过。2 文件 Standards、Ruff、格式、空白与架构通过。与新建素材共用来源和文件登记的可行性待第 185 个文件核查。下一文件为 imports/commit。

- 第 180 个文件 imports/commit 与 test_import_fast_path。区分工作线程绑定、预取条目、失败阶段和暂存路径，修正 5 个 NAM027。初次入队共用重放判断，保留锁内重查和 pending_retry。复用规范请求摘要及 Windows 磁盘已满错误码，设备依据仅序列化一次。去掉恒真提交标志、列表切片和不参与最终判断的成功失败计数，按持久化单元回执结算，保留取消、未知结果与上传释放。用例合并 FITS 写入与清单断言，补测 112、普通失败及队列拒绝后只回调一次。宿主 pytest 改前 41，命名后含节点及 HTTP 18，新增断言 3，去重后含队列、恢复、设备、部分失败等 54 通过。Siril 的 import_probes 和 test_import_probes 全文连读，独立临时副本安装测试暴露上传回调末尾逗号依赖，修正匹配并同步批处理定位，改前后各复测 1 通过。未运行性能负载。7 文件 Standards、Ruff、空白及架构通过，test_queue 与 2 个探针文件有既有格式差异。677 文件命名余 prepare 的 NAM027 与 test_responses 的 API001 各 1。下一文件为 imports/generated。后续核对 publish 的闲置结果、retry 与首次入队的共同字段、receipts 的单元判断。

- 第 181–183 个文件 imports/generated、models 和 prepare，连带全文核对 preview、publish 及 test_preview_reuse。明确登记字段、暂存身份、窗口内槽位与预取顺序，修正最后一项 NAM027。预取按实际需转换的文件编号，复用计划中的独立图像判断和发布文件名，保留失败后等待同批文件、实际写入前的名称验证、SER 落盘后复查及不同预算。新增混合复制与转换时跳过已预取的失败单元、原生 IMAGE 演示模式登记并回读 NPY。宿主 pytest 改前和命名后各 21 通过，混合用例改前 1 通过，去重后含追加、恢复、重选、修复及视频共 55 通过。7 文件 Standards、Ruff、空白及架构通过，publish 其余既有格式待其批次。677 文件重扫仅余 test_responses 的 API001。下一入口为第 184 个文件 imports/preview。

- 第 184 个文件 imports/preview 命名与 test_preview_reuse 首轮完成，改前专项 21，命名后预检与来源 11 通过。新增跨计划游标、尾页计数、调用方隔离测试。677 文件重扫在原 API001 外新增 NAM041，has_unknown_video_size 在布尔增量赋值时被当作缺单位的数值。独立回到 3.1 查证。预检的计数、预算、文件名和调用方复核待后续去重及验证，尚未核销。

- 独立回查 3.1 的 NAM041 与 NAM009。14 个按位运算和增量赋值样例先排除参数自身 NAM004，改前 8 项失败。现在仅在两个操作数均有布尔证据时传递判断结果，保留整数、混合类型、数组比较和普通加法检查。宿主 pytest 规则专项 320 通过，修正测试变量的 NAM025 后新增 14 项复测通过。规则 Ruff、格式、空白和 test_naming 命名通过，677 文件重扫仅余原有 API001。继续第 184 个文件。

- 第 184 个文件 imports/preview 与 test_preview_reuse 核销。读取、选择和提交共用未过期且归属正确的计划，保留重试的错误转换及取消不存在计划时的幂等处理。预览与入队复用设备依据、独立文件或整组序列的预计新增数。复用预检时的布局、目录分组、解码估值及上传集合，保留逐项错误与追加目标约束。补测原序号 0 重复、尺寸冲突、重排后选择已排除项、异主提交及游标隔离。宿主 pytest 去重后含 HTTP、MCP、设备、重试、上传共 30 通过，Siril 探针安装复测 1 通过，4 文件 Standards、Ruff、格式、空白及架构通过。下一入口为 imports/publish，已连读 test_imports。

- 第 185 个文件 imports/publish 改前专项 32 通过。test_imports 新增发布后来源版本冲突，创建与追加均按预期回滚。5 个来源的登记查询计数改前 10 次，目标 1 次，10 项通过、1 个新断言失败。独立回查 3.1 的 NAM009，SQLAlchemy Result.all() 返回序列。10 个样例改前 6 失败，修正别名样本并按查询、会话或结果类型证据识别集合，保留 NAM038 单数检查和内置、NumPy、遮蔽及同名方法的布尔判断。宿主 pytest 规则专项 330 通过，规则 Ruff、格式、空白及两份测试的 Standards 通过。677 文件重扫仅余原 API001。继续 publish 命名、登记去重和查询验证。

- 第 185–186 个文件 imports/publish 和新增 registration，连带全文核对 storage/media/identity、performance/storage/import_profile 和 test_imports。Inventory 677 → 678，仅新增登记模块。区分准备、发布、登记、拒绝回滚及错误，移除无人读取的返回计数与结果，保留回执、保存点、动态探针、部分成功与取消。共用十组拍摄字段映射、目录身份编码和新建与追加的文件登记。登记事务按文件 ID 一次读取归属和版本，5 张库内图的来源查询 10 → 1，按选择次序逐条验证和写入，物理检查及锁内复核均保留。补测 B、A、B 重复追加、丢失提交回复、校准默认值与显式空值。复用 InlineMediaRunner 受控执行。宿主 pytest 命名后 33 通过，查询用例留至去重后。追加重复改前 1 通过，去重后 test_imports 12 通过，补测 3 通过，最终追加、批次、快速路径、转换、中断、设备、改名及发布等 74 通过。Siril 临时副本探针安装复测 1 通过。10 文件 Standards、Ruff、空白及架构通过，探针原有格式差异保留。未跑性能负载。下一入口为第 187 个文件 imports/retry，已连读 test_import_receipts。各类提交未知的相同状态写入留至 operations 统一复核，须同步 import_profile 的动态绑定。

- 第 187 个文件 imports/retry 与 test_import_receipts、test_import_retry_eligibility。区分重试请求、按键保存的回执、预检授权和持久化意图，修正整数序列 ID 与路径混淆。复用归属检查、入队字段、提交和阻塞处理。请求索引仅排序一次，文件沿用仓储顺序，摘要输入只含整数、十六进制预览 ID 或空值。保留读写快照内重查、各阶段错误差异和首提与重试的重复任务处理。跨引擎 SQL 时序仍由专用夹具观察。补测重排重放、键冲突、异主重放、首次与重试中重复调度及部分失败后仅重试一次。宿主 pytest 改前 32，命名后 11，补测 2，去重后含 HTTP、MCP 共 36，共用夹具改后 23 通过。7 文件 Standards、Ruff、差异空白及架构通过，operations 仍有既有格式差异。下一入口为第 188 个文件 imports/sources，已连读 test_source_contract。

- 第 188 个文件 imports/sources、test_source_contract 及追加预检断言。明确上传、主机路径、文件 ID、预检与登记身份，用具名追加目标快照替代异构字典。目标仍先查存在性和类型，再查版本。预检和登记共用来源归属查询，继续分别在复制前与写锁内取快照。追加预检只取名称、指纹、宽、高及通道数，沿用目录清单比对。来源和目标共用元数据投影，校准独立检查，预填保留零值与 False，不带入 master 和序列拍摄时间。宿主 pytest 改前 29，命名与字段差异 9 通过，SQL 新断言改前发现完整 ORM 读取，去重后含节点、重试、追加与转换 34 通过，Siril 探针安装 1 通过。修正两个局部变量后 6 文件 Standards、Ruff、格式、空白通过，架构通过。下一入口为第 189 个文件 imports/uploads，连读 storage/media/uploads、runtime、test_upload_lifecycle。

- 第 189 个文件 imports/uploads、test_upload_lifecycle 及重试专项。上传授权用具名记录区分调用方、到期时刻与文件身份，预检、上传和启动清理复用有效期，保留各自过期边界。按查询顺序逐任务保护上传，复用预检选择、单元分组和上传键读取，保留未上传的同单元成员对重试的影响。补测混合归属整批拒绝、过期后一微秒仍保护排队任务和不同任务同序号。宿主 pytest 改前 20，命名后 8，多任务改前 1，去重后含 HTTP、恢复与设置 26 通过，Siril 探针安装 1、提取函数定名后 2 项复测通过。9 文件 Standards、Ruff、格式、空白与架构通过。678 文件命名仅余 test_responses 的 API001。下一文件为 manifest，已连读 recovery/startup。

- 第 190 个文件 manifest、test_deletion 及删除、单帧与导出调用方。登记身份和现场清单分开命名，复用 MediaManifestSnapshot、四列身份查询和可空指纹编码，加入大小与排除状态后只取六列。移除闲置字典和重复字段，保留签名顺序、引用上限及事务内修复后复核。新增无法读取与确知缺失、文件变更与额外文件并存、非法指纹的断言。宿主 pytest 改前 14 通过，新增 SQL 断言发现完整 ORM 读取，命名阶段其余 14 通过，去重后含修复、导出、删除、恢复和 MCP 共 54 通过。路径参数传递错误曾返回 ENV_BLOCKED，核实路径与 Environment 后 6 文件 Standards、Ruff、格式、空白及架构通过。下一文件为 operations，已连读 services/nodes/resources、performance/check_entrypoints。

- 第 191 个文件 operations。区分上次队列拒绝与当前队列可用性，确认所有原状态写入均为 unconfirmed、committing 后共用专门入口，保留异常分支各自的传播与核账。复用队列错误结构、仓储返回的同会话操作项和存储层文件身份解码，保留检查点合并、清理拒绝与独立写事务。同步性能探针动态绑定，计量键不变。补测状态阶段及 NPY 正式节点定位、文件 ID 与身份。宿主 pytest 相关入口改前 7，队列等命名后 8，补测 4，去重后含发布、追加、取消、恢复、节点与视频探针绑定 39 通过，Siril 临时探针安装 1 通过。未跑性能负载。15 文件 Standards、Ruff、差异空白和架构通过，repair、support/media、import_profile 有既有格式差异。下一入口为 pixels 与 preview。

- 第 192–193 个文件 pixels 与 preview。缓冲区在素材和矩阵预览中为 uint8，在文件节点预览中为 uint16le，保留按入口声明格式。区分轴采样数、有限样值、显示黑白点和可原位修改的 float64 工作副本。FITS 和 NPY 共用显示拉伸与打包，保留负 BSCALE、流归属、常量图与非有限样值处理。新增灰度与 RGB 两格式逐字节对照、部分无效样值平均和负缩放原始读回。宿主 pytest 的 HTTP test_asset_preview 和矩阵读回改前、命名后各 13 通过，去重后加缓存、像素流与节点显示 22 通过。4 文件 Standards、Ruff、格式、空白通过。下一文件为第 194 个 receipts。

- 第 194 个文件 receipts 与 test_import_receipts。区分全局计数、当页结果与追加字段。结算、单元页和重试复用优先已提交成员的判定，保留首项失败、重试资格与调用方限制。列表、回执共用无填充 JSON 游标编码与解析，分别保留时间和 ID、任务 ID 和偏移量的验证，不改预检格式。补测已提交成员优先、异主不可重试、待处理分页、跨任务及跨用途拒绝。宿主 pytest 改前、命名后各 5，去重后含 HTTP、MCP、取消、导出与删除共 33 通过，Siril 探针安装 1 通过。4 文件 Standards、Ruff、格式、空白及架构通过。678 文件诊断仍仅原 API001。下一入口 recovery 包，已全文连读 imports、management、snapshots、startup 及 test_recovery。

- 第 195–196 个文件 recovery 包入口与 imports。入口只说明恢复职责。区分暂存身份、已登记名称键、目标相对键和补偿后可清除的操作项。恢复继续以已提交阶段和登记 ID 为准，保留持久化整组与逐项清单、目录归属、冲突保留和逐文件回滚。复用改名与恢复的同类型唯一名称查询，只查 ID，改名排除自身。移除同次回滚的重复清理分支及重复计数。三组名称冲突场景改前均在全行查询断言失败，其余 7 项改前与命名后通过。去重后含追加、重新选择、改名等 23 通过。5 文件 Standards、Ruff、格式、空白及架构通过。下一入口 recovery/management，后续共用恢复和导出快照，核对 test_recovery 夹具。

- 第 197 个文件 recovery/management 与 test_recovery。明确操作快照、持久化意图、暂存和现场文件身份及已发布目录。整项与单帧删除共用恢复后重新确认的处理，保留两种错误码、收据与实物冲突、移动后复查及修复核账。合并受控队列执行和记录读取。补测提交后单帧清理失败、两次启动、重放版本与释放字节。宿主 pytest 改前和命名后各 20 通过，去重后含目录归属与新引用恢复共 24 通过。2 文件 Standards、Ruff、格式和差异空白通过。下一入口 recovery/snapshots。

- 第 198–199 个文件 recovery/snapshots、startup。导入、管理与导出核实共用有序分页快照，保留 JSON 缺失与空对象、只复制顶层的语义。整目录恢复共用首次暂存键读取，存储层仍验证归属。启动扫描按主键严格递增，收集完再恢复，移除重复去重和冲突更新前的重复取行。外部授权恢复仍在写事务中检查状态。新增上一页删除信息缺失、下一页导出仍可核验的隔离测试。宿主 pytest 命名后 9 通过，去重后含导入、导出、删除与启动清理 27 通过。6 文件 Standards、Ruff、格式、差异空白和架构通过。下一入口为第 200 个文件 services/media/repair。

- 第 200 个文件 services/media/repair 与 test_repair。区分预检、登记布局、暂存后帧数、来源授权和当前路径，修正回执误作 ID、修复误作删除的名称。修复和导出共享重放判断，保留提交锁内重查、队列拒绝重排及源文件复核。修复与单帧删除按原次序只取首个检查点。补测空任务、稀疏序号、帧数未知后解码相符和不符、登记失败与回滚清理中断。宿主 pytest 含新反例改前、命名后各 24 通过，去重后含仓储、恢复、导出、帧删除、队列和 HTTP、MCP 共 45 通过。7 文件 Standards、Ruff、格式、空白及架构通过，678 文件命名仅余 test_responses 的 API001。下一入口为第 201 个 runner，已连读 runtime 和 test_queue。

- 第 201 个文件 runner 与 test_queue。按操作 ID 登记 Future 和本次提交的控制信号，保留准入锁内对象身份判断、锁外完成回调、取消与停机信号及各拒绝分支释放。复用排队占位和成功提交记录，等待释放回调结束再重放。新增重复 ID 后仍能排队、停机取消等待任务，以及同 ID 重新登记时拒绝失效回调。宿主 pytest 队列与宿主关闭、正式节点导入改前 13、命名后队列 6、去重后 13 通过。2 文件 Standards、Ruff、格式与空白通过。下一入口 runtime，已连读 performance/support/media、storage/ser_import。

- 第 202 个文件 runtime。区分令牌字符串和导出授权记录，沿用原 lstat 结果与 MediaDirectoryIdentity。确认宿主标识只用于上游素材和设备令牌后移除媒体服务闲置参数，逐处同步装配、夹具和性能入口。宿主 pytest 命名后 5 通过，去重后含授权、预算、正式装配、队列和非负载探针检查共 29 通过。按 NAM006 明确记录角色后，导出与 HTTP 预览复测 15 通过。8 文件 Standards、Ruff、空白及架构通过，3 个性能文件的既有格式差异留到各自位置，未跑负载。下一入口为第 203–204 个文件 nodes 包入口和 cache。

- 第 203–204 个文件 nodes 包入口、cache，连带全文核对 results、storage/nodes/cache 与 test_node_cache_conflict。统一节点换型判断与磁盘标签解码，保留移动时排空、替换时取消、发布前复核及画布别名。复用已有节点状态，两次同步只有一个节点换型时，构造次数由 4 降为 1。宿主 pytest 缓存冲突改前 5、命名后 6 通过，新增构造数断言先失败，去重后配合结果、磁盘、排队换型与 HTTP 共 32 通过。4 文件 Standards、Ruff、格式、空白及架构通过。下一入口 execution。

- 第 205 个文件 nodes/execution 及 test_node_execution、test_node_inputs，连带全文核对 tests/support/nodes/examples 和 preview/geometry。区分原帧号、本次位置、全量输入与实际执行缓存键，宿主与执行共用 -1 的含义。每次处理只定位一次选中帧，复用不随批次变化的序列路径、可选输入和显示来源。保留只读复查、报告归属、路径复核及租约。两处节点查询仅加载 9 列，保留每个文件与所属素材配对。宿主 pytest 改前和命名后各 47 通过，错配与倒序选帧通过，新增 SQL 断言先失败。去重后含宿主资源、MCP 57 通过，共用夹具、独立序列输入和可选端口 15 通过，定名后执行复测 9 通过。5 文件 Standards、Ruff、格式、空白与架构通过。下一入口为 nodes/preview。

- 第 206–208 个文件 preview 入口、display、frames。区分 FITS 路径、借用的矩阵帧与真正的 HDU，注明像素和曲线缓存上限。两次渲染共用一条曲线，读取像素视图从 3 次变为 2 次。统一行序判断、归一化除数和整块估算，验证 719、720、721 个 float32 样本、ADU 与物理量单位。连带全文核对 working_fits、observation、stretch、test_node_preview_display、test_working_fits、test_preview_stretch 及 support/nodes 下 canvas、service_parameter_trials。宿主 pytest 改前和命名后各 79 通过，新增视图断言改前失败，去重后含节点缓存、几何及 FITS 导入 172 通过、9 个外部 RAW 样本缺失跳过，夹具合并后 33 通过。678 文件扫描仅余原 API001。
- 关联核对 Siril 的 image_bridge、image_worker、tune_probes、architecture_probe、comparison_hooks、test_architecture_probe 和 test_probes，未修改实际适配器。临时副本安装改前未匹配旧 np 名称，修正探针引用、进程身份、图像返回值和重复插入。比较测试先发现旧关键字，再发现缩放属性及 MIME 字段失配，已同步并增加非单位缩放和 HTTP 响应断言。隔离探针测试合计 3 通过，参数定名后复测 1 通过，未跑 Siril 或性能负载。各涉及文件 Standards、Ruff、空白与架构通过，observation 和 3 个 Siril 测试工具有既有格式差异。后续第 212 个文件同步检查探针对并行段的依赖，第 215 个文件核对张量夹具。下一入口为第 209 个文件 preview/geometry。

- 第 209 个文件 preview/geometry、test_node_geometry 及新增 test_preview_geometry。Inventory 678 → 679，仅增加该单测。裁剪和采样共享矩形解析，保留布尔拒绝、有限数检查和执行时按图像判界。JSON 解析每次产生独立的字符串键映射，移除键再验和二次复制，验证跨次修改隔离。共用缓存目录夹具，区分帧号与调用次序。宿主 pytest 含 16 个新增边界用例改前和命名后各 28 通过，去重后含组件与可选输入 43 通过，定名后复测 28 通过。3 文件 Standards、Ruff、格式和空白通过。下一入口为第 210 个文件 observation。

- 第 210 个文件 preview/observation 和 test_node_preview_observation。给面板布局字段命名，区分来源网格与拼接坐标。原请求内的曲线表复用像素视图和缩放，每帧各用自身范围，保留共享曲线的通道冲突和借用时限。六宫格比例计算独立模式 6 次、共享模式 7 次均降为 1 次，补测缩略图位置、灰度与 RGB 联动和拒绝。宿主 pytest 命名后 11 通过，新增计数断言先失败 2 项，去重后含显示、参数比较与 MCP 89 通过，定名后 14 通过。2 文件 Standards、Ruff、格式、空白和架构通过。下一入口为第 211 个文件 preview/search。

- 回查第 91–102、205 个文件，补齐外部程序快照和原生 IMAGE 读取矩阵时遗漏的旧属性引用。两项隔离测试先复现 AttributeError，改后验证执行路径只传一次、磁盘 uint16 不变、返回 float32 和读取中版本变化被拒绝。宿主 pytest 节点标识、注册、执行、演示导入和软件 35 通过，Siril 探针临时副本安装 1 通过。4 文件 Standards、Ruff、格式和差异空白通过。未调用外部程序。

- 第 211 个文件 preview/search 与 test_parameter_search。区分实际参数、小数网格坐标和步长差。搜索、排名界限与切片共用每轮 10 项，手动 variants 上限独立。网格范围、量化与距离权重复用原整数跨度，保留轴顺序、等距优先级及固定随机种子。新增碰撞顺序和越界决赛编号。宿主 pytest 改前 10、命名后 9、去重后含 MCP 排名重放与逐项验证 14、定名后 9 通过。4 文件 Standards、Ruff、空白通过，node_preview 和 trials 有既有格式差异。下一入口为第 212 个文件 stretch。

- 第 212 个文件 preview/stretch 与 test_preview_stretch。明确未过滤采样、缩放对象和字节范围，预览与 BOX 缩图的阈值分别保留。按通道复用曲线跨度、切片与缩放判断，线性和非线性字节输出共用并行分派。小矩阵验证共享曲线、独立 RGB 与通用路径逐字节一致，覆盖非有限、缺失通道和不整齐行块。Siril 探针仅插入四个时间点，临时副本核实线程池内外次序。宿主 pytest 拉伸和显示改前及命名后各 50 通过，去重后含 MCP 和观测 89、独立探针 3 通过，定名后 34 和 1 通过。4 文件 Standards、Ruff、差异空白通过，tune_probes 有既有格式差异。未运行性能负载。下一入口为第 213 个文件 trials。

- 第 213 个文件 preview/trials，连带全文核对 test_parameter_grid、test_node_parameter_comparison 和 support/nodes/service_parameter_trials。按公开顺序区分基准、已排候选、批次像素与面板位置，复用参数声明和排版文字。显示缩放按本次借用的输入与输出范围复用，4 次降为 2 次，独立曲线 4 次、共享 1 次。保留候选渲染时的程序、租约和代次复查。合并两套临时图像发布与清理，保留不同的增益下限。补测越界字段、三轮编号和不同显示范围。宿主 pytest 新计数断言先失败，其余改前与命名后各 19 通过，去重后 20、夹具共用后含搜索和显示 78、补测后 22 通过。4 文件 Standards、Ruff、格式、空白和架构通过。下一入口为第 214 个文件 resources。

- 第 214 个文件 nodes/resources，连带全文核对 test_resource_sources、test_resource_imports、test_core_resource_nodes 和仓储 assets/files。用类型区分外部文件与已发布引用，移除聚合、正式复制与导入中不可达的文件分支。共用复制块、存储身份查询和工作流核账，保留跨库、排除帧、正式租约、命名冲突与提交未知保护。选择矩阵在同一快照内取资产与文件，查询 3 → 2，执行前仍复查。序列只取有序文件身份，移除整行 ORM 加载。补测选择后排除、矩阵拒收序列、非法名称、拒绝提交时取消和回复丢失后只提交一次。宿主 pytest 改前 9 通过、2 个新 SQL 断言失败，命名后 3、查询后 4、提交失败专项 2、去重后含 MCP 和资源路径 11 通过，Basic Nodes 独立契约改前改后各 2 通过。6 文件 Standards、Ruff、格式和差异空白通过，架构通过。下一入口为第 215 个文件 results，已连读 storage/nodes/results 与 test_node_results。

- 第 215 个文件 nodes/results、test_node_results 及正式资源读取。统一链式文件引用解析和替换代次的释放，明确最终文件、工作文件与租约所有权。整链验证后固定代次，逆序释放，保留磁盘复核、失败重查、活动读取与清理重试。两层引用读取、列名和元数据操作中默认对象构造 4 → 1。补测三层引用在租约中替换、循环拒绝、预览不能作正式结果和同一原生张量重复发布。宿主 pytest 新构造断言改前失败，命名后其余 36、去重后 37、含宿主和 MCP 107、Basic Nodes 独立契约 2 通过。修正 NAM024 后复测 37 通过。4 文件 Standards、Ruff、格式及差异空白通过，架构通过。679 文件诊断仅余 test_responses 的 API001。下一入口为第 216 个文件 working_fits。

- 第 216 个文件 working_fits 及 test_working_fits。HDU 选择允许跳过空主图和不支持的扩展，工作转换注明 Float64 临时块字节，保留整行下限及 Float32 身份返回。显示与工作图共享是否无需缩放和空值屏蔽的判断。观测裁剪复用矩形方向换算，只有测试引用的独立点换算改由真实单像素裁剪验证。软件适配器按独立 SDK 边界保留各自实现。宿主 pytest 改前 12，命名后 14，去重后含显示、观测、MCP 共 95，Siril 独立探针 3，区分矩阵裁剪尺寸并修正 NAM003 后复测 25 通过。覆盖全部 65,536 种编码、两种行序、灰度与 RGB 分块及末行空值。6 文件 Standards、Ruff、格式、空白及架构通过。下一入口为第 217 个文件 services/software。

- 第 217 个文件 services/software，连带全文核对 HTTP 和服务 test_software、support/application、support/http 及 Basic Nodes 的 test_bundle。区分声明计数与含批量变体的标题和 ID，按分类一次收集。复用程序可用判断、候选路径和注册快照读取，保留探测、保存、执行与结果返回的身份复查。共用测试应用生命周期、设置客户端、注册和程序替身。补测 2 条声明对应 3 个标题、非法路径不探测、替换后版本失效，并让测试主线程核实关闭超时。宿主 pytest 改前、命名后各 6，去重后含注册与关闭 18，夹具改后含重开、无库和 HTTP/MCP 交换 9，调整断言后 5 通过。6 文件 Standards、Ruff、空白和架构通过，support/http 的既有格式差异待本文件批次。未启动外部软件。后续 test_environment 可复用设置客户端。下一入口为第 218 个文件 services/workflow。

- 第 218 个文件 services/workflow、MCP 调用方与单元及契约 test_workflow。具名区分浏览器连接、公开页号、原生与公开画布号、在途回执。一次清理断开的多页绑定，无画布字段时不建反查表。先确认发送目标再创建 Future，拒绝的 3 次请求从 3 个降到 0 个。超时、关闭和无有效节点号共用结果未知响应，保留每个独立结果、归属校验、图内字段和不重发。补测跨页同号、关闭、断线重连和中途查询失败。宿主 pytest 新构造断言先失败，其余改前、命名后各 6 通过，去重后含 MCP、模型、注册和预览 33 通过，补齐参数说明后单测 6 通过。4 文件 Standards、Ruff、格式、空白及架构通过。下一入口为第 219–221 个文件 storage 及 library 包入口和 layout。

- 第 219–221 个文件 storage、library 包入口与 layout。入口仅说明职责。卷检查复用词法已核实的根路径，保留文件系统祖先和锁路径检查、建目录后复查、文件类型与硬链接拒绝。共用允许的配置文件名，目录创建替身直接转交参数。连带全文核对 library 下 postgres、runtime、test_runtime 和 test_settings_publication。补测映射盘不探测、同名目录、硬链接与额外文件。宿主 pytest 改前及命名后各 7，通过去重后的排他重开、启动中断与文件系统专项共 71 通过。4 文件 Standards、Ruff、空白及架构通过，test_runtime 其余格式与租约测试在第 223 个文件复核。下一入口为第 222 个文件 storage/library/postgres。

- 第 222 个文件 storage/library/postgres 与 test_settings_publication。区分暂存 UUID、待核账实例、已发布实例和管理员连接。三个入口按各自布局创建控制器，复用启动返回的已核实端口和停机确认，凭据仓储统一清除初始化标记。保留未发布时才移除凭据、发布后再次核对目录身份、关停未确认时持锁及无覆盖发布。补测身份文件缺字段、非规范 UUID、额外字段、字节上限、硬链接和恢复后实际数据目录。宿主 pytest 改前与命名后各 6 通过，去重后含认证重开、延迟停机、引导中断、竞争发布 12 通过。3 文件 Standards、Ruff、格式、空白和架构通过。docs/backend/database.md 同名示例读取事务内身份，保持独立。下一入口为第 223 个文件 storage/library/runtime，已连读 test_events。

- 第 223 个文件 storage/library/runtime、test_runtime 与 test_events。按实例绑定提交通知，只有配置监听器时才注册，保留提交时活动实例复核、停止接收后排空及独立关闭路径。复用测试应用生命周期和请求夹具。补测两次租约依次释放、取消一个等待者后其余仍须等待，以及关闭期提交不通知、重开后恢复。宿主 pytest 相关 3 项命名前后通过，去重后含重开、关闭、宿主与 HTTP 状态 28 通过。3 文件 Standards、Ruff、格式、空白和架构通过，679 文件诊断仍仅余 test_responses 的 API001。下一入口为第 224 个文件 storage/matrices。

- 第 224–225 个文件 storage/matrices 与 media 包入口。明确 BHWC 分块和外部并发设置，导出供发布、恢复及上传使用。test_zarr_settings 共用矩阵写入，保留独立读回和缺块拒绝。补测宽高分别小于块边长的灰度与 RGB。宿主 pytest 命名后 6 通过，去重后含首次启动设置回读 9 通过。3 文件 Standards、Ruff、格式与空白通过。正式素材仍沿用原格式。下一入口为第 226 个文件 media/deletions。

- 第 226 个文件 media/deletions 与 test_media_deletions。移除未消费的原目录键，按剩余条目逐项核对名称和身份。单文件删除复用 move_owned_file，保留每次重试及移动后复核、前后两种错误、目录缺失与错误类型区别。共用序列删除夹具，补测共享冲突后原文件不变可重试，替换后禁止继续，恢复用例的替换只在移动时注入。宿主 pytest 改前、命名后各 12 通过，去重后含媒体存储、删除、修复和恢复 67 通过。4 文件 Standards、Ruff、格式与空白通过。下一入口为第 227 个文件 media/directories。

- 第 227 个文件 media/directories 与 test_media_publication。区分登记目录、现场身份和预期身份。共用单次核对清单后无覆盖移动，保留发布重试、大小写改名独立回滚、列目录前路径复查与改名后复核。补测不改名返回相同键，以及第二步失败时原目录恢复、竞争文件阻止回滚并保留原错。宿主 pytest 改前和命名后各 6 通过，去重后含服务改名冲突、事务失败、发布中断和清理 36 通过。2 文件 Standards、Ruff、格式和空白通过。下一入口为第 228 个文件 media/identity。

- 第 228 个文件 media/identity。路径祖先逐项检查保留，目录类型与身份复用最后一个无链接元数据快照，目录清单原位排序，仍在每次实际操作时重新取数。连带全文核对 media/reading 与 test_media_reading。缺失、同名普通文件、目录联接和重定向祖先改前通过，单次目录身份读取新增断言改前测得 3 次查询，命名后其余 6 通过，去重后仅 1 次且不跟随链接。宿主 pytest 含文件系统、媒体存储、导出与中断共 129 通过。5 文件 Standards、Ruff、格式、空白和架构通过，679 文件诊断仅余原 API001。下一入口为第 229 个文件 media/paths。

- 第 229 个文件 media/paths、test_media_keys 和 test_media_paths。共用键解析与文件、目录冲突编号，保留原扩展名大小写、转换后再避让、目录中的点、非法单名与规范正数限制。创建、删除及批量发布共用暂存相对路径。宿主 pytest 新增边界后改前、命名后各 40，去重后含节点工作文件和实际导入 150 通过。Siril 临时副本探针初次命中两处，区分校验结果与创建输入并补测作用域，复测 1 和目录读取 11 通过。8 文件 Standards、Ruff、空白与架构通过，Siril 探针测试保留既有格式差异。未跑性能负载。下一入口为第 230 个文件 media/publication。

- 第 230 个文件 media/publication 首轮。区分暂存文件、正式目标与目录，移除仅测试和探针引用的 add_staged_file 二次移动及未使用的返回字段。测试用正式的目录内直接写入，保留独立清单、目录身份与恢复记录。完整清理与中断后剩余子集分别核对，未记录身份的发布目录只允许空目录。同步两组探针，ser_report 的旧时间键仍可读历史数据。新增 4 字节夹具核对加载、卸载和字节归属。宿主 pytest 改前与命名后各 17，切换夹具后 15，去重后含恢复、发布、删除、导入及非负载探针共 88 通过。9 文件 Standards、Ruff、空白及架构通过，3 个性能工具有既有格式差异。下一步核对暂存与发布之间的身份编解码，然后进入第 231 个文件 reading。

- 第 230 个文件发布链路与 staging 关联核销。暂存、发布、登记与回滚直接传不可变 MediaFileIdentity，长度取同一对象，写回执或 ORM 时编码，读历史意图仍严格解码。移除同一结果的重复长度字段，保留预期大小、移动前后和发布后身份复核。新增内部编码次数改前 2 次，改后 0 次，补测关闭后增长拒绝发布，两个探针均读取实际字节。宿主 pytest 发布、暂存、导入、追加、恢复、修复、SER 及探针共 99 通过，Siril 独立临时副本 1 通过。18 文件 Standards、Ruff、空白及架构通过，3 个性能工具原有格式差异，679 文件仅余原 API001。未跑负载。下一入口为第 231 个文件 reading。

- 第 231 个文件 media/reading 与 test_media_reading。导出副本和登记源分别命名，回执与探针读取副本身份中的长度。复制和只读验证共用库外目标解析，恢复、发布和复制共用目标占用检查，保留无覆盖移动、授权和读后复核。已准入来源单独入口仍用于节点和性能归类。补测库根、库内子目录、越界名称、目标硬链接和导出字节计量。宿主 pytest 改前与命名后各 8，去重后含导出、素材定位和探针 65 通过。9 文件 Standards、Ruff、空白和架构通过，两个性能工具的既有格式差异保留。下一入口为第 232 个文件 media/staging。

- 第 232 个文件 media/staging 与 test_media_staging。区分原始写入流、暂存身份、写入计数与字节载荷，复用打开前已取身份，保留打开、读取后和路径复查，上传过期清理复用删除前完整核对。新增流正常和超限时关闭、双字节视图按字节限界、相对寻址与非法原点。宿主 pytest 改前及命名后各 10，去重后含源目录重定向、预览、矩阵、SER 与启动清理共 89 通过。Siril 探针定位同步，独立副本两次各 1 通过。7 文件 Standards、Ruff、空白通过，探针保留既有格式差异。下一入口为第 233 个文件 media/uploads，已连读 test_media_uploads。

- 第 233 个文件 media/uploads 与 test_media_uploads。prepare_upload_path 明确会建目录，释放仍只解析。暂存和登记共用上传键，直接传上传身份，移除闲置相对键、重复长度和写入器持有的路径管理器。写入与完成共用状态检查，保留 HTTP 请求准入、实际预算、空上传和过期清理的磁盘复核。补测大写 UUID、完成后再写、重复取消不删除替换文件、空文件及上传字节探针。宿主 pytest 改前和命名后各 6，去重后含宿主启动、过期、重试、HTTP 与探针 33，Siril 临时副本 1 通过。10 文件 Standards、Ruff、空白及架构通过，test_services 与 2 个性能工具有既有格式差异，679 文件仍仅原 API001。下一入口为第 234–236 个文件 storage/nodes。

- 第 234–236 个文件 storage/nodes 包入口、cache、results，连带全文核对 integration/storage/nodes 三个测试。区分节点编号、转义标签和按端口登记的相对键。全树清空显式允许根，工作文件和暂存目标仍限子项。复用单次路径检查的文件类型与长度，每个结果文件读元数据 4 → 1，继续在分配和计量时各自重查祖先。补测百分号、保留名、嵌套编号、拒绝根目录、越界键和后置联接。宿主 pytest 存储改前 20 通过，命名后含宿主和节点 61 通过，新增次数断言先失败，去重后配合文件系统、结果、资源和 HTTP 共 137 通过。9 文件 Standards、Ruff、格式、差异空白及架构通过。下一入口为第 237 个文件 Basic Nodes 包，已连读至 background 及 registry、sections、white_balance、crop 和相关工作 FITS 测试。

- 第 237–241 个文件 Basic Nodes 包、bundle、environment、nodes 和 background 包入口。保留独立软件注册、环境复用与 SDK 隔离。按支持的图像而非主 HDU 定名，同步分块叠加与 test_working_fits。确认宿主 fits.open 导出的正是 fitsopen，移除重复读写绑定和记录路径的手写替身。补测空主图、跳过二维以外的双平面扩展、首个 RGB 与独立头。宿主 pytest -W error 受影响专项改前 27，新增用例后 7，命名后 10，去重后含工作图、注册、堆叠、背景、白平衡与裁剪 29 通过。3 文件 Standards、Ruff、差异空白通过，sections 和 test_working_fits 保留既有格式差异。下一入口为第 242–243 个文件背景节点，已连读白平衡与裁剪测试。

- 第 242–243 个文件 background_extraction、background_neutralization，连带全文核对 color_calibration 的 regions、rgb_gain、white_balance，geometry/crop、对应测试与两个 conftest、test_packaging、benchmark_regions。Inventory 679 → 680，仅新增 regions。区分显示与存储选区、网格边长及中位数，统一非 Bayer 入图、RGB 布局和按通道屏蔽无效值的中位数测量。保留背景允许负值与白平衡必须为正、空选区和节点报错。四个测试复用单图 FITS 上下文，移除无调用的旧写入夹具。补测底朝上行序、越界、非方网格和原件未改。宿主 pytest -W error 改前 23，命名后含裁剪 24，去重后含打包和工作图 33，合并夹具后 23 通过。13 文件 Standards、Ruff、空白及架构通过，11 个文件原有格式差异。未跑基准。下一入口为第 244–246 个文件 calibration。

- 第 244–246 个文件 calibration 包、debayer、image_calibration 与单元和声明测试。区分滤镜上下文与输出行、暗场内偏置、连接输入与像素矩阵，保留 dark_contains_bias 协议和先扣暗场再扣偏置的顺序。共用校准帧端口顺序，移除重复别名、准入后再判偏置和归一平场重复的全图有限性扫描。保留读前尺寸与读后通道检查。补测手选覆盖头、偏移卡、只读像素、平场与商溢出、通道错配和不同输入角色。宿主 pytest -W error 改前 26，新增后单元 25，命名后 28，去重后 31，共用单图夹具后含背景与白平衡 55 通过。11 文件 Standards、Ruff 与空白通过，均有既有格式差异。680 文件仅余 test_responses 的 API001。连读 benchmark_calibration、benchmark_calibrated_background 和性能 conftest，前者已同步参数，后者残留旧 .refs 调用留在性能工具位置改验，未跑性能负载。下一入口为第 247–251 个文件 color。

- 第 247–251 个文件 color 和三份单元测试已读。独立回查 3.1 的 NAM009、ARR001。逐像素缺色掩膜被误判为全图布尔值。按宿主 NumPy 和 Torch 签名核对轴、输出、保留维度、导入别名和同名遮蔽。显式形状或常量能确定时推断降维，维度不足时不猜布尔，标量与普通同名方法继续检查。首批 24 项改前 15 失败，补充 9 项初次 5 失败，宿主 pytest 规则专项最终 363 通过，规则 Ruff、格式、空白和声明测试 Standards 通过。680 文件重扫仅余原 API001。color 改前 14、命名后 15 通过，尚待去重。

- 第 247–256 个文件 color、color_calibration、detail 包入口，连带全文核对 test_registration。区分 RGB 输出、HSV 分块和逐像素缺色掩膜，明确行上限、角度、各通道参考中位数与增益范围。色相和饱和度直接调用已有共用算法，三个手写颜色环境替身改用单图 FITS 夹具，独立期望值验证负值、亮部和灰度。保留端口和参数的显式声明、白平衡统计与 RGB 独立增益。宿主 pytest -W error 去重后含注册声明 67，增益边界和白平衡复测 7 通过。11 文件 Standards、Ruff、空白通过，10 个文件有既有格式差异。下一入口为第 257–260 个文件 detail。

- 第 257–263 个文件 detail 四个滤镜、geometry 包与 crop、pixel_math 包入口。统一空间滤镜读取后先拒绝 Bayer 再检查有限像素，保留各自算法、灰度与通道轴、精度和范围。内存执行共用声明、默认值与单次写入断言。Inventory 仍为 680，单元 detail/conftest 的专用替身移除，改为 test_inputs 参数化验证原有八种拒绝与无穷值、两错并存。补测裁剪上下行序、原网格保留和尺寸变化时移除旧网格。宿主 pytest -W error 改前 18，命名后含工作图 24，去重后原滤镜用例 17，合并后含工作图和 Bayer 45，夹具定名与补测后 29 通过。13 文件 Standards、Ruff、差异空白通过，11 个文件有既有格式差异。下一入口为第 264 个文件 pixel_math/clip，已连读 test_clip、test_split_rgb、test_merge_rgb 和 stretch/test_execute。

- 第 264–269 个文件 pixel_math 与六组单测。区分裁限、标量右操作数和逐样值掩膜。共用四种运算选项与 RGB 判断，保留标量及双图各自的零除、错误和输出形状。广播不再手动加轴，阈值反转原位修改比较结果，最后一次恢复 NaN。合并六套环境替身，核对写入次数、路径次序与独立头。新增双向广播零除、四种头继承、三处 Bayer 拒绝，保留单图标量与阈值对 Bayer 的支持。宿主 pytest -W error 改前含工作图 31，命名后 25，去重后含注册 84，夹具改后 36、61，通过定名复测含配准 62。14 文件 Standards、Ruff、差异空白通过，13 个文件有既有格式差异。下一入口为第 270–271 个文件 registration，已连读 test_star_alignment。

- 第 270–271 个文件 registration 包入口、star_alignment 与 test_star_alignment。按参考图尺寸更正说明，区分逐样值、亮度与单通道掩膜。对照宿主 astroalign 读取路径，灰度找星和插值共用一份掩膜，RGB 按首轴求均值，单色坏点仍只遮住自身通道。共用星心距离断言，保留实际旋转、平移与补边。宿主 pytest -W error 补测后 10 通过，掩膜对象复用改前失败，去重后含工作图 18，测试整理后 11 通过。2 文件 Standards、Ruff 和差异空白通过，均有既有格式差异。下一入口为第 272–280 个文件 resources，已连读 test_resources 与 image_demo。

- 第 272–280 个文件 resources 和 test_resources。区分本地或库内来源、汇集序列、筛选结果与入库任务。七种节点由原 bundle 按既有顺序注册，各自保留工作流字段与显式预览，六种控件共同绑定双语说明。测试按类型取声明并复用应用生命周期，保留真实隔离导入和重开。新增单选与多选默认值、相对端口和帮助字段检查。宿主 pytest -W error 命名后 8，通过去重后含打包 10。10 文件 Standards、Ruff、差异空白和架构通过，8 个文件有既有格式差异。下一入口为第 281–283 个文件 stacking。

- 第 281–283 个文件 stacking 包入口、image_stack、sections 及两组单测。标明最大裁剪轮数、逐位置有效帧数、首帧头和每行字节。以实际 Float32 元素大小和已准入的灰度或 RGB 形状分块，保留一次至少一整行、每帧每段重新读取和取消。中位数利用同一掩膜，有限性扫描 2 → 1，不再复制入参创建掩膜。共用测试序列写入，清理 4 个无动态消费者的合成数据夹具。宿主 pytest -W error 新计数断言先失败，其他改前、命名后各 11 通过，去重后含工作图 19，夹具整理后含配准 23 通过。6 文件 Standards、Ruff 和差异空白通过，均有既有格式差异。下一入口为第 284–289 个文件 stretch。

- 第 284–289 个文件 stretch 与 6 个测试文件已读。统一源图端口、非 Bayer 读取和测试执行夹具。自动拉伸复用宿主 Astropy 7 ZScale 的有限性筛选，失败再区分无样值与内部错误。宿主 pytest -W error 改前 34、命名后 35 通过，全图扫描断言先失败，去重后含注册 88、夹具后 36 通过。11 文件 Ruff、差异空白通过，均有既有格式差异。Standards 报 pytest.raises 捕获的 stretch_interval_error 需时间单位，独立回到 3.1 核对 NAM041 的异常绑定证据。尚未核销。

- 独立回查 3.1 的 NAM041。except、except* 绑定异常，pytest 的 raises、RaisesExc、RaisesGroup 上下文返回异常信息。按语法、已导入的限定名和遮蔽判断，维持普通名称、时间量、未导入与同名上下文的检查。首批 14 例排除别名自身 NAM007 后，改前 6 失败。补到 16 例，宿主 pytest 规则专项 379 通过，规则 Ruff、格式、差异空白通过，680 文件重扫仅余原 test_responses 的 API001。第 284–289 个文件核销，五种算法各自保留定义域与裁限约定，独立公式断言保留。下一入口为第 290–298 个文件注册与测试。

- 第 290–298 个文件 registry、测试入口、星场夹具、五组契约和打包。保留侧栏声明、测试包归属与确定性星场。区分控件类型与序列化标记、画布节点号与注册类型、启用前后的设置快照。复用注册结果与控件映射，显式核对侧栏与批量变体顺序、预览端口顺序及绑定，校准控件仍有独立字面契约。test_resources 复用第 272–280 批次证据。宿主 pytest -W error 其余契约与打包命名后、去重后各 65 通过，9 文件 Standards、Ruff、差异空白通过，7 个文件有既有格式差异。下一入口为第 299–305 个文件性能工具。

- 第 299–306 个文件 Basic Nodes 的性能工具。Inventory 680 → 681，仅新增非负载 test_runner。16×16 灰度、RGB 隔离用例各复现旧 refs 报错，改读 execution_result_references 后 2 通过。共用计时与逐次像素对照，按 ADU、秒、毫秒标记，移除无调用的预览、序列、输出转发和可选头覆盖。保留真实暂存、正式租约、校准、背景双输出及缓存命中。模拟时钟和不等像素专项 1 通过，夹具去重后合计 3 通过。live_core_resources 实际针对日常开发宿主，修正说明、文件路径、节点号和 uint16le 预览断言。隔离公共 test_resource_nodes_keep_trial_and_formal_paths_and_http 1 通过。四个 benchmark 及 live 仅 --collect-only 收集 7 项，未跑性能负载、实机、日常库操作。8 文件 Standards、Ruff 与空白通过，6 个有格式差异。下一入口为已随节点核对的第 307–337 个单测文件，复核共用夹具及未闭合事项。

- 第 307–337 个文件 Basic Nodes 单测按各实现批次的全文与专项结果复核。背景、校准、颜色、颜色校准、空间滤镜与裁剪保留独立结果和失败场景，复用真实 FITS 夹具。像素、配准、堆叠和拉伸的声明、掩膜、分段和边界核对见第 264–289 批次。共用夹具只按声明绑定默认值，外部期望不从算法读取。三个单滑块声明按 asinh、gamma、log 参数化，独立验证参数和端口身份。统一 Float64 参考公式输入及自动拉伸的 NaN、形状与精度断言。宿主 pytest -W error 拉伸合并前后各 36 通过，5 文件 Standards、Ruff、差异空白通过，保留既有格式差异。后端 681 文件已核对前 337 个。下一入口第 338 个 image_demo，已连读第 339–341、358 和 363 个文件。

- 独立回查 3.1 的 NAM005 和 NAM037。局部工厂声明原本小写触发 NAM005，大写触发 Ruff N806。14 个作用域样例先有 10 个失败。按模块和类常量、函数局部对象和实例属性区分大小写，全部仍检查节点角色。补齐类方法后宿主 pytest 规则专项 395 通过，检查器 Ruff、格式、空白与测试命名通过。局部大写反例现在报 NAM037，修正后 681 文件重扫仅余原 API001。
- 第 338–341 个文件 image_demo、正式软件注册与 Siril 两个包入口，连带复核 test_image_catalog 与 test_packaging。保留软件懒加载、两个演示节点的隔离注册和真实执行回调。演示参数和端口按对象绑定，按 σ、背景和秒定名。复用 SDK 读取仓库双语资源，损坏资源按 SDK 拒绝，不加载模板，仍只投影标签与描述。共用 60 秒交换默认值。宿主 pytest -W error 改前 4、命名后 2，去重后含打包 4、定名后 2 通过。6 文件 Standards、Ruff 与空白通过，3 个有既有格式差异，架构检查通过。未启动 Siril。下一入口第 342 个 arguments。

- 第 342–343 个文件 Siril adapter/arguments 与 driver，连带全文核对 test_driver、test_parameters、conftest、test_nodes 及 pixel_binning。区分版本探测和图像处理秒数、版本资源字节和字符、首个支持的图像 HDU 与主 HDU。共用有限实数与布尔准入、程序路径、启动标志和目标占用判断，仍在解析后和每次发布前重查。命令校验后复用不可变字符串，拼接 2 → 1。共用探测隔离、FITS 写入、会话记录、拉伸和跨卷夹具，保留源变化、竞争、取消及部分写入清理。宿主 pytest -W error 驱动和代表参数改前 59，通过原错误消息断言，新增次数断言先失败，命名后其余 58，去重后 59，夹具后驱动 50，修正 SYSTEMROOT 的项目规范拼写后 59 通过。4 文件 Standards、Ruff 与空白通过，保留既有格式差异。架构检查通过，未启动外部程序。下一入口第 344 个 image_bridge。

- 第 344–345 个文件 image_bridge、image_worker 和 test_image_bridge_copy。明确 BHWC 数组、通道在前的非连续视图、可写私有映射、输入代次、双向管道、管道随机名与认证密钥。共用会话目录前缀、请求剩余时间计算与灰度 RGB 夹具。保留进程边界和报错后断开、独立工作线程的轮询间隔及取消时释放。宿主 pytest -W error 映射改前 5，命名后含注册、隔离探针 8，新增无进程的真实序列化和 worker 命令映射后 6，去重后共 9 通过。3 文件 Standards、Ruff、差异空白通过，既有格式差异保留。连读 image_atoms 与 image_exchange，发现前者连接定位仍用 siril.connect()，宿主探针仍用旧 output 和 node，留至第 375 和 378 个文件核实离线副本。下一入口第 346 个 session。

- 第 346–347 个文件 session、workspace 与 test_session。保留 Windows 作业结构、管道顺序、共享会话状态和只对共享冲突重试。明确管道读取字节、关闭标志、子进程及读取线程超时。文件与图像执行共用按原时点创建的单调时钟预算和带取消的锁等待，各自保留轮询间隔，批次前后仅检查取消。直接解码 bytearray，读取处统一去除协议空白。测试只在适配器内替换管道 I/O，使用正式连接逻辑，共用隔离临时目录和命令。补测模拟冷启动、错误回复后释放通道、工作目录及锁。宿主 pytest -W error 会话改前 33、命名后含图像 39、去重后含驱动和探针 90，夹具后与定名后各 34 通过。5 文件 Standards、Ruff 和空白通过，保留既有格式差异。下一入口第 348 个 bundle。

- 第 348–365 个文件 Siril bundle、节点、注册、测试夹具、契约与打包，连带核对 test_parameters。保留 11 种文件节点的 ID、选项值、预览、批量和注册次序，未来模板继续排除。区分黑点偏移、拉伸强度、通道与像素合并边长。浮点和整数在命令边界各自准入，共用声明的标识和上下限。两处 RGB 要求复用首个支持的 HDU 判断，线性拉伸仍只在开启饱和度时检查。共用高光模式、保护方法映射和参数捕获夹具。清理负片和镜像的固定元组包装。宿主 pytest -W error 命名后含打包 11，去重后含驱动与演示 63，夹具后代表参数 9 通过。test_nodes 仅 --collect-only 收集 12 项，未执行外部程序实机。21 文件 Standards、Ruff、空白及架构通过，18 个有既有格式差异。下一入口第 366 个性能工具包。

- 第 366–368 个文件 Siril 性能包、architecture_flow 和 architecture_probe，连带全文核对 tune_flow、test_architecture_probe 与 tests/support/postgres。浏览器事件为毫秒，进程计数器为纳秒，BHWC 按行分块且差异逐样值计。两个离线报告共用调参窗口和显示取整，保留原件复查与不同块大小。面板时序快照只读一次，分清渲染结束与打包开始。基类要求的 finish 与输出键保持。宿主 pytest -W error 使用 65 行边界、3×5 合成数据、模拟数据库和临时副本，改前、命名后、去重后各 3 通过，含 40 ms 时间窗与打包间隔。5 文件 Standards、Ruff、差异空白通过，3 个有格式差异。未执行实验或实机。下一入口第 369–370 个 benchmark。

- 第 369–370 个文件 benchmark_session、benchmark_siril。标明预热和计量对数、尺寸次序、ADU、裁剪 σ 和采样步长，泛型直接绑定操作结果。发现结果一致后再判缺失，验证时直接检查抽样视图并释放映射。保留冷暖每组重建、单张和批量的不同计时范围以及模块各自的会话生命周期。test_probes 用模拟时钟与 3×5 矩阵核对预热、毫秒、ADU 和 NaN，宿主 pytest -W error 去重前后各 2 通过。3 文件 Standards、Ruff 与空白通过，均有既有格式差异。两组 benchmark 仅 --collect-only 收集 9 项，未实测。下一入口第 371 个 comparison_hooks。

- 第 371–372 个文件 comparison_hooks、exchange_formats 和 test_probes。区分工作帧租约与缓存命中，矩阵头和采样共用 Float32 视图，保留 16 字节头、PNG 位深与 Float32 缩放运算。独立 CLI 脚本共用格式命令执行、失败诊断和行序差异计数，独立 XISF 样例按字节核对真实序列化。模拟 TIFF 失败后继续、7200 样值和 JXL 路径，不启动 Siril。宿主 pytest -W error 对比命名后 2，交换用例初次受 NumPy 显示格式影响，改为断言数值后改前 1，合计 3，去重及定名后各复测 1 通过。3 文件 Standards、Ruff 与空白通过，有既有格式差异。下一入口为第 373 个 image_agent。

- 第 373、376 个文件 image_agent、image_client 与三处 Node 调用。共用宿主解释器入口、MCP 结构化和文本回复解析、画布选择、预览形状与轮询间隔，保留两类时钟、调用预算、部分失败记录和报告键。刷新原先按目录时间猜测 PNG，加入修改时间较新的无关文件后先复现解码失败，改为只读取本次写入的文件。宿主 pytest -W error 模拟 MCP 正常和失败改前及命名后各 2，去重后含刷新 3，补测裁剪、错误代次与重复拉伸后 4 通过。3 文件 Standards、Ruff 和差异空白通过，保留既有格式差异。4 个 mjs 经 node --check 通过，未启动浏览器、连接 MCP 或运行实验。下一入口第 374、375、378 个文件的时间报告和动态追踪。

- 第 374–375、378–380 个文件已全文连读。先核对 image_atoms 和 image_host，6 个关键调用名在旧追踪集合缺失，新增断言先失败。两个追踪器现在使用相同的源码名称、报告标签与原生张量采样，保留各自的字段次序。Siril 连接时间点只写隔离副本，写前要求定位唯一、拒绝链接和重复安装并检查编译。宿主 pytest -W error 临时副本安装与 3×5 张量采样 2 通过。3 文件 Standards、Ruff 与空白通过，保留原有格式差异。仍需第 374、379 个报告的调用关键字、源码片段和离线窗口校验，再复核第 377、380 个文件。未启动实验。

- 第 374、379 个文件首轮。两份报告共用已退出的隔离宿主、目录、PostgreSQL 条目和 NPY 形状、类型、顺序与像素校验。修正样本路径乱码。小矩阵加合成事件先复现预览已展开时的点击越界与轮询旧帧误计两项失败。按最终代次读取每轮中心样值，保留所有请求时长，修正计量关键字。宿主 pytest -W error 两种离线时间线改后及共用 GC 区间与轮询统计后各 2 通过。核对上传仅 flush、NPY 落盘 fsync，更新逐行定位。image_atom_report 与 test_architecture_probe 的 Standards、Ruff 与空白通过，既有格式差异保留。尚待逐行定位验证及 image_report 的缓存、单位与资源摘要复核。

第二阶段交接数据仅供对照。后端 677 个文件共 10 项诊断，前端 316 个文件共 3,530 项原始诊断，其中生产 2,182、测试 1,343、配置 5。历史匹配 3,023，剩余 507，失效指纹 94。计数不能证明实际缺陷数量。启动时重查 HEAD、工作树、目标清单和无抵扣报告，解释增减，保留已有改动。

## 目标与范围

让开发者和 Agent 看名称能区分来源、对象、状态、单位、动作与副作用。用户通过前端或 MCP 导入素材、浏览、选取并送入画布时，合法输入得到相同结果，非法输入仍在正确边界被拒绝，错误、状态和持久化结果不变。

按[命名规范](../../../../../docs/standards/naming.md)、[数据库命名](../../../../../docs/standards/database-naming.md)和[逐文件整改](../../../../skills/semantic-rename/SKILL.md)覆盖默认检查范围，包含零诊断文件、测试和配置。按依赖分批，批内按路径排序。公共组件基础接口归 3.4，页面消费和模板归 3.7。测试随所属实现同步，3.8 补齐独立项。跨批引用变化时重验受影响部分。

## 并行执行管理

本次采用 Parallel 模式。主 Agent 对整个 Feature 负责，最多同时运行 5 名实施型子 Agent，主 Agent 不占名额。子 Agent 统一使用 `gpt-6.3-astra`，`reasoning_effort` 为 `medium`。已确认该配置可用，实际派工前按[执行模式](../../../../skills/semantic-rename/SKILL.md#执行模式)复核。并行仅改变分工，原 Goal 的质量要求、操作授权和验收条件继续有效。

### 当前任务分配

下表为 3.2 剩余工作的拟分配清单，尚未派工。编号对应扩展根执行 `.\scripts\check_semantic_rename.ps1 -Check Inventory -Path __init__.py,src/astrophoto,src/astrophoto_software,tests` 所得的 681 个文件，从 1 起算，区间含首尾。派工时按[实施派工模板](../../../../../docs/development.md#实施派工模板)明确实际路径、只读依赖、验证范围和交付条件。清单变动时按路径重新核对归属，不能沿用已错位的编号。

| 编号 | 负责人 | 文件范围及 Inventory 编号 | 文件总数 | 已核销 | 状态 |
|---|---|---|---:|---:|---|
| P0 | Main | 共享夹具、公共性能工具、测试支持及规则测试。395、427、497、548–620、673–678 | 82 | 0 | Pending |
| P1 | Agent 1 | Siril 剩余性能工具与配套测试，含单元测试收尾。374–375、377–394 | 20 | 0 | Pending |
| P2 | Agent 2 | HTTP、MCP 契约、API、协议交换和相关测试。396–426、479–486、621–624、647–652 | 49 | 0 | Pending |
| P3 | Agent 3 | 核心、数据库和存储测试。428–455、531–545、627–639、679–681 | 59 | 0 | Pending |
| P4 | Agent 4 | 素材、导入导出、设备、环境、业务服务和模型测试。487–496、498–526、530、640–641、655–667、672 | 56 | 0 | Pending |
| P5 | Agent 5 | 宿主、节点、打包、架构及相关独立测试。456–478、527–529、546–547、625–626、642–646、653–654、668–671 | 41 | 0 | Pending |

主 Agent 另负责公共契约、共享配置、检查器、架构与公共命名裁决、清单与 TODO、集中验证及各阶段核销。按 3.1–3.10 顺序推进，只在当前阶段内并行。主 Agent 等待期间继续独立工作，及时把已就绪的互斥任务交给空闲人员。3.9 历史基线退役与 3.10 最终验收由主 Agent 统一负责。

进入 3.3–3.8 后，按当期范围重新分配。优先由 Agent 1 负责 API、协议与基础类型，Agent 2 负责素材库与导入导出，Agent 3 负责画布、宿主与节点，Agent 4 负责设置、任务与运行时，Agent 5 负责公共组件与工具。主 Agent 按实际依赖调整，共享入口单独指定写入者。

### 派工和交接

- 主 Agent 按[并行派工与同步](../../../../skills/semantic-rename/SKILL.md#parallel-派工与同步)核对写入集合互斥、合计覆盖全部目标。每个文件同时只有一个写入者，业务和配套测试尽量同一负责人。子 Agent 只写分配的文件，禁止修改 Feature、共享环境、依赖、检查器和历史基线，禁止嵌套派工、Git 写操作、重启宿主和操作日常数据库。
- 每名子 Agent 内部逐文件串行，完整阅读零诊断文件，人工核实声明、引用、类型、Docstring、单位、魔法值、资源归属、失败路径和副作用。禁止批量替换、自动改名、AST 写回、脚本生成改名补丁或自动修复。命名与等价去重分别核对差异及验证结果。
- 跨模块改名先上报声明、原名、拟用名、业务依据和消费者。主 Agent 核实静态与动态引用、契约和复验范围后统一发出 `CHANGE`。各方只改自己持有的文件。局部阻塞时保留原名并推进其他独立工作。
- 子 Agent 提交 `DONE` 报告后停写，列明变更、无需修改及依据、验证命令与结果、缺口和阻塞。主 Agent 对照源码、测试、差异和实际消费者复核，集中运行必要检查。失联或失败时先核实停写与工作树差异，再接管或重派。

每次派工原样附上以下环境要求。

```text
- Windows 原生 PowerShell。
- 每次命令调用必须显式传入 "shell": "powershell"。
- 严禁使用 /bin/bash、Bash、Git Bash、WSL、cmd、
  Anaconda。
- Python 使用 ComfyUI 宿主共享的 uv 环境。
- 解释器为 ..\..\.venv\Scripts\python.exe。
- 前端使用 pnpm。
- 每个 Agent 独立完成项目要求的环境预检。
- 继承本次 Goal 已获得的脚本运行授权。
- 其他既有授权边界保持不变。
```

### 状态定义

| 状态 | 含义 |
|---|---|
| Pending | 等待分配 |
| Running | 已确认启动，正在实施 |
| Blocked | 存在依赖阻塞 |
| Review | 已交付并停写，等待主 Agent 核对 |
| Rework | 主 Agent 已明确返修范围 |
| Done | 主 Agent 已完成验收 |

### 子任务验收清单

主 Agent 对每个子任务逐项核实，在本文件的对应批次记录证据。以下为共用模板。

- [ ] 已完整阅读所有负责文件
- [ ] 已覆盖零诊断文件
- [ ] 已完成逐符号语义核实
- [ ] 已核实重复校验及重复实现
- [ ] 已同步配套测试
- [ ] 已核实动态引用及外部契约
- [ ] 已通过对应静态检查
- [ ] 已通过受影响专项测试
- [ ] 已完成跨模块引用同步
- [ ] 已由主 Agent 完成最终核对

### 进度统计

切换时 3.2 已核销第 1–373 和第 376 个文件，共 374 / 681，约 54.9%。表内仅统计剩余 307 个文件，前期连读、已修改但验证未闭合的文件保留既有证据。第 374、379 个文件接续逐行定位、缓存、时间单位与资源摘要复核。

阶段完成率按主 Agent 已核销的去重文件数除以该阶段目标文件总数计算。子 Agent 自报完成、等待复核、返修和阻塞中的文件均不计入。上下文恢复后核实所有 Agent 的实际运行状态、写入范围、未完成事项和工作树，再从首个未核销且可执行的任务继续。

## TODO

每项完成前核对对应入口、反例和专项验证。C1 用于局部规则和静态检查，C2 按实际影响选择业务测试。下表反例是验收设计，未声称已发现这些缺陷。

- [x] **3.1 P0 检查器复核**。用后端 Inventory、Standards 和前端无抵扣报告锁定范围。按规则核对误报、漏报、冲突与解析失败。区分协议样本和内部字段，验证合法外部拼写通过、同名内部违规被拦截。独立维护规则及正反用例，C1。
- [ ] **3.2 P0 后端存量**。逐项复核 NAM027 × 7、API001、DBN004、TYP002 和重扫差异。追踪 ORM、导入、缓存、HTTP 和测试消费者。验证协议字段和唯一约束仍有效。物理名称改变另列决策，C2。
- [ ] **3.3 P0 前端基础类型**。核对类型别名、接口、枚举、泛型、重导出和使用处。验证素材类型与 ID 不混用，改内部名称不改变序列化值，C1。
- [ ] **3.4 P0 公共基础设施**。核对 API 客户端、响应解析、工具函数与公共组件接口。损坏响应不能变成空素材页，缺失字段与显式空值按原协议处理，C2。
- [ ] **3.5 P1 状态管理**。核对 Store、Composable、响应式状态与资源释放。切换素材后旧预览晚到不能覆盖新选择，C2。
- [ ] **3.6 P1 业务模块**。按素材库、画布、任务、设置及清单其余模块核对操作与调用方。导入失败不能显示成功，设置回读仍使用原键，C2。
- [ ] **3.7 P1 组件**。核对 Props、Emits、Slot、事件、模板和父组件。选择素材后通知正确对象且只触发一次，宿主事件名保持兼容，C2。
- [ ] **3.8 P2 测试与配置**。核对 Fixture、Mock、测试辅助函数及配置。保留刻意非法输入，确认错误响应仍能触发失败断言，C1 加相关 C2。
- [ ] **3.9 P2 历史基线退役**。全范围原始诊断和解析失败均为零后，按[历史基线治理](../../../../../docs/standards/naming.md#前端历史基线治理)独立退出抵扣，保留防增长保护。验证旧同名违规重新出现时本地与 CI 均能阻断，C1。
- [ ] **3.10 P0 最终验收**。重对文件清单、引用、差异和下方去重结论。要求后端命名及 Docstring 零违规，前端无抵扣零违规、零解析失败，Ruff、ESLint、生产与测试类型检查、规则测试和相关 C2 通过。列出未执行项与风险，C3、C4 各需单独授权。

## 贯穿 3.2–3.8 的去重检查

按[分层校验职责](../../../../../docs/contracts.md#分层校验职责)逐条追踪输入、已有保证、失效时机、调用方和失败影响。每批先完成命名核对，再单独处理去重差异和验证。没有合适候选时写明核对过的路径，不设删除数量目标。

| 候选 | 可简化的证据 | 必须保留的反例 |
| --- | --- | --- |
| 组件重复解析客户端结果 | 同一已解析对象未变化，所有入口都经过解析器 | 宿主事件可直接进入组件，或异步切换了目标 |
| 后端重复校验 | 同一可信值、同一规则、同一有效快照，所有入口已有同等保证 | MCP 可绕过表单，发布前文件可能已变化 |
| 重复实现 | 业务归属、输入输出、精度、错误、时序、资源释放完全一致，已有实现可直接复用 | 相同公式的单位或舍入不同，预览和原图用途不同 |

先用现有或补充的专项测试证明正常与失败路径，再清理可证等价的重复。保留前端提示、后端准入、外部响应解析、权限、并发版本、文件身份、事务及恢复保护。不得为跨语言复用新增服务或共享运行时。无法证明等价、需要改变协议、数据库结构或用户体验的项目记录影响和待决定项，继续独立工作。

## 续做与验收记录

在本文件原位更新批次状态。每批交接、实质阻塞或上下文压缩前，记录已核对路径范围及例外、待处理符号、保留或删除理由、验证命令及结果、剩余原始诊断和下一入口。未通过或未验证不得勾选。逐文件细节留在会话，不另建流水账。恢复时先复核变化，仅重验失效证据。

规则维护、业务改名和等价去重分别核对差异。既有工作树已有受保护规则变更，按[规则维护](../../../../../docs/standards/naming.md#规则维护)记录策略检查缺口，禁止绕过、擅自提交或清理其他改动。验收按[执行指南](../../../../../docs/testing/execution.md)报告实际运行结果，不能把计划、此前成绩或未运行的 CI 当成本批通过。
