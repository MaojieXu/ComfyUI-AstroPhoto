# 事件清单 08：MCP 与日志诊断

本页是当前工作树的静态调查。表内「建议」表示待实现或待复核的阶段和原因，不代表已登记。按相同所有者和恢复动作合并出口。业务工具的领域错误见对应业务页。本页覆盖其 MCP 协议、传输及投影出口。Siril 专属业务不纳入。

MCP 当前内置模式通过事件 sink 投递至宿主 `diagnostics.sqlite3`。自动发现模式下的 `tasks.sqlite3` 是导入任务来源账，不是日志回退库。独立 MCP 没有可靠的宿主写入 sink 时，工具结果仍须保留具体错误和可用的关联信息。MCP 顶层可安全返回操作、阶段、已证实原因、是否收到响应、是否可能已提交及排查办法。浏览器诊断入口须把上述信息从当前错误响应直接显示和复制。路径、绑定密钥、确认令牌、游标原文、请求和响应正文、原始异常与堆栈均不可作为普通事件属性。下面的核验均待执行。

| 编号 / 入口 | 触发与当前证据 | 建议事件和安全字段 | 核验 |
| --- | --- | --- | --- |
| MCP-01 配置 | `config.py` URL 非 HTTP(S)、有凭据、端口无效、查询或片段；当前以 ValueError 拒绝，可能发生在工具调用前 | 启动所有者 `mcp.server / validate_config`，分原因；仅配置项名和启动阶段，明确尚未连接 | 分别传无效配置，确认不尝试连接及不泄漏 URL |
| MCP-02 宿主服务 | `astrophoto/host/mcp_runtime.py` 中启动、监听、停止异常，及可用性连接命令构造失败；已存在 MCP 服务生命周期记录 | 保留 `mcp.server`，区分策略禁用、无法监听、初始化、停止超时，记录端口类别、运行时 ID。策略禁用作为状态 | 占端口、模拟启动与关闭异常；仍可用 AstroPhoto 前端 |
| MCP-03 发现与连接 | `discovery.py`、`runtime/connections.py`、`api/comfy.py`、`api/status.py`，无候选、候选不是 ComfyUI、响应不可解析、版本/能力/身份缺失、多个候选需确认。中间件把 no_candidates 归为 host_transport_failed | `mcp.tool / resolve_host` 按实际探测结果，记录安全候选计数和是否已绑定。多个有效候选为待选择；候选路径及地址不写 | 无候选、混合候选、两个有效候选，确认不会将选择提示写为异常 |
| MCP-04 角色与工具查找 | `server.py` connect 角色过长为 INVALID_ROLE，`discovery.py` 非法工具为 UNKNOWN_TOOL；`runtime/runlog.py::ToolRunLog` 对分派前所有异常记 tool_not_registered，可能错误归类参数校验 | `mcp.tool / validate_request` 或 `resolve_tool`；区分角色、未知工具、缺参、类型错误、协议层拒绝；只记录登记工具名及允许的字段名 | 角色过长、未知工具、合法工具缺参分别断言事件 |
| MCP-05 绑定与目标 | `api/http.py::_response/verify_runtime/get/request_runtime_object` 实例切换、运行时头不符、非绑定模式查诊断、原生端点无法证明身份。写前会 probe，返回头失败在写后也可能发生 | `mcp.http / verify_target_before_send` 或 `verify_target_after_response`，记未发送或结果未确认；恢复建议是回原宿主回查，携带已取得 request_id/mcp_call_id | 分别篡改前置探测和提交后响应头，前者验证没有业务写 |
| MCP-06 本地构造 | `PublicHTTP.send` 非相对路由或 JSON 序列化失败在 mcp.http started 前被拒 | `mcp.tool / build_request` 配稳定原因；记已知方法或字段类型，工具告知未发送 | 非相对路径、不支持值、递归对象 |
| MCP-07 网络 | `PublicHTTP.send` 超时和 HTTPError 均记录 MCP_HOST_TRANSPORT_FAILED/host_transport_failed，工具层仍可能有 TIMEOUT、NETWORK_ERROR | `mcp.http / send_request` 保留超时或连接失败差异、请求方法及允许的路由模板。只有明确未发送才承诺无副作用 | 连接拒绝、响应超时、服务端处理后断连分别验证 |
| MCP-08 HTTP 拒绝 | `record_request` 把 >=400 一律写作 INVALID_RESPONSE/response_contract_invalid；`api/errors.py` 解宿主错误 | `mcp.http / receive_error` 保留已验证的宿主业务码、状态与 request_id；有可信 event_id 时传播同一主故障，无编号时仅记录实际接收证据，勿把正常错误信封误称契约错误 | 正常 4xx 信封、5xx、缺错误码、错误体非 JSON、响应头无 request ID |
| MCP-09 成功响应校验 | `json_object/validate_page`、`api/{canvas,workflow,diagnostics}.py` 及领域客户端分别拒绝非 JSON、非对象、缺字段、批量错项或目标错配。传输当前可能已记 succeeded | `mcp.tool / decode_response` 或 `validate_receipt`，安全字段名、响应状态、请求和操作 ID。写结果不明须用 unconfirmed 并回查，响应正常错误与损坏响应区分 | 2xx 非 JSON、错误类型、目标不匹配、重复或缺项 |
| MCP-10 游标与命名 | `protocol/{pagination,naming,payloads}.py` 错误游标/跨查询使用、非法名称标识、查不到/有歧义等 | `mcp.tool / validate_cursor, resolve_reference, validate_arguments`，记参数名和匹配数量，不写游标及用户名称 | 跨查询游标、空/歧义资源、无效组合参数 |
| MCP-11 确认 | `protocol/confirmations.py`、`operations/*/deletion.py`、校准操作处理缺确认、用户未确认、确认过期或目标变化、预检回执异常、执行结果未确认 | `mcp.tool / validate_confirmation` 或 `reconcile_receipt`；安全布尔状态、匹配目标的已授权 ID；区分正常等待确认和真正拒绝 | 跨目标重用、过期、拒绝确认、提交后断连；无盲目重复删除 |
| MCP-12 操作回执 | `runtime/runlog.py::record_operation/ToolRunLog` 处理 operation_id、连接/任务状态，rejected/failed/unconfirmed/cancelled 目前走 generic tool_handler_exception；cancelled 加 failure_role 可能违反事件登记约束 | 以任务实际阶段和结果区分，记录操作/请求/事件 ID，取消使用无 failure_role 的取消语义，异常类保留安全类型 | 成功受理、取消、业务拒绝、不确定、抛异常及提交后断网 |
| MCP-13 来源账 | `runtime/task_origins.py` 打不开来源账、读失败、实例已变、来源不可用。现有 TASK_ORIGIN_STORAGE_ERROR 等文案已区分提交前与查询时 | `mcp.tool / record_origin` 或 `lookup_origin`，保留无提交/回查原宿主等事实和已知编号；诊断正常时写入独立诊断库 | 模拟账写拒绝、读损坏、实例变化、无原宿主 |
| MCP-14 事件投递 | `runtime/runlog.py::record` sink 异常被捕获；`ToolRunLog` 未知异常仅记异常类型和统一错误码 | 已知 ToolError 用登记原因；未预见异常保留执行阶段和安全类型；sink 本身失败不改写工具业务结果，由有界计数留证 | sink 抛错，断言工具错误仍完整，且无递归报告 |

| 编号 / 入口 | 触发与当前证据 | 建议事件和安全字段 | 核验 |
| --- | --- | --- | --- |
| LOG-01 入队 | `runlog.py::record/_enqueue`、`log_events.py`：未绑定、停止/重置、无效事件、队列/字节满。登记约束覆盖事件名、来源、阶段、原因、结果、角色、关联 ID、附件和属性大小/类型 | 既有 `logging.records_lost` 汇总可观测丢弃，核对无绑定及 detach 丢失；禁止把失败事件再次投同一故障队列。若未确认持久化，前端保留业务原因且不给虚假事件号 | 无写端、队列满、非法事件、停机和重置窗口 |
| LOG-02 开库 | `log_store.py::LogStore.__init__/_verify`（错误出口约 297–369、879–882）：旧目录、SQLite 不支持、文件系统模式不支持、路径不安全、锁争用、schema 或 IO。capabilities 传 available/reason | 用既有可用性通道传细分原因；安全阶段、版本能力及锁状态。目标诊断库打不开时只向有界运行时状态和脱敏宿主日志报告，恢复后视实际证据写一次汇总 | 注入所有拒绝原因并验证业务报错反馈继续 |
| LOG-03 持久化 | `LogStore._ensure_space/append` 一带：checkpoint 阻塞、容量耗尽、磁盘/SQLite 写失败、事务回滚；`runlog.py::_serve` 批处理失败有丢失/状态处理 | 记录批次结果、受影响条数、原因和恢复状态；消息只说明写入未确认或不可用；不把已入队宣传为已入库 | 读事务阻塞 checkpoint、满盘、失败事务、恢复 |
| LOG-04 读调度 | `runlog.py::_invoke/_read/_serve`：未附着、停止、繁忙、查询过期、非预期异常；`log_store.py` 读取层 OperationalError | `http.request` 以结构化 DIAGNOSTICS_UNAVAILABLE 和阶段记录可验证原因；无限重试及递归禁用，响应携带真实请求号 | 队列拥塞、期限、关闭、sqlite 读取失败 |
| LOG-05 搜索详情 | `diagnostics.py::_parse/_window/search/get/_selector`，`log_store.py` 游标格式/签名、错查询或代次、错误 selector、无匹配、历史或链接已缺 | 参数错误细分到时间格式/时区、窗口逆序/未来/超限、游标或选择器；无匹配及证据缺口是结果状态，不假定未发生故障 | 有/无匹配、过期、保留期裁剪、非法和跨条件游标 |
| LOG-06 业务回执查询 | `diagnostics.py::_operation/_read_operation` 业务库未开、StorageError、回执缺失或无权读取；现有证据提示，不应抹去已读事件 | 详情响应区分回执未加载、未找到、读取失败，保留已得到的事件及 operation_id | 有节点事件但业务库不可用、存在任务但缺日志 |
| LOG-07 浏览器上报 | `diagnostics.py::report/_check_rate`、`runlog.py::_accept_report`：超速、队列满、写入关闭或不可用、幂等 ID 同载荷重试或异载荷冲突 | 区分收到上报、入队、查到持久事件；原失败和上报失败分别呈现，上报线路自身失败不再上报 | 429、同异载荷、写端关闭、重复上报后只留一条 |
| LOG-08 导出校验及快照 | `diagnostics.py::build`：缺 selector、未来失败时间、无匹配、导出期间存储代次/保留水位/附件变化 | 分支保留原错误、导出阶段、明确须重试或调整查询范围、导出 request_id；日志或附件内容不写事件 | 触发无匹配、修改代次、清理及附件变化 |
| LOG-09 导出写盘与传输 | `diagnostics.py::build` 临时 SQLite 满或失败、OSError、ZIP 生成异常、取消，流传输走 `system/routes.py` | 导出阶段区分临时选择、压缩、传输、中断；已知磁盘满指示释放空间，未确认下载完成则准确描述。继续允许复制原故障 | 故障注入、取消与断网；验证临时文件清理和无成功误报 |
| LOG-10 排空和重置 | `runlog.py::_detach/flush/_finish_detach`、`log_store.py` 约 805–850：排空超时、锁争用、checkpoint 失败、文件状态不安全、移动或关闭失败 | 通过生命周期回执传原因、阶段、是否进入重置和请求编号；将重置前相关错误纳入可用诊断链，其后写入缺口单列 | 阻止排空、占锁、预检和移动失败；核对回执和资料状态 |

跨线关联按 `mcp_call_id → trace_id → request_id → event_id / operation_id`（仅在相应层真实取得时）。批准前核对事件登记表的原因和字段限制。静态清单共 24 个分组，尚未按同版本的全部 FastMCP 注册工具、浏览器上报入口和调用路径验证逐分支覆盖；方案落地验收须对每组展开其独立语义，并分别记录自动化及真实宿主证据。
