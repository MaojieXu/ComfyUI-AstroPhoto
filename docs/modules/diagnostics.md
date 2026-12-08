# 错误、日志、诊断与版本提示

本文负责错误码分类、结构化日志、用户诊断导出和版本兼容提示的跨模块契约。业务错误语义仍由各领域文档定义，HTTP 路由与字段见[接口契约](../api/http/contracts.md)，前端呈现见[前端架构](frontend.md)。

## 错误契约

`StorageError` 保留稳定 `code` 和结构化 `details`；构造时可传 `message`，它只作异常文本（`str(error)`），不单独保存为属性。`astrophoto/core/error_catalog.py` 按生产码登记类别、HTTP 状态和日志级别；未知码仅用于测试注入，保持 422 默认，不伪装成已知业务错误。

| 类别 | HTTP | 日志 | 用途 |
| --- | ---: | --- | --- |
| `denied` | 403 | WARNING | 信任边界或调用者不允许 |
| `not_found` | 404 | WARNING | 资源、任务或预览不存在 |
| `conflict` | 409 | WARNING | 版本、路径、来源或状态冲突 |
| `uncertain` | 409 | ERROR | 发布已发生但结果无法确认 |
| `busy` | 423 | WARNING | 存储或任务占用 |
| `limit` | 507 | WARNING | 容量或配额不足 |
| `too_large` | 413 | WARNING | 诊断导出超过上限 |
| `unavailable` | 503 | ERROR | 存储、数据库或调度不可用 |
| `internal` | 500 | ERROR | 未预期内部失败 |
| `external` | 422 | ERROR | Siril 等外部程序失败 |
| `input` | 422 | WARNING | 输入或参数校验失败 |

- `message` 是短英文诊断，供节点宿主和日志详情使用；不是前端主文案。前端按 `code` 选择中英文词条，机器码不翻译。用户可见文案统一位于 `errors.<CODE>`，中英文词典按同一键校验；`siril.states` 只保留非错误 UI 状态。
- 节点异常使用 `AstroPhoto/<CODE>: <≤200 字符摘要>`；节点包装层为 `StorageError` 添加该前缀并截断，详情保留原始 `details`。原始外部输出不进入默认异常消息；可用的原始输出写入 `runtime/logs/siril/<run_id>.log`，只在用户显式选择的诊断导出中包含。
- MCP 保持 `CODE: English` 的 Agent 协议；MCP 自有码不进入前端词条表。
- 宿主自带的错误报告可能包含工作流、服务器日志和启动参数，不属于 AstroPhoto 可控的脱敏诊断导出；界面和文档不得把两者混称。

## 结构化日志

宿主和 MCP 继续使用 `runtime/logs/host/` 与 `runtime/logs/mcp/` 下的 JSONL，共用 5 MiB/文件、100 MiB 总量、7 天保留。MCP 在数据根就绪前先写入进程内有界缓冲（1024 条 / 1 MiB，丢最旧），就绪后按序交接；交接前不创建数据目录，异常退出可能丢失未交接事件，日志不构成持久证据。`astrophoto.system.runlog` 在数据根就绪后绑定进程级 writer，请求上下文只覆盖 trace/request；节点和后台线程无需 HTTP 上下文也能写入。

| 字段 | 规则 |
| --- | --- |
| `timestamp` | UTC ISO-8601，毫秒 |
| `source` | `host.api`、`host.storage`、`host.node`、`host.siril`、`host.lifecycle`、`mcp.tool`、`mcp.http`、`mcp.server`；未指定来源回落 `host`，MCP 写入丢弃记为 `mcp.log` |
| `level` | `INFO`、`WARNING`、`ERROR`；由错误码类别或结果推导 |
| `event` | 稳定事件名，如 `http.request`、`operation.transition`、`node.execute`、`siril.run`、`preview.job`、`history.compact` |
| `phase` | `started` / `finished` |
| `outcome` | `succeeded`、`ready`、`failed`、`rejected`、`denied`、`cancelled`、`partial` 等 |
| 关联字段 | `trace_id`、`request_id`、`call_id`、`operation_id`、`run_id`、`node_id`、`prompt_id` |
| 其他允许字段 | `method`、`route`、`http_status`、`duration_ms`、`count`、`threshold_ms`、`stage`、`dropped` |

- 只记录允许字段；请求正文、响应正文、凭据、素材内容和任意异常文本不写入 JSONL。
- 高频只读轮询（`/storage/operations`、`/storage/lifecycle`、`/mcp`）的成功请求不记录；失败、拒绝和超过 1 秒的慢请求记录。其余请求逐条记录开始/结束。
- `logging.records_lost` / MCP `events.dropped` 保留写入丢失证据。原始 Siril 输出单独写入 `runtime/logs/siril/`，与 JSONL 采用相同保留边界。

## 诊断导出

`POST /astrophoto/v1/diagnostics/export` 仅供本机同源浏览器主动调用。请求可带 `trace_id`、`operation_id`、`request_id`、`run_id`、`since`、`until`；未提供 `since` 时默认最近 30 分钟，`operation_id` 存在时以该任务创建时间（前推 5 分钟）作为起点；范围不超过 1 天。`include_raw_output=true` 必须同时提供 `raw_acknowledged=true`。

导出 zip 包含 `manifest.json`、`host.jsonl`、`mcp.jsonl`、`errors.json`、`siril.json`、`tasks.json`、`README.txt`，以及用户选择时的 `siril/<run_id>.log`。默认导出移除绝对路径、请求/响应正文、素材内容、工作流、凭据和敏感 `details` 键；raw 选项明确提示可能包含路径和文件名。超过 25 MiB 返回 `413 DIAGNOSTICS_TOO_LARGE`，无匹配返回 `404 DIAGNOSTICS_NOT_FOUND`，生成失败返回 500 且不返回半成品。导出临时内容在内存/临时区完成后才响应，不写入业务数据库。

无法建立关联时，manifest 保留实际计数和范围，不伪造跨进程 trace；平铺的旧日志缺少字段时按实际存在的字段导出。

## 版本与支持范围

`GET /astrophoto/v1/status` 的 `compatibility` 返回 ComfyUI、Frontend 和 Siril 的检测值、支持范围及 `supported`/`unsupported`/`unverified`/`unavailable` 状态。后端优先读取 `comfyui_version.__version__` 和 `comfyui_frontend_package` 的安装元数据；Siril 使用处理 Bundle 的已验证状态。无法读取时标 `unverified`，不等于不兼容；不在范围时提示但继续加载。

当前声明范围只在对应真实环境验证后更新：本期实际验证 ComfyUI `0.46.0` 和 Frontend `1.59.6`，状态接口返回精确范围 `=0.46.0`、`=1.59.6`；Siril 目标版本为 `=1.4.5`。本机 Siril 1.4.5 CLI 已用于部分后端用例，但真实界面、全部节点效果与用户确认仍未完成，不能把 CLI 用例当作完整验收。源码中的常量不是“已验证所有补丁版本”的证明。支持矩阵变更时同步本页、状态接口和测试。

## 任务摘要

任务完整详情和摘要的保留规则见[存储任务历史](storage.md#任务历史与精简)。日志和诊断导出中的任务摘要只包含操作 ID、类型、阶段、计数、错误码和时间，不包含逐文件路径。

## 状态与未完成项

| 项 | 状态 | 承接 |
| --- | --- | --- |
| 真实 Siril 版本验收（`=1.4.5`）与真实宿主版本读取 | 部分执行：本机 1.4.5 CLI 已跑后端用例；界面与用户确认未执行 | 当前只验证 ComfyUI `0.46.0`、Frontend `1.59.6` 与部分 CLI 行为 |
| 旧日志样本的脱敏抽查与历史格式兼容 | 未执行 | 单测覆盖当前白名单与导出路径 |
| 真实宿主诊断下载与界面预览 | 未验收 | `tests/integration/test_diagnostics.py` 只覆盖隔离环境 |
| Pi CLI 经 MCP 导入、由公开 HTTP 回读判定的联调脚本 | 规划 | 现有隔离数据根、Pi JSON 输出与 HTTP 回读流程见 [MCP 模块](mcp.md#状态与未完成项) |

## 代码与测试入口

| 范围 | 入口 |
| --- | --- |
| 错误目录 | `astrophoto/core/error_catalog.py`、`astrophoto/api/errors.py` |
| 日志 | `astrophoto/system/runlog.py`、`mcp/src/astrophoto_mcp/runtime/runlog.py` |
| 诊断导出 | `astrophoto/system/diagnostics.py`、`frontend/src/features/diagnostics/DiagnosticsDialog.vue` |
| 兼容性 | `astrophoto/host/compatibility.py`、`astrophoto/system/status.py` |
| 测试 | `tests/backend/test_runlog.py`、`tests/backend/test_error_catalog.py`、`tests/integration/test_diagnostics.py`、`tests/packaging/test_error_catalog_translations.py` |
