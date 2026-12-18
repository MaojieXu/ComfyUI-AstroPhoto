# 素材 HTTP、MCP 与验收

[模型](asset.md) · [序列](sequence.md) · [导入](import.md) · [文件](storage.md) · [媒体](media_conversion.md) · [正式结果](access.md)

## HTTP 契约

前缀 `/astrophoto/v1`。非空字符串 ID、正整数版本、稳定游标分页。素材 ID 与受管文件 ID 不可互换。项目引用和会话归属始终面向整份素材。

| 方法与路径 | 业务输入 | 返回 |
|---|---|---|
| GET /assets | media_type、q、project_id、capture_session_id、frame_type、role、origin、camera_id、equipment_setup_id、filter_id、时间范围、排序及游标 | 200，items、total、next_cursor。若序列内文件名命中，列所属序列和定位信息 |
| GET /assets/{id} | Asset ID | 200，资料、row_version、file_count、可读状态。Sequence 有组级参数和绑定 |
| GET /assets/{id}/files | after、limit、expected_version | 200，有序 file_id、position、显示名、技术表示和可读状态。仅供定位和读取 |
| PATCH /assets/{id} | expected_version 和明确的可编辑字段 | 200，最新资料。省略保留，null 清空可选字段，不写物理文件 |
| POST /assets/batch-update | 明确的 Asset ID、各自版本及 changes | 200，实际变更项。按[跨端操作](../06_CrossDomain/contracts.md)执行 |
| GET /assets/{id}/references | 引用范围、游标 | 200，直接项目位置、会话、校准和来源依据 |
| GET /assets/{id}/deletion-impact | 目标 ID | 200，实际影响、阻止原因、允许时的确认凭据 |
| DELETE /assets/{id} | expected_version、confirmation、idempotency_key | 200，删除和清理回执。三种类型均指永久删除 |
| GET /media/capabilities | 只读 | 200，当前解码、转换、预览及视频读取能力 |
| POST /asset-imports/preview | 必填 media_type，source 明确授权的文件清单，其他字段可选 | 200，形式、输入项、预计容量、是否可提交和阻止原因 |
| POST /asset-imports | preview_id、idempotency_key 及已确认的目标依据 | 202，operation_id。主动再次导入用新操作 |
| GET /asset-imports/{id} | operation_id | 200，状态及逐项登记、关联、失败和剩余范围 |
| POST /asset-imports/{id}/retry | 失败范围和重试凭据 | 202，仅接续本次未完成步骤 |
| POST /asset-imports/{id}/cancel | 操作 ID | 202，请求取消，仍需查询最终结果 |

### 单类型导入

```json
{"media_type":"sequence","name":"Ha 第一晚","source":{"kind":"host_paths","paths":["D:/Lights/001.fit","D:/Lights/002.fit"]},"frame_type":"light","camera_id":"camera-a","capture_fields":{"exposure_s":300}}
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

同一清单选择 image 时返回两个各自拥有一份文件的 Asset。再次主动选择 sequence 时建立第二个序列，不返回旧 ID。若清单包含视频则报告不符项，不自动拆批。请求中的路径只用于读取，不作为正式关系。可选 project_target 按[项目契约](../05_Project/contracts.md)核对。

### 读取与删除

```json
{"asset_id":"seq-1","row_version":1,"total":2,"items":[{"file_id":"f1","position":0,"name":"001.fit"},{"file_id":"f2","position":1,"name":"002.fit"}],"next_cursor":null}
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

404 目标不存在，409 版本、占用、文件身份、确认或同键不同请求冲突，422 类型不符、清单为空或结构无效。文件读取失败与提交未知按公共错误目录报告阶段及 request_id。实际输出不能由客户端自行声明已完成。

## MCP 工具

| 工具 | 职责 |
|---|---|
| asset_search、asset_get、asset_files | 按素材及版本查询，按文件顺序定位预览 |
| asset_update、asset_batch_update | 仅写用户或 Agent 明确给出的素材字段 |
| asset_references、asset_deletion_impact、asset_delete | 查看引用、核对整份删除和清理结果 |
| media_capabilities、asset_import_preview、asset_import_commit | 核实能力、单类型预检与明确提交 |
| asset_import_status、asset_import_retry、asset_import_cancel | 回读、恢复和取消本次操作 |
| asset_provenance | 只查询已知直接来源 |

工具参数与上表一致。Agent 需要两套 Flat 时，按用户给出的两份清单各提交一次 sequence，分别按设备和用途查主帧并写入对应序列。要从项目去掉一项，用 project_remove_node。要永久删除整组，展示全部受管帧数及引用，明确确认后才调用 asset_delete。歧义先澄清。

## 验收计划

均为计划，未执行。保留历史编号以便定位，验收以本页现行内容为准。

| 编号 | 通过条件 |
|---|---|
| AS01 | Image 独立入库，按 ID 可读取、预览并引用 |
| AS02 | 46 份文件按 Sequence 导入，只出现一个 46 帧序列，单图数量不变 |
| AS03 | 同一清单主动导入两次，两个序列和全部文件身份独立，编辑和删除互不影响 |
| AS05 | 仅一帧也可显式登记为序列，不自动改类 |
| AS07 | Image、Sequence、Video 每次只收所选类型，混入不符输入不拆批、不发布 |
| AS08 | 浏览和分页不改变文件顺序，缺失帧保留定位信息 |
| AS12 | 46 和 32 张分两次导入，参数、会话与 Flat 独立 |
| AS13 | 同键同请求重试回读原任务，同键不同请求冲突 |
| AS17 | 同名文件不覆盖，改名或内容相同也不阻止新导入 |
| AS21 | 两个独立请求并发写同内容，各自登记并保护正式位置 |
| AS22 | 来源读取中变化使本次预检失效 |
| AS23 | 修复按目标文件身份和正式内容校验，不能用修复覆盖不同数据 |
| AS24 | 序列部分转换失败不暴露残组，批量单图报告实际成功项与重试范围 |
| AS28 | 从 SHO 移除引用后 HOO、素材与全部受管帧保留 |
| AS29 | 解除会话仅影响明确的素材 |
| AS30 | 删除前列明项目和所有自有文件，引用变化使旧确认失效 |
| AS31 | 必要读取占用阻止永久删除 |
| AS32 | 受保护主帧先解绑、取消登记，删除普通序列不删除主帧 |
| AS33 | 删除输入保留已保存结果和可核实的直接来源 |
| AS34 | 永久删除只清该 ID 的受管文件，不访问或清理外部原件 |
| AS35 | 已提交清理失败时报告待清理，不重复删 |
| AS36 | 中途失败按意图恢复，不静默丢帧或覆盖新文件 |
| AS37 | Video 独立登记，预览不生成资产 |
| AS39 | 正式提帧产生独立单图并保留实际视频来源，不改变录像 |
| AS42 | 文件搜索可定位序列帧，单图列表只列真实 Image |
| AS44 | UI、MCP、HTTP 的身份、排序、数量、回执一致 |
| AS45 | 明确区分移除项目位置和永久删除素材 |
