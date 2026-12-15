# Phase 3 · Workflow 与 MCP 视觉调参

[交付总览](../plan.md) · [需求与决策](../log.md) · [上一阶段](../phase2/plan.md) · [下一阶段](../phase4/plan.md)

**待开始。** 先核对 [Phase 1–2 测试闭环](../phase2/plan.md#phase-12-测试闭环) 的放行记录。未通过时不启动 3.1。 以 Phase 1 的节点类型和 Phase 2 的控件绑定、预览与 Core 主图为基础。让 Agent 构建指定在线草稿，逐次修改参数、读取同一帧、对照两版并恢复胜者。用户能看到每次生效的变化，独立决定保存与正式执行。

R1、R2、R4–R8、R11。验收 S3、S5、S6、S8–S12。

从 `src/astrophoto/host/services/canvas.py`、`src/astrophoto/workflow/canvas/` 和 `src/frontend/src/host/` 跟踪页面与服务。主 Agent 负责前端。先交付新画布操作，再切换 MCP 消费者和删除旧命令。

**本页定位**

[开发步骤](#开发步骤) · [操作对象与读回](#操作对象与读回) · [从原生图到前台显示](#从原生图到前台显示) · [显式保存与断连](#显式保存与断连) · [两种修改的区别](#两种修改的区别) · [模型看到的操作与约束](#模型看到的操作与约束) · [单图与比较](#单图与比较) · [采纳与恢复](#采纳与恢复) · [正式任务与回查](#正式任务与回查) · [一次可复现的调参场景](#一次可复现的调参场景) · [测试场景与验收](#测试场景与验收) · [交接清单](#交接清单)

## 开发步骤

使用 Phase 2 交接的 Core 主图核对生产发现。调参演示在隔离宿主注入 TestBundle，以 FileSource → Multiply → TestResult 为例，将 factor 从 2.0 调到 3.0，比较同一帧后恢复胜者。下文的降噪、反卷积和拉伸均为交互设计示例，实际调用读取已登记类型、参数和范围。真实软件链在 Phase 4 接入。

按表内顺序交付。字母后缀表示同一步的分项。接口名和样例数值用于说明设计，按实际签名与软件约束核实。记录实际增删改、移动或合并路径、调用方、偏差与待测项。同步派生物及长期契约。本阶段新增行为的测试和独立审查由最终 Closure 承接。

| 步骤 | 工作 | 交付结果 |
| --- | --- | --- |
| 3.1a 在线定位 | 在 `canvasBridge.ts`、`workflowCache.ts` 和服务端路由中统一画布发现、连接和标签归属。核对无文件名和同名目标 | 每次针对画布的操作显式带 canvas_id。改名保留，关后重开换 ID。写入生效前复核指定画布在前台，无页面不离线写文件 |
| 3.1b 分层读取 | 从同一草稿分别提供节点与边概览、单节点状态、完整原生 Workflow JSON。核对大图消息和回执容量 | 概览保留分支与孤立节点。详情给实际参数和直接邻接关系。完整图保留布局、分组和扩展字段，读取不触发计算 |
| 3.2 原生图构建 | 复用宿主序列化和整图加载，按提交的完整内容替换目标图，保留提交中包含的布局与扩展属性 | 校验节点类型、槽位、连线表和两端引用。无效补丁不留下半次编辑。显式 test 遵循标准语义，不强制附加 |
| 3.3a 标准补丁 | 基于当前草稿，使用原生数组下标和 JSON Pointer 处理 add、remove、replace、move、copy、test，核对连线与整批结果 | 无效操作不留下部分修改 |
| 3.3b 选择渲染路径 | 在 `canvasActions.ts` 接入实际控件写回、宿主变更通知、重绘和预览失效。复杂改线或混合结构修改整批生成图后加载 | 参数、位置和标题可直接定位时原位更新。结构编辑只走一次加载路径。返回实际值和处理状态，记录视角与撤销行为 |
| 3.4 按名称更新 | 单节点按 node_id 和 Parameter ID 查组件层绑定。复合选区按一个参数提交。保留用户移动和无关编辑 | 同字段最后成功写入生效。无整图修订匹配、旧值比对或自动合并要求。节点已删明确报错 |
| 3.5 保存与回执 | 从 `workflowActions.ts` 核对原位保存、另存、文件关联与列表同步。在分发和回执点区分拒绝、成功和结果未确认 | 新图首次另存，重名默认拒绝。另存成功改关联，失败保留旧关联。断连后回查原请求，证据不足不重发 |
| 3.6a 整理发现入口 | 核对 `src/astrophoto/mcp/discovery.py`、`tools/{canvas,node_tuning,workflow}.py`、工具 Schema、使用指南和实际可用性。承接[产品审查 P1-05](../phase2/step-2.5.md#交接到-phase-3) | 通过 list_tool_categories → list_category_tools("workflow") → call_tool 可发现整图和单节点两组操作，也能找到画布 ID。类型搜索与前端同源，单个软件异常只影响自己的节点 |
| 3.6b 接入画布 | 对照 `mcp/api/`、`host/services/` 的现有公开边界，逐项映射草稿探查、整图替换、补丁、保存、另存和回执 | 有目标时可直接查节点。概览不带整图或图片，完整 JSON 按需读取。新工具逐项记录公开服务与授权依据，既有 59 项授权不自动外推 |
| 3.7 读写节点 | node_describe 返回类型定义、约束、description、可选 tuning。node_inspect 返回实例实值、输入和端口状态。node_update 只写声明参数 | 写回后区分参数已生效与新图是否就绪。可用集合、语言与前端一致。单节点请求不能改线或改其他节点 |
| 3.8 交付图像 | node_preview 返回一张 PNG ImageContent。node_compare 在同次响应返回同一输出的两张 PNG。约定等待或未就绪状态和可继续查询方式 | 可见文字标明图 1 = best、图 2 = current。附来源、帧、版本与实际参数。缺图、过期、无法对齐时不伪造配对 |
| 3.9 接收选择并结束 | 设计可发现的判断回传与收尾入口，关联本次两版、选择和比较组。Agent 判断，Core 更新引用。按需写回胜者并核对实际结果 | 采纳、保留、无法判断、取消和未确认均有去向。工具名和字段待实施确定，不能只返回两张图却没有更新 best 的途径 |
| 3.10 正式任务 | 对接 `canvasRun.ts`、`host/services/workflow.py` 和 `workflow/execution/`。明确提交、状态回查、指定任务取消与产物读取 | 有任务号按任务查，提交未确认按原请求查，证据不足保持未确认。等待中断不等于取消成功，禁止自动重发 |
| 3.11 切换消费者 | 同步撤下 canvas_apply 下 add_node、remove_node、set_parameters、connect、disconnect 及对应旧分发。切换旧输入与输出对照语义，更新管理 Skill、契约与清单 | 注册、发现、调用、前端和文档同批一致。保留独立 HTTP 责任，文件管理能力不因从本轮需求移出而删除 |

## 操作对象与读回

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

### 直接写入规则

**Q6.2 已确认。** Agent 对指定的前台画布直接执行编辑。用户在思考期间修改草稿是允许的。按执行时的实际目标与请求内容写入，同一字段以后一次成功写入为准。无需整图或节点版本匹配、旧值比对、强制 JSON Patch test、自动合并或重试。

示例中 Agent 读取 Denoise 强度 0.35，随后请求写入 0.45。

| 用户在此期间的操作 | 本次结果 |
| --- | --- |
| 修改 Stretch 的参数 | 降噪写入 0.45，Stretch 保持用户的新值 |
| 移动 Denoise | 降噪写入 0.45，位置保持用户的新值 |
| 降噪强度改为 0.40 | 写入后为 0.45 |
| 删除 Denoise | 按 node_id 查找失败，直接返回节点不存在 |

局部补丁只改指定路径。整图替换按提交的完整图生效，可能覆盖期间发生的人工编辑。节点操作按 canvas_id 和 node_id 定位，整图补丁使用原生数组下标。Agent 下次读取时可依据实际状态调整。预览结果归属和前台目标限制独立生效。

### 工作流探查

**Q7.3 已确认。** 本期仅面向纯 AstroPhoto 主图。按本项目节点登记来源和软件可用性确定节点列表（listnode）。其他项目节点、ComfyUI 自带节点及混合图的兼容处理留待后续。画布、原生 JSON 格式和执行队列继续使用 ComfyUI 宿主能力。

**3.6a · 产品审查 P1-05。** 从 `src/frontend/src/host/canvasBridge.ts`、`bundles/nodeAvailability.ts` 和 `features/nodes/NodeCatalogView.tsx` 统一搜索、详情和添加的可用性判断。只向当前已登记且涉及查询的扩展询问状态。某软件状态读取失败时保留 Core 与其他可用结果，指出受影响的软件及原因，不能把未确认的类型标为可添加。宿主定义读取失败仍需明确报告。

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

## 从原生图到前台显示

```mermaid
flowchart TD
    A[Agent 提交整图、结构补丁或节点参数] --> B[MCP 调宿主服务]
    B --> C[按 canvas_id 定位页面和画布实例]
    C --> D{指定画布仍在前台}
    D -->|否| X[拒绝写入，保留用户草稿]
    D -->|是| E{校验本次修改}
    E -->|无效| X
    E -->|完整图| F[ComfyUI 原生加载]
    E -->|复杂结构补丁| G[应用到当前草稿快照]
    G --> F
    E -->|单节点调参| P[按参数 ID 查找实例控件绑定]
    P --> H
    E -->|可直接更新| H[修改控件、位置或标题并通知宿主]
    F --> I[画布显示修改]
    H --> I
    I --> J[返回修改回执与新修订]
    I --> K[若算法输入发生变化，标记相关预览失效]
```

### 原生结构样例

以下摘取宿主样例演示序列化格式，不能用其中的内置节点代替纯 AstroPhoto 验收。实际修改以当前图格式为准。

```json
{
  "last_node_id": 3, "last_link_id": 2,
  "nodes": [
    {"id": 1, "type": "LoadImage", "pos": [50, 50],
     "outputs": [{"name": "IMAGE", "type": "IMAGE", "links": [1]}],
     "widgets_values": ["example.png", "image"]},
    {"id": 2, "type": "ImageCropV2", "pos": [450, 50],
     "inputs": [{"name": "image", "type": "IMAGE", "link": 1}],
     "outputs": [{"name": "IMAGE", "type": "IMAGE", "links": [2]}],
     "widgets_values": [{"x": 10, "y": 10, "width": 100, "height": 100}]},
    {"id": 3, "type": "PreviewImage", "pos": [900, 50],
     "inputs": [{"name": "images", "type": "IMAGE", "link": 2}]}
  ],
  "links": [[1, 1, 0, 2, 0, "IMAGE"], [2, 2, 0, 3, 0, "IMAGE"]],
  "groups": [], "config": {}, "extra": {"ds": {"offset": [0, 0], "scale": 1}},
  "version": 0.4
}
```

```text
nodes[0].outputs[0].links = [1]          来源 LoadImage
links[0] = [1, 1, 0, 2, 0, "IMAGE"]     全局连线表
nodes[1].inputs[0].link = 1              目标 ImageCropV2
```

type 是注册类型，id 是节点实例号，title 是显示标题。新增或删除连线时同时更新全局 links 表和两端引用。复合控件应先定位实际序列化字段，例如下列标准补丁只改变矩形的两个维度。

```json
[
  {"op": "replace", "path": "/nodes/1/widgets_values/0/width", "value": 512},
  {"op": "replace", "path": "/nodes/1/widgets_values/0/height", "value": 512}
]
```

### 页面处理分工

```text
页面 handle(request)
├─ inspectWorkflow(canvas_id)            返回主图节点与连线，后续可扩展局部查询
├─ readCanvas(canvas_id)                   返回当前原生图和修订，含未保存编辑
├─ applyWorkflow(canvas_id, edit)
│  ├─ 定位目标并确认前台可写状态
│  ├─ resolvePatch(graph, patch)        仅补丁路径，解析位置和整批变更
│  ├─ 可直接更新 → 控件通知、历史与重绘
│  ├─ 完整替换或复杂结构 → 加载新图
│  └─ 返回实际值和修订，标记受影响结果失效
├─ updateNode(canvas_id, node_id, parameters)  按声明 ID 写回绑定控件并返回实际值
└─ inspectNode(canvas_id, node_id)           返回已解析参数和可用结果
```

处理整图时核对 rootGraph.serialize() 和 loadGraphData() 的行为。就地更新复用 widget.value、widget.callback、onWidgetChanged 与宿主历史、重绘通知。参数变化标记相关预览失效，移动与改标题不使算法重算。不得假定整图加载保留一次撤销和原视角。

### 在线画布

**S8–S10**　目标是前台的工作流 A。用户能看到 Agent 改动的强度值，同时保留未保存标记。

```text
┌────────────────────────────────────────────────────────────────┐
│  [ A · 未保存 ]   [ B ]                 [ 保存 ]  [ 执行 ]     │
├────────────────────────────────────────────────────────────────┤
│  ┌──────────────┐    ┌──────────────────┐    ┌─────────────┐   │
│  │ FileSource   │    │ Denoise · 12     │    │ Deblur · 13 │   │
│  │         File ●────● Image     Result ●────● Image       │   │
│  │ Light_0032   │    │ Strength    0.52 │    │ 待请求      │   │
│  │ 预览就绪     │    │ [ 请求预览 ]     │    │             │   │
│  └──────────────┘    └──────────────────┘    └─────────────┘   │
├────────────────────────────────────────────────────────────────┤
│  强度已更新。尚未保存，尚未提交正式任务。                      │
└────────────────────────────────────────────────────────────────┘
```

强度从 0.30 调到 0.45 再到 0.52，控件先变化。只有请求了对应预览并取得有效结果，才显示该轮图像。用户切到 B 时，针对 A 的写入被拒绝。

```text
┌────────────────────────────────────────┐
│ [ A · 未保存 ]  [ B · 当前 ]           │
├────────────────────────────────────────┤
│ 当前显示 B，目标画布为 A。             │
│ 本次修改未应用，请切回 A 后继续。      │
└────────────────────────────────────────┘
```

切回 A 后重新读取草稿。禁止自动切换或把改动写到 B。

## 显式保存与断连

### 保存与另存为

**Q7.1 已确认 B。** 显式保存使用当前草稿。已有文件关联时由画布提供保存目标。新画布首次保存使用另存为，调用普通保存时提示需要目标路径。另存为默认保护同名文件，只有明确允许覆盖才传入 overwrite=true。

```python
workflow_save(canvas_id="tab-001")
workflow_save_as(canvas_id="tab-001", path="NGC7000_v2.json")
workflow_save_as(canvas_id="tab-001", path="NGC7000_v2.json", overwrite=True)
```

以上为三种独立调用。按常规另存语义，成功后原画布关联新路径，canvas_id 保持稳定，后续普通保存写入新路径。写入失败时保留原关联和草稿。文件已写入但列表刷新失败时先核对文件状态。

```text
A 在前台 → Agent 读取 A → 用户切至 B → 旧请求抵达 → 拒绝，不修改 A 或 B
用户切回 A → 重读含人工编辑的草稿 → 重新定位节点与控件 → 基于当前版本提交
提交后断连 → 结果未确认 → 查原请求并核对目标状态 → 不盲目重放
```

```text
┌──────────────────────────────────────────────────┐
│ 工作流 A · 文件已保存                            │
│ 列表尚未同步。                    [ 刷新列表 ]   │
├──────────────────────────────────────────────────┤
│ 工作流 A · 提交结果待核对                        │
│ 尚未收到队列回执。                [ 查询原请求 ] │
├──────────────────────────────────────────────────┤
│ 任务 42 · 运行中                   [ 取消任务 ]  │
│ 任务 42 · 已请求取消               等待宿主确认  │
│ 任务 42 · 已取消                                 │
├──────────────────────────────────────────────────┤
│ 任务 43 · 已完成                                 │
│ 产物  result.fit     可读取        [ 查看产物 ]  │
└──────────────────────────────────────────────────┘
```

## 两种修改的区别

示例中节点 12 位于数组第三项。第一个序列化控件已确认为 strength。下面两次请求分别演示同一目标，实际调用只需选择一种。

```json
{"canvas_id":"tab-A","node_id":12,"parameters":{"strength":0.45}}
```

```json
{"canvas_id":"tab-A","patch":[{"op":"replace","path":"/nodes/2/widgets_values/0","value":0.45}]}
```

数组下标随排序变化。按名称更新使用实例绑定，标准 Patch 直接解释提交的实际路径。完整替换以提交图为准，可能覆盖期间的人工编辑。编辑直接写入与预览过期检查、正式任务回执相互独立。

## 模型看到的操作与约束

### 工具定义

**设计草案。** 已同步 Q6.1、Q7.1 和 Q7.2，具体工具名和返回字段仍为示例。保留同组展示、整图与单节点分工的产品要求。新节点系统从节点数据与两种使用方式出发，旧 HTTP 和 MCP 的工具名、字段和调用链仅作迁移参考。

```text
workflow
├── workflow_inspect     查看主图概览、节点与连线
├── workflow_get         按需读取当前画布的完整原生 JSON
├── workflow_replace     完整原生 Workflow JSON → 当前画布
├── workflow_patch       整图为根的 JSON Patch → 当前画布
├── node_search          仅搜索本项目已登记且可用的节点类型
├── node_describe        按 type 读取端口和参数定义
├── node_inspect         按 node_id 读取参数、输入、端口和结果状态
├── node_update          按参数名更新指定节点
├── node_preview         按端口和帧返回一张预览图
├── node_compare         按顺序返回 best 与 current 两张预览图
├── workflow_save        原位保存当前文件
├── workflow_save_as     首次保存或另存为
├── workflow_run         提交当前主图
├── workflow_status      按任务或原提交请求回查
├── workflow_cancel      取消指定任务
└── artifact_get         读取该任务产物的引用和可用状态
```

- 构图工具负责节点增删、连线、布局和跨节点编辑。单节点工具按需读参数、调参、取图和对照。两者共用节点定义查询。
- 两套工具共享当前画布及未保存状态。构图后可直接检查节点，调参后从整图读回相同值。工具分工不增加第二份工作流或另一套编辑命令。
- Core 已确认由端口声明预览能力、节点补充特殊交互。单节点检查与取图需覆盖一个输出端口有多张图的情况。Q9.2 已确认首次按零基 index 选图，后续按 frame_id 定位同源帧。具体输入依赖由节点执行策略决定。
- 现有 `src/astrophoto/mcp/discovery.py` 分别列出 `canvas`、`workflow` 和 `node`。实施时核对分类清单、使用指南和示例，确保构图及调参工具在同一组可发现。分组调整不改变文件保存和正式执行的触发条件。
- 从节点取图时，Core 按默认规则或显式执行策略准备必要输入。Agent 选定要看的输出，前端和 MCP 共享本轮有效结果。Q9.1 已确认两种工具共用 Core Preview，选帧沿用 Q9.2，等待策略待定。

### 参数与返回值草案

`canvas_id` 指定已打开的画布实例，`revision` 表示读到的草稿版本。修订和请求回执的具体字段待定。

| 工具 | 主要入参 | 返回值与副作用 |
| --- | --- | --- |
| `workflow_inspect` | canvas_id | 主图概览、节点 ID、类型和带端口的连线 |
| `workflow_get` | canvas_id | 完整原生草稿、修订、可写性；读取不写盘 |
| `workflow_replace` | canvas_id、workflow | 完整加载，返回实际新修订 |
| `workflow_patch` | canvas_id、patch | 标准补丁，返回变化与修订。目标切走时拒绝 |
| `node_search` / `node_describe` | query、limit、cursor / node_type | AstroPhoto 已注册且可用的节点及定义，含参数、图像影响说明和预览能力 |
| `node_inspect` | canvas_id、node_id | 当前参数值、输入、端口与结果状态 |
| `node_update` | canvas_id、node_id、parameters | 仅修改指定节点参数。返回实际值，不承诺新图已就绪 |
| `node_preview` | canvas_id、node_id、port、index 或 frame_id、stretch | 成功返回一个 PNG ImageContent 及元数据 |
| `node_compare` | canvas_id、node_id、port、frame_id、stretch | 成功返回同一比较组的两个 PNG ImageContent，顺序为 best、current |
| `workflow_save` | canvas_id | 写入画布当前关联的文件，返回实际路径及保存结果 |
| `workflow_save_as` | canvas_id、path、overwrite=false | 写入指定路径，已有文件需显式允许覆盖 |
| `workflow_run` | canvas_id、revision、request_id | 提交主图一次，返回任务号或未确认状态 |
| `workflow_status` | task_id 或 request_id 二选一 | 任务状态、提交回执或产物清单 |
| `workflow_cancel` / `artifact_get` | task_id / artifact_id | 请求取消指定任务 / 返回产物引用及可用状态 |

补充画布发现能力。示例返回 `{"canvas_id":"tab-001","name":"NGC7000","active":true,"modified":true}`。所有在线操作显式指定目标，写入前核对仍在前台。原生补丁按数组下标寻址，单节点按实例和参数 ID 更新。直接编辑没有强制版本匹配，结果版本只用于判断图像和回执归属。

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

```json
{"canvas_id":"tab-001","node_id":12,"type":"AstroPhotoSirilDenoise","parameters":{"strength":0.35}}
```

若当前背景颗粒明显，Agent 可以尝试将强度调至 0.45。以下为 node_update 参数示例。

```json
{"canvas_id":"tab-001","node_id":12,"parameters":{"strength":0.45}}
```

```json
{"canvas_id":"tab-001","node_id":12,"state":"completed","parameters":{"strength":0.45},"current_result_state":"missing"}
```

回执返回实际生效值。预览就绪后对照同帧、同区域、同一显示曲线的 best 与 current，再判断是否采纳。调参提示描述预期趋势，实际优劣由图像和用户目标决定。

## 单图与比较

### 多图检查与取图示例

以下为另一个独立工作流中的 CFA 分解节点。端口和帧对应 Core 输出缓存目录。Q9.1 已确定单图工具 `node_preview`。**Q9.2 已确认 D。** 首次按当前端口内的零基 index 选取。已知 frame_id 时可直接使用。单图可省略两者。列表位置随排序变化，frame_id 在同一来源的调参及对应通道中保持稳定。标识由 Core 返回，Agent 不从文件名或序号推算。

`node_inspect` 先返回各端口可用图像数，避免一次传输 400 张图。

```json
{
  "canvas_id": "tab-001", "node_id": 12, "type": "AstroPhotoCFASplit",
  "outputs": [
    {"port": "red", "preview": true, "count": 100},
    {"port": "green_1", "preview": true, "count": 100},
    {"port": "green_2", "preview": true, "count": 100},
    {"port": "blue", "preview": true, "count": 100}
  ]
}
```

取红色通道第 32 张，以下示例采用从 0 开始的下标。

```json
{"canvas_id": "tab-001", "node_id": 12, "port": "red", "index": 31, "stretch": "normal"}
```

结果包含一个 PNG ImageContent 和对应信息。以下只展示元数据。Q9.3 自主抽样复用此入口，按需分别取图。

```json
{"canvas_id": "tab-001", "node_id": 12, "port": "red", "index": 31, "count": 100, "filename": "Light_0032.fit", "frame_id": "frame-id-032", "state": "ready", "stretch": "normal"}
```

```text
node-12 → red → 下标 31 → 核对实际帧 frame-id-032
    → Core 查找该帧有效计算结果 → 按 normal 渲染 → MCP 图像内容 / 前端展示
```

后续在同一帧上比较参数，再查看蓝色通道。两次调用均复用首次取图返回的标识。

```python
node_compare(canvas_id="tab-001", node_id=12, port="red", frame_id="frame-id-032")
node_preview(canvas_id="tab-001", node_id=12, port="blue", frame_id="frame-id-032")
```

对照时用来源关系匹配输入与输出。若第 10 帧处理失败，输出列表可能变短，不能直接按相同下标配对。无可用结果时说明缺失或失败状态。Q9.4 已确认 A。多对一结果以同一组输入对应的首次有效输出建立 best，后续比较当前输出与最佳输出，输入条件变化时重新建立基准。

### 调参双图比较

**Q9.4 已确认 A。** `node_compare` 只比较同一节点、同一输出端口、同一输入条件下的 best 与 current。首次有效输出作为基准。需要检查上游时，Agent 单独调用 `node_preview`。

- Stack 比较相同参与帧集合下两轮叠加输出。参与帧或其内容改变时重建基准。
- RGB 比较相同 R、G、B 输入下的两轮合成结果。任一通道的来源、内容或角色变化都要重建基准。

**Q9.1 已确认 A，Q11 已确认图像配对目标。** `node_preview` 读取单张预览，`node_compare` 在一次调用中交付两张图。两者直接使用 MCP ImageContent。Core 维护预览候选与最佳版本。在双图工具结果内明确写出“图 1 = best，图 2 = current”，并按此顺序提供两个 PNG 图片块。客户端可能先合并文字再附图，序号用于保持对应关系。多帧对照沿用首次预览返回的 frame_id，单图可省略。

单图和双图均可直接复用内存里的 PNG 字节。图片未就绪、缺失或无法对齐时返回相应状态。首次仅有基准时用单图建立 best，出现新候选后再请求双图。

```text
任务  在保留暗弱星云细节的前提下降低背景噪声
共同条件  node 12 / result / frame-id-032 / 1/2 / 相同区域与显示曲线
best     v002  strength=0.45
         <第一张 PNG 图像内容>
current  v003  strength=0.52
         <第二张 PNG 图像内容>
```

用同一源帧、区域、倍率、实际显示曲线和通道设置。PNG 字节编码为 MCP ImageContent，mimeType 为 image/png，文本另标序号。不能对两张图各自自动拉伸后声称处在同一显示曲线。

## 采纳与恢复

```mermaid
sequenceDiagram
    participant A as Agent
    participant W as 在线画布
    participant P as Core Preview
    participant Q as ComfyUI 队列
    A->>W: 提交文件源、降噪、反卷积整图
    W-->>A: 返回新修订，用户已看到图
    opt 首次取图或上游输入改变，需要重建基准
        A->>P: node_preview 按 index 请求初始帧
        P-->>A: 返回一个 PNG ImageContent 与 frame_id
    end
    loop 尝试候选直到目标达成或达到约定预算
        A->>W: 只修改降噪参数
        W-->>A: 返回生效参数，旧预览失效
        A->>P: node_compare 按同一 frame_id 请求双图
        P->>P: 复用源图，按需计算并核对版本
        P-->>A: 两个 PNG ImageContent，图 1 best，图 2 current
        alt 当前候选更好且两版仍有效
            A->>P: 确认当前版本有效后让 best 指向 current
        else 原最佳更好或无法判断
            A->>P: 继续保留原最佳
        end
        P->>P: 立即回收失去引用的版本，读者退出时再检查
    end
    A->>W: 确定最终最佳，按需写回最佳参数
    alt 回读与最佳一致且快照有效
        W-->>A: 确认当前参数和版本
        A->>P: current 与 best 指向同一版，清理本轮其余候选
        P-->>A: 结束循环，等待下次调参请求
    else 目标不可用或结果未确认
        A->>P: 保留可恢复状态，暂停收尾
    end
    opt 显式保存
        A->>W: 保存当前草稿
    end
    opt 独立请求正式执行
        A->>W: workflow_run
        W->>Q: 主图转换为执行请求并提交
        Q-->>A: 经宿主服务回传任务标识
    end
```

建议将比较组、两个结果版本、选择和结束意图一起回传。以下仅为字段草案，实际入口需在工具发现中可见。

```json
{"canvas_id":"tab-001","node_id":12,"port":"result","frame_id":"frame-id-032","best":"v002","current":"v003","choice":"keep_best","finish":true}
```

Agent 请求与用户当前查看来源互不影响。首个有效输出建基准。平局或无法判断时保留原最佳。上游修订、参与帧、输入角色或目标变化时重新建立基准。无法确认恢复时保留最佳结果及实际草稿。

## 正式任务与回查

```mermaid
flowchart TD
    A[当前主图] -->|显式保存| B[写入文件并核对列表]
    A -->|正式执行| C[宿主转换并提交队列]
    C -->|回执明确| D[按任务号查询]
    C -->|提交结果未确认| E[按原请求号回查]
    C -->|被拒绝| F[说明提交阶段和错误]
    E -->|找到原任务| D
    E -->|证据不足| G[保留未确认状态，禁止自动重发]
    D -->|排队或运行中| H[等待或取消指定任务]
    H -->|取消后核对| I[查询宿主实际状态]
    D -->|完成| J[查询产物并确认可读]
    D -->|失败| K[显示失败阶段和关联编号]
```

## 一次可复现的调参场景

选择节点 12 的同一输出。首次 index=31 返回 frame_id，后续比较固定该标识、上游输入、倍率、区域、实际展示曲线和通道设置。以下是可控的选择样例，真实软件按实际参数名和有效范围调用。

| 轮次 | 画布参数 | 模型实际收到 | 判断后 best | 当前候选 |
| --- | --- | --- | --- | --- |
| 建立基准 | 0.30 | 单图 v1 | v1 | v1 |
| 1 | 0.45 | v1 / v2 | 采纳 v2 | v2 |
| 2 | 0.52 | v2 / v3 | 保留 v2 | v3 |
| 3 | 0.48 | v2 / v4 | 无法判断，保留 v2 | v4 |
| 收尾 | 0.45 | 回读参数并核对有效结果 | v2 | v2 |

每轮解除无引用版本，仍有读者时等其释放。收尾只恢复本轮涉及的参数，不自动保存或排队。画布切走、结果未确认或读回不一致时暂停收尾，保留可恢复基准。下次新请求重新开始。

## 测试场景与验收

### 在线 Workflow 编辑与保存

| 场景 | 操作 | 验收预期 |
| --- | --- | --- |
| S8、S10 结构 | 在含未保存布局的草稿上增删节点、连线和断线，再提交前半有效后半无效的补丁 | 有效变化在画布与原生读回一致，未涉及字段保留。无效请求不留下前半部分 |
| S8、S10 局部 | 调整控件顺序并加入展示组件，按名称改值，再移动、改名、结构改线 | 局部更新不重载，相邻字段不变。只有算法输入变化使相关预览失效。记录重载次数、视角、选择与撤销历史 |
| S9 前台与身份 | 定位 A 后切到 B，对 A 分别整图替换、Patch、更新参数。再关闭 A 并重开同名文件 | 拒绝后台写入，A、B 都不变。不会自动切换或使用新同名画布。无浏览器连接时无离线替代 |
| S9 人工插入 | 用户改其他参数、移动节点、同参数改成 0.40、删节点，分别请求写 0.45 | 前两种保留人工改动，第三种写入 0.45，第四种准确返回节点不存在 |
| S8 保存 | 未关联时保存，另存新文件，重名另存，显式覆盖后原位保存，再模拟列表刷新失败 | 显式保存前磁盘不变，保存后重开可复现。文件落盘与列表同步分开报告，不触发正式任务 |

### MCP 构图、视觉调参与任务

| 场景 | 操作 | 验收预期 |
| --- | --- | --- |
| S3、S10 产品审查 P1-05 | 分别在未登记、已禁用、状态查询 404 或超时、恢复可用时，核对前端和 MCP 的搜索、详情与添加 | 未登记的软件状态请求为零。FileSource 和其他健康扩展始终可发现并添加，故障软件的节点不可误加，恢复后重新可见。记录各软件请求与实际结果 |
| S3、S8–S10 发现到构图 | 真实 MCP 分类查询、获取目标、构图、读详情、连续两次按名改参，读取完整草稿 | 用户可见每次修改，指定目标与数值一致。软件禁用和未登记类型不出现在可新增列表。旧命令不再可用 |
| S5、S6 按需取图 | 组件折叠或隐藏时请求另一端口，抽查不同帧，并请求无 Preview 的节点 | 模型取得对应帧，用户当前选择不变。只执行必要依赖，不入库或保存。正式参与帧不因抽查改变 |
| S11 图像到模型 | 用不同内容的两张图核对图片块、客户端转换和视觉模型实际输入 | 同一请求有两张有序可解码 PNG，能区分两版。文件路径、文本标签、离线替身分别记录，不能代替真实视觉验收 |
| S11 错配与恢复 | 按上表执行，插入迟到判断、上游变化、Stack 成员变化、RGB 通道变化、收尾断连 | 旧判断不覆盖新组，输入变化重建基准。成功时草稿与两个引用一致，其他组不受影响 |
| S12 正式运行 | 独立保存和执行，断开提交回执，取消排队及运行中的指定任务，读取成功及缺失产物 | 队列只收到一次提交。能区分取消请求与终态。完成后实读对应任务产物，缺失时报告实际文件和阶段 |

## 交接清单

- 交付发现与定位方式、三类读取、两条渲染路径、保存语义和回执状态。记录旧命令的最后一个调用方及同步撤下证据。无需添加旧协议转新协议的兼容层。只覆盖纯 AstroPhoto 主图。
- 交付工具与服务映射、调用样例、比较选择与收尾约定、旧命令退出清单。Closure 按真实客户端分别记录发现开销、请求、响应、模型输入、画布回读、任务号与产物。接口缺口先修正公共声明和消费方，Phase 4 沿用同一写法。

## 设计出处

[画布流程](../02-flows/01-workflow.md#从提交到前端显示) · [编辑契约](../03-engineering/05-workflow-mcp.md#直接写入规则) · [界面状态](../04-frontend/01-workflow.md) · [工具草案](../03-engineering/05-workflow-mcp.md#工具定义) · [选帧](../03-engineering/04-preview.md#多图检查与取图示例) · [调参循环](../03-engineering/05-workflow-mcp.md#agent-调参循环) · [正式任务](../02-flows/01-workflow.md#正式任务和产物)
