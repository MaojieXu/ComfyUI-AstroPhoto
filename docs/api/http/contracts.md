# HTTP 操作契约

本文负责公开 HTTP 操作的使用条件、结果、错误和副作用。素材与设备接口的字段结构从运行时 Pydantic 模型生成，选择输入、解释回执和恢复失败时按本文操作。操作语义变化时同步更新实现、消费者、测试、清单和示例。[生成的路由与字段模型](../README.md#按需生成) · [信任边界](../README.md#http-通用约定) · [模块规则](../../README.md)

以下路径均相对于 `/astrophoto/v1`。成功状态和处理器见[按需生成的路由清单](../README.md#按需生成)，鉴权、请求上限和错误封装见[通用约定](../README.md#http-通用约定)。带 `?` 的字段可省略。ID 是小写规范 UUID，另有说明的任务号或游标除外。列表通常通过响应的 `next` 继续，`null` 表示到末页。写操作遇到结果不确定时先按 ID、名称或任务号查询。只有明确接收幂等键的提交可用相同请求和键重放。

## 状态与存储

存储状态包含 `status`、`data_root`、数据库就绪信息、导入及缓存设置、工作区及容量信息。生命周期最近错误包含 `code`、`message`、`details` 和 `diagnostic_id`；数据根顶层存在声明之外的项时拒绝开库，`details` 给出 `path` 和按名称排序、最多 100 个的 `entries`。异步操作回读包含 `operation_id`、`kind`、`phase`、`workspace_id`、`receipt`、`error` 和 `cancel_requested`。导入回执记录处理总数、登记、复制、跳过、失败及分项错误。受理状态只表示任务已提交。

`GET /storage/operations` 中，导入完成但校准绑定失败的任务在 `receipt.binding_error` 中保留错误码；直传任务公开错误码，宿主路径导入保留其原有绑定回执。文件登记成功和绑定失败是同一次任务中的不同结果，不能据此重复导入文件。

| 操作 | 入参 | 结果、失败与副作用 |
| --- | --- | --- |
| `GET /status` | 无 | 返回 `extension`、`api_version`、`status`、`runtime`、`data_home`、`storage_instance_id`、`capabilities`、`compatibility` 和简要 `storage` 状态。`compatibility` 区分 `supported`、`unsupported`、`unverified`、`unavailable`；无法读取版本不等于不兼容。通知及其读取错误通过授权的存储接口查询。 |
| `GET /mcp` | 无 | 可信本机调用返回 MCP 服务状态、地址、错误、已知连接、已关联的 Agent 登记和未能关联的登记标记，以及按页面和目标区分的最近画布操作者；登记不代表持续在线。 |
| `POST /mcp/retry` | 空对象 | 可信同源前端重新尝试启动 MCP；正在启动或运行时复用现有服务。 |
| `GET /storage/lifecycle` | 无 | 轻量返回生命周期状态、步骤、最近错误、重试及待确认通知，不扫描素材库。前端按状态低频查询，页面隐藏时暂停，重新显示或用户操作时立即刷新。 |
| `POST /storage/reset` | `backup_directory?`、`backup_id?` | 可信本机浏览器发起数据重建。新操作默认使用数据根同级的 `AstroPhoto Backups`，也可指定现有本地备份父目录。可提供 UUID 以确认本次备份子目录名。202 表示受理；通过生命周期查询 `reset` 回执。复制阶段报告 `copied_bytes` 和 `total_bytes`，备份校验通过后自动重建。中断时可提交空对象继续原操作。当前格式的恢复记录会核对请求中的位置或 UUID，原备份不可访问且原文件仍完整时可改选位置。旧格式只接受空对象续办。 |
| `GET /storage` | 无 | 返回数据目录生命周期状态、步骤、最近错误、下次重试时间及未确认通知；通知读取异常单独报告 `notice_error`。开库后另返回存储能力、工作区和近期任务。远程或不受信调用得到受限状态。 |
| `POST /storage/open` | 空对象 | 可信本机前端发起或复用后台开库，受理返回 202，已就绪返回 200；后续状态通过 `GET /storage` 查询。 |
| `POST /storage/recovery/database` | `source_path` | 可信本机前端提交宿主数据库路径；受理返回 202，后台验证并复制，源文件保留。状态通过 `GET /storage` 查询。 |
| `POST /storage/notices/acknowledge` | `notice_ids` | 确认指定且已发布的通知，忽略未知或待发布 ID。重复确认安全，未指定的新通知保留。 |
| `GET /storage/operations` | 无 | `operations` 包含进行中及近期已结束任务，供进度回读。阶段为 `queued,preparing,copying,verifying,publishing,importing,paused,committed,completed,failed,cancelled` 之一；处理数量为非负整数，错误条目序号从 1 开始，错误码非空；`cancel_requested` 表示已请求取消但尚未确认，`cancellable` 表示当前任务是否支持取消，`uncertain` 表示结果可能已提交但无法确认，`created_ns` 为任务创建时间，`receipt.finished_ns` 为终态完成时间。列表返回全部进行中及已结束任务摘要，供任务面板保留到用户清除显示；摘要不因面板清除而删除。 |
| `POST /storage/init` | 空对象 | 返回 `status`、`data_root`、`created` 和 `checks`。成功时 `checks` 下的 `config`、`database`、`storage` 和 `runtime` 均为 `ready`。只核验活动实例并在确认归属后补齐空子目录。旧开发库返回 `DEV_SCHEMA_RESET_REQUIRED`。 |
| `PATCH /storage/settings` | `expected_revision`，至少一项 `workspace.default_workspace_id` 或 `cache.max_size_gb` | 返回更新后的设置和 `revision`。配置过期为 `REVISION_CONFLICT`。 |
| `PUT /storage/location-policy` | `expected_revision`，`order` 为全部位置 ID 各一次，`quotas` 为位置 ID 到字节数或 null 的映射 | `updated:true`。改变自动分配顺序与每位置限额，提交后回读状态。旧配置版本返回冲突。 |
| `POST /storage/locations` | `path`、`name`、`request_id?` | 返回工作区记录。需要可写空目录，会写入身份标记。非空或路径重合返回 `TARGET_NOT_EMPTY` 或 `STORAGE_PATH_CONFLICT`。 |
| `GET /storage/directories` | `path?`、`files=1?` | 返回 `path`、`parent`、`directories`；提供路径时返回 `files`，`files=1` 时包含普通文件，否则为空数组。条目有 `name,path`。省略路径列宿主根入口，`files` 可缺省。无效路径为 `INVALID_STORAGE_PATH`。 |
| `POST /storage/directories` | `parent`、`name` | 浏览器在本机已有目录下创建一个空文件夹并返回 `path`；名称只能是一层目录，已存在时拒绝覆盖。 |
| `GET /storage/collection-folder/{id}` | 子帧组 UUID | 返回 `path`，用于解析素材库子帧组的实际文件夹。 |
| `POST /storage/native-picker` | `kind` 为 `file,files,folder`，可选 `language` 为 `zh,en` | 返回 `status` 和单值 `path` 或数组 `paths`。状态包括 `selected,cancelled,unavailable,busy`；进程失败或响应格式无效时为 `unavailable`，明确的空选择为 `cancelled`，非交互环境使用目录浏览。内部程序异常按 500 报告。 |
| `PATCH /storage/locations/{id}` | `expected_revision`，至少一项 `name`、`enabled` 或 `default:true` | 返回位置记录。默认位置保护或版本冲突会拒绝变更。 |
| `POST /storage/locations/{id}/removal-impact` | `expected_revision` | 返回物理路径、离线状态、受影响的文件、项目、校准关联和 `impact_revision`，不删除文件或登记。 |
| `DELETE /storage/locations/{id}` | `expected_revision`、`impact_revision` | 确认影响未变更后删除位置登记和相关记录；在线时删除受管文件，离线时保留磁盘文件。最后一个位置和在途写入受保护。 |
| `POST /storage/locations/{id}/validate` | ID，无 JSON 参数 | 返回位置的验证状态。离线、身份或登记文件异常分别报告。 |
| `PATCH /storage/locations/{id}/volume` | `quota_bytes`（非负整数或 null）、`expected_revision` | 返回所在物理卷的额度和使用量，影响共享该卷的工作区。与逐位置额度分别计算。 |
| `POST /storage/cache/clear` | `scope` 为 `all,thumbnails,previews,processing,tmp` | 返回 `removed`、`removed_bytes`、`skipped`、`failed`。只清理可验证归属且未被占用的缓存。 |

前端的两个目录浏览入口共用响应解析：根入口请求必须得到 `path: null`，指定路径请求必须得到非 null 路径；文件浏览还要求指定路径的响应包含有效 `files`。

[存储规则](../../modules/storage.md) · [存储 API 测试](../../../tests/integration/test_storage_api.py) · [初始化测试](../../../tests/integration/test_storage_init.py)

## 诊断

**已实现。** 路由声明为 `instance_scope="runtime"` 的 typed action：不读取业务库、不执行 `check_instance`、不获取业务租约，因此业务库未开时仍可读取已打开的诊断库。查询与详情允许同源浏览器和通过私有别名校验的内置 MCP（`X-AstroPhoto-Agent: 1` 与匹配的 `X-AstroPhoto-Runtime-ID`，且没有浏览器来源头）；上报、通知与 ZIP 只允许本机同源浏览器。请求正文上限：搜索/详情/导出 8 KiB，上报与通知 4 KiB。诊断不可用时返回 `503 DIAGNOSTICS_UNAVAILABLE`，`error.details` 附 `stage` 和原因码。 [授权与分发](../../../.agents/features/active/feature/2026-12-09_统一SQLite日志与MCP诊断/runtime-contract.md#httpmcp-身份和诊断结果)

| 方法和路由 | 请求与结果 |
| --- | --- |
| `POST /diagnostics/search` | 可传 `since, until, scope, source, error_code, limit, cursor`；`scope` 为 `failures`（默认，主故障）或 `notifications`（实际呈现的业务通知）；缺省窗口为最近 30 分钟，最长 14 天，`limit` 为 1–50。按 `(occurred_at_ms, seq)` 倒序返回保留期内的记录：`items, next_cursor?, evidence_notes, request_id`。成功请求静默，不产生新的诊断事件。 |
| `POST /diagnostics/get` | 接收类型化 `{kind, id, node_id?, occurred_at?, cursor?}`。`kind` 为 `event_id, trace_id, prompt_id, operation_id, request_id, mcp_call_id, preview_id, siril_run_id, siril_result_id`。返回 `status`（`found, partial, no_match, unverifiable`）、事件（含 `ids` 与 `attrs`）、可选 `summary`、业务任务回执 `operation`、`evidence_notes`、`next_cursor?`、`request_id`。 |
| `POST /diagnostics/frontend-errors` | 接收 `{event_id, kind, area, request_id?, occurred_at?, http_status?}`。202 返回 `{status: accepted|duplicate, event_id, request_id}`；同一编号但来源或内容不同返回 409 `IDEMPOTENCY_CONFLICT`；限频返回 429 `DIAGNOSTICS_REPORT_RATE_LIMITED`；诊断写入不可用返回 503。`http_status` 只允许 200–299，仅用于成功响应解码故障。 |
| `POST /diagnostics/notifications` | 接收 `{event_id, generation, kind, area, operation_id?, request_id?, prompt_id?, node_id?, error_code?, stage?, reason_code?, occurred_at?}`。浏览器从 `GET /status` 或 `GET /storage/lifecycle` 获取 `notification_generation`，补报携带原代次、编号与呈现时间。原代次已替换时返回 409 `TARGET_INSTANCE_MISMATCH`。同一通知编号重试返回 `duplicate` 并只保留一条记录；同编号的关联或证据字段不一致时返回 409 `IDEMPOTENCY_CONFLICT`。限频返回 429 `DIAGNOSTICS_REPORT_RATE_LIMITED`。时间超出保留期或超前于当前时间时按服务端接收时间记录。 |
| `POST /diagnostics/export` | 接收必填 `selector`，使用其可选 `occurred_at` 确定错误时间，否则根据匹配故障事件推断；无法确定时以导出时间为准并在清单记录缺口。返回完整关联运行与任务以及错误前 10 分钟至导出时、错误后最多 5 分钟的时间上下文。ZIP 包含 `manifest.json`、`events.json`、`tasks.json` 和已保存的外部工具原始附件；事件标记 `related` 或 `time_context`。无匹配为 404，诊断不可读或导出期间保留水位变化为 503。 |
| `GET /status` | `capabilities.diagnostics` 报告 `available, reason`，业务库就绪状态独立。 |

分页游标为服务端 HMAC 签名的进程内密钥，绑定 `runtime_id`、`log_store_id`、连接代次和首屏序号上界，有效期 15 分钟；宿主重启或诊断库更换后旧游标返回 422 `INVALID_REQUEST`。具体字段、缺失证据和导出条目见[诊断模块](../../modules/diagnostics.md)。 [Feature 接口设计](../../../.agents/features/active/feature/2026-12-09_统一SQLite日志与MCP诊断/log.md#2-http前端与-mcp-接口) · [错误码登记](../../modules/diagnostics.md#首版诊断错误码)

## 设备与设备组合

设备详情的 `usage_summary` 列出引用设备的组合 ID 和名称，空列表表示没有引用。组合的单选成员用显式空值清除，多选成员用空数组清除。设备与组合的归档和恢复接受空请求体或空对象；删除先查询影响，再提交确认令牌。[设备与组合字段模型](../README.md#按需生成)

| 操作 | 结果、失败与副作用 |
| --- | --- |
| `GET /equipment` | 分页读取，默认列出活跃设备。 |
| `GET /equipment/{id}` | 返回设备详情或 `EQUIPMENT_NOT_FOUND`。 |
| `GET /equipment/{id}/presets` | 列出相机拍摄预设。 |
| `POST /equipment/{id}/presets` | 创建或返回匹配预设，`created` 表示是否新增。 |
| `GET /equipment/{id}/presets/{preset_id}/deletion-impact` | 查询删除预设的影响及确认令牌。 |
| `DELETE /equipment/{id}/presets/{preset_id}` | 携带确认令牌删除预设，不改变素材参数。 |
| `POST /equipment` | 创建设备并返回详情。同库重名返回字段校验错误。 |
| `PATCH /equipment/{id}` | 至少提交一项可修改字段，未提交字段保留，显式 `notes: null` 清空备注。 |
| `DELETE /equipment/{id}` | 提交影响令牌，解除现行关联并保留素材快照。重复删除返回不存在。 |
| `POST /equipment/{id}/archive` | 返回已归档的设备详情，名称与已有快照保留。 |
| `POST /equipment/{id}/restore` | 返回恢复后的设备详情。 |
| `GET /optical-trains` | 分页读取，可按归档与配置状态筛选。 |
| `GET /optical-trains/{id}` | 返回组合详情，已删除组合可按 ID 读取历史记录。 |
| `POST /optical-trains` | 返回新组合详情。允许不完整组合，校验成员类型及名称唯一性。 |
| `PATCH /optical-trains/{id}` | 返回更新后的组合。已归档或已删除记录分别返回 `TRAIN_ARCHIVED` 或 `TRAIN_NOT_FOUND`。 |
| `DELETE /optical-trains/{id}` | 提交影响令牌，释放名称并从新绑定选择中移除，已有素材快照保留。 |
| `POST /optical-trains/{id}/archive` | 返回归档后详情。 |
| `POST /optical-trains/{id}/restore` | 返回恢复后详情，已删除对象返回 `TRAIN_NOT_FOUND`。 |

有排序时使用返回的原始游标。字段校验错误的 `error.details.fields` 给出字段及原因。服务端以当前记录版本执行原子写入。[设备规则](../../modules/equipment.md) · [设备 HTTP 测试](../../../tests/integration/test_equipment_api.py)

排序游标无法解码、结构无效或 JSON 嵌套过深时，返回 `EQUIPMENT_VALIDATION_FAILED`，`after` 字段原因为 `invalid_cursor`。

## 导入、素材记录和文件

子帧组导入接收帧类型、校准状态和拍摄参数，其他素材类型每次导入一个文件。`kind=image_result` 默认登记图像结果，选用 `asset_type=master_frame` 时按 `master_type` 登记主帧用途。校准用途关联当前主帧记录。[分类素材实现](../../../astrophoto/assets/catalog/)

主帧 `source_collection_id` 省略或为 `null` 表示无来源；提供非 null 值时必须是规范 UUID。编辑时 `null` 清除来源，空字符串及其他无效类型不会被当作清除。

Agent 目录导入和子帧追加接受调用方提供的 `operation_id` UUID。服务端使用它登记操作及短任务号，随后才提交后台调度；同一 UUID 与相同输入对应同一作业。回包中断时可按 UUID 到原宿主查询。调度被拒时返回 `503 IMPORT_SCHEDULING_FAILED`，`error.details` 包含已登记的 `operation_id` 和 `task`；服务尽力把该错误写入任务状态，若状态写入也失败仍返回任务标识并记录日志。宿主下次启动时核对未结束的导入，核对成功的未调度任务转为 `cancelled / IMPORT_SESSION_ENDED`；核对失败报告 `RECOVERY_REQUIRED`。MCP 本地的任务来源登记失败时，可明确指定原宿主查询。

| 操作 | 使用条件、结果与副作用 |
| --- | --- |
| `POST /assets/import/preview` | 最多预检 10000 个文件，返回工作区、容量和错误，可附校准比较。传入设置版本会取得 `preview_id`，后续提交要求至少一个有效来源。 |
| `POST /assets/import` | 以幂等键提交。带设置版本时须交回预检 ID，手动指定位置与设置版本互斥。设置变更或预检过期返回冲突。成功返回操作 ID 并保留原件。 |
| `GET /assets/imports/{id}` | 返回异步操作状态和回执。 |
| `POST /assets/imports/{id}/cancel` | 返回状态及取消标记，已登记成果按回执查询。`cancel_requested` 不表示已经停止；调用方继续按操作 ID 回查终态。 |
| `POST /assets/imports/{id}/retry` | 重试符合条件的任务并返回状态。已结束但部分失败的任务使用剩余项重试。 |
| `GET /assets/{id}/path` | 返回已登记素材在宿主上的当前路径。不可访问时返回错误。 |
| `POST /library/direct-imports/preview` | 预检浏览器文件清单。先解析清单，再检查活动设置修订、文件冲突和空间。若文件大小格式错误且设置已过期，先返回 422 `INVALID_REQUEST`。清单有效但设置过期时返回 409 `REVISION_CONFLICT`。整个子帧组分配到同一工作区及目录，可附校准比较。 |
| `POST /library/direct-imports` | 通过预检 ID 和幂等键创建直传作业。每个条目指定分配的工作区，浏览器随后上传对应文件。 |
| `GET /library/direct-imports/{id}` | 返回作业及逐项状态。刷新后用此状态恢复待传项。 |
| `DELETE /library/direct-imports/{id}` | 取消作业并返回状态，已发布条目保留。 |
| `PUT /library/direct-imports/{id}/files/{entry_id}` | 发送原始字节，服务端核对长度和作业条目，处理配额、文件冲突、空闲超时及补选位置。提交回执不确定时回读作业状态。 |
| `POST /library/catalog-import` | 受理本机 Agent 的类型化导入。服务端读取当前设置、预检并返回操作 ID 和短任务号。 |
| `GET /library/catalog-import/{id}` | 本机 Agent 按操作 UUID 或 `IMP-…` 短任务号查询结果。未知或不适用任务为 `OPERATION_NOT_FOUND`。 |
| `POST /library/imports/{id}/retry-remaining` | 浏览器对可恢复的未处理或失败文件建立任务，返回操作 ID，跳过完成项。无剩余项为 `NO_RETRYABLE_FILES`。 |
| `GET /library/assets` | 按文件位置、导入组和属性查询可用性及原因。数值筛选可传有限数值，`unknown` 匹配缺失值，非法数值返回 `INVALID_REQUEST`。独立目录记录通过 `catalog_resource` 标识其分类及 ID。 |
| `GET /library/assets/{id}` | 返回文件记录及可用性，素材或位置不存在时报告 `ASSET_NOT_FOUND`。 |
| `GET /library/import-groups` | 分页返回成员数、位置分布和可用性。 |
| `POST /library/assets` | 验证正式输出后用同一 ID 建立素材登记，重复收录返回同一条记录。 |
| `PATCH /library/assets/{id}` | 更新文件属性。校准主帧保持 `role=master_frame`，分类、组级拍摄和设备属性变更使用类型化目录接口。 |
| `DELETE /library/assets/{id}` | 按统一素材删除流程返回回执，有关联时核对影响版本。 |
| `GET /library/assets/{id}/deletion-impact` | 返回删除影响，与目录 API 使用同一规则。 |

直传作业 ID 与创建它的 `preview_id` 相同；`group_id` 可为 null，`binding_error` 为 null 或包含错误码及主帧 ID 的对象。条目 ID 和序号在作业内唯一，状态为 `pending`、`copied` 或 `failed`；失败条目有错误码，其他状态的 `error` 为 null，`last_modified_ms` 可缺省。

[素材与文件规则](../../modules/assets.md) · [直传实现](../../../astrophoto/assets/direct_imports/) · [直传测试](../../../tests/integration/test_direct_import.py) · [素材测试](../../../tests/integration/test_photography_library.py)

## 素材目录、校准与项目

| 操作 | 使用条件、结果与副作用 |
| --- | --- |
| `POST /catalog/calibration-candidates` | 按拟导入组的参数只读查询校准候选。 |
| `POST /catalog/calibration-bindings/named` | 按名称预检或确认绑定，返回比较结果。 |
| `POST /catalog/calibration-bindings/batch` | 逐组预检或确认绑定或解除，返回逐项结果。 |
| `POST /equipment/resolve` | 按名称查询设备。 |
| `POST /equipment/by-name/update` | 按名称更新设备。 |
| `POST /equipment/by-name/archive` | 按名称归档或恢复设备。 |
| `GET /equipment/{id}/deletion-impact` | 查询设备删除影响和确认令牌。 |
| `POST /optical-trains/resolve` | 按名称查询设备组合。 |
| `POST /optical-trains/by-name/update` | 按名称更新组合。 |
| `POST /optical-trains/by-name/archive` | 按名称归档或恢复组合。 |
| `GET /optical-trains/{id}/deletion-impact` | 查询组合删除影响和确认令牌。 |
| `POST /library/named/subframes` | 按组名称查询子帧。 |
| `POST /library/named/append` | 按组名称追加子帧。 |
| `POST /library/named/update` | 按名称更新素材。 |
| `POST /library/named/deletion-impact` | 按名称查询素材或子帧删除影响。 |
| `POST /library/named/delete` | 按名称确认删除素材或子帧。 |
| `POST /library/resolve` | 按名称解析素材及可选组内文件。 |
| `POST /library/batch-apply-preset` | 对目标应用预设，逐项报告。 |
| `POST /library/batch-edit` | 对目标编辑选定字段，逐项报告。 |
| `POST /library/batch-deletion-impact` | 逐项查询删除影响。 |
| `POST /library/batch-delete` | 提交各项影响版本，逐项删除并报告。 |

`POST /library/resolve` 按名称解析素材及可选组内文件。`POST /library/batch-edit`、`/library/batch-deletion-impact` 和 `/library/batch-delete` 接收 1–100 个目标，逐项返回结果或业务错误；删除须携带各项影响版本。`POST /catalog/calibration-bindings/batch` 对一组子帧组预检或提交单个主帧的绑定或解除；提交使用各组预检令牌，逐项报告结果。

`POST /library/batch-apply-preset` 对目标应用指定相机预设中已知的拍摄参数，逐项报告结果。`POST /catalog/calibration-candidates` 使用拟导入组的参数查询候选，不创建素材。

目录资源、项目和节点写入支持可选 `revision`。提供时必须等于当前版本，否则返回 `REVISION_CONFLICT`。项目和节点删除提交影响令牌，并在事务中重新核对。

目录资源 `{resource}` 可取 `subframe_collection,video,image_result,calibration_master`，其中 `assets` 仅用于跨类型列表。列表支持 `q,exact_name,sort,limit,after`。素材类型、序号、版本、光学快照、拍摄字段和文件位置随资源而异。项目路径从 `/` 开始，各段是逻辑名称，项目节点使用独立 ID。项目节点删除只移除项目引用。素材删除回执包含 `removed_asset_ids,deleted_files,removed_associations,cleanup_pending`；`cleanup_pending` 表示删除已提交但标记或空目录清理失败。整组部分完成时，错误详情包含 `removed_asset_ids,remaining_asset_ids,cleanup_pending`。

`GET /catalog/assets` 的 `camera_id` 按素材绑定时的相机身份筛选；`camera` 先按当前设备名称解析相机，再按该身份匹配历史快照。相机改名不改变素材绑定身份，旧名称不再单独匹配。

目录与项目列表的 `sort` 可省略，提供时只接受 `name_asc`、`name_desc`、`created_desc` 或 `updated_desc`；其他值返回 `INVALID_REQUEST`。
分类资源的创建与更新时间由领域记录提供；日期记录缺失或损坏时返回 `RECOVERY_REQUIRED`，不会以空时间参与排序。
项目树 `view=descendants` 按层级内名称升序遍历，`sort` 只能省略或为 `name_asc`；其他排序返回 `INVALID_REQUEST`。
项目树 `view=children` 的条目没有创建或更新时间，只支持省略排序、`name_asc` 或 `name_desc`。

受管文件删除后若目录事务失败，错误详情包含已删除文件的素材 ID 和 `catalog_state: unconfirmed`；已知领域错误保留原错误码，数据库错误返回 `RECOVERY_REQUIRED`，未预期异常返回 `500 INTERNAL_STORAGE_ERROR`。调用方应重新查询目录及恢复状态，不能假定整次删除没有发生。

| 操作 | 使用条件、结果与副作用 |
| --- | --- |
| `GET /catalog/{resource}` | 分页查询，返回条目类型及主帧用途。主帧候选可用 `collection` 指定子帧组取得参数比较。非法数值筛选返回 `INVALID_REQUEST`。 |
| `GET /catalog/{resource}/{id}` | 返回类型化详情。`summary=1` 选择摘要，`bindings=1` 请求校准绑定。未知类型或记录报告请求错误或 404。 |
| `PATCH /catalog/{resource}/{id}` | 按类型更新资源，受管改名同步目录。非法设备引用、同名、非法来源或用途变更会失败。 |
| `DELETE /catalog/{resource}/{id}` | 统一删除视频、图像结果或校准主帧。 |
| `POST /catalog/source-folder` | 省略 `limit` 返回排序后的相对文件名，提供时返回分页结果。只扫描授权路径。目录读取失败或扫描期间消失分别返回 `SOURCE_UNREADABLE` 或 `SOURCE_NOT_FOUND`。 |
| `GET /catalog/subframe_collection/{id}/files` | 按组内顺序分页返回成员，`view=assets` 选择文件记录视图。 |
| `GET /catalog/subframe_collection/{id}/files/{file_id}` | 返回匹配组的单帧详情。成员属于其他组时返回 404。 |
| `POST /catalog/subframe_collection/{id}/files` | 受理追加并返回操作 ID 和短任务号。重复源跳过或报冲突，同名目标受保护。 |
| `DELETE /catalog/subframe_collection/{id}/files/{file_id}` | 删除指定成员及其受管文件，保留组、其他成员和外部原件。 |
| `DELETE /catalog/subframe_collection/{id}` | 删除组及成员。部分失败时保留未完成成员和组。 |
| `GET /catalog/subframe_collection/{id}/bindings` | 列出已绑定校准主帧。 |
| `POST /catalog/subframe_collection/{id}/bindings` | `preview=true` 只读比较，提交时创建绑定。差异和未知值随结果呈现。 |
| `DELETE /catalog/subframe_collection/{id}/bindings/{master_id}` | 解除指定绑定，已解除可重复调用。 |
| `GET /catalog/{resource}/{id}/deletion-impact` | 返回项目、校准、来源、文件状态和影响摘要。有关联时须在删除请求中提交已确认的 `impact_revision`。缺少确认返回 `DELETION_CONFIRMATION_REQUIRED`，过期返回 `REVISION_CONFLICT`。 |
| `GET /catalog/subframe_collection/{id}/files/{file_id}/deletion-impact` | 返回单帧删除影响和版本，确认要求与整素材相同。 |
| `GET /catalog/projects` | 分页列项目，提供 `name` 时按名称定位并使用项目详情视图。 |
| `POST /catalog/projects` | 创建项目并返回项目记录，重名冲突。 |
| `GET /catalog/projects/{id}` | 按逻辑路径与 `view` 返回项目摘要、单节点、所引用资源、子项、后代或删除影响。未知路径返回 404。 |
| `PATCH /catalog/projects/{id}` | 返回更新后的项目，名称冲突时保留原记录。 |
| `DELETE /catalog/projects/{id}` | 删除逻辑项目和引用，回报受影响的文件夹和引用数量。 |
| `POST /catalog/projects/{id}/folders` | 按 1–1000 个路径批量创建逻辑文件夹，任一冲突使事务回滚。 |
| `POST /catalog/projects/{id}/nodes` | 创建项目文件夹或素材引用。引用要求现有资源，父节点必须属于当前项目。 |
| `POST /catalog/projects/{id}/references` | 在同一父路径下创建 1–100 个逻辑引用，无效引用或冲突使整批回滚。 |
| `PATCH /catalog/projects/{id}/nodes/{node_id}` | 改名或移动节点，自引用或循环返回 `INVALID_LIBRARY_REFERENCE`。 |
| `DELETE /catalog/projects/{id}/nodes/{node_id}` | 删除节点并返回受影响的后代数量。删除文件夹会移除其子树。 |

[分类目录实现](../../../astrophoto/assets/catalog/) · [项目实现](../../../astrophoto/assets/projects/) · [项目调用链测试](../../../tests/integration/test_library_mcp.py)
## 在线画布

以下路由使用 `/astrophoto/v1` 前缀，仅支持单用户回环直连。页面 WebSocket 需要同源 Origin，Agent HTTP 使用 `X-AstroPhoto-Agent: 1`，自动发现模式携带已绑定的宿主实例标识。

| 操作 | 契约 |
| --- | --- |
| `GET /canvas/socket` | 前端注册 WebSocket，服务端分配 `session_id`。命令和回执在同一连接上收发。 |
| `GET /canvas/sessions` | 返回在线页面 ID，由 MCP 分别读取活动工作流摘要。 |
| `POST /canvas/commands` | 接收 `session_id,command_id,payload`。支持查找、编辑、工作流文件和提交、子图切换以及节点输入检查。响应包含 `completed,rejected,partial,unconfirmed` 之一。 |
| `GET /canvas/commands/{id}` | 读取当前宿主进程内的命令回执。同一 ID 携带不同目标或请求会被拒绝。 |
| `POST /canvas/node/{action}` | `compare`。接收画布目标、节点 ID 和宿主生成的输入引用，比较原图和节点当前结果。比较响应包含 PNG 内容、区域和显示信息；输入侧使用与节点预览相同的显示模式（`normal`），统计取自源图全分辨率抽样，因此与控件预览先缩小后统计可能有轻微差异；结果侧为处理方已拉伸的输出。 |
| `POST /canvas/workflows` | 同源页面提交 `path,content`，在宿主工作流库内原子创建完整文件。路径已存在时返回 `WORKFLOW_EXISTS`；请求 JSON 或文本编码无效返回 `INVALID_CANVAS_REQUEST`，文件发布过程的意外异常记录诊断并返回 500 `INTERNAL_STORAGE_ERROR`。 |
| `GET /canvas/outputs/{id}` | 本机 Agent 查询已登记正式产物的本地路径、文件名和大小。不存在或不可访问时返回错误。 |
| `GET /workflow/status` | 根据任务 ID 或画布请求 ID 查询宿主队列状态；无法确认时保留未知状态。 |
| `POST /workflow/jobs/{id}/cancel` | 仅取消指定任务；根据宿主回执报告结果。 |
| `GET /workflow/artifacts/{id}` | 按任务及产物引用查询实际可用的输出，校验其所属宿主与文件位置。 |

页面在画布 WebSocket 上发送 `{"cache_snapshot":{"revision":整数,"tabs":{标签实例 UUID: [节点执行 ID]}}}`。节点列表为 `null` 时保留该标签已知的节点。服务端用 `cache_result` 返回当前请求的修订号和 `error`，成功时 `error` 为 `null`。超限或无法解析的快照返回仅含错误码的 `cache_result`。标签快照与缓存归属由连接确定，连接结束后服务端清理该连接拥有的缓存。

## Siril 与科学预览

| 方法和路由 | 请求、结果与副作用 |
| --- | --- |
| `GET /node-components/widgets` | 列出已注册节点的公共控件声明。`input`、`output` 和 `both` 模式绑定图像端口及可选的框选、点选控件，`files` 模式声明文件预览来源、关联端口、缓存，以及详情窗口声明的分析项与参数项（`inspector`，未声明时为 `null`）。运行节点使用宿主自身的执行入口。查询无需打开素材库。 |
| `POST /node-components/fits-preview` | 素材库就绪后读取 FITS，接收 `image_path` 及可选的 `display_factor`、`display_linked`、`display_stretch_mode` 和 `cache_node`。倍率为 1、2、4、8、16，拉伸模式为 `none`、`normal`、`strong`。省略模式时沿用 `display_auto_stretch`，默认开启。成功时返回 `image/png` 正文，尺寸、通道数与位深位于 `X-Preview-Width`、`X-Preview-Height`、`X-Preview-Channels`、`X-Preview-Bitpix` 响应头。指定缓存节点时复用线性 FITS 并返回缓存图尺寸；直接预览返回原图尺寸，未指定倍率时按默认最长边缩放。 |
| `GET /previews/settings`、`PUT /previews/settings` | 读取或保存默认倍率 `default_factor`。档位为 1、2、4、8、16。 |

以下路径相对于 `/astrophoto/v1`。信任边界和错误封装见[通用约定](../README.md#http-通用约定)，处理结果及资源生命周期见[Siril 领域](../../modules/siril.md)。

| 方法和路由 | 请求、结果与副作用 |
|---|---|
| `GET /software/siril` | 返回服务器 OS、目标版本与状态；生效时包含路径、实际版本和验证时间。 |
| `POST /software/siril/discover` | 返回候选路径、来源、实际探测版本及验证状态，不自动写配置。 |
| `PUT /software/siril` | 接收 `path` 绝对 CLI 路径。能力探测通过后，同一次配置更新保存路径并启用 Siril。 |
| `DELETE /software/siril` | 清除当前保存配置。 |
| `PUT /software/siril/enabled` | 接收 `enabled` 并更新软件启用状态，软件服务负责校验可用性。 |
| `GET /software/siril/commands` | 返回命令目录；实际本机能力取决于已安装软件。 |
| `POST /siril/crop-preview` | 读取 FITS 裁剪预览。传入 `kind`（`file` 或 `folder`）和 `source`（输入路径，单张也接受素材标识）。文件夹可传 `frame`，按成员文件名选择参考帧，省略时使用第一帧。返回原图 `width`、`height`、`cfa_period`、当前 `frame`、实际文件 `path`、候选 `frames` 及 Base64 `png`。 |
| `POST /siril/result-preview` | 提供 `owner` 和结果文件绝对 `image_path`，异步生成仅供显示的自动拉伸预览，返回 HTTP 202 与作业标识；通过现有预览作业接口查询、读取或取消。不会发布或覆盖正式节点结果。 |
| `GET /siril/spcc-references` | 读取已配置的 Siril 光谱数据库，返回传感器、滤镜及白参考分类列表；不可读取时返回错误，不改变用户的 Siril 配置。 |
| `POST /siril/single-image-preview/{kind}` | 提供节点结果作用域 `owner`、`image_path` 和对应节点参数；线性匹配、引导滤波、图像算术及反卷积可按模式提供 `reference_path`。支持的处理种类由 Siril 路由定义。`asinh` 在原分辨率处理，接受 `display_factor`（1、2、4、8，默认 2）与 `display_linked`（布尔值，默认 true），处理前后使用源图的共同统计显示参数；若提供 `input_factor`，只允许 1。其他种类可提供 `input_factor`，显示方式沿用原有行为。异步生成处理前后 PNG，仅更新节点作用域中的 `previews/`；输入或参考文件版本变化后作业失效。使用预览作业接口查询、读取与取消。 |
| `GET /fits/assets` | 可选 `after` 游标，分页列出已登记 FITS 名称和资产 ID；像素有效性在读取时检查。 |
| `GET /previews/settings` | 返回画布预览尺寸与范围及设置修订号。 |
| `PUT /previews/settings` | 接收 `expected_revision` 和 `canvas`，校验并保存画布预览尺寸。 |
| `POST /previews/siril/{command_id}` | 必须提供 `owner`、`parameters` 及 `asset_id` 或 `image_path` 恰好一个，其他支持预览的命令可传 `formal_id`。AutoStretch 在原分辨率处理，接受 `display_factor`（1、2、4、8，默认 2）与 `display_linked`（布尔值，默认 true），前后 PNG 使用源图的共同统计显示参数；若提供 `input_factor`，只允许 1。其他命令的 `input_factor` 可为 1、2、4、8，默认 2。AutoStretch 每个 owner 只保留当前结果。返回 HTTP 202 与作业标识。未知或不支持预览的命令返回 `PREVIEW_NOT_FOUND`，输入无效返回 `INVALID_REQUEST`。 |
| `GET /previews/jobs/{id}` | 返回作业状态、图像、尺寸、输入 revision、参数和错误。就绪结果返回实际 `input_factor` 及显示尺寸；上述两个试点还返回 `display_factor` 和 `display_linked`。`?wait=1&display=1` 可等到显示图就绪，内存路径通过 `display_ready` 提示 PNG 可读。只有可供正式执行的 FITS 发布后才提供 `image_path`。最终响应若含 `replace_display`，应重新获取结果 PNG。 |
| `DELETE /node-results/{owner}` | 撤销节点结果作用域，停止对应 AutoStretch 预览并清理当前结果；正在准备的结果不能再发布。 |
| `POST /previews/jobs/{id}/cancel` | 请求取消候选；不能仅据请求发出认定任务已停止。 |
| `GET /previews/jobs/{id}/validate` | 重新检查缓存、素材 revision 和依赖。 |
| `GET /previews/jobs/{id}/{side}` | `side` 为 `before` 或 `after`，返回所属 PNG；其他值返回 `PREVIEW_NOT_FOUND`。 |
