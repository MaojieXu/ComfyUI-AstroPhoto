# 工作流、画布与宿主错误事件清单

现行状态为静态源码核对，未启动宿主、未运行验收。覆盖工作流文件、在线画布、运行与产物回执、宿主装配和生命周期。Core 节点内部与预览、MCP 工具协议分别见对应清单。以下事件名、阶段和证据均为适配提案，新增名称须经现有登记及白名单校验。

## 各事件共同要求

- 已知错误由掌握原因的一层记录到现有 SQLite 诊断库，传播层关联同一故障。架构层已有 `http.request` 记录时，补充结构化原因和关联，避免同一错误重复计为主故障。原生 HTTP 响应与 WebSocket 终态须分别核对，HTTP 200 不代表命令成功。宿主独立保存的工作流或队列历史不是诊断写入的证明。
- 浏览器业务回执直接携带操作、阶段、安全原因和可用编号，详情及复制均不查询诊断库。浏览器断连而请求是否送达未知时，说明“未收到回执”和已知阶段，保留命令号或本地关联号，不虚构事件号和业务终态。无浏览器可达时，在可用宿主状态和调用方回执中保留具体事实。
- 编号优先复用 request_id、command_id、session_id、target_id、task_id、prompt_id、node_id 或 runtime_instance_id，按入口实际掌握的值填充。仅保留动作类别、大小/数量、HTTP 状态、已完成数和规范化字段名等安全事实。工作流 JSON、用户路径、部件参数原值、原始异常和堆栈不得进普通诊断或复制。多阶段失败明确回滚、部分应用或结果未确认，并提供可安全执行的下一步。

## 工作流文件及画布协议

| 触发与源码 | 当前信号及缺口 | 建议写入和独立反馈 | 验收建议 |
| --- | --- | --- | --- |
| 新建/导入文件请求来源不允许、请求长度缺失或超过 4 MiB、JSON/Schema/UTF-8 编码错误。 `astrophoto/workflow/canvas/routes.py::create_workflow` | 返回 `UNAUTHORIZED_CANVAS_OPERATION/CANVAS_REQUEST_TOO_LARGE/INVALID_CANVAS_REQUEST`，原生响应仅代码，校验阶段与具体原因不可区分。 | 路由使用 `http.request`，阶段 authorize/read_body/validate_body/encode_content，区分拒绝、大小超限、无长度和负载不可解码。保留 request_id、大小级别。 | 对照同源拒绝、缺少长度、超限、语法错误和非法编码。 |
| 路径不合法、根目录未配置、受检路径不安全或越界。 `astrophoto/host/workflow_files.py::workflow_path`；`canvas/workflows.py::validate_workflow_command` | 前两类分别是 `INVALID_WORKFLOW_PATH`、`WORKFLOW_LIBRARY_UNAVAILABLE`，路径内部原因合并。 | 文件域 `workflow.file`，validate_path/locate_library，保留动作和安全规则类别，提示检查文件名或打开有效工作流库。 | 覆盖遍历、链接、后缀与缺根，确认原始路径不外泄。 |
| 创建目录、写入或同步临时文件、原子发布失败；目标已存在；临时文件清理失败。 `host/workflow_files.py::create_workflow_file`、`canvas/routes.py::create_workflow` | 目标冲突为 `WORKFLOW_EXISTS`，其他 I/O 返回 `WORKFLOW_WRITE_FAILED`，异常兜底 `INTERNAL_STORAGE_ERROR`；清理失败只进 logger，可能已成功发布。 | 文件域 `workflow.file`，prepare_directory/write_staging/sync_staging/publish/cleanup；同名明确无需覆盖，记录可确认的 I/O 类别、发布状态与 request_id。清理失败不把已发布文件误报为未保存。 | 注入不可写、磁盘满、原子发布失败和仅清理失败；确认已有文件未被覆盖。 |
| 浏览器文件列表/读取/打开/保存/重命名/删除。 `frontend/src/host/workflowActions.ts` | 非法路径、坏文档、HTTP 404/409、换名冲突、打开的工作流、禁止覆盖均已有不同代码；其他 HTTP 状态、刷新后列表未反映变更、响应解析或操作抛错可能降为通用失败。 | 浏览器文件层 `workflow.file`，validate_document/request_file/apply_file_change/reconcile_listing；区分明确拒绝和变更后未获验证。保留动作、HTTP 状态、命令与请求号；无回滚证据时先刷新核对。 | 不存在、重名、非法结构、打开中、刷新失败、落盘后响应丢失。 |
| 工作流列表回执越界、结构无效、库不可用、路径检查失败。 `canvas/workflows.py::validate_workflow_listing`、`canvas/routes.py::socket.on_reply` | `WORKFLOW_LIST_INVALID/WORKFLOW_LIBRARY_UNAVAILABLE`，多个条件混合为同码。 | 后端 `canvas.command`，validate_reply/resolve_library，写出可证实的问题类别与 action、command_id。回执中保留稳定反馈。 | 伪造超量或越界列表，注入库读取失败，确认不会成为“没有工作流”。 |
| WebSocket 无 Origin/不可信、超过 16 页；Agent 请求不符合来源条件或实例不符；请求体超限、解码失败、命令无效，比较动作不合法。 `canvas/routes.py::socket/agent` | 已有授权/实例/请求/容量码。部分 body JSON 读取失败被置为空请求，大包和 schema 缺项可能合并。 | 接入 `http.request` 阶段 authorize/check_instance/read_body/validate_command，记录请求大小类别和动作；拒绝响应提供请求号，不回显来源标头。 | 浏览器与 Agent 授权分别验证、错误实例、截断、超限和无效动作。 |
| 同号命令不同负载、跨多页改名/删除、目标页不在线、活动命令池满。 `canvas/service.py::CanvasBroker.dispatch` | `COMMAND_ID_CONFLICT/WORKFLOW_PAGE_AMBIGUOUS/CANVAS_UNAVAILABLE/CANVAS_BUSY`，无领域事件。 | broker `canvas.command`，validate_command_id/select_page/admit_command；保留 command_id、页数或队列大小。界面分别说明重用编号冲突、切换目标页或等待。 | 同号同载荷重放不计失败；同号不同载荷、多页、关闭页、256 个活动命令分别验收。 |
| WebSocket 发送失败、等待 5 秒未获回执、10 秒完成截止、断开导致命令无终态。 `canvas/service.py::dispatch/finish/disconnect` | 回执均可能为 `unconfirmed` 而无原因。发送 `wait_for` 超时未处于其显式发送异常分支，需验证实际传播。 | broker `canvas.command`，send_command/wait_reply/disconnect，区分发送失败、暂时超时及最终无回执；为一次命令复用编号，迟到有效回执可确认且防重复执行。禁止把无回执描述成“未修改”。 | 注入发送阻塞、断连、迟到回执、回执丢失，核对再次查询。 |
| 畸形 WebSocket JSON/无效收据、未知命令、跨会话、已完成重复收据、结果过大。 `host/canvas_bridge.py`、`canvas/routes.py::socket.on_reply` | 无效或迟到回复被忽略；超长结果返回 `CANVAS_RESULT_TOO_LARGE`。`workflow_get` 的大小边界与普通结果不同。 | bridge `canvas.protocol`，decode_reply/associate_reply/check_result_size。坏消息可限频记安全计数，无有效编号时按 session 关联；合法重复回执作为幂等结果。 | 非 JSON、坏 Schema、外部回执、重复回执、两种结果限额。 |
| 工作流/节点回执查询未知、产物编号无效、储存未开、登记结果不可用、预览比较/检查异常。 `canvas/routes.py::agent/live/on_reply` | 代码与状态有回执，部分检查异常统一为 `INTERNAL_STORAGE_ERROR` 或 `SOURCE_UNAVAILABLE`；不得把节点本身错误重记为主故障。 | 请求层保留 query_receipt/resolve_output/inspect_node 阶段；预览责任层写根因，此处关联 command_id/target_id/node_id。 | 对比错误 ID、过期、业务库关闭及已有预览主故障。 |
| 缓存快照太大、结构无效、同步失败、断开清理失败。 `canvas/routes.py::reconcile_cache/disconnected`、`frontend/src/host/workflowCache.ts` | 缓存同步返回 code/修订；断开清理失败只进 logger，业务错误不可与主图编辑混为一谈。 | 缓存层复用现有写入或 `canvas.cache`，validate_snapshot/sync/retire；session、revision、条目数；确认图操作是否已生效。 | 错误快照、存储拒绝、I/O 失败与断开期间清理。 |
| 浏览器已切换目标、版本冲突、只读、编辑中、命令过期、宿主不支持、子图/节点不存在、要求根图。 `frontend/src/host/canvasBridge.ts`、`canvas.ts` | 现有错误代码到回执；有些坏消息只等待后端超时，界面未必显示具体原因。 | UI/bridge `canvas.command`，resolve_target/check_revision/check_capability；保留 command_id、target_id、scope 和节点 ID，提供回到对应工作流或重新读取提示。 | 切换标签、在途编辑、根图/子图、只读和过期。 |
| 动作参数无效，节点未注册/不存在，端口不存在/不兼容/被占，Widget 不存在/不可编辑/值无效，新增/删除/连接/断开失败，批量部分应用，应用后预览请求失败。 `frontend/src/host/canvasActions.ts`、`canvasBridge.ts`、`canvas.ts` | 多有明确代码；应用后预览失败只记控制台，批次可能部分完成。 | 浏览器 `canvas.command`，validate_edits/apply_edits/request_preview；保留命令与编辑序号、类型、节点/端口编号、已应用数。应用结果和预览状态独立。 | 校验失败零应用、下游失败部分应用、预览失败不回滚已完成编辑。 |

## 执行与宿主事件

| 触发与源码 | 当前信号及缺口 | 建议写入和独立反馈 | 验收建议 |
| --- | --- | --- | --- |
| 已存在任务查询返回不同 ID 或不可读、画布忙/不支持、序列化后图改变、请求体坏、队列返回拒绝、提交后回执不确定。 `frontend/src/host/canvasRun.ts` | 部分使用 `WORKFLOW_JOB_LOOKUP_UNAVAILABLE/CANVAS_BUSY/GRAPH_CONFLICT`；提交后是否入队靠任务查询，不能归并到执行失败。 | `workflow.run`，lookup_job/snapshot_graph/submit/confirm_submission；保留稳定 command_id、实际 task_id、HTTP 状态或尚无任务回执。已接收但未确认时可按编号查询，不盲重试。 | 相同命令去重、提交前拒绝、提交后断线、不同任务回执。 |
| 运行/取消/产物路由未授权、实例不匹配、缺查询编号或同时给两种编号。 `astrophoto/workflow/execution/routes.py::workflow`（按路由实际处理器核对） | 原生响应有错误码，部分未登记码变为 `INTERNAL_STORAGE_ERROR`。 | `http.request` 补 authorize/check_instance/validate_selector，回执带 request_id。 | 实例错配、两者缺失、两者同时给定、码登记覆盖。 |
| 无对应提交收据或收据语义无效；宿主作业状态错误、ID 不同、终态缺输出；取消能力不存在或取消收据无效。 `workflow/execution/service.py`、`schemas.py` | `WORKFLOW_REQUEST_UNKNOWN/INVALID_RESPONSE/JOB_CANCEL_UNAVAILABLE`，多条证据共用码。 | `workflow.run`，resolve_submission/validate_job/validate_cancel，区分任务未知、宿主拒绝与取消结果未确认。保留可核实的请求与任务编号。 | 错误 ID、终态无输出、缺取消能力、取消后损坏回执。 |
| 队列查询主机不可达、超时、HTTP 拒绝、非 JSON 或响应结构不对。 `astrophoto/host/queue.py` | `HOST_JOB_UNAVAILABLE/INVALID_RESPONSE`，查询失败无法确定任务状态。 | 宿主队列适配 `workflow.run`，connect_host/request_job/decode_job，区分网络、超时、状态码与 Schema；回执说明未能读取，保留任务编号。 | 客户端超时、非 2xx、错误 content type、非对象。 |
| 产物未出现在宿主历史、历史结构异常、业务库未开、登记文件 I/O 不可用。 `workflow/execution/artifacts.py`、`service.py::artifact` | `ARTIFACT_NOT_FOUND/INVALID_RESPONSE/STORAGE_NOT_OPEN/OUTPUT_UNAVAILABLE`，业务/宿主产物分支需分开。 | `workflow.artifact`，locate_history_output/validate_artifact/open_registered_output，记录 task_id、产物编号与已知状态。 | 历史缺条目、畸形产物、未开库、登记文件被移走。 |
| 初始化资源失败、不合法扩展标识、已知进程资源忙，退出清理或外部动作失败。 `host/integration.py`、`host/bootstrap.py` | 初始化可抛 `INTERNAL_STORAGE_ERROR`，部分 bootstrap 失效降级，未统一归入可查宿主阶段。 | `host.startup` / `host.shutdown`，initialize_resources/close_resources，准确区分拒绝和运行失败；诊断未 attach 时保留进程状态及既有用户入口的安全原因。 | 不可写临时目录、竞争资源和清理抛错。 |
| 节点声明/预览登记、宿主依赖或信任判定、缓存 provider 注册、路由注册、注册失败后卸载、MCP 启动及 runtime 绑定。 `host/extension.py::on_load` | 路由注册失败有 `host.startup/register_routes/handler_exception`；前置分支没被该捕获包围，缓存注销抛错可能影响原异常记录；成功事件早于部分后续动作。 | 复用 `host.startup`，阶段 bootstrap/register_provider/register_routes/bind_runtime；后续 MCP 降级记录为独立组件事件。保留主异常，清理失败单独关联。 | 分别注入注册、注销、绑定失败；未注册路由时通过可达的宿主渠道查验。 |
| 停 MCP、关业务库、卸载缓存 provider、排空/关闭日志。 `host/extension.py::_install_cleanup` | 业务库关闭失败已有 `host.shutdown/close_storage/store_closing`，后续及其余阶段不都有结构化结果。 | 复用 `host.shutdown`，区分 close_mcp/close_storage/unregister_provider/drain_diagnostics；记录失败步骤和运行 ID，关闭后无法写入则保留安全宿主日志。 | 模拟活跃租约、关闭抛异常、诊断归档失败及重复清理。 |
| 已装版本查不出、宿主接口缺失、运行状态退化；原生文件选择工具启动失败、超时、响应坏、用户取消。 `host/compatibility.py`、`host/native_dialog.py` | 兼容结果使用未知/未确认状态；原生选择异常已有分支，需核对调用方实际呈现。取消不视为错误。 | 状态/本机对话框调用层保留 inspect_host_version/launch_picker/wait_picker/decode_picker 阶段，能判定用户取消时用取消终态。保留操作类别和 request_id；不暴露文件名、路径或程序命令。 | 版本元数据不可读、选择工具无法启动/超时/协议损坏以及正常取消。 |

真实宿主、诊断库断开时前端的显示与复制，以及实际工作流桥接回执兼容性仍待执行。以上条目按等价出口归组，验收时以生产路由注册、浏览器命令分发与事件源逐个回查，每个独立原因分别核验。
