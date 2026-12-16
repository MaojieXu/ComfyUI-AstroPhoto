# 素材、导入、项目与校准错误事件

以下是 Git HEAD `021b175a` 工作树的静态分支清单与拟议接入点。源码根为 `astrophoto/assets/`，界面根为 `frontend/src/features/assets/`。未启动宿主、未写 SQLite、未执行测试。检查范围包括 library、groups、projects、catalog、imports、direct_imports、FITS 素材读取及 `storage/import_planner.py`。公共任务调度、节点执行、设置和位置管理分别见对应清单。

## 现状、拟议写入和离线提示

- **H** 指错误越出 HTTP 入口。当前 `astrophoto/api/dispatch.py` 对失败请求记录 `http.request` 和通用协议阶段，部分错误响应已有 `request_id`、`error.event_id`。素材 `LibraryError.vue` 交给 `useIssueNotice` 的主要内容是错误码、细节和重试函数，缺少业务阶段和关联号。直接用 API 的 MCP 调用共享同一业务落点。
- **R** 指 HTTP 受理或读取成功，业务错误在回执、批量子项或资源可用性结果中。当前普通 HTTP 事件不能解释子项，导入有业务回执与任务事件，直传有独立回执，部分错误仅保存码。**W** 指内部 warning 或仅保留待恢复状态，当前缺少对应业务诊断或独立提示。
- 表内阶段和原因均为**拟议**。同步单项由拥有事实的服务生成脱敏摘要，HTTP 记录一次主事件并透出摘要；有部分成功、回执、后台或清理故障时由业务边界记录一次主事件，HTTP/任务重复转述关联原因事件。异步导入与直传复用任务的 `operation.*` 及原始来源，逐项错误保持可定位。读取已有错误回执、成功重放及无变化轮询保持静默。对确已稳定复现的不可用状态，记录首次观察或原因变化，并以同一安全摘要持续呈现。
- 每行适用同一离线验收。诊断写入可用时能在 SQLite 按错误码和可用编号回查。诊断关闭、拒收、无事件号、有号尚未提交或浏览器隔离时，用户仍可从当前异常、业务回执或本地失败检测直接**显示并复制**操作、阶段、原因、已知结果、可用关联号。多项错误显示计数及有界逐项详情。用户填写的名称、路径、备注、令牌、原始请求或异常、设备快照均不进入普通日志与可复制排查摘要。UUID 仅保存已生成且校验过的编号，数量和允许值使用白名单。
- 除特别注明，H 的建议关联为 `request_id` 与当下可用业务 ID。表内 R/W 的作业问题带 `operation_id`，文件问题加合法 `entry_id` 或条目序号，附后续发现的资源 ID。浏览器没有服务端回执时保留实际可见请求号及前端关联号。测试列均为待执行的定向验证。

## 素材库、分组和 FITS

| 项 | 触发与源码 | 当前出口 | 拟议阶段、原因及安全证据 | 定向验证 |
| --- | --- | --- | --- | --- |
| L01 | 列表、明细或批量 ID 查不到素材，或筛选游标对应版本已失效。 `library/queries.py::asset/location`、`library/service.py::assets_by_ids`、`pagination.py::page` | H，`ASSET_NOT_FOUND` / `REVISION_CONFLICT` | 查询/翻页，`asset_missing` / `stale_cursor`，ID、视图与游标是否存在 | 删除后刷新；翻页前改记录 |
| L02 | 指定分组不存在或无目录。 `library/queries.py::collection_folder`、`groups/writes.py` | H，`ASSET_NOT_FOUND` / `SOURCE_NOT_FOUND` / `INVALID_LIBRARY_REFERENCE` | 加载分组/校验写入目标，`group_missing` / `folder_unassigned` / `group_reference_invalid`，group ID | 删组、构造无目录组、错误成员引用 |
| L03 | 位置解析失败或内容相对登记身份已变，操作系统无法访问。 `library/service.py::_check_availability` | R，`available=false, reason`；列表可能过滤或仅标不可用 | 检查素材，区分位置不可用、文件缺失、读取失败、身份变化，素材 ID、位置 ID | 卸载位置、移走/替换文件、拒绝读取并重复刷新 |
| L04 | 资产更新时设备关联缺失、类型错误、历史关系不合规则，普通图像用了 master 属性或角色不合规。 `library/service.py::_check_asset_links/update_asset/_validate_image_role` | H，`INVALID_LIBRARY_REFERENCE` / `INVALID_CALIBRATION_MASTER` / `INVALID_REQUEST` | 更新属性/校验引用，引用类别、字段枚举、资产与有效引用 ID | 逐项替换关联与角色；保留历史已合法关系 |
| L05 | 按名批量选择失败：无名称登记、名称映射的底层资源丢失、类型不匹配、选择组合不合法、文件名无匹配或多条。 `library/batch.py`、`library/named.py` | H 或 R，`LIBRARY_RECORD_NOT_FOUND`、`RECOVERY_REQUIRED`、`INVALID_ASSET_TYPE`、`INVALID_REQUEST`、`FILE_NOT_FOUND`、`AMBIGUOUS_PATH`；子项只有码及细节 | 解析批量选择，区分名称未登记、映射损坏、类型、组合、文件缺失/歧义。只用序号、匹配数量和已知 ID，禁止复制 `details.paths` | 混合一成功一失败，重查子项事件与复制 |
| L06 | 批量更新或预设错误：共享 patch 带版本、成员 patch 无效，无法使用预设的资源类型，预设不存在、相机不匹配。 `library/batch.py::batch_edit/apply_preset` | H/R，`INVALID_REQUEST`、`INVALID_ASSET_TYPE`、`LIBRARY_RECORD_NOT_FOUND`、`CAMERA_MISMATCH` | 校验批改/应用预设，字段、资源类型、预设及相机 ID、失败项序号 | 组合部分成功、相机错配、未知预设 |
| L07 | 删除范围与登记类型不一致、影响 token 缺失或旧、目标版本已变、多条登记持有同一资源。 `library/{deletion_impact,managed_queries,managed_delete,named}.py` | H，`INVALID_LIBRARY_REFERENCE` / `ASSET_NOT_FOUND` / `INVALID_REQUEST` / `DELETION_CONFIRMATION_REQUIRED` / `REVISION_CONFLICT` / `LIBRARY_RECORD_REFERENCED` | 检查删除目标/确认，区分作用域、确认缺失、确认过期、关联仍存在，资产/集合 ID、引用计数；保留重新预览 | 确认前改引用或成员，换错 id、重复登记 |
| L08 | 删除中发现所有权不可证、共享、文件指纹变更、暂停删除后目标与意图不同、unlink 失败。 `library/managed_delete.py:151-228` 的所有权核对与实际删除 | H/R，`MANAGED_FILE_OWNERSHIP_UNKNOWN` / `MANAGED_FILE_SHARED` / `SOURCE_CHANGED` / `RECOVERY_REQUIRED` 及 I/O 映射；`LibraryError` 部分结果文案直接使用文件名 | 核验/移除文件，指纹仅记是否一致、共享计数、已删除和剩余数量、`cleanup_pending`，安全提示区分未开始与部分删除 | 身份替换、共享、二次 unlink 前失败 |
| L09 | 实体已删但目录事务失败，异常路径 catalog 状态未确认；后续清理目录/标记也可能失败。 `library/managed_delete.py:116-247` | H/W，`RECOVERY_REQUIRED` / `INTERNAL_STORAGE_ERROR` 或 warning；现有提示只覆盖部分回执 | 提交目录数据/清理，`catalog_commit_unconfirmed` / `cleanup_failed`，删除、剩余、待清理数量与状态；缺少提交回执时标未确认 | 注入提交及清理错误，复制时去掉文件名 |
| L10 | 受管改名名称不合规、目标已存在、实际目录内容少/多、旧意图与实际目录不一致。 `library/{managed_rename,managed_paths,managed_writes}.py` | H，`INVALID_MANAGED_NAME` / `OBJECT_CONFLICT` / `RECOVERY_REQUIRED` | 校验名称/核验目录/更新映射，区分占用、缺失或多余成员、恢复身份不符；资源与位置 ID，期望/实际数量 | 使用无效名、目标冲突、夹带未登记文件及中断意图 |
| L11 | 按存储位置删库记录遇版本/影响变动、位置不可用、输出所有权缺失、共享、恢复标记/指纹异常。 `library/workspace_delete.py::remove_workspace/_inspect/_output_candidate` | H，位置状态派生 `WORKSPACE_*`、`REVISION_CONFLICT`、`MANAGED_FILE_OWNERSHIP_UNKNOWN`、`RECOVERY_REQUIRED`、`MANAGED_FILE_SHARED`、`SOURCE_CHANGED` | 核验位置与影响/移除登记，位置 ID、剩余登记、受影响组数和现场核验结果；位置管理共享回查 | 卸载位置、替换登记输出、改影响后确认 |
| L12 | 路径未登记、已替换、文件空/解析失败/HDU 非 mono/RGB、连续指纹不一致。 `library/locations.py`、`fits.py`；`library/fits_routes.py` 仅列可选素材 | H 或节点传播，`ASSET_NOT_FOUND`、`FITS_INVALID`、`SOURCE_CHANGED`；本地预览可能以码降级 | 解析 FITS 位置/读取头/复核内容；登记资源 ID、HDU 结构枚举、是否改变，节点入口带 prompt/node ID | 非登记路径、损坏头、非图像或不支持维度、并行替换 |
| L13 | 登记输出查无、版本改、内容换；结果入库既待处理又已登记、意图目录身份变、幂等复用参数不符、复制校验失败、清理或补偿失败。 `library/service.py::resolve_output/collect_output`、`library/result_intake.py`、`library/queries.py::node_result_intent` | H / 节点传播 / W，`OUTPUT_NOT_FOUND`、`REVISION_CONFLICT`、`SOURCE_CHANGED`、`RECOVERY_REQUIRED`、`IDEMPOTENCY_CONFLICT`、`WORKSPACE_IDENTITY_MISMATCH`、`COPY_VERIFY_FAILED` 或 warning | 解析输出/检查提交键/写入/复核/恢复，结果 ID、位置 ID、大小和身份是否一致、登记和清理状态；节点失败在节点边界关联同一事件 | 重放同 ID 不同内容、制造遗留标记、写入后清理失败 |

## 项目与目录树

| 项 | 触发与源码 | 当前出口 | 拟议阶段、原因及安全证据 | 定向验证 |
| --- | --- | --- | --- | --- |
| P01 | 项目（名称、ID）、节点或关联素材查无；按名引用无法归到支持的目录类型。 `projects/service.py::read_projects/save_node/add_references_in_session`、`projects/queries.py` | H `LIBRARY_RECORD_NOT_FOUND`，部分包含名称 | 解析项目/树项/关联资源，`project_missing`、`node_missing`、`resource_missing`、`reference_kind_unresolved`，ID 与资源种类 | 删除项目后请求、删除树节点、命中名称但不属支持类型 |
| P02 | 当前项目或树项身份、版本与预期不同；创建/更新命中同名项目、同级同名或同级重复引用。 `projects/service.py::_project_view/save_project/_store_node`、`catalog/rules.py::revision` | H `REVISION_CONFLICT`，可能带名称/既有路径 | 读前置条件/保存，区分项目 ID、节点 ID、版本、同名、重复引用；项目/父/节点/资源 ID 与版本，不保存名称和路径 | 并发改版、不同项目同名、同父重复 vs 不同父 |
| P03 | 路径或名称片段不合法；项目树过滤的排序不支持；路径未命中，创建目录遇同名非目录节点；父节点不属于当前树/非目录、用户选择造成循环。 `projects/tree.py::node_name/segments/by_path/validate_parent` 与 `service.py::add_folders/_project_view` | H `INVALID_REQUEST`、`LIBRARY_RECORD_NOT_FOUND`、`REVISION_CONFLICT`、`INVALID_LIBRARY_REFERENCE` 或 `RECOVERY_REQUIRED` | 校验树操作/定位父项/解析过滤，字段或选择类型、路径层数、冲突/父节点 ID | 访问非法片段、非目录父项、对自身子树移动 |
| P04 | 读/重建树发现存量父循环、父不存在、非目录父或断连节点。 `projects/tree.py::subtree/descendants_with_paths` | H `RECOVERY_REQUIRED`，英文异常含结构说明，通知多为通用码 | 核验树完整性，`parent_cycle`、`parent_missing`、`parent_not_folder`、`tree_disconnected`，项目/节点 ID、异常节点数量 | 注入历史损坏，各结构原因独立 |
| P05 | 删除树项跨项目，删有后代的目标未确认，或确认所对应的影响已变化。 `projects/service.py::remove` | H `INVALID_LIBRARY_REFERENCE` / `REVISION_CONFLICT`；缺确认附 `impact_confirmation_required` | 确认删除，`project_scope_mismatch`、`impact_confirmation_missing`、`impact_changed`，项目/节点 ID、后代计数 | 删除前移入子项、传另一项目节点，提示重新预览 |
| P06 | 页面读树、保存、筛选刷新失败；旧请求被替换后不应盖掉新页面内容。 `CatalogProjects.vue::loadProject`、`projects/ProjectAssetPicker.vue`、`ProjectSubframes.vue` | H 在 `LibraryError` 里显示；本地网络、解码或后续刷新须独立区分 | 载入项目树/选择引用/提交后刷新；网络、响应结构不符、已保存却未取得新树分别说明，附项目/树项 ID 和请求上下文 | 保存成功后只断刷新请求，切换项目触发故意取消 |

## 目录、光学配置和校准

| 项 | 触发与源码 | 当前出口 | 拟议阶段、原因及安全证据 | 定向验证 |
| --- | --- | --- | --- | --- |
| C01 | 列表类型/过滤字段错误、同时选择项目名和 ID、游标/项目版本已过期、项目/资源/成员查无。 `catalog/{schemas,queries}.py` | H `INVALID_REQUEST`、`REVISION_CONFLICT`、`LIBRARY_RECORD_NOT_FOUND`、`ASSET_NOT_FOUND` | 读取目录/翻页/详情，解析列、视图、资源种类、集合/成员 ID | 错误字段、项目消失、成员移除导致游标旧 |
| C02 | Pydantic 选择条件互斥、重复 master ID/名称或参数类型错；选择器映射不存在，同名冲突。 `catalog/{schemas,queries,selections}.py` | H `INVALID_REQUEST`、`LIBRARY_RECORD_NOT_FOUND`、`ASSET_NAME_CONFLICT` | 解析选择器/保留素材名，字段枚举、重复数、资源 kind；禁止记录用户名称 | 同一选择器双传，同名重复，已删除命名对象 |
| C03 | 相机、光学、滤镜或来源集合引用不匹配，设备快照与当前相机关系变化，普通图像设置 bias 状态、master 类型/候选不合法。 `catalog/{queries,service,planning,rules}.py` | H `INVALID_LIBRARY_REFERENCE`、`INVALID_CALIBRATION_MASTER`、`INVALID_REQUEST` | 校验目录编辑/导入选择/校准候选，字段名、引用类别、集合/候选/设备 ID、图像角色枚举 | 错类型引用、光学与相机不匹配、修改普通图像 bias |
| C04 | 读/编辑/比较发现时间记录不存在、非规范 UTC；设备/滤镜/相机快照不存在、组件错误或引用类型错误；旧图像角色/母帧用途不合法。 `catalog/{queries,rules,writes}.py` | H `RECOVERY_REQUIRED`，部分现存异常有描述，普通通知对这些码无业务分类 | 读取历史目录数据/核验校准比较，事实枚举分时间、相机、滤镜、组件、角色用途，资源 ID、快照种类与缺失数 | 每类历史数据变异；现行正常快照保持可读 |
| C05 | 单一校准绑定确认 token 缺失或比较后变动；选取不存在、预览类型错误。 `catalog/service.py::verify_binding_token/assign_masters/named_binding` | H `INVALID_REQUEST`、`REVISION_CONFLICT`、`LIBRARY_RECORD_NOT_FOUND`；正常比较的 `conflicts`、`unknown` 及 warnings 是返回事实 | 校验绑定/解绑确认，集合 ID、合法 master ID、差异与未知字段计数、区分缺确认与过期。比较警示保持原业务语义 | 删除母帧、修改比对版本、缺确认、正常警示仍可预览 |
| C06 | 批量绑定/解绑中任一命名选择、查找或确认抛业务错误。 `catalog/service.py::batch_bindings` | R `items[].error` 仅报码，即使全部失败也可成功返回 HTTP | 按项校验和事务提交，保留 action、条目序号、集合/母帧 ID、未解析名的选择方式、原原因；总结果可报部分成功 | 混合可提交、已不存在和 token 过期，主事件按独立失败项 |
| C07 | 导入已发布，绑定根据计划失败（含校准记录版本变化），或项目关联失败。 `catalog/service.py::finish_bindings`、`imports/intake.py::associate_project` | R `binding_error` / `project_error`，复制仍保留；直传项目告警只传码，重试组件接收 master IDs | 导入后绑定/关联项目，区分目录已可用与后续操作失败；操作/集合/项目/母帧 ID，类型、失败数量；共享导入源只写一次 | 导入发布前改母帧版本或删项目，检查复制仍成功，离线仍可重试 |
| C08 | 目录源文件夹扫描遇无效、未授权、不存在、不可读、超过条目上限或继续浏览时目录内容变化。 `catalog/service.py::inspect_folder` → `imports/service.py::inspect_folder` | H `INVALID_SOURCES`、`SOURCE_*`、`TOO_MANY_FILES`、`REVISION_CONFLICT` | 授权/扫描/续页，来源类型、条目上限、发现数，无本地路径 | 无权限、文件夹不存在、过多文件、删掉上一页游标目标 |

## 服务器路径导入与浏览器直传

| 项 | 触发与源码 | 当前出口 | 拟议阶段、原因及安全证据 | 定向验证 |
| --- | --- | --- | --- | --- |
| I01 | 导入选源无法解析/授权，目标策略版本变化，单资源给多个源、追加与新建字段冲突、来源种类不同，未创建目录资源却要求挂项目，接管模式未选择合法受管帧目录。 `imports/service.py::_selection/validate_selected_source_path`、`imports/schemas.py`、`library_rules.py` | H `SOURCE_NOT_AUTHORIZED`、`REVISION_CONFLICT`、`INVALID_SOURCES`、`INVALID_REQUEST` 或继承位置错误 | 校验来源/目标/计划参数，来源类别、项数、导入模式、资源 kind、有效目标/集合/项目 ID | 失效策略、越出授权路径、空或混合源、非法接管 |
| I02 | 递归扫描根、子目录或单文件时失联、越出授权、路径无效或读取失败；文件/遍历数量超过上限。 `imports/service.py::_files/_walk/_preview_manifest` | R 预览 `errors[].entry/code` 上限 100 与总失败数，或 H `TOO_MANY_FILES`；预览列表详情有界 | 扫描来源，记录检查层级枚举、条目序号、错误计数及是否截断，关联预览号（生成后） | 目录部分读失败且其他文件有效；超上限；离线显示失败总数 |
| I03 | 分配时名称编码失败/过长、目录或同名对象冲突、主机路径过长、占用、无可用位置或空间，单分组已有另一个目录。 `storage/import_planner.py`、`imports/service.py::_assign_destinations`、`imports/{queries,writes}.py` | H/R `INVALID_REQUEST`、`MANAGED_PATH_TOO_LONG`、`INVALID_STORAGE_PATH`、`OBJECT_CONFLICT`、`STORAGE_BUSY`、`NO_AVAILABLE_WORKSPACE` 或计划的项错误；有的候选异常允许择下一个位置 | 分配预览/分配最终目录，计划模式、项序号、合格/被排除位置数量、合法位置 ID、需要的字节；跳过正常落选候选不重复产生故障通知 | 限长、分组占用和并发容量，预览可成功后位置失效 |
| I04 | 提交时任务引用缺失/指向另一操作；预览过期、对应资源版本已过期、无可处理源、复用参数不符。 `imports/service.py::catalog_status/_submit_manifest`、`imports/schemas.py` | H `OPERATION_NOT_FOUND`、`RECOVERY_REQUIRED`、`PREVIEW_EXPIRED`、`REVISION_CONFLICT`、`INVALID_REQUEST`、`INVALID_SOURCES` | 查询任务/确认导入计划，预览号、短任务号、操作号（存在时）、选源/有效条目数、是否存在旧回执 | 丢失或错误外键、预览过期、失效版本与同计划重放 |
| I05 | 导入已持久化但调度报错；进一步写调度失败回执也报错；续试找不到可重试项或操作版本变化。 `imports/service.py::_submit_manifest/retry_remaining` | H/W `IMPORT_SCHEDULING_FAILED`、`NO_RETRYABLE_FILES`、`REVISION_CONFLICT` 与 exception；错误可有操作号但缺阶段 | 调度/保存失败回执/重试计划，`schedule_failed`、`failure_receipt_unconfirmed`、`no_retryable_entries`、`revision_changed`，操作号、计划持久化与回执是否确认 | 分别注入调度与二次数据库错误，确认原始业务错误保留 |
| I06 | 后台遇目标身份变化、意图异常、已有文件冲突；实际读取、复制、发布、复核或登记失败。 `imports/service.py::_run_files/_process_files/import_copy` | R，任务终态可能失败并保留其他已复制项，`receipt.errors` 有界；`WORKSPACE_IDENTITY_MISMATCH`、`OBJECT_CONFLICT`、`REVISION_CONFLICT`、`COPY_VERIFY_FAILED`、`RECOVERY_REQUIRED` 或复制辅助层码 | 任务/项区分预检、复制、发布、验证、登记；已复制、失败、跳过、待处理数量、条目序号、位置 ID 和回执是否确认 | 放行首项后阻断下一项复制；发布后复核变化；故障回执不丢 |
| I07 | 中断恢复发现非法意图/已经发布的文件不可确认；正常取消或因会话结束中断。 `imports/service.py::_process_files/_clear_staging/recover_interrupted` | R/W `RECOVERY_REQUIRED`、`OPERATION_CANCELLED`、`IMPORT_SESSION_ENDED`；取消有自身终态，清理失败需要另有证据 | 取消/恢复/清理，主动中止、会话终止和异常恢复原因各自表示，操作号、已复制/未处理数量、是否存在未清理写入 | 取消发生于复制前后，恢复时放置不符意图；重新打开任务 |
| D01 | 直传 manifest 缺/无效、非法文件列表、策略版本改、分组跨文件夹、目标键冲突。 `direct_imports/{schemas,service}.py::PreviewRequest/_settings/preview` 与 import planner | H `INVALID_REQUEST`、`INVALID_SOURCES`、`REVISION_CONFLICT`、`OBJECT_CONFLICT` 及容量/路径错误 | 校验直传清单/分配通道，序号、输入个数、文件夹数量、目标位置 ID、计划版本，无浏览器文件名 | manifest 项非法、计划并行冲突、不足空间、跨目录分组 |
| D02 | 直传预览过期，作业/文件记录不存在，幂等键已关联另一个计划，作业不在导入中或主动取消；通道忙/组件关闭。 `direct_imports/{queries,writes,service}.py::start/status/active/put/_put` | H `PREVIEW_EXPIRED`、`OPERATION_NOT_FOUND`、`IDEMPOTENCY_CONFLICT`、`OPERATION_CANCELLED`、`STORAGE_BUSY`；回执分类需区分可重试与结束 | 受理/查询/取得上传权，预览/作业/文件 ID、阶段、取消请求存在性、忙原因枚举；禁止记录幂等键值 | 过期/错 job 归属、重复传同文件、关闭时上传 |
| D03 | Content-Length 与清单不一致、传输断开/读取失败、数据少于或多于声明、阶段文件已占用/验证失败、并行通道不合法。 `direct_imports/routes.py::put_file` 与 `service.py::_stage/_put` | H 或 R，`SOURCE_CHANGED`、`SOURCE_UNREADABLE`、`COPY_VERIFY_FAILED`、`OBJECT_CONFLICT`、`INVALID_REQUEST`，部分文件回执仅有码 | 接收请求体/写暂存/验证长度，声明/收到字节、条目序号和 lane/位置 ID，传输断开和主动取消分离 | 伪短/长流、断开、已存在 staging、非法通道、相同 PUT 重放 |
| D04 | 等待/占用位置时目标变化、位置消失需重规划、容量满、介质写失败、竞争目标已存在、发布指纹/意图/目录不匹配。 `direct_imports/service.py::_reserve/_recoverable_bytes/_prepare_destination/_publish/_put` | H/R `STORAGE_BUSY`、`DIRECT_IMPORT_REPLAN_REQUIRED`、`INSUFFICIENT_DISK_SPACE`、`FILE_COPY_FAILED`、`COPY_VERIFY_FAILED`、`OBJECT_CONFLICT`、`WORKSPACE_IDENTITY_MISMATCH`、`RECOVERY_REQUIRED`；落入意外 exists 映射 `INTERNAL_STORAGE_ERROR` | 租约/预留/准备目录/发布/复核，记录可区分的控制点，容量字节、位置和条目 ID、意图与发布是否完成；失败项由转移业务层写入 | 注入 ENOSPC、普通 I/O、工作区移除、抢占及发布后复核 |
| D05 | 已保存的 catalog 缺失、类型错、解析不了、计划不完整、快照/计划版本变化；入库后绑定/项目关联部分失败见 C07。 `direct_imports/service.py::_recheck_saved_catalog/_publish` | H/R `RECOVERY_REQUIRED` / `REVISION_CONFLICT`，或作业回执含后置错误 | 核验已存计划/登记，catalog kind、存在性、安全字段枚举、作业 ID，已发布状态；后置步骤沿 C07 | 逐类替换持久计划、访问失效引用、项目/绑定部分失败 |
| D06 | 暂存失败时删除/回滚写入意图、准备目标目录后的重命名与清理、保存失败回执时再次出错；取消/重启遇位置不见、延迟回收或 I/O 不可用。 `direct_imports/service.py::_stage/_discard_write/_prepare_destination/_try_record_failure/cancel/recover/_clear_write` | W 或 H，出现 warning/exception、重新抛原始错误、延迟恢复；部分分支仍可返回取消成功 | 保存主错误后以独立清理/状态写入事件说明本次未完成步骤、保留写入意图及是否延迟；操作/项/位置 ID，不覆盖原作业结果 | 对写入、补偿和回执分别注入故障；取消后强制重启恢复 |
| D07 | 浏览器预览/提交失败，File 实例缺失/页面恢复后未重新授权文件，上传失败后回查失败、重试/取消请求失败、作业回执结构无效。 `ImportAssets.vue`、`DirectImportProgress.vue`、`directTransfer.ts`、`imports/api.ts` | 现有 `LibraryError`、`reportTaskError` 或业务提示；部分仅保留码和 job ID，文件回执不可用时无法据此判断副作用 | 选文件/准备发送/查询上传结果/取消/解码，区分源句柄丢失、断连、回执异常和未确认；保存本地编号、本地可知阶段、条目与尝试次数；服务端既有主错误只转述 | 刷新页面丢浏览器文件句柄、只断 PUT 回执、伪造成功响应缺字段、取消失败 |
| D08 | 常规素材源选择器、编辑、筛选、预设和校准 UI 的网络/请求或响应异常；源浏览仅保存错误码，业务表单提示存在只显示字段或只回退到通用词条的出口。 `SourceBrowser.vue`、`ImportForm.vue`、`AssetEditor.vue`、`CatalogEditor.vue`、`CatalogCalibration.vue`、`RetryCalibrationBinding.vue` | H 客户端传播或前端独有；`SourceBrowser` 的 `displayError(cause).code` 丢结构，局部告警和全局错误可能描述同一事实 | 读取源/提交素材属性/查询与校准阶段，保留完整安全错误上下文；独立网络/解码事件仅记录无服务端同因的故障。排查摘要按当前视图复制 | 仅断搜索/写入后读取，成功 HTTP 返回错误结构，校准未存回执，源浏览快速切换 |

## 核对与验收索引

共 42 个可自查条目，素材与分组 13、项目 6、目录与校准 8、服务器导入 7、直传与素材前端 8。条目合并由同一入口消费的等价出口，内部补偿、回执失败与业务失败各自可辨。主机文件系统、数据库和协议边界的通用错误从相应公共清单承接。源码锚点用于定位静态分支，运行时错误顺序、数据库事务结果、真实浏览器通知以及 MCP 可回查性尚未验收。

- 素材与目录：`tests/integration/test_unified_asset_removal.py`、`test_catalog_pagination.py`，`tests/backend/test_managed_rename.py`、`test_asset_timestamps.py`、`test_catalog_query_contract.py`、`test_catalog_preset_collection.py`。
- 项目与校准：`tests/backend/test_projects.py`、`test_calibration_rules.py`、`test_calibration_candidates.py`、`test_calibration_batch_names.py`。
- 导入：`tests/backend/test_import_planner.py`、`test_node_import.py`、`tests/integration/test_direct_import.py`。补足领域结构化错误、成功 HTTP 子项错误、离线复制以及诊断回查和去重。
