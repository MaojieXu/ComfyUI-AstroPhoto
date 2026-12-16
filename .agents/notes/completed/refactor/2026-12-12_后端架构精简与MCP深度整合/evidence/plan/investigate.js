// Read-only investigation lanes for the first-phase development plan.
// Every lane writes exactly one report file; parents cross-check afterwards.
const REPO = 'C:/Users/Administrator/Desktop/WorkSpace/ComfyUI-0.46.0/custom_nodes/ComfyUI_AstroPhoto';
const OUT = REPO + '/.agents/features/completed/refactor/2026-12-12_后端架构精简与MCP深度整合/evidence/plan';

const COMMON = [
  '仓库根：' + REPO,
  '基线：main @ ff95a297，工作树除 .agents/features 外干净。',
  '本轮是规划期只读探查：禁止修改 src/tests/docs/scripts 下任何文件；禁止运行 pytest、uv、pnpm、node、浏览器或宿主；只允许 rg/find/cat/sed/git log/git show 等只读命令。',
  '你只能写一个文件，路径见你自己的任务；不要写别的文件，不要在仓库根留临时文件。',
  '所有结论必须给 path:line 证据，并标注【事实】【推断】【建议】。源码与实际不一致时以源码为准并记录差异。',
  '必须核对 src/astrophoto/app.py 的 AstroPhotoRuntime 上已装配的业务服务（assets/library/equipment/optical_trains/imports/direct_imports），直连方案只能调用这些服务对象或它们所属域模块里的公开函数。',
  '参考既有进程内直连样板：src/astrophoto/host/mcp_runtime.py:92-109 equipment_lookup（asyncio.to_thread + 工作线程内 with runtime.lifecycle.storage_request() + 实例校验 + 后端 NameLookup 校验 + storage.<service> 调用）。',
  '输出用中文，表格为主，不要客套话。报告结构固定：',
  '## 1 覆盖清单 | 项 | 证据 path:line | 事实/推断 |',
  '## 2 业务链对照 | 工具或入口 | MCP 当前出站(MCP 模块:行 → HTTP 方法 路径) | 后端路由(router 文件:行) | dispatch 处理(dispatch.py:行) | 目标服务方法与签名(文件:行) | 请求/响应模型(文件:行) | 事务/租约/线程 | 备注 |',
  '## 3 目标直连入口 | 拟新增的宿主能力方法 | 参数校验 | 实例校验 | 异常映射 | 线程与租约 |',
  '## 4 文件与符号清单 | 动作(新增/修改/删除) | 文件 | 行范围 | 符号 | 说明 |',
  '## 5 测试清单 | 测试文件 | 用例或参数组 | 覆盖点 | 缺口 |',
  '## 6 冲突与风险 | 问题 | 证据 | 影响 | 建议 |',
].join('\n');

const lane = (key, label, task, file) => ({
  key, label, agent: 'delegate',
  output: OUT + '/' + file,
  task: COMMON + '\n\n报告写入：' + OUT + '/' + file + '\n\n' + task,
});

return await runs.all([
  lane('s01', '清点 MCP 工具注册链', [
    '目标：给出 59 个业务工具 + 发现/连接/状态/技能等元能力的权威清单，作为工具→Step 归属和后续核销依据。',
    '读 src/astrophoto/mcp/server.py、mcp/tools/__init__.py 与 mcp/tools 下各 register_* 函数、mcp/discovery.py、mcp/runtime/connections.py、mcp/protocol/*。',
    '逐工具列出：工具名、注册文件:行、签名参数（含默认值与 Limit/LogicalPath 等别名）、annotations(READ/WRITE/DELETE_*)、当前实现在 mcp/operations 或 tools 的哪个函数:行、该函数最终出站的 HTTP 方法与路径（或本地分支）。',
    '另列：usage_guide/list_tool_categories/list_category_tools/call_tool 等发现工具、skills provider、ConnectionMiddleware 注册的会话工具、状态探针类能力（如 status.target_binding 相关）。',
    '给出工具总数核对：按 READ/WRITE/DELETE 分类计数，与 36 管理 + 9 画布 + 12 工作流 + 2 节点 的划分对齐或指出差异原因。',
    '同时记录 mcp/discovery.py 的分类常量与工具到分类的映射，标出无对应工具的残留分类。',
  ].join('\n'), 'report-s01-tool-inventory.md'),

  lane('s02', 'Step01-02 设备与设备组合', [
    '目标：把 10 个设备/设备组合工具的完整调用链、目标服务方法、契约与测试摸清，足够写出 Step 01、Step 02 的逐函数计划。',
    '必读：mcp/tools/equipment.py、mcp/operations/equipment/{records,deletion,groups}.py、mcp/api/equipment/{client,models,views}.py、mcp/tools/schemas/equipment.py、mcp/protocol/{confirmations,naming,pagination,errors}.py、mcp/api/{status,errors}.py。',
    '后端：equipment/devices/{routes,service,queries,writes,schemas}.py、equipment/trains/*、equipment/{rules,http_errors,impact,pagination,schemas}.py、api/{contract,dispatch,routes,errors}.py、core/{errors,error_catalog}.py。',
    '逐个路由给出 RouteSpec 声明（action、method、path、request/response 模型、typed/native）、dispatch.py 对该路由的通用处理（租约/就绪/实例/线程/异常），以及它最终调用的服务方法完整签名与返回类型。',
    '核对 EquipmentService/OpticalTrainService 的公开方法能否直接支撑 MCP 视图（device_view/train_view/page_view 需要哪些字段），指出需要后端补的公开方法或字段。',
    '核对 equipment_error_code 的 6 条映射与 core/error_catalog.py 的码表，指出哪些 code 只能由 HTTP 层产生。',
    '测试：tests/backend/**、tests/mcp/** 中与 equipment/optical-train 相关的全部文件与用例名。',
  ].join('\n'), 'report-s02-equipment.md'),

  lane('s03', 'Step03 存储生命周期、持久任务、数据库与诊断', [
    '目标：摸清 Step 03 要收拢的公共运行职责现状：开库/租约/关库/重置恢复、持久任务、诊断与日志、错误归属，给出 Step 03 可执行的收拢清单。',
    '必读：storage/{lifecycle,runtime,reset,root_rebuild,recovery,operations,history,notices,data_root,layout,initializer,capacity,cache,node_results,locations,manager,paths,workspace_state}.py、app.py、system/*、host/{extension,bootstrap,events,integration}.py。',
    '列出：每个对外相位（STARTING/READY/CLOSING/RECOVERY_REQUIRED 等）的判定点与存储位置、storage_request 的租约语义与调用方全集、operations 持久任务的状态机与记录字段、task 历史压缩、变更通知次数、日志与诊断写入路径。',
    '指出生命周期相关的重复调度与零散入口（例如 reset/root_rebuild/recovery 之间的调用关系图），以及哪些代码仍被现行路径使用、哪些只在旧日志续跑时可达（Step 10 决策前不得删除）。',
    '核对 MCP 侧可能存在依赖的状态/实例探测能力：mcp/api/status.py、mcp/runtime/*、host/mcp_runtime.py，说明 Step 03 是否要动它们、动到什么程度。',
    '测试：tests/backend/**、tests/integration/** 中 storage/lifecycle/reset/operations/diagnostics 相关文件与用例。',
  ].join('\n'), 'report-s03-storage-tasks-diagnostics.md'),

  lane('s04', 'Step04 素材库、子帧与校准', [
    '目标：把 library 16 个工具中除导入 3 个之外的 13 个（含文件夹检查）的调用链、目标服务方法、契约与测试摸清。',
    '必读：mcp/tools/library/{assets,calibration,deletion,subframes,imports,__init__}.py、mcp/operations/library/*、mcp/api/library/{client,models,views,errors}.py、mcp/tools/schemas/library.py、mcp/protocol/*。',
    '后端：assets/library/*（service、queries、writes、managed_*、workspace_delete、result_intake、locations、schemas、routes、fits_routes）、assets/catalog/*、assets/{fits,library_rules,pagination}.py、asset 相关 migration/model。',
    '逐个路由给出 RouteSpec 与最终服务方法签名；说明 PhotographyLibrary/AssetService 哪些方法可直接被 MCP 调用、哪些依赖 HTTP 层注入的请求上下文或文件响应（例如 FITS 检查、缩略图、下载），这些必须保留 HTTP。',
    '说明 MCP 侧投影（asset_fields 等）与后端投影的差异，指出哪些字段可直接由后端 Pydantic 模型提供。',
    '指出 mcp/operations/projects/tree.py 对素材投影的依赖（Step 04 暂留、Step 06 解除），给出具体符号。',
    '测试：tests/backend/**、tests/mcp/**、tests/integration/** 中 library/asset/calibration/subframe 相关文件与用例。',
  ].join('\n'), 'report-s04-library.md'),

  lane('s05', 'Step05 导入、追加与来源凭据', [
    '目标：摸清 library_import / library_add_subframes / library_import_status 与未确认回执的现状，以及 task_origins 任务凭据要如何迁到后端。',
    '必读：mcp/tools/library/imports.py、mcp/operations/library/imports.py、mcp/api/library/client.py、mcp/runtime/task_origins.py、mcp/api/errors.py（write_result_unconfirmed）、mcp/protocol/*、host/mcp_runtime.py、host/extension.py。',
    '后端：assets/imports/{service,schemas,queries,intake,writes,routes}.py、assets/direct_imports/*、storage/operations.py、storage/history.py、database/*、storage/config.py（runtime 目录）、api/dispatch.py。',
    '说明：导入任务如何登记、IMP- 别名与 resolve 逻辑、回执字段、未确认写入的判定依据（当前是 message 前缀还是 code）、tasks.sqlite3 的表结构与写入点、跨实例查询失败的现有语义。',
    '给出把来源实例与操作标识落到业务数据库的最小改动面：需要哪个表/列、由谁写入、谁校验、MCP 侧删除什么、测试与文档受什么影响。特别注意 test_library_architecture.py 对 SQLite 使用者的门禁。',
    '列出导入与直传两条流程中共用与分叉的步骤（目录预检、复制、发布、补偿），指出可共享的公开函数。',
    '测试：tests/backend/**、tests/mcp/**、tests/integration/** 中 import/direct-import/task 相关文件与用例。',
  ].join('\n'), 'report-s05-imports-credentials.md'),

  lane('s06', 'Step06 项目树与引用', [
    '目标：把项目 10 个工具的调用链、目标服务方法、契约与测试摸清，并列出 Step 04 暂留依赖的解除点。',
    '必读：mcp/tools/projects.py、mcp/operations/projects/{tree,deletion,references}.py、mcp/api/projects/{client,views}.py、mcp/tools/schemas/projects.py、mcp/protocol/*。',
    '后端：assets/projects/*（全部文件）、assets/projects 与 library/catalog 的交叉依赖、database/*、api/{contract,dispatch,routes,errors}.py。',
    '逐个路由给出 RouteSpec 与最终服务方法签名；说明项目树/引用/乐观并发/删除确认的实现位置与纯规则函数（例如 tree.py 中无 DB 的算法）。',
    '指出 Step 06 完成后可以删除的 MCP 管理类 HTTP 客户端与 views，以及仍被画布/工作流工具共用的部分（CanvasClient、WorkflowClient 等）。',
    '测试：tests/backend/**、tests/mcp/**、tests/integration/** 中 project 相关文件与用例。',
  ].join('\n'), 'report-s06-projects.md'),

  lane('s07', 'Step07 画布与节点观测', [
    '目标：把 9 个画布工具 + node_inspect/node_compare 的现状摸清，判断哪些能走宿主公开能力、哪些必须保留 HTTP 或浏览器回包。',
    '必读：mcp/tools/{canvas,node_tuning}.py、mcp/api/canvas.py、mcp/api/workflow.py（WorkflowClient 对 CanvasClient 的依赖）、mcp/api/http.py、mcp/runtime/connections.py、mcp/protocol/*。',
    '后端：workflow/canvas/{routes,service,schemas,workflows}.py、host/{canvas_bridge,queue,workflow_files}.py、workflow/execution/*、host/integration.py、api/{contract,dispatch,routes}.py。',
    '重点：画布命令的会话选择、命令分发、回执与输入引用校验分别由谁负责；host/canvas_bridge.py 与 workflow/canvas/service.py 的职责边界；请求是否经过 web.Request（native/typed 差异）；进程内调用需要哪些解耦。',
    '核对 WorkflowClient 复用 CanvasClient.select/dispatch 的具体位置与语义，说明 Step 07 先提供什么公共调用方式才能不破坏 Step 08。',
    '测试：tests/integration/**、tests/mcp/**、tests/backend/** 中 canvas/node/preview 相关文件与用例。',
  ].join('\n'), 'report-s07-canvas-nodes.md'),

  lane('s08', 'Step08 工作流操作与执行', [
    '目标：把剩余 12 个工作流工具的现状摸清，给出迁移到宿主公开能力的可行切分。',
    '必读：mcp/tools/workflow.py、mcp/api/workflow.py、mcp/api/canvas.py、mcp/api/http.py、mcp/protocol/*。',
    '后端：workflow/execution/{routes,service,schemas,inputs,extract_failures}.py、workflow/canvas/{routes,service,workflows}.py、host/{queue,workflow_files,integration,canvas_bridge}.py、workflow/preview/*、api/{contract,dispatch,routes}.py、storage/{node_results,cache}.py。',
    '逐个工具给出：当前 HTTP 方法与路径、后端处理器、最终调用的服务方法、响应模型、是否依赖浏览器回包或宿主队列、失败与超时语义。',
    '说明执行所有权、并发保护、请求关联（prompt_id/request id）、产物读取的路径校验分别在哪里实现；进程内调用时哪些检查仍需保留。',
    '指出无法脱离 HTTP 的工具（例如需要文件下载或预览字节流），并给出理由。',
    '测试：tests/integration/**、tests/backend/**、tests/mcp/** 中 workflow/execution/queue/artifacts 相关文件与用例。',
  ].join('\n'), 'report-s08-workflow.md'),

  lane('s09', '测试矩阵与门禁全景', [
    '目标：为 test-matrix.md 提供权威的测试树清单、收集规则、跳过条件、门禁与命令，按 Step 归属给出映射。',
    '必读：pyproject.toml（pytest 配置、testpaths、markers、addopts）、tests/conftest.py 与 tests 下所有子目录结构、src/astrophoto_software/*/tests、docs/development.md 常用命令与测试落点、.github/workflows/ci.yml、scripts/release.py 与 tests/packaging/*。',
    '列出每个测试目录的文件数、收集规则（是否被 testpaths 覆盖）、默认跳过条件（marker、环境变量、CLI 判定、宿主依赖）、以及哪些测试需要真实宿主或真实软件。',
    '逐文件标出主要覆盖的业务域，并按 Step 00-09 归类（允许多归属，注明主归属）；标出目前没有任何测试覆盖的风险点候选。',
    '列出全量命令与分组命令（含 siril 等独立测试树）、门禁测试（架构、清单、发行、文档导航）及其判定逻辑与例外条目。',
    '给出收集数基线：从配置和 CI 能确定的收集范围；不要运行 pytest，只做静态统计并明确标注未执行。',
  ].join('\n'), 'report-s09-test-matrix.md'),
]);
