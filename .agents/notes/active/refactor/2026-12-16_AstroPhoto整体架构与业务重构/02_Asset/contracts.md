# Phase 2 · 共享输入输出与示例

[实施计划](plan.md) · [模型](asset.md) · [Service](service.md) · [HTTP](http.md) · [MCP](mcp.md) · [UI](ui.md) · [验收](acceptance.md)

业务字段在此维护，协议差异在各自专题维护。入参未声明键一律拒绝。同语义字段复用 Pydantic 模型，协议差异单独声明。HTTP 归一路径与查询，MCP 在适配层处理名称、来源和预检引用；前端校验实际读取的 unknown 响应。素材、文件、操作使用各自独立的 JSON 正整数 ID；设备、组合、滤镜及快照中的设备引用按 Phase 1 使用正整数。输出示例省略 HTTP 外层 request_id，节选不改变表中必返字段。

## 基础类型

- 输入字段后的 ? 表示允许省略，输出字段后的 ? 表示必返但允许 null，条件字段另注明。整数拒绝布尔值，数值必须有限。row_version 和 expected_version 均为正整数。position、source_index、unit_index、frame_index 从 0 开始，UI 可显示为第 1 项。
- UTC 表示时间带 Z，拍摄时间输入需明确时区偏移。名称去首尾空白 1～256 个码点，单行，按[目录规则](storage.md#目录和文件命名)校验并消歧；target 可空，非空时同上；notes 最多 2000 个码点，空白归 null。文件名是显示名，不作为路径或授权依据。
- 所有 Page 输入 after?、limit?。limit 默认 50（MCP 素材搜索默认 10）、1～200，HTTP 用十进制字符串。输出 items、total、next_cursor，末页为 null，total 为过滤后总数。按库、查询、对象、适用版本和末项键绑定不透明游标，禁止跨条件拼接。不可用条件返回错误，不能忽略筛选扩大结果。
- idempotency_key 为本次明确副作用的独立键，1～128 个 ASCII 字母、数字、下划线或短横线。confirmation、destination、游标和计划凭据为非空不透明值，不能代替授权。诊断 request_id 不能作为重试键。

### 身份与边界

| 对象 | 谁生成，如何传递 | 什么时候失效或需要重取 |
|---|---|---|
| asset_id、file_id、operation_id | 当前库分配正整数。HTTP 路径为规范十进制，JSON 传数值。资源自身的 id 在引用时改用明确字段名 | 不跨库复用。文件必须属于该父素材。操作历史独立于素材存续 |
| row_version → expected_version | 由最近一次读取或写入结果提供 | 修改、帧标记、整组导出、修复、删除前复核。冲突不能自动覆盖 |
| upload_id | 浏览器为本次上传生成 UUID，服务确认接收和归属后才可引用 | 未接管时可释放，不能在 MCP 中使用 |
| preview_id | 服务生成并绑定有序清单、类型、资料、来源、设备依据、当前实例与调用范围 | 内容变化重做预检；消费后不允许第二次受理，核账关联仍保留 |
| idempotency_key | HTTP 由工作台为一次明确操作生成。MCP 首次导入由服务在预检时分配，模型只转交 preview_id | 同一动作复用同一身份。其他写入按各操作要求，不能以内容或请求号代替 |
| runtime_id、instance_id、request_id | 运行、数据库及单次请求关联。由公共层持有 | 同库重启重取运行目标，换库隔离，排查提供请求号 |
| directory、paths、destination | 外部路径仅为本次授权输入，destination 是当前运行时签发的短期引用。响应仅传必要的显示名 | 宿主重启后均不可复用。持久操作号和已消费计划关联仅用于核账，不恢复文件权限 |

只读精确名称选择属于 MCP 入参。按去首尾空白和 casefold 对当前库全部同名项判断，不能以某一页恰好一项作为唯一命中。查询词 q 仍匹配显示名和文件名。名称仅用于定位，后续操作使用返回的真实 ID，不生成 name_id 或别名。

## 查询模型

AssetQuery 各字段可省略，省略不筛选。多选条件内取并集，字段间取交集。工作台按可见分类分别分页，MCP 可跨类型查询。多值在 HTTP 中用单键逗号分隔，MCP 用非空数组，拒绝重复值与空项。

| 字段 | 范围 |
|---|---|
| media_type、frame_type、role | 各自多选，枚举见[分类](asset.md#分类与填写)。origin 单选，按素材来源过滤 |
| calibration_state | 多选 calibrated、uncalibrated、undeclared，分别表示 true、false、null。省略不筛选，未知枚举拒绝。HTTP 单键逗号列表，MCP 字符串数组 |
| q | 去首尾空白，最多 256 个码点。对素材名、原始文件名、落盘文件名、摄影目标作大小写折叠后的字面子串匹配。任一命中即可；不搜索备注或设备档案 |
| camera_id、primary_optics_id、equipment_setup_id | 各为可选单个正整数，按实际关联 ID 筛选。MCP 额外支持[准确设备名](mcp.md#设备筛选与查询结果) |
| filter_id | 正整数多选，匹配实际使用的滤镜，不查组合候选 |
| captured_from、captured_before | 带偏移时刻，左闭右开，起点早于终点。指定范围时不包含未知时间 |
| exposure_s、gain、temperature_c、bin | 精确匹配每帧曝光秒数（正数）、增益和设定温度（有限数）、Bin（正整数）。缺失值不匹配指定数值，统计与列表同条件 |
| sort、direction | sort 为 name、captured、created（默认，导入或建档时间）、updated、exposure_s、gain、temperature_c。direction 为 asc 或 desc（默认）。未知拍摄时间及未知数值始终放末尾，同值按同向 ID 排序 |
| after、limit | 按公共分页。project_id、project_folder_id 按素材组织范围筛选 |

| 输出 | 必返字段与结构 |
|---|---|
| AssetSummary | id、name、media_type、role、is_calibrated?、frame_type?、origin、row_version、file_count、excluded_count、created_at_utc、updated_at_utc、target?、captured_at?、filter_id?、camera_name?、filter_name?、primary_optics_name?、gain?、temperature_c?、bin?、exposure_s?、total_exposure_s?、unexcluded_exposure_s?、match?。摘要名称取登记快照。命中文件时 match 为首个匹配的 {file_id,position,name,stored_filename}，仅命中素材名或目标时为 null |
| AssetPage | Page 的 items 为 AssetSummary。多帧命中只计一份素材 |
| AssetDetail | AssetSummary 加 notes?、camera_id?、primary_optics_id?、equipment_setup_id?、capture_fields、equipment_snapshot?、read_state、size_bytes。target 和 captured_at 同源投影。read_state 为 unchecked、readable、partial、missing、unavailable、changed。未实查不能报可读，size_bytes 为登记字节总和 |
| FilePage | Page 加 asset_id、row_version、excluded_count。items 为 {file_id,position,name,stored_filename,file_format,size_bytes,read_state,media_properties,conversion}，序列另返 excluded。name 取原文件名；技术信息按[媒体契约](../../../../../../docs/backend/media.md#当前格式边界)返回确知项，转换只公开来源格式、方法、可用解码依据，不给路径或原始 Header |
| FrameChange | asset_id、file_id、row_version、excluded、excluded_count。相同状态不增版本。非序列拒绝 |
| ReferencePage | Page 加 asset_id、row_version、counts，items 为 {relation,id,name}。首期 relation 为 derived_result，查直接下游，按 ID 去重。后续项目按 reference_id 列位置、绑定按 binding_id。未开放关系省略，不伪报零 |
| SourcePage | Page 加 asset_id，items 为 {position,source_asset_id,name,media_type,row_version,source_deleted,source_file_id?,frame_index?,time_offset_s?,workflow_ref?,external_reference?}，按输入位置。无可靠依据为空，不读源文件 |

文件清单按 position，引用按 relation、id，来源按 position 升序。文件页定位搜索命中时可额外提供 start_position（非负、不可与 after 同传），从不小于该原始位置的首项起读（允许空号），total 仍为整组数量。单图和视频 excluded_count 为 0。文件清单翻页必须持有父版本，版本变化重新定位。

序列的 total_exposure_s = exposure_s × file_count，unexcluded_exposure_s = exposure_s × (file_count − excluded_count)。按当前登记数量动态投影，不新增统计列。单帧曝光未知时两项均为 null；已知且全部排除时未排除曝光为 0。非序列两项为 null。统计不代表实际叠加时长。

### 库存统计与搜索结果

- asset_search 默认 view=compact，返回 id、name、media_type、file_count、row_version 和 match（无文件命中为 null）。view=summary 使用 AssetSummary。两种均默认 10 项，显式 limit 按公共范围。工作台 GET /assets 仍默认每页 50 项完整摘要。
- asset_statistics 复用筛选条件，不接受分页、排序或 view。统计所有匹配素材。支持不分组、[校准用途与角色分组](../03_AssetOrganization/design.md#共享查询)和 group_by=filter，按实际滤镜 ID 分组，未指定单列，不能按显示名合并。返回 totals 和 groups，未分组时 groups 为空数组。
- 每组和总体均含 asset_count、file_count、excluded_count、size_bytes、total_exposure_s、unexcluded_exposure_s、unknown_exposure_count。大小按登记字节汇总。单图按一帧、序列按当前帧数、视频只计库存不折算曝光。未知曝光按缺值的图像帧数单列，没有已知值时两种曝光为 null，部分已知时注明仅合计已知项。
- 重复导入、独立复制和结果分别计库存，项目引用不增加库存。不得把合计称为去重后的拍摄时长，真实拍摄统计由 Capture Session 另算。 已知库内复制、帧另存和处理派生不新增实际拍摄曝光。来源不明不凭同名或字节一致合并。

游标绑定规范化后的筛选、搜索、排序方向、空值分组和末项排序值及 ID。下一页沿用相同条件。前端或 Agent 修改条件时从首页开始。

## 写入资料

- Changes 为 name、notes、frame_type、role、is_calibrated、capture_fields、camera_id、primary_optics_id、equipment_setup_id、filter_id 的非空差量。省略保留，清除可空值传 null。禁止写 media_type、origin、文件清单、身份、版本、派生统计、快照和来源。资料修改不改正式像素。
- 创建时省略 frame_type 得到 null。编辑时省略保留，显式 null 清空，unknown 是明确声明。合并本次差量后统一判断帧类型、角色和校正状态，若会失去已有选择，按[分类确认](#分类确认与资料差量)预检和提交，禁止普通更新静默解绑。
- is_calibrated 使用 JSON true、false、null，分别表示已校正、未校正、未声明。禁止字符串和 0/1 替代。完整摘要和详情必须返回该字段，不能把 false 或 null 省略。精简搜索未返回时应读取详情，不能猜测。
- 新建省略状态用角色默认。角色编辑时由前端或 Agent 提出建议值，操作者可调整。显式 is_calibrated 按最终值保存，未传保留原值，显式 null 表示未声明。Master 仅适用于 Image，可为 false。启停经校准入口独立处理。非 Master 目标须明确为 false 才能新选输入。
- 校正标记只反映整体状态。绑定或解除、主帧归类或启停不反写该字段。若变更将解除已有输入，使用[分类确认](#分类确认与资料差量)，不能拆成多次先解绑后保存。
- capture_fields 为协议对象，持久化时逐字段映射到独立列，公开键 target、captured_at、exposure_s、gain、offset、iso、temperature_c、bin、focal_length_mm、f_number。类型和单位按[字段表](asset.md#拍摄资料)。输出只含已填键，缺失为 {}。更新按子键合并，单项 null 清除，禁止把空对象当作清空全部。Bin 是一个正整数，0 与负数无效，gain、offset 可为 0。
- captured_at 只表示拍摄开始，temperature_c 只表示设定温度。滤镜字段只有 filter_id，MCP 的准确档案名最终解析成该 ID。不得提交独立滤镜文本、实测温度统计或用设备标称值覆盖已填资料。
- 关联变更携带 equipment_basis:{setup_version?,devices:[{id,row_version}]}，覆盖本次明确选择的组合及实际设备。独立选择不传 setup_version。解除所有关联时 devices 为空。历史补录另传 historical=true，默认 false，仅作用于这次明确选择。上述控制字段不单独构成变化，不作为摄影参数持久化。导入可由预检生成依据并展示，确认后按计划复核。
- 新选择组合时相机和主镜采用实际成员，显式给出不同值则拒绝。切换组合必须同时说明 filter_id 或 null。解除组合时三个独立 ID 都要显式保留或置 null。单纯改实际滤镜需提供当前组合依据；非成员拒绝。旧滤镜从当前组合移除后不影响旧资料的无关编辑。
- equipment_snapshot 为 {setup:{id,name,row_version} 或 null, members:[{id,equipment_type,name,product_name,row_version,position,cfa_pattern?}]}，仅实际成员。按光路顺序保存，直接设备对应位置为 0。界面分别标明登记快照和当前档案。
- 已入库资料仅接受单个目标和该目标版本，不接受跨素材共享 changes 或目标数组。一次选择多份来源建立独立素材、复制组成序列不属于资料编辑。

~~~json
{"expected_version":2,"camera_id":1,"primary_optics_id":2,"filter_id":5,"equipment_basis":{"devices":[{"id":1,"row_version":1},{"id":2,"row_version":2},{"id":5,"row_version":1}]},"capture_fields":{"target":"NGC 7000","captured_at":"2026-10-01T22:30:00+08:00","exposure_s":300,"gain":100,"offset":0,"temperature_c":-10,"bin":2,"focal_length_mm":400,"f_number":4},"notes":"第一晚"}
~~~

帧排除提交 {"expected_version":1,"excluded":true}，恢复显式传 false。原组资料与文件身份不变。

### 摄影资料的输入边界

| 来源 | 允许进入正式写入的内容 |
|---|---|
| 手动填写 | 操作者显式提供的合法字段，可全部留空 |
| 档案参考 | 用户点击采用或明确授权采用的具体值，未选择不提交 |
| 库内组合与另存 | [共同资料](asset.md#组合与另存的预填)形成可编辑草稿，只保存最终确认值，快照与来源由服务端核实 |
| 文件识别（后续） | 预留“候选字段、值、来源和差异说明 → 主动选择 → 既有写入模型”的衔接。候选不能直接绑定档案或作为事实入库 |

本节的候选资料读取与可见预览尚未接入，媒体预检只描述格式和清单，不提供空返回占位，不注册候选 HTTP 路由或 MCP 工具。候选资料接入时再定字段映射、单位、时区、冲突显示和接口形状。实测温度不能映射成设定温度。

## 媒体协议边界

[来源、计划、提交、任务和回执样例](../../../../../../src/astrophoto_new/schemas/media.py)由共享模型维护。素材侧只保留正式资料、读取、删除影响和结果契约。需要文件协调的写入按已接入操作回读。

## 删除与目录操作

| 模型 | 返回 |
|---|---|
| Impact | asset_id、row_version、allowed、managed_file_count、estimated_bytes、blockers、affected_results、references、confirmation（仅允许时）。后续阶段增补 project_references、binding_count、归档影响 |
| FrameImpact | asset_id、file_id、row_version、remaining_count、requires_asset_delete、missing、allowed、blockers、confirmation（仅允许时）。最后一帧不签发，转整份影响预检 |
| FrameDeleteReceipt | operation_id、asset_id、file_id、row_version、file_count、excluded_count、cleanup_pending、released_bytes?。回执中的父版本和计数均为删除后值 |
| OpenFolderResult | asset_id、opened。表示宿主已接受打开请求，不返回路径，不证明用户已查看 |
| DeleteReceipt | operation_id、id、deleted、managed_file_count、cleanup_pending、released_bytes?。已提交才为 deleted=true，不能用预估值冒充已释放。后续按实际接入关系返回 removed_project_references、removed_binding_count |

- Impact 中 affected_results 为下游 ID 数组，references 为完整直接引用位置 {relation,id,name} 数组。blockers 为受控代码数组，如 active_reader、master_in_use、unexpected_missing、ownership_unknown、dependency_unavailable。确认摘要覆盖全部目标及影响，不只覆盖显示数量。 已确认缺失的文件 ID 单列 missing_file_ids 纳入影响与签名，明确仅清记录。

### 读取与删除

以下为字段节选，项目和校准关系只在对应阶段接入后出现。当前阶段完整响应形状见 [H03、H12、H13](http.md#请求与响应示例)。

```json
{"asset_id":12,"row_version":1,"total":2,"excluded_count":0,"items":[{"file_id":5,"position":0,"name":"001.fit","excluded":false},{"file_id":6,"position":1,"name":"002.fit","excluded":false}],"next_cursor":null}
```

```json
{"asset_id":12,"row_version":1,"allowed":true,"managed_file_count":2,"project_references":[{"project_id":9,"reference_id":81}],"binding_count":1,"blockers":[],"confirmation":"<本次确认>"}
```

```json
{"expected_version":1,"confirmation":"<本次确认>","idempotency_key":"delete-action-1"}
```

```json
{"operation_id":19,"id":12,"deleted":true,"removed_project_references":[81],"removed_binding_count":1,"cleanup_pending":false}
```

## 本轮产品验收

原 AS 系列连同 AS46～AS57 已统一保留在[验收矩阵](acceptance.md#本轮产品验收)。导入与修复另核对 [MC 系列](../../../../../../docs/backend/media.md#当前格式边界)。

## 协议模型与类型

依照 schemas/common.py。业务写入使用 InputModel，HTTP 查询先由 QueryModel 解析规范字符串后再交给共享模型，输出为显式 OutputModel。沿用设备的 MISSING 区分缺省和 null，禁止用真假判断丢弃 false、0。Pydantic 声明生成 Schema，不另维护第二套运行时 JSON 校验。

| 类型 | 定义 |
|---|---|
| ID、Version | ID 复用 ResourceId，版本为严格正整数。路径复用 IdPath；FilePath 增加同规则 file_id |
| AssetFilters | [查询模型](#查询模型)中除 sort、direction、after、limit 外所有条件，均可省略；查询不接受 JSON null 代替省略 |
| AssetQuery | AssetFilters 加排序、翻页；统计模型只加 group_by，省略表示只算总体 |
| FileQuery | expected_version: Version，after?: 非空游标或 start_position?: 非负整数，limit?: 公共页长。两种定位方式互斥 |
| RelationQuery、SourceQuery | 公共翻页，前者另可指定已开放 relation；后者只按来源位置翻页 |
| CapturePatch | [字段表](asset.md#拍摄资料)中的严格字符串、整数及有限数。省略保留，null 清除，空对象拒绝 |
| AssetPatch | expected_version 必填，Changes 字段平铺，另可传 equipment_basis、historical、confirmation。控制字段不构成修改，禁止传 asset_id、启停偏好、快照或媒体类型 |
| ClassificationInput | expected_version 加 frame_type、role、is_calibrated 至少一项；与提交使用完全相同的最终分类差量 |
| ClassificationImpact | asset_id、row_version、kept、removed、blockers、confirmation（条件返回）。关系项为 {purpose,master_asset_id,row_version}，版本指绑定修订；签名另绑定主帧版本 |
| FramePatch | expected_version 和严格布尔 excluded，不提供 toggle |
| DeleteInput | expected_version、非空 confirmation、idempotency_key。整份与单帧共用输入，签名范围不可互换 |
| RepairInput | expected_version、单一 host_paths 来源、idempotency_key、confirmation?。省略或 null 为检查，返回目标与兼容布局及凭据；携凭据确认后返回 AcceptedOperation |
| ReadState | 使用 AssetDetail 的六种值；单文件没有 partial。只核实登记时为 unchecked |
| Statistics | totals 为库存统计对象，groups 为同结构加 filter_id? 和 filter_name? 的数组。分组按实际 ID 升序，空组最后 |

输出 ID、版本和数量为 JSON 整数，数量与位置非负；时间为 UTC 字符串，曝光和秒数为有限数。统计对象见[库存统计](#库存统计与搜索结果)。设备名称来自快照，当前档案详情按 ID 另查。FilePage 的 media_properties 将列中的 width、height、channels、bit_depth、pixel_representation、sample_type 与格式专属已知项合并，未知核心值返回 null，禁止透出 registered_fingerprint。SourcePage 中 row_version 取输入快照版本，非当前来源版本。

### 分类确认与资料差量

1. 编辑普通字段不带 confirmation。以下绑定预案不纳入 Phase 3。预检出现 removed 且没有阻止项时才签发确认。确认绑定当前库、运行身份、目标 ID、版本、最终分类差量及实际关系集合。不得提交自选解绑 ID。
2. 需要确认但凭据缺失、过期或不匹配，返回 ASSET_CONFLICT，重新读取影响。存在主帧被使用等阻止项时不签发。提交成功沿用 AssetDetail，实际关系通过重读绑定确认。
3. 正式素材编辑只按角色、状态与字段规则校验，不要求确认，拒绝无用途的确认字段。没有变化保留版本和时间。

### 输出组合与文件交接

- AssetPage、FilePage、ReferencePage、SourcePage 共用 items、total、next_cursor。计数为本次条件下的总数，next_cursor 末页明确返回 null。ReferencePage 的 counts 按已接入的关系逐项计数。AssetDetail 不是列表搜索命中，match 固定 null。
- EquipmentBasis.devices 是去重的正整数 ID 和版本对；选择组合时 setup_version 必填，独立设备时省略。historical 缺省 false。仅在改变关联时传依据。已停用设备可查，但不得在普通新关联中借用历史快照绕过校验。
- ResolvedFiles = {asset_id: ID, row_version: Version, directory: string, files: [{file_id: ID, position: 非负整数, filename: string}]}。目录仅限专属 MCP 成功结果。候选消歧不返回位置。RepairInput.source 是包含恰好一个文件的 host_paths 或 uploads，MCP 只允许前者。
- Impact.missing_file_ids 始终为 ID 数组；FrameImpact.missing 为布尔。blockers 为受控原因数组。已自动归类但没有引用的合格主帧不产生阻止项。整份与单帧删除所需确认不可互换。
