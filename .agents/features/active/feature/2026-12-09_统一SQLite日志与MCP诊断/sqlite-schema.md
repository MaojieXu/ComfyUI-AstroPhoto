# SQLite 诊断数据结构

首版采用 `PRAGMA user_version=1`。`log_events` 保存事件，`log_attachments` 保存事件附件，`log_meta` 保存单行维护状态。SQLite 另建系统表 `sqlite_sequence`，防止删除或重启后复用已分配的序号。诊断写连接在事务前启用外键。初始化和版本校验由诊断线程负责，见[存储、切换与验证](release-verification.md)。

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
        'accepted', 'succeeded', 'failed', 'denied', 'rejected', 'cancelled', 'partial', 'unconfirmed', 'deferred', 'reported'
    )),
    stage TEXT CHECK (length(stage) BETWEEN 1 AND 64),
    duration_ms INTEGER CHECK (duration_ms IS NULL OR (duration_ms >= 0 AND phase = 'finished')),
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
    siril_run_id TEXT CHECK (length(siril_run_id) = 32 AND siril_run_id NOT GLOB '*[^0-9a-f]*'),
    siril_result_id TEXT CHECK (length(siril_result_id) = 36),
    cause_event_id TEXT CHECK (length(cause_event_id) = 36 AND cause_event_id <> event_id),
    attrs_json TEXT NOT NULL DEFAULT '{}' CHECK (
        length(CAST(attrs_json AS BLOB)) <= 2048
        AND CASE WHEN json_valid(attrs_json) THEN json_type(attrs_json) = 'object' ELSE 0 END
    ),
    CHECK ((phase IN ('finished', 'observed')) = (outcome IS NOT NULL)),
    CHECK (outcome IS NULL OR outcome NOT IN ('failed', 'denied', 'rejected', 'unconfirmed') OR failure_role IS NOT NULL),
    CHECK (outcome IS NOT 'partial' OR event_name = 'logging.records_lost' OR failure_role IS NOT NULL),
    CHECK (event_name <> 'logging.records_lost' OR
           (source = 'diagnostics' AND phase = 'observed' AND outcome IS 'partial' AND failure_role IS NULL)),
    CHECK (failure_role IS NULL OR COALESCE(outcome IN ('failed', 'denied', 'rejected', 'partial', 'unconfirmed'), 0)),
    CHECK ((failure_role IS NULL AND outcome IS NOT 'reported')
           OR (stage IS NOT NULL AND error_code IS NOT NULL AND reason_code IS NOT NULL)),
    CHECK (outcome IS NOT 'reported' OR phase = 'observed'),
    CHECK ((failure_role IS 'propagated') = (cause_event_id IS NOT NULL)),
    CHECK (span_id IS NULL OR trace_id IS NOT NULL),
    CHECK (parent_span_id IS NULL OR (span_id IS NOT NULL AND parent_span_id <> span_id))
) STRICT;

CREATE TABLE log_attachments (
    attachment_id INTEGER PRIMARY KEY,
    event_seq INTEGER NOT NULL UNIQUE REFERENCES log_events(seq) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind = 'siril_output_tail'),
    payload BLOB NOT NULL CHECK (length(payload) BETWEEN 1 AND 131072),
    was_truncated INTEGER NOT NULL CHECK (was_truncated IN (0, 1)),
    original_utf8_bytes INTEGER CHECK (original_utf8_bytes >= length(payload)),
    CHECK (original_utf8_bytes IS NULL OR was_truncated = (original_utf8_bytes > length(payload)))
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
    lost_invalid_event INTEGER NOT NULL DEFAULT 0 CHECK (lost_invalid_event >= 0),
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
CREATE INDEX ix_logs_siril_result ON log_events(siril_result_id, occurred_at_ms, seq) WHERE siril_result_id IS NOT NULL;
CREATE INDEX ix_logs_cause ON log_events(cause_event_id, occurred_at_ms, seq) WHERE cause_event_id IS NOT NULL;

PRAGMA user_version = 1;
COMMIT;
```

| 结构 | 生成及更新约定 | 读取约定 |
| --- | --- | --- |
| `log_events` — 编号与时间 | 入口生成 UUID `event_id`，同一事件重试复用编号。诊断线程为首次提交填 `ingested_at_ms` 并分配 `seq`，`occurred_at_ms` 是产生事件时的 UTC 毫秒。宿主每次启动产生新的 `runtime_id`。保存后仅执行保留删除。 | `event_id` 为复制给用户或 Agent 的编号，`seq` 只供排序、分页和内部关联。同一毫秒的事件依 `seq` 排序。时间保留使用发生时间，写入延迟可由发生时间与入库时间解释。 |
| `log_events` — 状态与错误 | `started/progress` 的结果为 NULL。`observed` 用于前端本地故障等没有配对起点的观测。`failed/denied/rejected/unconfirmed` 和业务 `partial` 必填故障角色、阶段、登记码、原因码。责任边界写 `primary`，明确转述同一原因时写 `propagated` 与原因事件 ID。`reported` 用于已收到上游错误但没取得原因事件号的观测，只能为 `observed`。 | `accepted` 表示提交已确认，实际任务结果由回执和后续事件确定。近期搜索只读 `primary`，详情也能看见传播和上游观测。`logging.records_lost` 的 `observed/partial` 仅作诊断证据。 |
| `log_events` — 执行关联 | 校验格式见下表。Siril CLI 运行号用 `siril_run_id`，已发布正式输出号用 `siril_result_id`，预览作业 ID、存储任务 ID 各用自己的列。`duration_ms` 为已完成阶段的单调时钟差。 | 只按准确编号或已记录的显式因果关系关联。`cause_event_id` 无外键，允许传播记录先进入写队列或原因记录被清理。查询缺失时报告证据缺口。 |
| `log_attachments` | 每条责任事件至多一份 Siril 输出尾部。先用 CLI 已验证的解码方式取得文本，再存 UTF-8；沿完整字符边界保留最多 128 KiB。只有完整解码文本字节总数可知时才写 `original_utf8_bytes`。事件与附件同事务，删除事件时外键级联。 | 普通详情、搜索和 MCP 不读取正文。附件投影只报告保存后字节数、截断标记及已知的原始 UTF-8 字节数、删减字节数。用户确认后才导出正文文本。 |
| `log_meta` | 首次开库插入 `singleton=1` 并生成 `log_store_id`。清理与水位同事务，容量水位取已删除最旧前缀的最后一个 `(occurred_at_ms, seq)`，`lost_*` 为已持久化的全库累计计数。计数与对应的 `logging.records_lost` 同事务提交。 | 同一文件重启保留 `log_store_id`，产品重置或新建诊断库生成新值。累计计数可以解释记录缺失的风险，无法证明指定编号丢失。崩溃前尚未提交的内存计数可能丢失。 |

**登记表。** `astrophoto/system/log_events.py` 是事件名、来源、阶段、终态、原因码、编号格式和属性类型的唯一登记位置，按[生产者映射](runtime-contract.md#统一事件登记与生产端切换)建立。JSON/MCP 外部输入和内部事件构造复用相同的格式约束。SQLite 用 `STRICT`、长度、状态及附件字节上限做持久层保护。用登记的错误 `spec_for(error_code).level` 填严重性；成功慢请求和记录损失汇总固定 `WARNING`，其余无错误码事件固定 `INFO`。格式错误由调用方或诊断计数报告。

| 字段 | 输入与事件登记规则 | DDL 保护 |
| --- | --- | --- |
| `event_id, cause_event_id, runtime_id, log_store_id, request_id, operation_id, mcp_call_id, preview_id, siril_result_id` | 复用 HTTP `CanonicalId` 的小写标准 UUID 格式，内部类型按同一规则构造。 | 长度 36，原因 UUID 与当前事件不同。 |
| `trace_id, span_id, parent_span_id` | 32、16、16 位小写十六进制，排除全零。父 Span 只在同一 Trace 内有意义。 | 列长度、Span 依赖 Trace、父子不得同号。 |
| `siril_run_id` | CLI 运行 UUID 的 `uuid4().hex`，32 位小写十六进制。发布正式结果号属于 `siril_result_id`。 | 长度 32 且十六进制，正式结果号按 UUID 长度校验。 |
| `prompt_id, node_id, node_type` | 宿主原生非空字符串，最多 128 字符，禁止控制字符。 | 长度 1–128。 |

**写入与去重。** 写事务只在首次插入事件时插入附件。对系统重试，`ON CONFLICT(event_id) DO NOTHING` 后核对同一不可变事件，保留首次提交内容。前端 ID 以诊断线程追踪的待写记录和现存已提交行核对来源及相同的上报字段，详见[前端上报](runtime-contract.md#前端上报)。发生时间与未知原因不得用来补写已保存事件。容量删除按 `(occurred_at_ms, seq)` 最旧前缀执行并更新水位；超过 14 天或已越过容量水位的迟到事件不重新填回，单独统计保留拒收。计数、时间过滤及启动恢复见[存储契约](release-verification.md#保留规则)。

**错误证据。** `event_name + stage` 对应具体操作及故障阶段。`error_code` 供调用方分类，`reason_code` 表示确认的原因或观测到的故障，例如 `source_file_not_found`、`siril_nonzero_exit`、`response_missing_receipt`。必要事实从白名单属性取值，例如退出码、超时阈值或安全异常类型。通用内部错误码只承担协议分类，也必须填写阶段和观测。说明「结果入库在任务提交阶段超时，宿主未返回受理回执，无法确认任务是否已创建」，并带上已取得的工作流或请求编号。控制界面文案长度及脱敏按项目[错误契约](../../../../../docs/modules/diagnostics.md#错误契约)执行。

## 查询投影

`StorageOperation.plan` 与直传 `LibraryRecord.data` 在任务创建事务持久化内部 `_origin`。保存 `initiator` 及实际存在的 `trace_id, parent_span_id, prompt_id, node_id, node_type, request_id, mcp_call_id`。任务恢复使用该来源和自身 UUID。公开投影如下，HTTP、MCP 和 ZIP 共用，省略未取得的可选字段。

| 模型 | 字段 |
| --- | --- |
| `SearchItem` | `event_id, occurred_at_ms, source, event_name, level, outcome, stage, error_code, reason_code, ids`。搜索只选有齐备证据的 `primary`。 |
| `DiagnosticEvent` | `event_id, occurred_at_ms, ingested_at_ms, source, event_name, level, phase, ids, attrs`，以及适用的 `outcome, stage, error_code, reason_code, duration_ms, failure_role, cause_event_id, node_type, attachment`。 |
| `summary` | 详情首屏可附一个 `SearchItem`。先取精确命中且可验证的主因（包括锚点明确引用的主因），其余选择器取集合内最近的主故障。无主故障时省略。 |
| `ids` | 包含已有的 `trace_id, prompt_id, node_id, operation_id, request_id, mcp_call_id, preview_id, siril_run_id, siril_result_id`。详情额外包含已知的 `span_id, parent_span_id`。 |
| `attrs` | 按事件登记的对外白名单，仅有对定位有用的事实，例如错误计数、HTTP 状态、合法的异常类型名。 |
| `attachment` | `kind, stored_utf8_bytes, was_truncated, original_utf8_bytes?, omitted_utf8_bytes?`。后两项从可验证的解码文本大小计算。 |
| `operation` | `operation_id, kind, phase, counts, error_code?, created_at_ms?, finished_at_ms?`，来自业务回执。计数只保留处理、总数、成功、失败和待处理类的已知值。 |
| `evidence_notes` | 每项为 `{code, event_id?, id_kind?, id?}`，`code` 仅使用[证据提示表](runtime-contract.md#证据提示)中的枚举。 |

`seq`、内部标记、异常正文、路径、素材和附件正文不进入以上投影。查询集合与分页由[选择器契约](runtime-contract.md#选择器和分页)规定。

**结果入库示例。** 下表只展开相关列。P1、P2 和 O1 代表真实编号，B 表示另一条执行链。提交前拒绝与另一次后台失败可分别查到。

| 事件 | `prompt_id / operation_id` | 结果及查询含义 |
| --- | --- | --- |
| 节点来源校验失败 | P1 / NULL | `finished / failed`，`INVALID_SOURCES`，`stage=validate_source`，`submission_state=not_created`。P1 的详情只展示此链路。 |
| 节点提交成功 | P2 / O1 | `finished / accepted`，没有业务错误。P2 的详情可追到任务 O1。 |
| 后台复制失败 | P2 / O1 | `finished / failed`，`FILE_COPY_FAILED`，`stage=copy`，回执状态为失败。按 P2 或 O1 可查到同一条失败。 |
| 另一节点同时报错 | B / NULL | 进入近期搜索，可以按自己的编号回查。时间相近不改变 P1、P2 或 O1 的结果。 |

**记录编号。** `build_event(EventName, Correlation, EventFields, event_id: UUID | None = None) -> LogEvent` 在首次捕获时生成编号。业务 `record(..., event_id=None) -> str | None` 返回本次已接收的编号；源 HTTP 上报使用已验证的编号。队列、写入重试和批次核对复用同一份不可变 `LogEvent`，调用者得到编号只表示接收。因果编号先有证据再填。
