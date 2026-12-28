# HTTP 接入与目标身份

[路由与身份](#已注册接口) · [模型与校验](#后端数据模型与输入输出) · [接口参考](#接口参考) · [错误契约](#新后端-http-错误契约)

设备和组合路径使用 `/equipment/12`、`/equipment-setups/7` 形式的正十进制整数，不允许前导零。成员 ID 和写入回执中的业务 ID 均为 JSON 整数。目标按名称读取仅用于 MCP，HTTP 按名称查列表使用 `exact_name`。

[业务边界](../contracts.md#分层校验职责) · [MCP 协议差异](mcp.md#公开入口) · [客户端解析](../frontend/runtime.md#前端-http-通信与错误处理)

## 已注册接口

[根入口](../../__init__.py)通过[宿主装配](../../src/astrophoto/host/extension.py)调用 [build_http_routes](../../src/astrophoto/api/registry.py)。下表省略 `/astrophoto/v1`。响应字段见[状态模型](../../src/astrophoto/schemas/status.py)。

| 操作 | 身份要求 | 结果 |
|---|---|---|
| GET /status | Local，首次或重连不附旧目标 | 总体状态、runtime_id、storage、mcp 摘要和 capabilities。能报告时即使降级也返回 200 |
| GET /mcp | Local、Runtime | 同一控制器的监听状态、transport、url、recent_clients、error，不要求开库 |
| POST /mcp/retry | Local、Runtime、同源浏览器，正文 `{}` | 返回完整状态。200 表示取得尝试结果，检查 mcp.status，重读详情后才能使用 URL |
| 已声明的存储读写 | Local、Runtime、Instance | 在取得实际租约时核对库身份。当前 Probe 只在[隔离测试](../testing-special.md#真实宿主验证)注册 |
| [素材和媒体路由组](../../src/astrophoto/api/registry.py) | 可信回环、同源浏览器、Local、Runtime、Instance；上传使用原始字节流 | 按正式分组及状态能力调用；长任务按[原操作核账](../contracts.md#长任务核账) |

Local 为 `X-AstroPhoto-Local: 1`，Runtime 和 Instance 分别为 `X-AstroPhoto-Runtime-ID` 和 `X-AstroPhoto-Instance-ID`。不要把这些头附加到宿主原生请求。浏览器目标用 BrowserTargetKind 显式声明。MCP 协议调用不模拟这些头。

1. 先检查可信部署、回环、来源、调用者及 Local。无权限返回 403，不泄漏目标。
2. 缺失必需身份头返回 422 INVALID_REQUEST。重复、空值、运行时或库不匹配返回 409 TARGET_INSTANCE_MISMATCH。必需存储未打开返回 503 STORAGE_NOT_OPEN。
3. 写操作使用发起时的身份，不能把旧草稿重新绑定到另一个库。重连先读状态，同库也要重新核对记录版本。结果未知先在原目标回读。
4. 按业务路径传入父子身份、调用范围及允许的任务种类。导入取消不得命中导出任务。用真实路由提交请求并核对状态变化，仅检查路径集合无法发现漏参。

只有 storage.status 为 ready 时才提供非空 instance_id。GET /status 和 POST /mcp/retry 从同一组已安装路由生成 capabilities。缺失的键表示未装配。存储不可用或关闭中时，已装配能力返回 available=false 和 storage_in_use 或 storage_unavailable。单独的 MCP 监听失败不禁用设备 HTTP。响应禁用缓存，JSON 的 request_id 与 X-Request-ID 对应。

## 设备与组合

[单件](../../src/astrophoto/api/routes/equipment.py)路径为 `/equipment`，能力键为 equipment。[组合](../../src/astrophoto/api/routes/equipment_setups.py)路径为 `/equipment-setups`，能力键为 equipment_setups。以下以 R 代表任一路径。每组七项一起装配，均要求 Local、Runtime 和 Instance，拒绝 Agent 头。ComfyUI 实例上的查询示例为 `GET /api/astrophoto/v1/equipment?type=camera&status=active&limit=20`。

| 请求 | 输入与成功结果 |
|---|---|
| GET R | q、status、sort、after、limit。单件另有 type。200 返回 items、total 和 next_cursor |
| POST R | [创建模型](#设备与组合的共享契约)。201 返回新详情，组合另存也走创建 |
| GET R/{id} | 200 返回详情。停用后仍可按 ID 读取 |
| PATCH R/{id} | expected_version 与变更字段。200 返回最新详情，启停修改 status |
| GET R/{id}/usage | 200 返回 counts、items、next_cursor。单件可按 equipment_setup 筛选 relation。组合省略 relation，按 after 翻阅关联素材；单件默认先列组合再列素材 |
| GET R/{id}/deletion-impact | 200 返回版本、计数和阻止项，仅允许删除时返回 confirmation |
| DELETE R/{id} | JSON 正文提交 expected_version 和 confirmation，204 无正文，保留 X-Request-ID |

GET 禁止请求体，写操作必传 JSON 对象。公开冲突及回读语义见[错误契约](#新后端-http-错误契约)。接口不暴露 ORM 内部字段。

## 10. HTTP 接入

在 `api/routes/<领域>.py` 声明路由，由 [build_http_routes](../../src/astrophoto/api/registry.py) 显式汇总。额外注入的路由和正式路由一起预检。宿主不负责维护领域清单，不通过扫描自动注册。权限与请求日志只作用于本扩展的处理器，不向宿主安装拦截其他路由的全局中间件。

用 [register_http_routes](../../src/astrophoto/api/router.py) 将完整路由批次注册到宿主的 `web.RouteTableDef`。前缀为 `/astrophoto/v1`，由宿主添加 `/api` 别名。固定路径优先，注册前检查冲突。同一路由表重复注册相同路径集合会复用原运行时上下文。

| 环节 | 使用方式 |
| --- | --- |
| [权限](../../src/astrophoto/api/middleware/security.py) | 先校验可信部署、环回来源与业务域，再用 `RequestAccessPolicy` 声明权限，并用可选 `CallerAccessKind.AGENT` 或 `BROWSER` 限制调用者。调用者标记不授予权限。需要浏览器同源证据时使用 `RequestAccessPolicy.SAME_ORIGIN`。 |
| [依赖](../../src/astrophoto/api/dependencies.py) | `RequestStorageScope.RUNTIME` 不取得存储租约，`OPTIONAL` 在库已打开时持有租约，`STORAGE` 必须取得租约。Runtime ID 约束运行实例，Instance ID 与租约内的实际库核对。 |
| [输入](../../src/astrophoto/api/request.py) | `JsonHttpRouteDefinition` 声明路径、查询和正文模型。查询串中的十进制整数只由 HTTP 适配模型解析，共享 JSON 输入模型保持严格类型，MCP 不经过这层字符串转换。使用 [公共 Schema](../../src/astrophoto/schemas/schema_models.py)，拒绝重复查询参数。JSON 以路由和宿主有效字节上限中较小者为准，宿主上限为零时只用路由预算。 |
| [输出](../../src/astrophoto/api/response.py) | JSON 按声明模型投影，204 无正文。路由在业务确认提交后可返回 [CommittedWriteReceipt(result, reference)](../../src/astrophoto/core/receipts.py)。同步处理器不能返回协程。原生响应见下文。 |
| [错误](../../src/astrophoto/api/errors.py) | 按 [HTTP 公共契约](#新后端-http-错误契约)映射状态与响应头。输入模型校验统一为 422 `INVALID_REQUEST`，领域校验由 Service 裁决。保留宿主正文上限等原生 4xx 状态。 |
| [日志](../../src/astrophoto/api/middleware/logging.py) | 请求编号关联工作线程及响应。`action` 由方法和路径模板生成，例如 `get_equipment_id`。事件循环筛选轮询，实际日志写入交给工作线程。 |

原生上传、像素、二进制与 WebSocket 使用 [NativeHttpRouteDefinition](../../src/astrophoto/api/router.py)。处理器在 action 内通过 `NativeHttpResponse.prepare_stream_response(incoming_http_request, stream_response)` 准备响应，逐块写出并以 `write_eof()` 结束，使准入、存储租约和日志覆盖完整发送期。响应开始发送后的失败或客户端断连不再尝试第二份 HTTP 响应，而是关闭连接，待实际工作结束后排空租约与日志。

同步业务在线程内获取和释放存储。异步处理器需要执行同步工作时使用 [公共执行器](../../src/astrophoto/core/concurrency.py) 的 `await run_blocking_work(work, worker_event_source="http")`。取消后跳过尚未开始的工作，已开始的工作结束后再释放外层资源，迟发错误关联原请求编号。客户端断开与服务端任务取消需分别验证。

### 上传与环境偏好

- 工作台调用 `POST /asset-imports/select`，提交 `kind`（`files` 或 `folder`）、`media_type` 和 `language`。仅本机浏览器可打开系统选择器。选定后返回来源名称和临时计划，含 `preview_id`、`selected_bytes`、`ignored_names` 与文件清单，不返回本机绝对路径。计划可确认只代表候选清单可受理，后台才检查像素。
- 继续添加时携带当前 `preview_id`，素材类型和追加目标保持一致。后端按文件身份去重，保留原有条目的索引，返回合并后的新清单。前端收齐新清单后释放旧清单。取消选择返回 `cancelled`，原清单仍可使用。
- `POST /asset-imports` 携带 `preview_id`、`idempotency_key` 和编辑后的 `selection`。其中 `selection.source` 使用 `kind=plan`、原清单 ID 及原顺序的 `indices`。重名时保留清单，返回 `import_name_conflict`、`source_index` 和 `suggested_name`。受理返回 202，连接中断时用原请求标识调用 `POST /storage/operations/lookup`。任务摘要的 `prepared` 是已准备文件数，成功结果以 `GET /asset-imports/{id}` 为准。

- `PUT /asset-uploads/{id}`（[媒体路由](../../src/astrophoto/api/routes/media.py)、[上传存储](../../src/astrophoto/storage/media/uploads.py)）的 `id` 必须是合法 UUID。非法值返回 422 `INVALID_REQUEST`；超过上传预算时，无论已声明长度还是在分块读取中确认，均返回 413；空上传返回 422；同一 UUID 重复上传返回 409 冲突。成功返回 201，按统一 JSON 响应契约复验声明字段并附带 `request_id`。断流、读取期超限或写入失败时取消并清理本次未完成暂存文件；响应与日志只保留受控错误事实和请求编号，不暴露路径、原始异常或请求内容。
- `PATCH /settings/environment`（[环境路由](../../src/astrophoto/api/routes/environment.py)、[预览服务](../../src/astrophoto/services/assets/preview.py)）在配置提交成功后返回，不等待预览缓存锁。预览设置在下次读取预览时惰性应用；缓存刷新失败只影响预览缓存，不得伪装成配置写入失败。

### 正文读取边界

- 先授权再读取。路由预算为 0 禁止非空正文，宿主限制为 0 则表示宿主不另设上限。宿主更严格或与路由相同且超限时返回 413，路由超限使用声明的输入错误状态，默认 422。
- 已知长度超限时尽早拒绝。未知长度按预算分块，不把完整正文复制到应用缓冲区后再判断。上游通过 Request.read() 缓存后，仍要复核实际长度、内容类型和路由限制。直接消费底层流且未缓存的上游无法由此恢复。
- [公共 JSON 解码](../../src/astrophoto/core/json_codec.py) 负责严格对象解析。缺省正文、顶层非对象、非法 JSON 和字段错误由请求适配层分别映射。参见[模型契约](#后端数据模型与输入输出)。

## 后端数据模型与输入输出

[架构](architecture.md) · [功能接入](architecture.md#后端功能接入流程) · [现有公共模型](../../src/astrophoto/schemas/schema_models.py)

### 按用途定位

| 数据用途 | 定义位置 | 使用方式 |
| --- | --- | --- |
| ORM 与接口共同使用的领域类型 | [domain/equipment.py](../../src/astrophoto/domain/equipment.py) | 设备类型即成员角色。用 Literal 声明取值，ORM 从同一声明取得 CHECK 候选值。领域类型不导入数据库或协议层 |
| 多个入口共享的业务请求和公开结果 | `schemas/<领域>.py` | 语义一致时 HTTP 与 MCP 引用同一个类。按真实业务增加文件 |
| HTTP 路径、查询、调用者和响应头 | 路由声明及 HTTP 适配层 | 转换为业务输入。路径标识符可复用 ResourceIdentifierValue 与 IdentifierPathInput |
| MCP 公共入口的外层参数 | [entrypoints.py](../../src/astrophoto/mcp/entrypoints.py) | 具体操作依据声明模型校验 arguments，不复制字段表 |
| 表、关系、数据库约束 | [database/models/](../../src/astrophoto/database/models/) | 经统一入口注册。ORM 实体不直接作为公开输出 |
| 应用内状态、回执和运行策略 | 对应模块 | 按使用场景选 dataclass、枚举或不可变设置，避免重复建模 |

### 何时新增模型

先比较字段含义、允许值、缺省与清空、可见范围和生命周期。已有类型能表达这些条件时直接复用。即使字段同名，写入权限或公开范围不同也要分开。

| 类型 | 新增条件 | 复用方式 |
|---|---|---|
| SQLAlchemy ORM | 需要映射持久化记录、关系或数据库约束 | 沿用现有表与映射，临时查询结果无需另建表 |
| Pydantic 输入 | 外部输入存在独立的字段集合、约束或更新语义 | 复用公共字段类型。创建必填与局部更新可省略的差异由各自输入表达 |
| Pydantic 输出 | 需要限定公开字段、嵌套结构或可空性 | 共享同一公开结果，只有摘要与详情等实际消费差异才拆分 |
| 协议参数 | HTTP 路径、查询或 MCP 平铺参数与业务输入有差异 | 组合已有模型，仅补入口特有字段与转换，业务层不依赖协议包 |
| 内部 dataclass 或领域对象 | 内部事实需要成组传递、独立生命周期或独立业务行为 | 简单值直接传递。只有复制字段和改名的 DTO、Command、Result 不单独建立 |

例如[组合成员选择](mcp.md#组合成员按名称或-id-引用)允许 MCP 按角色填写名称或 ID，HTTP 继续只收 ID。两端共用名称与 ID 的字段约束及组合详情输出。模型校验同一角色的输入互斥，名称对应哪台实物由服务在写事务内确定。

### 从请求到结果

显式区分省略、清空、零与未知。start_position 接受十进制字符串 0，拒绝 00；身份、版本和页长要求正数。HTTP 负责文本解析，MCP 依声明提交类型，业务模型统一裁决。确认规范化后的实际 Python 类型；UTC 字符串不要再调用 datetime 方法。至少用一份带时区、微秒和未修改字段的输入核对写入与回读。

1. [HTTP 读取](#10-http-接入)先处理来源、预算、UTF-8 和 JSON 对象形状。空正文、显式空对象和字段值 null 含义各自声明。查询参数从字符串进入 ProtocolQueryModel，重复键由请求层拒绝。
2. ProtocolInputModel 严格校验 Python 值并拒绝额外字段。HTTP 与 MCP 共享契约时，对照两端实际传入值，尤其是布尔值、整数、日期和 UUID。严格模式下 `model_validate_json` 与 `model_validate` 的转换结果可能不同。有特定字符串格式要求时显式声明，按[测试准入](../testing.md#测试准入)核对两端是否存在独立的转换风险。
3. 优先使用 Pydantic V2 的 Field、Annotated、Literal 和校验器。部分更新用 [MISSING](https://pydantic.dev/docs/validation/latest/concepts/types/#missing-sentinel) 表达省略，model_fields_set 核对调用者提交的字段。模型检查输入结构与局部字段关系。入口授权、服务核对与数据库约束按[分层校验职责](../contracts.md#分层校验职责)分工。
4. ValidationError 的 loc 可能包含未声明的原始键。只公开允许的字段名与原因，不将原始错误直接发给客户端或写入日志。
5. 输出先按声明模型校验，再进行序列化。HTTP 路由装配时创建 TypeAdapter，按公开别名投影并追加请求编号。MCP 按操作输出模型投影。单独调用 dump_json 不能代替校验。已提交写入使用[公共回执](../../src/astrophoto/core/receipts.py)，不直接序列化内部引用。

同一页长范围、ID 上限或字段互斥关系由共享类型或模型定义。HTTP 处理十进制文本，MCP 处理工具专属参数。需要重新构造模型时，说明哪些字段的表示或可信来源发生了变化。对同一输出实例的复验先核对构造后的写入、嵌套对象、输出白名单和提交后错误处理，获准测量后再核对实际载荷。

### 设备与组合的共享契约

设备和组合 ResourceIdentifierValue 为 1 至 9007199254740991 的整数，确保 JavaScript 可精确往返。JSON 拒绝布尔、浮点及数字字符串。只有 HTTP 路径 IdentifierPathInput 将无前导零的 ASCII 正十进制段解析成整数。运行实例、库身份和请求编号不使用该类型。

以下列出[正式 HTTP 路由](#设备与组合)和[MCP 设备操作](mcp.md#设备操作)共享的模型与各自的输入差异。

| 用途 | 入口和边界 |
|---|---|
| [共享字段与分页](../../src/astrophoto/schemas/equipment_common.py) | 名称、型号去首尾空白后校验单行和长度，备注空白按清空处理。分页预算读取[设备策略](../../src/astrophoto/core/constants.py)。Page 传入实际摘要模型，UsagePage 只表达已接入的关系 |
| [单件](../../src/astrophoto/schemas/equipment.py) | 仅相机创建时可传规格。创建、修改和读取规格分别声明，只有修改允许用 cfa_pattern 的 null 清空。未指定阵列读作空对象 |
| [组合](../../src/astrophoto/schemas/equipment_setup.py) | 创建需要名称和相机。成员数组保留顺序和重复项，供服务合并后统一判断。详情嵌入单件摘要，避免递归展开。组合自身的停用原因使用空设备 ID，其他原因指向成员 |
| [HTTP 查询](../../src/astrophoto/api/routes/equipment_queries.py) | 仅在查询入口把 ASCII 十进制 limit 转为整数，再复用业务范围约束。路径 ID 用 IdentifierPathInput，不混入正文 |
| [MCP 平铺参数](../../src/astrophoto/mcp/operations/equipment_inputs.py) | 复用严格输入模型，limit 保持 JSON 整数。读取使用 ReadTarget（id 或 name），更新和删除使用 WriteTarget（整数 id）。Service 调用时将目标 ID 与变更字段分开 |

#### 部分更新与输出

- `name: ProfileName | MISSING = MISSING` 允许省略，拒绝 null。`primary_optics_id: ResourceIdentifierValue | None | MISSING = MISSING` 允许显式清空。数组省略保持，空数组清空。不要用 exclude_none 丢掉清空指令。
- 只统计 PATCH 模型的业务字段。版本、MCP 目标 ID 和空规格对象不能单独构成修改。空规格与其他修改同时出现时保持原规格。Service 负责合并现值、核对版本、身份与历史使用，决定是否产生实际写入。
- 必返可空字段声明为 `T | None`，不加默认值。HTTP 的 exclude_unset 与 MCP 的默认序列化都应返回明确的 null、空数组和空对象。禁止删除时 confirmation 为 MISSING，两端都省略该键。允许时须提供非空凭据，签名、范围与期限由服务验证。
- 输入模型拒绝未知键，输出模型只投影公开字段。MCP 发现使用实际模型的 JSON Schema。跨字段条件由模型校验器执行，操作描述须说明无法仅凭字段类型表达的前提。

### 验证

日常仅在需要行为证据时按[最小连通规则](../testing.md#选择验证范围)选择一项纯模型或序列化行为。[设备模型单测](../../tests/unit/schemas/)覆盖字段边界与差量语义。[序列化测试](../../tests/contract/mcp/test_equipment_schemas.py)对比条件字段。用户明确要求的[跨协议集成](../../tests/integration/runtime/test_equipment.py)通过实际路由和 Streamable HTTP MCP 核对同一记录。实机验证见[设备验收](../testing-special.md#设备宿主验收)。

公共解析机制在 [Core 单元测试](../../tests/unit/core/test_json_codec.py) 验证。入口测试只覆盖调用方差异，例如 [HTTP 参数与错误](../../tests/unit/api/test_request.py) 和 [MCP 发现与权限](../../tests/contract/mcp/test_discovery.py)。引入新业务时核对字段缺省、别名、清空、非法输入和真实消费方，不维护手写 JSON Schema 副本。

### 对照输入与回执

以[素材模型](../../src/astrophoto/schemas/assets.py)的 PATCH 为例，在实现中区分省略、null、false、0、空字符串。按本次变化选一个输入核对字段集、业务变化与最终 JSON。明确每个字段可否清空，避免真值判断吞掉合法输入。公开字段别名如媒体能力的 import，须核对内部构造、嵌套模型重验和按别名序列化。用实际生成的联合 Schema 解析引用，检查各回执都能按其分支消费。

## 接口参考

### 查询接口

`GET /software` 返回 `revision` 和软件列表 `items`。`enabled` 表示用户选择，`available` 决定节点可用性，`groups[].titles` 包含实际派生标题。内置包 `external` 为 null，外部包提供 status、path、source、version 和 download_url。同源运行时 `POST /software/{id}/detect` 提交空对象，`POST /software/{id}/validate` 提交 path，均只返回探测结果。

每个软件的 `settings` 按 Bundle 声明顺序返回控件，未声明时为空数组。每项包含 id、control、双语 title 和 description、default、value、choices、min、max、unit 和 advanced。控件类型为 `toggle`、`select` 或 `integer`。

`PUT /software/{id}/program` 必填 `expected_revision`，另提交 `path`、非空 `settings` 或两者。提交路径时重新验证程序，null 恢复自动检测。省略路径会保留当前选择。例子 `{"expected_revision":3,"settings":{"idle_timeout_seconds":120}}` 仅修改空闲时长。未声明的选项、错误类型和越界值返回 422。整次修改一起保存，成功返回完整目录。版本冲突返回 409，重读后保留本页修改供用户复核。

`astrophoto.software` 通知携带 `runtime_id` 和 `program_changed`。当前运行时的客户端重读目录，有效程序改变时同时使节点预览失效。同路径替换可执行文件后重新验证并保存，也可能在配置版本不变时触发失效。

工作台通过 ComfyUI 同源 HTTP 访问扩展。下表省略前缀 `/astrophoto/v1`，宿主同时提供 `/api/astrophoto/v1`。实际范围由[正式路由注册](../../src/astrophoto/api/registry.py)决定。请求头和准入条件见[身份矩阵](#已注册接口)。

| 任务 | 调用与结果 |
| --- | --- |
| 首次连接或重连 | 带 `X-AstroPhoto-Local: 1` 调用 `GET /status`，取得运行时身份、存储状态、MCP 摘要和能力。缺失的能力未装配，已装配时检查 `available` |
| 软件管理 | 运行时身份访问 `GET /software`。同源浏览器携相同身份向 `PUT /software/{id}/enabled` 提交布尔值 `enabled` 和整数 `expected_revision`。两者均返回 `revision` 和完整 `items`，包括双语名称与说明、状态、实际类型列表和基础节点分组数量。与环境设置共用版本，冲突或结果不明时重读。停用后 MCP 在分页前过滤，并对指定类型的定义、添加和工作流写入返回 `SOFTWARE_DISABLED` |
| 查看 Agent 连接信息 | 加当前运行时身份调用 `GET /mcp`，读取实际监听 URL 和最近活动 |
| 重试监听 | 同源浏览器携运行时身份向 `POST /mcp/retry` 提交 `{}`。检查返回状态中的 `mcp.status`，成功后重读详情 |
| 管理[设备与组合](../modules/equipment.md) | 带本机标记及当前运行时、存储双身份访问 `/equipment` 和 `/equipment-setups`。见[方法与参数](#设备与组合) |
| 管理素材及查看任务 | 从 [HTTP 组和来源](#已注册接口)或 [MCP 素材操作](mcp.md#素材操作)进入。先查运行时能力或可见目录，回执未知按[原动作核账](../contracts.md#长任务核账) |

### 节点图像显示

基础节点用 `POST /nodes/members` 读取现有代次的成员名称。请求使用与节点渲染相同的引用对象。响应只包含有序成员名称及公共请求编号，预览不提交素材任务。`POST /nodes/pick-source` 仅供软件设置选择程序。`POST /cache/sync` 的来源节点可附带素材库定位符 `asset_locator`，同步时创建独立快照。

`POST /nodes/render` 属于 canvas_cache，使用同源浏览器、本机标记、运行时和存储身份。仅按当前已发布的引用渲染，不接收文件路径，不调度节点。

```json
{
  "source": {"canvas_id": 2, "node_id": "4", "generation": 16, "port": "result.1"},
  "mode": "normal",
  "linked": true
}
```

1. `source` 为回执指定的精确引用，序列端口的成员后缀从 0 起。可选 `baseline` 同形且必须同画布。检查器默认各用自身曲线，选择统一拉伸时才传入基准，通道兼容时共用基准曲线。MCP 的 `compare_preview` 默认 `stretch_scope="independent"`，用 `"shared"` 显式选择前图曲线。引用过期或不存在返回 404，前端提示刷新。
2. `mode` 取 none、normal 或 strong，分别为线性、常规和可能裁切高光的背景诊断拉伸。`linked` 控制通道联动。`viewport` 可用于 NPY、原生矩阵和 FITS 的显示。省略时返回整图，`[宽, 高]` 表示等比缩小到指定边界，不放大。`[x, y, 宽, 高]` 表示从左上角零起点按所在层像素取矩形，宽高为正且不得越界。矩形可传 `level` 0～6，默认 0 为原图，各边除以 2 的 level 次方后向上取整。后端沿用全图显示曲线，按原图坐标分块映射和 BOX 重采样。第 0 层单像素请求也只返回显示字节。
3. 响应为 `application/octet-stream`，从左上角逐行紧密排列灰度或交错 RGB。`X-AstroPhoto-` 前缀下的 `Width`、`Height` 是本次返回尺寸，`Original-Width`、`Original-Height` 是原图尺寸。`Channels` 为 1 或 3，`Pixel-Format` 固定为 `uint8`。`Independent` 为 1 表示通道不匹配而独立拉伸，`Placement` 为相对输入原图的放置区域，与请求视口分开。
4. `astrophoto_result` 由 V3 节点交付，包含当前画布、节点、类型、代次、种类、试算标记、端口、参数与直接上游引用。[宿主节点回执](../../src/astrophoto/host/nodes/views.py)中的 `node_id` 保留 ComfyUI 执行节点 ID（子图路径可含冒号）；节点结果存储与 HTTP 缓存引用使用点号分隔的 ID。每个序列端口记录成员总数，单帧试算另记原始帧号；目录或序列的首成员为 `.ser` 时，对应端口不可预览。临时预览目标仅回传代次，取图不依赖 History 内嵌图片。

### 画布缓存目录

能力 `canvas_cache` 由前端扩展使用，侧栏关闭时也会工作。以下接口要求同源浏览器、本机标记、运行时和存储身份。无需保存或执行工作流。

仅为已打开且包含至少一个 AstroPhoto 节点的工作流创建缓存。前端通过宿主节点目录识别类型，后端按本次扩展注册的类型核对。子图内的节点也参与判断，修改显示标题不影响归属。混合画布为全部节点建目录。删除最后一个 AstroPhoto 节点时清理整个画布缓存，其他节点仍在画布上。

| 操作 | 调用与结果 |
| --- | --- |
| 创建、更新 | `POST /cache/sync` 提交完整快照，如 `{"canvas":"M31","nodes":[{"type":"AstroPhotoFileSource","name":"导入文件","id":"1"}]}`。按原生编号创建、改名或移除节点目录，成功返回 200 和 `canvas_id`（当前宿主会话内的整数，未建目录时为 `null`）。无 AstroPhoto 节点的完整快照会清理该目录，传 `null` 表示尚未加载，不创建或删除目录 |
| 画布改名 | 同一请求附带原名 `previous`。重命名目录保留内部文件，目标已存在且与原目录冲突时返回 409 |
| 关闭或删除画布 | `POST /cache/close` 提交 `{"canvas":"M31"}`，移除对应缓存树，成功返回 204 |
| 查询磁盘 | `GET /cache` 返回画布名及编号到标题的映射，例如 `{"canvases":{"M31":{"1":"测试"}}}`，另带请求编号 |

上例在开发数据根下创建 `cache/M31/测试 #1/`。各来源节点都使用标题和宿主数字编号，子图内使用父编号和子编号（如 `#3.1`）。画布名保留工作流相对目录，去掉末尾扩展名，路径分隔符和 Windows 非法字符转义为可读文本。仅恢复标签时等待宿主加载画布内容再判断。

节点执行时隐藏控件将同步返回的 `canvas_id` 作为 `astrophoto_canvas_id` 传入 Prompt，不写入工作流。节点目录下按需创建 `temp/<批次>/`、`output/<批次>/` 和 `preview/<批次>/`。一次运行的文件整体发布，读取方通过引用取得路径。改名保留编号，删除后重开分配新编号。失效文件会使宿主重新计算。文件引用仅在当前会话有效。

切换画布、刷新页面和浏览器断开均保留缓存。应用在取得数据根锁后清空上次残留，关闭时在请求排空后移除缓存，宿主直接退出 Python 时也尝试清理。强制终止或文件被占用时可能留到下次启动。仅在 `cache/` 存放可丢弃数据。同名画布共享同一路径，目录存在不能证明计算结果可复用。

启动清理或建目录失败时，宿主和其他业务继续运行。`GET /status` 中的 `canvas_cache` 返回 `available=false` 和 `reason_code=cache_unavailable`，缓存接口返回 503 `CACHE_UNAVAILABLE`。解除文件占用等故障后重启，清理成功才恢复读写。

刷新后直接关闭尚未加载的后台标签，也会按名称清理其缓存。单个画布请求失败时保留原同步状态，继续处理其他画布，在下一次变更或重连时重新同步。

### MCP 调用方式

Agent 连接[内置 MCP](../modules/mcp.md)，先调用 `usage_guide` 和 `list_tool_categories`。分类为空时报告暂无可用业务，不通过写入检查连接。向 `list_category_tools` 传入 `{"category":"equipment","names":["equipment_list"]}` 读取查询参数定义，再用 `call_tool` 调用授权操作。以下为查询设备的参数。

```json
{"name":"equipment_list","arguments":{"limit":10}}
```

[业务注册](../../src/astrophoto/mcp/registry.py)决定发现范围。协议失败与工具执行错误分别处理，见[发现与调用](mcp.md#发现与调用)。工具错误与 HTTP 共用受控业务详情，不套用 HTTP 状态码。

### 新版 MCP 最近活动

`GET /mcp` 的 `recent_clients` 按最近活动排序。每项包含客户端声明的 `name`（未提供时为 null）、UTC 时间 `last_seen` 和是否仍有工具调用的 `active`。同名合并仅用于展示，不能证明身份、持续在线或执行成功。并发调用全部结束后才撤销“调用中”。

监听器在内存中保留最多 10 个名称，空闲 30 分钟后过期，监听器关闭即清空。浮层展示最近 3 条，打开期间接收 `astrophoto.mcp.activity` 事件，核对 `runtime_id` 后重读详情。相对时间在本地更新，不轮询或持久化。

### 新后端 HTTP 错误契约

扩展 JSON 响应中的 `request_id` 与 `X-Request-ID` 相同。失败时 `error` 含 `code`、`message`，可附 `stage`、`reason_code` 和筛选后的 `details`。原生响应发送前发生错误时，`X-AstroPhoto-Error-Code` 与 JSON 错误码一致。见[状态映射](../../src/astrophoto/api/errors.py)和[公开详情](../../src/astrophoto/core/errors/details.py)。

`code` 和经筛选的详情用于程序判断。`message` 是受控英文说明，MCP 可以补充具体恢复步骤。前端按稳定事实本地化，跨端测试对比共同事实，不要求提示逐字一致。参数错误可返回 `details.validation_type`、单个 `field` 或声明字段对 `related_fields`，HTTP 可附 `location`。服务层的 `details.fields` 仍为字段与原因的映射。

`GET /mcp` 的监听器状态与 HTTP 请求失败分开。监听器 `INVALID_CONFIG` 可附 `error.fields` 数组，只含 `port` 和 `graceful_shutdown_seconds` 中失败的字段名。未知时省略，不返回配置值。`PORT_IN_USE` 单独表示端口占用。

| 场景 | HTTP 与公开信息 |
| --- | --- |
| 权限不足、记录不存在 | 403、404 |
| 协议输入错误 | 422 `INVALID_REQUEST`，包括缺失字段、非法类型、未知键和重复查询参数。超过宿主有效上限返回 413 |
| 设备业务字段校验失败 | 422 `EQUIPMENT_VALIDATION_FAILED`，`details.fields` 只含声明字段与允许的原因，如 `{"after":"invalid_cursor"}` |
| 设备冲突 | 409 `EQUIPMENT_CONFLICT`，`details.reason` 限于 `name_taken`、`type_locked`、`inactive_member`、`in_use` 和 `confirmation_invalid` |
| 版本冲突 | 409 `REVISION_CONFLICT`，需要另存时保留 `details.reason = save_as_required` |
| 提交结果未知 | 409 `WRITE_UNCONFIRMED`，`commit_database / commit_outcome_unknown` |
| 已确认提交但响应投影失败 | 409 `WRITE_UNCONFIRMED`，`serialize_response / receipt_invalid` |
| PostgreSQL 忙碌、数据库不可用、磁盘不足 | 423 `DATABASE_BUSY`、503（如 `DATABASE_INVALID`）、507 `INSUFFICIENT_DISK_SPACE` |
| 未预期异常 | 500 `INTERNAL_ERROR`，不公开 SQL、原始输入、路径或堆栈 |

两种 `WRITE_UNCONFIRMED` 都先核对结果。按返回的 `operation_id`、`record_id` 或 `resource_id` 查证，保留请求编号，不自动重放写入。

### 图像素材与原生 IMAGE

外部图像预检使用 `action=to_zarr`、`internal_format=zarr`，素材概要可返回 `source_node_type=AstroPhotoFileSource`。节点预览按上文的字节协议读取，MCP 的 node_preview 操作沿用原参数，矩阵返回 PNG8。
