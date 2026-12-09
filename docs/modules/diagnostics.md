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

- `message` 是短英文诊断，供节点宿主和日志详情使用；不是前端主文案。前端通用错误按 `errors.<CODE>` 选择中英文词条，提取文件详情按 `extractErrors` 的阶段和原因选择词条。机器码不翻译，中英文词典按同一键校验；`siril.states` 只保留非错误 UI 状态。
- 节点异常沿用 `AstroPhoto/<CODE>: <≤200 字符摘要>`。节点包装层为 `StorageError` 添加前缀和短摘要，详情按接口约定提供可公开的参数。原文仅走用户单独确认的导出。
- 提取文件节点在宿主错误摘要开头附上阶段、原因和适用的缺失数量（`[extract:<stage>/<reason>[/<missing_count>]]`）。节点内提示、详情与复制摘要用这些字段查本地词条，不从异常自由文本提取说明，不依赖诊断库。相同事实同时写入 `node.execute`，可按宿主运行 ID 与执行节点编号回查；字段不包含文件名或路径。
- MCP 保持 `CODE: English` 的 Agent 协议；MCP 自有码不进入前端词条表。
- 新增、修改及迁移的错误路径应报告失败的操作、阶段和可核实的现象。用户首屏用短句说明，错误详情、HTTP、MCP 和日志保留相应的稳定码、安全参数与可用关联编号。存在可执行的恢复动作时一并提供。
- 宿主已记录失败时，HTTP 错误信封附 `error.event_id`、`error.stage` 和 `error.reason_code`；诊断不可用或写入未接收时仍保留阶段和原因，编号缺项按实际状态说明。MCP 工具回执按 `state`、`status` 及逐项状态记录部分完成、失败、拒绝、取消和结果未确认，不把部分完成记成成功。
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

**通知证据。** 前端通过 `POST /astrophoto/v1/diagnostics/notifications` 记录实际呈现的 `notification.presented`，保存呈现时间、`kind`、`area`、可用的运行编号及阶段和原因。按运行编号可查附属通知，按通知编号可回查同一运行。通知可用 `scope=notifications` 查询。

诊断暂不可用时，前端仍显示并支持复制业务回执中的原因。已取得诊断代次的页面会在内存保存待补报通知，同一代次恢复后使用原呈现时间和原编号重试。服务端按编号去重并拒绝已被替换代次的补报。暂存随页面关闭释放，产品重置后的数据库从新代次开始。

**画布与工作流执行的 HTTP 证据。** 原有状态码和响应体继续适用。原生响应可通过 `X-AstroPhoto-Failure-Stage`、`X-AstroPhoto-Failure-Reason` 与 `X-Request-ID` 携带具体证据，接受写入时提供 `X-AstroPhoto-Event-ID`。

### 日志写入标准

以下是非 Siril 业务线已确认的统一接入和验收标准。各入口的当前实现与验收状态见[全业务错误通知与日志接入](../../.agents/features/completed/feature/2026-12-09_全业务错误通知与日志接入/log.md)。

| 场景 | 写入规则 |
| --- | --- |
| 主动写操作或执行 | 短操作记录实际结果。长任务记录受理、影响判断的状态变化和终态。受理、成功、部分完成、拒绝、失败、取消和结果未确认分别表达。 |
| 主动普通只读查询 | 仅记录失败、超时、慢查询和明确要求审计的查询。慢查询默认耗时 ≥ 1 秒，记录一条终态和实际耗时；成功仍记为成功。按类型设例外时写明阈值和理由。 |
| 自动轮询、心跳、后台刷新 | 成功且状态无变化时静默。首次失败写入；同一入口、目标和原因的连续失败归并，保留首次及末次时间和次数；确认恢复后另记并关联该故障。目标或原因发生变化，或恢复后再次失败，开启新故障记录。业务状态变化关联对应运行。 |
| 跨层转述与通知 | 掌握事实的责任层提供证据；同步领域分支可交由现有出口写入。同一故障只记一条主故障，转述沿用实际取得的关联编号。实际展示的独立业务通知留一条关联记录；重复渲染、语言切换和重复投递不新增。 |
| 独立的后续失败 | 另写一条并关联原操作。例如导入提交成功后，暂存清理失败，两项事实均保留。 |
| 诊断库不可用 | 业务回执仍提供可显示、可复制的具体原因或已知事实。诊断侧单独表达可用性与丢失证据，避免在同一不可写的诊断库递归记录写入失败。 |

## 诊断导出

浏览器从节点和任务详情发起 ZIP 导出；设置页没有日志查询或导出入口。导出包含可回查的完整运行链和关联任务回执，并包含错误前 10 分钟至导出时（错误后最多 5 分钟）的全部已记录事件。清单注明关联编号、上下文范围及已知证据缺口；事件标明明确关联或时间上下文。日志仅可追溯当前保留期内已存的事件。

ZIP 默认包含已保存的外部工具原始输出，其中可能包含文件名和路径；任务导出界面提供提示。没有人为设置的 ZIP 大小或事件条数上限；服务器将筛选结果和归档写入临时文件，失败时关闭并删除临时文件。查询、详情与导出的字段见[HTTP 诊断契约](../api/http/contracts.md#诊断)。

内置 MCP 通过私有运行时绑定调用同一组只读路由：`diagnostics_search` 按时间、范围（`failures` 或 `notifications`）、来源或错误码列出近期主故障或已呈现通知，`diagnostics_get` 按精确编号读取同一详情。Agent 无号码时先搜索，再按 `event_id`、`prompt_id` 或 `operation_id` 回查；按运行编号取详情会同时返回附属通知，因为通知事件携带同一运行编号。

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
| 全业务通知与错误接入 | 已完成真实宿主的诊断不可用显示与复制、通知补报和去重、产品重置代次隔离、导入部分完成与取消、预览锁争用；原详表逐项验收仍在核销 | [收尾实施与验收](../../.agents/features/completed/feature/2026-12-09_全业务错误通知与日志接入/report-04-closure.md) |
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
