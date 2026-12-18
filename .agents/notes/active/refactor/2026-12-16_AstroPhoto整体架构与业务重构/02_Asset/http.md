# Phase 2 · HTTP 路由与权限

[计划](plan.md) · [字段和样例](contracts.md) · [服务](service.md) · [工具](mcp.md) · [验收](acceptance.md)

## 入口

在 api/routes/ 声明，api/registry.py 的 build_routes 显式组合。下表为扩展内相对路径。正式宿主使用 /api/astrophoto/v1，前端通过公共 Client 与 fetchApi 添加前缀。素材自身路径使用本阶段规定的标识，设备及组合引用按 Phase 1 使用正整数，嵌套路径另校验父子关系。固定路径优先于参数路径。不得把协议名或版本交给业务服务。

- 所有本页路由均用 AccessPolicy.LIBRARY、BrowserTarget.STORAGE、Scope.STORAGE，包括默认运行时作用域的 NativeRoute 也要显式设置。要求可信本机、同源浏览器 Sec-Fetch-Site: same-origin、X-AstroPhoto-Local: 1、X-AstroPhoto-Runtime-ID、X-AstroPhoto-Instance-ID。浏览器自动携带来源信息，不伪造受限头，不带 Agent 标记。先授权再检查身份，实际借库时复核。MCP 不使用这些请求头。
- 查询值来自 QueryModel，未知或重复键拒绝。无正文 GET，其他请求按表要求 JSON 对象或上传流。复用公共 InputModel、OutputModel、IdPath、JSON 解码及字段白名单。JSON 成功在业务对象顶层追加 request_id，响应 X-Request-ID 一致，no-store。声明的必返 null、[] 与 {} 应显式构造，避免 exclude_unset 省略。
- 保留公共 64 KiB 默认 JSON 限额。大清单只给清单相关路由独立预算，先按 4 MiB、单计划 10000 项设计；普通批改最多 200 项。文件正文不走 JSON。限额在 core/config/ 管理，超出明确拒绝，不自动拆序列。响应清单分页，不把单页冒作整组。

## 素材

表中模型见 [contracts](contracts.md)。花括号为路径参数；不再在请求体重复目标。未指定的查询或正文不接受额外业务参数。

| 方法与路径 | 输入 | 成功 |
|---|---|---|
| GET /assets | AssetQuery | 200 AssetPage |
| GET /assets/{id} | 无 | 200 AssetDetail |
| GET /assets/{id}/files | expected_version 必填、after?、limit?、start_position? | 200 FilePage，全组含已排除帧 |
| PATCH /assets/{id}/files/{file_id} | expected_version、excluded | 200 FrameChange |
| PATCH /assets/{id} | expected_version 加非空 Changes | 200 AssetDetail |
| POST /assets/batch-update | items:[{asset_id,expected_version}]、changes、idempotency_key | 200 BatchReceipt，全部核对后提交 |
| GET /assets/{id}/references | relation?、after?、limit? | 200 ReferencePage |
| GET /assets/{id}/provenance | after?、limit? | 200 SourcePage |
| GET /assets/{id}/deletion-impact | 无 | 200 Impact，阻止时仍返回影响 |
| DELETE /assets/{id} | expected_version、confirmation、idempotency_key | 200 DeleteReceipt，业务删除和清理分别报告 |
| POST /assets/{id}/files/{file_id}/repairs | expected_version、source 为单个授权来源、idempotency_key | 202 Accepted，仅恢复一致内容 |
| GET /media/capabilities | 无 | 200 MediaCapabilities，当次环境可用性 |

## 来源、导入与导出

| 方法与路径 | 输入 | 成功 |
|---|---|---|
| PUT /asset-uploads/{id} | application/octet-stream，单个 File；id 为这次上传新生成的 UUID | 201 Upload。相同 ID 不覆盖已有内容，冲突核实后再选择 |
| DELETE /asset-uploads/{id} | 无正文 | 204，仅释放尚未接管的临时上传，不解析 JSON |
| POST /asset-imports/preview | ImportInput | 200 ImportPlan，含 checking、ready 或 blocked |
| GET /asset-imports/preview/{id} | after?、limit? | 200 ImportPlan，按原预检 ID 刷新或翻页 |
| POST /asset-imports | preview_id、idempotency_key | 202 Accepted；不接受客户端自报数量、可用性或输出路径 |
| GET /asset-imports/{id} | after?、limit? | 200 ImportReceipt；按输入位置翻页 |
| POST /asset-imports/{id}/retry | unit_indices、idempotency_key、preview_id? | 202 Accepted；仅剩余可恢复单元，仍属原操作 |
| POST /asset-imports/{id}/cancel | {} | 202 CancelReceipt，终态读详情 |
| POST /asset-export-destinations | directory 为用户本次指定的宿主目录 | 200 Destination，仅返回短期凭据和显示名，不写文件 |
| POST /assets/{id}/exports | expected_version、destination、idempotency_key | 202 Accepted；固定全组，含已排除项 |
| GET /asset-exports/{id} | 无 | 200 ExportReceipt |
| POST /asset-exports/{id}/cancel | {} | 202 CancelReceipt |

- 上传用 NativeRoute 与现行 client.upload 的 PUT 原始字节流，复用目标检查。浏览器只生成关联 ID，原始显示名随 ImportInput 单独提交，不通过 URL 或自定义头传路径。服务生成暂存位置并绑定调用者、库与运行时；收到上传 ID 不能绕过归属校验。流式计量，拒绝空流、容量不足与超预算。成功显式投影 JSON 和编号。中断释放本次未完成临时文件，不发布。
- host_paths 只用于已授权本机普通文件，host_directory 只展开直属文件，uploads 引用当前实例临时 ID。授权来源来自本次明确选择及服务的本机路径准入，不公开全盘浏览、原始 Header 或任意文件读取接口。MCP 可用明确授权的宿主路径，不经浏览器上传。
- 导出目标凭据绑定实例、调用范围、方向、规范化目录与身份，工程默认 5 分钟有效。拒绝受管根内、链接越界、无写权限、无法核验或已被替换的目标。用户确认后才提交导出；执行前再核对。目标凭据不作为永久配置或访问其他目录的通行证。
- 空输入、非单一指定类型等结构错误 422；结构合法但存在无法处理的文件时预检 200 blocked，列出受阻项。未就绪或预检后来源变化不得提交。一次清单只有一条有效的正式受理。重新排序须重新预检，允许沿用未消费上传句柄。
- 已有处理结果通过受信任生产者内部交接，普通外部成品仍走导入。首期不开放客户端伪造 workflow 来源、指定正式路径或读取源文件 Header 的公共路由。

## 任务列表与结果未知

以下路径按 Phase 2 [任务与恢复模型](contracts.md#任务与恢复模型)定义。路径名称相同不构成兼容要求。只注册本期协议，不接回旧导入处理器、不依赖旧请求头、不按旧回执形状猜测任务是否完成。

| 方法与路径 | 输入 | 成功 |
|---|---|---|
| GET /storage/operations | kind?、view?、after?、limit? | 200 OperationPage，任务栏及历史回读共用 |
| GET /storage/operations/{id} | 无 | 200 OperationDetail，含修复、批改、删除核账 |
| POST /storage/operations/lookup | kind、idempotency_key | 200 OperationDetail，只读；未找到 404 不等于可以自动重发 |

view 为 active、attention、all（默认）。active 只含 queued、running；attention 含暂停、阻止、失败、部分完成、待核查或清理未完成。按创建时间和 ID 降序。按 ID 读取时核对实际种类和库。导入、导出详情与统一记录源一致。列表只带安全摘要，不公开键、路径、确认凭据和清单。活动轮询与空闲发现按共享模型执行，无须恢复旧后台请求标记。

## 错误与回读

复用现行错误体。以下 ASSET_* 及受控原因是本期拟新增的领域投影，不假定 Phase 0 已支持。统一登记错误分类、HTTP 状态、安全详情、MCP 投影及前端翻译。只允许公开字段名、原因枚举、有限索引与真实回读标识。HTTP 与 MCP 不回显输入值、路径、凭据、数据库异常或解码器原文。

| HTTP | code | 业务处理 |
|---|---|---|
| 403 | UNAUTHORIZED_LIBRARY_OPERATION | 本机、来源、目标访问或授权不符，禁止先泄漏资源是否存在 |
| 422 | INVALID_REQUEST | 缺身份、空正文、未知字段、重复查询键或类型错误。超出传输预算按公共请求层拒绝 |
| 422 | ASSET_VALIDATION_FAILED | fields 允许 required、invalid_value、duplicate、invalid_cursor、wrong_role、filter_not_member、invalid_selection；按字段更正 |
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
| file_missing、file_changed、content_mismatch | 查询文件状态，只有缺失的相同内容可修复 |
| in_use、protected、impact_changed、confirmation_invalid | 查看占用或重新预检确认，不能跳过保护 |
| destination_changed、destination_exists | 核实导出范围，禁止覆盖 |
| key_reused、not_retryable、invalid_state | 查原操作，不自动创建替代任务 |

410 要在公共 HTTP 映射中显式登记。前端 knownRejection 仅把已知 ASSET_CONFLICT 纳入 409 确定拒绝。结果不明仍沿用公共保护。已受理后的处理失败写入任务 FailedItem；查询该操作依旧 200。示例：

~~~json
{"error":{"code":"ASSET_VALIDATION_FAILED","message":"ASSET_VALIDATION_FAILED","details":{"fields":{"filter_id":"filter_not_member"}}},"request_id":"r1"}
~~~
~~~json
{"error":{"code":"WRITE_UNCONFIRMED","message":"The write committed but the receipt is unavailable. Verify the record. Do not replay the write.","details":{"operation_id":"op-1"},"stage":"serialize_response","reason_code":"receipt_invalid"},"request_id":"r2"}
~~~
