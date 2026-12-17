# Phase 0 后端功能清单

2026-12-17，`main` 工作树，基线 `c2d60bd895b05a7808a8ead6902ff4fd95be5661`。盘点开始时仅前后端两份 Feature 日志有未提交修改。原备份 `3bd816aa` 早于工程工具和 CI 调整，不能直接作为切换依据。

本表记录现有能力与迁移验收点。依据 Git 跟踪文件、注册函数、调用点和测试源码静态核对，未启动服务、收集或执行测试。路径默认相对 `src/astrophoto/`。阶段编号见 [实施计划](log.md#后端业务阶段)。

| 对象 | 基线 | 口径 |
| --- | ---: | --- |
| 后端 Python 文件 | 263 | 含包入口，不含仓库根入口和独立 Software |
| HTTP 路由 | 117 | 方法与路径模板组合，含一个 WebSocket 握手，不展开动态参数或宿主别名 |
| MCP | 4 + 69 | 4 个发现入口，满足本地直连条件时另注册 69 个业务工具 |
| 数据表 | 21 | SQLAlchemy 显式表名，不含 SQLite 系统表 |
| Core | 7 | 按 CORE_BUNDLE 顺序 |
| Basic Nodes | 11 组、25 个声明 | 上次宿主记录为 43 个注册项，含批量变体，切换前重新核对 |
| 公共 Python 测试文件 | 121 | 当前 pytest 五个默认目录内跟踪的 test_*.py，非用例数 |

## 功能与调用关系

每个编号默认保留现行业务行为，可简化内部实现。阶段实施时按编号在[关键变化](log.md#关键变化)补充实际落点、行为变化及理由、验证结果。下表保留阶段 0 时的源码状态。

| 编号 / 阶段 | 现有入口与调用链 | 迁移后必须核对的行为 |
| --- | --- | --- |
| B01 / 9 | 根 `__init__.py` → comfy_entrypoint → AstroPhotoExtension → register_nodes → on_load / get_node_list | src 导入、WEB_DIRECTORY、Core 与软件注册顺序、重复加载复用 Runtime、冲突拒绝 |
| B02 / 1 | core/config.load_config → pyproject.toml、core/paths.data_home；host/mcp_runtime._mcp_port；mcp/__init__ | 名称和版本、ASTROPHOTO_DATA_HOME 与默认 ~/.astrophoto、ASTROPHOTO_MCP_PORT 与默认 8765。取消重复读取时保留输入校验 |
| B03 / 1 | core/config 的 read_json、write_json_atomically、sync_directory → core/paths | 同目录临时文件、刷盘、覆盖与禁止覆盖、Windows 重试和失败清理。配置与执行清单分别确定读写限制 |
| B04 / 1、3 | core/errors、error_catalog → api/dispatch、host/services、mcp/protocol/errors | 业务码、失败阶段、请求编号、字段错误、已开始提交但回执不确定的 WriteUnconfirmed。禁止将不确定写入当作可安全重试 |
| B05 / 1、5 | host/extension → system/startup_log、runlog、log_events → system/status、diagnostics | 启动待写目录、存储就绪后日志迁入、重置时暂存、会话日志、版本及健康状态、前端错误与通知限流、脱敏、安静请求 |
| B06 / 9 | host/bootstrap.Runtime → StorageLifecycle → app.AstroPhotoRuntime(StorageRuntime) | 宿主运行实例与存储服务的寿命不同。库未打开时仍需状态与恢复入口。ready 时绑定 Software 和数据库事件 |
| B07 / 9 | host/extension._install_cleanup → MCP、缓存 provider、lifecycle.close、runlog.close | 启动失败撤销已注册资源，正常卸载与进程退出释放监听、租约、锁和日志，关闭失败可诊断 |
| B08 / 3 | api/routes.route_specs → register_routes → api/dispatch.handler 或 native_handler | 检查路径冲突、请求体大小、路径/查询/请求模型、实例绑定、响应投影、状态码和请求日志；保留原生流式与 WebSocket 分支 |
| B09 / 3 | api/security.trusted_deployment → direct_local_request → REQUEST_POLICIES | 区分 public、storage、storage_open、diagnostics_write、equipment、library、direct。校验环回、同源、转发头、多用户、CORS、Agent 和浏览器来源 |
| B10 / 2 | database/manager.DatabaseManager → initialize、health、backup_snapshot | 实例标识、Schema 与触发器、WAL、旁文件、只读检查、快照和恢复目标安全。覆盖并发初始化 |
| B11 / 2 | DatabaseManager.session → SQLAlchemy 事务 → change_log.publish、host/events | 读 BEGIN、写 BEGIN IMMEDIATE；同一业务共享 Session，失败回滚，提交后再发布变更，批量写入同样要识别 |
| B12 / 4 | equipment/devices/routes → EquipmentService → queries、writes；MCP records → HostServices.equipment | 设备类型与技术字段、精确名称解析、分页排序、详情、创建、局部更新、重名拒绝。更新不改写既有拍摄快照 |
| B13 / 4 | equipment/trains → OpticalTrainService → selections、rules、snapshots | 光学组合及成员选择、名称解析、增删改查、设备引用验证，MCP 的 equipment_group 对应该业务 |
| B14 / 4、6 | equipment/impact → devices 或 trains 的删除事务 → 分类及素材引用 | 删除前影响、确认凭据、并发变更后拒绝旧凭据、关联解绑和删除原子性 |
| B15 / 5 | storage/lifecycle → data_root.DataRoots → initializer、layout、runtime | 区分启动根、活动根、工作区和缓存位置；实例锁、目录身份、首次创建、异步打开、等待重试、等待用户、请求占用与关闭 |
| B16 / 5 | storage/reset、root_rebuild、recovery、notices → lifecycle | 数据库恢复、备份校验、重置中断续处理、重开、通知确认。逐项区分当前故障恢复与可删除的历史分支 |
| B17 / 5 | storage/config → initializer、runtime.update_settings、software/lifecycle、workflow/preview/settings | settings.json 默认值与恢复、校验、锁、revision 冲突、工作区、缓存、配额、顺序、预览及软件偏好。区分数据修订号与发行版本 |
| B18 / 5 | storage/locations、capacity、paths → assets/library/workspace_delete | 位置登记、身份校验、离线状态、默认位置、启用和排序、卷及位置配额、租约、移除影响与确认；不得误删外部原件 |
| B19 / 5 | storage/routes → host/native_dialog、目录与集合路径处理 | 浏览和创建目录、系统选择器、集合文件夹定位、路径越界与危险链接拒绝 |
| B20 / 5 | storage/cache.CacheManager → host temp、node cache、scratch | 缓存位置和容量、写入预算、条目锁、临时工作区回收、按范围清理。区分文件缓存与预览图缓存 |
| B21 / 5、6 | storage/operations → 调度器、工作线程、storage/history → app._recover_business_storage | 操作去重、状态/进度、取消检查点、重试、回执、结果租约、任务压缩和重启恢复。现有存储线程池上限 16，非性能目标 |
| B22 / 5、7 | assets/fits、library/fits_routes、workflow/preview/{frames,display,stretch} | FITS 素材枚举、图像读取、帧与通道、缩放、拉伸、PNG 显示；区分科学数据和显示数据 |
| B23 / 6 | assets/imports/AssetImportService → intake、storage/import_planner、operations | 本地文件与目录扫描、预览、选择、提交、路径查询、状态、取消、整项重试、剩余项重试、分类导入、节点结果导入、追加子帧 |
| B24 / 6 | assets/direct_imports/routes → DirectImportService → staging 与写入 | 清单预览、创建任务、逐文件流式接收、空间预留、状态、取消、部分写入清理与重启恢复。与已有宿主路径导入分开验证 |
| B25 / 6 | assets/library/service、locations、resolution、named、groups | 素材列表与详情、引用解析、导入组、位置与可用性、采集属性、按名称操作及重名歧义、输出收集 |
| B26 / 6 | assets/library/managed_rename、managed_delete、deletion_impact、result_intake | 受管文件重命名、记录与文件删除边界、影响确认、临时标记、故障恢复、结果发布和入库。文件变更不能仅靠 SQLite 回滚 |
| B27 / 6 | assets/catalog → planning、rules、edits、selections、queries、writes | 子帧集合、目录、单帧、视频、图像结果和校准主帧，含列表、详情、编辑预览、变更、单成员/集合删除及引用 |
| B28 / 6 | assets/catalog/routes → 校准候选、绑定及解绑 | 导入前候选、已有集合匹配、按名称和批量绑定、查看绑定、解除绑定、所有权与冲突检查 |
| B29 / 6 | assets/projects → service、tree → project_nodes | 项目列表与增删改查、逻辑目录、节点和素材引用、树结构、删除影响，区分移除引用和删除素材 |
| B30 / 7 | workflow/definition、components、registry → workflow/comfy → host/scientific_node | 参数组件、输入输出端口、批量派生、分类顺序、翻译、ID 冲突、缓存指纹、节点执行诊断 |
| B31 / 7 | nodes/registry → host/node_import、storage/aggregation、workflow/execution | 文件/目录输入、聚合去重和同名分配、缺失成员清单、单选多选、收集结果与目录。核对下表七个节点 |
| B32 / 7 | workflow/execution/{inputs,context,batch,executor,artifacts} → workflow/results、storage/node_results | 输入校验、批量执行、分配输出、结果校验、发布、失败回收、持有和释放、按 owner 退役，避免下游引用失效 |
| B33 / 7 | workflow/preview/routes.declared_preview → PreviewService → compute、cache、cache_sync | 按 tab、图快照及序号更新，输入/输出浏览、候选帧、对比、独立拉伸、PNG、并发复用、失效和取消后释放 |
| B34 / 7 | workflow/canvas/routes → host/canvas_bridge → CanvasBroker | WebSocket 会话、命令分发、请求去重、回执、断线、草稿与版本核对、子图导航、画布输出访问，关闭时同步缓存 |
| B35 / 7、9 | mcp/tools/node_tuning → host/services/canvas → workflow/preview/inspection、canvas/service | 检查与调参、来源验证、预览、比较、决定，确保帧、画布、参数及结果一致 |
| B36 / 7、9 | mcp/api/workflow → HostServices.canvas、workflow/canvas/workflows、host/workflow_files | 列出、读取、新建、打开、保存、另存、重命名、删除、导入工作流；校验路径、会话和文件修订号 |
| B37 / 7、9 | workflow_run → 画布命令；WorkflowExecution → host/queue.HostQueue | 正式提交与回执、按请求或任务追踪、取消、产物定位。复用宿主 GET /api/jobs/{id}、POST /api/jobs/{id}/cancel、HEAD /view |
| B38 / 8 | software/bundles → SoftwareLifecycle → workflow/comfy、executor、preview | 默认与保存状态、启停、使用中拒绝、排队和执行分支检查、预览占用、事件刷新；停用不影响 Core 及独立输出 |
| B39 / 9 | host/mcp_runtime → mcp/server → runtime/connections、runlog | 本机监听、地址及 Host 校验、连接和会话、状态、端口冲突、重试、退出、日志关联、产品 Skill 发现 |
| B40 / 9 | mcp/discovery、tools → operations、api、protocol → host/services | 渐进发现、参数校验、分页续查、确认凭据、错误映射、结果投影。存储操作在线程内持有租约，不因调用方取消提前释放 |
| B41 / 10、11 | scripts/node_locales.py、release.py、.comfyignore、项目根入口 | 中英节点元数据、依赖同步、构件清单、独立解包加载、产品 Skill、前端静态资源、开发文件排除 |

## HTTP 与前端交接

按 `api/routes.py:route_specs` 注册顺序列出。统一前缀 `/astrophoto/v1`，下表用 G、P、U、A、D 分别表示 GET、POST、PUT、PATCH、DELETE，分组后缀接在该行基路径下。按方法复核为 41 G、51 P、4 U、9 A、12 D。计入 system 的 4 次诊断工厂调用，不重复计算工厂定义。

| 声明模块 | 数量 | 路径及方法 |
| --- | ---: | --- |
| system | 6 | G /status、/diagnostics/session-log；P /diagnostics/{frontend-errors、frontend-started、sidebar-refresh、notifications}（四个固定路径） |
| host/mcp_runtime | 2 | G /mcp；P /mcp/retry |
| storage | 21 | /storage 下 G 根、/lifecycle、/operations、/directories、/collection-folder/{id}；P /open、/recovery/database、/reset、/notices/acknowledge、/init、/locations、/directories、/native-picker、/locations/{id}/removal-impact、/locations/{id}/validate、/cache/clear；A /settings、/locations/{id}、/locations/{id}/volume；U /location-policy；D /locations/{id} |
| software | 2 | G /software/{id}；U /software/{id}/enabled |
| assets/imports | 9 | P /assets/import、/assets/import/preview、/assets/imports/{id}/cancel、/assets/imports/{id}/retry、/library/catalog-import、/library/imports/{id}/retry-remaining；G /assets/imports/{id}、/assets/{id}/path、/library/catalog-import/{id} |
| assets/library/fits_routes | 1 | G /fits/assets |
| workflow/preview | 5 | P /node-components/preview；G /node-components/widgets；G、U /previews/settings；D /node-results/{owner} |
| equipment/devices、trains | 7 + 7 | /equipment 和 /optical-trains 各有 G、P 根；P /resolve；G、A、D /{id}；G /{id}/deletion-impact |
| assets/direct_imports | 5 | /library/direct-imports 下 P /preview、根；G、D /{id}；U /{id}/files/{entry_id} |
| assets/library | 13 | /library 下 P /named/subframes、/named/append、/named/update、/named/deletion-impact、/named/delete、/resolve；G、P /assets；G、A、D /assets/{id}；G /assets/{id}/deletion-impact、/import-groups |
| assets/projects | 10 | /catalog/projects 下 G、P 根；G、A、D /{id}；P /{id}/folders、/{id}/nodes、/{id}/references；A、D /{id}/nodes/{node_id} |
| assets/catalog | 19 | /catalog 下 P /source-folder、/calibration-candidates、/calibration-bindings/named、/calibration-bindings/batch；在 /subframe_collection/{id} 下 D 本身、G/P /files、G/D /files/{file_id}、G /files/{file_id}/deletion-impact、P/G /bindings、D /bindings/{master_id}；G /{resource}、G/A/D /{resource}/{id}、G /{resource}/{id}/deletion-impact、P /{resource}/{id}/edit-preview |
| workflow/canvas | 7 | /canvas 下 G /socket、/sessions、/commands/{id}、/outputs/{id}；P /commands、/node/{action}、/workflows |
| workflow/execution | 3 | G /workflow/status、/workflow/artifacts/{id}；P /workflow/jobs/{id}/cancel。由 canvas_routes 展开 |

项目固定路径须先于分类动态路径注册。画布的 `/socket` 使用 WebSocket。MCP 的 workflow_run 通过在线画布发送 draft_run，需有页面和正确修订号；当前无独立 POST /workflow/run。

| 宿主事件 | 触发与载荷 | 前端消费者（相对 src/frontend/src/） |
| --- | --- | --- |
| astrophoto.library_changed | 数据库提交后，空对象 | host/libraryChanges.ts |
| astrophoto.equipment_changed | 数据库提交后，空对象 | host/libraryChanges.ts |
| astrophoto.software_changed | 软件状态变更，携带 id | main.ts |

联调时保持事件名、载荷、实例校验、错误字段、提交回执和画布消息语义。前端仍使用旧后端时，不在日常宿主同时注册新路由或节点。

## MCP 工具清单

`mcp/server.py:create_server` 先注册发现入口，仅当 direct_url 满足环回主机和根路径条件时注册业务工具。HostServices 额外限制画布与工作流必须来自可信本地宿主。下表按实际发现分类组织，同行前缀拼接各后缀得到工具全名。

| 分类 | 数量 | 工具 |
| --- | ---: | --- |
| 发现 | 4 | usage_guide、list_tool_categories、list_category_tools、call_tool |
| equipment | 12 | equipment_ 和 equipment_group_ 各有 list、get、create、update、deletion_impact、delete |
| library | 16 | library_ 下 list、get、update、list_subframes、inspect_folder、import、import_status、add_subframes、deletion_impact、remove、remove_subframe、find_calibration、find_import_calibration、bind_calibration、unbind_calibration、batch_calibration |
| projects | 10 | project_ 下 list、get、create、update、delete、create_folders、add_assets、update_node、remove_node、impact |
| canvas | 5 | canvas_ 下 list_sessions、get、find_nodes、list_subgraphs、open_subgraph |
| workflow | 26 | workflow_ 下 canvases、inspect、get、replace、patch、list、file_get、new、open、save、save_as、rename、delete、import、run、status、cancel；node_ 下 search、describe、inspect、update、preview、compare、decide；另有 canvas_command_status、artifact_get |

`mcp/discovery.py` 仅向普通工具列表展示四个入口，分类由已注册工具筛选。diagnostics 有分类描述，未找到对应业务工具注册，不能计为已交付能力。产品使用 `mcp/skills/astrophoto-management/SKILL.md`，不加载项目开发 Skill。

双入口示例：POST /equipment → equipment/devices/routes → EquipmentService.create_equipment；equipment_create → mcp/operations/equipment/records → host/services/equipment.EquipmentCalls.create → HostServices._invoke → 同一个 create_equipment → 写事务。核对两种输入的字段转换及返回投影，不要求两种协议返回相同 JSON。

## 数据与节点边界

| database/ 模型文件 | 表 |
| --- | --- |
| models.py | storage_identity、storage_locations、assets、asset_locations、storage_operations |
| equipment_models.py | equipment、optical_trains |
| library_models.py | asset_attributes、library_records、asset_import_frames、formal_outputs |
| catalog_models.py | subframe_collections、collection_directories、subframes、videos、image_results、calibration_masters、calibration_bindings、asset_names、projects、project_nodes |

数据库以外还需核对数据根身份及标记、config/settings.json、运行日志、缓存、受管文件、工作流文件和未完成操作记录。初始化发布前 `app._recover_business_storage` 依次处理受管重命名、节点结果、直接导入、后台操作及历史任务压缩。恢复测试使用独立数据根。

Core 注册顺序为 AstroPhotoFileSource、AstroPhotoFolderSource、AstroPhotoAggregate、AstroPhotoExtractFile、AstroPhotoExtractFiles、AstroPhotoCollectResult、AstroPhotoCollectFolder。Core 独立注册，不受具体软件开关控制。

当前 get_software_bundles 只返回 basic_nodes，默认启用。其 registry.GROUPS 覆盖几何变换、配准、叠加、背景处理、通道、像素运算、拉伸、色彩、降噪、细节、输出。workflow/registry 按 node.execution 展开批量注册并检查 ID。注册数量不等于启用数量，验证须分别查看宿主定义、前端目录、MCP 可见性及真实执行。

## 验证地图与已知缺口

下表为已有测试入口抽样，不能据此宣称覆盖率或用例通过。阶段迁移按行为核对，保留通用发行和协议测试。

| 目录 | 文件数 | 代表性测试（省略 test_ 和 .py） | 关联 |
| --- | ---: | --- | --- |
| tests/backend | 45 | core、error_catalog、runlog、storage_init、storage_lifecycle_recovery、operation_scheduler、managed_rename、equipment、projects、preview_stretch、workflow_results | B02–B06、B10–B33 |
| tests/integration | 36 | http_dispatch、diagnostics、storage_api、equipment_api、direct_import、library_http_contracts、canvas_receipts、workflow_execution_api、mcp_runtime | B06–B09、B12–B29、B33–B40 |
| tests/nodes | 5 | registration、sources、extract_failures、node_diagnostics、node_locales | B30–B32、B41 |
| tests/mcp | 29 | entry_handshake、disclosure、tool_registration、equipment_public_api、node_tuning、workflow_tools、instance_guard | B12–B14、B23–B29、B34–B40 |
| tests/packaging | 6 | contents、versions、library_architecture、mcp_service_boundary、error_catalog_translations、frontend_translation_keys | B01、B04、B40、B41 |
| src/astrophoto_software/basic_nodes/tests | 22 | 15 个 unit 和 7 个 integration 的 Python 测试文件，前端用例另计 | B30–B33、B38、B41，单独运行 |

### 风险跟踪

上表和 B01–B41 保留阶段 0 的原始观测。下表记录阶段 1 结束时的处理状态。接续工作先读[当前状态](log.md#当前状态)，构件与测试入口见[工程管理](engineering.md#新后端验证边界)。

| 项目 | 当前状态 | 剩余核对 |
| --- | --- | --- |
| 发行过滤 B41 | 已配置。registry_files 会纳入未忽略的新文件，.comfyignore 已排除 src/astrophoto_new/、tests_new/、src/frontend_new/、js_new/ | 各端正式切换时核对临时规则、运行入口、独立 ZIP 清单及解包加载 |
| 测试收集 R7 | 已切换。原 testpaths 指向上表五个目录，目前默认 pytest 与公共后端 CI 只收集 tests_new，旧 HTTP 报告退出 | 新模块按行为补测，当前未覆盖旧产品的整套业务。不得以两套测试的通过数量互相替代 |
| 配置与文件 B02、B03、B17 | 新 Core 已将启动配置与 JSON 操作分离，已验证大于 64 KiB 的 omitted.json 按调用方预算读写 | 旧 storage/config._validated 返回原字典与默认值补全问题仍归阶段 5。核对新调用方读写预算一致 |
| 日志 B05、B39、B40 | 新 Core 过滤原始参数，无 pending 日志迁移。旧宿主 MCP 仍会采集发现入口参数 | 阶段 9 移除采集，阶段 10 在真实入口核对日志及下载内容 |
| SQLite 并发 B10 | 未解决。旧 Python 3.14 下 assets.db-shm 在检查与读取间消失 | 见 [Phase 2 接续清单](log.md#phase-2-database-接续清单)，在隔离库复核故障及资源保护 |
| 前端与 CI | [首次 Windows CI](https://github.com/MaojieXu/ComfyUI-AstroPhoto/actions/runs/49819737658) 的 Vitest 依赖解析和 iframe 失败由前端协调，打包跳过 | 当前新矩阵未远端验收，详见 [CI 记录](engineering.md#windows-ci-与发布) |
| 宿主与 Software B01、B38 | 待阶段 8–11。根入口和 basic_nodes/bundle.py 仍导入 astrophoto | 阶段 4 先联调独立设备链路。阶段 10 在隔离副本按最终包名加载真实 Software，禁止模块别名或借用旧源码 |

切换前重新对照分支差异、实际路由、逐类 MCP 发现、节点注册与翻译、三类事件、数据库约束、真实队列和构件。按 B01–B41 记录保留、合并或删除依据，未处理差异不得直接视为完成。
