# Step 1.1 · 现状探查

[Phase 1 总览](plan.md) · [下一步 · 节点声明与注册](step-1.2.md)

**已完成静态调研。** 两份底稿以 `9320b5ca` 为起点，记录 5 个 Core 节点、64 个旧私有声明和 2 个旧公共声明。旧软件接口只作为未来迁移清单，Phase 1 使用独立数学扩展演示执行。

交付物为[迁移底稿](migration-map.md)与[验证底稿](verification-map.md)。底稿中 1.1a–g 是本次调研的分工标记。下文保留盘点方法，后续只需按工作树差异补充。

## 探查范围

以下各行属于同一次静态盘点，未启动宿主或运行测试。

| 核对项 | 工作 | 交付结果 |
| --- | --- | --- |
| 探查边界 | 只读核对当前工作树，输出迁移与验证底稿，尚不改业务和测试、不启动宿主 | 先完成基线再改接口 |
| 固定起点 | 记录仓库、分支、完整 HEAD、未提交改动及所属工作。区分仓库版本、目标宿主加载路径与可用软件版本 | 能还原本次审查范围，未能核实的环境单列 |
| 盘点登记 | 从 `__init__.py`、`src/astrophoto/host/extension.py` 的 `get_node_list()` 追到 Core 与 Siril 的 Bundle、registry、节点模块、V3 构造和预览入口 | 列出每项原业务能力及所有类型 ID。核对历史 Core 5 项、Siril 64 项私有声明和 2 项旧公共声明，逐项解释差异 |
| 盘点读写 | 从文件源追到处理、预览、正式结果、导出和入库。区分原件、缓存、保存文件的创建者、读者和清理者 | 标出 AutoStretch 正式执行绕经旧预览、批处理目录、可选输出和跨分支引用 |
| 盘点消费者 | 交叉核对命令目录、翻译、前端 Widget、画布桥、MCP 分类和工具、HTTP、文档、发行脚本、Schema 与测试引用 | 每个拟删除入口有消费者、替代路径、切换阶段和最后删除条件 |
| 分配试点与后续批次 | 按单图拉伸、降噪、裁剪、背景选点、SPCC、CFA、RGB、原生批量、逐帧与叠加选取试点，确认实际算法、端口、前置数据与软件限制。将试点和剩余业务逐行分配 | 分开计量原业务、目标声明和派生类型。步骤 1.3 只计 FileSource，Python 测试函数不计入迁移分母 |
| 记录验收缺口 | 逐项匹配 S1–S14 与已有用例和所需环境，记录历史失败、跳过条件和缺失场景 | Closure 可直接按清单追踪旧断言和新增验证。无执行证据的项保持未验证 |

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

两份底稿已写入本目录。后续阶段回填同一份表。下列行是填写示范。

| 原能力与入口 | 旧依赖与风险 | 目标与阶段 | 待收集的证据 |
| --- | --- | --- | --- |
| 自动拉伸 · `src/astrophoto_software/siril/nodes/autostretch.py` | 旧公共声明、注册包装、`previews.execute_current`、正式结果端口 | Phase 2 首次迁移并接入预览，Phase 4 清旧 | 后续软件专项核对，排除在 Phase 1 的执行证据之外 |
| 选取目录成员 · `src/astrophoto/nodes/extract_files.py` | 选一张与选多张的可用输出不同 | 试点核对选择与独立目录交付 | 100 → 17 → 12 的实际目录成员，S7 |

每行补全原路径 → 新路径、增删改或合并方式、入口符号、参数和端口差异、能力可用条件、实际交付物、剩余消费者、待测项与证据位置。测试表按「S 编号 → 已有用例与断言 → 保留、改写或补充 → 环境与数据 → 预期 → 实测与未覆盖」记录。

可并行只读盘点 Core、Siril、画布与 MCP、测试与发行。主 Agent 汇总同名类型、多对一命令、可见界面和共享文件，统一决定分批边界。

## 测试场景与验收

基线探查只核对表格和引用，以下产品验证在 Closure 执行。

- 用 AutoStretch 与 Asinh 反查两类声明，确认没有把已用旧公共声明的节点误判成迁完。若一份 NODE 派生两种类型，仍能回指同一项旧能力。
- 从一条旧 MCP 编辑命令逆向找到模型说明、注册、服务、前端处理与回执，列出新入口与移除条件。把独立 HTTP 消费方单列。
- 将[历史 Step 09](../../../../completed/refactor/2026-12-12_后端架构精简与MCP深度整合/evidence/implementation/step-09.md) 的 I-020、CLI 失败与独立 PNG 结果拆开。记录当时缺失的 `stage`、替身缺少 `cache_provider` 等线索，不预判同一根因。

**交接条件。** 每项原能力都有去向或明确差异，每个拟移除入口都有最后使用者，每个 S 编号都有验证方法。缺少实机或样本时注明影响和补证阶段。未能解释的能力缺口不可从分母删去。

## 设计出处

[架构路径表](../03-engineering/01-architecture.md#路径与函数) · [工作流流转](../02-flows/01-workflow.md) · [节点清单](../../../../../../docs/modules/nodes.md)
