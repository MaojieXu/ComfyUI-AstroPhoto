# 内置 MCP 服务

[客户端连接和排障](../modules/mcp.md) · [公开入口](#公开入口) · [领域契约](#mcp-tool-设计规范) · [注册](#领域操作接入)

## 连接与状态

端点、活动记录策略和嵌入式服务器参数见[配置管理](core.md#后端配置管理)。同一监听器的重试沿用启动快照。修改环境变量后重启宿主。关闭等待限于 Uvicorn 的在途请求，不能保证宿主原生退出时执行清理钩子。

[宿主装配](../../src/astrophoto/host/extension.py) 传入可信部署判断及可选业务目录。配置管理器与监听器共享启动快照。非法配置仅向监听器传递失败字段名，独立创建的监听器自行加载配置。默认端点为 `http://127.0.0.1:8765/mcp`。更换端口使用 ASTROPHOTO_MCP_PORT 并重启。当前只面向单用户可信本机，不用 IP 或客户端名称判定业务权限。

| 入口 | 职责 |
|---|---|
| [lifecycle.py](../../src/astrophoto/mcp/lifecycle.py) | 保存本轮配置、启动任务、监听句柄和快照。并发重试共享一次尝试，单个等待者取消不终止公共启动 |
| [server.py](../../src/astrophoto/mcp/server.py) | 组装 FastMCP、随包指南、唯一 Streamable HTTP 生命周期和嵌入式 Uvicorn |
| [HTTP 路由](http.md#已注册接口) | 工作台读取摘要和详情，或由同源浏览器请求重试。不能把 HTTP 连接详情路径当成 MCP 协议地址 |

仅绑定数字回环，拒绝代理转发头、重复 Host 或 Origin、错误端口及其他来源。允许缺省 Origin，提供时须匹配本实例。仅 HTTP 默认端口 80 接受省略端口的等价写法。

宿主直接启动时先运行应用回调，再绑定 HTTP 端口。宿主适配层会预留与 MCP 地址重叠的 HTTP 端口。MCP 监听 socket 在 Windows 保持独占，非 Windows 使用平台安全行为；冲突或预绑定失败时报告 PORT_IN_USE，不寻找替代端口。只有本控制器完成启动后才发布 URL。非 running 时 url 为 null、recent_clients 为空。失败可手动重试原配置，工作台应重读详情。监听就绪或失败时通知已打开的面板重读状态。停止优先于迟到的启动结果。

嵌入式 Server 不接管主线程信号。由外层管理 FastMCP lifespan，避免 Uvicorn 重复进入。serve 边界单独隔离启动时的 SystemExit。连接重置时遵守有界优雅关闭，避免在外层再次无限等待，资源排空见[应用生命周期](architecture.md#取消与关闭)。

### 嵌入式 SDK 隔离

- 监听任务在独立 Context 中创建，不继承 HTTP 重试的 trace_id。MCP 工具失败日志通过公共线程执行机制写入，日志异常仅输出安全诊断，原错误与核账编号不变。
- Uvicorn 即使使用 log_config=None，也可能在 access_log=False 时清除共享 uvicorn.access 的处理器。嵌入实例跳过进程级日志配置，在自动选择的 HTTP 协议实例上禁用访问日志。升级 Uvicorn 时核对 h11 和 httptools 的实例开关及共享日志测试。
- 显式指定 FastMCP 的 json_response=False 和 session_idle_timeout="auto"，在 Starlette 构建中间件之前关闭本实例 debug。不改全局 SDK 设置。会话空闲超时与最近活动展示的保留期相互独立。

## 发现与调用

### 节点多组调参

正式单输入逐帧节点（如 Siril 自动拉伸）按发布端口保存输入引用、数值或布尔参数和程序身份。比较时租用原图和基准结果，通过同一适配器生成候选面板，不替换画布结果。批量节点指定目标帧。原生 IMAGE Demo 沿用其后端。缺少可复用输入或不支持的节点返回 `PREVIEW_UNSUPPORTED`。

首轮和手动比较的 Current 显示画布当前输出。后续搜索的 Current 显示最新排名第一的候选，标明原编号并从上游原图重新计算一次。每轮仍有 10 个新候选，`computations` 包含重算，三轮依次为 10、11、11。画布参数保持不变。

Auto Stretch 也可用 `search` 替代 `variants`。第一轮传 `{}`，以固定种子 42 在暗部截断 −6～−0.5、目标背景 0.10～0.45 内做拉丁超立方采样。第二轮传 `{"leaders":[1,2]}`，按视觉排序围绕前两名各试 6、3 组并补 1 组全局探索。第三轮保留 leaders 并加 `"finalists":[16,12]`，在前两轮中选两名，测试首选的八邻域及沿次选到首选方向的两组。步长分别为 0.1 和 0.01，越界或重复时取邻近未试点。每轮计算 10 组，按 #1～30 连续编号，后两轮必须沿用首次的 `expected_generation`。

`node_preview.compare_parameters` 通过 `call_tool` 一次提交 1～10 组 `variants`，例如 `[{"targetbg":0.15},{"targetbg":0.35,"linked":false}]`。先用 `get_node` 确认目标，传入 `canvas_id`、`node_id`，多页面时带 `client_id`。需要有效预览，缺失时先 `refresh_preview`。可用 `expected_generation` 固定基准。

每组独立覆盖同一组已发布输入的参数，等价组共享计算。支持单输出、多输入帧节点。`regions` 最多九处，中心归一化，边长最多 512 个源像素。`regions_only` 仅在声明局部等价时裁取输入，否则整帧试算后裁取。固定显示用 `stretch_scope: "shared"` 和 `display_reference: "current"`，按需开启 `statistics`。返回 PNG 拼图、参数、输入代次、区域和实际计算次数。候选不发布、不写画布。

`compare_parameters` 可传 `comparison_id` 和 `candidate_ids` 复查入围组。整张小拼图可复用，其他情形按所选候选重算。获准采用后，`update_node` 传版本、比较编号及 `candidate_id`，不得混入额外编辑。发现过期时重新读取。`get_node` 的 `inputs` 提供上游节点和槽位，序列选择先传 `include_members`，再以 `member_generation` 和文件名修改。

### 复用边界

- 先查锁定版本的 [FastMCP Tools](https://gofastmcp.com/docs/servers/tools)、[Tool Search](https://gofastmcp.com/docs/servers/transforms/tool-search) 和 [Pydantic JSON Schema](https://docs.pydantic.dev/latest/concepts/json_schema/)。复用 SDK 的协议、客户端与工具结果，复用业务模型的校验和 Schema 生成。保留适配时说明框架在哪个实际场景无法满足项目契约。
- 默认目录只公开四入口。分类列表只提供分类信息，分类下先列摘要，按操作名获取 Schema。公开指南不复制全量业务清单。列表过滤不负责禁止按名称直调，实现时同时保护发现和直调两条路径。
- 接入操作时复用共享模型，核对参数有无额外包装、类型强制转换和字段别名。声明可见性与执行权限，调用时重新检查。不要将含内部引用的提交对象直接交给通用序列化器。取消时核对持有资源的线程实际结束。
- 修改发现或执行机制时，从工具声明、参数模型和正式调用方核对身份与权限。初验只选一次进程内参数映射或权限判断。多领域 Client、真实监听、进程退出和隔离宿主验证按[专项范围](../testing.md#本地测试分级)执行。

### 公开入口

[PublicToolKind](../../src/astrophoto/mcp/discovery.py) 统一声明四个公开工具名称，保留名检查和调用白名单从中派生；[PublicToolEntry](../../src/astrophoto/mcp/entrypoints.py) 负责单个公开工具的调用与错误封装。业务操作加入 PublicOperationCatalog，不能直接注册到 FastMCP。工作线程通过 `run_blocking_work(..., worker_event_source="mcp")` 执行。

显式返回 [CommittedWriteReceipt](../../src/astrophoto/core/receipts.py) 的操作，提交后输出模型校验或 JSON 投影失败时返回 `WRITE_UNCONFIRMED`，附 `serialize_response / receipt_invalid` 和经筛选的回读标识。普通输出或未预期异常返回 `INTERNAL_ERROR`，只公开受控错误码、消息、请求编号及筛选后的 `stage`、`reason_code`，不透传原始异常、参数、路径或堆栈。此保护限于应用投影，不能保证客户端收到网络响应。

正式包只公开[四个入口](../../src/astrophoto/mcp/entrypoints.py)。普通客户端首次连接按以下顺序验证。

1. 调用 `usage_guide`，参数为 `{}`。核对使用说明和当前分类。
2. 调用 `list_tool_categories`，参数为 `{}`。正式装配提供 equipment 和 assets，可信本机 ComfyUI 宿主还提供 [workflow](#实时画布)。校准只复用素材筛选及统计。替代装配或无可见操作时允许空目录，不据此判断设备数量。
3. 用 `list_category_tools` 按需发现。仅传 `{"category":"assets"}` 按声明顺序返回可见操作的 name、description、readOnly。增加 `"names":["asset_search","asset_get"]` 按请求顺序返回 name、description、annotations 和 inputSchema。仅需检查返回结构时再加 `"include_output":true` 获取 outputSchema。已知操作可跳过摘要，已知参数可直接执行。
4. 通过 `call_tool` 传入 name 和 arguments。省略 arguments 等于空对象，显式 null 非法。

names 省略或 null 表示摘要。空列表、重复名、空白名或未指定名称却请求输出均返回 INVALID_REQUEST。可见分类内只要含未知、跨分类或隐藏名称，整批返回 UNKNOWN_TOOL，不透露哪一项不可见。include_output 默认为 false。

`call_tool` 的 `arguments` 按公开 Schema 严格校验：分页 `limit` 与游标 `after` 只接受 JSON 整数，`kind`、`view` 等只接受声明枚举值；字符串数字、越界值和未知枚举返回 `INVALID_REQUEST`。HTTP 查询串的十进制解析只存在于 HTTP 适配模型，不作用于 MCP arguments。

[PublicOperationCatalog](../../src/astrophoto/mcp/discovery.py) 从同一声明生成可见目录和参数校验。隐藏列表不能防止按名调用，因此具体业务不直接注册到公开工具表。执行时重新检查可见性、权限和实际存储。HTTP 和 MCP 共享服务，MCP 不伪造 HTTP 身份头。

协议错误交给 SDK。工具失败检查 is_error 和 request_id。未知或不可见名称统一 UNKNOWN_TOOL，未知分类 UNKNOWN_CATEGORY，输入问题 INVALID_REQUEST。提交结果不确定时只使用公开的回读引用，禁止自动重放。不要记录原始参数或任意工具名。

公共入口在分派前用 `bind_log_context` 绑定本次 `request_id`，贯穿工作线程、失败响应与日志。并发调用各自隔离，取消或返回后恢复父上下文。无需复制 HTTP 关联号。

[恢复提示](../../src/astrophoto/mcp/recovery.py) 根据公开事实生成简短英文指引。只引用已声明操作和字段。重名、名称未找到或角色不符时用对应列表的 `exact_name` 和 `status=all` 查证；版本冲突先读最新记录，受保护的组合另存；删除确认失效须重新预检。区分提交未知与已提交但回执不可用，两者都回原库核对，不自动重放。

## MCP Tool 设计规范

适用于新增和调整领域操作。先用一句用户请求走通调用过程，再确定参数和结果。具体业务规则以[跨端契约](../contracts.md)和已确认的领域决定为准。下文的设备示例只说明设计方法，其他资源是否支持按名称引用，需要按各自的唯一范围和生命周期判断。

### 从用户任务到调用

| 编号 | 设计要点 | 如何判断 |
|---|---|---|
| 01 | 从 Agent 可获得的信息出发 | 写出用户目标、已给出的信息、还需查证的事实和完成标志。数据库生成的主键、内部状态和推导结果不要求 Agent 预填。 |
| 02 | 渐进式发现 | 沿用[四个公开入口](#公开入口)。分类说明能完成什么，操作描述说明何时选用、必要前提和副作用。按[公开入口](#公开入口)批量取所需定义。 |
| 03 | 控制调用成本 | 沿用户任务统计调用次数、输入、输出、反复回填的标识和失败恢复成本。按需发现和分页，保留身份、版本、单位、顺序和限制。计量见 [Token 基准](../../tests/performance/mcp/README.md#token-基准)。 |
| 04 | 减少无效往返 | 已知目标且满足操作前提时，直接使用已有输入或上次结果。仅为搬运标识符而增加的查询可以优化。消歧、版本核对、影响预检和用户确认不得省略。 |
| 05 | 区分当前名称与稳定身份 | 先明确唯一范围、大小写、空白、改名和名称复用规则。名称只能在确定的范围内精确解析。用户已选定实物、引用历史记录或确认破坏性操作时，沿用已核实的稳定 ID。 |
| 06 | 明确参数语义 | 在 `arguments` 内直接表达业务字段。用[输入模型](http.md#何时新增模型)声明类型、必填、缺省、可空、互斥、数组顺序与替换语义。Schema 和运行时校验保持一致，跨字段前提在操作描述中说明。 |
| 07 | 消歧与缺失 | 搜索命中不等于选定目标。只有型号、简称或多个候选时，列出足以区分的资料，请用户指定。精确引用不存在时返回可定位的错误，不猜第一条、不自动创建或恢复。 |
| 08 | 按业务结果确定操作粒度 | 优先检查现有操作能否表达同一意图。应当原子完成的多表变更交给同一 Service。权限、确认范围或失败后果不同的动作分别处理，避免按表逐个暴露写操作。 |
| 09 | 让结果支持下一步 | 创建或更新后按业务需要返回实际 ID、版本、名称及关键关系。需要继续分页时返回游标。异步受理应提供后续查询依据，不能把已受理报告为已完成。 |
| 10 | 错误可恢复 | 通过受控错误码、字段、原因和请求编号区分修正输入、重新选择、重新读取与结果核对。错误字段对应调用者实际使用的参数。不得回显任意原始输入、内部异常或确认凭据。 |
| 11 | 保护写入 | 调用时重新授权，在事务内复核可能变化的身份、版本和引用。版本冲突保留用户意图，不自动换版本覆盖。删除按影响范围预检并确认。结果未知只在原库回读，不能因内容相同或记录消失就认定本次写入成功。 |
| 12 | 核对实际调用路径 | 用一个任务示例走查参数、调用成本、结果和副作用。实测须另获授权，只有同一模型、同一口径的测量才可支持 Token 节省结论。 |

### 身份选择与调用示例

| 操作 | 优先使用的依据 |
|---|---|
| 搜索 | 用户提供的名称、关键词和筛选条件。候选摘要应足以区分同型号资源 |
| 读取 | 当前接口支持的稳定 ID，或该领域已明确支持的唯一名称 |
| 创建 | 用户提供的新资源资料，自身 ID 由后端生成 |
| 建立关联 | 已选定对象的 ID，或在写事务内可唯一解析的当前名称 |
| 修改 | 已核实的目标身份和适用的版本条件。目标身份与待更换的成员引用分别表达 |
| 删除 | 预检对应的稳定 ID、版本和有效凭据。范围变化时重新预检并取得确认 |

例如用户要求“用主机、镜头和 Ha 建立星野组合”。若三者均是确切设备名，发现工具后可直接使用[按名称建组](#组合成员按名称或-id-引用)的请求。若“主机”指的是先前已经选定的一台相机，则沿用其 `camera_id`。若用户只说“用 ASI2600”，先搜索并区分同型号实物。三种路径共用相同的成员校验与写事务。

创建成功后可从 `SetupDetail` 取得组合 ID、`row_version` 和有序成员。需要核对其他入口是否同步时再从该入口回读。请求中断时按[回执与故障](database.md#9-回执与故障)处理，不能把一次核对变成第二次创建。

### 开发前自检

按本次操作涉及的风险核对，已有设计和测试能回答的问题直接复用，无需另建报告或审批步骤。

- 用户原话能提供哪些参数？哪些事实必须查证，哪些标识可以由服务解析？
- 现有操作能否完成任务？能否减少无意义的调用、嵌套和重复字段？
- 名称缺失、重名、改名或被复用时，如何防止选错资源？
- 公开结果是否足够完成下一步？若请求失败，Agent 能否判断应修正输入、重新确认还是只读核对？
- 重复提交、过期版本和确认失效会产生什么后果？谁负责权限、事务和最终一致性？
- 复用了哪些已有服务和规则？哪个代表输入最能区分本次差异？哪些真实副作用还待验收？

### 短编号与核账

选定资源沿用整数 ID。用户提供精确名称且业务可唯一解析时直接用名称。临时对象先查其生命周期内已有的编号。确需映射时说明原值为何必须保留、谁释放引用、失效后如何核账。外部协议要求的标识保留原格式。

工作流桥为页面和画布共用一个随机起点的递增序列，降低宿主重启后旧编号误指新目标的概率。原生图、节点和连线按宿主格式传递。重启、重新连接或刷新后先列出当前画布，跨页面的画布编号无法使用。

[MCP 适配](../../src/astrophoto/mcp/references.py)将预检 preview_id、目录授权 destination、确认 confirmation 和 next_cursor 映射为最多八位的随机整数。翻页把 next_cursor 原样传给 after，保持原查询条件。HTTP 使用原凭据。两端各自预检和翻页，服务继续校验原签名、有效期、权限和版本。删除或修复仍需用户确认具体范围。

引用随目录实例保存在内存中，容量见[短编号注册表](../../src/astrophoto/mcp/references.py)的 `MAX_MCP_REFERENCES`。按库和用途区分，有会话的连接还绑定 MCP 会话。无会话 HTTP 客户端共享本地监听器的引用空间。重启、切换会话、淘汰后可能返回 INVALID_REQUEST / invalid_reference，需重新查询或授权。编号仅用于定位。

导入提交自动生成幂等键。其他要求 idempotency_key 的操作沿用调用者为本次动作选定的简短唯一键，重试或核账时复用。错误 request_id 仅供日志定位。提交结果未知时先通过原预检、操作编号或原键核账。原预检编号失效时查询原库操作列表和回执，无法确认时报告未知，禁止自动重放。

预检原值还用于持久回执查询，目录授权由导出服务管理，签名游标绑定查询条件。复用这些事实可避免分别改变 HTTP 契约、存储结构和分页语义。短编号表的容量只限制内存占用。若提交响应与短编号同时丢失，当前列表只提供候选记录，即使只有一条也无法独立证明归属。

## 实时画布

`edit_workflow` 支持按 `ref` 插入素材，预检失败不写，执行中失败按 `completed` 和 `failed_index` 核对。仅获准正式执行时使用 `run_workflow`，传当前活动画布、预期版本及唯一 `idempotency_key`。素材入库另需 `allow_library_write`。按原 `job_id` 或提交键调用 `get_workflow_job`、`cancel_workflow_job`。原库内先登记宿主编号再提交，回执缺失时只核账。作业完成、可见输出、实际入库分开核对。

通过 `list_category_tools({"category":"workflow"})` 查看[实时操作](../../src/astrophoto/mcp/operations/workflow.py)。先用 `call_tool({"name":"list_canvas","arguments":{}})` 查询已打开标签。多页面返回 SELECT_CLIENT，使用返回的 client_id 定向请求。canvas_id 是页面会话内的数字，刷新后重新查询；已加载画布返回 version，可按需传 include_nodes 读取节点和连接。未加载画布先调用 get_workflow。节点类型用 `list_node` 发现，默认每页 10 项，实例用 `list_workflow_nodes` 查询。逐帧模板节点支持按中英文标题和别名检索，`nodes` 给出摘要和端口类型。用 `get_node_definition` 传入 `type` 获取当前宿主语言的端口和参数说明，`add_node`、`update_node` 按参数 ID 设置值。

前端通过同源 POST /workflow/register 注册官方 WebSocket 客户端，宿主定向发送 astrophoto.workflow，前端编辑原生 Graph 并 POST /workflow/reply 回执。两个路径都使用运行实例身份和 /astrophoto/v1 前缀。服务仅关联在途请求。读取 get_workflow 可取得官方 JSON，未加载的后台标签在列表中节点数为 null。工作流由宿主管理。save_workflow 保存原工作流；save_workflow_as 默认创建新副本，覆盖需确认。另存回执 activated=false 表示文件已保存但没有切换，不能把原画布当作副本继续编辑。保存前注意宿主自动保存设置；要求保护原稿时先另存，再编辑。

检查返回的 ok、data、error。FRONTEND_OFFLINE 时打开前端，RESULT_UNCONFIRMED 时先回读，禁止自动重放。修改、关闭和保存须传读取到的 expected_version；目标是当前标签时传 require_active=true。CANVAS_CHANGED 时重新读取，不自动覆盖。写入激活目标标签，节点编辑针对根图，参数按控件名传标量。get_node 为活动画布返回具名控件和节点定义，后台画布可能只返回序列化值。update_node 和 edit_workflow 可请求 preview；返回 ready 时附图，running 时用 request_id、原画布及节点查询 get_preview，failed 不撤回编辑。edit_workflow 按顺序执行，失败时检查 completed 和零起 failed_index。整图替换使用官方 JSON，改名仅限临时画布。关闭含未保存内容的画布须经用户同意后传 discard_changes，关闭不删除文件。

画布和请求 ID 使用正整数，宿主节点 ID 可为 0。刷新恢复的后台标签在关闭前先加载草稿。整图替换使用宿主的失败恢复路径。开启“变更后自动运行”时，可能触发执行的操作返回 AUTO_QUEUE_ON_CHANGE，仍可查询。经用户决定关闭自动运行后再编辑，Agent 不自动切换宿主设置。

### 工作流参数与覆盖确认

使用 `get_node_definition` 查询定义时，传 `type` 或非空 `types`，后者按请求顺序返回 `data.definitions`。后台 `get_node` 优先读取具名控件值，只有控件名与值能对应时才映射旧数组。工作流缓存目录以宿主实例 ID 区分同名标签。

另存遇到同名且未打开的已保存工作流时，返回 `NAME_IN_USE` 和目标路径。用户确认后，原请求带回一次性的 `overwrite_confirmation`。宿主重新同步文件，检查目标和源版本。原稿、已打开或有草稿的目标不可直接覆盖。

### 从素材库添加节点

先用 `asset_search` 选素材，再用 `list_canvas` 选目标画布。添加序列中的一张时，从搜索的 `match.file_id` 或按当前版本查询的 `asset_files` 取得子图 ID。整组序列省略 `file_id`。

```json
{"name":"add_asset_node","arguments":{"canvas_id":101,"expected_version":1,"asset_id":12,"file_id":27,"position":[320,180]}}
```

单图或序列子图生成「图像来源」，整组序列生成「序列来源」。视频不可添加。节点标题来自素材名或子图文件名。工具沿用画布编辑回执，成功后用 `data.node_id` 继续查询、连线或预览。无效归属或已排除的子图在发出画布命令前返回 RESOURCE_NOT_FOUND。画布同步时创建独立缓存，转换为原生 IMAGE 需连接「转为 ComfyUI IMAGE」。

## 设备操作

设备与组合各自在当前库使用正整数 ID。六个只读操作（两类资源的 get、usage、deletion_impact）在 arguments 里传 `id` 或 `name`，严格二选一。名称精确匹配当前档案，包含停用记录，不按型号、成员或子串推断。设备或组合名称未找到，或设备角色与所用字段不符时，返回 `INVALID_REQUEST`；只公开安全的 `field`、受控原因和恢复提示，不回显用户原值或候选。按整数 ID 读取不存在记录仍返回 `RESOURCE_NOT_FOUND`。列表的 `exact_name` 仍受 `status` 筛选。已经选定的目标沿用 ID，避免名称被复用后指向不同记录。

```json
{"name":"equipment_get","arguments":{"name":"深空主机"}}
```

更新按整数 id 和 expected_version 定位，name 仅表示新名称。删除使用预检返回的 id、row_version（填入 expected_version）和 confirmation，提交前仍需用户确认。数字字符串不作为 ID，`{"name":"12"}` 匹配名称为 12 的档案。

使用 `list_category_tools({"category":"equipment"})` 获取[设备领域](../../src/astrophoto/mcp/operations/equipment.py)可见操作。两个前缀 equipment_ 和 equipment_setup_ 分别提供 list、get、usage、deletion_impact 四个只读操作及 create、update、delete 三个写操作。所有调用通过 call_tool，直接调用领域名返回 UNKNOWN_TOOL。

例如向 call_tool 传入 `{"name":"equipment_list","arguments":{"type":"camera","limit":20}}`。参数平铺，limit 是 JSON 整数。目标 ID 与版本来自当前实例的实际读取。组合 usage 省略 relation，按 next_cursor 传 after 读取后续素材；单件省略 relation 时包含组合和素材。删除先读影响并核对用户确认，成功返回目标 ID。

可见性决定发现和按名调用。已知但无执行权限返回 UNAUTHORIZED_STORAGE_OPERATION。可信本机默认允许读写，操作分别检查读写策略。开库失败返回 STORAGE_NOT_OPEN。工具失败检查 is_error、request_id 和[受控业务详情](http.md#新后端-http-错误契约)，不能自动重放。

### 组合成员按名称或 ID 引用

`equipment_setup_create` 和 `equipment_setup_update` 的成员可直接传入设备显示名。相机、主镜、光学附件、滤镜、其他设备分别使用 `camera`、`primary_optics`、`optical_accessories`、`filters`、`others`，也可使用原 ID 字段。同一角色二选一，跨角色可以混用。创建必须提供相机。更新仍需组合 `id`、`expected_version` 与至少一项变更，省略保持原值，主镜用 null 清空，多值角色用空数组清空。

```json
{"name":"equipment_setup_create","arguments":{"name":"星野","camera":"主机","primary_optics":"镜头","filters":["Ha"]}}
```

[组合服务](../../src/astrophoto/services/equipment/setups.py)在同一写事务内按 name_key 批量精确解析，按输入顺序还原整数 ID 后执行原有校验。名称指向写入时占用该名称的设备。已确定实物时优先保留其 ID。只有型号或模糊描述时先搜索并消歧。HTTP 继续只接受成员 ID，返回详情仍以 components 内的设备 ID 标识成员。

## 领域操作接入

### 注册与启动

1. [宿主扩展](../../src/astrophoto/host/extension.py) 传递绑定当前 AstroPhotoApplication 的目录工厂。[McpListenerController](../../src/astrophoto/mcp/lifecycle.py) 在监听启动时调用工厂。测试可注入替代工厂，禁止与正式目录自动合并。
2. [registry.py](../../src/astrophoto/mcp/registry.py) 的 `build_operation_catalog` 将设备、素材传给 `build_domain_catalog`。存在工作流路由服务时再加入工作流和节点预览。显式替代服务不加载正式领域。目录声明失败时 MCP 报 `startup_failed`，释放端口，HTTP 和存储独立运行，重试重新装配。
3. [discovery.py](../../src/astrophoto/mcp/discovery.py) 验证全局操作名、分类、保留名，按请求生成模型 Schema。操作名直接索引，按声明顺序发现。构造时不执行操作、不取存储租约。每次查询重算可见性，当前不缓存 Schema 或权限结果。
4. [entrypoints.py](../../src/astrophoto/mcp/entrypoints.py) 注册四个公共入口，处理外层参数与 ToolResult。[server.py](../../src/astrophoto/mcp/server.py) 负责网络装配。增加业务操作不改这两处。

### 增加一个操作

- 在 [operations/](../../src/astrophoto/mcp/operations/) 选择对应领域，首次接入领域才新增模块，并在 `build_operation_catalog` 的领域列表中登记一次。模块满足 OperationDomainProvider 的结构约定，无需继承。不要扫描目录或靠操作名前缀推断分类。
- 模块声明 `OPERATION_CATEGORY_NAME`、`OPERATION_DESCRIPTION_TEXT` 和 `build_domain_operations(app)`。分类键稳定且唯一，描述说明用户能完成的任务。操作名全局唯一，推荐英文小写下划线，使用有辨识度的资源和动作名称。
- `build_domain_operations(app)` 返回 PublicOperationDefinition 序列，逐项显式使用关键字。以下为声明片段，字段模型和处理函数由实际业务提供，并非已注册接口。

```python
PublicOperationDefinition(
    public_operation_name="item_get",
    operation_category_name=OPERATION_CATEGORY_NAME,
    operation_description_text="Read an item by ID.",
    operation_input_model=GetItemInput,
    operation_output_model=ItemOutput,
    operation_execution_callback=get_item,
    is_read_only=True,
    operation_visibility_predicate=is_visible,
    operation_allowed_predicate=can_read,
)
```

- `operation_input_model` 与 `operation_output_model` 复用共享 InputModel 和 OutputModel。字段直接放在 arguments 内。无参用 Empty。执行函数只做适配，需要存储时在函数内通过 `with app.storage.acquire_library_service_binding() as binding` 调用 `binding.active_library_services`。业务事务和回读依据见[功能接入流程](architecture.md#后端功能接入流程)。
- `operation_visibility_predicate` 决定是否披露。全部操作不可见时不返回分类。未找到或不可见返回 UNKNOWN_TOOL。仍可见但 `operation_allowed_predicate` 为假时拒绝调用。`is_read_only` 仅向客户端提示，不能代替授权或 Service 对最新业务状态的检查。

### 测试归属

以下为证据归属，日常仅在需要行为证据时按[最小连通规则](../testing.md#选择验证范围)选择一项。

- [Unit](../../tests/unit/mcp/) 验证注册冲突、目录隔离、可见性与调用前权限复核。
- [Contract](../../tests/contract/mcp/) 保存公开格式和回执的证据。使用真实依赖或串联发现、执行与回读的场景需要相应的集成授权。
- [Integration](../../tests/integration/mcp/) 获准后验证监听、装配失败、重试、活动和关闭。需要真实数据库与宿主事件时使用[隔离 Probe](../../tests/integration/runtime/test_probe.py)。具体 Software 的测试始终由所属 Software 维护。

## 指南与活动

[服务端](../../src/astrophoto/mcp/server.py)加载[管理指南](../../src/astrophoto/mcp/skills/astrophoto-management/SKILL.md)、[素材指南](../../src/astrophoto/mcp/skills/assets/SKILL.md)、[工作流构建指南](../../src/astrophoto/mcp/skills/workflow-building/SKILL.md)和[节点调参指南](../../src/astrophoto/mcp/skills/node-tuning/SKILL.md)。每份名称必须匹配且正文非空。加载失败报告 GUIDE_INVALID，HTTP 保持可用，可在连接面板重试。仅获准协议集成验证后检查握手。现代客户端显式启用 SkillsClientExtension 后验证 skills/list 和四份 `skill://<name>/SKILL.md`，经典握手验证指南与资源读取。现代协议不一定提供 ping，优先验证工具发现和只读调用。

[ClientActivityRegistry](../../src/astrophoto/mcp/activity.py) 在工具调用开始和结束时按客户端声明名称更新内存记录及并发计数。短调用完成后仍可见，active 表示还有调用在途。同名合并只用于展示，不是授权或在线证明。关闭时清空，活动事件提示工作台按运行身份重读详情。字段、上限和过期规则见[最近活动契约](http.md#新版-mcp-最近活动)。

## 素材操作

正式验证从 usage_guide 和实际协商的 Skill 进入，先核对分类可见性，再检查实际调用与返回。定位文件仅用于明确授权的本机读取；单帧按所属素材与文件 ID 校验，整组异常不能返回部分路径。ASSET_FILE_UNAVAILABLE 仅提供安全文件 ID 和原因，指引先查 asset_files，不自动修复。

按管理指南进入素材 Skill，按需读取 assets 分类中的[素材](../../src/astrophoto/mcp/operations/assets.py)和[媒体](../../src/astrophoto/mcp/operations/media.py)声明。先用已知字段定位，精确名称出现多个候选时让用户选定。更新、导出或永久删除使用已确认的整数 ID，必要的版本或影响凭据来自正式读取。检查结果 Schema 时解析引用和联合分支，验证实际序列化结果。

本机新建素材用 `asset_import_preview` 传入 `paths` 或 `directory`、素材类型及已知资料。按扩展名筛选，保持选取或枚举次序，按需用 `asset_import_plan` 查清单。计划就绪时，文件的 `checking` 表示解码校验留到后台。核对入选和忽略项后，用原 `preview_id` 调用 `asset_import_commit`。受理响应丢失先用 `asset_operation_lookup` 查原清单，再用 `asset_operation_get` 读回执。工作台和 MCP 共享任务摘要，各自取消和重试自己发起的任务。导入因磁盘空间不足暂停时，用户也可在工作台继续或取消该暂停任务。见[长任务核账](../contracts.md#长任务核账)。

一次导入多条序列时，在 `paths` 中列出所有原件，并用 `sequence_groups` 明确每条序列的名称和原件下标。例如 `[{"name":"Red","indices":[0,1]},{"name":"Green","indices":[2,3]}]`。每个下标必须恰好属于一组，系统不根据文件名猜测分组。预览按完整序列推荐位置。提交时可传入每组的 `targets`，或经用户确认后使用 `confirm_split` 接受推荐分盘。单条序列继续使用已有输入。

## 原生 IMAGE 实验观察

使用 `list_category_tools` 发现 node_preview。以 `list_canvas` 的活动画布和节点号请求 `get_preview`，用返回的 generation 固定后续观察。矩阵结果提供灰度或 RGB PNG8。需要改变计算结果时调用 `refresh_preview`，遇到 PREVIEW_RUNNING 再轮询。PREVIEW_STALE 表示应重新确认结果。独立调整 stretch 和 linked 不写回节点参数。
