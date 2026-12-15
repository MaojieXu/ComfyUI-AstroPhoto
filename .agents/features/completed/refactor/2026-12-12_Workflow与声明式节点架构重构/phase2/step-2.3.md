# Step 2.3 · 七个 Core 节点设计与 Python 联调

[阶段概览](plan.md) · [组件与交互](step-2.2.md) · [迁移底稿](../phase1/migration-map.md) · [下一步 · Phase1 Test](../phase1-test/plan.md)

**2026-12-14 · 已实现，隔离联调通过，真实界面待验收。** 用户可以在 100 张图中浏览第 32 张，把第 32 张单独送去处理，也可以勾选 17 张交给批处理。翻页、修改选集、正式运行是三个独立动作。验收使用 Core 与隔离的 Python 样本，全程无需 Siril。下文保留设计示例，实际接口和验证范围见[实施记录](#实施记录)。

[节点与端口](#core-迁移清单) · [共用交互](#声明与交互约定) · [入库回执](#两个入库终点的共同契约) · [预览与正式发布](#只读预览与正式发布) · [开发流程](#开发流程) · [联调样本](#python-样本与隔离边界) · [验收](#测试场景与验收)

## 本步交付

| 本步决定 | 用户确认的行为 | 设计理由 |
| --- | --- | --- |
| Q1 · B | ExtractFile 固定交付单图，ExtractFiles 固定交付目录，选一张也如此 | 选集大小变化不会让下游连线失效，移除旧双输出的条件阻断 |
| Q2 · B | CollectResult 接单图，CollectFolder 接目录，共用导入服务 | 连线决定可选入库类型，两者都能独立回查任务 |
| Q3 · B | Aggregate、ExtractFiles 预览只解析文件集合，正式执行才复制 | 查看第 32 张无需复制整批，正式处理仍能获得跨软件可读的目录 |

```mermaid
flowchart LR
    A[FileSource] -->|单图| C[Aggregate]
    B[FolderSource] -->|目录| C
    C -->|汇集目录| D[ExtractFile]
    C -->|汇集目录| E[ExtractFiles]
    D -->|单图| F[CollectResult]
    E -->|选集目录| G[CollectFolder]
```

上图是生产 Core 的可连线示例。两条入库支路独立，运行包含两个终点的整图可能提交两个任务。只需一次入库时，明确执行相应终点。算法联调另用下文隔离图。

## Core 迁移清单

基线 `6ab61403` 的五个 Core 类型中仅 FileSource 使用新登记。下表列出目标，文件相对 `src/astrophoto/nodes/`。原有五个类型沿用 ID，新增两个类型。旧版双槽图不做兼容，使用新图验收。

| 文件与动作 | 节点 ID | 输入与参数 | 唯一输出或回执 |
| --- | --- | --- | --- |
| 优化 `file_source.py` | [AstroPhotoFileSource](#01--filesource-导入文件) | source · ASTRO_FILE_SOURCE | file_path · IMAGE_PATH，已有引用 |
| 重构 `folder_source.py` | [AstroPhotoFolderSource](#02--foldersource-导入文件夹) | source · ASTRO_FOLDER_SOURCE | folder_path · FOLDER_PATH，已有引用 |
| 重构 `aggregate.py` | [AstroPhotoAggregate](#03--aggregate-汇集文件) | files · 多个 IMAGE_PATH，folders · 多个 FOLDER_PATH | folder_path · FOLDER_PATH，新目录 |
| 新增 `extract_file.py` | [AstroPhotoExtractFile](#04--extractfile-提取单图) | folder_path · FOLDER_PATH，selection · 单个文件名 | file_path · IMAGE_PATH，已有引用 |
| 重构 `extract_files.py` | [AstroPhotoExtractFiles](#05--extractfiles-筛选文件) | folder_path · FOLDER_PATH，selection · 文件名列表 | folder_path · FOLDER_PATH，新目录 |
| 重构 `collect_result.py` | [AstroPhotoCollectResult](#06--collectresult-单图入库) | source · IMAGE_PATH，catalog · 入库设置 | 无数据输出，返回一个导入操作号 |
| 新增 `collect_folder.py` | [AstroPhotoCollectFolder](#07--collectfolder-目录入库) | source · FOLDER_PATH，catalog · 入库设置 | 无数据输出，返回一个集合导入操作号 |

## 声明与交互约定

- 下文 Python 是目标声明，省略 import、分类与双语元数据。每个模块导出一个 `NODE`，统一归入 `AstroPhoto/Common Nodes`。名称、端口说明和提示在节点内提供英文与 `zh-CN`，保存值使用稳定 ID。
- 已有 `Input`、`Output`、`Parameter`、`Preview`、`ctx[field]`、`ctx.output_path(port)`。拟补的 `MultiInput`、文件选择参数、`ImportCatalog`、来源与表单组件、只读成员解析和回执接口均为工程草案。三项 B 确定业务行为，具体函数签名可按实现调整。
- `ctx[field]` 在正式执行时提供解析后的绝对路径、路径元组或已校验参数。已有路径直接返回。新目录由执行器分配，Backend 只写指定目录，成功后 Core 统一发布。入库回执走 UI 通道。
- 前端按声明绑定字段，复用宿主文件选择器、SingleSelect、MultiSelect 和入库表单。一个字段只保存一份值，节点与 Inspector 共用。列表、当前浏览帧和任务状态不写成算法参数。禁止按节点 ID 猜控件或按插槽顺序寻找来源。
- 所有线框共用 Step 2.2 的 Preview。首次展开请求一次，Live 默认关闭，每张画布最多一个。后台暂停，返回恢复，最后一个视图关闭即停。大图默认自带，复用参数与单图、并排、滑动布局。三档拉伸和 RGB 联动只改展示，算法仍读全局倍率的线性 FITS。下图省略重复控件。
- 可见字段有标签，翻页、刷新和大图按钮有可访问名。路径截断可查看全文。内容区小于 288 px 时标签置上、控件占满一行。只读画布允许浏览，禁止改来源、选集和设置。加载、空集合、指定帧缺失与文件损坏分别显示，单帧失败仍能翻页。

## 01 · FileSource 导入文件

```python
source = Input("source", "ASTRO_FILE_SOURCE")
image = Output("file_path", "IMAGE_PATH", preview=True)
NODE = NodeDefinition(
    node_id="AstroPhotoFileSource", inputs=(source,), outputs=(image,),
    components=(FilePicker(bind=source), Preview(image)),
    backend=lambda ctx: ctx[source],
)
```

```text
┌──────────────────────────────────────┐
│ 导入文件                   文件路径 ●│
│ 来源   [本地文件 | 素材库]           │
│ 文件   [Light_0032.fit       ] [浏览]│
├──────────────────────────────────────┤
│ ▾ 预览      [实时] [刷新] [打开大图] │
│ ┌──────── Light_0032.fit ──────────┐ │
│ │        6000 × 4000 · Mono        │ │
│ └──────────────────────────────────┘ │
│ [不拉伸] [拉伸] [强拉伸]             │
└──────────────────────────────────────┘
```

本地选择保存绝对路径，素材库选择保存素材 UUID。通过 `resolve_file(storage, source)` 解析并确认可读，素材移动后重新解析。半尺寸预览为 3000 × 2000，正式仍交付原文件，避免再复制一份。更换来源后清掉原图选帧状态，原请求晚到不得覆盖新图。移除素材时提示重新选择。

## 02 · FolderSource 导入文件夹

```python
source = Input("source", "ASTRO_FOLDER_SOURCE")
folder = Output("folder_path", "FOLDER_PATH", preview=True)
NODE = NodeDefinition(
    node_id="AstroPhotoFolderSource", inputs=(source,), outputs=(folder,),
    components=(FolderPicker(bind=source), Preview(folder)),
    backend=lambda ctx: ctx[source],
)
```

```text
┌──────────────────────────────────────┐
│ 导入文件夹                 目录路径 ●│
│ 来源   [本地目录 | 素材库集合]       │
│ 目录   [NGC7000/Light        ] [浏览]│
│ 可预览 100 张                        │
├──────────────────────────────────────┤
│ ▾ 预览      [实时] [刷新] [打开大图] │
│ 图像   [Light_0032.fit            ▾] │
│ ┌───────── 第 32 帧预览 ───────────┐ │
│ └──────────────────────────────────┘ │
│           ◀    32 / 100    ▶         │
└──────────────────────────────────────┘
```

用 `resolve_folder(storage, source)` 解析本地目录或集合 UUID。正式输出原目录。预览按稳定顺序列第一层可预览成员，首次 `index=31`，后续按来源 `frame_id` 定位。刷新后重排仍选中同一帧，缺失时不得换成邻帧。只浏览第 32 张仍向批处理交付整个目录。此处不增加目录常驻监听。

**承接 Step 2.2 P1-02。** 旧逻辑用输出名 `folder_path` 查找名为 `source` 的 Widget，导致下游丢失输入。新快照必须同时保留来源值与连线。以下是 FolderSource 直接接隔离 TestAverage 时的 `graph` 字段。

```json
{
  "1": {"type": "AstroPhotoFolderSource", "inputs": {"source": "D:/NGC7000/Light"}},
  "2": {"type": "TestAverage", "inputs": {"frames": {"node": "1", "port": "folder_path"}}}
}
```

从真实画布连线生成快照，经 `SnapshotNode → Link → Planner.frames` 找到目录。再连接 Batch Multiply 验证逐帧路径。直接给下游手填目录只能验证路径解析，不能证明 P1-02 已解决。

## 03 · Aggregate 汇集文件

```python
files = MultiInput("files", "IMAGE_PATH", min=0, max=100)
folders = MultiInput("folders", "FOLDER_PATH", min=0, max=100)
result = Output("folder_path", "FOLDER_PATH", generated=True, preview=True)
NODE = NodeDefinition(
    node_id="AstroPhotoAggregate", inputs=(files, folders), outputs=(result,),
    components=(Preview(result),), is_output_node=True, not_idempotent=True,
    backend=lambda ctx: aggregate(ctx[files], ctx[folders], ctx.output_path(result), ctx.checkpoint),
)
```

```text
┌──────────────────────────────────────┐
│ 汇集文件                   汇集目录 ●│
│ ● 文件 1             Light_0001.fit  │
│ ● 文件 2                             │
│ ○ 文件 3                             │
│ ● 目录 1                             │
│ ● 目录 2                             │
│ ○ 目录 3                             │
├──────────────────────────────────────┤
│ 2 个文件 · 2 个目录 → 152 个成员     │
│ ▾ 预览      [实时] [刷新] [打开大图] │
│ 图像   [Light_0032.fit            ▾] │
│          ◀    32 / 152    ▶          │
└──────────────────────────────────────┘
```

1. 两组独立使用 V3 `io.Autogrow`。每组初始显示一个可选插槽，连入后追加。示例上限沿用现有每组 100。允许一组为空，两组合计至少一条有效连线。宿主适配层按插槽数字排序，移除未接项，向 Backend 注入两个有序路径元组。
2. 先处理单文件，再按目录连线顺序展开首层文件。目录内按文件名忽略大小写排序，同序时用原名。按解析后来源去重，保留首次出现项。同名不同源分配后缀并跳过已占用名。例如输入已有 `a.fit`、`a_2.fit`，另一目录的 `a.fit` 得到 `a_3.fit`。
3. 预览列表与正式复制使用相同的成员和命名规则。汇集保留原有普通文件处理能力，图像翻页只列可预览帧。空输入、无文件、无可预览图像给出各自原因。正式复制核对容量、源文件变化、进度与取消，保留原件。

## 04 · ExtractFile 提取单图

```python
folder = Input("folder_path", "FOLDER_PATH", preview=True)
selection = Parameter("selection", "FileSelection", relative_to=folder)
image = Output("file_path", "IMAGE_PATH", preview=True)
NODE = NodeDefinition(
    node_id="AstroPhotoExtractFile", inputs=(folder,), parameters=(selection,), outputs=(image,),
    components=(FileSelector(bind=selection), Preview(image)),
    backend=lambda ctx: extract_file(ctx[folder], ctx[selection]),
)
```

```text
┌──────────────────────────────────────┐
│ 提取单图                             │
│ ● 输入目录                 文件路径 ●│
│ 选择文件 [Light_0032.fit          ▾] │
├──────────────────────────────────────┤
│ ▾ 预览      [实时] [刷新] [打开大图] │
│ ┌──────── Light_0032.fit ──────────┐ │
│ │          所选单图预览            │ │
│ └──────────────────────────────────┘ │
└──────────────────────────────────────┘
```

单选器可搜索，保存一个首层文件名。单选和多选均按当前目录的准确文件名解析。上游换线后同名文件可以来自不同原件，不追踪原始身份。未选时提示选择，选中后只预览该图。正式调用 `extract_file(folder, name) -> str`，核对文件属于当前输入目录且可读，直接返回该成员的绝对路径。上游是汇集目录时返回该次已发布目录内的路径，保留读者保护。没有复制动作、目录输出或条件槽。

## 05 · ExtractFiles 筛选文件

```python
folder = Input("folder_path", "FOLDER_PATH", preview=True)
selection = Parameter("selection", "FileSelections", relative_to=folder)
result = Output("folder_path", "FOLDER_PATH", generated=True, preview=True)
NODE = NodeDefinition(
    node_id="AstroPhotoExtractFiles", inputs=(folder,), parameters=(selection,), outputs=(result,),
    components=(FileSelector(bind=selection), Preview(folder, result, default=result)),
    is_output_node=True, not_idempotent=True,
    backend=lambda ctx: extract_files(ctx[folder], ctx[selection], ctx.output_path(result), ctx.checkpoint),
)
```

```text
┌──────────────────────────────────────┐
│ 筛选文件                             │
│ ● 输入目录                 选集目录 ●│
│ 已选择 17 / 100           [选择文件] │
│ 搜索 [Light_00                     ] │
│ ☑ Light_0001.fit  ☑ Light_0002.fit  │
│ ☐ Light_0003.fit  ☑ Light_0004.fit  │
│ [全选] [反选] [清空]                 │
├──────────────────────────────────────┤
│ ▾ 预览      [实时] [刷新] [打开大图] │
│ 来源   [输入 100 | 结果 17 ✓]        │
│ 图像   [Light_0004.fit            ▾] │
│           ◀     3 / 17     ▶         │
└──────────────────────────────────────┘
```

多选器保存文件名列表，例如 `["Light_0001.fit", "Light_0002.fit", "Light_0004.fit"]`。搜索只过滤候选展示，翻页不改勾选。输入与结果用方向区分同名的 `folder_path`，结果只列已选帧。单选和多选均拒绝空选、非法路径、失效成员，多选另拒绝重复。源文件消失时明确列出缺失项，不能静默缩小本次交付。

正式调用 `extract_files(folder, names, destination, checkpoint) -> None`，只复制选中成员。选 17 张、12 张或 1 张均只交付一个新目录。单图下游改接 ExtractFile。移除原先单图槽、`ExecutionBlocker` 与双槽回执，目录输出位于槽 0。

## 06 · CollectResult 单图入库

```python
source = Input("source", "IMAGE_PATH", preview=True)
catalog = Parameter("catalog", "ImportCatalog")
NODE = NodeDefinition(
    node_id="AstroPhotoCollectResult", inputs=(source,), parameters=(catalog,), outputs=(),
    components=(Preview(source), ImportSettings(bind=catalog, source=source)),
    is_output_node=True, not_idempotent=True,
    backend=lambda ctx: collect_result(ctx.env, ctx[source], ctx[catalog]),
)
```

```text
┌──────────────────────────────────────┐
│ 结果入库                             │
│ ● 输入图像                           │
│ 类型   [图像结果                  ▾] │
│ 名称   [NGC7000_RGB                ] │
│ 项目   [NGC7000                   ▾] │
├──────────────────────────────────────┤
│ ▾ 输入预览          [刷新] [打开大图]│
│ ┌────────── RGB 合成图 ────────────┐ │
│ └──────────────────────────────────┘ │
│ 已提交 · IMP-000123       [查看任务] │
└──────────────────────────────────────┘
```

只接收单文件。表单允许图像结果或 Master 帧，按所选类型显示必要字段，项目可选。沿用已有入库模型，例如 `{"catalog":{"kind":"image_result","name":"NGC7000_RGB"}}`。正式提交前校验类型、路径与设置。上游未执行时可预览输入和编辑设置，无需先提交正式任务。

## 07 · CollectFolder 目录入库

```python
source = Input("source", "FOLDER_PATH", preview=True)
catalog = Parameter("catalog", "ImportCatalog")
NODE = NodeDefinition(
    node_id="AstroPhotoCollectFolder", inputs=(source,), parameters=(catalog,), outputs=(),
    components=(Preview(source), ImportSettings(bind=catalog, source=source)),
    is_output_node=True, not_idempotent=True,
    backend=lambda ctx: collect_folder(ctx.env, ctx[source], ctx[catalog]),
)
```

```text
┌──────────────────────────────────────┐
│ 目录入库                             │
│ ● 输入目录             共 17 张      │
│ 类型   子帧集合                      │
│ 名称   [NGC7000_Light              ] │
│ 项目   [NGC7000                   ▾] │
├──────────────────────────────────────┤
│ ▾ 输入预览          [刷新] [打开大图]│
│ 图像   [Light_0004.fit            ▾] │
│           ◀     3 / 17     ▶         │
│ 已提交 · IMP-000124       [查看任务] │
└──────────────────────────────────────┘
```

只接收目录，仅导入首层文件，素材库的独立导入仍递归。目标固定为子帧集合，例如 `{"catalog":{"kind":"subframe_collection","name":"NGC7000_Light"}}`。接 ExtractFiles 时提交其已发布的选集目录。浏览第 3 张不改变入库范围。一次执行提交一个集合任务，不逐帧调用入库，也不声明 `Batch`。

## 两个入库终点的共同契约

1. 复用 `ImportSettings` 的字段与项目选择，按声明的来源类型限定选项。设置只写回一次。预览、刷新、Live、开大图、编辑或保存工作流均不得调用入库 Backend。
2. 正式执行由宿主在本轮存储生命周期内向 `ctx.env` 注入所需导入能力，复用 `host/node_import.py:import_source` 的校验与 `storage.imports.import_catalog`。节点不自行开库或维护导入队列。异步任务读取缓存来源时，须保证接管完成前路径仍有效。
3. 成功提交返回操作号。执行器将无数据端口的业务回执交给 V3，例如 `io.NodeOutput(ui={"astrophoto_import_task": [operation_id]})`，保留诊断属性 `catalog_kind`。按操作号关联任务面板，短号只供展示。使用现有任务状态，不扩展 Feedback。
4. 提交前校验失败，指出待修正的字段或来源。已提交后显示实际任务状态，完成后按素材库结果核对。回执丢失时显示提交结果未确认，有操作号就回查，无法确定时人工核对，禁止自动重发。

## 只读预览与正式发布

### 上游未运行时如何选图

以两个目录都有 `Light.fit` 为例。用户把它们接入 Aggregate，在下游 ExtractFiles 选择第二张。即使还没点运行，选择器也要能显示消歧后的名称。

```text
D:/A/Light.fit ─┐
                ├─ Aggregate ─→ [Light.fit, Light_2.fit] ─→ ExtractFiles
D:/B/Light.fit ─┘                                           │
                                        selection = ["Light_2.fit"]
                                                            │
                       ┌────────────────────────────────────┴────────┐
                       ↓                                             ↓
               浏览结果中的第 1 张                         正式运行 Aggregate → ExtractFiles
               只取 B 的预览帧                             后者目录只含 Light_2.fit
```

1. **解析成员。** 节点提供纯函数。建议 `plan_aggregate(files, folders)` 展开、去重、分配名字，`plan_selection(members, selection)` 按输出名查找并校验。成员在内部保留交付名、稳定帧标识与上游来源引用。来源可指原件或待计算的某端口某帧。前端只需名称、标识和可用状态。
2. **列出候选。** 通过声明关联 `selection.relative_to` 和目标目录端口，沿当前图解析，不猜第一个路径插槽。复用 `Planner.frames` 的依赖遍历，补充不读取像素的成员查询。返回的列表必须与当前图和连线对应。选择器不得触发上游正式执行，也不能把上次已发布目录当成这轮的选集。
3. **按需取图。** 光列出候选不生成 PNG。选择结果第 1 张时，用 `Light_2.fit` 找回 B 的来源，再按该帧请求线性预览。保留源帧标识，不以当前行号或同名文件替代。聚合时不同来源可能恰好使用相同的局部标识，需结合来源端口区分。前端 `target.frame` 传服务返回的标识，Python 入口可先用零基 `index`，随后用 `frame_id`。
4. **处理下游。** 逐帧预览只解析对应依赖。Average 等整组算法需要本次选集的所有有效帧，沿用 Step 2.1 的预览工作目录按需准备降采样 FITS。Q3 限定的是汇集、筛选预览不复制正式原件。预览缓存与整组算法所需的临时文件仍由现有机制管理。
5. **更新依赖。** 更换来源、动态连线、选集或源文件版本后重新判定受影响结果，旧请求不得覆盖新视图。换帧只改变查看目标。下游整组计算按选集失效，成员变化后不得与旧组 best 比较。输入视图只读，不写 best。

拟在输出声明上绑定可选的只读成员函数。下例补充前文 Aggregate 声明，替换同一个 `result` 字段。查询上下文 `view` 只提供来源成员和参数，不提供写入路径。正式 Backend 复用同一规划函数，再按清单实际复制。

```python
result = Output(
    "folder_path", "FOLDER_PATH", generated=True, preview=True,
    members=lambda view: plan_aggregate(view[files], view[folders]),
)
# ExtractFiles 输出同理，用 plan_selection(view[folder], view[selection])。
# ExtractFile 只返回匹配的一项，两个入库终点只浏览输入，不声明此函数。
```

候选查询沿用画布快照和来源端口，返回形如 `[{"id":"frame-a","name":"Light.fit"},{"id":"frame-b","name":"Light_2.fit"}]` 的列表。选择器保存本次交付名，预览按 `frame-b` 取第二张。每轮根据最新来源求出映射，实际交付名若有变化则提示用户检查选集。

### 正式执行如何交付目录

```text
.astrophoto/runtime/cache/<画布与节点作用域>/
├── preview/                      预览数据沿用 Step 2.1
│   ├── current/
│   ├── best/
│   └── data/
└── execution/data/
    ├── <run-A>/folder_path/      17 个成员，仍有读者时保留
    └── <run-B>/folder_path/      12 个成员，本轮成功后生效
```

- 图为 ExtractFiles 两次执行的逻辑示例。正式运行重新对本轮实际输入目录校验选集和来源，预览结果不能当正式路径。若上游正式结果缺少已选成员，报告缺失并停止。按复制前的来源快照估算空间，复制时响应取消，发布前复核文件及成员清单。
- 从 `execution/inputs.py` 的旧 `_publish_collection` 中分离选择校验和复制，复用 `storage/aggregation.py` 的去重、命名和复制能力。生成目录只交给 `executor.py` 发布一次，避免同时走旧 `scope.publish` 与新 `publish_execution`。每个节点只复制到自己本次分配的目标。
- 文件集合按清单校验名称、数量和可读性，生成图像仍沿用 FITS 校验。不要让通用目录校验意外拒绝正常汇集的非图像文件，也不放宽算法输出校验。失败、取消或容量不足时撤销未发布目录，保留上次完整结果。成功后按现有读者生命周期回收旧版本。

## 开发流程

按以下六个环节依序推进。每个环节给出实现位置和可观察的交付结果。下面的 Python 路径相对 `src/astrophoto/`，前端路径相对 `src/frontend/src/node_components/`。七个节点模块的增改见上方迁移清单。

### 1．接通两类来源，复现并解决 P1-02

- 在 `workflow/execution/context.py:bind_inputs` 补齐目录来源，复用 `workflow/execution/inputs.py` 的 `resolve_file`、`resolve_folder`，保留本地与受管来源诊断、结果读者保护。统一来源的只读解析，让 `workflow/preview/compute.py` 能从声明识别单图或目录，避免继续增加类型 ID 特判。
- 在 `workflow/components.py`、`workflow/registry.py`、`workflow/__init__.py` 补齐组件绑定、导出及描述。前端 `fileWidgets.tsx` 复用现有选择器，`bindings.ts`、`renderer.tsx`、`preview/graph.ts` 按声明收集来源和上游边。先让 FileSource、FolderSource 都能接测试节点，核对保存和重开后仍能取图。

### 2．让动态插槽完整穿过声明、宿主和前端

- 在 `workflow/definition.py` 扩展输入类型与值类型，登记时检查组名、元素类型和数量范围。`workflow/comfy.py:_wired_input` 生成两组 Autogrow，`bind_inputs` 解析宿主传入的组字典，按端口复用文件和目录解析。不要将动态组解释成逐帧 Batch。
- `preview/graph.ts` 按组和实际连线收集有序边。建议快照形如 `{"files":[{"node":"1","port":"file_path"}],"folders":[{"node":"2","port":"folder_path"}]}`。同步扩展 `workflow/preview/routes.py:SnapshotNode` 和 Edge 转换，现状只接受单条 Edge。断线、重排、重开后逐一核对预览与正式实参顺序。

### 3．交付 Aggregate 与共享成员解析

- 接入上文两个目录重名示例。将只读解析绑定到声明，`workflow/preview/{compute,service,routes}.py` 负责遍历、列成员与取帧。现有规划器拒绝具有副作用的输出，只有显式提供只读解析的端口才能从该路径返回成员。禁止直接调用正式 Backend 获取预览。
- 在 `workflow/execution/executor.py` 对接独立工作目录及集合核验。复核 `storage/node_results.py` 的版本发布与旧读者释放。保留宿主运行入口。仅打开预览时确认复制次数为零，正式执行核对目录内容和原件。

### 4．拆分 ExtractFile 和 ExtractFiles

- 在 `workflow/definition.py` 和 `workflow/components.py` 增加选择类型，校验 `relative_to` 指向本节点的目录输入。沿用 V3 Widget 可保存的值，单选使用文件名，多选可用 JSON 数组文本。边界只解码一次，Backend 得到单个名称或有序名称集合。未配置可保存草稿，执行必须通过选集校验。
- `selectionWidget.tsx` 按声明取候选，复用单选、多选和搜索。切换来源时标明失效项，避免旧 `reconcile` 静默移除缺失成员。`preview/DeclaredPreview.tsx` 与 `preview/Inspector.tsx` 共享同一字段状态。核对 100 → 17 → 12 → 1，最后一轮仍交付目录。另接单图节点核对既有路径。

### 5．接通两个入库终点与任务面板

- 在 `workflow/comfy.py`、`workflow/execution/executor.py` 补充本轮导入能力绑定与无数据输出的回执转换。当前 `_returned_values` 只接收声明输出，不能直接把任务号当端口值返回。由 `host/node_import.py` 复用现有设置校验和导入服务，按业务类型检查单文件与集合。
- `importSettings.tsx` 当前只提供图像结果、Master，按绑定来源开放子帧集合。在 `fileWidgets.tsx` 及 `../host/runFileNode.ts` 核对来源显示和任务关联。分别验证图像与文件夹的输入预览、正式提交、回查和未确认状态。

### 6．统一登记，清理旧依赖并联调

```python
CORE_BUNDLE = SoftwareBundle(id="core", nodes=(
    file_source.NODE, folder_source.NODE, aggregate.NODE,
    extract_file.NODE, extract_files.NODE, collect_result.NODE, collect_folder.NODE,
))
```

- `nodes/registry.py` 只维护上述声明顺序。`nodes/bundle.py` 统一取登记后的 V3 类型，移除 Core 的旧 `item.load` 分支。检查 `nodes/_dependencies.py`、`host/extension.py`、`scripts/node_locales.py` 及节点目录、运行入口的消费者，按实际引用清理。其他软件仍需要的旧入口由 Phase 4 处理。
- 对照 `/object_info`、组件描述、翻译、连线与任务回执检查七个节点各登记一次。同步项目根的 `docs/modules/workflow.md`、`docs/modules/nodes.md` 及受影响的前端、HTTP 契约和清单。完成下列隔离演示，记录实际差异和未验证项。

## Python 样本与隔离边界

隔离宿主显式注入 `src/astrophoto_software/test/bundle.py` 的 TestBundle 与 PreviewBundle，复用同目录 `nodes/` 中的小型 Python 函数。生产注册、发现和发行包均排除测试节点。TestResult 用来核对结果，只有明确的入库演示才连接业务终点。

```python
def multiply_pixels(env, source: str, factor: float, destination: str) -> None:
    pixels, header = env.load(source)
    env.save(pixels * factor, header, destination)
```

Multiply 用 `ctx[image]`、`ctx[factor]` 和 `ctx.output_path(result)` 调用该函数，`Batch(source=image)` 提供逐帧变体。系数默认 2.0，范围 0–10，步长 0.1。滑块修改同一份参数，后端收到本轮输入路径。

| 要证明的能力 | 隔离样例及预期 |
| --- | --- |
| 单图、分支与失效 | FileSource(X) 分别乘 2 和 3，Add 得 5X。将第一个系数改成 4，按需得到 7X，另一分支复用。再把第二个改为 1 得 5X。用 X=10 读回 50、70、50 |
| 多输出与帧身份 | TestSplitPlanes 按合成 RGGB 的四个位置取样，四路共用源帧标识。删除某路第 32 帧后不可借用第 33 帧 |
| 多输入角色 | 三个 FileSource 给 TestMergeRGB 的 red、green、blue 传常数 1、2、3。交换红蓝后读回 3、2、1，旧比较组失效。显式入库演示再接 CollectResult |
| 矩形与点集 | TestCrop 改尺寸。减区域均值时只改像素。两帧共用点集，分别减去各自采样均值。检查预览与正式参数 |
| 逐帧与整组 | Batch Multiply 逐张处理，Average 读取交付目录全部成员。只看第 32 帧不会缩小正式处理集合 |

## 从目录选择到整组计算

```text
FolderSource（100 张）→ ExtractFiles → Batch Multiply ×2 → Average → TestResult
                       第 1 轮  选前 17 张 → 目录 A → 18
                       第 2 轮  改选前 12 张 → 目录 B → 13
                       第 3 轮  仅选第 32 张 → 目录 C → 64
FolderSource（100 张）→ ExtractFile（第 32 张）→ 原图路径 → Multiply ×2 → TestResult
```

准备同尺寸的 `Light_0001.fit` 至 `Light_0100.fit`，第 i 张每个像素为 i。前三轮在同一个 ExtractFiles 实例上连续改选，验证旧成员没有残留。最后一条单图支路同样得到 64，路径类型和复制次数不同。逐轮记录成员、下游实际读取清单、预览与正式 FITS 的像素及尺寸。另用小型 Python 批量函数模拟原生入口并记录调用。

```mermaid
flowchart TD
    A[收到已筛选的目录] --> B{测试环境能按所选参数原生批处理吗}
    B -->|支持| C[节点组织一次批量函数调用]
    B -->|缺少此能力| D{节点声明允许独立逐帧处理吗}
    D -->|允许| E[Core 为每帧准备输入与输出路径]
    E --> F[逐帧调用同一单图 Backend]
    D -->|未声明| G[说明当前模式不可用]
    C --> S{检查本轮执行结果}
    F --> S
    S -->|全部成功| H[按端口发布完整目录]
    S -->|部分失败且允许 skip| I[仅发布成功帧并单独报告失败清单]
    S -->|默认 stop 遇错、全部失败、取消或结果不明| J[停止下游并报告状态]
```

## 测试场景与验收

| 场景 | 操作 | 验收预期 |
| --- | --- | --- |
| S1–S4 入口 | 分别用生产登记与隔离登记取得节点描述，保存、重开并执行新图 | 七个 Core 类型各出现一次，测试类型只在隔离宿主可见。预览从半尺寸开始，正式结果保留全尺寸 |
| S4、S6 来源 | 本地和素材库各走一次单图与目录，换来源、重排、删除当前帧，再放入坏帧 | P1-02 的真实连线快照完整。未选择、目录空、缺帧、坏帧可区分，无错帧，坏帧后可继续翻页 |
| S6 交互 | 从节点和大图分别改选，切换输入和结果、拉伸、Live 和工作流标签 | 只存一份选择值。检查中英文、深浅主题、288 px 两侧、键盘、长路径及只读状态 |
| S7 汇集 | 两个单图加两个目录，重复来源、同名不同源、子目录，断开一条线后重开 | 去重、后缀、顺序和首层范围正确。先预览再运行，核对正式副本数与预览成员映射 |
| S7 筛选 | 100 → 17 → 12 → 1，单图支路另选第 32 张。再试空选、重复、越界名称与缺失 | 固定端口不变，像素与读取范围符合上例。无效选集不发布，旧成员不混入新目录 |
| S7 批量 | 模拟原生支持、缺失、执行失败、3 帧失败和混合尺寸 | 仅缺能力且声明允许时逐帧执行。默认 stop，能归因时 skip 可交付 97/100 及失败清单。全部失败、取消、结果不明不得发布。乘法允许混合尺寸，要求同尺寸的 Batch Crop 整批拒绝 |
| S5、S13 失败 | 令一个乘法分支失败或取消 | 另一分支可读，Add 不发布错误结果。能定位失败节点、阶段与关联号 |
| S6、S11 对应关系 | 切换通道、缺帧、输入角色和点位 | 显示与依赖一致，按上表核对像素。失效候选不得覆盖 best |
| S12 目录发布 | 复制途中取消、空间不足、源变化、旧目录仍有读者时发布新目录 | 未完成版本已清理，原件与上次完整结果可读。成功切换后等读者释放再回收 |
| S10、S12 入库 | 两个终点分别预览 10 次，再逐个正式执行一次。试错误来源、无效设置和回执中断 | 预览合计 0 次提交。每个有效终点各提交一次，一个单文件任务和一个含 17 张的集合任务。任务可回查，已入库素材独立可读。错误设置不入队，未确认不自动重发 |

部分场景已在隔离宿主演示。[Phase1 Test](../phase1-test/plan.md) 更新 `tests/nodes/test_sources.py`、`tests/nodes/test_extract_failures.py`、`tests/backend/test_workflow_execution.py`、`tests/integration/test_node_components.py` 及 `src/frontend/tests/components/CoreFilePreview.test.ts` 等受影响用例。替换旧双槽断言，保留失败阶段、原件、选集与旧读者保护。完整回归、实机界面和独立审查分开记录，用户确认后再标记界面验收。

## 实施记录

### 2026-12-14 · 独立审查后修订

- P1-01 按用户选择保留名称语义。P1-02 分开表示目录交付位置和像素来源，按交付位置去重。P1-03 按生产节点分别检查批次。P1-04 将缓存读取权交给入库任务。
- P2-01、04、06 处理本轮执行回执、单选搜索和上游来源摘要。P2-02 严格匹配磁盘实际文件名。P2-03 在提升 best 前检查请求节点快照。P2-05 限制工作流目录入库范围。
- 隔离库验证使用常量 1 和 9 的 FITS。第一张乘 2 后与第二张混合，两种接线顺序的 Average 预览均为 5.5。原件、筛选副本与同名另一原件均参与时均值为 11/3。拒绝大小写别名和改选前的旧 best 候选。
- 子目录样本中节点导入 1 张，素材库扫描 2 张。模拟 WORKSPACE_OFFLINE，重新发布上游后按原操作号重试成功，旧版本随终态释放。Ruff、前端 typecheck、lint、check:build、check:proxy、check:design 通过。真实浏览器交互与完整回归仍待验收。


2026-12-14，基线 `6ab61403`。登记顺序和固定端口见迁移清单。实际使用以下接口。

- `MultiInput("files", "IMAGE_PATH", prefix="file")` 和 `folders` 走两组原生 Autogrow，最多各 100 项。V3 按插槽编号注入路径元组，快照用有序边数组。正式复制接收 `ctx.checkpoint` 与 `ctx.progress`。
- 复用 V3 自定义 Widget 表达文件、目录、单选、多选和入库表单，避免再创建一份显示控件。单选保存文件名，多选保存 JSON 数组文本。Inspector 临时承载同一组控件。Preview 仍由声明生成。
- `Output.members` 使用 source、aggregate、single、selection 四种只读规则。选择器请求关联输入的 `members_only`，不替换正在显示的快照。成员命名复用 `collection_names`，正式结果仅由执行器发布。
- 入库节点用 `bind_env` 绑定本次存储，`receipt_key` 交付操作号。普通导入拒绝数据根内部路径。新增的节点入口只允许读取已发布并可取得读租约的执行结果，操作号持有租约直到任务终态或存储关闭，暂停重试时仍受保护。前面的 JSON 仅展示类型和名称，子帧集合还需填写帧类型和拍摄归属。此次使用 dark 和临时相机，light 和 flat 需要设备组合。

| 验证位置 | 实测结果 |
| --- | --- |
| 隔离 ComfyUI CPU 执行器与临时库 | 100 张 8 × 8 FITS，经动态汇集、筛选、批量乘 2、Average。逐轮核对目录文件名，17、12、1 张时分别读回 18、13、64，半尺寸预览 FITS 为 4 × 4 且数值一致 |
| 只读预览 | 两个目录同名文件在运行前得到不同名称，能选中 Light_0001_2.fit。单图正式路径位于上游的已发布目录内 |
| 两类入库 | 首次集合缺拍摄归属遭拒绝。补齐后，单图及集合任务按操作号回查均为 completed，分别复制 1、17 张。演示未使用用户素材库 |
| 8188 与前端 | 重启原 CPU 隔离宿主。七个 Core 和 15 个隔离类型。逐个检查 Core 的 object_info 和 declared 描述。用实机描述与模拟连线运行 graphInputs，验证 P1-02 的来源及连线、动态槽 2 排在 10 前 |
| 静态检查 | Ruff、节点翻译、前端 typecheck、lint、check:build、check:design、check:proxy 通过。Vite 监听已更新构件 |

真实画布操作、保存重开、两种主题与窄栏、失败及中断矩阵、实机入库和全量测试未验收。由 Phase1 Test 组织复测及用户预览。旧双槽图请重建选择节点和连线。

## 交接给 Step 2.4 和 Phase 3

先在 [Phase1 Test](../phase1-test/plan.md) 按当前侧栏开库流程验收并完成本地提交。放行后，[Step 2.4](step-2.4.md) 复用同一组 Core 样本验证冷启动后无需打开侧栏就能取图和执行。

回填七个 Core 类型和端口、样本准备步骤、预览参数、已知输出、失败路径和未验证项。将生产可用的 Core 主图与需显式注入的数学调参主图分别交接。Phase 3 用隔离图验证模型调参，不能放开生产发现范围。真实外部软件参数与命令统一由 Phase 4 核对。
