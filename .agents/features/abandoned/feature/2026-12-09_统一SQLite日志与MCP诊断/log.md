# 统一 SQLite 日志与 MCP 诊断

## 当前状态

- 活动。首版业务实现、调用方切换、接口文档与隔离验收已完成，见 [实施报告](report-01-implementation.md)。真实宿主、容量峰值、界面预览与 Siril 专项验收待用户授权。
- 实施交接入口见 [Pi 实施指南](guide_prompt.md)。
- 完整业务适配示例和首轮真实节点验收使用 Core 五个公用节点。Siril 的 CLI、正式输出、预览和原文附件另按其接口成熟度接入和验收。
- 已确认旧开发日志由开发者一次性清理，产品重置同时清除诊断历史，设置页移除导出按钮，诊断导出从节点和任务详情进入。
- 项目从 [诊断模块](../../../../../docs/modules/diagnostics.md) 和 [HTTP 契约](../../../../../docs/api/http/contracts.md#诊断) 进入首版设计；接口文档已同步为已实现契约，并重新生成 `docs/api/inventory.json`（新增 `diagnostics` 4 条路由）。真实宿主、容量与运行时验证待执行。

## 当前需求

- R1：所有来源共用一个 SQLite 日志库、写入口和清理策略。主文件、索引、附件、WAL 与诊断暂存的合计上限 500 MB。最长保留 14 天，容量不足时可以缩短，优先清理到期记录，再按发生时间删除最旧项并级联附件。两项限制是 `astrophoto/system/log_store.py` 后端固定常量，界面不显示或配置。
- R2：记录重要操作、关键阶段和错误。前端只上报自身故障；后端保留已知错误码、失败阶段与可安全记录的原因。工作流、节点、任务、MCP 和 Siril 的编号按观测所得关联。节点提交成功与后台任务最终成功分别判定；成功高频轮询静默。
- R3：节点和任务面板即时显示失败，提供复制排查信息和 ZIP 导出。ZIP 包含整个关联运行及任务、错误前 10 分钟至点击导出时的全部已记录上下文（错误后最多 5 分钟），标明明确关联与仅时间接近。默认包含已存的外部工具原文，界面提示文件名和路径风险。不人为限制 ZIP 大小和事件数量；记录缺口与实际失败。设置页无查询或导出入口。
- R4：MCP 提供独立诊断工具组。支持按时间、来源或错误码搜索近期失败，也支持按编号查询完整详情。MCP 经宿主公开接口获取结果，返回有界摘要和缺失证据说明。
- R5：新版本启用统一运行链路，Core 五个节点作为完整适配和验证示例。首版直接切换 Schema、事件和输入字段。旧日志由开发者一次性清理，产品重置时清除诊断历史；首版执行新契约。旧 Agent/Pi 联调形式和旧日志方案均已放弃，文档与附件保留作历史。
- R6：所有接入点的错误必须说明操作、失败阶段、实际现象和可用编号，已确认原因和可执行恢复动作进入详情，证据不足时写明缺项。首轮覆盖宿主、存储、HTTP/MCP、前端共享错误处理和本地异常、诊断接口及 Core 五节点，清理 AstroPhoto 自有界面的 `errors.unknown` 和同义兜底。Siril 专属命令、发布、预览及原文证据按接入计划独立验收。

## 方案与决策

- 宿主启动时接收事件并有界缓冲，验证已登记根后由诊断线程打开 `runtime/logs/diagnostics.sqlite3`。业务开库结果和诊断库可用性独立；任务回执仍是业务状态与恢复依据。
- 复用节点执行包装、HTTP 分发、任务状态更新、MCP 中间件和 Siril 执行入口；只在有业务上下文的位置补原因与阶段。按实际编号和明确关系查询，避免将时间相近的事件视为同一次操作。区分未匹配、保留窗口造成的证据不可核实、关联缺失和读取不可用。
- 正式切换前移除已确认的旧运行日志目录。产品重置以同卷暂存及重置日志保障回滚，完成后新诊断库生成新编号。用户从节点或任务错误详情导出，Agent 用独立的诊断搜索和详情工具。
- 已放弃的旧日志方案见 [旧日志轮转与保留](../../../abandoned/bugfix/2026-12-04_日志多进程同根轮转与总量保留/log.md)、[旧轮询降噪](../../../abandoned/refactor/2026-12-06_高频只读轮询不写日志/log.md)、[旧诊断导出](../../../abandoned/feature/2026-12-06_诊断导出默认脱敏与原始输出确认/log.md)。
- 已放弃的联调记录见 [真实 Agent 联调可观测](../../../abandoned/research/2026-11-25_真实Agent联调可观测/log.md)、[Pi Agent 联调](../../../abandoned/research/2026-12-08_PiAgent联调/log.md)、[Pi 自然语言素材导入](../../../abandoned/feature/2026-12-05_Pi自然语言素材导入/log.md)。新版的诊断工具验收独立进行。

### 1. 文件结构、函数契约与错误处理

以下路径与签名是实施设计。沿用当前 Python 3.12、Pydantic、SQLite 和宿主入口。诊断数据库由 `astrophoto/system/` 自己管理，业务数据库与任务回执仍由存储层管理。新增文件按职责拆分，函数签名只列直接调用的入口。

| 路径 | 变化与职责 | 函数签名及职责 |
| --- | --- | --- |
| `astrophoto/system/log_events.py` | 定义不可变事件、关联上下文、事件登记、编号格式与允许的附件。 | `build_event(name: EventName, correlation: Correlation, fields: EventFields, event_id: UUID \| None = None) -> LogEvent` 构造编号、时间与允许字段。 |
| `astrophoto/system/runlog.py` | 改造。保留业务生产者的模块入口，接管有限队列、启动缓冲、批写、丢失统计和关闭。移除 JSONL 轮转、扫描及分离的原始输出目录。 | `record(name: EventName, phase: Phase, *, …) -> str \| None` 返回接收的事件编号，编号不代表已提交。 `context(writer: RunLog, correlation: Correlation) -> AbstractContextManager[None]` 绑定当前调用。 `RunLog.attach(root: Path) -> None` 将已验证根交给诊断工作线程。`detach() -> None` 关闭当前根并等待诊断连接释放。`close() -> None` 有界排空及关闭；所有内部处置失败由日志系统计数。 |
| `astrophoto/system/log_store.py` | 新增。由诊断工作线程持有 SQLite 连接，包办建表、批事务、容量限制、索引查询和清理。 | `LogStore.open(root: Path) -> LogStore` 打开并核对 Schema 和现有占用。`append_batch(events: Sequence[LogEvent]) -> BatchResult` 原子提交事件及附件。`prune(now_ms: int) -> RetentionResult` 执行过期与容量清理。`search(filters: SearchFilters) -> SearchPage`、`get(selector: DiagnosticSelector, cursor: str \| None) -> EvidencePage` 读取有限结果；关闭由所有者调用。 |
| `astrophoto/system/diagnostics.py`、`astrophoto/system/schemas.py`、`astrophoto/system/routes.py`、`astrophoto/system/status.py` | 安全证据、任务回执、诊断可用性、ZIP 合同、浏览器上报和 HTTP 分发。 | `search(runtime: Runtime, filters: SearchFilters) -> SearchPage`、`get(runtime: Runtime, selector: DiagnosticSelector, cursor: str \| None = None) -> DiagnosticDetail`、`report(runtime: Runtime, report: FrontendErrorReport) -> FrontendReportReceipt`、`build(runtime: Runtime, request: DiagnosticsExportRequest) -> tuple[bytes, str]`。typed 包装绑定 Runtime，任务投影读取使用短业务租约。 |
| `astrophoto/host/bootstrap.py`、`astrophoto/host/extension.py`、`astrophoto/storage/lifecycle.py`、`astrophoto/storage/data_root.py`、`astrophoto/storage/runtime.py`、`astrophoto/storage/reset.py` | 复用宿主启动、目录验证、业务开库与产品重置流程。 | `on_diagnostics_root(validated_root: Path) -> None` 独立提交诊断 attach；重置协调负责停接收、排空、关闭和记录恢复线索，见存储契约。云端与其他目录均不参与。 |
| `astrophoto/api/dispatch.py`、`astrophoto/api/contract.py`、`astrophoto/api/security.py`、`astrophoto/api/routes.py`、`astrophoto/api/errors.py` | typed 授权、私有运行时标记与业务/运行时作用域；使用同一错误信封携带可用 `event_id`。 | `observe(runtime, spec: RouteSpec, dispatch)` 保留入口结果与 `quiet`。授权与实例核验顺序见运行契约；`storage_error_response` 接收已生成的可选原因编号。 |
| `astrophoto/workflow/results.py`、`astrophoto/workflow/node_definition.py`、`astrophoto/host/node_diagnostics.py`、`astrophoto/host/node_import.py`、`astrophoto/assets/imports/service.py`、`astrophoto/storage/operations.py` | 宿主执行身份、节点提交回执、持久任务来源与恢复。 | `read_execution_identity(node) -> ExecutionIdentity`、现有节点 `execute` 及任务创建/状态转换入口。任务创建原子保存 `OperationOrigin`，回执提交后才记录受理或确定终态。 |
| `extension/siril/processing.py`、`extension/siril/previews.py`、`extension/siril/cli.py` | Siril 的 CLI、正式输出与预览证据分别使用对应编号。 | `run_script(..., command: SirilCommand, ...) -> SirilScriptResult` 为后续适配契约，接入时替换分散原文入口与旧日志写点。 |
| `mcp/src/astrophoto_mcp/runtime/runlog.py`、`mcp/src/astrophoto_mcp/server.py`、`astrophoto/host/mcp_runtime.py` | 宿主注入统一事件回调，MCP 只持有工具及 HTTP 上下文。 | `create_server(..., event_sink: McpEventSink \| None = None) -> FastMCP` 接收类型化回调；`ToolRunLog.on_call_tool(...)` 按已验证的因果关系记录工具结果。 |
| `mcp/src/astrophoto_mcp/api/diagnostics.py`、`mcp/src/astrophoto_mcp/api/http.py`、`mcp/src/astrophoto_mcp/api/errors.py`、`mcp/src/astrophoto_mcp/tools/diagnostics.py`、`mcp/src/astrophoto_mcp/discovery.py` | 复用有运行时绑定的公开 HTTP 契约、分类发现与错误信封。 | `register_diagnostics(server: FastMCP, api: DiagnosticsAPI) -> None`；`search(filters: DiagnosticsSearchInput) -> DiagnosticsSearchResult` 与 `get(selector: DiagnosticSelector, cursor: str \| None) -> DiagnosticsGetResult` 均校验宿主响应。 |
| `frontend/src/api/diagnostics.ts`、`frontend/src/features/diagnostics/`、`frontend/src/features/nodes/errors/`、`frontend/src/features/tasks/taskState.ts`、`frontend/src/features/sidebar/CompatibilitySection.tsx` | 从节点和任务查询证据与导出；移除设置页旧导出按钮。 | `getDiagnostics(selector: DiagnosticSelector, signal?: AbortSignal): Promise<DiagnosticDetail>` 与已有节点、任务和导出入口。节点使用执行编号，任务使用 `operation_id`，关闭详情时取消查询。 |
| `frontend/src/main.ts`、`frontend/src/api/client.ts`、`frontend/src/api/diagnostics.ts` | 记录扩展自己能归属的界面异常、网络失败或协议解析失败。 | `reportFrontendError(report: FrontendErrorReport): void` 接受枚举化故障，短时间去重并限频，尽力异步发送。上报自身失败直接结束。 |
| `astrophoto/core/error_catalog.py`、前端公共与 Siril 对应的中英文词条 | 统一登记适用错误码、HTTP 状态、严重性和可见性。 | 复用 `spec_for(code)`、`StorageError` 与前端 `errors.<CODE>`。仅增加确实需要的诊断错误码及映射，已有业务错误继续使用登记值。 |

| 触发 | 业务与用户反馈 | 诊断结果 |
| --- | --- | --- |
| 节点抛出已有业务错误，如 `INVALID_SOURCES` 或 `SOURCE_UNREADABLE` | 保留 `AstroPhoto/<CODE>: <短摘要>` 包装和 ComfyUI `execution_error` 流程。节点摘要写出操作、失败阶段和实际现象，任务 ID 仅在确实创建后可用。 | 保存节点失败阶段、安全原因和 `prompt_id`。意外异常保留异常链用于定位，在对外边界提供安全的异常类型、实际阶段及已知编号。无结果回执时说明缺少回执。 |
| 节点已提交，后台复制失败 | 节点仍显示受理，任务面板依据回执显示 `FILE_COPY_FAILED` 等原有错误。 | 保存操作的终态与持久化来源，允许分别按 `prompt_id` 和 `operation_id` 查到关联。 |
| HTTP 或 MCP 调用失败 | 错误信封保留 `{error: {code, message, details?, event_id?}, request_id}`；MCP 沿用工具错误格式。 | 责任边界记录主因，其他层通过已确认的编号引用。已收到上游失败但没有编号时仅记录可核实的上游观测。 |
| Siril 非零退出、超时、取消 | 保留原有 `SIRIL_RUN_FAILED`、`SIRIL_RUN_TIMEOUT` 或现行取消语义。 | 记录 `siril_run_id`、退出码、阶段与受控附件。无法取得附件时标记缺失。 |
| 本地前端异常或断连 | 界面立即显示所属操作、安全原因和可用编号。 | 宿主按固定映射接受独立组件、网络及成功响应解码故障。前端断连时可能暂时无持久记录。 |
| 排队满、磁盘写满、权限异常、重置期间查询 | 业务通知和回执继续。诊断请求可能返回 `DIAGNOSTICS_UNAVAILABLE`（503）及安全原因。 | 有界的丢失计数、状态与限频控制台证据；恢复后汇总入库。 |

**表结构与证据。** 完整 SQLite DDL、字段验证、附件、索引、丢失元数据和查询投影见 [SQLite 诊断数据结构](sqlite-schema.md)。任务部分成功可作为主故障搜索，系统损失计数的 partial 只作证据。

### 2. HTTP、前端与 MCP 接口

HTTP 前缀 `/astrophoto/v1`，JSON 请求使用严格 Schema。所有诊断请求走授权分发，身份核验与业务实例作用域见 [HTTP/MCP 运行契约](runtime-contract.md#httpmcp-身份和诊断结果)。搜索与详情允许同源浏览器及内置 MCP 运行时，导出与前端上报由同源浏览器调用。业务库未开仍可查询已打开的诊断库。

| 接口 | 请求 Schema | 返回与错误 |
| --- | --- | --- |
| `POST /diagnostics/search` | `{since?, until?, source?, error_code?, limit?, cursor?}`。末尾默认当前 UTC，起点默认末尾前 30 分钟，最多 14 天。`limit` 默认 20，范围 1–50。 | `200 {items, next_cursor?, evidence_notes, request_id}`。条目为 `SearchItem`，只包含主故障，稳定倒序，零条正常返回。 |
| `POST /diagnostics/get` | `{kind, id, node_id?, occurred_at?, cursor?}`。`kind` 及关联集合见[选择器契约](runtime-contract.md#选择器和分页)。 | `200 {status, selector, summary?, events, operation?, evidence_notes, next_cursor?, request_id}`。详情支持续页，查询不可用返回 503。 |
| `POST /diagnostics/frontend-errors` | `{event_id, kind, area, request_id?, occurred_at?, http_status?}`，限制 4 KiB，按[前端上报契约](runtime-contract.md#前端上报)验证。 | `202 {status, event_id, request_id}`。冲突返回 409，超限返回 `429 DIAGNOSTICS_REPORT_RATE_LIMITED`，暂不可接收返回 503。 |
| `POST /diagnostics/export` | `{selector?, since?, until?, include_raw_output?, raw_acknowledged?}`。默认最近 30 分钟，最多 1 天。 | `200 application/zip`，最多 25 MiB，响应以[ZIP 契约](runtime-contract.md#zip-导出)的清单及安全投影完整返回。无记录 404、超限 413、不可用 503、打包失败 500。 |

查询字段由[统一数据库投影](sqlite-schema.md#查询投影)定义。搜索与详情共用[证据提示表](runtime-contract.md#证据提示)。游标和首屏快照按[选择器和分页](runtime-contract.md#选择器和分页)处理，限制值集中在[首版运行参数](release-verification.md#首版运行参数)。

`GET /status` 在 `capabilities.diagnostics` 发布读可用性与安全原因。业务健康与阈值设置各沿原有责任。

| MCP 工具 | 输入与输出 | Agent 操作 |
| --- | --- | --- |
| `diagnostics_search(since?, until?, source?, error_code?, limit=20, cursor?) -> DiagnosticsSearchResult` | 与搜索契约一致；结果返回安全摘要、`event_id`、关联编号、后续游标和证据说明。声明在 `diagnostics` 分类，由 `list_category_tools` 发现。 | 没有编号时先搜索近期错误；拿结果的 `event_id` 查详情。 |
| `diagnostics_get(kind, id, node_id?, occurred_at?, cursor?) -> DiagnosticsGetResult` | 与详情契约一致；保留 `request_id`、查询状态和缺失理由。宿主或权限错误映射为现有工具错误格式。 | 有工作流编号时用 `kind="prompt_id"`；有存储任务编号时用 `kind="operation_id"`。需要下一页时使用返回的游标。 |

**调用示例。** 用户在结果入库节点看到来源错误，节点立即收到 ComfyUI 错误事件。点详情后浏览器发送 `{kind: "prompt_id", id: "<运行编号>", node_id: "<执行节点编号>"}`。如果错误发生在任务受理前，结果包含节点失败阶段和已知原因，只有捕获到明确的提交前失败阶段才说明本次未创建任务，其他情况标示回执缺失。如果已受理、复制失败，同一详情带任务编号与任务终态。MCP 可从该编号查证，或从近期错误搜索进入同一查询。

### 3. 实施注意点与验收边界

1. **宿主编号、事件和错误。** [运行与接口契约](runtime-contract.md) 定义宿主上下文、内部提交回执、全部当前事件到新枚举的迁移、直接导入与部分失败、前端缺词条及 MCP 身份和 Trace 传播。
2. **物理上限与读取。** [存储、切换与验证](release-verification.md) 定义 SQLite 最低能力、单连接和主库/WAL 上界、拒绝继续写入的条件、短查询、离线 ZIP 打包和丢失去重。
3. **切换与分工。** 按[存储与分阶段验证](release-verification.md#实施顺序同步文件和验证)接入生产者后统一发布。Core 五节点为首轮真实宿主验证，Siril 专属接入与验收保留独立记录。

### 4. 完整适配实例：Core 五个公用节点

**共有入口。** 五个节点均由 `astrophoto/workflow/node_definition.py` 的 `NodeDefinition.load → DeclaredNode.execute` 执行。记录 `node.execute` 开始和终态，在现行源码把声明的 `node_id` 记为 `node_type`，从宿主取实际 `node_id` 与 `prompt_id`。`get_executing_context()` 为主入口，`io.Hidden.unique_id` 等为实测后可用的后备，缺失时明确缺口；具体真值和降级顺序见运行契约。节点 ID、端口与结果行为照现行声明。见 [Core 节点评估](../../../completed/research/2026-12-08_core节点整体优化评估/log.md)。

| 节点与执行入口 | 输入、结果与成功条件 | 阶段、实际错误与用户提示 |
| --- | --- | --- |
| **导入文件** `AstroPhotoFileSource`。 `file_source.py::_execute → resolve_file` | `ASTRO_FILE_SOURCE` 接受本地文件路径或已登记素材 ID，`IMAGE_PATH` 返回可读文件路径。验证能打开后记 `succeeded`。 | `resolve_source` 区分无效路径、素材查无记录与路径指向的文件不存在。`read_source` 保留 `SOURCE_UNREADABLE` 及可安全区分的文件类型或打开失败原因。示例「导入文件在读取来源时停止。已选文件存在，但无法打开读取。」 |
| **导入文件夹** `AstroPhotoFolderSource`。 `folder_source.py::_execute → resolve_folder` | `ASTRO_FOLDER_SOURCE` 解析目录路径，后端也可以从登记的集合 UUID 解析文件夹。目录通过检查后输出 `FOLDER_PATH`。空目录的路径输出仍成功。 | `resolve_source / SOURCE_NOT_FOUND / source_folder_missing` 用于确知目录不存在时。路径格式、集合未登记及路径非目录分别说明实际现象。示例「导入文件夹在检查来源时停止。所选路径没有可用的文件夹。」 |
| **汇集文件** `AstroPhotoAggregate`。 `aggregate.py::_execute → inputs.collect_files → _publish_collection → storage.aggregation.aggregate` | 接收多路 `IMAGE_PATH`、`FOLDER_PATH`。文件夹展开第一层，重复来源去重，同名不同文件保留并改名。完整汇集目录发布后输出 `FOLDER_PATH`。 | `expand_inputs` 无可复制文件用 `SOURCE_NOT_FOUND / no_input_files`。 `copy_files` 区分 `SOURCE_CHANGED`、`INSUFFICIENT_DISK_SPACE`、`FILE_COPY_FAILED`；发布失败单独标 `publish_outputs`。示例「汇集文件在复制时停止。其中一个来源在复制期间发生变化，本次汇集目录未发布。」 |
| **提取文件** `AstroPhotoExtractFiles`。 `extract_files.py::_execute → inputs.extract_files → _publish_collection` | 接收 `FOLDER_PATH` 和 `ASTRO_FILE_SELECTION`。校验选项后复制选中文件。始终输出提取目录；只选一项时同时输出 `IMAGE_PATH`，多选时文件端口保持宿主阻断语义，整次提取仍可成功。 | `validate_selection / INVALID_REQUEST` 说明未选择、列表重复或无效条目；已选文件消失时用 `resolve_selection / SOURCE_NOT_FOUND / selected_files_missing`，记录缺失数量。复制及发布复用汇集的阶段。示例「提取文件在核对选项时停止。所选文件中有 1 个已不在来源文件夹，请重新选择。」 |
| **结果入库** `AstroPhotoCollectResult`。 `collect_result.py::_execute → host.node_import.import_source → storage.imports.import_catalog` | 仅接受 `IMAGE_PATH` 与 `ASTRO_IMPORT_CATALOG`，只允许主帧或图像结果，可选项目。任务受理后用现有 `astrophoto_import_task` 回传 `operation_id`，节点记 `accepted`；后台提交完复制及登记回执后才记任务成功。 | `validate_source` 说明未连接文件或来源不可读；`validate_catalog / INVALID_REQUEST` 说明缺哪项登记字段或类型不受支持。创建任务事务持久化 `OperationOrigin`。后台复制失败用真实回执错误码和 `operation_id`，如「结果入库已受理，后台复制文件时失败。可在任务详情查看原因和编号。」 |

**Schema 和所有者。** `node.execute` 的 Core 属性仅登记 `source_kind`（本地文件、已登记素材、本地目录、集合）、`input_count`、`selected_count`、`missing_count`、`copied_count`、`output_file_available`、`catalog_kind` 和 `submission_state` 中实际已知且适用的项。数量取业务已有的选择、复制和回执结果，解析成功与发布成功分别记在所对应的阶段。共享来源、复制、发布逻辑在掌握事实的地方填原因码、安全参数与阶段；包装层记录节点终态。取消记录 `cancelled` 和实际阶段，临时目录仍由现行所有者清理。编号缺失时按实际证据报告；只有确认本次未创建任务时才标 `not_created`。

**通知与接口。** 五个节点的同步失败通过现有 `execution_error` 显示具体说明，点详情以 `prompt_id + node_id` 请求 `POST /astrophoto/v1/diagnostics/get`。结果入库的异步失败走任务回执与现有任务面板，点详情传 `operation_id`。首次失败向用户显示时不依赖诊断库。MCP 用 `diagnostics_search` 按时间、来源和错误码找主故障，再以 `event_id`、`prompt_id` 或 `operation_id` 调 `diagnostics_get`，读到与前端同一条证据。资料预览失败按独立 HTTP 请求编号回查，只有真实持有预览编号时才附 `preview_id`；单独的预览失败不改写节点执行结果。

**端到端示例。** 导入文件夹连接提取文件，提取单张图再连接结果入库。已选图在提取前移走时，提取节点记录 `selected_files_missing`，下游入库任务尚未创建。恢复来源后运行第二次，提取发布成功，入库节点记录已受理。若此后任务复制失败，操作者从任务面板用 `operation_id` 查复制失败；Agent 用同一次工作流的 `prompt_id` 也能查到该任务。两次运行与同时间的其他失败按真实编号分开，普通日志与详情均不包含实际路径、文件名、选项原始 JSON 或素材内容。

## 验收场景

### S1：统一写入、重启与保留（关联 R1、R5）

- 在隔离数据根构造多来源、过期事件、附件和接近页上限的主库。按[真实文件容量验收](release-verification.md#实施顺序同步文件和验证)在非空 WAL 提交后、TRUNCATE 前测峰值。验证重启、空闲清理、附件级联、诊断异常时业务反馈独立、开发旧目录未清时拒绝启用，以及产品重置回滚和成功清除历史。
- 当前验证：隔离环境部分通过。`acceptance.py` 验证 41 条多来源事件与 1 份附件同事务写入、重启后可读、降 `RETENTION_MS` 后到期记录不再返回、旧目录存在时 `legacy_files_present`、重置暂存移动/回滚恢复/提交删除。缩放容量样本 10 秒 62,272 条（≈6,227 条/秒），主库 + 非空 WAL 峰值 35,253,040 B，页数 8,495/23,000，零队列丢失。此前 200 MB 预算下的峰值已测；现 500 MB 预算下的 458855840 B 峰值结果见关键变化。慢盘与常规写入附件密集场景、HTTP 触发的产品重置端到端仍未完成。

### S2：结果入库提交前失败和提交后失败（关联 R2、R3、R4、R5）

- 分别制造来源检查失败与后台复制失败。前者由工作流编号定位到原因并给出未创建任务的证据，后者保留节点提交成功并通过编号定位后台任务的失败。两种错误都应能从 MCP 最近错误搜索发现，再按编号获取同一详情。 节点按 prompt/node 回查，后台按 operation_id 回查；同时验证后台早于节点返回时的关联、直接导入来源持久化与部分失败可搜索。
- 当前验证：部分通过。节点包装按 prompt/执行节点记录，结果入库识别 `astrophoto_import_task` 受理回执并在缺失时记 `unconfirmed`；`Operations.create` 在 `plan._origin` 原子保存 initiator 与 trace/prompt/node/request/MCP 编号，后台与恢复用 `origin_context` 重建。未在真实工作流执行提交前/提交后两种失败，后台早于节点返回、直接导入来源与部分失败搜索待验。

### S3：错误覆盖和通知（关联 R2、R3、R5、R6）

- 触发开库、HTTP/MCP、Core 五节点、普通任务和直接导入、诊断读写、前端组件/断连/成功响应解码故障。验证错误即刻出现，共用 formatter 清掉通用兜底，高频成功轮询静默，前端只为独立故障上报。设置页没有日志查询和导出，节点/任务详情提供现有样式的导出操作。Siril 专属 CLI、预览、发布及原文附件待专项验收。
- 注入意外内部异常、响应缺少回执和前端词条缺失。逐一检查节点、任务、HTTP、MCP 及诊断输出包含具体操作、阶段、安全证据和可用编号。验证结果未确认的情形说明证据缺口，且未泄露原始异常文本、路径或凭据。
- 当前验证：部分通过。节点/HTTP/任务/Siril/MCP 共用 `FailureEvidence`（阶段、原因、白名单属性），HTTP 错误信封附 `event_id`，生命周期回执以实际接收的事件号替代独立生成的 `diagnostic_id`。设置页导出入口已移除，节点与任务详情改为选择器查询 + 导出。前端新增组件/断连/成功响应解码三类上报与本地去重限频。静默成功查询由 `tests/integration/test_runlog_quiet.py` 与诊断集成用例覆盖。真实宿主即时通知、意外异常注入、词条缺失与真实断网未执行。

### S4：诊断权限、脱敏和证据缺口（关联 R3、R4）

- 从节点、任务和内置 MCP 查询已关联与缺失的编号。覆盖同源通过、缺来源头/跨站/伪造 Agent 被拒绝、私有路由拒绝、业务库未开但诊断已可读、503 与无匹配、游标重启失效、ZIP 内容及 25 MiB 上限。默认输出只有安全投影；原文授权先用附件样本验证，Siril 真实输出随专项验收。
- 当前验证：隔离环境通过。`tests/integration/test_diagnostics.py` 覆盖同源通过、缺来源头/跨站/伪造 Agent 403、未附加诊断的 503、无匹配 200、前端上报 202/409/429、导出原文开关与清单投影、默认投影不含敏感键；`acceptance.py` 验证重启后旧游标 `INVALID_REQUEST`。私有路由拒绝由 `tests/integration/test_mcp_runtime.py` 覆盖。25 MiB 实体样本未构造，上限由代码预算与错误码处理。

### S5：Core 五个节点端到端诊断（关联 R1、R2、R3、R4、R6）

- 导入文件覆盖可读文件、素材 ID、来源丢失或不可读。导入文件夹覆盖有效空目录、集合与不存在目录。汇集覆盖第一层混合输入、同名文件、来源变化、取消与发布失败。提取覆盖单选、多选、无效选择、已选文件移除，并核对两种输出。结果入库按 S2 验证提交前失败及提交后失败，并检查两类可选入库类型。
- 用 `tests/nodes/test_registration.py`、`tests/backend/test_aggregation.py`、`tests/backend/test_node_import.py`、`tests/integration/test_node_components.py` 作为闭环入口。真实宿主逐节点核对简短错误与按编号详情，MCP 验证同一故障只搜索到一次且能回查，写日志失败时核对原节点或任务通知仍出现。
- 当前验证：业务实现与单元/集成层通过。五节点记录 `source_kind`、`input_count`、`selected_count`、`output_file_available`、`catalog_kind`、`submission_state`，共享解析与复制逻辑填写原因码与阶段；顺带修正导入目录接入与数据根重叠授权两个既有失败用例。真实宿主逐节点运行、按编号回查与「写日志失败时通知仍出现」未执行。

## 影响文件

- 2026-12-09｜新增｜.agents/features/active/feature/2026-12-09_统一SQLite日志与MCP诊断/guide_prompt.md｜记录首版实施顺序、授权边界、验收与交付要求。
- 2026-12-09｜新增｜.agents/features/active/feature/2026-12-09_统一SQLite日志与MCP诊断/sqlite-schema.md、.agents/features/active/feature/2026-12-09_统一SQLite日志与MCP诊断/runtime-contract.md、.agents/features/active/feature/2026-12-09_统一SQLite日志与MCP诊断/release-verification.md｜记录数据结构、事件迁移、接口及容量与切换约束。
- 2026-12-09｜修改｜.agents/features/active/feature/2026-12-09_统一SQLite日志与MCP诊断/log.md、.agents/features/active/feature/2026-12-09_统一SQLite日志与MCP诊断/sqlite-schema.md、.agents/features/active/feature/2026-12-09_统一SQLite日志与MCP诊断/runtime-contract.md、.agents/features/active/feature/2026-12-09_统一SQLite日志与MCP诊断/release-verification.md｜按两份审查修正数据完整性、生命周期、接口、安全与验收契约。生产文件与测试的计划清单见[实施顺序](release-verification.md#实施顺序同步文件和验证)。

- 2026-12-09｜新增｜.agents/features/active/feature/2026-12-09_统一SQLite日志与MCP诊断/log.md｜新版需求、设计与验收记录。
- 2026-12-09｜修改｜.agents/features/active/feature/2026-12-09_统一SQLite日志与MCP诊断/log.md｜补充文件与函数契约、错误行为、HTTP/MCP 接口及实施注意点。
- 2026-12-09｜修改｜.agents/features/active/feature/2026-12-09_统一SQLite日志与MCP诊断/log.md｜细化三张表、字段约束、索引、事件样例与业务回执关联。
- 2026-12-09｜修改｜AGENTS.md、docs/development.md、docs/modules/diagnostics.md、.agents/features/active/feature/2026-12-09_统一SQLite日志与MCP诊断/log.md｜加入可诊断错误的项目规则，替换通用兜底设计并补充 R6 及验收。
- 2026-12-09｜修改｜.agents/features/active/feature/2026-12-09_统一SQLite日志与MCP诊断/log.md｜补充 Core 五个节点的适配与端到端验收。
- 2026-12-09｜移动｜.agents/features/paused/bugfix/2026-12-04_日志多进程同根轮转与总量保留/ → .agents/features/abandoned/bugfix/2026-12-04_日志多进程同根轮转与总量保留/｜保留原日志和附件，更新归档状态与承接依据。
- 2026-12-09｜移动｜.agents/features/paused/refactor/2026-12-06_高频只读轮询不写日志/ → .agents/features/abandoned/refactor/2026-12-06_高频只读轮询不写日志/｜保留原日志和附件，更新归档状态与承接依据。
- 2026-12-09｜移动｜.agents/features/paused/feature/2026-12-06_诊断导出默认脱敏与原始输出确认/ → .agents/features/abandoned/feature/2026-12-06_诊断导出默认脱敏与原始输出确认/｜保留原日志和附件，更新归档状态与承接依据。
- 2026-12-09｜移动｜.agents/features/paused/research/2026-11-25_真实Agent联调可观测/ → .agents/features/abandoned/research/2026-11-25_真实Agent联调可观测/｜保留原日志和附件，更新归档状态与承接依据。
- 2026-12-09｜移动｜.agents/features/paused/research/2026-12-08_PiAgent联调/ → .agents/features/abandoned/research/2026-12-08_PiAgent联调/｜保留原日志和附件，更新归档状态与承接依据。
- 2026-12-09｜移动｜.agents/features/paused/feature/2026-12-05_Pi自然语言素材导入/ → .agents/features/abandoned/feature/2026-12-05_Pi自然语言素材导入/｜保留原日志和附件，更新归档状态与承接依据。
- 2026-12-09｜修改｜.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05-build-agent.md｜更新旧 Agent 联调证据与清单中各现存场景的可查路径。
- 2026-12-09｜修改｜.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05.md｜更新旧 Agent 联调回执路径。
- 2026-12-09｜修改｜.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-06-references.md｜更新附件索引路径。
- 2026-12-09｜修改｜.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-07-inventory.md｜更新证据目录路径。
- 2026-12-09｜修改｜docs/modules/diagnostics.md、docs/development.md、docs/architecture.md｜改为首版诊断入口与错误码登记，注明现行源码与实施状态。
- 2026-12-09｜修改｜docs/api/README.md、docs/api/http/contracts.md、docs/api/mcp/contracts.md｜补权限边界、可用性、错误信封、诊断路由及 MCP 工具，替换旧导出说明。
- 2026-12-09｜修改｜docs/modules/frontend.md、docs/modules/storage.md、docs/modules/mcp.md、docs/modules/siril.md｜同步首版入口、重置、内置运行边界及 Siril 验收范围。
- 2026-12-09｜新增｜astrophoto/system/log_events.py、astrophoto/system/log_store.py｜事件登记与 SQLite 诊断存储。
- 2026-12-09｜重写｜astrophoto/system/runlog.py、astrophoto/system/diagnostics.py、astrophoto/system/schemas.py、astrophoto/system/routes.py、astrophoto/api/dispatch.py｜有界队列与单写线程、查询投影与导出、运行时作用域路由与错误编号。
- 2026-12-09｜修改｜astrophoto/system/status.py、astrophoto/api/{contract,errors,routes,security}.py、astrophoto/core/{errors,error_catalog}.py、astrophoto/host/{bootstrap,extension,mcp_runtime}.py、astrophoto/storage/{lifecycle,operations,history,reset,schemas}.py、astrophoto/workflow/{node_definition,execution/inputs}.py、astrophoto/host/node_import.py、astrophoto/assets/imports/service.py、extension/siril/{processing,previews,_dependencies}.py｜能力发布、运行时作用域、证据与关联编号、重置暂存与生产者切换。
- 2026-12-09｜新增｜astrophoto/host/node_diagnostics.py｜宿主执行身份读取。
- 2026-12-09｜新增｜mcp/src/astrophoto_mcp/api/diagnostics.py、mcp/src/astrophoto_mcp/tools/diagnostics.py｜诊断工具客户端与注册。
- 2026-12-09｜重写｜mcp/src/astrophoto_mcp/runtime/runlog.py｜宿主事件回调替代 MCP 自有 JSONL。
- 2026-12-09｜修改｜mcp/src/astrophoto_mcp/{server,discovery}.py、mcp/src/astrophoto_mcp/api/{http,errors}.py｜事件注入、诊断分类与运行时只读请求、错误编号。
- 2026-12-09｜修改｜extension/core/nodes/{file_source,folder_source,aggregate,extract_files,collect_result}.py｜Core 五节点诊断属性与受理回执键。
- 2026-12-09｜重写｜frontend/src/api/diagnostics.ts、frontend/src/features/diagnostics/{DiagnosticsDialog.vue,open.ts}｜选择器查询、证据摘要与导出。
- 2026-12-09｜修改｜frontend/src/{main.ts,api/status.ts,shared/IssueNotice.ts}、frontend/src/features/{nodes/errors/*,tasks/*,sidebar/CompatibilitySection.tsx,storage/useStorageLifecycle.ts}、frontend/src/i18n/locales/{en,zh}/sidebar.json｜执行节点编号、详情查询、移除设置页导出、前端故障上报、`event_id` 与词条。
- 2026-12-09｜修改｜scripts/render_api_reference.py、docs/api/inventory.json、docs/modules/{diagnostics,frontend,storage}.md、docs/api/http/contracts.md、docs/api/mcp/contracts.md、docs/development.md、docs/architecture.md｜同步已实现契约、诊断分类与生成清单。
- 2026-12-09｜重写｜tests/backend/test_runlog.py、tests/integration/test_diagnostics.py、mcp/tests/runtime/logging/*｜统一 SQLite 与新接口的行为测试。
- 2026-12-09｜修改｜tests/backend/test_capability_errors.py、tests/integration/{test_runlog_quiet,test_status_api,test_storage_init,test_library_mcp}.py、mcp/tests/protocol/discovery/test_disclosure.py｜字段与日志入口切换后的断言。
- 2026-12-09｜新增｜.agents/features/active/feature/2026-12-09_统一SQLite日志与MCP诊断/{acceptance.py,report-01-implementation.md}｜隔离验收脚本与实施报告。

## 关键变化

- 2026-12-09：确认单一 SQLite、200 MB 与最长 14 天、后端固定、设置页无日志查询入口，以及 MCP 支持搜索和按编号查详情。
- 2026-12-09：用户要求建立新版 Feature，并放弃旧日志版本及关联的旧 Agent/Pi 联调形式。历史记录和附件保留，业务与验证待开始。
- 2026-12-09：检查文档导航，`tests/packaging/test_document_navigation.py` 四项通过；旧 Agent 联调证据目录的六个文件仍在。
- 2026-12-09：完成技术设计稿。核对当前宿主、HTTP、MCP、节点执行及任务关联入口，待审阅；本轮未执行实现或业务验收。
- 2026-12-09：细化 SQLite 表、字段及索引，补充事件登记、清理元数据、任务来源和实际记录示例。
- 2026-12-09：在 SQLite 3.53.1 内存库执行设计稿 DDL，验证事件编号去重、状态与 JSON 约束、节点查询索引及附件级联删除。文档导航检查 4 项通过。运行时写入、物理容量、真实宿主和业务验收未执行。
- 2026-12-09：用户要求每个错误充分描述。统一诊断 Feature 承接旧通用兜底清理，已登记到项目开发规则及验收场景，待实施。
- 2026-12-09：按用户要求，完整适配实例和 S5 改为导入文件、导入文件夹、汇集文件、提取文件、结果入库。
- 2026-12-09：按审查补充宿主执行编号、入库任务回执、事件映射、错误证据、SQLite 写入上限、导出及闭环计划。按用户确认，首版不兼容旧数据。
- 2026-12-09：以项目和宿主的 Python 环境验证修订后的 DDL 与真实文件 WAL 小型样例，均为 SQLite 3.53.1。验证进度事件可写、非法状态拒绝、业务 partial 可入库、独占连接不产生 SHM、TRUNCATE 清零 WAL、附件级联删除。文档导航检查 4 项通过。200 MB 峰值、真实宿主节点和业务验收尚未执行。
- 2026-12-09：复核发现历史记录把六个 Feature 的移动提前写成已完成。本轮已移动六个目录，移动前后核对 12 个文件，另核对保留的六份附件、四个历史报告和当前活动入口的路径。
- 2026-12-09：确认旧日志由开发者一次清理、产品重置清除诊断历史、设置页移除导出。从首版契约补齐重置恢复、浏览器与 MCP 授权、已确认的错误事件传递、ZIP 投影、游标、队列和吞吐门槛。保留空 WAL 写入门槛，启用前仍须完成 200 MB 峰值验收。
- 2026-12-09：SQLite 3.53.1 内存库验证修订后 DDL 的 34 个状态与编号场景、主故障投影和附件级联。文档导航检查 4 项通过。业务代码、真实宿主、实际容量峰值和全量测试未执行，现有 native 导出授权缺口待实施阶段修复。
- 2026-12-09：完成首版业务实现与调用方切换。新增事件登记与 SQLite 存储，重写宿主写入器、诊断服务与四条运行时作用域路由；内置 MCP 改为宿主事件回调并新增 `diagnostics_search`/`diagnostics_get`；Core 五节点与 Siril 生产者切到统一证据；前端改为选择器查询与导出并移除设置页入口。
- 2026-12-09：隔离验收完成。S4 通过；S1/S2/S3 部分通过（缩放容量 6,227 条/秒、峰值 35,253,040 B、零丢失；未执行 180 MB 峰值、HTTP 重置端到端与真实宿主注入）；S5 业务层通过、真实宿主未执行。后端/节点/集成 1,127 通过、MCP 384 通过、打包 33 通过 1 个既有失败、Ruff 与前端类型/lint/build 通过。
- 2026-12-09：修复实现期发现的两处缺陷：诊断文件锁须 `thread_local=False` 才能由关闭线程释放；保留时间必须在读取时生效，而不只依赖周期清理。
- 2026-12-09：按用户要求修复首轮审查的六项问题。诊断线程退避重试受阻写入并独占关闭与排空。队列拒收不返回事件号。续页固定首屏时间、序号和过期时间。ZIP 导出完整选定窗口，超限返回 413。浏览器仅从 AstroPhoto Vue 应用和业务请求边界上报组件、网络和响应解码故障。
- 2026-12-09：诊断后端和 HTTP 隔离回归 29 项通过，包含 checkpoint 失败注入、队列拒收、在途写入关闭、固定分页及导出。前端 API 浏览器回归 13 项通过。真实宿主、发布容量峰值和使用真实 SQLite 锁的 checkpoint 专项验收仍待执行。
- 2026-12-09：本轮后端、节点与非宿主集成全量运行 1,131 通过、58 跳过、1 排除，随后对最终后端版本复跑诊断和文档导航共 33 项通过。MCP 384 项通过。前端受影响的浏览器用例 46 项通过，全量 429 项通过、1 项失败（旧 ImportSettings 用例期望全部素材类型，HEAD 的结果收录表单只提供 Master Frame 与 Image Result）。打包 33 项通过、1 项失败（HEAD 已有的 `check.ts` 词表含 Siril）。Ruff、前端类型检查、lint 和监听构建通过。
- 2026-12-09：按独立复审修复五项问题。诊断排空、checkpoint 或文件锁不能确认时以 `DIAGNOSTICS_RESET_BLOCKED` 停止重置，保留待写事件。上报在诊断线程原子比较与入队。搜索续页复用省略的首屏时间。直传与已迁移的业务响应校验共用请求上报，保留 HTTP 状态及请求号。ZIP 清单标记已知关联任务缺失回执。
- 2026-12-09：诊断、重置、错误码词条和文档导航专项 64 通过、2 跳过。全量前端 429 通过、1 个已知 ImportSettings 断言失败，最后一次取消分支更新后相关浏览器用例 40 通过。Ruff、类型检查、lint 与前端监听构建通过。真实 ComfyUI 宿主与容量峰值验收未执行。
- 2026-12-09：用户确认结果收录节点的导入设置只提供 Master Frame 和 Image Result。已修正此前失败的 ImportSettings 断言，浏览器专项 2 项通过。
- 2026-12-09：归档检查：后端、节点及非宿主集成 1136 通过、58 跳过、1 排除；MCP 384 通过；前端浏览器 430 通过；打包 33 通过、1 失败（check.ts 词表含 Siril，既有失败）；Ruff、typecheck、lint 通过。180 MB 峰值、真实宿主节点和用户预览仍未完成，Feature 保持活动。
- 2026-12-09：用户决定暂不处理打包测试 test_public_sources_stay_independent_of_the_processing_bundle 因 frontend/src/i18n/check.ts 词表包含 Siril 而失败。该测试仍为失败，后续承接项待确定。
- 2026-12-09：按用户要求使用一次性临时脚本和临时数据根执行容量峰值验证。SQLite 3.53.1，742 个 120000 字节附件，主库 22020 / 23000 页；checkpoint 清空 WAL 后以单事务改写附件内容，提交后主库 90193920 B、WAL 90182712 B、合计 180376632 B，低于 200000000 B。前后附件行数均为 742，checkpoint 后 WAL 为 0 B，耗时 3.75 秒。该事务是为了覆盖物理峰值而构造的压力场景，不代表常规写批吞吐。脚本和临时数据已清理；其他容量、慢盘、真实阻塞及重置验收仍按原记录。

- 2026-12-09：用户将日志总上限从 200 MB 调整至 500 MB，最长保留 14 天不变。主库上限 59000 页，单事务空 WAL 最坏预算下主库与 WAL 合计至多 484744032 B。临时隔离实测 SQLite 3.53.1、56003 页、1888 份 120000 B 附件；单事务改写附件后主库 229388288 B、WAL 229467552 B、采样合计 458855840 B，低于 500000000 B；附件行数不变，checkpoint 后 WAL 为零。该测试为物理容量压力场景，不代表常规吞吐；慢盘、真实阻塞及重置端到端仍按既有记录。临时脚本和数据已删除。
- 2026-12-09：真实 8188 宿主以不存在的文件执行导入文件节点，界面与 MCP 按同一 prompt_id/node_id 查到 SOURCE_NOT_FOUND / source_file_not_found。用户指出不应实现诊断 ZIP 导出，移除方案与其他错误通知适配尚未完成；SOURCE_NOT_FOUND 当前仅实现复制排查信息的单场景预览。五节点、后台任务失败、诊断不可用及用户完整界面验收仍待执行，Feature 保持活动。

- 2026-12-09：用户最终确认保留并优化 ZIP 导出，替代此前移除导出的决定。节点和任务按编号收集完整关联链与全部已记录时间上下文（错误前 10 分钟至点击时，错误后最多 5 分钟）；默认包含原始外部工具输出并提示路径和文件名；无 ZIP 大小或事件数人为上限。服务器分片读取并使用临时 SQLite 和 ZIP 文件，清单标记关联、上下文和已知缺口。ZIP 原始输出可能含敏感信息，用户选择分享对象。已在隔离目录生成 53257111 B ZIP，验证 443 条事件、440 份原始附件、早于窗口的运行事件、上下文标记及去重。临时脚本和数据已删除。真实宿主界面、全部运行链故障注入、慢盘与用户预览仍待验收。

- 2026-12-09：ZIP 优化代码已实施，诊断、日志写入、接口清单、文档导航及错误码专项 45 通过；节点、任务及导出组件浏览器测试 33 通过；Ruff、前端类型与 lint、设计检查通过。旧 25 MiB 限制和原文确认测试按用户新决定替换。真实宿主、用户视觉验收及中断/慢盘恢复仍待验证。
- 2026-12-09：重启并核对工作区 8188 宿主及隔离数据根，存储 ready、诊断可用。以先前 SOURCE_NOT_FOUND 测试运行的 prompt_id/node_id 经真实 HTTP 导出，ZIP 有效，包含该失败和共 205 条事件，临时下载已清理。该验证不代表节点、任务界面或全部验收场景已获用户确认。
- 2026-12-09：一次性隔离脚本补测超过旧 2000 条门槛的单运行导出；2051 条事件全部写入 ZIP 且无重复，临时脚本及数据已清理。
- 2026-12-09：用户要求从节点错误详情移除“可复制排查信息并发送给 Agent”和“原始输出可能包含文件路径和文件名”两句提示；复制与导出按钮保留，任务导出界面的原文提示未改。节点错误组件测试 11 项通过，前端 typecheck、lint 通过，watch 构建已更新；真实宿主视觉待用户确认。

## 归档记录（2026-12-10）

- 归档日期与去向：2026-12-10，`active/feature/2026-12-09_统一SQLite日志与MCP诊断` → `abandoned/feature/2026-12-09_统一SQLite日志与MCP诊断`。归档前状态：活动；首版业务实现、调用方切换、接口文档与隔离验收已完成，真实宿主、容量峰值、界面预览与 Siril 专项验收待授权。。
- 目标与当前方向：用单一 SQLite 诊断库统一宿主、MCP 与浏览器日志并提供搜索、详情与 ZIP 导出。该存储方案已被用户改为 JSONL 会话日志，整体不适用于当前实现。
- 已完成与证据：首版实现、隔离验收与容量压测有完整记录，见本日志「关键变化」2026-12-09 各条、[report-01-implementation.md](report-01-implementation.md)、[release-verification.md](release-verification.md)、[runtime-contract.md](runtime-contract.md) 与 [sqlite-schema.md](sqlite-schema.md)。
- 未完成与已知问题：放弃时仍未完成：500 MB 之外的其他容量与慢盘场景、真实宿主节点与任务链、用户界面预览、Siril 专项接入。这些缺口随方案放弃而不再推进。
- 未执行验证：真实宿主、用户界面与剩余容量验收未执行；原文附件与压测脚本结果按记录保留，不再复测。
- 承接：由 `completed/refactor/2026-12-09_统一JSONL会话日志` 取代：`astrophoto/system/log_store.py` 与诊断 SQLite 已删除，`diagnostics_search`/`diagnostics_get` MCP 工具与诊断查询、ZIP HTTP 路由已移除。本目录附件作为历史设计保留，`docs/` 中的引用已改为归档路径并标为历史。
