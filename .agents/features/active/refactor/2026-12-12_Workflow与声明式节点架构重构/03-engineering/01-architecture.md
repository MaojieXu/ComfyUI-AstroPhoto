# 03.1 总体架构与软件接入

[需求与验收](../log.md) · [公共节点定义与执行](02-node-definition.md) · [声明式组件与参数编辑](03-node-components.md) · [预览、缓存与选帧](04-preview.md) · [工作流与 Agent 接口](05-workflow-mcp.md)

**设计基线**。文件和函数表描述 `8003f16f` 附近的源码；标为“草案”的签名解释拟议行为，不能直接当成当前 API。最终签名、拆分路径和删除清单尚未定稿。每次确认新设计后，把决策依据同步到[需求日志](../log.md#方案比较与决策依据)。

[路径与函数](#路径与函数) · [目录树](#文件与目录结构) · [缓存](04-preview.md#预览目录与文件内容) · [工具定义](05-workflow-mcp.md#工具定义) · [声明](02-node-definition.md#节点声明与-scope-接口示例) · [补丁](05-workflow-mcp.md#原生图结构与两类补丁) · [多图](04-preview.md#多图检查与取图示例) · [分析](../deferred/analysis.md#节点的统计图表和参考图r2r4r7讨论稿)

## 模块职责与依赖关系

| 领域 | 负责内容 | 交接给下一环节的信息 |
| --- | --- | --- |
| Node Definition | 声明类型、端口、参数、后端、预览能力和可选执行策略 | 稳定类型、插槽、默认值、控件位置及能力 |
| 节点函数 | 组织操作，写入 Core 分配的目标，直接返回数值、文本和已有路径 | 本节点的算法结果 |
| Software Extension | 自定执行接口，管理配置、进程、连接、监听与资源释放 | 可用能力、调用结果或失败原因 |
| Core Execution | 按默认规则或显式策略选择必要输入，正式执行从全分辨率开始 | 真实输出与处理结果 |
| Core Preview | 降采样、上游复用、失效、缓存与最终显示 | 当前帧和参数对应的计算结果与展示图 |
| Workflow | 目标、草稿、版本、编辑、保存、运行和回执 | 页面确认的变化或可回查的任务 |
| MCP | 渐进发现、调用公开服务、向 Agent 返回参数和图像 | 有界的当前结果、错误和下一步操作 |
| Frontend | 参数控件、在线目标、画布渲染、预览选图与通知 | 实际生效的图、用户选择、实时反馈 |

按单用户、单 Agent、单宿主设计。无须 MCP 跨实例身份比对或多 Agent 仲裁。用户仍可切换或修改草稿，因此保留目标和版本核对。公开 HTTP 契约继续独立维护。

[整体调用关系](../02-flows/01-workflow.md#总体架构) · [软件接入示例](../02-flows/02-node-preview.md#软件执行环境与节点边界) · [节点布局](../04-frontend/02-node-components.md#降噪节点)

## 路径与函数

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

### 函数组织草案

以下为职责示意。现有入口可直接承担相应行为时优先原位整合。候选名称不要求逐一创建新文件或包装函数。

```text
页面 handle(request)
├─ inspectWorkflow(canvas_id)            返回主图节点与连线，后续可扩展局部查询
├─ readCanvas(canvas_id)                   返回当前原生图和修订，含未保存编辑
├─ applyWorkflow(canvas_id, edit)
│  ├─ 定位目标并确认前台可写状态
│  ├─ resolvePatch(graph, patch)        仅补丁路径，解析位置和整批变更
│  ├─ 可直接更新 → 控件通知、历史与重绘
│  ├─ 完整替换或复杂结构 → 加载新图
│  └─ 返回实际值和修订，标记受影响结果失效
├─ updateNode(canvas_id, node_id, parameters)  按声明 ID 写回绑定控件并返回实际值
└─ inspectNode(canvas_id, node_id)           返回已解析参数和可用结果

Core 取图请求
├─ 解析节点、端口、帧和实际参数
├─ 按默认规则或显式策略查找必要输入，复用有效的计算结果
├─ 缺失时执行必要算法，核对结果仍有效再发布
└─ 按请求返回图像或文件引用，禁止串帧
```

- 待核对 `src/frontend/src/node_components/preview/FileNodePreview.tsx` 的倍率覆盖、`src/astrophoto/workflow/preview/file_cache.py` 的线性缓存，以及 `src/astrophoto_software/siril/frontend/index.ts` 对 AutoStretch 的专用检查。旧前端设置和服务移除时机由本记录统一管理。
- 需核对旧入口 `src/frontend/src/host/canvasBridge.ts` 的参数变更通知和 `src/astrophoto/workflow/preview/inspection.py` 的输入绑定。两种 JSON 操作都要使受影响的结果失效，不将 Siril 专用回调作为长期接口。

## 文件与目录结构

**当前源码位置**。用于定位重构前的行为。当前 `canvas_get` 返回整理后的图信息，`canvas_apply` 处理五种命令，单节点比较仍依赖现有处理扩展。下文的新接口尚未交付。

```text
src/
├── astrophoto/
│   ├── mcp/
│   │   ├── discovery.py                      分类发现
│   │   ├── tools/{canvas,workflow,node_tuning}.py  工具注册及入参
│   │   └── api/{canvas,workflow}.py           调用宿主服务与核对回执
│   ├── host/                                 宿主注入与生命周期
│   └── workflow/
│       ├── canvas/{service,routes,workflows}.py  页面分发、连接、文件校验
│       ├── execution/{service,artifacts}.py   任务和产物
│       └── preview/inspection.py             当前输入引用和图像对照
└── frontend/src/host/
    ├── canvasBridge.ts                       WebSocket、在线目标、修订
    ├── canvasActions.ts                      控件回调、连线、历史和重绘
    ├── workflowActions.ts                    文件、打开与另存
    ├── canvasRun.ts                          主图转为宿主执行请求
    └── workflowCache.ts                      同步标签和节点缓存归属
```

**节点注册与预览的现有入口**。按本次读取的 `8003f16f` 工作树核对，旧记录中的 `extension/` 和 `src/astrophoto_plugin/` 已是历史路径。

```text
src/
├── astrophoto/
│   ├── host/extension.py                   AstroPhotoExtension.get_node_list
│   ├── nodes/{bundle,registry}.py          Core 节点装配与顺序
│   ├── storage/node_results.py             节点结果、标签归属与回收
│   └── workflow/
│       ├── node_definition.py              现有公共 NodeDefinition（旧接口）
│       └── preview/
│           ├── definition.py               Preview 和 Inspector
│           ├── file_chain.py               源图准备与渲染
│           ├── file_cache.py               线性 FITS 缓存
│           └── display.py                  PNG 展示
├── astrophoto_software/siril/
│   ├── bundle.py、registry.py              软件生命周期与节点装配
│   ├── node_definition.py、nodes/          旧声明类型和现有节点
│   └── tests/fixtures/siril_schema.json    契约快照
└── frontend/src/node_components/preview/   前端文件预览与选图
```

## 节点系统

### 单节点源码组织

**已确认 Q1、Q2、Q17、Q19。** Core、Siril、未来的 PixInsight、N.I.N.A. 和用户自建节点共用方案 B。一个独立的业务节点默认一个 Python 模块，统一导出 `NODE`。打开模块即可了解业务、端口、参数、反馈、界面和执行方式。下图是目标职责布局，公共模块按实际规模落盘。

```text
src/
├── astrophoto/
│   ├── workflow/
│   │   ├── definition.py                  NodeDefinition
│   │   ├── ports.py                       Input、Output
│   │   ├── parameters.py                  Parameter
│   │   ├── components.py                  组件声明
│   │   ├── feedback.py                    反馈声明（预留）
│   │   ├── context.py                     执行上下文
│   │   ├── execution/                     执行调度
│   │   └── preview/                       预览与缓存
│   └── nodes/                             file_source.py、folder_source.py、filter.py、save.py
├── astrophoto_software/
│   ├── siril/
│   │   ├── bundle.py                      扩展装配与清理
│   │   ├── environment.py                 通用执行与资源管理
│   │   ├── registry.py                    集中登记与顺序
│   │   ├── nodes/                         denoise.py、crop.py、background.py、spcc.py、stack.py
│   │   └── tests/                         软件专属测试
│   ├── pixinsight/                        environment.py、nodes/
│   └── nina/                              environment.py、nodes/{capture,autofocus,filter_wheel}.py
└── frontend/src/node_components/           Preview、Slider、RectSelector、PointsSelector、TimePlot、Progress
```

**单文件顺序。** 按需保留以下八部分。声明对象由同一节点类型的实例共享，各实例独立持有运行时数据。

| 顺序 | 内容 |
| --- | --- |
| 1 Imports | 公共接口与节点依赖 |
| 2 Metadata | 英文原文、节点内集中维护的 `translations` 及[参数说明](05-workflow-mcp.md#按名称调参与参数影响说明)。description 记录用途，tuning 提供调参建议。Q20.2 已选 C，缺译字段回退英文 |
| 3 Backend | 构建软件特有操作，调用所属软件的接口。资源生命周期由软件环境管理 |
| 4 Ports | 定义输入输出对象，标记可预览性 |
| 5 Parameters | 声明类型、默认值、范围和坐标基准 |
| 6 Feedback | 仅预留可选字段声明，例如 temperature = Feedback("temperature", "Float") |
| 7 Components | 绑定端口、参数、反馈及其他组件对象，前端统一实现交互 |
| 8 NodeDefinition | 装配并导出 NODE，Lambda 通过 ctx 取实参。普通节点省略执行策略，特殊策略暂用 execution 表达 |

模块示例见 [denoise.py](02-node-definition.md#单图降噪完整示例)、[crop.py](03-node-components.md#裁剪节点与选区回写)、[capture.py](06-live-and-planetary.md#1-深空拍摄--capturepy)。预览文件使用[运行时目录](04-preview.md#预览目录与文件内容)。

**复杂节点。** 独立算法、脚本或附属资源确有维护需求时，将单文件改成同名包。示例为 `spcc/__init__.py` 导出 NODE，`spcc/calibration.py` 与 `spcc/resources/` 放专属算法及资源。背景提取同理可用 `background/{__init__,fitting,interpolation}.py`。同一节点只保留一种模块形态。能独立接线和交付结果的业务仍按 R12 各自建节点。

**打包与登记。** 节点打包采用 ComfyUI 官方机制，本 Feature 聚焦节点的声明、运行时登记和业务执行。每个所属模块在 registry.py 显式维护一次有序清单。下例同时适用于单文件和包。Q5 已确认，Agent 编写一份节点声明并登记一次，复用该声明派生单图和批量类型，无需另行维护重复清单。按职责拆分算法、资源和测试，文件数量不限。自动发现留待后续评估。

```python
from .nodes import denoise, crop, background, spcc, stack

NODES = (denoise.NODE, crop.NODE, background.NODE, spcc.NODE, stack.NODE)
```

从同一声明派生宿主类型、组件配置、双语资源、Agent 描述及预览能力。本期仅在 NodeDefinition 中保留可省略的 `feedback` 字段，例如 `feedback=(temperature,)`，运行机制见[延期记录](../deferred/feedback.md)。详见[登记流程](../02-flows/01-workflow.md#注册与发现)。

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

**[Q4 已确认](../log.md#节点注册与发现)**。以本 Feature 的[新接口草案](02-node-definition.md#节点声明与-scope-接口示例)所定义的职责为目标。当前公共类和目标草案同名，按新版接口能否直接完成装配、计算及预览判断迁移。以 AutoStretch 为例，今天已有 `DECLARATION`，仍需按新设计表达输入输出、参数、算法后端、计算范围与预览能力，并去掉注册时转回私有类型的步骤。

| 源码或消费方 | 迁移要求 |
| --- | --- |
| `src/astrophoto_software/siril/nodes/` | 64 个私有声明和 `autostretch.py`、`asinh.py` 两个公共声明全部直接改用新接口。按节点保留实际命令、参数语义、算法和产物，不先迁到旧公共类 |
| `src/astrophoto_software/siril/node_definition.py`、`registry.py` | 删除私有声明模块与 `_registered_declaration()`，注册入口直接消费新接口。现有公共声明的调用方同步迁移，不维护旧构造签名、旧图转换或双轨装配 |
| `src/astrophoto_software/siril/commands.py`、`scripts/node_locales.py` | `catalogue()` 目前读取旧记录的 `describe()`，翻译脚本读取 `node_id` 和 `locale`。迁移时单独核对目录与翻译派生，命令构建由各软件的节点维护 |
| `src/astrophoto_software/siril/frontend/index.ts`、`src/astrophoto/workflow/preview/inspection.py` | 接入 Core Preview，移除 Siril 专用预览回退。保留 Siril 正式处理与 Core 独立文件预览 |
| `tests/packaging/test_contents.py`、`scripts/release.py`、`src/astrophoto_software/siril/tests/fixtures/siril_schema.json` | 迁移核对既有发行与测试引用，按新版契约更新快照。用新图验收，不要求旧版字段逐项不变 |

同一个 `type` 可有多个实例。当前搜索、详情和新增按天文面板规则限定可用 AstroPhoto 节点，搜索每页最多 10 项，本期 Q7.3 的探查、完整构建、Patch、调参及执行以纯 AstroPhoto 工作流为范围，混合图兼容延期。

- 在现有输入、输出端口用 `preview=True` 标记可预览能力。普通节点无须增加专用预览输出或改变原有连线。选区等交互建议通过[可写组件](03-node-components.md#裁剪节点与选区回写)绑定已有参数。
- Core 负责预览调度、本地缓存与展示。端口声明描述能力，运行时实际输出可能包含多张图片。多端口和单端口多图可以同时出现。
- Q9.2 已确认先定位端口，首次按零基 index 选图，后续按 frame_id 定位。用已有文件夹预览的按图缓存作为起点，区分逐帧算法与依赖整组输入的算法。选择查看哪一帧不改变下游输入集合。

### 软件执行环境与节点边界

[R9](../log.md#软件执行环境与节点边界) 已确定同软件节点共享环境、各自交付结果，环境生命周期由 Software 管理。[Q12.2](07-software-operation.md#q122-环境绑定) 确认 Bundle 默认绑定，节点组按需覆盖。

| 所属方 | 可管理的内容 | 作用范围 |
| --- | --- | --- |
| 软件扩展 | 环境准备、可用性、执行入口、可选进程或连接、资源释放 | 同一软件的连续调用可复用已准备的资源 |
| 节点 | 本次操作、所需输入、参数和预期输出 | 一个节点可表达自己的处理步骤，不读取前一节点遗留的活动图像 |
| Core | 按默认规则或显式策略解析输入，通过节点声明定位软件的公开能力，按节点归属交付结果、处理失效 | 以连线确定数据来源，统一处理预览与正式执行的输入差异，不管理软件进程 |

下例只表达调用关系，函数名为示意。每次调用都明确提供输入。如果用户在一次降噪后再次调整强度，新一轮降噪仍从校正结果 A 开始。

```text
S  = 本次已绑定的 Siril 环境
A  = extract_background(S, 源图)
B  = denoise(S, A, strength=0.30)
B2 = denoise(S, A, strength=0.45)
```

软件环境复用与结果缓存分别判断。即使软件仍然打开，参数变更也会使旧降噪结果失效。即使环境重新建立，只要 A 仍然有效且可读，就能作为输入。跨软件时只交接声明的输出，后续节点使用自己所属软件的环境。

**生命周期归属已确认（2026-12-13）。** Software 自行决定何时准备环境、复用哪些资源、是否常驻或监听，以及如何释放。共享环境不要求始终使用同一个进程。Core 负责调度节点和管理结果，无须识别各软件的运行模式。

```text
Core → 节点函数(env, 输入, 参数) → env 提供的能力 → Software 实现
                                                   ├─ 可按需启动并释放进程
                                                   ├─ 可复用已打开的会话
                                                   └─ 需要时自行管理事件监听
```

上列是软件内部可组合的做法。不把多个画布节点合并为一次脚本执行。

**Q12.1 已确认。** Core 统一注入 `ctx.env`。下表仅示范一种脚本型软件的内部接口，具体执行方式与 Operation 类型由各 Software 自定。详见 [Q12 操作表达与绑定](07-software-operation.md)。

```python
class SoftwareEnvironment:
    def initialize(self): ...
    def execute(self, operation): ...
    def shutdown(self): ...
```

| 调用示例 | 软件内语义 | Software 自行决定 |
| --- | --- | --- |
| `initialize()` | 通知扩展准备提供能力 | 仅读取配置、预先建连或延迟至首次调用 |
| `execute(operation)` | 执行一次软件操作，返回结果或失败原因 | 使用独立进程或复用会话，处理本轮状态与资源 |
| `shutdown()` | 通知扩展结束服务 | 停止自身监听、关闭所持连接、释放自己创建的资源 |

按需启动、常驻会话和事件监听可以组合使用，不在 Core 定义互斥的模式枚举。节点侧构建具体操作，环境负责执行和资源管理。

## 扩展性设计

- N.I.N.A.、ASIAIR 等接入留待后续。持续连接由对应扩展管理，实时数据来源和事件调度是否需要单独的 `live` 策略待接入时评估。
- 扩展按自身能力接入本地文件、外部程序、插件或网络服务。持续获取新图与一次节点计算分开管理。未来实时来源需要区分固定观察某一帧和跟随最新帧。首期不引入流端口或实时调度器。
- 参考[扩展接入原始讨论](../../../../completed/feature/2026-12-08_节点与扩展组装设计/log.md)。共享启用和可用状态，软件侧维护连接配置、验证、生命周期和实际可提供的能力。Siril 走 CLI，其他扩展可以只提供文件来源；接口不能假定所有软件都使用相同进程或命令。

### 软件扩展和实时来源的演进示例

```text
Software Extension                 Core                         使用方
├─ 本地文件、目录 ───────────────┐
├─ N.I.N.A. 插件事件（候选）────┼→ 已就绪的帧 → 节点与执行策略 → 计算缓存 → 前端 / MCP
└─ ASIAIR 文件交付（候选）──────┘                  ↑
                                  软件算法适配，如 Siril、PixInsight
```

未来拍摄场景示例。扩展持有连接，收到新图并确认可读后，读取最新帧 → 校准 → 配准 → 增量叠加 → 按需预览。质量分析可从校准结果分支读取。若 Agent 固定第 32 帧调参，第 33 帧到达时，跟随最新帧的视图可前进，固定对照仍使用第 32 帧。原件独立保存，缓存回收不删除原件。

| 扩展方向 | 数据依赖及示例 | 状态 |
| --- | --- | --- |
| 参考帧 | 配准读取目标帧和参考帧 | 后续候选 |
| 增量 | `execution=Accumulate(source)` 可利用上一轮累计结果与新增帧 | 示例名称，待独立设计 |
| 持续来源 | `Output("frames", "IMAGE_STREAM", preview=True)`，可选择最新帧或固定帧 | 候选；连接、单次读取与事件触发调度各有独立生命周期 |

以上不预设软件已提供远程控制接口。接入方式、是否引入 `live`、如何触发工作流留待对应软件 Feature 核实。

## 设计与验收的对应关系

注册与声明看 S1–S3，缓存、执行策略与图像绑定看 S4–S7，画布操作及构图看 S8–S10，单节点调参与任务回查看 S11–S12，软件环境与节点独立执行看 S13。未确定的接口统一回到[待确定事项](../log.md#待确定事项)记录取舍。
