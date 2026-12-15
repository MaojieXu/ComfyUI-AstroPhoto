# Workflow 管理架构重构

> 合并前的历史记录。仅调整文档导航。当前决策与验收以[统一设计日志](../../log.md)为准。文中旧路径和“当前”均指记录当时。

## 当前状态

- 设计详图：[工具树与文件分工](#接口与现有文件分工) · [原生 JSON 和 Patch](#原生图结构与两类补丁) · [前端显示](#从提交到前端显示) · [多图取图](#多图检查与取图示例) · [两轮调参与任务回查](#调参与正式执行的状态转换)。另见[跨 Feature 总览](design-01-confirmed.md)。
- 活动，规划中。由[后端与 MCP](../../../../../completed/refactor/2026-12-12_后端架构精简与MCP深度整合/log.md)协调，承接[工作流管理架构探查](../../../../../active/research/2026-12-11_工作流管理架构探查/log.md)的证据。原报告 §9 的编号仅适用于调研，以下采用三个 Feature 的统一编号。
- 已确定编辑格式、前端渲染方式、两套工具的分工与统一展示，以及保存和前台行为。工具签名、目标标识、子图编辑范围和冲突反馈待设计。未实施，未验收。

## 当前需求

- R1（D4–D6、D9）Agent 通过 MCP 指定一张在线画布。用户应能看到每次提交的变化，无须前端授权按钮。只允许修改指定且处于前台的画布。
- R2（D7–D8）Agent 直接读写 ComfyUI 原生画布 Workflow JSON。支持完整提交，也可只提交标准 JSON Patch（RFC 6902）局部修改。以当前画布含未保存编辑的状态为准。只有用户或 Agent 明确保存才写入磁盘。
- R3（关联 D10–D13）支持节点参数调整、运行、查询和图片反馈。Agent 能根据与本轮参数对应的结果继续调整。
- R4（D7 补充）整图构建与单节点读取、调参分别提供工具，在同一个 MCP 分组展示。Agent 从构图转入调参时无需切换分组，也无需每轮重新传输整图。

## 方案与决策

- D4、D5 保留在线实时渲染。编辑依赖目标后端和浏览器连接，不能通过直接覆盖文件绕开在线画布。工作流执行沿用在线宿主能力，本轮未新增离线提交入口。
- D6、D9 由 Agent 指定目标，前台切走时拒绝写入，等待用户切回。不得自动切换、改写后台目标或转向另一画布。建议切回后重读当前版本再提交，避免重放过期修改。
- D7、D8 两种提交方式共用在线目标和版本检查，由前端按修改内容选择渲染方式。建议以一次提交作为一次完整编辑，校验失败不留下部分修改。显式保存沿用宿主能力，覆盖同名文件的规则待核对。
- D7 已确认方案 C（编辑格式）：原生 JSON Patch + 节点定义查询。Agent 从当前画布的 `nodes` 数组中按节点 ID 找到下标，按 `type` 查询节点定义，确认参数对应的 `widgets_values` 位置后提交补丁。路径使用标准 JSON Pointer，数组下标不代表节点 ID。Agent 修改连线时同步维护原生图中的连线表和两端端口引用。
- 保留增删节点、调参、连线及断线能力，取消 `canvas_apply` 的五种自定义编辑命令 `add_node`、`remove_node`、`set_parameters`、`connect`、`disconnect`。不引入按节点 ID 或参数名解释的自定义补丁路径。
- 待核实节点定义查询如何准确给出控件的序列化位置。前端附加控件和复合控件可能影响值的位置和结构，不能直接把后端输入声明顺序当成数组下标。
- 本记录负责目标识别、画布读写、执行回执和 Agent 操作流程。[Core 声明式节点与 Preview](core-preview.md)负责预览能力和结果有效性。MCP 通过公开服务读取，不能把“参数已修改”当作“新图已就绪”。
- 需核对旧入口 `src/frontend/src/host/canvasBridge.ts` 的参数变更通知和 `src/astrophoto/workflow/preview/inspection.py` 的输入绑定。两种 JSON 操作都要使受影响的结果失效，不将 Siril 专用回调作为长期接口。

### 同一分组下的两套工具（R4，已确认）

- 构图工具负责节点增删、连线、布局和跨节点编辑。单节点工具按需读参数、调参、取图和对照。两者共用节点定义查询。
- 两套工具共享当前画布及未保存状态。构图后可直接检查节点，调参后从整图读回相同值。工具分工不增加第二份工作流或另一套编辑命令。
- Core 已确认由端口声明预览能力、节点补充特殊交互。单节点检查与取图需覆盖一个输出端口有多张图的情况。端口内如何选图、如何对应输入与输出仍待确认。
- 现有 `src/astrophoto/mcp/discovery.py` 分别列出 `canvas`、`workflow` 和 `node`。实施时核对分类清单、使用指南和示例，确保构图及调参工具在同一组可发现。分组调整不改变文件保存和正式执行的触发条件。
- 从节点取图时，Core 根据节点的 `scope` 准备必要输入。Agent 选定要看的输出，前端和 MCP 共享本轮有效结果。单独提供 `node_preview` 取图、由 `node_compare` 负责对照是候选接口。取图请求、等待就绪和选帧参数尚未定稿。

### 前端渲染方案 C（R1、R2、R4，已确认）

工具决定允许编辑的范围，前端按[渲染流程图](#从提交到前端显示)选择路径。完整构建或替换用原生加载。可直接定位的参数、坐标和标题就地更新并保留其他节点实例。批量新增节点或复杂改线时，Agent 只发补丁，前端基于当前未保存草稿生成完整图再加载。

混合提交建议先校验整组 Patch，再选择一条渲染路径，避免先改部分控件再重复应用。无效补丁应拒绝。原生 `loadGraphData()` 默认包含清理流程，须实测草稿、视角和撤销历史的保留情况。一次提交能否对应一次撤销仍待验证。

### 接口与现有文件分工

**目标工具树**。沿用 `list_tool_categories → list_category_tools("workflow") → call_tool`。以下工具在同一个分类中展示。工具名用来说明分工，完整参数及现有文件管理工具的取舍待定。

```text
workflow
├── canvas_get           读取指定在线画布，含未保存编辑
├── workflow_replace     完整原生 Workflow JSON → 当前画布
├── workflow_patch       整图为根的 JSON Patch → 当前画布
├── node_search          搜索可用节点类型
├── node_describe        按 type 读取端口和参数定义
├── node_inspect         按 node_id 读取参数、输入、端口和结果状态
├── node_patch           仅修改指定节点的参数
├── node_preview         按端口和帧请求图像（独立入口待定）
├── node_compare         比较对应输入与本轮输出
├── workflow_save        显式保存
├── workflow_run         提交当前主图
├── workflow_status      按任务或原提交请求回查
├── workflow_cancel      取消指定任务
└── artifact_get         读取该任务产物的引用和可用状态
```

**当前源码位置**。用于定位重构前的行为。当前 `canvas_get` 返回整理后的图信息，`canvas_apply` 处理五种命令，单节点比较仍依赖现有处理扩展。上面的新接口尚未交付。

```text
src/
├── astrophoto/
│   ├── mcp/
│   │   ├── discovery.py                      分类发现
│   │   ├── tools/{canvas,workflow,node_tuning}.py  工具注册及入参
│   │   └── api/{canvas,workflow}.py           调用宿主服务与核对回执
│   ├── host/                                 宿主注入与生命周期
│   └── workflow/
│       ├── canvas/{service,routes,workflows}.py  页面分发、连接、文件校验
│       ├── execution/{service,artifacts}.py   任务和产物
│       └── preview/inspection.py             当前输入引用和图像对照
└── frontend/src/host/
    ├── canvasBridge.ts                       WebSocket、在线目标、修订
    ├── canvasActions.ts                      控件回调、连线、历史和重绘
    ├── workflowActions.ts                    文件、打开与另存
    ├── canvasRun.ts                          主图转为宿主执行请求
    └── workflowCache.ts                      同步标签和节点缓存归属
```

### 原生图结构与两类补丁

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

`type` 是注册类型，`id` 是图内实例号，`title` 是可选标题。该版本的第一条线依次表示线 ID、起点 ID、输出槽、终点 ID、输入槽和数据类型。增删连线需同步以下三处。示例只解释原生结构，不决定第三方节点的新增权限。

```text
nodes[0].outputs[0].links = [1]          来源 LoadImage
links[0] = [1, 1, 0, 2, 0, "IMAGE"]     全局连线表
nodes[1].inputs[0].link = 1              目标 ImageCropV2
```

**整图补丁示例**。Agent 读取草稿后只提交本次变化。标准操作包括 `add`、`remove`、`replace`、`move`、`copy`、`test`。以下把裁剪范围从 100 × 100 改成 512 × 512。`test` 演示如何发现节点下标已变化。

```json
[
  {"op": "test", "path": "/nodes/1/id", "value": 2},
  {"op": "replace", "path": "/nodes/1/widgets_values/0/width", "value": 512},
  {"op": "replace", "path": "/nodes/1/widgets_values/0/height", "value": 512}
]
```

**单节点接口草案**。下列片段省略在线目标、修订和请求标识。假设检查结果确认降噪强度是该节点第一个序列化控件。不能仅凭后端输入顺序猜测，复合控件还可能有嵌套字段。

```json
{
  "node_id": 12,
  "type": "AstroPhotoDenoise",
  "parameters": {"strength": 0.35},
  "widget_paths": {"strength": "/widgets_values/0"}
}
```

`node_patch` 的请求以该节点为根，和以整图为根的 `/nodes/2/widgets_values/0` 分属两种调用上下文。此处假定 ID 12 恰好位于数组第三项。单节点工具不能用于改线或写其他节点。

```json
{"node_id": 12, "patch": [{"op": "replace", "path": "/widgets_values/0", "value": 0.45}]}
```

回执示例。画布已显示 0.45，尚未请求本轮计算。再次读取整图应得到相同值。

```json
{"node_id": 12, "state": "completed", "parameters": {"strength": 0.45}, "current_result_state": "missing"}
```

### 从提交到前端显示

```mermaid
flowchart TD
    A[Agent 提交完整图或 JSON Patch] --> B[MCP 调宿主服务]
    B --> C[CanvasBroker 通过 WebSocket 发往指定页面]
    C --> D{前台目标和草稿版本仍匹配}
    D -->|否| X[拒绝写入，保留用户草稿]
    D -->|是| E{校验本次修改}
    E -->|无效| X
    E -->|完整图| F[ComfyUI 原生加载]
    E -->|复杂结构补丁| G[应用到当前草稿快照]
    G --> F
    E -->|可直接更新| H[修改控件、位置或标题并通知宿主]
    F --> I[画布显示修改]
    H --> I
    I --> J[返回修改回执与新修订]
    I --> K[若算法输入发生变化，标记相关预览失效]
```

现有连接为 `/astrophoto/v1/canvas/socket`。参数路径可参考 `canvasActions.ts` 中的 `widget.value → widget.callback → onWidgetChanged` 和变更前后通知、`canvas.setDirty`。整图可参考 `host.rootGraph.serialize()` 与 `host.loadGraphData()`。上述方法是现有宿主接入点，重构时仍需验证控件副作用和撤销历史。

```text
A 在前台 → Agent 读取 A → 用户切至 B → 旧请求抵达 → 拒绝，不修改 A 或 B
用户切回 A → 重读含人工编辑的草稿 → 重新定位节点与控件 → 基于当前版本提交
提交后断连 → 结果未确认 → 查原请求并核对目标状态 → 不盲目重放
```

### 多图检查与取图示例

以下为另一个独立工作流中的 CFA 分解节点。端口和帧对应 [Core 输出缓存目录](core-preview.md#预览目录与文件内容)。字段名、下标起点、批量取图与独立 `node_preview` 仍为候选设计。

`node_inspect` 先返回各端口可用图像数，避免一次传输 400 张图。

```json
{
  "node_id": 12, "type": "AstroPhotoCFASplit",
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
{"node_id": 12, "port": "red", "index": 31, "stretch": "normal"}
```

结果包含可供 Agent 查看的一张 PNG 和对应信息。以下只展示元数据。抽样检查可考虑用 `"indices": [0, 49, 99]` 代替 `index`，分别选首、中、末帧。

```json
{"node_id": 12, "port": "red", "frame_id": "frame-id-032", "state": "ready", "stretch": "normal"}
```

```text
node-12 → red → 下标 31 → 核对实际帧 frame-id-032
    → Core 查找该帧有效计算结果 → 按 normal 渲染 → MCP 图像内容 / 前端展示
```

对照时用来源关系匹配输入与输出。若第 10 帧处理失败，输出列表可能变短，不能直接按相同下标配对。无可用结果时说明缺失或失败状态。叠加等多对一算法的比较基准待定。

### 调参与正式执行的状态转换

以下展示同一张源图上的两轮降噪。`node_compare` 获取可用的输入与本轮输出，是否另设请求入口待定。仅在需要结果时查询进度，前端显示画布修改依靠页面连接。

```mermaid
sequenceDiagram
    participant A as Agent
    participant W as 在线画布
    participant P as Core Preview
    participant Q as ComfyUI 队列
    A->>W: 提交文件源、降噪、反卷积整图
    W-->>A: 返回新修订，用户已看到图
    loop 示例强度 0.45 再到 0.52
        A->>W: 只修改降噪参数
        W-->>A: 返回生效参数，旧预览失效
        A->>P: 请求固定帧的当前结果
        P->>P: 复用源图，按需计算并核对版本
        P-->>A: 返回输入与当前输出 PNG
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

| 阶段 | 观察到的结果 | 下一步 |
| --- | --- | --- |
| 参数更新 | 控件改变，上一轮图已失效 | 等待用户或 Agent 请求预览 |
| 请求预览 | 未命中时可经历 `missing → queued → running → ready`，有效缓存可直接就绪 | 仅比较当前输入、当前参数、对应帧的结果 |
| 结果异常 | 失败、取消、输入变化或旧任务晚到 | 说明实际状态，不拿旧图代替本轮结果 |
| 保存 | 当前 MCP 支持另存；原位保存规则待定 | 文件已写入但列表同步失败时先刷新核对 |
| 提交执行 | 提交成功表示宿主已接收；回执不明时用 `workflow_status(request_id)` 回查 | 已知任务用 `workflow_status(task_id)` 跟踪，按需调用 `workflow_cancel` |
| 任务完成 | 任务历史报告产物 | 调用 `artifact_get(artifact_id)` 核对可读性，再读取对应图片或正式文件 |

## 验收场景

### S1：构建、修改和保存（R1、R2）

- 在在线目标画布提交完整图，再对一个节点提交 Patch。用户能看到两次变化，其他节点、连线和其他画布保持预期状态。显式保存前原文件不变，保存后重新打开可复现。
- 仅通过 JSON 编辑完成增删节点、改参数、连线和断线，核对画布与读回结果一致，MCP 不再提供旧的五种编辑命令。
- 选取节点 ID 与数组下标不同、含额外控件的样例。Agent 查询节点定义后只发送 Patch 修改指定参数。回读确认目标值正确，相邻控件和其他节点未变，未提交整图或写盘。
- 未执行。需自动化检查和真实宿主用户预览。

### S2：切换画布及冲突（R1、R2）

- 指定 A 后切至 B，分别尝试完整覆盖和局部修改。两张图均不变，提示切回 A。目标关闭、断连、版本变化或补丁无效时，不将修改应用到错误目标，不丢失人工编辑。
- 未执行。需双画布、断连与并发操作验证。

### S3：调参、取图与正式执行（R3）

- Agent 修改降噪参数并请求图像，等当前结果就绪后比较输入和输出，再调整一次。上一轮晚到的结果不能当作本轮反馈。无预览能力时按需执行必要节点。验证正式执行、状态、取消与产物查询仍可用。
- 未执行。需与第三个 Feature 联合验证，真实画布由用户确认。

### S4：同组发现与渲染路径（R1、R2、R3、R4）

- 一次分类查询可同时发现构图和单节点工具。先构图，再只读取一个节点并连续两次调参。用户能看到每次控件变化，整图读回值一致。单节点工具不能借补丁改动其他节点或连线。
- 分别修改参数、坐标和标题，检查没有整图重载。再提交包含新增节点及连线的结构补丁，核对原有未保存编辑和新增内容均可见，记录视角、撤销历史及其他标签草稿的实际变化。
- 未执行。需检查 MCP 请求和回执、前端加载次数、真实宿主画布及用户预览。

## 影响文件

- 2026-12-12｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow管理架构重构/log.md`｜补入工具树、源码分工、两类 JSON Patch、画布渲染、多图请求与两轮调参时序。
- 2026-12-12｜新增｜`.agents/features/active/refactor/2026-12-12_Workflow管理架构重构/log.md`｜承接 Workflow 研究，记录产品边界和验收。
- 2026-12-12｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow管理架构重构/log.md`｜补充 D7 编辑模型及 S1 验收范围。
- 2026-12-12｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow管理架构重构/log.md`｜记录渲染方式、统一分组、两套工具的职责与 S4 验收。
- 2026-12-12｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow管理架构重构/log.md`｜补充已确认的同组工具流程与 Preview 待决事项。
- 2026-12-12｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow管理架构重构/log.md`｜同步 Core 预览声明与单端口多图需求。
- 2026-12-12｜新增｜`.agents/features/active/refactor/2026-12-12_Workflow管理架构重构/design-01-confirmed.md`｜集中记录已确认设计、典型操作流程、待决项和延期范围。
- 2026-12-12｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow管理架构重构/log.md`｜增加总览入口，关联 Scope 和单节点读取流程。

## 关键变化

- 2026-12-12 按用户要求将具体操作、输入输出和状态转换保留在日志正文，示例签名与现行接口分开标注。
- 2026-12-12 用户确认 D14，独立维护本记录。先前的文件优先、取消在线编辑及前端授权设想已由 D4–D9 取代。
- 2026-12-12 用户确认取消五种自定义编辑命令，统一直接编辑 JSON。仅记录设计，现行工具尚未变更。
- 2026-12-12 用户确认编辑格式采用方案 C，直接使用 ComfyUI 原生画布 JSON，局部更新采用标准 JSON Patch 并配合节点定义查询。S1 增加参数定位与局部提交验收，未执行。
- 2026-12-12 用户确认前端按修改内容选择局部更新或整图加载。整图构建和单节点读取、调参分设工具，在同一 MCP 分组展示。仅记录设计。
- 2026-12-12 用户确认 `workflow` 分组的构图、调参、取图与正式执行流程。节点如何声明可预览的输出、前端与 Agent 如何复用本地缓存仍在讨论，未实施。
- 2026-12-12 已确认端口声明预览能力，节点声明特殊交互。多图取图与对照接口待设计。
- 2026-12-12 汇总三项 Feature 的当前决策。保留既有讨论时间线，候选接口与已确认流程分开记录。
