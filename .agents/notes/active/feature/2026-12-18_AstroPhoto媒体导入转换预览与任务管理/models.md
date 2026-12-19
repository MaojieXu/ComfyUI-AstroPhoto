# 媒体操作输入、输出与样例

[入口](log.md) · [公共字段与资料](../../refactor/2026-12-16_AstroPhoto整体架构与业务重构/02_Asset/contracts.md) · [协议](interfaces.md) · [任务](tasks.md)

## 来源与导入

| 模型 | 字段 |
|---|---|
| MediaCapabilities | items:[{source_format,media_type,probe,import,internal_format?,representations,limitations}]。import 为 supported、conditional、unsupported。格式支持仍需实际文件预检 |
| Upload | upload_id、size_bytes、expires_at_utc。未接管时可释放，过期回收。文件名在清单中传递 |
| Destination | destination、display_name、expires_at_utc。仅对应本次核实目录 |
| ImportInput | HTTP 的 MediaImportInput 必填 media_type、source；可传资料、设备 ID、historical、order、keep_duplicates、append_to、names、directory_name。设备版本依据由服务预检生成。禁止自报 origin。MCP 使用[平铺来源](interfaces.md#mcp-操作) |
| ImportPlan | preview_id、state、media_type、ignored_count、input_file_count、planned_asset_count、estimated_peak_bytes?、available_bytes?、allowed、blockers、warnings、expires_at_utc?、equipment_basis?、items、total、next_cursor |
| PlanItem | source_index、unit_index、name、asset_name、stored_filename?、duplicate_of?、source_format?、action、internal_format?、estimated_output_bytes?、warnings、blockers，已核实项按需加 conversion_method、pixel_representation、source_bit_depth、linearity |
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

1. 目录仅取直属文件，首次自然排序。显式数组默认按提交顺序，前端默认提交自然排序结果。order 取 natural 或 explicit。重新整理可用 {kind:"plan",preview_id,indices:[…]}，indices 是原计划保留项的非空有序 source_index 子集，每个索引最多一次，不得新增来源。仅同实例同调用者未消费计划可用。重新预检保留项，替代旧计划，不重扫目录。新增来源需重新选择。
   - ignored_count 只计自动忽略的明确非媒体，input_file_count 为实际候选数。能确认同一来源时重复项以 duplicate_of 指向首次索引。明确保留全部重复项才传 keep_duplicates=true，否则按所选索引移除并复检。每个保留项独立占位，不能复用索引制造重复。未决定或仍有异常时不可提交。
   - asset_name 与 stored_filename 展示最终目录名和文件名，受阻项目尚未确定时文件名可空。
2. name 供单个目标使用。多个独立单图或视频用 names:[{source_index,name}] 覆盖默认值，不可和 name 同传。directory_name 只是浏览器提供的来源目录显示名。多项共享其余已填值；不同资料可入库后按 ID 更正。未填名称规则见[导入](import.md)。
3. state=checking 时尚未核实，allowed=false。ready 且 blockers 为空才可提交；blocked 仅供修正。上述 items 是最终顺序的 PlanItem 页，source_index 为该计划内稳定输入索引，unit_index 标识发布单元。action 为 checking、copy、to_fits、blocked。原因采用受控代码，如 unsupported_format、wrong_media_type、unreadable、ambiguous_pixels、insufficient_space。未核实的容量、格式用 null。
4. 新的主动导入必须取得新计划及新键。重试仅指向原操作的失败或未完成单元，unit_indices 非空且去重。需要重新提供来源时给出新 preview_id，按选定原单元顺序匹配完整内容。已登记项不变。重复送达同一重试键不重复调度。

### 库内来源与追加目标

工程方案复用 ImportInput、ImportPlan、受理和按原操作核账。以下三例相互独立，版本来自当前读取。

~~~json
{"media_type":"sequence","name":"Ha 第一晚","source":{"kind":"images","items":[{"asset_id":21,"expected_version":2},{"asset_id":22,"expected_version":1}]}}
~~~
~~~json
{"media_type":"image","name":"Ha 参考帧","source":{"kind":"sequence_frame","asset_id":12,"expected_version":3,"file_id":6}}
~~~
~~~json
{"media_type":"sequence","append_to":{"asset_id":12,"expected_version":3},"source":{"kind":"host_directory","directory":"D:/Lights/Ha"}}
~~~

- images 按给定顺序复制独立 Image；sequence_frame 仅复制所选序列的一帧为 Image。禁止读取视频帧、传裸受管路径或更改源类型。组合和另存分别创建一份素材。来源页用 source_file_id 区分序列文件与视频 frame_index。
- append_to 仅用于已有序列和新增图像清单。禁止同时改名或改目标资料。预检绑定父版本，给出 append_to、before_count、added_count、after_count。planned_asset_count=0。已知配置冲突时 blocked，指出 configuration_conflict 和冲突字段。
- 追加沿用 import 类型，按计划区分回执。AppendReceipt 为 OperationSummary 加 asset_id、added_count、file_count、row_version，未证实的结果可空。下文 created 和单元数等式只适用于新建。成功回执节选如下。

~~~json
{"operation_id":31,"kind":"import","status":"completed","asset_id":12,"added_count":32,"file_count":78,"row_version":4}
~~~

## 任务与恢复模型

本端受理后立即刷新列表，打开任务栏或页面恢复时主动读取。对活动工作快速轮询，空闲时低频发现其他入口任务，隐藏后停止。终态、阻塞和暂停不单独轮询。操作列表与业务失效分开，纯导出不发送 library 变更。真实资料变更按[跨端通知](../../refactor/2026-12-16_AstroPhoto整体架构与业务重构/06_CrossDomain/contracts.md#提交后通知与-ui)重新读取。

| 模型 | 返回 |
|---|---|
| OperationSummary | operation_id、kind、status、phase、processed、total、cancel_requested、cancellable、cleanup_pending、created_at_utc、updated_at_utc、error? |
| OperationPage | Page，items 为 OperationSummary，另含 active_count，为当前实例活动总数，不取页长 |
| OperationDetail | OperationSummary 加 resource_id?、retryable_units、result?。result 为对应种类公开回执的摘要，导入或导出的全量细节由专用入口取得 |
| OperationLookupInput（HTTP） | 首次用 kind、idempotency_key；查重试增加 original_operation_id，见[核账示例](interfaces.md#任务列表与结果未知) |
| ImportReceipt | OperationSummary 加 planned_asset_count、created_count、failed_count、remaining_count、created、failed、remaining、next_cursor。按 unit_index 分页，同一页各单元只出现一次 |
| ExportReceipt | OperationSummary 加 asset_id、file_count、copied_count、verified_bytes、output_name?。只在已证实发布时有输出目录名，不返绝对路径 |
| FailedItem | unit_index、source_index?、code、stage、reason_code、request_id、retryable。不得包含源文件内容 |

- kind、状态转换与恢复按[操作生命周期](tasks.md#状态转换)。phase 为 queued、preparing、copying、converting、verifying、publishing、committing、committed、cleaning 或 finished。processed/total 为当前操作完成的文件数及文件总数，未知总数用 null。error 为 {code,stage,reason_code,request_id} 或 null。
- created 每项 {unit_index,asset_id,media_type,file_count,row_version}，failed 为 FailedItem 数组，remaining 为尚未成功或失败的单元索引。三个计数按正式单元相加等于 planned_asset_count。序列失败只占一个单元，可带首个失败输入索引。retryable_units 只含可恢复范围。
- 删除用对应回执作为 result，修复为 {asset_id,file_id,restored}，正式交付为 {asset_id,source_count}；导入为三个计数，导出为 copied_count、verified_bytes、output_name?。任务查询权限不授予新的写权限。

## 跨端样例

以下为业务节选，示例内后续域字段仅在真实能力接入后出现。

### 单类型导入

入口将明确选择的文件、拖放项、上传凭据或授权宿主目录转换为同一份清单。目录只列直属文件，无递归或分类选项。单层为空时提示重新选择；同层明确含不同配置时，分别建立序列或按独立 Image 导入，在项目目录用引用组织。图像和视频混选仍需修正。自然排序仅是默认，最终确认的次序优先。已授权路径示例中的 paths 数组按所列顺序使用，文件名和目录名的默认规则见[导入](import.md#顺序与名称)。

```json
{"media_type":"sequence","name":"Ha 第一晚","source":{"kind":"host_paths","paths":["D:/Lights/001.fit","D:/Lights/002.fit"]},"frame_type":"light","camera_id":1,"capture_fields":{"exposure_s":300}}
```

```json
{"preview_id":"p-1","state":"ready","media_type":"sequence","input_file_count":2,"planned_asset_count":1,"allowed":true,"blockers":[]}
```

```json
{"preview_id":"p-1","idempotency_key":"import-action-1"}
```

```json
{"operation_id":17,"status":"completed","created":[{"unit_index":0,"asset_id":12,"media_type":"sequence","file_count":2,"row_version":1}],"failed":[]}
```

同一清单选择 image 时返回两个各自拥有一份文件的 Asset。再次主动选择 sequence 时建立第二个序列，不返回旧 ID。若清单包含视频则报告不符项，不自动拆批。请求中的路径只用于读取，不作为正式关系。Phase 5 的可选 project_target 按[项目契约](../../refactor/2026-12-16_AstroPhoto整体架构与业务重构/05_Project/contracts.md)核对。

### 导出与核账

~~~json
{"expected_version":2,"destination":"<本次目录凭据>","idempotency_key":"export-1"}
~~~
~~~json
{"kind":"export","idempotency_key":"export-1"}
~~~

### 同一个操作的两个入口

上述嵌套来源和显式导入键为 HTTP 示例。MCP 调用形状见[产品 Skill 路径](../../refactor/2026-12-16_AstroPhoto整体架构与业务重构/02_Asset/mcp.md)。不同入口分别发起导入会得到不同操作；同一操作可在另一个入口按 operation_id 查询。以下示例接续序列 12。读取和删除示例另见[素材契约](../../refactor/2026-12-16_AstroPhoto整体架构与业务重构/02_Asset/contracts.md#读取与删除)。

~~~json
{"operation_id":17,"kind":"import","status":"queued"}
~~~

工作台或 Agent 得到受理后读取任务，完成时才以 created 中的身份打开素材。下例排除第二帧，位置从 0 起，不能把 2 当成文件 ID。

~~~json
{"asset_id":12,"file_id":6,"expected_version":1,"excluded":true}
~~~
~~~json
{"asset_id":12,"file_id":6,"row_version":2,"excluded":true,"excluded_count":1}
~~~

HTTP 对应 PATCH /assets/12/files/6，正文仅含 expected_version 和 excluded。重读清单传版本 2。若导出，仍交付两份。若用户只要未排除帧，内部读取只交付文件 5。若收到旧版次写入，保留意图并重新读取，不自动修改版本再发。

### 回执判读

| 看到的证据 | 可以报告 | 下一步 |
|---|---|---|
| preview ready | 可提交，未入库 | 对照本次授权范围 |
| Accepted | 已受理 | 按操作号查状态 |
| completed | 读取实际回执后说明数量和对象 | 根据用户意图打开或交接 |
| partial、failed、cancelled | 明确哪些已提交、失败、剩余 | 只在允许且用户要求时重试可恢复单元 |
| 请求中断、unconfirmed | 结果尚未核实 | 按原操作号、提交键或消费计划核账，不自动重放 |
| deleted 且 cleanup_pending | 已从库移除，清理未结束 | 等待核验实际释放空间 |

## 字段误用反例

- 未提供校正状态时按[角色决定](../../refactor/2026-12-16_AstroPhoto整体架构与业务重构/02_Asset/asset.md)初始化。显式 null 仍是未声明，false 是未校正。PATCH 仅发送改动字段，保留合法的 0 和 false。
- source_index 按原清单定位，item_index 按操作明细定位，unit_index 决定一次整体发布。重排和移除后不可假设三者相等。file_id 仅在正式登记后使用。
- status 表达任务结果，phase 表达步骤，cleanup_pending 表达独立清理事实。导出 copied_count 或 output_name 不能单独证明整组已交付。结果未知时只按原记录核验。
