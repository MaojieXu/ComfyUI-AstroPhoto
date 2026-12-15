# Step 3.2 · MCP 工具与声明式节点接入

**2026-12-15 业务已实施，真实页面待验。** 本步让 Agent 从同一个 workflow 分类找到在线草稿，按声明构图、调参、读回和显式保存。范围为纯 AstroPhoto 在线主图，生产用 Core，隔离宿主注入 TestBundle 与 PreviewBundle，无需 Siril。工具定义表为本步授权范围。旧对照使用 node_input_inspect 至 3.3，文件读取使用 workflow_file_get。剩余长期用例、全量回归和阶段审查归 3.3 后的 Phase 3 Test。

[代码现状](#代码现状) · [开发顺序](#开发顺序与交付) · [工具与服务](#工具定义) · [测试用例](#测试用例与断言) · [测试代码](#测试代码实现顺序)

## 实施记录

2026-12-15 按工具表接入 HostServices.canvas。page_for 定位类型目录，online 绑定首次编辑回调。页面能力 scoped_nodes 升为 3，旧页面需刷新。更新声明、可用性、桥接、回读、工具发现、随包指南与接口清单。真实 8188 / 8765 同进程加载，隔离开发库未变。4 个入口、67 个业务工具。workflow 23 项，发现正文 13393 字节。无页面列表 15 字节。临时 WebSocket 替身接收 draft_list 和 draft_update，参数 factor=1.2，首次与原号回查相同，各 283 字节。未写用户草稿。Ruff、类型、局部 ESLint、构建、代理与设计检查通过。全局 lint 复查遇并行 CaptureEquipment.vue 的 prop 修改。真实浏览器、保存落盘及长期回归待验。

## 代码现状

基线 `8844a377d4bc59fabdd65553cfdeb03f06aab1c2`。本节记录只读结果，后续章节描述拟实施的变化。

| 核查位置 | 观察到的实际行为 | 对实现的影响 |
| --- | --- | --- |
| `src/astrophoto/mcp/server.py` 的 create_server、`mcp/discovery.py` 的 category_for 和 CategoryDisclosure | 实际 MCP 首层 4 个入口。canvas 9 项含搜索和详情，node 2 项，workflow 12 项。workflow_get 必填 path，workflow_save 必填 session_id、target_id、expected_revision、path、request_id | workflow 分类已存在。只移动分类不会改变旧的入参或实现。注册器禁止重名 |
| `host/extension.py`、`workflow/registry.py`、`workflow/comfy.py`、`workflow/preview/routes.py`（相对 `src/astrophoto/`） | 宿主将 Registration 放入 runtime.previews。define_schema() 生成 V3，get_node_widgets() 分别调 describe()、describe("zh-CN")。8188 的 widgets 返回 50 个 declared 类型，在 /object_info 均有对应项，core 7、test 5、test_preview 38 | 这是隔离宿主快照。生产不可硬编码数量或模块名。TestMultiplyPixels 的原生定义带 factor 范围，双语声明另含 tuning、端口 ID 和 preview |
| `src/frontend/src/host/canvasBridge.ts` 与 `host/nodeSearch.ts` | 现有搜索先查所有软件，Promise.all 中一次失败会中断查询。详情返回原生定义，preview_capability 依赖旧软件钩子。当前 MCP 只读探查时无在线页面，搜索及详情均返回 CANVAS_UNAVAILABLE | 运行接口已核对，未实测在线节点详情。页面使用已加载的声明补齐信息，搜索先筛候选再查状态 |
| `features/nodes/NodeCatalogView.tsx`、`NodesPage.tsx`（相对 `src/frontend/src/`） | 侧栏已按类型筛选并用 allSettled，但失败时从旧 available 复制，可能继承上轮 true。现有测试只覆盖 false 后失败 | 补“可用 → 失败 → 恢复”。点击、拖入、收藏与 MCP 的可添加性一起核对 |
| `host/services/canvas.py`、`workflow/canvas/{schemas,service,routes,workflows}.py` | CanvasCalls.canvases、online、receipt 和九种 draft 动作已经存在。online 先向页面发 draft_list 定位，再发目标动作。回查只读内存票据 | 复用 3.1。MCP 不复制图、不连业务库、不向扩展 HTTP 发回环请求。页面原有 HTTP 与 WebSocket 保留 |
| `host/onlineCanvas.ts`、`node_components/{bindings,parameterBinding}.ts` | draft_node 的 editable_parameters 只列 Parameter，但 planWidget 还接受两个来源 Input。preview_ports 只列输出，results 来自已挂载查看器 | 单节点写入收窄到 Parameter。来源值和能力分开返回。TestResult 可预览输入，不能因输出均不可预览就判为无能力 |

本步使用三种互不替代的身份。`canvas_id` 定位打开的标签，`node_id` 定位该图的实例，`node_type` 定位可复用的声明。写操作额外携带调用前生成的 `command_id`。页面连接号只用于内部路由。

## 开发顺序与交付

先确定下方工具表中的公开名称、服务授权与旧消费者去向。按只读 → 编辑 → 保存接入。每条路径打通后再注册到同一分类，避免模型发现尚无实现的工具。

```text
Agent → call_tool → mcp/tools → mcp/api/canvas.py → canvas_binding(services)
  ├─ 列画布 → CanvasCalls.canvases → draft_list → workflowCache.canvases
  ├─ 类型查询 → CanvasCalls.dispatch → canvasBridge → 宿主定义 + nodeBindings + 软件状态
  ├─ 草稿读写 → CanvasCalls.online → draft_list 定位 → dispatch_command → CanvasBroker
  │    → 页面 WebSocket → canvasBridge.handle → onlineCanvas → 原生主图 / Widget / saveDraft
  │    → routes.socket.on_reply → CanvasBroker.finish → 同一票据 → MCP 回执
  └─ 原号回查 → CanvasCalls.receipt → command_receipt，不再给页面发命令
```

### 1. 对齐公开入口和同名调用方

- `src/astrophoto/mcp/server.py` 仍由 create_server 装配三个现有注册函数。`discovery.py` 先匹配本步的明确工具集合，再走其他业务前缀。保持 usage_guide、list_tool_categories、list_category_tools、call_tool 四个入口，工具只归一个分类。保留本地服务装配条件。
- `mcp/tools/canvas.py` 负责列表、整图、类型查询和回执，`tools/node_tuning.py` 负责节点实例，`tools/workflow.py` 负责保存与文件读取。每个工具用明确签名，拒绝意外字段。复用 `mcp/api/contracts.py` 的 CanonicalID、`tools/canvas.py` 的严格整数 NodeId 与 Query、`tools/workflow.py` 的路径约束。parameters 是非空的具名 JSON 值映射，允许数组和 null。overwrite 用严格布尔值。
- 建议旧文件查询改名 `workflow_file_get(path)`，内部仍用 `mcp/api/workflow.py::action(..., "workflow_get", ...)`。公开 `workflow_get(canvas_id)` 专读在线草稿。旧 workflow_save 实际只做另存，切换时将消费者分别迁到原位保存和另存。旧参数传给新工具须明确拒绝，不能猜测意图或重复注册。
- 旧 node_compare 依赖旧 node_inspect 经 `workflow/preview/inspection.py::NodeTuning.inspect` 生成的 input_ref。建议在 3.2 让新 node_inspect 独占实例名，将旧输入观察独立命名为 node_input_inspect，供旧比较使用，到 3.3 与旧比较一同切换。另一选择是同时停用两个旧入口，代价为 3.3 前将无 MCP 对照。实施前明确这处取舍，禁止以同名双签名静默分流。
- 五种旧编辑命令由 [3.3](step-3.3.md#旧架构清理与接口统一) 核实最后调用方并退出。3.2 的验收只要求新流程零调用 canvas_apply。独立文件管理、子图和公开 HTTP 不随分类整理删除。

### 2. 先打通画布定位、只读查询和回执

- `mcp/api/canvas.py` 增加列表与在线动作适配，使用 `protocol/binding.py::canvas_binding`，由工具固定 action，模型不能传内部 action。列表返回标签摘要。读写只用 online 指定 ID，不能走旧 select 推断当前标签。只读可由服务生成命令号，写入在进入服务前必须已有命令号。转换 StorageError 时沿用 failure，保留原号、操作和诊断阶段。
- 以 node_update 为例，`register_node_tools` 接收注入的 connections，工具校验入参后调用拟增的 `mcp/api/canvas.py::online_action`，内部等待 `canvas.online(canvas_id, "draft_update", command_id, node_id=node_id, parameters=parameters, on_change=callback)`。回调作为单独的关键字参数传到 dispatch，不能混入发往浏览器的 JSON。用 validate_receipt 复核命令号，回查复用 command_status。
- 经 `host/services/canvas.py` 定位拥有该 ID 的页面。复用 `workflowCache.ts` 的 scan、canvases、rebind 和 `onlineCanvas.ts` 的 guard。切换、加载中、关闭重开和断连都不能改写另一张图。未开侧栏不影响操作。没有页面时列表为空，指定目标操作失败。
- `onlineCanvas.ts::inspect` 保留孤立节点与每条直接连线。输出按 origin_slot 映射声明 ID，避免把宿主标签 Result 当成 result。动态输入保留实际槽名和索引。概览保留物理连线，实例若需显示旁路后的有效来源则复用 `node_components/preview/graph.ts::effectiveInput` 单独标明，不变造原图。
- draft_node 返回节点类型、实际参数、来源输入、可写参数、端口、直接邻边和已观察到的结果。预览能力按输入和输出分别给出 direction 与 port。results 只表示查看器状态，未挂载不能伪造为计算失败或缓存为空。读操作不唤起 Preview。

### 3. 统一节点搜索、详情和添加

1. `src/frontend/src/features/nodes/api.ts::nodeCatalog` 与 `host/extensionIdentity.ts` 识别本扩展。按宿主定义、实际注册工厂和新声明筛选本步支持的类型。保持生产旧软件独立路径，不能误删仍在用的侧栏节点。宿主定义取不到时单独报告，禁止伪装成零命中。
2. `main.ts` 将当前 locale 读取器传给 startCanvasBridge。扩充 `node_components/bindings.ts` 的 Field、Definition 类型以描述已有的 description、tuning、preview、bundle、batch 等字段。沿用 nodeBindings 的 definition 与 zh，按字段回退英文。复用 `i18n/nodeDefinitions.ts` 的分类名和别名规则。语言切换保留 ID 及控件值。
3. `host/nodeSearch.ts` 将匹配和分页分开。按 ID、标题、分类、别名及与侧栏一致的说明匹配。将候选 ID 去重后交给 `bundles/nodeAvailability.ts`。详情只查目标，添加只查本次依赖的软件，零候选或仅 Core 时不发送无关请求。
4. 每个相关 Bundle 至多查询一次，返回携带软件 ID 的可用、禁用或查询失败结果。单个失败或超时只排除它自己的节点。用有限等待为页面回包预留时间，不能等到整个画布命令到期。保留外部取消语义，丢弃过期查询。搜索返回健康页和有界 warnings，故障项详情及添加明确拒绝。按可用 ID 排序后分页，limit 为 1–10，游标绑定 query 和 limit。
5. 侧栏 `NodeCatalogView.tsx` 每轮按新结果构建可用集合。核对 `NodesPage.tsx` 的 allows、点击、收藏、`host/dragDrop.ts` 拖入以及 `canvasBridge.ts` 的添加预检共用判据。状态失败时旧 true 不得继续生效，恢复后重查可见。无需外部软件即可用两个模拟 Bundle 验证。
6. `mcp/api/canvas.py::search_nodes` 保留页长、唯一递增、总数和续页校验。node_describe 投影声明，不传整份双语配置、隐藏字段或组件树。类型查询只读，建议单页面无需选标签，页面有歧义时允许用 canvas_id 定位所属页面。沿用宿主页面能力检查，过时页面提示刷新。

### 4. 写入与回读

- `workflowDocument.ts` 复用 snapshot、resolvePatch、validateWorkflow。完整图支持宿主 0.4 与 1 的原生格式。Patch 在副本上执行 add、remove、replace、move、copy、test，失败返回 failed_index、path 和原因。异步检查后重新确认目标和当前草稿。调整已有节点时保留无关人工编辑。
- `onlineCanvas.ts` 复用 planPatch、validateFields。可定位的控件、标题和位置原位修改，结构改变走一次正常 loadGraphData 并读回。加载失败仅在原目标尝试恢复。两种原生控件表示互相矛盾时拒绝。返回小型变化摘要，readback 用公开名 workflow_get。
- `draft_update` 先将所有键与当前实例 editable_parameters 对齐，再用 planWidget 和 `parameterBinding.ts::validParameter` 逐项检查。非声明字段、禁用、接线接管、只读、非法值均在首次写入前拒绝。ASTRO_FILE_SOURCE 和 ASTRO_FOLDER_SOURCE 属于 Input，来源路径由构图入口写入，保留原生 Patch 设置来源的能力。
- 应用时共享 `writeWidget`、宿主 change 通知和撤销记录。回读实际 Widget 值，写后异常按未确认处理。节点和 Inspector 沿用 `renderer.tsx` 同一控件。可见节点按 U07 防抖 200 ms，下游只标记 stale。MCP 不自行点刷新，不把本次完成等同于图像就绪。

### 5. 保存、未确认和变更通知

- `workflowActions.ts::saveDraft` 与 `workflow/canvas/workflows.py` 负责路径、冲突、落盘和关联。普通保存要求已有文件，另存默认不覆盖。成功返回 path、file_revision、sync_state，另存后保留 canvas_id。文件已写但关联或列表失败返回 partial，写入结果不明返回 unconfirmed。
- 复用 `CanvasBroker.finish` 和 _valid_draft。校验原命令号、目标、节点、字段和实际值，保留 warning_code、warning、stage、reason_code 等已有证据。损坏的成功回执在票据层记为 unconfirmed，首次与回查一致。回查时不要求原页面仍在线。票据过期、淘汰或宿主重启后不能推断未执行。
- `CanvasCalls.online` 当前不转交 on_change。建议从工具提供回调，在定位页面后绑定内部 session，经 dispatch 交给首次建票者。仅确认实际改变图的 replace、patch、update 触发 `mcp/runtime/connections.py::record_canvas_change` 一次。避免将纯保存、unchanged、拒绝、失败或回查记录为图编辑。保留晚回包通知和断连清理。
- 编辑不主动提交任务，保留宿主自动队列设置。若页面返回 AUTO_QUEUE_ON_CHANGE，MCP 原样传递提示，不能据此报告已有任务号。不要用新 ID 自动重放结果未确认的写入。

### 6. 发布前对齐

逐项记录工具、服务方法、读写影响以及授权依据，新调用不能套用旧 59 项授权。核对 `mcp/server.py::INSTRUCTIONS`、`discovery.py::GUIDE_RULES`、随包管理 Skill、`docs/modules/{mcp,workflow}.md`、`docs/api/mcp/{contracts,examples}.md` 和 `docs/api/README.md`。指南说明搜索用 next_cursor，自动队列与 Agent 主动提交分开。按实际注册生成 `docs/api/inventory.json`，核对分类数量、工具签名和调用示例。记录发现清单与典型调用的返回体大小。

| 工作项 | 工作 | 交付结果 |
| --- | --- | --- |
| 整理发现入口 | 核对 `src/astrophoto/mcp/discovery.py`、`tools/{canvas,node_tuning,workflow}.py`、工具 Schema、使用指南和实际可用性。承接[产品审查 P1-05](../phase2/step-2.5.md#交接到-phase-3) | 通过 list_tool_categories → list_category_tools("workflow") → call_tool 可发现整图和单节点两组操作，也能找到画布 ID。类型搜索与前端同源，单个软件异常只影响自己的节点 |
| 接入画布 | 对照 `mcp/api/`、`host/services/` 的现有公开边界，逐项映射草稿探查、整图替换、补丁、保存、另存和回执 | 有目标时可直接查节点。概览不带整图或图片，完整 JSON 按需读取。新工具逐项记录公开服务与授权依据，既有 59 项授权不自动外推 |
| 读写节点 | node_describe 返回类型定义、约束、description、可选 tuning。node_inspect 返回实例实值、输入和端口状态。node_update 只写声明参数 | 写回后区分参数已生效与新图是否就绪。可用集合、语言与前端一致。单节点请求不能改线或改其他节点 |

### 在线画布定位

**Q6.1 已确认 B。** Agent 先发现已打开的画布，从结果中选择目标。每次读取、编辑、请求节点预览、比较、保存、另存和执行指定画布时均显式携带 `canvas_id`。单节点操作再提供 `node_id`。画布发现与已有任务查询沿用各自的定位方式。

```json
{"canvas_id":"tab-001","name":"NGC7000","active":true,"modified":true}
```

```json
{"canvas_id":"tab-001","node_id":12}
```

- ID 在打开的画布实例生命周期内稳定。未保存的画布也可定位。同一实例改名保留 ID，关闭后重开同一文件分配新 ID。名称仅供用户识别。
- 页面与连接由内部路由管理。目标切到后台时拒绝写入，等用户切回再重读。若 ID 已失效，重新发现画布，避免按同名文件或当前前台画布自动替换目标。
- 画布身份与预览缓存的标签归属一致。示例 tab-001 是简写。直接写入见 Q6.2。本期以主图为设计和验收范围。Q6.3 暂缓子图调用、层级定位、内部编辑及专用异常处理，后续承接待定。

### 工作流探查

**Q7.3 已确认。** 本期仅面向纯 AstroPhoto 主图。按本项目节点登记来源和软件可用性确定节点列表（listnode）。其他项目节点、ComfyUI 自带节点及混合图的兼容处理留待后续。画布、原生 JSON 格式和执行队列继续使用 ComfyUI 宿主能力。

**3.2 · 产品审查 P1-05。** 从 `src/frontend/src/host/canvasBridge.ts`、`bundles/nodeAvailability.ts` 和 `features/nodes/NodeCatalogView.tsx` 统一搜索、详情和添加的可用性判断。只向当前已登记且涉及查询的扩展询问状态。某软件状态读取失败时保留 Core 与其他可用结果，指出受影响的软件及原因，不能把未确认的类型标为可添加。宿主定义读取失败仍需明确报告。

**Q7.2 已确认 B，预留 C。** 各层读取同一 canvas_id 对应的实时主图草稿，包含未保存修改。Agent 按问题选择读取范围，已有目标时可直接进入对应层。

1. `workflow_inspect` 提供节点 ID、类型及连线端点。用边列表保留分支、汇合和未连接节点。默认省略布局、完整参数和图像。
2. `node_inspect` 定位实例，读取实际参数、直接上下游及可用结果。需要理解参数效果时，按类型读取声明。
3. 需要视觉证据时按端口和帧请求预览或对照，沿用 Core Preview 按需计算规则。单图使用 node_preview，双图使用 node_compare。
4. 复杂改线或完整构建前可用 `workflow_get` 获取原生 JSON，读取目标为在线草稿。探查不会主动修改、保存或提交正式任务。

```json
{
  "canvas_id": "tab-001",
  "nodes": [{"id": 1, "type": "FileSource"}, {"id": 3, "type": "Denoise"}, {"id": 5, "type": "Stretch"}],
  "edges": [{"from": [1, "file_path"], "to": [3, "image"]}, {"from": [3, "result"], "to": [5, "image"]}]
}
```

以上类型名为简写。方案 C 留待后续，可以在概览入口按起始节点、方向和深度读取局部依赖，复用相同节点 ID 与边格式。首期验收覆盖 B。

本 Feature 移除工作流文件及目录管理的新增需求，包括文件列表、创建、打开、关闭、导入、复制、移动、重命名、删除和目录操作。画布发现及已确认的 Q7.1 保存与另存为独立保留。此次范围调整仅涉及开发计划。

## 模型看到的操作与约束

### 工具定义

**已在 workflow 同组发现以下 12 项职责，含现有工具复用和改签名。** 这是 3.2 的交付范围，分类里原有的独立文件和队列工具另计。下表方法均属于 HostServices.canvas，现有签名为 `online(canvas_id, action, command_id=None, **fields)`。

| 工具 | 模型传入 | 公开方法 / 动作 | 返回与影响 |
| --- | --- | --- | --- |
| workflow_canvases | 无 | canvases → draft_list | 每个标签的 canvas_id、name、active、modified |
| workflow_inspect | canvas_id | online → draft_inspect | 节点 ID 和类型、端口边，不带整图和图片 |
| workflow_get | canvas_id | online → draft_get | 当前原生草稿、revision、modified、editable |
| workflow_replace | canvas_id、workflow、command_id | online → draft_replace | 整图加载，返回修改后的修订 |
| workflow_patch | canvas_id、patch、command_id | online → draft_patch | 原生数组下标寻址，返回 render、变化摘要或失败项 |
| node_search | query、limit、cursor，可选 canvas_id | dispatch → node_search | count、items、next_cursor，必要时附故障软件提示 |
| node_describe | node_type，可选 canvas_id | dispatch → node_describe | 当前语言的声明、约束、提示和能力，按需读取 |
| node_inspect | canvas_id、node_id | online → draft_node | 参数实值、可写项、输入输出、邻边、观察到的结果 |
| node_update | canvas_id、node_id、parameters、command_id | online → draft_update | 只改本实例的具名参数，返回实际值 |
| workflow_save | canvas_id、command_id | online → draft_save | 已关联文件原位保存，未关联提示先另存 |
| workflow_save_as | canvas_id、path、command_id、overwrite=false | online → draft_save_as | 首次保存或另存，成功后新路径成为当前关联 |
| canvas_command_status | command_id | receipt | 回查原始票据，区别于 workflow_status 的正式任务 |

在 `mcp/api/canvas.py` 中先按 command_id 校验原回执，再向模型投影，内部 session_id 不作为下一次调用的必填项。直接写入没有强制 expected_revision。revision 表示读到或写完的草稿版本，file_revision 表示已保存内容的摘要。回执不明先查原号，随后仅核对原画布、参数或文件，不自动重发。

- 构图工具负责节点增删、连线、布局和跨节点编辑。单节点工具按需读参数、调参、取图和对照。两者共用节点定义查询。
- 两套工具共享当前画布及未保存状态。构图后可直接检查节点，调参后从整图读回相同值。工具分工不增加第二份工作流或另一套编辑命令。
- Core 已确认由端口声明预览能力、节点补充特殊交互。单节点检查与取图需覆盖一个输出端口有多张图的情况。Q9.2 已确认首次按零基 index 选图，后续按 frame_id 定位同源帧。具体输入依赖由节点执行策略决定。
- 现有 `src/astrophoto/mcp/discovery.py` 分别列出 `canvas`、`workflow` 和 `node`。实施时核对分类清单、使用指南和示例，确保构图及调参工具在同一组可发现。分组调整不改变文件保存和正式执行的触发条件。
- 从节点取图时，Core 按默认规则或显式执行策略准备必要输入。Agent 选定要看的输出，前端和 MCP 共享本轮有效结果。Q9.1 已确认两种工具共用 Core Preview，选帧沿用 Q9.2，等待策略待定。

### 后续步骤的接口草案

[3.3](step-3.3.md) 统一交付取图、比较、决策、正式任务和旧接口清理。以下仅保留衔接信息，不能按新语义提前发布。

| 工具 | 主要入参 | 返回值与副作用 |
| --- | --- | --- |
| `node_preview` | canvas_id、node_id、port、index 或 frame_id、stretch | 成功返回一个 PNG ImageContent 及元数据 |
| `node_compare` | canvas_id、node_id、port、frame_id、stretch | 成功返回同一比较组的两个 PNG ImageContent，顺序为 best、current |
| `workflow_run` | canvas_id、revision、request_id | 提交主图一次，返回任务号或未确认状态 |
| `workflow_status` | task_id 或 request_id 二选一 | 任务状态、提交回执或产物清单 |
| `workflow_cancel` / `artifact_get` | task_id / artifact_id | 请求取消指定任务 / 返回产物引用及可用状态 |

### 按名称调参与参数影响说明

**Q8 已确认 B。** 单节点调参使用稳定的 Parameter ID。前端复用组件装配时建立的参数绑定，按节点实例找到实际控件，应用与手动编辑一致的写回和变化通知，随后由宿主序列化。复合控件如 area 也按一个参数提交。结构修改仍走工作流 JSON Patch。

**Q20.1 已确认 B。** 同一个 `Parameter` 上的 `description` 简述用途，可供前端 Tooltip 和 Agent 共用。`tuning` 按需提供自然语言提示，说明调整方向、图像变化、可能的副作用及观察区域。Q20.2 已选 C。英文原文与节点内 translations 按字段派生。下例为示意降噪算法，取值和效果须由具体软件适配时核实。

```python
strength = Parameter(
    "strength", "Float", default=0.35, min=0.0, max=1.0, step=0.01,
    display_name="Strength",
    description="Control background noise smoothing.",
    tuning=(
        "Higher values reduce grain but may erase faint nebulosity and small stars.",
        "Lower values preserve more detail but may leave more grain.",
        "Compare empty sky, nebula edges and small stars in the same frame.",
    ),
)
```

中文环境下 `node_describe` 展示“降噪强度”。若仅缺 `strength.tuning`，提示沿用英文，其余已有翻译不变。`node_update` 始终使用 `strength`。工具发现只返回简短用途。Agent 首次需要调节该类型时，通过 node_describe 获取参数含义、范围、步长和调参提示。node_inspect 提供实例当前值。重复调参可复用同一声明，声明变化后重新获取。枚举说明按选项描述，区域参数说明单位和坐标基准。缺少效果说明时仅给已有信息。

例如降噪强度 0.35 → 0.45 只提交 strength。没有对应新图时不能报告 ready。3.3 再对照同帧、同区域、同一显示曲线的 best 与 current。以下使用当前隔离宿主已有的乘法节点作为可复现样本。

### 端到端调用样例

首次调用 usage_guide，随后 list_tool_categories → list_category_tools("workflow")。以下为按顺序传给 call_tool 的参数，每行一次调用。用列表中 A 的真实 UUID 替换示例画布号，写操作各用独立 UUID。假设 A 已有 1 → 12 → 15，未知节点 ID 时先查概览。

```jsonl
{"name":"workflow_canvases","arguments":{}}
{"name":"workflow_inspect","arguments":{"canvas_id":"aac05311-f207-47fe-956b-999e4fa2eb65"}}
{"name":"node_search","arguments":{"query":"像素乘法","limit":10}}
{"name":"node_describe","arguments":{"node_type":"TestMultiplyPixels"}}
{"name":"node_inspect","arguments":{"canvas_id":"aac05311-f207-47fe-956b-999e4fa2eb65","node_id":12}}
{"name":"node_update","arguments":{"canvas_id":"aac05311-f207-47fe-956b-999e4fa2eb65","node_id":12,"parameters":{"factor":3.0},"command_id":"45ca4c71-89cb-41cf-828d-f07b02674330"}}
{"name":"workflow_get","arguments":{"canvas_id":"aac05311-f207-47fe-956b-999e4fa2eb65"}}
```

预期 `node_describe` 中 factor 为 Float、默认 2.0、范围 0–10、步长 0.1，中文名“乘法系数”，有两条 tuning。更新回执摘要为 `{"state":"completed","node_id":12,"parameters":{"factor":3.0},"render":"local"}`。再改 4.0，回读节点、Inspector 和草稿都是 4.0，声明默认值仍为 2.0。若第一轮断线，用 `canvas_command_status(command_id="45ca4c71-89cb-41cf-828d-f07b02674330")` 核对后再继续。

## 验收场景（待验证）

| 场景 | 操作 | 验收预期 |
| --- | --- | --- |
| S3、S10 产品审查 P1-05 | 分别在未登记、已禁用、状态查询 404 或超时、恢复可用时，核对前端和 MCP 的搜索、详情与添加 | 未登记的软件状态请求为零。FileSource 和其他健康扩展始终可发现并添加，故障软件的节点不可误加，恢复后重新可见。记录各软件请求与实际结果 |
| S3、S8–S10 发现到构图 | 真实 MCP 分类查询、获取目标、构图、读详情、连续两次按名改参，读取完整草稿 | 用户可见每次修改，指定目标与数值一致。软件禁用和未登记类型不出现在可新增列表。3.2 新流程不调用旧命令，3.3 再证明旧命令不可用 |

## 测试用例与断言

以下 24 组需在 Phase 3 Test 逐项核对。主责 T05、T06，同时验证 T01–T04、T10 的 MCP 接入。T12 验证 3.3 的旧命令清理，T13–T14 分开记录客户端、模型和用户验收。用例组数不等于 pytest 或 Vitest 收集数。

准备两张同名未保存画布 A、B。A 的原生主图有两条边，`AstroPhotoFileSource#1.file_path → TestMultiplyPixels#12.image` 和 `#12.result → TestResult#15.image`。加一条分支和一个未连接的同型实例 #27。#12 在 nodes 数组下标 1，默认 factor=2。B 也有 #12，factor=7。保留标题、坐标、分组、扩展字段、初始文件内容、写盘次数及队列调用次数作为对照。

| 用例 | 操作与故障注入 | 必须断言 |
| --- | --- | --- |
| 01 发现 | FastMCP 的 auto、legacy 两种模式，本机和非本机地址 | 顶层只有四入口，workflow 一次找到表内全部职责，无重复、未实现能力或非本机越权注册。检查工具入参 Schema |
| 02 分类调用 | 走 usage_guide → 分类 → call_tool。传不存在的名称、递归 call_tool、旧参数和未知字段 | 正常调用到正确服务。非法输入不分发，不用直调函数替代协议测试 |
| 03 身份 | 列出 A、B，切回、改名、另存、关闭后重开同名文件 | 未关闭时 ID 稳定，重开换 ID，旧 ID 失效。不能按名称替换 |
| 04 无页面 | 无连接、未绑定服务、页面装载中、只读画布、切到子图 | 分别核对空列表或明确错误、零写入、零离线替代。未开侧栏但页面已就绪时仍可用 |
| 05 分层读取 | 读概览、#12、完整草稿，先人工移动节点并保持未保存 | 概览有分支和孤立点，无整图、参数和图像。实例仅直接邻边，Result 标签映射到 result。完整图保留布局和扩展，零取图、保存、入队 |
| 06 翻译 | 中英文切换，只删 factor.tuning 的中文，再构造无提示参数 | 名称及用途保持已有翻译，缺项回退英文，未声明提示不生成。ID、默认值和实例值不变 |
| 07 派生 | 对比 TestMultiplyPixels、TestMultiplyPixelsBatch、TestResult | IMAGE_PATH 与 FOLDER_PATH 正确，批量独有 on_error，默认 stop 可选 skip。终点只有输入可预览。隐藏运行字段不可调 |
| 08 搜索 | 按中文、英文、别名、分类、ID、描述查找，构造 0、10、11 个命中 | 与前端同源，稳定 10+1，末页 null，游标不重复。改 query、limit、损坏游标、超额或乱序页拒绝 |
| 09 来源 | 注入原生、第三方、缺失模块、未注册工厂、无声明类型，模拟插件目录改名 | 限本扩展，只有真实可添加类型进入该工作流候选。详情与新增同判据。宿主定义整体失败有诊断 |
| 10 软件范围 | 无登记、只查 Core、只查 A 软件，同一软件多个节点，空搜索 | 无关请求数 0，涉及的每个软件至多查一次。空查询按已登记候选，零命中不查 |
| 11 故障隔离 | 软件甲上轮 true，本轮禁用、404、超时或抛错，乙健康，随后甲恢复 | Core、乙可搜可加，甲消失且不可添加，警告含软件与原因。恢复后重现。收藏未丢失，旧慢回包不能复活旧状态 |
| 12 调参 | 交换控件顺序，插入非序列化控件，按 factor 写 3.0、4.0，再写 4.0 | #12 实值与原生序列化一致，#27、B 和类型默认值不变。前两次 local，最后 unchanged，重载 0 次 |
| 13 数值 | 0、10、0.1、浮点步长误差、−0.1、10.1、0.05、字符串、布尔及非有限数 | 允许合法边界。错误在对应边界拒绝，不进行类型强转。非有限数在服务层测试，不能用非法 JSON 伪造正常请求 |
| 14 复合参数 | TestCrop.area=[1,2,8,9]，TestSubtractPointMean.sample_points=[[1,2],[3,4]]，再清空 | 整个参数按一个值写回，Inspector 和保存读回相同。负坐标、零宽、错误维数拒绝。图像尺寸相关计算另测 |
| 15 写入范围 | 提交空映射、未知字段、source、pos、连线、隐藏字段、只读或已接管控件，合法 factor 与非法 on_error 混合提交 | 预检失败时前项也未写，无回调、无变更记录。来源可用完整图或 Patch 单独设置 |
| 16 复合类型 | Boolean、Combo、Int、FileSelections 写入合法值及错型、重复或含路径的文件名 | 保持真实控件格式，FileSelections 为 JSON 字符串数组的文本，允许 "[]"。不将范围以外的业务校验算作已完成 |
| 17 人工插入 | 调参前移动、改别的字段、改同字段、删节点。异步软件检查时切到 B | 无关修改保留，同字段后写生效，节点消失返回 NODE_NOT_FOUND，切走拒绝且 A、B 均不变 |
| 18 渲染 | 整图替换，六种 Patch，转义路径，标题与位置，混合改线，最后一项失败，两份控件值冲突 | 局部零重载，合法结构改动正常加载一次，非法补丁报告具体项且整图不变。宿主读回不符时验证恢复和恢复失败 |
| 19 结果时序 | 可见节点连续改参、折叠、下游连续两次 inspect、重新展开、迟到旧图 | 当前节点按 U07 合并请求，旧图不算新结果。下游两次 stale，重取后才 ready。未挂载与无能力可区分 |
| 20 保存 | 临时普通保存、首次同名另存、同名冲突、显式覆盖、目标已打开、改后原位保存 | 验证 WORKFLOW_PATH_REQUIRED、WORKFLOW_EXISTS、WORKFLOW_OPEN、路径关联、文件摘要、重开实际值和磁盘写次数。在线 get 与独立文件读取允许不同 |
| 21 异常 | 列表同步失败、文件 5xx、发出后断线、回执缺字段或指向另一节点、写后通知抛错 | 已写未同步为 partial，无法确定为 unconfirmed，未写拒绝为 rejected。保留证据，回查不重发 |
| 22 票据 | 同号同内容、同号换参数、超时后晚到、等待者取消、淘汰、宿主重启 | 同一有效票据目标动作至多一次，冲突明确拒绝。可确认的迟到完成仅通知一次，未知原号不推断失败。单独计算定位用 draft_list |
| 23 副作用 | 自动队列关闭、变更即执行、原生事件通知；超大补丁、超限请求或回包 | MCP 不主动入队或更改设置。保留 AUTO_QUEUE_ON_CHANGE，不能当作任务回执。小摘要可读回整图，超限按读写阶段分类 |
| 24 交付 | 比对实际注册、清单、示例、发行包，走真实客户端构图和两轮改参 | 每工具有唯一分类、可校验示例及公开服务映射。无扩展 HTTP 回退，旧文件读取和独立 HTTP 仍工作。旧对照若保留必须仍能取得 input_ref。真实页面单独留证 |

## 测试代码实现顺序

1. **基线与迁移。** 在 `phase3-test/migration.md` 记录实施前 SHA、测试收集结果、旧断言 → 新断言 → 保留理由。3.2 触及的旧用例优先对照 `8844a377`。先补独立 HTTP、已保存文件和连接记录覆盖，再按 3.3 切换清单替换只验证旧五命令的断言。
2. **声明与发现，01–02、06–09。** 扩展 `tests/nodes/test_declarative_registration.py`、`tests/integration/test_node_components.py`，同一 Registration 对照 V3、widgets 双语字段与工具结果。改 `tests/mcp/protocol/discovery/test_disclosure.py`、`connection/test_entry_handshake.py`（同一 protocol 目录），用 Client 读取真实清单。扩展 `tests/mcp/domains/canvas/test_canvas_selection.py` 验证游标、页面选择与返回校验。
3. **服务与回执，03–05、12、17、20–23。** 改 `tests/mcp/support.py::canvas_services` 的仅 apply 替身，增加按动作响应的页面。复用 `tests/integration/test_canvas_direct.py` 的 _agent、_page 连接真实 FastMCP、HostServices、aiohttp 和票据。新增处理定位及业务两条消息的辅助函数，不能沿用只接一条消息的 _reply。

```python
# 在单页面 _agent / _page 上下文内。仅示意拟写的核心断言，页面回包仍为替身。
command = str(uuid4())
pending = asyncio.create_task(call("node_update", canvas_id=tab, node_id=12,
                                   parameters={"factor": 3.0}, command_id=command))
listing = await page.receive_json(timeout=3)
assert listing["action"] == "draft_list"
await page.send_json({"command_id": listing["command_id"], "state": "completed",
                      "canvases": [{"canvas_id": tab, "name": "A", "active": True, "modified": True}]})
edit = await page.receive_json(timeout=3)
assert (edit["action"], edit["command_id"], edit["canvas_id"]) == ("draft_update", command, tab)
assert edit["node_id"] == 12 and edit["parameters"] == {"factor": 3.0}
await page.send_json({"command_id": command, "state": "completed", "canvas_id": tab,
                      "node_id": 12, "parameters": edit["parameters"], "revision": str(uuid4()), "render": "local"})
reply = await pending
assert not reply.is_error and reply.data["parameters"]["factor"] == 3.0
receipt = await call("canvas_command_status", command_id=command)
assert receipt.data["state"] == "completed" and receipt.data["command_id"] == command
```

4. **失败注入。** 正式测试在 finally 回收未完成任务。扩展 `tests/integration/test_canvas_{binding,broker_edges,receipts,api}.py`、`test_workflow_direct.py`、`tests/mcp/protocol/connection/test_http_sessions.py`。用 Event 控制回执时序，分别统计定位、实际写入和通知。校验原号 HTTP 与 MCP 的共同业务字段，覆盖 UTF-8 字节边界、损坏回复、断开和无服务。禁止模拟成功替代磁盘或 UI 断言。
5. **前端目录，06–11。** 扩展 `src/frontend/tests/components/{NodeSearch,NodeCatalogVisibility}.test.ts`。用 vi.fn 统计每个软件请求，控制独立 Promise 的拒绝、超时与乱序。用同一组宿主定义分别跑目录、桥接搜索、详情、点击和拖放，比较 ID 集合、语言及实际 createNode 次数。测试恢复时保留书签。
6. **前端画布，03–05、12–23。** 建议新增 `src/frontend/tests/host/onlineCanvas.test.ts`，复用宿主替身和实际 onlineCanvas、resolvePatch、writeWidget。伪造双标签、控件、serialize 和 loadGraphData，统计回调、加载、保存、队列次数，读回必须来自实际变化的控件。扩展同目录 `workflowActions.test.ts`、`WorkflowCacheRecovery.test.ts` 与 `../components/DeclaredPreview.test.ts` 验证保存、标签、Inspector 及过期状态。
7. **工具与发行，24。** 更新 `tests/packaging/test_mcp_service_boundary.py` 的 TOOL_STEP 与进度检查、`test_contents.py` 的旧 6 类和 59 项断言。保留独立期望集合与禁止回环检查。运行 `test_api_inventory.py` 验证生成、源码定位、签名和每个示例，不能从被测清单自身生成期望值。
8. **回归。** 生成清单并审阅差异后运行定向和全量检查，记录退出码、数量、跳过原因、构建版本和失败证据。测试阶段核实 test-nodes 依赖和 Chromium 已就绪。为避免 uv 同步时移除可选测试依赖，各命令使用同一依赖组。

```sh
uv run --frozen --group test-nodes python -m scripts.api_inventory --output docs/api/inventory.json
uv run --frozen --group test-nodes pytest -q tests/mcp/domains/canvas tests/mcp/protocol/discovery tests/integration/test_canvas_direct.py tests/integration/test_canvas_receipts.py tests/packaging/test_api_inventory.py tests/packaging/test_mcp_service_boundary.py
pnpm -C src/frontend exec vitest run NodeSearch NodeCatalogVisibility onlineCanvas workflowActions WorkflowCacheRecovery DeclaredPreview
uv run --frozen --group test-nodes ruff check src tests scripts __init__.py
uv run --frozen --group test-nodes pytest -q -rs
pnpm -C src/frontend typecheck
pnpm -C src/frontend lint
pnpm -C src/frontend test
pnpm -C src/frontend check:build
pnpm -C src/frontend check:proxy
pnpm -C src/frontend check:design
```

9. **实机。** 迁移 `src/frontend/tests/host/canvas-bridge.mjs` 中旧工具及原生混合图样本，独立保留文件与宿主专项。用隔离宿主和真实客户端，不开侧栏，用户准备两个标签。Agent 在 A 构图、改两轮、读回，用户切 B，Agent 再写 A 应被拒。切回 A 后显式另存、修改、保存、重开核对。自动队列关闭时统计任务增量为零；开启时单独记录宿主行为。用户确认画布与 Inspector 的实际显示。脚本、客户端、模型取图、人工验收分别记证，3.3 前不声明视觉闭环完成。

10. **验收结论。** 在 Phase 3 Test 的 review.md、report.md 及 Feature 日志中分别记录审查、实测与用户确认。保留原始请求号、读回参数、磁盘和调用次数。独立审查按 P0–P2 列举发现，修复后回归并复核。未验证项逐项列出。

[阶段总览](plan.md) · [测试计划](../phase3-test/plan.md) · [测试矩阵](../phase3-test/test-matrix.md) · [实机步骤](../phase3-test/acceptance.md)
