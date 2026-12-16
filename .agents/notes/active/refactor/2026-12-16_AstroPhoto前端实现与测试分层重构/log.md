# AstroPhoto 前端实现与测试分层重构

## 当前状态

- 2026-12-16，活动中。已确认架构方向，授权范围仅为创建本 Feature 和记录方案。未实施、未测试、未验收。
- 工作树为 `codex/remaining-docs`，HEAD 为 `cf60c69e`。讨论包含本地未提交的基础节点前端与测试规范。实施前重新核对差异，保护并行修改。
- 下一步建议先确认测试收集与构建边界，再以设备管理完成一个可运行的纵向示例。具体拆分、实施批次和新增依赖仍需按实际需求判断。

## 需求背景

用户尚未接触 Vue，希望能读懂 Agent 的实现并审查改动。看到“保存设备”时，应能从文件名和调用关系找到界面、事件处理、请求、校验、状态更新及对应测试。

当前公共前端同时使用 Vue SFC 和 TSX。素材、存储以 SFC 为主，设备、侧栏和节点控件大量采用 TSX。设备页面同时处理表单、搜索、草稿恢复和离开确认，设备 API 文件混合类型、差异计算、响应校验和请求。节点目录与画布搜索分别请求 `/object_info`。同类选择器来自官方组件和本地 Vendor。

参考本地 `reference/ComfyUI_frontend/src/workbench/extensions/manager/` 的模块内分层。保留扩展自身的工程规模与宿主边界。

## 当前需求与决定

1. **R1 可读性。** 按业务功能定位，再按职责阅读。以 Vue 3、TypeScript、Composition API 和单文件组件为统一方向，逐步移除 TSX。
2. **R2 实现分层。** 页面组合组件，Composable 管理交互，Service 表达业务请求，Client 处理传输。共享状态、运行时校验和纯计算各有明确归属。
3. **R3 宿主集成。** 复用 ComfyUI 的导航、画布和网络能力。保持节点、快捷操作、预览及 MCP 画布桥的现有行为。
4. **R4 视觉一致。** 优先复用宿主组件、全局字号、字体、颜色和间距。保留中英文与已有交互，实质性视觉变化另行确认。
5. **R5 公共前端测试。** 用户已选混合存放。局部测试就近维护，跨业务集成、真实宿主端到端和共享辅助集中管理。
6. **R6 Software 独立。** 软件专属实现和测试留在各自的软件目录。具体 Software 的测试不适用公共前端就近放置规则。
7. **R7 简化。** 只在职责真实存在时建文件。避免一对一转发、重复校验、空目录、旧路径兼容层和无独立价值的测试。

## 方案与决策

### 目标工程结构

以下为职责示例，并非要求创建全部目录。保留 Vite、pnpm、Vue I18n、VueUse、ESLint、vue-tsc、Vitest、Vue Test Utils 与 Playwright。

```text
src/frontend/
├── frontend-entry.ts               # 接入宿主、装配 Software
├── package.json
├── vite.config.mts
├── vitest.config.mts
├── tsconfig.json
├── src/
│   ├── main.ts                     # 初始化、注册公共能力
│   ├── api/client.ts               # HTTP 传输和通用错误处理
│   ├── core/                       # 前端配置与基础错误规则
│   ├── shared/                     # 多个模块确实共享的能力
│   │   ├── components/
│   │   ├── composables/
│   │   ├── services/
│   │   ├── types/
│   │   └── utils/
│   ├── features/
│   │   ├── equipment/
│   │   ├── assets/
│   │   ├── storage/
│   │   ├── software/
│   │   ├── tasks/
│   │   ├── nodes/
│   │   ├── diagnostics/
│   │   ├── settings/
│   │   └── sidebar/
│   ├── stores/                     # 跨业务状态
│   ├── host/                       # 宿主 API、事件与画布适配
│   ├── node_components/            # 节点控件和预览挂载
│   ├── bundles/                    # 公共 Software 接口和可见性
│   ├── i18n/
│   ├── styles/
│   └── vendor/                     # 仅保留仍有必要的第三方源码
└── tests/
    ├── integration/
    ├── e2e/
    ├── support/
    └── setup.ts
```

### 设备模块的阅读路径

```text
src/frontend/src/features/equipment/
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

先读 Vue 文件的 `<template>` 找操作入口，再读 `<script setup lang="ts">` 中的事件与状态，最后看 `<style scoped>`。组件通过 props 接收数据、emit 通知上层。文件名直接表达业务用途。复杂流程用中文说明原因、资源责任和关键限制。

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

### 组件来源、通信和样式

- 优先使用 ComfyUI Design System。缺少底层交互时评估 Reka UI，多处复用才封装公共组件。业务专属逻辑留在模块内。
- 比较官方 SingleSelect 与现有 ComfySingleSelect 的搜索、空值编码、禁用项、键盘操作及焦点。能力验证通过后才移除重复 Vendor 和无其他使用者的依赖。
- AstroPhoto 接口通过公共 Client 调用，业务路径和解析归对应 Service。宿主原生接口由 host 适配。统一节点定义获取时保留取消、缓存策略和各调用方错误反馈。诊断上报须避免递归报告。
- 继续按用途使用 HTTP、WebSocket 和宿主事件。全局主题维护视觉变量，页面负责布局，局部样式限定作用域。同一分隔线只由一处绘制。
- 暂不引入 Vue Router、Axios 或完整 Tailwind CSS 工具链。Pinia 和 Zod 是候选方案，尚未批准安装。分别以跨页面状态同步和响应解析重复程度判断收益。

### 测试归属与执行

| 需要验证的风险 | 目标位置与示例 |
| --- | --- |
| 单组件或单模块内交互 | 组件或页面旁的同名 `*.test.ts`，如保存失败时保留输入 |
| Composable、Service、Store、纯函数 | 与被测逻辑相邻，验证重入、失效请求、差异计算等独立风险 |
| 契约 | 按接口消费方就近验证字段和错误语义，跨业务约定放入 `tests/integration/` |
| 跨业务模块 | `src/frontend/tests/integration/`，如素材导入时新建设备并保留已选文件 |
| 真实宿主 | `src/frontend/tests/e2e/`，从用户操作追踪到后端记录、文件或工作流结果 |
| 共享辅助 | `src/frontend/tests/support/` 管理替身和夹具，`tests/setup.ts` 管理公共初始化与清理 |

测试层级用于选择验证方式，目录按归属组织。无需补齐同名测试或在每层重复全部参数组合。Chromium 中模拟 API 的组件测试仍属于模拟验证。Python 根测试布局保持不变。

现有 Vitest 只收集前端 `tests/**/*.test.ts` 和 Software 的 `tests/frontend/**/*.test.ts`。先加入公共前端 `src/**/*.test.ts` 再移动文件。同步检查测试类型配置、ESLint、别名、公共 setup 和 Vite 生产入口，确保没有漏收、重复收集或把测试打入发行包。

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

## 影响文件与实施顺序

下表为建议批次，尚未实施。以每批完整可运行的用户行为为交付单位，同步更新导入、测试与文档。

| 阶段 | 原路径与目标 | 完成条件 |
| --- | --- | --- |
| 1 收集基线 | `src/frontend/{vitest.config.mts,tsconfig.json,eslint.config.mjs,vite.config.mts,package.json}` | 记录当前收集清单、构建入口及已有失败，验证新旧位置过渡期可收集。 |
| 2 设备示例 | `src/frontend/src/features/equipment/pages/EquipmentPage.tsx` → 同模块根 `EquipmentPage.vue`，表单与列表移入 `components/` | 拆分 `api.ts` 中的请求、类型、解析及差异函数。完成创建、修改、离开确认和恢复。 |
| 3 公共通信 | `src/frontend/src/api/client.ts`、`src/frontend/src/host/nodeSearch.ts`、`src/frontend/src/features/nodes/api.ts` | 明确宿主与业务请求边界，统一重复获取逻辑，保留画布桥和异常处理。 |
| 4 组件与样式 | `src/frontend/src/shared/`、`src/frontend/src/vendor/comfyui/`、`src/frontend/src/styles/` | 核对选择器差异，统一组件入口和视觉变量。按证据删除替代实现。 |
| 5 业务推广 | `src/frontend/src/features/`、`src/frontend/src/node_components/` | 按模块提取交互和状态，逐步迁移 TSX。动态挂载、拖拽、参数及预览保持可用。 |
| 6 Software | `src/astrophoto_software/basic_nodes/frontend/BasicNodesSettings.tsx` → 同目录两个 Vue 组件，评估拆分 `api.ts` | 保留注册、启停与双语，测试留在 `src/astrophoto_software/basic_nodes/tests/frontend/`。 |
| 7 测试与清理 | `src/frontend/tests/components/`、`src/frontend/tests/host/` → 按每个场景归入源码附近、integration、e2e 或 support | 核对脚本入口和 CI。确认无 TSX 消费方后再删除 JSX 插件及配置，依赖变化同步 pnpm 锁文件。 |
| 8 文档与验收 | `docs/modules/frontend.md`、`docs/testing.md`、`src/frontend/tests/README.md`、`docs/modules/software.md`、`js/` | 更新已生效规则和命令。由 Vite 生成前端产物，完成下列验证。 |

## 验收场景

以下均待实施后验证。脚本须按 AGENTS.md 获得授权。记录环境、实际结果、失败原因及未覆盖项，临时证据存放在 `.artifact/`。

| 场景 | 输入与操作 | 预期结果 |
| --- | --- | --- |
| S1 可读性，R1、R2 | 从设备保存按钮开始阅读 | 可沿事件定位交互、请求、响应校验、状态与测试，无多余转发。 |
| S2 设备管理，R2 | 模拟成功、重名、失败、慢请求和切页 | 列表正确更新，草稿不丢失，旧响应不覆盖新数据。 |
| S3 跨模块，R2、R5 | 素材导入中创建相机和设备组合 | 原文件选择保留，正确关联新设备，失败后可继续编辑。 |
| S4 宿主与样式，R3、R4 | 在真实宿主切换语言、搜索、拖拽、选择空值、预览和重连 | 控件可操作，样式一致，无重复事件或过期视图。由用户确认界面。 |
| S5 软件，R3、R6 | 在独立 Software 测试中启停基础节点，覆盖忙碌拒绝 | 卡片、目录、MCP 与后端状态一致，已有画布与 Core 行为保留。 |
| S6 工程，R5–R7 | 比较收集清单，运行类型、静态、组件、构建、代理与打包检查 | 迁移无漏测，删除用例有理由，生产包无测试依赖。区分模拟与实机结论。 |

## 关键变化

2026-12-16，用户选定公共前端局部测试就近、跨模块测试集中存放，调整此前公共前端全部独立放置的规划。确认按业务模块组织 Vue SFC 实现，以读懂代码和审查 Agent 交付为目标。项目规范与收集配置尚未切换。本次只新增本文件。
