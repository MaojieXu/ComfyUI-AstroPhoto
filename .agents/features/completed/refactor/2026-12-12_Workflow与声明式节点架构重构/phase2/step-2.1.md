# Step 2.1 · Preview 计算与缓存系统

[阶段概览](plan.md) · [下一步](step-2.2.md)

**实施范围。** 无需浏览器，直接请求 FileSource → Multiply ×2 → Multiply ×3 的末端。输入为 X 时，在同一全局倍率下应取得 6X 的线性像素。两节点沿用 Phase 1 的 TestBundle、绝对路径与输出发布契约。以下 Agent 调用示例说明 Phase 3 如何消费结果，本步由 Python 调用方模拟独立读者。

## Python 调用与落地流程

以下路径相对 `src/astrophoto/workflow/preview/`。每个存储运行时共享一个 PreviewService，调用者提供已允许预览的 Registration 和当前画布的数据依赖。画布 UUID 和节点归属沿用 NodeResultStore.sync_page，示例中的 tab-001 仅为图示。修改参数后重新提交快照，不发请求就不运行算法。

```python
from astrophoto.workflow.preview.service import PreviewService, Node, Link
from astrophoto.workflow import register_nodes
from astrophoto.nodes.registry import CORE_BUNDLE
from astrophoto_software.test.bundle import TestBundle, PreviewBundle

registrations = register_nodes(CORE_BUNDLE, TestBundle, PreviewBundle)
storage.node_results.sync_page(page, 1, {tab: ["1", "2", "3"]})
preview = PreviewService(storage, registrations)
graph = {
    "1": Node("AstroPhotoFileSource", {"source": source_path}),
    "2": Node("TestMultiplyPixels", {"image": Link("1", "file_path"), "factor": 2.0}),
    "3": Node("TestMultiplyPixels", {"image": Link("2", "result"), "factor": 3.0}),
}
preview.update(tab, graph, binning=2)
image = await preview.request(tab, "3", "result", mode="normal")
preview.set_best(image)
graph["3"] = Node("TestMultiplyPixels", {"image": Link("2", "result"), "factor": 4.0})
preview.update(tab, graph, binning=2)
candidate = await preview.request(tab, "3", "result")
best_png, current_png = await preview.compare(candidate)
params = preview.restore_best(candidate)
graph["3"].inputs.update(params)
preview.update(tab, graph, binning=2)
winner = await preview.request(tab, "3", "result")
preview.finish(winner)
```

1. **源帧。** frames.py 用 Astropy 按 HDU、BSCALE、BZERO、BLANK 读取物理值，按 CFA 子阵列缩放，调整 WCS。全局倍率只在原件入口生效。旧展示接口的整数归一化不进入算法。PNG 使用 Pillow，NumPy 处理只读像素。
2. **执行。** compute.py 从目标反向定位 Link，输入查看只走上游。源路径、目录和固定参考分别解析。复用 execution/context.py 的绑定、环境、输出路径与同一 backend。只在 preview/data 下暂存并核对输出，不调用正式发布、入库或导出。异常写明节点和阶段。
3. **依赖。** 批量变体按单帧展开，目录均值消费完整成员。以来源路径生成稳定帧编号，计算身份含来源指纹、上游角色、参数和倍率。四路分解一次发布全部启用端口。src/astrophoto_software/test 单独提供 PreviewBundle，保持原 TestBundle 不变。
4. **缓存。** cache.py 复用 NodeResultStore 目录及磁盘预算。OrderedDict 管理闲置顺序，psutil 检查可用内存。按实际像素字节及 PNG 长度计量。只读帧按需解码，路径型 backend 共享已发布文件。淘汰时保护读者和最佳副本。无需引入 zict 或 cachetools。
5. **展示。** service.py 区分请求、算法与编码。拉伸切换只渲染当前输出，比较用最佳图的实际曲线，方向、通道及区域保持一致。PNG 不写盘。原件替换和输入连线变化要重新检查。
6. **比较。** current 与 best 只保存版本指针。比较身份排除当前节点的候选参数，包含上游结果和帧。采纳、恢复和结束前核对有效版本。恢复返回参数，由 Phase 3 写回，不能暗改画布。
7. **并发。** 工作线程处理 FITS 和算法，相同工作共享结果。等待者取消时释放自身需求，最后一个读者退出后才清理。参数改变导致旧任务失效，落后结果不能更新引用。
8. **收尾。** 使用存储的节点退役和启动恢复机制。Closure 记录源缩放次数、各 backend 调用次数、PNG 编码次数、占用峰值和剩余目录，另验整数 FITS 恒值、奇数尺寸、取消、容量不足和恢复失败。

## 实施记录

2026-12-14 · Python 入口已实现。调用方传入已开库的 storage、自有页面标识 page、UUID 字符串 tab 和绝对路径 source_path。演示使用临时数据根和 AstroPhotoRuntime，没有浏览器、外部软件或生产测试节点。旧文件 Widget 仍走原接口，新入口交给 2.2 接线。

- 实际目录为 preview/data/版本/方向/端口/帧/image.fit。同目录 meta.json 记录来源修订、端口角色、尺寸、参数与倍率。原件只查看时无需写 FITS。普通路径型节点直接读取上游文件，整组目录临时复制确切成员，使用完释放。下文目录和 JSON 是设计示意。
- 内存上限 memory_limit 按字节传入，默认暂取物理内存 20%，可用量低于 10% 时回收闲置副本。两项均为初值，待实测调优。磁盘沿用现有全局配额。新服务淘汰自身闲置版本，不清除其他业务文件。
- 同一请求共享 asyncio 任务，不同视图按计算身份协调，正在执行的工作由 checkpoint 协作取消。Live 防抖由 2.2 接入。首期目录示例直接传绝对目录，正式 FolderSource 迁移由 2.3 完成。
- 隔离演示中，32 × 24 的 uint16 恒值 2 经 1/2 与 ×2、×3 得 16 × 12、均值 12。改 ×4 得 16，比较返回两幅 PNG，恢复复用了原版本。四帧 1–4 分别乘 2 再平均得 5。100 张 RGGB 按 index=31 取 red，再按 frame_id 取 blue，值 32 和 35，版本相同。
- 清空闲置 RAM 后复用磁盘版本。替换同路径源图后旧候选晋升返回 SOURCE_CHANGED。两名读者取消一名后后端执行一次，迟到任务返回 OPERATION_CANCELLED。关闭页面后预览条目、计量内存及缓存 FITS 均清零。Ruff 通过。
- 以上为单次演示。完整用例、跨标签磁盘压力、异常退出恢复、WCS 与大图性能仍需 Closure 验证。未进行真实宿主或界面验收。

### 2026-12-14 独立审查后的六项修复

| 项目 | 现行规则与隔离演示 |
| --- | --- |
| P1-02 | CacheManager 在复制和 Backend 执行期间预留容量，按输入展开后的浮点尺寸与输出数量估算，并在移除临时目录前复核实际峰值。JSON 按编码长度预检。模拟剩余 16000 字节，重叠申请两次 10000，第二次被拒，退出后在途计量归零。任意外部算法扩图的峰值需要未来按实际软件补充估算。 |
| P1-03 | 更改引用前复核源指纹和任务有效性。旧规划晚到返回 SOURCE_CHANGED，未移除新 best。沿用现有同步方式。 |
| P1-04 | 一帧一次原子切换全部输出，ref.json 含 version、ports、parameters。模拟提交失败，磁盘引用和四路内存索引均保留原版本。best 仍按端口选择。 |
| P1-05 | 与正式逐帧执行共用 frame_failure。4 张图片中第 4 张损坏，stop 返回 FITS_INVALID，skip 交付 3 张，乘 2 后均值为 4。单查第 4 张仍报错，全坏时阻断 Average。PreviewImage 暴露 state、total、succeeded 和 failures，比较时核对实际成功成员。 |
| P2-01 | 各视图按计算身份登记需求。Normal 和 Strong 同时取图，取消 Normal，Strong 成功且算法只执行一次。 |
| P2-02 | 保留请求方向，输入图允许查看，但不能晋升、恢复或结束最佳比较。通过下游输入尝试设为 best 返回 INVALID_REQUEST。 |

P1-01 目录新增帧的在途检查及 P2-03 测试样例 WCS 调整按用户决定暂缓。上述证据来自临时数据根演示，长期回归用例留给 Closure。

## 实现顺序

| 职责 | 修改范围 | 交付条件 |
| --- | --- | --- |
| 定位 | 复用标签与节点归属，区分方向、端口、帧、上游修订、算法参数及全局倍率。首次按零基 index 取帧，返回稳定 frame_id | 单图可省略帧。跨通道重排后按来源找同一帧，端口同路径时身份仍独立。空集合、缺帧、未就绪分别表达 |
| 文件布局 | 分离 preview 与 execution，标记原件、引用、版本、临时写入及清理责任 | 两条链独立发布 |
| 配额与清理 | 结合 `src/astrophoto/storage/cache.py` 和 `node_results.py` 统一计量。RAM 支持自动预算与手动上限，两种均响应系统压力。磁盘共享可配置配额 | RAM、磁盘分别跨标签按 LRU 淘汰闲置项。共享对象在各自介质内只计一次。关闭标签、删节点、异常退出后按实际归属清理 |
| 解析依赖 | 从 `src/astrophoto/workflow/preview/file_chain.py`、`file_cache.py` 核对现有输入准备。全局默认 1/2，每个源只缩小一次。沿用步骤 1.3 的批处理策略按需准备一帧、固定参考或完整目录 | 不相关分支不运行。没有 Preview 时只执行必要且允许的节点，不隐式提交整图、保存或入库 |
| 计算与展示 | 复用 `display.py`、FITS 读取与展示能力。计算缓存存算法结果，展示缓存按实际曲线、通道、区域、尺寸与结果版本复用编码图 | none、normal、strong 只影响展示。路径型 Backend 始终得到可读绝对路径。已有有效 FITS 直接共享，RAM 中的帧只在必要时落盘 |
| 合并与失效 | 将相同计算请求合并，单独记录下游、手动、Live、Agent 的读取需求。变化只使依赖旧值的结果失效，完成时核对归属 | 无读者时才尝试中止，无法中止则合并同一视图的待算请求。旧结果不能覆盖新图，原请求也不接收另一版本 |
| 比较组 | 绑定节点、输出、帧或输入集合、上游修订和倍率。比较时统一显示条件。提供建立基准、采纳候选、保留最佳、恢复与结束的能力 | Core 管结果引用及参数快照，MCP 传递 Agent 决定并负责画布写回。切换 best 前保证胜者可读，异常保留旧最佳 |

## 从端口找到实际参与帧

### 多图检查与取图示例

以下为另一个独立工作流中的 Python 四路分解节点（拟在测试扩展中增加 TestSplitPlanes，将合成 RGGB 阵列按奇偶位置拆为四路，标识随源帧传递）。端口和帧对应 Core 输出缓存目录。Q9.1 已确定单图工具 `node_preview`。**Q9.2 已确认 D。** 首次按当前端口内的零基 index 选取。已知 frame_id 时可直接使用。单图可省略两者。列表位置随排序变化，frame_id 在同一来源的调参及对应通道中保持稳定。标识由 Core 返回，Agent 不从文件名或序号推算。

`node_inspect` 先返回各端口可用图像数，避免一次传输 400 张图。

```json
{
  "canvas_id": "tab-001", "node_id": 12, "type": "TestSplitPlanes",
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

```text
批量乘法 A 的第 32 帧 → EachFrame → 第 32 帧 → 对应乘法 A 结果
批量 四路分解第 32 帧 → EachFrame → 第 32 帧 → 可同时得到四个通道
请求目录均值   → 默认一次  → 完整输入目录 → 一张均值图
```

```text
6000 × 4000 FITS → 降采样一次 → 3000 × 2000
                                ↓
                            Multiply A → 展示图（Strong）
                                ↓ 传递乘法 A 结果
                             Multiply B → 展示图（Normal）
```

源文件按全局倍率准备一次。裁剪、旋转和重采样仍依算法改变几何。Average 需要整组时必须准备所有参与帧，不可只用浏览过的几张。

### 从请求到取图

```mermaid
flowchart TD
    A[展开预览、Live、主动刷新或 Agent 请求] --> B[定位画布、节点、端口及所选帧]
    B --> C{当前计算结果是否有效}
    C -->|是| G[复用有效计算帧或文件]
    C -->|否| D[按默认规则或显式策略准备所需帧并复用上游]
    D --> E[用全局倍率准备缺失输入并执行节点算法]
    E --> F{输入与参数仍匹配本次请求}
    F -->|否| X[舍弃过期结果，不覆盖当前图]
    F -->|是| H[发布本轮计算结果]
    H --> G
    G --> I[下游算法直接取用]
    G --> J[按显示设置复用或生成 PNG]
    J --> K[前端显示或 MCP 返回图像]
```

以下表格假定三段计算都已经缓存。失效只影响接下来的读取，没有受影响的 Live 目标或其他请求时连续调参只标记失效。

| 用户或 Agent 操作 | 文件源 | 乘法 A | 乘法 B | 下次请求乘法 B 图 |
| --- | --- | --- | --- | --- |
| 改乘数 A | 复用 | 失效 | 失效 | 从乘法 A 开始 |
| 改乘法 B 参数 | 复用 | 复用 | 失效 | 只算乘法 B |
| 改显示拉伸 | 复用 | 复用 | 复用 | 仅渲染所选展示图 |
| 移动节点或改标题 | 复用 | 复用 | 复用 | 不重新计算 |
| 改全局倍率或更换源文件 | 失效 | 失效 | 失效 | 从源图开始 |

## 结果复用与过期处理

### 单 Live 预览

**Q9.5 已确认 B。** 每张画布允许零个或一个自动跟随变化的节点，支持预览的节点可同时展开。打开另一个 Live 时，旧节点回到手动模式，保留其展开状态。

| 请求来源 | 何时产生 | 新请求如何影响已有请求 |
| --- | --- | --- |
| 首次展开 Preview | 用户第一次展开该预览时，自动请求当前来源和帧一次。Live 默认关闭 | 命中有效缓存则复用，相同计算进行中则共享。保持其他节点的 Live 选择 |
| 前端 Live | 开启时取当前选定的来源和帧，相关参数或上游改变后防抖刷新 | 同一个 Live 视图仅保留最新待算请求 |
| 手动刷新 | 用户点击某个节点的刷新按钮 | 立即查询缓存或请求计算，保持 Live 选择 |
| Agent | 主动调用 node_preview 或 node_compare | 独立指定端口与帧，可同时请求不同目标。结果和请求关联，保持用户的查看选择 |

```mermaid
flowchart TD
    A[用户或 Agent 改变参数] --> B[立即显示参数并标记受影响结果失效]
    B --> C{当前 Live 所选数据受影响吗}
    C -->|否| D[等待明确的取图请求]
    C -->|是| E[重新计时并合并连续修改]
    E --> F[请求最新版本]
    G[首次展开、手动刷新或 Agent 取图] --> F
    F --> H{相同计算已有有效结果或正在执行吗}
    H -->|有结果| I[复用结果]
    H -->|正在执行| J[加入已有请求]
    H -->|没有| K[按输入依赖与可用资源执行]
    J --> L[按请求分发有效结果]
    K --> L
    I --> L
```

**示例。** FolderSource → Batch Multiply A → Batch Multiply B → Batch Multiply C，用户在 Multiply C 查看输出第 32 帧。修改 Multiply A 的系数时，复用源图并按需计算第 32 帧的后三段。若 Agent 同时请求同版 Multiply A 第 32 帧，共用该步计算。Agent 请求第 8 帧或无关分支时单独处理。用户改为在 Multiply A 开启 Live 后，撤销 Multiply C 的自动刷新需求，仍有读者的 Multiply A 计算继续。

**过期计算。** 及时移除已失效的需求。无消费者且软件支持中止时优先取消。无法中止时允许旧工作结束，在资源可用时计算最后一次修改。晚到结果不能替换新图或参与新一轮 best 判断。若 Agent 请求对应的参数已过期，应反馈状态，不用新版本冒充旧版本。

**已确认。** 生成组件时不取图。首次展开由前端发起一次请求，随后保持手动模式，直至用户开启 Live。

**关闭视图已确认。** 节点内展开的 Preview 与对应的 Inspector 共用 Live。仍有一处打开时保留原开关状态。最后一处收起或关闭时自动关闭该节点的 Live，撤销待触发的自动刷新，释放该目标的 Live 请求。其他读者仍需要的计算继续。重新展开时按需取图，须由用户再次开启 Live。

**切换工作流标签已确认。** 切到后台时保留该画布的 Live 目标、来源和选帧，暂停自动计算。清除待触发的刷新，只释放该画布的 Live 读取需求。用户切回时自动恢复原先开启的 Live，结果有效则直接复用，失效或缺失时只请求当前所选帧的最新版本。手动模式保持关闭。切换标签导致的界面卸载不算用户关闭最后一个视图。

**待测细节。** 防抖时长和实际并发度待测。同节点多组参数同时搜索仍需另行设计。

## 路径、版本和容量

```text
.astrophoto/runtime/cache/tab-001/node-12/
├── preview/
│   ├── input/                         仅在本节点需要自行准备输入时创建
│   │   └── image/<source-key>/
│   │       ├── image.fit
│   │       └── meta.json
│   ├── current/output/frame-032/
│   │   └── ref.json                   当前候选 → v003
│   ├── best/output/result/frame-032/
│   │   └── ref.json                   当前最佳 → v002
│   └── data/                          每个版本保存一份图像与 meta.json
│       ├── v002/output/result/frame-032/image.fit
│       └── v003/output/result/frame-032/image.fit
└── execution/
    ├── current/ref.json               → run-001，最近一次成功发布
    └── data/
        ├── run-001/result/image.fit   已发布，下游只读
        └── run-002/result/image.fit   本轮暂存，未发布
```

```text
runtime/cache/
└── tab-001/
    └── node-12/
        └── preview/data/v002/
            └── output/
                ├── red/
                │   ├── <frame-id-001>/
                │   │   ├── image.fit
                │   │   └── meta.json
                │   └── <frame-id-032>/
                │       ├── image.fit
                │       └── meta.json
                ├── green_1/
                ├── green_2/
                └── blue/
```

计算结果元数据示例。多输入时还要记录每个角色和实际依赖的来源修订，整组计算保留成员信息。

```json
{
  "node_type": "TestMultiplyPixels",
  "bin": 2,
  "parameters": {"factor": 2.0},
  "input_revision": "abc123",
  "result_revision": "def456",
  "width": 3000,
  "height": 2000
}
```

### 调参预览的 current 与 best

**Q11 已确认。** Preview 文件层保留两类结果，供模型在同一次请求内比较最佳图和当前候选。版本引用方案 B 已确认，字段和文件名为示例。

- `current` 交付当前草稿参数对应的最新有效结果。调参后标为待计算，新图完成并核对版本后再发布。旧任务晚到、失败或取消时保留最佳记录，旧候选不能代表本轮。
- `best` 仅指向当前最佳。两种角色各用 ref.json 定位版本。每版在 data 中保存一份图像与 meta.json，记录参数快照、来源、上游修订、端口、帧、倍率及显示所需元数据。
- 比较组固定画布节点、输出端口、源帧或参与帧集合及上游修订。多帧沿用 `output/<port>/<frame-id>/`，例如 `best/output/red/frame-id-032/ref.json` 指向 v002，已落盘的像素位于 `data/v002/output/red/frame-id-032/image.fit`。跨源或倍率改变时先重建可比基准。单帧胜出只代表该比较组。
- 内存中优先保留当前比较所需的两张计算图或显示图。候选胜出时先固定不可变版本，再移动最佳指针。两者同版时可共享只读缓冲。后续覆盖 current 不得破坏历史版本。每次比较提交后立即检查：失去全部引用的旧版本连同参数、计算图和显示图一起回收。
- 候选落败时，画布仍显示该候选，current 暂时引用它。下次修改使其失效或收尾恢复最佳时，立即释放该引用并回收无人使用的版本。普通下游沿用当前有效结果。恢复最佳参数需明确写回草稿并更新预览，正式运行和持久保存仍分别触发。首期保留的最佳结果在当前标签内有效。临时容量见 Q23.3。

### 循环结束后只保留最佳

按调参循环成功收尾后，下面以节点 12、result、frame-032 为例。current 与 best 都指向 v002，v002 的 meta.json 保存胜出参数。目录示例只列当前比较组。

```text
preview/
├── current/output/frame-032/ref.json              → v002
├── best/output/result/frame-032/ref.json          → v002
└── data/v002/output/result/frame-032/
    ├── image.fit
    └── meta.json                                  factor=3.0
```

- 清理本轮其他参数快照、暂存索引、计算帧与显示图。先解除本组对旧版本的引用，最后一个读者或共享端口释放后才回收实际数据。清理失败可按版本重试。
- 只操作本轮所属的节点、比较组和版本。保留其他帧、其他端口仍在使用的结果、共享输入、正式 outputs、素材原件、已保存工作流与用户撤销历史。
- 下次循环引用仍有效的最佳结果作为起点。仅保留结果不等于自动继续调参。关闭标签按 D4 回收。

### 预览内存缓存

单 Live限定前端自动刷新目标。Core 以计算依赖合并同一请求。前端、Agent 和依赖该帧的下游分别持有读取需求，最后一个需求释放后才可取消共享计算。不同端口若来自同一次算法调用，可共享计算，再按各自输出和显示设置分发。

**缓存 D1–D4 已确认。** Compute Cache 维护算法帧，Display Cache 维护编码图，版本管理维护 current 与 best 两个引用。本期只预留 Feedback 声明。

由 Core 持有每个画布节点的 current 与最佳版本索引，整套扩展共享按字节计量的 RAM 预算。current、最佳记录和下游可引用同一个只读结果。新算法版本单独写入，检查成功后再切换引用。文件版本目录和元数据由节点结果存储管理，磁盘空间计入现有共享配额。

**Q23.1 已选 C，自动预算与手动上限。** 计算帧和展示图共用一个上限。所有画布、节点、前端和 Agent 请求共用这份额度，不预分配。按缓存实际持有的字节计量，同一缓冲被 current、best 和下游共享时只计一次。外部软件的算法内存不计入此额度，但会影响系统可用内存。

- 默认自动估算上限，用户可手动指定。两种模式都检查系统可用内存，预算仍有余量时也可因内存压力主动回收。讨论中的物理内存 20% 仅为例子，自动比例和压力阈值待实测。
- 申请新缓存 → 检查可用内存及加入后的总量 → 有压力或将超额时先回收闲置缓存 → 重新判断能否驻留。回收 RAM 副本不撤销有效版本引用，不能丢弃仍需比较的唯一结果。临时落盘见 Q23.3。
- **Q23.2 首期选 A，统一 LRU。** 新条目和再次命中的条目视为最近使用。计算帧和展示图跨画布按最后访问时间统一排序，从最久未访问的可回收项开始，释放到满足需求即止。不按类型分级或计算重建成本。

| 操作 | RAM | 磁盘 |
| --- | --- | --- |
| 同一画面重复请求 | 优先复用已编码显示图，其次重用计算帧 | 仅当缺少必要数据时读取有效文件 |
| 算法参数改变 | 新一轮申请独立缓冲，保护比较中的旧图 | 文件型算法使用 Core 分配的工作路径 |
| 当前候选获胜 | 共享只读引用 | 复用有效文件，或为纯内存最佳结果写一份保真快照，再更新最佳索引 |
| 内存回收 | 跳过仍在读写或比较的缓冲，以及仅存于内存且必须保留的结果 | current、best 已有有效保真副本时，其闲置 RAM 副本也按 LRU 淘汰，版本引用不变 |
| 关闭标签 | 停止新请求并等待在用数据释放 | 回收该标签的预览和历史，跨会话保存另行设计 |

1. **计算帧。** 进程内算法可复用只读像素缓冲和必要的 FITS 元数据。缓存按来源修订、算法和参数、倍率、端口、帧标识区分。命中时直接引用。显示拉伸属于展示分支。
2. **显示图。** 按结果修订、来源帧、显示拉伸、通道联动、区域和目标尺寸缓存已编码图像。完全相同的请求复用字节。快速变化的实时取景只保留最新展示版本。缩略图按显示需求缩小，正式结果保持原尺寸。
3. **软件边界。** 对要求 IMAGE_PATH 的算法，Core 复用现有文件，内存帧第一次被路径消费者需要时再写出适合本轮计算的 FITS。输出路径由 Core 注入。Q23.4 首期选 A。Core 可在 RAM 复用解码像素和展示图，调用图像 Backend 时仍传本轮文件或目录的绝对路径。数组接口延期，缓存预算和阈值按验证清单实测。
4. **资源。** 失去全部引用的旧版本仍按 D4 立即回收，无须等待 LRU。若无可释放空间，可按需落盘、延后计算或明确报告资源不足。用户拍摄原件和正式录像走可靠存储。

**文件发布示例。** 若 v002 已落盘，候选获胜时 best 和 current 的 ref.json 都指向 v002，像素只存一份。下一轮 v003 完成后只更新 current。新结果发布前核对版本和文件有效性。纯内存候选的引用先留在内存，切换时撤销过期磁盘引用。需要保存最佳快照时先确保数据可读，再更新索引。旧版本没有角色引用且最后一个读者释放后方可回收。

**Q23.3 已选 B，磁盘生命周期与全局上限。** 所有画布共用用户可配置的磁盘缓存配额，按实际文件计量，多个引用只计一次。节点与调参循环不另分配额度。50 GiB 仅为示例，默认值待实测。

写入将超额或磁盘空间不足时，跨画布按磁盘文件最后访问时间从旧到新回收闲置文件，满足需求即停。跳过读写中的文件、下游仍需的路径及 current、best 必须保留的副本。若仍无法写入，停止本次写入，说明所需空间、剩余额度与磁盘可用空间，保留原有效版本。

**标签生命周期。** 保存工作流只保存草稿及参数。切换到另一个标签时保留原标签的历史。关闭原标签时停止接收该标签的新请求，等待读者退出后清理。重新打开时重新建立基准。删除节点时释放该节点的引用，最后一个使用者退出后清理。异常退出后，下次启动只清理确认已失效的临时缓存。用户原件及显式保存的成果由业务存储管理。

## 版本样例与并行边界

```text
tab-001/node-12/preview/
├── current/output/frame-id-032/ref.json       → v003（四个端口共用）
├── best/output/red/frame-id-032/ref.json      → v002
└── data/
    ├── v002/output/red/frame-id-032/          image.fit + meta.json
    └── v003/output/red/frame-id-032/          image.fit + meta.json
```

两角色可指向同一份数据。纯内存版本不写悬空文件引用。每轮先解除无用引用，最后一个使用者释放后立即回收。配额不足时优先淘汰其他闲置项，无法写入则报告所需空间、剩余额度与磁盘可用量。不得清掉唯一有效副本。


## 验收场景

| 场景 | 操作 | 验收预期 |
| --- | --- | --- |
| S4 源头缩小 | 6000 × 4000 经过两个不改尺寸的处理节点，切三档显示，再正式运行 | 预览两段都是 3000 × 2000，正式从原图开始。切显示不重算算法，核对像素及适用的方向、CFA、WCS |
| S5、S13 复用 | 三节点链只改中间参数，先不请求，再请求中间和末端，移动节点后重复取图 | 初次只失效，依次按需计算。上游与无关分支不重跑。相同展示复用 PNG，源路径内容被替换时失效 |
| S5、S6 竞争 | 前端和 Agent 请求同帧，关闭 Live 后改参数，令旧图晚到 | 同版算法只算一次，仍有读者时继续。过期图不显示、不晋升 best。独立请求不改用户选择 |
| S6、S7 多帧 | 四路分解第 32 帧、缺帧后的另一端口、整目录求均值分别取图 | 逐帧只准备对应源帧。求均值准备全部参与帧。缺帧不得用相邻图替代 |
| S5、S11 资源压力 | 跨标签访问 A、B、A 后只需释放一项，交换计算图与展示图类型，分别压低 RAM 和磁盘额度 | 闲置 B 先释放。在用文件、唯一最佳副本受保护。未到手动上限但系统紧张时仍回收 |
| S11 版本与恢复 | 模拟胜出、落败、快照失败、延迟读者、关闭重开和异常退出 | 结束后当前组只保留胜者，失败仍有可恢复基准。重开不沿用旧组，其他标签、原件、正式结果完好 |

- 向组件层、MCP 交付取图状态、比较组和读者释放约定。Closure 收集计算与编码次数、命中时读写量、峰值、清理前后目录及图像对应关系。预算与防抖数值留待实测，调研计时不作为性能门槛。

[取图与失效](../02-flows/02-node-preview.md#从请求到取图) · [缓存及目录](../03-engineering/04-preview.md) · [内存和磁盘调研](../evidence/disk-memory-cache-survey.md)
