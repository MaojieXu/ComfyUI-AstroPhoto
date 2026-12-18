# 前端架构与文件归属

[前端导航](../frontend_new.md) · [工程目录](../frontend_new.md#3-目录与职责) · [功能接入](development.md) · [前端规则](../../src/frontend_new/AGENTS.md)

## 先找现有实现

从入口页面和相邻测试定位用户操作。先判断是宿主适配、公共机制还是具体业务，再决定是否新增文件。入口注册在 app，ComfyUI 公开接口适配在 host，HTTP 机制在 api，工作台身份和同步在 runtime。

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

入口和组件采用 PascalCase，异步流程用 useXxx.ts，业务请求优先用 xxxService.ts，独立校验用 xxxSchema.ts，纯计算按业务命名。已有清晰名称无需机械改名。只有独立职责才拆分，简单解析留在服务，单一交互留在组件。model 不管理 Vue 生命周期或请求，可以使用树条目等展示类型。不要为每个功能复制完整目录树、建立通用 helpers 或只做转发的 index。

例如素材导入先看 assets 的现有页面、ResourceToolbar 和官方控件。表单归 assets/components，涉及取消和恢复的流程归 assets/composables，请求归 assets/services。即使项目页能发起导入，也不复制第二套流程。设备与设备组合均归 equipment。

| 使用方 | 依赖边界 |
| --- | --- |
| api、host | api 只处理通信，不依赖宿主实现或业务。host 适配公开宿主能力，可用 api。 |
| shared、runtime | shared 负责通用 UI，只依赖基础组件、翻译等通用资源。runtime 可使用 api、host 和 shared，不引用业务页面。 |
| features | 消费基础层和本模块实现。跨模块通过页面组合、参数和事件协作，避免读取其他模块的内部状态。app 负责注册和装配。 |
| 组合入口 | Sidebar 组合页签、任务栏和 MCP 浮层。AssetsPage 组合校准与拍摄会话。其余共享需求先确定所有者与公开契约。 |

## 过渡边界与自动检查

项目、素材库、校准库、拍摄会话的现有示例可读取 preview。正式接口逐个替换这些引用，最后移除无消费者的示例，禁止扩展为业务中心。diagnostics 的旧上报适配仅有测试使用，新接口确认前不接入正式入口。resourceBrowser.css 是资源目录组件共享的 scoped 布局，不放单页样式。

[ESLint](../../src/frontend_new/eslint.config.mjs) 检查生产源码的静态导入方向。目录归属、业务语义和必要性仍须人工核对。迁移时连同相邻测试移动，核对收集环境并更新引用，不保留旧路径转发。

具体 Software 的界面及翻译由 `src/astrophoto_software/<软件名>/frontend/` 管理。公共前端负责接入边界，测试归属见[测试设计](../frontend_new.md#5-测试设计)。

[架构测试](../../src/frontend_new/tests/integration/architecture.test.ts)覆盖相对路径和别名等违规示例。统一控件从 shared/ui 导出。排查 lint 报错先找到依赖所有者，避免为单一调用方放宽整个目录的权限。

## 选择参照模块

| 场景 | 参考 |
| --- | --- |
| 简单页面 | [SettingsPage](../../src/frontend_new/src/features/settings/SettingsPage.vue) |
| 节点目录与宿主收藏 | [Nodes 分层示例](components.md#nodes-分层示例) |
| 表单、查询、规格和共享解析 | [设备管理](../../src/frontend_new/src/features/equipment/) |
| 独立浮层与异步读取 | [连接 AI](../../src/frontend_new/src/features/mcp/) |
| 跨模块生命周期 | [运行时](runtime.md) |
