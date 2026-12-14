# Step 1.2 · 节点声明与注册

[Phase 1 总览](plan.md) · [下一步 · 声明式节点执行系统](step-1.3.md)

**代码已实现，待 Closure 验收。** 开发者用一个 Python 模块导出 `NODE`，在所属 `registry.py` 登记一次。公共声明派生宿主 V3 类型、控件配置、翻译、预览能力和 Agent 描述。此步只登记 Backend 的绑定，不执行算法，也不实现前端组件。

例如新增降噪节点时，只在声明里定义一次 `strength`。滑块、算法绑定、中文词条和 Agent 提示都指向它。完成后，两个画布实例能共用定义且各自保有当前值。

本阶段只用独立的 `astrophoto_software.test` 扩展。下文的降噪与裁剪示例用于说明组件绑定，实际执行以 Step 1.3 的数学工作流为准。

## 本步的完成边界

给定一份 NODE，不打开画布、不接入存储、不启动软件，也能回答这个节点有哪些插槽、可调参数、可预览来源和组件，宿主和 Agent 如何识别它。只处理节点类型的静态信息。

| 本步负责 | 留给后续 |
| --- | --- |
| 声明端口方向、固定类型、顺序、必需性和显示名。生成 V3 插槽 | Step 1.3 消费宿主已解析的实参。Phase 3 才读写 Workflow JSON、links、两端插槽引用及画布状态 |
| 保存 Backend 函数引用、字段对象、软件归属及输出分类 | Step 1.3 解析环境、调用函数、分配工作路径、发布正式结果并管理读者 |
| 声明 preview 能力、组件与参数的绑定，派生可序列化配置 | Phase 2 实现组件挂载、实际回写、坐标换算、Live、取图、RAM 与磁盘缓存、current 与 best |
| 派生类型说明与调参提示 | Phase 3 实现 MCP 工具、读取实例值及图像比较 |

例如声明 `image: IMAGE_PATH`，只需生成一个可接入该类型的输入槽。登记时不需要知道谁连接它、文件在哪里或哪个版本有效。`Slider(bind=strength)` 引用本节点参数，也不产生工作流连线。

## 实现顺序与代码落点

路径均相对仓库根。现有入口给出定位点，新增函数名是建议。以下工作共同交付 Step 1.2。

| 执行顺序与位置 | 具体实现和结果 |
| --- | --- |
| 定义公开入口 · `src/astrophoto/workflow/__init__.py` | 为节点作者导出 NodeDefinition、Input、Output、Parameter、组件、Feedback 和可选 Batch 声明。离线读取元数据时不导入宿主运行时或触发开库 |
| 定义字段 · `src/astrophoto/workflow/definition.py` | 声明不可变的 Input、Output、Parameter、Feedback、Batch、NodeDefinition。区分连线端口与算法参数。输出能表达生成型文件、已有文件引用或直接返回值。字段只保存静态约束，节点实例不向声明写当前值 |
| 解析绑定 · `src/astrophoto/workflow/components.py` | `resolve_components(node)` 区分省略、显式组件和空元组，按对象身份校验来源、参数、view 与坐标参考。`component_config()` 导出可序列化的字段引用 |
| 汇总登记 · `src/astrophoto/workflow/registry.py`、`src/astrophoto/host/extension.py` | 新声明沿所属 registry → node_types() → AstroPhotoExtension.get_node_list() 装配。按登记顺序展开类型，检查最终 ID 冲突，包括派生类型。记录所属 Bundle 和组级提供方法，不调用提供方法 |
| 派生宿主定义 · `Registration.node_type → comfy.build_node_type() → define_schema()` | 按输入、参数、附加输入组织 V3 Schema，保留类别、隐藏字段和标记。组件不增加插槽。未迁移节点原有的 NodeDefinition.load() 不变 |
| 派生说明 · `Registration.describe(locale)`、`Registration.locale` 与 `scripts/node_locales.py` | 共享声明与按字段回退的翻译。脚本默认只生成生产节点词条，显式传入其他 Bundle 时可读取额外翻译 |
| 测试扩展 · `src/astrophoto_software/test/` | 在本扩展的 registry.py 登记乘法 NODE，TestBundle 提供节点类型。Closure 由测试夹具显式传入该 Bundle，复用公共 V3 装配过程。生产入口不导入 test 包 |

装配失败应指出节点类型、具体字段或组件、预期及实际引用。拒绝重复类型、同方向重复字段、输入与参数重名、无效默认值、越界参数、不可预览来源和悬空组件引用。输入输出可同名，按方向区分。登记时只保存 Lambda，不能靠执行函数或分析函数源码验证其内部取值。

## Python 与前端共享的组件配置

### 从配置到宿主的具体实现

1. 从 `astrophoto.workflow` 导入公共接口。FileSource 已在 1.3 切换，尚未迁移的节点保留原入口。
2. `components.py` 只定义组件与解析规则。按所属字段对象验证 Slider、NumberField、Select、Toggle、Preview、RectSelector、PointsSelector。预览来源以方向和字段 ID 定位，组件 ID 在声明内生成，和运行实例无关。
3. `registry.py` 的 SoftwareBundle 只登记节点。NodeGroup 可以覆盖 get_env。按一次显式登记派生普通类型及可选 Batch 类型，保留原始端口对象，按变体投影 IMAGE_PATH 与 FOLDER_PATH。类型描述、翻译和 V3 共享该投影。测试软件在 `test/registry.py` 只登记一次 multiply.NODE。
4. `comfy.py` 在请求 V3 类型时才导入宿主。静态描述不创建宿主类。登记只保存函数引用，实际执行由 Step 1.3 负责。
5. `AstroPhotoExtension` 增加可选的 node_bundles。它与唯一持有存储钩子、路由和旧预览的 ProcessingBundle 分离。测试通过 `AstroPhotoExtension(node_bundles=(TestBundle,))` 注入，不要求实现空生命周期函数。生产入口、正式翻译和旧 Preview 路由均不引入测试包。`.comfyignore` 单独排除 `src/astrophoto_software/test/`。

```python
from astrophoto_software.test.bundle import TestBundle

entry = next(item for item in TestBundle.registrations if item.node_id == "TestMultiplyPixels")
metadata = entry.describe("zh-CN")
node_type = entry.node_type  # 仅在提供 comfy_api 的宿主环境中使用
schema = node_type.define_schema()
```

Closure 对照 metadata、Schema、翻译和测试环境装配结果，核对 Batch ID 冲突、错误绑定、无副作用登记和生产隔离。组件渲染、工作流编辑与文件发布沿用上方分工。

下面是目标结构示例。Step 1.2 交付 Python 侧的描述数据。右侧消费者由 Phase 2 实现，优先复用已有文件。

```text
src/frontend/src/node_components/
├── index.ts                  入口与生命周期
├── registry.ts               组件种类到实现的映射
├── renderer.ts               按声明顺序挂载和卸载
├── bindings.ts               参数 ID 与当前实例控件的绑定
├── controls/                 Slider、Select、NumberField、Toggle
├── preview/                  Preview、Inspector、FrameSelector、StretchControl
└── selectors/                RectSelector、PointsSelector
```

以测试用的乘法节点为例，Python 作者绑定 `Slider(bind=factor)` 和 `Preview(image, result, default=result)`。以下为派生数据草案，用于说明字段对应关系。示例只参与测试装配，不加入正式节点清单。

```json
{
  "node_id": "TestMultiplyPixels",
  "inputs": [{"id": "image", "type": "IMAGE_PATH", "preview": true}],
  "outputs": [{"id": "result", "type": "IMAGE_PATH", "preview": true, "generated": true}],
  "parameters": [{"id": "factor", "type": "Float", "default": 2.0, "min": 0.0, "max": 10.0, "step": 0.1}],
  "components": [
    {"type": "Slider", "bind": "factor"},
    {"type": "Preview", "id": "viewer", "sources": [
      {"direction": "input", "port": "image"},
      {"direction": "output", "port": "result"}
    ], "default": {"direction": "output", "port": "result"}}
  ]
}
```

- V3 收到 image 输入、factor 数值参数和 result 输出。前端根据 bind 复用 factor 的范围和步长，不能重复创建第二个 factor。Agent 即使看不到组件也能从端口声明得知取图能力。
- 对裁剪节点，`{"type":"RectSelector","view":"viewer","bind":"area"}` 中 view 指向同一配置内的 Preview，area 的 relative_to 指向输入 image。组件标识由派生器在本节点内分配，不依赖 Python 变量名。配置中不包含函数、环境对象、文件内容或画布实例 ID。
- Phase 2 用户拖动滑块后仅回写当前实例的 factor。Step 1.3 执行时 ctx 从该实例取值。Step 1.2 的默认值仍为 2.0。下面的算法、预览和交互示例用于解释后续消费者需要哪些声明信息。

**交付约束。** 组件、端口和反馈字段从 NODE 派生，不另设业务命令登记表。后续软件迁移的目录消费者列在迁移底稿。

## 节点作者应能交付什么

每个业务节点默认一个 Python 文件，复杂算法可用同名包导出 NODE。以下为节点相关目标职责，模块按实际代码量组织。

```text
src/
├── astrophoto/
│   ├── workflow/        声明、端口、参数、组件、执行上下文与预览
│   └── nodes/           Core 业务模块与 registry.py
└── astrophoto_software/
    ├── test/                 独立测试扩展，仅供验证
    │   ├── __init__.py
    │   ├── bundle.py         TestBundle，显式装配节点
    │   ├── environment.py    延迟取得的 FITS 读写环境
    │   ├── registry.py       有序登记本扩展的 NODE
    │   └── nodes/
    │       ├── __init__.py
    │       ├── multiply.py   单图与批量共用一份声明
    │       ├── add.py        双输入相加
    │       ├── average.py    整目录均值
    │       └── result.py     执行终点
    └── siril/                既有软件扩展，本步不改动
```

### 乘法节点如何接入

`test/nodes/multiply.py` 导出 TestMultiplyPixels 的 NODE。输入 image、输出 result 均标记可预览，factor 默认 2.0，范围 0–10，步长 0.1。声明 Slider 与 Preview，绑定形式见上方 JSON。登记时不读图。Step 1.3 给出完整函数与声明，复用同一模块。

```text
test/registry.py 的 NODES → TestBundle.registrations → 可离线读取的类型与组件配置
测试夹具 → TestBundle.node_types() → V3 类型 → define_schema()
```

下文降噪、裁剪与多端口示例只说明声明能力，不在 test 或 siril 中额外登记。

### 单图降噪完整示例

以 `denoise.py` 展示节点作者需要描述的内容。这里采用 Q14 暂选的路径注入方式和已确认的对象绑定。强度范围、步长和控件名均为示例。软件专属的 `build_denoise` 将输入、强度和本轮输出目标编码为该软件支持的操作，操作格式由所属软件决定，未假定某款软件的命令行语法。

```python
"""Single-frame image denoising."""

from astrophoto.workflow import Input, NodeDefinition, Output, Parameter, Preview, Slider

translations = {
    "zh-CN": {
        "title": "降噪", "description": "降低图像中的噪声。",
        "strength": "降噪强度", "strength.description": "控制背景噪声平滑强度。",
        "strength.tuning": ("增大时背景颗粒通常减弱，过强可能抹掉暗弱星云和小星点。", "减小时可保留更多细节，也可能留下更多颗粒。", "比较同一帧的空背景、星云边缘和小星点。"),
    },
}

def denoise(env, image: str, strength: float, destination: str) -> None:
    env.execute(build_denoise(image, strength, destination))

image = Input("image", "IMAGE_PATH", preview=True)
result = Output("result", "IMAGE_PATH", preview=True, generated=True)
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
viewer = Preview(image, result, default=result)
NODE = NodeDefinition(
    node_id="ExampleDenoise", display_name="Denoise", description="Reduce image noise.",
    translations=translations,
    inputs=(image,), outputs=(result,), parameters=(strength,),
    components=(Slider(bind=strength), viewer),
    backend=lambda ctx: denoise(
        ctx.env, ctx[image], ctx[strength], ctx.output_path(result),
    ),
)
```

| 设计环节 | 对单个降噪节点的约定 |
| --- | --- |
| Q20.2 国际化 | `title`、`description` 对应节点名称和说明。参数按稳定 ID 查名称，按 `ID.description`、`ID.tuning` 查说明和提示。Core 按目标语言逐字段派生前端和 Agent 文案，缺译时使用对应英文原文。显示名不参与连线、参数写入或保存 |
| 登记 | 软件扩展登记声明并提供环境。确认 `strength`、`image`、`result` 均有定义。此时不读取图像或执行降噪 |
| 输入与输出 | `image` 接上游文件。Backend 写入指定目标，由 Core 收集并发布到 `result`。源文件保持不变，结果可继续连到下游 |
| 参数 | 新建节点初始值 0.35。滑块复用声明的默认值、范围与步长。显式绑定后不再重复生成同名默认控件。用户与 Agent 修改同一个值 |
| 显示 | 默认查看结果，允许切换到输入。每个画布节点实例记录自己的查看来源和展示拉伸。切换仅影响展示，未就绪的来源按需请求 |
| 参数改动 | 强度改为 0.45 后，节点读回 0.45，旧输出及受影响的下游预览失效。挂起的 0.35 回包不能覆盖新值 |
| 请求预览 | Core 选取目标帧本轮有效的预览计算文件。Lambda 取出环境、文件路径和强度，调用一次降噪。有效结果可复用，展示 PNG 不传给下游 |
| 正式执行 | 同一个 Lambda 接收全分辨率输入路径，结果与预览分开保存。工作流显式保存时保存节点参数和连线，不把预览文件路径写成源图 |
| 失败 | 输入不可读、软件执行失败或没有生成约定结果时，标明节点、阶段和原因，本轮不发布有效输出 |

当开发者不需要自定义滑块时，可以只声明 `components=(viewer,)`，由参数类型生成默认控件。省略 `components` 会自动派生 Preview，显式指定组件后不再补充 Preview。

### 降噪节点的三种组件写法

**展示与数据能力相对独立，已确认。** 端口 `preview=True` 表达可预览能力。展示组件引用数据，编辑组件可写回明确绑定的参数。以下示例不增加 `analysis`。

**Q13 选 C，默认生成，显式覆盖。** 下例复用降噪节点的端口对象，仅展示影响布局的字段。

```python
image = Input("image", "IMAGE_PATH", preview=True)
result = Output("result", "IMAGE_PATH", preview=True)
ports = dict(inputs=(image,), outputs=(result,))

NodeDefinition(**ports)                                 # 一个 Preview，可切换 image 和 result
NodeDefinition(**ports, components=(Preview(result),))  # 只展示 result
NodeDefinition(**ports, components=())                  # 无额外展示组件
```

1. 省略字段时，Core 先按输入、再按输出的声明顺序收集可预览端口。没有来源时不生成 Preview。生成组件不触发计算，也不开启 Live。
2. 显式提供组件时按声明顺序展示。即便只写了滑块，也不自动追加 Preview。派生时须区分字段缺省与空元组。
3. 未绑定自定义控件的参数仍按类型生成普通控件。三种写法下，Agent 均可按需读取 image 和 result。

容器嵌套布局仍暂缓，与本次默认生成规则无关。

### 组件如何绑定参数

```python
"""Crop an image using a selected region."""

from astrophoto.workflow import (
    Input, NodeDefinition, Output, Parameter, Preview, RectSelector,
)

translations = {"zh-CN": {"title": "裁剪", "area": "裁剪区域"}}

def crop(env, image: str, area: tuple[int, int, int, int], destination: str) -> None:
    env.execute(build_crop(image, area, destination))

image = Input("image", "IMAGE_PATH", preview=True)
result = Output("result", "IMAGE_PATH", preview=True, generated=True)
area = Parameter("area", "Rect", display_name="Crop region", relative_to=image, default=None)
viewer = Preview(image, result, default=image)
selector = RectSelector(view=viewer, bind=area)

NODE = NodeDefinition(
    node_id="ExampleCrop",
    display_name="Crop", translations=translations,
    inputs=(image,), outputs=(result,), parameters=(area,),
    components=(viewer, selector),
    backend=lambda ctx: crop(ctx.env, ctx[image], ctx[area], ctx.output_path(result)),
)
```

对选区，view 指向绘制来源，bind 指向保存值的参数，relative_to 指向坐标基准。空值由算法定义。Feedback 只允许声明并查看字段，例如 `temperature = Feedback("temperature", "Float")`，随后放入 `feedback=(temperature,)`。不增加运行控制、订阅或推送。

## 登记和派生

```python
# src/astrophoto_software/test/registry.py
from .nodes import add, average, multiply, result

NODES = (multiply.NODE, add.NODE, average.NODE, result.NODE)
```

```mermaid
flowchart LR
    A[节点模块导出 NODE] --> B[registry.py 按分组与顺序登记]
    B --> K{声明批量能力}
    K -->|有| L[派生单图与批量两个固定类型]
    K -->|无| C[ComfyUI V3 装配]
    L --> C
    C --> D[宿主节点定义]
    D --> E{来源和软件状态可用}
    E -->|是| F[前端节点目录]
    E -->|是| G[Agent 查询类型和详情]
    E -->|否| H[不提供新增入口]
    G --> I[读取端口、参数与效果说明]
    I --> J[构图或调参]
```

单图与目录两个入口共用参数定义，各实例持有当前值。默认将全部输入一次交给 Backend。显式 Batch 只展开声明的来源，固定参考图仍是单图。以下两例分别展示 CFA 多输出及 Stack 整组一次调用。

```python
# split_cfa.py
image = Input("image", "IMAGE_PATH", preview=True)
red, green_1, green_2, blue = (
    Output(name, "IMAGE_PATH", preview=True, generated=True)
    for name in ("red", "green_1", "green_2", "blue")
)

NODE = NodeDefinition(
    node_id="AstroPhotoCFASplit",
    inputs=(image,),
    outputs=(red, green_1, green_2, blue),
    components=(Preview(red, green_1, green_2, blue),),
    execution=Batch(source=image),
    backend=lambda ctx: split_cfa(ctx.env, ctx[image], *(ctx.output_path(p) for p in (red, green_1, green_2, blue))),
)
```

```python
# stack.py
frames = Input("frames", "FOLDER_PATH", preview=True)
result = Output("result", "IMAGE_PATH", preview=True, generated=True)
NODE = NodeDefinition(
    node_id="AstroPhotoStack",
    inputs=(frames,), outputs=(result,),
    backend=lambda ctx: stack(ctx.env, ctx[frames], ctx.output_path(result)),
)
```

```mermaid
flowchart LR
    A[NodeDefinition] --> B[ComfyUI V3 节点]
    A --> C[前端组件配置]
    A --> D[参数与端口描述]
    A --> E[双语翻译]
    A --> F[Agent 节点描述]
    A --> G[Preview 能力]
    A --> H[Feedback 字段声明]
```

按稳定 ID 关联类别和英文原文，缺少某项翻译仅回退该项。单个乘法 NODE 派生 TestMultiplyPixels 与 TestMultiplyPixelsBatch，四份声明共提供五个类型。

## 并行边界

字段和绑定确定后，组件配置派生和翻译派生可分开推进。主 Agent 合并公共导出、登记顺序和可用性。未迁节点保留各自原入口，新类型不经旧声明反向包装。

## 测试场景与验收

本步核对声明与派生结果。涉及实际控件、画布实例或取图的断言由 Closure 在相应阶段完成后联合验证。

| 场景 | 操作 | 验收预期 |
| --- | --- | --- |
| S1、S3 新增成本 | 显式装配独立数学扩展，核对单图与批量类型、生产目录及发行包 | 乘法只登记一次，派生两个类型。生产目录、正式翻译和发行包不含任何测试节点 |
| S1、S6 绑定失误 | 引用另一节点参数、重复 ID、默认来源不在列表 | 装配指出具体错误，不产生错位控件或重复节点 |
| S6 三种展示 | 省略组件、仅显示结果、空元组，另加无可预览端口的节点 | 前三例的 Agent 数据能力相同，普通参数均可编辑。无来源不出现空预览 |
| S3、S10 双语与发现 | 切换语言、删除一条 tuning 译文、切换软件可用性 | 中文其他字段不变，缺项读英文。前端与 Agent 可新增集合一致，禁用状态不影响 Core |
| S2、S7 派生与登记 | 一个算法启用批量，另一个整目录 Stack 不声明批量 | 前者有两个入口且一次登记，后者只生成整组入口。与业务清单分别计数 |
| S14 预留 | 省略反馈，再登记 `Feedback("temperature", "Float")` | 只验证字段 ID、类型可读，不启动订阅、采集或状态工具 |
| S3、S6 静态派生 | 无存储、无画布、无 Siril 时登记乘法样例，核对 Schema 和配置，替换为另一个节点的同名参数对象 | 正常时仅一个 factor，无文件或连线读写，外部同名引用被拒绝。不要调用 Backend |

## 实施结果

2026-12-14 完成声明、登记与 V3 装配。具体类型使用 `Registration` 保存软件归属、原始字段及可选的 get_env。默认批量 ID 为原 ID 加 Batch，也可通过 Batch.node_id 指定。新 V3 类通过 `astrophoto_registration` 保留绑定，不接入旧 preview 路由。

- 开发环境直接读取 `TestBundle.registrations[0].describe("zh-CN")` 得到「像素乘法」、factor 参数和提示、Slider 与 Preview。此时未导入 comfy_api 或 astropy。
- Step 1.2 当时的独立装配只含 5 个 Core 与单个乘法节点。Step 1.3 已扩充为 5 个 Core 与 5 个数学类型。
- 生产翻译 71 项，`registry_files()` 不含测试扩展。此处仅记录生成清单和离线读取，未构建发行 ZIP。Siril 目录仍由旧声明的 describe() 生成，session 与 preview_routes 的 command_for 校验继续保留。
- Closure 仍需验证冲突、坐标绑定、缺译回退及打包。数学工作流演示见 [Step 1.3](step-1.3.md#执行记录)。

## 交接

- 交付登记到各派生物的对应表、字段到控件的绑定方式、环境归属与输出分类。Closure 用 `/object_info`、登记集合、翻译产物、Agent 类型描述及手工操作记录交叉核对。旧快照、用例与测试映射的更新统一留给 Closure。

## 设计出处

[单节点组织](../03-engineering/01-architecture.md#单节点源码组织) · [完整声明](../03-engineering/02-node-definition.md#单图降噪完整示例) · [组件缺省规则](../03-engineering/03-node-components.md#降噪节点的三种组件写法)
