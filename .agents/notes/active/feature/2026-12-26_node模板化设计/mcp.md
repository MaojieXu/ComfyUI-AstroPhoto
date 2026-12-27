# MCP 五次调用完成 Siril 自动拉伸与两轮预览

[返回 Feature](plan.md) · [Siril 自动拉伸节点模板](auto_stretch.md) · [MCP 画布操作](../../../../../docs/backend/mcp.md#实时画布)

**用户目标**　给画布上已校色的星云图做自动拉伸，保留白平衡，观察微弱结构。

这是拟议的接口设计。示例假设已选定一个中文界面的 ComfyUI 页面，活动画布上有一张可用的线性图像，两轮试算均在等待时限内完成。前三次调用只读，后两次修改同一张画布，每次修改后各返回一张预览图。已知且仍有效的画布和节点定义可以复用。

下文每组 JSON 依次展示传给 `call_tool` 的请求和成功回执中的 `data`。预览 PNG 作为同一次 MCP 响应的图像内容返回，示例省略图像字节。

## 第一次调用 · list_canvas 定位上游

`include_nodes` 默认关闭。开启后，在活动画布摘要中附带节点和连接关系，省去单独查询画布节点的步骤。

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

将选中项的 `type` 原样传入。比较多个候选时可改传 `types` 数组，按请求顺序返回完整定义数组。`type` 与 `types` 二选一。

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

`completed` 按操作顺序返回。后续使用实际实例编号 `5`，批次别名 `stretch` 到此失效。假设首图中星云外围仍偏暗，暗部尚有层次，就只调高目标背景。若首图已满足需求，可在这里结束。

## 第五次调用 · update_node 调整参数并返回第二轮预览

保持白平衡和暗部截断设置，仅将 `targetbg` 从 `0.25` 调到 `0.35`。预览目标沿用本次更新的节点。

**请求**

```json
{
  "name": "update_node",
  "arguments": {
    "canvas_id": 1,
    "node_id": 5,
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

## 返回与恢复规则

- **文案**　从 SDK 注册的节点定义生成。跟随目标页面语言，缺失译文时回退到英文。未声明的端口标题或说明省略。类型、端口名和参数 ID 保持稳定。搜索别名只参与匹配，响应不含存储细节、内部控件或执行代码。
- **按需预览**　省略 `preview` 时只编辑画布。指定时先确认编辑成功，再等待试算，避免占用画布编辑回执的超时窗口。支持进度通知的客户端可接收进度。试算不触发正式运行或素材入库。
- **等待超时**　保留编辑回执，返回 `preview.status="running"` 和 `preview.request_id`，暂不附图。用 `get_preview` 携带 `canvas_id`、`node_id` 和该 `request_id` 查询同一次试算。结果就绪后返回图像和代次。额外查询不计入上述五次成功路径。
- **失败处理**　批次编辑失败时按 `completed` 和 `failed_index` 核对已完成操作，停止后续预览。编辑成功但预览失败时保留节点和参数，返回 `preview.status="failed"` 及原因，修复后用 `refresh_preview` 重试。编辑结果未知时先回读画布，避免重复创建节点。
