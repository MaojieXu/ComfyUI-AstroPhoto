# 全业务错误通知与日志接入

## 当前状态

- 2026-12-09 收尾：画布与执行保留原生 HTTP 状态和结构，补齐证据；通知自动补报、产品重置代次隔离、逐项导入证据和后台典型入口归并已实施。[收尾实施与验收](report-04-closure.md)记录真实宿主与 MCP 证据。按用户要求归档当前实现。原详表 201 组逐项核销和用户界面确认未完成，后续承接位置待确定。

- 前三轮的生产入口盘点及实施证据见[盘点报告](report-01-integration-audit.md)、[实施报告 02](report-02-implementation-and-verification.md)与[实施报告 03](report-03-implementation-and-verification.md)。第三轮末登记的缺口以[收尾报告](report-04-closure.md)中的最新结果为准。
- 当前范围已确认：优化除 Siril 专属链路外，AstroPhoto 所有生产入口的错误和日志写入。既有 Pi 调查是历史快照，实施前按当前代码重新核对。
- 依赖[统一 SQLite 日志与 MCP 诊断](../../../abandoned/feature/2026-12-09_统一SQLite日志与MCP诊断/log.md)提供存储、查询、导出、共用接入契约及 Core 五节点示例。本 Feature 负责现有业务逐项接入和覆盖验收。

## 当前需求

- R1 全量覆盖 AstroPhoto 非 Siril 生产入口的前端提示、后端错误及诊断证据。每条业务线的全部错误路径均适用 R2–R5，包括跨模块传播、底层故障、未预见异常及后续新增路径。下表用于定位业务入口，所列内容是示例。表中未单列的生产入口、操作或错误分支同样纳入。提取文件（Extract）沿用 S6 试点记录并继续适用本要求；Siril 专属节点、配置、CLI、处理、预览和结果发布不纳入，共享入口按非 Siril 调用纳入。

| 业务线 | 代表性入口与操作（非穷举） |
| --- | --- |
| 数据库 | 业务库初始化、连接、查询、事务、完整性检查、恢复与关闭 |
| 存储 | 数据根、存储位置、容量、缓存、迁移、重置及生命周期 |
| 素材与导入 | 素材登记、文件定位、导入预检、复制导入、浏览器直传和素材管理 |
| 项目与校准 | 项目和目录、素材关联、子帧组、校准素材及绑定 |
| 设备 | 设备资料、设备组合、成员、拍摄预设及设备快照 |
| 后台任务 | 导入等任务的受理、进度、部分完成、失败、取消和回执 |
| 其他 Core 节点 | 导入文件、导入文件夹、汇集文件、结果入库 |
| 工作流与画布 | 工作流文件、画布连接与命令、节点执行、队列和运行回执 |
| 本地预览 | Core 节点的文件检查、预览生成、缓存及预览交互 |
| 宿主与扩展 | 扩展装配、启动、关闭、路由注册及运行状态 |
| HTTP 与前端 | 请求校验、授权、响应解析、网络连接、页面操作及通知 |
| MCP | 宿主连接、工具调用、参数校验、任务回执及错误回传 |
| 日志与诊断 | 日志写入、查询、导出、诊断库不可用及证据缺失 |

- R2 具体错误与即时反馈。已知原因直接写明；根因尚未确认时写明操作、阶段、实际观察、缺失证据与可用关联编号。各层不得用 `unknown` 或同义兜底代替具体信息。中英文前端沿用现有通知出口，同一故障只主动提示一次；ComfyUI 自有通用提示与 AstroPhoto 节点内详情均保留。
- R3 统一写入 SQLite 诊断库。所有非 Siril 错误分支均须提供具体证据并接入现有写入链路。诊断库可用时，按 R6 决定独立写入、归并或关联现有事件。日志保留操作、阶段、错误码或原因码、脱敏观测和实际编号；范围内的业务运行、关键阶段和实际呈现的独立业务通知也按 R6 记录。未入队或未持久化的事件不得宣称可查。
- R4 双向回查与独立反馈。Agent 通过 MCP 按运行查通知，按通知查关联运行和已知原因。节点与任务详情可查证据和导出。前端显示和复制排查信息须独立于 SQLite 诊断库的读写。诊断库不可用或写入失败时，前端仍须显示并允许复制当前错误的具体原因、失败阶段及可用关联编号。根因尚未确认时，显示并允许复制已知事实及缺失的证据。
- R5 验收覆盖。根据同一版本的生产注册表核对全部非 Siril 入口，逐项核销范围内的遗留问题，分别登记自动化、真实宿主和用户预览。
- R6 统一日志写入标准。所有非 Siril 入口遵循[日志写入标准](../../../../../docs/modules/diagnostics.md#日志写入标准)，包括主动只读慢查询默认 ≥ 1 秒，以及后台持续同因故障首次写入、重复归并、恢复另记。

## 方案与决策

- [Pi Agent 最终实施交接指南](guide_prompt.md#当前任务实施全业务错误通知与-sqlite-诊断接入) 给出实施边界、并行委派条件、集成顺序及交付验收。用户授权 Pi 在高可信、无产品抉择、文件边界清楚时调用 Subagent 实现。

- [非 Siril 错误事件适配清单](event-adaptation-inventory.md) 汇总各业务线的现有错误路径、事件归属、缺口和建议验收。详表中的建议名称及字段待实施时核对登记。该清单作为实施及验收导航，未列错误路径继续适用 R1–R5。

- 先用生产路由、MCP 工具注册、节点声明、后台任务和前端操作入口建立接入矩阵。每行记录「操作及生产入口｜场景｜错误码和阶段｜日志写入所有者｜通知位置和去重依据｜关联编号｜测试入口、结果与未覆盖原因」。共享包装覆盖入口，领域层补充掌握的阶段、原因和安全证据。
- 恢复[节点失败单次提示与节点内错误详情](../2026-12-06_节点失败单次提示与节点内错误详情/log.md)。沿用宿主短提示、节点内详情和归属验证，补查后台工作流、当前图切换、窄布局和语言切换。自由文本降级与详情查询使用新版契约。
- 恢复[错误码与契约一致性](../../refactor/2026-12-06_错误码与契约一致性/log.md)。核对非 Siril 的条件分支错误码门禁、`StorageError` 契约、`ErrorSpec.public` 消费者与日志结果值。原 JSONL 验收按 SQLite 投影重写；Siril 遗留项留在原记录。
- [画布错误体契约](../../research/2026-12-09_前后端总体验收/sources/2026-11-27_画布错误体与通用错误封装差异写入文档/log.md)和[存储通知预览验收](../../research/2026-12-09_前后端总体验收/sources/2026-12-05_存储界面状态与通知的用户预览验收/log.md)保持暂缓，引用其证据与用例并按当前代码核对。
- Core 五节点验收复用基础 Feature 的已验证证据。Pi 报告保留原始范围和结论；实施矩阵按当前范围筛选并补齐遗漏入口。

- 用户已确认的通知样式及 MCP 回查要求见[错误通知与 MCP 回查方案](notification-plan.md)。R1–R6 是实施与验收口径，旧审查中的待定项及数据是历史快照。事件与字段的具体登记仍按实施结果核对。
- [需求冲突处理与代码示例](error-log-examples.md) 提供当前写法、已知实现差距及无需新增事件的接入示例。

## 验收场景

### S7 写入、静默与故障归并（R3、R4、R6）

- 主动普通只读成功且低于 1 秒时无新增事件；成功且达到默认阈值时仅一条成功终态，保留耗时。另验证失败、超时、明确审计及按类型定义的阈值例外。
- 对同一任务依次触发受理、无变化的成功轮询、重复的同因轮询失败、恢复、实际终态。核对首次事件、归并次数及时间、恢复关联和真实终态；改变目标或原因、恢复后再失败时，形成新故障。同一故障被多层转述或通知重复渲染时，不重复记主故障。注入独立收尾失败时，分别保留业务结果和关联故障。
- 关闭诊断库重复相同业务故障，验证前端仍可显示并复制具体原因和可用编号。本轮登记标准，运行验收待实施。
- 第二轮：导入收尾改为「终态先持久化、清理失败另记并标 `cleanup_pending`」，新增后端用例；通用归并与恢复接口仍未落地，重复轮询与 1 秒阈值的真实运行未验证。
- 第三轮：同一故障不再产生两条主故障——任务终态 `operation.transition` 用工作线程提供的阶段与原因写主故障，`operation.attempt` 改为 `propagated` 并引用该事件，新增后端用例。持续同因失败的通用归并、恢复另记与真实轮询仍未实施。

### S1 生产入口覆盖（R1、R5）

- 盘点完成后对照实际生产注册与调用链核查矩阵。每项都有通知与日志决策、关联编号和验收证据或明确的未覆盖原因。两个恢复记录的遗留问题逐项核销。
- 第二轮仅核对并修改共享边界与指南优先分支，未逐项核销 201 组详表。已完成项的入口、证据和剩余问题见[实施报告](report-02-implementation-and-verification.md#覆盖结论)；其余业务线保留未覆盖原因。
- 第三轮按业务线推进：数据库与存储、素材/导入/项目/校准、设备三条线在知道阶段的分支补 `FailureEvidence`，由共享 HTTP/任务出口写主故障；预览线补充解码、渲染、缓存准备/发布与关闭阶段。每条线的已适配分组、跳过项和未登记原因码见[实施报告 03](report-03-implementation-and-verification.md#覆盖结论)。画布与执行属 native 路由，证据当前无消费方，未改代码。
- 静态盘点：已按 HEAD `d34dfa12`、02:05–02:20（UTC-06:00）可读源码完成接入矩阵，见 [报告 01](report-01-integration-audit.md) §3；未运行任何入口、测试或构建。

### S2 通知和详情（R2、R4、R5）

- 在隔离环境触发开库失败、节点失败及直接导入部分失败，并重复投递同一回执。反馈立即出现且仅主动提示一次，详情说明实际阶段，切换语言和工作流后仍归属正确。
- 已有组件测试覆盖 UTF/存储/任务通知去重与语言切换；本轮未新增通知持久化或复制 UI。真实宿主仅验证了 HTTP 错误信封与 MCP 回查，用户预览未执行。
- 第三轮：`notifyHost` 在呈现时上报 `notification.presented`，同一逻辑通知（含语言重绘）复用同一事件号；任务、存储、共享通知详情与节点错误对话框提供「复制排查信息」，内容含错误码、阶段、原因码与可用编号；`errors.unknown` 兜底删除，未登记错误码改说明阶段与原因码。组件测试与真实宿主已验证上报、去重与回查；用户预览仍未执行。

### S3 按编号追踪（R1、R3、R4）

- 在诊断可用的隔离环境触发领域失败、MCP 传播、任务接受后失败及浏览器本地故障。用户和 AI 能通过实际编号查到同一主故障及关联记录，成功且状态无变化的轮询保持静默。
- 当前验证未执行。计划通过 HTTP、MCP 和任务集成测试验证。
- 第三轮：真实宿主与内置 MCP 已按 `event_id`、`operation_id` 回查到同一条 `notification.presented`，`scope=notifications` 搜索与默认故障搜索互不混入；真实业务失败与通知交叉回查、任务接受后失败的运行验收仍未执行。

### S4 诊断不可用及脱敏（R2、R3、R4）

- 在隔离环境中分别验证诊断库可用和不可用。可用时核对错误事件已写入 SQLite 并可按编号查询。不可用时触发同一业务故障，核对前端仍显示具体原因，且复制内容包含同一原因和可用关联编号。恢复后核对通知、查询和默认导出中的敏感信息处理。
- 诊断可用：真实宿主按 `event_id` 与 `request_id` 均查到同一条 HTTP 主故障，MCP `diagnostics_get` 也可回查原生拒绝与工具失败。诊断不可用：本轮在重建前观察到 `RECOVERY_REQUIRED` 与 `root_not_verified`，未执行前端复制验证。
- 第三轮：私有镜像拒绝现已返回阶段/原因与（可记录时）`event_id`，并按方法与路由模板归并限频；已用真实宿主验证通知写入与脱敏投影，但诊断不可用时仍只在自动化层验证，真实宿主未注入。

### S5 已知原因与证据缺失（R2、R3、R5）

- 在各共享错误出口及有独立处理逻辑的入口触发已知业务拒绝、异常未登记、缺词条、无回执断连及响应解码失败。用户提示与日志都保留实际操作、阶段和观测证据；已知原因直接描述，未确认时列出缺项，有编号时能查到对应故障。无 `unknown` 类兜底。
- 共享 HTTP/MCP 出口已保留阶段和原因；前端 `errorText` 的 `errors.unknown` 兜底仍在，属未完成项。真实宿主验证了输入错误、原生拒绝和 MCP 工具错误。
- 第三轮：`errors.unknown` 与 `displayError` 的 `unknown` 码已删除，未登记错误码与缺失证据使用具体文案并附可复制事实。

### S6 首轮提取文件节点（R1、R2、R3、R4）

- 按实际执行顺序覆盖结果作用域、存储连接、输入目录、文件选择、逐项核对、暂存准备、复制及复查、发布、暂存清理、返回结果，以及用户中断、存储关闭和未预见异常。分别验证单选及多选成功输出。
- 错误详情和复制信息从宿主错误回执取得具体原因和适用的缺失数量，即使诊断库不可用也可读。核对输入目录缺失、选中项在执行前缺失、复制或校验时找不到文件三者分别留下实际阶段和证据；诊断可用时按运行与执行节点编号查到对应事件。宿主原生中断保留中断语义。
- 业务代码已实施，验证范围如下。
  - 2026-12-09 补充验收：`tests/nodes/test_extract_failures.py` 19 项通过，覆盖选择、目录、阶段异常映射及单双文件输出；`tests/nodes/test_sources.py` 2 项通过；节点详情组件测试 12 项通过，其中模拟诊断导出失败后仍可显示并复制缺失原因和运行编号。该组件替身不等于诊断库实际故障注入，实际宿主不可用场景、全部底层故障注入及用户预览未完成。
  - 代码检查通过：Ruff（受影响 Python 文件）、前端类型检查、lint 和监听构建。
  - 隔离开发宿主 8188 已重启。真实运行验证本地目录路径被拒绝时回执包含 `resolve_source/source_path_invalid`；子目录存在且缺少 1 个已选文件时回执包含 `resolve_selection/selected_files_missing/1`。HTTP 与内置 MCP 都按运行 `0736878a-4c9b-40c5-83e0-70d2737079c9` 和执行节点 `1` 读到主事件 `af302774-2d67-449c-bf96-c73107f6c2bb`，`missing_count=1`。该样本的诊断库可用；全分支自动化、诊断不可用注入及用户界面预览仍待闭环。

## 影响文件

- 2026-12-09｜新增｜[事件适配总表](event-adaptation-inventory.md) 及同目录 8 份 `events-*.md`｜记录生产错误分支、现有证据、拟适配事件及验收条件。

- 2026-12-09｜新增｜`.agents/features/active/feature/2026-12-09_全业务错误通知与日志接入/log.md`｜登记接入及验收范围。
- 2026-12-09｜移动｜`.agents/features/paused/feature/2026-12-06_节点失败单次提示与节点内错误详情/` → `.agents/features/active/feature/2026-12-06_节点失败单次提示与节点内错误详情/`｜恢复日志和附件。
- 2026-12-09｜移动｜`.agents/features/paused/refactor/2026-12-06_错误码与契约一致性/` → `.agents/features/active/refactor/2026-12-06_错误码与契约一致性/`｜恢复日志和附件。
- 2026-12-09｜修改｜`.agents/features/active/feature/2026-12-06_节点失败单次提示与节点内错误详情/log.md`｜登记承接和核对事项。
- 2026-12-09｜修改｜`.agents/features/active/refactor/2026-12-06_错误码与契约一致性/log.md`｜登记承接并修正来源链接。
- 2026-12-09｜修改｜`docs/README.md`｜更新入口。
- 2026-12-09｜新增｜`.agents/features/active/feature/2026-12-09_全业务错误通知与日志接入/report-01-integration-audit.md`｜生产入口、通知、编号和 MCP 回查接入矩阵。
- 2026-12-09｜修改｜`.agents/features/active/feature/2026-12-09_全业务错误通知与日志接入/log.md`｜登记报告、调查范围、缺口、待确认项和影响文件。

- 2026-12-09｜新增及更新｜`.agents/features/active/feature/2026-12-09_全业务错误通知与日志接入/notification-plan.md`｜记录用户决定与核对后的接入方案。
- 2026-12-09｜新增｜`astrophoto/workflow/execution/extract_failures.py`、`frontend/src/features/nodes/errors/extractErrorText.ts`｜提取阶段和宿主错误证据投影、双语展示。
- 2026-12-09｜修改｜`astrophoto/workflow/execution/inputs.py`、`astrophoto/workflow/node_definition.py`、`astrophoto/system/log_events.py`、`extension/core/_dependencies.py`、`extension/core/nodes/extract_files.py`｜提取各阶段和节点错误回执、日志及中断。
- 2026-12-09｜修改｜`frontend/src/features/nodes/errors/state.ts`、`frontend/src/features/nodes/errors/register.tsx`、`frontend/src/features/nodes/errors/NodeErrorDetails.tsx`、`frontend/src/features/nodes/errors/NodeErrorDialog.tsx`、`frontend/src/i18n/locales/en/sidebar.json`、`frontend/src/i18n/locales/zh/sidebar.json`、`js/main.js`｜按结构化证据显示和复制原因。
- 2026-12-09｜修改｜`docs/modules/diagnostics.md`、`.agents/features/active/feature/2026-12-09_全业务错误通知与日志接入/log.md`｜登记宿主错误附带证据的合同和首轮范围。

- 2026-12-09｜修改｜`astrophoto/api/contract.py`、`astrophoto/api/dispatch.py`、`astrophoto/api/errors.py`｜输入适配、错误信封证据字段、原生失败声明与统一请求号。
- 2026-12-09｜修改｜`astrophoto/assets/imports/service.py`、`astrophoto/workflow/preview/file_chain.py`、`astrophoto/host/mcp_runtime.py`｜导入收尾终态、预览锁上限、MCP 路由拒绝证据。
- 2026-12-09｜修改｜`mcp/src/astrophoto_mcp/runtime/runlog.py`、`mcp/src/astrophoto_mcp/api/{errors,library/errors,library/client,equipment/client}.py`｜工具回执终态与编号保留。
- 2026-12-09｜修改｜`frontend/src/api/client.ts`、`frontend/tests/components/ErrorBoundaries.test.ts`、`js/main.js`｜前端保留诊断编号与阶段。
- 2026-12-09｜修改｜`tests/backend/{test_source_scan,test_preview_display,test_projects,test_catalog_query_contract}.py`、`tests/integration/{test_http_dispatch,test_storage_api}.py`、`mcp/tests/runtime/logging/test_runlog.py`｜新增与适配用例。
- 2026-12-09｜修改｜`docs/api/README.md`、`docs/modules/{diagnostics,mcp,storage,workflow}.md`｜同步错误信封、MCP 回执终态、导入收尾和预览锁契约。
- 2026-12-09｜新增｜`.agents/features/active/feature/2026-12-09_全业务错误通知与日志接入/report-02-implementation-and-verification.md`｜实施、检查与真实宿主证据。

- 2026-12-09｜修改｜`astrophoto/system/{log_events,schemas,log_store,diagnostics,routes}.py`、`astrophoto/api/routes.py`、`astrophoto/storage/operations.py`、`astrophoto/storage/aggregation.py`｜通知事件与上报路由、搜索范围、私有镜像拒绝证据、任务失败证据链。
- 2026-12-09｜修改｜`astrophoto/database/manager.py`、`astrophoto/storage/{lifecycle,reset,config,manager,cache,capacity,notices,operations,locations,runtime}.py`、`astrophoto/assets/**`、`astrophoto/equipment/**`、`astrophoto/workflow/preview/{file_chain,file_cache,frames,stretch,routes}.py`｜三条业务线与预览各阶段附带 `FailureEvidence`。
- 2026-12-09｜修改｜`mcp/src/astrophoto_mcp/{api/diagnostics.py,tools/diagnostics.py}`｜诊断搜索增加 `scope`。
- 2026-12-09｜新增及修改｜`frontend/src/api/notificationReporting.ts`、`frontend/src/host/{notify.ts,dialog.ts}`、`frontend/src/i18n/errorText.ts`、`frontend/src/i18n/locales/{zh,en}/sidebar.json`、`frontend/src/shared/{Feedback.tsx,IssueNotice.ts}`、`frontend/src/features/{tasks/taskState.ts,tasks/TaskPanel.vue,storage/useStorageLifecycle.ts,nodes/NodesPage.tsx,nodes/errors/{open.ts,NodeErrorDialog.tsx},sidebar/McpIndicator.tsx}`、`js/main.js`｜通知上报、具体错误文案与复制排查信息。
- 2026-12-09｜修改｜`tests/integration/{test_diagnostics,test_mcp_runtime}.py`、`tests/backend/{test_storage_failure_evidence,test_preview_display}.py`、`tests/integration/test_preview_result_routes.py`、`tests/nodes/test_sources.py`、`frontend/tests/components/{Localization,ErrorBoundaries,TaskPanel,NodeErrorDetails,SidebarNavigation,DirectImportRecovery}.test.ts`、`frontend/tests/components/NotificationReporting.test.ts`｜新增与适配用例。
- 2026-12-09｜修改及新增｜`docs/api/{inventory.json,http/contracts.md,mcp/contracts.md}`、`docs/modules/{diagnostics,frontend,mcp,storage}.md`｜通知事件、搜索范围、私有镜像拒绝与任务主故障契约。
- 2026-12-09｜新增｜`.agents/features/active/feature/2026-12-09_全业务错误通知与日志接入/report-03-implementation-and-verification.md`｜第三轮实施、检查、真实宿主与 MCP 证据。

## 关键变化

- 2026-12-09 更新 `guide_prompt.md`，将当前任务切为正式实施与闭环验收，并保留初次只读调查说明。

- 2026-12-09 完成需求一致性核对：统一覆盖与归并、成功读与自动轮询、通知与主故障归属、未入库时的可复制证据。新增 [代码示例与决策表](error-log-examples.md)；生产代码和运行验收不在此次文档修订内。

- 2026-12-09 用户确认统一写入标准，登记 R6、S7 与长期诊断契约。

- 2026-12-09｜新增｜[第三轮补充审查](events-10-followup-audit.md)｜保留用户提供的 47 项审查陈述，复核关键源码，记录交叉项和待验收事项；事件总表已链接。

- 2026-12-09｜新增｜[第二轮补充审查](events-09-uncovered-branches.md)｜登记 23 个增补项并从事件总表链接。保留原 201 组和 129 条 HTTP 路由分母。复核明确 `require()` 跳过内容检查，不能把 `WORKSPACE_PARTIAL` 认定为每个写入入口可达。

- 2026-12-09 并行静态核对 13 条业务线，详见[事件适配总表](event-adaptation-inventory.md)。覆盖入口用当前清单对照，语义相同的错误出口合并登记；保留尚待逐入口核对或真实运行验证的缺口。本轮未修改生产代码或运行故障注入。

- 2026-12-09 用户明确要求所有非 Siril 错误分支写入 SQLite 诊断库，并要求诊断库不可用时前端仍可显示和复制具体原因。更新 R3、R4 与 S4。

- 2026-12-09 用户确认将全部 13 条业务线逐项列入 R1，并明确清单只作导航。业务线内及清单未单列的非 Siril 错误路径均适用 R2–R5 的具体错误、日志写入、回查和验收要求。

- 2026-12-09 用户确认第一轮仅实施「提取文件」，覆盖该节点全部执行分支；诊断库暂不可用时仍显示具体原因。提取节点选择性启用结构化宿主错误摘要，从现有错误事件取事实，复用现有节点和详情入口。

- 2026-12-09 用户确认范围扩展至所有非 Siril 部分的错误与日志写入。重复导入只作为错误说明的例子，不是本 Feature 的单独需求。更新本 `log.md` 和同目录 `notification-plan.md`，旧调查报告保留为历史证据。

- 2026-12-09 用户确认建新版，恢复两项并双向关联。业务代码尚未实施，验收待执行。
- 2026-12-09 文档导航检查 4 项通过。两份恢复附件的 SHA-256 与移动前一致，旧目录的剩余命中为历史记录及移动台账。未运行任何业务验收。

- 2026-12-09 新增 [Pi Agent 调查指南](guide_prompt.md)，交接生产入口、通知和 MCP 回查的只读盘点。影响文件为 `.agents/features/active/feature/2026-12-09_全业务错误通知与日志接入/guide_prompt.md`。调查报告待执行。
- 2026-12-09 完成只读接入盘点，新增[生产入口运行、通知与 MCP 回查盘点](report-01-integration-audit.md)。清点 143 条 HTTP RouteSpec、71 个节点、73 个 MCP 业务工具、2 个诊断工具和 9 个前端区域；按 14 个业务入口给出运行记录、通知出口、编号与建议接入点。调查期间基础 Feature 正由其他 Agent 修改，报告以 08:08Z–08:10Z 源码快照为准。未运行真实宿主、测试、构建或 CLI。
- 2026-12-09 报告确认的主要缺口：通知无持久化表；前端丢弃 `error.event_id` 且无统一复制排查信息；任务未区分 partial/unconfirmed；直接导入不写 `operation.*`；native 路由错误丢失真实 code；`OPERATION_UNCONFIRMED` 等 5 个登记码及新码词条缺失；`DiagnosticsDialog` 仍发 `operation_id/run_id`，与 `ExportRequest` 的 `selector` 不兼容；`node_definition.py` 缺少三个辅助函数，当前节点事件链不可执行。待用户确认通知存储模型、成功同步写是否建运行记录、复制字段范围、native 路由改造方式和 `rate` 命名。
- 2026-12-09 并联运行以 HEAD `d34dfa12`、08:05Z–08:17Z 快照完成同目录只读盘点，结论写入[报告附页](report-01b-audit-addenda.md)：实测 `route_specs()` 129 条 + Siril 15 条 = 144 条 HTTP、77 个 MCP 工具注册、71 个节点；补充验证 `FrontendReportResponse` 缺 `request_id`（模型级复现）、`storage.reset` 失败回执无 `event_id`、重置期事件被 `detach` 丢弃、两处测试仍锁定旧 JSONL/ZIP 契约、客户端丢弃 `event_id` 与 `X-Request-ID`、5 个登记码缺中英文词条。未运行宿主、测试、构建或 CLI。
- 2026-12-09 影响文件：新增 `.agents/features/active/feature/2026-12-09_全业务错误通知与日志接入/report-01b-audit-addenda.md`；修改同目录 `log.md`。
- 2026-12-09 并行写入已收束：两个 Agent 同时向 `report-01-integration-audit.md` 写入，08:16Z 该路径由另一运行的完整矩阵覆盖；本轮结论改置[报告附页](report-01b-audit-addenda.md)，正式矩阵以 `report-01-integration-audit.md` 为准。上一条「`node_definition.py` 缺少三个辅助函数」是 08:11Z 的中间态，08:13Z 已补齐（`node_definition.py:275-320`），不应作为现行缺陷引用。
- 2026-12-09 本轮待确认项：业务域是否增加非失败业务事件；直接导入是否并入 `operation.*`；native 路由补 `request_id` 到响应体还是改前端读 `X-Request-ID`；「复制排查信息」字段与脱敏范围；`SIRIL_GUI_ONLY` 归类。另：通知目前**没有**持久化结构（`log_store.py` 仅 `log_events/log_attachments/log_meta`），与 notification-plan 的「通知可回查」要求存在设计缺口，需用户确认存储模型。
- 2026-12-09 审计方交付：`report-01-integration-audit.md` 现内容为 HEAD `d34dfa12`、02:05–02:20（UTC-06:00）快照的矩阵，分母为 HTTP 约 141 条注册路由、73 个 MCP 工具（含 2 个诊断工具）+ 4 个发现入口、5 个 Core 节点与 Siril Bundle、2 类任务、6 类前端通知出口；缺口分层见报告 §5，待确认项见 §6（含新增的通知持久化与容量两项）。上文 08:12Z–08:16Z 的并行条目登记了另一套分母（143/144 与 71/77）且称已写入同名报告，但本目录该文件当前只含审计方内容；实施前需用户确认保留哪一版矩阵，避免两份并存。
- 2026-12-09 并入附页后修正三处：HTTP 分母改为「静态 141 / 实测 144」双向注明；`storage.reset` 失败的事件号实际不会进入 `reset.error`（`lifecycle.py:398-410` 先于 `:441-455`），原报告行已改正；补记重置窗口 `bind(None)` 丢事件且不计入 `logging.records_lost`（`bootstrap.py:69-71`、`runlog.py:216-231`）。报告已链接[附页](report-01b-audit-addenda.md)，两者口径差异已在附页 §3 对齐：正式矩阵以 `report-01-integration-audit.md` 为准，复现数据以附页为准。附页由并行运行创建，其影响文件条目待其自行登记，本轮不代录。
- 2026-12-09 复核两份调查。保留现有主矩阵与附页。当前版本三个诊断响应模型通过本地模型校验，两份测试已改写为新契约，未运行测试或宿主。将通知记录、成功业务运行、直传、native 编号、开库失败与重置列入简报，旧快照断言不作为当前版本状态。
- 2026-12-09 实施共享边界与指南优先分支。新增操作：输入适配层把非字符串路径/非整数修订号映射为 `INVALID_REQUEST`；HTTP 错误信封附 `error.event_id`、`error.stage`、`error.reason_code` 与 `X-Request-ID`；原生 `/mcp`、`/mcp/retry` 拒绝记录真实码并返回标准信封；MCP 工具回执按 `state`/`status`/逐项状态记录 partial、failed、rejected、cancelled、unconfirmed；MCP library/equipment 错误保留请求号与事件号；导入终态先持久化，暂存清理失败另记并标 `cleanup_pending`；预览等待正式结果锁上限 30 秒。前端 `ApiError` 保留 `eventId`、`stage`、`reasonCode` 并回填 `X-Request-ID`。证据见[实施报告](report-02-implementation-and-verification.md)。
- 2026-12-09 影响文件（第二轮）：修改 `astrophoto/api/{contract,dispatch,errors}.py`、`astrophoto/assets/imports/service.py`、`astrophoto/host/mcp_runtime.py`、`astrophoto/workflow/preview/file_chain.py`、`mcp/src/astrophoto_mcp/{runtime/runlog.py,api/errors.py,api/library/errors.py,api/library/client.py,api/equipment/client.py}`、`frontend/src/api/client.ts`、`js/main.js`、`docs/{api/README.md,modules/diagnostics.md,modules/mcp.md,modules/storage.md,modules/workflow.md}`、`tests/backend/{test_source_scan,test_preview_display,test_projects,test_catalog_query_contract}.py`、`tests/integration/{test_http_dispatch,test_storage_api}.py`、`mcp/tests/runtime/logging/test_runlog.py`、`frontend/tests/components/ErrorBoundaries.test.ts`；新增同目录 `report-02-implementation-and-verification.md`。
- 2026-12-09 第二轮检查：`tests/backend tests/nodes` 835 passed；`tests/integration -m "not host"` 330 passed；MCP 385 passed；前端 432 passed；typecheck、lint、build 通过；Ruff 通过；文档导航 4 passed。真实宿主 8188/8765 验证了输入错误、原生拒绝与 MCP 工具错误的编号回查。开发数据根 `C:\Users\Administrator\.astrophoto` 因缺配置且含 2707 个旧 JSONL 阻塞诊断，按 v0.01 重建规则清空并重新开库；未触碰数据根外素材。
- 2026-12-09 未完成：`notification.presented` 及前端通知上报；任务/存储/诊断对话框的复制内容与 `errors.unknown` 兜底；私有镜像拒绝按目标准入归并；201 组详表逐项覆盖；真实导入收尾、预览锁争用、partial/取消回执、诊断不可用前端复制和用户预览。Siril 专属链路仍不在范围。
- 2026-12-09 第三轮实施通知持久化与业务线证据。新增事件 `notification.presented`（frontend，observed/succeeded，属性 `kind`/`area`）与 `POST /astrophoto/v1/diagnostics/notifications`；前端 `notifyHost` 在呈现时按业务签名上报并复用同一 `event_id`，重复投递为 `duplicate`；`diagnostics_search` 增加 `scope=failures|notifications`，按运行编号的详情返回附属通知。删除 `errors.unknown` 与 `displayError` 的 `unknown` 码，未登记错误码与缺失证据改用具体文案；任务、存储、共享通知详情与节点错误对话框提供「复制排查信息」，内容含错误码、阶段、原因码、请求号、事件号与任务号。私有镜像拒绝按「方法 + 路由模板」归并限频，返回阶段/原因与（可记录时）`event_id`。任务失败改由终态事件写主故障、`operation.attempt` 以 `propagated` 关联，同一故障不再有两条主故障。并行补齐数据库与存储、素材/项目/校准与设备、Core 预览三条业务线的失败证据。证据见[实施报告 03](report-03-implementation-and-verification.md)。
- 2026-12-09 第三轮检查：`tests/backend tests/nodes` 854 passed；`tests/integration -m "not host"` 336 passed；MCP 385 passed；前端 51 files / 434 passed；typecheck、lint、build 通过；Ruff 通过；文档导航 4 passed；`tests/packaging/test_api_inventory.py` 7 passed（重新生成 `docs/api/inventory.json`：HTTP 145、MCP 本地 71）。`tests/packaging` 全量 33 passed / 1 failed，失败为 `test_contents.py::test_public_sources_stay_independent_of_the_processing_bundle`，命中的 `frontend/src/i18n/check.ts` 自 `d34dfa12` 起含 `'Siril'` 白名单项，与本轮无关。真实宿主 8188（隔离开发主页 `.artifact/dev-home`）与内置 MCP 8765 验证了通知上报、去重、`scope=notifications` 搜索与按 `event_id`/`operation_id` 回查。
- 2026-12-09 第三轮未完成：画布与执行 native 路由的证据投影；批量项回执逐项证据；开库/重置后台链证据并入 `storage.open`/`storage.reset`；同因持续失败归并与恢复另记；诊断不可用时的离线暂存补报与真实宿主注入；`tests/integration -m host`；真实导入中途失败、预览锁争用、partial/取消回执与用户预览。Siril 专属链路仍不在范围。
- 2026-12-09 用户确认保留原生回应并补齐证据，诊断库恢复后自动补报、按原编号去重。真实宿主复现提取文件失败、诊断库被锁、补报、重置拒绝旧代次、导入 partial 与 cancelled、活动页签预览锁超时，见[收尾报告](report-04-closure.md)。

- 2026-12-09：用户要求将当前实现归档并推送。201 组逐项核销、真实宿主界面人工确认、直传恢复 I/O 证据及已暂缓的打包断言仍未完成，后续承接位置待确定。
