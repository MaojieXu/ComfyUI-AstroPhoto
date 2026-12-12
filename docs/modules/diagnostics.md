# 错误、日志、诊断与版本提示

本文负责错误码分类、会话日志、日志下载以及版本兼容提示的跨模块契约。业务错误语义仍由各领域文档定义，HTTP 路由与字段见[接口契约](../api/http/contracts.md)，前端呈现见[前端架构](frontend.md)。

## 错误契约

`StorageError` 保留稳定 `code` 和结构化 `details`；构造时可传 `message`，它只作异常文本（`str(error)`），不单独保存为属性。`src/astrophoto/core/error_catalog.py` 按生产码登记类别、HTTP 状态和日志级别；未知码仅用于测试注入，保持 422 默认，不伪装成已知业务错误。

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
- HTTP 错误信封包含请求编号、已知失败阶段与原因。日志写入失败时，业务响应仍提供已知错误事实。MCP 工具回执区分部分完成、失败、拒绝、取消和结果未确认。
- 如果只观察到请求超时、响应缺字段或内部异常，描述该事实及已到达的步骤。结果暂无法确认时，说明缺少哪份回执或证据。异常类型、退出码、HTTP 状态、有界且脱敏的应用代码位置可作为证据；原始异常文本、堆栈、路径和凭据不直接进入通知、普通日志或 MCP。生产代码与词条缺失时仍需给出具体说明，并将契约缺项记入诊断。
- 宿主自带的错误报告可能包含工作流、服务器日志和启动参数，不属于 AstroPhoto 可控的脱敏诊断导出；界面和文档不得把两者混称。

### 首版诊断错误码

下表是首版已实现并登记的诊断相关码。类别、HTTP 状态和日志级别由 `src/astrophoto/core/error_catalog.py` 决定，中英文词条位于 `src/frontend/src/i18n/locales/{en,zh}/sidebar.json` 的 `errors.<CODE>`。

| 登记码 | 类别、HTTP、级别 | 使用场景 |
| --- | --- | --- |
| `DIAGNOSTICS_UNAVAILABLE` | `unavailable` · 503 · ERROR | 当前会话日志不可读取、未初始化或浏览器事件无法写入。 |
| `DIAGNOSTICS_REPORT_RATE_LIMITED` | `rate` · 429 · WARNING | 前端异常上报超过窗口。 |
| `FRONTEND_COMPONENT_FAILED`、`FRONTEND_NETWORK_FAILED`、`FRONTEND_RESPONSE_DECODE_FAILED`、`FRONTEND_CLIPBOARD_FAILED` | `internal` · 500 · ERROR | 浏览器组件异常、断连、成功响应的 JSON/Schema 无法使用，或剪贴板不可用或写入被拒。浏览器以诊断事件报告这些失败。 |
| `OPERATION_UNCONFIRMED` | `uncertain` · 409 · ERROR | 副作用已开始，尚无可验证的最终回执。 |

`MCP_TOOL_NOT_REGISTERED`、`MCP_TOOL_EXECUTION_FAILED`、`MCP_HOST_TRANSPORT_FAILED` 是 MCP 工具协议码，只出现在工具错误和 MCP 诊断事件里，不进入前端词条表。前端上报成功返回 202，记录内的 `FRONTEND_*` 分类不改变状态码。

## 结构化日志

宿主、内置 MCP 和浏览器上报统一写入当前宿主会话 JSONL。每次启动创建一个文件。已有且可写的数据根 `runtime/logs/` 直接接收启动日志，无需开库。若日志目录不存在或无法写入，本次会话先写到宿主私有用户目录 `__astrophoto/logs/pending/`，成功开库时尝试整体迁入数据根。迁入失败时继续使用暂存文件，并由宿主报告失败。产品重置在备份旧数据根前暂存当前会话日志，新数据根就绪后迁回。日志写入失败时业务继续，宿主日志报告失败。

每行使用相同的六个字段。格式参考 OpenTelemetry 日志数据模型，并使用 AstroPhoto 的本地 JSONL 表示。

| 字段 | 取值 |
| --- | --- |
| `timestamp` | UTC 时间，精确到毫秒。浏览器事件使用宿主接收时间。 |
| `severity_text` | `INFO`、`WARN` 或 `ERROR`。 |
| `source` | `backend`、`frontend` 或 `mcp`。 |
| `event_name` | 稳定的事件类型。 |
| `body` | 简短的可读说明。 |
| `attributes` | 事件的结构化事实，按需附阶段、结果、耗时、错误码、原因及真实业务编号。 |

宿主统一校验、序列化和写入事件，在同一文件锁内协调追加、迁移和读取。Siril 的有界原始输出随事件写入属性，可能包含文件路径和名称。使用实际的请求、任务或追踪编号关联同一次业务操作。

事件名使用稳定的点分名称，例如 `backend.started`、`storage.ready`、`http.poll` 和 `mcp.tool`。同类操作沿用已有事件名，通过 `attributes` 中的阶段和结果表达变化。排查需要的 `request_id`、`trace_id`、`operation_id` 或 `mcp_call_id` 在实际存在时写入属性，不额外生成诊断事件编号。

普通日志不记录请求正文、凭据、完整素材路径和原始异常或堆栈。MCP 的四个公开发现入口例外，其工具参数按用户要求写入日志，可能包含路径、凭据和其他原始内容；超过属性大小限制时截断并标记。Siril 的有界原始输出也可能包含路径和文件名。

`usage_guide`、`list_tool_categories`、`list_category_tools` 和 `call_tool` 每次调用分别写入开始和结束 `mcp.tool`，以 `mcp_call_id` 关联。开始事件的 `arguments_json` 是原始参数的 JSON 文本，`arguments_truncated` 表示该文本是否被截断；结束事件记录状态和耗时，不保存返回正文。`call_tool` 内部分派的业务工具仍遵循现有日志规则。

存储位置、缓存和预览配置使用已有 `http.request` 终态记录操作类型；位置新增成功、移除或修改时附位置 ID，位置修改只记录字段类型。带操作意图的位置策略记录提交顺序或目标位置及容量；顺序最多记录 32 个 ID，并附总数和截断标记。取消限额用 `quota_removed` 表示。缓存与预览设置附已校验的提交数值。字段表示提交内容，成功表示请求完成，不表示每项均有变化；未提供意图的策略记录通用操作。校验失败时继续记录已有错误证据，不从原始请求正文提取字段。

设备和设备组合在数据库提交后写入 `equipment.change`。新增记录 `after`，删除记录 `before`。删除设备触发组合成员解除时，记录实际变化字段的前后值。备注及未通过日志安全校验的字符串只在 `redacted_fields` 标明字段名。设备变更属性最多 16 KiB，以容纳组合成员清单。

设备相关 HTTP 成功请求不重复写入 `http.request`。失败继续写入原有事件，附操作、校验通过的目标 ID（如有）、失败阶段、原因和已有请求关联编号。列表、详情、搜索、名称解析和删除影响查询只在失败时记录，不保存搜索词。

素材和项目的已提交变更分别使用 `asset.change` 和 `project.change`。修改记录允许写入的实际前后值，备注等受保护值仅记录字段名。项目引用与素材本身的删除分别记录。整组删除记录子帧组 ID、目标数、已删数、剩余数及失败目标，按回执区分部分完成与清理待处理。成功的业务回执由业务层记录一次，HTTP 层保留校验和请求失败。

宿主路径导入和浏览器直传使用 `operation.queued` 记录受理，`operation.transition` 记录任务终态和计数，`operation.item` 记录失败文件的本次导入序号，`operation.attempt` 记录取消或重试请求。直传的单个文件失败可重试，任务继续等待成功或取消。不记录文件名和完整路径。

Siril 软件管理使用 `siril.software` 记录搜索及配置操作的终态。搜索汇总候选数量、可用数量和不可用错误码计数，不记录程序路径；绑定、替换、清除、启用和关闭分别记录操作及结果。绑定校验先于读取原配置，校验失败时标记 `bind_or_replace`，不猜测原配置状态。请求日志仍用于记录 HTTP 状态和输入校验失败。

错误日志必须提供足以定位问题的上下文，包括操作、失败阶段、实际观察和可用的关联编号。根因暂时无法确定时，记录已知事实和缺少的证据。仅有泛化错误码而无法定位失败位置的记录不合格。

进度记录写明已经进入的步骤，终态记录写明操作结果。同一次操作可以通过请求号、追踪号、任务号或其他实际存在的编号关联。验收时先用会话日志判断受影响的功能、结果和失败原因或缺失证据，再核对事件名和阶段能否将开发人员引到负责该操作的代码。

用户可以将导出的会话日志连同[启动故障排查与上报 Skill](../support/astrophoto-bug-report/SKILL.md)交给能读取文件的 Agent，用于定位导入前的失败并整理报告。

### 接入入口

| 来源 | 接入方式 |
| --- | --- |
| 后端与节点 | 使用 `astrophoto.system.runlog.record` 或已有上下文中的 `RunLog.record`。事件类型、来源和允许的属性在 `src/astrophoto/system/log_events.py` 中登记。 |
| 前端 | 通过 `src/frontend/src/api/failureReporting.ts` 上报独立的浏览器失败。宿主节点错误缺少结构化证据时，详情入口仍可用 `notificationReporting.ts` 记录浏览器的观察。页面每次初始化上报一次。 |
| 内置 MCP | 通过 `astrophoto_mcp.runtime.runlog.RunLog` 和现有工具、HTTP 中间件发出事件，由宿主注入的 sink 写入同一文件。 |

例如后端在已装配的运行时记录启动结果，可调用 `runlog.record("backend.started", "finished", outcome="succeeded", source="host.lifecycle")`。新增事件先核对事件注册和属性白名单，再在掌握操作事实的位置记录结果。

**画布与工作流执行的 HTTP 证据。** 原生响应可通过 `X-AstroPhoto-Failure-Stage`、`X-AstroPhoto-Failure-Reason` 与 `X-Request-ID` 携带具体证据。

### 日志写入标准

以下是非 Siril 业务线已确认的统一接入和验收标准。各入口的当前实现与验收状态见[全业务错误通知与日志接入](../../.agents/features/completed/feature/2026-12-09_全业务错误通知与日志接入/log.md)。

| 场景 | 写入规则 |
| --- | --- |
| 宿主启动和首次开库 | 单页正常启动保留 `backend.started`、`mcp.started`、`frontend.started`、`storage.ready`。进度可从开库状态读取。开库失败记录实际失败阶段，日志迁移失败使用 `move_startup_log`。宿主启动耗时 ≥ 10 秒时额外记录 `host.startup` WARN。 |
| 主动写操作或执行 | 短操作记录实际结果。长任务记录受理、影响判断的状态变化和终态。受理、成功、部分完成、拒绝、失败、取消和结果未确认分别表达。 |
| 主动普通只读查询 | 仅记录失败、超时、慢查询和明确要求审计的查询。普通 HTTP 只读查询耗时 ≥ 2 秒时记为慢查询，记录一条终态和实际耗时。 |
| 侧栏刷新按钮 | 每次点击尽力上报一条 `sidebar.refresh`，表示用户发起刷新，不表示后续各项已完成。上报失败只报告到浏览器控制台，不阻断刷新。 |
| 自动轮询、心跳、后台刷新 | 成功且状态无变化时静默。首次失败写入；同一入口、目标和原因的连续失败归并，未恢复期间只保留首条记录，累计次数与末次时间写入恢复记录；确认恢复后另记并关联该故障。目标或原因发生变化，或恢复后再次失败，开启新故障记录。业务状态变化关联对应运行。 |
| 跨层转述与通知 | 掌握事实的一层记录故障，其他层传递请求或任务编号。普通通知、已知错误转述、正常画布连接及正常维护静默。浏览器的诊断上报失败由控制台报告。MCP 保留自身传输和回执校验故障。 |
| 独立的后续失败 | 另写一条并关联原操作。例如导入提交成功后，暂存清理失败，两项事实均保留。 |
| 日志写入失败 | 业务继续，业务回执仍提供可显示、可复制的已知事实。写入失败计数保留在会话内，恢复写入后补记一条 `logging.records_lost`，宿主日志同时报告失败。 |

只读轮询和画布缓存同步在开库前遇到 `STORAGE_NOT_OPEN` 时记为 WARN，保留真实失败和原因。后续成功才写恢复记录。有首次失败请求号时，恢复记录在 `attributes.first_request_id` 保留其关联，恢复请求自身的 `request_id` 仍可单独查询。

## 会话日志下载

AstroPhoto 错误通知显示具体原因，详情呈现已有的错误事实、关联编号和可用操作。点击「下载日志」时从当前会话实际使用的位置读取原始 JSONL，返回完整的 .jsonl 文件。下载失败在当前详情中显示。

诊断搜索、详情查询和 ZIP 导出接口已移除。MCP 不再注册诊断搜索和详情工具。

## 版本与支持范围

`GET /astrophoto/v1/status` 的 `compatibility` 返回 ComfyUI、Frontend 和 Siril 的检测值、支持范围及 `supported`/`unsupported`/`unverified`/`unavailable` 状态。后端优先读取 `comfyui_version.__version__` 和 `comfyui_frontend_package` 的安装元数据；Siril 使用处理 Bundle 的已验证状态。无法读取时标 `unverified`，不等于不兼容；不在范围时提示但继续加载。

当前声明范围只在对应真实环境验证后更新：本期实际验证 ComfyUI `0.46.0` 和 Frontend `1.59.6`，状态接口返回精确范围 `=0.46.0`、`=1.59.6`；Siril 目标版本为 `=1.4.5`。本机 Siril 1.4.5 CLI 已用于部分后端用例，但真实界面、全部节点效果与用户确认仍未完成，不能把 CLI 用例当作完整验收。源码中的常量不是“已验证所有补丁版本”的证明。支持矩阵变更时同步本页、状态接口和测试。

## 任务摘要

任务完整详情和摘要的保留规则见[存储任务历史](storage.md#任务历史与精简)。日志和诊断导出中的任务摘要只包含操作 ID、类型、阶段、计数、错误码和时间，不包含逐文件路径。

## 状态与未完成项

| 项 | 状态 | 承接 |
| --- | --- | --- |
| 真实 Siril 版本验收（`=1.4.5`）与真实宿主版本读取 | 部分执行：本机 1.4.5 CLI 已跑后端用例；界面与用户确认未执行 | 当前只验证 ComfyUI `0.46.0`、Frontend `1.59.6` 与部分 CLI 行为 |
| 三端统一 JSONL | 真实宿主与界面待验收 | [统一会话日志 Feature](../../.agents/features/completed/refactor/2026-12-09_统一JSONL会话日志/log.md) |
| 全业务通知与错误接入 | 历史验收记录保留在原 Feature；三端日志重构后的场景仍待核验 | [收尾实施与验收](../../.agents/features/completed/feature/2026-12-09_全业务错误通知与日志接入/report-04-closure.md) |
| 真实宿主诊断下载与界面预览 | 接口已核验，真实界面预览未验收；受新结构影响的测试待更新 | [统一会话日志 Feature](../../.agents/features/completed/refactor/2026-12-09_统一JSONL会话日志/log.md) |
| Siril 原始输出 | 有界输出写入 JSONL 属性；真实 Siril 场景待验收 | [结构化日志](#结构化日志) |

## 代码与测试入口

| 范围 | 入口 |
| --- | --- |
| 错误目录 | `src/astrophoto/core/error_catalog.py`、`src/astrophoto/api/errors.py` |
| 日志 | `src/astrophoto/system/{log_events,startup_log,runlog}.py`、`mcp/src/astrophoto_mcp/runtime/runlog.py` |
| 前端上报与会话日志下载 | `src/astrophoto/system/{diagnostics,schemas,routes}.py`、`src/frontend/src/api/{failureReporting,notificationReporting,diagnostics}.ts`、`src/frontend/src/features/diagnostics/` |
| 兼容性 | `src/astrophoto/host/compatibility.py`、`src/astrophoto/system/status.py` |
| 测试 | `tests/backend/test_runlog.py`、`tests/backend/test_error_catalog.py`、`tests/integration/test_diagnostics.py`、`mcp/tests/runtime/logging/`、`tests/packaging/test_error_catalog_translations.py` |
