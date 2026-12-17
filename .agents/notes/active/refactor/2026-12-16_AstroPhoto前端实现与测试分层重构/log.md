# AstroPhoto 前端实现与测试分层重构

## 上下文恢复指南

1. **阅读顺序**。先读 [AGENTS.md](../../../../../AGENTS.md)，再读本记录的当前状态、决策和验收场景，随后查阅[前端开发指南](../../../../../docs/frontend_new.md)、[工程操作手册](../../../../../src/frontend_new/README.md)和本次涉及的新旧源码与测试。
2. **Git 快照**。交接时分支为 `main`，HEAD 为 `c2d60bd8`。本记录和根 `__init__.py` 已修改但未提交，`src/frontend_new/`、`docs/frontend_new.md` 和 `.agents/skills/frontend_code_review/` 尚未跟踪。恢复时重新核对仓库根、分支、暂存区、工作树和未跟踪文件，不能只读 Git Diff。
3. **协作边界**。本会话负责前端。后端 Agent 在同一工作树并行开发，分工见[隔离联调](#共享工作树与隔离联调)。保留对方改动，涉及共享文件、接口变更、切换分支或重启共享实例时先协调。
4. **实际接入**。交接时[扩展入口](../../../../../__init__.py#L11)仍从 `astrophoto.host.extension` 导入后端。8188 原版和 8189 新版使用同一套 `src/astrophoto/` 实现，各自运行、数据隔离。`ASTROPHOTO_FRONTEND` 只选择静态资源。不要假定 `src/astrophoto_new/` 已接入，联调前复核实际入口。
5. **视觉基准**。以用户认可的[参数面板](../../../../../src/frontend_new/src/features/sidebar/ProcessingPreview.vue)和[侧栏布局](../../../../../src/frontend_new/src/features/sidebar/SidebarLayout.vue)为对照。复用 [SettingGroup](../../../../../src/frontend_new/src/shared/components/SettingGroup.vue)、[FormItem](../../../../../src/frontend_new/src/shared/components/FormItem.vue)、[InputSlider](../../../../../src/frontend_new/src/shared/components/InputSlider.vue)及[宿主样式适配](../../../../../src/frontend_new/src/styles/index.css)。保留展示页供对照，不恢复旧版自定义风格，不自行重新设计。
6. **下一步**。阶段 4 从[设备业务探查](#阶段-4-设备业务探查)开始。先给用户方案，尚未授权实施。此前测试、构建等单次授权不延续到新任务。
7. **代码评审**。用户要求评审时按 [frontend_code_review](../../../../../.agents/skills/frontend_code_review/SKILL.md) 组织。先对照[两轮代码评审](#两轮代码评审)核实已修复项，不能将旧发现直接当作当前缺陷。
8. **未决事项**。阶段 4 核对选择器能力和设备接口，阶段 5 复验 Software 跨目录依赖解析，正式切换前完成新版 CI、真实业务 E2E 和发行验证。详见[验收场景](#验收场景)。此前 49/49 仅为当时新版前端的本地结果。

## 当前状态

阶段 1～3 已实现，两轮代码评审的当前批次优化已完成。用户已确认参数侧栏的视觉基准。下一步为 **阶段 4 设备管理**，尚未开始正式业务迁移。本记录不授予后续实施或脚本执行权限。

| 阶段 | 状态 | 交付边界 |
| --- | --- | --- |
| 1 工程基础 | 已完成 | 独立安装、构建、宿主加载和三种 Vitest 环境 |
| 2 公共 HTTP | 已完成 | 请求、解析、诊断和只读状态联调 |
| 3 公共视觉与组件 | 已完成 | 公共控件与临时展示，视觉基准已确认，完整业务交互尚未验收 |
| 4 设备管理 | 待实施 | 第一条正式业务链路及代码阅读示范 |
| 5 其他模块 | 待实施 | 按业务逐项接入，包含 Software、节点与画布桥 |
| 6 整体清理与验收 | 待实施 | 完成 S1–S8、切换正式入口与发行验证 |

最近一次新版全量与冷缓存复测均为 **13 个文件，49/49 通过**。详见[验证记录](#验证记录)。原工程测试、Software 测试及远端 CI 不计入该结果。

## 需求背景

用户尚未接触 Vue，希望能读懂 Agent 的实现并审查改动。看到“保存设备”时，应能从文件名和调用关系找到界面、事件处理、请求、校验、状态更新及对应测试。

原工程 `src/frontend/` 同时使用 Vue SFC 和 TSX。素材、存储以 SFC 为主，设备、侧栏和节点控件大量采用 TSX。设备页面同时处理表单、搜索、草稿恢复和离开确认，设备 API 文件混合类型、差异计算、响应校验和请求。节点目录与画布搜索分别请求 `/object_info`。同类选择器来自官方组件和本地 Vendor。

参考本地 `reference/ComfyUI_frontend/src/workbench/extensions/manager/` 的模块内分层。保留扩展自身的工程规模与宿主边界。

## 当前需求与决定

1. **R1 可读性。** 按业务功能定位，再按职责阅读。以 Vue 3、TypeScript、Composition API 和单文件组件为统一方向，逐步移除 TSX。
2. **R2 实现分层。** 页面组合组件，Composable 管理交互，Service 表达业务请求，Client 处理传输。共享状态、运行时校验和纯计算各有明确归属。
3. **R3 宿主集成。** 复用 ComfyUI 的导航、画布和网络能力。保持节点、快捷操作、预览及 MCP 画布桥的现有行为。
4. **R4 视觉一致。** 优先复用宿主组件、全局字号、字体、颜色和间距。保留中英文与已有交互，实质性视觉变化另行确认。
5. **R5 公共前端测试。** 用户已选混合存放。局部测试就近维护，跨业务集成、真实宿主端到端和共享辅助集中管理。
6. **R6 Software 独立。** 软件专属实现和测试留在各自的软件目录。具体 Software 的测试不适用公共前端就近放置规则。
7. **R7 简化。** 只在职责真实存在时建文件。避免一对一转发、重复校验、空目录、旧路径兼容层和无独立价值的测试。

8. **R8 测试环境。** 分别判断业务归属、测试层级和运行环境。按验证所需能力选择 Node.js、模拟 DOM、真实浏览器或隔离宿主。
9. **R9 开发与审查。** 先设计用户操作、验收条件与测试，再同步实现和验证。读者能从操作入口追踪到业务结果及对应测试。

## 方案与决策

### 独立重建与复用边界

前后端共用 Git 工作树，开发宿主和数据根分别隔离。重建期间冻结 `src/frontend/` 与 `js/`，作为可运行的业务和视觉对照。禁止修改、删除、移动基线文件或覆盖旧产物。新公共前端及测试写入 `src/frontend_new/`，产物写入 `js_new/`。不得通过 import、别名、软链接或构建配置依赖旧工程。
- 工程配置可复制 package.json、pnpm-lock.yaml、Vite、TypeScript 和 ESLint 配置作为起点，精简依赖与命令，调整入口、输出和别名。Vitest 按新环境分层重建。
- 复用有效翻译、视觉变量、图标和静态资源。宿主适配、HTTP Client、纯函数与 Vue 组件先核对行为再选择性复制。TSX 按行为重写为 Vue SFC，重新设计状态归属，按风险组织测试。
- 未经用户确认不改变布局、字体、字号、颜色、间距、控件交互或操作顺序。发现旧行为与新需求冲突时记录差异，不擅自取舍。

### 共享工作树与隔离联调

下表记录本次联调实例，不限制后续端口选择。启动方式见[工程操作手册](../../../../../src/frontend_new/README.md#隔离预览)。

| 实例 | HTTP / MCP | 前端产物 | 仓库内数据根 |
| --- | --- | --- | --- |
| 原版对照 | 8188 / 8765 | `js/` | `.artifact/dev-home/.astrophoto/` |
| 新版预览 | 8189 / 18289 | `js_new/` | `.artifact/tests/frontend-new/.astrophoto/` |

同时运行时还要隔离宿主用户、输入、输出和临时目录。端口只标识实例，前端由启动环境选择。后端以实际加载的扩展入口为准，不能凭工作树中存在新目录推断其已接入。


| 范围 | 负责人及协作方式 |
| --- | --- |
| `src/frontend_new/`、新公共前端测试、`js_new/`、前端 Feature | 前端 Agent 维护，产物只由 Vite 生成。后端提交排除这些改动。 |
| `src/astrophoto_new/`、`tests_new/`、原后端与后端 Feature | 后端 Agent 维护。前端只读追踪接口与写入路径，提交排除后端改动。 |
| `src/astrophoto_software/`、公共文档、共享配置及双方都要修改的文件 | 动手前确认具体文件、负责人和修改顺序。Software 专属测试仍全部留在各自的 `tests/`。 |

1. 开始和提交前核对分支、工作树、暂存区及目标文件最新差异。保留对方的修改，不覆盖、回撤或代为暂存。切换分支前先协调。仅在用户授权后按模块提交，逐项核对提交内容。
2. 默认保持对外契约稳定。涉及 HTTP 方法与路径、请求参数、响应字段、错误语义或 WebSocket 事件时，先对齐成功与失败样例、修改顺序及联调场景，再同步提供方和消费方。避免长期保留两套接口。
3. 获准后使用 `pnpm -C src/frontend_new watch`，确认仅写入 `js_new/`。与后端协调根 `__init__.py` 和启动配置。临时约定启动时 `ASTROPHOTO_FRONTEND=new` 选择 `WEB_DIRECTORY = "./js_new"`，默认仍为 `./js`。每次只加载一套扩展前端，切换需重启。新前端未覆盖的功能切回旧版对照，不混加载。
4. 重启前确认目标实例。涉及共享宿主时与后端协调时点和执行人，核对进程、端口和数据根。由一方按项目规则重启，确认服务恢复及新代码已加载。普通重启保留开发数据，隔离测试不得清空共享数据根。
5. 构建完成后由用户刷新目标实例（当前为 [8189](http://127.0.0.1:8189/)） 并按指定路线预览。沿界面操作、宿主 `fetchApi`、后端处理、实际写入、响应与界面刷新核对结果。涉及事件时再核对订阅与重连。分别记录模拟测试、真实联调和用户确认。

### 单个模块的迁移流程

阶段 1–3 先完成工程、通信和视觉基础。阶段 4–5 一次迁移一个业务模块，按完整用户行为交付。

1. 从原源码与界面整理页面结构、操作、API、数据结构、状态变化、错误处理、双语、特殊交互及有效用例，标明每项复用或重写方式和验收依据。
2. 按依赖顺序处理 Types → Schemas → Utils → Services → Composables → Vue 组件 → Page。只提取有独立职责的部分，逐层同步测试。讲解时从页面操作反向追踪到数据和测试。
3. 只在新工程接通调用方，对照原版验证成功、失败和边界行为。保留有独立价值的测试。单个模块通过后仍保留完整旧工程，统一替换留到阶段 6。
4. 在核实后的新版隔离实例联调，讲解代码和测试，记录用户反馈与未覆盖项。设备管理示范确认后再推广。每个模块形成可单独审查的变更。

### 重构路径与实施依据

通用规范见[前端开发指南](../../../../../docs/frontend_new.md)。每个模块依照[开发流程](../../../../../docs/frontend_new.md#10-标准开发流程)同步迁移调用方与测试。新工程只按实际职责建目录，设备模块下方的路径为目标示例。

| 迁移对象 | 新工程落点 |
| --- | --- |
| 扩展与侧栏 | `frontend-entry.ts` → `src/main.ts` → `src/app/registerExtension.ts` → `src/features/sidebar/mountSidebar.ts` |
| 公共通信 | `src/api/` 与 `src/host/comfyApi.ts`，具体请求与解析移入对应业务 |
| 公共组件 | `src/shared/ui/index.ts`、`src/shared/components/`，侧栏布局由 `src/features/sidebar/` 持有 |
| 旧集中测试 | 按验证目标分配到源码旁、`tests/integration/` 或独立宿主验证入口，Software 始终在自身目录 |

### 阶段 4 设备业务探查

先只读核对原工程。新版 `EquipmentPreview.vue` 仅展示控件，不作为业务需求来源。

1. 从原版 [EquipmentPage.tsx](../../../../../src/frontend/src/features/equipment/pages/EquipmentPage.tsx) 追踪列表、表单、详情和素材导入入口，列出创建、编辑、删除、离开确认及草稿恢复的操作顺序。
2. 对照 [deviceSpecifications.ts](../../../../../src/frontend/src/features/equipment/components/deviceSpecifications.ts) 和同目录的 `equipmentFields.tsx`，核对相机、望远镜、滤镜等设备的字段、单位、默认值、校验及联动。
3. 结合 `OpticalTrainEditor.tsx`、`OpticalTrainDetails.tsx` 和 [api.ts](../../../../../src/frontend/src/features/equipment/api.ts)，区分单个设备与光学组合的职责。追踪关联引用、修订冲突、删除影响和失败后的状态。与后端 Agent 对齐现行契约及后续变化。
4. 对照原组件用例和[真实宿主验证入口](../../../../../src/frontend/tests/host/equipment-host.mjs)，按独立业务风险列出保留、改写、合并、删除及补测建议。区分设备模块自身验收和依赖素材模块的后续联调。
5. 交付业务清单、可简化的旧实现、可复用组件、页面布局、请求与状态流、文件映射、测试计划及需用户决定的问题。经明确授权后再实施。

### 设备模块的阅读路径

```text
src/frontend_new/src/features/equipment/
├── EquipmentPage.vue
├── EquipmentPage.test.ts
├── components/
│   ├── EquipmentForm.vue
│   ├── EquipmentForm.test.ts
│   ├── EquipmentList.vue
│   ├── EquipmentDetails.vue
│   └── OpticalTrainEditor.vue
├── composables/
│   ├── useEquipmentForm.ts
│   ├── useEquipmentForm.test.ts
│   ├── useEquipmentList.ts
│   └── useEquipmentDelete.ts
├── services/
│   ├── equipmentService.ts
│   ├── equipmentService.test.ts
│   └── opticalTrainService.ts
├── stores/equipmentStore.ts
├── schemas/equipmentSchema.ts
├── types/equipment.ts
└── utils/equipmentFormat.ts
```

先读 Vue 文件的 `<template>` 找操作入口，再读 `<script setup lang="ts">` 中的事件与状态，最后看 `<style scoped>`。组件通过 props 接收数据、emit 通知上层。文件名直接表达业务用途。按[代码语言规范](../../../../../docs/development.md#代码语言规范)和[测试语言规范](../../../../../docs/testing.md#测试语言规范)使用英文注释和用例描述。复杂流程的中文讲解保留在开发文档和 Feature 中。

```text
设备管理 → EquipmentPage.vue → EquipmentForm.vue 点击保存
  → useEquipmentForm.ts 校验输入、管理提交状态
  → equipmentService.ts 组装创建设备请求
  → api/client.ts → 宿主 fetchApi → POST /astrophoto/v1/equipment
  → equipmentSchema.ts 校验返回记录
  → 更新列表或共享 Store → EquipmentList.vue 显示结果
```

- 表单失败时保留输入和字段提示。等待响应时阻止重复提交。区分请求失败、响应格式异常与写入结果未确认，不能直接重发可能已成功的创建操作。
- 由交互层决定通知、弹窗和离开确认。Service 不操作 UI。TypeScript 描述编译期数据结构，Schema 校验外部数据。可从 Schema 推导的类型避免重复声明。
- 局部状态用 ref、reactive，派生值用 computed，监听副作用用 watch。跨组件交互可提取 Composable。只在多个页面需要共同读写时引入 Store，避免重复维护宿主画布和后端权威数据。
- 请求失效、切页、重连和卸载时按所有权处理取消、旧响应、订阅及计时器。退出页面不能误停已有后台任务。

### 设备接入的前置判断

- 对比官方 SingleSelect 与原版 ComfySingleSelect 的搜索、空值、单项禁用、异步改名、键盘和焦点。整体禁用不能代替单项禁用。验证必要差异后再决定是否适配。
- 暂不引入 Vue Router、Axios 或完整 Tailwind 构建工具链。Pinia、Zod 仍需由真实跨页面状态或重复解析需求证明价值。
- 测试环境与命名按[测试设计](../../../../../docs/frontend_new.md#9-测试设计)执行。优先文件级并行，先隔离共享状态、计时器与宿主资源，无法隔离时串行。CI 分片和整体调度留到重构后统一优化。

### 设备保存的测试取舍

| 独立风险 | 首选验证位置 |
| --- | --- |
| 名称无效时提示是否可见，失败后输入是否保留 | 表单组件 |
| 重复提交、切页后旧响应覆盖新状态 | 持有异步流程的 Composable |
| 请求差异计算、响应字段或错误语义变化 | 实际负责转换或校验的 Service、Schema |
| 从素材导入进入设备创建后丢失已选文件 | 跨业务集成 |

仅当页面组合存在独立风险时增加页面测试。纯类型交给 TypeScript 检查。避免在页面、组件、Composable 和 Service 重复断言同一句错误提示。

### Software 例外

```text
src/astrophoto_software/basic_nodes/
├── frontend/
│   ├── BasicNodesSettings.vue
│   ├── BasicNodesSummary.vue
│   ├── service.ts
│   ├── types.ts
│   ├── index.ts
│   └── locales/{zh,en}.json
├── nodes/
├── tests/
│   ├── frontend/
│   │   ├── BasicNodesSettings.test.ts
│   │   └── BasicNodesSummary.test.ts
│   ├── integration/
│   └── host/
├── bundle.py
├── environment.py
└── registry.py
```

公共软件管理页负责挂载。卡片主体进入详情，右侧开关独立操作。请求成功后同步目录、原生搜索和 MCP。忙碌时保持开启并提示原因。所有依赖具体 Software 的场景、样本和夹具均留在对应 Software 的 tests 内，包括跨模块、真实宿主及发行验证。已有组合测试可继续保留，不为示例文件名强行拆分。

Software 复用公共前端工具链和环境分层，专属前端用例仍在自身 `tests/frontend/`，公共前端就近存放规则不改变这一边界。

### 阅读与学习顺序

学习以能读懂代码、判断改动影响和审查测试为目标，无需独立手写实现。工程先搭建基础设施，学习从可见的“保存设备”操作开始。下表的阶段标明可对照的交付物。

| 顺序 | 学习内容 | 对照阶段 | 读完应能回答的问题 |
| --- | --- | --- | --- |
| 1 | HTML | 4 | 模板中哪个按钮触发保存？表单字段和错误提示在哪里？ |
| 2 | CSS | 3、4 | 字号和间距来自宿主、全局变量还是组件局部样式？ |
| 3 | TypeScript | 2、4 | 函数接收和返回哪些字段？哪些可选？哪些要在运行时校验？ |
| 4 | Vue SFC | 4 | 如何从 template 找到 script setup 中的事件处理函数和对应样式？ |
| 5 | Vue 响应式 | 4 | ref、reactive、computed 和 watch 如何影响按钮状态与列表刷新？ |
| 6 | 组件通信 | 4 | props、emit、v-model 如何传递表单值和保存事件？谁持有草稿？ |
| 7 | Composable | 4 | 哪里防止重复提交、保留失败输入、忽略过期响应？ |
| 8 | Service 与 HTTP | 2、4 | 如何沿 Client、宿主请求和后端入口追踪到 SQLite，再定位响应校验与界面更新？ |
| 9 | Vitest 与 Playwright | 1、4、5 | 哪条用例能证明保存失败后输入仍在？哪些结论需要真实宿主？ |
| 10 | Vite、pnpm 与 CI | 1、6 | 测试在哪里收集？类型检查、构建和发行检查各能发现什么问题？ |

每阶段交付时选一个实际改动，按“用户行为 → 文件与函数 → 数据变化 → 对应测试”讲解，说明拆分理由和未覆盖风险。阶段 4 对照保存成功与失败两条路径，阶段 5 用另一业务检查这套阅读方法是否仍然适用。

## 影响文件与实施顺序

以下六阶段已确认。每批同步维护调用方、测试和相关说明。设备管理示范经用户确认可读性、交互和测试组织后，再推广到其余模块。

| 阶段 | 主要文件与改动 | 完成条件 |
| --- | --- | --- |
| 1 工程基础设施 | `src/frontend_new/{vitest.config.mts,tsconfig.json,eslint.config.mjs,vite.config.mts,package.json}`、测试 setup、路径别名 | 记录构建入口、现有失败和用例清单。验证新旧位置过渡期无漏收或重复收集，生产包排除测试。跨目录依赖的剩余验证见下方。 |
| 2 公共通信层 | 选择方案 B，`src/frontend_new/src/api/` 分离 Client、Transport、错误与类型。由 `src/host/comfyApi.ts` 注入宿主请求，接入状态查询与诊断 | 验证 JSON、上传、下载、取消、超时、错误和请求编号。宿主节点定义获取在阶段 5 的 Nodes 批次统一，画布桥随 Workflow 迁移。 |
| 3 公共视觉与组件 | `src/frontend_new/src/{shared,styles,features/sidebar}/` | 核对选择器行为，统一字体、字号、颜色、间距以及按钮、输入框和弹窗的使用方式。复用宿主组件，验证等价后移除重复实现。 |
| 4 设备管理示范 | 对照 `src/frontend/src/features/equipment/pages/EquipmentPage.tsx`，在 `src/frontend_new/src/features/equipment/` 实现 `EquipmentPage.vue` 及配套模块 | 贯通增删改查、表单状态、校验、错误、离开确认、草稿恢复与双语。结合就近测试、跨模块集成和真实宿主验证 S1–S4、S8。 |
| 5 其他业务推广 | `src/frontend_new/src/features/`、`node_components/`、宿主适配层及各 Software 自有目录 | 按下方顺序逐项迁移 TSX 和相关测试，保留动态挂载、拖拽、参数、预览和宿主交互。验证 S3–S5。 |
| 6 整体清理与验收 | 对照旧用例清单补齐有效场景，更新前端、测试、Software 文档与测试 README | 完成 S1–S8、新旧界面对照与用户验收后再替换。确认无 TSX 消费方后移除 JSX 插件。 |

最终替换前核对双方未提交改动。获准实施且全部模块验收通过后，移除旧 `src/frontend/` 与 `js/`，将 `src/frontend_new/` 和 `js_new/` 分别恢复为正式目录名。删除临时开关，恢复固定 `WEB_DIRECTORY = "./js"`。同步构建路径、锁文件、CI、发行范围与文档，重新构建并复核 S4、S6、S7，确保仅交付一套前端。

**尚未闭环的工程验证**

已用 Node 按导入文件位置解析 `@vue/test-utils`。新旧前端各自的 `tests/setup.ts` 能找到自身依赖，Basic Nodes 的 `tests/frontend/software.test.ts` 返回 `MODULE_NOT_FOUND`。这能证明跨目录解析差异，尚不能确认[原 CI 失败](https://github.com/MaojieXu/ComfyUI-AstroPhoto/actions/runs/49819737658)的完整根因。阶段 5 接入 Software 时独立复验，阶段 6 核对新版 CI 与发行范围。

**阶段 5 的推广顺序**

Settings（配置与状态）→ Storage（文件与数据）→ Assets（素材筛选与导入）→ Nodes（注册与交互）→ Preview（图像与资源释放）→ Software（扩展启停）→ Workflow（画布与宿主集成）。按业务能力划分批次，沿用实际模块归属。

Software 批次将 `src/astrophoto_software/basic_nodes/frontend/BasicNodesSettings.tsx` 拆为同目录的设置与摘要 Vue 组件，评估拆分 `api.ts`。保留注册、启停与双语，专属前端测试留在 `src/astrophoto_software/basic_nodes/tests/frontend/`。

## 验收场景

以下保留完整验收目标。部分通过仅代表已验证的子场景，不能替代阶段 6 的整体复核。

| 场景 | 输入与操作 | 预期结果 | 当前证据 |
| --- | --- | --- | --- |
| S1 可读性，R1、R2 | 从设备保存按钮开始阅读 | 可沿事件定位交互、请求、响应校验、状态与测试，无多余转发。 | 待阶段 4 代码走读 |
| S2 设备管理，R2 | 模拟成功、重名、失败、慢请求和切页 | 列表正确更新，草稿不丢失，旧响应不覆盖新数据。 | 待阶段 4 业务验证 |
| S3 跨模块，R2、R5 | 素材导入中创建相机和设备组合 | 原文件选择保留，正确关联新设备，失败后可继续编辑。 | 待设备与素材联调 |
| S4 宿主与样式，R3、R4 | 在真实宿主切换语言、搜索、拖拽、选择空值、预览和重连 | 控件可操作，样式一致，无重复事件或过期视图。由用户确认界面。 | 部分通过。视觉基准已确认，完整交互、画布与重连待验证 |
| S5 软件，R3、R6 | 在独立 Software 测试中启停基础节点，覆盖忙碌拒绝 | 卡片、目录、MCP 与后端状态一致，已有画布与 Core 行为保留。 | 待阶段 5 独立验证 |
| S6 工程，R5–R7 | 比较收集清单，运行类型、静态、组件、构建、代理与打包检查 | 迁移无漏测，删除用例有理由，生产包无测试依赖。区分模拟与实机结论。 | 部分通过。新版本地检查通过，最终代理、CI 与发行切换待验证 |
| S7 环境与收集，R5、R6、R8 | 干净安装后分别用冷、热缓存运行公共前端和 Software 用例 | 无依赖扫描失败或意外重载。每个目标用例在预期环境收集一次，Software 用例可独立执行。 | 部分通过。公共前端冷、热运行通过，Software 和完整迁移清单待核对 |
| S8 隔离与审查，R8、R9 | 比较独立运行和并行运行，并从设备保存按钮回查实现与测试 | 结果一致，无残留状态、计时器或订阅。能说明每个断言覆盖的风险及其所属层。 | 部分通过。挂载释放与独立控件已有测试，完整并行对照及设备走读待完成 |

## 已交付的设计与评审结论

### 阶段 1～3

- 阶段 1 建立独立前端工程。根 `__init__.py` 按进程选择资源，`.gitignore` 排除新产物，`.comfyignore` 排除新工程和新产物。未改变共享启动脚本。Vitest 已按 Node.js、happy-dom、Chromium 分项目收集。
- 阶段 2 采用方案 B。由宿主适配注入发送函数，业务 Service 负责数据契约。详见[通信入口与数据流](../../../../../docs/frontend_new.md#4-分层与数据流)。启动状态查询保留到正式状态消费者接入时再评估。
- 阶段 3 采用统一组件导出、宿主主题变量与 Scoped CSS。侧栏保留独立 Vue 挂载及清理，尚未证明直接改为宿主 Vue 注册能保留相同的运行时与国际化行为。
- 用户认可新版参数侧栏的标题、页签、分组、字段对齐、间距、开关和滑块联动。后续模块沿用[视觉规范](../../../../../docs/frontend_new.md#6-默认视觉规范)和[组件选型](../../../../../docs/frontend_new.md#7-组件选择速查)，不把演示参数当成正式需求。
- `SidebarPreview.vue` 及参数、素材、设备、任务和星点对比示例只用于控件展示。保留到对应正式界面可对照验收后，再清理演示状态、翻译、无消费者的导出及专属测试。保留独立公共控件测试，不将隐藏页同时挂载作为正式业务默认策略。

### 两轮代码评审

| 批次 | 结论与处理 |
| --- | --- |
| 第一轮基础优化 | 公共样式脱离预览页。分组、字段和滑块改为独立挂载测试。覆盖重复注册、同容器重绘、替换容器、卸载与重开。 |
| 第一轮通信优化 | 让敏感参数直接触发首次诊断，按故障种类与操作去重。异步解析拒绝保留原始原因、状态码和请求编号。 |
| 第二轮第一批 | 复现单滑块手柄不能按名称定位，改用 Reka UI 原语为手柄命名，保留官方数值框。补齐诊断白名单、非法请求编号、页签独占激活和实际滚动回顶断言。 |
| 第二轮空值裁决 | Chromium 实测清空后按 Enter、Tab 或失焦均恢复合法值，后续步进正常。保留回归用例，不增加重复的生产恢复分支。 |
| 第二轮第二批 | 网络计时止于正文读取，解析期间可取消等待。竞争测试复现先超时再取消时的误分类，已改为保留首因并验证迟到响应。移除无消费者的 `comfy:api` 构建映射。 |

## 验证记录

以下为此前执行的阶段性证据，不代表后续工作树或远端 CI 的结果。运行命令见[工程操作手册](../../../../../src/frontend_new/README.md#5-测试与验证)。

- 阶段 1 冻结安装、类型检查、ESLint 和构建通过。两个实例的 JS 分别与对应目录一致。Registry 构建与复核通过，当时的 303 个文件只包含原版前端，未发布。
- 阶段 2 使用 Node 加载新 Client 与状态 Service，注入本地 GET 发送器。状态请求返回 200，额外查询参数被忽略。无效设备 ID 返回 422 和 `EQUIPMENT_VALIDATION_FAILED`，错误对象与响应头请求编号一致。上传、下载、超时与诊断失败使用模拟验证。
- 第一轮优化后 13 个文件、39 个用例通过。第二轮两批完成后，源码与测试类型检查、ESLint、Vite 构建通过，常规与冷缓存全量运行均为 13 个文件、49/49 通过。隔离实例重启后状态接口的数据根正确，JS 和 CSS 哈希与新版产物一致。
- 已有界面确认只覆盖用户实际查看的视觉基准。真实业务 E2E、Software 独立接入、新版远端 CI 与最终发行验收仍未完成。

## 关键变化

- 2026-12-16，确认业务优先、模块内分层、局部测试就近、跨业务测试集中。以读懂实现和审查交付为学习目标。
- 2026-12-17，将通信与视觉基础提前到设备示范之前，Software 并入阶段 5。保留共享工作树，撤销原地替换，改为独立目录重建与隔离实例对照。测试随业务迁移，最终统一切换。
