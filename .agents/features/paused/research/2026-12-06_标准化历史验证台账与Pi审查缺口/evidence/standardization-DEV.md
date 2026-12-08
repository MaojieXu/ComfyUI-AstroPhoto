# 全项目标准化 — DEV

## 开发进度
| 需求 | 状态 | Chat | 下一步 |
| --- | --- | --- | --- |
| R1 错误契约与节点失败 | 已实现 | | 宿主短原因 + 节点内详情；用户界面待真实宿主预览 |
| R2 日志与诊断 | 已实现 | | 真实旧日志已抽查，待独立审查 |
| R3 任务面板/通知/进度 | 已实现 | | 待用户预览 |
| R4 任务历史 | 已实现 | | 待审查 |
| R5 双语言/单位 | 已实现 | | Siril 词条由 Bundle 合并，待用户预览 |
| R6 版本提示 | 已实现 | | 待用户预览 |
| R7 预览取消 | 已实现 | | 待真实 Siril/用户预览 |
| R8 结果追溯 | 已实现（现有正式收录） | | 待真实 Siril 验证 |

## 实施方案
### R1
- 新增 `astrophoto/core/error_catalog.py`，按类别登记生产码并给出 HTTP 状态；`api/errors.py` 使用表。
- `StorageError` 仍允许测试/未知码；生产盘点测试确保字面量码登记。
- `run_script`/resident preview 改为短消息；原始输出保留在诊断路径（可行范围内）。
- 节点包装器记录 `node.execute`；扩展稍后按码本地化。

### R2
- `runlog.record` 增加 `source`、显式 `level`、白名单字段；`RunLog.attach` 绑定进程级 writer。
- `RouteSpec.quiet`；HTTP 事件改 `http.request`，成功 quiet 路由不记录，失败/慢请求记录。
- Siril `siril.run`、预览状态、operation transition 事件。
- 新增诊断导出路由与脱敏模块，默认浏览器同源；原始输出选项仍待 UI。

### R3
- 阻塞：主 Agent 提交界面方案，用户确认后修改前端。
- 后端先保证 `/storage/operations` 返回 `cancel_requested`、`finished_ns` 等真实状态。

### R4
- 在 `operations.recent_receipts`/任务终态写入 `finished_ns`；新增清理服务，仅压缩满足条件的任务。
- 保留 `StorageOperation` 行和摘要；清理 `plan.files/receipt.errors`；直传删除 entry 行、压缩 job。
- 在存储就绪后每日清理，隔离数据根测试。

### R5
- 前端词条/单位待界面确认；后端先提供码/分类/版本，不硬编码用户文案。

### R6
- 新增 `astrophoto/host/compatibility.py` 读取 `comfyui_version`、`importlib.metadata.version("comfyui_frontend_package")`、Siril 状态；`/status` 返回 `compatibility`。
- 支持矩阵常量；未知/不支持/已验证三态。

### R7
- `PreviewService.status` 返回 `cancel_requested`；`cancel` 不伪造终态。
- 节点错误详情入口、详情对话框和诊断导出入口已实现。

### R8
- `FormalResult` 携带 provenance；AutoStretch 传入来源/参数/版本；`collect_formal_result` 写资产属性；不写绝对路径。

## 修改记录
- 2026-12-05 初始化 Feature 文档；仅文档。

## 技术决策与重要反馈
- 不在本 Feature 中建立通用异常框架；码表是数据表。
- 不建立新日志库；复用 `astrophoto.system.runlog` 与 MCP `runtime.runlog`。
- 不新增依赖；导出用标准库 zipfile/json。
- 前端设计由主 Agent 负责，不委派。

## 遗留问题
- 前端界面方案待用户确认。
- 原始 Siril 输出在直接 `run_script` 节点的持久化路径需要确认（可能只覆盖 AutoStretch/正式处理）。
- 真实宿主/Siril/MCP 尚未验证。

### 2026-12-05 后端与单位实现记录
- R1：新增 `astrophoto/core/error_catalog.py`，全部生产字面量码登记并驱动 HTTP/日志级别；`api/errors.py` 改为查表；节点包装器记录 `node.execute`；`run_script`/resident/导出/堆叠/PCC/SPCC 改为短消息，原始输出写独立诊断文件。
- R2：`runlog` 进程级 writer、来源/级别/允许字段、quiet 路由、`http.request`/`operation.transition`/`siril.run`/`preview.job` 事件；新增 `astrophoto/system/diagnostics.py` 与 `POST /diagnostics/export`；MCP level 增加 WARNING。
- R4：新增 `astrophoto/storage/history.py`，30/90 天边界、保护 active/paused/committed/retryable/uncertain，保留摘要；`operations.advance` 写 `finished_ns`，直传 job 写完成时间；开库后后台精简。
- R6：新增 `astrophoto/host/compatibility.py`，`GET /status` 增加 `compatibility`；前端状态类型同步。
- R7：预览 status/cancel 返回 `cancel_requested`，记录预览作业日志；取消按钮已实现。
- R8：`FormalResult` 携带 provenance，`collect_formal_result` 写来源/参数/命令/版本/节点/工作流/输出 SHA-256；AutoStretch 生成 provenance。
- R5（部分）：`format.ts` 改为 `formatBytes` IEC 阶梯，替换素材、存储、搬迁、重置、任务进度等用户可见位置；新增组件测试。
- R3/R5 前端其余文案/布局/R7 按钮/R6 提示：等待 UI 确认。

### 2026-12-05 真实宿主与收尾核对
- 8188 宿主按项目脚本重启，日志确认加载新 `/status`：`compatibility.state=supported`（ComfyUI 0.46.0、Frontend 1.59.6，Siril 未配置为 `unavailable`）。
- `POST /storage/open` 返回 ready；`POST /diagnostics/export` 返回 200 zip（默认脱敏，含 host/mcp/errors/siril/tasks）。
- 真实宿主新日志已使用 `http.request`、`source=host.api`、`method/route/http_status`；成功轮询未出现，说明 quiet 生效。
- 前端可见部分仍等待 UI.md 确认：任务面板、通知/错误文案、诊断/版本入口、预览取消按钮。

### 2026-12-06 前端实施与复核
- 任务面板改为侧栏底部常驻、默认收起；合并搬迁/重置虚拟任务，显示取消/重试/继续/清理/诊断，窄侧栏次要操作进入更多菜单；完成项仅当前会话清除。
- 通知改为成功 4 s、警告 8 s、需处理错误持续；成功清除同任务旧错误；Agent 成功仅在面板已打开且观察到状态变化时通知；表单保存改为原处反馈。
- 统一用户错误文案到 `errors.<CODE>`；公共前端保留共享码，Siril 专属码由 Siril Bundle 合并到同一命名空间，避免公共前端依赖 Bundle。
- 新增诊断导出对话框、设置/任务/错误入口、默认脱敏、原始外部工具输出二次确认和 25 MiB 错误处理。
- 新增版本提示点与设置详情；支持范围收紧为实际验证的 `=0.46.0` / `=1.59.6`，Siril 目标 1.4.5；不可用不计为未验证。
- 预览工具栏新增取消、取消中、未确认警告；内部替换不提示。
- 节点错误不新增重复 toast；宿主公开 API 无法注入详情入口，按已确认方案在 AstroPhoto 节点底部挂载可隐藏详情 Widget；实现见 `frontend/src/features/nodes/errors/`。
- 真实宿主已验证 `/status`、开库、诊断默认导出、旧日志脱敏和 raw 确认边界；真实 Siril、真实 MCP 客户端及用户界面预览仍未覆盖。

### 2026-12-06 独立审查与修复
独立只读审查覆盖任务面板、诊断、历史、兼容、节点错误与预览取消，确认并修复：
- 取消失败/清理失败不再同时写行内错误与 toast；取消请求检查服务端 `cancel_requested`/终态，未生效时 warning。
- Agent 成功门控不再由页面级 `observeTask` 填充观测状态；仅面板轮询观察到的任务才提示。
- `compact_tasks(dry_run=True)` 不再改写任务详情；补上清理目标、可重试导入和保护条件的边界测试。
- 诊断脱敏覆盖 tuple/set，manifest environment 也脱敏；补充测试。
- i18n 合并跳过 `undefined`，避免 Bundle 空错误表清空公共文案。
- 节点错误前缀截断保留省略号；非 StorageError 记录异常类型；兼容范围文案统一为 `=x.y.z`。
- 保留的已知非本次问题：`test_restore_detects_sidecar_added_during_final_directory_scan` 偶发时序失败，单独运行可复现/通过不稳定，未修改该存储恢复测试。

### 2026-12-06 收尾补齐
- 存储恢复：`_verify_database_files` 在目录扫描后直接核对 SQLite 辅助文件路径，不再只依赖目录 mtime；Windows 临时目录创建文件不更新父目录 mtime 时也能返回 `RECOVERY_REQUIRED` 并保留 guard。现有 sidecar 用例 6 次连续通过，完整恢复文件 33 项通过。
- 开发入口：新增 `docs/development/standardization.md`，按 HTTP、前端、节点、Siril、MCP 列出入口，并定义错误、双语、日志、通知、长任务、诊断隐私、资源释放、自动门禁和真实环境验收边界。
- MCP 入口：新增 `.agents/skills/mcp-develop/SKILL.md`，明确 MCP 只使用公开 HTTP、不导入扩展业务模块；`http-develop` 和文档索引已链接。
- 自动检查：新增字面量前端翻译键门禁（公共前端 + Siril Bundle）、MCP 工具边界门禁、通知时长测试、日志未知/敏感字段测试、MCP 画布记录清理测试；修正 `states.unknown` 的实际缺失中文/英文。
- MCP：同一画布会话只保留最近目标；MCP 会话关闭时清理画布记录与命令去重记录。Agent 详情在 MCP 未运行或画布入口不可用时显示未知，不再显示“暂无记录”。
- 节点错误：真实宿主确认 `execution_error` 字段；原生 V3 节点 `exception_message` 可能是裸码，解析同时覆盖裸码和 `AstroPhoto/<CODE>:` 前缀；无法解析时显示未知，不展示原始自由文本。节点内 UI 已实施。
- `frontend/scripts/check-proxy.mjs` 修正过期预期（4 个扩展、移除已不存在的 `/scripts/api.js`），CI 代理检查恢复。
- Pi 回查：原始 34 项/20 项清单只在仓库外 Pi 会话；仓库记录与当前验证见 `PI-REVIEW.md`。20 项集成失败当前通过；P2-5 与若干真实宿主/Siril 项仍缺证据。

- 正式审查修正：画布 WebSocket 断开时由 canvas 路由调用 `ConnectionRegistry.forget_canvas(page_session)`，真正清理该页面记录；MCP 传输会话关闭只清理命令去重，不再错误匹配页面 UUID。MCP 命令去重和画布会话数均有上限，避免无关联协议会话长期增长。
- 正式审查修正：`recent_receipts` 文档改为实际返回全部活动/终态任务；移除 Siril 不可达的 ready 分支与无引用 `siril.states.cancelled`；翻译门禁改为公共/Siril 字典分离并移除脆弱键数阈值；MCP 边界扫描整个 `mcp/src`，仅允许自有 `task_origins.py` 使用 SQLite；补充 info 通知时长和 Canvas 最近操作者测试。

### 2026-12-06 正式独立审查处理
独立只读审查覆盖 sidecar、MCP 连接、任务列表、Siril 设置、翻译/MCP 门禁、通知矩阵和文档，确认并修复：
- canvas 页面 UUID 与 MCP 传输会话 UUID 不同：改为 canvas WebSocket 断开时调用 `forget_canvas(page_session)`；MCP 会话关闭只清理命令去重，不再声称清理页面记录。
- MCP 命令去重和画布会话增加有界上限，无协议会话 ID 时不写入 `_command_sessions`。
- `recent_receipts` 按实际返回全部活动/终态任务修正 docstring；这是用户要求全部摘要的取舍，长期规模风险保留。
- 删除 Siril 设置不可达的 ready 分支和未引用 `siril.states.cancelled`。
- 翻译门禁拆分公共/Siril 字典，去掉易碎键数阈值；MCP 边界扫描整个 `mcp/src`，只允许 MCP 自有 `task_origins.py` 使用 SQLite。
- 通知文档补充 info=4 秒与持续进度/待确认通知的显式 Infinity；测试补 info 与画布最近操作者。
- storage 文档补充发布路径保留 guard，而首次建库路径可能返回 TARGET_NOT_EMPTY 且不承诺 guard。


### 2026-12-06 节点内错误详情实施
- `frontend/src/features/nodes/errors/register.tsx` 在 `AstroPhoto.Siri` 等所有 Bundle 注册后挂载 `astrophoto_error_details` DOM Widget，保证位于节点底部；无错误时 `hidden=true`，不占布局。
- 仅接受宿主 `lastExecutionError` 与 `execution_error` 的 `prompt_id/node_id` 一致、且 `executionIdToCurrentId` 能映射到当前图 AstroPhoto 节点的事件；后台工作流、当前子图不可见、未知归属不显示。
- 同一节点连续失败覆盖；`execution_start`/`execution_success` 在当前工作流错误状态清空时清除全部；`executed` 只清除对应节点；`beforeConfigureGraph`/`afterConfigureGraph` 清除旧工作流状态；节点删除释放 Vue App、监听和 DOM。
- 详情对话框展示错误码/本地化说明/节点/宿主运行 ID/时间；技术类型在折叠区，不显示 traceback 或原始消息；诊断按钮打开既有 DiagnosticsDialog，默认 `since/until` 为错误时间 ±5 分钟，无可靠时间为最近 30 分钟，默认不包含 raw。

### 2026-12-06 独立审查处理（节点错误详情）
独立只读审查未发现阻断缺陷，确认以下非阻断问题并处理：
- 节点在折叠状态收到错误时，原实现只设置 Widget 可见，展开后节点高度可能不足；增加 `ResizeObserver`，在节点展开/元素获得布局后补足高度，不改变折叠时布局。
- 窄布局 `aria-label` 原缺少错误码；补入。
- `nodeCreated` 增加同一节点的重复挂载保护，避免宿主重复回调产生第二个 Widget；尺寸读取统一可选链。
- 删除永远不会匹配的 `:empty` CSS；修正 UI 文档“初始高度 0”的表述为“宿主隐藏、不占布局”。
- 增加无可靠时间时诊断窗口的 `until` 断言。
剩余低风险：如果另一个客户端（MCP/API/第二标签页）启动的 prompt 未被宿主映射到当前工作流，宿主的旧 `lastExecutionError` 可能保留，节点入口会保守地保留到本页下一次运行/清除；当前实现优先避免把后台错误错误挂到活动工作流。该场景未在真实外部客户端验证，记录为已知边界。

### R9 — 同盘导入排队
- 已实现：astrophoto/storage/import_planner.py、locations.py、operations.py、astrophoto/assets/imports/service.py、astrophoto/assets/direct_imports/service.py 共用可取消的物理写入协调和工作区租约等待；docs/domains/storage.md 更新长期契约。

### R10 — 移除未结束任务数量限制
- 已实现：astrophoto/storage/operations.py 取消持久任务的 16 项受理上限，保留 16 个执行线程；存储概览返回全部活动任务及最近 16 条已结束任务。docs/domains/storage.md 和 tests/integration/test_photography_library.py 同步。

### R11 — 移除来源节点重复文件列表
- 已实现：frontend/src/features/nodes/sources/fitsSource.tsx 移除折叠区及专用请求；frontend/src/styles/fits-source.css、中英文 sidebar.json 清理失效样式与文案；docs/domains/workflow.md 更新节点行为。

### R12 — 公共节点预览控制
- 开发中：文件/文件夹等公共来源预览接入倍率和显示拉伸设置；显示渲染提供线性模式，后端结果预览直接渲染源图。
- 尚未实现：Siril 处理节点和声明式候选预览的真实缩小处理、显示开关和持久化；展开视图中调整控件。现有部分节点的倍率仅缩小输出显示。
