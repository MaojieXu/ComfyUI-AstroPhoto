# Step 3.3 · 视觉调参、正式任务与旧接口清理

**业务和测试已实施。** [实际改动](step-3.3-progress.md) · [测试证据](../phase3-test/report.md) · [审查记录](../phase3-test/review.md)。 这是 Phase 3 最后一个开发步骤。接续 3.2 已实现的草稿读写能力，让 Agent 在同一张前台主图上取得候选图、判断并恢复最佳参数。用户可以停在未保存草稿，也可以分别要求保存、正式运行和查看产物。最后统一切换调用方，撤下旧编辑与对照入口。三项工作一起交付，完整验收归 Phase 3 Test。

[取图与比较](#单图与比较) · [恢复最佳](#采纳与恢复) · [正式任务](#正式任务与回查) · [接口切换](#旧架构清理与接口统一) · [验收](#验收场景待验证)

范围为纯 AstroPhoto 在线主图。生产使用 Core，隔离宿主可注入 TestBundle 和 PreviewBundle，不依赖 Siril。按单用户、单 Agent、单宿主设计。查询任务状态、取消任务和读取既有产物无需原画布仍在线。下文保留实施前方案，当前签名以工具发现与实施记录为准。

## 上下文压缩后的接手顺序

1. 先读本页和[上下文与调用链](step-3.3-context.md)。按 AGENTS.md 在当前工作树记录实际 BEFORE 和既有差异。3.2 已实施，本步包含原 3.4、3.5 的全部职责。不要从 Git 恢复两份旧计划，不碰素材库、设备库或其他分支。
2. 读[逐文件实现说明](step-3.3-implementation.md)。对照当前源码完成页面快照、Core 取图、判断写回、提交回查、正式产物和旧入口退出。该页给出的新接口是工程方案，已有产品决定优先。步骤内按同一链路交付，不能只把工具注册出来。
3. 读[测试文件与验收](step-3.3-tests.md)，先建立基线。获得实现和测试授权后，依次编写用例、迁移断言、跑定向和全量回归。若压缩中断，按下方检查表记录上次通过的用例、下一个文件和未处理问题，恢复时先核对实际 diff。
4. [Phase 3 Test](../phase3-test/plan.md) 复用已完成的用例，补齐 T00–T14 和独立验收。保留真实浏览器、模型看图、用户确认和未测项的区别。没有授权不进入 Phase 4、不提交或推送。

| 接手检查点 | 完成标志 | 对应用例 |
| --- | --- | --- |
| 快照与按需读取 | 隐藏组件仍能取目标帧，与 UI 共享版本，用户查看状态不变 | P01–P08 |
| 同条件比较与恢复 | 客户端解码有序 PNG，草稿、current 与 best 指向同一胜者 | I01–I06、D01–D08 |
| 正式任务 | 指定主图提交一次，断线回查，按任务实读正式 FITS | R01–R09 |
| 旧接口与交付 | 旧命令拒绝，独立职责保留，文档、清单和测试一致 | C01–C04 |

本轮实测已确认两处关键差异。预览请求的节点和像素缓存的所有者可能不同。正式乘法结果能由 TestResult 读到，但当前任务产物投影返回空列表。按[探针记录](step-3.3-context.md#进程内实测)和[正式输出方案](step-3.3-implementation.md#补齐声明式正式-fits-产物)核对，不能把已有的 UI 成功状态当作这两项已经实现。

## 开发顺序与交付

1. **先盘点调用方。** 从 3.2 的 `workflow_canvases`、`node_inspect`、`node_update` 和回执出发，记录旧命令、输入对照、正式任务的注册、调用方、测试和独立 HTTP 职责。按下文切换清单核对替代路径，先保留现有使用者需要的能力。
2. **取图。** 从 `src/frontend/src/host/canvasBridge.ts` 取得指定 canvas_id、node_id 的实际参数和有效连线快照。组件隐藏时也能按需读取，不切换用户的查看端口。无预览能力直接说明原因，不提交正式任务。
3. **比较。** 经 `src/astrophoto/host/services/canvas.py` 接入 `src/astrophoto/workflow/preview/service.py` 的 request、compare。复用内存 PNG 和磁盘 FITS，不另建版本库。未就绪时返回可继续查询的帧与计算标识，等待时限实施时确定。在 `src/astrophoto/mcp/tools/node_tuning.py` 组装图像块，核对经过 call_tool 后仍为图片。
4. **采纳与恢复。** 建议用 node_decide 回传 accept_current、keep_best、undecided 或 cancel。仅有效输出可更新 best，采纳时调用 set_best。取消停止尝试并保留可恢复状态。finish=true 时用 restore_best 取回参数，按名更新前台控件并回读。确认 current 对应胜者才调用 finish。只释放无引用的版本，不建立历史列表。
5. **接通正式任务。** 用同一 canvas_id 显式提交前台主图，单独验证未保存运行、断线回查、指定任务取消与产物实读。恢复最佳无需运行，正式运行也无需先调参或保存。
6. **切换调用方并交接。** 核实新流程可用后撤下旧入口，更新注册、发现、指南、文档和清单。记录实际改动、最后调用方、偏差、未测项与旧断言去向，交 Phase 3 Test 验证。

| 工作项 | 工作 | 交付结果 |
| --- | --- | --- |
| 交付图像 | node_preview 返回一张 PNG ImageContent。node_compare 在同次响应返回同一输出的两张 PNG。约定等待或未就绪状态和可继续查询方式 | 可见文字标明图 1 = best、图 2 = current。附来源、帧、版本与实际参数。缺图、过期、无法对齐时不伪造配对 |
| 接收选择并结束 | 设计可发现的判断回传与收尾入口，关联本次两版、选择和比较组。Agent 判断，Core 更新引用。按需写回胜者并核对实际结果 | 采纳、保留、无法判断、取消和未确认均有去向。工具名和字段待实施确定，不能只返回两张图却没有更新 best 的途径 |
| 正式任务 | 区分原提交号、队列任务号和产物标识 | 提交一次，未确认按原号回查，取消须核对终态，成功后按任务读取产物 |
| 接口统一 | 通过同一 workflow 分类完成新链路，逐项核对旧入口的最后使用者 | 旧五命令和旧 MCP 对照协议退出，文件能力、独立 HTTP 和 Inspector 输入输出对照保留 |

## 单图与比较

### 多图检查与取图示例

以 CFA 分解节点为例。类型名和 tab-001 是示意，实测用节点声明及发现返回的画布 UUID。端口和帧对应 Core 输出缓存目录。Q9.1 已确定单图工具 `node_preview`。**Q9.2 已确认 D。** 首次按当前端口内的零基 index 选取。已知 frame_id 时可直接使用。单图可省略两者。列表位置随排序变化，frame_id 在同一来源的调参及对应通道中保持稳定。标识由 Core 返回，Agent 不从文件名或序号推算。

`node_inspect` 先给出端口和可用图像数，避免一次传输 400 张图。以下为目标响应片段。3.2 的 results 只反映已挂载查看器的观察状态，不能据此断言隐藏端口没有图像。检查节点不触发算法计算。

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

跨端口追踪来源时，若第 10 帧处理失败，输出列表可能变短，不能直接按相同下标配对。无可用结果时说明缺失或失败状态。多对一结果以同一组输入对应的首次有效输出建立 best，输入条件变化时重新建立基准。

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
{"canvas_id":"aac05311-f207-47fe-956b-999e4fa2eb65","node_id":12,"port":"result","frame_id":"frame-id-032","best":"v002","current":"v003","choice":"keep_best","finish":true,"tuned_parameters":["strength"],"command_id":"a601020f-19af-44e9-822b-f21b208b4bbc"}
```

Agent 请求与用户当前查看来源互不影响。首个有效输出建基准。平局或无法判断时保留原最佳。上游修订、参与帧、输入角色或目标变化时重新建立基准。无法确认恢复时保留最佳结果及实际草稿。

## 一次可复现的调参场景

隔离宿主用 `AstroPhotoFileSource → TestMultiplyPixels → TestResult`。中间节点 factor 依次试 2、3、4、3.5，模拟选中 3 后恢复。回读控件、草稿和所选输出，确认均对应 3。单图省略选帧，真实模型判断不预设胜者。

下表是需求讨论中的多帧降噪示意。选择节点 12 的同一输出。首次 index=31 返回 frame_id，后续比较固定该标识、上游输入、倍率、区域、实际展示曲线和通道设置。隔离宿主的 TestGaussianDenoise 强度步长为 0.05，实测用 0.30、0.45、0.55、0.50。不要把下表 0.52、0.48 当成该节点可写的正例。

| 轮次 | 画布参数 | 模型实际收到 | 判断后 best | 当前候选 |
| --- | --- | --- | --- | --- |
| 建立基准 | 0.30 | 单图 v1 | v1 | v1 |
| 1 | 0.45 | v1 / v2 | 采纳 v2 | v2 |
| 2 | 0.52 | v2 / v3 | 保留 v2 | v3 |
| 3 | 0.48 | v2 / v4 | 无法判断，保留 v2 | v4 |
| 收尾 | 0.45 | 回读参数并核对有效结果 | v2 | v2 |

每轮解除无引用版本，仍有读者时等其释放。收尾只恢复本轮涉及的参数，不自动保存或排队。画布切走、结果未确认或读回不一致时暂停收尾，保留可恢复基准。下次新请求重新开始。

## 正式任务与回查

1. 从 `src/astrophoto/mcp/tools/workflow.py` 经 `mcp/api/workflow.py` 和宿主画布服务定位前台主图，再由 `src/frontend/src/host/canvasRun.ts` 的 runCanvas 调宿主队列。保留 request_id，提交前先查原记录。现有 workflow_run 仍接收 session_id、target_id、expected_revision、request_id。目标签名见下表。
2. 用宿主 graphToPrompt 生成正式请求。沿用 `importPreflight.ts` 的有效终点检查和 `importReceipts.ts` 的操作号关联。按原分辨率和正式输入集合运行，预览抽样、缩放和显示拉伸不进入正式参数。编辑时尊重宿主自动队列设置，AUTO_QUEUE_ON_CHANGE 仅为提示，不能当作提交回执。
3. 复现 [Phase 2 审查 P1-02](../phase2-test/review.md)。在 checkImports 等待期间修改同一画布，分别记录转换、预检和实际发送的输入。用户此前同意延期。建议在提交前复核影响执行的内容，发生变化时提示重新发起。是否改变现有行为仍待决定，不增加整图锁或强制编辑版本匹配。
4. 状态、取消与产物由 `src/astrophoto/host/services/workflow.py` 的 execution_status、execution_cancel、artifact 接入 `src/astrophoto/workflow/execution/`。提交回执仅证明队列接收。按任务号区分排队、运行、成功、失败、已请求取消和确认取消。断线查原请求，绝不自动补交。等待中断不能视为取消成功。核对产物归属和实际可读性，记录缺失文件、失败阶段和关联编号。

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

### 任务工具草案

| 工具 | 主要入参 | 返回值与副作用 |
| --- | --- | --- |
| `workflow_run` | canvas_id、revision、request_id | 提交主图一次，返回任务号、明确拒绝或未确认状态 |
| `workflow_status` | task_id 或 request_id 二选一 | 任务状态、提交回执或产物清单 |
| `workflow_cancel` | task_id | 请求取消指定任务，按原任务号核对终态 |
| `artifact_get` | artifact_id | 读取任务产物引用及可用状态，验收时实读对应内容 |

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

## 旧架构清理与接口统一

从 `src/astrophoto/` 下的 `mcp/discovery.py`、`mcp/tools/`、`mcp/api/`、`host/services/`、`workflow/canvas/` 追到 `src/frontend/src/host/`。按入口登记最后调用方、替代方法和保留理由。覆盖工具 Schema、页面分发、测试替身、管理 Skill 和文档示例。

### 切换清单

| 原有行为 | 目标与保留边界 |
| --- | --- |
| canvas_apply 的 add_node、remove_node、connect、disconnect | workflow_replace 或 workflow_patch 负责结构，前台目标按 canvas_id 定位 |
| canvas_apply 的 set_parameters | node_update 按 node_id 和声明参数名写入，无需旧值。五个操作的消费者切换后撤下旧模型、解析与分发，不增加旧命令转 Patch 的兼容层 |
| workflow_get(path) | 3.2 已用 workflow_file_get(path) 单独读取文件。workflow_get(canvas_id) 只读在线草稿，保留独立文件读取所需的内部动作 |
| 旧 workflow_save | 3.2 已拆分已关联文件的原位保存与首次保存、另存。workflow_save_as 默认拒绝覆盖 |
| 旧输入观察和 node_compare(input_ref) | 保留 3.2 的 node_inspect 实例读取。node_preview 负责单图，node_compare 仅比较同输出 best/current。核实消费者后撤下过渡工具 node_input_inspect 和旧 MCP 对照签名，保留 Inspector 输入输出对照 |
| 分散类别 | 已有构图与参数工具在 workflow 组。把取图、比较和选择入口归入同组，核对真实发现结果及剩余独立工具的分类 |

保留宿主生命周期、请求回执、独立 HTTP、既有文件管理和子图能力。本步不扩展混合图或子图适配。未迁移的旧测试按原业务断言登记，交 Phase 3 Test 逐项替换，不能因旧名字消失而丢失覆盖。

### 模型看到的工具

以下是目标业务流程用到的工具，含 3.2 现有入口和待实现草案。node_decide 为建议名称。构图和单节点操作共享同一草稿、类型声明和未保存状态。结构、布局和跨节点修改用整图或标准 Patch，单节点按名称调参后可从整图读回同值。

```text
workflow
├── workflow_canvases    发现打开的标签和 canvas_id
├── workflow_inspect     查看主图概览、节点与连线
├── workflow_get         按需读取当前画布的完整原生 JSON
├── workflow_replace     完整原生 Workflow JSON → 当前画布
├── workflow_patch       整图为根的 JSON Patch → 当前画布
├── node_search          仅搜索本项目已登记且可用的节点类型
├── node_describe        按 node_type 读取端口和参数定义
├── node_inspect         按 node_id 读取参数、输入、端口和结果状态
├── node_update          按参数名更新指定节点
├── node_preview         按端口和帧返回一张预览图
├── node_compare         按顺序返回 best 与 current 两张预览图
├── node_decide          回传本轮判断，按需恢复最佳并结束
├── workflow_save        原位保存当前文件
├── workflow_save_as     首次保存或另存为
├── workflow_file_get    读取已保存文件
├── canvas_command_status  按 command_id 回查编辑或保存回执
├── workflow_run         提交当前主图
├── workflow_status      按任务或原提交请求回查
├── workflow_cancel      取消指定任务
└── artifact_get         读取该任务产物的引用和可用状态
```

沿用 Q6.1、Q7.1、Q7.2。每次针对在线主图的调用显式传 canvas_id，原有编辑、保存和恢复写回沿用 command_id 及原号回查。正式运行使用 request_id，按任务号查询终态。不得将两类回执混用。

通过 `usage_guide → list_tool_categories → list_category_tools("workflow") → call_tool` 核对发现、实调与回执。只调用公开服务，新工具逐项登记授权。同批更新工具说明、随包管理 Skill、架构文档、接口契约、示例及清单。核对模型能从画布发现一路完成读写、接收两张图、回传判断、恢复、显式保存与正式运行。

## 验收场景（待验证）

| 场景 | 操作 | 验收预期 |
| --- | --- | --- |
| S5、S6 按需取图 | 组件折叠或隐藏时请求另一端口，抽查不同帧，并请求无预览能力的节点 | 有能力的端口返回目标帧，用户当前选择不变。无能力时说明原因。只执行必要依赖，不入库或保存。正式参与帧不因抽查改变 |
| S11 图像到模型 | 用不同内容的两张图核对图片块、客户端转换和视觉模型实际输入 | 同一请求有两张有序可解码 PNG，能区分两版。文件路径、文本标签、离线替身分别记录，不能代替真实视觉验收 |
| S11 错配与恢复 | 按[调参回放](#一次可复现的调参场景)执行，插入迟到判断、上游变化、Stack 成员变化、RGB 通道变化、收尾断连 | 旧判断不覆盖新组，输入变化重建基准。成功时草稿与两个引用一致，其他组不受影响 |
| S12 正式运行 | 用 FileSource → Multiply Pixels → Result 验证未保存运行、独立保存和正式执行。另接有效入库终点，断开提交回执，取消排队及运行中的指定任务，读取成功及缺失产物 | 核对原尺寸和正式集合。缺项零提交，补齐后队列只收到一次提交，每个有效终点一次操作。取消请求和终态可区分。完成后实读对应任务产物，缺失时报告实际文件和阶段 |
| S8、S10 接口切换 | 从分类入口走一遍完整流程，再尝试旧五命令与旧比较参数，分别读取在线草稿和已保存文件 | 旧调用不可用，注册、发现、前端分发及指南无旧调用样例。文件与草稿可区分，独立 HTTP 和 Inspector 对照测试仍执行 |

本步对应 T07–T09、T11–T12，与 3.1、3.2 共同完成 T13–T14。阶段测试保留 T00–T14 全部范围。分别记录自动化、真实宿主、客户端图片块、视觉模型实际输入和用户确认。

[阶段总览](plan.md) · [测试计划](../phase3-test/plan.md) · [测试矩阵](../phase3-test/test-matrix.md) · [实机步骤](../phase3-test/acceptance.md)
