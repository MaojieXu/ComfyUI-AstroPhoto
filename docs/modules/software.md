# Software 开发指南

一个 Software 是 `src/astrophoto_software/<软件名>/` 下独立维护的一组处理节点。本文以 [Basic Nodes](../../src/astrophoto_software/basic_nodes/) 为例，说明如何组织代码、设计节点、选择参数和验证结果。

已有软件增加算法，从[节点结构](#节点结构)开始。新接入一个软件，先确定[目录和职责](#software-结构)，再按[接入流程](#接入流程)完成注册。公用的文件导入、选择、聚合与入库节点由 [Core](../../src/astrophoto/nodes/) 管理。

**组件速查**　[数值、枚举和开关](#数值枚举和开关) · [图像预览](#图像预览) · [矩形和点集](#矩形和点集) · [文件选择和入库](#文件选择和入库控件) · [批量执行](#预览与批量执行)

## Software 结构

```text
basic_nodes/
├── __init__.py
├── bundle.py
├── environment.py
├── registry.py
├── frontend/                         # 软件管理卡片、详情页、接口与双语文案
├── nodes/
│   ├── __init__.py
│   ├── imaging.py
│   ├── multiply.py
│   ├── spatial.py
│   └── …
└── tests/
```

| 文件 | 职责 | 修改时机 |
| --- | --- | --- |
| [bundle.py](../../src/astrophoto_software/basic_nodes/bundle.py) | 组装一个 `SoftwareBundle`，提供软件 ID、节点清单和执行环境提供者 | 新增软件或改变装配方式 |
| [environment.py](../../src/astrophoto_software/basic_nodes/environment.py) | 提供节点共用的运行能力，如 FITS 读写、分块读取和帧方向对齐 | 多个算法需要同一种资源操作 |
| [registry.py](../../src/astrophoto_software/basic_nodes/registry.py) | 声明软件及分组的中英文名称、节点归属和默认顺序，生成 `NODES` | 增删节点、移动分组、修改组名或顺序 |
| [nodes/](../../src/astrophoto_software/basic_nodes/nodes/) | 定义算法、端口、参数、控件、执行函数和节点自身的双语文案 | 新增或修改处理能力 |
| [tests/](../../src/astrophoto_software/basic_nodes/tests/) | 管理本软件的测试、夹具、输入样本和压力用例 | 行为变化或出现新的独立风险 |

Basic Nodes 用 `get_env=cache(BasicNodesEnvironment)` 延迟创建并复用环境。注册时只保存提供者，节点运行时通过 `ctx.env` 使用它。每帧的像素、参数和输出路径留在本次调用内。叠加时，环境负责分块交付数据，节点决定使用中值还是 Sigma 剔除。

## 软件启停

在「设置 → 软件管理」中，点击基础节点卡片查看状态、节点数量与分组。右侧开关独立操作，首次默认启用。选择保存在当前数据根的 `config/settings.json` 中，切换立即生效，重启后恢复。

- [公共生命周期](../../src/astrophoto/software/lifecycle.py) 管理由宿主装配的 Software。Core 始终可用。软件 ID 和节点归属来自注册表，节点类始终保留，已有画布可以继续打开。
- 正在提交、排队、执行或生成预览时拒绝停用，开关保持开启。任务完成后用户可再次操作。只有画布上放置了节点不会阻止停用。
- 停用后，AstroPhoto 目录、ComfyUI 原生节点库及搜索、MCP 发现与添加同步隐藏相应节点。执行按宿主输出分支校验，独立有效的输出仍可运行。共享预览服务在使用缓存前检查目标及上游节点。
- 专属界面放在 [frontend/](../../src/astrophoto_software/basic_nodes/frontend/)，经 [frontend-entry.ts](../../src/frontend/frontend-entry.ts) 接入公共软件管理页。普通算法继续复用公共控件。详见[启停接口](../api/http/contracts.md#软件启停)。

## 节点结构

先写清用户提供什么数据、调整哪些值、最终得到什么结果。独立算法通常放在一个同名文件中，导出 `NODE`。共享同一种坐标交互和执行流程的节点可以像 [spatial.py](../../src/astrophoto_software/basic_nodes/nodes/spatial.py) 一样，在一个文件中导出多个具名定义。

### 选择声明方式

| 场景 | 使用方式 | 现有实现 |
| --- | --- | --- |
| 常规 FITS 图像处理，主要差异在计算函数和数值参数 | 复用 Basic Nodes 的 [image_node](../../src/astrophoto_software/basic_nodes/nodes/imaging.py) | [高斯降噪](../../src/astrophoto_software/basic_nodes/nodes/gaussian_denoise.py) |
| 需要自定义端口、组合控件或条件显示范围 | 直接使用 `astrophoto.workflow` 导出的 `NodeDefinition` | [阈值处理](../../src/astrophoto_software/basic_nodes/nodes/threshold.py) |
| 多个来源共同决定输出 | 声明每个输入，明确参考图和尺寸约束 | [合并 RGB](../../src/astrophoto_software/basic_nodes/nodes/merge_rgb.py) |
| 整个序列合成一个结果 | 用 `FOLDER_PATH` 接收整组帧，由算法决定如何合成 | [中值叠加](../../src/astrophoto_software/basic_nodes/nodes/median_stack.py) |

### 以像素乘法为例

以下示例简化自 [multiply.py](../../src/astrophoto_software/basic_nodes/nodes/multiply.py)，省略了说明和翻译。输入图像来自连线，乘数由用户调整，结果写入框架分配的 FITS 路径。

```python
from astrophoto.workflow import Batch, Input, NodeDefinition, Output, Parameter, Preview, Slider

image = Input("image", "IMAGE_PATH", preview=True)
factor = Parameter("factor", "Float", default=2.0, min=0.0, max=10.0, step=0.1)
result = Output("result", "IMAGE_PATH", generated=True, preview=True)


def run(ctx):
    pixels, header = ctx.env.load(ctx[image])
    ctx.env.save(pixels * ctx[factor], header, ctx.output_path(result))


NODE = NodeDefinition(
    node_id="AstroPhotoMultiplyPixels",
    display_name="Multiply Pixels",
    inputs=(image,),
    parameters=(factor,),
    outputs=(result,),
    components=(Slider(factor), Preview(image, result, default=result)),
    execution=Batch(source=image),
    backend=run,
)
```

- `node_id` 用于宿主注册和工作流引用，必须全局唯一。显示名、翻译和分组可独立调整。
- 端口、参数、控件和执行函数引用同一个声明对象。读取值用 `ctx[image]`、`ctx[factor]`，不要按控件位置取值。
- 新生成文件的输出声明 `generated=True`，只写入 `ctx.output_path(result)`。返回已有文件引用或数值时，按 [result.py](../../src/astrophoto_software/basic_nodes/nodes/result.py) 返回以输出对象为键的映射。
- 耗时循环在帧或数据块边界调用 `ctx.checkpoint()` 响应取消。工作量可计数时用 `ctx.progress(done, total)` 报告进度。

## 参数与控件选择

来自上游节点的数据用 `Input`，用户可调的算法设置用 `Parameter`，下游需要的结果用 `Output`。由输入尺寸、元数据或预览倍率确定的值在运行时计算，避免用户重复填写。

### 声明字段

[definition.py](../../src/astrophoto/workflow/definition.py) 定义字段和校验规则。下面列出构造参数及默认值。显示名称和说明分别用 `display_name`、`description`，两者默认均为 `None`。

| 声明 | 作用与参数 |
| --- | --- |
| `Input(id, type, ...)` | 单个连线输入。`required=True` 表示必接，`preview=False` 表示默认不作为预览来源。数值、布尔和文本作为 `Input` 时由上游提供。 |
| `MultiInput(id, type, ...)` | 自动扩展的同类输入槽，限 `IMAGE_PATH` 或 `FOLDER_PATH`。继承输入字段，默认 `required=False`、`prefix="item"`、`maximum=100`。执行时按槽位编号取得路径元组。见[文件聚合](../../src/astrophoto/nodes/aggregate.py)。 |
| `Output(id, type, ...)` | 默认 `preview=False`、`generated=False`。`enabled_when=None` 表示始终启用，也可传入接收 `ctx` 的判断函数。`display_range=None` 表示继承显示量程。`members=None`，公用文件节点可声明 `source`、`aggregate`、`single` 或 `selection` 描述文件来源。 |
| `Parameter(id, type, ...)` | `default=None`，实际默认值须满足类型约束。`min`、`max`、`step` 默认均为 `None`，仅数值使用。`options=()` 供枚举选择。`relative_to` 默认是 `None`，坐标或文件选择参数须传入参考输入对象。`tuning=()` 保存调参提示。 |
| `Feedback(id, type)` | 保留的反馈元数据。声明后可从 `describe()` 读取，当前没有实时订阅或对应的显示控件。 |

在 `NodeDefinition` 内，`inputs` 和 `extra_inputs` 都声明连线输入。[V3 适配器](../../src/astrophoto/workflow/comfy.py) 先添加 `inputs`，再添加参数及框架字段，最后添加 `extra_inputs`。参数 ID 不得与输入 ID 重名。`astrophoto_result_scope` 和批量节点的 `on_error` 由框架管理。

### 默认值、范围与步长

1. **默认值**应能直接运行，说明其对结果的影响。区分算法默认值与保持原图的值。像素乘法默认是 `2.0`，保持原值用 `1.0`。
2. **范围**由算法和输入单位决定。只为确有边界的值设置 `min`、`max`。FITS 黑场可能为负，白场可能大于 1。黑场必须小于白场这类跨参数约束由算法检查。
3. **步长**取有意义的调整精度。数值和边界必须有限，声明的 `step` 必须为正。[前端写回](../../src/frontend/src/node_components/parameterBinding.ts) 会检查数值是否从 `min`（未指定时为 0）按步长递增。Python 校验类型、范围和步长本身，算法需要严格离散取值时还要检查实际值。
4. **提示**用 `description` 说明单位和作用，用 `tuning` 说明调高、调低会看到什么变化，以及何时应停止调整。对应中文写入 `translations["zh-CN"]`。

## 节点组件

从 `astrophoto.workflow` 导入下列七种组件，放入 `NodeDefinition.components`。组件负责呈现和交互，字段负责定义值。以乘法系数为例，`Slider(factor)` 只接收参数对象，默认值、范围和步长都写在 `factor` 中。

### 组件如何生效

1. [resolve_components](../../src/astrophoto/workflow/components.py#L75) 校验对象归属和类型。`bind` 必须是 `parameters` 中的同一个对象，每个参数最多绑定一个组件。即便 ID 相同，重新创建的对象也无法替代原声明。
2. [component_config](../../src/astrophoto/workflow/components.py#L120) 将绑定转成参数 ID、端口方向和预览 ID。[节点接口](../../src/astrophoto/workflow/preview/routes.py) 通过 `/astrophoto/v1/node-components/widgets` 提供中英文声明。
3. [mountDeclared](../../src/frontend/src/node_components/renderer.tsx#L33) 为每个 `Preview` 挂载预览界面。打开大图检查器（Inspector）后，普通参数按 `parameters` 顺序呈现。每个检查器使用同一节点的参数。矩形和点集通过对应预览编辑。
4. [bindParameters](../../src/frontend/src/node_components/parameterBinding.ts) 按字段 ID 读写宿主 Widget。修改会通知画布并参与撤销。只读画布、仅选择模式或禁用字段不会写入。执行函数通过 `ctx[参数对象]` 取值。

### 数值、枚举和开关

这四个组件均只有一个必填参数 `bind`，可用位置参数或关键字传入。下表的显示行为来自 [ParameterControl](../../src/frontend/src/node_components/controls.tsx)。

| 组件签名 | 绑定类型 | 实际作用 | 使用示例 |
| --- | --- | --- | --- |
| `Slider(bind)` | `Int`、`Float` | 宿主数值参数使用滑块模式。检查器同时显示滑块和数值输入框，共享上下限和步长。适合有明确范围、需要连续观察效果的值。 | `Slider(factor)` 调整乘法系数 |
| `NumberField(bind)` | `Int`、`Float` | 检查器提供数字框和减、加按钮。适合精确输入或数据范围较大的值。 | `NumberField(level)` 设置阈值 |
| `Select(bind)` | `Combo` | 用下拉框选择一个值。`options` 必须非空，默认值必须是其中一项。检查器直接用选项字符串作为标签和值。 | `Select(mode)` 选择 `binary` 或 `keep` |
| `Toggle(bind)` | `Boolean` | 检查器使用开关，写回 `True` 或 `False`。 | `Toggle(inclusive)` 决定等于阈值的像素是否保留 |

未指定 `step` 时，检查器为 `Int` 使用 1，为 `Float` 使用 0.01。普通数值参数未绑定 `Slider` 时使用数字框。`String` 由宿主和检查器提供文本输入，无需额外声明组件。

[阈值节点](../../src/astrophoto_software/basic_nodes/nodes/threshold.py) 将三个独立参数组合为一套交互。以下片段沿用上文的 `image` 和 `result` 端口。

```python
from astrophoto.workflow import NumberField, Select, Toggle

level = Parameter("level", "Float", default=0.5, step=0.01)
mode = Parameter("mode", "Combo", default="binary", options=("binary", "keep"))
inclusive = Parameter("inclusive", "Boolean", default=True)

parameters = (level, mode, inclusive)
components = (NumberField(level), Select(mode), Toggle(inclusive),
              Preview(image, result, default=result))
```

### 图像预览

`Preview(*sources, default=None)` 创建一个预览视图。`sources` 是按显示顺序逐个传入的 `Input` 或 `Output` 对象，每个来源都要设置 `preview=True`。至少提供一个来源，同一视图内不得重复。`default` 指定初始来源，省略时选第一项。

| `components` 的写法 | 实际结果 |
| --- | --- |
| 省略或设为 `None` | 按 `inputs`、`extra_inputs`、`outputs` 顺序收集可预览端口，合成一个视图。没有来源时不创建视图。 |
| `()` | 不挂载声明式预览。宿主仍保留原生参数，端口的 `preview` 标记不变。 |
| `(Slider(factor),)` | 显式列表替代自动推导。宿主仍有滑块，缺少 `Preview` 时不会创建大图检查器。 |
| `(Preview(image, result, default=result),)` | 一个视图，可在输入和结果之间切换，初始显示结果。 |
| `(Preview(image), Preview(result))` | 两个独立视图，按声明顺序挂载。重复放入同一个 `Preview` 实例会在注册时被拒绝。 |

[DeclaredPreview](../../src/frontend/src/node_components/preview/DeclaredPreview.tsx) 初始折叠，默认普通拉伸并联动通道。单来源不显示来源选择器，双来源使用切换按钮，更多来源使用下拉框。目录来源可按帧查看。普通视图从输入打开大图时，若有输出会切到第一个输出进行对照。

[Inspector](../../src/frontend/src/node_components/preview/Inspector.tsx) 提供大图、缩放、参数编辑和对照。具备前后图像且已对齐或有裁剪位置映射时可用滑动对比。检查器由预览创建，无需把 `Inspector` 写入 Python 组件列表。

### 矩形和点集

两种选择器都需要 `view` 和 `bind`。`view` 引用同一组件列表中的 `Preview` 实例，`bind` 引用节点参数。参数的 `relative_to` 必须指向该视图中的参考输入。宿主隐藏原始坐标控件，用户在图像上编辑，工作流仍通过原参数保存坐标。

| 组件签名 | 参数与行为 |
| --- | --- |
| `RectSelector(view, bind, crop_output=None)` | 绑定 `Rect`。省略 `crop_output` 时只选择参考区，支持框选、移动、缩放和输入 X、Y、W、H。提供 `crop_output` 时启用裁剪专用编辑与结果定位。参考输入和裁剪输出都必须是 `IMAGE_PATH`，输出也必须在该视图中。 |
| `PointsSelector(view, bind)` | 绑定 `Points`。可点选新增、拖动、逐点切换、修改 X/Y、删除单点或清空点集。点集为空时的算法行为由节点定义。 |

[裁剪和采样节点](../../src/astrophoto_software/basic_nodes/nodes/spatial.py) 使用相同的声明方式。以下三种配置任选其一，传给 `NodeDefinition.components`，并将对应参数加入 `parameters`。

```python
from astrophoto.workflow import PointsSelector, RectSelector

view = Preview(image, result, default=image)
area = Parameter("area", "Rect", relative_to=image)
points = Parameter("sample_points", "Points", relative_to=image)

crop_components = (view, RectSelector(view, area, crop_output=result))
region_components = (view, RectSelector(view, area))
point_components = (view, PointsSelector(view, points))
```

- 坐标以输入图像左上角为原点。`Rect` 使用 `(x, y, width, height)`，宽高为正整数。`Points` 使用 `((x1, y1), (x2, y2), ...)`。坐标为非负整数，未选择时可用 `None`。
- [普通选区编辑器](../../src/frontend/src/node_components/selectors.tsx) 只在切到参考输入后显示。当前界面取该视图和输入匹配的第一个选择器。需要独立编辑多个选区时，分别创建视图。
- 裁剪使用[坐标输入框](../../src/frontend/src/node_components/crop/RectField.tsx)和[裁剪编辑器](../../src/frontend/src/node_components/crop/RectEditor.tsx)。`crop_output` 只建立显示关联，实际像素裁剪由 `backend` 完成，输出尺寸由 `output_size` 描述。
- [背景提取](../../src/astrophoto_software/basic_nodes/nodes/background_extraction.py) 在没有采样点时自动生成网格，[减去采样点均值](../../src/astrophoto_software/basic_nodes/nodes/spatial.py) 则要求至少一个点。两者可复用相同的选择器。

### 文件选择和入库控件

[宿主适配器](../../src/astrophoto/workflow/comfy.py#L100) 根据字段类型选择专用 Widget，[前端注册入口](../../src/frontend/src/node_components/fileWidgets.tsx#L102) 负责挂载。下列类型直接写在输入或参数声明中，无需加入 `components`。

| 声明 | 交互与执行时的值 |
| --- | --- |
| `Input("source", "ASTRO_FILE_SOURCE")` 或 `ASTRO_FOLDER_SOURCE` | 选择本地文件、目录或素材库来源。宿主保存路径或素材标识，[执行上下文](../../src/astrophoto/workflow/execution/context.py) 解析为实际路径。 |
| `Parameter("selection", "FileSelection", default="", relative_to=folder)` | 从连接的 `FOLDER_PATH` 输入中[单选文件](../../src/astrophoto/nodes/extract_file.py)，Widget 保存一个文件名。 |
| `Parameter("selection", "FileSelections", default="[]", relative_to=folder)` | 从同一目录[多选文件](../../src/astrophoto/nodes/extract_files.py)，Widget 保存 JSON 文件名数组字符串。 |
| `Parameter("catalog", "ImportCatalog", default="")` | 打开[入库设置](../../src/frontend/src/node_components/importSettings.tsx)，提交包含 `catalog` 和可选 `project` 的 JSON 字符串。 |

[文件选择器](../../src/frontend/src/node_components/selectionWidget.tsx) 的单选与多选在[执行前](../../src/astrophoto/workflow/execution/inputs.py#L170) 都转换为文件名元组。执行要求至少选择一个文件，禁止重复名称和包含目录的路径。

### Basic Nodes 的快捷声明

[imaging.py](../../src/astrophoto_software/basic_nodes/nodes/imaging.py) 提供两个辅助函数，适用于采用统一 FITS 读写流程的基础节点。

- `number(name, default, low, high, step, label, help_en, help_zh)` 返回参数和中文词条。整数默认值生成 `Int`，浮点默认值生成 `Float`。允许小数的增益应写 `1.0`。
- `image_node(title, chinese, operation, controls=(), *, ...)` 接收英文标题、中文标题、算法函数和按顺序排列的参数与词条对。布尔参数生成开关，数值参数有下限时生成滑块，否则生成数字框。需要下拉框或其他组合时直接声明 `NodeDefinition`。

| `image_node` 关键字参数 | 作用 |
| --- | --- |
| `auxiliary=None` | 传入 `(输出 ID, 中文名)` 增加第二张图像输出，算法按主图、辅助图的顺序返回。 |
| `unit=False` | 设为 `True` 时主图显示范围固定为 0 到 1，像素归一化由算法负责。 |
| `align=False` | 设为 `True` 时增加参考图输入，按参考图确定输出尺寸。 |
| `samples=False` | 设为 `True` 时增加采样点参数和点集编辑器，预览默认显示输入。 |
| `stack=False` | 设为 `True` 时整组读取目录并返回叠加结果，不再派生逐帧批量节点。 |
| `preserve_gaps=False` | 普通滤波分支设为 `True` 时临时用邻近有效值填补缺失像素，处理后将缺失位置恢复为 NaN。 |

## 预览与批量执行

- **坐标和尺度**。矩形与点集以全分辨率输入为准，[预览框架](../../src/astrophoto/workflow/preview/compute.py) 负责换算坐标，算法直接使用收到的选区。以像素为单位的滤波半径由算法按 `ctx.preview_scale` 换算。例如预览宽高均减半时，原图 4 像素的高斯半径按 2 像素计算，强度保持原值。
- **输出语义**。改变图像尺寸时用 `output_size` 描述原始输出宽高。掩膜等有明确显示量程的输出可设置 `display_range`，该值只影响显示。

### Batch 参数

将 `Batch(...)` 传给 `NodeDefinition.execution`。逐帧处理使用 [Batch](../../src/astrophoto/workflow/definition.py#L101) 派生目录版本，整组叠加则直接消费目录。批量节点自动获得 `on_error` 选项，节点作者无需另建 `Select`。

| 参数 | 作用与默认行为 |
| --- | --- |
| `source` | 必填，引用 `inputs` 中的一个 `IMAGE_PATH`。批量版本将该输入和生成的图像输出转换为目录端口，固定参考图保持原类型。所有输出均须为生成的图像路径。 |
| `node_id=None` | 默认在单张节点 ID 后追加 `Batch`。 |
| `on_error="stop"` | 默认遇错停止。允许 `skip` 时可跳过能归属到具体帧的错误。所有帧均失败时整批失败。 |
| `require_same_size=False` | 设为 `True` 时检查整批宽高一致。`NodeDefinition.require_same_size` 则描述同一次调用中多个输入的尺寸要求。 |
| `native=None`、`supports_native=None` | 未提供原生批处理函数时逐帧调用。提供后可用 `supports_native(ctx)` 在执行前判断本次输入是否适用。 |
| `native_reports_frames=False` | 原生处理默认只支持 `stop`。能提供逐帧结果时声明为 `True`，才可选用 `skip`。详见[批量执行器](../../src/astrophoto/workflow/execution/batch.py)。 |

画布与 MCP 共用 `PreviewService`。预览和正式执行复用节点算法，各自管理输出位置。缓存、结果发布和资源回收交给框架，详见[声明式预览与参数](workflow.md#声明式预览与参数)和[正式执行](workflow.md#声明式节点的正式执行)。

## 接入流程

1. **确定归属**。已有 Software 增加节点通常只修改 `nodes/`、`registry.py` 和对应测试。新增共享资源操作时再改 `environment.py`。
2. **完成节点声明**。为节点、端口和参数填写中英文名称、说明及必要的调参提示。独立验证算法的数值结果，再接入文件读写。
3. **登记分组**。在 [registry.py](../../src/astrophoto_software/basic_nodes/registry.py) 的 `GROUPS` 中放入定义。例如 `("Integration", "叠加", (average.NODE, median_stack.NODE, sigma_stack.NODE))`。分组及组内顺序按元组排列，批量版本自动跟随单张节点。软件根名称由 `NAME` 提供。
4. **传递分类翻译**。在 [bundle.py](../../src/astrophoto_software/basic_nodes/bundle.py) 从注册表生成 `category_labels=(NAME, *((en, zh) for en, zh, _ in GROUPS))`。分类按英文名称共享，同名分类的中文译名必须一致，否则生成器在写入前报错。
5. **接入新软件**。在 [get_software_bundles()](../../src/astrophoto/software/bundles.py) 内显式导入 Bundle，按注册顺序加入返回元组，并在[发行过滤规则](../../.comfyignore)中放行该软件的运行文件。宿主和[翻译生成脚本](../../scripts/node_locales.py)共用这份清单。停用软件仍保留翻译，移出清单并重新生成后才清除其独有词条。
6. **同步和核对**。从仓库根目录运行 `uv run python -m scripts.node_locales`，同步中英文分类和中文节点词条。追加 `--check` 可只检查差异。按下节选择测试。重启开发宿主后，通过 `/object_info` 核对 ID、端口和分类，通过 `/api/i18n` 核对双语名称，再按需预览真实工作流。

## 测试结构

按[测试所有权](../testing.md#测试所有权)和[测试分层](../testing.md#测试分层)选择用例。具体 Software 的测试、夹具和样本全部归自己的 `tests/`，包括前端、注册、发行、真实宿主和跨模块用例。

以基础节点启停为例，以下是新增用例的落点。按独立风险选择，已有覆盖无需重写。

| 目录 | 入口与通过条件 |
| --- | --- |
| `unit/` | 给定任务依赖图，只有参与输出的基础节点会阻止停用。 |
| `integration/` | 保存停用状态并重新打开数据根，确认预览和正式执行均受限。 |
| `contract/` | 调用启停接口，验证布尔输入、状态字段和忙碌错误码 `SOFTWARE_BUSY`。 |
| `frontend/` | 在组件中点击开关，忙碌时仍显示开启并给出原因。按需在该目录内分层。 |
| `e2e/` | 在真实宿主停用后，通过原生搜索和 MCP 核对节点不可用，重新启用后可再次添加。 |
| `performance/` | 用固定图像重复处理，比较耗时与峰值内存并核对结果。 |

以下为 [Basic Nodes 测试目录](../../src/astrophoto_software/basic_nodes/tests/) 的主要文件。

```text
tests/
├── conftest.py                      # 共享图像、临时文件和按需创建的执行环境
├── cases.py                         # 参数化用例和预期值
├── checks.py                        # 集成与压力用例共用的结果对照
├── host/canvas-e2e.mjs              # 现有真实宿主画布脚本，显式运行
├── frontend/                        # 管理卡片、开关和目录联动
├── unit/nodes/
│   ├── test_gaussian_denoise.py
│   ├── test_background_extraction.py
│   └── …
├── integration/
│   ├── test_software.py             # 持久化、忙碌保护与执行准入
│   ├── test_environment.py          # 真实 FITS 读写、帧方向和尺寸
│   ├── test_registration.py         # 注册、分类、参数和端口
│   ├── test_preview.py              # 预览与正式输出对照
│   ├── test_batch.py                # 逐帧一致性、失败与取消
│   ├── test_image_outputs.py        # 多输出、缺失像素和通道
│   └── test_alignment_stack.py      # 选帧、配准、叠加
└── performance/
    └── stress.py                    # 显式运行的压力用例
```

从仓库根目录运行 `uv run pytest src/astrophoto_software/basic_nodes/tests` 即可覆盖常规单元和集成用例。根目录直接运行 `uv run pytest` 使用项目级测试范围。[CI](../../.github/workflows/ci.yml) 单独执行各 Software 的测试。分层命令见[测试说明](../../src/astrophoto_software/basic_nodes/tests/README.md)。
