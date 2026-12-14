# 工作流管理机制必要性审计（report-04）

只读审计。源码为唯一依据，文档只用于对照设计意图。标记约定：【已验证事实】= 本次读代码直接确认；【分析推断】= 由代码结构推导，未见运行时证据；【设计建议】= 结论性建议。

## 审计范围与方法

逐个通读以下实现（不接受只看文档）：

| 层 | 文件 | 行数 |
| --- | --- | --- |
| 画布服务端 | `src/astrophoto/workflow/canvas/{routes,service,schemas,workflows}.py` | 268 / 86 / 64 / 43 |
| 浏览器桥 | `src/astrophoto/host/canvas_bridge.py`、`host/workflow_files.py` | 51 / 48 |
| 执行回执 | `src/astrophoto/workflow/execution/{routes,service,artifacts,schemas,extract_failures,inputs}.py`、`workflow/results.py` | 95 / 118 / 56 / 36 / 105 / 275 / 96 |
| 预览与缓存 | `workflow/preview/{cache_sync,file_chain,inspection,routes,display,file_cache}.py`、`storage/node_results.py` | 30 / 71 / 155 / 171 / 124 / 111 / 509 |
| MCP 侧 | `mcp/tools/{canvas,workflow,node_tuning}.py`、`mcp/api/{canvas,workflow,http,contracts,errors}.py`、`mcp/runtime/connections.py`、`mcp/discovery.py` | 138 / 82 / 29 / 145 / 116 / 203 / 25 / 129 / 141 / 94 |
| 前端 | `frontend/src/host/{canvasBridge,canvasActions,workflowActions,workflowCache,canvasRun,canvas,nodeSearch,nodeResultScope}.ts` | 289 / 260 / 146 / 240 / 113 / 63 / 46 / 32 |

【已验证事实】MCP 工具总数 59（`@server.tool` 逐个计数：workflow 12、projects 10、equipment 10、canvas 9、calibration 5、imports 3、deletion 3、assets 3、node_tuning 2、subframes 2）；canvas/workflow 相关实测 23 个（canvas 9 + workflow 12 + node_tuning 2）。若不计 `node_search`、`node_describe`、`artifact_get`（三者服务面跨域），与任务描述中的 20 一致。

---

## 一、主表：逐项必要性

| 当前机制 | 解决的问题 | 实际触发场景 | 触发频率判断 | 移除后的影响 | 更简单的替代方案 | 建议(保留/简化/删除) |
| --- | --- | --- | --- | --- | --- | --- |
| 会话 · WebSocket `session_id`（`canvas_bridge.py:17` 每连接 `uuid4`） | 把一次浏览器文档生命期与命令回执、缓存目录、tab 归属绑在一起 | 用户打开 ComfyUI 页面建一条 WS；刷新/重连换新 id | 每次页面加载 1 次；正常会话内极少变化 | 无法定位"哪个页面"；回执与缓存失去归属键 | 保留。这是唯一能区分多实例/多页面的物理键 | 保留 |
| 目标 · `target_id`（`canvasBridge.ts:54` `previous={graph,workflow,target:crypto.randomUUID()}`） | 区分同一 session 内不同 graph/workflow 实例，防止 A 图读到 B 图修订 | 切换标签、进出子图、`litegraph:set-graph` 触发 | 每次切标签/切图 1 次；长会话高频 | revision 语义失效，跨图误写风险 | 用 `(graph 对象身份)` 已足够判断；`target_id` 可退化为 `session_id + workflow 路径 + 是否子图` 的短标识 | 简化 |
| 会话 · `canvas_list_sessions`（`tools/canvas.py:71`） | 让 Agent 看到"有哪些页面/工作流/是否可编辑" | 多开页面时、Agent 不确定当前目标时 | 低：仅在自动选择报歧义后使用 | `select()` 无数据源 | 保留，但应并入 `canvas_get` 的无参形式 | 简化（可合并） |
| 选页 · `select()` 自动选择（`mcp/api/canvas.py:127-142`） | 单页面时免去 Agent 传 session；有歧义时拒绝猜测 | 任意未显式传 `session_id` 的工具调用 | 高：多数工具 `session_id` 可选 | Agent 必须每次先列会话，多一轮往返 | 保留规则本身（安全性确实需要）；但"unconfirmed 也算歧义"过严 | 简化 |
| 选页 · 16 页上限（`routes.py:75`）、`MAX_COMMANDS=256`（`service.py:7`） | 限制内存与连接 | 多开浏览器页面；命令堆积 | 极低：单机单用户极少触及 | 无实际影响 | 保留常量，不需要额外说明 | 保留 |
| 能力门 · `scoped_node_pages` + `CANVAS_REFRESH_REQUIRED`（`canvas_bridge.py:22`、`service.py:41`） | 只允许支持 `scoped_nodes=2` 的新前端做节点搜索/新增 | 升级扩展后未刷新页面 | 一次性：版本升级时 | 旧页面会拿到语义不明的新节点 | 用扩展版本号协商替代 URL 查询参数 | 简化 |
| 范围 · 子图 `graph_id` 路径（`root/12/3`）与 24 层上限（`canvasBridge.ts:157`） | 让 Agent 定位并打开嵌套子图实例 | Agent 需要读/改子图内节点 | 极低：多数工作流无子图；有子图的用户也不会让 Agent 进子图编辑 | 只能操作主图 | 子图只读（`canvas_list_subgraphs` 保留，`canvas_open_subgraph` 改为要求用户手动点开） | 简化（删除切换能力） |
| 修订 · graph revision（`canvasBridge.ts:65-78`：`editFingerprint` + 整图 serialize 后 `JSON.stringify`） | 检测 Agent 读图后画布是否被用户改动 | 每次 `apply`/`workflow_save`/`workflow_run`/`node_inspect` | 高：所有写路径 | 用旧图提交 = 脏执行（用户看到 A，执行 B） | 保留概念，但不必每命令整图序列化；可只在 `apply` 前算并缓存到 `graph.change` 事件 | 保留（实现可简化） |
| 修订 · file revision（`workflowActions.ts:21-24` SHA-256） | 检测文件在 rename/delete 前被外部改动 | 仅 `workflow_rename`/`workflow_delete` | 极低：两个工具、且只对"已关闭文件" | 静默覆盖/删除用户新内容 | 保留（成本低，收益是唯一防丢失手段） | 保留 |
| 校验 · `expected_revision` 贯穿 12 个工具签名 | 把 graph revision 变成显式前置条件 | 每次 `canvas_apply`/`workflow_save`/`workflow_run` | 高 | 见上 | 必填参数本身合理；但 `canvas_apply`/`workflow_run`/`workflow_save` 三个都必填 `target_id + expected_revision`，等于每次写前 3 次读 | 保留（参数可合并为单个 `canvas_ref`） |
| 校验 · `expected_file_revision`（`tools/workflow.py:45,52`） | 文件级乐观锁 | rename/delete | 极低 | 覆盖检测消失 | 保留 | 保留 |
| 校验 · `GRAPH_CONFLICT`/`FILE_CONFLICT` 双错误码 | 区分"图画变了"与"文件变了" | 上述两类冲突 | 低 | 一个码也能表达 | 合并为单一 `REVISION_CONFLICT` + `scope` 字段 | 简化 |
| 语义 · `partial`（`canvasActions.ts:239-241`） | 一次多步编辑中途失败时报告已生效步骤 | 32 步批量编辑中途异常 | 极低：批量编辑失败本身罕见 | Agent 只能看到"失败"，不知道改动是否发生 | 保留（这是不重试就不会二次改图的唯一依据） | 保留 |
| 语义 · `unconfirmed`（`service.py:56,64`、`workflowActions.ts:112,133`） | 传输中断后承认"可能已执行" | 断线、5xx、超时 | 低但关键 | 盲目重试 → 重复建文件、重复提交任务 | 保留（不能删），但应给出可回查的具体键 | 保留 |
| 语义 · `WORKFLOW_OVERWRITE_UNAVAILABLE`（`workflowActions.ts:104`） | 禁止 Agent 覆盖已有文件 | `workflow_save`/`workflow_import` 命中同名 | 低 | 静默覆盖用户工作流 | 保留（成本 1 行，收益是防覆盖） | 保留 |
| 修订 · `previews/settings` 的独立 `expected_revision`（`preview/schemas.py` + `routes.py:_settings_error`） | 预览显示设置并发写保护 | 拖动显示参数 | 中：用户调拉伸参数 | 设置互相覆盖（低危） | 与 graph revision 无关，属另一套；可删，改为 last-write-wins | 删除 |
| 幂等 · `command_id` 去重（`service.py:31-36`，同 session 同 payload 复用 ticket，不重发） | 网络重试不重复执行 | Agent 超时后用同 id 重发 | 中：`unconfirmed` 后必然重试 | 重复 apply（部分幂等）+ 重复 run（灾难） | 保留 | 保留 |
| 幂等 · `COMMAND_ID_CONFLICT` | 同 id 不同内容时拒绝 | Agent 误用同一 id 改内容 | 极低 | 内容被前一次结果污染 | 保留 | 保留 |
| 幂等 · `request_id` 复用为 `command_id`（`mcp/api/workflow.py:83`、`canvasRun.ts:97` 注入 `prompt_id: commandId`） | 让"提交"可回查：`prompt_id` 就是 `request_id` | 每次 `workflow_run` | 低 | `workflow_status(request_id)` 无法落到宿主 job | 保留（这是 run 侧唯一可持久回查的键） | 保留 |
| 幂等 · `canvas_command_status` + `GET /canvas/commands/{id}`（`routes.py:180`） | 回执回查 | `unconfirmed` 后 | 低 | 只能靠重发 | 保留工具，但需明确"进程重启后为 UNKNOWN" | 简化（补持久化或明确语义） |
| 幂等 · `runCanvas` 三重拦截（`canvasRun.ts`：`/jobs/{id}` 预查 + 队列 `pop` 序号 + `graphToPrompt` 前后快照比对） | 在本机 LIFO 队列下抢到"我们这次"的提交 | 每次 `workflow_run` | 低（仅 run） | 无法把 `prompt_id` 绑到本次提交，`reused` 判定失效 | 保留（无替代：宿主无提交收据） | 保留 |
| 幂等 · 幂等存储仅进程内（`service.py:9-32`，`MAX_COMMANDS=256`，无落盘） | 无 | 宿主重启后 | — | 重启后 `canvas_command_status` 一律 `CANVAS_COMMAND_UNKNOWN`（404）；Agent 无法分辨 | 落盘最近 N 条 receipts（SQLite 一行表） | 简化（补持久化，否则工具名不副实） |
| 锁 · 结果发布锁 `formal_processing`（`storage/runtime.py:94`、`inputs.py:225`） | 正式结果发布时串行化 | 每次正式执行发布产物 | 高：每个节点每次执行 | 预览读与发布并发读到半写文件 | 保留 | 保留 |
| 锁 · 预览等待 30 秒轮询 0.1s（`preview/file_chain.py:24-36`） | 正式发布期间预览让路 | 用户调参触发预览，恰好有正式任务在跑 | 中：边跑边调参时 | 预览直接失败（可接受） | 改为 2–5s + 明确 `PREVIEW_DEFERRED`，避免 UI 卡 30s | 简化 |
| 忙 · `STORAGE_BUSY` → `result_cache_busy` 映射（`execution/extract_failures.py:22`） | 把内部忙转成用户可读原因 | 上述超时 | 中 | 用户看到裸 `STORAGE_BUSY` | 保留映射，减少等待时间 | 简化 |
| 忙 · `storage_request` 租约（`storage/lifecycle.py:321`） | 让 reset/close 能等待在途请求 | 每次需要存储的 HTTP 调用 | 高：全部业务请求 | 重置时数据被写到已搬迁的根 | 保留（与画布无关，通用基础设施） | 保留 |
| 忙 · `CANVAS_EDIT_IN_PROGRESS`（`canvasBridge.ts:199-202`，拖拽/输入框/contenteditable） | 避免覆盖用户正在输入的 widget（半截字符串） | 用户拖节点或正在输入路径时 Agent 写参数 | 中：Agent 与用户同时操作 | 用户输入被吞、可能写入截断路径 | 保留（1 行判断，防脏执行） | 保留 |
| 忙 · `writing` 串行（`canvasBridge.ts:232,252`） | 同一页面串行化变更类命令 | 两个 Agent 同时改同一页面 | 低 | 两个 apply 交错，fingerprint 与结果错位 | 保留 | 保留 |
| 期限 · `expires_at` 5 秒（`service.py:61`、`canvasBridge.ts:35,250`） | 命令在途期间过期的写入不执行 | 慢命令（大量 getNodeDefs）后到达 | 低 | 过期命令照样写，可能与新 revision 冲突 | 保留（与 graph revision 互补） | 保留 |
| 限额 · `MAX_MESSAGE 256KB` / `MAX_WORKFLOW_MESSAGE 4MB` | 防超大图/回执打爆 WS | 大工作流 `workflow_get`/`workflow_import` | 低：常见图 < 100KB | 大图读取失败或内存抖动 | 保留 | 保留 |
| 缓存 · `tab-<uuid>/node-<execution-id>` 作用域（`storage/node_results.py:50-56`） | 让"未保存草稿"也有稳定结果目录 | 未保存画布上的预览与正式结果 | 高：几乎所有节点预览 | 未保存草稿无处存放预览；多标签同文件互相串用 | 保留（`wf-` 路径无法覆盖草稿） | 保留 |
| 缓存 · `sync_page` 归属校验（`node_results.py:150-186`，重复 tab 归属即 `INVALID_REQUEST`） | 防止两个页面抢同一 tab 目录 | 页面刷新、多开 | 低 | 跨页面误删缓存 | 保留 | 保留 |
| 缓存 · `workflowCache` 300ms 轮询 + 全局 revision（`workflowCache.ts:200,180`） | 把"打开了哪些标签、每个标签有哪些节点"同步给后端 | 只要页面开着就在跑 | **持续高频**：5 分钟 = 1000 次扫描 | 缓存目录不回收；`node-result` 删除缺少依据 | 改为事件驱动（`node:added/removed` 已监听，`setInterval` 只是为了兜底）；降为 2–5s 或仅在 dirty 时发 | 简化 |
| 缓存 · 断线回收 `close_page`（`cache_sync.py:27`、`routes.py:133`） | 页面关闭后释放 tab 目录 | 关页面/断线 | 低 | 缓存泄漏直到下次 `recover()` | 保留 | 保留 |
| 缓存 · 重连 `tabs.clear()` 重新分配（`workflowCache.ts:145-152`） | 重连后旧 tab id 不复用，避免与遗留目录混淆 | 每次断线重连 | 低 | 旧目录滞留 | 保留 | 保留 |
| 缓存 · `heartbeat=15` + 2000ms 重连（`canvas_bridge.py:16`、`canvasBridge.ts:275`） | 死亡连接发现与自愈 | 网络抖动、休眠唤醒 | 低 | 幽灵会话占 16 页配额 | 保留 | 保留 |
| 缓存 · `DELETE /node-results/{owner}`（`nodeResultScope.ts:31`） | 删除节点即回收结果 | 用户删除节点 | 中 | 孤儿目录 | 保留 | 保留 |
| 缓存 · `tab:` 前缀执行作用域（`execution/inputs.py:120-122`） | 执行期把结果写进 tab 目录 | 每次执行 | 高 | 结果与预览不同源 | 保留 | 保留 |
| 双态 · 磁盘文件 / 打开草稿 / 前端 graph / 后端镜像 四层 | 允许"文件库 + 在线编辑"共存 | 全部工作流操作 | 高 | 见 §4 | 见 §3(i) | 简化（见 §4） |
| 双态 · `workflow_save` 取 `host.rootGraph.serialize()`（`workflowActions.ts:106`） | 保存的是"当前所见"（含未保存改动） | Agent 另存 | 低 | 只能保存落盘版本 | 保留（这是用户预期） | 保留 |
| 双态 · `workflow_open` 复用已开 tab 的 `activeState`（`workflowActions.ts:90-93`） | 打开同一文件不丢草稿 | Agent 反复 open 同一路径 | 低 | 草稿被磁盘版本覆盖 ← **数据丢失** | 保留 | 保留 |
| 双态 · `synchronize()` 列表回读（`workflowActions.ts:34-48`） | 文件操作后校验宿主列表已更新 | 每次 save/rename/delete | 低 | 前端标签与磁盘不一致（`partial`） | 保留但可只在 `unconfirmed` 时执行 | 简化 |
| 双态 · `target_id` 在 17 个 payload 中透传 | 每步都重新确认目标图 | 全部 `apply`/`node_*`/`workflow_run`/`workflow_save`/子图 | 高 | 跨图误写 | 与 §会话·target_id 同 | 简化 |
| 协议 · `PublicHTTP` 前缀与实例头（`mcp/api/http.py:120-150`） | 多实例/并行开发时选对宿主 | 存在多个 ComfyUI 实例 | 低：单机单实例为常态 | 写错实例 | 保留（`X-AstroPhoto-Instance-ID` 是必要边界） | 保留 |
| 协议 · 写前 `GET status` 探针（`http.py:146-150`，timeout 1.0s） | 写之前确认宿主身份 | **每个非 GET 请求** | 高：把每次写变成 2 次往返 | 少一次往返，冲突风险极小（响应头已带 runtime id） | 删除（`verify_runtime` 已在响应头校验） | 删除 |
| 协议 · `verify_runtime` + `TARGET_INSTANCE_MISMATCH`（`http.py:104-108`） | 响应来自错误实例时拒绝 | 端口复用/实例切换 | 低 | 把别人的写当成自己的 | 保留 | 保留 |
| 协议 · `OpaquePage`/`validate_receipt`（`contracts.py`、`api/canvas.py:88-96`） | 拒绝形状错误的宿主响应 | 扩展与宿主版本不匹配 | 低 | 错误形状直接进 Agent 上下文 | 保留 | 保留 |
| 协议 · `errors.py` 错误码/stage/reason/request_id 映射 | 让失败可诊断 | 所有失败 | 高 | 只剩裸 HTTP 状态码 | 保留（符合项目错误契约） | 保留 |
| 协议 · discovery 4 入口 + catalog transform（`discovery.py`） | 59 工具下的渐进披露 | 每次 Agent 会话开始 | 高 | Agent 上下文被 59 个 schema 占满 | 保留 | 保留 |
| 协议 · 回执校验两份（`api/workflow.py:validate_run_receipt` 与 `execution/service.py:_workflow_receipt`） | 同一规则在客户端与服务端各写一遍 | `workflow_run` 校验 | 低 | 一处漏校验即漂移 | 合并为服务端校验 + 客户端只 check 字段存在 | 简化 |

### 一b、工具面逐个标注（实测 23 个 canvas/workflow 工具）

| 工具 | 面 | 结论 | 理由 |
| --- | --- | --- | --- |
| `canvas_list_sessions` | 会话 | 可合并 | 并入 `canvas_get()` 无参调用 |
| `canvas_get` | 读图 | 必要 | 唯一整图读取入口 |
| `canvas_find_nodes` | 读图 | 可合并 | `canvas_get(node_id=/query=)` 已能覆盖 |
| `node_search` | 加节点前置 | 必要 | `add_node` 的合法性来源（`NODE_SOURCE_RESTRICTED`） |
| `node_describe` | 读定义 | 可合并 | 并入 `node_search(detail="full")` |
| `canvas_apply` | 写图 | 必要 | 核心 |
| `canvas_command_status` | 幂等 | 简化 | 依赖非持久 ticket，重启即 404 |
| `canvas_list_subgraphs` | 范围 | 可合并 | 并入 `canvas_get(graphs=true)` |
| `canvas_open_subgraph` | 范围 | 可删 | 改变用户视图是展示性副作用，无编辑价值 |
| `workflow_list` | 文件 | 必要 | |
| `workflow_get` | 文件 | 必要 | 唯一带 `file_revision` 的读 |
| `workflow_new` | 文件/草稿 | 可合并 | `workflow_open(path=null)` |
| `workflow_open` | 文件/草稿 | 必要 | 保留草稿语义 |
| `workflow_save` | 文件 | 必要 | 三参数（`target_id`+`expected_revision`+`request_id`）偏重 |
| `workflow_rename` | 文件 | 必要 | 保留（`expected_file_revision` 是唯一防覆盖） |
| `workflow_delete` | 文件 | 必要 | 同上 |
| `workflow_import` | 文件 | 可合并 | 与 `workflow_save(mode=import_graph)` 重叠 |
| `workflow_run` | 执行 | 必要 | |
| `workflow_status` | 执行 | 必要 | 双键（`task_id`/`request_id`）可只留 `request_id` |
| `workflow_cancel` | 执行 | 必要 | |
| `artifact_get` | 执行 | 可合并 | `workflow_status().outputs[]` 已含同一元数据 |
| `node_inspect` | 调参 | 必要 | 唯一带预览能力与结果状态的读 |
| `node_compare` | 调参 | 必要 | 唯一取图通道 |

【设计建议】可从 23 压到 14：删 4（`canvas_open_subgraph`、`canvas_list_subgraphs`、`artifact_get`、`canvas_list_sessions` 并入），合 5（`canvas_find_nodes`→`canvas_get`、`node_describe`→`node_search`、`workflow_new`→`workflow_open`、`workflow_import`→`workflow_save`、`canvas_command_status` 并入 `workflow_status`）。

### 一c、常规操作的往返成本（频率与代价的直接证据）

【已验证事实】按工具签名与 `select()` 行为逐条推演，一次"改一个参数"的最小调用序列：

| 用户操作 | 必需调用序列 | 往返数 | 其中多少是协议开销 |
| --- | --- | --- | --- |
| 改一个节点参数 | `canvas_get`（取 `target_id`+`revision`）→ `canvas_apply` | 2 | 2/2（`target_id` 仅为传递身份） |
| 未传 `session_id` 时 | `canvas_list_sessions` → 上行 | 3 | 1 次纯选页 |
| 加一个节点 | `node_search` → `canvas_get` → `canvas_apply` | 3 | 2 |
| 调参看效果 | `node_inspect` → `canvas_apply` → `node_compare` | 3 | 1 |
| 跑一次 | `canvas_get` → `workflow_run` → `workflow_status` | 3 | 1 |
| 另存为 | `canvas_get` → `workflow_save` | 2 | 1 |
| 改名/删除 | `workflow_get`（取 `file_revision`）→ 操作 | 2 | 1 |
| 每个非 GET 的 MCP → 宿主调用 | 额外 `GET /status` 探针 | +1 | 1 |

【分析推断】上表中 8 类操作平均 1.75 次往返属协议自证（身份/版本/探针），与业务语义无关。`PublicHTTP` 探针使每个写操作再加 1 次，是单点收益最差的机制。

频率估算依据：`canvas_list_sessions` 只在 `select()` 报歧义时需要；`unconfirmed` 只在断线/5xx 出现；子图工具只在含子图的工作流出现；`workflowCache` 轮询是唯一"持续消耗"的机制（`workflowCache.ts:200`）。

---

## 二、真实需求 vs 自造复杂度

### A. 真实需求（有不可替代的外部约束）

1. **`unconfirmed` + `command_id` 去重**【已验证事实】证据：`service.py:31-36` 复用 ticket 不重发；`workflowActions.ts:112` 返回 `unconfirmed`。理由：宿主 HTTP 与 WS 都没有"服务端幂等键"，一旦断线，客户端无法区分"没执行"和"执行了但丢回执"。这是协议缺口，不是自造。
2. **`expected_revision`（graph）**【已验证事实】证据：`canvasBridge.ts:65-78` 用 `editFingerprint` 全图快照比较。理由：Agent 读图与写图之间隔着用户的手，界面上没有任何"锁定画布"的机制。这是多写者（人 + Agent）共享同一可变对象的最小代价。
3. **`expected_file_revision`**【已验证事实】证据：`workflowActions.ts:125`。理由：`rename`/`delete` 只对"未打开"文件开放，宿主本身不做版本校验（docs/api/mcp/contracts.md:177 自认"原生文件操作无法对外部写入者保证原子版本检查"）。
4. **`CANVAS_EDIT_IN_PROGRESS`**【已验证事实】证据：`canvasBridge.ts:199-202`。理由：用户输入框里的半截字符串会被 widget 值覆盖，属脏执行。
5. **`tab-` 作用域**【已验证事实】证据：`node_results.py:50-56` + `workflowActions.ts:getWorkflowByPath(...isPersisted)` 判据。理由：未保存草稿没有 workflow id，`wf-<id>/node-<id>` 无法定位。**这是"在线画布 + 磁盘文件"双模型的直接产物**，但缺口在需求侧（要支持未保存工作的预览），不在实现侧。
6. **`formal_processing` 发布锁**【已验证事实】证据：`runtime.py:94`、`inputs.py:225`。理由：预览读与结果发布共用目录，无锁会读到半写文件。
7. **`workflow_list` 的游标分页**【已验证事实】证据：`workflowActions.ts:75-81` 的 `path > cursor` 与 `validate_workflow_listing`。理由：工作流库可能上千文件，`listUserDataFullInfo` 返回全量，不截断会一次吐出整库。这是文件系统没有索引查询能力的直接后果。

### B. 自造复杂度（为低频/未确认需求让常规操作付费）

1. **`target_id` 作为随机不透明标识**【分析推断】证据：`canvasBridge.ts:54` 在 `(graph, workflow)` 变化时新建 `crypto.randomUUID()`。代价：Agent 每次编辑前必须 `canvas_get` 取 `target_id` + `expected_revision`，再 `canvas_apply`，即 **3 次往返**才能改一个参数，而"同一个 graph 对象"这一身份信息已足够。判断：把"防跨图误写"包装成必须透传的随机令牌，属于把内部身份外化成协议负担。
2. **`scoped_node_pages` + `scoped_nodes=2` 查询参数**【已验证事实】证据：`canvas_bridge.py:21`、`service.py:41`。这是给"扩展升级但页面没刷新"这一瞬态准备的能力协商，却让 `node_search`/`node_describe`/`add_node` 三条常规路径都带拒绝分支。
3. **子图 `canvas_open_subgraph`**【分析推断】证据：`canvasBridge.ts:170-183` 主动 `setGraph`/`openSubgraph` 并 `updateActiveGraph()`。Agent 改变用户眼前视图却没有对应收益（改参数不需要切图，`apply` 已能定位任意 graph 的节点由 `target_id` 决定）。判断：展示性副作用被做成了工具。
4. **`previews/settings` 的 `expected_revision`**【已验证事实】证据：`preview/routes.py:_settings_error` 对 `REVISION_CONFLICT` 的分支。这是显示设置（拉伸模式/缩放倍数）的并发保护，失败代价是"参数互相覆盖"，不存在数据丢失；而它引入了客户端侧一处独立 revision 概念。
5. **`PublicHTTP` 写前 `GET status` 探针**【已验证事实】证据：`http.py:146-150`，`timeout=1.0`。每个非 GET 请求多一次往返，收益仅是"提前失败"，而 `verify_runtime` 已在同一响应上校验。
6. **`synchronize()` 每次都回读列表**【已验证事实】证据：`workflowActions.ts:34-48`。`save`/`rename`/`delete` 成功后无条件 `store.syncWorkflows()` 并逐条核对存在性，产出 `sync_state`。只有 `unconfirmed` 分支真正需要它。
7. **`workflowCache` 300ms 定时全量扫描 + `collectLiveNodes` 重建节点表**【已验证事实】证据：`workflowCache.ts:200`、`scan()`。已经监听了 `node:added/removed/configured` 与 `graphChanged`，定时器是兜底而非需求；5 分钟 1000 次 JSON 级遍历（`serializedNodeIds` 对非活动标签序列化节点树）。
8. **`MAX_COMMANDS=256` + 三元 `COMMAND_ID_CONFLICT` + `WAIT_SECONDS=5` + `call_later(10s)`**【已验证事实】证据：`service.py:7-8,31-36,48-56`。四套边界同时存在，但没有任何一处落盘：进程重启后整套语义消失（§一 幂等行）。为"5 秒内可回查"付了 250 行级的代价，却达不到"可回查"的目标。
9. **双份回执校验**（`api/workflow.py:validate_run_receipt` 与 `execution/service.py:_workflow_receipt`）【已验证事实】同一规则两份实现，任一侧修改即漂移。
10. **`canvas_list_sessions` 与 `select()` 的重叠**【已验证事实】`select(None)` 内部实际调 `online_targets()`（`canvas.py:127`），即"自动选择"等价于"列会话 + 过滤"。外部再暴露一个 `canvas_list_sessions`，等于同一能力两种入口。
11. **`workflow_status` 的双键（`task_id` / `request_id`）**【已验证事实】证据：`tools/workflow.py:70` + `execution/service.py:status` 两条分支。由于 `request_id` 与 `task_id` 在成功路径上是同一个值（`prompt_id = command_id`），两键是同一索引的两种写法。
12. **`MAX_CANVAS_SESSIONS=128` / `MAX_COMMAND_HISTORY=4096` 与 broker 的 256**【已验证事实】证据：`connections.py:6-7`、`service.py:7`。同一类"最近用过多少"的簿记存在三套上限。其中 `canvas_changes`（`connections.py:23-45`）的唯一生产途径是 `tools/canvas.py:118` 在 apply 后调用 `record_canvas_change`，唯一消费点是 `host/mcp_runtime.py:156` 的 `snapshot()`——`grep` 全仓，`src/` 与 `docs/` 无第二个消费者，也无前端消费；仅测试（`tests/mcp/domains/canvas`、`tests/mcp/protocol/connection`）在验证它。判断：这是为"让 Agent 知道别人改过画布"预留的埋点，但没有任何通道把它交给 Agent。

---

## 三、反事实推演

### (i) 完全去掉在线画布编辑（只保留文件库 + 执行提交）

失去的能力：【分析推断】未保存草稿的读取/编辑/运行；参数改动与预览对齐（`node_inspect`/`node_compare` 依赖活画布 `private_source`/`private_result_scope`）；子图导航；`add_node` 后的连线校验（`factory.isValidConnection`）；用户"看到的就是 Agent 改的"这一保证。

影响用户场景：Agent 从"读画布 → 调 3 个参数 → 跑一次 → 看图对比"降级为"改文件 → 让用户重新打开 → 用户手动跑"。整条交互闭环消失。

可删代码（`wc -l` 实测，整文件即单职责）：

| 删除对象 | 行数 |
| --- | --- |
| `frontend/src/host/canvasBridge.ts` | 289 |
| `frontend/src/host/canvasActions.ts` | 260 |
| `frontend/src/host/canvasRun.ts` | 113 |
| `frontend/src/host/canvas.ts`、`nodeSearch.ts`、`nodeResultScope.ts` | 63+46+32=141 |
| `frontend/src/host/workflowCache.ts` | 240 |
| `workflow/canvas/service.py`（broker 整体） | 86 |
| `host/canvas_bridge.py` | 51 |
| `workflow/canvas/routes.py` 中 socket/agent 部分（约 150/268） | ~150 |
| `mcp/tools/canvas.py` 中 `canvas_apply`/子图/状态（约 78/138） | ~78 |
| `mcp/api/canvas.py` 中传递与回执（约 65/145） | ~65 |
| `workflow/preview/inspection.py` | 155 |
| `storage/node_results.py` 中 tab 归属（约 76/509） | ~76 |
| `workflow/preview/{cache_sync}.py` + `file_chain.display_cached` | 30+40 |
| 合计 | **≈1678** |

参照分母：本审计相关实现约 **3790 行**（见 §4 表），故约 **44%**。保留 `workflowActions.ts`（146）与 WS 传输。

### (ii) 去掉修订号，改单写者文件锁

可删：`canvasBridge.ts` 的 `revision()`+`ensureCurrent`（≈24 行）、`canvasActions.ts` 的 `editFingerprint` 调用点（≈6）、`workflowActions.ts` 的 `revision()`/`FILE_CONFLICT`（≈10）、12 个工具签名中的 `expected_revision`（含 `Revision` 类型与 `schemas.py` 的 UUID 校验 ≈30）、`GRAPH_CONFLICT`/`FILE_CONFLICT` 分支（≈15）、`preview/settings` 的 `expected_revision`（≈20）。合计 **≈105–150 行**，MCP 工具文档与测试另计（`tests/integration/test_canvas_api.py` 中 3 个冲突相关用例，`workflowActions.test.ts` 1 个）。

失去的能力：并发外部编辑检测（含 ComfyUI 原生 Ctrl+S 与手工改文件）；同一 `save_as` 目标名被两次写时的 `WORKFLOW_EXISTS` 提前判定（`os.link` 仍会炸，但错误更晚更糙）；Agent "读后写"一致性。

关键限制（【分析推断】）：**文件锁挡不住 ComfyUI 原生保存入口**——它由宿主前端直接写 `userdata`，扩展无法参与加锁。因此"单写者锁"只能保护 Agent 自己，无法替代 revision 保护人类用户的改动。结论：**graph revision 不可删**，可删的只有 `previews/settings` 那一份。

### (iii) 去掉幂等 `request_id`，改"请求后回查"

可删：`service.py` 的 ticket 复用分支（≈12）、`command_status` 工具 + `api.command_status` + `routes.py:180-185`（≈16）、`canvas_command_status` 在 12 个工具里的 `request_id` 参数（签名与文档 ≈24）、`validate_run_receipt`（≈11）、`execution/service.py:_workflow_receipt`（≈22）、`workflow_status` 的 `request_id` 分支（≈15）、`runCanvas` 的 `/jobs/{id}` 预查（≈8）。合计 **≈108–160 行**。

失去的能力：
- `workflow_run` 侧几乎不失去：`prompt_id=command_id` 本身就是持久回查键（`canvasRun.ts:97`），`GET /api/jobs/{prompt_id}` 跨重启可查。**run 的 `request_id` 与 `command_id` 是同一个值**，重复表达。
- 文件写入侧（`workflow_save`/`import`/`rename`/`delete`）**会失去唯一确认手段**：回查只能"列出目录 + 比对 SHA-256 内容"，`unconfirmed` 时无法区分"我写的"与"用户写的"。风险等级从"可判定"降为"需人工"。结论：**run 侧可合并成单 id，文件侧必须保留**。

### (iv) 去掉标签级缓存，改工作流级缓存

可删：`storage/node_results.py` 的 `sync_page`/`close_page`/`_retire_tab`/tab 分支（≈76）、`workflow/preview/cache_sync.py`（30）、`frontend/src/host/workflowCache.ts`（240）、`nodeResultScope.ts`（32）、`preview/file_chain.py` 的 `tab_node_scope` 与跨 tab 路径校验（≈12）、`preview/routes.py` 的 `cache_node` 分支（≈12）、`preview/schemas` 的 `CacheNode`（6）、`node_components/preview/fitsPreview.ts` 的 `cache_node` 注入（≈8）、`workflowCache` 在 `canvasBridge.ts` 的接线（≈6）。合计 **≈422 行**。

失去的能力：未保存草稿的预览与结果（无 workflow id 可作作用域）；同一文件开两个标签时各自的缓存（预览会互相覆盖）；删除节点即回收（工作流级缓存只能在关闭工作流时清理）。

结论：这是**双模型（磁盘文件 + 未保存画布）产生的必要成本**，不是自造。若产品接受"预览只对已保存工作流生效"，可省 422 行；这是一条需要产品确认的分界线。

---

## 四、双份状态（磁盘文件 vs 在线画布）的复杂度占比

估算方法：先按"单职责文件"取 `wc -l` 实测值；对混合职责文件按函数边界取比例份额（逐个函数阅读后估计，非行数平摊）；测试不计入。

| 归属 | 组成 | 行数 |
| --- | --- | --- |
| 仅因"在线画布"存在（前端） | `canvasBridge` 289 + `canvasActions` 260 + `canvasRun` 113 + `workflowCache` 240 + `nodeResultScope` 32 + `canvas` 63 + `nodeSearch` 46 | **1043** |
| 仅因"在线画布"存在（后端） | `canvas/service` 86 + `canvas/routes` 268 + `canvas/schemas` 64 + `host/canvas_bridge` 51 + `mcp/tools/canvas` 138 + `mcp/api/canvas` 145 | **752** |
| 缓存按标签分层 | `node_results` tab 部分 76 + `cache_sync` 30 + `file_chain` tab 部分 12 + `preview/routes` cache 分支 12 + `preview/schemas` CacheNode 6 | **136** |
| 执行回执与状态 | `execution/{routes,service,artifacts,schemas,extract_failures}` 410 + `results.py` 96 + `workflow_files` 48 + `mcp/tools/workflow` 82 + `mcp/api/workflow` 116 | **752** |
| 会话/连接登记 | `mcp/runtime/connections` 141 + `mcp/discovery` 94（shared，按一半计 47） | **188** |
| 节点调参（依赖活画布） | `preview/inspection` 155 + `mcp/tools/node_tuning` 29 | **184** |
| 文件与草稿同步（`workflowActions`） | 146 | **146** |
| 合计 | | **≈3260** |

占总数 3260 中，直接为"同时管理磁盘文件与在线画布"引入的部分（第一、二、三、七组 + 第四组的 `unconfirmed`/`partial` 分支约 120 行）：

= 1043 + 752 + 136 + 146 + 120 ≈ **2197 行 ≈ 67%**。

【分析推断】若只保留文件库（无在线画布），剩余约 1060 行（执行回执 + 文件写入 + 会话登记）即可覆盖；即**约 2/3 的工作流管理代码在服务"在线画布"这一条通道**，而它服务于一个用户场景：Agent 在用户正在编辑的画布上直接改参数并立即看到预览。参照分母：后端 26461 行、前端 14095 行，该面占后端 12%、前端 8%。

---

## 五、高风险点

| 若删除 | 后果 | 级别 |
| --- | --- | --- |
| `expected_file_revision`（rename/delete） | **静默覆盖/误删**用户在工作流库中手工改过的文件；宿主不做版本校验（contracts.md:177 自认） | 数据丢失，禁止删除 |
| graph revision / `expected_revision` | **脏执行**：用户拖动节点或改参数后，Agent 用旧快照提交，结果与眼前画布不符；`workflow_save` 会把旧图落盘覆盖用户草稿 | 数据丢失 + 错误结果，禁止删除 |
| `workflow_open` 复用 `activeState` | 改为"总是读磁盘"会**丢弃未保存草稿** | 数据丢失，禁止删除 |
| `command_id` 去重 | `unconfirmed` 后重试 → `workflow_run` 重复提交（`prompt_id` 相同会被宿主接受为新 job？【分析推断】`/api/jobs/{id}` 已存在则 `reused`，但若首次未落库，重复提交产生第二个 job）；`workflow_save` 重复 → `WORKFLOW_EXISTS`（安全）；`rename` 重复 → 源已不存在（`WORKFLOW_NOT_FOUND`，误导但安全） | 中，run 侧不可删 |
| `unconfirmed` 语义 | 把"可能已执行"当"未执行"→ 重复文件、重复提交；`partial` 同理会诱发二次改图 | 高 |
| `CANVAS_EDIT_IN_PROGRESS` | 用户正在输入的路径被半截值覆盖 → 写入非法 source → 后续节点执行失败 | 中高 |
| `formal_processing` 发布锁 | 预览读到正式结果发布中途的文件 → 视觉错乱或 `FITS_INVALID` | 中 |
| tab 缓存回收（`close_page`/`sync_page`） | `runtime/cache/tab-*` **永不清理**（只在 `recover()` 启动时清），磁盘持续增长 | 中（泄漏，非丢失） |
| `sync_page` 的 tab 归属校验 | 两个页面共用同一 tab id → 一方 `retire` 删掉另一方正在读的目录 → 预览报 `OPERATION_CANCELLED` | 中 |
| `MAX_MESSAGE`/`CANVAS_RESULT_TOO_LARGE` | 大图回执被截断 → Agent 拿到半个 graph 并据此 `apply` | 中 |
| `expires_at` | 慢命令（20s 级 `getNodeDefs`）在 revision 已变后仍写入 | 中 |
| 幂等存储不落盘（现状） | **已存在的风险**：宿主重启后 `canvas_command_status` 返回 404 `CANVAS_COMMAND_UNKNOWN`，Agent 无法判断是否已执行，只能盲重试 | 现状缺陷，建议修复 |

---

## 六、结论

【设计建议】建议删除/简化的 top 5：

1. **删 `PublicHTTP` 写前 `GET status` 探针**（`mcp/api/http.py:146-150`）：每次写多一次往返，`verify_runtime` 已覆盖，约 -8 行 + 全局往返减半。
2. **删 `canvas_open_subgraph` 与 `canvas_list_subgraphs`**，改 `canvas_get(graphs=true)`：减少 2 个工具与 40 行路径拼接/24 层限制代码。
3. **简化 `workflowCache` 300ms 全量轮询**为事件驱动 + 5s 兜底：`workflowCache.ts` 约 -40 行，去掉每 300ms 的 `scan()` 与序列化遍历。
4. **合并 5 组重复工具**（`canvas_find_nodes`/`node_describe`/`workflow_new`/`workflow_import`/`artifact_get`）到既有工具，59 → 54 工具，-5 个 schema 与约 60 行参数校验。
5. **合并双份回执校验**（`api/workflow.py:validate_run_receipt` ↔ `execution/service.py:_workflow_receipt`）为单份，-约 20 行；并**给 broker receipts 落盘**（现在这套 250 行机制在重启后完全失效，是最不划算的部分）。

不可删（连同理由）：`expected_file_revision`（唯一防覆盖）、graph `expected_revision`（唯一防脏执行）、`unconfirmed`+`command_id` 去重（协议缺口，无替代）、`workflow_open` 的 `activeState` 复用（防草稿丢失）、`tab-` 缓存作用域（未保存草稿的唯一身份）、`formal_processing` 发布锁（防半写读取）、`CANVAS_EDIT_IN_PROGRESS`（1 行换防脏执行）、`X-AstroPhoto-Instance-ID` 实例边界（多实例写错宿主）。
