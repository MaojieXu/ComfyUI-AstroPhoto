# Core 声明式节点与 Preview 重构

> 合并前的历史记录。仅调整文档导航。当前决策与验收以[统一设计日志](../../log.md)为准。文中旧路径和“当前”均指记录当时。

## 当前状态

- 设计详图：[目录树与 meta.json](#预览目录与文件内容) · [取图与失效流程](#从请求到取图) · [节点声明](#节点声明与-scope-接口示例) · [多图交互](#前端多图交互草图) · [实时来源](#软件扩展和实时来源的演进示例)。另见[跨 Feature 总览](design-01-confirmed.md)。
- 活动，规划中。用户已确认恢复[节点接口与扩展注册层重设计](registration.md)，本记录统一负责其需求、实施和验收。旧记录供追溯，不开第四条实施线。
- [后端与 MCP](../../../../../completed/refactor/2026-12-12_后端架构精简与MCP深度整合/log.md)负责公共服务边界，[Workflow](workflow.md)负责画布操作与反馈流程。当前仅整理范围，未改代码、未验收。
- 初次探查基线 `acb0d039`。当时静态核对发现 `src/astrophoto_software/siril/nodes/` 有 64 个文件导入旧声明，`src/astrophoto_software/siril/registry.py` 包装 AutoStretch 和 Asinh 两个公共声明。后端已完成 Step 09，路径、脚本和数量需在实施前复核。

## 当前需求

- R1 统一 Core 和 Software 的声明、登记与装配，让新增节点易于注册。迁移 Siril 旧声明，保留软件特有的算法和命令知识。继承旧 R1–R5，未定项见下表。
- R2（D10、D11）Core 按声明准备预览输入、调用节点原生算法、管理缓存和最终展示。前端和 Agent 共享有效结果。Siril 旧专用 Preview 计划移除，替换前核对现有能力，不能误删正式处理算法。Core 文件预览保持独立。
- R3（D12）全局统一预览计算倍率，默认 1/2，取消节点独立计算倍率。各节点可独立选择显示拉伸。正式执行始终使用全分辨率输入。
- R4（D13）参数变更只使受影响的缓存失效。用户展开预览、主动刷新或 Agent 请求图像时，按需计算所需路径。
- R5 节点通过可扩展的 `scope` 声明计算一个结果需要哪些输入帧。正式执行与 Preview 复用该策略。首期由 Core 提供 `frame` 和 `sequence`。

## 方案与决策

### 节点声明与注册承接

现有公共入口为 `src/astrophoto/workflow/node_definition.py` 和 `src/astrophoto/workflow/preview/definition.py`。旧记录的 Q1–Q5 均已转入本记录，恢复记录不等于批准原候选方案。

| 旧项 | 本记录负责核对的事项 | 处理状态与验收 |
| --- | --- | --- |
| R1、Q1 | 分组登记由独立模块、注册表还是 Bundle 持有 | 待设计，S1 核对新增节点操作 |
| R5、Q2 | 显式单点登记与自动发现的取舍 | 待定，保留现有行为作为基线，S1、S3 |
| R2、Q3 | Siril 命令绑定由节点模块还是分组持有 | 待设计，公共声明避免引入软件专有字段，S2 |
| R2、Q4 | 全部旧声明迁移的批次和试点范围 | 单轨目标保留，迁移顺序待定，S2 |
| R3、Q5 | 新增 Siril 节点最多改 3 个文件、Core 最多 2 个，零人工同步清单 | 旧提案的候选指标，尚未确认，S1 |
| R4、旧 S3/S4 | 既有工作流可用，注册、资源和派生物一致 | 沿用验收基线，逐项核对差异，S3 |

### 预览声明方案 C（R2，已确认）

- 在现有输入、输出端口用 `preview=True` 标记可预览能力。节点级 `Preview` 补充选区、取样点等特殊交互。普通节点只标记端口，无须增加专用预览输出或改变原有连线。
- Core 负责预览调度、本地缓存与展示。端口声明描述能力，运行时实际输出可能包含多张图片。多端口和单端口多图可以同时出现。
- 选图方案待确认。建议先定位端口，再从该端口选择图像。用已有文件夹预览的按图缓存作为起点，区分逐帧算法与依赖整组输入的算法。选择查看哪一帧不改变下游输入集合。

### 节点计算范围 Scope（R5，已确认）

- `frame` 按帧独立计算。批量降噪可输出多张图片，预览其中一张时只需处理对应帧及其必要上游。正式执行仍可逐帧处理整批。
- `sequence` 依赖完整的输入序列。叠加即使只输出一张图片，预览也要使用整组参与叠加的帧。全局预览倍率只改变像素分辨率。
- 端口的 `preview=True` 决定能否预览，节点的 `scope` 决定计算依赖。不能从端口类型、图片数量或当前选中的预览帧推断计算范围。
- Software Extension 可按统一接口提供新策略，无须改动已有节点声明。接口签名待设计。参考帧依赖、增量叠加仅作后续扩展示例。
- N.I.N.A.、ASIAIR 等接入留待后续。持续连接由对应扩展管理，实时数据来源和事件调度是否需要单独的 `live` 策略待接入时评估。
- 扩展按自身能力接入本地文件、外部程序、插件或网络服务。持续获取新图与一次节点计算分开管理。未来实时来源需要区分固定观察某一帧和跟随最新帧。首期不引入流端口或实时调度器。

### 预览数据流

以全局 1/2 倍率和不改变尺寸的两个节点为例。

```text
6000 × 4000 FITS → 降采样一次 → 3000 × 2000
                                ↓
                            Denoise → 展示图（Strong）
                                ↓ 传递降噪结果
                             Deblur → 展示图（Normal）
```

- D10 优先复用 Core Preview。缺少预览能力时按需执行必要节点，不能默认运行整条工作流及保存节点。带外部副作用的节点须明确执行边界。
- D11 传递算法结果，显示分支中的 none、normal、strong 仅改变展示。切换显示参数不重复运行算法。缩小图像会影响噪声和星点尺度，最终效果需正式执行核对。
- D12 每个源按全局倍率准备一次，不沿链重复降采样。取消旧的逐节点倍率、继承与冲突协调提案。裁剪、旋转、重采样等算法本身的尺寸变化及多输入对齐校验仍有效。
- D13 输入、算法参数或全局倍率发生变化后，不返回旧图冒充新结果。请求下游时复用有效上游，跳过无关分支。已展开窗口是否持续自动刷新及连续编辑如何合并待设计。
- 复用 `.astrophoto/runtime/cache`。当前文件预览按文件缓存降采样 FITS，再渲染 PNG。计划让前端和 Agent 共用有效结果，下游读取未做展示拉伸的算法结果。缓存失效示例及待定策略见[总览](design-01-confirmed.md#预览计算范围与缓存)。
- 待核对 `src/frontend/src/node_components/preview/FileNodePreview.tsx` 的倍率覆盖、`src/astrophoto/workflow/preview/file_cache.py` 的线性缓存，以及 `src/astrophoto_software/siril/frontend/index.ts` 对 AutoStretch 的专用检查。旧前端设置和服务移除时机由本记录统一管理。

### 预览目录与文件内容

**当前源码**。根目录来自 `src/astrophoto/storage/node_results.py`。画布标签的文件预览、正式工作流结果和显式结果令牌各有自己的位置。以下列出相关分支，尖括号表示占位符。

```text
.astrophoto/runtime/cache/
├── tab-<标签 UUID>/
│   └── node-<完整节点执行身份>/
│       └── preview/input/<端口>/<源路径的 12 位摘要>/
│           ├── image.fit             按倍率准备的线性图像
│           └── meta.json             source、factor、bytes
├── wf-<工作流身份>/node-<完整节点执行身份>/
│   └── outputs/<端口>/               正式处理结果，供下游使用
└── explicit/<令牌>/                  显式指定结果的作用域
```

`file_cache.input_frame` 在内存索引中核对源路径、文件指纹和倍率，并检查缓存文件是否有效。磁盘 `meta.json` 用于说明内容。当前每个输入端口保留最近查看的 8 个文件。删除节点、关闭标签或页面连接退出会触发相应缓存回收；使用中的文件等读取结束再清理。已保存的工作流不包含这些临时目录。

**多端口多帧输出设计示例**。用户指定保留的目录树如下。以 CFA 分解为例，节点 12 的四个端口各可提供 100 张图。这里只展开红色端口已经查看的第 1 和第 32 帧。`tab-001` 是便于阅读的标签简写。

```text
runtime/cache/
└── tab-001/
    └── node-12/
        └── preview/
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

**单图链的布局示例**。每个节点保留自己产生的计算结果。建议下游直接读取有效上游结果，省去每条连线复制一份 FITS 的开销。实际文件命名、单图是否省略帧目录、共享期间的回收方式与输出容量上限待定。

```text
runtime/cache/tab-001/
├── node-1/preview/output/file_path/    FileSource，原图降采样一次
│   ├── image.fit
│   └── meta.json
├── node-2/preview/output/result/       Denoise，读取节点 1 的 FITS
│   ├── image.fit
│   └── meta.json
└── node-3/preview/output/result/       Deblur，读取节点 2 的 FITS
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

### 从请求到取图

```mermaid
flowchart TD
    A[展开预览、主动刷新或 Agent 请求] --> B[定位画布、节点、端口及所选帧]
    B --> C{当前计算结果是否有效}
    C -->|是| G[读取缓存 FITS]
    C -->|否| D[按 scope 确定所需帧并复用有效上游]
    D --> E[用全局倍率准备缺失输入并执行节点算法]
    E --> F{输入与参数仍匹配本次请求}
    F -->|否| X[舍弃过期结果，不覆盖当前图]
    F -->|是| H[发布本轮计算结果]
    H --> G
    G --> I[下游算法直接取用]
    G --> J[按 none、normal 或 strong 渲染 PNG]
    J --> K[前端显示或 MCP 返回图像]
```

以下表格假定三段计算都已经缓存。失效只影响接下来的读取，关闭预览时连续调参不触发计算。

| 用户或 Agent 操作 | 文件源 | 降噪 | 反卷积 | 下次请求反卷积图 |
| --- | --- | --- | --- | --- |
| 改降噪强度 | 复用 | 失效 | 失效 | 从降噪开始 |
| 改反卷积参数 | 复用 | 复用 | 失效 | 只算反卷积 |
| 改显示拉伸 | 复用 | 复用 | 复用 | 仅渲染所选展示图 |
| 移动节点或改标题 | 复用 | 复用 | 复用 | 不重新计算 |
| 改全局倍率或更换源文件 | 失效 | 失效 | 失效 | 从源图开始 |

### 节点声明与 Scope 接口示例

当前源码由 `workflow/node_definition.py` 的 `NodeDefinition.preview` 绑定 `workflow/preview/definition.py` 的 `Preview.input/output/both/files`。例如 `src/astrophoto/nodes/folder_source.py` 使用 `Preview.files("source", port="folder_path", cache_input="source", ...)`。

下列 Python 示意已确认的职责划分。构造函数、类名和算法名是设计样例。实施时由 AstroPhoto 解析预览声明，核对生成的 ComfyUI V3 端口和已有连线。

```python
DENOISE = NodeDefinition(
    node_id="AstroPhotoDenoise",
    inputs=(Input("image", "IMAGE_PATH", preview=True),),
    outputs=(Output("result", "IMAGE_PATH", preview=True),),
    parameters=(Input("strength", "Float", default=0.35),),
    scope=FrameScope(),
    backend=denoise,
)

CFA_SPLIT = NodeDefinition(
    node_id="AstroPhotoCFASplit",
    inputs=(Input("frames", "FOLDER_PATH", preview=True),),
    outputs=(
        Output("red", "FOLDER_PATH", preview=True),
        Output("green_1", "FOLDER_PATH", preview=True),
        Output("green_2", "FOLDER_PATH", preview=True),
        Output("blue", "FOLDER_PATH", preview=True),
    ),
    scope=FrameScope(),
    backend=split_cfa,
)

STACK = NodeDefinition(
    node_id="AstroPhotoStack",
    inputs=(Input("frames", "FOLDER_PATH", preview=True),),
    outputs=(Output("result", "IMAGE_PATH", preview=True),),
    scope=SequenceScope(),
    backend=stack,
)
```

- 特殊交互可以在节点上另加 `preview=Preview(rectangle="crop_region")`，让用户框选区域后写回声明的参数。取样点同理。普通降噪无需声明选区。
- 同样接收 100 帧，示例 CFA 分解查看 `red` 的第 32 帧只依赖第 32 张源图。一次算法可能同时产出该帧的四个通道。叠加查看唯一输出时需要所有参与叠加的帧。端口数量、图像数量和计算依赖分别判断。
- `IMAGE_PATH` 常见于单图，`FOLDER_PATH` 可展开为图像集合。未来原生 `IMAGE` 批次也可按实际可用帧提供选择。是否新增类型或数量字段待定。

### 前端多图交互草图

现有 `src/frontend/src/node_components/preview/inputFiles.ts` 解析路径与目录，`FileNodePreview.tsx` 维护候选文件和选中项。以下为多端口扩展示意，布局与具体控件尚待确认。

```text
┌────────────────────────────────────┐
│ CFA Split · node 12                │
│ Output    [ Red               ▾ ]  │
│ Image     [ Light_0032.fit    ▾ ]  │
│ ┌────────────────────────────────┐ │
│ │       red / frame-id-032       │ │
│ │          Preview PNG           │ │
│ └────────────────────────────────┘ │
│        ◀       32 / 100      ▶     │
│ Stretch  [None | Normal | Strong]  │
└────────────────────────────────────┘
```

建议只有一个端口时省去端口选择，只有一张图时省去翻页。空集合应让用户知道暂无可用图片。第 32 张在当前列表中的下标是 31；若某一帧失败使序号变化，输入输出对照需核对帧身份。详见 [Agent 取图示例](workflow.md#多图检查与取图示例)。

### 软件扩展和实时来源的演进示例

```text
Software Extension                 Core                         使用方
├─ 本地文件、目录 ───────────────┐
├─ N.I.N.A. 插件事件（候选）────┼→ 已就绪的帧 → 节点与 Scope → 计算缓存 → 前端 / MCP
└─ ASIAIR 文件交付（候选）──────┘                  ↑
                                  软件算法适配，如 Siril、PixInsight
```

未来拍摄场景示例。扩展持有连接，收到新图并确认可读后，读取最新帧 → 校准 → 配准 → 增量叠加 → 按需预览。质量分析可从校准结果分支读取。若 Agent 固定第 32 帧调参，第 33 帧到达时，跟随最新帧的视图可前进，固定对照仍使用第 32 帧。原件独立保存，缓存回收不删除原件。

| 扩展方向 | 数据依赖及示例 | 状态 |
| --- | --- | --- |
| 参考帧 | 配准读取目标帧和参考帧 | 后续候选 |
| 增量 | `scope=NINAIncrementalScope()` 可利用上一轮累计结果与新增帧 | 示例名称，待独立设计 |
| 持续来源 | `Output("frames", "IMAGE_STREAM", preview=True)`，可选择最新帧或固定帧 | 候选；连接、单次读取与事件触发调度各有独立生命周期 |

以上不预设软件已提供远程控制接口。接入方式、是否引入 `live`、如何触发工作流留待对应软件 Feature 核实。

## 验收场景

以下均未执行。自动化、真实软件、真实宿主与用户界面确认分开记录。

### S1：注册成本（R1，旧 S1）

分别登记一个 Core 节点和一个 Siril 节点，记录手改文件和生成文件，核对分组、顺序与重复登记。以实测对照最终确认的指标。

### S2：消除双轨（R1，旧 S2）

从宿主装配入口枚举所有节点，核对旧声明、包装器、导入和发行引用均已退出，软件算法仍能通过公共声明调用。

### S3：契约及派生一致性（R1，旧 S3、S4）

对照迁移前后节点 ID、端口顺序、类型、默认值和分组，加载既有工作流，核对连线与执行。检查翻译、Schema、文档、测试映射和发行清单，解释每项差异。

### S4：处理和展示分离（R2、R3）

使用示例链，切换 Denoise 三种显示拉伸。Deblur 输入及两节点算法调用次数不随显示变化。以 1/2 预览时两节点均处理 3000 × 2000，正式执行从 6000 × 4000 输入开始。关闭 Siril 后 Core 源文件仍可预览。

### S5：按需刷新和 Agent 反馈（R2–R4）

关闭预览后连续调参，不应触发计算。仅请求 Deblur 时验证必要上游执行、无关分支不执行、再次请求命中缓存。改变全局倍率或快速切换参数时核对结果归属、过期结果丢弃和前端与 MCP 的一致性。对不支持预览的节点验证按需执行范围。

### S6：端口声明与多图输出（R2、R4）

分别核对普通端口与附带选区交互的节点，验证原有端口顺序和连接可用。覆盖单端口多图、多端口各含多图、空集合和部分帧处理失败。按选定方案核对前端与 Agent 取得同一目标帧，切换所看图片不改变正式执行输入。多图细则待确认，未执行。

### S7：计算范围与扩展（R2–R5）

对同一批输入分别请求单帧降噪预览和整组叠加预览，核对实际参与计算的帧及缓存复用情况。正式执行时验证输入帧范围及全分辨率处理。用测试扩展验证新策略可接入，已有节点声明保持可用。未执行。

## 影响文件

- 2026-12-12｜修改｜`.agents/features/active/refactor/2026-12-12_Core声明式节点与Preview重构/log.md`｜补入输入和输出目录树、元数据样例、声明接口、预览流程、失效表及多图与实时来源草图。
- 2026-12-12｜新增｜`.agents/features/active/refactor/2026-12-12_Core声明式节点与Preview重构/log.md`｜记录承接、决策和验收。
- 2026-12-12｜修改｜`.agents/features/active/refactor/2026-12-12_Core声明式节点与Preview重构/log.md`｜记录端口预览声明、单端口多图与 S6 验收。
- 2026-12-12｜修改｜`.agents/features/active/refactor/2026-12-12_Core声明式节点与Preview重构/log.md`｜记录 Scope 的首期范围、扩展边界与 S7 验收。
- 2026-12-12｜修改｜`.agents/features/active/refactor/2026-12-12_Core声明式节点与Preview重构/log.md`｜关联跨 Feature 总览，补充缓存复用、实时来源边界及历史基线说明。
- 2026-12-12｜恢复并更新｜`.agents/features/paused/refactor/2026-12-11_节点接口与扩展注册层重设计/log.md` → `.agents/features/active/refactor/2026-12-11_节点接口与扩展注册层重设计/log.md`｜保留历史，建立双向链接。

## 关键变化

- 2026-12-12 按用户要求保留具体设计示例。目录与接口示例用于解释需求，命名、容量和实时兼容细节按各节标注继续核实。
- 2026-12-12 用户确认 D14 拆分三个 Feature，并指定第三个统一承接旧记录。节点接口、注册、Siril 迁移和 Preview 的实施与验收在此跟踪。
- 2026-12-12 用户确认预览声明方案 C，并指出一个输出端口可能包含多张图片。具体选图接口及缓存策略待设计。
- 2026-12-12 用户确认 Scope 属于节点执行策略，Preview 复用。首期只提供 `frame` 与 `sequence`，保留软件扩展接口。
- 2026-12-12 补记本地缓存、跨软件接入与持续来源的决策边界。具体接口、实时采集与增量叠加均未实施。
