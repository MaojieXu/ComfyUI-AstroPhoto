# Phase 4 · Siril 全量迁移与清理

[交付总览](../../../completed/refactor/2026-12-12_Workflow与声明式节点架构重构/plan.md) · [需求与决策](../../../completed/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md) · [上一阶段](../../../completed/refactor/2026-12-12_Workflow与声明式节点架构重构/phase3/plan.md) · [Closure](../../../completed/refactor/2026-12-12_Workflow与声明式节点架构重构/closure/plan.md)

**已暂缓。** 见[恢复条件](log.md)。 以 Phase 1 的业务基线、Phase 2 的 Core 与 Python 样本和 Phase 3 的工具消费契约为输入。将全部 66 项 Siril 能力按职责分批改写，保留正式处理、软件校验、业务输出和公开接口的独立责任。

在 `src/astrophoto_software/siril/nodes/` 内按下表从简单到复杂迁移。每个节点直接导出新 NODE，保留软件特定的命令构建。参数范围、单位、模式联动、默认值、可用条件、端口、依赖、组件、预览能力和输出责任逐行可查。

R1–R4、R7–R12。验收 S1–S7、S10–S13。

以 Phase 1 记录的原始能力为分母，分别核对业务、声明与实际类型。按文件互斥原则并行开发，统一合入登记表与派生物。

**本页定位**

[开发步骤](#开发步骤) · [登记入口与消费者](#登记入口与消费者) · [节点改写示例](#节点改写示例) · [逐批替换与清理](#逐批替换与清理) · [局部并行的分组建议](#局部并行的分组建议) · [删除条件](#删除条件) · [测试场景与验收](#测试场景与验收) · [交接清单](#交接清单)

## 开发步骤

按表内顺序交付。字母后缀表示同一步的分项。接口名和样例数值用于说明设计，按实际签名与软件约束核实。记录实际增删改、移动或合并路径、调用方、偏差与待测项。同步派生物及长期契约。测试编写和运行、独立审查统一放到 Closure。

| 步骤 | 工作 | 交付结果 |
| --- | --- | --- |
| 4.1 核对 66 项能力 | 回填步骤 1.1 原能力表，按 Siril 登记键清点 64 项旧私有声明与 2 项旧公共声明，排除五项 Core 和测试扩展。先检查公共签名、参数提示和预览缺口 | 每项原能力有唯一负责人、候选批次、原路径与目标路径。按能力标识求差集，不按类型数量相减 |
| 4.2 校准、预处理、配准与叠加 | 核对固定参考、序列顺序与剔除图 | 逐项记录参数、调用条件与实际输出 |
| 4.3 CFA、通道与色彩处理 | 核对Bayer 排列、通道角色、缺帧与重建 | 逐项记录参数、调用条件与实际输出 |
| 4.4 背景、解析与色彩校准 | 核对星表、白参考、选区及手动采样能力 | 逐项记录参数、调用条件与实际输出 |
| 4.5 拉伸、降噪、几何与细节 | 核对数值范围、图像尺寸、PSF 和算法显示分离 | 逐项记录参数、调用条件与实际输出 |
| 4.6 测量、运算与导出 | 核对测量表、目录交付、显式导出路径与副作用 | 逐项记录参数、调用条件与实际输出 |
| 4.7 集中登记 | 汇总负责人统一维护 Bundle、registry、分组、目录、翻译、实际可用性、节点文档与发行边界。每批和所属登记一起切换 | 每个类型始终只有一个有效入口。派生批量类型不增加第二份手工声明。不用新旧转换器 |
| 4.8 清理旧链 | 反查从宿主到节点的入口、工具、前端、脚本及发行内容。按下方删除条件清理最后的旧消费者与旧实现 | 新声明直达 V3 与 Backend，预览统一走 Core。适配测试文件和夹具的变更单独记入 Closure |
| 4.9 交付全量对照 | 按新业务路径从注册表反向匹配原能力，核对未映射项、派生类型、新增项和差异原因 | Closure 取得冻结的迁移表、测试影响表、失败线索、CLI 样本要求及实际目标清单 |

## 九项代表能力的接入顺序

原 Phase 2 的九项软件试点并入本阶段各自批次，各迁移一次。4.2 处理 stacking，4.3 处理 split_cfa 与 rgb_composition，4.4 处理 background 与 spcc，4.5 处理 autostretch、asinh、denoise 与 cropping。先用每批代表节点核查公共接口，再推广到同类节点。AutoStretch 正式执行脱离 `previews.execute_current()`，核对 I-020、输出路径与实际消费者。

以下路径相对 `src/astrophoto_software/siril/nodes/`。名称为当前定位线索，避免照抄示例创建同义节点。

| 文件 | 要保留或核查的特性 |
| --- | --- |
| `autostretch.py`、`asinh.py`、`denoise.py` | 区分算法拉伸与显示拉伸。现有 Asinh 的 strength 下限为 1，降噪使用 modulation。0.45 等示例不能套到 Asinh |
| `cropping.py`、`background.py`、`spcc.py` | 核对坐标与软件调用。每行样本数不能代替手动点集，背景容差不能代替矩形。保留白参考、星表等实际依赖 |
| `split_cfa.py`、`rgb_composition.py` | 区分四路同源输出与三路不同输入，保留已有可选组合 |
| `stacking.py` | 实际参与集合、剔除模式及可选剔除图。选择条件由上游负责 |

## 单图与软件接入的模板

先选取一条真实软件链。节点之间用文件路径交付，资源由 Software 持有。软件不可用时独立的 Core 源图继续工作。

```mermaid
flowchart LR
    A[Core 提供输入和参数] --> B[Python 降噪函数]
    B --> K[节点侧构建降噪操作]
    K --> C[调用所属软件接口]
    C -->|示例一| D[软件甲的能力实现]
    C -->|示例二| E[软件乙的能力实现]
    D --> F[Core 汇集产物与返回值]
    E --> F
    F --> G[Core 按端口交付]
```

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

以上是降噪接口草案，迁移时按实际算法取参数名和范围。用户改值后先更新草稿，旧图立即失效。

## 手动参数的实际消费

### 背景提取选点与 SPCC 背景参考

**Q15 设计建议。** 将原草案的 `CropSelector` 泛化为 `RectSelector`。组件只编辑几何数据，参数名和节点函数决定这些数据的业务用途。选点与矩形使用Phase 2 的组件绑定，下面核对软件实际收到的参数。

| 节点 | 编辑器 | 参数示例（全分辨率输入像素） | 实际用途 |
| --- | --- | --- | --- |
| Crop | RectSelector | `area = (600, 400, 2400, 1600)` | 输出矩形内部的图像 |
| 背景提取 | PointsSelector | `sample_points = ((400, 300), (5200, 320), (840, 3500))` | 以采样位置拟合背景，对整幅图做校正 |
| SPCC | RectSelector | `background_reference = (600, 400, 320, 240)` | 仅限定背景取样区，校色仍作用于整幅图 |

**背景提取。** Phase 2的点集绑定也适用于批量节点。Q16.2 确认 `sample_points` 只保存一份坐标列表，不按帧编号存储。每帧在相同位置读取自身像素，单独拟合背景。点集保存采样中心，点数由列表得到，不能用自动网格的每行采样数代替。示例点数不代表任意拟合模型的最低要求。

建议 `None` 代表自动采样。手动模式可添加、移动、删除点，保存的是具体坐标。手动清空点集时提示继续添加或明确切回自动。若软件能返回自动点位，可将它们复制为可编辑点集。无法读取实际点位时，界面不绘制推测的点。采样窗口大小与最低点数由具体节点和拟合方式决定。

**SPCC（Q16.1 已选 A）。** 在当前输入图上复用裁剪节点的 `RectSelector`，将选区写入 `background_reference`，不增加独立参考图输入端口。矩形仅限定背景取样区域，校色仍作用于整幅图。白参考光谱和背景异常值剔除容差各自独立。

建议 `None` 代表软件自动估计背景。空值的含义由各节点约定，通用矩形编辑器不能把 SPCC 的自动模式直接改成整图矩形。切换或清除参考区域不会裁切输入，也不会改变白参考。

**坐标和结果。** 节点内、详情窗口、Agent 和保存的草稿共用一份全分辨率坐标。1/2 预览时，点 (400, 300) 传为 (200, 150)，参考框 (600, 400, 320, 240) 传为 (300, 200, 160, 120)。修改选区或点集后仅使受影响的结果失效。改变显示拉伸不移动采样位置。若更换输入导致原坐标失效，须指出原因。手工输入的点位和区域属于算法参数，本期不引入 `analysis` 或拟合模型输出。

**软件接入边界，未实机验证。** Siril 背景提取文档说明单图可通过 Python 接口设定样本并让 `subsky` 使用已有样本，序列 `seqsubsky` 不支持同一选项。接入时需验证软件能否逐帧应用共享点集。原生批处理不能使用指定点集时，仅可选用已声明且支持手动点位的逐帧路径。Siril SPCC 文档列出白参考和背景容差，未从所列命令参数确认矩形传入方式。接入时需验证软件实际采用了所选区域或点位。无此能力时标明不可用，已指定手动参数的请求不得静默改为自动。

## 多输入、多输出与整组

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

```mermaid
flowchart TD
    A[收到已筛选的目录] --> B{当前软件能按所选参数原生批处理吗}
    B -->|支持| C[节点组织一次原生序列操作]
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

示例的 red 等端口名用于解释绑定。批处理声明只展开图像来源。显示第 32 帧既不减少正式处理集合，也不替换固定参考。整组算法以独立目录为输入，失败清单不得混入目录。


### 代表能力的验收条件

| 场景 | 操作 | 验收预期 |
| --- | --- | --- |
| S1–S4 Core 与单图 | 禁用 Siril，取源文件和目录预览。启用后接 AutoStretch，再运行 Asinh | Core 不依赖 Siril，新声明不走旧包装。两算法参数、命令、调用次数、正式文件均能独立核对 |
| S5、S13 共享环境 | 三个同软件节点连续运行，只改中间节点并取其预览，再使中间失败 | 上游可复用，下游不抢跑。三份独立结果，失败能定位，已完成上游仍可读 |
| S6 空间参数 | 两帧背景不同，在第二帧移动点位，分别运行预览与正式处理，另测不支持的手动模式 | 两帧共享新坐标、各自拟合。记录软件实际采样证据。无支持时明确拒绝，不能将控件回写记为算法通过 |
| S6、S11 通道与身份 | CFA 第 32 帧切换到缺少该帧的输出，另重排 RGB 输入 | 缺帧明确提示。合成按角色读取，通道变化使比较基准失效 |
| S7 目录与分支 | 100 → 17 → 12，另测筛选失败和同一目录按需预览 | 分别核对新目录成员及 Stack 实读集合。旧图不混入，未完成筛选不发布，翻页不改变参与帧 |

## 登记入口与消费者

### 节点注册与发现

```text
迁移前 get_node_list()
├── core_node_types() → Core registry
└── extension.node_types() → Siril registry
    ├── 64 个 DEFINITION → Siril 私有 NodeDefinition（旧）
    └── 2 个 DECLARATION → 现有公共 NodeDefinition（旧）→ _registered_declaration 转回私有类型

目标  本 Feature 新节点声明 + 所属分组 → 宿主 V3 节点与可用性 → 前端 / node_search / node_describe
                            └→ 生成或核对翻译、Schema、文档、测试映射和发行清单
```

```text
迁移前（8003f16f）                                  迁移目标
64 个 Siril 私有 DEFINITION ──────────────────┐
                                               ├→ 本 Feature 新节点声明 → V3 装配与正式执行
 2 个现有公共 DECLARATION（AutoStretch、Asinh）─┘                     └→ 按声明接入 Core Preview
```

**Q4 已确认**。以本 Feature 的新接口草案所定义的职责为目标。当前公共类和目标草案同名，按新版接口能否直接完成装配、计算及预览判断迁移。以 AutoStretch 为例，今天已有 `DECLARATION`，仍需按新设计表达输入输出、参数、算法后端、计算范围与预览能力，并去掉注册时转回私有类型的步骤。

| 源码或消费方 | 迁移要求 |
| --- | --- |
| `src/astrophoto_software/siril/nodes/` | 64 个私有声明和 `autostretch.py`、`asinh.py` 两个公共声明全部直接改用新接口。按节点保留实际命令、参数语义、算法和产物，不先迁到旧公共类 |
| `src/astrophoto_software/siril/node_definition.py`、`registry.py` | 删除私有声明模块与 `_registered_declaration()`，注册入口直接消费新接口。现有公共声明的调用方同步迁移，不维护旧构造签名、旧图转换或双轨装配 |
| `src/astrophoto_software/siril/commands.py`、`scripts/node_locales.py` | `catalogue()` 目前读取旧记录的 `describe()`，翻译脚本读取 `node_id` 和 `locale`。迁移时单独核对目录与翻译派生，命令构建由各软件的节点维护 |
| `src/astrophoto_software/siril/frontend/index.ts`、`src/astrophoto/workflow/preview/inspection.py` | 接入 Core Preview，移除 Siril 专用预览回退。保留 Siril 正式处理与 Core 独立文件预览 |
| `tests/packaging/test_contents.py`、`scripts/release.py`、`src/astrophoto_software/siril/tests/fixtures/siril_schema.json` | 迁移核对既有发行与测试引用，按新版契约更新快照。用新图验收，不要求旧版字段逐项不变 |

两种旧声明都要直接改写。上面的数量来自历史盘点，按步骤 1.1 的实测能力表解释差异。每项记录原类型、算法、参数、输出、当前消费者、迁移后文件、派生类型和预览支持情况。

## 节点改写示例

从旧定义提取真正的算法和约束，在所属节点模块构造软件操作。以下展示命令参数和公共绑定的衔接，实际迁移保留原算法所有有效选项。

```python
# nodes/denoise.py
def denoise(env, image, modulation, destination):
    step = SirilStep("denoise", options={"mod": modulation})
    script = SirilScript(source=image, steps=(step,), outputs={"result": destination})
    env.execute(script)
```

```python
image = Input("image", "IMAGE_PATH", preview=True)
result = Output("result", "IMAGE_PATH", preview=True)
modulation = Parameter("modulation", "Float", default=1.0)
NODE = NodeDefinition(
    node_id="AstroPhotoSiril_denoise",
    inputs=(image,), outputs=(result,), parameters=(modulation,),
    backend=lambda ctx: denoise(
        ctx.env, ctx[image], ctx[modulation], ctx.output_path(result),
    ),
)
```

示例只展开混合比例，实际仍需检查 0 < modulation ≤ 1、算法模式、迭代等约束。原生对象由 Software 释放。省略 components 自动展示所有可预览来源，显式列表覆盖，空元组关闭额外展示。作用与副作用写入参数说明和 tuning，英文原文配节点内 translations。

### 多输入、多输出和批量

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

```mermaid
flowchart TD
    A[收到已筛选的目录] --> B{当前软件能按所选参数原生批处理吗}
    B -->|支持| C[节点组织一次原生序列操作]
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

CFA 槽位根据实际 Bayer 排列解释。逐帧预览只计算所选帧，正式交付按输出建独立目录。固定参考图不随来源展开。整组叠加一次接收完整目录。批量默认 stop，可靠识别成功帧时允许 skip，失败明细放在目录外。手动点或矩形无法传给软件时须明确说明限制。

## 逐批替换与清理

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

每个业务模块导出一个 NODE，在所属 registry 中登记一次。组级环境优先，其他继承 Bundle。生成文件按本轮所有必需端口一起发布，已有引用与数值直接返回。正式 current 仅在成功时切换，旧读者用完再释放。预览只保留 current 和 best，展示拉伸不写入下游。

### 单行回填示例

| 原业务 | 需要逐项填写的结果 |
| --- | --- |
| 自动拉伸 | 原 autostretch.py → 实际新模块与符号、运行环境、文件和正式结果端口、旧 previews.execute_current 的替代调用、当前预览来源、调用方及待验证项 |
| 目录处理 | 原单图与目录输入条件 → 派生类型与固定端口、原生能力、逐帧等价性、选帧对应和失败清单 |
| 非图像结果 | 原测量文件或数值 → 交付路径、字段类型、单位、实际消费者。保留业务数据，不新建通用分析组件 |

## 局部并行的分组建议

这些是开发时的分工，不改变用户看到的业务分组。按步骤 1.1 结果拆分，先完成具有共享前置能力的节点。

| 批次 | 涉及的业务 | 每批额外核对 |
| --- | --- | --- |
| A | 拉伸、颜色、几何、降噪、星点与细节处理 | 参数范围、软件模式、图像尺寸、必要的 PSF、蒙版或参考图 |
| B | 校准、坏像素、配准、叠加、CFA 与通道 | 固定参考、角色、逐帧或整组依赖、输出可选性、帧身份和新目录 |
| C | 背景、天球解析、色彩校准、测量与高级运算 | 星表、插件、空间参数、表格和非图像产物。保留现有业务输出，暂缓通用 Analysis |
| D | 剩余跨组依赖、导出及正式结果消费者 | 显式导出路径、入库副作用、用户文件归属，预览不触发永久写入 |

A、B、C 中依赖就绪且文件互斥的节点可并行。涉及同一运行入口、共享脚本或配套生产者与消费者时安排同批。主 Agent 统一处理公共接口、前端、清单和生成物。发现多处同类适配缺口时先回到公共职责修正，再继续铺开。

## 删除条件

| 目标 | 删除前要确认的事实 |
| --- | --- |
| Siril 私有 `node_definition.py`、`_registered_declaration()` | 全部原私有声明以及 AutoStretch、Asinh 已改写，registry、目录、翻译与装配不再读取旧对象 |
| 原公共声明及旧 Preview 构造方式 | Core 和所有软件节点均切换，Widget 配置及调用方直接消费新声明。按符号和调用关系判断，允许复用原模块路径 |
| Siril 专用预览、旧调参和节点倍率覆盖 | 正式算法不再依赖旧预览，前端、Agent 和软件路由消费者已处理。独立 HTTP 的业务责任和校验已逐项核对 |
| 重复人工清单 | 新派生路径覆盖实际使用方，发行包仍含所需资源。具有独立用途的命令目录、输入校验和软件执行能力保留 |

## 测试场景与验收

### Siril 全量迁移与旧入口清理

- **S1–S3。** 由宿主枚举追到每项原能力，再由新类型反向追踪。核对 V3、翻译、Schema、目录、发行内容和新版工作流保存重开。构造遗漏一项、重复登记、重新包回旧类型的反例，检查清单能识别差异。
- **S4–S7、S13。** 每批选择真实算法验证命令、调用次数、参与帧和文件内容。覆盖原生失败、缺固定参考、可选端口缺件、单帧缺失、参数不支持和全分辨率处理。记录各批实机覆盖分母。
- **S10–S12。** 从试点外选择新迁节点，通过同组工具读定义、改参数、取图、执行及取回产物。关闭 Siril 后，前端和 Agent 同步反映不可用，Core 本地预览仍工作。

## 交接清单

- 所有基线项均须说明迁移去向。未迁、能力受限、未验证、已通过分别统计。没有旧版工作流回放要求。仅改导入名、只核对总数或只展示试点结果都不足以证明全量迁移。

## 设计出处

[迁移范围](../../../completed/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/01-architecture.md#节点注册与发现) · [操作构建边界](../../../completed/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/07-software-operation.md#节点登记与操作执行的边界)
