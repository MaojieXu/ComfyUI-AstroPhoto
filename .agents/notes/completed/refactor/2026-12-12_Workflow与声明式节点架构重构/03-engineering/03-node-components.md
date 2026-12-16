# 03.3 声明式组件与参数编辑

[需求与验收](../log.md) · [公共节点定义与执行](02-node-definition.md) · [节点执行与预览流程](../02-flows/02-node-preview.md) · [节点组件与预览线框图](../04-frontend/02-node-components.md)

[降噪节点的三种组件写法](#降噪节点的三种组件写法) · [裁剪节点与选区回写](#裁剪节点与选区回写) · [背景提取选点与 SPCC 背景参考](#背景提取选点与-spcc-背景参考) · [现有预览与组件接入](#现有预览与组件接入)

## 固定组件与业务边界

**已确认。** 前端只按声明装配通用组件、显示数据、校验通用输入并写回参数。节点标识和字段 ID 只用于定位，不能据此切换业务行为。Inspector 与节点共用同一套绑定。业务规则由节点实现，软件差异由 Software 处理。详见 [Step 2.2](../phase2/step-2.2.md#通用组件的边界)。

```text
RectSelector(view=viewer, bind=area)                  → (600, 400, 320, 240) → 裁剪函数
RectSelector(view=viewer, bind=background_reference)  → (600, 400, 320, 240) → 区域均值函数
```

两个矩形使用相同的交互、数值回写和重置规则。组件不读取算法名来决定是否裁切图像。下文的自动采样、空值含义及软件限制均为节点业务示例。

## 降噪节点的三种组件写法

**展示与数据能力相对独立，已确认。** 端口 `preview=True` 表达可预览能力。展示组件引用数据，编辑组件可写回明确绑定的参数。以下示例不增加 `analysis`。

**Q13 选 C，默认生成，显式覆盖。** 下例复用[降噪节点](02-node-definition.md#单图降噪完整示例)的端口对象，仅展示影响布局的字段。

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

## 裁剪节点与选区回写

**已确认组件绑定。** 坐标换算细节见 Q15。 以单张图为例。裁剪框与强度滑块的共同点是写入节点参数。区别在于裁剪框还要知道用户在哪张输入图上编辑。界面只负责选区，实际裁剪由节点函数执行。

```python
"""Crop an image using a selected region."""

from astrophoto.workflow import (
    Input, NodeDefinition, Output, Parameter, Preview, RectSelector,
)

translations = {"zh-CN": {"title": "裁剪", "area": "裁剪区域"}}

def crop(env, image: str, area: tuple[int, int, int, int], destination: str) -> None:
    env.execute(build_crop(image, area, destination))

image = Input("image", "IMAGE_PATH", preview=True)
result = Output("result", "IMAGE_PATH", preview=True)
area = Parameter("area", "Rect", display_name="Crop region", relative_to=image, default=None)
viewer = Preview(image, result, default=image)
selector = RectSelector(view=viewer, bind=area)

NODE = NodeDefinition(
    node_id="AstroPhotoSirilCrop",
    display_name="Crop", translations=translations,
    inputs=(image,), outputs=(result,), parameters=(area,),
    components=(viewer, selector),
    backend=lambda ctx: crop(ctx.env, ctx[image], ctx[area], ctx.output_path(result)),
)
```

- `view` 指定绘制选框的预览，`bind` 指定要编辑的参数。`relative_to` 指向裁剪节点的输入，只有显示该输入时可编辑。切到裁剪结果只看图，不能在已经裁过的图上再次解释原选区。
- 节点参数是唯一保存的选区。建议以本节点全分辨率输入的左上角为原点，向右、向下为正，使用整数像素 `(x, y, width, height)`。上游已旋转或裁剪时，按上游交付给本节点的图像计量。空值表示全图，执行前展开为有效矩形。
- 拖动期间显示临时边框。完成拖动后一次写回四个值，取消拖动保留旧值。节点内、大图窗口、数值框和 Agent 都读写同一参数。写回后使裁剪结果及其下游预览失效，不修改输入图。无效选区应指出越界或尺寸问题。
- 显式保存时，Workflow 只保存全分辨率坐标。预览运行时 Core 按实际输入尺寸换算出本次调用的 `ctx[area]`，不覆盖保存值。正式运行时使用原坐标。软件使用不同坐标约定时，由节点侧的 `build_crop` 完成最后的格式转换。

| 环节 | 示例图像尺寸 | 选区值 |
| --- | --- | --- |
| 用户在缩小图上选区，已扣除界面缩放、平移与留白 | 3000 × 2000 | (300, 200, 1200, 800) |
| 节点保存，用户与 Agent 读回 | 6000 × 4000 | (600, 400, 2400, 1600) |
| 请求 1/2 预览，传给 crop 的值 | 3000 × 2000 | (300, 200, 1200, 800) |
| 正式执行，传给 crop 的值 | 6000 × 4000 | (600, 400, 2400, 1600) |

**Q15.2 已确认。** 按本节点输入和实际预览尺寸映射裁剪框的两端。左上向下取整，右下向上取整，再计算宽高，确保完整覆盖。右、下端点不包含在内。原始横向范围 `[601, 3001)` 在 1/2 预览时取 `[300, 1501)`，正式裁剪仍取原范围。见 [Step 2.2 换算示例](../phase2/step-2.2.md#q15-换算示例)与[裁剪线框](../04-frontend/02-node-components.md#裁剪节点)。

**Q15 批量尺寸已确认。** `Batch(source=image)` 等价于 `Batch(source=image, require_same_size=False)`。默认不检查整批尺寸一致性，节点自身的参数范围和算法约束仍然生效。批量裁剪用 `Batch(source=image, require_same_size=True)` 声明所有参与帧的输入宽高必须一致。尺寸冲突时在算法启动前拒绝整批，保留原选区。见 [Step 2.2 的三帧示例](../phase2/step-2.2.md#q15-批量输入尺寸)。

## 背景提取选点与 SPCC 背景参考

**Q15 设计建议。** 将原草案的 `CropSelector` 泛化为 `RectSelector`。组件只编辑几何数据，参数名和节点函数决定这些数据的业务用途。以下同用 `viewer = Preview(image, result, default=image)`，仅列新增的参数、组件和绑定，省略软件的其他必需参数。

| 节点 | 编辑器 | 参数示例（全分辨率输入像素） | 实际用途 |
| --- | --- | --- | --- |
| Crop | RectSelector | `area = (600, 400, 2400, 1600)` | 输出矩形内部的图像 |
| 背景提取 | PointsSelector | `sample_points = ((400, 300), (5200, 320), (840, 3500))` | 以采样位置拟合背景，对整幅图做校正 |
| SPCC | RectSelector | `background_reference = (600, 400, 320, 240)` | 仅限定背景取样区，校色仍作用于整幅图 |

**背景提取。** 以下声明也适用于批量节点。Q16.2 确认 `sample_points` 只保存一份坐标列表，不按帧编号存储。每帧在相同位置读取自身像素，单独拟合背景。点集保存采样中心，点数由列表得到，不能用自动网格的每行采样数代替。示例点数不代表任意拟合模型的最低要求。

```python
sample_points = Parameter("sample_points", "Points", relative_to=image, default=None)
parameters = (sample_points,)
components = (viewer, PointsSelector(view=viewer, bind=sample_points))
backend = lambda ctx: extract_background(
    ctx.env, ctx[image], ctx[sample_points], ctx.output_path(result),
)
```

节点可约定 `None` 代表自动采样。PointsSelector 只负责添加、移动、删除和清空点，清空时写回空点集。节点决定是否需要补点、如何启用自动采样以及窗口大小和最低点数。前端只显示实际提供的点位和节点反馈。

**SPCC（Q16.1 已选 A）。** 在当前输入图上复用裁剪节点的 `RectSelector`，将选区写入 `background_reference`，不增加独立参考图输入端口。矩形仅限定背景取样区域，校色仍作用于整幅图。白参考光谱和背景异常值剔除容差各自独立。

```python
background_reference = Parameter("background_reference", "Rect", relative_to=image, default=None)
parameters = (background_reference,)
components = (viewer, RectSelector(view=viewer, bind=background_reference))
backend = lambda ctx: spcc(
    ctx.env, ctx[image], ctx[background_reference], ctx.output_path(result),
)
```

建议 `None` 代表软件自动估计背景。空值的含义由各节点约定，通用矩形编辑器不能把 SPCC 的自动模式直接改成整图矩形。切换或清除参考区域不会裁切输入，也不会改变白参考。

**坐标和结果。** 节点内、详情窗口、Agent 和保存的草稿共用一份全分辨率坐标。1/2 预览时，点 (400, 300) 传为 (200, 150)，参考框 (600, 400, 320, 240) 传为 (300, 200, 160, 120)。修改选区或点集后仅使受影响的结果失效。改变显示拉伸不移动采样位置。若更换输入导致原坐标失效，须指出原因。手工输入的点位和区域属于算法参数，本期不引入 `analysis` 或拟合模型输出。

**软件接入边界，未实机验证。** [Siril 背景提取文档](https://siril.readthedocs.io/en/stable/processing/background.html)说明单图可通过 Python 接口设定样本并让 `subsky` 使用已有样本，序列 `seqsubsky` 不支持同一选项。接入时需验证软件能否逐帧应用共享点集。原生批处理不能使用指定点集时，仅可选用已声明且支持手动点位的逐帧路径。[Siril SPCC 文档](https://siril.readthedocs.io/en/stable/processing/color-calibration/spcc.html)列出白参考和背景容差，未从所列命令参数确认矩形传入方式。接入时需验证软件实际采用了所选区域或点位。无此能力时标明不可用，已指定手动参数的请求不得静默改为自动。

见[背景提取线框](../04-frontend/02-node-components.md#背景提取选点)与[SPCC 线框](../04-frontend/02-node-components.md#spcc-背景参考)。

## 现有预览与组件接入

[画布节点与预览详情线框](../04-frontend/02-node-components.md#预览详情与对照)。单端口省略来源选择，单帧省略翻页。空集合和缺帧分别显示原因。

以下路径以当前仓库根目录为起点。建议沿用现有交互，替换来源绑定。无需让每个软件编写自己的 Vue 预览。

| 现有入口 | 从源码核对的行为 | 拟扩充内容 |
| --- | --- | --- |
| `src/astrophoto/workflow/preview/definition.py`、`routes.py` | `Preview` 有单个主端口和可选输出，`get_node_widgets()` 依据模式生成配置 | 每种节点提供有序组件及来源列表，登记时核对方向、端口、可预览性与默认项 |
| `src/frontend/src/node_components/bindings.ts`、`index.ts` | 按节点类型保存一份配置，按 files 或其他模式选择挂载函数 | 每个类型仍一份配置，内部包含组件列表，按组件种类挂载 |
| `src/frontend/src/node_components/preview/inputFiles.ts`、`FileNodePreview.tsx` | 路径和目录可展开。文件候选按路径去重，result 分支读取第一个值 | 先区分输入或输出及端口，再列出该端口的帧。同一路径不能合并不同端口 |
| `src/frontend/src/node_components/preview/NodePreview.tsx` | 支持折叠、拉伸、状态、刷新入口和多文件选择 | 增加来源选择。单来源隐藏，少量可直接切换，较多时可复用单选控件 |
| `src/frontend/src/node_components/preview/Inspector.tsx` | 已有并排、滑动、单图、缩放及分析和工具区域 | 与节点共用选择，比较时明确来源。现有文件预览的未拉伸与拉伸对照不能充当降噪前后对照 |

选择状态至少要区分节点实例、组件、来源方向、端口和帧。请求还要关联当前计算版本。切换时复用已就绪结果，缺失时仅请求必要数据。展示组件不进入算法的 `widgets_values` 顺序，参数控件继续由 `parameters` 生成。计算倍率遵循全局设置，不沿用旧的节点倍率覆盖。
