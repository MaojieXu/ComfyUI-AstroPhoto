# MCP 工具契约

> 以下业务清单用于旧版迁移对照。当前四个公开入口、产品指南和最近活动见[新版 MCP 模块](../../modules/mcp.md)。业务可用性以实际发现结果为准。

本文负责 MCP 跨边界工具行为、返回、错误及副作用；输入和已声明输出结构见[运行时工具发现](../README.md#mcp-调用方式)，业务不变量见[领域文档](../../README.md)。工具行为变化时同步实现、消费者、示例及测试。

字段名、类型、默认值和枚举以运行时 Schema 为准。以下 HTTP 路径相对于 `/astrophoto/v1`。客户端也可以直接调用已知工具；分类披露不是权限控制。

## 发现与连接

| 工具 | 行为 |
| --- | --- |
| `usage_guide` | 返回模块清单（类别及其职责）、发现路径和操作规则；模块只列当前实际注册的类别。 |
| `list_tool_categories` | 返回当前注册的工具分类。 |
| `list_category_tools(category)` | 返回分类下的工具、说明和输入 Schema。 |
| `call_tool(name,arguments)` | 按该业务工具的正常规则执行；未知名称或无效参数返回工具错误。 |

服务采用单用户、单 Agent、单宿主。服务未注入时返回 `HOST_NOT_BOUND`，管理工具遇到扩展未注册或存储未就绪时返回 `INSTANCE_UNAVAILABLE` 并说明当前阶段。连接记录只描述可可靠识别的协议会话及其活跃操作，仅确认 DELETE 成功后移除连接；不可靠断开不记录归属。对于已协商的新协议，续页和删除确认使用随机能力句柄并绑定目标、对象及有效期，持有句柄不代表可识别连接。真实客户端兼容和面板展示待验证，详见[MCP 集成](../../modules/mcp.md)。

[披露测试](../../../tests/mcp/protocol/discovery/test_disclosure.py)

## 诊断工具

诊断搜索与详情 MCP 工具已移除。用户可从错误详情查看和下载当前宿主会话 JSONL。

## 设备与设备组合

通过 `list_category_tools` 查询 `equipment` 分类，获取设备与设备组合的全部十二个工具。

设备摘要含名称、设备类型、产品名、备注和时间。组合摘要含名称、备注及可用组件；按名称唯一解析。分页返回 `items,returned,has_more,continue_with`。续读只传编号及必需的对象参数，不能显式传筛选条件或 limit；旧协议编号绑定会话和原查询；新协议使用随机能力句柄绑定原查询和业务对象，过期时重新查询。未协商协议时不提供续页句柄。通常错误包括名称查找不到、名称重名、成员类型无效和存储未就绪。
十二个工具都调用当前宿主注入的设备业务服务。缺少注入返回 `HOST_NOT_BOUND`，未开库返回 `INSTANCE_UNAVAILABLE`。工作线程持有存储租约，不回退 HTTP。

创建时技术参数与后端使用相同的严格类型，布尔值不能作为数值。提交阶段发生异常或无法确认回执时返回 `CREATE_UNCONFIRMED`，用 `equipment_get` 或 `equipment_group_get` 按名核对，不自动重试。删除预检先核对规范名称、目标 ID 和影响回执，再签发确认码。结果未确认时仅回查原 ID，回查失败仍保留 `DELETION_UNCONFIRMED`。

设备和组合分页要求总数不小于当前页记录数，下一页游标为非空字符串或 null。组合摘要与成员 ID 的单选状态、多选数量须一致，多选 ID 不重复。异常读回执返回 `INVALID_RESPONSE`。

| 工具 | 输入和结果 | 请求链及副作用 |
| --- | --- | --- |
| `equipment_list` | 查询文本、设备类型、排序和分页，返回设备页 | 调用设备分页服务。 |
| `equipment_get` | `name`，返回设备摘要 | 按名称直接解析设备。 |
| `equipment_update` | `name,new_name?,notes?,product_name?,technical_fields?` | 返回新值、`changed`、`cleared`。未确认时先按原名及新名回查。 |
| `equipment_create` | `equipment_type,name,product_name,notes?`，返回设备摘要 | 创建设备，重名返回校验错误。 |
| `equipment_deletion_impact` | 名称 | 查询设备删除影响。 |
| `equipment_delete` | 名称及删除确认句柄 | 查询影响并取得用户确认后删除；现行关系解除，素材历史快照保留。 |
| `equipment_group_list` | 查询、排序、分页，返回组合页 | 调用组合分页服务。 |
| `equipment_group_get` | `name`，返回组合摘要 | 查找指定名称的现有组合。 |
| `equipment_group_update` | `name,new_name?,notes?` 及各类成员名称 | 在用组合更换相机、主镜、附件返回 `SAVE_AS_REQUIRED`。用新名称创建独立组合。 |
| `equipment_group_create` | 名称、备注及各类组件名称，返回组合摘要 | 按类型解析成员，调用组合创建服务，允许不完整组合。 |
| `equipment_group_deletion_impact` | 名称 | 查询组合删除影响。 |
| `equipment_group_delete` | 名称及删除确认句柄 | 查询影响并取得用户确认后删除。名称继续被占用，保留历史设备信息。 |

[名称与成员测试](../../../tests/mcp/domains/equipment/test_equipment_names.py) · [HTTP 联调](../../../tests/integration/test_equipment_api.py)

## 素材、导入和校准

素材摘要含名称、类型、备注及适用的文件、拍摄、设备和滤镜字段。引用子帧组使用一个宿主文件夹路径，复制子帧组可提交多个来源并写入同一目录。分页响应使用 `items,returned,has_more,continue_with`，部分列表带 `total`；续页句柄绑定原查询上下文和目标，过期时重新查询；未协商协议时不提供句柄。拍摄值由调用者提供。主帧指定来源组时，省略 `capture.binning` 会继承组值，传 null 保存为未知。子帧组和无来源主帧省略时默认 `1`。名称冲突、搜索无匹配、组路径歧义、非法设备关系、当前目标改变会失败。需要重试时先查询素材与作业状态。

MCP 消费素材摘要和详情时要求规范 UUID、非空名称、正整数修订号以及已支持的素材类型；必需字段缺失或类型不符时返回 `INVALID_RESPONSE`。
子帧组摘要还须包含非负帧数、有效帧类型和校准状态；主帧摘要须包含有效用途，未知用途以 `unknown` 表示。
子帧列表和删除查找共同核对文件 UUID、所属组、文件名、大小、存储方式和宿主绝对路径；路径明确为 null 时表示当前不可解析，畸形或错配记录返回 `INVALID_RESPONSE`。
删除按组内唯一文件名或精确路径由后端解析，不在客户端遍历子帧页；同名歧义返回 `AMBIGUOUS_PATH`。
删除预检记录选择条件、素材或成员 ID 和影响版本。确认后按原对象检查并提交。
追加子帧使用当前库中的组名，按完整操作号回查。
十六个素材工具都调用当前宿主注入的素材业务服务，缺少注入返回 `HOST_NOT_BOUND`，未开库返回 `INSTANCE_UNAVAILABLE`。工作线程持有存储租约，输入经与 HTTP 相同的 Pydantic 契约校验，输出经同一响应模型归一，不回退 HTTP。更新、删除和校准提交在提交阶段发生异常或无法读回执时分别返回 `UPDATE_UNCONFIRMED`、`DELETION_UNCONFIRMED` 和 `CALIBRATION_UNCONFIRMED`；此时只能回查原目标，不自动重复写入。带 `catalog_state=unconfirmed` 的文件删除仍返回原错误码并附已删除文件清单；整组删除部分完成时返回 `MANAGED_FILE_DELETE_FAILED` 并附 `removed_asset_ids`、`remaining_asset_ids`；`cleanup_pending` 表示目录提交已完成但清理未结束。这三种情况都要求先回查原目标，不自动重复删除。

`library_list` 的相机名称由后端解析为当前设备身份，再匹配素材历史快照；设备改名后使用当前名称筛选，旧历史名称不再单独匹配。
摘要中的拍摄数值必须为有限数字，分箱和读出模式必须为字符串；明确的 null 保留为未知，字段未提供时不虚构数值。
拍摄数值输入拒绝布尔值和数字字符串。分页游标为空字符串时返回 `INVALID_RESPONSE`。改名结果未确认时用 `library_get` 分别核对新旧名称。校准写入结果未确认时也用 `library_get` 检查各组的实际绑定。确认删除后核对素材或子帧 ID，确认校准后核对预览与成功项的组 ID 和可用的主帧 ID。写后身份不符按未确认处理。批量回执中的部分失败与全失败分别记录为 `partial` 和 `failed`。
设备组合和滤镜 ID 为 null 或规范 UUID；滤镜状态为 `selected` 当且仅当当前滤镜 ID 非空。历史滤镜快照可在当前绑定解除后保留。
按名称查询的列表与后续详情若身份不一致，返回 `INVALID_RESPONSE`；若同一素材的名称或类型在两次请求之间变化，返回 `REVISION_CONFLICT`，不以旧列表值覆盖详情。
主帧提供 `camera_snapshot` 时，该字段是相机信息的权威来源；明确为 null 表示相机未知，MCP 不再从设备组合猜测相机。仅不提供该字段的素材类型使用设备组合中的相机信息。
设备组合、相机和滤镜快照可缺省或为 null；非空快照须包含名称，设备组合快照还须包含类型有效的组件列表。格式不符返回 `INVALID_RESPONSE`。
校准比较的每个字段必须包含 `status`、`actual` 和 `expected`，状态为 `match`、`difference` 或 `unknown`；值明确为 null 与字段缺失不同，缺失或无效响应返回 `INVALID_RESPONSE`。

素材文件的 `file_path` 由后端按宿主文件系统解析；后端无法给出该路径时，MCP 不以工作区相对路径或其他字段猜测绝对路径。非空 `file_path` 必须是宿主绝对路径，格式错误返回 `INVALID_RESPONSE`；MCP 可以运行在与宿主不同的操作系统，按 Windows 或 POSIX 绝对路径格式识别。文件夹检查返回的 `relative_path` 则始终相对所检查的文件夹，两者不能互换。

导入和追加只提交一次。成功返回 `task`、`task_number`、`operation_id` 和 `status=queued`。`task` 与 `operation_id` 是同一个完整操作 UUID，`task_number` 只用于显示。重启后可凭完整操作号查询当前库中的持久任务。

`library_import_status` 接受完整操作 UUID。短号、旧复合凭据和损坏的值返回 `INVALID_TASK`，当前库没有相应记录时返回 `OPERATION_NOT_FOUND`。

导入或追加返回 `IMPORT_SCHEDULING_FAILED` 时，任务已持久登记但未调度；错误中保留可回查的 `operation_id` 和显示短号，不应重复提交。任务状态与恢复行为见 [HTTP 契约](../http/contracts.md#导入素材记录和文件)。

回执未确认时返回 `IMPORT_OUTCOME_UNKNOWN`，用返回的操作号只读回查。首次响应完全丢失时请用户核对任务面板与实际导入结果。无法确认时保持未确认，禁止自动重发。

导入状态响应的阶段必须为 `queued`、`preparing`、`importing`、`publishing`、`completed`、`failed` 或 `cancelled`；缺失或其他值返回 `INVALID_RESPONSE`，不会作为任务状态转发。
已完成导入的回执必须包含非负整数计数 `total`、`processed`、`copied`、`skipped`、`failed`；处理数须等于总数和三种结果计数之和。历史压缩后的终态只保留这些计数：此时不再要求 `errors`，但一旦出现仍须与失败数及 100 条上限一致。不完整或矛盾的回执返回 `INVALID_RESPONSE`。
回执的 `errors` 最多记录前 100 个失败条目，数量须与失败数及该上限一致，条目序号有效且不重复；不一致时同样返回 `INVALID_RESPONSE`。

素材已导入但校准绑定失败时，`library_import_status` 的 `status` 为 `partial`，`binding_error.code` 给出绑定错误；已导入数量仍按实际回执返回，不表示需要重新导入。

Light、Flat 要求含相机的组合，Dark、Dark Flat 和 Bias 只需相机。子帧组导入可用 `master_names` 提交适用的主帧，另可选项目。关联失败只补失败项。`library_update` 支持同时更正归属和传入新主帧。涉及解除时返回 `status=preview`、保留项及解除项。每页最多各 50 项。续页只传原始 `name` 和 `continue_with`。关联变化时从首页重新预检，仅末页签发确认句柄。确认后重复原修改并附 `confirmation`、`confirmed=true`。目标、关联或参数改变须重做预检。

`library_update` 的 `updated_fields` 列出本次明确提交的字段，`cleared_fields` 列出明确传入 null 的字段；它们不是更新前后差异。`capture: null` 不修改拍摄参数，需对某个 `capture` 子字段传 null 才清空该项；`equipment: null` 清除设备组及滤镜绑定。

| 工具 | 输入和结果 | 请求链及副作用 |
| --- | --- | --- |
| `library_list` | 名称、类型、项目、相机、拍摄参数、设备、滤镜、校准和未知字段等筛选及分页，返回素材页 | `catalog.service.list_resources(kind="assets")`，与 `GET /catalog/assets` 同一资源投影。 |
| `library_get` | 唯一素材 `name`，返回详情，组附校准主帧 | `library.resolution.resolve`：查询名称、类型详情和适用绑定。 |
| `library_list_subframes` | `collection_name`、分页，返回按顺序排列的 `file_name,file_path,size_bytes` | `library.named.subframes`，与 `POST /library/named/subframes` 同一结果。 |
| `library_inspect_folder` | 宿主绝对路径及分页，返回 `folder_path,items,returned,has_more,continue_with`，条目为 `relative_path` | `catalog.service.inspect_folder`。只列授权文件名，使用短续读编号翻页。 |
| `library_import` | 类型、名称、来源路径、可选项目路径和登记信息，返回 `task,task_number,operation_id,status` | 调用 `storage.imports.import_catalog`（`origin="agent"`）。复制到受管存储并保留来源文件。非组只接收一个文件。每次调用只提交一次。 |
| `library_import_status` | 完整操作 UUID，返回 `task,task_number,operation_id,status,phase,imported` 和可用的计数、错误、素材摘要 | `storage.imports.catalog_status`：在租约内按完整操作号读取任务；压缩后的终态只返回留存摘要。 |
| `library_add_subframes` | `collection_name,source_paths`，返回 `task,task_number,operation_id,status,collection_name` | `storage.imports.append_named_subframes`：解析组后追加，保留现有拍摄数据和成员顺序。每次调用只提交一次。 |
| `library_update` | 名称和本次编辑的字段，返回更新摘要 | `library.named.update`，与 `POST /library/named/update` 同一回执。受管改名会同步磁盘目录。 |
| `library_remove` | `name,confirmation?,confirmed?` | `library.named.delete`：删除素材或整组登记、关联及受管文件，保留外部原件。有关联时须先获得用户明确同意并提交短确认编号。`cleanup_pending` 表示删除已提交但清理未完成。 |
| `library_remove_subframe` | `collection_name,file_path?/file_name?,confirmation?,confirmed?` | 与 `library_remove` 共用 `library.named.delete`，以文件选择器限定目标；有歧义时需完整路径。删除受管副本并保留外部原件；有关联时须先获得用户明确同意。 |
| `library_find_calibration` | 组名称、可选类型和筛选，返回组名、主帧摘要及拍摄参数 | `catalog.service.list_resources(kind="calibration_master")`，按已登记的设备身份排除已绑定主帧。 |
| `library_bind_calibration` | 组名称和 1–100 个主帧名称 | `catalog.service.named_binding`：先预检比较与替换影响，用户确认后提交绑定。 |
| `library_unbind_calibration` | 组名称和主帧名称 | `catalog.service.batch_bindings(action="unbind")`：先预检并确认后解除绑定；主帧及文件保留。 |
| `library_batch_calibration` | 1–100 个组名称、主帧名称及绑定或解除操作 | `catalog.service.batch_bindings`：先逐项预检，用户确认后提交，逐项事务保持部分成功语义。 |
| `library_find_import_calibration` | 拟导入组的帧类型和设备，设备使用相机名称或组合名称 | `catalog.service.import_calibration_candidates`：在创建素材前按相机或组合查找候选，支持分页。 |
| `library_deletion_impact` | `name,file_path?/file_name?` | `library.named.impact`：查询项目、校准、来源及文件影响。有关联时 Agent 先向用户说明并获得同意，再在删除时提交短确认编号和 `confirmed: true`。后端仍校验影响版本与文件保护；短编号本身不能证明用户同意。新协议确认句柄为随机能力凭据，绑定目标、对象和期限，不代表调用者身份。Tool 结果不返回原始 `impact_revision`，调用方只提交短确认编号。 |

导入受理后的 `queued` 表示已取得有效任务回执，不表示导入完成。短任务号由持久任务服务解析；任务号不存在返回 `OPERATION_NOT_FOUND`，别名记录损坏、与操作身份不符或对应操作缺失返回 `RECOVERY_REQUIRED`。状态查询中的计数如已出现，必须是非负整数；逐项错误只返回条目序号和错误码，任务错误只返回错误码。完成状态的计数须相互一致，畸形回执返回 `INVALID_RESPONSE`。任务历史压缩后只返回留存计数，不再包含逐项错误和素材摘要；此时后端以短任务别名与完整操作号证明归属，无法证明的终态任务返回 `OPERATION_NOT_FOUND`，未结束任务缺少计划数据仍返回 `RECOVERY_REQUIRED`。素材摘要一旦出现，其身份、名称和类型须完整有效；尚未产生摘要时可以省略。

[素材工具测试](../../../tests/mcp/domains/library/) · [HTTP 导入与文件操作](../http/contracts.md) · [联调及文件保护测试](../../../tests/integration/test_photography_library.py)

## 项目

项目摘要必须包含非空名称；项目节点必须包含非空名称和有效节点类型。后端响应缺少这些必要字段时，MCP 返回 `INVALID_RESPONSE`。
项目详情和树操作在当前库解析名称和路径。项目 ID、节点 ID、修订号和影响令牌分别保护对应业务对象。
按名称解析的项目必须包含规范 UUID、正整数修订号和与请求一致的名称。路径解析的项目条目必须有规范 UUID、正整数修订号；文件夹不带资源引用，素材引用的资源身份和类型必须匹配。递归列表的节点必须提供有效的父路径；字段缺失或格式无效返回 `INVALID_RESPONSE`。
项目条目名称和返回的父路径须符合项目逻辑路径的分段规则；空段、`.`、`..`、分隔符和控制字符不会被拼成可用路径。
项目列表中的素材引用必须包含非空素材名称，且引用类型与素材类型一致；图像结果引用可指向普通图像结果或主帧。
项目分页中的项目身份必须与名称解析结果一致；读取期间名称变化返回 `REVISION_CONFLICT`，身份错配返回 `INVALID_RESPONSE`。
项目工具经 `HostServices.projects` 调用公开业务服务。修改以首次定位的节点 ID 为准，删除以影响预检选中的 ID 为准。祖先改名后仍操作原节点，改名和移动返回事务内的新路径，删除返回删除前的实际路径。目标自身修订冲突或删除影响变化时拒绝操作。
写事务提交后若回执缺失、身份错配或计数无效，返回对应的 `PROJECT_CREATE_UNCONFIRMED`、`PROJECT_UPDATE_UNCONFIRMED`、`PROJECT_FOLDERS_UNCONFIRMED`、`PROJECT_REFERENCES_UNCONFIRMED`、`PROJECT_NODE_UPDATE_UNCONFIRMED` 或 `PROJECT_REMOVE_UNCONFIRMED`；写入可能已完成，应先检查原项目再决定是否重试，工具不会自动重发。明确的业务拒绝、修订冲突和提交前失败仍按原错误返回。
项目文件夹批量创建成功回执的 `created` 包括新建的中间目录，已有目录不计入；遇冲突整批回滚。
项目批量添加素材核对回执与提交的素材和别名；任一无效时整体回滚并保留逐项失败记录。
项目更新核对回执身份的修订号与提交字段；条目重命名或移动先解析目标文件夹，提交目标父目录 ID，更新后核对条目、版本、名称和目标父目录。
删除项目或节点必须先用 `project_impact` 取得确认句柄：缺少句柄返回 `CONFIRMATION_REQUIRED`，有句柄但未显式同意返回 `USER_CONFIRMATION_REQUIRED`，句柄过期或与检查时的项目、路径不符返回 `CONFIRMATION_EXPIRED`。删除提交时始终使用检查时得到的影响令牌，影响变化返回 `REVISION_CONFLICT`，不会自动刷新令牌。
读取项目素材引用时，后续素材详情必须与引用的资源 ID 一致；名称或类型在读取期间变化时返回 `REVISION_CONFLICT`，不返回混合结果。
按路径解析的项目节点还必须包含非空节点 ID；素材引用节点必须包含资源 ID 和有效素材类型，缺失时拒绝响应。

项目列表条目含名称、备注和时间。逻辑路径使用 `/` 开头。节点条目含名称、路径、节点类型以及适用的素材名称和类型。未知路径、循环、名称/路径冲突和不适用于当前查询的游标会失败。

项目更新响应的 `changed` 和 `cleared` 报告实际变化；省略字段表示不改变，`notes: null` 清空备注。

| 工具 | 输入和结果 | 请求链及副作用 |
| --- | --- | --- |
| `project_list` | 查询文本、排序、分页，返回项目页 | `service.read_projects`：按查询分页列出项目。 |
| `project_get` | 项目名、可选路径、递归和分页，返回项目、节点、分页或单项素材 | `service.read_projects`／`service.read_project`：按名称与路径读取，并核对分页目标身份。 |
| `project_create` | `name,notes?`，返回创建的项目摘要 | `service.save_project`：在当前库创建，重名失败。 |
| `project_update` | 项目名与本次编辑的字段，返回更新摘要 | `service.read_projects` 取摘要后 `service.save_project`，提交读取到的修订号。 |
| `project_delete` | 项目名称及确认句柄 | 先 `project_impact` 查看影响并取得用户确认，再 `service.remove` 提交原影响令牌；项目结构与引用删除，素材登记和文件保留。 |
| `project_create_folders` | 项目名和逻辑路径数组，返回 `project_name,paths,created` | `service.add_folders`：批量建目录，遇冲突事务回滚。 |
| `project_add_assets` | 项目名、目标文件夹、素材名称/别名数组，返回逻辑引用 | `service.add_references`：按名称解析素材后添加引用。任一无效时整体回滚。 |
| `project_update_node` | 项目名、节点路径、新名称或目标父路径，返回更新节点 | 读取项目与节点后 `service.save_node` 提交修订号与目标父目录 ID。只更新逻辑树。 |
| `project_remove_node` | 项目名、非根节点路径及确认句柄 | 先 `project_impact` 查看影响并取得用户确认，再 `service.remove` 删除节点及其后代引用，素材保留。 |
| `project_impact` | 项目名和可选路径，返回影响及确认句柄 | `service.read_project(view="impact")`：只读当前数量并发放确认句柄。 |

[项目工具](../../../src/astrophoto/mcp/tools/projects.py) · [项目链路测试](../../../tests/integration/test_library_mcp.py)
## 在线画布

workflow 分类按标签实例定位纯 AstroPhoto 声明式主图。关闭再打开需重新发现。读写仅作用于前台目标。每次写入使用新的 UUID command_id，未确认时通过 canvas_command_status 回查原号。保存 partial 表示已写文件但页面同步失败，保留 path 和 file_revision，此时可能没有画布 revision。AUTO_QUEUE_ON_CHANGE 提示宿主可能自动排队。

| 工具 | 行为 |
| --- | --- |
| `workflow_canvases` | 列出打开的标签和 canvas_id。跳过旧页面时返回 warning_code=CANVAS_REFRESH_REQUIRED 及 skipped_pages。只有旧页面时要求刷新。 |
| `workflow_inspect` | 概览节点与直接连线。 |
| `workflow_replace` | 用原生 JSON 替换当前草稿。 |
| `workflow_patch` | 按原生数组下标应用 JSON Patch。 |
| `node_inspect` | 查询参数、来源、邻边、预览端口和已观察状态。 |
| `node_update` | 仅写可编辑参数。文件多选按解析后的有序列表核对，成功回执保留请求的文本格式。预览异步生成。 |
| `workflow_save_as` | 另存并关联原标签，默认禁止覆盖。多页面连接时拒绝 overwrite=true，返回 WORKFLOW_PAGE_AMBIGUOUS。 |
| `workflow_file_get` | 用 path 读取磁盘文件及文件修订。 |

`node_update` 回执核对画布、节点、参数、修订和渲染结果。损坏时返回 `unconfirmed`，按原 command_id 回查，不自动重发。

| 工具 | 输入和结果 |
| --- | --- |
| `canvas_list_sessions` | 列出在线页面、当前工作流和图范围。 |
| `canvas_get` | 返回目标、版本、节点、参数和连线。 |
| `canvas_find_nodes` | 按名称、类型或 ID 查找当前图的实例。 |
| `node_search` | 搜索 AstroPhoto 节点类型，每页最多 10 项。 |
| `node_describe` | 获取指定 AstroPhoto 节点类型的宿主定义。 |
| `canvas_command_status` | 按命令 ID 查询回执。 |
| `canvas_list_subgraphs` | 列出主图与子图实例的路径和名称。 |
| `canvas_open_subgraph` | 进入指定子图或返回主图，返回新的画布目标和修订。 |

未指定页面时，MCP 仅在恰好一个页面明确可用且其他页面明确不可用时自动选择。仍有页面未确认或检查失败时，不将其当作不可用：已有其他可用页面返回 `CANVAS_TARGET_AMBIGUOUS`，没有可用页面返回 `CANVAS_TARGET_UNCONFIRMED`；调用方可先列出页面并明确指定。会话标识及检查回执不符合协议时返回 `INVALID_RESPONSE`。

`node_search` 按 ID、名称、分类或别名搜索 AstroPhoto 节点。空查询列出全部匹配，`limit` 默认为 10，范围为 1–10。`count` 是匹配总数，`items` 是当页结果，按节点类型 ID 排序。使用 `next_cursor` 作为下一次调用的 `cursor`，沿用相同的查询、页大小和页面。末页返回 `next_cursor: null`，无效游标返回 `INVALID_CURSOR`。节点清单变化后，从第一页重新查询可获得完整结果。

搜索与详情只返回已注册的声明式节点。多个页面时提供 canvas_id。软件状态查询失败时搜索通过 warnings 标明受影响软件，详情和新增拒绝该软件。旧软件的侧栏入口单独保留。

`node_describe` 返回来源、预览能力和节点定义。只允许编辑纯 AstroPhoto 在线主图。非 AstroPhoto 或来源不明的节点在查询详情或新增时返回 `NODE_SOURCE_RESTRICTED`。扩展身份无法确定时返回 `NODE_SOURCE_UNAVAILABLE`。收到 `CANVAS_REFRESH_REQUIRED` 时，刷新选定的 ComfyUI 页面再试。

## 工作流与执行

文件工具通过选定页面访问 ComfyUI 的工作流库。工作流路径相对库根目录，文件修订使用 SHA-256。新建、打开和另存保留其他标签的草稿。另存默认拒绝覆盖，显式 overwrite 也不能覆盖其他已打开文件。导入只发布新文件。改名、删除只对唯一在线页面中已关闭的文件开放，要求提供最后读取的文件修订。原位保存必须已有文件关联。原生文件操作无法对外部写入者保证原子版本检查。

| 工具 | 结果 |
| --- | --- |
| `workflow_list` | 查询和分页列出可操作的库中文件，`limit` 为 1–100 的整数，`query` 和 `cursor` 如提供须为 1–240 字符的字符串。后端逐项核对路径及分页回执；条目数不能超过请求限制，非空下一页游标须等于满页最后一项的路径。无效或不安全结果返回 `WORKFLOW_LIST_INVALID`，路径检查所需的库不可用时返回 `WORKFLOW_LIBRARY_UNAVAILABLE`，不会将该页报告为完整列表。 |
| `workflow_get` | 读取在线草稿 JSON 和修订。 |
| `workflow_new` | 新建标签。 |
| `workflow_open` | 打开或聚焦已有标签。 |
| `workflow_save` | 保存至当前关联文件。 |
| `workflow_rename` | 改名或移动已关闭工作流。 |
| `workflow_delete` | 删除已关闭工作流。 |
| `workflow_import` | 导入原生工作流。 |
| `workflow_run` | 传 canvas_id、revision 和 request_id 生成一次主图提交，返回宿主确认的 `task_id`。提交和回查共享请求 ID。 |
| `workflow_status` | 按任务或提交请求查状态及产物。 |
| `workflow_cancel` | 调用宿主单任务取消接口。 |
| `artifact_get` | 根据任务历史返回产物元数据和可读状态。宿主 View 产物返回相对地址，AstroPhoto 正式 FITS 返回已登记的本地路径。 |

查询宿主任务时，待执行和执行中任务可没有 `outputs`；已结束任务须提供对象形式的 `outputs`。任务状态、取消回执或 AstroPhoto 自有产物引用不符合契约时返回 `INVALID_RESPONSE`，不会作为未知状态、空产物或取消失败处理。宿主节点可以返回非文件数据；不符合安全文件引用格式的其他输出不作为可读取产物。

宿主成功取消排队任务后可能直接移除任务而不留下历史；MCP 在当前进程中保留最多 256 条此类已确认取消记录。进程重启或记录被淘汰后，如果宿主也无历史，查询状态为 `unknown`，不能推断任务是否执行。

`state: unconfirmed` 时用 `workflow_status(request_id)` 查询原请求。宿主已有相同任务时，重复提交返回 `reused: true` 和原任务 ID。提交适配遵循目标 Frontend 1.59.6 的队列请求序号和 LIFO 顺序，在宿主运行前控件回调前检查画布修订。宿主缺少所需队列字段时返回 `CANVAS_UNSUPPORTED`。

MCP 核对提交回执的 `command_id`、状态和任务 ID；已确认任务的 ID 必须与请求 ID 一致。回执畸形或指向其他任务时返回 `INVALID_RESPONSE`，应在原宿主检查结果，不能把错误当作未提交后直接重试。

提交请求发出后若连接或宿主队列流程异常，且尚无明确回执，返回 `unconfirmed`；若已经取得宿主接受或拒绝回执，则保留该回执。发送前的校验或序列化异常仍按实际错误拒绝，不能把可能已执行的请求当作未提交重放。

画布 Broker 向页面发送命令时若发生传输错误，原命令 ID 的回执保持 `unconfirmed`；在 Broker 保留该回执期间，用相同 ID 查询或重复请求不会再次发送命令。

工作流文件保存、导入、重命名或删除已经成功，但宿主工作流列表同步失败或无法从列表确认结果时，回执为 `partial`，包含已完成的文件结果、`sync_state: failed` 和 `WORKFLOW_SYNC_FAILED`。应刷新宿主工作流列表，不应重放已完成的文件操作；列表确认变更后 `sync_state` 为 `synced`。删除前若列表尚无该文件，会先同步以建立对照；无法建立对照时，删除后即使列表中没有该文件也返回 `partial`。

上述文件操作发出后若连接中断或收到服务器 5xx，回执为 `unconfirmed`，操作可能已生效。保存或导入回执中的 `intended_file_revision` 是预期内容的摘要，不证明文件已写入；重命名回执同时给出 `source_path` 与目标 `path`。先查询原宿主的文件状态，不能据此直接重试写入或删除。

## 单节点调参

在 workflow 分类中对同一前台主图使用 canvas_id、node_id 和端口 ID。node_inspect 返回可用帧数或计数错误，不运行算法。

| 工具 | 返回 |
| --- | --- |
| `node_preview` | 单张 PNG。多帧选择零基 index 或 frame_id。仅本节点生成的输出建立首次基准，输入及转交像素只查看。 |
| `node_compare` | 固定输出与 frame_id，共用 best 的显示曲线，图 1 best、图 2 current。缺基准返回 baseline_required，同版返回 same_version，均无图片。 |
| `node_decide` | 回传 frame_id、best、current 和 choice。accept_current 采纳，keep_best 或 undecided 保留，cancel 停止尝试。finish=true 同时提供 tuned_parameters 和 command_id，按需写回并核验，单独查询未确认写入。 |

MCP 版本标识带端口前缀，例如 `result:v1`，应原样回传。跨端口判断返回 PREVIEW_STALE。恢复派发前拒绝为 rejected，发送后失联为 unconfirmed，已确认写入但核验失败为 completed、finished=false 和 verify_restore。查询原号时，已有原生任务优先于拒绝回执。目录扫描失败只为受影响端口返回 count_error。

stretch 取 none、normal、strong，默认 normal。linked 默认 true。region 为左上原点的预览像素 x、y、宽、高。图像以 image/png 内容块返回，结构化结果标明版本和实际参数。修改不自动保存或显式排队。正式任务的受管 FITS 按任务和原运行目录核对指纹，失效返回 missing。
