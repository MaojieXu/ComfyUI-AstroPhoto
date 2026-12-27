# MCP 工作流定位、保存与节点调参

[返回 Feature](plan.md) · [Siril 自动拉伸节点模板](auto_stretch.md) · [MCP 画布操作](../../../../../docs/backend/mcp.md#实时画布)

**状态：已接入，待真实宿主验收。** 保留四个 MCP 公开入口，以下操作通过 `call_tool` 调用。示例仅展示相关字段，实际请求使用当前页面的回执。

## 用户目标与当前边界

用户指定工作流后，Agent 以页面、画布和读取时的版本定位目标。对“当前标签”操作还需传 `require_active: true`。

`update_node`、`edit_workflow` 可附带预览。正式单输入逐帧节点和原生 IMAGE Demo 可基于有效结果比较候选参数。

## 目标识别与防误改

- `list_canvas` 返回页面编号、可区分的工作流名称、画布编号、活动、已保存和已修改状态；按需附节点和连线摘要。多页面或同名候选不明确时，Agent 列出候选请用户指定，不猜测。选择后持续使用原页面和画布编号，刷新或断线后重新定位。
- “当前工作流”以选定时的活动标签为目标；写入前若当前标签已变化，停止并重新确认。明确指定的后台工作流保留原目标，编辑前确认其仍存在；切换到目标时不能转而修改其他标签。
- `get_node` 返回工作流身份、节点编号和类型、具名参数、参数说明与可用范围、连接，以及用于判断是否发生变化的画布状态。必要时用现有 `get_node_definition` 补充定义，未声明的信息不猜测。
- 写入时在实际画布操作处复核页面、画布、节点身份和读取时的版本或等价状态；用户手动编辑、撤销或替换使相关事实失效时停止，重新读取，不自动覆盖。版本机制的具体实现沿用宿主能力并在实施时核实。
- 回执带实际页面、工作流、画布和节点，以及已生效参数和状态。结果未知时先回读原目标；不能确认就报告未知，不自动重放。保留宿主自动运行保护和关闭未保存画布时的确认。

## 保存与另存为

`save_workflow` 保存指定工作流。`save_workflow_as` 创建副本。目标为同名已保存且关闭的文件时，先返回 `NAME_IN_USE`、路径和一次性 `overwrite_confirmation`。用户确认后保持原始请求字段并附上该编号。目标已变化则拒绝。原稿、已打开或有草稿的目标需另选名称。若 `activated=false`，核实副本已打开后再继续。

宿主可能开启自动保存。若用户要求保护原稿，应在任何编辑之前先另存副本，并以返回的副本身份继续操作。自动保存的实际设置和另存行为在实施前按安装的宿主版本核实；不能把“未调用保存”当作原文件未变化的保证。

## 节点编辑与预览

复用现有 `update_node`、`edit_workflow`、`get_preview`、`refresh_preview`。编辑可选择附带 `preview`：先确认编辑成功，再请求该节点端口和帧的试算。等待期间完成则返回图像、实际参数和代次；仍在运行返回状态与本次试算标识，`get_preview` 查询同一次结果。省略预览时只编辑画布。预览失败不回滚已成功的编辑，回执分别说明编辑与预览结果。

`edit_workflow` 顺序执行批次，`ref` 只在本批内引用新节点。失败即停止，返回 `completed` 和 `failed_index`；已完成操作保留，不自动重放。节点、端口、帧和代次用于确保观察的是本轮结果，显示拉伸只影响观察，不修改计算值。

## 多参数试算：逐步接入

扩展 `compare_parameters`，为支持的正式节点提供多组隔离试算；先核实各节点及宿主的隔离能力，不承诺所有节点都支持。请求以已确认的输入、节点参数和结果代次为基准，返回标注参数的对比图和状态；试算不修改实际画布参数。节点或基准变化则停止并重新定位。

Agent 比较整图和必要的固定局部，保持帧、区域和显示模式一致。建议选项由用户确认；用户明确授权自主选择时按目标选择。仅使用 `update_node` 将选定参数应用到目标画布。沿用 `get_preview`、`crop_preview`、`inspect_preview`、`compare_preview` 观察，不另增重复的查看工具。

## 示例：新建自动拉伸并查看两轮预览

**用户目标**：给画布上已校色的星云图做自动拉伸，保留白平衡，观察微弱结构。示例假设已明确中文页面和活动画布，允许直接编辑，画布上有可用线性图像，两轮试算均在等待时限内完成。用户要求保留原稿时，必须先另存副本，另存调用不计入下例五次。已知且仍有效的画布和节点定义可以复用。

下文每组 JSON 依次展示传给 `call_tool` 的请求和成功回执中的 `data`。预览 PNG 作为同一次 MCP 响应的图像内容返回，示例省略图像字节。

## 第一次调用 · list_canvas 定位上游

`include_nodes` 默认关闭。开启后，在活动画布摘要中附带节点和连接关系，省去单独查询画布节点的步骤。需要消歧时先选择页面；同时取得写入时复核的 `version`。

**请求**

```json
{
  "name": "list_canvas",
  "arguments": {"include_nodes": true}
}
```

**返回示例**

```json
{
  "total": 1,
  "workflows": [
    {
      "canvas_id": 1,
      "name": "星云处理",
      "active": true,
      "saved": false,
      "modified": true,
      "version": 16,
      "node_count": 1,
      "nodes": [
        {
          "node_id": 3,
          "title": "已校色的星云图",
          "outputs": [{"slot": 0, "type": "IMAGE_PATH"}]
        }
      ],
      "links": []
    }
  ]
}
```

记录画布 `1` 和上游输出 `[3, 0]`。端点的两个数字依次为画布节点实例编号和从 0 开始的端口编号。`links` 为空表示当前没有连线。

## 第二次调用 · list_node 搜索可用节点

按节点类型、中英文标题和别名搜索当前可用的节点。默认返回前 10 项，`total` 表示匹配总数，可用 `offset` 和 `limit` 翻页。摘要取节点介绍首句。

**请求**

```json
{
  "name": "list_node",
  "arguments": {"search": "自动拉伸"}
}
```

**返回示例**

```json
{
  "total": 2,
  "nodes": [
    {
      "type": "AstroPhotoSirilAutoStretch",
      "title": "Siril 自动拉伸",
      "description": "拉伸线性图像，显现暗淡的星云和星系外围结构。",
      "inputs": ["IMAGE_PATH"],
      "outputs": ["IMAGE_PATH"]
    },
    {
      "type": "AstroPhotoSirilAutoStretchBatch",
      "title": "批量 Siril 自动拉伸",
      "description": "拉伸线性图像，显现暗淡的星云和星系外围结构。",
      "inputs": ["FOLDER_PATH"],
      "outputs": ["FOLDER_PATH"]
    }
  ]
}
```

本例的上游输出为单图 `IMAGE_PATH`，选择第一项。若上游输出为序列 `FOLDER_PATH`，选择批量版。搜索和详情都使用实际注册的 `type` 和端口类型，Agent 无需拼接批量后缀。

## 第三次调用 · get_node_definition 读取端口和参数

将选中项的 `type` 原样传入。比较多个候选时可改传 `types` 数组，`data.definitions` 按请求顺序返回完整定义数组。`type` 与 `types` 二选一。

**请求**

```json
{
  "name": "get_node_definition",
  "arguments": {"type": "AstroPhotoSirilAutoStretch"}
}
```

**返回示例**

```json
{
  "type": "AstroPhotoSirilAutoStretch",
  "title": "Siril 自动拉伸",
  "description": "拉伸线性图像，显现暗淡的星云和星系外围结构。Siril 自动调整黑场和中间调。若下游仍需线性数据且只想查看细节，请仅开启预览拉伸。",
  "inputs": {
    "image": {
      "slot": 0,
      "type": "IMAGE_PATH",
      "required": true,
      "title": "输入图像路径",
      "description": "连接待拉伸的线性灰度或 RGB 图像。"
    }
  },
  "outputs": {
    "image": {
      "slot": 0,
      "type": "IMAGE_PATH",
      "title": "输出图像路径",
      "description": "拉伸后的非线性图像。"
    }
  },
  "parameters": {
    "shadowsclip": {
      "type": "float",
      "title": "暗部截断",
      "description": "以直方图主峰为基准，用标准差（σ）表示黑场偏移。调高会截去更多暗部细节。若星云边缘消失，先保持目标背景不变，用原图尝试更负的值。",
      "default": -2.8,
      "min": -10.0,
      "max": 10.0,
      "step": 0.1
    },
    "targetbg": {
      "type": "float",
      "title": "目标背景",
      "description": "确定暗部截断后，再调整拉伸后的天空亮度。微弱结构太暗时调高，背景发灰时调低。调高亮度无法恢复已截掉的细节。",
      "default": 0.25,
      "min": 0.0,
      "max": 1.0,
      "step": 0.01
    },
    "linked": {
      "type": "boolean",
      "title": "联动通道",
      "description": "校色后请保持开启，让 RGB 通道共用拉伸曲线。关闭后各通道独立拉伸，可能改变白平衡。对灰度图无影响。",
      "default": true
    }
  }
}
```

## 第四次调用 · edit_workflow 创建、连线并返回首轮预览

用第三次返回的节点类型和默认参数创建节点。批次内以 `ref` 引用新节点，把上游输出接到必接输入 0。请求预览输出端口 `image`，用 `stretch: "none"` 避免再次拉伸显示图。

**请求**

```json
{
  "name": "edit_workflow",
  "arguments": {
    "canvas_id": 1,
    "expected_version": 16,
    "operations": [
      {
        "op": "add_node",
        "type": "AstroPhotoSirilAutoStretch",
        "ref": "stretch",
        "parameters": {"shadowsclip": -2.8, "targetbg": 0.25, "linked": true}
      },
      {"op": "connect", "from": [3, 0], "to": ["stretch", 0]}
    ],
    "preview": {"node": "stretch", "port": "image", "stretch": "none"}
  }
}
```

**返回示例**（附第一张 PNG）

```json
{
  "canvas_id": 1,
  "version": 17,
  "completed": [
    {
      "node_id": 5,
      "parameters": {"shadowsclip": -2.8, "targetbg": 0.25, "linked": true}
    },
    {"link_id": 8}
  ],
  "preview": {
    "status": "ready",
    "node_id": 5,
    "port": "image",
    "frame": 0,
    "generation": 17,
    "stretch": "none"
  }
}
```

`completed` 按操作顺序返回。后续使用实际实例编号 `5` 和返回的版本 `17`，批次别名 `stretch` 到此失效。假设首图中星云外围仍偏暗，暗部尚有层次，就只调高目标背景。若首图已满足需求，可在这里结束。

## 第五次调用 · update_node 调整参数并返回第二轮预览

保持白平衡和暗部截断设置，仅将 `targetbg` 从 `0.25` 调到 `0.35`。预览目标沿用本次更新的节点。

**请求**

```json
{
  "name": "update_node",
  "arguments": {
    "canvas_id": 1,
    "node_id": 5,
    "expected_version": 17,
    "parameters": {"targetbg": 0.35},
    "preview": {"port": "image", "stretch": "none"}
  }
}
```

**返回示例**（附第二张 PNG）

```json
{
  "canvas_id": 1,
  "node_id": 5,
  "version": 18,
  "parameters": {"shadowsclip": -2.8, "targetbg": 0.35, "linked": true},
  "preview": {
    "status": "ready",
    "node_id": 5,
    "port": "image",
    "frame": 0,
    "generation": 18,
    "stretch": "none"
  }
}
```

回执包含实际生效的全部参数。确认两张图来自同一节点、端口和帧，且第二轮已有新结果，再比较星云外围、背景和恒星颜色。画布保留第二轮设置。若要恢复首轮参数，需另行修改。

## 文案与异步查询

- **文案**　从 SDK 注册的节点定义生成。跟随目标页面语言，缺失译文时回退到英文。未声明的端口标题或说明省略。类型、端口名和参数 ID 保持稳定。搜索别名只参与匹配，响应不含存储细节、内部控件或执行代码。
- **等待超时**　保留编辑回执，返回 `preview.status="running"` 和 `preview.request_id`，暂不附图。用 `get_preview` 携带 `canvas_id`、`node_id` 和该 `request_id` 查询同一次试算。结果就绪后返回图像和代次。额外查询不计入上述五次成功路径。
- **失败恢复**　预览失败返回 `preview.status="failed"` 和原因，修复后用 `refresh_preview` 重试。支持进度通知的客户端可接收进度。

## 示例：已有节点的连续调参

先通过 `list_canvas` 确定页面与画布，再用扩展的 `get_node` 取得实例、参数、连接及版本。若需保留原工作流，先用 `save_workflow_as` 建立副本并重新读取副本节点。以读取到的版本调用 `update_node` 并请求预览，图像就绪后观察；仍在运行时通过 `get_preview` 查询。每轮沿用回执的实际目标和新版本。多组候选仅在 `compare_parameters` 支持该节点时隔离比较，选定后应用；满意时按用户要求保存。

以下请求均为目标契约示例，编号和参数由当前回执取得：

```json
{"name":"get_node","arguments":{"canvas_id":1,"node_id":5}}
```

返回工作流和节点身份、`version`、当前 `parameters`、连接及可用参数说明。若用户选择对比，向支持该节点的 `compare_parameters` 提交同一基准的多组候选：

```json
{"name":"compare_parameters","arguments":{"canvas_id":1,"node_id":5,"expected_generation":18,"variants":[{"targetbg":0.30},{"targetbg":0.35},{"targetbg":0.40}],"stretch":"none"}}
```

返回对应的参数和对比图，实际画布保持原值。用户选择或授权 Agent 选择后，使用读取到的画布版本通过 `update_node` 应用。保存及保护原稿的调用示例如下；覆盖确认和实际宿主保存接口在实施前核实：

```json
{"name":"save_workflow_as","arguments":{"canvas_id":1,"expected_version":18,"name":"星云处理副本"}}
{"name":"save_workflow","arguments":{"canvas_id":2,"expected_version":19}}
```

另存回执给出实际新画布编号，后续保存只使用该回执中的编号；上面的 `2` 仅为示例。

## 边界与待核实

缓存原来仅按工作流路径分配，跨页面同名时可能共享和清除同一目录。现在同步、改名和关闭均使用宿主 `instanceId` 与可读名称。此问题不能证明过去画布误改的具体原因。

## 本批验证与接续

用户已验证指定页面添加单节点并读取目标背景 0.35。本批用模拟宿主覆盖同名缓存隔离、覆盖确认、后台具名值和批量定义，用合成 Zarr 和模拟逐帧适配器验证比较结果。未做节点间连接或兼容性测试。

待实机验证宿主另存与自动保存、真实页面切换冲突、Siril 多组比较和预览等待。后台控件缺少可靠名字时保留原始序列化值。
