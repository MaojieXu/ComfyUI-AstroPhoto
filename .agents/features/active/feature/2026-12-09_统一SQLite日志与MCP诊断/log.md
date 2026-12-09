# 统一 SQLite 日志与 MCP 诊断

## 当前状态

- 活动，产品范围已确认，技术设计待审阅。覆盖 AstroPhoto 宿主、节点、HTTP、存储任务、MCP、Siril 和前端自身故障。
- 新版记录已建立，旧方案已归档。技术设计已按现有生产入口核对，代码仍使用现有日志机制。业务测试和真实宿主验收未执行。
- 项目长期契约入口为 [诊断模块](../../../../../docs/modules/diagnostics.md) 与 [MCP 契约](../../../../../docs/api/mcp/contracts.md)，待实施时同步。

## 当前需求

- R1：所有来源共用一个 SQLite 日志库、一个宿主写入入口和一套清理策略。总占用上限 200 MB（含 SQLite 主文件、索引、附件与 WAL），最长保留 14 天。容量不足按发生时间从最旧事件清理，附件随事件清理。阈值仅在后端配置，界面不可见、不可修改，设置页无日志查询入口。
- R2：记录重要操作、关键阶段和错误。前端只上报自身故障；后端保留已知错误码、失败阶段与可安全记录的原因。工作流、节点、任务、MCP 和 Siril 的编号按观测所得关联。节点提交成功与后台任务最终成功分别判定；成功高频轮询静默。
- R3：节点和任务面板即时显示失败；用户点击错误详情时通过后端按编号查询 SQLite。日志写入或查询故障不阻断即时通知。普通查询和导出默认脱敏，Siril 原文仅在用户明确确认后导出。
- R4：MCP 提供独立诊断工具组。支持按时间、来源或错误码搜索近期失败，也支持按编号查询完整详情。MCP 经宿主公开接口获取结果，返回有界摘要和缺失证据说明。
- R5：新版一次覆盖完整运行链路，结果入库作为验收样例而非交付范围上限。放弃旧 Agent/Pi 联调形式及关联暂缓场景，旧方案与其证据仅保留作历史记录。

## 方案与决策

- 宿主在启动时接收事件并有界缓冲，确认数据根可写后打开 `runtime/logs/diagnostics.sqlite3`，后台分批写入。保存事件与可选诊断附件；记录丢失计数和必要控制台诊断。任务回执仍是状态和恢复依据。
- 复用节点执行包装、HTTP 分发、任务状态更新、MCP 中间件和 Siril 执行入口；只在有业务上下文的位置补原因与阶段。按实际编号和明确关系查询，避免将时间相近的事件视为同一次操作。关联缺失、过期和读取不可用应区分。
- 设置页无入口。节点和任务保留就地错误详情；新增 MCP 搜索与详情工具。切换后新事件由 SQLite 统一保存，旧 JSONL 多写入器与旧轮转方案不延续。
- 历史依据：[旧日志轮转与保留](../../../paused/bugfix/2026-12-04_日志多进程同根轮转与总量保留/log.md)、[旧轮询降噪](../../../paused/refactor/2026-12-06_高频只读轮询不写日志/log.md)、[旧诊断导出](../../../paused/feature/2026-12-06_诊断导出默认脱敏与原始输出确认/log.md)。
- 已放弃的联调记录：[真实 Agent 联调可观测](../../../paused/research/2026-11-25_真实Agent联调可观测/log.md)、[Pi Agent 联调](../../../paused/research/2026-12-08_PiAgent联调/log.md)、[Pi 自然语言素材导入](../../../paused/feature/2026-12-05_Pi自然语言素材导入/log.md)。新版的诊断工具验收独立进行。

### 1. 文件结构、函数契约与错误处理

以下路径与签名是实施设计。沿用当前 Python 3.12、Pydantic、SQLite 和宿主入口。诊断数据库由 `astrophoto/system/` 自己管理，业务数据库与任务回执仍由存储层管理。新增文件按职责拆分，函数签名只列直接调用的入口。

| 路径 | 变化与职责 | 函数签名及职责 |
| --- | --- | --- |
| `astrophoto/system/log_events.py` | 新增。定义内部不可变事件、关联上下文、安全字段和可选附件。来源与事件名使用登记值。 | `build_event(name: EventName, correlation: Correlation, fields: EventFields) -> LogEvent` 生成编号、时间和白名单结构。受信边界验证过的数据直接构造；未知字段由开发检查发现。 |
| `astrophoto/system/runlog.py` | 改造。保留业务生产者的模块入口，接管有限队列、启动缓冲、批写、丢失统计和关闭。移除 JSONL 轮转、扫描及分离的原始输出目录。 | `record(name: EventName, phase: Phase, *, …) -> str \| None` 返回接收的事件编号，编号不代表已提交。 `context(writer: RunLog, correlation: Correlation) -> AbstractContextManager[None]` 绑定当前调用。 `RunLog.attach(root: Path) -> None` 将已验证根交给诊断工作线程。`detach() -> None` 关闭当前根并等待诊断连接释放。`close() -> None` 有界排空及关闭；所有内部处置失败由日志系统计数。 |
| `astrophoto/system/log_store.py` | 新增。由诊断工作线程持有 SQLite 连接，包办建表、批事务、容量限制、索引查询和清理。 | `LogStore.open(root: Path) -> LogStore` 打开并核对 Schema 和现有占用。`append_batch(events: Sequence[LogEvent]) -> BatchResult` 原子提交事件及附件。`prune(now_ms: int) -> RetentionResult` 执行过期与容量清理。`search(filters: SearchFilters) -> SearchPage`、`get(selector: DiagnosticSelector, cursor: str \| None) -> EvidencePage` 读取有限结果；关闭由所有者调用。 |
| `astrophoto/system/diagnostics.py`、`schemas.py`、`routes.py` | 替换 JSONL 查询。服务组装证据、任务回执及缺失状态；Schemas 声明各入口；Routes 使用统一分发与错误封装。 | `search(runtime: Runtime, filters: SearchFilters) -> SearchPage`、`get(runtime: Runtime, selector: DiagnosticSelector, cursor: str \| None = None) -> DiagnosticDetail`、`build(runtime: Runtime, request: DiagnosticsExportRequest) -> tuple[bytes, str]`。前两项共用查询和脱敏，最后一项只在浏览器确认后读取相关原始附件并打包。 |
| `astrophoto/host/bootstrap.py`、`extension.py`、`astrophoto/storage/lifecycle.py` | 复用宿主装配、开库成功、关闭和产品重置入口。在宿主开始接收事件；仅在确认数据根后 attach。 | 沿用 `bootstrap(... ) -> Runtime`、`storage_ready(storage: AstroPhotoRuntime) -> None` 及生命周期回调。重置移动目录前等待诊断连接释放；成功或恢复后按实际生效的根重新 attach。 |
| `astrophoto/api/dispatch.py`、`api/security.py`、`api/routes.py` | 复用 HTTP 观察、权限与正式扩展 API 路由；应用请求编号、受信 Trace、错误码、模板路由和耗时。 | 沿用 `observe(runtime, spec: RouteSpec, dispatch)`。只记录入口结果，保留 `RouteSpec.quiet` 行为；为 JSON 诊断查询明确浏览器和内置 MCP 权限，导出和前端上报采用浏览器权限。 |
| `astrophoto/workflow/results.py`、`node_definition.py`、`astrophoto/host/node_import.py`、`astrophoto/assets/imports/service.py`、`astrophoto/storage/operations.py` | 由执行包装取得真实编号；创建任务时原子持久化来源；任务运行及恢复时重建上下文。 | 沿用 `begin_prompt(prompt_id: str) -> None`、`end_prompt(prompt_id: str) -> None`、节点 `execute` 与任务现有提交、状态转换入口；在现有任务计划的内部字段保存允许的 `OperationOrigin`，回执提交后记录 `accepted` 或最终状态。 |
| `extension/siril/processing.py`、`previews.py`、`cli.py` | 在处理和预览入口记录命令阶段、退出状态、超时或取消。CLI 仍负责执行及进程回收。 | 在现有处理、预览入口使用 `record(..., siril_run_id=..., attachment=...)` 或 `record(..., preview_id=...)`。失败的关键事件和有界输出在同一批入库；移除 `store_diagnostic` 的独立文件写入。 |
| `mcp/src/astrophoto_mcp/runtime/runlog.py`、`server.py`、`astrophoto/host/mcp_runtime.py` | 内置 MCP 同进程装配。移除 MCP 的落盘逻辑与数据根依赖，保留工具及 HTTP 调用上下文。 | `create_server(..., event_sink: McpEventSink \| None = None) -> FastMCP` 接收宿主注入的类型化回调。 `ToolRunLog.on_call_tool(...)` 记录工具结果和关联编号。MCP 包不依赖宿主内部模块；诊断读取仍走 HTTP。 |
| `mcp/src/astrophoto_mcp/api/diagnostics.py`、`tools/diagnostics.py`、`server.py` | 新增正式 API 客户端与独立工具组，利用现有分类发现和本机实例检查。 | `register_diagnostics(server: FastMCP, api: DiagnosticsAPI) -> None` 注册工具。客户端 `search(filters: DiagnosticsSearchInput) -> DiagnosticsSearchResult`、`get(selector: DiagnosticSelector, cursor: str \| None) -> DiagnosticsGetResult` 为异步方法，校验公开响应。 |
| `frontend/src/api/diagnostics.ts`、`features/diagnostics/`、`features/nodes/errors/`、`features/tasks/taskState.ts`（后三项位于 `frontend/src/`） | 复用节点/任务入口及现有导出对话框。手动点详情时查询并展示证据、缺失或查询失败。 | `getDiagnostics(selector: DiagnosticSelector, signal?: AbortSignal): Promise<DiagnosticDetail>`、现有导出函数和节点/任务打开函数。节点传原始执行编号和任务运行编号，任务传 `operation_id`；查询随关闭/切换取消，使用已有本地化错误词条。 |
| `frontend/src/main.ts`、`frontend/src/api/client.ts`、`frontend/src/api/diagnostics.ts` | 记录扩展自己能归属的界面异常、网络失败或协议解析失败。 | `reportFrontendError(report: FrontendErrorReport): void` 接受枚举化故障，短时间去重并限频，尽力异步发送。上报自身失败直接结束。 |
| `astrophoto/core/error_catalog.py`、前端公共与 Siril 对应的中英文词条 | 统一登记适用错误码、HTTP 状态、严重性和可见性。 | 复用 `spec_for(code)`、`StorageError` 与前端 `errors.<CODE>`。仅增加确实需要的诊断错误码及映射，已有业务错误继续使用登记值。 |

| 触发 | 业务与用户反馈 | 诊断结果 |
| --- | --- | --- |
| 节点抛出已有业务错误，如 `INVALID_SOURCES` 或 `SOURCE_UNREADABLE` | 保留 `AstroPhoto/<CODE>: <短摘要>` 包装和 ComfyUI `execution_error` 流程。节点以现有错误详情入口显示，任务 ID 仅在确实创建后可用。 | 保存节点失败阶段、安全原因和 `prompt_id`。未知异常保留原始异常传播行为，诊断使用已登记的通用错误码和安全摘要。 |
| 节点已提交，后台复制失败 | 节点仍显示受理，任务面板依据回执显示 `FILE_COPY_FAILED` 等原有错误。 | 保存操作的终态与持久化来源，允许分别按 `prompt_id` 和 `operation_id` 查到关联。 |
| HTTP 或 MCP 调用失败 | HTTP 继续返回 `{error: {code, message, details?}, request_id}`，MCP 校验失败仍用 FastMCP 的工具错误。 | 保留模板路由、工具名、稳定码及已获得的请求编号。HTTP 与 MCP 各记调用结果，借真实关联指向原因，避免生成两条主故障。 |
| Siril 非零退出、超时、取消 | 保留原有 `SIRIL_RUN_FAILED`、`SIRIL_RUN_TIMEOUT` 或现行取消语义。 | 记录 `siril_run_id`、退出码、阶段与受控附件。无法取得附件时标记缺失。 |
| 本地前端异常或断连 | 界面立即按现有通知或错误状态提示。成功后端错误响应已经有来源和编号，由原通知逻辑消费。 | 组件异常、传输失败、响应解码失败使用约定的前端分类。断连时可能只有本地通知，详情应如实反映。 |
| 排队满、磁盘写满、权限异常、重置期间查询 | 业务原有通知与回执照常。详情暂不可用返回拟新增的 `DIAGNOSTICS_UNAVAILABLE`（503）；权限复用 403，输入 422，导出过大 413。 | 内存丢失计数及限频控制台警告；恢复后汇总入库。禁止在存储异常处理里递归调用写入路径。 |

#### SQLite 数据结构

拟定首版使用三张表，`PRAGMA user_version=1`。`log_events` 保存事件，`log_attachments` 保存事件附带的原文，`log_meta` 保存一个有界的维护状态行。诊断写连接启用外键，Schema 在确认数据根后由诊断线程事务化初始化。遇到不支持的版本或损坏，查询标记不可用；保留文件供排查，业务继续运行。

```sql
PRAGMA foreign_keys = ON;
BEGIN;

CREATE TABLE log_events (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id TEXT NOT NULL UNIQUE CHECK (length(event_id) = 36),
    occurred_at_ms INTEGER NOT NULL CHECK (occurred_at_ms >= 0),
    ingested_at_ms INTEGER NOT NULL CHECK (ingested_at_ms >= 0),
    runtime_id TEXT NOT NULL CHECK (length(runtime_id) = 36),
    source TEXT NOT NULL CHECK (source IN (
        'host', 'host.lifecycle', 'host.api', 'host.storage', 'host.node',
        'host.siril', 'host.preview', 'mcp.server', 'mcp.tool', 'mcp.http',
        'frontend', 'diagnostics'
    )),
    event_name TEXT NOT NULL CHECK (length(event_name) BETWEEN 1 AND 96),
    level TEXT NOT NULL CHECK (level IN ('INFO', 'WARNING', 'ERROR')),
    phase TEXT NOT NULL CHECK (phase IN ('started', 'progress', 'finished', 'observed')),
    outcome TEXT CHECK (outcome IN (
        'accepted', 'succeeded', 'failed', 'denied', 'rejected', 'cancelled', 'partial', 'unknown'
    )),
    stage TEXT CHECK (length(stage) BETWEEN 1 AND 64),
    duration_ms INTEGER CHECK (duration_ms >= 0 AND phase = 'finished'),
    initiator TEXT NOT NULL CHECK (initiator IN ('user', 'agent', 'system', 'unknown')),
    user_visible INTEGER NOT NULL DEFAULT 0 CHECK (user_visible IN (0, 1)),
    failure_role TEXT CHECK (failure_role IN ('primary', 'propagated')),
    error_code TEXT CHECK (length(error_code) BETWEEN 1 AND 64),
    reason_code TEXT CHECK (length(reason_code) BETWEEN 1 AND 64),
    trace_id TEXT CHECK (length(trace_id) = 32),
    span_id TEXT CHECK (length(span_id) = 16),
    parent_span_id TEXT CHECK (length(parent_span_id) = 16),
    prompt_id TEXT CHECK (length(prompt_id) BETWEEN 1 AND 128),
    node_id TEXT CHECK (length(node_id) BETWEEN 1 AND 128),
    node_type TEXT CHECK (length(node_type) BETWEEN 1 AND 128),
    operation_id TEXT CHECK (length(operation_id) = 36),
    request_id TEXT CHECK (length(request_id) = 36),
    mcp_call_id TEXT CHECK (length(mcp_call_id) = 36),
    preview_id TEXT CHECK (length(preview_id) = 36),
    siril_run_id TEXT CHECK (length(siril_run_id) IN (32, 36)),
    cause_event_id TEXT CHECK (length(cause_event_id) = 36 AND cause_event_id <> event_id),
    attrs_json TEXT NOT NULL DEFAULT '{}' CHECK (
        length(CAST(attrs_json AS BLOB)) <= 2048
        AND CASE WHEN json_valid(attrs_json) THEN json_type(attrs_json) = 'object' ELSE 0 END
    ),
    CHECK ((phase IN ('finished', 'observed')) = (outcome IS NOT NULL)),
    CHECK (failure_role IS NULL OR (outcome IS NOT NULL AND outcome IN ('failed', 'denied', 'rejected'))),
    CHECK (failure_role IS NOT 'propagated' OR cause_event_id IS NOT NULL),
    CHECK (span_id IS NULL OR trace_id IS NOT NULL),
    CHECK (parent_span_id IS NULL OR (span_id IS NOT NULL AND parent_span_id <> span_id))
) STRICT;

CREATE TABLE log_attachments (
    attachment_id INTEGER PRIMARY KEY,
    event_seq INTEGER NOT NULL UNIQUE REFERENCES log_events(seq) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind = 'siril_output_tail'),
    payload BLOB NOT NULL CHECK (length(payload) BETWEEN 1 AND 131072),
    was_truncated INTEGER NOT NULL CHECK (was_truncated IN (0, 1))
) STRICT;

CREATE TABLE log_meta (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    log_store_id TEXT NOT NULL UNIQUE CHECK (length(log_store_id) = 36),
    last_pruned_at_ms INTEGER CHECK (last_pruned_at_ms >= 0),
    time_cutoff_ms INTEGER CHECK (time_cutoff_ms >= 0),
    capacity_cutoff_ms INTEGER CHECK (capacity_cutoff_ms >= 0),
    capacity_cutoff_seq INTEGER CHECK (capacity_cutoff_seq > 0),
    lost_queue_full INTEGER NOT NULL DEFAULT 0 CHECK (lost_queue_full >= 0),
    lost_write_failure INTEGER NOT NULL DEFAULT 0 CHECK (lost_write_failure >= 0),
    lost_shutdown INTEGER NOT NULL DEFAULT 0 CHECK (lost_shutdown >= 0),
    CHECK ((capacity_cutoff_ms IS NULL) = (capacity_cutoff_seq IS NULL))
) STRICT;

CREATE INDEX ix_logs_time ON log_events(occurred_at_ms, seq);
CREATE INDEX ix_logs_failures ON log_events(occurred_at_ms DESC, seq DESC) WHERE failure_role = 'primary';
CREATE INDEX ix_logs_failure_source ON log_events(source, occurred_at_ms DESC, seq DESC) WHERE failure_role = 'primary';
CREATE INDEX ix_logs_failure_code ON log_events(error_code, occurred_at_ms DESC, seq DESC) WHERE failure_role = 'primary';
CREATE INDEX ix_logs_prompt ON log_events(prompt_id, occurred_at_ms, seq) WHERE prompt_id IS NOT NULL;
CREATE INDEX ix_logs_prompt_node ON log_events(prompt_id, node_id, occurred_at_ms, seq) WHERE prompt_id IS NOT NULL AND node_id IS NOT NULL;
CREATE INDEX ix_logs_trace ON log_events(trace_id, occurred_at_ms, seq) WHERE trace_id IS NOT NULL;
CREATE INDEX ix_logs_operation ON log_events(operation_id, occurred_at_ms, seq) WHERE operation_id IS NOT NULL;
CREATE INDEX ix_logs_request ON log_events(request_id, occurred_at_ms, seq) WHERE request_id IS NOT NULL;
CREATE INDEX ix_logs_mcp_call ON log_events(mcp_call_id, occurred_at_ms, seq) WHERE mcp_call_id IS NOT NULL;
CREATE INDEX ix_logs_preview ON log_events(preview_id, occurred_at_ms, seq) WHERE preview_id IS NOT NULL;
CREATE INDEX ix_logs_siril_run ON log_events(siril_run_id, occurred_at_ms, seq) WHERE siril_run_id IS NOT NULL;
CREATE INDEX ix_logs_cause ON log_events(cause_event_id, occurred_at_ms, seq) WHERE cause_event_id IS NOT NULL;

PRAGMA user_version = 1;
COMMIT;
```

| 结构 | 生成及更新约定 | 读取约定 |
| --- | --- | --- |
| `log_events` — 编号与时间 | 入口生成 UUID `event_id`，同一事件重试复用编号。诊断线程为首次提交填 `ingested_at_ms` 并分配 `seq`，`occurred_at_ms` 是产生事件时的 UTC 毫秒。宿主每次启动产生新的 `runtime_id`。保存后仅执行保留删除。 | `event_id` 为复制给用户或 Agent 的编号，`seq` 只供排序、分页和内部关联。同一毫秒的事件依 `seq` 排序。时间保留使用发生时间，写入延迟可由发生时间与入库时间解释。 |
| `log_events` — 状态与错误 | `started/progress` 的结果为 NULL。`observed` 用于没有配对起点的已知事件，如浏览器本地故障。结束时填写实际结果，耗时以单调钟换算为整数毫秒。失败的责任边界标 `primary`，上层已知同一原因时标 `propagated` 并保留 `cause_event_id`。错误码来自现行目录，`reason_code` 和 `stage` 从事件登记表选取。 | `accepted` 是本次提交的结果，后台是否完成由任务回执和后续事件确定。`user_visible` 表示该事件对应用户可见反馈，设置为 0 的安全投影仍可供诊断查询。近期搜索只纳入主故障，详情可看到传播结果。 |
| `log_events` — 执行关联 | 平常可选字段为 NULL。Trace、Span、父 Span 为小写十六进制，标准编号为小写 UUID；执行节点 ID 按宿主字符串原样保存。Siril 已有 32 位和规范 UUID 两种入口，保留其原始格式。仅接收通过各生产入口验证的编号；同一 Trace 下才解释父 Span。 | 只在命中选择器或明确关联时扩展详情。追踪具体节点用 `prompt_id + node_id`，访问任务用 `operation_id`。原因事件允许先提交或被清理，因果编号保留为非外键，找不到时报告证据缺口。 |
| `log_attachments` | 单条 Siril 执行事件至多关联一份 UTF-8 输出尾部（128 KiB）。`was_truncated` 表示保存前发生裁切，按完整 UTF-8 边界截取。编号由 SQLite 分配，事件及附件同事务提交。 | 清理事件时外键级联。普通详情、搜索和 MCP 投影省略附件内容；原文走已确认的 ZIP 导出。附件缺失或截断用安全提示描述。 |
| `log_meta` | 首次开库插入 `singleton=1` 并生成 `log_store_id`。清理删除和对应水位同事务更新。容量水位保存实际移除的最旧前缀的末尾 `(occurred_at_ms, seq)`。批写恢复后累计丢失计数，同事务生成 `logging.records_lost` 汇总事件。 | 库实例编号绑定游标；重启保留，数据根重建更换。丢失计数表示已知全库损失，无法证明某个编号丢失。崩溃前尚未刷新到库的内存计数可能丢失。 |

**事件登记与属性。** 在 `log_events.py` 以事件名登记生产者、允许的阶段和有类型的属性。常用条目如下。字符串为登记值，整数用有界非负数，Siril `exit_code` 允许负数；无值省略该属性。各事件属性总长度按 UTF-8 字节数限制为 2 KiB。

| `event_name` | 生产者 / 阶段 | `attrs_json` 白名单 |
| --- | --- | --- |
| `host.startup`、`host.shutdown`、`storage.open`、`storage.reset` | 宿主生命周期 / 初始化、打开、重置与关闭 | `step`（生命周期登记值） |
| `http.request` | 统一 HTTP 分发 / 授权、执行、响应用 `stage` | `method`、`route`（模板）、`http_status`、`threshold_ms` |
| `node.execute` | 节点执行包装 / 输入校验、提交、执行 | `submission_state`（`not_created`、`accepted`、`unknown`），只在有可靠证据时写已知状态 |
| `operation.queued`、`operation.transition` | 存储任务 / 排队、执行、复制、登记、恢复 | `operation_kind`、`operation_phase`（回执枚举）、`attempt`、`item_count` |
| `preview.job`、`siril.run` | 预览与 Siril / 输入检查、子进程、输出验证 | `command`（登记操作）、`exit_code`、`timeout_ms` |
| `mcp.tool`、`mcp.http`、`mcp.server` | MCP 工具、宿主请求与内置监听 | `tool_name`（登记工具）、`method`、`route`（模板）、`http_status` |
| `frontend.error` | 前端故障上报 / `observed` | `kind`、`area`（前端上报的枚举） |
| `logging.records_lost` | 诊断写入 / `observed`、`partial` | `queue_full`、`write_failure`、`shutdown`（本次汇总增量） |

**事务和保留。** 入库使用 `ON CONFLICT(event_id) DO NOTHING`，仅当事件首次插入时插入附件。重复 ID 保留首次提交内容；不会对较早事件追加新附件。按 `(occurred_at_ms, seq)` 决定容量清理顺序。同一批删除同时更新清理元数据；随容量清理的历史前缀以下，迟到的旧事件按已清理范围处置，避免重新占用。仅靠水位或客户端提供时间无法证明任意编号曾经存在；只有实际关联或可信回执的时间证据才可解释已知旧范围。

**业务回执和查询投影。** 任务计划中新增内部 `_origin` 对象，字段为 `initiator` 和当时明确存在的 `trace_id, parent_span_id, prompt_id, node_id, node_type, request_id, mcp_call_id`。创建任务与保存该对象同事务，执行/恢复时从该对象与任务自身 `operation_id` 重建上下文。公开查询结果省去 SQLite 主键与原文，只投影事件编号、时间、来源、严重性、阶段、结果、登记的错误及原因、可公开的关联编号和属性；任务部分独立投影真实回执。证据提示以 `{code, event_id?, id_kind?, id?}` 表达，省略未取得的字段。游标由服务端生成，含库实例、查询指纹、首屏序号上界和末项 `(occurred_at_ms, seq)`，校验后用于继续同一查询。

**结果入库示例。** 下表只展开相关列。P1、P2 和 O1 代表真实编号，B 表示另一条执行链。提交前拒绝与另一次后台失败可分别查到。

| 事件 | `prompt_id / operation_id` | 结果及查询含义 |
| --- | --- | --- |
| 节点来源校验失败 | P1 / NULL | `finished / failed`，`INVALID_SOURCES`，`stage=validate_source`，`submission_state=not_created`。P1 的详情只展示此链路。 |
| 节点提交成功 | P2 / O1 | `finished / accepted`，没有业务错误。P2 的详情可追到任务 O1。 |
| 后台复制失败 | P2 / O1 | `finished / failed`，`FILE_COPY_FAILED`，`stage=copy`，回执状态为失败。按 P2 或 O1 可查到同一条失败。 |
| 另一节点同时报错 | B / NULL | 进入近期搜索，可以按自己的编号回查。时间相近不改变 P1、P2 或 O1 的结果。 |

### 2. HTTP、前端与 MCP 接口

HTTP 路径前缀为 `/astrophoto/v1`。JSON 请求使用严格 Pydantic Schema，驳回额外字段并按现有约定附 `X-Request-ID`、`Cache-Control: no-store`。搜索/详情共用生产查询，现有同源浏览器可调用，内置 MCP 走现有授权的实例路由与实例身份验证。浏览器上报与 ZIP 导出沿用仅本机同源浏览器边界。公网绑定、代理转发、跨域与未通过实例核验的 Agent 请求均不提供诊断。

| 接口 | 请求 Schema | 返回与错误 |
| --- | --- | --- |
| `POST /diagnostics/search` | `since?`、`until?`（有时区的 RFC 3339）；`source?`（登记值）；`error_code?`（登记错误码）；`limit?`（默认 20，1–50）；`cursor?`。默认最近 30 分钟，查询区间最多 14 天。仅找失败/拒绝的主故障，过滤字段之间取交集。 | `200 {items, next_cursor?, evidence_notes, request_id}`。条目含 `event_id, occurred_at_ms, source, event_name, error_code?, stage?, ids`，默认按 `occurred_at_ms DESC, seq DESC`。零项正常返回空列表。 |
| `POST /diagnostics/get` | `{kind, id, node_id?, occurred_at?, cursor?}`。`kind=event_id, trace_id, prompt_id, operation_id, request_id, mcp_call_id, preview_id, siril_run_id` 之一；按各编号来源验证格式，`node_id` 仅用于 `prompt_id`，不将 ComfyUI 执行 ID 强制解析为 UUID。`occurred_at` 仅作解释缺失证据的时间提示。 | `200 {status, selector, summary?, events, operation?, evidence_notes, next_cursor?, request_id}`。`status` 为 `found`、`partial`、`no_match` 或 `expired`。最多 50 条安全事件/页，按时间和序号稳定正序。详情支持通过游标读完受保留的相关记录；服务不可用用 503。 |
| `POST /diagnostics/frontend-errors` | `{event_id, kind, area, request_id?, occurred_at?}`。`kind` 仅 `component_error, network_error, response_decode_error`；`area` 仅登记的功能区域；编号需合法，只允许 4 KiB JSON。时间无效或偏差大时用宿主收到时间。 | `202` 表示接收上报，复用 `event_id` 去重。服务器按浏览器会话/来源限频，超限返回拟新增的 `DIAGNOSTICS_REPORT_RATE_LIMITED`（429），队列无法接收 503。发送端停止，不做无限重试或向用户弹出二次错误。 |
| `POST /diagnostics/export` | 沿用 `include_raw_output` 和 `raw_acknowledged`。就地入口新增同一类型化 `selector`；保留已公开的导出过滤字段，并拒绝和 `selector` 混用。时间默认最近 30 分钟或沿用已有任务窗口，最大 1 天。 | `200 application/zip`，最多 25 MiB。只有两个原文开关都为真才读取相关附件；默认导出按同一投影脱敏。沿用 `DIAGNOSTICS_NOT_FOUND`、`DIAGNOSTICS_TOO_LARGE` 与 `DIAGNOSTICS_EXPORT_FAILED`。 |

`summary` 保存可核实的错误码、阶段、安全原因和相关编号。`operation` 来自真实任务回执，含 `operation_id, kind, phase, error_code?` 等允许字段。缺失提示采用稳定枚举，例如 `retention_cutoff`、`missing_link`、`records_dropped`、`receipt_unavailable`；仅在有相应证据时返回。分页游标与归一化查询和数据根实例绑定，固定首屏已写入序号上界；每次仍过滤过期记录。两种 JSON 查询按序列化大小裁切，单页拟设 128 KiB，裁切处提供续页游标。

**筛选和编号约束。** 搜索和详情请求上限拟为 8 KiB，游标和不透明标识均限制长度，游标由服务端验证绑定条件与实例。`event_id`、`operation_id` 和 `request_id` 复用规范 UUID，`trace_id` 沿用 32 位小写十六进制。`mcp_call_id`、`preview_id`、`siril_run_id` 匹配各生产者的已登记格式。`prompt_id` 和 `node_id` 作为长度受限、禁止控制字符的宿主标识处理。仅依据可信宿主记录或回执确认 `expired`，客户端时间提示可用于描述查询范围。

| MCP 工具 | 输入与输出 | Agent 操作 |
| --- | --- | --- |
| `diagnostics_search(since?, until?, source?, error_code?, limit=20, cursor?) -> DiagnosticsSearchResult` | 与搜索契约一致；结果返回安全摘要、`event_id`、关联编号、后续游标和证据说明。声明在 `diagnostics` 分类，由 `list_category_tools` 发现。 | 没有编号时先搜索近期错误；拿结果的 `event_id` 查详情。 |
| `diagnostics_get(kind, id, node_id?, occurred_at?, cursor?) -> DiagnosticsGetResult` | 与详情契约一致；保留 `request_id`、查询状态和缺失理由。宿主或权限错误映射为现有工具错误格式。 | 有工作流编号时用 `kind="prompt_id"`；有存储任务编号时用 `kind="operation_id"`。需要下一页时使用返回的游标。 |

**调用示例。** 用户在结果入库节点看到来源错误，节点立即收到 ComfyUI 错误事件。点详情后浏览器发送 `{kind: "prompt_id", id: "<运行编号>", node_id: "<执行节点编号>"}`。如果错误发生在任务受理前，结果包含节点失败阶段和已知原因，只有捕获到明确的提交前失败阶段才说明本次未创建任务，其他情况标示回执缺失。如果已受理、复制失败，同一详情带任务编号与任务终态。MCP 可从该编号查证，或从近期错误搜索进入同一查询。

### 3. 实施注意点与验收边界

1. **物理上限。** 技术方案按十进制 `200_000_000` 字节计算，累计数据库主文件（含索引与原始附件）、WAL、SHM 和该库产生的临时持久文件。给各项分预算，主库用页上限，单批事务按最大可能改写页数为 WAL 留足空间。写入前在无长读者时完成 checkpoint，监测真实文件大小；余量不足先清理最旧事件并复用或回收页，仍无法保证时拒绝该批并计数。不得仅用行数、`DELETE`、`journal_size_limit` 或提交后检查证明硬上限；闭环测量写入峰值。
2. **时间清理。** 以事件发生时间计算 `14 × 24` 小时，开库时、定时及容量压力下清理。读取同样应用保留时间截止线，避免低流量时读出过期记录。先删过期，再按 `occurred_at_ms, seq` 删最旧事件；附件外键同事务移除。查询在根未验证、重置或关闭阶段返回明确状态。
3. **线程、批写与恢复。** 拟定启动和正常写入共享最多 1,024 条且 8 MiB 的队列，批量最多 64 条，未达批量约 250 ms 刷新；原文每事件最多 128 KiB，普通属性 2 KiB。队列满优先丢普通事件，并为重要失败保留容量。写入、保留和短读由诊断线程协调，超时/中断及时释放读取；调用者在业务热路径只做非阻塞入队。失败批有界重试并复用事件编号，重试耗尽计数。任务来源和回执用业务事务提交，SQLite 日志无需和业务数据库跨库事务。
4. **关联准确性。** 先验证目标宿主公共提示词生命周期与 V3 隐藏字段 `io.Hidden.unique_id` 在普通图、子图、列表映射与并发执行的语义。确实需要宿主内部能力时只放宿主适配器并记录版本覆盖，无法获取的编号保持空。任务可能在节点返回前启动，因此创建事务必须先保存 `OperationOrigin`。只沿已知编号、Span/因果关系和任务来源取证，时间窗口只作过滤；不能用画布当前 ID 或节点类型代替宿主执行 ID。
5. **权限与内容。** 记录稳定事件码、必要 ID、枚举化阶段和白名单属性。禁止请求/响应正文、工作流 JSON、完整路径、任意异常文本、凭据或中间素材进入普通日志。原文仅保存现有授权策略允许的有界尾部，留在数据库的附件内，由用户明确确认后导出。MCP、详情 JSON 和前端上报不提供原文。日志查询自身的常规成功请求标记静默，失败限频，避免诊断调用制造反复可见的错误。
6. **切换与分工。** 生效后统一走 SQLite。停止旧 host/MCP JSONL 写入与 Siril 单独持久化，旧格式与废弃 Agent/Pi 验收不接入查询。随实现同步 `docs/architecture.md`、`docs/modules/diagnostics.md`、`docs/api/http/contracts.md`、`docs/api/mcp/contracts.md` 及受影响的开发指南、前端和 MCP 模块文档；日志只维护 Feature 决策与证据。先完成日志 Schema/生命周期，再接入业务来源，然后同步 HTTP、MCP 和前端。按 AGENTS.md 在闭环阶段更新与运行测试，区分自动化、真实宿主和用户对界面的确认。

上述队列、批量、单页大小及新路由是拟定实现值，属于这版技术设计。保留规则、查询入口和覆盖范围以 R1–R5 为准。待实施核对项为宿主实际执行编号的可用性，以及 SQLite 峰值容量和真实重置期间的文件释放，验证纳入 S1、S2、S4。

## 验收场景

### S1：统一写入、重启与保留（关联 R1、R5）

- 在隔离数据根启动宿主，并由多个来源产生事件、预置超过 14 天的事件、带附件事件和接近 200 MB 的占用。重启后可查未清理记录；过期及容量清理按规则执行，附件随事件删除。计量包含 WAL；验证数据根未就绪、日志写入失败和滞留队列时业务仍可按原路径反馈。
- 当前验证：未执行。

### S2：结果入库提交前失败和提交后失败（关联 R2、R3、R4、R5）

- 分别制造来源检查失败与后台复制失败。前者由工作流编号定位到原因并给出未创建任务的证据，后者保留节点提交成功并通过编号定位后台任务的失败。两种错误都应能从 MCP 最近错误搜索发现，再按编号获取同一详情。
- 当前验证：未执行。

### S3：通用错误覆盖和通知（关联 R2、R3、R5）

- 在真实宿主触发开库、HTTP、Siril、预览、MCP 和前端独立故障。确认同一失败关联可回查，常规轮询没有重复成功日志或通知。前端断连时即时提示，留存情况按实际结果报告；设置页没有日志入口或保留阈值展示。
- 当前验证：未执行。

### S4：诊断权限、脱敏和证据缺口（关联 R3、R4）

- 分别从节点、任务、MCP 查询已关联与缺失的编号。默认结果脱敏、MCP 响应有界，时间接近的无关任务不混入。按现有流程明确确认后才能导出可用的 Siril 原文；过期或暂不可读明确标示。
- 当前验证：未执行。

## 影响文件

- 2026-12-09｜新增｜.agents/features/active/feature/2026-12-09_统一SQLite日志与MCP诊断/log.md｜新版需求、设计与验收记录。
- 2026-12-09｜修改｜.agents/features/active/feature/2026-12-09_统一SQLite日志与MCP诊断/log.md｜补充文件与函数契约、错误行为、HTTP/MCP 接口及实施注意点。
- 2026-12-09｜修改｜.agents/features/active/feature/2026-12-09_统一SQLite日志与MCP诊断/log.md｜细化三张表、字段约束、索引、事件样例与业务回执关联。
- 2026-12-09｜移动并更新｜方案与决策中列出的六个旧 Feature，由 paused 移至 abandoned，原工作性质、日志及附件保留；各旧日志记录完整原路径与新路径。
- 2026-12-09｜修改｜.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05-build-agent.md｜更新旧 Agent 联调证据的可查路径。
- 2026-12-09｜修改｜.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05.md｜更新旧 Agent 联调回执路径。
- 2026-12-09｜修改｜.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-06-references.md｜更新附件索引路径。
- 2026-12-09｜修改｜.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-07-inventory.md｜更新证据目录路径。

## 关键变化

- 2026-12-09：确认单一 SQLite、200 MB 与最长 14 天、后端固定、设置页无日志查询入口，以及 MCP 支持搜索和按编号查详情。
- 2026-12-09：用户要求建立新版 Feature，并放弃旧日志版本及关联的旧 Agent/Pi 联调形式。历史记录和附件保留，业务与验证待开始。
- 2026-12-09：检查文档导航，`tests/packaging/test_document_navigation.py` 四项通过；旧 Agent 联调证据目录的六个文件仍在。
- 2026-12-09：完成技术设计稿。核对当前宿主、HTTP、MCP、节点执行及任务关联入口，待审阅；本轮未执行实现或业务验收。
- 2026-12-09：细化 SQLite 表、字段及索引，补充事件登记、清理元数据、任务来源和实际记录示例。
- 2026-12-09：在 SQLite 3.53.1 内存库执行设计稿 DDL，验证事件编号去重、状态与 JSON 约束、节点查询索引及附件级联删除。文档导航检查 4 项通过。运行时写入、物理容量、真实宿主和业务验收未执行。
