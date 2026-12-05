# 素材库和设备库的真实 HTTP 行为对照

范围是 `/astrophoto/v1` 下 61 个方法与路径组合。每行所列 pytest 节点均通过 aiohttp TestServer 发出对应请求，实际匹配该路径模板、返回声明的成功状态，并有响应或副作用断言。下表 20 个可执行节点足以覆盖 61 个组合，其他故障场景另见 Feature TEST。

实机观测来自重构后官方 ComfyUI v0.46.0 隔离实例。106 次 HTTP 请求中，61 个方法与路径模板均观察到至少一个成功响应，另含预期的业务拒绝。正式 FITS 输出在隔离环境中预先登记，收录及重复收录通过公开 HTTP 完成。

复跑使用项目独立 Python。一次完整的目标回归可以显式加载测试观察器。它仅按通过的测试和实际匹配的路由生成报告，普通 pytest 运行不加载它。

```powershell
uv run pytest tests/integration -m "not host" -p tests.library_http_report --library-http-report .artifact/library-http-report.json
```

| 方法与路径 | pytest 节点 | 已核对的业务断言 | 实机观测 |
| --- | --- | --- | --- |
| `POST /assets/import` | `tests/integration/test_photography_library.py::test_typed_catalog_import_calibration_and_project_tree` | 受理操作后回读到两帧、已绑定的主帧和原始位置。 | `202` |
| `POST /assets/import/preview` | `tests/integration/test_photography_library.py::test_typed_catalog_import_calibration_and_project_tree` | 预检返回可比较的校准字段和 unknown 状态；温度不参与比较。 | `200` |
| `GET /assets/imports/{id}` | `tests/integration/test_library_http_contracts.py::test_retry_queued_import_and_relocate_its_reference` | 调度故障留下可查询的 queued 任务，重试后 registered 为 1。 | `200` |
| `POST /assets/imports/{id}/cancel` | `tests/integration/test_library_http_contracts.py::test_cancel_queued_import_leaves_no_registered_file` | 以原任务 ID 取消，cancel_requested 为 true，终态 cancelled 且素材列表为空。 | `200` |
| `POST /assets/imports/{id}/retry` | `tests/integration/test_library_http_contracts.py::test_retry_queued_import_and_relocate_its_reference` | 重试返回原任务 ID，最终只登记一个引用。 | `202` |
| `POST /assets/{id}/relocate` | `tests/integration/test_library_http_contracts.py::test_retry_queued_import_and_relocate_its_reference` | 移动原件后更新引用，回执保留素材 ID，重新解析得到新路径。 | `200` |
| `GET /assets/{id}/path` | `tests/integration/test_library_http_contracts.py::test_retry_queued_import_and_relocate_its_reference` | 重定位前后分别返回可读取的实际路径。 | `200` |
| `POST /library/direct-imports/preview` | `tests/integration/test_direct_import.py::test_manifest_and_direct_upload_routes` | 千条清单返回 1000 个待导入文件；冲突另有拒绝断言。 | `200` |
| `POST /library/direct-imports` | `tests/integration/test_direct_import.py::test_manifest_and_direct_upload_routes` | 创建作业获得各条目的工作区，同组分配一致。 | `201` |
| `GET /library/direct-imports/{id}` | `tests/integration/test_direct_import.py::test_http_publish_commit_error_preserves_queryable_completed_result` | 模拟发布已提交但响应失败，仍能按作业查询 completed 和 copied，文件字节正确。 | `200` |
| `DELETE /library/direct-imports/{id}` | `tests/integration/test_direct_import.py::test_manifest_and_direct_upload_routes` | 作业为 cancelled，已复制两条，未传 998 条。重复取消仍为 cancelled。 | `200` |
| `PUT /library/direct-imports/{id}/files/{entry_id}` | `tests/integration/test_direct_import.py::test_manifest_and_direct_upload_routes` | 两个条目流式上传，实际文件名、目录、字节及成员序号正确。 | `200` |
| `POST /library/catalog-import` | `tests/integration/test_library_http_contracts.py::test_agent_folder_import_append_and_calibration_bindings` | Agent 提交整个引用目录，返回 operation_id 和对应 IMP 短号，最终子帧登记成功。 | `202` |
| `GET /library/catalog-import/{id}` | `tests/integration/test_library_http_contracts.py::test_agent_folder_import_append_and_calibration_bindings` | 用 IMP 短号查询已完成作业，receipt 中的组 ID 与原操作一致。 | `200` |
| `POST /library/imports/{id}/retry-remaining` | `tests/integration/test_photography_library.py::test_retry_remaining_preserves_completed_copies` | 同一剩余项重试得到同一任务，已完成条目没有重复，最终两个文件均可查。 | `202`, `422 NO_RETRYABLE_FILES` |
| `GET /library/assets` | `tests/integration/test_photography_library.py::test_copy_preview_snapshot_and_reference_independent_identity` | 同一来源按许可导入两次得到两个独立 ID。 | `200` |
| `GET /library/assets/{id}` | `tests/integration/test_photography_library.py::test_copy_preview_snapshot_and_reference_independent_identity` | 无效属性被拒绝后回读仍为原值；登记删除后按同 ID 回读为 404。 | `200` |
| `GET /library/import-groups` | `tests/integration/test_photography_library.py::test_typed_catalog_import_calibration_and_project_tree` | 导入组回报正确帧类型及文件可用状态。 | `200` |
| `POST /library/assets` | `tests/integration/test_photography_library.py::test_image_result_import_uses_one_asset_type_and_rejects_invalid_roles` | 不适用角色返回 422；正式输出按同一 ID 入库，类型为 image_result。 | `201`, `404 OUTPUT_NOT_FOUND` |
| `PATCH /library/assets/{id}` | `tests/integration/test_photography_library.py::test_copy_preview_snapshot_and_reference_independent_identity` | 拒绝不允许的属性，GET 验证原属性保留，普通备注编辑成功。 | `200` |
| `GET /library/assets/{id}/deletion-impact` | `tests/integration/test_unified_asset_removal.py::test_domain_deletion_enforces_impact_confirmation_without_http` | 获得可用于确认的删除影响版本，确认后只移除指定素材，原文件保留。 | `200` |
| `DELETE /library/assets/{id}` | `tests/integration/test_direct_import.py::test_manifest_and_direct_upload_routes` | 删除一个已发布条目后，两个受管文件中只有目标被移除。 | `200` |
| `GET /catalog/projects` | `tests/integration/test_library_http_contracts.py::test_project_paths_resolve_to_the_project_tree` | 按项目路径查询到创建的项目，跨素材资产列表为空。 | `200` |
| `POST /catalog/projects` | `tests/integration/test_library_http_contracts.py::test_project_paths_resolve_to_the_project_tree` | 使用返回 ID 能读到项目并在其下创建逻辑节点。 | `201` |
| `GET /catalog/projects/{id}` | `tests/integration/test_library_http_contracts.py::test_project_paths_resolve_to_the_project_tree` | 项目专用路径返回 summary.project.name，按树路径可以取到更新后的节点。 | `200` |
| `PATCH /catalog/projects/{id}` | `tests/integration/test_photography_library.py::test_project_concurrent_updates_and_removal_use_current_tree` | 同 revision 的并发更新得到一个 200、一个 409。 | `200` |
| `DELETE /catalog/projects/{id}` | `tests/integration/test_photography_library.py::test_typed_catalog_import_calibration_and_project_tree` | 删除项目及引用后，素材组仍能读取，原始文件字节保留。 | `200` |
| `POST /catalog/projects/{id}/folders` | `tests/integration/test_photography_library.py::test_typed_catalog_import_calibration_and_project_tree` | 批量创建层级目录；后续冲突批次不会留下预先创建的目录。 | `201` |
| `POST /catalog/source-folder` | `tests/integration/test_library_http_contracts.py::test_agent_folder_import_append_and_calibration_bindings` | 扫描真实来源目录返回排序后的名称清单。 | `200` |
| `POST /catalog/projects/{id}/nodes` | `tests/integration/test_library_http_contracts.py::test_project_paths_resolve_to_the_project_tree` | 创建文件夹获得独立节点，其 ID 在更新后继续可查。 | `201` |
| `POST /catalog/projects/{id}/references` | `tests/integration/test_photography_library.py::test_calibration_master_project_reference_is_atomic` | 批量引用的某项无效时整批回滚，有效主帧引用能解析到真实资源。 | `201` |
| `GET /catalog/subframe_collection/{id}/files` | `tests/integration/test_library_http_contracts.py::test_agent_folder_import_append_and_calibration_bindings` | 登记时仅一帧，追加后按组内顺序返回两帧。 | `200` |
| `GET /catalog/subframe_collection/{id}/files/{file_id}` | `tests/integration/test_library_http_contracts.py::test_agent_folder_import_append_and_calibration_bindings` | 成员 ID 及宿主文件路径与实际原件一致。 | `200` |
| `GET /catalog/subframe_collection/{id}/files/{file_id}/deletion-impact` | `tests/integration/test_library_http_contracts.py::test_agent_folder_import_append_and_calibration_bindings` | 影响回报中的 member_id 和唯一 asset_id 精确对应指定子帧。 | `200` |
| `POST /catalog/subframe_collection/{id}/files` | `tests/integration/test_library_http_contracts.py::test_agent_folder_import_append_and_calibration_bindings` | 同一登记目录增加文件后追加，旧文件没有重复，两帧均可见。 | `202` |
| `DELETE /catalog/subframe_collection/{id}/files/{file_id}` | `tests/integration/test_photography_library.py::test_remove_subframes_preserves_files_and_empty_collection` | 移除两帧期间旧修订被拒绝，最后空组仍存在，原件保留。 | `200` |
| `PATCH /catalog/projects/{id}/nodes/{node_id}` | `tests/integration/test_library_http_contracts.py::test_project_paths_resolve_to_the_project_tree` | 改名保留节点 ID，修订递增，树路径能解析新名字。 | `200` |
| `DELETE /catalog/projects/{id}/nodes/{node_id}` | `tests/integration/test_photography_library.py::test_project_concurrent_updates_and_removal_use_current_tree` | 删除返回实际受影响后代数和 deleted 标记。 | `200` |
| `POST /catalog/subframe_collection/{id}/bindings` | `tests/integration/test_library_http_contracts.py::test_agent_folder_import_append_and_calibration_bindings` | 预检后绑定列表为空，实际提交后才能查到主帧。 | `200` |
| `GET /catalog/subframe_collection/{id}/bindings` | `tests/integration/test_library_http_contracts.py::test_agent_folder_import_append_and_calibration_bindings` | 提交后恰有指定 ID 和 dark 用途的主帧，解绑后为空。 | `200` |
| `DELETE /catalog/subframe_collection/{id}/bindings/{master_id}` | `tests/integration/test_library_http_contracts.py::test_agent_folder_import_append_and_calibration_bindings` | 删除指定绑定，回执 deleted 为 true，随后重查绑定为空。 | `200` |
| `DELETE /catalog/subframe_collection/{id}` | `tests/integration/test_library_http_contracts.py::test_agent_folder_import_append_and_calibration_bindings` | 命中整组专用 DELETE，回执包含全部子帧 ID，两份外部原件均可读取。 | `200` |
| `GET /catalog/{resource}/{id}/deletion-impact` | `tests/integration/test_unified_asset_removal.py::test_deletion_impact_tracks_project_changes` | 项目引用增删会改变确认版本，响应含实际项目关系。 | `200` |
| `GET /catalog/{resource}` | `tests/integration/test_photography_library.py::test_calibration_master_project_reference_is_atomic` | 跨类型列表将校准主帧以实际资源 ID 及 master_frame 类型返回。 | `200` |
| `GET /catalog/{resource}/{id}` | `tests/integration/test_photography_library.py::test_typed_catalog_import_calibration_and_project_tree` | 按子帧组 ID 返回帧、校准与设备相关字段及成员的 external_reference 位置。 | `200` |
| `PATCH /catalog/{resource}/{id}` | `tests/integration/test_photography_library.py::test_calibration_master_can_change_purpose` | 非法主帧用途被拒绝，合法变更返回新用途并影响分类候选。 | `200` |
| `DELETE /catalog/{resource}/{id}` | `tests/integration/test_photography_library.py::test_copy_preview_snapshot_and_reference_independent_identity` | 删除受管视频回执包含素材 ID，受管副本移除，外部原件保留。 | `200` |
| `GET /equipment` | `tests/integration/test_library_http_contracts.py::test_archive_restore_and_partial_patch_preserve_device_records[equipment]` | 归档后普通列表为空，archived=true 能按 ID 查回，恢复后普通列表重新显示。 | `200` |
| `GET /equipment/{id}` | `tests/integration/test_equipment_api.py::test_equipment_crud_without_credentials_or_delete_approval` | 按 ID 取得当前记录，读到有效的设备或组合详情。 | `200` |
| `POST /equipment` | `tests/integration/test_library_http_contracts.py::test_archive_restore_and_partial_patch_preserve_device_records[equipment]` | 新增获得独立 ID，后续变更和恢复均操作该对象。 | `201` |
| `PATCH /equipment/{id}` | `tests/integration/test_library_http_contracts.py::test_archive_restore_and_partial_patch_preserve_device_records[equipment]` | 省略 notes 保留原值，显式 null 清空，名称不丢失。 | `200`, `422 EQUIPMENT_VALIDATION_FAILED` |
| `DELETE /equipment/{id}` | `tests/integration/test_library_http_contracts.py::test_archive_restore_and_partial_patch_preserve_device_records[equipment]` | 删除返回 204、空响应体及规范 UUID 的 X-Request-ID。 | `204` |
| `POST /equipment/{id}/archive` | `tests/integration/test_library_http_contracts.py::test_archive_restore_and_partial_patch_preserve_device_records[equipment]` | 归档时间被设置，记录移出普通列表。 | `200` |
| `POST /equipment/{id}/restore` | `tests/integration/test_library_http_contracts.py::test_archive_restore_and_partial_patch_preserve_device_records[equipment]` | 恢复后的 ID 保持不变，归档时间清空，普通列表可见。 | `200` |
| `GET /optical-trains` | `tests/integration/test_library_http_contracts.py::test_archive_restore_and_partial_patch_preserve_device_records[optical-train]` | 归档后普通列表为空，archived=true 能按 ID 查回，恢复后普通列表重新显示。 | `200` |
| `GET /optical-trains/{id}` | `tests/integration/test_train_flat.py::test_train_flat_http` | 按 ID 取得当前记录，读到有效的设备或组合详情。 | `200` |
| `POST /optical-trains` | `tests/integration/test_library_http_contracts.py::test_archive_restore_and_partial_patch_preserve_device_records[optical-train]` | 新增获得独立 ID，后续变更和恢复均操作该对象。 | `201` |
| `PATCH /optical-trains/{id}` | `tests/integration/test_library_http_contracts.py::test_archive_restore_and_partial_patch_preserve_device_records[optical-train]` | 省略 notes 保留原值，显式 null 清空，名称不丢失。 | `200` |
| `DELETE /optical-trains/{id}` | `tests/integration/test_library_http_contracts.py::test_archive_restore_and_partial_patch_preserve_device_records[optical-train]` | 删除返回 204、空响应体及规范 UUID 的 X-Request-ID。 | `204` |
| `POST /optical-trains/{id}/archive` | `tests/integration/test_library_http_contracts.py::test_archive_restore_and_partial_patch_preserve_device_records[optical-train]` | 归档时间被设置，记录移出普通列表。 | `200` |
| `POST /optical-trains/{id}/restore` | `tests/integration/test_library_http_contracts.py::test_archive_restore_and_partial_patch_preserve_device_records[optical-train]` | 恢复后的 ID 保持不变，归档时间清空，普通列表可见。 | `200` |
