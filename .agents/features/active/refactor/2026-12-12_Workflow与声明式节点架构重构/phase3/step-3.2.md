# Step 3.2 · MCP 工具与声明式节点接入

待实施。仅覆盖纯 AstroPhoto 在线主图。生产使用 Core，隔离宿主可注入 TestBundle，不依赖 Siril。工具名和报文字段为草案。实际改动、调用方、偏差与未测项在实施时记录，测试代码、回归和独立审查集中到 Phase 3 Test。

## 开发顺序与交付

1. 输入为在线草稿服务及已登记 NodeDefinition。先在 src/astrophoto/mcp/discovery.py 建立 workflow 分类，补上画布发现和原请求回查。按下表区分本步开放的编辑能力与后续的图像、决策和队列能力，未实现工具不提前发布。
2. 在 src/astrophoto/mcp/tools/ 下由 canvas.py 处理发现与编辑，node_tuning.py 处理实例，workflow.py 处理保存。经 mcp/api/ 对接公开宿主服务，记录每项授权及请求回执。不新增节点专属工具。
3. 从声明派生类型说明与翻译，从画布读取实例值。用 TestMultiplyPixels 核对 factor 默认 2.0、范围 0–10、步长 0.1 及调参提示。写入 3.0 后读取实例与原生图，类型默认值仍为 2.0。
4. 核对软件状态请求范围和失败隔离。切换同名工具前区分旧文件读取和新在线读取，分别保留独立入口。最终退出清单由 3.5 核查。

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

## 验收场景（待验证）

| 场景 | 操作 | 验收预期 |
| --- | --- | --- |
| S3、S10 产品审查 P1-05 | 分别在未登记、已禁用、状态查询 404 或超时、恢复可用时，核对前端和 MCP 的搜索、详情与添加 | 未登记的软件状态请求为零。FileSource 和其他健康扩展始终可发现并添加，故障软件的节点不可误加，恢复后重新可见。记录各软件请求与实际结果 |
| S3、S8–S10 发现到构图 | 真实 MCP 分类查询、获取目标、构图、读详情、连续两次按名改参，读取完整草稿 | 用户可见每次修改，指定目标与数值一致。软件禁用和未登记类型不出现在可新增列表。旧命令不再可用 |

[阶段总览](plan.md) · [测试计划](../phase3-test/plan.md)
