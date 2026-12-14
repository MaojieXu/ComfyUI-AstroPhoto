# Phase 1 · 节点架构与执行系统

[交付总览](../plan.md) · [需求与决策](../log.md) · [下一阶段](../phase2/plan.md)

**待开始。** 从现有装配链建立迁移基线，再让开发者用一份 NODE 声明登记节点。第一条正式处理链是 FileSource → Siril AutoStretch → 全分辨率 FITS。预览和正式执行复用算法，各自管理输入与产物。

R1–R13 的基线。实现 R1、R2、R3、R7–R13，验收 S1–S4、S6、S7、S10、S12–S14。

以实施当日工作树为准。既有架构表基于 `8003f16f` 附近的代码，只作定位线索。步骤 1.1 只做基线盘点，1.2 起才改业务。

**本页定位**

[开发步骤](#开发步骤) · [从哪里开始追踪](#从哪里开始追踪) · [如何形成两份底稿](#如何形成两份底稿) · [清单格式与分工](#清单格式与分工) · [节点作者应能交付什么](#节点作者应能交付什么) · [登记和派生](#登记和派生) · [并行边界](#并行边界) · [运行时如何调用节点](#运行时如何调用节点) · [参数与结果](#参数与结果) · [调用策略](#调用策略) · [正式输出与依赖](#正式输出与依赖) · [测试场景与验收](#测试场景与验收) · [交接清单](#交接清单)

## 开发步骤

按表内顺序交付。字母后缀表示同一步的分项。接口名和样例数值用于说明设计，按实际签名与软件约束核实。记录实际增删改、移动或合并路径、调用方、偏差与待测项。同步派生物及长期契约。测试编写和运行、独立审查统一放到 Closure。

| 步骤 | 工作 | 交付结果 |
| --- | --- | --- |
| 1.1a 探查边界 | 只读核对当前工作树，输出迁移与验证底稿，尚不改业务和测试、不启动宿主 | 先完成基线再改接口 |
| 1.1b 固定起点 | 记录仓库、分支、完整 HEAD、未提交改动及所属工作。区分仓库版本、目标宿主加载路径与可用软件版本 | 能还原本次审查范围，未能核实的环境单列 |
| 1.1c 盘点登记 | 从 `__init__.py`、`src/astrophoto/host/extension.py` 的 `get_node_list()` 追到 Core 与 Siril 的 Bundle、registry、节点模块、V3 构造和预览入口 | 列出每项原业务能力及所有类型 ID。核对历史 Core 5 项、Siril 64 项私有声明和 2 项旧公共声明，逐项解释差异 |
| 1.1d 盘点读写 | 从文件源追到处理、预览、正式结果、导出和入库。区分原件、缓存、保存文件的创建者、读者和清理者 | 标出 AutoStretch 正式执行绕经旧预览、批处理目录、可选输出和跨分支引用 |
| 1.1e 盘点消费者 | 交叉核对命令目录、翻译、前端 Widget、画布桥、MCP 分类和工具、HTTP、文档、发行脚本、Schema 与测试引用 | 每个拟删除入口有消费者、替代路径、切换阶段和最后删除条件 |
| 1.1f 分配试点与后续批次 | 按单图拉伸、降噪、裁剪、背景选点、SPCC、CFA、RGB、原生批量、逐帧与叠加选取试点，确认实际算法、端口、前置数据与软件限制。将试点和剩余业务逐行分配 | 分开计量原业务、目标声明和派生类型。已在步骤 1.9 迁移的试点只计一次 |
| 1.1g 记录验收缺口 | 逐项匹配 S1–S14 与已有用例和所需环境，记录历史失败、跳过条件和缺失场景 | Closure 可直接按清单追踪旧断言和新增验证。无执行证据的项保持未验证 |
| 1.2a 公共定义 | 核对 `src/astrophoto/workflow/node_definition.py` 和 `workflow/preview/definition.py`，定义 NODE、Input、Output、Parameter、可选 execution、backend 与组件对象 | 一个字段一个对象，ID 用于序列化。声明与实例值分离，生成目标、已有文件和直接返回值可区分 |
| 1.2b 绑定 | 在装配时核对 ID、引用归属、方向、默认预览来源、空间参数 relative_to 与组件 bind。约定 Lambda 所需 ctx 的公开行为 | 登记不读图、不启动软件、不运行算法。非法绑定能定位到类型和字段 |
| 1.3a 组件派生 | 按 Q13 区分省略、显式列表、空元组。没有自定义控件的参数按类型派生，已绑定的参数只生成一份控件 | Preview 来源按输入再输出排列。无来源时不生成。展示不占参数序号，组件可见性不影响取图 |
| 1.3b Feedback 预留 | 可省略字段或声明 ID 与类型，不引入实时状态、采集或订阅 | 登记后能查到字段定义 |
| 1.4a 登记与宿主装配 | 核对 `src/astrophoto/nodes/registry.py`、`src/astrophoto_software/siril/registry.py` 和 Bundle。保留分组顺序，按声明派生 V3 类型、插槽和可用性 | 普通类型一项，声明批量的算法派生单图和目录两个固定类型，各有稳定 ID。固定参考图保持单图。装配保留环境提供者的归属 |
| 1.4b 元数据 | 按 Q20 以英文描述及节点内 translations 为源，分别派生名称、description 和可选 tuning。核对 `scripts/node_locales.py`、节点目录和 Agent 描述 | 同一字段只维护一份，缺译逐字段回退。预留 Feedback 的 ID 和类型，省略时无运行开销 |
| 1.4c 处理 Q3 补充 | 追踪 Siril 的 `commands.py`、`command_presentation.py`、`session.py`、`preview_routes.py` 与目录调用方。将分组展示、外部输入校验、节点内操作构建分别归位 | 首批节点切换前明确目录和翻译怎样读取新版声明。无需新增操作注册表。打包沿用 ComfyUI 机制 |
| 1.5 注入环境 | 从 `src/astrophoto_software/siril/bundle.py`、registry 和宿主装配进入。组级提供方法优先，其余继承 Bundle。实际调用时解析 `ctx.env` | 批量、单图和预览继承同一归属。覆盖组不可用时报告对应环境错误。Core 纯 Python 节点无需外部软件 |
| 1.6 准备实参 | 按连线、端口对象和当前实例参数创建本轮 ctx。软件负责读写原生格式、进程、取消和释放。节点内部构建命令 | `ctx[image]` 取得文件绝对路径，文件夹取得目录绝对路径。标量保持类型，RGB 按角色显式传参。每轮独立工作区 |
| 1.7 发布输出 | 结合 `src/astrophoto/workflow/execution/inputs.py`、`workflow/results.py` 和 `storage/node_results.py` 统一归属、路径分配、收集、发布、读者释放 | 生成文件由 Core 按端口收集。已有路径、数值和文本直接返回。按本轮模式判断必需端口，混合输出同批生效 |
| 1.8a 确定 Q10.1 | 为默认一次调用、批量映射、整组算法规定输入集合、固定参考、结果对应、取消与失败语义。让预览引擎复用同一依赖判断 | 普通单图、RGB 和 Stack 均省略策略，调用一次。只有明确声明的批处理才可展开指定端口 |
| 1.8b 批量交付 | 执行前按所选参数判定原生等价能力。缺少时才允许采用声明的逐帧算法。按端口汇集目录，失败表单独交付 | stop 默认停止。skip 仅在每帧成功可判时可选。已启动的原生任务失败不得自动逐帧重跑 |
| 1.9 最小真实链 | 迁移 `src/astrophoto/nodes/file_source.py` 与 `src/astrophoto_software/siril/nodes/autostretch.py`。拆开正式算法与 `previews.execute_current()`，核对 `processing.py`、工作区、色彩空间准备、正式结果端口及其消费者 | 文件源交付原件引用，AutoStretch 由软件执行并写入独立目标。正式处理无需创建旧预览会话。I-020 追踪至实际调用点 |

## 从哪里开始追踪

以下是已有设计记录中的阅读入口。按当前工作树逐条核对，登记源码位置、调用方向与证据。历史数量、路径或调用关系若发生变化，保留两边的差异。

```text
迁移前 get_node_list()
├── core_node_types() → Core registry
└── extension.node_types() → Siril registry
    ├── 64 个 DEFINITION → Siril 私有 NodeDefinition（旧）
    └── 2 个 DECLARATION → 现有公共 NodeDefinition（旧）→ _registered_declaration 转回私有类型

目标  本 Feature 新节点声明 + 所属分组 → 宿主 V3 节点与可用性 → 前端 / node_search / node_describe
                            └→ 生成或核对翻译、Schema、文档、测试映射和发行清单
```

下表使用仓库根相对路径。函数链是阅读入口，右栏说明对应的改造目标。

| 入口文件 | 现有函数或类型 | 职责与设计衔接 |
| --- | --- | --- |
| `src/astrophoto/host/extension.py` | `AstroPhotoExtension.get_node_list()` | 合并 Core 和各扩展的节点类型，保持注册次序与 V3 契约 |
| `src/astrophoto_software/siril/registry.py` | `node_types()`、`_registered_declaration()` | 改用新声明装配全部节点，删除将公共声明转回 Siril 旧类型的包装器 |
| `src/astrophoto/workflow/node_definition.py` | `NodeDefinition.load() → define_schema() / execute() → node_output()` | 现有公共接口也属旧版。按本 Feature 的声明、执行策略与预览设计改造，保留 V3 装配和执行职责 |
| `src/astrophoto/workflow/preview/routes.py` | `get_node_widgets()`、`display_fits_preview()` | 传递控件绑定，分发 FITS 预览；需对接端口声明和全局倍率 |
| `src/astrophoto/workflow/preview/file_chain.py` | `display_cached()` | 定位标签与节点，解析文件，准备计算帧并渲染 |
| `src/astrophoto/workflow/preview/file_cache.py` | `input_frame()`、`current_file()`、`evict()` | 核对源修订、倍率和缓存文件；现有输入淘汰规则不自动套用到输出 |
| `src/astrophoto/storage/node_results.py` | `tab_node_scope()`、`NodeResultStore.sync_page()` | 缓存归属和回收，区分节点执行身份与工具目标编号 |
| `src/astrophoto/workflow/preview/inspection.py` | `NodeTuning.inspect() / compare()` | 解析输入引用，读取当前结果。现行单节点对照未提供任意两版本比较 |
| `src/astrophoto/mcp/discovery.py` | `category_for()` | 将当前三个分类的相关能力统一展示，保留渐进发现 |
| `src/astrophoto/mcp/tools/canvas.py` | `register_canvas_tools()` | 读图、节点发现和现有五类编辑命令，衔接整图和补丁工具 |
| `src/astrophoto/mcp/tools/node_tuning.py` | `register_node_tools()` | 单节点参数、引用和图片反馈 |
| `src/astrophoto/mcp/tools/workflow.py` | `register_workflow_tools()` | 文件、执行与产物工具，沿用显式保存 |
| `src/astrophoto/host/services/canvas.py` | `CanvasCalls.dispatch() / receipt() / compare()` | MCP 经公开服务调用画布，收取或回查结果 |
| `src/astrophoto/workflow/canvas/service.py` | `dispatch_command() → CanvasBroker.dispatch() / finish()` | 页面命令分发和回执。整图与大图返回需重新核实消息大小与回执校验 |
| `src/frontend/src/host/canvasBridge.ts` | `startCanvasBridge() → handle() → current() / revision()` | WebSocket、当前画布和草稿修订；异步应用前复核目标 |
| `src/frontend/src/host/canvasActions.ts` | `applyEdits() / editableWidgets() / history()` | 复用控件约束、通知与重绘，替换旧命令解析 |
| `src/frontend/src/host/workflowActions.ts` | `workflowAction()` | 读取原生文件、打开和另存，独立于在线补丁 |
| `src/frontend/src/host/canvasRun.ts` | `runCanvas()` | 宿主执行转换与提交回执，核实与队列内部实现的耦合 |
| `src/astrophoto/host/services/workflow.py` | `WorkflowCalls.execution_status() / execution_cancel() / artifact()` | 调用 `workflow/execution/service.py` 的 `WorkflowExecution`，查询、取消及解析产物 |

### 需要同时追踪的四条路径

```mermaid
flowchart TD
    A[Agent] --> M[MCP workflow 分组]
    M --> W[宿主注入的 Workflow 公开服务]
    U[用户] --> F[ComfyUI 在线画布]
    W <-->|页面 WebSocket| F
    E[Software Extension] --> R[节点登记与装配]
    C[Core 节点] --> R
    R --> D[公共节点定义与控件信息]
    D --> F
    D --> W
    W --> P[Core Preview]
    F --> P
    F -->|显式保存| J[原生 Workflow 文件]
    F -->|正式执行| Q[ComfyUI 队列]
    P --> S[按默认规则或显式策略解析依赖]
    Q --> S
    S --> B[节点算法或软件适配器]
    B -->|预览计算结果| K[本地 FITS 缓存]
    K --> V[展示 PNG]
    V --> F
    V --> M
    Q --> T[任务与产物查询]
    T --> M
```

1. 注册。原来 5 个 Core 入口是 FileSource、FolderSource、Aggregate、ExtractFiles、CollectResult。两种 Siril 声明均属旧接口。同一命令可以服务多个节点，一份新声明也可派生两个类型。分别统计业务、命令与类型。
2. 运行。以自动拉伸为例，跟踪输入选择、软件执行、文件发布、正式结果引用和下游读取。区分每个节点自己的业务操作与软件负责的环境准备。特别检查正式处理有没有借道旧预览。
3. 编辑。从下列旧命令沿 MCP、宿主公开服务、页面桥追到控件通知与回执。目标是只编辑指定的在线前台主图，保存和执行独立触发。
4. 取图。分别记录前端和 Agent 的请求入口、来源、实际参与帧、缓存命中、失效及回收。查清能否在不启用 Siril 的情况下预览本地文件。

| 原编辑操作 | 要保留的能力 | 必查副作用 |
| --- | --- | --- |
| add_node、remove_node | 原生 JSON 或结构补丁增删节点 | 插槽与连线是否同步、节点缓存何时释放 |
| connect、disconnect | 修改原生连线 | 全图 links、来源和目标三处一致 |
| set_parameters | 参数名更新或标准 Patch | 实际控件、回调、草稿、预览失效 |

### 旧文件与目标文件的区别

先用以下旧布局查找读者和删除条件，再把每类文件映射到新职责。目录为示意，不创建或删除任何缓存。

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

目标布局中，`preview/current` 和 `preview/best` 引用 `preview/data` 的候选与最佳。`execution/current` 只指向最近一次成功的全分辨率结果。标记谁持有文件、谁可以释放、是否受磁盘配额管理。原始素材、显式导出和入库成果不属于可回收版本。

## 如何形成两份底稿

| 需求与待核对业务 | 记录验证方法的场景 |
| --- | --- |
| R1、R10、R13 · 单次登记、声明派生、软件命令与 Feedback 字段 | S1 新增成本、S2 旧接口退出、S3 派生一致、S14 声明预留 |
| R2–R4、R11、R12 · 多帧、交互、展示、计算依赖和原子化 | S4 显示分离、S5 按需刷新、S6 端口与交互、S7 批量 |
| R5–R7 · 指定前台、编辑草稿、工具发现 | S8 保存、S9 人工插入与切换、S10 局部渲染 |
| R7–R9 · 图片比较、正式任务和软件资源 | S11 视觉循环、S12 任务与产物、S13 独立结果 |

历史 I-020 涉及自动拉伸调用 choose_space 缺少 stage，旧材料还报告过两处相似预览调用和 CLI 测试替身缺少 cache_provider。当时的尝试已撤回。按实际源码逐项记录，原生 PNG 成功与 15 项 CLI 失败分别追踪，不把历史结果作为本次实测。

## 清单格式与分工

建议将两份工作底稿放在 Phase 1 目录的 `migration-map.md` 与 `verification-map.md`，在实际探查后创建。后续阶段回填同一份表。下列行是填写示范。

| 原能力与入口 | 旧依赖与风险 | 目标与阶段 | 待收集的证据 |
| --- | --- | --- | --- |
| 自动拉伸 · `src/astrophoto_software/siril/nodes/autostretch.py` | 旧公共声明、注册包装、`previews.execute_current`、正式结果端口 | 步骤 1.9 分离正式算法，Phase 2 接入预览、核对接线，Phase 4 清旧 | 真实软件命令、输出像素、预览与正式消费方，S2、S4、S13 |
| 选取目录成员 · `src/astrophoto/nodes/extract_files.py` | 选一张与选多张的可用输出不同 | 试点核对选择与独立目录交付 | 100 → 17 → 12 的实际目录成员，S7 |

每行补全原路径 → 新路径、增删改或合并方式、入口符号、参数和端口差异、能力可用条件、实际交付物、剩余消费者、待测项与证据位置。测试表按「S 编号 → 已有用例与断言 → 保留、改写或补充 → 环境与数据 → 预期 → 实测与未覆盖」记录。

可并行只读盘点 Core、Siril、画布与 MCP、测试与发行。主 Agent 汇总同名类型、多对一命令、可见界面和共享文件，统一决定分批边界。

## 节点作者应能交付什么

每个业务节点默认一个 Python 文件，复杂算法可用同名包导出 NODE。以下为节点相关目标职责，模块按实际代码量组织。

```text
src/
├── astrophoto/
│   ├── workflow/        声明、端口、参数、组件、执行上下文与预览
│   └── nodes/           Core 业务模块与 registry.py
└── astrophoto_software/siril/
    ├── bundle.py        扩展归属与环境提供者
    ├── registry.py      一次有序登记
    └── nodes/           每项业务自己的 NODE、算法及操作构建
```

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

对选区，view 指向绘制来源，bind 指向保存值的参数，relative_to 指向坐标基准。空值由算法定义。Feedback 只允许声明并查看字段，例如 `temperature = Feedback("temperature", "Float")`，随后放入 `feedback=(temperature,)`。不增加运行控制、订阅或推送。

## 登记和派生

```python
from .nodes import denoise, crop, background, spcc, stack

NODES = (denoise.NODE, crop.NODE, background.NODE, spcc.NODE, stack.NODE)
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
flowchart LR
    A[NodeDefinition] --> B[ComfyUI V3 节点]
    A --> C[前端组件配置]
    A --> D[参数与端口描述]
    A --> E[双语翻译]
    A --> F[Agent 节点描述]
    A --> G[Preview 能力]
    A --> H[Feedback 字段声明]
```

按稳定 ID 关联类别和英文原文，缺少某项翻译仅回退该项。目录展示、外部命令校验和节点操作分别追踪。重点核对 Siril 的 catalogue() 对 describe()、翻译脚本对 locale 和 node_id 的依赖。新声明直接向消费者提供所需信息，不能为了生成目录再要求节点手工登记命令。

## 并行边界

字段和绑定确定后，组件配置派生和翻译派生可分开推进。主 Agent 合并公共导出、登记顺序和可用性。未迁节点保留各自原入口，新类型不经旧声明反向包装。

## 运行时如何调用节点

### 一次调用里谁负责什么

| 角色 | 责任 | 示例 |
| --- | --- | --- |
| Core | 从连线和草稿取值，按预览或正式任务准备输入，分配临时输出目标，验证并发布 | `ctx[image]`、`ctx[strength]`、`ctx.output_path(result)` |
| 节点 Backend | 将输入、用户参数、目的路径组合成一次可执行的操作，决定业务步骤 | 降噪强度如何变成软件参数，裁剪矩形如何转换为软件坐标 |
| Software Environment | 执行所属软件能理解的操作，管理进程或连接、并发能力、中断和资源释放 | 一次运行脚本，或在已建立的会话里完成调用 |
| Operation | 描述本次调用需要执行的工作，随本次请求创建 | 本次处理的源图、操作步骤与写入目标 |

```text
节点登记 → 记录 NODE 所属扩展
执行请求 → Core 准备本轮 ctx → Lambda 取值
         → 节点构造操作 → 调用所属软件提供的接口
         → 写入分配的目标或直接返回值 → Core 检查并发布
```

普通路径型节点可以共用下面的 Lambda。切换预览与正式执行时，Core 改变输入路径和工作区，函数签名保持一致。

```python
backend = lambda ctx: denoise(
    ctx.env, ctx[image], ctx[strength], ctx.output_path(result),
)
```

### 节点登记与操作执行的边界

用户指出，在节点登记之外再向单独的命令表注册每个 operation，会让新增算法同时依赖节点、命令表和执行器。按 Q5 的单次登记原则，只登记 `NODE`。环境不再按业务名登记第二套分发表。

```text
装配阶段  registry.py → denoise.NODE → 绑定所属软件环境
调用阶段  denoise.py → 构建本轮操作 → env.execute(操作) → 软件
```

节点调用所需的软件协议由适配器提供。环境负责执行、资源和错误处理。新增基于已有执行能力的算法时，节点作者只需在节点模块中描述本次操作。若为 SDK 回调，函数可定义在节点模块中并作为值直接传递。脚本与回调均无需另设业务名查找表。

以下演示 Siril 单图操作的一种写法，类型名为候选。节点已经取得声明约束内的 modulation 参数。软件适配器负责路径处理、参数编码和工作区管理。

```python
# nodes/denoise.py
def denoise(env, image, modulation, destination):
    step = SirilStep("denoise", options={"mod": modulation})
    script = SirilScript(source=image, steps=(step,), outputs={"result": destination})
    env.execute(script)
```

这里的 denoise 是节点作者写入的 Siril 原生命令名。SirilStep 只构造数据，执行器直接按软件协议编码。Agent 通过声明参数调节数值。软件专有的协议知识保留在所属扩展内。

**迁移核对。** 当前 `nodes/denoise.py` 在模块内构造命令并调用 run_script，另从 COMMANDS 取类别。`commands.py` 的 catalogue() 还服务于目录展示，`session.py` 和 `preview_routes.py` 也通过 command_for 查询命令。迁移时分别核对这些用途，保留外部输入校验，避免把旧目录查询引入新节点执行路径。

### 绑定与覆盖

```python
# siril/bundle.py
bundle = SoftwareBundle(
    id="siril",
    nodes=NODES,
    get_env=runtime.get_env,
)
```

```text
Siril 扩展登记一次 → Denoise、Batch Denoise、Crop 继承同一提供方法
实际请求 → Core 找到登记来源 → 调用已选定的环境提供方法
         → 将返回值置入本轮 ctx.env → 调用 NODE.backend(ctx)
```

组覆盖只改变该组使用的环境提供者。提供者可以为每轮分配新资源，也可以复用连接。节点声明不持有进程。两个同软件节点仍分别提交操作，各自得到独立结果。一个节点失败不得把软件遗留的活动图像交给下一个节点。

```mermaid
sequenceDiagram
    participant Core as Core 调度
    participant S as Siril 环境
    participant P as PixInsight 环境
    Core->>S: 背景提取（源图）
    S-->>Core: A 校正结果
    Core->>S: 降噪（A，强度 0.30）
    S-->>Core: B 降噪结果
    Core->>S: 自动拉伸（B）
    S-->>Core: C 拉伸结果
    Note over Core,S: 强度改为 0.45，仅请求降噪预览
    Core->>S: 降噪（复用 A，强度 0.45）
    S-->>Core: B2 新降噪结果
    opt 后续请求跨软件下游结果
        Core->>S: 自动拉伸（B2）
        S-->>Core: C2 新拉伸结果
        Core->>P: 下游处理（C2）
        P-->>Core: D 新结果
    end
```

时序图中的第二种软件仅演示边界。本期可用替身核对跨软件交付，不要求新增软件接入。

## 参数与结果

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

已有文件属于原所有者。生成型文件由 Core 事先分配目标，Backend 写完无需再次返回路径。下面的示例同时交付一张新图与一个数值。多个直接返回值按各自声明端口绑定。

```python
result = Output("result", "IMAGE_PATH", generated=True, preview=True)
score = Output("score", "Float")

def process(env, source, destination):
    measurement = env.execute(build_operation(source, destination))
    return measurement.score

# outputs=(result, score)，唯一显式返回值属于 score
backend = lambda ctx: process(ctx.env, ctx[image], ctx.output_path(result))
```

```mermaid
flowchart TD
    A[请求节点 12 的 result] --> B{本次计算}
    B -->|预览| C[复用上游缩小帧或准备预览输入]
    B -->|正式| D[读取原件或上游全分辨率结果]
    C --> E[Lambda 传入本次路径与参数]
    D --> E
    E --> F[软件将结果写到本轮独立目标]
    F --> G{结果有效且属于本轮}
    G -->|否| H[清理本轮暂存并保留上次成功结果]
    G -->|预览| V[发布只读版本，按需写入 preview/data]
    V --> I[更新 current 引用]
    G -->|正式| J[全部端口交付成功后切换 execution/current]
    I --> K[下游预览复用内存帧或已有文件]
    I -->|候选胜出| B1[确认快照可读后将 best 指向同一版本]
    I --> L[按查看设置渲染 PNG]
    J --> M[下游读取本轮路径，旧版无引用后回收]
```

## 调用策略

**R3 已确认采用 B+C。** 普通节点省略策略，Core 将本次已连接的输入和参数交给 Backend 一次。正式执行与预览保持相同的依赖语义。以下暂用 `execution` 表达可选策略，名称、参数和具体交付范围待定。

| 节点需求 | 声明草案 | 调用规则 |
| --- | --- | --- |
| 单图、三路 RGB、整目录叠加 | 省略 | 一次调用，分别接收单张路径、三条路径或完整目录路径 |
| 批量处理 | `execution=Batch(source=image, native=run_batch)` | 候选写法。软件具备等价批处理时调用 run_batch 一次，缺少时按节点声明展开指定端口，其他输入如固定参考图保持完整 |

**Q16.2 已选 B。** 同一批处理节点实例只有一套参数值。原生批处理和逐帧调用均复用它，包含降噪强度、裁剪区域、手动采样点和 SPCC 背景参考框。选帧只改变查看对象，不切换参数集。不同实例独立设值。

Lambda 只做实参映射。派生的逐帧策略下 `ctx[image]` 每次是一张文件的路径，正式运行由 Core 按各输出端口汇集结果。原生批量入口一次接收完整目录。仅有单图能力时用 `Batch(source=image)` 派生批量入口。省略 Batch 时只登记原类型。Stack 等整组算法始终以目录路径一次交付。策略属于节点作者的声明，普通画布无需增加选择器。

### 批处理路径

**Q16.2 共享参数。** 在第 32 帧移动采样点 → 更新节点的 `sample_points` → 该实例各帧依赖旧点集的预览及下游结果失效 → 按需重算请求帧。正式批处理对每帧使用新点集。只切帧不改参数，也不使其他帧失效。

Q24 方案 B 的批量入口接收目录，单图入口直接调用原函数。筛选节点已将 17 张图片导出到一个新目录。每种执行方式都只处理该目录。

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

Q12.4 默认 stop，只有可可靠识别成功帧时支持 skip。建议执行前确定路径。原生任务启动后发生错误，保留失败信息，避免整批自动重跑。只有逐帧与原生算法语义等价时，单帧预览才能走单图入口。依赖整组统计、参考或联合求解的算法应按真实依赖准备输入。

### Q12.4 批处理部分失败

**已确认 D。** 首期支持 stop 和 skip。批量节点由声明给出默认值，用户或 Agent 可在执行前选择软件支持的策略。以下字段名为示例。

```python
execution = Batch(source=image, native=batch_denoise, on_error="stop")
```

| 策略 | 100 张中有 3 张失败 | 下游 |
| --- | --- | --- |
| stop（默认） | 发现失败后停止，报告失败原因和已完成数量，本轮不发布不完整目录 | 停止 |
| skip（可选） | 成功帧可可靠识别时，检查并发布仅含 97 张成功图像的新目录，标记部分成功 | 继续处理 97 张 |

失败清单与图片目录分开，记录失败帧、处理阶段与原因。逐帧调度和软件原生批处理遵循相同交付规则。软件无法区分每帧结果时禁用 skip。全部失败、任务级崩溃或结果不明时报告失败，取消时报告取消。重试与断点续跑留待后续设计，承接项待定。

## 正式输出与依赖

```text
execution/
├── current/ref.json          → run-001
└── data/
    ├── run-001/result/image.fit   已发布，下游只读
    └── run-002/result/image.fit   本轮写入，待整批核对
```

成功时一次切换 current。旧读者释放后回收旧目录。首轮失败没有 current，后续失败、取消或过期保留上次成功引用，同时清理本轮暂存。已有源图与显式保存成果不随缓存删除。正式结果不维护 best。

步骤 1.5 与 1.7 可并行，双方先统一输入、输出与取消责任。步骤 1.9 使用两侧交付，1.8 完成后方可让预览复用批量规则。旧预览仍有其他消费者时保留对应入口，已切换节点不回退。

## 测试场景与验收

### 建立迁移基线

基线探查只核对表格和引用，以下产品验证在 Closure 执行。

- 用 AutoStretch 与 Asinh 反查两类声明，确认没有把已用旧公共声明的节点误判成迁完。若一份 NODE 派生两种类型，仍能回指同一项旧能力。
- 从一条旧 MCP 编辑命令逆向找到模型说明、注册、服务、前端处理与回执，列出新入口与移除条件。把独立 HTTP 消费方单列。
- 将[历史 Step 09](../../../../completed/refactor/2026-12-12_后端架构精简与MCP深度整合/evidence/implementation/step-09.md) 的 I-020、CLI 失败与独立 PNG 结果拆开。记录当时缺失的 `stage`、替身缺少 `cache_provider` 等线索，不预判同一根因。

**交接条件。** 每项原能力都有去向或明确差异，每个拟移除入口都有最后使用者，每个 S 编号都有验证方法。缺少实机或样本时注明影响和补证阶段。未能解释的能力缺口不可从分母删去。

### 节点公共声明与注册

| 场景 | 操作 | 验收预期 |
| --- | --- | --- |
| S1、S3 新增成本 | 分别接入单文件 Core 和同名包 Siril 节点，改变一次参数默认值 | 手工只需维护声明与一次登记，派生物同步。两画布实例独立，登记阶段算法调用为零 |
| S1、S6 绑定失误 | 引用另一节点参数、重复 ID、默认来源不在列表 | 装配指出具体错误，不产生错位控件或重复节点 |
| S6 三种展示 | 省略组件、仅显示结果、空元组，另加无可预览端口的节点 | 前三例的 Agent 数据能力相同，普通参数均可编辑。无来源不出现空预览 |
| S3、S10 双语与发现 | 切换语言、删除一条 tuning 译文、切换软件可用性 | 中文其他字段不变，缺项读英文。前端与 Agent 可新增集合一致，禁用状态不影响 Core |
| S2、S7 派生与登记 | 一个算法启用批量，另一个整目录 Stack 不声明批量 | 前者有两个入口且一次登记，后者只生成整组入口。与业务清单分别计数 |
| S14 预留 | 省略反馈，再登记 `Feedback("temperature", "Float")` | 只验证字段 ID、类型可读，不启动订阅、采集或状态工具 |

### Software 与正式执行

| 场景 | 操作 | 验收预期 |
| --- | --- | --- |
| S1、S13 输入与环境 | 用可区分的 RGB 三路输入、默认组和覆盖组，分别模拟按需启动和常驻会话 | 形参顺序正确，两个实例值独立。常驻环境可复用，第二次仍读本轮路径。缺失覆盖组不改用默认组 |
| S4、S13 双分支 | 一个 FITS 连两个下游，释放一支后发布新版 | 旧版两支取得相同只读路径，无按连线复制。剩余读者仍能读完，原件未变 |
| S12、S13 多输出 | 混合文件、已有路径、标量，再分别缺少必需文件、取消、关闭可选输出 | 缺件或取消不切换 current，禁用的可选输出不算缺件。所有交付端口属于同轮 |
| S7 原生和逐帧 | 同一目录分别走原生、已声明逐帧、无能力、原生启动后失败 | 记录实际调用次数、参与帧、共享参数和固定参考。无能力明确拒绝，失败不重复执行 |
| S7 部分成功 | 100 张中失败 3 张，分别用 stop、skip，再制造全失败、状态不明与取消 | stop 不发布半套目录。skip 只向下游交付 97 张，另报 3 项失败。其余三种不发布 |
| S13 真实试点 | 原始 FITS 运行自动拉伸，另模拟软件缺失和软件成功却未写结果 | 成功有可读正式产物。失败指向具体节点、操作、阶段和原因，文件源仍可独立使用 |

## 交接清单

- 交付登记到各派生物的对应表、字段到控件的绑定方式、环境归属与输出分类。Closure 用 `/object_info`、登记集合、翻译产物、Agent 类型描述及手工操作记录交叉核对。旧快照、用例与测试映射的更新统一留给 Closure。
- 交付 NODE → ctx → Software → 发布路径的调用说明、执行策略签名、端口交付表及 I-020 处理记录。Closure 对比调用记录、文件内容和 current 指向，分别记录替身与真实 Siril 结果。

## 设计出处

[架构路径表](../03-engineering/01-architecture.md#路径与函数) · [工作流流转](../02-flows/01-workflow.md) · [节点清单](../../../../../../docs/modules/nodes.md) · [单节点组织](../03-engineering/01-architecture.md#单节点源码组织) · [完整声明](../03-engineering/02-node-definition.md#单图降噪完整示例) · [组件缺省规则](../03-engineering/03-node-components.md#降噪节点的三种组件写法) · [环境与操作](../03-engineering/07-software-operation.md) · [输入准备](../02-flows/02-node-preview.md#节点输入准备) · [输出发布](../03-engineering/04-preview.md#单节点缓存与声明对象的对应关系)
