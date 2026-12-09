# MCP 工具契约

本文负责 MCP 跨边界工具行为、返回、错误及副作用；输入和已声明输出结构见[生成 Schema](../README.md#按需生成)，业务不变量见[领域文档](../../README.md)。工具行为变化时同步实现、消费者、示例、清单及测试。

字段名、类型、默认值和枚举以运行时 Schema 为准。以下 HTTP 路径相对于 `/astrophoto/v1`。客户端也可以直接调用已知工具；分类披露不是权限控制。

## 发现与连接

| 工具 | 行为 |
| --- | --- |
| `connect(role?)` | 为可可靠关联的连接设置可选名称，返回 `associated,role`；名称不用于认证，未调用不阻止普通操作。 |
| `list_tool_categories` | 返回当前注册的工具分类。 |
| `list_category_tools(category)` | 返回分类下的工具、说明和输入 Schema。 |
| `call_tool(name,arguments)` | 按该业务工具的正常规则执行；未知名称或无效参数返回工具错误。 |

服务绑定启动它的宿主，不提供跨实例发现或 `connection_select`。依赖素材库绑定的工具在实例身份无法确认时返回 `INSTANCE_UNAVAILABLE`，并按宿主不可达、状态未知、扩展未注册或已知未就绪阶段分别说明，不统一提示打开面板。已关联会话的 role 与活跃操作互相隔离，仅确认 DELETE 成功后移除连接；不可靠断开显示未知。对无法关联的协议请求 `connect` 返回 `associated=false`；普通业务调用可继续；对于已协商的新协议，续页和删除确认使用随机能力句柄并绑定目标、对象及有效期，持有句柄不代表可识别连接。真实客户端兼容和面板展示待验证，详见[MCP 集成](../../modules/mcp.md)。

[披露测试](../../../mcp/tests/protocol/discovery/test_disclosure.py)

## 诊断工具

**已实现。** 从 `list_tool_categories` 找到 `diagnostics`，用 `list_category_tools` 读取定义，再经 `call_tool` 或 MCP 同名工具调用。两个工具标 `readOnlyHint`，只走内置于当前宿主的 MCP 实例：请求使用私有别名、`X-AstroPhoto-Agent: 1` 和匹配的 `X-AstroPhoto-Runtime-ID`，跳过实例头与 `/status` 探测。独立装配的 `create_server` 不注册这两个工具，也没有事件写入端。业务库未开时仍可查询已打开的诊断库。

| 工具 | 输入与结果 |
| --- | --- |
| `diagnostics_search` | 无编号时按时间、来源、错误码搜索主故障，参数与搜索路由一致；`scope="notifications"` 改为列出实际呈现的业务通知。结果含 `event_id`、已知关联编号、证据提示、可选续页游标与 `next_step` 提示。 |
| `diagnostics_get` | 用具体编号取事件详情。例如按 `prompt_id` 附 `node_id`，或按 `operation_id` 取任务。保留查询状态、可用回执、证据提示及 `request_id`，需要续页时使用返回游标。 |

诊断库不可读用 `DIAGNOSTICS_UNAVAILABLE`；无法确认宿主身份时返回 `INSTANCE_UNAVAILABLE`。已校验的 403/422 保留原业务错误。工具错误沿用 `CODE: English` 格式，并附宿主回传的 `request_id` 与 `event_id`（如有）。 [输入、结果与授权](../../../.agents/features/active/feature/2026-12-09_统一SQLite日志与MCP诊断/runtime-contract.md#httpmcp-身份和诊断结果)

## 设备与设备组合

设备摘要含名称、设备类型、产品名、备注、归档状态和时间。组合摘要含名称、备注、状态及可用组件；按名称唯一解析。分页返回 `items,returned,has_more,continue_with`。续读只传编号及必需的对象参数，不能显式传筛选条件或 limit；旧协议编号绑定会话、实例和原查询；新协议使用随机能力句柄绑定实例和原查询，过期时重新查询。未协商协议时不提供续页句柄。通常错误包括名称查找不到、名称重名、成员类型无效、已归档对象不能编辑和目标实例变化。
名称解析时，详情 ID 和设备类型必须与列表命中项一致；名称在读取期间变化返回 `VERSION_CONFLICT`，不继续操作其他对象。
设备名称解析自动遍历分页时拒绝重复游标，包括跨多个页面的循环，返回 `INVALID_RESPONSE`。
设备或组合按名称读取、更新、归档和删除，以及组合成员解析与创建使用同一宿主实例；实例变化时停止后续请求。

设备分页响应的总数为不小于当前条目数的非负整数；设备及素材目录分页的下一页游标只能为非空字符串或 null。服务端返回畸形分页字段时，MCP 返回 `INVALID_RESPONSE`，不将其当作完整列表。

MCP 设备及通用宿主客户端在构造 HTTP 请求时将无法序列化的请求数据报告为 `INVALID_REQUEST`；网络和超时按传输错误报告，发送过程中的其他内部异常不归责为输入错误。成功响应不是有效 JSON 或设备数据时返回 `INVALID_RESPONSE`。

设备组合响应必须包含摘要中的 `camera`、`primary_optics`、`accessories`、`filters` 和 `others`，以及对应的成员 ID 字段。单选 ID 和名称可为 null；多选 ID 为最多 50 个互异规范 UUID，名称数组数量须与 ID 一致，光学附件最多一项。字段缺失、类型无效或 ID 与摘要数量不符属于 `INVALID_RESPONSE`，不会转换为空成员。

设备和组合更新响应的 `changed`、`cleared` 按更新前后实际可见值计算；未提供字段不改变，`notes: null` 清空备注，组合的单成员 `null` 与列表 `[]` 分别清空对应成员和列表。

| 工具 | 输入和结果 | 请求链及副作用 |
| --- | --- | --- |
| `equipment_list` | 查询文本、设备类型、归档条件、排序和分页，返回设备页 | 查询 `GET /equipment`。 |
| `equipment_get` | `name,include_archived?`，返回设备摘要 | 依名称查询设备，必要时包含归档记录。 |
| `equipment_create` | `equipment_type,name,product_name,notes?`，返回设备摘要 | `POST /equipment`。创建新条目，重名返回校验错误。 |
| `equipment_update` | `name`、新名称或修改字段，返回更新摘要 | 名称解析后 `PATCH /equipment/{id}`。省略的字段保留，`notes:null` 清除备注。 |
| `equipment_set_archived` | `name,archived`，返回设备摘要 | 解析后调用设备 `/archive` 或 `/restore`。 |
| `equipment_preset_list` | 相机名称 | 查询相机预设。 |
| `equipment_preset_create` | 相机名称及拍摄参数 | 创建预设；已有匹配时返回 `created:false`。 |
| `equipment_preset_deletion_impact` | 相机名称及预设 ID | 查询删除影响。 |
| `equipment_preset_delete` | 相机名称及预设 ID | 查询影响并取得用户确认后删除；素材参数保留。 |
| `equipment_deletion_impact` | 名称 | 查询设备删除影响。 |
| `equipment_delete` | 名称及删除确认句柄 | 查询影响并取得用户确认后删除；现行关系解除，素材历史快照保留。 |
| `optical_train_list` | 查询、归档条件、排序、分页，返回组合页 | 查询 `GET /optical-trains`。 |
| `optical_train_get` | `name,include_archived?`，返回组合摘要 | 查找指定名称的现行或归档组合。 |
| `optical_train_create` | 名称、备注及各类组件名称，返回组合摘要 | 按类型解析成员，调用 `POST /optical-trains`，允许不完整组合。 |
| `optical_train_update` | `name`、可选新名称、备注和成员，返回组合摘要 | 解析组合和成员后 `PATCH /optical-trains/{id}`。null 清空单选，空数组清空多选。 |
| `optical_train_set_archived` | `name,archived`，返回组合摘要 | 解析后调用组合 `/archive` 或 `/restore`。 |
| `optical_train_deletion_impact` | 名称 | 查询组合删除影响。 |
| `optical_train_delete` | 名称及删除确认句柄 | 查询影响并取得用户确认后删除；释放名称，保留历史设备信息。 |

[名称与成员测试](../../../mcp/tests/domains/equipment/test_equipment_names.py) · [HTTP 联调](../../../tests/integration/test_equipment_api.py)

## 素材、导入和校准

素材摘要含名称、类型、备注及适用的文件、拍摄、设备和滤镜字段。引用子帧组使用一个宿主文件夹路径，复制子帧组可提交多个来源并写入同一目录。分页响应使用 `items,returned,has_more,continue_with`，部分列表带 `total`；续页句柄绑定原查询上下文和目标，过期时重新查询；未协商协议时不提供句柄。拍摄值由调用者提供。主帧指定来源组时，省略 `capture.binning` 会继承组值，传 null 保存为未知。子帧组和无来源主帧省略时默认 `1`。名称冲突、搜索无匹配、组路径歧义、非法设备关系、当前目标改变会失败。需要重试时先查询素材与作业状态。

MCP 消费素材摘要和详情时要求规范 UUID、非空名称、正整数修订号以及已支持的素材类型；必需字段缺失或类型不符时返回 `INVALID_RESPONSE`。
子帧组摘要还须包含非负帧数、有效帧类型和校准状态；主帧摘要须包含有效用途，未知用途以 `unknown` 表示。
子帧列表和删除查找共同核对文件 UUID、所属组、文件名、大小、存储方式和宿主绝对路径；路径明确为 null 时表示当前不可解析，畸形或错配记录返回 `INVALID_RESPONSE`。
删除按组内唯一文件名或精确路径由后端解析，不在客户端遍历子帧页；同名歧义返回 `AMBIGUOUS_PATH`。
删除及影响预检从名称解析、影响查询到删除请求均固定原宿主实例；实例变化时拒绝沿用确认，不能混用不同实例的数据。
追加子帧在解析组名之前绑定宿主实例，并对后续提交沿用该实例；实例变化时不向新实例提交追加请求。
素材更新在解析素材、来源组和设备名称之前绑定宿主实例；设备分页、详情读取与最终写入都使用同一实例身份。
素材导入在解析来源组和设备前绑定宿主实例，并在提交时携带同一身份；已受理任务的来源登记与未知结果处理仍按导入回执契约执行。
素材详情、校准候选、绑定和解除操作在名称解析前绑定实例，关联读取及写入沿用该身份；目标变化时不混合不同实例的数据。

`library_list` 的相机名称由后端解析为当前设备身份，再匹配素材历史快照；设备改名后使用当前名称筛选，旧历史名称不再单独匹配。
摘要中的拍摄数值必须为有限数字，分箱和读出模式必须为字符串；明确的 null 保留为未知，字段未提供时不虚构数值。
设备组合和滤镜 ID 为 null 或规范 UUID；滤镜状态为 `selected` 当且仅当当前滤镜 ID 非空。历史滤镜快照可在当前绑定解除后保留。
按名称查询的列表与后续详情若身份不一致，返回 `INVALID_RESPONSE`；若同一素材的名称或类型在两次请求之间变化，返回 `REVISION_CONFLICT`，不以旧列表值覆盖详情。
主帧提供 `camera_snapshot` 时，该字段是相机信息的权威来源；明确为 null 表示相机未知，MCP 不再从设备组合猜测相机。仅不提供该字段的素材类型使用设备组合中的相机信息。
设备组合、相机和滤镜快照可缺省或为 null；非空快照须包含名称，设备组合快照还须包含类型有效的组件列表。格式不符返回 `INVALID_RESPONSE`。
校准比较的每个字段必须包含 `status`、`actual` 和 `expected`，状态为 `match`、`difference` 或 `unknown`；值明确为 null 与字段缺失不同，缺失或无效响应返回 `INVALID_RESPONSE`。

素材文件的 `file_path` 由后端按宿主文件系统解析；后端无法给出该路径时，MCP 不以工作区相对路径或其他字段猜测绝对路径。非空 `file_path` 必须是宿主绝对路径，格式错误返回 `INVALID_RESPONSE`；MCP 可以运行在与宿主不同的操作系统，按 Windows 或 POSIX 绝对路径格式识别。文件夹检查返回的 `relative_path` 则始终相对所检查的文件夹，两者不能互换。

导入返回 `IMPORT_SCHEDULING_FAILED` 时，错误中的 `task` 与 `operation_id` 标识已经持久登记的任务，不应直接重复提交。应使用任务号在所属宿主查询。任务状态与恢复行为见 [HTTP 契约](../http/contracts.md#导入素材记录和文件)。

导入已受理但 MCP 本地来源登记失败时，`TASK_ORIGIN_STORAGE_ERROR` 包含已受理任务号；应指定原宿主查询状态后再决定是否重试。
来源登记发生未预期的内部异常时，MCP 记录诊断并返回 `INTERNAL_ERROR` 与任务号；调度本身已失败时同时保留 `IMPORT_SCHEDULING_FAILED`。

导入或追加的回包中断、受理回执不完整或与请求不符时，MCP 返回 `IMPORT_OUTCOME_UNKNOWN`，附上提交前生成的操作 UUID。调用 `library_import_status` 可按 UUID 回查。短任务号与操作 UUID 的前八位必须一致，状态响应必须对应所查询的任务。

导入状态响应的阶段必须为 `queued`、`preparing`、`importing`、`publishing`、`completed`、`failed` 或 `cancelled`；缺失或其他值返回 `INVALID_RESPONSE`，不会作为任务状态转发。
已完成导入的回执必须包含非负整数计数 `total`、`processed`、`copied`、`skipped`、`failed`；处理数须等于总数和三种结果计数之和。不完整或矛盾的回执返回 `INVALID_RESPONSE`。
回执的 `errors` 最多记录前 100 个失败条目，数量须与失败数及该上限一致，条目序号有效且不重复；不一致时同样返回 `INVALID_RESPONSE`。

素材已导入但校准绑定失败时，`library_import_status` 的 `status` 为 `partial`，`binding_error.code` 给出绑定错误；已导入数量仍按实际回执返回，不表示需要重新导入。

`library_update` 的 `updated_fields` 列出本次明确提交的字段，`cleared_fields` 列出明确传入 null 的字段；它们不是更新前后差异。`capture: null` 不修改拍摄参数，需对某个 `capture` 子字段传 null 才清空该项；`equipment: null` 清除设备组及滤镜绑定。

| 工具 | 输入和结果 | 请求链及副作用 |
| --- | --- | --- |
| `library_list` | 名称、类型、项目、相机、拍摄参数、设备、滤镜、校准和未知字段等筛选及分页，返回素材页 | `GET /catalog/assets` 或对应类型列表。 |
| `library_get` | 唯一素材 `name`，返回详情，组附校准主帧 | 查询名称、类型详情和适用绑定。 |
| `library_list_subframes` | `collection_name`、分页，返回按顺序排列的 `file_name,file_path,size_bytes` | 解析组后 `GET /catalog/subframe_collection/{id}/files`。 |
| `library_inspect_folder` | 宿主绝对路径及分页，返回 `folder_path,items,returned,has_more,continue_with`，条目为 `relative_path` | `POST /catalog/source-folder`。只列授权文件名，使用短续读编号翻页。 |
| `library_import` | 类型、名称、来源路径、可选项目路径和登记信息，返回 `task,status` | 调用 `POST /library/catalog-import`，可指定主帧 Bias 校准状态。复制到受管存储并保留来源文件。非组只接收一个文件。 |
| `library_import_status` | `IMP-…` 任务号或操作 UUID，返回 `task,status,phase,imported` 和可用的计数、错误、素材摘要 | `GET /library/catalog-import/{id}`，`id` 接受操作 UUID 或 `IMP-…` 短任务号。作业已归属某实例时回到该实例查询。 |
| `library_add_subframes` | `collection_name,source_paths`，返回 `task,status,collection_name` | 解析组后 `POST /catalog/subframe_collection/{id}/files`。保留现有拍摄数据和成员顺序。 |
| `library_update` | 名称和本次编辑的字段，返回更新摘要 | 解析素材、设备或来源组后 `PATCH /catalog/{resource}/{id}`。受管改名会同步磁盘目录。 |
| `library_remove` | `name,confirmation?,confirmed?` | 删除素材或整组登记、关联及受管文件，保留外部原件。有关联时须先获得用户明确同意并提交短确认编号。`cleanup_pending` 表示删除已提交但清理未完成。 |
| `library_remove_subframe` | `collection_name,file_path?/file_name?,confirmation?,confirmed?` | 指定路径或组内精确唯一文件名；有歧义时需完整路径。删除受管副本并保留外部原件；有关联时须先获得用户明确同意。 |
| `library_find_calibration` | 组名称、可选类型和筛选，返回组名、主帧摘要及逐字段比较 | 查组并列出相关候选。 |
| `library_bind_calibration` | 组名称和 1–100 个主帧名称 | 先预检比较与替换影响，用户确认后提交绑定。 |
| `library_unbind_calibration` | 组名称和主帧名称 | 先预检并确认后解除绑定；主帧及文件保留。 |
| `library_batch_calibration` | 1–100 个组名称、主帧名称及绑定或解除操作 | 先逐项预检，用户确认后提交，返回逐项结果。 |
| `library_batch_update` | 1–100 个素材名称和更新字段 | 逐项更新并报告成功或失败。 |
| `library_batch_remove` | 1–100 个素材名称 | 先查询逐项删除影响，用户确认后提交并返回逐项结果。 |
| `library_batch_remove_subframes` | 组名称和 1–100 个文件名或路径 | 先预检，用户确认后逐项删除并报告结果。 |
| `library_apply_preset` | 1–100 个素材名称和预设 ID | 对相机匹配的素材应用预设中的已知值，逐项报告结果。 |
| `library_find_import_calibration` | 拟导入组的帧类型、设备和拍摄参数 | 在创建素材前查询校准候选，支持分页。 |
| `library_deletion_impact` | `name,file_path?/file_name?` | 查询项目、校准、来源及文件影响。有关联时 Agent 先向用户说明并获得同意，再在删除时提交短确认编号和 `confirmed: true`。后端仍校验影响版本与文件保护；短编号本身不能证明用户同意。新协议确认句柄为随机能力凭据，绑定目标、对象和期限，不代表调用者身份。Tool 结果不返回原始 `impact_revision`，调用方只提交短确认编号。 |

导入受理后的 `queued` 表示已取得有效任务回执，不表示导入完成。短任务号由持久任务服务解析；任务号不存在返回 `OPERATION_NOT_FOUND`，别名记录损坏、与操作身份不符或对应操作缺失返回 `RECOVERY_REQUIRED`。本地来源索引没有记录时不报未知任务，改由宿主持久状态解析，并在状态请求中携带已核验的存储实例身份；记录属于其他实例时返回 `TASK_ORIGIN_UNAVAILABLE`。状态查询中的计数如已出现，必须是非负整数；逐项错误只返回条目序号和错误码，任务错误只返回错误码。完成状态的计数与错误条目须相互一致，畸形回执返回 `INVALID_RESPONSE`。素材摘要一旦出现，其身份、名称和类型须完整有效；尚未产生摘要时可以省略。

[素材工具测试](../../../mcp/tests/domains/library/) · [HTTP 导入与文件操作](../http/contracts.md) · [联调及文件保护测试](../../../tests/integration/test_photography_library.py)

## 项目

项目摘要必须包含非空名称；项目节点必须包含非空名称和有效节点类型。后端响应缺少这些必要字段时，MCP 返回 `INVALID_RESPONSE`。
项目详情、名称与路径解析，以及后续引用添加、更新或删除固定到同一宿主实例；实例变化时不混用不同实例的项目或素材。
按名称解析的项目必须包含规范 UUID、正整数修订号和与请求一致的名称。路径解析的项目条目必须有规范 UUID、正整数修订号；文件夹不带资源引用，素材引用的资源身份和类型必须匹配。递归列表的节点必须提供有效的父路径；字段缺失或格式无效返回 `INVALID_RESPONSE`。
项目条目名称和返回的父路径须符合项目逻辑路径的分段规则；空段、`.`、`..`、分隔符和控制字符不会被拼成可用路径。
项目列表中的素材引用必须包含非空素材名称，且引用类型与素材类型一致；图像结果引用可指向普通图像结果或主帧。
项目分页中的项目身份必须与名称解析结果一致；读取期间名称变化返回 `REVISION_CONFLICT`，身份错配返回 `INVALID_RESPONSE`。
项目或条目删除已发出但发生网络中断、超时、服务端 5xx，或回执缺失、身份错配或计数无效时返回 `PROJECT_REMOVE_UNCONFIRMED`；删除可能已完成，应先检查原项目状态再决定是否重试。
项目创建时若网络中断、超时、服务端返回 5xx 或成功回执无法确认，返回 `PROJECT_CREATE_UNCONFIRMED`；项目可能已创建，重试前应先查询原宿主。明确的业务拒绝仍按原错误返回。
项目文件夹批量创建在请求发出后遇到网络中断、超时、服务端 5xx 或无效回执时返回 `PROJECT_FOLDERS_UNCONFIRMED`；应先检查原项目目录再决定是否重试。成功回执的 `created` 包括新建的中间目录，已有目录不计入；明确的业务拒绝仍按原错误返回。
项目批量添加素材在提交后遇到网络中断、超时、服务端 5xx 或回执与提交的素材和别名不符时返回 `PROJECT_REFERENCES_UNCONFIRMED`；应先检查原项目，再决定是否重试。提交前查询失败和明确的业务拒绝仍按原错误返回。
项目更新已发出后，若网络中断、超时、服务端 5xx 或回执无法确认身份、版本及提交字段，返回 `PROJECT_UPDATE_UNCONFIRMED`；应查询原项目后再决定是否重试。版本冲突等明确拒绝保留原错误。
项目条目重命名或移动先解析目标文件夹，提交目标父目录 ID，更新后核对条目、版本、名称和目标父目录。提交后响应无法确认时返回 `PROJECT_NODE_UPDATE_UNCONFIRMED`，应先检查原项目；明确业务拒绝保留原错误。
读取项目素材引用时，后续素材详情必须与引用的资源 ID 一致；名称或类型在读取期间变化时返回 `REVISION_CONFLICT`，不返回混合结果。
按路径解析的项目节点还必须包含非空节点 ID；素材引用节点必须包含资源 ID 和有效素材类型，缺失时拒绝响应。

项目列表条目含名称、备注和时间。逻辑路径使用 `/` 开头。节点条目含名称、路径、节点类型以及适用的素材名称和类型。未知路径、循环、名称/路径冲突和不适用于当前查询的游标会失败。

项目更新响应的 `changed` 和 `cleared` 报告实际变化；省略字段表示不改变，`notes: null` 清空备注。

| 工具 | 输入和结果 | 请求链及副作用 |
| --- | --- | --- |
| `project_list` | 查询文本、排序、分页，返回项目页 | `GET /catalog/projects`。 |
| `project_get` | 项目名、可选路径、递归和分页，返回项目、节点、分页或单项素材 | 通过项目查询用例按名称与路径读取，并核对分页目标身份。 |
| `project_create` | `name,notes?`，返回创建的项目摘要 | `POST /catalog/projects`，重名失败。 |
| `project_update` | 项目名与本次编辑的字段，返回更新摘要 | 名称解析后 PATCH 项目。 |
| `project_delete` | 项目名称及确认句柄 | 先查询影响并取得用户确认，再删除项目；目录登记和文件保留。 |
| `project_create_folders` | 项目名和逻辑路径数组，返回 `project_name,paths,created` | POST 项目文件夹批处理，遇冲突事务回滚。 |
| `project_add_assets` | 项目名、目标文件夹、素材名称/别名数组，返回逻辑引用 | 解析名称后 POST 项目引用。任一无效时整体回滚。 |
| `project_update_node` | 项目名、节点路径、新名称或目标父路径，返回更新节点 | 查项目和节点后 PATCH。只更新逻辑树。 |
| `project_remove_node` | 项目名、非根节点路径及确认句柄 | 先查询影响并取得用户确认，再删除节点及其后代引用，素材保留。 |
| `project_impact` | 项目名和可选路径，返回影响及确认句柄 | GET 项目详情的 `view=impact`，只读当前数量。 |

[项目工具](../../../mcp/src/astrophoto_mcp/tools/projects.py) · [项目链路测试](../../../tests/integration/test_library_mcp.py)
## 在线画布

| 工具 | 输入和结果 |
| --- | --- |
| `canvas_list_sessions` | 列出在线页面、当前工作流和图范围。 |
| `canvas_get` | 返回目标、版本、节点、参数和连线。 |
| `canvas_find_nodes` | 按名称、类型或 ID 查找当前图的实例。 |
| `node_search` | 搜索宿主注册的节点类型。 |
| `node_describe` | 获取指定节点类型的宿主定义。 |
| `canvas_apply` | 在指定页面和图版本应用有序编辑，返回每步结果。 |
| `canvas_command_status` | 按命令 ID 查询回执。 |
| `canvas_list_subgraphs` | 列出主图与子图实例的路径和名称。 |
| `canvas_open_subgraph` | 进入指定子图或返回主图，返回新的画布目标和修订。 |

未指定页面时，MCP 仅在恰好一个页面明确可用且其他页面明确不可用时自动选择。仍有页面未确认或检查失败时，不将其当作不可用：已有其他可用页面返回 `CANVAS_TARGET_AMBIGUOUS`，没有可用页面返回 `CANVAS_TARGET_UNCONFIRMED`；调用方可先列出页面并明确指定。会话标识及检查回执不符合协议时返回 `INVALID_RESPONSE`。

`node_search` 支持按宿主 `python_module` 精确筛选来源。`node_describe` 返回来源及预览能力。`canvas_apply` 提交画布命令。调参使用 `set_parameters` 写入节点控件。

## 工作流与执行

文件工具通过选定页面访问 ComfyUI 的工作流库。工作流路径相对库根目录，文件修订使用 SHA-256。新建、打开和另存保留其他标签的草稿。另存和导入由扩展原子发布新文件，目标存在时返回冲突。改名、删除只对唯一在线页面中已关闭的文件开放，要求提供最后读取的文件修订。原位保存由 ComfyUI 原生入口提供。原生文件操作无法对外部写入者保证原子版本检查。

| 工具 | 结果 |
| --- | --- |
| `workflow_list` | 查询和分页列出可操作的库中文件，`limit` 为 1–100 的整数，`query` 和 `cursor` 如提供须为 1–240 字符的字符串。后端逐项核对路径及分页回执；条目数不能超过请求限制，非空下一页游标须等于满页最后一项的路径。无效或不安全结果返回 `WORKFLOW_LIST_INVALID`，路径检查所需的库不可用时返回 `WORKFLOW_LIBRARY_UNAVAILABLE`，不会将该页报告为完整列表。 |
| `workflow_get` | 读取原生 JSON 和修订。 |
| `workflow_new` | 新建标签。 |
| `workflow_open` | 打开或聚焦已有标签。 |
| `workflow_save` | 保存为新文件。 |
| `workflow_rename` | 改名或移动已关闭工作流。 |
| `workflow_delete` | 删除已关闭工作流。 |
| `workflow_import` | 导入原生工作流。 |
| `workflow_run` | 以当前主图修订生成一次提交，返回宿主确认的 `task_id`。提交和回查共享请求 ID。 |
| `workflow_status` | 按任务或提交请求查状态及产物。 |
| `workflow_cancel` | 调用宿主单任务取消接口。 |
| `artifact_get` | 根据任务历史返回产物元数据和可读状态。宿主 View 产物返回相对地址，AstroPhoto 正式 FITS 返回已登记的本地路径；Siril 会话产物包含布尔 `cleanup_pending`，表示结果已发布但恢复标记待清理。 |

查询宿主任务时，待执行和执行中任务可没有 `outputs`；已结束任务须提供对象形式的 `outputs`。任务状态、取消回执或 AstroPhoto 自有产物引用不符合契约时返回 `INVALID_RESPONSE`，不会作为未知状态、空产物或取消失败处理。宿主节点可以返回非文件数据；不符合安全文件引用格式的其他输出不作为可读取产物。

宿主成功取消排队任务后可能直接移除任务而不留下历史；MCP 在当前进程中保留最多 256 条此类已确认取消记录。进程重启或记录被淘汰后，如果宿主也无历史，查询状态为 `unknown`，不能推断任务是否执行。

`state: unconfirmed` 时用 `workflow_status(request_id)` 查询原请求。宿主已有相同任务时，重复提交返回 `reused: true` 和原任务 ID。提交适配遵循目标 Frontend 1.59.6 的队列请求序号和 LIFO 顺序，在宿主运行前控件回调前检查画布修订。宿主缺少所需队列字段时返回 `CANVAS_UNSUPPORTED`。

MCP 核对提交回执的 `command_id`、状态和任务 ID；已确认任务的 ID 必须与请求 ID 一致。回执畸形或指向其他任务时返回 `INVALID_RESPONSE`，应在原宿主检查结果，不能把错误当作未提交后直接重试。

提交请求发出后若连接或宿主队列流程异常，且尚无明确回执，返回 `unconfirmed`；若已经取得宿主接受或拒绝回执，则保留该回执。发送前的校验或序列化异常仍按实际错误拒绝，不能把可能已执行的请求当作未提交重放。

画布 Broker 向页面发送命令时若发生传输错误，原命令 ID 的回执保持 `unconfirmed`；在 Broker 保留该回执期间，用相同 ID 查询或重复请求不会再次发送命令。

工作流文件保存、导入、重命名或删除已经成功，但宿主工作流列表同步失败或无法从列表确认结果时，回执为 `partial`，包含已完成的文件结果、`sync_state: failed` 和 `WORKFLOW_SYNC_FAILED`。应刷新宿主工作流列表，不应重放已完成的文件操作；列表确认变更后 `sync_state` 为 `synced`。删除前若列表尚无该文件，会先同步以建立对照；无法建立对照时，删除后即使列表中没有该文件也返回 `partial`。

上述文件操作发出后若连接中断或收到服务器 5xx，回执为 `unconfirmed`，操作可能已生效。保存或导入回执中的 `intended_file_revision` 是预期内容的摘要，不证明文件已写入；重命名回执同时给出 `source_path` 与目标 `path`。先查询原宿主的文件状态，不能据此直接重试写入或删除。

## 单节点调参

自动拉伸通过 `node_inspect` 返回节点参数、输入引用和当前计算状态。使用 `canvas_apply` 的 `set_parameters` 编辑该节点，画布会按当前参数更新结果。用 `node_inspect` 查询 `missing`、`queued`、`running`、`ready`、`failed` 或 `cancelled` 状态。就绪时返回当前版本 ID。用 `node_compare` 读取原图及可用的当前结果。保存工作流使用 `workflow_save`。

比较工具以 PNG 返回全图或局部。全图最长边最多 1024 像素。中心及四角取 512×512 原始像素区域，小图按实际尺寸取值。输入变更使旧的输入引用失效。未就绪时比较只返回输入图像。


| 工具 | 返回 |
| --- | --- |
| `node_inspect` | 节点参数、输入引用和当前结果状态。 |
| `node_compare` | 输入及当前结果的 PNG 和几何信息。 |
