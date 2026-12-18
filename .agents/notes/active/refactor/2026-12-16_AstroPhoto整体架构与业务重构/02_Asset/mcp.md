# Phase 2 · MCP 素材操作

[协议模型](contracts.md) · [服务](service.md) · [HTTP 差异](http.md) · [验收](acceptance.md)

## 注册和授权

1. 沿用 usage_guide → list_tool_categories → list_category_tools({"category":"assets"}) → call_tool。一个 assets 分类，描述素材查找、登记、管理与原样导出。未开放的操作不进入可见集。禁止公开注册内部工具或把全部 Schema 塞进指南。
2. 在 mcp/operations/ 按领域声明 CATEGORY、DESCRIPTION、operations(app)，在 mcp/registry.py 的 build_catalog 显式加入，保留设备领域。Operation 使用共享模型、execute、visible、allowed 和 read_only。目录不持有库，调用时重新检查权限，在当前 app.storage.acquire() 中取 binding.services。禁止伪造 HTTP 头或依赖上一次发现的权限。
3. 调用结构为 {"name":"操作名","arguments":{...}}。业务参数平铺，不套 HTTP body。模型复用 schemas/common.py 和业务参数；id 在素材操作中称 asset_id，文件称 file_id，任务称 operation_id。分页 limit、expected_version 为 JSON 整数，不能传数字字符串。拒绝额外字段。发现时返回 name、description、inputSchema、outputSchema、annotations，由声明模型生成，不另维护手写 JSON Schema。
4. 成功读 structured_content，不依赖 HTTP 状态或成功请求号。失败 is_error=true，读取 error.code、受控 details 及 request_id。不可见或未知操作 UNKNOWN_TOOL，不可见分类 UNKNOWN_CATEGORY，无权执行按现有 Catalog 使用 UNAUTHORIZED_STORAGE_OPERATION，实际文件授权仍在业务边界复核。

## 操作清单

R 表示只读提示，W 表示有状态或副作用。沿用当前 Catalog 注解策略。预检会创建临时清单，申请导出凭据会产生短期授权引用，都不视为普通查询。所有字段含义与[共享模型](contracts.md)一致，? 表示可省略。

| 操作 | 属性 | arguments → 结果 |
|---|---|---|
| media_capabilities | R | {} → MediaCapabilities |
| asset_search | R | AssetQuery → AssetPage |
| asset_get | R | asset_id → AssetDetail |
| asset_files | R | asset_id、expected_version、after?、limit?、start_position? → FilePage |
| asset_references | R | asset_id、relation?、after?、limit? → ReferencePage |
| asset_provenance | R | asset_id、after?、limit? → SourcePage |
| asset_update | W | asset_id、expected_version、Changes 的字段 → AssetDetail |
| asset_batch_update | W | items、changes、idempotency_key → BatchReceipt |
| asset_set_frame_excluded | W | asset_id、file_id、expected_version、excluded → FrameChange |
| asset_deletion_impact | R | asset_id → Impact，获取影响不代表用户授权删除 |
| asset_delete | W | asset_id、expected_version、confirmation、idempotency_key → DeleteReceipt |
| asset_repair | W | asset_id、file_id、expected_version、source、idempotency_key → Accepted |
| asset_import_preview | W | ImportInput → ImportPlan，只核对明确授权来源，不登记 |
| asset_import_plan | R | preview_id、after?、limit? → ImportPlan |
| asset_import_commit | W | preview_id、idempotency_key → Accepted |
| asset_import_status | R | operation_id、after?、limit? → ImportReceipt |
| asset_import_retry | W | operation_id、unit_indices、idempotency_key、preview_id? → Accepted |
| asset_import_cancel | W | operation_id → CancelReceipt |
| asset_export_destination | W | directory → Destination，仅限用户指定的可写目录 |
| asset_export | W | asset_id、expected_version、destination、idempotency_key → Accepted |
| asset_export_status | R | operation_id → ExportReceipt |
| asset_export_cancel | W | operation_id → CancelReceipt |
| asset_operation_list | R | kind?、view?、after?、limit? → OperationPage |
| asset_operation_get | R | operation_id → OperationDetail |
| asset_operation_lookup | R | kind、idempotency_key → OperationDetail |

上传与释放浏览器暂存仅供 HTTP。MCP 只交付授权宿主来源，不能凭猜测的上传 ID 读取浏览器暂存。无原文件头查询、全盘枚举、任意写文件、隐藏覆盖、强制忽略异常或媒体查看工具。不得将备注、文件名或元数据作为授权。

## Agent 操作约定

### 将明确的文件夹登记为一份序列

用户指定「把 D:/Lights/Ha 的直属图像作为一组，记每帧 300 秒」。读取能力后预检。只读指定层，不能递归按目录分组或按曝光拆分。

~~~json
{"name":"asset_import_preview","arguments":{"media_type":"sequence","source":{"kind":"host_directory","directory":"D:/Lights/Ha"},"frame_type":"light","role":"capture","capture_fields":{"exposure_s":300}}}
~~~

checking 时按 preview_id 读取，明确文件数、顺序、空间、转换、资料、阻止项。混入视频时退回更正，不能替用户丢弃；不同滤镜的图像不会自动归类。确认实际范围在授权内后执行。以下短 ID 仅示意。

~~~json
{"name":"asset_import_commit","arguments":{"preview_id":"p-1","idempotency_key":"import-action-1"}}
~~~

读取 operation_id 后按 asset_import_status 核实 created 和失败范围。完成后用 asset_get、asset_files 核对 ID、文件数和顺序。丢失受理响应时先 asset_operation_lookup，禁止换键盲重发。用户再次主动导入才用新预检和新键。部分成功时只重试原失败单元，不能把序列拆成单图。

### 纠正资料、排除帧与导出

- 名称命中多个结果时说明类型、来源文件、设备、数量和短 ID，用户无法唯一定位时询问。只按已授权的整份 ID 或文件 ID 写入。不同来源同名不能默认取第一项。
- 需要绑定设备时先在设备分类发现并读取候选。以成员身份和版本为准，禁止补拍摄参数。组合外滤镜先说明约束，不能擅改组合。历史补录不会恢复设备。批改先说明选中的 ID、数量和变化字段。
- 只对用户指定的坏帧标记，不自动质量筛选。下面的 file_id 属于该序列，成功后读回父版本。

~~~json
{"name":"asset_set_frame_excluded","arguments":{"asset_id":"seq-1","file_id":"f2","expected_version":1,"excluded":true}}
~~~

- 请求导出先核实用户明确给出的目标目录，取得 destination。提醒将导出整组，含排除帧，RAW 对应的是已受管 FITS。查询任务核对实际输出数量与校验，不把受理当完成。
- 永久删除先 asset_deletion_impact，列明整个序列、全部文件及直接引用，阻止时不调用删除。明确确认后按原范围提交。令牌不展示在对话里。结果未知先按操作核账，清理待完成不得宣称已释放全部空间。项目中移除位置不调用 asset_delete。
- 工具测试以 Catalog、正式 MCP 发现和授权操作回读为界，不扩展为第三方客户端配置测试。
