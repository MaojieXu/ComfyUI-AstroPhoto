# 统一 SQLite 日志与 MCP 诊断：首版实施报告

记录本次业务实现、调用方切换、接口文档和隔离验收的实际结果。真实 ComfyUI 宿主、界面预览、容量峰值与 Siril 专项验收未执行，见文末「未覆盖范围」。

## 环境与范围

- 工作区：`C:\Users\Administrator\Desktop\WorkSpace\ComfyUI-0.46.0\custom_nodes\ComfyUI_AstroPhoto`，Windows，Python 3.12（`uv` 隔离环境），SQLite 3.53.1。
- ComfyUI 宿主保持停止；全部验证使用隔离临时数据根和 `aiohttp` `TestClient`。没有启动或重启真实宿主，没有预览真实界面。
- 依赖未变化：未新增第三方库，`pyproject.toml` / `uv.lock` / `frontend/package.json` 未改。

## R1–R6 实现入口

| 需求 | 实现 | 位置 |
| --- | --- | --- |
| R1 单一库、写入与清理 | 事件登记、有界队列、单写线程、批事务、WAL/页预算、14 天与 200 MB 固定常量 | `astrophoto/system/log_events.py`、`log_store.py`、`runlog.py` |
| R2 记录重要操作与关联 | 宿主生命周期、HTTP、节点、存储任务、预览、Siril、MCP 与前端事件；编号按观测写入 | `astrophoto/host/{extension,bootstrap,node_diagnostics,mcp_runtime}.py`、`astrophoto/api/{dispatch,routes,security}.py`、`astrophoto/storage/{lifecycle,operations,history,reset}.py`、`astrophoto/workflow/{node_definition,execution/inputs}.py`、`extension/siril/{processing,previews}.py`、`mcp/src/astrophoto_mcp/runtime/runlog.py` |
| R3 即时失败、详情与导出 | 错误信封带 `event_id`；四条诊断路由；节点/任务详情查询与 ZIP 导出；设置页无入口 | `astrophoto/system/{diagnostics,schemas,routes}.py`、`astrophoto/api/errors.py`、`frontend/src/api/diagnostics.ts`、`frontend/src/features/{diagnostics,nodes/errors,tasks}`、`frontend/src/features/sidebar/CompatibilitySection.tsx` |
| R4 MCP 诊断工具组 | `diagnostics_search` / `diagnostics_get`、`diagnostics` 分类发现、私有运行时绑定 | `mcp/src/astrophoto_mcp/{api,tools}/diagnostics.py`、`discovery.py`、`server.py`、`api/http.py`、`api/errors.py` |
| R5 首版切换 | 删除 JSONL 轮转与原始输出目录；旧目录存在时拒绝启用；重置清除诊断历史 | `astrophoto/system/runlog.py`（重写）、`log_store.py`（`stage_reset/restore_reset/drop_reset`）、`astrophoto/storage/{lifecycle,reset}.py` |
| R6 可诊断错误 | `StorageError.diagnostic` 携带阶段与原因；节点、HTTP、任务、MCP 与诊断接口按统一证据构造事件 | `astrophoto/core/errors.py`、`astrophoto/api/dispatch.py`、`astrophoto/workflow/node_definition.py`、`astrophoto/host/node_import.py`、`extension/siril/*` |

关键契约落地：

- 表结构与索引与 `sqlite-schema.md` 一致；写连接使用 `STRICT`、外键、`max_page_count=23000`、`page_size=4096`、`locking_mode=EXCLUSIVE` 后再启用 WAL。
- 读取在保留窗口内过滤（`_visible_since`），物理清理按 60 秒周期与容量门槛执行；`logging.records_lost` 与 `log_meta` 计数同事务提交。
- 游标为 HMAC 签名，绑定 `runtime_id`、`log_store_id`、代次与首屏范围；宿主重启后旧游标返回 422 `INVALID_REQUEST`。
- 诊断线程持有 `runtime/locks/diagnostics.lock`（`thread_local=False`，保证关闭线程能释放）。
- 路由使用 `RouteSpec.instance_scope="runtime"`，不读取业务库、不校验实例头、不取业务租约；私有别名要求 `X-AstroPhoto-Agent: 1` + 匹配运行时 ID 且无浏览器来源头。
- 节点包装记录 `prompt_id`/执行 `node_id`/声明 `node_type`；「结果入库」通过声明的 `receipt_key` 识别单元素受理回执，缺失或无效记为 `unconfirmed` 并保留原 UI 结果。

## 测试与检查结果

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| 后端、节点、隔离集成 | `uv run pytest tests/backend tests/nodes tests/integration -m "not host"` | 1127 passed, 58 skipped |
| MCP | `uv run pytest -c mcp/pyproject.toml mcp/tests` | 384 passed |
| 打包与文档 | `uv run pytest tests/packaging` | 33 passed, 1 failed（`test_contents.py::test_public_sources_stay_independent_of_the_processing_bundle`，因 `frontend/src/i18n/check.ts` 的词表包含 “Siril”；该用例在本次改动前的 HEAD 同样失败） |
| Ruff | `uv run ruff check astrophoto extension nodes mcp/src mcp/tests scripts tests __init__.py` | All checks passed（`nodes` 目录不存在，命令提示与本改动无关） |
| 前端类型 | `pnpm -C frontend typecheck` | 通过 |
| 前端 lint | `pnpm -C frontend lint` | 通过 |
| 前端构建 | `pnpm -C frontend build` | 通过（`js/main.js` 1,378.21 kB，`js/assets/main.css` 54.89 kB） |
| API 清单 | `PYTHONPATH=".;mcp/src" uv run python scripts/api_inventory.py --output …` | 重新生成 `docs/api/inventory.json`：新增 `diagnostics` 4 条路由；`tests/packaging/test_api_inventory.py` 7 项通过 |

重写或新增的测试：

- `tests/backend/test_runlog.py`：事件与附件原子性、登记校验与丢失计数、主故障排序、节点范围、游标签名与篡改、旧目录阻断、未附加时的稳定 503、重复编号保留首次、Schema 版本拒绝、`records_lost`。
- `tests/integration/test_diagnostics.py`：搜索/详情投影、跨站与伪造 Agent 拒绝、前端上报去重/冲突/限频、导出原文开关与清单、未附加时的 503、业务回执短租约、时间窗校验、静默查询。
- `mcp/tests/runtime/logging/`：发射器形状、失败 sink 计数、独立装配不写文件、工具与传输事件共享 trace、未知工具拒绝、诊断工具只在宿主绑定时注册并可校验宿主投影。
- 更新：`tests/integration/test_runlog_quiet.py`、`test_status_api.py`、`test_storage_init.py`、`test_library_mcp.py`、`tests/backend/test_capability_errors.py`、`mcp/tests/protocol/discovery/test_disclosure.py`、`frontend/tests/*` 中依赖 `diagnostic_id` 的断言（字段已改为 `event_id`）。

## S1–S5 验收

可运行脚本：`.agents/features/active/feature/2026-12-09_统一SQLite日志与MCP诊断/acceptance.py`（`PYTHONPATH=. uv run python <脚本>`，使用临时数据根）。

### S1 统一写入、重启与保留 — 部分通过

| 检查 | 实际结果 |
| --- | --- |
| 多来源写入 + 附件 | 41 条事件与 1 份 `siril_output_tail` 同事务提交 |
| 重启后可读 | 同一文件重启后仍读到 41 条，附件正文 `exit 1\n` 可读 |
| 到期后不再返回 | 将 `RETENTION_MS` 临时降为 1 ms 后，按编号查询返回 `no_match`、0 条事件，搜索 0 条（只为本场景降常量，未等待 14 天） |
| 旧目录阻断 | `runtime/logs/host/` 存在时 `capabilities.diagnostics = {available: false, reason: legacy_files_present}` |
| 重置暂存 | `stage_reset` 移出 `diagnostics.sqlite3`，回滚恢复成功，提交后暂存目录被删除 |
| 容量与吞吐（缩放样本） | 10 秒写入 62,272 条（≈6,227 条/秒），主库 + 非空 WAL 峰值 35,253,040 B，页数 8,495/23,000，零队列丢失 |
| 附件级联删除 | 由 `tests/backend/test_runlog.py` 与 DDL 外键覆盖；未在容量清理路径单独计时 |

未完成：200 MB / 23,000 页的 180 MB 峰值样本、单事务改写绝大多数页的 WAL 峰值、慢盘与附件密集场景、产品重置端到端（HTTP 触发）的隔离运行。`release-verification.md` 的容量门槛因此仍未判定为通过。

### S2 结果入库提交前失败与提交后失败 — 部分通过

- 节点提交前拒绝、受理回执识别与 `unconfirmed` 分支已实现，单测覆盖事件形状与回执校验（`tests/backend/test_runlog.py`、`tests/nodes/test_node_definition.py`）。
- 任务来源持久化：`Operations.create` 在 `plan._origin` 原子保存 `initiator` 与 `trace_id/prompt_id/node_id/request_id/mcp_call_id` 等，后台与恢复用 `origin_context` 重建关联；`operation.transition/attempt` 记录终态与计数。
- 未执行：真实工作流中「提交前失败 → 用 prompt_id 回查」与「受理后复制失败 → 用 operation_id 回查」的端到端运行；后台早于节点返回的关联顺序；直接导入来源持久化与部分失败可搜索。

### S3 错误覆盖和通知 — 部分通过

- 共享证据构造已接入节点、HTTP 分发、存储任务、Siril 与 MCP；节点和 HTTP 错误信封带 `event_id`；生命周期回执把 `diagnostic_id` 换为实际接收的 `event_id`。
- 设置页导出按钮已移除，改为一句话说明；节点与任务详情改为按选择器查询 + 导出。
- 前端新增 `reportFrontendError`（组件、网络、成功响应解码）与本地去重限频；服务端按 `kind` 固定映射生成 `frontend.error` 主事件，并做 4 KiB、202/409/429/503 校验。
- 未执行：真实宿主下逐个节点的即时通知、意外内部异常注入、前端词条缺失、诊断库故障时通知是否仍出现、真实断网与组件崩溃。

### S4 诊断权限、脱敏与证据缺口 — 通过（隔离环境）

| 检查 | 实际结果 |
| --- | --- |
| 同源通过 | `test_search_and_detail_expose_one_safe_projection` |
| 缺来源头 / 跨站 / 伪造 Agent | 三条请求均 403 + 标准错误信封 + `request_id` |
| 私有路由拒绝 | `tests/integration/test_mcp_runtime.py`，403 且不回运行时身份 |
| 业务库未开但诊断可读 | runtime 作用域路由不读取业务库；`test_queries_report_unavailable_when_the_store_is_not_attached` 覆盖未附加时的 503 |
| 503 与无匹配 | 未附加 → 503 `DIAGNOSTICS_UNAVAILABLE`；无记录 → 200 `no_match`/`unverifiable` |
| 游标重启失效 | 重启后使用旧游标返回 `INVALID_REQUEST` |
| ZIP 内容与 25 MiB 上限 | 清单/事件/任务/附件条目与原文开关覆盖；大小上限由代码预算与 `DIAGNOSTICS_TOO_LARGE` 处理，未构造 25 MiB 实体样本 |
| 默认脱敏 | 属性白名单与投影不含路径/文件名；断言无敏感键 |

### S5 Core 五个节点端到端诊断 — 部分通过

- 五个节点已接入统一记录：导入文件/导入文件夹记录 `source_kind`，汇集记录 `input_count` 与 `output_file_available`，提取记录 `selected_count` 与 `output_file_available`，结果入库记录 `catalog_kind` 与 `submission_state`（受理时另带 `operation_id`）。
- 共享解析与复制逻辑在掌握事实处填原因：`source_file_not_found`、`source_folder_missing`、`asset_not_found`、`source_open_failed`、`source_path_invalid`、`selection_empty/invalid/duplicate`、`selected_files_missing`（含 `missing_count`）、`source_changed`、`insufficient_disk_space`、`file_copy_failed`、`publish_outputs`、`operation_cancelled`。
- 顺带修正两个既有失败用例：结果入库允许目录连接 `subframe_collection`，并拒绝种类与路径不匹配；导入路径与数据根重叠时仍返回 `SOURCE_NOT_AUTHORIZED`。
- 未执行：真实宿主逐节点运行与按编号回查、MCP 端到端发现同一故障、写日志失败时原节点/任务通知仍出现。

## 未覆盖范围

1. 真实 ComfyUI 0.46.0 宿主：节点执行身份（子图、列表映射、并发）、即时通知、界面预览与用户确认。宿主保持停止，等待授权。
2. 容量：180 MB 峰值、WAL 非空且未 TRUNCATE 的观察、慢盘与附件密集吞吐、checkpoint 阻塞注入。
3. 产品重置的端到端（HTTP + 真实文件）与「诊断清理失败但业务已重建」的回执路径。
4. Siril 专项：`run_script` 回执冻结、正式结果与预览关联、真实原文附件验收。当前只切换了事件与附件入口。
5. 前端真实界面验收：对话框交互、窄布局、语言切换、通知去重；组件测试未新增。
6. 既有失败（本次改动前的 HEAD 同样失败）：`tests/packaging/test_contents.py::test_public_sources_stay_independent_of_the_processing_bundle`、`tests/packaging/test_document_navigation.py` 中指向 `reference/` 的 vendor 文档链接。
