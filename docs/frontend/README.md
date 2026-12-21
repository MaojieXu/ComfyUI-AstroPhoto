# AstroPhoto 前端开发指南

适用于 [src/frontend/](../../src/frontend/)。日常启动和预览以[开发实例](../development.md#开发实例)为准。工程命令见[工程 README](../../src/frontend/README.md)。ComfyUI 通过扩展根入口直接加载常规 `js/`。

| 开发任务 | 阅读入口 |
| --- | --- |
| 按变更影响确定工作量 | [任务分级](development.md#任务分级) · [验证矩阵](development.md#前端验证矩阵) |
| 按用户操作寻找已确认范例 | [标准实现索引](components.md#标准实现索引) · [页面复用矩阵](components.md#页面复用矩阵) · [控件与操作](design.md#控件与操作) |
| 接手模块、判断新文件归属 | [目录总览](architecture.md#目录与职责) · [架构与依赖](architecture.md) |
| 新增功能、读懂一次保存、编写 Vue | [数据流](architecture.md#分层与数据流) · [功能接入](development.md) |
| 发请求、解析响应、区分写入错误 | [HTTP 通信](http.md) · [跨端契约](../contracts.md) |
| 操作结果、通知与恢复入口 | [反馈规范 F01～F06](feedback.md) |
| 排查刷新、断线、换库和草稿恢复 | [运行时与状态同步](runtime.md) |
| 选控件、适配官方源码 | [组件选择速查](components.md#组件选择速查) · [官方源码复用与适配](components.md#官方源码复用与适配) |
| 开发画布节点组件、绑定参数或注册 Widget | [节点组件开发指南](node-widgets.md) |
| 调整资源页、表单、浮层及键盘操作 | [视觉与交互](design.md) |
| 编写测试、评审和交付 | [测试设计](development.md#测试设计) · [选择验证范围](../testing.md#选择验证范围) · [评审技能](../../.agents/skills/code_review/SKILL.md) |

## 开发原则

沿宿主同类操作核对布局、控件语义和交互反馈。Client 负责超时，Runtime 负责身份失效、重连和通知合并，设备编辑器负责保留输入、比较业务字段和判断何时允许继续提交。 新页面先核对[默认信息与确认](../product.md#默认展示与确认)、[页面复用](components.md#组件复用顺序)和[视觉验收](design.md#视觉验收)，按业务说明例外。

按[契约与分工](../development.md#契约与分工)先复用 [Client](http.md)、[运行时与草稿恢复](runtime.md)和[现有组件](components.md)。接口样例稳定后，主 Chat 可同步完成页面与相邻测试。接入时核对实际响应、错误反馈和操作后的回读，模拟数据只证明局部行为。

## 技术栈与选型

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
