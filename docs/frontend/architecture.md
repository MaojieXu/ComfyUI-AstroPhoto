# 前端架构与文件归属

## AstroPhoto 前端开发指南

适用于 [src/frontend/](../../src/frontend/)，遵守[前端规则](../../src/frontend/AGENTS.md)。日常启动和预览以[开发实例](../development.md#开发实例)为准。工程命令见[工程 README](../../src/frontend/README.md)。ComfyUI 通过扩展根入口直接加载常规 `js/`。

| 开发任务 | 阅读入口 |
| --- | --- |
| 按变更影响确定工作量 | [任务分级](#任务分级) · [验证矩阵](#前端验证矩阵) |
| 按用户操作寻找已确认范例 | [标准实现索引](components.md#标准实现索引) · [页面复用矩阵](components.md#页面复用矩阵) · [控件与操作](design.md#控件与操作) |
| 接手模块、判断新文件归属 | [目录总览](#目录与职责) · [架构与依赖](#目录与职责) |
| 新增功能、读懂一次保存、编写 Vue | [数据流](#分层与数据流) · [功能接入](#前端功能接入与-vue-开发) |
| 发请求、解析响应、区分写入错误 | [HTTP 通信](runtime.md#前端-http-通信与错误处理) · [跨端契约](../contracts.md) |
| 操作结果、通知与恢复入口 | [反馈规范 F01～F06](design.md#工作台通知与操作反馈) |
| 排查刷新、断线、换库和草稿恢复 | [运行时与状态同步](runtime.md) |
| 选控件、适配官方源码 | [组件选择速查](components.md#组件选择速查) · [官方源码复用与适配](components.md#官方源码复用与适配) |
| 开发画布节点组件、绑定参数或注册 Widget | [节点组件开发指南](components.md#节点组件开发指南) |
| 调整资源页、表单、浮层及键盘操作 | [视觉与交互](design.md) |
| 业务接入与收尾 | [交付流程](../development.md#交付流程) · [最小连通初验](#前端验证矩阵) |
| 用户明确要求专项时 | [测试设计](#测试设计) · [只读评审](../../.agents/skills/code_review/SKILL.md) |

### 开发原则

沿宿主同类操作核对布局、控件语义和交互反馈。Client 负责超时，Runtime 负责身份失效、重连和通知合并，设备编辑器负责保留输入、比较业务字段和判断何时允许继续提交。 新页面先核对[默认信息与确认](../product.md#默认展示与确认)、[页面复用](components.md#组件复用顺序)和[视觉验收](design.md#视觉验收)，按业务说明例外。

[前端实施](../../.agents/skills/implementation/SKILL.md#前端实施)负责调查与迁移流程。请求与异步状态见[运行时](runtime.md)，组件能力见[公共组件](components.md)，交互结果见[视觉规范](design.md)。

### 技术栈与选型

| 领域 | 默认选择 |
| --- | --- |
| 组件与语言 | Vue 3 单文件组件、Composition API、`<script setup lang="ts">`、TypeScript 严格模式 |
| 工程 | pnpm、Vite Library Mode、vue-tsc、ESLint |
| 控件与样式 | ComfyUI Design System、宿主 CSS 变量、Vue Scoped CSS |
| 通信 | 宿主 `api.fetchApi`、AstroPhoto 公共 HTTP Client |
| 国际化 | Vue I18n，跟随宿主语言 |
| 测试 | Vitest、Vue Test Utils、happy-dom、Playwright Chromium |

依赖声明见 [package.json](../../src/frontend/package.json)，解析结果见 [pnpm-lock.yaml](../../src/frontend/pnpm-lock.yaml)。新增依赖前先核对公开接口、维护状态、已有能力的缺口和构建影响。

扩展由 ComfyUI 加载。保留宿主的导航、画布、工作流、执行队列、用户设置和请求上下文。不要在扩展内再建一套工作台、路由或认证系统。

## 先找现有实现

先从入口页面和消费者判断职责。宿主适配归 host，入口注册归 app，HTTP 机制归 api，工作台身份与同步归 runtime。页面组合控件和区域，独立交互归局部组件。按[命名规范](../standards/naming.md)对照同类实现。

当多选、分页或回执有不同重置时机时分开管理状态。请求方负责取消、忽略迟到响应和卸载清理。仅增加属性转发或双向同步的拆分应合并。第二个真实使用方出现后，再按共同职责决定是否提升到 shared。

## Feature 内部结构

业务模块按需采用下列组织方式。以设备管理为例，目录树展示职责划分，实际文件随业务建立。

```text
features/equipment/
├── EquipmentPage.vue          页面组合与操作入口
├── EquipmentPage.test.ts      页面组合产生的独立风险
├── components/                表单、列表、详情等局部组件
├── composables/               编辑、提交、刷新等交互流程
├── services/                  设备接口、请求参数和业务结果
├── schemas/                   外部数据的运行时校验
└── model/                     业务类型、字段定义、变更计算和目录建树
```

局部类型、函数和样式优先与使用方放在一起。出现独立职责再拆文件，出现跨模块复用再提升到 `shared/`。侧栏特有布局留在 `features/sidebar/`。

## 新增文件与依赖方向

[资源工具栏](components.md#资源工具栏)只处理展示与交互。字段、可用性和条件归属各业务页；查询和游标由业务 Composable 与服务维护。shared 不导入 features，不复制素材专属选择器或建立全局工具栏状态。

入口和组件采用 PascalCase，异步流程用 useXxx.ts，业务请求优先用 xxxService.ts，独立校验用 xxxSchema.ts，纯计算按业务命名。已有清晰名称无需机械改名。只有独立职责才拆分，简单解析留在服务，单一交互留在组件。model 不管理 Vue 生命周期或请求，可以使用树条目等展示类型。不要为每个功能复制完整目录树、建立通用 helpers 或只做转发的 index。

例如素材导入先看 assets 的现有页面、ResourceToolbar 和官方控件。表单归 assets/components，涉及取消和恢复的流程归 assets/composables，素材专属查询归 assets/services，素材与任务栏共享的传输契约归 [api/media](../../src/frontend/src/api/media/)。即使项目页能发起导入，也不复制第二套流程。设备与设备组合均归 equipment。

| 使用方 | 依赖边界 |
| --- | --- |
| api、host | api 只处理通信，不依赖宿主实现或业务。host 适配公开宿主能力，可用 api。 |
| shared、runtime | shared 负责通用 UI，只依赖基础组件、翻译等通用资源。runtime 可使用 api、host 和 shared，不引用业务页面。 |
| features | 消费基础层和本模块实现。跨模块通过页面组合、参数和事件协作，避免读取其他模块的内部状态。app 负责注册和装配。 |
| 组合入口 | Sidebar 组合页签、任务栏和 MCP 浮层。AssetsPage 承载单一素材库。 |

## 过渡边界与自动检查

AssetLibrary 统一承载素材详情、预览、编辑和导入。素材直接按媒体类型浏览，按帧类型、角色和拍摄参数查找校准素材。失败、空库和断线均展示真实状态。

[ESLint](../../src/frontend/eslint.config.mjs) 检查生产源码的静态导入方向。目录归属、业务语义和必要性仍须人工核对。迁移时连同相邻测试移动，核对收集环境并更新引用，不保留旧路径转发。

具体 Software 的界面及翻译由 `src/astrophoto_software/<软件名>/frontend/` 管理。公共前端负责接入边界，测试归属见[测试设计](#测试设计)。

[架构测试](../../src/frontend/tests/integration/architecture.test.ts)覆盖相对路径和别名等违规示例。统一控件从 shared/ui 导出。排查 lint 报错先找到依赖所有者，避免为单一调用方放宽整个目录的权限。

## 选择参照模块

| 场景 | 参考 |
| --- | --- |
| 简单页面 | [SettingsPage](../../src/frontend/src/features/settings/SettingsPage.vue) |
| 节点目录与宿主收藏 | [Nodes 分层示例](components.md#nodes-分层示例) |
| 表单、查询、规格和共享解析 | [设备管理](../../src/frontend/src/features/equipment/) |
| 独立浮层与异步读取 | [连接 AI](../../src/frontend/src/features/mcp/) |
| 跨模块生命周期 | [运行时](runtime.md) |

## 目录与职责

```text
src/frontend/
├── frontend-entry.ts          接收宿主 app，定位构建后的样式
├── src/
│   ├── main.ts                装配通信和扩展入口
│   ├── app/                   注册扩展与侧栏
│   ├── host/                  宿主类型与公开 API 适配
│   ├── api/                   HTTP 请求、取消、超时与错误
│   ├── runtime/               状态与身份、资源同步、草稿保护和反馈
│   ├── features/              按业务组织页面、状态与服务
│   ├── shared/
│   │   ├── ui/                官方基础控件的统一导出入口
│   │   └── components/        项目公共布局与组合控件
│   ├── styles/                扩展根样式与必要的宿主适配
│   └── i18n/                  语言解析与界面翻译
└── tests/                     跨模块测试和测试环境初始化
```

新增文件先看[前端目录规则](../../src/frontend/AGENTS.md)，再按[模块归属](#feature-内部结构)判断模块、依赖方向与测试位置。

## 分层与数据流

```text
Page 组合表单 → Component 发出提交事件 → Composable 管理草稿和提交状态
  → Service 选择业务路径、参数和解析函数
  → Client 构造请求 → 宿主 fetchApi → 后端
  → Client 读取响应 → 业务解析函数校验 → 更新列表或保留草稿并提示
```

这是典型业务链路。简单交互可在组件内完成，具体拆分见[设备保存示例](#沿一次操作阅读代码)。宿主事件由 host 适配，扩展持有共享运行时，业务页消费快照。涉及异步操作时分别核对[请求生命周期](runtime.md#取消与超时)和[状态所有权](runtime.md#状态与资源所有权)。

## 前端功能接入与 Vue 开发

### 任务分级

路径只决定要看的生产代码和共同依赖。控件、状态、请求、响应、翻译和正式挂载连续完成，[整批收尾](../development.md#交付流程)时按[日常初验](../testing.md#选择验证范围)合并检查。分级不增加测试或页面操作权限。

| 路径 | 触发与最小调查 | 何时升级 |
| --- | --- | --- |
| Fast 局部 | 仅改图标、文案或局部样式，操作语义不变。看目标、直接消费者、相关样式和反例，按差异交付，无需完整设计或重读无关 Feature | 影响流程、键盘、状态、数据或反馈时转 Standard。影响共享行为直接转 Shared |
| Standard 单页 | 单个页面操作或业务组件。沿正常、失败和返回路径查同类页面、组件接口与直接测试 | 改到共享契约、跨页面行为、公共挂载或多消费者布局时转 Shared |
| Shared 公共 | 公共控件、跨页统一或共享依赖。按[页面复用矩阵](components.md#页面复用矩阵)查实际消费者和差异，先稳定公共契约再迁移 | 跨端或发行风险单列，专项另行授权 |

同页多处修改按共同影响面分级。仅使用现成组件且不改变公共契约时，无需自动升为 Shared。

### 前端验证矩阵

先接通用户操作，再统一检查本批变更。遵守[行为测试预算与停止](../testing.md#行为测试预算与停止)，复用相同修订的有效证据。下表各行按实际范围选用。

| 路径 | 连续实现 | 收尾 |
|---|---|---|
| Fast | 修改局部文案、样式或图标，保留交互语义 | 无行为变化用 C0，核对相邻布局与最终产物。实际浏览器展示留待确认 |
| Standard | 接通单页输入、请求、状态和结果反馈 | 必要时选择一个请求映射或独立组件行为 |
| Shared | 核实公共导出与消费方，集中改共同原因并保留必要例外 | 必要时选择一个能暴露核心接入错误的代表入口，不逐页执行 |

- 路径、别名、注册和事件先查源码。将受影响的文件合并到一次 ESLint 调用，每种必要的类型配置只检查一次，按[监听规则](../../src/frontend/AGENTS.md#测试与收尾)复用最终产物。只有妨碍编码的具体声明问题才提前做定向静态检查。
- 需要行为测试时首选 Node 下的一条纯逻辑用例，确实依赖 DOM 时可选一个轻量独立组件。使用[精确目标](../testing.md#验证命令)，不要按项目、目录或页面启动整组 Vitest。不启动测试监听。
- 真实浏览器、跨模块集成、E2E 和宿主联调仅在用户明确要求对应范围时执行。缺少实机证据时列出未验的交互。失败和超时按[执行与复测](../testing.md#执行与复测)处理。

下表用于解释已有证据，可按需引用。

| 证据 | 能证明的结果 |
| --- | --- |
| 静态检查 | 类型、规则和直接调用方通过检查 |
| 单元或独立组件 | 给定输入下的逻辑、事件或状态。实际布局需另有浏览器证据 |
| 正式构建 | JS、CSS 与本次源码对应，扩展资源完整 |
| 真实宿主 | 目标实例加载本次产物，代表性用户操作产生预期结果 |
| 官方视觉对照 | 同一数据、主题、缩放与视口下，关键区域截图和尺寸符合用户指定的基准 |

正式构建仅证明产物。需要展示真实交互时，先核对[用户界面授权](../../AGENTS.md#用户可见前端改动)。

#### 构建样式排查

1. 先对照源码、现有产物和已有截图，检查 Vue 的 `__scopeId` 与 CSS 选择器。实际宿主加载与计算样式仅在获准联调时查看。
2. 只有明确需要并获准验证构建差异时才比较完整构建与监听构建，独立输出不覆盖正在写入的目录。不要为测试自动重启共享监听。
3. 如果本地可用但 CI 重建出现差异，核对 Git 暂存源码、`.gitattributes`、工作区换行符和构建版本。Vue 作用域编号受源码内容影响。用相同依赖和构建入口比对规范化检出的源码与暂存产物。

项目构建会在写盘前检查作用域完整性。回归用例覆盖缺失样式和仅改变换行符的构建。见 [Vite 配置](../../src/frontend/vite.config.mts)和[构建测试](../../src/frontend/tests/integration/scopedCss.test.ts)。

### 沿一次操作阅读代码

以保存设备为例，从按钮沿事件查到请求和回执。参见[分层与数据流](#分层与数据流)及[业务事务](../backend/database.md#业务服务与事务编排)。

| 用户动作 | 追踪位置 | 核对结果 |
| --- | --- | --- |
| 进入编辑 | [EquipmentPage](../../src/frontend/src/features/equipment/EquipmentPage.vue) → [DeviceForm](../../src/frontend/src/features/equipment/components/DeviceForm.vue) | 页面传入原记录，表单承接输入和提交 |
| 点击保存 | [useEquipmentEditor](../../src/frontend/src/features/equipment/composables/useEquipmentEditor.ts) → [equipmentService](../../src/frontend/src/features/equipment/services/equipmentService.ts) | 校验后选择创建或更新，核对提交期间的重复操作 |
| 更新记录 | [变更计算](../../src/frontend/src/features/equipment/model/equipmentChanges.ts) · [共享校验](../../src/frontend/src/features/equipment/schemas/equipmentSchema.ts) | 检查清空字段、记录版本及返回结构 |
| 处理结果 | [编辑器测试](../../src/frontend/src/features/equipment/composables/useEquipmentEditor.test.ts) · [页面测试](../../src/frontend/src/features/equipment/EquipmentPage.test.ts) | 保存成功后展示返回记录，失败保留输入，未知回执先核对 |

简单交互可以留在组件内。服务只做原样转发时，无需额外创建 Service 或 Composable。

资源页的搜索、筛选、排序与创建共用[工具栏](components.md#资源工具栏)。条件变化时重置游标并处理旧响应与空结果。恢复默认值保留搜索词，示例入口标明预览。实施与交付见[前端实施](../../.agents/skills/implementation/SKILL.md#前端实施)。

### Vue 代码规范

- 单文件组件按 `<script setup lang="ts">`、`<template>`、必要的 `<style scoped>` 组织。组件用 PascalCase，Composable 用 `use` 前缀。
- 使用两个空格缩进、单引号和无分号风格。长属性列表分行，复杂分支、数据转换和多步事件处理移到脚本中。
- Props 传入数据，Emit 传出事件，双向编辑使用 `v-model`。插槽用于复用结构，同时让调用方选择内容。
- 公共组件通过事件报告失败时，逐个核对消费入口如何结束加载、处理旧内容并提示用户。复用已有错误状态或上层处理，避免绘制失败后仍显示成功或只留下空白。
- `ref`、`reactive` 保存状态，`computed` 表达派生值，`watch` 用于副作用。避免为同一个值维护多个可写副本。
- 用户明确要求[性能分析](../../.agents/skills/performance-analysis/SKILL.md)时，先对照已有记录区分脚本等待、业务等待与绘制。只在获准范围内测量，普通页面开发和测试超时不启动性能专项。
- 类型反映真实可选值。未知外部数据先缩小类型，避免使用 `any` 和无依据的类型断言。

### 国际化与字段示例

- 源码、测试、注释和 Docstring 使用英文。用户文案维护中英文资源，保留多语言测试数据。见[代码语言规范](../development.md#代码语言规范)。

下例展示[字段说明](components.md#表单字段说明)与错误反馈如何独立呈现。业务模块维护含义和校验结果；不要把说明绑定到整组或给每个字段机械添加图标。

```vue
<FormItem
  id="equipment-name"
  v-slot="{ control }"
  :label="t('name')"
  :tooltip="t('helpDeviceName')"
  :error="nameError"
  required
>
  <Input v-model="name" v-bind="control" />
</FormItem>
```

### 宿主扩展与节点

AstroPhoto 节点的组件选择与挂载入口见[节点组件开发指南](components.md#节点组件开发指南)。

先区分宿主公开扩展钩子和内部渲染实现。以下是可选参考工程 `reference/ComfyUI_frontend/` 内的相对路径，用于按需定位上游实现。

新增或更改宿主 API 调用前，以目标实例实际安装版本核对调用修改的状态、派发的事件、下游消费者和官方失败恢复行为。只追踪会改变本次结果的链路。比如工作流编辑要查历史记录是否间接提交队列，整图替换要查加载失败时宿主是否恢复原图。

挂载 DOM Widget 时明确 Vue 实例、监听器和请求的所有者。节点移除时卸载视图、解绑、取消失效读取，并保留宿主原有清理。检查缩放、折叠和重新挂载，核对控件值与工作流序列化结果。定位执行错误时区分原始执行节点 ID、当前画布节点 ID 和运行的 `prompt_id`，不要只按显示名称匹配。

| 任务 | 宿主源码或指南 |
| --- | --- |
| 节点普通参数、输入与输出端口 | [节点接口](../modules/software.md#节点结构)；`src/renderer/extensions/vueNodes/components/NodeSlots.vue` |
| 节点 Widget 与前端扩展钩子 | `docs/extensions/README.md`、`docs/extensions/core.md` |
| 自定义 DOM Widget 挂载、释放与几何 | `docs/extensions/development.md`、`src/scripts/domWidget.ts`、`docs/extensions/node-geometry-migration.md` |
| 节点缩放、折叠下的 DOM Widget | `src/renderer/extensions/vueNodes/widgets/components/WidgetDOM.vue`、`WidgetGrid.vue` |
| 参数随选项显示、禁用或恢复 | `docs/extensions/widgets-migration.md`、`docs/extensions/widget-value-recipe-book.md` |
| 连线拖动、替换、断开与回调 | `docs/extensions/connection-callbacks-migration.md`、`src/lib/litegraph/src/LGraphNode.ts` |
| 节点帮助、换行与禁用提示 | `docs/extensions/tooltip-migration.md`、`src/renderer/extensions/vueNodes/composables/useNodeTooltips.ts` |
| 上游执行、进度、取消与重连 | `src/scripts/api.ts`、`src/stores/executionStore.ts`、`src/components/queue/QueueInlineProgress.vue` |
| 节点执行错误与端口错误 | `src/stores/executionErrorStore.ts`、`src/components/rightSidePanel/errors/executionItemList.ts` |
| 图像预览、加载与多图 | `src/renderer/extensions/vueNodes/components/ImagePreview.vue` 及对应测试 |
| 大图、视频与音频预览 | `src/components/common/ImageLightbox.vue`、`src/renderer/extensions/vueNodes/VideoPreview.vue` |
| 图像平移缩放与裁剪坐标 | `src/components/ui/ZoomPane.vue`、`src/composables/element/useCanvasPositionConversion.ts` |
| 图像比较、分割与同步缩放 | `src/renderer/extensions/vueNodes/widgets/components/WidgetImageCompare.vue`、`src/lib/litegraph/src/widgets/ImageCompareWidget.ts` |
| 从素材或节点目录拖入画布 | `src/composables/node/useNodeDragToCanvas.ts`、`src/components/graph/NodeDragPreview.vue`、`src/services/litegraphService.ts`。AstroPhoto 两个侧栏入口共用 [拖放适配](../../src/frontend/src/host/nodeDrag.ts) |
| 节点目录树、书签与键盘 | `src/components/common/TreeExplorerV2.vue`、`src/components/sidebar/tabs/nodeLibrary/NodeBookmarkTreeExplorer.vue` |
| 自动补全、异步搜索与输入法 | `src/components/searchbox/v2/NodeSearchInput.vue`、`src/components/ui/select/useSelectSearch.ts` |
| 工作流保存、未保存状态与撤销 | 宿主内部 `src/components/widgetHistory/WidgetHistoryButtons.vue` 仅作行为参考 |
| 静态节点翻译与语言切换 | `src/locales/README.md`、`src/core/graph/nodeDef/ComfyNodeDefImpl.ts` |

### 测试设计

仅在用户明确要求设计或维护测试时使用本节。日常开发从[验证矩阵](#前端验证矩阵)选择一个轻量入口。单组件可复用 [mountWithTooltips](../../src/frontend/tests/support/mountWithTooltips.ts) 提供 TooltipProvider，按角色和名称核对一个结果。真实侧栏、多宽度布局与 [checkFormWidths](../../src/frontend/tests/support/formLayout.ts) 依赖相应专项授权。

按[测试所有权](../testing.md#测试所有权)和[验证环境](../testing.md#新版前端测试环境)选落点。就近同名用于规定已有测试的归属，无需为每个源文件配套测试。具体 Software 的用例归该软件。

| 风险 | 文件归属与命名 |
| --- | --- |
| 请求、解析、纯计算 | 源码旁 `*.test.ts`，避免放入组件匹配目录 |
| 组件、页面与 DOM | `components/` 下的 `*.test.ts`、`*Page.test.ts`，其他位置用 `*.dom.test.ts` |
| 布局、焦点、指针拖动 | 源码旁 `*.browser.test.ts` |
| 跨模块集成 | `tests/integration/`，按所需环境命名 |
| 真实宿主关键流程 | `tests/e2e/*.spec.ts`，通过[专用配置](../../src/frontend/vitest.host.config.mts)显式选择，不随常规测试运行 |

用户要求键盘或浏览器专项时，嵌套交互从实际焦点验证。鼠标悬停时焦点可能仍在输入框，首次 Esc 应只关闭最内层提示、菜单或弹窗。验证键盘聚焦与点击不误提交、不切换相邻开关、不丢草稿，卸载后释放监听。独立组件按风险检查数值同步、折行与错误关联，避免依赖演示顺序或重复测试第三方内部行为。

#### 分层断言示例

以组合附件调序为例，日常根据改动选择顺序差量、请求体或草稿状态中的一个结果。获准浏览器专项后才能检查焦点与键盘。通知后跨页面草稿和另一端回读依赖集成证据。

优先利用已有相邻用例和轻量受控依赖，不为初验搭建完整模拟服务。已获准浏览器专项发生失败时，先查已有断言、定位器和截图。

#### 验证断言是否有效

1. 指出当前场景中目标行为被破坏时会失败的断言。先查前置条件是否成立，再看结果。
2. 验证失败时保留实际 HTTP 状态和请求编号。未知响应不能从任意顶层字段推断业务错误，不向未注册的诊断接口发送请求。
3. 验证回顶前先确认正文确实滚动到正值。页签切换后同时检查目标可见、其他面板隐藏和选中项唯一。
4. 交互测试优先按角色与可访问名称定位。多实例场景验证只更新目标控件，避免用第一个匹配项代替业务身份。
5. 第三方控件先对照已有实现、有效证据和使用方式，避免增加重复恢复代码。确认取消展示页后按[删除规则](../testing.md#删除功能时的测试处理)处理用例。

独立 Chromium 只能证明给定环境的浏览器行为。首次运行失败要查 Vite 预构建日志和页面重载，不能自动冷启动复测、反复运行取成功结果或延长超时。
模拟响应、Chromium 组件运行、真实宿主联调和用户视觉验收分别记录。涉及具体 Software 时遵循[测试所有权](../testing.md#测试所有权)。
