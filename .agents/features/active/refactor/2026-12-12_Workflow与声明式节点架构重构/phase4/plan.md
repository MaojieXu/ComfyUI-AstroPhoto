# Phase 4 · Siril 全量迁移与清理

[交付总览](../plan.md) · [需求与决策](../log.md) · [上一阶段](../phase3/plan.md) · [Closure](../closure/plan.md)

**待开始。** 以 Phase 1 的业务基线、Phase 2 的节点样本和 Phase 3 的工具消费契约为输入。将剩余算法按职责分批改写，保留正式处理、软件校验、业务输出和公开接口的独立责任。

在 `src/astrophoto_software/siril/nodes/` 内按下表从简单到复杂迁移。每个节点直接导出新 NODE，保留软件特定的命令构建。参数范围、单位、模式联动、默认值、可用条件、端口、依赖、组件、预览能力和输出责任逐行可查。

R1–R4、R7–R12。验收 S1–S7、S10–S13。

以 Phase 1 记录的原始能力为分母，分别核对业务、声明与实际类型。按文件互斥原则并行开发，统一合入登记表与派生物。

**本页定位**

[开发步骤](#开发步骤) · [登记入口与消费者](#登记入口与消费者) · [节点改写示例](#节点改写示例) · [逐批替换与清理](#逐批替换与清理) · [局部并行的分组建议](#局部并行的分组建议) · [删除条件](#删除条件) · [测试场景与验收](#测试场景与验收) · [交接清单](#交接清单)

## 开发步骤

按表内顺序交付。字母后缀表示同一步的分项。接口名和样例数值用于说明设计，按实际签名与软件约束核实。记录实际增删改、移动或合并路径、调用方、偏差与待测项。同步派生物及长期契约。测试编写和运行、独立审查统一放到 Closure。

| 步骤 | 工作 | 交付结果 |
| --- | --- | --- |
| 4.1 确定剩余集合 | 回填步骤 1.1 原能力表，扣除 Phase 1 和 Phase 2 已切换的业务。先检查公共签名、参数提示和预览缺口 | 每项原能力有唯一负责人、候选批次、原路径与目标路径。按能力标识求差集，不按类型数量相减 |
| 4.2 校准、预处理、配准与叠加 | 核对固定参考、序列顺序与剔除图 | 逐项记录参数、调用条件与实际输出 |
| 4.3 CFA、通道与色彩处理 | 核对Bayer 排列、通道角色、缺帧与重建 | 逐项记录参数、调用条件与实际输出 |
| 4.4 背景、解析与色彩校准 | 核对星表、白参考、选区及手动采样能力 | 逐项记录参数、调用条件与实际输出 |
| 4.5 拉伸、降噪、几何与细节 | 核对数值范围、图像尺寸、PSF 和算法显示分离 | 逐项记录参数、调用条件与实际输出 |
| 4.6 测量、运算与导出 | 核对测量表、目录交付、显式导出路径与副作用 | 逐项记录参数、调用条件与实际输出 |
| 4.7 集中登记 | 汇总负责人统一维护 Bundle、registry、分组、目录、翻译、实际可用性、节点文档与发行边界。每批和所属登记一起切换 | 每个类型始终只有一个有效入口。派生批量类型不增加第二份手工声明。不用新旧转换器 |
| 4.8 清理旧链 | 反查从宿主到节点的入口、工具、前端、脚本及发行内容。按下方删除条件清理最后的旧消费者与旧实现 | 新声明直达 V3 与 Backend，预览统一走 Core。适配测试文件和夹具的变更单独记入 Closure |
| 4.9 交付全量对照 | 按新业务路径从注册表反向匹配原能力，核对未映射项、派生类型、新增项和差异原因 | Closure 取得冻结的迁移表、测试影响表、失败线索、CLI 样本要求及实际目标清单 |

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

[迁移范围](../03-engineering/01-architecture.md#节点注册与发现) · [操作构建边界](../03-engineering/07-software-operation.md#节点登记与操作执行的边界)
