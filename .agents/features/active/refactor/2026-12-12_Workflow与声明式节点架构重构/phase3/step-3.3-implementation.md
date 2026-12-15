# Step 3.3 · 逐文件实现与调用契约

[主计划](step-3.3.md) · [源码基线](step-3.3-context.md) · [测试与验收](step-3.3-tests.md)

**已按本方案实施，偏差见[实施记录](step-3.3-progress.md)。** 下文给出可直接按顺序落地的一套工程建议。行为以主计划和用户确认的需求为准。新增函数名、内部动作、状态拼写、字段和接口样例是实施前设计。后续用户授权实施本计划时逐项记录采用的工具、公开服务、偏差和未验证项。不要把历史的 59 项直连授权外推给新入口。

## 实施顺序与职责

路径均相对仓库根。`A` 代表 `src/astrophoto`，`F` 代表 `src/frontend/src`。按本页从上到下做完，只有一次 Step 3.3 交付。先建通路，再切换消费者，最后退出旧协议。测试文件、旧断言去向和运行命令见[测试说明](step-3.3-tests.md)。

| 顺序 | 可观察结果 | 主要改动 |
| --- | --- | --- |
| 1 | 节点未展开时仍能取得与 UI 同源的声明图 | 页面快照、顺序、协议能力与发现 |
| 2 | 同一输出按需返回一张或两张图 | Core 共享服务、帧定位、基准和比较 |
| 3 | Agent 确认一轮，收尾恢复实际最佳值 | 版本核对、控件写回、回读、清理 |
| 4 | 同一草稿能独立正式运行、回查、取消、读产物 | 提交动作、任务号、受管输出 |
| 5 | 模型只看到新调用方法 | MCP 工具与旧接口退出、清单和文档 |

### 先固定工具契约

所有工具继续通过 `usage_guide → list_tool_categories → list_category_tools("workflow") → call_tool` 调用。代码边界为 `mcp/tools → mcp/api → HostServices.canvas 或 HostServices.workflow → 领域服务`。继续使用 strict 输入与明确签名。禁止把内部 action、图快照、文件路径、session_id 或序列号当作取图工具的自由入参。

| 工具 | 输入建议 | 返回和副作用 |
| --- | --- | --- |
| node_inspect | 已有 canvas_id、node_id | 实际参数、editable_parameters、有效状态、直接边和 preview_ports。可获取时补每个预览端口的可选帧数，不执行算法 |
| node_preview | canvas_id、node_id、port，direction 默认为 output，可选 index 或 frame_id、stretch、linked、region | 一张 PNG 及元数据。首次有效的自有计算输出建基准。输入、来源和转交的上游像素只查看。已有 best 不被普通取图覆盖 |
| node_compare | canvas_id、node_id、port，序列使用 frame_id，展示参数同上。仅输出 | 在一次 ToolResult 中按顺序交付 best、current，两版的实参取自对应计算。没有可比候选时不给假双图 |
| node_decide（建议） | canvas_id、node_id、port、frame_id、best、current、choice、finish=false。收尾时附 command_id 和本轮 parameters 的名称列表 tuned_parameters | 按服务端查到的两个版本作决定。接受、保留、未定或取消。仅收尾需要改草稿时执行一次具名写回。回执区分决定、写回与最终核对 |
| workflow_run | canvas_id、revision、request_id | 新签名替换旧签名。revision 用最近一次草稿回执的修订。只给本次正式提交使用，不改变 3.2 的直接编辑规则 |
| workflow_status | task_id 或 request_id 恰好一个 | 前者查询任务，后者恢复提交回执并查同一任务。无证据时为 unknown 或 unconfirmed |
| workflow_cancel、artifact_get | 分别是 task_id 和产物列表返回的 artifact_id | 指定取消并另查终态。产物按原任务核对可用性和引用，不提交新任务 |

- `canvas_id`、`command_id`、`revision`、`request_id` 用 `mcp/api/contracts.py::CanonicalID`。node_id 复用 NodeId。端口按声明 ID，不接收显示标题或任意路径。index 为严格非负整数，不接受 bool。frame_id 是 Core 返回的非空标识，整组可能为 `group`。best、current 是原样返回的版本串，不能用 CanonicalID 校验。
- 首次多帧 index 从 0 开始，已知 frame_id 直接选它。两者互斥，仅唯一可用帧可省略。多帧比较固定 frame_id，不按可能已重排的序号。单图首次调用后也能使用返回的 frame_id。判断始终带回该标识。
- stretch 为 none、normal、strong，默认 normal。linked 为严格布尔，默认 true。region 省略时整幅，提供时为预览图左上原点的四个整数 x、y、w、h，宽高正数。复用 render_pixels 的越界和方向处理。不要增加节点倍率、修改 Crop 参数或改变用户窗口。若暴露不同坐标单位须明确转换和验证。
- choice 只接受 accept_current、keep_best、undecided、cancel。finish 是结束意图。cancel 不接受 finish=true。tuned_parameters 是本轮实际调过的字段 ID，不接受模型给出的“最佳参数值”。写入值只能取自有效的最佳快照。若没有需要写回的字段，不构造空的 node_update。
- 方案约定 node_preview 的首次建基准只影响临时预览状态，node_compare 不采纳候选。按项目已有注解准确声明有无副作用，不能把可能写回画布的 node_decide 标成只读。工具说明写给 Agent，内部调用细节留在这里。

### 建议调用形态

```text
register_node_tools
  node_preview → mcp/api/canvas.preview → CanvasCalls.preview
  node_compare → mcp/api/canvas.compare_previews → CanvasCalls.compare_previews
  node_decide  → mcp/api/canvas.decide_preview → CanvasCalls.decide_preview
     读图部分共用 CanvasCalls.online(canvas_id, "draft_preview", node_id=...)
     → 共享图解析与 PreviewService → 输出版本和必要图片
     仅需改草稿时 → online(canvas_id, "draft_update", command_id, on_change=..., ...)
register_workflow_tools
  workflow_run → mcp/api/workflow.run → CanvasCalls.online(canvas_id, "draft_run", request_id, revision=...)
  workflow_status / workflow_cancel / artifact_get → WorkflowCalls → WorkflowExecution
```

这里的点号用于表示文件内函数，实际变量和调用按本项目风格命名。服务内部用明确的参数和结果类型。图像保留 bytes，页面和 MCP 适配层各自编码。无需给每一层都再复制一份完整 Pydantic 模型。预计改现有业务文件即可。若某个独立职责确实需要新文件，先检查同名实现和所有调用方，在报告中列明。

## 1. 让 UI 和 MCP 得到同一个计算快照

### 页面侧

1. **修改 F/node_components/preview/graph.ts 与 DeclaredPreview.tsx。** 将组件内的 nextSnapshot 移到与 graphInputs 同级的共享函数，如 `nextPreviewSequence()`。组件普通请求、大图对照和新页面动作都在最终采集图时从同一计数器递增。图与序号在同一个同步段取得，不能先读旧图、await、再分配更新的序号。`selectionWidget.tsx` 的 members_only 不更新全图，保持原行为。
2. **修改 F/host/onlineCanvas.ts。** 在已有 guard、nodeBindings、纯声明根图校验和节点查找之后，新增只读动作 `draft_preview`。先等待 `cacheNode(host,node)` 同步成员，校验 tab_id 等于 canvas_id、执行 ID 与根节点对应，复查前台、当前节点对象、连接和过期时间。若存储未就绪返回实际原因。沿用授权类型的可用性判断，不能为隐藏组件调用挂载或打开侧栏。
3. 同步读取 `graphInputs(host,bindings)` 和 `defaultPreviewFactor.value`。复用 effectiveInput、动态端口数值排序、旁路与静音。使用整张声明计算图供 update 判断失效，计算只走所请求依赖。不要把只含祖先的局部图当整图提交，否则会注销其他分支。禁用目标或缺失有效输入时明确定位节点和端口。`draft_node` 已有 results 表示查看器观察值，保持其含义。
4. **修改 F/host/canvasBridge.ts。** 继续用 handle 的 draft_ 分支，成功时附实际 revision。允许 draft_preview 使用与 draft_get 一样的 4 MiB 减 1 字节回复上限，超限明确拒绝。其余小回执维持原预算。不要在 WebSocket 发送 PNG、FITS、浏览器截图或用户未请求的文件字节。不能将快照原样放进外部工具返回。
5. **协议同步。** 建议将 scoped_nodes 从 3 同步升至 4，涉及 F/host/canvasBridge.ts、A/host/canvas_bridge.py、当前页面夹具和相关说明。旧页面不接新动作，提示刷新。保持旧页参与多页面覆盖检查，合法新页可继续工作。若采用独立能力位，验证等价行为并记录偏差，不保留新版工具向旧动作回退。

以下是浏览器到宿主的内部回复示意，简化为三节点。业务代码必须取真实控件值、路径、UUID、全局倍率和序号。

```json
{
  "state":"completed",
  "command_id":"6e1e8070-f574-417f-a360-a9f19614aace",
  "canvas_id":"aac05311-f207-47fe-956b-999e4fa2eb65",
  "revision":"51bc1d26-7fda-4572-b46f-d71d66c43fab",
  "node_id":12,"sequence":37,"binning":2,
  "graph":{
    "1":{"type":"AstroPhotoFileSource","inputs":{"source":"C:/fixtures/Light_0032.fit"}},
    "12":{"type":"TestMultiplyPixels","inputs":{"image":{"node":"1","port":"file_path"},"factor":3.0}},
    "15":{"type":"TestResult","inputs":{"image":{"node":"12","port":"result"}}}
  }
}
```

### 宿主侧

- **A/workflow/canvas/schemas.py** 将 draft_preview 放进 DRAFT_READ、CanvasCommand.action 和 validate_draft 的 node_id 分支，限制额外字段。命令只带画布与实例。页面回包由服务验证，取图参数由 MCP 边界和 Core 分别负责。
- **A/workflow/canvas/routes.py、service.py** 调整 on_reply 的大回包名单。_valid_draft 按动作检查 canvas_id、revision、node_id、整数序号、倍率、graph 及目标存在。不能让伪成功进入算法。普通错误沿用 receipt_error 和阶段信息。票据只传快照，WebSocket 接收循环不得等待新页面命令，避免 cache_result 或下一条回执被自己阻塞。
- **A/host/services/canvas.py** 给 CanvasCalls 增加公开的 preview、compare_previews、decide_preview 和只读计数能力。内部统一 `await self.online(canvas_id, "draft_preview", node_id=node_id)`，复用 page_for、dispatch 及 check_binding。先完成页面请求再短期持有 `runtime.lifecycle.storage_request()`。存储不存在报实际状态，不由预览触发开库。MCP 不读取 runtime、storage、缓存内部表或业务数据库。
- **A/workflow/preview/schemas.py、routes.py、service.py** 将 Edge、SnapshotNode 及共同图字段放在 schemas.py。PreviewRequest 继续接受现有 HTTP 请求，不得把新命令号强加给 UI。将 Edge → Link、边数组 → tuple 和 Node 构建收在一个共享转换入口，兼容矩形与点集列表。保留原 HTTP 导入处需要的名称。抽出 `get_preview_service(storage, registrations, tab, node)` 复用 store.lock、check_active、Registration 过滤和惟一的 store.declared_preview。避免 circular import，服务不反向导入路由。
- **关联检查。** 将同一 canvas_id 用作 tab。按有效声明查询 port、direction。保留图中字符串形式的执行 ID，公开 node_id 仍是非负整数。对损坏字段、未注册目标、未同步 scope、缺连线、旧快照分别诊断。当前 phase3-test 的草稿读写在无开库时仍应可用。

`A/host/extension.py::on_load` 已向 runtime.previews 注入真实 Registration。不要硬编码 test、test_preview、50 个类型或节点名。不在 MCP 直接 import workflow、storage 或 astrophoto_software。`A/mcp/protocol/binding.py::canvas_binding` 负责缺服务错误。`A/host/services/__init__.py::_invoke` 是同步业务工作线程的封装，不能把 async request 作为普通返回值传给它。优先复用现有异步服务与生命周期上下文。

## 2. 单图、双图和缓存

### Core 负责结果身份

在 `A/workflow/preview/service.py` 落地，复用 `compute.py`、`cache.py`、`display.py` 和存储作用域。下列是职责建议，按现有风格合并相邻实现，不要求每个名称另建文件。

1. **数帧。** 当 node_inspect 需要补计数时，仅对声明可预览端口请求一次统一快照，复用 Planner.frames 和 image_members，在工作线程扫描，按方向及 port 返回 count。计数指可选候选，并不保证能解码。可复用一个 Planner 的 memo。不能因未开库、缺源或某端口失败让可读的实例参数消失，分别标明未获得计数的原因。只读计数不创建版本、不更新 best、不发全部文件名。不要把跨两次读取的不一致状态拼成同一实例。
2. **请求。** 取得 `snapshot = service.update(tab, graph, binning=..., sequence=...)`。和 browse 一样把 snapshot 带给规划，使用 `_plan_in_thread`，再传 `planned=(planner,items)` 给 request。避免 update 到 request 之间换图后把新图算给旧请求。直接沿用 _request 的 index/frame_id 规则，不照搬 browse 默认取第一帧的行为。
3. **区分像素所有者。** 请求目标来自 image.target 和调用参数，像素所有者来自 image.slot。确认方向为 output、槽属于 `tab_node_scope(tab,str(node_id))`、方向与端口对应、该输出由当前节点产生，才进入比较。输入、文件源、聚合、筛选、提取转交的上游像素仍可预览，不得误改上游 best。无只读能力说明原因。TestResult 只读 image 输入，不能运行入库或输出节点取图。
4. **建基准。** 仅 node_preview 在无有效同组 best 时对首个自有计算输出执行一次 set_best。检查和提升必须针对同一 current，不能先读后无条件覆盖。已有 best 时仅返回本轮单图；如图只用于查看，返回可观察的不可比较原因。换源或组失效时明确说明基准需要重新建立。node_compare 遇到无 best 引导先 node_preview，best 与 current 同版时提示暂无差异，不返回两张相同版本的图。
5. **比较。** 保留原 compare(image) 的 bytes 对约定，给新链增加能一次取得两版元数据与图片的入口。复用 _current、_best、cache.hold、_render、_verify。在持有两版引用时取各自 id、call.params、frame 和几何，释放前再确认引用未被替换。不能先渲染，再去可变表查元数据。首图用 best 求得曲线，次图传入同一实际曲线。不能用 current 先前的独立拉伸 PNG 充当第二张。
6. **对齐。** 同组按 scope、节点、输出、帧、输入角色、上游 key、倍率、实际参与成员核对。对比同一区域、通道设置、显示范围、尺寸和坐标基准。宽高不同直接说明不能对齐。相同尺寸的不同 Crop 选区也可能错位。对声明会改变几何且改动对应几何参数的情况保守报告不能对齐，不新增 WCS、通用仿射或节点名分支。局部观测区域不回写算法选区。
7. **部分失败。** 透传实际 total、succeeded、失败总数与有界失败摘要。缺图、已跳过的目标帧、源已替换、坏帧或无有效成员时不回上一张图。单帧索引与整组成功数分开表达。上游多选、批处理 stop/skip、require_same_size 和整组依赖继续由 Planner 与执行策略判断。
8. **取消与等待。** 首版优先直接等待 request 与 compare，沿用共享生产者。5 秒页面回执时限不用于限制算法。若取图未就绪，返回已知的 canvas_id、node_id、port、frame_id 或原 index、计算所对应的 revision、已知 version 与再次只读查询参数。不要伪造任务号或承诺断线后后台仍计算。若设置等待上限，写明实测依据、终止与再次查询行为。调用者取消、超时和存储关闭均需释放读者。compare 的 to_thread 以及 set_best 涉及的磁盘工作必须在工作线程真正退出后才释放存储租约，可复用 _plan_in_thread 的 shield 和收尾。不能持 store.lock 跨 await。

### 返回给模型的内容

`A/mcp/api/canvas.py` 用宿主公开方法返回的稳定值组装结果，核对请求目标、图像张数及顺序。`A/mcp/tools/node_tuning.py` 只负责输入契约、注入和 FastMCP 投影。参考已有 ToolResult、TextContent、ImageContent。bytes 在边界一次 base64 编码，结构化对象不要重复包含 base64。

```text
content[0]  TextContent   节点 12 / result / 第 32 帧。图 1 = best（factor 3），图 2 = current（factor 4）。
content[1]  ImageContent  mimeType=image/png，第一版的 PNG
content[2]  ImageContent  mimeType=image/png，第二版的 PNG
```

```json
{
  "state":"ready","canvas_id":"aac05311-f207-47fe-956b-999e4fa2eb65",
  "node_id":12,"direction":"output","port":"result",
  "index":31,"count":100,"frame_id":"frame-id-032","filename":"Light_0032.fit",
  "binning":2,"stretch":"normal","linked":true,"region":null,
  "images":[
    {"side":"best","version":"v002","parameters":{"factor":3.0}},
    {"side":"current","version":"v003","parameters":{"factor":4.0}}
  ]
}
```

示例版本及 frame_id 是缩写。实际图像数是一个或两个。只提供必要的目标、展示设置和对应版本实参。附图之外的关键信息也用短文字标出，兼顾只显示 content 的客户端。单图显示当前来源和是否建立基准。客户端不支持视觉时如实报告，不能用路径、文字、统计值或重复图片代替实图判断。

### 返回状态建议

| 已观察到的情况 | 内容与调用者下一步 |
| --- | --- |
| ready 或 partial | 图像已就绪。partial 另外标明失败范围。单图至少返回实际 version、frame_id、参数和当前基准信息；双图每个 images 元素都含 side、version、parameters |
| baseline_required 或 same_version | 没有基准时建议 node_preview。两者同版时标明当前基准，已有识别信息即可决定结束，不重复输出第二张 |
| pending | 仅在确有未完成工作、可以继续查询时使用。返回绑定原目标的只读重查参数，不能把取消或失败说成“仍在运行” |
| 不可用、缺帧、过期、错配 | 复用 PREVIEW_UNAVAILABLE、SOURCE_NOT_FOUND、SOURCE_CHANGED、PREVIEW_STALE 等适用错误。尽可能给出缺失节点、端口、阶段、原因和原号。用户换源后重新取基准，不能替换成另一帧 |
| 决定成功 | 返回 choice、best、current、finished 及实际参数摘要。发生写回时附 command_id、写回结果及已有 warning。没有写入时明确 skipped，不生成假票据 |
| 写回未确认 | state=unconfirmed、finished=false，保留原号、当前可确认信息及恢复建议。后续查票据和目标状态，不以新号再写 |

将错误返回与已有 `mcp/api/canvas.py::failure`、`runtime/runlog.py::ToolRunLog` 对齐。已知失败提供可行动的原因，如缺失的帧或输入，而非只输出内部动作名。对正常业务状态不抛裸异常。

## 3. 判断、写回、恢复

```json
{
  "name":"node_decide",
  "arguments":{
    "canvas_id":"aac05311-f207-47fe-956b-999e4fa2eb65","node_id":12,
    "port":"result","frame_id":"frame-id-032",
    "best":"v002","current":"v003","choice":"keep_best","finish":true,
    "tuned_parameters":["factor"],"command_id":"a601020f-19af-44e9-822b-f21b208b4bbc"
  }
}
```

1. 用新鲜前台快照复核目标和有效依赖，按实际版本读取已有 current、best。对比服务端持有的对象和请求中的版本对，不能只验证 current。重新确认来源、成员、槽、当前草稿参数与该次计算匹配。已经过期的判断明确拒绝，不能为了判断重算旧图或新建基准。
2. 在 Core 的引用变更点复用现有锁与读者保护。accept_current 只把仍有效的候选提升一次。keep_best 和 undecided 不切换。cancel 停止尝试，保留可恢复状态，不发 workflow_cancel。迟到的判断不能推翻新 best。保留仍被当前草稿引用的落败候选。
3. finish=false 返回决定及当前两个版本。finish=true 时先用 restore_best 取胜者实参，再与当前声明、实际可写字段和 tuned_parameters 取交集。拒绝含未知、重复、接管或只读字段的恢复请求。排除来源 Input、隐藏值和算法无关字段。按控件契约把元组恢复为数组，用原分辨率选区。不要将整个 call.params 原封不动发回页面。
4. 只写有差异的本轮字段。若其他影响计算的参数也不同，不能声称恢复了相同版本，保留草稿与可恢复状态。沿用 `CanvasCalls.online(..., "draft_update", command_id, on_change=..., node_id=..., parameters=...)`。通过 MCP api 层传递既有 ConnectionRegistry 回调，首次确认实际变化才记一次。已一致则跳过写操作，不捏造写票据。复用现有软件可用性、Widget 校验、历史和自动队列提示。
5. 写入回执为 unconfirmed 时仅按原 command_id 查 `canvas_command_status`，检查节点和版本，绝不自动重发。回执确认后重新读快照，按同一帧 request，正常应从 best 命中。确认实参、槽、版本及目标仍有效，调用 finish。恢复中切页、断线、删节点、缺图、结果不符、空间不足都要分别交代“判断是否已完成、写入是否已确认、收尾是否完成”，不能清空 best 后才报告失败。
6. **重入。** 写后失联可能令旧版本对已失效。原号回查只证明草稿写入。下一次从 node_inspect 与 node_preview 取得实际状态，若 current 已等于 best，可用相同的两版标识请求 keep_best/finish 做只读核对并结束，不要求重发旧判断或再写一次。未达到一致时重新取图比较。
7. **清理。** 通过 PreviewCache.point、hold、release、collect 切换引用，不直接删目录。跨端口共享 current 的行为不变，其他比较组的 best 不被覆盖。只有最后一个引用和读者释放后才删除数据。再次开始时有效基准可复用，换源或标签重开时重新建立。

现有落盘结构如下。源图的只读查看可以仅有内存数据，不要求强制生成所有文件。恢复时使用公开服务查版本，不能让 Agent 猜目录读写引用。

```text
runtime/cache/<scope>/
├── preview/
│   ├── current/output/<frame>/ref.json       同一计算的各输出一起发布
│   ├── best/output/<port>/<frame>/ref.json   每个比较端口独立
│   └── data/<version>/output/<port>/<frame>/
│       ├── image.fit
│       └── meta.json
└── execution/
    ├── current/ref.json                      最新完整正式运行
    └── data/<run-id>/<port>/image.fit        正式单图，不取 preview 文件
```

不要在持有文件锁或线程锁时等待用户选择。一次决定只引用现有 best/current，不保留另一份常驻 PNG 或版本库。写回前、写回后与最终清理分别核对，不能跨页面往返长时间持有存储租约。

## 4. 正式提交、查询、取消和产物

### 提交与回执

1. **A/mcp/tools/workflow.py、api/workflow.py。** workflow_run 只接收新的三项参数。调用绑定画布的 online，以 request_id 原值作为内部 command_id，不再用 select 推导其他页面。保留 validate_run_receipt，核对 action、command_id、task_id 与原号。workflow_status、workflow_cancel、artifact_get 保持原入口。
2. **A/workflow/canvas/schemas.py、service.py。** 建议增加内部 draft_run，放入 DRAFT_WRITE，validate_draft 仅接受 canvas_id 和规范 revision。_valid_draft 为它单设规则，按目标、请求号、任务号和提交状态验证，先于普通编辑的 revision 要求分流。已知任务复用不伪造 submitted_revision。损坏成功回执记 unconfirmed，不触发画布变更回调。
3. **同步回查。** CanvasBroker.receipt 对 draft_run 和既有 HTTP workflow_run 统一给出 action=workflow_run。`A/workflow/execution/service.py::WorkflowExecution.status` 检查原票据时识别两种实际提交动作，其他票据仍拒绝。业务层仅有一个正式运行工具。保留现有 HTTP 独立命令及按原号恢复方式，不新增同名双签名 MCP。
4. **F/host/canvasBridge.ts、onlineCanvas.ts、canvasRun.ts。** 把 draft_run 放入 mutations。先验证所属标签、纯声明主图、实际前台和可执行状态。以 current 和 revision 取提交时图修订，按现有 runCanvas 检查原任务与每个边界。分别检查目标是否仍在前台、是否需要核对修订。避免提交成功后因读不到当前画布 revision 而伪报确定失败。不得用节点修改的 beforeEdit 分支发第二次提交。
5. 保留原生 graphToPrompt、队列项所有权、promoted Widget 回调和 finally 还原。检查 `F/host/importPreflight.ts`、`importReceipts.ts` 与 `nodeResultScope.ts`。预览抽查、展示拉伸和区域不进入正式执行参数。入库缺项零提交，入库回执与原生队列终态分别跟踪。生成请求期间换图继续阻止。P1-02 仅记录 checkImports 等待期间同一画布修改的实际行为，未经新决定不扩大拦截。
6. **查询与取消。** 保留 `A/host/services/workflow.py`、`host/queue.py` 的公开 jobs API 与关闭资源行为。提交 completed 只是受理。job 的 pending、in_progress、completed、failed、cancelled、unknown 独立判断。取消按指定任务，cancel_requested 不能取代终态。排队移除可能没有历史，沿用有界记录；有原生任务以实际结果为准。查询失败不触发再次提交。

### 补齐声明式正式 FITS 产物

问题是 TestResult 转交路径和尺寸，现有 task_artifacts 不会把这份 UI 认作登记产物。建议仅为**实际发布的受管文件**增加可追溯描述。沿用同一任务工具，不为测试节点特判，也不把用户输入绝对路径当作新产物。

- **A/workflow/execution/executor.py。** 在 _publish 成功且拿到正式运行目录后，为实际生成的 IMAGE_PATH 输出提供结构化 UI 项，建议键为 astrophoto_execution。由生成节点报告，不重复收录 TestResult 转交的路径。描述含 scope、run_id、port、相对文件名及文件指纹，均来自发布结果。保留原有 astrophoto_paths、astrophoto_results、批次失败和入库回执。多输出按声明顺序，不添加无效端口或临时文件。首轮不递归枚举整个目录，不把目录当单张 FITS。
- **A/workflow/execution/artifacts.py。** task_artifacts 从对应任务实际 outputs 解析上述项，使用现行 `任务 UUID:序号` 顺序，保持 native、astrophoto_output、astrophoto_artifacts 原有语义。公开摘要给 node_id、port、media_type、artifact_id。内部定位信息留在解析层，不能信任模型路径。索引不要随文件删除或当前版本变化而重排。损坏的自有项按 INVALID_RESPONSE 处理。
- **A/workflow/execution/service.py。** artifact 每次重读原 job 和该索引。仅从当前存储下已发布的 `runtime/cache/<scope>/execution/data/<run-id>/<port>/image.fit` 定位原版本，验证相对范围、作用域、运行目录、声明端口、原文件指纹和实际可打开性。复用 checked_path、safe_join_workspace、NodeResultStore.read_execution。在进入 read_execution 前验证布局，它对范围外路径会直接放行。禁止把最新 current 当旧任务产物。失效返回 missing，无对应项报 ARTIFACT_NOT_FOUND。
- **租约。** 如需存储，先查宿主任务，再在工作线程内对受管文件短期持有 storage_request 和 read_execution。由 host/services/workflow.py 与 workflow/execution/routes.py 共用同一解析入口或传入租约提供者。保持纯原生产物无需开库。没有库时按 STORAGE_NOT_OPEN，不复用已关闭的 storage。核对 HTTP 错误码映射。避免等待网络期间锁住存储。
- **A/mcp/api/workflow.py。** 在 Artifact、ArtifactStatus 明确新增必要字段。摘要不回传整份内部定位信息。可用时返回实际文件引用、尺寸或字节数；过期只返回当时的元数据和 missing。不要把缺失产物改成一次新的计算或入库。原生 /view 的 HEAD 只是可用信号，验收还需 GET 解码。

建议的内部记录及对外结果如下。以 #12 的 result 为例，scope 取 owner.scope，run_id 取发布成功后的目录名，文件指纹由 `A/storage/manager.py::fingerprint(source_stat(path))` 取得。不要序列化 Path 或根据当前页面反推历史任务。

```text
executor._receipt 新增的 UI 键（原 UI 键不删）
  astrophoto_execution = [{scope, run_id, port: "result", filename: "image.fit", fingerprint}]
workflow_status 的 outputs 项
  {artifact_id: "<task_id>:0", node_id: "12", media_type: "fits", port: "result"}
artifact_get 查询成功
  {availability: "available", metadata: {artifact_id, node_id, media_type, port, path, filename, size}}
artifact_get 已失效
  {availability: "missing", metadata: {artifact_id, node_id, media_type, port}}
```

将任务项枚举放在一个入口，如 `iter_task_outputs` 返回公开摘要与可选内部定位描述。status 只取摘要，artifact 按同一次枚举规则找序号，不能用过滤失败项后的列表重新编号。用 `storage.node_results.for_scope(scope)` 取得校验过的节点根目录，run_id 必须是发布者生成的 `run-` 加 32 位小写十六进制串，端口与文件名只能是对应的路径段，拒绝根外或预览路径。已退役、已替换和不存在的正式文件返回 missing。拒绝将从其他任务复制的任意路径直接投影为可信产物。

### 贯穿样例 · 从未保存的 A 到正式文件

前提是隔离测试图已连接 FileSource#1 → TestMultiplyPixels#12 → TestResult#15，系数为 2。下列为每次传给 call_tool 的参数模板，逐行执行并读取真实返回。`<A>` 取自 workflow_canvases 的 active 项，`<c1>`、`<c2>`、`<c3>`、`<r1>` 分别在对应写入前生成并记下不同的 UUID。所有尖括号都要替换，不能按字符串原样运行。

```jsonl
{"name":"workflow_canvases","arguments":{}}
{"name":"workflow_inspect","arguments":{"canvas_id":"<A>"}}
{"name":"node_inspect","arguments":{"canvas_id":"<A>","node_id":12}}
{"name":"node_preview","arguments":{"canvas_id":"<A>","node_id":12,"port":"result","stretch":"none"}}
{"name":"node_update","arguments":{"canvas_id":"<A>","node_id":12,"parameters":{"factor":3.0},"command_id":"<c1>"}}
{"name":"node_compare","arguments":{"canvas_id":"<A>","node_id":12,"port":"result","frame_id":"<frame>","stretch":"none"}}
{"name":"node_decide","arguments":{"canvas_id":"<A>","node_id":12,"port":"result","frame_id":"<frame>","best":"<v2>","current":"<v3>","choice":"accept_current"}}
{"name":"node_update","arguments":{"canvas_id":"<A>","node_id":12,"parameters":{"factor":4.0},"command_id":"<c2>"}}
{"name":"node_compare","arguments":{"canvas_id":"<A>","node_id":12,"port":"result","frame_id":"<frame>","stretch":"none"}}
{"name":"node_decide","arguments":{"canvas_id":"<A>","node_id":12,"port":"result","frame_id":"<frame>","best":"<v3>","current":"<v4>","choice":"keep_best","finish":true,"tuned_parameters":["factor"],"command_id":"<c3>"}}
{"name":"node_inspect","arguments":{"canvas_id":"<A>","node_id":12}}
{"name":"workflow_get","arguments":{"canvas_id":"<A>"}}
```

`<frame>` 来自第一张图。`<v2>`、`<v3>`、`<v4>` 分别指三次系数下的版本，决定只使用紧邻的双图响应中的 images 两项。这里刻意选 3 做确定性回放，真实模型自行判断。回读确认 factor=3 且 finished=true 后，用户可以直接停在草稿。写回不明时跳出序列，用 `canvas_command_status(command_id=<c3>)` 核对。不要拿本次写命令号发运行请求。

若用户另行要求正式执行，`<rev>` 取刚读回的 workflow_get.revision。下面第二行用于提交不明时的回查。明确收到任务号时可以直接查第三行。`<task>` 取真实任务号，`<artifact>` 取完成后 outputs 中目标节点对应的 artifact_id。需要取消时对正在排队或运行的任务调用 workflow_cancel，继续查原任务而非按成功分支读文件。

```jsonl
{"name":"workflow_run","arguments":{"canvas_id":"<A>","revision":"<rev>","request_id":"<r1>"}}
{"name":"workflow_status","arguments":{"request_id":"<r1>"}}
{"name":"workflow_status","arguments":{"task_id":"<task>"}}
{"name":"artifact_get","arguments":{"artifact_id":"<artifact>"}}
```

## 5. 移除旧入口、同步说明与验证

| 文件 | 修改或删除的具体内容 |
| --- | --- |
| A/mcp/tools/canvas.py | 移除 canvas_apply 和专属 Model、Alias、Scalar、NodeRef、Endpoint、Add、Update、Remove、Connect、Disconnect、Command。保留 NodeId、Query、草稿和页面查询工具，清理仅旧函数使用的导入 |
| A/mcp/tools/node_tuning.py、api/canvas.py | 移除 node_input_inspect、旧 node_compare 签名、CompareImage、CompareResponse 和旧 compare 客户端。保留既有 inspect、update、catalog_page、online_action、command_status、dispatch、select、failure。新 compare 不接收 input_ref |
| A/host/services/canvas.py | 仅在最后调用方已迁走时清理原 compare 和 _tuning 专用适配。HTTP 路由直接使用 compare_node 与 NodeTuning，保留它们及其独立覆盖 |
| A/workflow/canvas/schemas.py、service.py | 移除 action=apply、adds_node 特判、_valid_edit 和旧完成通知分支。保留统一 _same_payload、容量、超时、断线、作用域、回执和 draft_* 校验。HTTP 旧五命令不能再执行 |
| F/host/canvasActions.ts、canvasBridge.ts | 删除 applyEdits、专属解析、模型、旧回调分发和 mutations 的 apply。保留 describeNode 依赖的 primitive、secret、inputLink 及 editFingerprint、errorCode。未知动作显式拒绝，不能跌入末尾 find 逻辑。保留 node_inspect 的独立 HTTP 路线和旧软件专属接口 |
| A/mcp/discovery.py、server.py、skills/astrophoto-management/SKILL.md | 三个视觉入口放入 workflow。若 node 类已空，同步清理 Category、DESCRIPTIONS 和兜底分类。canvas 只描述剩余查询和子图。更新回执和判断指引，保持四个首层入口。核对说明与发现返回体积 |
| A/mcp/runtime/runlog.py、A/core/error_catalog.py、A/system/log_events.py、F/i18n/ | 先复用已有诊断。按实际需要补充新状态或错误的阶段、原因、关联编号和双语词条。对照 ToolRunLog 的结构化状态映射，避免把视觉未定记成执行失败。日志不记录 PNG、整图或完整请求 |
| docs/modules/{workflow,mcp}.md、docs/api/{README.md,mcp/contracts.md,mcp/examples.md,http/contracts.md} | 更新发现、双图、回查、旧入口退出、HTTP 保留边界与产物契约。每个实际工具有唯一可验证 JSON 示例，删去失效锚点与旧参数。检查 docs/architecture.md、docs/modules/frontend.md 是否有与新职责冲突的段落 |
| docs/api/inventory.json、js/main.js、js/assets/main.css | 用项目脚本更新，按实际受影响部分审阅。先核对跟踪状态，不手编产物。共享文件只包含本次变化，不能改动素材库与设备库内容 |

本方案新增 node_preview、node_decide，移除 canvas_apply、node_input_inspect，node_compare 改签名并移组。以核查基线计算，workflow 23 → 26、canvas 6 → 5、node 2 → 0，分类 6 → 5，业务总数仍 69。没有新增 HTTP 路由。其他工作若改变基线，按各自集合差异重算。

**结束检查。** 对照[测试说明](step-3.3-tests.md)逐项迁移、验证并记录。实际新建文件、符号及模型接口与计划不同时，记录原因和测试归属，不另起第 3.4 或 3.5 步。若未获提交、推送、归档或真实操作授权，保留工作树并如实说明验证边界。
