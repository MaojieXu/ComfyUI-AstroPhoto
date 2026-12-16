# 03.4 预览、缓存与选帧

[需求与验收](../log.md) · [节点执行与预览流程](../02-flows/02-node-preview.md) · [公共节点定义与执行](02-node-definition.md) · [工作流与 Agent 接口](05-workflow-mcp.md)

[预览目录与文件内容](#预览目录与文件内容) · [接口与缓存](#单节点缓存与声明对象的对应关系) · [节点数据与两种使用方式](#节点数据与两种使用方式) · [多图检查与取图示例](#多图检查与取图示例)

## 预览目录与文件内容

**当前源码**。根目录来自 `src/astrophoto/storage/node_results.py`。画布标签、工作流和显式令牌决定节点目录归属。目录下的分支区分预览与正式结果。以下列出相关分支，尖括号表示占位符。

```text
.astrophoto/runtime/cache/
├── tab-<标签 UUID>/
│   └── node-<完整节点执行身份>/
│       ├── preview/input/<端口>/<源路径的 12 位摘要>/
│       │   ├── image.fit             按倍率准备的线性图像
│       │   └── meta.json             source、factor、bytes
│       ├── outputs/<端口>/            普通正式结果
│       ├── previews/                  现有部分 Siril 展示产物
│       ├── versions/<版本>/           现有部分按版本发布的结果
│       └── working-<随机标识>/        临时准备目录
├── wf-<工作流身份>/node-<完整节点执行身份>/
│   └── outputs/<端口>/               正式处理结果，供下游使用
└── explicit/<令牌>/                  显式指定结果的作用域
```

正式执行的 `src/astrophoto/workflow/execution/inputs.py` 中 `result_scope()` 先识别 `tab:` 或显式 UUID，未指定时使用工作流 ID。前端 `src/frontend/src/host/nodeResultScope.ts` 在能取得标签身份时传入 `tab:`。因此同一个 tab 节点目录可以同时含 Core 预览和正式产物。现有 Siril 单图发布例见 `src/astrophoto_software/siril/processing.py` 的 `publish_frame()`，其实际输出是 `outputs/image_result/result.fit`。下文的 result 是新声明示例。

`file_cache.input_frame` 在内存索引中核对源路径、文件指纹和倍率，并检查缓存文件是否有效。磁盘 `meta.json` 用于说明内容。当前每个输入端口保留最近查看的 8 个文件。删除节点、关闭标签或页面连接退出会触发相应缓存回收；使用中的文件等读取结束再清理。已保存的工作流不包含这些临时目录。

## 单节点缓存与声明对象的对应关系

同一调用的输出按帧共用一个 current 指针，一次提交全部启用端口。best 仍按输出端口和帧保存。查看下游输入可复用上游像素，不能操作其最佳记录。

**Q21 已确认方案 B，Core 显式注入路径型输出的写入目标。** 沿用方案 B。以画布实例 12 为例，声明类型是 `AstroPhotoSirilDenoise`，输出字段 ID 为 `result`。同一画布中的第二个降噪节点拥有自己的实例目录。以下 tab-001 为简写，子图要保留完整执行身份。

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

上图展示调参进行中的暂存状态。纯内存结果的建议见[预览内存缓存](#预览内存缓存)。上游已经交付有效的预览 FITS 时，直接引用上游文件，本节点可省略 preview/input。文件源在正式运行时也可以直接返回用户原始路径。按需创建实际产物，预览缓存与正式中间结果都要遵守节点生命周期。长期保存通过明确的保存或入库操作交付。

| 声明或使用点 | Core 如何解析 | 目录规则 |
| --- | --- | --- |
| `image = Input("image", "IMAGE_PATH", preview=True)` | 沿连线定位上游输出和目标帧。按 Q14 暂选方案 C，以 `ctx[image]` 注入本次可读的绝对路径 | 读取上游路径。只有自行准备预览输入才使用 `preview/input/image/` |
| `result = Output("result", "IMAGE_PATH", preview=True)` | Core 从指定目标收集新生成的 result。预览和正式分别发布 | 预览按 current 引用解析至 `preview/data/<版本>/output/result/<帧>/image.fit` 或对应内存帧，正式为 `execution/data/<run-id>/result/image.fit` |
| `Parameter("strength", ...)` | `ctx[strength]` 读取当前值。影响像素的参数参与缓存有效性判断 | 预览元数据记录本轮取值，参数随工作流草稿保存 |
| `Preview(image, result)` | input 取本轮输入，result 取本轮输出，按展示设置生成 PNG | 组件复用对应文件。前端和 Agent 可独立选图，默认按需渲染 |
| 数值或文本输出 | 返回原生值 | 按需传值，无须建文件夹 |

**文件型输出。** 示例暂用 `ctx.output_path(result)`，也可讨论简写 `ctx[result]`。Core 在调用前分配本轮写入位置，节点可将目标传入软件操作。若软件限定文件名，由节点适配器把生成文件转交该位置。

```python
image = Input("image", "IMAGE_PATH", preview=True)
result = Output("result", "IMAGE_PATH", preview=True)
strength = Parameter("strength", "Float", default=0.35)

def denoise(env, source: str, amount: float, destination: str) -> None:
    env.execute(build_denoise(source, amount, destination))

NODE = NodeDefinition(
    node_id="AstroPhotoSirilDenoise",
    inputs=(image,), outputs=(result,), parameters=(strength,),
    components=(Slider(bind=strength), Preview(image, result, default=result)),
    backend=lambda ctx: denoise(
        ctx.env, ctx[image], ctx[strength], ctx.output_path(result),
    ),
)
```

**Q10.3 正式执行已选 B。** 每个节点只维护最近一次成功的正式结果，不设 best 或可浏览的运行历史。长期保存由显式保存节点或入库操作负责。

1. Core 准备输入和工作目录。`ctx.output_path(result)` 为本轮分配临时绝对路径，算法只操作本轮文件。
2. 返回后 Core 检查结果存在、可读、满足输出类型，并确认请求仍对应当前输入、参数和帧。多端口结果一起核对。成功后发布，再把发布后的路径交给下游。正式执行仅在本轮全部端口符合交付条件后一次切换 `execution/current/ref.json`。失败、取消或过期时仅清理未发布的新目录，保留原引用。首轮失败则没有 current。批量 skip 的交付条件沿用 Q12.4。
3. 切换显示拉伸复用算法 FITS。更改强度 0.35 → 0.45 使节点和相关下游的预览失效，保留上游输入。已有正式结果只代表上次执行，直到新的正式运行成功。新结果发布后，旧目录等最后一个读者释放且不再被引用时回收。

### 文件夹与多端口

```text
node-12/
├── preview/data/v002/output/red/frame-id-032/
│   ├── image.fit
│   └── meta.json
└── execution/data/run-001/
    ├── red/         Light_0001.fit … Light_0100.fit
    ├── green_1/     Light_0001.fit … Light_0100.fit
    ├── green_2/     Light_0001.fit … Light_0100.fit
    └── blue/        Light_0001.fit … Light_0100.fit
```

CFA 按端口 ID 对应四套结果。正式的 `Output("red", "FOLDER_PATH")` 交付 `execution/data/run-001/red/` 的绝对路径，目录中只放交付给下游的文件。预览按源帧标识读取，若一次生成四个通道，可各自缓存该帧。选看一帧不会改变目录的正式交付内容。整组预览若需要目录输入，应准备完整的参与帧集合，缺失时按需补算；不能将零散查看过的帧当作整组。

对于筛选节点，17 张筛选结果需要真正导出到此次独立目录，如 `execution/data/<run-id>/selected/`。交付该次子目录，不让下游扫描各轮结果的父目录。共享磁盘上限按 Q23.3 管理。

### 多端口多帧输出设计示例

**预览结构**。用户指定保留的目录树如下。以 CFA 分解为例，节点 12 的四个端口各可提供 100 张图。这里只展开红色端口已经查看的第 1 和第 32 帧。`tab-001` 是便于阅读的标签简写。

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

**单图链的布局示例**。下图省略单帧层级，每个节点独立解析自己的版本。每个节点保留自己产生的计算结果。**Q10.2 已选 B。** 预览链传预览计算帧，正式链传正式结果。同一输出分给多个下游时，各自的 `ctx[image]` 都取得同一个已发布 FITS 的绝对路径，不为连线复制文件。下游只读输入，新结果写入自己的 `ctx.output_path(result)`。上游发布新版后，旧文件须等最后一个使用者释放且无保留需求时才能回收。实际文件命名、单图是否省略帧目录、默认磁盘容量数值待定。共享文件按 Q23.3 回收。

```text
runtime/cache/tab-001/
├── node-1/preview/data/<版本>/output/file_path/    FileSource，原图降采样一次
│   ├── image.fit
│   └── meta.json
├── node-2/preview/data/<版本>/output/result/       Denoise，读取节点 1 的 FITS
│   ├── image.fit
│   └── meta.json
└── node-3/preview/data/<版本>/output/result/       Deblur，读取节点 2 的 FITS
    ├── image.fit
    └── meta.json
```

节点 2 的 `meta.json` 候选内容如下。`factor=2` 表示宽高各为原来的 1/2。`input_revision` 对应节点 1 的结果；下游可用 `result_revision` 判断所依赖的降噪结果是否改变。多输入和整组处理还须表达全部必要输入，具体字段未定。

```json
{
  "node_type": "AstroPhotoDenoise",
  "factor": 2,
  "parameters": {"strength": 0.35},
  "input_revision": "abc123",
  "result_revision": "def456",
  "width": 3000,
  "height": 2000
}
```

## 调参预览的 current 与 best

**Q11 已确认。** Preview 文件层保留两类结果，供模型在同一次请求内比较最佳图和当前候选。版本引用方案 B 已确认，字段和文件名为示例。[双图交付示例](05-workflow-mcp.md#调参双图比较) · [比较流程](../02-flows/01-workflow.md#调参与正式执行的状态转换)

- `current` 交付当前草稿参数对应的最新有效结果。调参后标为待计算，新图完成并核对版本后再发布。旧任务晚到、失败或取消时保留最佳记录，旧候选不能代表本轮。
- `best` 仅指向当前最佳。两种角色各用 ref.json 定位版本。每版在 data 中保存一份图像与 meta.json，记录参数快照、来源、上游修订、端口、帧、倍率及显示所需元数据。
- 比较组固定画布节点、输出端口、源帧或参与帧集合及上游修订。多帧沿用 `output/<port>/<frame-id>/`，例如 `best/output/red/frame-id-032/ref.json` 指向 v002，已落盘的像素位于 `data/v002/output/red/frame-id-032/image.fit`。跨源或倍率改变时先重建可比基准。单帧胜出只代表该比较组。
- 内存中优先保留当前比较所需的两张计算图或显示图。候选胜出时先固定不可变版本，再移动最佳指针。两者同版时可共享只读缓冲。后续覆盖 current 不得破坏历史版本。每次比较提交后立即检查：失去全部引用的旧版本连同参数、计算图和显示图一起回收。
- 候选落败时，画布仍显示该候选，current 暂时引用它。下次修改使其失效或收尾恢复最佳时，立即释放该引用并回收无人使用的版本。普通下游沿用当前有效结果。恢复最佳参数需明确写回草稿并更新预览，正式运行和持久保存仍分别触发。首期保留的最佳结果在当前标签内有效。临时容量见 Q23.3。

### 循环结束后只保留最佳

按[调参循环](05-workflow-mcp.md#agent-调参循环)成功收尾后，下面以节点 12、result、frame-032 为例。current 与 best 都指向 v002，v002 的 meta.json 保存胜出参数。目录示例只列当前比较组。

```text
preview/
├── current/output/frame-032/ref.json              → v002
├── best/output/result/frame-032/ref.json          → v002
└── data/v002/output/result/frame-032/
    ├── image.fit
    └── meta.json                                  strength=0.45
```

- 清理本轮其他参数快照、暂存索引、计算帧与显示图。先解除本组对旧版本的引用，最后一个读者或共享端口释放后才回收实际数据。清理失败可按版本重试。
- 只操作本轮所属的节点、比较组和版本。保留其他帧、其他端口仍在使用的结果、共享输入、正式 outputs、素材原件、已保存工作流与用户撤销历史。
- 下次循环引用仍有效的最佳结果作为起点。仅保留结果不等于自动继续调参。关闭标签按 D4 回收。

## 预览内存缓存

[单 Live](../02-flows/02-node-preview.md#单-live-预览)限定前端自动刷新目标。Core 以计算依赖合并同一请求。前端、Agent 和依赖该帧的下游分别持有读取需求，最后一个需求释放后才可取消共享计算。不同端口若来自同一次算法调用，可共享计算，再按各自输出和显示设置分发。

**缓存 D1–D4 已确认。** Compute Cache 维护算法帧，Display Cache 维护编码图，版本管理维护 current 与 best 两个引用。Feedback 的运行机制见[延期记录](../deferred/feedback.md)。

参见[产品与源码对照](../evidence/disk-memory-cache-survey.md#1-可借鉴的产品与源码)、[按版本存放的目录方案](../evidence/disk-memory-cache-survey.md#5-current-与-best-的物理存放)与[容量和清理](../evidence/disk-memory-cache-survey.md#6-容量和清理)。上方目录树采用方案 B。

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
3. **软件边界。** 对要求 IMAGE_PATH 的算法，Core 复用现有文件，内存帧第一次被路径消费者需要时再写出适合本轮计算的 FITS。输出路径由 Core 注入。Q23.4 首期选 A。Core 可在 RAM 复用解码像素和展示图，调用图像 Backend 时仍传本轮文件或目录的绝对路径。数组接口延期，缓存预算和阈值按[验证清单](../evidence/disk-memory-cache-survey.md#7-验证清单与待决项)实测。
4. **资源。** 失去全部引用的旧版本仍按 D4 立即回收，无须等待 LRU。若无可释放空间，可按需落盘、延后计算或明确报告资源不足。用户拍摄原件和正式录像走可靠存储。

**文件发布示例。** 若 v002 已落盘，候选获胜时 best 和 current 的 ref.json 都指向 v002，像素只存一份。下一轮 v003 完成后只更新 current。新结果发布前核对版本和文件有效性。纯内存候选的引用先留在内存，切换时撤销过期磁盘引用。需要保存最佳快照时先确保数据可读，再更新索引。旧版本没有角色引用且最后一个读者释放后方可回收。

**Q23.3 已选 B，磁盘生命周期与全局上限。** 所有画布共用用户可配置的磁盘缓存配额，按实际文件计量，多个引用只计一次。节点与调参循环不另分配额度。50 GiB 仅为示例，默认值待实测。

写入将超额或磁盘空间不足时，跨画布按磁盘文件最后访问时间从旧到新回收闲置文件，满足需求即停。跳过读写中的文件、下游仍需的路径及 current、best 必须保留的副本。若仍无法写入，停止本次写入，说明所需空间、剩余额度与磁盘可用空间，保留原有效版本。

**标签生命周期。** 保存工作流只保存草稿及参数。切换到另一个标签时保留原标签的历史。关闭原标签时停止接收该标签的新请求，等待读者退出后清理。重新打开时重新建立基准。删除节点时释放该节点的引用，最后一个使用者退出后清理。异常退出后，下次启动只清理确认已失效的临时缓存。用户原件及显式保存的成果由业务存储管理。

### 局部计时记录

2026-12-13 在本机项目 uv 环境使用固定种子 42 的单通道 3000 × 2000 float32 合成图，均值 0.1、标准差 0.01。预热一轮，交错执行六轮，比较相同 normal 拉伸和 PNG 压缩级别 3。六轮输出字节一致。

| 步骤 | 中位耗时 |
| --- | ---: |
| 单独写一次 FITS，未强制物理刷盘 | 15.91 ms |
| 从刚写好的 FITS 调用 render_cached 到 PNG | 232.49 ms |
| 从 NumPy 数组调用同样的统计、拉伸和 PNG 编码 | 174.92 ms |
| 其中统计和拉伸 | 49.78 ms |
| 其中 PNG 编码 | 124.91 ms |

FITS 分支还包含打开、头部校验、指纹检查和像素格式处理。测试受操作系统文件缓存影响，差值不能直接当作物理磁盘延迟。以上只覆盖显示生成，尚未测量真实相机、软件算法、网络与界面耗时。对应源码为 `workflow/preview/{file_cache,frames,display,stretch}.py`。

## 节点数据与两种使用方式

**R11 已确认。** 组件列表决定前端组织方式，端口的可预览能力独立于组件是否展示该端口。建议共享一份节点定义，每个节点无需重复维护一份 MCP 字段表。以下示例中，用户只在画布上看到降噪结果。

```python
image = Input("image", "IMAGE_PATH", preview=True)
result = Output("result", "IMAGE_PATH", preview=True)
strength = Parameter("strength", "Float", default=0.35)
NODE = NodeDefinition(
    node_id="AstroPhotoSirilDenoise",
    inputs=(image,), outputs=(result,), parameters=(strength,),
    components=(Preview(result),),
    backend=lambda ctx: denoise(ctx.env, ctx[image], ctx[strength], ctx.output_path(result)),
)
```

| Agent 想知道什么 | 从哪里取得 | 示例 |
| --- | --- | --- |
| 这类节点支持什么 | 节点声明 | 强度默认 0.35，输入 image 和输出 result 支持图像预览 |
| 画布上的节点现在是什么情况 | 当前节点实例 | 节点 12 的实际强度为 0.45，输入已确定，本轮结果尚未计算 |
| 这次处理效果如何 | Core 按需返回指定来源与帧的有效结果 | 读取同一帧的输入和强度 0.45 对应的输出。计算未结束时显示实际状态 |

前端与 Agent 可以同时查看不同来源。Agent 请求输入图时，用户仍在查看输出图。预览窗口收起或根本未挂载，也无需先展开组件。在线画布要求继续适用。若期间强度变为 0.52，上一轮的图仍属于 0.45，不能当作 0.52 的结果。

本轮不在节点或端口增加 `analysis`。针对已有业务输出，继续按其声明的类型交付数据。

## 多图检查与取图示例

以下为另一个独立工作流中的 CFA 分解节点。端口和帧对应 [Core 输出缓存目录](#预览目录与文件内容)。Q9.1 已确定单图工具 `node_preview`。**Q9.2 已确认 D。** 首次按当前端口内的零基 index 选取。已知 frame_id 时可直接使用。单图可省略两者。列表位置随排序变化，frame_id 在同一来源的调参及对应通道中保持稳定。标识由 Core 返回，Agent 不从文件名或序号推算。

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

结果包含一个 PNG ImageContent 和对应信息。以下只展示元数据。[Q9.3 自主抽样](05-workflow-mcp.md#多帧抽样)复用此入口，按需分别取图。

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

对照时用来源关系匹配输入与输出。若第 10 帧处理失败，输出列表可能变短，不能直接按相同下标配对。无可用结果时说明缺失或失败状态。[Q9.4 已确认 A](05-workflow-mcp.md#调参双图比较)。多对一结果以同一组输入对应的首次有效输出建立 best，后续比较当前输出与最佳输出，输入条件变化时重新建立基准。
