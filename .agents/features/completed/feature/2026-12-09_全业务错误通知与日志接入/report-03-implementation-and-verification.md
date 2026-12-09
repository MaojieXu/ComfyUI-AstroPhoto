# 实施与验证报告（通知持久化与业务线证据）

本报告记录第三轮实施：按[指南](guide_prompt.md#当前任务实施全业务错误通知与-sqlite-诊断接入)补齐通知持久化、共享错误文案与复制入口、私有镜像拒绝证据，并并行完成数据库与存储、素材/项目/校准与设备、Core 预览三条业务线的失败证据。基线为 HEAD `021b175a` 加当前工作树（含前两轮在途修改）。本轮仍未逐项核销 201 组详表全部条目，剩余项在文末登记。

## 覆盖结论

| 业务入口 / 清单项 | 状态 | 事件与回执证据 | 检查 | 剩余 |
| --- | --- | --- | --- | --- |
| 通知持久化 — notification-plan、events-10、R3/R4 | 已实施 | 新登记事件 `notification.presented`（来源 `frontend`，`observed/succeeded`，属性 `kind`、`area`）；新路由 `POST /astrophoto/v1/diagnostics/notifications`；前端在 `notifyHost` 呈现时按业务签名上报并复用同一 `event_id`，重复投递返回 `duplicate` | `tests/integration/test_diagnostics.py::test_notification_is_recorded_once_and_found_by_run_and_scope`、`frontend/tests/components/NotificationReporting.test.ts` | 诊断不可用时的离线暂存与补报未实施；真实界面预览未执行 |
| 按通知回查运行与原因 — R4、S3 | 已实施 | 通知事件携带 `operation_id`、`prompt_id`、`node_id`、`request_id` 与可选错误码/阶段/原因；`diagnostics_search` 新增 `scope=notifications`；按运行编号的详情同时返回附属通知 | 同一集成用例、真实宿主与内置 MCP（见下） | 无 |
| 共享错误文案与复制 — events-07、S2/S5 | 已实施 | `errorText` 不再回退「未知错误」：未登记错误码说明失败阶段与原因码，无错误码时说明缺失证据；`displayError` 的兜底码改为 `unexpected` 并登记中英文词条；任务、存储、共享通知详情与节点错误对话框均提供「复制排查信息」，内容含错误码、阶段、原因码、请求号、事件号与任务号 | `frontend/tests/components/{Localization,ErrorBoundaries,TaskPanel,NodeErrorDetails,NotificationReporting}.test.ts` | 诊断不可用时的复制内容未在真实宿主注入验证 |
| 私有镜像拒绝证据 — U06、events-06 遗留项 | 已实施 | 拒绝信封附 `stage=authorize_private_route`、`reason_code=runtime_binding_rejected` 与 `X-Request-ID`；限频改为按 `方法 + 路由模板` 归并，记录时携带请求号并返回 `error.event_id` | `tests/integration/test_mcp_runtime.py::test_private_rejection_records_one_primary_event_per_route` | 无 |
| 任务失败证据链 — events-04 | 已实施 | 工作线程失败由终态 `operation.transition` 用该层提供的阶段与原因写主故障（`advance(evidence=...)`），`operation.attempt` 改为 `propagated` 并引用同一事件；同一故障不再产生两条主故障 | `tests/backend/test_storage_failure_evidence.py::{test_task_transition_uses_the_worker_evidence_as_the_primary_event,test_worker_failure_relays_the_terminal_event_instead_of_a_second_primary}` | 批量项回执（`library/batch.py` 等）仍只保留错误码 |
| 数据库与存储 — events-01（31 组） | 部分实施 | 开库/校验/备份、生命周期 open/reset/recover、通知、设置读写、容量与缓存、任务受理与回执、工作区绑定均带阶段与已登记原因；证据由 `http.request` 或任务出口写入 | `tests/backend/test_storage_failure_evidence.py`（6 项）、`tests/integration/test_storage_api.py` | 开库后台链（`data_root.py`、`initializer.py`、`layout.py`、`recovery.py`）与重置深分支仍由固定阶段重建，证据未并入 `storage.open`/`storage.reset` |
| 素材、导入、项目与校准 — events-02（42 组） | 部分实施 | 导入预检/暂存/提交/发布/重试/恢复、素材定位与删除/重命名/回收、项目与目录树、校准对比与绑定确认、FITS 与节点结果入库、直传清单与 PUT 均带阶段与原因 | `tests/backend`（导入/素材库/项目/校准/FITS/直传相关 215 passed） | 批量绑定回执只保留错误码；`--` 见剩余问题 |
| 设备 — events-03（23 组） | 部分实施 | 设备与组合的查找、唯一名、修订冲突、归档/删除守卫、成员选择器与快照、删除影响复核、预设查找、光学/相机绑定与历史快照均带阶段与原因 | 同上（设备/组合相关） | 依赖影响回执逐项只保留错误码 |
| Core 节点与本地预览 — events-05（21 组） | 部分实施 | 预览请求解析、缓存定位、缓存准备/发布、FITS 解码、渲染期源变化、预览期间存储关闭与跨 tab 缓存路径均带阶段与原因 | `tests/backend/test_preview_display.py`（18 项）、`tests/integration/test_preview_result_routes.py` | FITS 依赖缺失、无有限样本、通道变化、后缀非 FITS 缺已登记原因码 |
| 工作流、画布与宿主 — events-06（22 组） | 未实施（有证据缺口） | 画布与执行路由均为 native，自行返回错误信封，不经共享证据投影 | 无 | 见剩余问题 1 |
| MCP — events-08 | 已实施 | `diagnostics_search` 支持 `scope`；真实内置 MCP 已按通知范围与编号回查 | `mcp/tests`（385 passed）、真实内置 MCP | 无 |
| 其余（HTTP 与前端基础、日志与诊断） | 沿用第二轮 | — | 全量检查 | 见剩余问题 |

## 变更说明

1. **通知事件与查询。** `astrophoto/system/log_events.py` 登记 `notification.presented` 及属性白名单；`schemas.py` 增加 `NotificationReport`、`NotificationReportResponse` 与 `SearchRequest.scope`；`log_store.py` 的搜索范围参与游标校验并区分主故障与通知；`diagnostics.py` 新增 `report_notification` 与独立限频窗口；`routes.py` 注册路由。通知编号由前端按业务签名稳定生成，服务端复用既有 `submit_report` 去重。
2. **MCP。** `mcp/src/astrophoto_mcp/api/diagnostics.py` 与 `tools/diagnostics.py` 增加 `scope`，默认仍为主故障。
3. **私有镜像。** `astrophoto/api/routes.py` 按路由归并限频、建立请求关联上下文、返回 `event_id` 与阶段/原因。
4. **任务失败链。** `astrophoto/storage/operations.py` 的 `advance` 接受 `evidence` 并返回事件号；`_record_worker_failure` 返回终态事件号；`_run_worker` 以 `propagated` 转述同一故障。
5. **业务线证据。** 数据库与存储、素材/项目/校准、设备、预览在知道阶段的分支补 `FailureEvidence(stage, reason_code)`；新增共享原因 `lookup_missing`、`revision_mismatch`、`state_conflict`、`duplicate_resource`、`read_failed`、`write_failed`，其余沿用既有登记码。
6. **前端。** 新增 `frontend/src/api/notificationReporting.ts`；`host/notify.ts` 在呈现时上报；`i18n/errorText.ts` 重写为「已知词条 → 未登记词条 → 缺失证据」三级具体文案；`host/dialog.ts` 增加复制排查信息；任务、存储、共享通知、节点对话框接入；`errors.unknown` 与 `displayError` 的 `unknown` 码删除。
7. **文档与清单。** 更新 `docs/api/http/contracts.md`、`docs/api/mcp/contracts.md`、`docs/modules/{diagnostics,frontend,mcp,storage}.md`；重新生成 `docs/api/inventory.json`（HTTP 145、MCP 本地 71）。

## 检查命令与结果

| 命令 | 结果 |
| --- | --- |
| `uv run pytest tests/backend tests/nodes -q` | 854 passed, 57 skipped |
| `uv run pytest tests/integration -q -m "not host"` | 336 passed, 1 skipped, 1 deselected |
| `uv run pytest -c mcp/pyproject.toml mcp/tests -q` | 385 passed |
| `pnpm -C frontend exec vitest run` | 51 files, 434 passed |
| `pnpm -C frontend typecheck` | 通过 |
| `pnpm -C frontend lint` | 通过 |
| `pnpm -C frontend build` | 通过，更新 `js/main.js` 与 `js/assets/main.css` |
| `uv run ruff check astrophoto extension nodes mcp/src mcp/tests scripts tests __init__.py` | 通过（`nodes/` 不存在，与既有命令一致） |
| `uv run pytest tests/packaging/test_document_navigation.py -q` | 4 passed |
| `uv run pytest tests/packaging/test_api_inventory.py -q` | 7 passed（重新生成清单后） |
| `uv run pytest tests/packaging -q` | 33 passed, 1 failed：`test_contents.py::test_public_sources_stay_independent_of_the_processing_bundle`。该断言扫描 `frontend/src` 中的 `siril` 字样，命中的 `frontend/src/i18n/check.ts` 自 `d34dfa12` 起即含 `'Siril'` 词条白名单项，与本轮改动无关，未修改。 |
| `uv run pytest tests/integration -m host` | 未运行（需要宿主测试装置） |

## 真实宿主与内置 MCP 验证（隔离开发宿主 8188 / 8765）

- 用 `scripts/start_astrophoto_dev_host.ps1` 启动 CPU 宿主，数据根为隔离开发主页 `.artifact/dev-home/.astrophoto`。`GET /astrophoto/v1/status` 返回 `status=ok`；开库后 `storage=ready`、`capabilities.diagnostics={available:true,reason:null}`。
- 通知上报：`POST /astrophoto/v1/diagnostics/notifications` 首次返回 `202 {status:accepted,event_id=080652dd-65b7-43c1-84a2-dedc538d29c0}`，同一请求体重放返回 `duplicate`，任务号为 `7e06b259-e330-4491-b600-7d75d698757b`。
- 通知查询：`POST /diagnostics/search {scope:"notifications"}` 返回 `notification.presented / succeeded / FILE_COPY_FAILED / stage_import_copy / file_copy_failed`，`ids.operation_id` 为上述任务号；默认 `scope=failures` 搜索不含该通知；`POST /diagnostics/get {kind:"operation_id"}` 与 `{kind:"event_id"}` 均读到同一条通知，并给出 `receipt_unavailable` 证据说明（任务号为构造值）。
- 内置 MCP（`http://127.0.0.1:8765/mcp`）：`diagnostics_search(scope="notifications")` 返回同一通知，`diagnostics_get(kind="event_id")` 返回 `partial` 与同一条事件。

## 剩余问题

1. **native 路由证据缺口。** 画布与执行路由（`canvas/routes.py`、`canvas/{workflows,service}.py`、`execution/{routes,service,artifacts}.py`）自行 `catch` 后返回信封，不经 `_evidence_for`，因此即使分支有 `FailureEvidence` 也只记 `dispatch_handler/handler_exception`。修复需要在 `api/dispatch.py` 为 native 路由投影 `StorageError.diagnostic`，或改用会改变响应结构的 `note_native_failure`；需产品确认响应结构是否可保持。
2. **批量项回执。** `library/batch.py`、`catalog.service.batch_bindings`、`imports/intake.associate_project`、`finish_bindings` 的逐项结果只有错误码，写入逐项证据需要扩展回执结构。
3. **开库与重置后台链。** `data_root.py`、`initializer.py`、`layout.py`、`recovery.py` 及重置深分支仍用固定 `open`/`reset` + `database_open_failed`/`reset_interrupted`，需要决定如何把下层证据并入 `storage.open`/`storage.reset` 事件。
4. **S7 归并与恢复。** 同入口、同目标、同原因的持续失败归并（首次写入、次数、首末时间、恢复另记）仍无通用机制；本轮只实现了「同一故障一条主故障」与通知去重。
5. **诊断不可用。** 前端显示与复制已不依赖诊断库，但未在真实宿主注入诊断库不可用；离线暂存与补报未实施。
6. **未登记原因码。** 三条业务线跳过并复用既有码的语义缺口（如 `fits_invalid`、`fits_dependency_unavailable`、`cache_limit_reached`、`quota_exceeded`、`notices_limit_exceeded`、`preview_expired`、`parent_cycle`、`preset_camera_mismatch`）待按需登记，避免只为合并而扩张登记表。
7. **未执行。** 真实导入中途失败注入、真实预览锁争用、partial/取消的 MCP 回执终态、`tests/integration -m host`、用户界面预览与验收。
8. **基线失败。** `tests/packaging/test_contents.py` 的 Siril 字样扫描自 `d34dfa12` 起失败，与本轮无关。
