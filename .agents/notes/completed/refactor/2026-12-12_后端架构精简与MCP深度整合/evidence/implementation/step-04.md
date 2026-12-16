# Step 04 实施报告 · 整合素材库、子帧与校准

## 1. 范围

| 项 | 内容 |
| --- | --- |
| Step | 04（13 个 `library_*` 业务工具；累计 23 / 59） |
| BEFORE | `2a3a028e493cd17294cb01ee1e0108663aa4c9b6` |
| 计划 | [step-04](../../step-04.md) §1.2 目标服务、§2 文件变化、§3 函数设计、§5.2 验证 |
| 候选 | 30 个修改、2 个新增（`host/services/library.py`、`tests/integration/test_library_direct.py`） |
| 不在本步 | `library_import`、`library_add_subframes`、`library_import_status`（Step 05） |

## 2. 工具迁移对照

| 工具 | 目标服务 | 输出契约 |
| --- | --- | --- |
| `library_list` | `catalog.service.list_resources(storage, "assets", filters)` | `CatalogPage` |
| `library_get` | `library.resolution.resolve` | `ResolveResult` |
| `library_update` | `library.named.update` | `UpdateResult` |
| `library_deletion_impact` | `library.named.impact` | `DeletionImpact` |
| `library_remove` | `library.named.delete` | `DeletionReceipt` |
| `library_remove_subframe` | `library.named.delete`（带文件选择器） | `DeletionReceipt` |
| `library_list_subframes` | `library.named.subframes` | `SubframesResult` |
| `library_inspect_folder` | `catalog.service.inspect_folder` | `NamedFiles \| FileNamePage` |
| `library_find_calibration` | `catalog.service.list_resources(storage, "calibration_master", filters)` | `CatalogPage` |
| `library_find_import_calibration` | `catalog.service.import_calibration_candidates` | `CatalogPage` |
| `library_bind_calibration` | `catalog.service.named_binding` | `Comparisons` |
| `library_unbind_calibration` | `catalog.service.batch_bindings(action="unbind")` | `BatchBindingResult` |
| `library_batch_calibration` | `catalog.service.batch_bindings` | `BatchBindingResult` |

`library_list` 固定使用 `catalog.service.list_resources(kind="assets")`，不是 `PhotographyLibrary.list_assets`：后者返回文件记录与 `available`，前者返回含 `frame_type`、`calibration_state`、`equipment_snapshot` 的资源投影，与 `GET /catalog/assets` 同一实现。两个候选查询分别对应"已绑定主帧并按该组设备过滤"（`list_resources(kind="calibration_master")` 带 `collection_name`）与"导入前置候选"（`import_calibration_candidates`）。

累计核对：`MIGRATION_PROGRESS["04"] == 23`，`MIGRATED_THROUGH = "04"`，`migrated_tools()` 为 equipment 域 10 + library 域 13；`test_registered_tools_match_the_migration_plan` 与 `docs/api/inventory.json` 一致。

## 3. 结构变化

| From | To | 说明 |
| --- | --- | --- |
| 13 个工具经 `LibraryClient` 出站 HTTP | `HostServices.library` 经 `_invoke` 进入工作线程 | 实例校验、租约、输出归一、错误分类与设备域共用同一入口 |
| `operations/library/assets.py` 的 `deletion_binding(api)`（走 `status_payload` 探测） | `protocol.binding.target_binding(services)` | 绑定不再经 HTTP；`INSTANCE_CHANGED` 二次校验保留 |
| `mcp/api/library/errors.py::catalog_error` 内联字段收集 | `catalog_failure(code, details, evidence, request_id=None, *, where=...)` | HTTP 传 `where=f"AstroPhoto HTTP {status}"`，直连用默认文案 |
| `LibraryClient.call/named_request/page/resolve/update`、`LibraryAPI.catalog_request/status_payload/page_error` | 删除 | 迁移后无消费者；`_send`/`library_request`/`import_request`/`submit`/`validate_import_receipt` 保留给 Step 05 |
| 写后未确认只有设备域的 `CREATE_UNCONFIRMED`/`DELETION_UNCONFIRMED` | 新增 `UPDATE_UNCONFIRMED`、`DELETION_UNCONFIRMED`（素材）、`CALIBRATION_UNCONFIRMED` | 只覆盖"提交阶段异常或回执不可读"，明确拒绝仍返回原错误码 |

`tests/integration/test_library_direct.py` 覆盖：四类读的 HTTP/直连逐字段等价、两个校准查询等价、三类写的回执等价、删除影响与删除回执、领域码与阶段（`LIBRARY_RECORD_NOT_FOUND`/`INVALID_ASSET_TYPE`/`TARGET_INSTANCE_MISMATCH`/`INVALID_REQUEST`）、未确认删除、取消与租约。

## 4. 计划偏差与实际决定

1. `library_get` 的回执校验（`validate_summary`、名称/类型/kind 一致）随 `LibraryClient.resolve` 删除移到 `operations/library/assets.py::get_asset`；用例同步迁移，断言逐项保留。
2. `deletion_binding` 直接删除而不是保留；其返回值与 `target_binding(services)` 相同，`docs/modules/mcp.md` 的"未绑定宿主即 `HOST_NOT_BOUND`"随之统一。
3. `catalog_failure` 增加 keyword-only `where`，使 HTTP 文案（`AstroPhoto HTTP {status}`）不变；否则直连改造会改变既有用户可见文案。
4. 三个新的未确认错误码未登记到 `core/error_catalog.py`：该目录只登记后端错误，MCP 侧未确认码与设备域一致只写入 `docs/api/mcp/contracts.md`。
4a. “提交阶段失败且领域已写入 `catalog_state`”这一组合在直连路径无法稳定单独注入：写事务的 `change_log.publish` 在预览的读事务上同样会被触发，故未保留对应自动化用例；`_invoke` 的 code/details 保留由“整组部分完成”用例覆盖，`catalog_state` 的原码渲染由“事务内失败”用例覆盖。
4b. “双实例同名素材”未建真实双数据根用例，当前由伪造实例 ID 与续页换实例用例覆盖 `_invoke` 的等式校验。
5. `tests/mcp/runtime/host_binding/test_library_unavailable.py` 由 8 项改为 6 项：删除 `unreachable`/`invalid-status`/`unknown-library` 三个 HTTP 探测场景（探测已不存在），保留未注册与三个生命周期阶段，新增 `HOST_NOT_BOUND` 一项。
6. `tests/mcp/runtime/host_binding/test_instance_guard.py` 的两个用例改用保留的 `library_request`，分别验证实例头与导入回执校验；`catalog_request` 的 `validate_page` 分支随方法删除，分页校验仍由 `PublicAPI.page` 的 `test_short_continuation` 覆盖。
7. 前端未改动（本步只改 MCP 与宿主服务）。

## 5. 测试

| 检查 | 结果 |
| --- | --- |
| `uv run pytest --collect-only -q` | 1679 收集（BEFORE 用 worktree 实测 1661，净 +18） |
| `uv run pytest -q -rs --junitxml=.artifact/mcp-integration/04/results.xml` | 1620 passed, 59 skipped, 1 warning |
| `uv run pytest tests/nodes tests/backend siril/{units,nodes} -q` | 844 passed, 57 skipped |
| `uv run python -m pytest tests/integration src/astrophoto_software/siril/tests/integration -m "not host" -p tests.library_http_report --library-http-report .artifact/mcp-integration/04/http.json -q` | 358 passed, 1 skipped, 1 deselected；HTTP 68/68 |
| `uv run pytest tests/packaging tests/mcp tests/integration/test_library_direct.py -q` | 431 passed |
| `uv run ruff check src tests scripts __init__.py` | 通过 |
| `pnpm -C src/frontend typecheck / lint / test / check:build / check:proxy / check:design` | 通过，Vitest 424 项 |

收集数变化：`test_library_direct.py` +13（初版 7，复核后补 6：整组未确认、部分删除、清理待处理、子帧续页、子帧删除对照、关库竞争）；`test_contracts.py` +1；`test_target_discovery.py` +3（HTTP 探测态改挂 `library_import`）；`test_instance_guard.py` 净 0（删除空游标用例，新增 `project_list` 空游标用例）；`test_catalog.py` 参数化 2 → 3；`test_library_unavailable.py` 8 → 6（−2）；`test_calibration.py` +1（校准输出失败的分支）。

过程中一次分组运行出现 `tests/backend/test_fits_png.py::test_prepare_preview_preserves_processed_fits_and_png[clean]` 偶发失败，单独与随后整组复跑均通过；该用例不涉及本步改动，记入 `issues.md` 观察。

## 6. 评审

三路并行独立只读审查（均未参与实现）。

| 审查者 | 范围 | 结论 |
| --- | --- | --- |
| `e7c6a988` | 架构边界、服务复用、残留 HTTP、契约重复 | OK with notes，无 P0/P1，5 条 P2 |
| `8bce0f99` | 事务与文件一致性、删除确认、实例绑定、并发取消 | BLOCK：1 条 P1 + 4 条 P2 |
| `049b6986` | 测试完整性、旧断言承接、门禁有效性 | BLOCK：1 条 P1（与 B 的 P1 同一缺陷的测试面）+ 若干 P2 |

处置：

| 发现 | 处置 |
| --- | --- |
| B-P1 提交阶段之后的 `StorageError` 被 `_invoke` 折成 `WriteUnconfirmed("WRITE_UNCONFIRMED")`，丢失原码与 `catalog_state`/`deleted_files`/`removed_asset_ids`/`remaining_asset_ids`/`cleanup_pending` | `_invoke` 改为保留 `StorageError.code` 与 `details`；`deletion.py` 对这些 details 走 `failure(exc)`（原码渲染），其余仍 `DELETION_UNCONFIRMED`。新增 `test_unconfirmed_collection_removal_keeps_the_catalog_state` 与 `test_partial_collection_removal_keeps_the_recovery_identifiers` 直连复现，断言 `RECOVERY_REQUIRED` + `catalog_state=unconfirmed` + `deleted_files`、`MANAGED_FILE_DELETE_FAILED` + `removed_asset_ids`/`remaining_asset_ids` |
| C-P1 直连删除路径缺"文件异常/提交点"用例 | 同上两条，另加 `test_completed_removal_reports_pending_cleanup` 覆盖 `cleanup_pending=true` 的成功回执 |
| B-P2-1 校准预览的 `ValidationError` 被报成 `CALIBRATION_UNCONFIRMED` | 两处 `request` 按 `preview_mode` 分支：预览用 `unexpected_output`，提交才用未确认码 |
| B-P2-2 `DELETION_UNCONFIRMED` 文案含宿主路径，且回查提示对子帧不正确 | 只用名称与文件名，按选择器给出 `library_get` 或 `library_list_subframes`，并改为"结果未知，先回查原目标" |
| B-P2-3 未确认用例未断言"禁止重试"与回查 | 记录 `attempts` 并断言仅一次，同一会话内用 `library_get` 回查原目标 |
| B-P2-4 残留空行 | 已删 |
| A-P2-1 `LibraryAPI.prefix` 死配置 | 已删 |
| A-P2-2 `_send`/`library_request` 的 `params` 无消费者 | 已删参数 |
| A-P2-3 `_fields` 把 query 校验错误标成 `location="body"` | `_body`/`_fields` 增加 `location` 参数，query 侧传 `"query"`；测试同步断言 |
| A-P2-4/C-P2 三条 `INSTANCE_UNAVAILABLE` 文案随旧用例删除而失去覆盖 | 在 `test_target_discovery.py` 用仍走 HTTP 的 `library_import` 复测 `unreachable`/`invalid-status`/`unknown-library` |
| A-P2-5/C-P2 直连续页与关库竞争缺用例 | 新增 `test_paged_subframes_match_the_http_projection`、`test_closing_the_library_waits_for_a_paused_catalog_read` |
| C-P2 分页用例未断言实例转发 | `test_each_listing_uses_short_continuation` 结束后断言 `library.calls` 的实例 |
| C-P2 删除 `test_catalog_empty_cursor_is_invalid_response` 后 `validate_page` 无覆盖 | 在 `test_instance_guard.py` 用 `ProjectAPI.page` 补空游标用例 |
| C-P2 `plain()` 在读用例屏蔽了 `revision`/`updated_at_utc` | 拆成 `correlated()`（仅去 `request_id`）与 `plain()`（写用例额外归一修订），读用例恢复严格比较 |
| C-P2 `get_asset` 的 kind 不符分支不可达 | 新增第三个参数化用例，`kind="video"` 而资源为 `image_result` |
| C-P2 两个用例名名实不符 | 已改名 |
| C-P2 `collect.txt` 早于新增用例生成 | 已重新生成（1677） |
| 复核 A-P2-1 带 `details` 的删除失败在 MCP 工具日志里从 `unconfirmed` 退化为 `rejected` | `runlog.py` 对 `cause.details["catalog_state"] == "unconfirmed"` 的失败保持 `outcome=unconfirmed`，`error_code` 仍为原码 |
| 复核 A-P2-2 `catalog_state` + `WriteUnconfirmed` 组合无直连用例 | 该形态要求“写事务提交后、且领域已写 `catalog_state`”，实测被 `deletion_session` 的读路径 `publish` 提前触发，无法稳定单独注入；已删除尝试中的用例，改为在本文 §4 记录，折叠逻辑由 `test_partial_collection_removal_keeps_the_recovery_identifiers`（提交后抛、带 `remaining_asset_ids`）钉住 `_invoke` 的 code/details 保留 |
| 复核 A-P2-3 按 `file_path` 删除子帧时回查入口不正确 | `deletion_unconfirmed` 接收 `file_path`，按成员选择给 `library_list_subframes` |
| 复核 A-P2-4 契约文档未覆盖部分完成渲染 | `docs/api/mcp/contracts.md` 补充 `MANAGED_FILE_DELETE_FAILED` 与 `removed_asset_ids`/`remaining_asset_ids`/`cleanup_pending` |
| 复核 A-P2-7 校准预览/提交的 `ValidationError` 分支零覆盖 | 新增 `test_calibration_output_failure_distinguishes_preview_from_submission`：预览得 `INVALID_RESPONSE`，提交得 `CALIBRATION_UNCONFIRMED` |
| 复核 B-P2-1 读用例仍用 `plain()` 掩蔽修订 | 读与删除用例改用 `correlated()`，只有写用例保留修订归一 |
| 复核 B-P2-2 `library_list` 等价断言跑在空页 | 去掉 `asset_type` 过滤，断言页内同时含 `Dark` 与 `Lights` |
| 复核 B-P2-3 三条恒真断言 | 改为 `_, server = bound(...)` |
| 复核 B-P2-5 `library_remove_subframe` 缺 HTTP↔直连对照 | 新增 `test_subframe_deletion_matches_the_http_receipt`（两个成员分别经直连与 HTTP 删除，比较回执键与 `cleanup_pending`） |
| 复核 B-P2-4 “双实例同名”未覆盖 | 记录为偏差：`_invoke` 的等式校验由伪造实例 ID 与 `test_short_continuation` 的换实例续页覆盖；真实双数据根同名素材未建用例 |

第二轮独立复核：`9af8d365`（修复方向）与 `06ce314f`（测试方向）均为 OK with notes，无 P0/P1；两份均确认 I-016 的代码缺陷已闭环。

## 7. 交付

- 新增：`src/astrophoto/host/services/library.py`、`tests/integration/test_library_direct.py`
- 修改：`host/services/__init__.py`、`mcp/server.py`、`mcp/tools/library/*`（5）、`mcp/operations/library/*`（5）、`mcp/api/library/{client,errors}.py`、`tests/mcp/**`（8）、`tests/integration/{test_catalog_pagination,test_library_mcp,test_photography_library,test_unified_asset_removal}.py`、`tests/packaging/test_mcp_service_boundary.py`、`docs/modules/mcp.md`、`docs/api/mcp/contracts.md`
- 提交信息：`Move library and calibration tools to the business service`
- 真实宿主：8188（PID 41036，数据根 `.artifact/dev-home/.astrophoto`，实例 `df038655-…`）经 8765 MCP 留存 35 条 calls 记录，0 错误：导入两个测试素材（`library_import` + `library_import_status`，均 `completed`）→ `library_list`/`library_get`/`library_update`/`library_list_subframes`/`library_inspect_folder`/`library_find_calibration`/`library_find_import_calibration` → 绑定、解绑与批量校准各 preview + confirm → 子帧影响与删除 → 两个素材的影响与删除 → 设备与组合清理。结束状态 `library_list(query="Step04 probe")` 为空。产物 `.artifact/mcp-integration/04/{live-report.json,live-assets/}`；测试素材由 `make_assets.py` 生成，删除只经确认契约，外部原件保留在 `live-assets/` 下。测试相机与组合为软删除，名称仍占用为开发库残留（见 `issues.md`）。

## 补充复核

基于 fa47eae5 处理六项审查发现。原提交包含 33 项修改和 3 个新增路径。上文为原交付历史，本节更新验收结论。

- 拍摄字段拒绝布尔值及数字字符串。素材、子帧及校准分页拒绝空游标。改名结果未知时提示核实新旧名称，绑定结果未知时用 library_get 回读实际关联。
- 单组和批量校准成功项核对预检身份，删除回执核对原对象或成员。提交后投影异常按未确认处理。批量部分失败与全部失败分别记录 partial 和 failed。
- test_library_direct.py 新增真实调用、回执故障、跨数据根与提交后恢复三组测试。13 个业务工具调用必须成功并断言具体结果及零 HTTP。原 test_contracts.py 负责未绑定时拒绝与不回退。I-016 和 I-017 复核通过。
- 全量 pytest 1623 通过、59 跳过、1 条既有 Astropy 警告，HTTP 观察器 68/68。产物为 `.artifact/cr04-results.xml` 和 `.artifact/cr04-http.json`。全量启动后修正全部失败的日志原因并补断言，最终状态另跑日志等 18 项及素材等 188 项通过，Ruff 通过。独立审查者 review04fix 首轮无阻塞，指出日志原因问题，修正后增量复核通过。
- 8188 开发宿主重启，8765 查询确认布尔值被拒绝，未开库时正常请求返回 INSTANCE_UNAVAILABLE。完整写入在隔离临时库验证，本轮没有在真实宿主重做写入或重跑前端。
