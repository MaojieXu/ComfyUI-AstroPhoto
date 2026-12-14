# 03.5 工作流编辑与 Agent 接口

[需求与验收](../log.md) · [工作流与画布流程](../02-flows/01-workflow.md) · [公共节点定义与执行](02-node-definition.md) · [预览、缓存与选帧](04-preview.md)

[工具定义](#工具定义) · [工作流数据与编辑](#工作流数据与编辑)

## 在线画布定位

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

## 直接写入规则

**Q6.2 已确认。** Agent 对指定的前台画布直接执行编辑。用户在思考期间修改草稿是允许的。按执行时的实际目标与请求内容写入，同一字段以后一次成功写入为准。无需整图或节点版本匹配、旧值比对、强制 JSON Patch test、自动合并或重试。

示例中 Agent 读取 Denoise 强度 0.35，随后请求写入 0.45。

| 用户在此期间的操作 | 本次结果 |
| --- | --- |
| 修改 Stretch 的参数 | 降噪写入 0.45，Stretch 保持用户的新值 |
| 移动 Denoise | 降噪写入 0.45，位置保持用户的新值 |
| 降噪强度改为 0.40 | 写入后为 0.45 |
| 删除 Denoise | 按 node_id 查找失败，直接返回节点不存在 |

局部补丁只改指定路径。整图替换按提交的完整图生效，可能覆盖期间发生的人工编辑。节点操作按 canvas_id 和 node_id 定位，整图补丁使用原生数组下标。Agent 下次读取时可依据实际状态调整。预览结果归属和前台目标限制独立生效。

## 工具定义

**设计草案。** 已同步 Q6.1、Q7.1 和 Q7.2，具体工具名和返回字段仍为示例。保留同组展示、整图与单节点分工的产品要求。新节点系统从[节点数据与两种使用方式](04-preview.md#节点数据与两种使用方式)出发，旧 HTTP 和 MCP 的工具名、字段和调用链均不约束新设计。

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
- 从节点取图时，Core 按默认规则或显式执行策略准备必要输入。Agent 选定要看的输出，前端和 MCP 共享本轮有效结果。Q9.1 已确认两种工具共用 Core Preview，选帧沿用 [Q9.2](04-preview.md#多图检查与取图示例)，等待策略待定。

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

## 工作流探查

**Q7.3 已确认。** 本期仅面向纯 AstroPhoto 主图。按本项目节点登记来源和软件可用性确定节点列表（listnode）。其他项目节点、ComfyUI 自带节点及混合图的兼容处理留待后续。画布、原生 JSON 格式和执行队列继续使用 ComfyUI 宿主能力。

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

## 保存与另存为

**Q7.1 已确认 B。** 显式保存使用当前草稿。已有文件关联时由画布提供保存目标。新画布首次保存使用另存为，调用普通保存时提示需要目标路径。另存为默认保护同名文件，只有明确允许覆盖才传入 overwrite=true。

```python
workflow_save(canvas_id="tab-001")
workflow_save_as(canvas_id="tab-001", path="NGC7000_v2.json")
workflow_save_as(canvas_id="tab-001", path="NGC7000_v2.json", overwrite=True)
```

以上为三种独立调用。按常规另存语义，成功后原画布关联新路径，canvas_id 保持稳定，后续普通保存写入新路径。写入失败时保留原关联和草稿。文件已写入但列表刷新失败时先核对文件状态。

## 多帧抽样

**Q9.3 已确认 A+C。** 首期由 Agent 根据任务决定抽查哪些帧，每次调用 node_preview 取一张图。选择策略归 Agent，Core 负责按指定来源取图。首、中、末仅为示例。对 100 帧的红色通道，可按需依次请求以下位置。

```python
for index in (0, 49, 99):
    node_preview(canvas_id="tab-001", node_id=12, port="red", index=index)
```

调参时沿用选定的 frame_id 比较 best 与 current。确定候选后可另查其他帧，评估参数是否适合整批。抽查只影响查看范围。正式参与帧由工作流上游交付。

后续按需扩展联系表（Contact Sheet），把多张缩略图合成一张带位置标识的预览图，附每格与 frame_id 的映射。发现异常后按对应 ID 取单图复查。该扩展由后续需求触发，承接与排期待定。

## 调参双图比较

**Q9.4 已确认 A。** `node_compare` 只比较同一节点、同一输出端口、同一输入条件下的 best 与 current。首次有效输出作为基准。需要检查上游时，Agent 单独调用 `node_preview`。

- Stack 比较相同参与帧集合下两轮叠加输出。参与帧或其内容改变时重建基准。
- RGB 比较相同 R、G、B 输入下的两轮合成结果。任一通道的来源、内容或角色变化都要重建基准。

**Q9.1 已确认 A，Q11 已确认图像配对目标。** `node_preview` 读取单张预览，`node_compare` 在一次调用中交付两张图。两者直接使用 MCP ImageContent。Core 维护[预览候选与最佳版本](04-preview.md#调参预览的-current-与-best)。在双图工具结果内明确写出“图 1 = best，图 2 = current”，并按此顺序提供两个 PNG 图片块。客户端可能先合并文字再附图，序号用于保持对应关系。多帧对照沿用首次预览返回的 frame_id，单图可省略。

单图和双图均可直接复用内存里的 PNG 字节。图片未就绪、缺失或无法对齐时返回相应状态。首次仅有基准时用单图建立 best，出现新候选后再请求双图。

### 图像交付调研

使用 [MCP Image Content](https://modelcontextprotocol.io/specification/2025-11-25/server/tools) 时，服务端将 PNG 字节以 Base64 写入 content 中的 image 块，mimeType 为 image/png。内存中的 PNG 可直接编码。结构化数据保留帧、参数与版本，关键标签另放在可见文本中。只返回本地路径需要客户端另行读取。

| 客户端 | 已核对的行为 |
| --- | --- |
| [Codex](https://github.com/openai/codex/blob/main/codex-rs/protocol/src/models/mcp_content.rs) | 将 MCP image 块转成 InputImage。该转换路径将 resource_link 和 resource 作为文本 |
| [Pi MCP](https://github.com/earendil-works/pi/blob/main/packages/mcp/src/protocol/content.ts) 与 [Pi Responses 适配器](https://github.com/earendil-works/pi/blob/main/packages/ai/src/api/openai-responses-shared.ts) | 支持图片块。模型需声明支持图像。Responses 适配器会合并文本再按顺序附图 |
| [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/mcp/mcp-client/README.md) | 需要启用附件且模型路由支持图像。普通工具调用可进入模型上下文。程序化工具调用模式还需按该模式的 inspect 规则交付图片 |

2026-12-13 本机 Pi 1.9.1 离线验证。以两份相同的 PNG 测试载荷调用 toMcpModelContent 与 convertResponsesMessages。模拟视觉模型时得到一个 input_text 和两个 input_image；纯文字模型产生省略提示；单独路径仍为文本。AstroPhoto 的 test_node_tools_return_real_png_and_reuse_input_across_transports 通过，证明既有输入与当前输出可返回两张可解码 PNG。三端真实模型对不同 best/current 的识别与调参仍待验收。

```text
任务  在保留暗弱星云细节的前提下降低背景噪声
共同条件  node 12 / result / frame-id-032 / 1/2 / 相同区域与显示曲线
best     v002  strength=0.45
         <第一张 PNG 图像内容>
current  v003  strength=0.52
         <第二张 PNG 图像内容>
```

两图都来自展示拉伸前的计算结果。对比时锁定同一显示曲线及通道设置，自动拉伸分别计算可能产生不同曲线。几何变化导致无法对齐时说明原因。缺图、过期或计算未完成时给出状态，不用上一轮候选代替。

| 轮次 | 候选 | 本次交付 | 模型判断示例 | 下一轮基准 |
| --- | --- | --- | --- | --- |
| 初始 | v001 · 0.30 | 一张基准图 | 建立基准 | v001 |
| 1 | v002 · 0.45 | v001 与 v002 | v002 保留细节且降噪更好 | v002 |
| 2 | v003 · 0.52 | v002 与 v003 | v003 过度平滑 | v002 |
| 3 | v004 · 0.48 | v002 与 v004 | 证据不足，保留最佳 | v002 |

建议判断回传比较时的两个版本号、选择与原因。若等待期间用户又修改了参数，旧判断不覆盖新版本。首轮两者同版只需建立一次基准。客户端验收要检查模型实际收到的两项图片内容，不能只核对响应元数据。无需新增 analysis 字段。

## Agent 调参循环

**已确认。** 每次调参请求开启一次循环。目标是找到本次尝试中最符合用户要求的版本。最终选定后自动清理其余候选，仅保留最佳。下次请求重新执行整个流程。每个比较组仅保留 current 与 best，使用这两个引用继续循环。

**建议流程。** Agent 提出参数、比较图片和决定何时结束。Core 提供有效预览、切换引用和清理缓存。所有参数修改走已指定的在线前台画布。

1. 开始时记录本次目标、允许调整的参数、画布修订和比较条件。若上次最佳仍对应当前输入、草稿与目标，复用为首个基准。若用户已另行调参，尊重当前草稿。输入、目标或比较条件改变时，按新条件建立基准。
2. 每次只修改目标参数。等本轮图就绪后，把固定条件下的 best 和 current 一起交给模型。明确改善时更新 best；平局或无法判断时保留原最佳。旧请求晚到时丢弃过期判断。每轮完成后立即清理无引用版本。胜出时解除原 best 的引用；落败时只要当前草稿还在使用该候选，current 仍然有效。后续替换或恢复最佳时立即回收失去引用的候选。
3. 达到用户目标后可结束。建议同时设定尝试预算或连续无改善上限，具体数值待定。预算耗尽时报告本轮最佳与尚未满足的目标。
4. 收尾时使用指定前台目标和本次选定的最佳参数。若最后候选落败，只写回本次调参涉及的最佳参数。核对画布回读值及最佳预览有效，再将 current 指向 best。已经一致时省略重复写入。
5. Core 最后核对[本轮其余候选已回收](04-preview.md#循环结束后只保留最佳)。显式保存工作流和正式执行分别由用户意图触发。
6. 取消、断连、切换画布或写回未确认时暂停收尾。先核对实际草稿与可用结果，再决定恢复或结束，避免清掉唯一可用的基准。

上例最后候选 v004 为 0.48，最佳 v002 为 0.45。完成时节点显示 0.45，缓存只保留 v002。下次请求重新设置目标和尝试计数，相同条件下可用 v002 对照新候选。

## 工作流数据与编辑

### 原生图结构与两类补丁

- D7 的整图编辑使用原生 JSON Patch 与节点定义查询。Agent 从当前画布的 `nodes` 数组中按节点 ID 找到下标，按 `type` 查询节点定义，确认参数对应的 `widgets_values` 位置后提交补丁。路径使用标准 JSON Pointer，数组下标不代表节点 ID。Agent 修改连线时同步维护原生图中的连线表和两端端口引用。
- 保留增删节点、调参、连线及断线能力，取消 `canvas_apply` 的五种自定义编辑命令 `add_node`、`remove_node`、`set_parameters`、`connect`、`disconnect`。不引入按节点 ID 或参数名解释的自定义补丁路径。
- 待核实节点定义查询如何准确给出控件的序列化位置。前端附加控件和复合控件可能影响值的位置和结构，不能直接把后端输入声明顺序当成数组下标。

以下摘自本地 ComfyUI 前端样例 `reference/ComfyUI_frontend/browser_tests/assets/widgets/image_crop_with_source.json`，为便于阅读省略部分布局和属性。样例为 0.4 格式。完整替换时需保留原生图中的布局、分组、扩展属性及其他未修改字段。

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

`type` 是注册类型，`id` 是图内实例号，`title` 是可选标题。该版本的第一条线依次表示线 ID、起点 ID、输出槽、终点 ID、输入槽和数据类型。增删连线需同步以下三处。这里的宿主节点仅用于说明 JSON 格式，产品验收采用纯 AstroPhoto 图。

```text
nodes[0].outputs[0].links = [1]          来源 LoadImage
links[0] = [1, 1, 0, 2, 0, "IMAGE"]     全局连线表
nodes[1].inputs[0].link = 1              目标 ImageCropV2
```

**整图补丁示例**。Agent 读取草稿后只提交本次变化。标准操作包括 `add`、`remove`、`replace`、`move`、`copy`、`test`。以下把裁剪范围从 100 × 100 改成 512 × 512。`test` 属于可选的标准操作。

```json
[
  {"op": "replace", "path": "/nodes/1/widgets_values/0/width", "value": 512},
  {"op": "replace", "path": "/nodes/1/widgets_values/0/height", "value": 512}
]
```

**单参数修改示例**。在另一个工作流中，将数组第三个节点的强度直接改为 0.45。

```json
[
  {"op": "replace", "path": "/nodes/2/widgets_values/0", "value": 0.45}
]
```

**调参和布局示例**。另取 ID 12 的降噪节点，完整图中它位于 `nodes[2]`。以下为节点片段和一次批量补丁示例。修改两个控件和位置；其余控件不变。

```json
{"id": 12, "type": "AstroPhotoDenoise", "pos": [450, 50], "widgets_values": [0.35, 3, 0.8]}
```

```json
[
  {"op": "replace", "path": "/nodes/2/widgets_values/0", "value": 0.55},
  {"op": "replace", "path": "/nodes/2/widgets_values/1", "value": 5},
  {"op": "replace", "path": "/nodes/2/pos", "value": [500, 300]}
]
```

## 按名称调参与参数影响说明

**Q8 已确认 B。** 单节点调参使用稳定的 Parameter ID。前端复用组件装配时建立的参数绑定，按节点实例找到实际控件，应用与手动编辑一致的写回和变化通知，随后由宿主序列化。复合控件如 area 也按一个参数提交。结构修改仍走工作流 JSON Patch。

**Q20.1 已确认 B。** 同一个 `Parameter` 上的 `description` 简述用途，可供前端 Tooltip 和 Agent 共用。`tuning` 按需提供自然语言提示，说明调整方向、图像变化、可能的副作用及观察区域。Q20.2 已选 C。见[节点内集中翻译](02-node-definition.md#单图降噪完整示例)。下例为示意降噪算法，取值和效果须由具体软件适配时核实。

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
