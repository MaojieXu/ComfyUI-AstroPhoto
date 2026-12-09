# 错误、日志、诊断与版本提示

本文负责错误码分类、统一诊断存储、查询与导出以及版本兼容提示的跨模块契约。业务错误语义仍由各领域文档定义，HTTP 路由与字段见[接口契约](../api/http/contracts.md)，前端呈现见[前端架构](frontend.md)。

## 错误契约

`StorageError` 保留稳定 `code` 和结构化 `details`；构造时可传 `message`，它只作异常文本（`str(error)`），不单独保存为属性。`astrophoto/core/error_catalog.py` 按生产码登记类别、HTTP 状态和日志级别；未知码仅用于测试注入，保持 422 默认，不伪装成已知业务错误。

| 类别 | HTTP | 日志 | 用途 |
| --- | ---: | --- | --- |
| `denied` | 403 | WARNING | 信任边界或调用者不允许 |
| `not_found` | 404 | WARNING | 资源、任务或预览不存在 |
| `conflict` | 409 | WARNING | 版本、路径、来源或状态冲突 |
| `uncertain` | 409 | ERROR | 发布已发生但结果无法确认 |
| `busy` | 423 | WARNING | 存储或任务占用 |
| `rate` | 429 | WARNING | 浏览器诊断上报超过窗口 |
| `limit` | 507 | WARNING | 容量或配额不足 |
| `too_large` | 413 | WARNING | 诊断导出超过上限 |
| `unavailable` | 503 | ERROR | 存储、数据库或调度不可用 |
| `internal` | 500 | ERROR | 未预期内部失败 |
| `external` | 422 | ERROR | Siril 等外部程序失败 |
| `input` | 422 | WARNING | 输入或参数校验失败 |

- `message` 是短英文诊断，供节点宿主和日志详情使用；不是前端主文案。前端按 `code` 选择中英文词条，机器码不翻译。用户可见文案统一位于 `errors.<CODE>`，中英文词典按同一键校验；`siril.states` 只保留非错误 UI 状态。
- 节点异常沿用 `AstroPhoto/<CODE>: <≤200 字符摘要>`。节点包装层为 `StorageError` 添加前缀和短摘要，详情按接口约定提供可公开的参数。原文仅走用户单独确认的导出。
- MCP 保持 `CODE: English` 的 Agent 协议；MCP 自有码不进入前端词条表。
- 新增、修改及迁移的错误路径应报告失败的操作、阶段和可核实的现象。用户首屏用短句说明，错误详情、HTTP、MCP 和日志保留相应的稳定码、安全参数与可用关联编号。存在可执行的恢复动作时一并提供。
- 如果只观察到请求超时、响应缺字段或内部异常，描述该事实及已到达的步骤。结果暂无法确认时，说明缺少哪份回执或证据。异常类型、退出码、HTTP 状态、有界且脱敏的应用代码位置可作为证据；原始异常文本、堆栈、路径和凭据不直接进入通知、普通日志或 MCP。生产代码与词条缺失时仍需给出具体说明，并将契约缺项记入诊断。
- 宿主自带的错误报告可能包含工作流、服务器日志和启动参数，不属于 AstroPhoto 可控的脱敏诊断导出；界面和文档不得把两者混称。

### 首版诊断错误码

下表是首版已实现并登记的诊断相关码。类别、HTTP 状态和日志级别由 `astrophoto/core/error_catalog.py` 决定，中英文词条位于 `frontend/src/i18n/locales/{en,zh}/sidebar.json` 的 `errors.<CODE>`。

| 登记码 | 类别、HTTP、级别 | 使用场景 |
| --- | --- | --- |
| `DIAGNOSTICS_UNAVAILABLE` | `unavailable` · 503 · ERROR | 诊断接口读写不可用。`error.details` 附 `stage` 与已发布的安全原因码（如 `store_not_attached`、`checkpoint_blocked`、`request_deadline_exceeded`），并保留本次请求号。 |
| `DIAGNOSTICS_RESET_BLOCKED` | `unavailable` · 503 · ERROR | 诊断队列未安全排空、checkpoint 未完成，或无法确认文件状态及锁。重置在移动业务文件前停止，回执保留失败阶段和原因码。 |
| `DIAGNOSTICS_REPORT_RATE_LIMITED` | `rate` · 429 · WARNING | 前端异常上报超过窗口。 |
| `FRONTEND_COMPONENT_FAILED`、`FRONTEND_NETWORK_FAILED`、`FRONTEND_RESPONSE_DECODE_FAILED` | `internal` · 500 · ERROR | 浏览器组件异常、断连，或成功响应的 JSON/Schema 无法使用。它们由诊断事件承载，不作为 HTTP 错误返回。 |
| `OPERATION_UNCONFIRMED` | `uncertain` · 409 · ERROR | 副作用已开始，尚无可验证的最终回执。 |
| `DIAGNOSTICS_TOO_LARGE` | `too_large` · 413 · WARNING | 诊断导出超过事件或 ZIP 大小上限。 |
| `DIAGNOSTICS_NOT_FOUND` | `not_found` · 404 · WARNING | 导出没有匹配事件或可信任务回执。 |
| `DIAGNOSTICS_EXPORT_FAILED` | `internal` · 500 · ERROR | 已读取证据但 ZIP 封装失败。 |

`MCP_TOOL_NOT_REGISTERED`、`MCP_TOOL_EXECUTION_FAILED`、`MCP_HOST_TRANSPORT_FAILED` 是 MCP 工具协议码，只出现在工具错误和 MCP 诊断事件里，不进入前端词条表。前端上报成功返回 202，记录内的 `FRONTEND_*` 分类不改变状态码。

## 结构化日志

宿主、内置 MCP 和浏览器上报共用一个宿主写入入口，记录到 `runtime/logs/diagnostics.sqlite3`。总占用上限 500 MB，最长保留 14 天；到期先清，再按 `(occurred_at_ms, seq)` 清理最旧事件并级联附件。两项限制是 `astrophoto/system/log_store.py` 的固定常量，不进入设置或配置接口。普通重启保留可读记录；产品重置把已关闭的诊断文件移入 `runtime/logs/.reset-staging/`，业务重置回滚时原路恢复，提交后删除并生成新的 `log_store_id`。

| 组件 | 职责 |
| --- | --- |
| `astrophoto/system/log_events.py` | 唯一事件登记表：事件名、来源、阶段、终态、原因码、编号格式和属性白名单；`build_event` 在入队前校验。 |
| `astrophoto/system/runlog.py` | 有界队列（1,024 条 / 8 MiB）、启动缓冲、单写线程、批事务、丢失计数、读写调度和关闭。`record` 返回的事件编号只证明曾接收。 |
| `astrophoto/system/log_store.py` | 独占 SQLite 连接、Schema 校验、WAL 与页预算、保留清理、签名游标和查询投影。 |
| `astrophoto/system/diagnostics.py` | 搜索、详情、任务回执投影、浏览器上报限频与 ZIP 导出。 |
| `astrophoto/system/routes.py` | `runtime` 作用域的四条诊断路由，独立于业务开库状态。 |

**可用性。** `GET /astrophoto/v1/status` 的 `capabilities.diagnostics` 发布 `{available, reason}`；原因取自 `root_not_verified`、`opening_store`、`legacy_files_present`、`unsupported_sqlite`、`unsupported_filesystem`、`store_path_unsafe`、`store_lock_held`、`store_schema_invalid`、`store_io_failed`、`checkpoint_blocked`、`capacity_exhausted`、`store_not_attached`。业务库是否打开不影响该值，也不影响业务健康状态。

**旧日志切换。** 首版不读取、不迁移旧 JSONL。`runtime/logs/{host,mcp,siril}/` 任一存在时拒绝建立诊断库并报告 `legacy_files_present`，业务继续可用；开发者在部署前一次性清理这些目录。

**错误证据。** 责任边界记录 `primary`，转述同一原因时用 `propagated` 并引用原因事件号。每个失败事件必须带阶段、登记错误码和稳定原因码；`logging.records_lost` 是唯一的 `observed/partial` 证据，只作数量说明。近期搜索只读 `primary`，详情同时给出传播记录、任务回执与证据提示（`retention_window`、`missing_link`、`records_dropped`、`receipt_unavailable`）。

## 诊断导出

浏览器从节点和任务详情发起 ZIP 导出；设置页没有日志查询或导出入口。查询、详情与导出的请求与响应字段见[HTTP 诊断契约](../api/http/contracts.md#诊断)。默认输出只有安全投影（事件、编号、计数），不含路径、文件名、请求正文或附件正文；Siril 输出尾部只在 `include_raw_output` 与 `raw_acknowledged` 同时为真时以附件文本写入 ZIP。时间窗最长 1 天，选中的事件最多 2,000 条，ZIP 最多 25 MiB。超过事件条数或 ZIP 大小上限时返回 413，用户可缩小时间窗或选择器后重试。

内置 MCP 通过私有运行时绑定调用同一组只读路由：`diagnostics_search` 按时间、来源或错误码列出近期主故障，`diagnostics_get` 按精确编号读取同一详情。Agent 无号码时先搜索，再按 `event_id`、`prompt_id` 或 `operation_id` 回查。

## 版本与支持范围

`GET /astrophoto/v1/status` 的 `compatibility` 返回 ComfyUI、Frontend 和 Siril 的检测值、支持范围及 `supported`/`unsupported`/`unverified`/`unavailable` 状态。后端优先读取 `comfyui_version.__version__` 和 `comfyui_frontend_package` 的安装元数据；Siril 使用处理 Bundle 的已验证状态。无法读取时标 `unverified`，不等于不兼容；不在范围时提示但继续加载。

当前声明范围只在对应真实环境验证后更新：本期实际验证 ComfyUI `0.46.0` 和 Frontend `1.59.6`，状态接口返回精确范围 `=0.46.0`、`=1.59.6`；Siril 目标版本为 `=1.4.5`。本机 Siril 1.4.5 CLI 已用于部分后端用例，但真实界面、全部节点效果与用户确认仍未完成，不能把 CLI 用例当作完整验收。源码中的常量不是“已验证所有补丁版本”的证明。支持矩阵变更时同步本页、状态接口和测试。

## 任务摘要

任务完整详情和摘要的保留规则见[存储任务历史](storage.md#任务历史与精简)。日志和诊断导出中的任务摘要只包含操作 ID、类型、阶段、计数、错误码和时间，不包含逐文件路径。

## 状态与未完成项

| 项 | 状态 | 承接 |
| --- | --- | --- |
| 真实 Siril 版本验收（`=1.4.5`）与真实宿主版本读取 | 部分执行：本机 1.4.5 CLI 已跑后端用例；界面与用户确认未执行 | 当前只验证 ComfyUI `0.46.0`、Frontend `1.59.6` 与部分 CLI 行为 |
| 统一 SQLite、错误证据及 MCP 搜索与详情 | 业务实现完成；真实宿主、容量峰值与界面预览未验收 | [统一诊断实施报告](../../.agents/features/active/feature/2026-12-09_统一SQLite日志与MCP诊断/report-01-implementation.md) |
| 真实宿主诊断下载与界面预览 | 未验收 | `tests/integration/test_diagnostics.py` 覆盖隔离环境；真实宿主待用户授权 |
| Siril 专属诊断附件与正式结果关联 | 待 Siril 阶段核对 | [Siril 接入合同](../../.agents/features/active/feature/2026-12-09_统一SQLite日志与MCP诊断/runtime-contract.md#siril-扩展接入合同) |

## 代码与测试入口

| 范围 | 入口 |
| --- | --- |
| 错误目录 | `astrophoto/core/error_catalog.py`、`astrophoto/api/errors.py` |
| 日志 | `astrophoto/system/{log_events,log_store,runlog}.py`、`mcp/src/astrophoto_mcp/runtime/runlog.py` |
| 诊断查询与导出 | `astrophoto/system/{diagnostics,schemas,routes}.py`、`mcp/src/astrophoto_mcp/{api,tools}/diagnostics.py`、`frontend/src/api/diagnostics.ts`、`frontend/src/features/diagnostics/` |
| 兼容性 | `astrophoto/host/compatibility.py`、`astrophoto/system/status.py` |
| 测试 | `tests/backend/test_runlog.py`、`tests/backend/test_error_catalog.py`、`tests/integration/test_diagnostics.py`、`mcp/tests/runtime/logging/`、`tests/packaging/test_error_catalog_translations.py` |
| 隔离验收 | `.agents/features/active/feature/2026-12-09_统一SQLite日志与MCP诊断/acceptance.py` |
