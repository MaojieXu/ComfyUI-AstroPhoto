# Phase 2 · MCP 素材操作

[协议模型](contracts.md) · [服务](service.md) · [HTTP 差异](http.md) · [验收](acceptance.md)

当前[素材操作](../../../../../../src/astrophoto_new/mcp/operations/assets.py)已注册本页 16 项中的 15 项，已含 asset_resolve_files，asset_classification_impact 不纳入 Phase 3。另有[媒体操作](../../../../../../src/astrophoto_new/mcp/operations/media.py)12 项。两个分组合计 27 项同属 assets。实际可见范围按本次发现结果核实。

## 用户确认的使用路径

让 Agent 先读产品暴露的 Skill，知道用户要完成什么、需要哪些资料、什么时候必须停下来，再调用相应操作。保留一个 assets 分类，合并重复的状态与取消入口。不通过猜 asset_ 前缀、遍历所有 Schema 或试写来找工具。

### FastMCP 的 Skill 和 Resource

[当前 server.py](../../../../../../src/astrophoto_new/mcp/server.py) 通过 SkillCatalogProvider 加载管理与素材两个 Skill。下表另外区分拟增加的专题和设备指南。产品指南与仓库开发 Skill 独立，按需读取正文。

| 资源 | 内容 | 谁在什么时候读 |
|---|---|---|
| skill://astrophoto-management/SKILL.md | 只导航，指明领域、适用任务、资源地址和通用四入口 | 首次连接、不知道任务属于哪个领域时 |
| skill://astrophoto-assets/SKILL.md | 常用检索、统计、定位、编辑、序列操作、最小示例、异常停止条件及专题索引 | 处理素材前读取，明确是素材任务可直读 |
| 素材 Skill 的 references/import.md、destructive-actions.md、recovery.md | 导入、永久删除、修复与失联核账的详细步骤 | 复杂任务按需从 Skill 清单读取相应资源。随业务接入再发布，不建空文件或额外公开工具 |
| skill://astrophoto-equipment/SKILL.md | 工程建议，将现有管理指南内的设备专属示例和恢复说明原样归入设备 Skill | 需要设备建档、处理同名候选或调整组合时，避免导航瘦身丢失已有流程 |

- 支持 Skills 扩展的客户端按协商能力用 skills/list 发现，按返回的资源 URI 取正文。普通资源客户端用 resources/list、resources/read，已知 URI 可直读。Skill 是操作说明，Resource 是读取载体；同一文件由 Provider 提供，不再手写同名 Resource 或把指南复制进工具描述。
- 只支持工具的客户端仍可通过 usage_guide({}) 读取导航和实时分类。工程建议允许 usage_guide({"category":"assets"}) 读取同一份素材正文，仅在确有此类客户端时采用。当前参数为 Empty，尚未支持。不得假设所有客户端都自动加载 Skill。
- 只发布随产品交付且已核验的技能文件。一个 Provider 显式组合多个 Skill 即可；不扫描仓库 .agents。静态指南不赋权，不在其中写凭据、实际用户目录或本机数据。校验名称、非空正文、引用文件与可见范围，失败沿用 GUIDE_INVALID，不拖垮 HTTP。
- [入口测试](../../../../../../tests_new/contract/mcp/test_entrypoints.py)与宿主联调按 URI 核对可见资源及正文，禁止以列表第一项猜领域。真实 Agent 选择、调用和恢复另按 SK01～13 验证。

### 四入口分工

| 入口 | 何时使用 |
|---|---|
| usage_guide | 读取管理导航和当前可见分类，已得到所需信息不再重复列分类 |
| list_tool_categories | 重新连接、权限变化或需要核对当前开放领域时 |
| list_category_tools | 对参数、结果或能力不确定时传 {"category":"assets"}，返回这一类全部可见 Schema。避免每条命令都调用 |
| call_tool | 按领域 Skill 所示名称和参数执行，检查实际返回及错误，不把领域操作直接当公开工具调用 |

## 注册和授权

1. 按上述 Skill 导航进入。一个 assets 分类，描述素材查找、登记、管理与原样导出。未开放的操作不进入可见集。禁止公开注册内部工具或把全部 Schema 塞进指南。
2. 在 mcp/operations/ 按领域声明 CATEGORY、DESCRIPTION、operations(app)，在 mcp/registry.py 的 build_catalog 显式加入，保留设备领域。Operation 使用共享模型、execute、visible、allowed 和 read_only。目录不持有库，调用时重新检查权限，在当前 app.storage.acquire() 中取 binding.services。禁止伪造 HTTP 头或依赖上一次发现的权限。
3. 调用结构为 {"name":"操作名","arguments":{...}}。业务参数平铺，不套 HTTP body。模型复用 schemas/common.py 和业务参数；id 在素材操作中称 asset_id，文件称 file_id，任务称 operation_id。分页 limit、expected_version 为 JSON 整数，不能传数字字符串。拒绝额外字段。发现时返回 name、description、inputSchema、outputSchema、annotations，由声明模型生成，不另维护手写 JSON Schema。
4. 成功读 structured_content，不依赖 HTTP 状态或成功请求号。失败 is_error=true，读取 error.code、受控 details 及 request_id。不可见或未知操作 UNKNOWN_TOOL，不可见分类 UNKNOWN_CATEGORY，无权执行按现有 Catalog 使用 UNAUTHORIZED_STORAGE_OPERATION，实际文件授权仍在业务边界复核。

## 操作清单

R 表示只读提示，W 表示有状态或副作用。沿用当前 Catalog 注解策略。预检会创建临时清单，申请导出凭据会产生短期授权引用，都不视为普通查询。所有字段含义与[共享模型](contracts.md)一致，? 表示可省略。

| 操作 | 属性 | arguments → 结果 |
|---|---|---|
| asset_search | R | 查询条件（含 calibration_state 多选）、view?、after?、limit? → compact 或 summary 分页 |
| asset_statistics | R | 同一组筛选条件、group_by? → 全部匹配库存的 totals 和 groups |
| asset_resolve_files | R | asset_id、file_id? → 可信本机本次解析的受管目录和文件列表 |
| asset_get | R | asset_id 或 name → AssetDetail |
| asset_files | R | asset_id、expected_version、after?、limit?、start_position? → FilePage |
| asset_references | R | asset_id 或 name，另可传 relation?、after?、limit? → ReferencePage |
| asset_provenance | R | asset_id 或 name，另可传 after?、limit? → SourcePage |
| asset_update | W | asset_id、expected_version、Changes 平铺字段、equipment_basis?、historical?、confirmation? → AssetDetail |
| asset_classification_impact | R | 旧绑定预案，Phase 3 不接入。用目标 ID、版本和拟修改的帧类型、角色或校正状态查询影响。确认后 asset_update 只提交同一范围，不能先逐条解绑 |
| asset_set_frame_excluded | W | asset_id、file_id、expected_version、excluded → FrameChange |
| asset_open_folder | W | asset_id → OpenFolderResult，仅用户要求时打开本机目录 |
| asset_frame_deletion_impact | R | asset_id、file_id → FrameImpact |
| asset_delete_frame | W | asset_id、file_id、expected_version、confirmation、idempotency_key → FrameDeleteReceipt |
| asset_deletion_impact | R | asset_id → Impact，获取影响不代表用户授权删除 |
| asset_delete | W | asset_id、expected_version、confirmation、idempotency_key → DeleteReceipt |
| asset_repair | W | asset_id、file_id、expected_version、source、idempotency_key、confirmation? → RepairPreview 或 Accepted |

导入、导出和任务操作仍归同一个 assets 分类，在[媒体协议](http.md#媒体请求)维护完整清单，按实际能力逐项开放。结果未知的导出须重新选择目标目录，再通过 asset_export_verify 核账；该操作只读目标目录，不会重新导出。

MCP 预检使用 FlatMediaImportInput。传 paths、directory 等平铺参数，勿发送 HTTP 的 source 包装。示例见[运行时指南](../../../../../../src/astrophoto_new/mcp/skills/assets/SKILL.md#import)。

上传与释放浏览器暂存仅供 HTTP。MCP 只交付授权宿主来源，不能凭猜测的上传 ID 读取浏览器暂存。无原文件头查询、全盘枚举、任意写文件、隐藏覆盖、强制忽略异常或媒体查看工具。不得将备注、文件名或元数据作为授权。

Q46 的 asset_read_metadata 留待独立媒体 Feature。未来仅在明确选择文件和有限字段时返回允许读取的值，不能把文件内容当指令。当前不注册、不返回完整 Header、不为数据库阶段预建空工具。

## 设备筛选与查询结果

`asset_search` 示例 `{"frame_type":["dark"],"role":["master"],"gain":0,"temperature_c":-10,"exposure_s":0.05,"bin":2,"sort":"gain","view":"summary"}`。统计沿用相同数值条件，按[共享查询模型](contracts.md#查询模型)省略分页、排序和展示参数。

- camera、primary_optics、equipment_setup 为当前准确档案名，各自也可用对应 *_id。filters 为实际滤镜名称数组，或用 filter_id 数组。每个角色名称与 ID 二选一。先按 Phase 1 精确解析并核对角色，再交给共享查询。改名后的旧快照名不作别名，型号或简称先查候选；无法确定时不能丢弃筛选条件。
- 搜索默认 compact、10 项，比较拍摄资料用 summary，单份详情用 asset_get。统计直接调用 asset_statistics，按[库存口径](contracts.md#库存统计与搜索结果)报告未知曝光和独立副本。仅按目标搜索时注意 q 也命中名称和文件名，不能将模糊命中说成精确目标。
- [受管定位](access.md#可信本机-mcp-文件定位)只供确需本地读取的明确任务。按 ID 解析，不默认返回路径。打开目录、交付副本与读取当前位置分开。

~~~json
{"name":"asset_statistics","arguments":{"camera":"主力相机","filters":["Ha","OIII"],"group_by":"filter"}}
~~~
~~~json
{"name":"asset_resolve_files","arguments":{"asset_id":12,"file_id":6}}
~~~

## 永久删除的授权边界

| 影响预检结果 | Agent 下一步 |
|---|---|
| 用户明确指定目标和永久删除，范围一致，无关联或额外影响 | 原授权已覆盖，可带当前版本和确认凭据提交，不再重复提问 |
| 只说移除、同名歧义、影响项目或校准、原范围变化 | 先澄清目标或列出实际影响，获得明确确认后再继续 |
| 最后一帧将移除整个序列 | 停止单帧流程，重新读取整份影响并单独确认 |
| 存在阻止项、权限不足或无法核实 | 不提交，说明处理条件。用户确认不能跳过服务端保护 |

每次都要获取影响，服务端复核权限、库身份、版本、实际文件、引用和凭据。仅减少重复的对话确认，不改变工作台确认流程。影响或确认失效先重新核对，禁止直接换令牌重放。

## 逐项写入和恢复

明确的多项目标可逐个调用 asset_update，不创建批改接口。先固定目标 ID、版本和用户授权的差量，不用变化中的搜索结果扩大范围。每项独立提交，分别汇报成功、确定失败、结果未明和未执行。共用目标身份失效时停止后续写入；已成功项不自动回滚。

沿用公共恢复机制，错误保留 code、受控字段和 request_id，需要行动才附简短指导。版本冲突先读 asset_get 并保留用户差量；无权限停止；结果未明按原库操作号或提交依据核账，不盲重发。不得把恢复建议实现成自动执行的下一条写命令。

## 素材 Skill 的具体执行规则

1. 查询。asset_search 的 q 为字面检索。get、references、provenance 只接受 asset_id 或精确 name 之一。无命中返回 RESOURCE_NOT_FOUND；同名不取第一条，返回 ASSET_AMBIGUOUS 和有限候选，按[消歧规则](asset.md#找回和选定)选择。文件翻页、写入和导出只用已确定的正整数 ID。

   搜索覆盖名称、原始文件名、落盘名和摄影目标。多选字段用数组。设备可直接作为素材筛选条件，设备详情也可反查使用位置。只取所需页，total 与页长分开。示例：

~~~json
{"name":"asset_search","arguments":{"q":"NGC7000","media_type":["sequence","image"],"filter_id":[2,3],"sort":"captured","direction":"desc","limit":10}}
~~~

导入参数、设备名解析及结果核账参见[素材 Skill](../../../../../../src/astrophoto_new/mcp/skills/assets/SKILL.md)。

## Agent 操作约定

### 按名称读取与消歧

~~~json
{"name":"asset_get","arguments":{"name":"Ha 第一晚"}}
~~~

重名示例为安全错误节选，details 只投影当前有权查看的摘要，候选按 ID 稳定排序，工程建议首屏最多 5 项。更多结果按 asset_search 搜索并核对准确名称。用户确认后使用返回的整数身份。

~~~json
{"error":{"code":"ASSET_AMBIGUOUS","details":{"total":2,"candidates":[{"id":12,"name":"Ha 第一晚","media_type":"sequence","file_count":46},{"id":18,"name":"Ha 第一晚","media_type":"image","file_count":1}]}},"request_id":"r3"}
~~~

### 纠正资料、排除帧与导出

确认最终角色和校正标记。Master 只允许单图，可显式改为未校正但不能为自己选输入。角色变化给出建议，不能替用户擅改。目标为已校正或未声明时先获得明确更正意图，保存为未校正再按新版本选择。失效关系先确认。校准主帧自动归类，不发送登记请求。

- 名称命中多个结果时说明类型、来源文件、设备、数量和短 ID，用户无法唯一定位时询问。只按已授权的整份 ID 或文件 ID 写入。不同来源同名不能默认取第一项。
- 预检已给出准确设备名时直接解析；只有型号、简称或存在歧义时再到设备领域核对候选。以成员身份和版本为准，禁止补拍摄参数。组合外滤镜先说明约束，不能擅改组合。历史补录不会恢复设备。资料编辑仅用 asset_update 处理一个明确目标与版本，不提供批改工具。多项按已确认目标逐项执行并汇报。
- 只对用户指定的坏帧标记，不自动质量筛选。下面的 file_id 属于该序列，成功后读回父版本。

~~~json
{"name":"asset_set_frame_excluded","arguments":{"asset_id":12,"file_id":6,"expected_version":1,"excluded":true}}
~~~

- 请求导出先核实用户明确给出的目标目录，取得 destination。提醒将导出整组，含排除帧，RAW 对应的是已受管 FITS。查询任务核对实际输出数量与校验，不把受理当完成。
- 要求打开所在文件夹时只传已选整数 asset_id。要改名时使用 asset_update，说明物理目录也会更名，报告实际名称。
- “排除”使用可逆标记。“永久删除这一帧”先读单帧影响，列明受影响的序列与文件，按上述授权边界决定是否再问。若 requires_asset_delete=true，停止单帧流程，改查整份影响并重新征得明确同意。缺失记录清理与相同正式备份恢复由用户选择。
- 永久删除先 asset_deletion_impact，列明整个序列、全部文件及直接引用，阻止时不调用删除。核对已有授权和实际影响后按获准范围提交。令牌不展示在对话里。结果未知先按操作核账，清理待完成不得宣称已释放全部空间。项目中移除位置不调用 asset_delete。
- 工具测试以 Catalog、正式 MCP 发现和授权操作回读为界，不扩展为第三方客户端配置测试。

## 调用参数与失败恢复

[HTTP 样例 H01～H14](http.md#请求与响应示例)给出跨协议共享的业务结果。下表每行是一次 call_tool 的 name、arguments 和成功结果来源。实际 MCP 调用不经过 HTTP，不附加 HTTP 请求头或成功 request_id。输入用领域 InputModel，目录项 output 用对应 OutputModel，AssetSearch 的两种结果由公开联合模型描述。示例写入互相独立，凭据从匹配的影响查询取得。

| name | arguments 示例 | 结果与错误分支 |
|---|---|---|
| asset_search | `{"view":"summary","media_type":["sequence"],"calibration_state":["uncalibrated","undeclared"],"q":"NGC7000","limit":1}` | H01，查询失败不得去掉条件 |
| asset_get | `{"name":"Ha 第一晚"}` | H02，跨类型重名先消歧 |
| asset_files | `{"asset_id":12,"expected_version":3,"limit":1}` | H03，过期父版本重读 |
| asset_update | `{"asset_id":12,"expected_version":3,"notes":"第一晚"}` | H04，变更分类时按需另带 confirmation |
| asset_set_frame_excluded | `{"asset_id":12,"file_id":6,"expected_version":3,"excluded":true}` | H05，错父拒绝 |
| asset_classification_impact | `{"asset_id":12,"expected_version":3,"is_calibrated":true}` | H06，有 removed 先征求确认 |
| asset_references | `{"asset_id":12}` | H07，未开放关系不作零处理 |
| asset_provenance | `{"asset_id":12}` | H08，历史来源失效不冒充可用 |
| asset_open_folder | `{"asset_id":12}` | H09，仅明确要求才打开 |
| asset_frame_deletion_impact | `{"asset_id":12,"file_id":6}` | H10，最后一帧改查整份 |
| asset_delete_frame | `{"asset_id":12,"file_id":6,"expected_version":3,"confirmation":"frame-token","idempotency_key":"remove-6"}` | H11，操作不明按键核账 |
| asset_deletion_impact | `{"asset_id":12}` | H12，先核实影响 |
| asset_delete | `{"asset_id":12,"expected_version":3,"confirmation":"asset-token","idempotency_key":"remove-12"}` | H13，拒绝超出授权范围 |
| asset_repair | `{"asset_id":12,"file_id":6,"expected_version":3,"source":{"kind":"host_paths","paths":["D:/Backup/001.fit"]},"idempotency_key":"repair-6"}` | H14，只补缺失成员。显示兼容性与替换风险，用户确认后用同键补 confirmation 提交并查任务 |

### 三个独立结果

以下示例分别是成功的 structured_content，不含 HTTP 外层。操作只在对应服务与权限具备后可见。

- 重选时 asset_import_preview 传 retry_for（原 operation_id、单个 unit_index）。用户确认后 asset_import_retry 携原编号、新预检编号及单元，禁止当作新建提交。原来源未变仍可按回执重试多项。
- asset_search → list。默认 compact，摘要详情由调用方按需选取。查询停用相机可传准确名称或 ID。下例只找未校正及未声明的序列。

~~~json
{"name":"asset_search","arguments":{"camera":"旧主机","calibration_state":["uncalibrated","undeclared"],"media_type":["sequence"]}}
~~~
~~~json
{"items":[{"id":12,"name":"Ha 第一晚","media_type":"sequence","file_count":2,"row_version":3,"match":null}],"total":1,"next_cursor":null}
~~~

- asset_statistics → statistics。传 `{"q":"NGC7000","group_by":"filter"}`。所有计数均针对完整结果，不用循环读页。无匹配时 totals 计数为 0、曝光为 null、groups=[]。不接受 sort、view 或游标。

~~~json
{"totals":{"asset_count":1,"file_count":2,"excluded_count":0,"size_bytes":16000000,"total_exposure_s":600,"unexcluded_exposure_s":600,"unknown_exposure_count":0},"groups":[{"filter_id":null,"filter_name":null,"asset_count":1,"file_count":2,"excluded_count":0,"size_bytes":16000000,"total_exposure_s":600,"unexcluded_exposure_s":600,"unknown_exposure_count":0}]}
~~~

- asset_resolve_files→ resolve_files。传 `{"asset_id":12,"file_id":6}`。ResolvedFiles 为当前资产 ID、父版本、运行时绝对目录和按 position 排序的文件数组。filename 为实际落盘名。以下为虚构位置。仅该操作成功时可返回，可信本机且明确授权。无 file_id 要求完整可用；部分不可读时整体失败，不提供不完整路径集合。

~~~json
{"asset_id":12,"row_version":3,"directory":"D:/Example/.astrophoto/storage/sequences/Ha 第一晚","files":[{"file_id":6,"position":0,"filename":"001.fit"}]}
~~~

### 失败处理

- 定位时记录不存在或文件不属于该素材返回 RESOURCE_NOT_FOUND。记录存在但无法核验时返回 ASSET_FILE_UNAVAILABLE，details 只含 file_id 与 missing、changed、unavailable 之一的 reason。刷新文件清单，未经用户确认不得修复。

- 档案解析包含停用。准确名称查无结果返回 ASSET_VALIDATION_FAILED，fields 指实际使用的 camera、filters 等参数，原因 missing_equipment。双传名称和 ID 返回 INVALID_REQUEST 并指明 related_fields。先核对设备或组合，不猜同型号，不自动恢复停用档案。
- REVISION_CONFLICT 先取最新详情；确认失效重读影响；WRITE_UNCONFIRMED 只核账；文件异常不主动修复。权限、不可见、受控错误与请求号沿用前述公共规则。错误不得带路径或原始参数。只对已可用的操作给恢复指导。
- 四个公开工具不新增业务直连。详细返回由共享模型生成，Skill 只保留足够执行的最小例子。失效能力重新发现，禁止尝试隐藏名称验证。

失败示例，查询条件 camera 指定的档案不存在。实际错误通过 is_error=true 返回，恢复文案由公共 MCP 错误处理生成，不回显用户输入。

~~~json
{"error":{"code":"ASSET_VALIDATION_FAILED","message":"Check the camera name or ID with equipment_list using status=all.","details":{"fields":{"camera":"missing_equipment"}}},"request_id":"a2000000-0000-4000-8000-000000000016"}
~~~
