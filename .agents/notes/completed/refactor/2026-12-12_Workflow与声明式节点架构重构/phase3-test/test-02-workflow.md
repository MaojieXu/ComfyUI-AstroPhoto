# PT3.2 · 在线画布、原生 JSON 与 MCP 构图

[返回总计划](plan.md) · [场景矩阵](test-matrix.md) · [下一步](test-03-preview.md)

**目标。** 从空白前台主图出发，Agent 能发现类型、替换或局部修改原生草稿、按名称调整指定节点，再从宿主回读。覆盖 T01–T06，承接 Step 3.2 的 W01–W24。保存和任务的最终证据由 PT3.4 补齐，真实界面归 PT3.5。范围限定单用户、单 Agent、单宿主的纯声明根图。

## 1. 建立可观察的画布

测试时构造四个独立对象：宿主当前图、未保存工作流、最后一次保存的文件和队列记录。每次读回从相应对象取值，不能直接返回请求中的参数。

```text
A   FileSource #1 ──┬→ MultiplyPixels #12 (factor=2) → TestResult #15
                    └→ MultiplyPixels #27 (factor=6)
    另加孤立节点 #31、分组、标题、布局和 extra 标记
B   FileSource #1 ───→ MultiplyPixels #12 (factor=7) → TestResult #15
```

A、B 同名未保存，由宿主分配不同 canvas_id。A.nodes 的下标 1 放 #12。另准备 GaussianDenoise 变体，A 上 #12、#27 的 strength 为 0.30、0.60，B 上 #12 为 0.80。实际类型前缀分别为 AstroPhotoFileSource、TestMultiplyPixels、TestGaussianDenoise。参数使用声明 ID，标题可翻译。

记录每次调用的画布、节点、command_id、revision、节点实际控件值、原生序列化、渲染方式、整图加载次数、变化通知、磁盘写入和主动入队次数。参数编辑不要求旧值匹配。页面加载、存储初始化、异步可用性查询与断线用可控事件停在确定位置。

## 2. 文件与实施顺序

以下均为仓库相对路径。优先复用已有测试工具。新文件名为计划落点。

| 操作与文件 | 直接测试的对象和方法 |
| --- | --- |
| 扩展 `src/frontend/tests/host/WorkflowCacheRecovery.test.ts` | 真实 workflowCache 的 canvases、tabId、beginLoad、endLoad、rebind、连接确认。构造同名对象和相同路径的新 changeTracker |
| 新增 `src/frontend/tests/host/workflowDocument.test.ts` | 直接调用 workflowDocument.ts 的 snapshot、resolvePatch、validateWorkflow。使用真实 JSON Patch 库，宿主工厂只模拟登记和端口兼容性 |
| 扩展 `src/frontend/tests/host/onlineCanvas.test.ts` | 现有三项覆盖 FileSelections、隐藏预览和运行修订。新增 draft_get、draft_inspect、draft_node、draft_update、draft_replace、draft_patch。绑定真实 Widget 与读回 |
| 新增 `src/frontend/tests/host/workflowRendering.test.ts` | 从 onlineCanvas 进入局部或整图路径。模拟 loadGraphData 的成功、拒绝、部分应用、错误回读及恢复失败。独立统计加载与恢复 |
| 扩展 `src/frontend/tests/components/NodeSearch.test.ts`、`NodeCatalogVisibility.test.ts` | 使用同一组节点定义、注册工厂和可用状态，交叉检查搜索、详情、书签、点击及拖放。记录请求次数 |
| 扩展 `src/frontend/tests/components/DeclaredPreview.test.ts`、`DeclaredSelectors.test.ts` | 原生控件与 Inspector、矩形及点、两次 stale、迟到响应与恢复。保留既有隐藏、空状态和帧切换 |
| 新增 `tests/integration/test_canvas_drafts.py` | 从真实 FastMCP Client → call_tool → HostServices.canvas → CanvasBroker → aiohttp WebSocket。仅用脚本化页面代替宿主，独立实现状态，不用一个成功字典回答所有动作 |
| 扩展 `tests/integration/test_canvas_direct.py`、`test_canvas_receipts.py`、`test_canvas_broker_edges.py`（同目录） | 前台定位、回执校验、重放和容量。保留 test_canvas_binding.py 的未绑定、缺写入号等反例 |
| 扩展 `tests/mcp/domains/canvas/test_canvas_selection.py`、`tests/mcp/protocol/discovery/test_disclosure.py`、`tests/mcp/protocol/connection/test_entry_handshake.py` | 会话、分页、分类和真实调用入口。与 tests/nodes/test_declarative_registration.py 的双语声明及服务端类型核对 |

Python 复用 test_canvas_direct 的 _host、_page、_agent。使用 scoped_nodes=4，分别回答 draft_list 和目标动作，先等实际页面消息，校验字段，再发回执。对原号重放，定位消息和写动作分别计数。连接、临时存储和后台任务在 finally 释放。

## 3. T01–T04 核心流程

### 标签生命周期

按打开 A → 打开 B → 切回 A → 改名 → 另存 → 同页断线重连 → 关闭 A → 立即重开同名文件执行。检查未关闭时身份延续、重开换 ID、旧 ID 不复用。切换间隙停在加载中，请求读写或保存，不能命中另一张图。旧连接晚回的 cache_result 不应激活新对象。断线不能自动落盘。

A 在后台时分别向 A 发 replace、patch、update。检验两图、文件、队列不变，不自动切换。只有旧页面时给刷新提示，兼容页与旧页共存时仍能找到兼容页。MCP 页面定位不要求打开侧栏。读草稿和渲染 FITS 的开库要求分开。

### 整图往返

先取 `workflow_get(canvas_id)` 的 workflow。下列是最小空图，实测用宿主原生生成的带控件节点，不手填未知端口槽。

```json
{"version":0.4,"last_node_id":0,"last_link_id":0,"nodes":[],"links":[],"groups":[],"config":{},"extra":{}}
```

1. 加载空图、A 分支图、含扩展字段和未保存布局的原生图。分别验证 0.4 数组边与版本 1 对象边的解析。宿主有规范化时记录差异，按 ID、槽、类型、值逐项核对。
2. 核对 nodes、links、groups、config、extra、版本、节点和连线计数器、标题、pos、widgets_values 与 widgets_values_named。只提交一种值时回读两种表达的实际含义。两种表达有冲突时明确拒绝。
3. 注入重复 ID、未登记类型、错输入或输出类型、断链、重复连线 ID、单侧残留引用、非法坐标和无效控件。必须先校验再生效。每条全局边都能在目标输入及源输出反查。
4. loadGraphData 返回 false、抛错、忽略控件或错连线，检查同一画布能恢复旧草稿。成功恢复报 rejected 与 restored=true，恢复失败报 unconfirmed 与 WORKFLOW_RESTORE_FAILED。中途换标签不向新图写旧草稿。预检失败零加载，加载后失败单列正常尝试与恢复次数。

### 六种 Patch

根对象为完整 workflow，路径指向数组下标，node_id 用于定位实例。每次从 fresh workflow_get 查实际下标。

| 操作 | 正例 | 反例与观察 |
| --- | --- | --- |
| add | 向 /nodes/- 追加，成组增加边和两端引用 | 缺一端时不写，数组越界拒绝 |
| remove | 同批移除边、端口引用及节点 | 删除不存在成员、残留引用拒绝 |
| replace | 坐标、标题、合法参数 | 无路径、类型错误、越界值拒绝 |
| move | 移动数组元素后按删除后的下标插入 | 路径指向自身子树、错误 from 拒绝 |
| copy | 复制 extra 下嵌套对象再修改副本 | 原对象不变，复制节点导致 ID 重复时不能落地 |
| test | 可选业务条件满足后继续修改 | 不满足立即停止，返回真实索引与路径。普通 node_update 不强加 test |

补 `~0`、`~1`、非法转义、前导零、负下标、末尾追加和超大字段。以下混合请求只允许返回失败，第二项应定位 failed_index=1，A 的 x、历史、文件和队列保持原值。

```json
[
  {"op":"replace","path":"/nodes/1/pos/0","value":500},
  {"op":"remove","path":"/nodes/999"}
]
```

### 渲染与副作用

| 请求 | 预期 render | 成功路径整图加载次数 |
| --- | --- | ---: |
| 单个参数、多参数、移动、改已有标题 | local | 0 |
| 按名重复同值或无实际差异的局部操作 | unchanged | 0 |
| 增删节点、重排、结构改线、混合结构和参数、整图替换 | load | 1 |
| 预检拒绝 | 不成功 | 0 |

比较控件回调、graph.beforeChange/afterChange、canvas 通知、重绘、changeTracker 和原生序列化。局部操作检查未改节点对象、选中项、缩放与偏移不丢。完整加载记录宿主原生操作和工具操作的视角、选择、撤销/重做、Inspector 与未保存状态。不能用模拟改值证明真实撤销栈。去掉标题字段等无法原位映射的修改允许走结构路径，单独记录原因。

## 4. W01–W24 逐项实施表

W 编号保持与 Step 3.2 原表 01–24 对应。此处给出测试动作和必须有的观测，实施后将具体测试函数填入矩阵。

| 编号 | 主项 | 输入、操作与预期 |
| --- | --- | --- |
| W01 | T06 | auto/legacy × 本机/非本机，发现四入口，核对授权范围和 workflow 工具唯一归类 |
| W02 | T06 | usage_guide → list_tool_categories → list_category_tools → call_tool。未知名、递归、旧参数、额外字段零业务调用 |
| W03 | T01 | A/B 同名跨标签、改名、另存、关闭重开、两次扫描间快速关闭重开。ID 与缓存归属一致 |
| W04 | T01 | 无页面、未绑定、旧页、加载、只读、子图、未开侧栏。分别验证实际错误与允许的读取，拒绝路径零写入 |
| W05 | T02 | workflow_inspect 提供分支与孤立点，不带整图、图像或参数。node_inspect 只给邻边与当前值。workflow_get 含未保存布局，三者不计算像素或排队 |
| W06 | T06 | 中英文切换，删除单个中文 tuning 后仅该字段回退，不编造未声明提示。显示标题不代替稳定 ID |
| W07 | T05 | 比较 MultiplyPixels、Batch 和 TestResult 的 V3、widgets 与描述。派生图像端口转目录，on_error 按声明，TestResult 仅输入可预览 |
| W08 | T06 | ID、别名、分类、描述、中英文；0、10、11 项。10+1 分页稳定，末页 null。改 query、limit、损坏游标、超额或逆序页拒绝 |
| W09 | T06 | 注入原生、第三方、缺少来源、工厂未注册、无声明、目录改名及 /object_info 返回 JSON 错误。不可添加项不进入可添加集合，错误不伪装成零命中 |
| W10 | T06 | Core、模拟软件甲乙。只查相关且已登记的软件，每次请求每个相关软件至多一次。测空查询与零命中，记录具体计数 |
| W11 | T06 | 甲正常→禁用、404、超时、抛错→恢复。乙与 Core 始终可用，甲不可误加，警告可识别，旧慢响应不覆盖新状态，书签保留 |
| W12 | T05 | 换序并插入非序列化控件，#12.factor 写 3→4→4，依次 local、local、unchanged。读取 Widget、Inspector 与 workflow_get，#27、B、默认值不变 |
| W13 | T05 | factor 取 0、10、0.1、浮点步长误差及 −0.1、10.1、0.05、字符串、布尔。非有限数通过服务边界单测，错误值无写入 |
| W14 | T05 | 在足够大的图上写 TestCrop.area=[1,2,8,9]、TestSubtractPointMean.sample_points=[[1,2],[3,4]]。核对原图坐标与重开。清空参数和算法能否运行分开测。负坐标、零宽及错维拒绝 |
| W15 | T05 | 空映射、未知字段、source、pos、连线、隐藏、只读与接管控件均拒绝。混合合法 factor 与非法 on_error，第一项也不能被写入。来源改用整图或 Patch |
| W16 | T05 | Boolean、Combo、Int、String、FileSelections。多选传 JSON 数组文本，保留次序，比较规范化值。允许空数组，重复文件、路径和错误类型拒绝，普通字符串不被规范化 |
| W17 | T01、T05 | 人工移动、修改其他字段均保留，同字段 0.40 后写 0.45 生效，删节点返回 NODE_NOT_FOUND。异步软件检查期间切 B 拒绝，不增加全图锁 |
| W18 | T02–04 | 执行上述完整图、六操作、转义、布局、控件冲突和恢复；同时记录渲染、读回和恢复次数 |
| W19 | T04、T05 | 连续编辑当前可见节点，200 ms 防抖，过期图不冒充新图。下游在可见且已有结果时连续两次 inspect 均 stale，重新展开并等对应结果才 ready。未挂载不等于无能力 |
| W20 | T10 | 未关联原位保存、首次同名另存、重名、显式覆盖、目标已打开和后续原位保存。实读文件、关联及摘要 |
| W21 | T10 | 列表同步失败、5xx、发送后断线、错误 node_id、缺字段、写后通知抛错。分别验证 partial、unconfirmed、rejected，不能自动重发 |
| W22 | T10、T11 | 同号同内容、换内容、取消等待、晚回、票据淘汰与重启。有效票据同一写动作至多一次，通知只记第一次真实改变。定位消息单计 |
| W23 | T04、T11 | 关闭自动队列时零主动入队。宿主 change 模式与 autoQueueGraphChanged 产生 AUTO_QUEUE_ON_CHANGE 提示，不自行提交或改设置。测 30 万字符 Patch 摘要及超限请求和回包 |
| W24 | T12–14 | 注册、清单、示例、发行包、真实客户端构图和两轮改参。保留独立文件及 HTTP 查询，旧 MCP 输入观察已退出。真实页面另验 |

## 5. 定向执行

```powershell
pnpm -C src/frontend exec vitest run workflowDocument workflowRendering onlineCanvas WorkflowCacheRecovery CanvasReview NodeSearch NodeCatalogVisibility DeclaredPreview DeclaredSelectors
uv run --frozen --group test-nodes pytest -q -rs tests/nodes/test_declarative_registration.py tests/integration/test_canvas_drafts.py tests/integration/test_canvas_direct.py tests/integration/test_canvas_receipts.py tests/integration/test_canvas_binding.py tests/integration/test_canvas_broker_edges.py tests/mcp/domains/canvas tests/mcp/protocol/discovery tests/mcp/protocol/connection
```

检查新增文件真实收集。每项记录输入、开始/结束的 A 与 B、控件变化、页面写入次数、加载次数、磁盘和队列差异。把未跑的实机观察写入 [验收单](acceptance.md)，不要用本步自动化代签。
