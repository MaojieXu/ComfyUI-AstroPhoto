# Phase 2 · 共享输入输出与示例

[实施计划](plan.md) · [模型](asset.md) · [Service](service.md) · [HTTP](http.md) · [MCP](mcp.md) · [UI](ui.md) · [验收](acceptance.md)

业务字段在此维护，协议差异在各自专题维护。入参未声明键一律拒绝。用同一 Pydantic 模型生成协议 Schema，HTTP 路径与查询在适配层归一；前端校验实际读取的 unknown 响应。示例短 ID 只作关联说明，本阶段素材 ID 按素材设计处理；设备、组合、滤镜及快照中的设备引用按 Phase 1 使用正整数。输出示例省略 HTTP 外层 request_id，节选不改变表中必返字段。

## 基础类型

- 输入字段后的 ? 表示允许省略，输出字段后的 ? 表示必返但允许 null，条件字段另注明。整数拒绝布尔值，数值必须有限。row_version 和 expected_version 均为正整数。position、source_index、unit_index、frame_index 从 0 开始，UI 可显示为第 1 项。
- UTC 表示时间带 Z，拍摄时间输入需明确时区偏移。名称去首尾空白 1～256 个码点，单行，允许重复；target 可空，非空时同上；notes 最多 2000 个码点，空白归 null。文件名是显示名，不作为路径或授权依据。
- 所有 Page 输入 after?、limit?。limit 默认 50、1～200，HTTP 用十进制字符串。输出 items、total、next_cursor，末页为 null，total 为过滤后总数。按库、查询、对象、适用版本和末项键绑定不透明游标，禁止跨条件拼接。不可用条件返回错误，不能忽略筛选扩大结果。
- idempotency_key 为本次明确副作用的独立键，1～128 个 ASCII 字母、数字、下划线或短横线。confirmation、destination、游标和计划凭据为非空不透明值，不能代替授权。诊断 request_id 不能作为重试键。

## 查询模型

AssetQuery 所有字段可省略，条件之间取交集。列表按 media_type 分组查询。空条件为全库。

| 字段 | 范围 |
|---|---|
| media_type、frame_type、role、origin | [分类枚举](asset.md#分类与填写)，单值。未指定不限制 |
| q、target | 去空白，最多 256 个码点。q 匹配显示名或来源文件名，target 匹配已填目标；字面子串，大小写折叠 |
| camera_id、primary_optics_id、equipment_setup_id、filter_id | 按实际身份查。filter_id 支持多选并集，HTTP 单键逗号分隔、MCP 非空 ID 数组，禁止重复 ID。查实际滤镜，不查组合候选 |
| captured_from、captured_before | 带偏移时刻，左闭右开，起点早于终点。指定范围时不包含未知时间 |
| sort | original 默认创建时间升序，alphabetical 按 name_key 升序，updated 按更新时间降序，最后同向按 ID |
| after、limit | 按公共分页。project_id、capture_session_id 留待对应域接入，不提前开放 |

| 输出 | 必返字段与结构 |
|---|---|
| AssetSummary | id、name、media_type、role、frame_type?、origin、row_version、file_count、excluded_count、created_at_utc、updated_at_utc、target?、captured_at?、filter_id?、match?。match 为命中的首个文件 {file_id,position,name}，只命中素材名称时为 null |
| AssetPage | Page 的 items 为 AssetSummary。多帧命中只计一份素材 |
| AssetDetail | AssetSummary 加 notes?、camera_id?、primary_optics_id?、equipment_setup_id?、capture_fields、equipment_snapshot?、read_state、size_bytes。target 和 captured_at 同源投影。read_state 为 unchecked、readable、partial、missing、unavailable、changed。未实查不能报可读，size_bytes 为登记字节总和 |
| FilePage | Page 加 asset_id、row_version、excluded_count。items 为 {file_id,position,name,file_format,size_bytes,read_state,media_properties,conversion}，序列另返 excluded。name 取原文件名；技术信息按[媒体契约](media_conversion.md)返回确知项，转换只公开来源格式、方法、可用解码依据，不给路径或原始 Header |
| FrameChange | asset_id、file_id、row_version、excluded、excluded_count。相同状态不增版本。非序列拒绝 |
| ReferencePage | Page 加 asset_id、row_version、counts，items 为 {relation,id,name}。首期 relation 为 derived_result，查直接下游，按 ID 去重。后续项目按 reference_id 列位置、会话按 session_id、绑定按 binding_id。未开放关系省略，不伪报零 |
| SourcePage | Page 加 asset_id，items 为 {position,source_asset_id,name,media_type,row_version,source_deleted,frame_index?,time_offset_s?,workflow_ref?,external_reference?}，按输入位置。无可靠依据为空，不读源文件 |

文件清单按 position，引用按 relation、id，来源按 position 升序。文件页定位搜索命中时可额外提供 start_position（非负、不可与 after 同传），从该位置起读，total 仍为整组数量。单图和视频 excluded_count 为 0。文件清单翻页必须持有父版本，版本变化重新定位。

## 写入资料

- Changes 为 name、notes、frame_type、role、capture_fields、camera_id、primary_optics_id、equipment_setup_id、filter_id 的非空差量。省略保留，清除可空值传 null。禁止写 media_type、origin、文件清单、身份、版本、派生统计、快照和来源。资料修改不改正式像素。
- capture_fields 为对象，公开键 target、captured_at、exposure_s、gain、offset、iso、temperature_c、bin、focal_length_mm、f_number。类型和单位按[字段表](asset.md#拍摄资料)。输出只含已填键，缺失为 {}。更新按子键合并，单项 null 清除，禁止把空对象当作清空全部。Bin 是一个正整数，0 与负数无效，gain、offset 可为 0。
- 关联变更携带 equipment_basis:{setup_version?,devices:[{id,row_version}]}，覆盖本次明确选择的组合及实际设备。独立选择不传 setup_version。解除所有关联时 devices 为空。历史补录另传 historical=true，默认 false，仅作用于这次明确选择。上述控制字段不单独构成变化，不作为摄影参数持久化。导入可由预检生成依据并展示，确认后按计划复核。
- 新选择组合时相机和主镜采用实际成员，显式给出不同值则拒绝。切换组合必须同时说明 filter_id 或 null。解除组合时三个独立 ID 都要显式保留或置 null。单纯改实际滤镜需提供当前组合依据；非成员拒绝。旧滤镜从当前组合移除后不影响旧资料的无关编辑。
- equipment_snapshot 为 {setup:{id,name,row_version} 或 null, members:[{id,equipment_type,name,product_name,row_version,position,cfa_pattern?}]}，仅实际成员。按光路顺序保存，直接设备对应位置为 0。界面分别标明登记快照和当前档案。
- BatchReceipt 为 {operation_id,changed:[{asset_id,row_version}],unchanged:[{asset_id,row_version}]}。输入 1～200 个不同的 {asset_id,expected_version} 加一组共享 changes，只处理明确目标。当前批量修改先展示差量，再一次提交；所有项通过方可写入。

~~~json
{"expected_version":2,"camera_id":1,"primary_optics_id":2,"filter_id":5,"equipment_basis":{"devices":[{"id":1,"row_version":1},{"id":2,"row_version":2},{"id":5,"row_version":1}]},"capture_fields":{"target":"NGC 7000","captured_at":"2026-10-01T22:30:00+08:00","exposure_s":300,"gain":100,"offset":0,"temperature_c":-10,"bin":2,"focal_length_mm":400,"f_number":4},"notes":"第一晚"}
~~~

帧排除提交 {"expected_version":1,"excluded":true}，恢复显式传 false。原组资料与文件身份不变。

## 来源与导入

| 模型 | 字段 |
|---|---|
| MediaCapabilities | items:[{source_format,media_type,probe,import,internal_format?,representations,limitations}]。import 为 supported、conditional、unsupported。格式支持仍需实际文件预检 |
| Upload | upload_id、size_bytes、expires_at_utc。未接管时可释放，过期回收。文件名在清单中传递 |
| Destination | destination、display_name、expires_at_utc。仅对应本次核实目录 |
| ImportInput | media_type、source 必填。可带 Changes 中的初始值、historical、equipment_basis、order、names、directory_name。公共提交不能写 origin。项目等目标随对应阶段开放 |
| ImportPlan | preview_id、state、media_type、input_file_count、planned_asset_count、estimated_peak_bytes?、available_bytes?、allowed、blockers、warnings、expires_at_utc?、equipment_basis?、items、total、next_cursor |
| PlanItem | source_index、unit_index、name、asset_name、source_format?、action、internal_format?、estimated_output_bytes?、warnings、blockers，已核实项按需加 conversion_method、pixel_representation、source_bit_depth、linearity |
| Accepted | operation_id、kind、status，受理不等于成功 |
| CancelReceipt | operation_id、status、cancel_requested。终态已结束时按现状返回，不把完成改成取消 |

source 只允许以下一种形状。浏览器文件选择和拖放先上传，宿主来源受同一授权与路径规则保护。修复只接受单个文件，不接受目录。

~~~json
{"kind":"uploads","items":[{"upload_id":"u1","name":"001.fit"},{"upload_id":"u2","name":"002.fit"}]}
~~~
~~~json
{"kind":"host_directory","directory":"D:/Lights/Ha"}
~~~
~~~json
{"kind":"host_paths","paths":["D:/Lights/001.fit","D:/Lights/002.fit"]}
~~~

1. 目录只取直属文件。显式数组默认按提交顺序，前端默认提交自然排序结果。order 可为 natural、explicit；目录首次只能 natural。要调整已列目录顺序时，可把 source 换为 {kind:"plan",preview_id,indices:[…]}，只引用同一未消费计划、相同实例与调用者，indices 必须是全部 source_index 的无重复排列，原计划被替代，新顺序重新预检，不再枚举目录。不能借此跳过阻止项。修正文件范围需重新选择。
2. name 供单个目标使用。多个独立单图或视频用 names:[{source_index,name}] 覆盖默认值，不可和 name 同传。directory_name 只是浏览器提供的来源目录显示名。多项共享其余已填值；不同资料可入库后按 ID 更正。未填名称规则见[导入](import.md)。
3. state=checking 时尚未核实，allowed=false。ready 且 blockers 为空才可提交；blocked 仅供修正。上述 items 是最终顺序的 PlanItem 页，source_index 为该计划内稳定输入索引，unit_index 标识发布单元。action 为 checking、copy、to_fits、blocked。原因采用受控代码，如 unsupported_format、wrong_media_type、unreadable、ambiguous_pixels、insufficient_space。未核实的容量、格式用 null。
4. 新的主动导入必须取得新计划及新键。重试仅指向原操作的失败或未完成单元，unit_indices 非空且去重。需要重新提供来源时给出新 preview_id，按选定原单元顺序匹配完整内容。已登记项不变。重复送达同一重试键不重复调度。

## 任务与恢复模型

本端受理后立即刷新列表，打开任务栏或页面恢复时主动读取。接入新任务契约后，对活动工作快速轮询，空闲时低频发现其他入口任务，隐藏后停止。终态、阻塞和暂停不单独轮询。操作列表与业务失效分开，纯导出不发送 library 变更。真实资料变更按[跨端通知](../06_CrossDomain/contracts.md#提交后通知与-ui)重新读取。

| 模型 | 返回 |
|---|---|
| OperationSummary | operation_id、kind、status、phase、processed、total、cancel_requested、cancellable、cleanup_pending、created_at_utc、updated_at_utc、error? |
| OperationPage | Page，items 为 OperationSummary，另含 active_count，为当前实例活动总数，不取页长 |
| OperationDetail | OperationSummary 加 resource_id?、retryable_units、result?。result 为对应种类公开回执的摘要，导入或导出的全量细节由专用入口取得 |
| ImportReceipt | OperationSummary 加 planned_asset_count、created_count、failed_count、remaining_count、created、failed、remaining、next_cursor。按 unit_index 分页，同一页各单元只出现一次 |
| ExportReceipt | OperationSummary 加 asset_id、file_count、copied_count、verified_bytes、output_name?。只在已证实发布时有输出目录名，不返绝对路径 |
| FailedItem | unit_index、source_index?、code、stage、reason_code、request_id、retryable。不得包含源文件内容 |
| Impact | asset_id、row_version、allowed、managed_file_count、estimated_bytes、blockers、affected_results、references、confirmation（仅允许时）。后续阶段增补 project_references、binding_count、会话与归档影响 |
| DeleteReceipt | operation_id、id、deleted、managed_file_count、cleanup_pending、released_bytes?。已提交才为 deleted=true，不能用预估值冒充已释放。后续按实际接入关系返回 removed_project_references、removed_binding_count |

- kind、状态转换与恢复按[操作生命周期](service.md#状态转换)。phase 为 queued、preparing、copying、converting、verifying、publishing、committing、committed、cleaning 或 finished。processed/total 为当前操作完成的文件数及文件总数，批改按素材计，未知总数用 null。error 为 {code,stage,reason_code,request_id} 或 null。
- created 每项 {unit_index,asset_id,media_type,file_count,row_version}，failed 为 FailedItem 数组，remaining 为尚未成功或失败的单元索引。三个计数按正式单元相加等于 planned_asset_count。序列失败只占一个单元，可带首个失败输入索引。retryable_units 只含可恢复范围。
- 批改和删除用对应回执作为 result，修复为 {asset_id,file_id,restored}，正式交付为 {asset_id,source_count}；导入为三个计数，导出为 copied_count、verified_bytes、output_name?。任务查询权限不授予新的写权限。
- Impact 中 affected_results 为下游 ID 数组，references 为完整直接引用位置 {relation,id,name} 数组。blockers 为受控代码数组，如 active_reader、registered_master、file_missing、ownership_unknown、dependency_unavailable。确认摘要覆盖全部目标及影响，不只覆盖显示数量。

## 跨端样例

以下为业务节选，示例内后续域字段仅在真实能力接入后出现。

### 单类型导入

入口将明确选择的文件、拖放项、上传凭据或授权宿主目录转换为同一份清单。目录只列直属文件，无递归或分类选项。单层为空时提示重新选择；同层混合多种拍摄条件的图像按指定类型整体接收。图像和视频混选仍需修正。自然排序仅是默认，最终确认的次序优先。已授权路径示例中的 paths 数组按所列顺序使用，文件名和目录名的默认规则见[导入](import.md#顺序与名称)。

```json
{"media_type":"sequence","name":"Ha 第一晚","source":{"kind":"host_paths","paths":["D:/Lights/001.fit","D:/Lights/002.fit"]},"frame_type":"light","camera_id":1,"capture_fields":{"exposure_s":300}}
```

```json
{"preview_id":"p-1","media_type":"sequence","input_file_count":2,"planned_asset_count":1,"allowed":true,"blockers":[]}
```

```json
{"preview_id":"p-1","idempotency_key":"import-action-1"}
```

```json
{"operation_id":"op-1","status":"completed","created":[{"asset_id":"seq-1","media_type":"sequence","file_count":2,"row_version":1}],"failed":[]}
```

同一清单选择 image 时返回两个各自拥有一份文件的 Asset。再次主动选择 sequence 时建立第二个序列，不返回旧 ID。若清单包含视频则报告不符项，不自动拆批。请求中的路径只用于读取，不作为正式关系。Phase 5 的可选 project_target 按[项目契约](../05_Project/contracts.md)核对。

### 读取与删除

```json
{"asset_id":"seq-1","row_version":1,"total":2,"excluded_count":0,"items":[{"file_id":5,"position":0,"name":"001.fit","excluded":false},{"file_id":"f2","position":1,"name":"002.fit","excluded":false}],"next_cursor":null}
```

```json
{"asset_id":"seq-1","row_version":1,"allowed":true,"managed_file_count":2,"project_references":[{"project_id":"sho","reference_id":"ref-1"}],"binding_count":1,"blockers":[],"confirmation":"<本次确认>"}
```

```json
{"expected_version":1,"confirmation":"<本次确认>","idempotency_key":"delete-action-1"}
```

```json
{"id":"seq-1","deleted":true,"removed_project_references":["ref-1"],"removed_binding_count":1,"cleanup_pending":false}
```

### 批改、导出与核账

~~~json
{"items":[{"asset_id":"a1","expected_version":2},{"asset_id":"a2","expected_version":1}],"changes":{"capture_fields":{"gain":100}},"idempotency_key":"edit-two-1"}
~~~
~~~json
{"operation_id":"op-2","changed":[{"asset_id":"a1","row_version":3}],"unchanged":[{"asset_id":"a2","row_version":1}]}
~~~
~~~json
{"expected_version":2,"destination":"<本次目录凭据>","idempotency_key":"export-1"}
~~~
~~~json
{"kind":"export","idempotency_key":"export-1"}
~~~

## 本轮产品验收

原 AS 系列连同 AS46～AS57 已统一保留在[验收矩阵](acceptance.md#本轮产品验收)。导入与修复另核对 [MC 系列](media_conversion.md#验收计划)。
