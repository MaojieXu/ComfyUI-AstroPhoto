# 前端功能接入与 Vue 开发

[前端导航](README.md) · [架构](architecture.md) · [组件选型](components.md) · [交付流程](../development.md#交付流程)

## 任务分级

按用户操作与实际影响自动选择路径，不按文件数分级。沿用[项目验证分级](../testing.md#选择验证范围)和[操作授权](../../AGENTS.md#沟通与协作)。用户指定的范围、禁止项和验收要求优先，分级不授权派工、全量测试或操作用户页面。

| 路径 | 触发与最小调查 | 何时升级 |
| --- | --- | --- |
| Fast 局部 | 仅改图标、文案或局部样式，操作语义不变。看目标、直接消费者、相关样式和反例，按差异交付，无需完整设计或重读无关 Feature | 影响流程、键盘、状态、数据或反馈时转 Standard。影响共享行为直接转 Shared |
| Standard 单页 | 单个页面操作或业务组件。沿正常、失败和返回路径查同类页面、组件接口与直接测试 | 改到共享契约、跨页面行为、公共挂载或多消费者布局时转 Shared |
| Shared 公共 | 公共控件、跨页统一或共享依赖。按[页面复用矩阵](components.md#页面复用矩阵)查实际消费者和差异，先稳定公共契约再迁移 | 跨端或发行风险另按项目 L4、L5 处理，不自动扩大授权 |

同一页面多处修改合并处理。仅调用现成组件且不改变公共契约时按实际影响判断。升级后复用仍有效的结果，只补缺口。用户认可的目标、受影响消费者、失败反例与验收方式明确后停止探查。结果已满足、指定检查已覆盖、必要记录和产物已同步后停止实施。新发现的独立需求另报，未验证部分说明原因。

## 前端验证矩阵

| 路径 | 开发中 | 最终交付 |
| --- | --- | --- |
| Fast | 最小相邻用例或直接核对，几何、焦点和换行风险用 Chromium | 定向 lint，类型受影响时查对应类型。翻译按工程规则同步。无业务变更不额外创建 Feature |
| Standard | 先跑当前组件或失败用例，核对真实事件和提交结果 | 合并相关操作测试、受影响的类型检查和文件 lint。布局与交互风险用 Chromium，按业务影响更新 Feature |
| Shared | 公共导出、路径和挂载先就绪，先验证一个典型消费者 | 公共组件及各类实际消费者的代表操作，响应式改动覆盖多宽度 Chromium。集中执行生产和测试类型检查、工程 lint，更新相关 Feature |

1. 改动公共辅助、模块位置、别名或注册时，先核对真实路径、导出及加载环境。必要时提前做对应类型检查，已通过且输入未变的结果直接带入交付。普通 CSS 改动不加此步骤。
2. 复用[现有测试辅助](../../src/frontend/tests/support/)和实际样式入口。需要工作台样式时加载公共 CSS 并挂在 astrophoto-ui 作用域内，或复用 mountSidebar。按需提供语言、依赖和真实尺寸，卸载组件并清理容器。先用角色和名称操作，核对可见结果及必要的提交内容。
3. 失败先区分启动环境、模块解析、挂载、断言和业务错误。确定共同首因时停止重复启动，安全中止本批可控的无效运行。可用 `--bail 1` 缩短诊断，不能保证阻止已启动的并发文件或处理所有加载错误。单用例或文件恢复后补验被跳过的范围，最终结果不能依赖提前退出。
4. 按[工程命令](../../src/frontend/README.md#5-测试与验证)集中检查。生产和测试配置的入口及类型环境不同。共用规则、配置、影响无法限定或用户明确要求时用完整 lint。按[持续构建规则](../../src/frontend/AGENTS.md#测试与收尾)确认最终产物，已有对应 watch 结果不另跑 build。

按变更影响选取以下证据。沿用本页任务分级和项目验证分级。

| 证据 | 能证明的结果 |
| --- | --- |
| 静态检查 | 类型、规则和直接调用方通过检查 |
| 单元与组件测试 | 逻辑、状态、浏览器布局或事件符合断言 |
| 正式构建 | JS、CSS 与本次源码对应，扩展资源完整 |
| 真实宿主 | 目标实例加载本次产物，代表性用户操作产生预期结果 |
| 官方视觉对照 | 同一数据、主题、缩放与视口下，关键区域截图和尺寸符合用户指定的基准 |

纯逻辑选静态与相邻用例。前端交付按矩阵核对产物。宿主集成或明确要求复现官方体验时，按授权补实机操作或视觉对照，记录尚未验证的部分。已有输入和环境仍适用的证据可直接复用。

### 构建样式排查

1. 界面样式异常时，核对目标宿主所提供的 JS、CSS 和本次本地产物，再检查浏览器计算样式。本地与宿主文件相同只能证明两处使用了同一批文件。
2. 检查 JS 中 Vue 组件的 `__scopeId` 是否有对应的 CSS 选择器。用隔离输出目录比较完整构建与监听构建。确认监听进程归属后再重启该监听，复查首次构建、后续增量构建和宿主加载结果。
3. 如果本地可用但 CI 重建出现差异，核对 Git 暂存源码、`.gitattributes`、工作区换行符和构建版本。Vue 作用域编号受源码内容影响。用相同依赖和构建入口比对规范化检出的源码与暂存产物。

项目构建会在写盘前检查作用域完整性。回归用例覆盖缺失样式和仅改变换行符的构建。见 [Vite 配置](../../src/frontend/vite.config.mts)和[构建测试](../../src/frontend/tests/integration/scopedCss.test.ts)。

## 沿一次操作阅读代码

以保存设备为例，先从页面模板找到保存按钮，再沿事件处理函数查看请求和结果。

[完整请求链](architecture.md#分层与数据流)可沿以下设备代码阅读。设备写入的事务和回执见[业务服务](../backend/services.md)。

| 用户动作 | 追踪位置 | 核对结果 |
| --- | --- | --- |
| 进入编辑 | [EquipmentPage](../../src/frontend/src/features/equipment/EquipmentPage.vue) → [DeviceForm](../../src/frontend/src/features/equipment/components/DeviceForm.vue) | 页面传入原记录，表单承接输入和提交 |
| 点击保存 | [useEquipmentEditor](../../src/frontend/src/features/equipment/composables/useEquipmentEditor.ts) → [equipmentService](../../src/frontend/src/features/equipment/services/equipmentService.ts) | 校验后选择创建或更新，核对提交期间的重复操作 |
| 更新记录 | [变更计算](../../src/frontend/src/features/equipment/model/equipmentChanges.ts) · [共享校验](../../src/frontend/src/features/equipment/schemas/equipmentSchema.ts) | 检查清空字段、记录版本及返回结构 |
| 处理结果 | [编辑器测试](../../src/frontend/src/features/equipment/composables/useEquipmentEditor.test.ts) · [页面测试](../../src/frontend/src/features/equipment/EquipmentPage.test.ts) | 保存成功后展示返回记录，失败保留输入，未知回执先核对 |

简单交互可以留在组件内。服务只做原样转发时，无需额外创建 Service 或 Composable。

## 接入顺序

局部改动先复现最小差异，再改相应控件。例如树行重叠要量相邻行边界，不能只看按钮样式。接入已有交互时只说明新增数据与行为。跨页面改造先核对全部消费者和真实能力，集中改共因，再按风险选代表页面验收。

资源浏览页先对照[公共组件](components.md#资源工具栏)与素材、设备两个调用方，列明实际可选项和默认值。接入搜索、筛选、排序、创建后，从第二页切换方向验证游标、旧响应与空结果。默认值恢复不清搜索词。示例入口保留预览标识。

1. 从现有页面找到输入、操作和失败时应保留的状态，按[架构](architecture.md)确定归属。
2. 对照[请求与错误](http.md)确定 Service 消费的字段及解析方式。纯计算放在 model，简单校验可与调用者相邻。
3. 在组件或 Composable 中接入[运行时](runtime.md)，明确订阅、请求和可编辑草稿分别由谁持有。
4. 按[设计规范](design.md)装配页面，结合[测试设计](#测试设计)验证关键行为。
5. 按[验证矩阵](#前端验证矩阵)合并检查，核对 watch 产物。涉及获准宿主联调时核对实际资源、主题、缩放、弹层和滚动，提供用户验收路线。

## Vue 代码规范

- 单文件组件按 `<script setup lang="ts">`、`<template>`、必要的 `<style scoped>` 组织。组件用 PascalCase，Composable 用 `use` 前缀。
- 使用两个空格缩进、单引号和无分号风格。长属性列表分行，复杂分支、数据转换和多步事件处理移到脚本中。
- Props 传入数据，Emit 传出事件，双向编辑使用 `v-model`。插槽用于复用结构，同时让调用方选择内容。
- 公共组件通过事件报告失败时，逐个核对消费入口如何结束加载、处理旧内容并提示用户。复用已有错误状态或上层处理，避免绘制失败后仍显示成功或只留下空白。
- `ref`、`reactive` 保存状态，`computed` 表达派生值，`watch` 用于副作用。避免为同一个值维护多个可写副本。
- 按[性能分析](../../.agents/skills/performance-analysis/SKILL.md)明确用户操作、可见结果和主指标。获准后先测完整路径，按[选点结果](../../.agents/skills/performance-analysis/references/tree.md)展开请求、状态、绘制或交互热点。分开脚本等待和业务等待，核对调用频率、渲染条目及内存。完成探查后评估合并、按需加载或缓存等方案，获准实施后按同一数据和操作核对。
- 类型反映真实可选值。未知外部数据先缩小类型，避免使用 `any` 和无依据的类型断言。

## 国际化与字段示例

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

## 宿主扩展与节点

AstroPhoto 节点的组件选择与挂载入口见[节点组件开发指南](node-widgets.md)。

先区分宿主公开扩展钩子和内部渲染实现。以下路径相对 `reference/ComfyUI_frontend/`，用于定位宿主实现。

新增或更改宿主 API 调用前，以目标实例实际安装版本核对调用修改的状态、派发的事件、下游消费者和官方失败恢复行为。只追踪会改变本次结果的链路。比如工作流编辑要查历史记录是否间接提交队列，整图替换要查加载失败时宿主是否恢复原图。

挂载 DOM Widget 时明确 Vue 实例、监听器和请求的所有者。节点移除时卸载视图、解绑、取消失效读取，并保留宿主原有清理。检查缩放、折叠和重新挂载，核对控件值与工作流序列化结果。定位执行错误时区分原始执行节点 ID、当前画布节点 ID 和运行的 `prompt_id`，不要只按显示名称匹配。

| 任务 | 宿主源码或指南 |
| --- | --- |
| 节点普通参数、输入与输出端口 | [节点接口](../modules/software.md#节点结构)；`src/renderer/extensions/vueNodes/components/NodeSlots.vue` |
| 节点 Widget 与前端扩展钩子 | [官方扩展文档](../../reference/ComfyUI_frontend/docs/extensions/README.md)、[core.md](../../reference/ComfyUI_frontend/docs/extensions/core.md) |
| 自定义 DOM Widget 挂载、释放与几何 | [development.md](../../reference/ComfyUI_frontend/docs/extensions/development.md)、`src/scripts/domWidget.ts`、`docs/extensions/node-geometry-migration.md` |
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
| 静态节点翻译与语言切换 | [src/locales/README.md](../../reference/ComfyUI_frontend/src/locales/README.md)、`src/core/graph/nodeDef/ComfyNodeDefImpl.ts` |

## 测试设计

独立表单用 [mountWithTooltips](../../src/frontend/tests/support/mountWithTooltips.ts) 补齐侧栏提供的 TooltipProvider，完整侧栏直接复用。按角色和可访问名称区分帮助按钮与字段。用 [checkFormWidths](../../src/frontend/tests/support/formLayout.ts) 检查多宽度。

按[测试所有权](../testing.md#测试所有权)确定落点，再按行为选择[验证环境](../testing/execution.md#新版前端测试环境)。就近测试与源码同名，跨业务场景集中到 `tests/integration/`。具体 Software 的控件和集成用例归对应 Software。

| 风险 | 文件归属与命名 |
| --- | --- |
| 请求、解析、纯计算 | 源码旁 `*.test.ts`，避免放入组件匹配目录 |
| 组件、页面与 DOM | `components/` 下的 `*.test.ts`、`*Page.test.ts`，其他位置用 `*.dom.test.ts` |
| 布局、焦点、指针拖动 | 源码旁 `*.browser.test.ts` |
| 跨模块集成 | `tests/integration/`，按所需环境命名 |
| 真实宿主关键流程 | `tests/e2e/*.spec.ts`，通过[专用配置](../../src/frontend/vitest.host.config.mts)显式选择，不随常规测试运行 |

嵌套交互从实际焦点验证。鼠标悬停时焦点可能仍在输入框，首次 Esc 应只关闭最内层提示、菜单或弹窗。验证键盘聚焦与点击不误提交、不切换相邻开关、不丢草稿，卸载后释放监听。独立组件按风险检查数值同步、折行与错误关联，避免依赖演示顺序或重复测试第三方内部行为。

### 分层断言示例

以组合附件调序为例，Model 验证顺序差量，Service 核对请求体，Composable 验证并发提交和冲突保留，组件验证按钮状态，Chromium 验证键盘调序和焦点。跨模块测试验证通知后草稿仍在，真实联调验证另一入口能读回新顺序。只为本次变化涉及的风险补用例，避免每层重复整套操作和边界数据。

优先复用相邻用例、`tests/support/` 夹具和已有宿主入口。模拟只补难以稳定制造的时序或故障。已有真实接口时，不为每轮预览重新搭建完整模拟服务。Chromium 失败时先一起看失败断言、定位器、可访问性树和截图，区分弹层遮挡、匹配歧义、渲染时序与真实交互缺陷。

### 验证断言是否有效

1. 对每个重要场景指出目标行为被破坏时会失败的断言。先证明前置条件成立，再检查结果。
2. 验证失败时保留实际 HTTP 状态和请求编号。未知响应不能从任意顶层字段推断业务错误，不向未注册的诊断接口发送请求。
3. 验证回顶前先确认正文确实滚动到正值。页签切换后同时检查目标可见、其他面板隐藏和选中项唯一。
4. 交互测试优先按角色与可访问名称定位。多实例场景验证只更新目标控件，避免用第一个匹配项代替业务身份。
5. 对疑似第三方控件异常先在适用环境复现。已有保护有效时保留必要的边界用例，不增加重复恢复代码。展示页专属测试随页面移除，公共能力的独立测试保留。

独立 Chromium 用例验证浏览器行为，涉及宿主样式时用目标实例实际加载的 CSS 复核计算样式和对齐。首次运行失败而重跑通过时，先查 Vite 依赖预构建日志和页面重载，修复后从冷启动复验，不能只延长超时。
模拟响应、Chromium 组件运行、真实宿主联调和用户视觉验收分别记录。涉及具体 Software 时遵循[测试所有权](../testing.md#测试所有权)。

## 交付前走查

从状态接口的能力键进入实际控件、请求服务、解析器和可见结果。对同一用户动作，检查没有能力、读取失败、真实空页、等待核账和成功终态。跨页面共用媒体协议见 [api/media](../../src/frontend/src/api/media/)，页面只保留业务状态。

- 原生控件使用 DOM 的属性和事件，设计系统组件核实实际导出和事件名。长表单覆盖展开可选区、键盘修改、返回清单及重新预检。英文与中文均核对窄栏中的操作目标和焦点。
- 挂载 Vue 或访问 document 的用例归 DOM 项目，布局、原生焦点和浏览器模块行为用 Chromium。浏览器 ESM 用模块替身，避免重定义只读导出。异步断言等待可观察的结果，不能靠模拟服务预先返回终态。
- 按[验证矩阵](#前端验证矩阵)复用有效检查，说明自动化已证明的结果及未覆盖项。实际宿主联调记录入口、加载资源和已走通的用户操作。
