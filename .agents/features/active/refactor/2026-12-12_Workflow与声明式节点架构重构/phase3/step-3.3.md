# Step 3.3 · Preview 与视觉调参

待实施。仅覆盖纯 AstroPhoto 在线主图。生产使用 Core，隔离宿主可注入 TestBundle，不依赖 Siril。工具名和报文字段为草案。实际改动、调用方、偏差与未测项在实施时记录，测试代码、回归和独立审查集中到 Phase 3 Test。

## 开发顺序与交付

1. 从 src/frontend/src/host/canvasBridge.ts 取得指定 canvas_id、node_id 的实际参数和有效连线快照。组件隐藏时也能按需读取，不切换用户的查看端口。无预览能力直接说明原因，不提交正式任务。
2. 经 src/astrophoto/host/services/canvas.py 接入 workflow/preview/service.py 的 request、compare。复用内存 PNG 和磁盘 FITS，不另建版本库。未就绪时返回可继续查询的帧与计算标识，等待时限实施时确定。
3. 在 src/astrophoto/mcp/tools/node_tuning.py 组装图像块，核对经过 call_tool 后仍为图片。建议用 node_decide 回传 accept_current、keep_best、undecided 或 cancel。仅有效输出可更新 best，采纳时调用 set_best。取消停止尝试并保留可恢复状态，不隐式保存。
4. finish=true 时用 restore_best 取回参数，按名更新前台控件并回读。确认 current 对应胜者才调用 finish。只释放无引用的版本，不建立历史列表。用 AstroPhotoFileSource → TestMultiplyPixels → TestResult 在中间节点依次试 2、3、4、3.5，模拟选中 3 后恢复。下文降噪是设计示意。

| 工作项 | 工作 | 交付结果 |
| --- | --- | --- |
| 交付图像 | node_preview 返回一张 PNG ImageContent。node_compare 在同次响应返回同一输出的两张 PNG。约定等待或未就绪状态和可继续查询方式 | 可见文字标明图 1 = best、图 2 = current。附来源、帧、版本与实际参数。缺图、过期、无法对齐时不伪造配对 |
| 接收选择并结束 | 设计可发现的判断回传与收尾入口，关联本次两版、选择和比较组。Agent 判断，Core 更新引用。按需写回胜者并核对实际结果 | 采纳、保留、无法判断、取消和未确认均有去向。工具名和字段待实施确定，不能只返回两张图却没有更新 best 的途径 |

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

## 验收场景（待验证）

| 场景 | 操作 | 验收预期 |
| --- | --- | --- |
| S5、S6 按需取图 | 组件折叠或隐藏时请求另一端口，抽查不同帧，并请求无 Preview 的节点 | 模型取得对应帧，用户当前选择不变。只执行必要依赖，不入库或保存。正式参与帧不因抽查改变 |
| S11 图像到模型 | 用不同内容的两张图核对图片块、客户端转换和视觉模型实际输入 | 同一请求有两张有序可解码 PNG，能区分两版。文件路径、文本标签、离线替身分别记录，不能代替真实视觉验收 |
| S11 错配与恢复 | 按上表执行，插入迟到判断、上游变化、Stack 成员变化、RGB 通道变化、收尾断连 | 旧判断不覆盖新组，输入变化重建基准。成功时草稿与两个引用一致，其他组不受影响 |

[阶段总览](plan.md) · [测试计划](../phase3-test/plan.md)
