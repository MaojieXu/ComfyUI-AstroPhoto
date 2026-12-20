# Phase 2 · HTTP 路由与权限

[计划](plan.md) · [字段和样例](contracts.md) · [服务](service.md) · [工具](mcp.md) · [验收](acceptance.md)

> 下表保留目标契约和样例。Q23 仅保留[资料衔接](contracts.md#摄影资料的输入边界)，不向请求体添加原始 Header 或候选对象。

[正式注册](../../../../../../src/astrophoto_new/api/registry.py)覆盖 H01～H05、H07～H14，共 13/14。H06 为旧预案，不纳入 Phase 3。另有[媒体协议](#媒体请求)的预检、上传、任务和导出路由。注册、状态投影与真实验收分别核对。

## 入口

在 api/routes/ 声明，api/registry.py 的 build_routes 显式组合。下表为扩展内相对路径。正式宿主使用 /api/astrophoto/v1，前端通过公共 Client 与 fetchApi 添加前缀。素材自身路径使用本阶段规定的标识，设备及组合引用按 Phase 1 使用正整数，嵌套路径另校验父子关系。固定路径优先于参数路径。不得把协议名或版本交给业务服务。

- 所有本页路由均用 AccessPolicy.LIBRARY、BrowserTarget.STORAGE、Scope.STORAGE，包括默认运行时作用域的 NativeRoute 也要显式设置。要求可信本机、同源浏览器 Sec-Fetch-Site: same-origin、X-AstroPhoto-Local: 1、X-AstroPhoto-Runtime-ID、X-AstroPhoto-Instance-ID。浏览器自动携带来源信息，不伪造受限头，不带 Agent 标记。先授权再检查身份，实际借库时复核。MCP 不使用这些请求头。
- 查询值来自 QueryModel，未知或重复键拒绝。无正文 GET，其他请求按表要求 JSON 对象或上传流。复用公共 InputModel、OutputModel、IdPath、JSON 解码及字段白名单。JSON 成功在业务对象顶层追加 request_id，响应 X-Request-ID 一致，no-store。声明的必返 null、[] 与 {} 应显式构造，避免 exclude_unset 省略。
- 保留公共 64 KiB 默认 JSON 限额。大清单只给清单相关路由独立预算，先按 4 MiB、单计划 10000 项设计。文件正文不走 JSON。限额在 core/config/ 管理，超出明确拒绝，不自动拆序列。响应清单分页，不把单页冒作整组。

### 工作台接入表

开发时浏览器最终请求示例为 `GET http://127.0.0.1:8188/api/astrophoto/v1/assets?media_type=image&limit=1`。下表和各页面只写相对业务路径。先由公共 GET /status 取 runtime_id、storage.instance_id 与 capabilities，不能将 8765 当成浏览器 API。MCP 停止不关闭正常素材查询。

| 注册组 | 路径范围 | 何时公开 |
|---|---|---|
| assets | GET 列表、详情、files | 2.1 正式查询服务与存储就绪 |
| asset_import | media/capabilities、asset-uploads、asset-imports 及子路径 | 2.2 单图可交付后，按实际支持的来源和格式扩展 |
| asset_append、asset_library_copy | 设计复用 asset-imports 预检、提交及回读 | 当前注册组缺少这两个键。工作台按键限制入口，待统一状态投影与调用条件 |
| asset_export | asset-export-destinations、exports、asset-exports 及子路径 | 2.2，整组与格式随业务开放 |
| tasks | storage/operations 列表、详情、lookup | 首个可受理操作前，保证丢回执可核账 |
| asset_frame_exclusion | PATCH 文件 | 2.3，仅序列 |
| asset_edit | PATCH 单份素材资料 | 2.4 |
| asset_relations | references、provenance | 2.6，仅已接入关系 |
| asset_delete、asset_repair | 影响与删除归前者，repairs 归后者 | 2.6，各自独立 |
| asset_open_folder、asset_frame_delete | 打开所在目录、单帧影响与删除 | 分别随 2.2、2.6 开放 |

路由是否安装与存储是否打开分开判断。未登记的组省略，已安装但当前不可用时保留组并给 reason_code。按批安装时先保证固定段优先，如 preview、lookup 不被 {id} 捕获。路径中的 {id} 按资源解释，上传为 UUID，预检为不透明计划引用，素材、文件和持久操作用正整数。嵌套路径必须验证所属关系。

~~~http
GET /api/astrophoto/v1/assets/12/files?expected_version=1&limit=2 HTTP/1.1
Host: 127.0.0.1:8188
X-AstroPhoto-Local: 1
X-AstroPhoto-Runtime-ID: <本次运行身份>
X-AstroPhoto-Instance-ID: <当前数据库身份>
Sec-Fetch-Site: same-origin
~~~

此例为浏览器实际传输形状，尖括号取实际值。请求前后均核对目标。上传、释放、取消与核账同样适用。除 204 外，客户端先判断 HTTP 状态和公共错误体，再按[模型](contracts.md)解析实际消费的字段。写请求遭断连、超时或成功体不可解析时均先核账。

## 素材

校准参数沿用[共享查询模型](contracts.md#查询模型)。例如 `GET /assets?frame_type=dark&role=master&exposure_s=0.05&gain=0&temperature_c=-10&bin=2&sort=gain`。统计复用同一筛选条件，去掉排序、方向和分页，增加 `group_by=frame_type_role`。

表中模型见 [contracts](contracts.md)。花括号为路径参数；不再在请求体重复目标。未指定的查询或正文不接受额外业务参数。

| 方法与路径 | 输入 | 成功 |
|---|---|---|
| GET /assets | AssetQuery，支持相机、主镜、组合 ID 单选与实际滤镜 ID 多选 | 200 AssetPage，默认 50 条完整摘要 |
| GET /assets/{id} | 无 | 200 AssetDetail |
| GET /assets/{id}/files | expected_version 必填、after?、limit?、start_position? | 200 FilePage，全组含已排除帧 |
| PATCH /assets/{id}/files/{file_id} | expected_version、excluded | 200 FrameChange |
| PATCH /assets/{id} | expected_version、平铺的非空 Changes、必要的 equipment_basis、historical 与 confirmation | 200 AssetDetail |
| POST /assets/{id}/classification-impact | 旧预案，不纳入 Phase 3。expected_version、拟变更的 frame_type、role 或 is_calibrated | 200，保留项、失效项、阻止项与确认依据。实际写入仍走单份 PATCH，见[分类确认](contracts.md#分类确认与资料差量) |
| GET /assets/{id}/references | relation?、after?、limit? | 200 ReferencePage |
| GET /assets/{id}/provenance | after?、limit? | 200 SourcePage |
| POST /assets/{id}/open-folder | {}，仅本机显式操作 | 200 OpenFolderResult |
| GET /assets/{id}/files/{file_id}/deletion-impact | 无 | 200 FrameImpact，最后一帧转整份确认 |
| DELETE /assets/{id}/files/{file_id} | expected_version、confirmation、idempotency_key | 200 FrameDeleteReceipt |
| GET /assets/{id}/deletion-impact | 无 | 200 Impact，阻止时仍返回影响 |
| DELETE /assets/{id} | expected_version、confirmation、idempotency_key | 200 DeleteReceipt，业务删除和清理分别报告 |
| POST /assets/{id}/files/{file_id}/repairs | expected_version、source（一个已授权路径）、idempotency_key、可选 confirmation | 200 RepairPreview；携同键及确认凭据提交后 202 AcceptedOperation |

## 媒体请求

[导入与任务](../../../../../../src/astrophoto_new/api/routes/media.py)和[导出与管理](../../../../../../src/astrophoto_new/api/routes/media_management.py)复用同一素材库。导入及追加直接读取 `GET /asset-imports/{id}`，导出读取 `GET /asset-exports/{id}`。状态和可用操作取自同一回执，其他种类仍读通用详情。

重选向 POST /asset-imports/preview 传入新来源及 `"retry_for":{"operation_id":7,"unit_index":2}`。预检仅覆盖一个未完成单元。核对顺序和文件数，用户确认后对原操作 POST /asset-imports/7/retry，正文为 `{"unit_indices":[2],"preview_id":"返回的计划编号","idempotency_key":"retry-7-2"}`。不能当作新建计划提交。

### 批量释放上传

单文件上传保留 `PUT /asset-uploads/{id}`。取消草稿先撤销预检，再向 `POST /asset-uploads/release` 提交 `{"upload_ids":["123e4567-e89b-42d3-a456-426614174000"]}`。该入口替代逐文件释放。工作台每批最多 1000 个，服务端按清单上限和正文预算验证。未创建计划的失败上传也可释放。
同批先检查调用范围，跨调用者拒绝。已释放或仍受保护的文件跳过，其余释放，成功返回 204。中途失败可重送未确认批次，不恢复已撤销计划。

### 列表与资料

列表请求示例为 `GET /assets?q=NGC7000&media_type=sequence,image&filter_id=2,3&sort=captured&direction=desc&limit=50`。下一页加 after，其他条件不变。筛选及曝光返回见 [AssetQuery](contracts.md#查询模型)。资料修改只接受 PATCH /assets/{id}，不增加多目标写入路由。
- 已有处理结果通过受信任生产者内部交接，普通外部成品仍走导入。首期不开放客户端伪造 workflow 来源、指定正式路径或读取源文件 Header 的公共路由。

## 错误与回读

复用现行错误体。下表的 `ASSET_*` 及其原因是目标投影，当前[错误目录](../../../../../../src/astrophoto_new/core/error_catalog.py)尚未声明这些码。客户端按实际公开错误处理，不得依赖拟定码才能恢复。统一登记错误分类、HTTP 状态、安全详情、MCP 投影及前端翻译。只允许公开字段名、原因枚举、有限索引与真实回读标识。HTTP 与 MCP 不回显输入值、路径、凭据、数据库异常或解码器原文。

| HTTP | code | 业务处理 |
|---|---|---|
| 403 | UNAUTHORIZED_LIBRARY_OPERATION | 本机、来源、目标访问或授权不符，禁止先泄漏资源是否存在 |
| 422 | INVALID_REQUEST | 缺身份、空正文、未知字段、重复查询键或类型错误。超出传输预算按公共请求层拒绝 |
| 422 | ASSET_VALIDATION_FAILED | fields 允许 required、invalid_value、duplicate、invalid_cursor、wrong_role、filter_not_member、missing_equipment、invalid_selection；按字段更正 |
| 404 | RESOURCE_NOT_FOUND | 主目标或其下文件不存在、种类不匹配。受管文件缺失仍有记录，不能直接报告记录不存在 |
| 409 | TARGET_INSTANCE_MISMATCH | 空、重复、旧身份。撤销目标，先重读状态 |
| 409 | REVISION_CONFLICT | 重读原库最新版本并保留草稿 |
| 409 | ASSET_CONFLICT | 见下表，均为已确定拒绝，不能假报成功 |
| 409 | WRITE_UNCONFIRMED | 保留提交快照；优先按 operation_id、resource_id 或本次键核账，不重放 |
| 410 | ASSET_PLAN_EXPIRED | 已知失效的临时凭据或清单，重选或重做预检 |
| 423、503、507 | DATABASE_BUSY、STORAGE_NOT_OPEN 等、INSUFFICIENT_DISK_SPACE | 释放读取或核实状态与容量，只重新发起必要读取 |
| 500 | INTERNAL_ERROR | 展示安全阶段和请求号，已发送的写入不能凭此自动重做 |

| ASSET_CONFLICT 的 details.reason | 恢复 |
|---|---|
| source_changed、plan_not_ready、plan_consumed | 校准清单，已有受理先查询 |
| equipment_changed、inactive_equipment、history_required | 更新候选，历史补录由用户明示 |
| 文件缺失或变化 | 只允许为确认缺失的成员选择兼容候选。现有文件变化不能覆盖 |
| in_use、protected、impact_changed、confirmation_invalid | 查看占用或重新预检确认，不能跳过保护 |
| destination_changed、destination_exists | 核实导出范围，禁止覆盖 |
| key_reused、not_retryable、invalid_state | 查原操作，不自动创建替代任务 |

410 要在公共 HTTP 映射中显式登记。前端 knownRejection 仅把已知 ASSET_CONFLICT 纳入 409 确定拒绝。结果不明仍沿用公共保护。已受理后的处理失败写入任务 FailedItem；查询该操作依旧 200。示例：

~~~json
{"error":{"code":"ASSET_VALIDATION_FAILED","message":"The selected filter is not a member of this setup.","details":{"fields":{"filter_id":"filter_not_member"}}},"request_id":"r1"}
~~~
~~~json
{"error":{"code":"WRITE_UNCONFIRMED","message":"The write committed but the receipt is unavailable. Verify the record. Do not replay the write.","details":{"operation_id":17},"stage":"serialize_response","reason_code":"receipt_invalid"},"request_id":"r2"}
~~~

## 逐路由交接

H01～H05、H07～H08 在 api/routes/assets.py，H09～H14 在 api/routes/media_management.py。均复用 JsonRoute 和 require_services(ctx)。GET 的 body_limit=0；写入声明 body_required 和严格输入模型，空对象仅限打开目录。IdPath 与 AssetFilePath 的 id 分别映射为 asset_id，file_id 是文件身份。所有路由先应用上文公共拒绝矩阵；以下列操作特有的失败，错误体沿用公共 request_id。编号与后文样例相同。

| 编号 | 路由 → 模型 → 服务方法 | 失败及恢复 |
|---|---|---|
| H01 | GET /assets → AssetQuery → list | 422 无效条件、设备或游标。保留筛选并提示；仅游标失效时从第一页开始 |
| H02 | GET /assets/{id} → IdPath → get | 404 移除失效详情；详情可为 unchecked，缺失情况按 H03 当前文件页核对 |
| H03 | GET files → FileQuery → files | 409 重读父版本；422 禁止同时传 after 和 start_position |
| H04 | PATCH 素材 → AssetPatch → update | 409 保留草稿、重查版本或影响；422 定位具体字段。缺文件改名能力时拒绝 name 变化 |
| H05 | PATCH 帧 → FramePatch → set_frame_excluded | 404 错父，409 父版本冲突，422 非序列 |
| H06 | POST classification-impact → ClassificationInput → classification_impact | 随校准选择能力按需注册，独立能力 asset_classification_impact。200 可含阻止项，409 需重新预检 |
| H07 | GET references → RelationQuery → references | 422 关系未开放；查询失败不能显示零 |
| H08 | GET provenance → SourceQuery → provenance | 404 结果不存在；历史来源失效仍返回 200 |
| H09 | POST open-folder → Empty → open_folder | 409 目录不可核实，不能据此新建目录 |
| H10、H12 | GET 单帧或整份影响 → 对应路径模型 → frame_deletion_impact 或 deletion_impact | 404 目标错误。200 阻止时无 confirmation。依赖不可用不放行 |
| H11、H13 | DELETE 对应目标 → DeleteInput → delete_frame 或 delete | 200 也可能仅受理，deleted=false 时用原操作号查询；409 已变化、占用或确认过期。未确认写入按原动作核账 |
| H14 | POST repairs → RepairInput → repair_file | 200 展示候选检查，202 追踪任务；目标或候选变化需重新检查 |

目标契约允许查询已停用档案；档案不存在时拟返回 422 ASSET_VALIDATION_FAILED，details.fields 对应字段为 missing_equipment。有效设备无命中为 200 空页。状态列表以单键逗号分隔，字符串 null、重复参数和未知枚举均拒绝。Phase 2 未增加统计或路径解析路由。Phase 3 Q12 已接入[统计查询](../03_AssetOrganization/design.md#共享查询)。

## 请求与响应示例

下列均为设计样例，使用上文公共请求头及相对路径。每条写入从版本 3 独立开始，影响与对应提交为一对；修复另假设文件已缺失。每组第一行为请求（有正文时放在下一行），空行后为返回体。均为 200，H14 确认后为 202。实际确认凭据、游标和请求号来自当次响应，不复用示例值。

H01

~~~text
GET /assets?media_type=sequence&calibration_state=uncalibrated,undeclared&q=NGC7000&limit=1

{"items":[{"id":12,"name":"Ha 第一晚","media_type":"sequence","role":"capture","is_calibrated":false,"frame_type":"light","origin":"imported","row_version":3,"file_count":2,"excluded_count":0,"created_at_utc":"2026-12-18T01:00:00.000000Z","updated_at_utc":"2026-12-18T01:00:00.000000Z","target":"NGC7000","captured_at":null,"filter_id":null,"camera_name":null,"filter_name":null,"exposure_s":300,"total_exposure_s":600,"unexcluded_exposure_s":600,"match":null}],"total":1,"next_cursor":null,"request_id":"a2000000-0000-4000-8000-000000000001"}
~~~

H02

~~~text
GET /assets/12

{"id":12,"name":"Ha 第一晚","media_type":"sequence","role":"capture","is_calibrated":false,"frame_type":"light","origin":"imported","row_version":3,"file_count":2,"excluded_count":0,"created_at_utc":"2026-12-18T01:00:00.000000Z","updated_at_utc":"2026-12-18T01:00:00.000000Z","target":"NGC7000","captured_at":null,"filter_id":null,"camera_name":null,"filter_name":null,"exposure_s":300,"total_exposure_s":600,"unexcluded_exposure_s":600,"match":null,"notes":null,"camera_id":null,"primary_optics_id":null,"equipment_setup_id":null,"capture_fields":{"target":"NGC7000","exposure_s":300},"equipment_snapshot":null,"read_state":"unchecked","size_bytes":16000000,"request_id":"a2000000-0000-4000-8000-000000000002"}
~~~

H03

~~~text
GET /assets/12/files?expected_version=3&limit=1

{"asset_id":12,"row_version":3,"total":2,"excluded_count":0,"items":[{"file_id":6,"position":0,"name":"001.fit","stored_filename":"001.fit","file_format":"fits","size_bytes":8000000,"read_state":"unchecked","media_properties":{"width":1920,"height":1080,"channels":1,"bit_depth":16,"pixel_representation":"mono","sample_type":"uint16"},"conversion":{"source_format":"fits","conversion_method":"copy"},"excluded":false}],"next_cursor":"opaque-page","request_id":"a2000000-0000-4000-8000-000000000003"}
~~~

H04

~~~text
PATCH /assets/12
{"expected_version":3,"notes":"第一晚"}

{"id":12,"name":"Ha 第一晚","media_type":"sequence","role":"capture","is_calibrated":false,"frame_type":"light","origin":"imported","row_version":4,"file_count":2,"excluded_count":0,"created_at_utc":"2026-12-18T01:00:00.000000Z","updated_at_utc":"2026-12-18T01:03:00.000000Z","target":"NGC7000","captured_at":null,"filter_id":null,"camera_name":null,"filter_name":null,"exposure_s":300,"total_exposure_s":600,"unexcluded_exposure_s":600,"match":null,"notes":"第一晚","camera_id":null,"primary_optics_id":null,"equipment_setup_id":null,"capture_fields":{"target":"NGC7000","exposure_s":300},"equipment_snapshot":null,"read_state":"unchecked","size_bytes":16000000,"request_id":"a2000000-0000-4000-8000-000000000004"}
~~~

H05

~~~text
PATCH /assets/12/files/6
{"expected_version":3,"excluded":true}

{"asset_id":12,"file_id":6,"row_version":4,"excluded":true,"excluded_count":1,"request_id":"a2000000-0000-4000-8000-000000000005"}
~~~

H06

~~~text
POST /assets/12/classification-impact
{"expected_version":3,"is_calibrated":true}

{"asset_id":12,"row_version":3,"kept":[],"removed":[{"purpose":"dark","master_asset_id":101,"row_version":1}],"blockers":[],"confirmation":"impact-token","request_id":"a2000000-0000-4000-8000-000000000006"}
~~~

H07

~~~text
GET /assets/12/references

{"asset_id":12,"row_version":3,"counts":{"derived_result":0},"items":[],"total":0,"next_cursor":null,"request_id":"a2000000-0000-4000-8000-000000000007"}
~~~

H08

~~~text
GET /assets/12/provenance

{"asset_id":12,"items":[],"total":0,"next_cursor":null,"request_id":"a2000000-0000-4000-8000-000000000008"}
~~~

H09

~~~text
POST /assets/12/open-folder
{}

{"asset_id":12,"opened":true,"request_id":"a2000000-0000-4000-8000-000000000009"}
~~~

H10

~~~text
GET /assets/12/files/6/deletion-impact

{"asset_id":12,"file_id":6,"row_version":3,"remaining_count":1,"requires_asset_delete":false,"missing":false,"allowed":true,"blockers":[],"confirmation":"frame-token","request_id":"a2000000-0000-4000-8000-000000000010"}
~~~

H11

~~~text
DELETE /assets/12/files/6
{"expected_version":3,"confirmation":"frame-token","idempotency_key":"remove-6"}

{"operation_id":18,"asset_id":12,"file_id":6,"row_version":4,"file_count":1,"excluded_count":0,"cleanup_pending":false,"released_bytes":8000000,"request_id":"a2000000-0000-4000-8000-000000000011"}
~~~

H12

~~~text
GET /assets/12/deletion-impact

{"asset_id":12,"row_version":3,"allowed":true,"managed_file_count":2,"estimated_bytes":16000000,"blockers":[],"affected_results":[],"references":[],"missing_file_ids":[],"confirmation":"asset-token","request_id":"a2000000-0000-4000-8000-000000000012"}
~~~

H13

~~~text
DELETE /assets/12
{"expected_version":3,"confirmation":"asset-token","idempotency_key":"remove-12"}

{"operation_id":19,"id":12,"deleted":true,"managed_file_count":2,"cleanup_pending":false,"released_bytes":16000000,"request_id":"a2000000-0000-4000-8000-000000000013"}
~~~

H14

~~~text
POST /assets/12/files/6/repairs
{"expected_version":3,"source":{"kind":"host_paths","paths":["D:/Backup/001.fit"]},"idempotency_key":"repair-6"}

{"asset_id":12,"file_id":6,"expected_version":3,"filename":"001.fit","width":1920,"height":1080,"channels":1,"bit_depth":16,"sample_type":"uint16","confirmation":"returned-token","request_id":"a2000000-0000-4000-8000-000000000013"}

POST /assets/12/files/6/repairs
{"expected_version":3,"source":{"kind":"host_paths","paths":["D:/Backup/001.fit"]},"idempotency_key":"repair-6","confirmation":"returned-token"}

{"operation_id":20,"kind":"repair","status":"queued","request_id":"a2000000-0000-4000-8000-000000000014"}
~~~

H06 经确认后 PATCH /assets/12 的正文为 `{"expected_version":3,"is_calibrated":true,"confirmation":"impact-token"}`，回执按 H04 的 AssetDetail 结构返回新状态和版本。影响不变且提交成功后重读绑定。失败示例：

~~~json
{"error":{"code":"REVISION_CONFLICT","message":"The asset has changed."},"request_id":"a2000000-0000-4000-8000-000000000015"}
~~~
