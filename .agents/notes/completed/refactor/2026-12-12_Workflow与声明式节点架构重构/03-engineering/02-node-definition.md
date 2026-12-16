# 03.2 公共节点定义与执行

[需求与验收](../log.md) · [总体架构与软件接入](01-architecture.md) · [声明式组件与参数编辑](03-node-components.md) · [预览、缓存与选帧](04-preview.md) · [节点执行与预览流程](../02-flows/02-node-preview.md)

[端口方案比较](#端口方案比较) · [节点声明与 Scope 接口示例](#节点声明与-scope-接口示例) · [执行上下文与参数绑定](#执行上下文与参数绑定) · [节点函数与软件能力](#节点函数与软件能力) · [单图降噪完整示例](#单图降噪完整示例)

## 端口方案比较

端口对比片段省略文件发布细节。路径型输出以 [Q21 的目标注入](04-preview.md#单节点缓存与声明对象的对应关系)和[完整降噪示例](#单图降噪完整示例)为准。

已确认方案 B，对象引用与统一 NODE 导出。参见[实时拍摄、导星与行星摄影的八个节点](06-live-and-planetary.md)。Feedback 仅预留可选字段，运行机制[延期](../deferred/feedback.md)。

**Q17 · 已选择 B，A 与 C 仅作历史对照。** [天文软件调研](../evidence/astronomy-software-survey.md)覆盖文件处理、交互选区、序列、行星视频和设备会话。三套设计都以 Denoise 为例，比较从编写声明到交付结果的完整过程。代码用于评估接口，尚未接入宿主。

### 共同约定

- 一个节点负责一个可以独立使用、检查和重算的业务动作。筛选、降噪、配准和叠加分别交付结果，见[节点职责与文件交付](../02-flows/02-node-preview.md#节点职责与文件交付)。一个算法可有多个自然输出，例如 CFA 四通道。
- 输入输出端口承载连线数据。参数保存算法设置，组件可读写所绑定参数。声明的预览能力供用户与 Agent 按需使用，两者可独立选图。组件局部状态只影响展示。
- 采用用户选定的 Lambda 显式绑定。登记时记录声明，调用时 Core 才准备输入和环境。Python 节点函数组织操作，Software 自定执行接口并管理资源。下文 env.execute 是脚本型软件示例。
- 以下采用 Q14 暂选方案 C。单张图为 `IMAGE_PATH`，图像目录为 `FOLDER_PATH`，视频文件可扩展 `VIDEO_PATH`。这三类传给函数时都是绝对路径字符串，在画布上分别校验连接类型。数值、布尔和文本按各自类型传值。参数的取值范围、类型名和软件绑定语法均为示意。
- 三种声明复用同一个算法函数。示例假定所属扩展登记时绑定了执行环境。单输出时软件交付本次结果文件，Core 按输出声明检查并发布。预览使用当前倍率的计算文件，正式执行使用全分辨率文件。展示 PNG 只用于查看。

```python
def denoise(env, image: str, strength: float, destination: str) -> None:
    env.execute(build_denoise(image, strength, destination))
```

### A 集中声明，按名称读取，按顺序返回

```python
DENOISE = NodeDefinition(
    node_id="AstroPhotoDenoise",
    inputs=(Input("image", "IMAGE_PATH", preview=True),),
    outputs=(Output("result", "IMAGE_PATH", preview=True),),
    parameters=(Parameter("strength", "Float", default=0.35),),
    components=(
        Slider(bind="strength"),
        Preview(inputs=("image",), outputs=("result",), default="result"),
    ),
    backend=lambda ctx: denoise(ctx.env, ctx.inputs.image, ctx.parameters.strength, ctx.output_path("result")),
)
```

- Core 将值放到 `ctx.inputs` 和 `ctx.parameters`。RGB 可写成 `lambda ctx: merge_rgb(ctx.inputs.red, ctx.inputs.green, ctx.inputs.blue)`。算法形参可以叫 r、g、b。
- 单返回值归入唯一输出。CFA 返回 `(r, g1, g2, b)`，依次对应四个声明槽。返回数量可检查，同类型的两路调换需要行为测试发现。
- 作者能在一个声明里看完节点。端口改名时需同步名称引用。登记时可核对组件字符串，Lambda 中的动态属性要通过类型支持或执行验证。

### B 端口对象复用，显式映射输入与输出（已选）

```python
image = Input("image", "IMAGE_PATH", preview=True)
result = Output("result", "IMAGE_PATH", preview=True)
strength = Parameter("strength", "Float", default=0.35)

NODE = NodeDefinition(
    node_id="AstroPhotoDenoise",
    inputs=(image,),
    outputs=(result,),
    parameters=(strength,),
    components=(Slider(bind=strength), Preview(image, result, default=result)),
    backend=lambda ctx: denoise(ctx.env, ctx[image], ctx[strength], ctx.output_path(result)),
)
```

- 一个对象只描述一个字段。组件和 Lambda 引用同一声明，`ctx[image]` 取出本次绝对路径。声明对象不存放当前值，多个画布实例各自读写。存盘与 Agent 描述使用稳定字段 ID。
- Q12.3 采用 C。Core 为每个生成型输出提供目标，Backend 写完即可。已有文件引用、标量和文本直接返回。详见[混合输出](07-software-operation.md#q123-结果与失败建议)。

- RGB 可以直接绑定三个输入对象。裁剪组件用 `RectSelector(view=viewer, bind=area)`，函数用 `crop(ctx.env, ctx[image], ctx[area], ctx.output_path(result))`。背景提取同理绑定点集。画布只保存一份选区。
- 代价是需要实现声明对象的查值与映射规则。每个节点登记时核对字段归属、唯一 ID 和组件引用。稳定 ID 或插槽顺序变化仍需评估已有连线。

### C 用 Python 类型定义节点数据，声明由类型派生

```python
@dataclass
class DenoiseInputs:
    image: Annotated[str, ImagePath(preview=True)]

@dataclass
class DenoiseParams:
    strength: float = 0.35

@dataclass
class DenoiseOutputs:
    result: Annotated[str, ImagePath(preview=True)]

DENOISE = NodeDefinition.from_types(
    node_id="AstroPhotoDenoise",
    inputs=DenoiseInputs,
    parameters=DenoiseParams,
    outputs=DenoiseOutputs,
    components=(
        Slider(bind="strength"),
        Preview(inputs=("image",), outputs=("result",), default="result"),
    ),
    backend=lambda ctx: DenoiseOutputs(
        result=denoise_and_return_path(ctx.env, ctx.inputs.image, ctx.parameters.strength),
    ),
)
```

- Core 从字段、注解和默认值生成端口与参数。运行时构造输入和参数实例，Lambda 返回指定结果类型，按字段名发布。CFA 返回 `CfaOutputs(red=r, green_1=g1, green_2=g2, blue=b)`。
- 适合需要一组结构化数据反复复用的扩展。代价是简单节点也需要多个类型、注解解析和宿主类型映射。图像、文件夹和视频同为 str，仍须明确各自的连线语义。

### 跨场景检验

| 场景 | 节点边界与函数实参 | 预览和反馈 |
| --- | --- | --- |
| 单图降噪 | image 路径和 strength 数值进入同一 Python 函数 | 只改展示拉伸时复用计算结果 |
| RGB 合成 | red、green、blue 三个独立单图端口，按角色传三个路径 | 任一通道变化使合成失效 |
| CFA 分解 | 一次分解产生四路输出，分别交给下游 | 按输出和源帧身份选择，避免通道串位 |
| 筛选与叠加 | 筛选导出一个新目录。Stack 接收新目录绝对路径，对其全部参与帧执行一次叠加 | 预览翻页不修改参与集合 |
| 配准 | 目标目录和单张参考图分别接入。逐帧或全局算法分别声明依赖 | 更换参考时失效相应结果 |
| 背景提取、SPCC | 采样点、背景区域和白参考设置走参数。可独立使用的模型图按真实能力提供输出 | 可写组件绑定参数，拟合诊断扩展暂缓 |
| 行星视频（后续） | 视频路径进入独立的质量评估、筛帧和叠加流程，各步保留原始帧号。交付格式另定 | 排名和原始帧号分开，查看某帧不触发重录 |
| 设备采集（后续） | Software 管理设备会话。曝光、换镜和调焦分别显式触发，已完成的图像可交给下游 | 导星曲线、焦位及进度属于运行反馈。请求当前快照不触发硬件动作 |

三案都可以使用逐帧和整组依赖策略。文件夹可能逐帧处理，也可能整组叠加。优先选择当前软件支持的原生批量操作。缺少时由节点声明逐帧能力，见[批处理流程](../02-flows/02-node-preview.md#批处理路径)。当前目录交付需求可用 FOLDER_PATH 表达，暂不据此新增 FRAME_SET。Q24 已确认[一次登记派生两个固定入口](../02-flows/01-workflow.md#注册与发现)。

**选择依据。** A 最接近既有草案。B 让输入、输出、编辑器和 Backend 共享声明对象，适合多端口和交互节点。C 适合主要工作量在复杂数据类型的场景。建议以 B 验证单图降噪、四通道分解与裁剪，重点检查两个同类型节点实例的参数隔离、输出对应关系和组件回写。以下业务示例采用 B。

## 节点声明与 Scope 接口示例

**R3 已确认采用 B+C。** 普通节点省略策略，Core 将本次已连接的输入和参数交给 Backend 一次。正式执行与预览保持相同的依赖语义。以下暂用 `execution` 表达可选策略，名称、参数和具体交付范围待定。

| 节点需求 | 声明草案 | 调用规则 |
| --- | --- | --- |
| 单图、三路 RGB、整目录叠加 | 省略 | 一次调用，分别接收单张路径、三条路径或完整目录路径 |
| 批量处理 | `execution=Batch(source=image, native=run_batch)` | 候选写法。软件具备等价批处理时调用 run_batch 一次，缺少时按节点声明展开指定端口，其他输入如固定参考图保持完整 |
| 相邻多帧 | `Window(frames, size=5)` | 一次传入所需的相邻帧，边界处理由算法确定 |
| 实时来源 | `OnFrame(source)`、`Session()`、`Accumulate(source)` | 分别描述到帧触发、持续会话、增量累计。Software 管理连接与资源，见[实时设计](06-live-and-planetary.md) |

**Q16.2 已选 B。** 同一批处理节点实例只有一套参数值。原生批处理和逐帧调用均复用它，包含降噪强度、裁剪区域、手动采样点和 SPCC 背景参考框。选帧只改变查看对象，不切换参数集。不同实例独立设值。

Lambda 只做实参映射。派生的逐帧策略下 `ctx[image]` 每次是一张文件的路径，正式运行由 Core 按各输出端口汇集结果。原生批量入口一次接收完整目录。仅有单图能力时用 `Batch(source=image)` 派生批量入口。省略 Batch 时只登记原类型。Stack 等整组算法始终以目录路径一次交付。策略属于节点作者的声明，普通画布无需增加选择器。

当前源码由 `src/astrophoto/workflow/node_definition.py` 的 `NodeDefinition.preview` 绑定 `src/astrophoto/workflow/preview/definition.py` 的 `Preview.input/output/both/files`。例如 `src/astrophoto/nodes/folder_source.py` 使用 `Preview.files("source", port="folder_path", cache_input="source", ...)`。

下列 Python 展示本 Feature 的新接口，尚未实现。构造函数、类名和算法名是设计样例。实施时由 AstroPhoto 解析预览声明，核对生成的 ComfyUI V3 端口和新版工作流连线。

```python
# split_cfa.py
image = Input("image", "IMAGE_PATH", preview=True)
red, green_1, green_2, blue = (
    Output(name, "IMAGE_PATH", preview=True)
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
result = Output("result", "IMAGE_PATH", preview=True)
NODE = NodeDefinition(
    node_id="AstroPhotoStack",
    inputs=(frames,), outputs=(result,),
    backend=lambda ctx: stack(ctx.env, ctx[frames], ctx.output_path(result)),
)
```

- 早期用 `preview=Preview(rectangle="crop_region")` 同时表达图像展示和选区。[组件设计](03-node-components.md)建议分别声明 Preview 和几何编辑组件。裁剪与 SPCC 参考区域可以共用矩形编辑，背景提取使用多点编辑。具体绑定语法待 Q15 确认。
- 同样接收 100 帧，示例 CFA 分解查看 `red` 的第 32 帧只依赖第 32 张源图。一次算法可能同时产出该帧的四个通道。叠加查看唯一输出时需要所有参与叠加的帧。端口数量、图像数量和计算依赖分别判断。
- `IMAGE_PATH` 常见于单图，`FOLDER_PATH` 可展开为图像集合。未来原生 `IMAGE` 批次也可按实际可用帧提供选择。是否新增类型或数量字段待定。

例如先叠加再降噪，降噪只读一张合成图。若该图未缓存，上游仍须用完整目录生成它。

## 执行上下文与参数绑定

**R10 已确认 Lambda 显式绑定。** 声明时保存 Lambda。执行时 Core 根据连线和当前参数准备本次调用的 `ctx`，再调用 `backend(ctx)`。绑定关系直接写在节点声明里。算法函数只接收选出的实参，形参名可以和端口名不同。

```python
red = Input("red", "IMAGE_PATH")
green = Input("green", "IMAGE_PATH")
blue = Input("blue", "IMAGE_PATH")
result = Output("result", "IMAGE_PATH", preview=True)
NODE = NodeDefinition(
    node_id="AstroPhotoRGB",
    inputs=(red, green, blue), outputs=(result,),
    backend=lambda ctx: merge_rgb(ctx[red], ctx[green], ctx[blue], ctx.output_path(result)),
)
```

**Q14 暂选 C，按端口类型注入。** 对 `IMAGE_PATH`， `ctx[image]` 直接是本次可读文件的绝对路径字符串。若来源是素材编号，先由来源方解析。算法无须访问素材库或从嵌套对象取路径。路径传递本身不复制文件。预览所需的降采样与算法结果仍由对应步骤生成。

**Q14.1 已确认 B，Software 自行适配。** 软件原生对象留在所属软件内部，不预留软件专属端口。 公共端口约定节点交换的数据。即使两个软件都接收路径，也可能支持不同的文件格式或要求不同的原生对象。接入时逐个核实。

- 能直接读写约定文件的软件直接复用路径。若算法需要原生图像对象，由所属 Software 打开文件，执行后将结果写入 `ctx.output_path(result)`，按该软件的规则释放对象。
- 仅某个操作需要的转换放在节点内部，同一软件多个节点重复使用时再提取到该软件的环境中。Core 不维护各软件之间的类型转换表。
- 例如 A 交付 FITS，B 只接受内部图像对象。B 需有能读入该 FITS 的适配方式。若缺少保留必要数据的转换能力，不能仅凭两端都声明 `IMAGE_PATH` 判定可用。Q23.4 首期只以绝对路径字符串交换图像文件与目录，不新增 `IMAGE_ARRAY`、`ASTRO_IMAGE` 或 `ctx.array()`。Software 或节点可在内部解码并使用数组。未来开发原生 Python 图像算法时再评估跨节点数组传递。

```python
# 示例值，分别对应正式运行和 1/2 预览的实际调用
denoise(env, r"D:\Astro\NGC 7000\Light_0032.fit", 0.45, formal_destination)
denoise(env, r"D:\Astro\.astrophoto\runtime\cache\tab-001\node-1\preview\data\v001\output\file_path\frame-id-032\image.fit", 0.45, preview_destination)
```

路径由本次执行选择，不写回用户的源文件选择。预览传递展示拉伸前的 FITS，正式执行使用全分辨率输入。帧身份、倍率和缓存有效性由 Core 管理。该建议只针对单图路径端口，文件夹和内存图像分别按自身类型设计。

## 节点函数与软件能力

**[R10 已确认](../log.md#软件执行环境与节点边界)。** `NodeDefinition.backend` 引用 Python 函数。输入和参数来自声明，运行时传入软件环境。功能的操作构建留在节点侧，Software 决定调用形式。一个节点可以组织多步处理，多个画布节点仍各自执行。

以下是降噪、CFA 分解和叠加模块的函数示意。相应软件环境的选择与操作结构见 Q12，单图路径类型见 Q14。

```python
def denoise(env, image, strength, destination):
    env.execute(build_denoise(image, strength, destination))

def split_cfa(env, image, r, g1, g2, b):
    env.execute(build_split_cfa(image, r, g1, g2, b))

def stack(env, frames, destination):
    env.execute(build_stack(frames, destination))
```

| 变化 | 在哪里处理 | 保持不变的部分 |
| --- | --- | --- |
| 降噪强度从 0.30 调到 0.45 | 节点参数传入同一个函数 | 软件绑定与环境生命周期 |
| 同一操作的执行方式从单次进程改为持久连接 | Software 内部管理执行环境 | 节点函数、声明和 Core 调度 |
| 新增 CFA 分解 | 在节点侧新增声明、函数和操作构建逻辑 | 已有降噪、叠加函数和已有软件环境 |

操作构建函数可以与对应声明同放在 `denoise.py` 等节点文件内。环境无需增加同名方法或按节点名维护分发表。若一种软件的降噪参数表示噪声估计值，另一种表示混合比例，不能仅凭功能同名直接互换。Q12.1 已确认操作载体由所属软件决定，环境绑定与结果交付见 Q12.2、Q12.3。

## 单图降噪完整示例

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
result = Output("result", "IMAGE_PATH", preview=True)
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
    node_id="AstroPhotoSirilDenoise", display_name="Denoise", description="Reduce image noise.",
    translations=translations,
    inputs=(image,), outputs=(result,), parameters=(strength,),
    components=(Slider(bind=strength), viewer),
    backend=lambda ctx: denoise(
        ctx.env, ctx[image], ctx[strength], ctx.output_path(result),
    ),
)
```

[查看降噪节点线框](../04-frontend/02-node-components.md#降噪节点) · [参数回写流程](../02-flows/02-node-preview.md#组件编辑与参数回写)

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

当开发者不需要自定义滑块时，可以只声明 `components=(viewer,)`，由参数类型生成默认控件。省略 `components` 会自动派生 Preview，显式指定组件后不再补充 Preview。见 [Q13 三种声明](03-node-components.md#降噪节点的三种组件写法)。

**多输出扩展示例。** 当前 `src/astrophoto_software/siril/nodes/denoise.py` 只发布一个降噪结果。以下假设另一项降噪操作实际返回两张可供下游使用的图。按 Q21 分配两个目标。以下片段分别替换函数、端口、预览和绑定。

```python
def denoise(env, image, strength, dst, diff):
    env.execute(build_denoise_with_residual(image, strength, dst, diff))

residual = Output("residual", "IMAGE_PATH", preview=True)
outputs = (result, residual)
viewer = Preview(result, residual, default=result)
backend = lambda ctx: denoise(ctx.env, ctx[image], ctx[strength], ctx.output_path(result), ctx.output_path(residual))
```

一个 viewer 生成两个切换项。要纳入输入对照，可将 `image` 加入 viewer。若只需要展示输入减输出的差值，可另议由分析组件按需计算，明确标为差值，避免虚构软件产物。CFA 示例直接使用 `Preview(red, green_1, green_2, blue)`，形成四个切换项，每项各自可有多帧。
