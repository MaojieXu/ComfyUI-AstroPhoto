# 统一 JSONL 会话日志

## 当前状态

- 状态为活动。已实现三端统一日志结构，完成真实开发宿主接口核验，等待 Feature 闭环。
- 目标是用统一的 JSONL 会话日志简化 AstroPhoto 的技术日志存储，使开库故障也有可排查记录。
- 诊断 SQLite、旧查询与 ZIP 已移除。错误详情下载当前会话 JSONL，浏览器通知只上报一次。
- 本 Feature 聚焦日志存储和接入。通知出口与业务去重、素材库兼容与重建属于各自的工作范围。

## 当前需求

1. **R1 统一文件。** AstroPhoto 自己记录技术日志，改用 JSONL。后端、浏览器前端和内置 MCP 的日志进入同一文件，来源由事件字段标识。
2. **R2 按宿主启动分文件。** 以上一轮推荐方案作为本次立项的实施基线。每次 ComfyUI 宿主启动使用一个会话日志文件，页面刷新、打开多个标签页或切换工作流继续写入同一文件。
3. **R3 开库前可记录。** 日志写入独立于 AstroPhoto 素材数据库及其数据根的就绪状态。开库失败时保留实际操作、失败阶段、观察结果或原因码，以及已有的关联编号。通知继续使用开库失败回执。
4. **R4 保持轻量。** 一行一个 JSON 对象，追加写入，由宿主侧统一管理文件。沿用现有错误码、事件来源和可用关联编号。已有安全字段约束继续适用。
5. **R5 第一阶段仅记录启动。** 经用户确认，每次宿主启动使用一个文件，记录 `backend.started`、`mcp.started` 和每次前端初始化完成后的 `frontend.started`。每条包含 UTC `timestamp`、`level`、`source`、`event`、`message`，后端和 MCP 附实际就绪详情。前端时间为宿主接收上报时间。查询、ZIP、开库失败记录、续卷和自动清理留待后续。
6. **R6 开库后迁移当前会话。** 开库前写入宿主私有 `user/__astrophoto/logs/pending/`。开库后将当前 JSONL 整份移入实际数据根的 `runtime/logs/`，继续追加到原文件，移除已空的暂存目录。开库或迁移失败沿现有错误路径报告。

7. **R7 三端统一记录。** 参考 OpenTelemetry，JSONL 每行含 timestamp、severity_text、source、event_name、body 和 attributes。移除诊断 event_id、cause_event_id 和通知代次，使用实际请求、任务及追踪编号；前端通知只上报一次。

## 方案与决策

- 当前格式及接口以 R7 和诊断模块文档为准。以下保留立项期方案，记录演变过程。

- 当前实现已经由宿主汇总后端、内置 MCP 和浏览器诊断，但在数据根就绪后才挂载 SQLite。新方案沿用现有汇总入口，由宿主管理当前会话文件的追加与关闭。
- 第一阶段只接入三个启动点，开库前使用宿主的非公开 `__astrophoto/logs/pending/` 目录。同源浏览器通过固定用途的 `POST /astrophoto/v1/diagnostics/frontend-started` 上报，宿主生成事件内容和时间。内置 MCP 复用宿主内的回调方式。
- 迁移复用现有开库就绪回调及启动日志写入锁，采用项目的不覆盖重命名操作。重命名成功后切换追加路径。
- 路径建议使用 ComfyUI 用户目录下的 AstroPhoto 日志子目录。文件名建议同时包含启动时间与实例标识，避免多个宿主进程写入同一文件。确切路径和命名在实现时按宿主公开接口核定。
- 保留按来源和已有编号筛选的可能性，首版字段只覆盖实际排查所需。后台日志由统一入口接收，浏览器刷新不参与文件轮转。
- 待决定：会话文件保留期限与总量、单会话超长时的策略、日志目录不可写时的行为、旧诊断文件的处置。现有 MCP 历史搜索和精确回查、节点与任务 ZIP、Siril 原始附件和通知补报分别核对后决定是保留还是简化。立项不将现行 ZIP 契约视为已取消。
- 现行依据见[诊断模块](../../../../../docs/modules/diagnostics.md)、[HTTP 诊断契约](../../../../../docs/api/http/contracts.md#诊断)与 [MCP 契约](../../../../../docs/api/mcp/contracts.md)。日志切换后按确认的行为同步权威文档。
- [统一 SQLite 日志与 MCP 诊断](../../../abandoned/feature/2026-12-09_统一SQLite日志与MCP诊断/log.md)记录当前实现和验收历史。[旧版多进程 JSONL 轮转](../../../abandoned/bugfix/2026-12-04_日志多进程同根轮转与总量保留/log.md)已放弃，供核对历史限制。

## 验收场景

- 设备日志补充验收：真实 8188 验证设备搜索成功返回 200 且无日志，无效分页返回 422，日志包含 `device_search`、`query.limit` 和请求编号。前端及 MCP 的设备和组合增删改、相机预设新增与重复提交、删除及级联日志待验收；核对对象 ID、前后值、成员关系与请求关联。

### S0 三类启动记录（R5）

- 前置条件为单个 ComfyUI 宿主。确认后端和 MCP 已就绪，打开两个浏览器标签页，再刷新其中一个。
- 预期同一 JSONL 文件包含一条 `backend.started`、一条 `mcp.started` 和三条 `frontend.started`。每条可独立解析，已有日志查询保持当前行为。
- 当前验证部分通过。重启当前工作区的 8188 开发宿主，素材库仍为 `not_open`，MCP 状态为 `running`。宿主实际写入后端和 MCP 启动记录，模拟同源浏览器的 HTTP 上报返回 204，三类事件在同一文件中均可逐行解析。实际浏览器的多标签页和刷新待闭环验证。

### S1 同一宿主汇总多个来源（R1、R2、R4）

- 前置条件为一个运行中的 ComfyUI 实例。触发后端、浏览器和内置 MCP 各一条可辨识的记录，刷新页面并在第二个标签页触发一条记录。
- 预期同一会话文件包含这些记录，每一行可单独解析，来源和已有编号正确，浏览器操作未创建新文件。
- 当前验证未执行。待闭环确认自动化及真实宿主行为。

### S2 宿主会话隔离（R2、R4）

- 启动一个宿主并产生记录，关闭后重启并再次写入。在隔离环境补验两个同时启动的宿主。
- 预期每次启动得到独立文件，记录进入各自实例的文件，前次文件可单独读取。
- 当前验证未执行。待闭环验证重启和并发宿主场景。

### S3 业务库未就绪时记录开库失败（R3、R4）

- 以隔离的数据目录构造已登记业务库缺失或不可读的场景，启动宿主并打开 AstroPhoto 面板。
- 预期开库失败会进入本次会话日志，记录实际失败阶段与已知原因，面板仍可从错误回执显示通知。
- 当前验证未执行。待闭环验证日志路径独立性和真实宿主通知。

### S4 开库后迁移当前启动 JSONL（R6）

- 启动宿主并确认 `pending` 有本次文件。打开素材库后检查原记录和文件名，在前端初始化后检查新增记录。
- 预期原记录完整进入实际数据根的 `runtime/logs/`，后续追加落到同一文件，空的 `pending` 目录消失。
- 已在真实 8188 开发宿主验证成功路径。开库前暂存含后端和 MCP 两条记录，开库后相同文件名和记录进入数据根，`pending` 消失。模拟同源前端上报返回 204，新记录追加到迁移后的文件。迁移失败分支待闭环验证。

## 影响文件

- 2026-12-09｜新增｜`.agents/features/active/refactor/2026-12-09_统一JSONL会话日志/log.md`｜记录需求、待定事项与验收场景。
- 2026-12-09｜新增｜`astrophoto/system/startup_log.py`｜管理一个宿主运行时的 JSONL 启动文件。
- 2026-12-09｜修改｜`astrophoto/host/bootstrap.py`、`astrophoto/host/extension.py`、`astrophoto/host/mcp_runtime.py`｜装配会话日志，在后端和 MCP 就绪时记录事件。
- 2026-12-09｜修改｜`astrophoto/system/routes.py`、`frontend/src/main.ts`｜注册并调用同源前端启动上报。
- 2026-12-09｜修改｜`docs/api/http/contracts.md`、`docs/api/inventory.json`、`docs/modules/diagnostics.md`｜记录路由和写入契约。
- 2026-12-09｜构建更新｜`js/main.js`、`js/assets/main.css`｜工作树前端监听构建产物，包含当前工作树的其他前端改动。

## 关键变化

- 2026-12-10：按用户确认接入设备、组合和相机预设日志。新增 `astrophoto/equipment/change_log.py`；修改 `astrophoto/equipment/devices/{service,writes}.py`、`astrophoto/equipment/trains/writes.py`、`astrophoto/database/manager.py`、`astrophoto/api/dispatch.py`、`astrophoto/system/{log_events,runlog}.py` 与 `docs/modules/diagnostics.md`。现有预设支持创建、匹配和删除，无独立编辑入口。

- 2026-12-09：用户确认错误通知详情显示当前宿主会话 JSONL，打开时读取，下载时重新读取；移除 diagnostics_search 和 diagnostics_get MCP 工具。已接入宿主会话读取路由与通知、节点、任务详情，开库前后同源 HTTP 均返回 200。前端 typecheck、lint、设计检查与相关 Ruff 通过。真实浏览器界面、多标签页与失败分支待 Feature 闭环验证。


- 2026-12-09：按用户确认的结构化格式补充级别、来源、消息与实际详情，Ruff 通过。重启 8188 宿主并通过同源请求读回三类新格式记录。前端上报为模拟请求，真实浏览器多标签页验收待闭环。
- 2026-12-09：用户确认开库前暂存、成功后整体迁移。修改 `astrophoto/system/startup_log.py`、`astrophoto/host/bootstrap.py`、`astrophoto/host/extension.py` 和 `docs/modules/diagnostics.md`。相关 Python 文件 Ruff 检查通过。

- 2026-12-09：用户提出恢复 JSON 写入，合并 MCP、前端与后端日志，并要求单独创建 Feature。记录 JSONL 与按宿主启动分文件的实施基线。尚未实施或执行验收。
- 2026-12-09：用户确认先实现三类启动记录，每次前端初始化各记一条。新增会话写入、浏览器上报及宿主接入。前端监听构建、类型检查、lint 和相关文件 Ruff 通过，已生成并核对 API 清单。闭环时需让模拟宿主的 `folder_paths` 提供 `get_system_user_directory`，并用既有环境验证多标签页与刷新。
- 2026-12-09：确认 8188 与 8765 为同一开发宿主后完成重启。宿主提供的新前端构件包含启动路由，按同源浏览器请求验证该路由，并读回三个可独立解析的 JSONL 记录。未运行 Feature 闭环测试。

- 2026-12-09：用户确认所有错误详情按点击下载本次宿主的原始 JSONL，移除打开时的日志查询和预览。通用、任务和节点详情复用 downloadSessionLog；素材库恢复、任务重试和证据复制仍可用。修改 frontend/src/api/diagnostics.ts、frontend/src/host/dialog.ts、frontend/src/host/notify.ts、frontend/src/shared/IssueNotice.ts、frontend/src/features/storage/useStorageLifecycle.ts、frontend/src/features/tasks/taskState.ts、frontend/src/features/diagnostics/DiagnosticsDialog.vue、frontend/src/features/nodes/errors/NodeErrorDialog.tsx、frontend/src/features/nodes/errors/open.ts、frontend/src/i18n/locales/zh/sidebar.json、frontend/src/i18n/locales/en/sidebar.json、docs/modules/diagnostics.md，更新 js/main.js 和 js/assets/main.css。构建、类型检查、lint 和设计检查通过。真实浏览器、下载时追加记录、故障及开库前后的验收留待统一验收。
- 验收补充：打开错误详情时不请求会话日志。详情开启后产生新记录，点击下载得到包含新记录的 .jsonl。开库前后都下载当前宿主会话，恢复和重试留在对应详情。

- 2026-12-09：按确认范围将 RunLog 事件、前端上报和 MCP 事件写入同一会话 JSONL，Siril 有界原始输出随事件写入；删除诊断 SQLite 存储模块和旧 MCP 诊断模块，移除诊断搜索、详情和 ZIP HTTP 路由及其前端调用。素材库业务 SQLite 的任务状态保留，产品重置保留当前会话日志。修改 astrophoto/system/runlog.py、startup_log.py、log_events.py、diagnostics.py、routes.py，astrophoto/host/bootstrap.py、extension.py，astrophoto/storage/reset.py，frontend/src/api/diagnostics.ts，docs/modules/diagnostics.md、storage.md、docs/api/http/contracts.md 和 docs/api/inventory.json；删除 astrophoto/system/log_store.py、mcp/src/astrophoto_mcp/api/diagnostics.py、mcp/src/astrophoto_mcp/tools/diagnostics.py。Ruff、前端 typecheck、lint、监听构建与 API 清单生成通过。未运行 Feature 闭环测试；8188 未发现监听，未完成真实宿主重启和验证。开库前后、并发写入、重复通知、重置、Siril 输出及失败分支待统一验收。

- 2026-12-09：更新 JSONL 测试，替换 SQLite 写入及已移除查询/ZIP 接口相关断言，覆盖并发写入、迁移、Siril 输出、失败归并、HTTP 同源下载、错误去重、节点预览、MCP、状态及安静查询。修改 tests/backend/test_runlog.py、tests/integration/test_diagnostics.py、test_http_dispatch.py、test_mcp_runtime.py、test_library_mcp.py、test_preview_result_routes.py、test_status_api.py、test_runlog_quiet.py、mcp/tests/runtime/logging/test_http_logging.py、frontend/tests/components/Diagnostics.test.ts、frontend/tests/host/api.test.ts。相关 Python 测试 45 项通过，前端浏览器测试 15 项通过；根测试收集 1260 项成功。未执行全量测试和真实宿主/UI 验收。

- 2026-12-10：完成 R7。后端统一事件校验和格式化，前端移除代次、补报和诊断编号，内置 MCP 通过宿主写入并使用请求、追踪或调用编号。真实开发宿主已重启；开库前后同一文件，前端启动和信息通知由 HTTP 模拟上报，开库后下载解析 17 条六字段记录。真实 MCP 发起缺失项目的只读查询，MCP 工具、MCP HTTP 和后端 HTTP 记录具有同一请求编号及追踪编号。Ruff、前端 typecheck、lint、监听构建及 API 清单生成通过。旧自动化断言、真实前端操作与失败分支按 Feature 闭环验证。
- 影响范围：astrophoto/api、assets、host、storage、system、workflow 的诊断生产和回执，mcp/src/astrophoto_mcp/api、operations/library、runtime 的日志与错误适配，frontend/src/api、features、host、shared、i18n、main.ts 的上报与错误详情，以及 docs/api/inventory.json、docs/api/README.md、docs/api/http/contracts.md、docs/modules/diagnostics.md、docs/modules/frontend.md、前端构建产物。

- 2026-12-10：按用户确认的错误日志可定位规则，补充 HTTP 模型校验位置、字段和类型；普通非原生 GET 的快速成功请求静默，MCP server 事件改为 system 发起。修改 astrophoto/api/contract.py、astrophoto/api/dispatch.py、astrophoto/system/log_events.py、astrophoto/host/mcp_runtime.py、docs/modules/diagnostics.md。Ruff 和差异格式检查通过；真实宿主模拟无效上报已记录 area 校验失败，开库及 MCP 启动已验证。原前端 422 根因、重启前已有页面的开库前查询、后台轮询故障归并仍待处理；未执行 Feature 闭环测试。

- 2026-12-10：按日志可定位性目标补齐 astrophoto/api/dispatch.py、astrophoto/system/{schemas,diagnostics,log_events,runlog}.py、frontend/src/api/{client,failureReporting,storage}.ts、frontend/src/features/storage/useStorageLifecycle.ts、docs/modules/diagnostics.md、docs/api/{http/contracts.md,inventory.json}。校验失败保留具体条件，前端报告区分超时、JSON 和响应结构，任务轮询归并连续服务端故障，宿主重连后重新确认素材库就绪。Ruff、前端类型检查和 lint 通过。待继续核对其余生产点与真实宿主日志。

- 2026-12-10：导入前核验新增画布握手结果，开库 HTTP 202 明确记录已受理；失败日志标明已知证据和缺失项。补充 docs/support/astrophoto-bug-report/SKILL.md 并通过技能校验。清空 dev-home 后重启 8188，真实浏览器记录 frontend.started，开库成功，全部记录仍为六字段。仍可复现前端上报 422，具体校验为 extra_forbidden；待进一步区分旧客户端与当前构件。

- 2026-12-10：持续 422 已定位到旧请求携带 body.event_id，当前 8188 提供的前端构件无此字段。已刷新浏览器记录 frontend.started，该页面控制台未见前端上报错误；宿主同期仍收到其他带旧字段的请求，具体旧客户端来源待核对。诊断拒绝记录保留受控旧协议字段名及校验类型，不记录字段值。新会话 31 条均符合六字段。

- 2026-12-10：导入前诊断目标补齐旧诊断字段拒绝、诊断下载/写入失败的具体阶段、开库异常的安全系统证据，以及前端固定入口的超时/解码上下文。影响 astrophoto/api/contract.py、astrophoto/storage/lifecycle.py、astrophoto/system/{diagnostics,log_events,routes,runlog,schemas,startup_log}.py、frontend/src/api/{client,failureReporting}.ts、docs/api/{http/contracts.md,inventory.json}、docs/support/astrophoto-bug-report/SKILL.md 与构建产物。隔离模拟 EACCES；最终清空 dev-home 后启动真实宿主，刷新真实浏览器，素材库 ready，七个导入前只读入口均 200。真实导出 25 条 JSONL，三端均有记录，保留全部五个开库阶段，终态均有结果，失败均有阶段和原因。环境中的旧上报仍按明确原因拒绝；未运行 Feature 闭环全量测试。

- 2026-12-10：修正画布连接关闭时的 HTTP 慢请求误报（astrophoto/api/dispatch.py）。清空 dev-home 后再次重启并刷新真实浏览器，最终导出为 astrophoto-20261210T065342Z-df6a5ab0-e4b2-47be-b629-c1603385b9af.jsonl。抽取 29 条，三端齐全，全部五个开库阶段，三个成功握手，无画布 HTTP 慢请求误报，无结构或结果缺项。七个导入前只读入口均 200。四个旧上报明确标注退役字段，原请求仍被拒绝。

- 2026-12-10：返工补充 astrophoto/host/bootstrap.py、astrophoto/system/{log_events,runlog}.py 的会话日志迁移结果，astrophoto/storage/lifecycle.py 的开库终态耗时。Ruff 通过，8188 重启后实测迁移成功与开库耗时 93 ms。422 实际发送方、完整启动阶段、恢复关联、通知确认和最终清空重验仍待处理。

- 2026-12-10：按用户确认，在现有 http.request 白名单中补充存储位置、缓存限额及预览设置的安全提交字段；不新增事件、不记录路径或完整请求正文。Ruff 与源码编译检查执行；业务测试按 Feature 闭环阶段补齐，真实界面操作与日志样本待验证。

- 2026-12-10：存储位置日志增加新增、移除、修改及策略操作意图；顺序记录最多 32 个 ID、总数与截断标记，容量记录目标 ID 和提交值。接口参考与日志规则已更新；Ruff、前端 typecheck/lint 与监听构建通过，重启 8188；业务测试及真实操作验收留待闭环。

## 归档记录（2026-12-10）

- 归档日期与去向：2026-12-10，`active/refactor/2026-12-09_统一JSONL会话日志` → `completed/refactor/2026-12-09_统一JSONL会话日志`。归档前状态：活动；三端统一日志结构已实现，真实开发宿主接口核验完成，等待 Feature 闭环。。
- 目标与当前方向：用统一 JSONL 会话日志替换诊断 SQLite，使开库故障也有可排查记录；该方案就是当前实现，仍属现行诊断方向。
- 已完成与证据：已删除诊断 SQLite、旧查询与 ZIP，新增六字段 JSONL 与 `astrophoto/system/log_events.py` 注册表，三端统一写入；R7 于 2026-12-10 完成，真实开发宿主重启后核验开库前后同一文件、MCP 与 HTTP 记录同请求编号。详见本日志「关键变化」。
- 未完成与已知问题：Feature 闭环测试与真实宿主失败分支验收未完成：开库前后、并发写入、重复通知、重置、Siril 原文输出与各失败分支。
- 未执行验证：未执行全量测试、真实浏览器界面、多标签页与失败分支验收。
- 承接：启动阶段的日志审核由 `completed/refactor/2026-12-10_启动前日志审核修复` 继续；其余未覆盖面后续承接待定。
